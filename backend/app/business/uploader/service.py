"""上传管理业务逻辑：重命名规则、上传任务（单服务器 + 远端目录，名称由目录派生）与执行记录。"""

from __future__ import annotations

import asyncio
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.beijing import beijing_now
from app.business import execution_registry
from app.business.automation import refs
from app.business.uploader import rename_engine
from app.business.uploader import paths as upload_paths
from app.business.uploader.rename_engine import DEFAULT_TEMPLATE
from app.business.uploader.schema import (
    UploadExecutionBatchCreate,
    UploadExecutionCreate,
    UploadRenamePreviewRequest,
    UploadRenameRuleCreate,
    UploadRenameRuleUpdate,
    UploadTaskCreate,
    UploadTaskUpdate,
)
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.models.openlist.server import OpenListServer
from app.core.models.uploader import (
    UploadExecution,
    UploadFileRecord,
    UploadRenameRule,
    UploadTask,
)
from app.core.settings import settings
from app.utils.helpers import (
    derive_run_state,
    normalize_sort,
    split_status_params,
    task_status_filter,
)

# ---------------------------------------------------------------------------
# 重命名规则
# ---------------------------------------------------------------------------


def _rule_to_dict(rule: UploadRenameRule) -> dict:
    return {
        "id": rule.id,
        "name": rule.name,
        "template": rule.template,
        "episode_pattern": rule.episode_pattern,
        "created_time": rule.created_time,
        "updated_time": rule.updated_time,
    }


async def seed_default_rename_rule(db: AsyncSession) -> None:
    """初始化时保证至少存在一条默认重命名规则。"""
    exists = await db.scalar(select(UploadRenameRule.id).limit(1))
    if exists is not None:
        return
    db.add(UploadRenameRule(name="默认 SxxExx", template=DEFAULT_TEMPLATE))
    await db.commit()


async def list_rename_rules(db: AsyncSession) -> list[dict]:
    rules = (await db.scalars(select(UploadRenameRule).order_by(UploadRenameRule.id))).all()
    return [_rule_to_dict(rule) for rule in rules]


async def _get_rule(db: AsyncSession, rule_id: int) -> UploadRenameRule:
    rule = await db.get(UploadRenameRule, rule_id)
    if rule is None:
        raise BadRequestException("重命名规则不存在")
    return rule


async def create_rename_rule(db: AsyncSession, data: UploadRenameRuleCreate) -> dict:
    try:
        template = rename_engine.validate_template(data.template or DEFAULT_TEMPLATE)
        episode_pattern = rename_engine.validate_episode_pattern(data.episode_pattern)
    except rename_engine.RenameError as exc:
        raise BadRequestException(str(exc)) from exc
    rule = UploadRenameRule(name=data.name.strip(), template=template, episode_pattern=episode_pattern)
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return _rule_to_dict(rule)


async def update_rename_rule(db: AsyncSession, rule_id: int, data: UploadRenameRuleUpdate) -> dict:
    rule = await _get_rule(db, rule_id)
    if data.name is not None:
        rule.name = data.name.strip()
    if data.template is not None:
        try:
            rule.template = rename_engine.validate_template(data.template)
        except rename_engine.RenameError as exc:
            raise BadRequestException(str(exc)) from exc
    if data.episode_pattern is not None:
        try:
            rule.episode_pattern = rename_engine.validate_episode_pattern(data.episode_pattern)
        except rename_engine.RenameError as exc:
            raise BadRequestException(str(exc)) from exc
    await db.commit()
    await db.refresh(rule)
    return _rule_to_dict(rule)


async def delete_rename_rule(db: AsyncSession, rule_id: int) -> dict:
    rule = await _get_rule(db, rule_id)
    used = await db.scalar(select(UploadTask.id).where(UploadTask.rename_rule_id == rule_id).limit(1))
    if used is not None:
        raise BadRequestException("该规则正被上传任务使用，无法删除")
    await db.delete(rule)
    await db.commit()
    return {"id": rule_id}


