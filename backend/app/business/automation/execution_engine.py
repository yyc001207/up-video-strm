"""自动化任务：执行引擎（模块 C 的核心状态机）。

一轮链路的固定顺序（v5.0.0 起取消「等待 OpenList 可见」阶段）：

1. 扫描本地目录得到 stat 指纹 F（始终执行）；
2. F 与已提交指纹相同（且非手动强制轮）→ 本轮无变更，不建 run；
3. 建 run → 等 A/B 空闲 → 触发 B（冲突策略固定 skip）→ 等 B 终态；
4. B 有成功（含全部跳过）→ 预热目标目录及祖先链 → 触发 A → 等 A 终态；
5. A 成功且 B 全部成功 → 提交指纹；否则不提交，下一轮自动重试。

为什么不需要「等可见」：``fs/put`` 成功不等于 A 的下一次 ``fs/list`` 立刻能读到，
所以 B 之后先对目标目录及其祖先链做一次 ``fs/list(refresh=True)`` 预热，再触发 A；
A 失败时指纹未提交，下一轮 B 即使全部跳过也会继续预热并触发 A（A 为增量模式，
已生成的 ``.strm`` 会跳过，不会重复劳动）。

失败分级：配置类错误立即终止；轮次失败（B/A 失败、预热失败、阶段超时）按
``consecutive_failures`` 累计，连续 3 次终止；轮次之间按 ``interval_seconds``
指数退避（封顶 300s）。进程退出/重启不恢复运行，残留 running 由启动清理置为
``PROCESS_RESTART``。
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from sqlalchemy import select

from app.business.automation import adapters, registry
from app.business.automation.change_detector import compute_fingerprint
from app.business.automation.execution_logger import AutomationLogger, broadcast_notice
from app.business.automation.notifier import notify_abnormal
from app.business.automation.relay import ExecutionLogRelay
from app.business.automation.service import normalize_dir
from app.business.openlist import service as openlist_service
from app.business.openlist.openlist_api import OpenListAPI
from app.business.uploader.scanner import normalize_extensions
from app.core.beijing import BEIJING_TZ, beijing_now
from app.core.database import AsyncSessionLocal
from app.core.exceptions import BadRequestException
from app.core.logger import logger
from app.core.models.automation.task import AutomationTask
from app.core.models.automation.run import AutomationRun
from app.core.models.openlist.config import OpenListConfig
from app.core.models.openlist.task import OpenListTask
from app.core.models.uploader.file_record import UploadFileRecord
from app.core.models.uploader.task import UploadTask

POLL_INTERVAL_SECONDS = 2.0
CANCEL_GRACE_SECONDS = 30.0
MAX_CONSECUTIVE_FAILURES = 3
MAX_ROUND_BACKOFF_SECONDS = 300
PREHEAT_RETRY_TIMES = 3

#: 手动启动强制一轮（跳指纹检查），首轮后自动失效
_FORCE: dict[int, bool] = {}


@dataclass
class Snapshot:
    """一轮执行需要的任务配置快照（不持有 ORM 对象）。"""

    task_id: int
    task_name: str
    upload_task_id: int
    openlist_task_id: int
    local_dir: str
    upload_remote_dir: str
    process_path: str
    server_id: Optional[int]
    mode: str
    concurrency: int
    retry_times: int
    interval_seconds: int
    idle_wait_timeout: int
    stage_timeout: int
    scan_fingerprint: Optional[str]
    extensions: tuple = ()


async def _load_snapshot(task_id: int) -> Optional[Snapshot]:
    async with AsyncSessionLocal() as db:
        task = await db.get(AutomationTask, task_id)
        if task is None or task.is_deleted:
            return None
        # 停用任务不得被调度：下一轮开始前复核任务状态，停用即停止运行实例
        if not task.is_active:
            logger.info("自动化任务 %s 已停用，停止调度", task_id)
            return None
        upload_task = await db.get(UploadTask, task.upload_task_id)
        openlist_task = await db.get(OpenListTask, task.openlist_task_id)
        if upload_task is None or openlist_task is None or openlist_task.is_deleted:
            return None
        config = await db.scalar(select(OpenListConfig).order_by(OpenListConfig.id).limit(1))
        return Snapshot(
            task_id=task.id,
            task_name=task.name,
            upload_task_id=task.upload_task_id,
            openlist_task_id=task.openlist_task_id,
            local_dir=upload_task.local_dir,
            upload_remote_dir=upload_task.remote_dir,
            process_path=openlist_task.process_path,
            server_id=openlist_task.server_id or upload_task.server_id,
            mode=task.openlist_mode,
            concurrency=task.upload_concurrency,
            retry_times=task.upload_retry_times,
            interval_seconds=task.interval_seconds,
            idle_wait_timeout=task.idle_wait_timeout,
            stage_timeout=task.stage_timeout,
            scan_fingerprint=task.scan_fingerprint,
            extensions=normalize_extensions(config.video_formats if config else None),
        )


def build_preheat_chain(process_path: str, targets: Iterable[str]) -> list[str]:
    """生成预热目录链：``process_path`` 起、到每个目标目录的完整祖先链（去重保序）。

    ``process_path`` 为 A 任务扫描根；目标目录不在其下时退化为从根开始的全链，
    保证目录缓存被逐级刷新。
    """
    root = normalize_dir(process_path) or "/"
    root_depth = 0 if root == "/" else len([part for part in root.split("/") if part])
    ordered: list[str] = []

    def _add(path: str) -> None:
        if path and path not in ordered:
            ordered.append(path)

    if root != "/":
        _add(root)
    for target in targets:
        normalized = normalize_dir(target)
        if not normalized or normalized == "/":
            continue
        segments = [part for part in normalized.split("/") if part]
        under_root = root == "/" or normalized == root or normalized.startswith(root + "/")
        start = root_depth if under_root else 0
        for index in range(max(start, 1), len(segments) + 1):
            _add("/" + "/".join(segments[:index]))
    return ordered


async def _sleep(task_id: int, seconds: float) -> bool:
    """可被停止事件打断的等待；返回 False 表示已请求停止。"""
    event = registry.get_stop_event(task_id)
    if event.is_set():
        return False
    try:
        await asyncio.wait_for(event.wait(), timeout=max(0.1, seconds))
        return False
    except asyncio.TimeoutError:
        return True


async def _update_task(task_id: int, **fields) -> None:
    async with AsyncSessionLocal() as db:
        task = await db.get(AutomationTask, task_id)
        if task is None:
            return
        for key, value in fields.items():
            setattr(task, key, value)
        await db.commit()


async def _update_run(run_id: int, **fields) -> None:
    async with AsyncSessionLocal() as db:
        run = await db.get(AutomationRun, run_id)
        if run is None:
            return
        for key, value in fields.items():
            setattr(run, key, value)
        await db.commit()


async def _finish_run(run_id: int, log: AutomationLogger, status: str, **fields) -> None:
    """写入 run 终态，并广播带终态明细的 status 帧（页面无需再查库即可展示失败原因）。"""
    await _update_run(run_id, status=status, phase="done", finished_time=beijing_now(), **fields)
    await log.status(
        status=status,
        run_id=run_id,
        phase="done",
        error_code=fields.get("error_code"),
        error_message=fields.get("error_message"),
    )


# ---------- 对外入口 ----------


async def start_task(task_id: int, *, force_round: bool = True) -> None:
    """启动一个自动化任务实例（同任务仅一个）。"""
    if registry.is_running(task_id):
        raise BadRequestException("任务正在运行")
    _FORCE[task_id] = force_round
    event = registry.get_stop_event(task_id)
    event.clear()
    instance = asyncio.create_task(_run_loop(task_id), name=f"automation-task-{task_id}")
    registry.register(task_id, instance)
    registry.set_runtime(
        task_id,
        phase="starting",
        run_id=None,
        round_no=0,
        next_round_at=None,
        log_path=None,
        started_time=beijing_now().strftime("%Y-%m-%d %H:%M:%S"),
    )


async def stop_task(task_id: int) -> dict:
    if not registry.is_running(task_id):
        raise BadRequestException("任务未在运行")
    registry.request_stop(task_id)
    return {"stopping": True}


def is_running(task_id: int) -> bool:
    return registry.is_running(task_id)


async def _run_loop(task_id: int) -> None:
    try:
        await _loop(task_id)
    except asyncio.CancelledError:  # pragma: no cover - 应用退出
        raise
    except Exception:  # noqa: BLE001 - 兜底避免实例静默死亡
        logger.exception("自动化任务 %s 运行实例异常退出", task_id)
    finally:
        _FORCE.pop(task_id, None)
        registry.unregister(task_id)
        registry.clear_runtime(task_id)
        try:
            await _update_task(task_id, updated_time=beijing_now())
        except Exception:  # pragma: no cover
            pass


async def _loop(task_id: int) -> None:
    while True:
        if registry.stop_requested(task_id):
            return
        snapshot = await _load_snapshot(task_id)
        if snapshot is None:
            logger.warning("自动化任务 %s 不存在或绑定任务已删除，停止运行", task_id)
            return

        fingerprint, file_count, scan_errors, ignored_partial = compute_fingerprint(
            snapshot.local_dir, snapshot.extensions
        )
        force = _FORCE.pop(task_id, False)

        if file_count == 0:
            await _update_task(task_id, scan_fingerprint=fingerprint, scan_time=beijing_now())
            if ignored_partial:
                await broadcast_notice(
                    task_id,
                    "info",
                    f"忽略下载中文件 {ignored_partial} 个（下载完成后会自动纳入下一轮）",
                )
            await _set_runtime_sleep(task_id, "idle", snapshot.interval_seconds)
            if not await _sleep(task_id, snapshot.interval_seconds):
                return
            continue
        if not force and fingerprint == snapshot.scan_fingerprint:
            await _set_runtime_sleep(task_id, "idle", snapshot.interval_seconds)
            if not await _sleep(task_id, snapshot.interval_seconds):
                return
            continue

        outcome = await _execute_round(
            snapshot, fingerprint, file_count, scan_errors, ignored_partial, force=force
        )

        status = outcome["status"]
        if status == "success":
            # 只有 A 与 B 都成功才提交指纹；B 部分失败时留待下一轮重试
            await _update_task(
                task_id,
                consecutive_failures=0,
                scan_fingerprint=fingerprint,
                scan_time=beijing_now(),
            )
            if registry.stop_requested(task_id):
                return
            await _set_runtime_sleep(task_id, "interval", snapshot.interval_seconds)
            if not await _sleep(task_id, snapshot.interval_seconds):
                return
            continue
        if status == "partial":
            # A 成功但 B 有失败文件：本轮算「部分完成」，指纹不提交，下一轮自动重试
            await _update_task(task_id, consecutive_failures=0)
            if registry.stop_requested(task_id):
                return
            await _set_runtime_sleep(task_id, "interval", snapshot.interval_seconds)
            if not await _sleep(task_id, snapshot.interval_seconds):
                return
            continue
        if status == "cancelled":
            return

        # fail：累计连续失败并退避
        failures = await _bump_failures(task_id)
        fatal = bool(outcome.get("fatal"))
        if fatal or failures >= MAX_CONSECUTIVE_FAILURES:
            message = outcome.get("message") or "自动化任务连续失败"
            if failures >= MAX_CONSECUTIVE_FAILURES and not fatal:
                message = f"连续 {failures} 轮失败，已停止：{message}"
            await notify_abnormal(task_id, snapshot.task_name, message)
            await _set_runtime_sleep(task_id, "stopped", None)
            return
        backoff = min(snapshot.interval_seconds * (2**failures), MAX_ROUND_BACKOFF_SECONDS)
        await _set_runtime_sleep(task_id, "backoff", backoff, last_error=outcome.get("error_code"))
        if not await _sleep(task_id, backoff):
            return


async def _bump_failures(task_id: int) -> int:
    async with AsyncSessionLocal() as db:
        task = await db.get(AutomationTask, task_id)
        if task is None:
            return MAX_CONSECUTIVE_FAILURES
        task.consecutive_failures = (task.consecutive_failures or 0) + 1
        await db.commit()
        return task.consecutive_failures


async def _set_runtime_sleep(task_id: int, phase: str, seconds: Optional[int], **extra) -> None:
    next_at = None
    if seconds:
        next_at = datetime.fromtimestamp(beijing_now().timestamp() + seconds, BEIJING_TZ).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    registry.set_runtime(task_id, phase=phase, next_round_at=next_at, **extra)


# ---------- 单轮执行 ----------


async def _execute_round(
    snapshot: Snapshot,
    fingerprint: str,
    file_count: int,
    scan_errors: list[str],
    ignored_partial: int,
    *,
    force: bool,
) -> dict:
    """执行一轮，返回 ``{status, error_code, message, fatal}``。"""
    async with AsyncSessionLocal() as db:
        task = await db.get(AutomationTask, snapshot.task_id)
        round_no = (task.last_round_no if task else 0) + 1
        if task is not None:
            task.last_round_no = round_no
            await db.commit()
    async with AsyncSessionLocal() as db:
        run = AutomationRun(
            task_id=snapshot.task_id,
            task_name=snapshot.task_name,
            round_no=round_no,
            status="running",
            phase="waiting_idle",
            started_time=beijing_now(),
        )
        db.add(run)
        await db.commit()
        run_id = run.id

    log = AutomationLogger(snapshot.task_id, run_id)
    registry.set_runtime(snapshot.task_id, run_id=run_id, phase="waiting_idle", round_no=round_no, log_path=log.log_path)
    await log.status(status="running", run_id=run_id, round_no=round_no, phase="waiting_idle")
    await log.info(
        f"第 {round_no} 轮开始：本地视频 {file_count} 个"
        + (f"，忽略下载中文件 {ignored_partial} 个" if ignored_partial else "")
        + ("（手动强制一轮）" if force else "")
    )
    for message in scan_errors:
        await log.warning(f"扫描异常：{message}")

    try:
        # 阶段 1：等 A/B 空闲
        idle_started = time.monotonic()
        idle_status = await _wait_idle(snapshot, log)
        if idle_status == "cancelled":
            await _finish_run(run_id, log, "cancelled", error_code="B_CANCELLED", error_message="用户停止")
            return {"status": "cancelled"}
        if idle_status == "timeout":
            message = f"等待 A/B 空闲超过 {snapshot.idle_wait_timeout} 秒"
            await log.error(message)
            await _finish_run(
                run_id, log,
                "fail",
                error_code="IDLE_TIMEOUT",
                error_message=message[:500],
                idle_wait_seconds=int(time.monotonic() - idle_started),
            )
            return {"status": "fail", "error_code": "IDLE_TIMEOUT", "message": message, "fatal": False}
        await _update_run(run_id, idle_wait_seconds=int(time.monotonic() - idle_started))

        # 阶段 2：B 上传
        await _set_phase(run_id, snapshot.task_id, "waiting_upload", log)
        b_result = await _run_upload_stage(snapshot, run_id, log)
        b_status = b_result["status"]
        await _update_run(
            run_id,
            upload_execution_id=b_result.get("execution_id"),
            skipped_file_count=b_result.get("file_skipped", 0),
        )
        if b_status == "cancelled":
            await _finish_run(run_id, log, "cancelled", error_code="B_CANCELLED", error_message="用户停止")
            return {"status": "cancelled"}
        if b_status == "fail" and b_result.get("fatal"):
            await _finish_run(
                run_id, log,
                "fail",
                error_code=b_result.get("error_code") or "B_SCAN_ERROR",
                error_message=(b_result.get("message") or "上传失败")[:500],
            )
            return {
                "status": "fail",
                "error_code": b_result.get("error_code"),
                "message": b_result.get("message"),
                "fatal": True,
            }

        b_success = int(b_result.get("file_success", 0))
        b_skipped = int(b_result.get("file_skipped", 0))
        b_failed = int(b_result.get("file_failed", 0))
        b_partial = b_status == "fail" and (b_success + b_skipped) > 0 and b_failed > 0
        if b_status == "fail" and not b_partial:
            message = b_result.get("message") or "上传失败，本轮无任何进展"
            await log.error(message)
            await _finish_run(
                run_id, log,
                "fail",
                error_code=b_result.get("error_code") or "B_OPENLIST_ERROR",
                error_message=message[:500],
            )
            return {
                "status": "fail",
                "error_code": b_result.get("error_code") or "B_OPENLIST_ERROR",
                "message": message,
                "fatal": False,
            }
        await _update_run(run_id, new_file_count=b_success)
        await log.info(
            f"上传完成：成功 {b_success} 个，跳过 {b_skipped} 个，失败 {b_failed} 个"
        )

        # 阶段 3：预热目标目录及祖先链（B 全部跳过时同样预热，用于恢复上一轮 A 失败）
        await _set_phase(run_id, snapshot.task_id, "preheating_openlist", log)
        targets = await _target_dirs(b_result.get("execution_id"), snapshot.upload_remote_dir)
        preheat_ok, failed_dir = await _preheat(snapshot, targets, log)
        if not preheat_ok:
            message = f"OpenList 目录预热失败：{failed_dir or '未知目录'} 不可访问"
            await log.error(message)
            await _finish_run(run_id, log, "fail", error_code="B_OPENLIST_ERROR", error_message=message[:500])
            return {"status": "fail", "error_code": "B_OPENLIST_ERROR", "message": message, "fatal": False}

        # 阶段 4：触发 A 调度
        await _set_phase(run_id, snapshot.task_id, "waiting_openlist_task", log)
        a_result = await _run_openlist_stage(snapshot, run_id, log)
        await _update_run(run_id, openlist_execution_id=a_result.get("execution_id"))
        if a_result["status"] == "cancelled":
            await _finish_run(run_id, log, "cancelled", error_code="A_CANCELLED", error_message="用户停止")
            return {"status": "cancelled"}
        if a_result["status"] == "fail":
            message = a_result.get("message") or "STRM 任务执行失败"
            await log.error(message)
            await _finish_run(
                run_id, log,
                "fail",
                error_code=a_result.get("error_code") or "A_FAILED",
                error_message=message[:500],
            )
            return {
                "status": "fail",
                "error_code": a_result.get("error_code") or "A_FAILED",
                "message": message,
                "fatal": False,
            }

        if b_partial:
            await log.warning("B 存在失败文件，本轮标记「部分完成」，指纹不提交，下一轮自动重试")
            await _finish_run(run_id, log, "partial", skipped_file_count=b_skipped)
            return {"status": "partial", "error_code": None, "message": "B 部分文件失败"}

        await log.info("A 调度成功，本轮链路完成")
        await _finish_run(run_id, log, "success", skipped_file_count=b_skipped)
        return {"status": "success"}
    except Exception as exc:  # noqa: BLE001 - 单轮异常记录后按轮次失败处理
        logger.exception("自动化任务 %s 第 %s 轮异常", snapshot.task_id, run_id)
        await log.error(f"本轮异常：{exc}")
        await _finish_run(run_id, log, "fail", error_code="INTERNAL_ERROR", error_message=str(exc)[:500])
        return {"status": "fail", "error_code": "INTERNAL_ERROR", "message": str(exc), "fatal": False}


async def _set_phase(run_id: int, task_id: int, phase: str, log: AutomationLogger) -> None:
    await _update_run(run_id, phase=phase)
    registry.set_runtime(task_id, phase=phase)
    await log.status(status="running", run_id=run_id, phase=phase)


async def _wait_idle(snapshot: Snapshot, log: AutomationLogger) -> str:
    started = time.monotonic()
    deadline = started + snapshot.idle_wait_timeout
    while True:
        if registry.stop_requested(snapshot.task_id):
            return "cancelled"
        if not adapters.is_upload_active(snapshot.upload_task_id) and not adapters.is_openlist_active(
            snapshot.openlist_task_id
        ):
            return "ok"
        if time.monotonic() >= deadline:
            return "timeout"
        if not await _sleep(snapshot.task_id, POLL_INTERVAL_SECONDS):
            return "cancelled"


async def _run_upload_stage(snapshot: Snapshot, run_id: int, log: AutomationLogger) -> dict:
    execution_id = await _start_with_busy_wait(
        snapshot,
        log,
        starter=lambda db: adapters.start_upload(
            db,
            task_id=snapshot.upload_task_id,
            concurrency=snapshot.concurrency,
            retry_times=snapshot.retry_times,
            trigger_ref=f"automation_run:{run_id}",
            trigger_name=snapshot.task_name,
        ),
        label="上传任务",
    )
    if isinstance(execution_id, dict):
        return execution_id  # 已失败/取消
    await _update_run(run_id, upload_execution_id=execution_id)
    return await _wait_execution(
        snapshot,
        log,
        execution_id=execution_id,
        kind="upload",
        label="上传",
    )


async def _run_openlist_stage(snapshot: Snapshot, run_id: int, log: AutomationLogger) -> dict:
    execution_id = await _start_with_busy_wait(
        snapshot,
        log,
        starter=lambda db: adapters.start_openlist(
            db,
            task_id=snapshot.openlist_task_id,
            mode=snapshot.mode,
            trigger_ref=f"automation_run:{run_id}",
            trigger_name=snapshot.task_name,
        ),
        label="STRM 任务",
    )
    if isinstance(execution_id, dict):
        return execution_id
    await _update_run(run_id, openlist_execution_id=execution_id)
    return await _wait_execution(
        snapshot,
        log,
        execution_id=execution_id,
        kind="openlist",
        label="STRM",
    )


async def _start_with_busy_wait(snapshot: Snapshot, log: AutomationLogger, *, starter, label: str) -> int | dict:
    """启动 A/B 执行；遇到「任务正在执行」时继续等待（不计失败），超阶段超时返回失败。"""
    started = time.monotonic()
    while True:
        if registry.stop_requested(snapshot.task_id):
            return {"status": "cancelled"}
        try:
            async with AsyncSessionLocal() as db:
                return await starter(db)
        except BadRequestException as exc:
            if "正在执行" not in str(exc):
                message = f"{label}无法启动：{exc}"
                await log.error(message)
                return {"status": "fail", "error_code": "CONFIG_INVALID", "message": message, "fatal": True}
            if time.monotonic() - started >= snapshot.stage_timeout:
                message = f"等待{label}空闲超时"
                await log.error(message)
                return {"status": "fail", "error_code": "STAGE_TIMEOUT", "message": message, "fatal": False}
            if not await _sleep(snapshot.task_id, POLL_INTERVAL_SECONDS):
                return {"status": "cancelled"}
        except Exception as exc:  # noqa: BLE001 - 启动异常按配置类错误处理
            message = f"{label}启动失败：{exc}"
            await log.error(message)
            return {"status": "fail", "error_code": "CONFIG_INVALID", "message": message, "fatal": True}


async def _wait_execution(snapshot: Snapshot, log: AutomationLogger, *, execution_id: int, kind: str, label: str) -> dict:
    """轮询 A/B 执行直到终态；期间把 A/B 日志镜像进当前轮次日志。"""
    prefix = f"{'B' if kind == 'upload' else 'A'}#{execution_id}"
    relay = ExecutionLogRelay(log, prefix)
    relay_task = asyncio.create_task(relay.run())
    try:
        return await _wait_execution_inner(
            snapshot,
            log,
            relay,
            execution_id=execution_id,
            kind=kind,
            label=label,
        )
    finally:
        relay.stop()
        try:
            await asyncio.wait_for(relay_task, timeout=5)
        except (asyncio.TimeoutError, asyncio.CancelledError):  # pragma: no cover - 兜底
            relay_task.cancel()


async def _wait_execution_inner(
    snapshot: Snapshot,
    log: AutomationLogger,
    relay: ExecutionLogRelay,
    *,
    execution_id: int,
    kind: str,
    label: str,
) -> dict:
    """``_wait_execution`` 的实现体；阶段超时先取消，宽限 30s 后仍活跃则记 STAGE_TIMEOUT。"""
    started = time.monotonic()
    deadline = started + snapshot.stage_timeout
    while True:
        if registry.stop_requested(snapshot.task_id):
            async with AsyncSessionLocal() as db:
                if kind == "upload":
                    await adapters.cancel_upload(db, execution_id)
                else:
                    await adapters.cancel_openlist(db, execution_id)
            return {"status": "cancelled", "execution_id": execution_id}
        async with AsyncSessionLocal() as db:
            result = (
                await adapters.upload_result(db, execution_id)
                if kind == "upload"
                else await adapters.openlist_result(db, execution_id)
            )
        if result is None:
            return {"status": "fail", "execution_id": execution_id, "error_code": "INTERNAL_ERROR", "message": "执行记录不存在"}
        relay.set_path(result.get("log_path"))
        if result["status"] in adapters.TERMINAL_STATUSES:
            result["execution_id"] = execution_id
            if result["status"] == "fail":
                result.setdefault("message", result.get("error_message") or f"{label}执行失败")
            return result
        if time.monotonic() >= deadline:
            message = f"{label}执行超过阶段超时 {snapshot.stage_timeout} 秒"
            await log.warning(message)
            async with AsyncSessionLocal() as db:
                if kind == "upload":
                    await adapters.cancel_upload(db, execution_id)
                else:
                    await adapters.cancel_openlist(db, execution_id)
            grace_deadline = time.monotonic() + CANCEL_GRACE_SECONDS
            while time.monotonic() < grace_deadline:
                await asyncio.sleep(POLL_INTERVAL_SECONDS)
                async with AsyncSessionLocal() as db:
                    final = (
                        await adapters.upload_result(db, execution_id)
                        if kind == "upload"
                        else await adapters.openlist_result(db, execution_id)
                    )
                if final is None or final["status"] in adapters.TERMINAL_STATUSES:
                    break
            else:
                await log.error(f"{label}执行取消后仍未退出，标记 orphan")
            return {
                "status": "fail",
                "execution_id": execution_id,
                "error_code": "STAGE_TIMEOUT",
                "message": message,
                "orphan": True,
            }
        if not await _sleep(snapshot.task_id, POLL_INTERVAL_SECONDS):
            continue


# ---------- 预热 ----------


async def _target_dirs(execution_id: Optional[int], fallback: str) -> list[str]:
    """本轮需要预热的目录：已上传文件的父目录；没有记录时用上传任务的目标目录。"""
    if not execution_id:
        return [fallback] if fallback else []
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(UploadFileRecord.remote_path).where(UploadFileRecord.execution_id == execution_id)
        )
        paths = [str(path) for path in rows.scalars().all() if path]
    dirs: list[str] = []
    for path in paths:
        parent = path.rsplit("/", 1)[0] or "/"
        if parent not in dirs:
            dirs.append(parent)
    return dirs or ([fallback] if fallback else [])


async def _preheat(snapshot: Snapshot, targets: list[str], log: AutomationLogger) -> tuple[bool, Optional[str]]:
    """逐个 ``fs/list(refresh=True)`` 预热目录链；失败重试 3 次，仍失败返回 ``(False, 目录)``。"""
    chain = build_preheat_chain(snapshot.process_path, targets)
    if not chain:
        return True, None
    try:
        async with AsyncSessionLocal() as db:
            server = await openlist_service.get_active_server(db, snapshot.server_id)
            verify_ssl = await openlist_service._get_verify_ssl(db)  # noqa: SLF001 - 复用 A 模块配置
    except Exception as exc:  # noqa: BLE001 - 服务器不可用视为预热失败
        await log.error(f"预热失败：OpenList 服务器不可用（{exc}）")
        return False, None
    api = OpenListAPI(server.server_url, server.token or "", verify_ssl=verify_ssl)
    await log.info(f"开始预热 {len(chain)} 个目录：{' → '.join(chain)}")
    for path in chain:
        for attempt in range(1, PREHEAT_RETRY_TIMES + 1):
            try:
                await api.list_files(path, refresh=True, max_retries=1)
                break
            except Exception as exc:  # noqa: BLE001 - 逐次退避重试
                if attempt >= PREHEAT_RETRY_TIMES:
                    await log.error(f"目录预热失败（{path}）：{exc}")
                    return False, path
                await log.warning(f"目录预热失败（{path}）第 {attempt} 次：{exc}")
                delay = min(2 ** (attempt - 1), 8) * random.uniform(0.8, 1.2)
                if not await _sleep(snapshot.task_id, delay):
                    return False, path
    await log.info("目录预热完成")
    return True, None
