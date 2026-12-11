"""上传管理执行引擎：六阶段流水线（扫描 → 过滤 → 重命名 → 清单 → 查重 → 上传）。

v5.0.0 起上传目标是 OpenList 的 ``PUT /api/fs/put``（[openlist_transfer.py](openlist_transfer.py)），
本地目录结构原样保留：``remote_path = remote_dir + relative_dir + 重命名后的文件名``
（见 [paths.py](paths.py)）。

字幕文件与视频同目录配对后并入同一份清单（见 [subtitles.py](subtitles.py)），
随对应视频一起上传，各自独立记录，字幕失败不影响视频上传。

``start_execution`` 校验通过后 ``asyncio.create_task`` 启动本模块的
``run_upload``；后者在独立数据库会话中运行（请求会话在端点返回后即关闭）。

约定：

- 取消通过 ``TaskStatusManager`` 以 ``str(execution_id)`` 为键轮询半实时响应，
  上传读取器会检查取消事件并抛出 ``B_CANCELLED``，尽力清理半截文件；
- 文件级结果写入 ``upload_file_record``，执行级汇总写回 ``upload_execution``；
- 日志只写文件（``settings.upload_log_dir``），同时经 WS 推送 log/progress/status 帧；
- 真实网络调用只在用户触发执行时发生，单元测试以 mock 客户端覆盖；
- 失败时写入 ``error_code``/``error_message``（B_SCAN_ERROR/B_OPENLIST_ERROR/
  B_STORAGE_READONLY/B_NO_PROGRESS/UPLOAD_TASK_RECONFIG_REQUIRED 等，供自动化模块失败分级），
  引擎结束时注销活跃执行注册表。
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from sqlalchemy import select

from app.business import execution_registry
from app.business.openlist import service as openlist_service
from app.business.openlist.openlist_api import OpenListAPI
from app.business.openlist.task_status_manager import TaskStatusManager
from app.business.uploader import paths as path_tools
from app.business.uploader import rename_engine, scanner, subtitles
from app.business.uploader.execution_logger import ExecutionLogHandler, UploadLogPump
from app.business.uploader.openlist_transfer import (
    ERROR_CANCELLED,
    ERROR_OPENLIST,
    ERROR_STORAGE_READONLY,
    OpenListTransfer,
    OpenListTransferError,
)
from app.core.beijing import beijing_now
from app.core.database import AsyncSessionLocal
from app.core.exceptions import BadRequestException
from app.core.logger import logger
from app.core.models import OpenListConfig, UploadExecution, UploadFileRecord, UploadTask
from app.core.settings import settings

# 同时运行的上传执行数上限（每个执行内部再按 concurrency 并行上传文件）
_sem: asyncio.Semaphore = asyncio.Semaphore(2)

#: 冲突策略追加后缀的循环上限（同名文件极端密集时防止死循环）
MAX_SUFFIX_ATTEMPTS = 1000


def set_semaphore_size(size: int) -> None:
    """调整同时运行的上传执行数上限（最小 1）。"""
    global _sem
    _sem = asyncio.Semaphore(max(1, int(size)))


def _build_per_execution_logger(execution_id: int, queue) -> logging.Logger:
    exe_logger = logging.getLogger(f"upload.execution_{execution_id}")
    exe_logger.handlers.clear()
    exe_logger.setLevel(logging.INFO)
    exe_logger.propagate = False
    exe_logger.addHandler(ExecutionLogHandler(queue))
    return exe_logger


@dataclass
class UploadAction:
    """一个待上传文件的决策结果。"""

    record_id: int
    local_path: Path
    relative_dir: str
    remote_name: str
    remote_path: str
    size: int
    remove_before: bool = False
    """覆盖策略：先删除远端同名文件再上传。"""


def _suffix_name(name: str, used: set[str]) -> str:
    """为「追加后缀」策略生成不冲突的文件名：``123.mp4`` → ``123_1.mp4``。

    ``used`` 为小写集合（远端已有名 + 本批已用名），比较用 ``casefold``。
    """
    if "." in name:
        stem, ext = name.rsplit(".", 1)
        ext = "." + ext
    else:
        stem, ext = name, ""
    for index in range(1, MAX_SUFFIX_ATTEMPTS + 1):
        candidate = f"{stem}_{index}{ext}"
        if candidate.casefold() not in used:
            return candidate
    raise BadRequestException(f"同名文件过多，无法生成不冲突的名称：{name}")


async def _run_pipeline(
    *,
    execution_id: int,
    exe_logger: logging.Logger,
    progress: dict,
    cancel_key: str,
) -> tuple[str, Optional[str], Optional[str]]:
    """执行六阶段流水线，返回 ``(最终状态, 错误码, 错误信息)``。"""
    async with AsyncSessionLocal() as db:
        execution = await db.get(UploadExecution, execution_id)
        if execution is None or execution.is_deleted:
            raise BadRequestException("执行记录不存在")
        if execution.status != "running":
            return execution.status, None, None
        task = await db.get(UploadTask, execution.task_id)
        if task is None:
            raise BadRequestException("上传任务不存在")
        config = await db.scalar(select(OpenListConfig).order_by(OpenListConfig.id).limit(1))
        extensions = scanner.normalize_extensions(config.video_formats if config else None)

        server_id = execution.server_id if execution.server_id is not None else task.server_id
        if server_id is None:
            message = "上传任务未绑定 OpenList 服务器，请在任务页重新创建上传任务"
            exe_logger.error(message)
            return "fail", "UPLOAD_TASK_RECONFIG_REQUIRED", message
        try:
            server = await openlist_service.get_active_server(db, server_id)
            verify_ssl = await openlist_service._get_verify_ssl(db)  # noqa: SLF001 - 复用 A 模块配置
        except Exception as exc:  # noqa: BLE001 - 服务器不可用直接报错，不做 preflight
            message = f"OpenList 服务器不可用：{exc}"
            exe_logger.error(message)
            return "fail", ERROR_OPENLIST, message

        exe_logger.info(
            "执行开始：任务「%s」%s → %s（OpenList 服务器：%s）",
            execution.task_name,
            execution.local_dir,
            execution.remote_dir,
            server.server_url,
        )
        exe_logger.info(
            "参数：服务器=%d，季数=%d，源起始集号=%d，冲突策略=%s，并发=%d，重试=%d，试运行=%s",
            server.id,
            execution.season,
            execution.start_episode,
            execution.conflict_policy,
            execution.concurrency,
            execution.retry_times,
            execution.dry_run,
        )

        # 阶段 1–2：扫描 + 视频 / 字幕过滤（保留本地相对目录）
        files, scan_errors, ignored_partial = scanner.scan_files(execution.local_dir, extensions)
        subtitle_files, subtitle_errors, subtitle_partial = scanner.scan_files(
            execution.local_dir, subtitles.SUBTITLE_EXTENSIONS
        )
        scan_errors = scan_errors + subtitle_errors
        ignored_partial += subtitle_partial
        for path, reason in scan_errors:
            exe_logger.error("扫描失败 %s：%s", path, reason)
            progress["failed"] += 1
        exe_logger.info(
            "扫描完成：识别视频文件 %d 个，字幕文件 %d 个，异常 %d 个",
            len(files),
            len(subtitle_files),
            len(scan_errors),
        )
        if ignored_partial:
            exe_logger.info("忽略下载中文件 %d 个（下载完成后下一轮会自动纳入）", ignored_partial)

        # 阶段 3–4：重命名 + 预上传清单（同时算出远端路径）
        template = execution.template or rename_engine.DEFAULT_TEMPLATE
        plan_items: list[tuple[scanner.ScannedFile, rename_engine.RenamePlan, UploadFileRecord]] = []
        records: list[UploadFileRecord] = []
        for scanned in files:
            try:
                plan = rename_engine.plan_rename(
                    scanned.name,
                    season=execution.season,
                    start_episode=execution.start_episode,
                    template=template,
                    episode_pattern=execution.episode_pattern,
                )
            except rename_engine.RenameError as exc:
                exe_logger.warning("跳过 %s：%s", scanned.name, exc)
                progress["failed"] += 1
                records.append(
                    UploadFileRecord(
                        execution_id=execution.id,
                        local_path=str(scanned.path),
                        remote_name=scanned.name,
                        relative_dir=scanned.relative_dir,
                        size=scanned.size,
                        status="failed",
                        phase="rename",
                        reason=str(exc),
                    )
                )
                continue
            try:
                remote_path = path_tools.join_remote_path(
                    execution.remote_dir, scanned.relative_dir, plan.output_name
                )
            except BadRequestException as exc:
                exe_logger.warning("跳过 %s：%s", scanned.name, exc)
                progress["failed"] += 1
                records.append(
                    UploadFileRecord(
                        execution_id=execution.id,
                        local_path=str(scanned.path),
                        remote_name=plan.output_name,
                        relative_dir=scanned.relative_dir,
                        size=scanned.size,
                        status="failed",
                        phase="rename",
                        reason=str(exc),
                    )
                )
                continue
            exe_logger.info(
                "重命名：%s -> %s%s",
                scanned.name,
                plan.output_name,
                f"（{scanned.relative_dir}/）" if scanned.relative_dir else "",
            )
            record = UploadFileRecord(
                execution_id=execution.id,
                local_path=str(scanned.path),
                remote_name=plan.output_name,
                relative_dir=scanned.relative_dir,
                remote_path=remote_path,
                size=scanned.size,
                status="pending",
                phase="ready",
            )
            records.append(record)
            plan_items.append((scanned, plan, record))

        # 阶段 3–4：字幕配对（只配对已成功生成计划的视频，未匹配字幕不上传）
        subtitle_count = 0
        if subtitle_files and plan_items:
            subtitle_plans, unmatched_subtitles = subtitles.pair_subtitles(
                [(scanned, plan) for scanned, plan, _record in plan_items],
                subtitle_files,
                execution.episode_pattern,
            )
            for sub_plan in subtitle_plans:
                try:
                    remote_path = path_tools.join_remote_path(
                        execution.remote_dir, sub_plan.relative_dir, sub_plan.target_name
                    )
                except BadRequestException as exc:
                    exe_logger.warning("跳过字幕 %s：%s", sub_plan.subtitle.name, exc)
                    progress["failed"] += 1
                    records.append(
                        UploadFileRecord(
                            execution_id=execution.id,
                            local_path=str(sub_plan.subtitle.path),
                            remote_name=sub_plan.target_name,
                            relative_dir=sub_plan.relative_dir,
                            size=sub_plan.subtitle.size,
                            status="failed",
                            phase="rename",
                            reason=str(exc),
                        )
                    )
                    continue
                exe_logger.info("字幕：%s -> %s", sub_plan.subtitle.name, sub_plan.target_name)
                record = UploadFileRecord(
                    execution_id=execution.id,
                    local_path=str(sub_plan.subtitle.path),
                    remote_name=sub_plan.target_name,
                    relative_dir=sub_plan.relative_dir,
                    remote_path=remote_path,
                    size=sub_plan.subtitle.size,
                    status="pending",
                    phase="ready",
                )
                records.append(record)
                plan_items.append((sub_plan.subtitle, sub_plan.plan, record))
            subtitle_count = len(subtitle_plans)
            if unmatched_subtitles:
                exe_logger.info(
                    "未匹配到视频的字幕 %d 个（不随本次上传）", len(unmatched_subtitles)
                )

        for record in records:
            db.add(record)
        await db.commit()
        for record in records:
            await db.refresh(record)
        progress["total"] = len(plan_items) + len(scan_errors)
        exe_logger.info("清单生成完成：待上传 %d 个文件", len(plan_items))
        if subtitle_count:
            exe_logger.info("其中字幕 %d 个，随对应视频一起上传", subtitle_count)

        if not plan_items:
            exe_logger.info("未找到可上传的视频 / 字幕文件")
            if progress["failed"] > 0:
                return "fail", "B_SCAN_ERROR", "扫描/重命名失败，没有可上传的视频文件"
            return "success", None, None

        if execution.dry_run:
            exe_logger.info("试运行：仅生成上传清单，不执行上传")
            progress["skipped"] = len(plan_items)
            return "success", None, None

        transfer = OpenListTransfer(
            OpenListAPI(server.server_url, server.token or "", verify_ssl=verify_ssl),
            exe_logger=exe_logger,
        )

        # 阶段 5：查重（按远端目录分组，每目录一次 fs/list，目录不存在视为空）
        remote_by_dir: dict[str, dict[str, bool]] = {}
        list_errors: dict[str, str] = {}
        for dir_path in path_tools.unique_dirs(
            path_tools.parent_remote_dir(record.remote_path or "") for _s, _p, record in plan_items
        ):
            try:
                remote_by_dir[dir_path] = await transfer.list_dir(dir_path)
            except OpenListTransferError as exc:
                list_errors[dir_path] = exc.message
                exe_logger.error("目录读取失败（%s）：%s", dir_path, exc.message)
        total_remote = sum(len(items) for items in remote_by_dir.values())
        exe_logger.info(
            "重复检查完成：%d 个远端目录共 %d 个条目", len(remote_by_dir), total_remote
        )

        # 冲突策略决策（顺序执行，保证后缀名不重复）
        policy = (execution.conflict_policy or "skip").lower()
        remote_names_by_dir: dict[str, set[str]] = {
            dir_path: {name.casefold() for name in items} for dir_path, items in remote_by_dir.items()
        }
        #: 本批已用名（按目录分桶）；与远端已有名分开，避免把「远端已存在」误判成「本批重名」
        batch_used: dict[str, set[str]] = {}
        actions: list[UploadAction] = []
        for _scanned, plan, record in plan_items:
            dir_path = path_tools.parent_remote_dir(record.remote_path or "")
            if dir_path in list_errors:
                record.status = "failed"
                record.phase = "check"
                record.reason = f"目标目录读取失败：{list_errors[dir_path]}"
                progress["failed"] += 1
                continue

            remote_names = remote_names_by_dir.setdefault(dir_path, set())
            used = batch_used.setdefault(dir_path, set())
            name = plan.output_name
            if name.casefold() in used:
                # 同批同目录重名：即使策略是 skip/overwrite 也追加序号（避免相互覆盖）
                name = _suffix_name(name, used | remote_names)
                record.remote_name = name
                record.remote_path = path_tools.join_remote_path(
                    execution.remote_dir, record.relative_dir, name
                )
                exe_logger.warning(
                    "同批同目录重名：%s 改用 %s（策略=%s）", plan.output_name, name, policy
                )

            exists = name.casefold() in remote_names
            remove_before = False
            if exists and policy == "skip":
                used.add(name.casefold())
                record.status = "skipped"
                record.phase = "check"
                record.reason = "目标目录已存在同名文件"
                progress["skipped"] += 1
                continue
            if exists and policy == "overwrite":
                remove_before = True
            elif exists and policy == "suffix":
                name = _suffix_name(name, used | remote_names)
                record.remote_name = name
                record.remote_path = path_tools.join_remote_path(
                    execution.remote_dir, record.relative_dir, name
                )
            used.add(name.casefold())
            actions.append(
                UploadAction(
                    record_id=record.id,
                    local_path=Path(record.local_path),
                    relative_dir=record.relative_dir,
                    remote_name=name,
                    remote_path=record.remote_path or "",
                    size=record.size,
                    remove_before=remove_before,
                )
            )
        await db.commit()
        exe_logger.info("冲突检查完成：待上传 %d 个，跳过 %d 个", len(actions), progress["skipped"])

        if not actions:
            if progress["skipped"] == 0 and progress["failed"] > 0:
                return "fail", ERROR_OPENLIST, "目标目录读取失败，本轮无文件可上传"
            exe_logger.info("本轮无需上传（全部命中跳过策略）")
            return "success", None, None

        # 阶段 6：建目录后逐文件上传（目录失败只影响该目录下文件）
        dirs_to_create: list[str] = []
        for action in actions:
            if action.relative_dir not in dirs_to_create:
                dirs_to_create.append(action.relative_dir)
        blocked_dirs: dict[str, str] = {}
        for relative_dir in dirs_to_create:
            try:
                chain = path_tools.build_dir_chain(execution.remote_dir, relative_dir)
            except BadRequestException as exc:  # pragma: no cover - 已在清单阶段校验
                blocked_dirs[relative_dir] = str(exc)
                continue
            try:
                await transfer.ensure_dirs(chain)
            except OpenListTransferError as exc:
                blocked_dirs[relative_dir] = exc.message
                exe_logger.error("目录创建失败（%s）：%s", chain[-1], exc.message)

        record_by_id = {record.id: record for _s, _p, record in plan_items}
        runnable: list[UploadAction] = []
        for action in actions:
            reason = blocked_dirs.get(action.relative_dir)
            if reason is None:
                runnable.append(action)
                continue
            record = record_by_id.get(action.record_id)
            if record is not None:
                record.phase = "upload"
                record.status = "failed"
                record.reason = f"目录创建失败：{reason}"
            progress["failed"] += 1
        if blocked_dirs:
            await db.commit()

        exe_logger.info(
            "开始上传：共 %d 个文件（并发 %d）",
            len(runnable),
            int(execution.concurrency or 1),
        )
        per_file_sem = asyncio.Semaphore(max(1, int(execution.concurrency or 1)))

        def _cancel_check() -> bool:
            return TaskStatusManager.is_cancelled(cancel_key)

        async def _worker(action: UploadAction):
            async with per_file_sem:
                if _cancel_check():
                    return action, "cancelled", 0, "执行已取消", ERROR_CANCELLED
                progress["current"] = action.remote_name
                progress["currentDir"] = path_tools.parent_remote_dir(action.remote_path)
                try:
                    if action.remove_before:
                        await transfer.remove_file(action.remote_path)
                        exe_logger.info("覆盖前已删除远端同名文件：%s", action.remote_path)
                    uploaded = await transfer.put_file(
                        str(action.local_path),
                        action.remote_path,
                        cancel_check=_cancel_check,
                        retry_times=execution.retry_times,
                    )
                    return action, "success", uploaded, "", ""
                except OpenListTransferError as exc:
                    if exc.code == ERROR_CANCELLED:
                        return action, "cancelled", 0, "执行已取消", ERROR_CANCELLED
                    exe_logger.error("上传失败 %s：%s", action.remote_path, exc.message)
                    return action, "failed", 0, exc.message, exc.code
                except Exception as exc:  # noqa: BLE001 - 单文件失败不影响其他文件
                    exe_logger.error("上传失败 %s：%s", action.remote_path, exc)
                    return action, "failed", 0, str(exc), ERROR_OPENLIST

        results = await asyncio.gather(*[_worker(action) for action in runnable])

        fatal_codes: list[str] = []
        cancelled = TaskStatusManager.is_cancelled(cancel_key)
        for action, result_status, uploaded, reason, code in results:
            record = record_by_id.get(action.record_id)
            if record is None:
                continue
            record.phase = "upload"
            if result_status == "success":
                record.status = "success"
                progress["success"] += 1
                progress["bytesUploaded"] += uploaded
            elif result_status == "cancelled":
                record.status = "failed"
                record.reason = reason
                cancelled = True
            else:
                record.status = "failed"
                record.reason = reason
                progress["failed"] += 1
                if code:
                    fatal_codes.append(code)
        progress["current"] = ""
        progress["currentDir"] = ""
        await db.commit()

        processed = progress["success"] + progress["skipped"] + progress["failed"]
        remaining = max(0, progress["total"] - processed)
        exe_logger.info(
            "上传完成：成功 %d 个，跳过 %d 个，失败 %d 个，剩余待处理 %d 个，已上传 %.1f MB",
            progress["success"],
            progress["skipped"],
            progress["failed"],
            remaining,
            progress["bytesUploaded"] / 1024 / 1024,
        )

        if cancelled or TaskStatusManager.is_cancelled(cancel_key):
            return "cancelled", None, None
        if progress["failed"] > 0:
            if progress["success"] + progress["skipped"] == 0:
                code = ERROR_STORAGE_READONLY if ERROR_STORAGE_READONLY in fatal_codes else None
                if code is None:
                    code = "B_NO_PROGRESS"
                return "fail", code, "全部文件上传失败，本轮无任何进展"
            if ERROR_STORAGE_READONLY in fatal_codes:
                return "fail", ERROR_STORAGE_READONLY, "部分文件失败：存储不支持上传"
            return "fail", None, None
        return "success", None, None


async def _finish_execution(
    execution_id: int,
    status: str,
    progress: dict,
    duration_seconds: int,
    log_path: str,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    try:
        async with AsyncSessionLocal() as db:
            execution = await db.get(UploadExecution, execution_id)
            if execution is None:
                return
            execution.status = status
            execution.file_total = progress.get("total", 0)
            execution.file_success = progress.get("success", 0)
            execution.file_skipped = progress.get("skipped", 0)
            execution.file_failed = progress.get("failed", 0)
            execution.bytes_uploaded = progress.get("bytesUploaded", 0)
            execution.duration_seconds = duration_seconds
            execution.finished_time = beijing_now()
            execution.log_path = log_path
            execution.error_code = error_code
            execution.error_message = (error_message or "")[:500] or None
            await db.commit()
    except Exception as exc:
        logger.error(f"上传执行结果回写失败 execution={execution_id}: {exc}")


def _status_label(status: str, progress: dict) -> str:
    """把执行状态转成日志中的中文描述（有成功也有失败时为「部分完成」）。"""
    if status == "success":
        return "成功"
    if status == "cancelled":
        return "已取消"
    if progress.get("success", 0) > 0:
        return "部分完成"
    return "失败"


async def run_upload(*, execution_id: int) -> None:
    """后台运行一次上传执行（由 ``start_execution`` 创建任务）。

    失败/取消尝试归类 ``error_code``；结束时注销活跃执行并释放信号量
    （无论成功、失败还是被取消）。
    """
    sem = _sem
    await sem.acquire()
    cancel_key = str(execution_id)
    TaskStatusManager.clear(cancel_key)
    started = time.monotonic()
    try:
        log_path = ""
        try:
            log_dir = Path(settings.upload_log_dir)
            log_dir.mkdir(parents=True, exist_ok=True)
            log_path = str(log_dir / f"execution_{execution_id}.log")
        except Exception:
            log_path = ""

        queue: asyncio.Queue = asyncio.Queue(maxsize=5000)
        exe_logger = _build_per_execution_logger(execution_id, queue)
        progress = {
            "total": 0,
            "success": 0,
            "skipped": 0,
            "failed": 0,
            "bytesUploaded": 0,
            "current": "",
            "currentDir": "",
        }
        pump = UploadLogPump(execution_id, queue, log_path, progress)
        pump_task = asyncio.create_task(pump.run())

        status = "success"
        error_code: Optional[str] = None
        error_message: Optional[str] = None
        try:
            status, error_code, error_message = await _run_pipeline(
                execution_id=execution_id, exe_logger=exe_logger, progress=progress, cancel_key=cancel_key
            )
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except OpenListTransferError as exc:
            status = "fail"
            error_code = exc.code
            error_message = exc.message
            exe_logger.error("上传执行失败：%s", exc.message)
        except Exception as exc:  # noqa: BLE001 - 统一回写失败状态
            status = "fail"
            error_code = ERROR_OPENLIST if isinstance(exc, BadRequestException) else "INTERNAL_ERROR"
            error_message = str(exc)
            exe_logger.error("上传执行失败：%s", exc)
            logger.exception(f"上传执行异常 execution={execution_id}")

        duration = int(time.monotonic() - started)
        processed = progress["success"] + progress["skipped"] + progress["failed"]
        exe_logger.info(
            "任务结束：状态=%s，成功 %d 个，跳过 %d 个，失败 %d 个，剩余待处理 %d 个，用时 %d 秒",
            _status_label(status, progress),
            progress["success"],
            progress["skipped"],
            progress["failed"],
            max(0, progress["total"] - processed),
            duration,
        )
        try:
            await asyncio.wait_for(pump.stop(), timeout=5)
        except Exception:
            pass
        try:
            await asyncio.wait_for(pump_task, timeout=10)
        except Exception:
            pump_task.cancel()

        await _finish_execution(
            execution_id, status, progress, duration, log_path, error_code, error_message
        )
        try:
            await pump.write_status(status)
        except Exception:
            pass
        try:
            exe_logger.handlers.clear()
        except Exception:
            pass
    finally:
        execution_registry.release(execution_registry.UPLOAD, execution_id)
        sem.release()