async def batch_delete_rename_rules(db: AsyncSession, ids: list[int]) -> dict:
    """批量删除重命名规则；任一规则仍被上传任务引用时整体拒绝。"""
    rules = (await db.scalars(select(UploadRenameRule).where(UploadRenameRule.id.in_(ids)))).all()
    if not rules:
        raise BadRequestException("未找到要删除的重命名规则")
    used_ids = set(
        (
            await db.scalars(
                select(UploadTask.rename_rule_id).where(
                    UploadTask.rename_rule_id.in_([rule.id for rule in rules])
                )
            )
        ).all()
    )
    conflicts = [rule.name for rule in rules if rule.id in used_ids]
    if conflicts:
        raise BadRequestException(f"规则「{'、'.join(conflicts)}」正被上传任务使用，无法删除")
    for rule in rules:
        await db.delete(rule)
    await db.commit()
    return {"deleted": len(rules)}


async def _resolve_rename_config(
    db: AsyncSession,
    rename_rule_id: Optional[int],
    template: Optional[str],
    episode_pattern: Optional[str] = None,
) -> tuple[str, Optional[str]]:
    """预览/执行时确定模板与集数正则：显式值 > 规则 > 默认。"""
    rule: Optional[UploadRenameRule] = None
    if template is None and rename_rule_id is not None:
        rule = await _get_rule(db, rename_rule_id)
    try:
        resolved_template = rename_engine.validate_template(
            template or (rule.template if rule is not None else DEFAULT_TEMPLATE)
        )
        if episode_pattern is not None:
            resolved_pattern = rename_engine.validate_episode_pattern(episode_pattern)
        elif rule is not None:
            resolved_pattern = rule.episode_pattern
        else:
            resolved_pattern = None
    except rename_engine.RenameError as exc:
        raise BadRequestException(str(exc)) from exc
    return resolved_template, resolved_pattern


async def preview_rename(db: AsyncSession, data: UploadRenamePreviewRequest) -> dict:
    """按任务参数预览单个文件的重命名结果（不落库）。"""
    template, episode_pattern = await _resolve_rename_config(
        db, data.rename_rule_id, data.template, data.episode_pattern
    )
    try:
        plan = rename_engine.plan_rename(
            data.filename,
            season=data.season,
            start_episode=data.start_episode,
            template=template,
            episode_pattern=episode_pattern,
        )
    except rename_engine.RenameError as exc:
        return {"matched": False, "message": str(exc), "source_name": data.filename}
    return {
        "matched": True,
        "message": "匹配成功",
        "source_name": plan.source_name,
        "output_name": plan.output_name,
        "absolute_episode": plan.absolute_episode,
        "season": plan.season,
        "episode": plan.episode,
    }


# ---------------------------------------------------------------------------
# 上传任务
# ---------------------------------------------------------------------------


def _task_to_dict(
    task: UploadTask,
    rule_name: Optional[str] = None,
    server_name: Optional[str] = None,
) -> dict:
    return {
        "id": task.id,
        "name": task.name,
        "local_dir": task.local_dir,
        "remote_dir": task.remote_dir,
        "server_id": task.server_id,
        "server_name": server_name,
        "season": task.season,
        "start_episode": task.start_episode,
        "rename_rule_id": task.rename_rule_id,
        "rename_rule_name": rule_name,
        "is_active": bool(task.is_active),
        "created_time": task.created_time,
        "updated_time": task.updated_time,
    }


def _validate_local_dir(local_dir: str) -> str:
    path = Path(local_dir.strip()).expanduser()
    if not path.is_dir():
        raise BadRequestException(f"本地目录不存在或不是文件夹：{path}")
    return str(path)


def _normalize_remote_dir(remote_dir: str) -> str:
    """目标目录规范化与校验（实现见 ``paths.normalize_remote_dir``）。"""
    return upload_paths.normalize_remote_dir(remote_dir)


async def _resolve_task_server(db: AsyncSession, server_id: Optional[int], *, auto_bind: bool) -> Optional[int]:
    """校验并解析任务要绑定的服务器；``auto_bind`` 时仅在「唯一启用服务器」场景自动绑定。"""
    if server_id is not None:
        server = await db.get(OpenListServer, server_id)
        if server is None or server.is_deleted or not server.is_active:
            raise BadRequestException("所选 OpenList 服务器不存在或已停用，请刷新后重新选择")
        return server.id
    if not auto_bind:
        return None
    servers = (
        await db.scalars(
            select(OpenListServer).where(
                OpenListServer.is_deleted == False,  # noqa: E712
                OpenListServer.is_active == True,  # noqa: E712
            )
        )
    ).all()
    return servers[0].id if len(servers) == 1 else None


