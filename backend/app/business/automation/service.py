"""自动化任务（模块 C）业务服务：任务 CRUD、绑定选项与运行管理。

本模块只处理「配置」层；链式执行状态机在 ``execution_engine.py``。

v5.0.0 起取消「校验目录（check_dir）」：B 上传完成后直接预热目标目录并触发 A，
因此绑定保存时只做一次简单映射校验——上传任务与 STRM 任务必须同服务器，
且上传任务 ``remote_dir`` 位于 STRM 任务 ``process_path`` 之下。
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.business.automation import registry
from app.business.automation.schema import (
    AutomationTaskCreate,
    AutomationTaskUpdate,
)
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.models.automation import AutomationRun, AutomationTask
from app.core.models.openlist.execution import OpenListExecution
from app.core.models.openlist.task import OpenListTask
from app.core.models.uploader import UploadTask
from app.core.models.uploader.execution import UploadExecution
from app.core.settings import settings
from app.utils.helpers import (
    derive_run_state,
    normalize_sort,
    split_status_params,
    task_status_filter,
)

_OPENLIST_MODES = {"incremental", "full", "strm_only"}
_MAX_SAMPLE_FILES = 20


# ---------------------------------------------------------------------------
# 路径与配置辅助
# ---------------------------------------------------------------------------


def normalize_dir(path: Optional[str]) -> str:
    """目录规范化：统一分隔符、合并重复斜杠、保证以 ``/`` 开头且不以 ``/`` 结尾。"""
    text = (path or "").strip().replace("\\", "/")
    if not text:
        return ""
    text = re.sub(r"/+", "/", text)
    if not text.startswith("/"):
        text = "/" + text
    if len(text) > 1:
        text = text.rstrip("/") or "/"
    return text


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------


def _validate_mode(mode: str) -> None:
    if mode not in _OPENLIST_MODES:
        raise BadRequestException("A 模式仅支持 incremental / full / strm_only")


async def _get_upload_task(db: AsyncSession, task_id: int) -> UploadTask:
    task = await db.get(UploadTask, task_id)
    if task is None:
        raise BadRequestException("绑定的上传任务不存在，请刷新后重新选择")
    return task


async def _get_openlist_task(db: AsyncSession, task_id: int) -> OpenListTask:
    task = await db.get(OpenListTask, task_id)
    if task is None or task.is_deleted:
        raise BadRequestException("绑定的 STRM 任务不存在或已删除，请刷新后重新选择")
    return task


async def _ensure_name_unique(db: AsyncSession, name: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(AutomationTask.id).where(
        AutomationTask.is_deleted.is_(False), AutomationTask.name == name
    )
    if exclude_id is not None:
        stmt = stmt.where(AutomationTask.id != exclude_id)
    if await db.scalar(stmt) is not None:
        raise BadRequestException(f"自动化任务名称「{name}」已存在")


async def _ensure_binding_unique(
    db: AsyncSession,
    upload_task_id: int,
    openlist_task_id: int,
    exclude_id: Optional[int] = None,
) -> None:
    """未删除任务内，一个 B/A 任务只能被一个自动化任务绑定。"""
    stmt = select(AutomationTask).where(AutomationTask.is_deleted.is_(False))
    if exclude_id is not None:
        stmt = stmt.where(AutomationTask.id != exclude_id)
    rows = (await db.scalars(stmt)).all()
    for row in rows:
        if row.upload_task_id == upload_task_id:
            raise BadRequestException(f"上传任务已被自动化任务「{row.name}」绑定")
        if row.openlist_task_id == openlist_task_id:
            raise BadRequestException(f"STRM 任务已被自动化任务「{row.name}」绑定")


async def _validate_mapping(
    db: AsyncSession, upload_task: UploadTask, openlist_task: OpenListTask
) -> None:
    """绑定校验：同服务器 + 上传目录在 STRM 扫描路径之下（不探测、不建目录）。"""
    if upload_task.server_id is None:
        raise BadRequestException("绑定的上传任务未绑定 OpenList 服务器，请重新创建上传任务")
    if openlist_task.server_id is not None and upload_task.server_id != openlist_task.server_id:
        raise BadRequestException("上传任务与 STRM 任务不在同一 OpenList 服务器，无法串联")
    process_path = normalize_dir(openlist_task.process_path)
    remote_dir = normalize_dir(upload_task.remote_dir)
    if process_path and process_path != "/":
        if not (remote_dir == process_path or remote_dir.startswith(process_path + "/")):
            raise BadRequestException(
                f"上传任务目标目录（{remote_dir or '/'}）不在 STRM 任务扫描路径（{process_path}）下"
            )


# ---------------------------------------------------------------------------
# 序列化
# ---------------------------------------------------------------------------


def _pending_count(task: AutomationTask) -> int:
    if not task.pending_files:
        return 0
    try:
        value = json.loads(task.pending_files)
    except (TypeError, ValueError):
        return 0
    return len(value) if isinstance(value, list) else 0


def task_to_dict(
    task: AutomationTask,
    upload_task_name: Optional[str] = None,
    openlist_task_name: Optional[str] = None,
    last_run_time: Optional[datetime] = None,
) -> dict[str, Any]:
    return {
        "id": task.id,
        "name": task.name,
        "upload_task_id": task.upload_task_id,
        "upload_task_name": upload_task_name or "",
        "openlist_task_id": task.openlist_task_id,
        "openlist_task_name": openlist_task_name or "",
        "upload_concurrency": task.upload_concurrency,
        "upload_retry_times": task.upload_retry_times,
        "openlist_mode": task.openlist_mode,
        "idle_wait_timeout": task.idle_wait_timeout,
        "stage_timeout": task.stage_timeout,
        "interval_seconds": task.interval_seconds,
        "pending_file_count": _pending_count(task),
        "last_round_no": task.last_round_no,
        "consecutive_failures": task.consecutive_failures,
        "is_active": bool(task.is_active),
        "scan_time": task.scan_time.isoformat(sep=" ") if task.scan_time else None,
        "last_run_time": last_run_time.isoformat(sep=" ") if last_run_time else None,
        "is_running": registry.is_running(task.id),
        "created_time": task.created_time.isoformat(sep=" ") if task.created_time else None,
        "updated_time": task.updated_time.isoformat(sep=" ") if task.updated_time else None,
    }


async def _name_maps(
    db: AsyncSession, tasks: list[AutomationTask]
) -> tuple[dict[int, str], dict[int, str]]:
    upload_ids = {task.upload_task_id for task in tasks if task.upload_task_id}
    openlist_ids = {task.openlist_task_id for task in tasks if task.openlist_task_id}
    upload_names: dict[int, str] = {}
    openlist_names: dict[int, str] = {}
    if upload_ids:
        rows = (await db.execute(select(UploadTask.id, UploadTask.name).where(UploadTask.id.in_(upload_ids)))).all()
        upload_names = {row[0]: row[1] for row in rows}
    if openlist_ids:
        rows = (
            await db.execute(select(OpenListTask.id, OpenListTask.name).where(OpenListTask.id.in_(openlist_ids)))
        ).all()
        openlist_names = {row[0]: row[1] for row in rows}
    return upload_names, openlist_names


def _run_time_expr():
    """运行时间表达式：已开始取开始时间，未开始取创建时间。"""
    return func.coalesce(AutomationRun.started_time, AutomationRun.created_time)


async def _last_run_times(db: AsyncSession, tasks: list[AutomationTask]) -> dict[int, datetime]:
    """批量取任务最近一次运行时间（用于列表「最近执行」列与排序）。"""
    if not tasks:
        return {}
    rows = await db.execute(
        select(AutomationRun.task_id, func.max(_run_time_expr()))
        .where(AutomationRun.task_id.in_([task.id for task in tasks]))
        .group_by(AutomationRun.task_id)
    )
    return {int(task_id): run_time for task_id, run_time in rows if run_time is not None}


async def _to_dicts(db: AsyncSession, tasks: list[AutomationTask]) -> list[dict[str, Any]]:
    upload_names, openlist_names = await _name_maps(db, tasks)
    last_runs = await _last_run_times(db, tasks)
    return [
        task_to_dict(
            task,
            upload_names.get(task.upload_task_id),
            openlist_names.get(task.openlist_task_id),
            last_runs.get(task.id),
        )
        for task in tasks
    ]


# ---------------------------------------------------------------------------
# 任务 CRUD
# ---------------------------------------------------------------------------


async def list_tasks(
    db: AsyncSession,
    keyword: Optional[str] = None,
    start_time: Optional[date] = None,
    end_time: Optional[date] = None,
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    run_status: Optional[str] = None,
    task_status: Optional[str] = None,
    sort: Optional[str] = None,
    order: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    """自动化任务列表：关键字 / 执行结果 / 运行状态 / 任务状态 / 执行时间筛选、排序与分页。

    ``task_status`` 为任务状态（启用 / 停用），缺省只返回启用任务；
    ``status`` 为最近一轮的执行结果（success / partial / fail / cancelled），
    ``run_status`` 为运行状态（running / idle / never），旧的 ``status=running|idle|none``
    仍按运行状态兼容处理；
    ``start_time`` / ``end_time`` 为北京时间日期，按最近一次运行时间过滤（含首尾两天）。
    """
    sort_field, desc = normalize_sort(
        sort, order, ("created_time", "name", "scan_time", "last_run"), "created_time"
    )
    stmt = select(AutomationTask).where(AutomationTask.is_deleted.is_(False))
    active_clause = task_status_filter(AutomationTask.is_active, task_status)
    if active_clause is not None:
        stmt = stmt.where(active_clause)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(AutomationTask.name.like(like))
    result_filter, state_filter = split_status_params(status, run_status)
    # 旧口径：status=idle 曾表示「不在运行」，按运行状态处理
    if (status or "").strip().lower() == "idle":
        state_filter, result_filter = "idle", None
    # 运行状态与执行结果依赖「最近一轮」，SQL 里没有可靠的聚合子查询位置，
    # 统一在取数后按 Python 计算（自动追更任务数量级有限，代价可接受）。
    running_ids = {task_id for task_id in registry.RUNNING if registry.is_running(task_id)}
    last_run = (
        select(func.max(_run_time_expr()))
        .where(AutomationRun.task_id == AutomationTask.id)
        .correlate(AutomationTask)
        .scalar_subquery()
    )
    # 执行时间范围按最近一次运行时间过滤（北京时间自然日，含首尾两天）
    if start_time is not None:
        stmt = stmt.where(last_run >= datetime.combine(start_time, time.min))
    if end_time is not None:
        stmt = stmt.where(last_run < datetime.combine(end_time + timedelta(days=1), time.min))
    if sort_field == "name":
        stmt = stmt.order_by(AutomationTask.name.desc() if desc else AutomationTask.name.asc())
        stmt = stmt.order_by(AutomationTask.id.desc() if desc else AutomationTask.id.asc())
    elif sort_field == "scan_time":
        stmt = stmt.order_by(AutomationTask.scan_time.is_(None))
        stmt = stmt.order_by(AutomationTask.scan_time.desc() if desc else AutomationTask.scan_time.asc())
        stmt = stmt.order_by(AutomationTask.id.desc() if desc else AutomationTask.id.asc())
    elif sort_field == "last_run":
        # 从未运行过的任务统一排在末尾
        stmt = stmt.order_by(last_run.is_(None))
        stmt = stmt.order_by(last_run.desc() if desc else last_run.asc())
        stmt = stmt.order_by(AutomationTask.id.desc() if desc else AutomationTask.id.asc())
    else:
        stmt = stmt.order_by(
            AutomationTask.created_time.desc() if desc else AutomationTask.created_time.asc()
        )
        stmt = stmt.order_by(AutomationTask.id.desc() if desc else AutomationTask.id.asc())

    rows = list((await db.scalars(stmt)).all())
    status_map = await _last_run_statuses(db, [task.id for task in rows])

    def state_of(task_id: int) -> str:
        if task_id in running_ids:
            return "running"
        return derive_run_state(status_map.get(task_id))

    filtered: list[AutomationTask] = []
    for task in rows:
        latest = status_map.get(task.id)
        result = latest if latest and latest != "running" else None
        if result_filter and result != result_filter:
            continue
        if state_filter and state_of(task.id) != state_filter:
            continue
        filtered.append(task)
    total = len(filtered)
    page_rows = filtered[(page - 1) * page_size : page * page_size]
    items = await _to_dicts(db, page_rows)
    for item in items:
        latest = status_map.get(item["id"])
        item["run_state"] = state_of(item["id"])
        item["last_result"] = latest if latest and latest != "running" else None
    return items, total


async def _last_run_statuses(db: AsyncSession, task_ids: list[int]) -> dict[int, Optional[str]]:
    """批量取每个任务最近一轮的 ``status``（无记录时不出现在返回值中）。"""
    if not task_ids:
        return {}
    result = await db.execute(
        select(AutomationRun.task_id, AutomationRun.status, _run_time_expr())
        .where(AutomationRun.task_id.in_(task_ids))
        .order_by(_run_time_expr().desc(), AutomationRun.id.desc())
    )
    statuses: dict[int, Optional[str]] = {}
    for task_id, status, _time in result:
        if task_id not in statuses:
            statuses[int(task_id)] = status
    return statuses


async def get_task(db: AsyncSession, task_id: int) -> AutomationTask:
    task = await db.get(AutomationTask, task_id)
    if task is None or task.is_deleted:
        raise NotFoundException("自动化任务不存在")
    return task


async def get_task_detail(db: AsyncSession, task_id: int) -> dict[str, Any]:
    task = await get_task(db, task_id)
    return (await _to_dicts(db, [task]))[0]


async def create_task(db: AsyncSession, data: AutomationTaskCreate) -> dict[str, Any]:
    _validate_mode(data.openlist_mode)
    upload_task = await _get_upload_task(db, data.upload_task_id)
    openlist_task = await _get_openlist_task(db, data.openlist_task_id)
    # 名称直接沿用 STRM 任务名称；显式传入时以传入值为准（兼容 API/测试）
    name = (data.name or "").strip() or openlist_task.name
    await _ensure_name_unique(db, name)
    await _ensure_binding_unique(db, data.upload_task_id, data.openlist_task_id)
    await _validate_mapping(db, upload_task, openlist_task)

    task = AutomationTask(
        name=name,
        upload_task_id=data.upload_task_id,
        openlist_task_id=data.openlist_task_id,
        upload_concurrency=data.upload_concurrency,
        upload_retry_times=data.upload_retry_times,
        openlist_mode=data.openlist_mode,
        check_dir="",
        is_active=data.is_active,
    )
    db.add(task)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise BadRequestException("任务名称或绑定任务已被占用，请刷新后重试")
    await db.refresh(task)
    return (await _to_dicts(db, [task]))[0]


async def update_task(db: AsyncSession, task_id: int, data: AutomationTaskUpdate) -> dict[str, Any]:
    task = await get_task(db, task_id)
    changes = data.model_dump(exclude_unset=True)
    # 运行中只允许切换任务状态（停用会让引擎在下一轮开始前自行退出），其余字段需先停止
    if registry.is_running(task_id) and (set(changes) - {"is_active"}):
        raise BadRequestException("任务正在运行，请先停止后再修改")

    upload_task_id = changes.get("upload_task_id", task.upload_task_id)
    openlist_task_id = changes.get("openlist_task_id", task.openlist_task_id)
    mode = changes.get("openlist_mode", task.openlist_mode)
    _validate_mode(mode)

    upload_task = await _get_upload_task(db, upload_task_id)
    openlist_task = await _get_openlist_task(db, openlist_task_id)
    # 显式给名用显式值；改绑 STRM 任务时沿用新任务名称；否则保持原名
    explicit_name = (changes.get("name") or "").strip()
    if explicit_name:
        name = explicit_name
    elif "openlist_task_id" in changes:
        name = openlist_task.name
    else:
        name = task.name
    await _ensure_name_unique(db, name, exclude_id=task_id)
    await _ensure_binding_unique(db, upload_task_id, openlist_task_id, exclude_id=task_id)
    await _validate_mapping(db, upload_task, openlist_task)

    task.name = name
    task.upload_task_id = upload_task_id
    task.openlist_task_id = openlist_task_id
    task.openlist_mode = mode
    for field in (
        "upload_concurrency",
        "upload_retry_times",
    ):
        if field in changes:
            setattr(task, field, changes[field])
    if "is_active" in changes:
        task.is_active = bool(changes["is_active"])
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise BadRequestException("任务名称或绑定任务已被占用，请刷新后重试")
    await db.refresh(task)
    return (await _to_dicts(db, [task]))[0]


async def validate_binding(db: AsyncSession, task: AutomationTask) -> None:
    """启动前复核绑定关系（上传任务待重配 / 服务器不一致 / 目录不在扫描路径）。"""
    upload_task = await _get_upload_task(db, task.upload_task_id)
    openlist_task = await _get_openlist_task(db, task.openlist_task_id)
    await _validate_mapping(db, upload_task, openlist_task)


async def apply_run_params(db: AsyncSession, task: AutomationTask, params: dict[str, Any]) -> None:
    """把执行管理页填写的执行参数写入任务配置（持续生效）。"""
    if not params:
        return
    for field, value in params.items():
        setattr(task, field, value)
    await db.commit()


async def delete_task(db: AsyncSession, task_id: int) -> dict[str, Any]:
    task = await get_task(db, task_id)
    if registry.is_running(task_id):
        raise BadRequestException("任务正在运行，请先停止后再删除")
    task.is_deleted = True
    await db.commit()
    return {"id": task_id}


async def batch_delete_tasks(db: AsyncSession, ids: list[int]) -> dict[str, Any]:
    tasks = (await db.scalars(select(AutomationTask).where(AutomationTask.id.in_(ids)))).all()
    found = {task.id: task for task in tasks if not task.is_deleted}
    running = [task.name for task in found.values() if registry.is_running(task.id)]
    if running:
        raise BadRequestException(f"以下任务正在运行，请先停止：{'、'.join(running)}")
    for task in found.values():
        task.is_deleted = True
    await db.commit()
    return {"deleted": len(found), "missing": sorted(set(ids) - set(found))}


# ---------------------------------------------------------------------------
# 绑定选项与校验目录检测
# ---------------------------------------------------------------------------


async def bind_options(db: AsyncSession, include_task_id: Optional[int] = None) -> dict[str, Any]:
    """可选 B/A 任务：排除已被其它自动化任务绑定的任务。"""
    stmt = select(AutomationTask).where(AutomationTask.is_deleted.is_(False))
    if include_task_id is not None:
        stmt = stmt.where(AutomationTask.id != include_task_id)
    bound = (await db.scalars(stmt)).all()
    upload_bound = {row.upload_task_id: row.name for row in bound}
    openlist_bound = {row.openlist_task_id: row.name for row in bound}

    upload_tasks = (await db.scalars(select(UploadTask).order_by(UploadTask.id.desc()))).all()
    openlist_tasks = (
        await db.scalars(
            select(OpenListTask).where(OpenListTask.is_deleted.is_(False)).order_by(OpenListTask.id.desc())
        )
    ).all()
    return {
        "upload_tasks": [
            {
                "id": task.id,
                "name": task.name,
                "remote_dir": task.remote_dir,
                "server_id": task.server_id,
                "bound_by": upload_bound.get(task.id),
            }
            for task in upload_tasks
        ],
        "openlist_tasks": [
            {
                "id": task.id,
                "name": task.name,
                "process_path": task.process_path,
                "output_dir": task.output_dir,
                "server_id": task.server_id,
                "bound_by": openlist_bound.get(task.id),
            }
            for task in openlist_tasks
        ],
    }


# ---------------------------------------------------------------------------
# 运行管理：运行态、运行历史、日志（阶段③）
# ---------------------------------------------------------------------------


def run_to_dict(run: AutomationRun, *, upload: Any = None, openlist: Any = None) -> dict[str, Any]:
    """运行记录序列化（时间统一北京时间字符串）。"""
    missed: list[str] = []
    if run.missed_files:
        try:
            data = json.loads(run.missed_files)
            if isinstance(data, list):
                missed = [str(item) for item in data]
        except (TypeError, ValueError):
            missed = []
    return {
        "id": run.id,
        "task_id": run.task_id,
        "task_name": run.task_name,
        "round_no": run.round_no,
        "status": run.status,
        "phase": run.phase,
        "upload_execution_id": run.upload_execution_id,
        "openlist_execution_id": run.openlist_execution_id,
        "new_file_count": run.new_file_count,
        "pending_file_count": run.pending_file_count,
        "checked_file_count": run.checked_file_count,
        "skipped_file_count": run.skipped_file_count,
        "wait_seconds": run.wait_seconds,
        "idle_wait_seconds": run.idle_wait_seconds,
        "missed_files": missed,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "log_path": run.log_path,
        "started_time": _fmt_time(run.started_time),
        "finished_time": _fmt_time(run.finished_time),
        "created_time": _fmt_time(run.created_time),
        "upload": upload,
        "openlist": openlist,
    }


def _fmt_time(value: Any) -> Optional[str]:
    if not value:
        return None
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    except AttributeError:  # pragma: no cover
        return str(value)


def _execution_brief(execution: Any, kind: str) -> Optional[dict]:
    """A/B 执行记录的轻量摘要，供运行详情展示。"""
    if execution is None:
        return None
    data = {
        "id": execution.id,
        "status": execution.status,
        "error_code": getattr(execution, "error_code", None),
        "error_message": getattr(execution, "error_message", None),
        "started_time": _fmt_time(getattr(execution, "started_time", None)),
        "finished_time": _fmt_time(getattr(execution, "finished_time", None)),
        "log_path": getattr(execution, "log_path", None),
    }
    if kind == "upload":
        data.update(
            {
                "file_total": getattr(execution, "file_total", 0),
                "file_success": getattr(execution, "file_success", 0),
                "file_skipped": getattr(execution, "file_skipped", 0),
                "file_failed": getattr(execution, "file_failed", 0),
            }
        )
    return data


async def list_runs(
    db: AsyncSession,
    task_id: Optional[int] = None,
    status: Optional[str] = None,
    start_time: Optional[date] = None,
    end_time: Optional[date] = None,
    page: int = 1,
    page_size: int = 20,
    order: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    """运行历史列表；``start_time`` / ``end_time`` 为北京时间日期（含首尾两天）。

    排序按运行时间（默认倒序），支持传入 ``order=asc`` 切换为正序。
    """
    desc = (order or "").strip().lower() != "asc"
    stmt = select(AutomationRun)
    if task_id is not None:
        stmt = stmt.where(AutomationRun.task_id == task_id)
    if status:
        stmt = stmt.where(AutomationRun.status == status)
    # 运行记录以 started_time 为准；尚未开始（running 前）的轮次按 created_time 兜底。
    run_time = _run_time_expr()
    if start_time is not None:
        stmt = stmt.where(run_time >= datetime.combine(start_time, time.min))
    if end_time is not None:
        stmt = stmt.where(run_time < datetime.combine(end_time + timedelta(days=1), time.min))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await db.scalars(
            stmt.order_by(
                run_time.desc() if desc else run_time.asc(),
                AutomationRun.id.desc() if desc else AutomationRun.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return [run_to_dict(run) for run in rows], int(total)


async def get_run_detail(db: AsyncSession, run_id: int) -> dict[str, Any]:
    run = await db.get(AutomationRun, run_id)
    if run is None:
        raise NotFoundException("运行记录不存在")
    upload = openlist = None
    if run.upload_execution_id:
        upload = _execution_brief(await db.get(UploadExecution, run.upload_execution_id), "upload")
    if run.openlist_execution_id:
        openlist = _execution_brief(await db.get(OpenListExecution, run.openlist_execution_id), "openlist")
    return run_to_dict(run, upload=upload, openlist=openlist)


def read_run_logs(run_id: int, offset: int = 0, limit: int = 200) -> dict[str, Any]:
    """读取一轮的日志文件（按行切片），返回 ``{total, lines}``。"""
    path = Path(settings.automation_log_dir) / f"automation_run_{run_id}.log"
    if not path.is_file():
        return {"total": 0, "lines": []}
    try:
        raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:  # pragma: no cover
        return {"total": 0, "lines": []}
    total = len(raw_lines)
    lines = []
    for index, text in enumerate(raw_lines[offset : offset + limit], start=offset):
        level = "info"
        message = text
        if text.startswith("[") and "] [" in text:
            stage = text.find("] [")
            level = text[stage + 3 : text.find("]", stage + 3)].strip().lower()
            message = text[text.find("]", stage + 3) + 1 :].strip()
        elif text.startswith("["):
            message = text[text.find("]") + 1 :].strip()
        lines.append({"index": index, "level": level, "message": message})
    return {"total": total, "lines": lines}


def active_tasks() -> list[dict[str, Any]]:
    """当前进程内运行中的自动化任务（运行态快照）。"""
    result: list[dict[str, Any]] = []
    for task_id in sorted(registry.RUNNING):
        if not registry.is_running(task_id):
            continue
        state = registry.get_runtime(task_id)
        result.append(
            {
                "task_id": task_id,
                "phase": state.get("phase"),
                "run_id": state.get("run_id"),
                "round_no": state.get("round_no"),
                "next_round_at": state.get("next_round_at"),
                "log_path": state.get("log_path"),
                "started_time": state.get("started_time"),
            }
        )
    return result


async def reset_fingerprint(db: AsyncSession, task_id: int) -> dict[str, Any]:
    """重置本地扫描指纹：下一轮无论文件是否变化都会重新触发。"""
    task = await get_task(db, task_id)
    task.scan_fingerprint = None
    task.scan_time = None
    await db.commit()
    return await get_task_detail(db, task_id)