async def _validate_rule(db: AsyncSession, rule_id: Optional[int]) -> None:
    if rule_id is None:
        return
    await _get_rule(db, rule_id)


async def list_upload_tasks(
    db: AsyncSession,
    keyword: Optional[str] = None,
    task_status: Optional[str] = None,
    status: Optional[str] = None,
    run_status: Optional[str] = None,
    sort: Optional[str] = None,
    order: Optional[str] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
) -> tuple[list[dict], int]:
    """上传任务列表：关键字 / 任务状态 / 执行结果筛选、排序与分页全部在服务端完成。

    ``task_status`` 为任务状态（启用 / 停用），缺省只返回启用任务；
    ``status`` 按最近一次执行结果筛选（``running`` / ``success`` / ``fail`` / ``cancelled``，
    ``none`` 表示从未执行）；
    ``page`` 为空时返回全部（供开始执行页的勾选列表复用）。
    """
    sort_field, desc = normalize_sort(sort, order, ("created_time", "name", "id"), "created_time")
    stmt = (
        select(UploadTask, UploadRenameRule.name, OpenListServer.server_url)
        .outerjoin(UploadRenameRule, UploadRenameRule.id == UploadTask.rename_rule_id)
        .outerjoin(OpenListServer, OpenListServer.id == UploadTask.server_id)
    )
    active_clause = task_status_filter(UploadTask.is_active, task_status)
    if active_clause is not None:
        stmt = stmt.where(active_clause)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                UploadTask.name.like(like),
                UploadTask.local_dir.like(like),
                UploadTask.remote_dir.like(like),
            )
        )
    result_filter, state_filter = split_status_params(status, run_status)
    if result_filter or state_filter:
        # 最近一次执行（按 id 倒序取第一条）的状态
        latest_status = (
            select(UploadExecution.status)
            .where(
                UploadExecution.task_id == UploadTask.id,
                UploadExecution.is_deleted == False,  # noqa: E712
            )
            .order_by(UploadExecution.id.desc())
            .limit(1)
            .correlate(UploadTask)
            .scalar_subquery()
        )
        if result_filter:
            stmt = stmt.where(latest_status == result_filter)
        if state_filter == "running":
            stmt = stmt.where(latest_status == "running")
        elif state_filter == "never":
            stmt = stmt.where(latest_status.is_(None))
        elif state_filter == "idle":
            stmt = stmt.where(latest_status.is_not(None), latest_status != "running")
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    if sort_field == "name":
        stmt = stmt.order_by(UploadTask.name.desc() if desc else UploadTask.name.asc())
        stmt = stmt.order_by(UploadTask.id.desc() if desc else UploadTask.id.asc())
    elif sort_field == "id":
        stmt = stmt.order_by(UploadTask.id.desc() if desc else UploadTask.id.asc())
    else:
        stmt = stmt.order_by(UploadTask.created_time.desc() if desc else UploadTask.created_time.asc())
        stmt = stmt.order_by(UploadTask.id.desc() if desc else UploadTask.id.asc())
    if page is not None:
        size = page_size or 20
        stmt = stmt.offset((page - 1) * size).limit(size)
    rows = (await db.execute(stmt)).all()
    items = [_task_to_dict(task, rule_name, server_url) for task, rule_name, server_url in rows]
    latest = await _latest_executions(db, [item["id"] for item in items])
    for item in items:
        execution = latest.get(item["id"])
        item["last_execution"] = execution_to_dict(execution) if execution else None
        latest_status = execution.status if execution else None
        item["run_state"] = derive_run_state(latest_status)
        item["last_result"] = latest_status if latest_status and latest_status != "running" else None
    return items, total


async def _latest_executions(
    db: AsyncSession, task_ids: list[int]
) -> dict[int, UploadExecution]:
    """批量取每个任务最近一次执行（按 id 最大），供任务列表展示执行结果。"""
    if not task_ids:
        return {}
    id_rows = await db.execute(
        select(func.max(UploadExecution.id))
        .where(
            UploadExecution.task_id.in_(task_ids),
            UploadExecution.is_deleted == False,  # noqa: E712
        )
        .group_by(UploadExecution.task_id)
    )
    last_ids = [row[0] for row in id_rows if row[0] is not None]
    if not last_ids:
        return {}
    result = await db.execute(select(UploadExecution).where(UploadExecution.id.in_(last_ids)))
    return {execution.task_id: execution for execution in result.scalars()}


async def get_upload_task(db: AsyncSession, task_id: int) -> dict:
    task = await db.get(UploadTask, task_id)
    if task is None:
        raise BadRequestException("上传任务不存在")
    rule_name = None
    if task.rename_rule_id is not None:
        rule = await db.get(UploadRenameRule, task.rename_rule_id)
        rule_name = rule.name if rule else None
    server_url = None
    if task.server_id is not None:
        server = await db.get(OpenListServer, task.server_id)
        server_url = server.server_url if server and not server.is_deleted else None
    return _task_to_dict(task, rule_name, server_url)


async def create_upload_task(db: AsyncSession, data: UploadTaskCreate) -> dict:
    await _validate_rule(db, data.rename_rule_id)
    remote_dir = _normalize_remote_dir(data.remote_dir)
    # 名称留空时按 STRM 任务命名规则由远端目录派生（前端已不提供名称输入）
    name = (data.name or "").strip() or upload_paths.derive_task_name(remote_dir)
    server_id = await _resolve_task_server(db, data.server_id, auto_bind=True)
    if server_id is None:
        raise BadRequestException(
            "未能确定 OpenList 服务器：单服务器项目要求「连接与格式」中只有一台启用的服务器"
        )
    task = UploadTask(
        name=name,
        local_dir=_validate_local_dir(data.local_dir),
        remote_dir=remote_dir,
        server_id=server_id,
        season=data.season,
        start_episode=data.start_episode,
        rename_rule_id=data.rename_rule_id,
        is_active=data.is_active,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return await get_upload_task(db, task.id)


async def update_upload_task(db: AsyncSession, task_id: int, data: UploadTaskUpdate) -> dict:
    task = await db.get(UploadTask, task_id)
    if task is None:
        raise BadRequestException("上传任务不存在")
    if data.server_id is not None:
        task.server_id = await _resolve_task_server(db, data.server_id, auto_bind=False)
    if data.rename_rule_id is not None:
        await _validate_rule(db, data.rename_rule_id)
        task.rename_rule_id = data.rename_rule_id
    if data.name is not None:
        task.name = data.name.strip()
    if data.local_dir is not None:
        task.local_dir = _validate_local_dir(data.local_dir)
    if data.remote_dir is not None:
        task.remote_dir = _normalize_remote_dir(data.remote_dir)
        if data.name is None:
            # 改了目标目录且未显式给名：名称跟随目录派生，保持「名称由目录决定」
            task.name = upload_paths.derive_task_name(task.remote_dir) or task.name
    if data.season is not None:
        task.season = data.season
    if data.start_episode is not None:
        task.start_episode = data.start_episode
    if data.is_active is not None:
        task.is_active = data.is_active
    await db.commit()
    await db.refresh(task)
    return await get_upload_task(db, task_id)


async def delete_upload_task(db: AsyncSession, task_id: int) -> dict:
    task = await db.get(UploadTask, task_id)
    if task is None:
        raise BadRequestException("上传任务不存在")
    # 阶段⓿-6：被自动化任务绑定时拒绝删除
    await refs.assert_upload_task_not_referenced(db, task_id)
    await db.delete(task)
    await db.commit()
    return {"id": task_id}


async def batch_delete_upload_tasks(db: AsyncSession, ids: list[int]) -> dict:
    """批量删除上传任务（任务的历史执行记录与文件明细随级联删除）。"""
    tasks = (await db.scalars(select(UploadTask).where(UploadTask.id.in_(ids)))).all()
    if not tasks:
        raise BadRequestException("未找到要删除的上传任务")
    # 阶段⓿-6：任一任务被自动化任务绑定时整体拒绝
    for task_id in ids:
        await refs.assert_upload_task_not_referenced(db, task_id)
    for task in tasks:
        await db.delete(task)
    await db.commit()
    return {"deleted": len(tasks)}


# ---------------------------------------------------------------------------
# 执行记录（单任务 / 批量创建 → 连 WS 后启动 → 取消 → 列表/详情）
# ---------------------------------------------------------------------------


def execution_to_dict(execution: UploadExecution) -> dict:
    return {
        "id": execution.id,
        "task_id": execution.task_id,
        "task_name": execution.task_name,
        "local_dir": execution.local_dir,
        "remote_dir": execution.remote_dir,
        "server_id": execution.server_id,
        "season": execution.season,
        "start_episode": execution.start_episode,
        "rename_rule_id": execution.rename_rule_id,
        "template": execution.template,
        "episode_pattern": execution.episode_pattern,
        "conflict_policy": execution.conflict_policy,
        "concurrency": execution.concurrency,
        "retry_times": execution.retry_times,
        "dry_run": execution.dry_run,
        "status": execution.status,
        "file_total": execution.file_total,
        "file_success": execution.file_success,
        "file_skipped": execution.file_skipped,
        "file_failed": execution.file_failed,
        "bytes_uploaded": execution.bytes_uploaded,
        "duration_seconds": execution.duration_seconds,
        "log_path": execution.log_path,
        "error_code": execution.error_code,
        "error_message": execution.error_message,
        "trigger_source": execution.trigger_source,
        "trigger_ref": execution.trigger_ref,
        "trigger_name": execution.trigger_name,
        "started_time": execution.started_time,
        "finished_time": execution.finished_time,
        "created_time": execution.created_time,
    }


def _record_to_dict(record: UploadFileRecord) -> dict:
    return {
        "id": record.id,
        "execution_id": record.execution_id,
        "local_path": record.local_path,
        "remote_name": record.remote_name,
        "relative_dir": record.relative_dir,
        "remote_path": record.remote_path,
        "size": record.size,
        "md5": record.md5,
        "status": record.status,
        "phase": record.phase,
        "reason": record.reason,
        "remote_file_id": record.remote_file_id,
        "replaced_file_id": record.replaced_file_id,
        "created_time": record.created_time,
        "updated_time": record.updated_time,
    }


async def _get_execution(db: AsyncSession, execution_id: int) -> UploadExecution:
    execution = await db.get(UploadExecution, execution_id)
    if execution is None or execution.is_deleted:
        raise NotFoundException("执行记录不存在")
    return execution


async def _resolve_task_rename(db: AsyncSession, task: UploadTask) -> tuple[str, Optional[str]]:
    """执行创建时固化命名模板与集数正则：规则 > 默认。"""
    if task.rename_rule_id is not None:
        rule = await db.get(UploadRenameRule, task.rename_rule_id)
        if rule is not None:
            return rule.template, rule.episode_pattern
    return DEFAULT_TEMPLATE, None


def _task_disabled_error(task: UploadTask) -> BadRequestException:
    """停用任务统一拒绝文案：停用任务不得被调度或手动触发执行。"""
    return BadRequestException(f"任务「{task.name}」已停用，请先启用后再执行")


async def _create_execution_row(db: AsyncSession, data: UploadExecutionCreate) -> UploadExecution:
    task = await db.get(UploadTask, data.task_id)
    if task is None:
        raise BadRequestException("上传任务不存在")
    if not task.is_active:
        raise _task_disabled_error(task)
    template, episode_pattern = await _resolve_task_rename(db, task)
    execution = UploadExecution(
        task_id=task.id,
        task_name=task.name,
        local_dir=task.local_dir,
        remote_dir=task.remote_dir,
        server_id=task.server_id,
        season=task.season,
        start_episode=task.start_episode,
        rename_rule_id=task.rename_rule_id,
        template=template,
        episode_pattern=episode_pattern,
        conflict_policy=data.conflict_policy,
        concurrency=data.concurrency,
        retry_times=data.retry_times,
        dry_run=data.dry_run,
        status="running",
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    return execution


async def create_execution(db: AsyncSession, data: UploadExecutionCreate) -> dict:
    """创建执行记录（仅落库，不启动）。"""
    execution = await _create_execution_row(db, data)
    return execution_to_dict(execution)


async def batch_create_executions(db: AsyncSession, data: UploadExecutionBatchCreate) -> list[dict]:
    """批量创建执行记录（多任务共享执行参数）。

    先逐条校验任务存在且为启用状态，全部通过后才落库，避免停用 / 不存在的任务
    在批量中途失败时留下已创建的执行记录。
    """
    results: list[dict] = []
    task_ids = list(dict.fromkeys(data.task_ids))
    for task_id in task_ids:
        task = await db.get(UploadTask, task_id)
        if task is None:
            raise BadRequestException(f"上传任务不存在：{task_id}")
        if not task.is_active:
            raise _task_disabled_error(task)
    for task_id in task_ids:
        execution = await _create_execution_row(
            db,
            UploadExecutionCreate(
                task_id=task_id,
                conflict_policy=data.conflict_policy,
                concurrency=data.concurrency,
                retry_times=data.retry_times,
                dry_run=data.dry_run,
            ),
        )
        results.append(execution_to_dict(execution))
    return results


async def start_execution(
    db: AsyncSession,
    execution_id: int,
    task_id: int,
    trigger_source: str = "manual",
    trigger_ref: Optional[str] = None,
    trigger_name: Optional[str] = None,
) -> dict:
    """启动已创建的执行记录：置 started_time 后拉起后台流水线。

    只有 ``running`` 且尚未启动过的记录才能启动，防止重复点击重复启动。

    阶段⓿：
    - 入队前登记活跃执行（同任务已有活跃执行 → 400「任务正在执行」）；
    - 支持 automation 触发来源写入执行记录。
    """
    execution = await _get_execution(db, execution_id)
    if execution.task_id != task_id:
        raise BadRequestException("执行记录与任务不匹配")
    if execution.status != "running":
        raise BadRequestException("执行记录不可启动，当前状态: " + execution.status)
    if execution.started_time is not None:
        raise BadRequestException("执行记录已启动")

    # 建执行与启动之间任务可能被停用：启动前复核，停用任务不得执行
    task = await db.get(UploadTask, task_id)
    if task is not None and not task.is_active:
        raise _task_disabled_error(task)

    if not execution_registry.try_register(execution_registry.UPLOAD, execution.id, task_id):
        raise BadRequestException("任务正在执行，请等待当前执行结束")

    try:
        execution.started_time = beijing_now()
        execution.trigger_source = trigger_source or "manual"
        execution.trigger_ref = trigger_ref
        execution.trigger_name = trigger_name
        await db.commit()
        await db.refresh(execution)

        # 延迟导入，避免 service ↔ execution_engine 循环引用
        from app.business.uploader.execution_engine import run_upload

        asyncio.create_task(run_upload(execution_id=execution.id))
    except Exception:
        execution_registry.release(execution_registry.UPLOAD, execution_id)
        raise
    return execution_to_dict(execution)


async def cancel_execution(db: AsyncSession, execution_id: int) -> dict:
    execution = await _get_execution(db, execution_id)
    if execution.status != "running":
        return {"cancelled": False, "status": execution.status}
    from app.business.openlist.task_status_manager import TaskStatusManager

    TaskStatusManager.cancel(str(execution.id))
    execution.status = "cancelled"
    execution.finished_time = beijing_now()
    await db.commit()
    return {"cancelled": True, "status": "cancelled"}


async def list_executions(
    db: AsyncSession,
    task_id: Optional[int] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    order: Optional[str] = None,
) -> tuple[list[dict], int]:
    """执行记录列表：按执行时间排序（默认倒序），支持状态筛选与服务端分页。"""
    desc = (order or "").strip().lower() != "asc"
    stmt = select(UploadExecution).where(UploadExecution.is_deleted == False)  # noqa: E712
    if task_id is not None:
        stmt = stmt.where(UploadExecution.task_id == task_id)
    if status:
        stmt = stmt.where(UploadExecution.status == status)
    total = await db.scalar(select(func.count(UploadExecution.id)).where(stmt.whereclause)) or 0
    exec_time = func.coalesce(UploadExecution.started_time, UploadExecution.created_time)
    stmt = stmt.order_by(
        exec_time.desc() if desc else exec_time.asc(),
        UploadExecution.id.desc() if desc else UploadExecution.id.asc(),
    )
    result = await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))
    return [execution_to_dict(item) for item in result.scalars()], total


async def get_execution_detail(db: AsyncSession, execution_id: int) -> dict:
    execution = await _get_execution(db, execution_id)
    result = await db.execute(
        select(UploadFileRecord)
        .where(UploadFileRecord.execution_id == execution_id)
        .order_by(UploadFileRecord.id)
        .limit(500)
    )
    return {
        "execution": execution_to_dict(execution),
        "records": [_record_to_dict(record) for record in result.scalars()],
    }


async def list_file_records(
    db: AsyncSession, execution_id: int, page: int = 1, page_size: int = 20
) -> tuple[list[dict], int]:
    await _get_execution(db, execution_id)
    total = (
        await db.scalar(
            select(func.count(UploadFileRecord.id)).where(UploadFileRecord.execution_id == execution_id)
        )
        or 0
    )
    result = await db.execute(
        select(UploadFileRecord)
        .where(UploadFileRecord.execution_id == execution_id)
        .order_by(UploadFileRecord.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [_record_to_dict(item) for item in result.scalars()], total


# ---------------------------------------------------------------------------
# 历史汇总 / 按任务历史 / 失败重跑（阶段四）
# ---------------------------------------------------------------------------


async def history_summary(
    db: AsyncSession,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    run_status: Optional[str] = None,
    task_status: Optional[str] = None,
    start_time: Optional[date] = None,
    end_time: Optional[date] = None,
    sort: Optional[str] = None,
    order: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int, dict]:
    """按任务汇总历史（服务端筛选、排序与分页）。

    ``task_status`` 为任务状态筛选（缺省只看启用任务）；
    ``start_time`` / ``end_time`` 为北京时间日期，按最近一次执行时间过滤（含首尾两天）。
    返回值第三项为概览计数（任务数 / 有记录数 / 异常数）。
    """
    sort_field, desc = normalize_sort(sort, order, ("last_run", "name", "created_time"), "last_run")
    task_stmt = select(UploadTask)
    active_clause = task_status_filter(UploadTask.is_active, task_status)
    if active_clause is not None:
        task_stmt = task_stmt.where(active_clause)
    tasks = list((await db.execute(task_stmt)).scalars())

    last_id_rows = await db.execute(
        select(func.max(UploadExecution.id))
        .where(UploadExecution.is_deleted == False)  # noqa: E712
        .group_by(UploadExecution.task_id)
    )
    last_ids = [row[0] for row in last_id_rows if row[0] is not None]
    latest: dict[int, UploadExecution] = {}
    if last_ids:
        latest_result = await db.execute(select(UploadExecution).where(UploadExecution.id.in_(last_ids)))
        for execution in latest_result.scalars():
            latest[execution.task_id] = execution

    count_rows = await db.execute(
        select(UploadExecution.task_id, func.count(UploadExecution.id))
        .where(UploadExecution.is_deleted == False)  # noqa: E712
        .group_by(UploadExecution.task_id)
    )
    counts = {task_id: total for task_id, total in count_rows}

    rows: list[dict] = []
    for task in tasks:
        execution = latest.get(task.id)
        rows.append(
            {
                "task_id": task.id,
                "task_name": task.name,
                "local_dir": task.local_dir,
                "remote_dir": task.remote_dir,
                "season": task.season,
                "start_episode": task.start_episode,
                "is_active": bool(task.is_active),
                "total_executions": counts.get(task.id, 0),
                "last_execution": execution_to_dict(execution) if execution else None,
                "run_state": derive_run_state(execution.status if execution else None),
                "last_result": (
                    execution.status
                    if execution and execution.status != "running"
                    else None
                ),
                "_time": (execution.finished_time or execution.started_time or execution.created_time)
                if execution
                else None,
                "_created": task.created_time,
            }
        )

    meta = {
        "total": len(rows),
        "with_record": sum(1 for row in rows if row["last_execution"] is not None),
        "abnormal": sum(
            1
            for row in rows
            if (row["last_execution"] or {}).get("status") in ("fail", "cancelled")
        ),
    }

    if keyword:
        needle = keyword.strip().lower()
        rows = [
            row
            for row in rows
            if needle
            in f"{row['task_name']} {row['local_dir'] or ''} {row['remote_dir'] or ''}".lower()
        ]
    result_filter, state_filter = split_status_params(status, run_status)
    if result_filter and result_filter != "all":
        rows = [
            row
            for row in rows
            if (row["last_execution"] or {}).get("status") == result_filter
        ]
    if state_filter:
        rows = [row for row in rows if row.get("run_state") == state_filter]
    if start_time is not None:
        lower = datetime.combine(start_time, time.min)
        rows = [row for row in rows if row["_time"] is not None and row["_time"] >= lower]
    if end_time is not None:
        upper = datetime.combine(end_time + timedelta(days=1), time.min)
        rows = [row for row in rows if row["_time"] is not None and row["_time"] < upper]

    if sort_field == "name":
        rows.sort(key=lambda row: (row["task_name"], row["task_id"]), reverse=desc)
    elif sort_field == "created_time":
        rows.sort(
            key=lambda row: (row["_created"] is not None, row["_created"] or datetime.min, row["task_id"]),
            reverse=desc,
        )
    else:
        # 从未执行的任务统一排在末尾
        rows.sort(
            key=lambda row: (row["_time"] is not None, row["_time"] or datetime.min, row["task_id"]),
            reverse=desc,
        )

    total = len(rows)
    start = (page - 1) * page_size
    items = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in rows[start : start + page_size]
    ]
    return items, total, meta


async def history_by_task(
    db: AsyncSession,
    task_id: int,
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    order: Optional[str] = None,
) -> tuple[list[dict], int]:
    """某任务的全部执行记录（按执行时间排序，默认倒序）。"""
    await get_upload_task(db, task_id)
    return await list_executions(
        db, task_id=task_id, status=status, page=page, page_size=page_size, order=order
    )


async def retry_execution(db: AsyncSession, execution_id: int) -> dict:
    """以原执行固化的参数重新创建一条执行记录（整任务重跑，不启动）。"""
    execution = await _get_execution(db, execution_id)
    task = await db.get(UploadTask, execution.task_id)
    if task is None:
        raise NotFoundException("原任务已被删除，无法重跑")
    if not task.is_active:
        raise _task_disabled_error(task)
    if execution.server_id is None:
        # 旧版本执行（123 云盘时期）没有服务器快照，无法复现：请直接新建执行
        raise BadRequestException("该执行记录为旧版本数据（缺少服务器信息），请重新发起执行")

    new_execution = UploadExecution(
        task_id=execution.task_id,
        task_name=execution.task_name,
        local_dir=execution.local_dir,
        remote_dir=execution.remote_dir,
        server_id=execution.server_id,
        season=execution.season,
        start_episode=execution.start_episode,
        rename_rule_id=execution.rename_rule_id,
        template=execution.template,
        episode_pattern=execution.episode_pattern,
        conflict_policy=execution.conflict_policy,
        concurrency=execution.concurrency,
        retry_times=execution.retry_times,
        dry_run=False,
        status="running",
    )
    db.add(new_execution)
    await db.commit()
    await db.refresh(new_execution)
    return execution_to_dict(new_execution)


# ---------------------------------------------------------------------------
# 执行日志文件读取（与 OpenList 模块同构，文件为唯一权威源）
# ---------------------------------------------------------------------------

_LOG_LINE_RE = re.compile(r"^\[([^\]]*)\] \[([A-Z]+)\] (.*)$", re.DOTALL)


def _log_path(execution_id: int) -> Path:
    return Path(settings.upload_log_dir) / f"execution_{execution_id}.log"


def _read_log_file(execution_id: int, offset: int = 0, limit: int = 200) -> Optional[list[dict]]:
    path = _log_path(execution_id)
    try:
        if not path.is_file():
            return None
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except Exception:
        return None
    items = []
    for line in lines[offset : offset + limit]:
        match = _LOG_LINE_RE.match(line)
        if not match:
            continue
        ts, level, message = match.group(1), match.group(2).lower(), match.group(3)
        items.append({"log_level": level, "content": message, "created_time": ts or None})
    return items


def _log_file_total(execution_id: int) -> Optional[int]:
    path = _log_path(execution_id)
    try:
        if not path.is_file():
            return None
        with open(path, "r", encoding="utf-8") as f:
            return sum(1 for _ in f)
    except Exception:
        return None


async def list_execution_logs(
    db: AsyncSession, execution_id: int, page: int = 1, page_size: int = 200
) -> tuple[list[dict], int]:
    offset = (page - 1) * page_size
    file_logs = _read_log_file(execution_id, offset, page_size)
    if file_logs is not None:
        total = _log_file_total(execution_id) or 0
        return [{"id": offset + i + 1, **item} for i, item in enumerate(file_logs)], total
    return [], 0


async def get_recent_log_lines(execution_id: int, limit: int = 200) -> list[dict]:
    """WebSocket 重连时回放最近的日志帧（读日志文件末尾）。"""
    path = _log_path(execution_id)
    try:
        if path.is_file():
            with open(path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            frames = []
            for line in lines[-limit:]:
                match = _LOG_LINE_RE.match(line)
                if not match:
                    continue
                ts, level, message = match.group(1), match.group(2).lower(), match.group(3)
                frames.append({"type": "log", "level": level, "message": message, "ts": ts or None})
            return frames
    except Exception:
        pass
    return []
