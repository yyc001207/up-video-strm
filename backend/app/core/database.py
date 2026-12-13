"""SQLite 异步数据库：启动时自动建表 + 种子数据（本地部署，无需 Alembic 迁移）。"""

import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from app.core.beijing import beijing_now
from app.core.settings import settings

# 确保 SQLite 文件所在目录存在
_db_path = Path(settings.sqlite_path)
_db_path.parent.mkdir(parents=True, exist_ok=True)

DATABASE_URL = f"sqlite+aiosqlite:///{settings.sqlite_path}"
engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()

logger = logging.getLogger("up-video-strm")

# 功能已移除、但旧库仍残留的列：旧库中部分列是 NOT NULL（如 strip_series），
# 新代码不再写入会让插入失败，因此启动时清理旧列，保证升级用户可继续新增记录。
_OBSOLETE_COLUMNS: dict[str, tuple[str, ...]] = {
    "open_list_execution": ("strip_series", "server_name"),
    "open_list_config": ("log_to_db",),
    "open_list_server": ("name",),
}

# SQLite 3.35+ 才支持 ALTER TABLE ... DROP COLUMN。
_SQLITE_DROP_COLUMN_MIN_VERSION = (3, 35, 0)


def obsolete_column_statements(existing_columns: dict[str, set[str]]) -> list[str]:
    """按现有列集合生成清理旧列的 ALTER 语句（纯函数，便于单元测试）。"""
    return [
        f"ALTER TABLE {table} DROP COLUMN {column}"
        for table, columns in _OBSOLETE_COLUMNS.items()
        for column in columns
        if column in existing_columns.get(table, set())
    ]


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def _ensure_config_columns() -> None:
    """轻量列级迁移：create_all 不会为已存在的表补列，这里用 PRAGMA 检查后 ALTER 补齐新字段。

    SQLite 支持 ADD COLUMN，追加可空列即可；新库由 create_all 直接建好，此函数自动跳过。
    """
    new_columns = {
        "process_path_prefix": "VARCHAR(128)",
        "output_dir_prefix": "VARCHAR(128)",
        "output_root": "VARCHAR(512)",
    }
    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info(open_list_config)"))
        existing = {row[1] for row in result}
        for column, ddl in new_columns.items():
            if column not in existing:
                await conn.execute(text(f"ALTER TABLE open_list_config ADD COLUMN {column} {ddl}"))


async def _ensure_execution_columns() -> None:
    """执行记录表补齐目录执行快照列（create_all 对已存在表不生效，需 ALTER）。"""
    new_columns = {
        "process_path": "VARCHAR(512)",
        "output_dir": "VARCHAR(512)",
    }
    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info(open_list_execution)"))
        existing = {row[1] for row in result}
        for column, ddl in new_columns.items():
            if column not in existing:
                await conn.execute(text(f"ALTER TABLE open_list_execution ADD COLUMN {column} {ddl}"))


async def _ensure_task_columns() -> None:
    """任务表补齐服务器关联列（强关联服务器）。"""
    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info(open_list_task)"))
        existing = {row[1] for row in result}
        if "server_id" not in existing:
            await conn.execute(text("ALTER TABLE open_list_task ADD COLUMN server_id INTEGER"))


# 任务表新增「任务状态」列（启用/停用）：与执行状态互相独立，旧任务默认启用
_TASK_STATUS_COLUMNS: dict[str, str] = {
    "open_list_task": "BOOLEAN NOT NULL DEFAULT 1",
    "upload_task": "BOOLEAN NOT NULL DEFAULT 1",
    "automation_task": "BOOLEAN NOT NULL DEFAULT 1",
}


def task_status_statements(existing_columns: dict[str, set[str]]) -> list[str]:
    """按现有列集合生成「任务状态」列迁移语句（纯函数，便于单元测试）。

    - 缺列：``ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1``，SQLite 会用默认值
      回填全部旧行，因此升级前的任务一律为「启用」；
    - 已有列但历史值为 NULL（早期手工改表或中断升级）：回填为 1，旧数据同样按启用处理；
      已明确停用（0）的任务不会被改写，保证重启不会把停用的任务重新启用。
    """
    statements: list[str] = []
    for table, ddl in _TASK_STATUS_COLUMNS.items():
        if "is_active" in existing_columns.get(table, set()):
            statements.append(f"UPDATE {table} SET is_active = 1 WHERE is_active IS NULL")
        else:
            statements.append(f"ALTER TABLE {table} ADD COLUMN is_active {ddl}")
    return statements


async def _ensure_task_status_columns() -> None:
    """任务表补齐「任务状态」列并回填旧数据（旧数据一律按启用处理）。

    新库由 create_all 直接建好，此函数只会生成空操作之外的回填语句（幂等）。
    """
    async with engine.begin() as conn:
        existing_columns: dict[str, set[str]] = {}
        for table in _TASK_STATUS_COLUMNS:
            rows = await conn.execute(text(f"PRAGMA table_info({table})"))
            existing_columns[table] = {row[1] for row in rows}
        for statement in task_status_statements(existing_columns):
            await conn.execute(text(statement))


async def _drop_obsolete_columns() -> None:
    """清理旧库中已废弃的列（功能已移除但仍残留）。

    旧库的 ``open_list_execution.strip_series``、``open_list_config.log_to_db``
    等列带 NOT NULL 约束且新代码不再写入，不清理会导致新增执行/配置记录时报
    ``NOT NULL constraint failed``。新库由 create_all 直接建出干净结构，此函数自动跳过。
    """
    async with engine.begin() as conn:
        version_text = (await conn.execute(text("select sqlite_version()"))).scalar() or "0.0.0"
        version = tuple(int(part) for part in version_text.split(".")[:3])
        if version < _SQLITE_DROP_COLUMN_MIN_VERSION:
            logger.warning(
                "SQLite %s 不支持 DROP COLUMN，跳过旧列清理（升级用户可能无法新增记录）",
                version_text,
            )
            return
        existing_columns: dict[str, set[str]] = {}
        for table in _OBSOLETE_COLUMNS:
            rows = await conn.execute(text(f"PRAGMA table_info({table})"))
            existing_columns[table] = {row[1] for row in rows}
        statements = obsolete_column_statements(existing_columns)
        for statement in statements:
            await conn.execute(text(statement))
        if statements:
            logger.info("已清理旧库废弃列：%s", len(statements))


async def _ensure_upload_columns() -> None:
    """上传管理表补齐新列（create_all 对已存在表不生效，需 ALTER）。

    集数列属历史补丁；v5.0.0 新增 4 列：任务/执行绑定 OpenList 服务器、
    文件记录保留相对目录与远端完整路径。
    """
    migrations = {
        "upload_rename_rule": {"episode_pattern": "VARCHAR(256)"},
        "upload_execution": {"episode_pattern": "VARCHAR(256)", "server_id": "INTEGER"},
        "upload_task": {"server_id": "INTEGER"},
        "upload_file_record": {
            "relative_dir": "VARCHAR(1024) NOT NULL DEFAULT ''",
            "remote_path": "VARCHAR(1024)",
        },
    }
    async with engine.begin() as conn:
        for table, new_columns in migrations.items():
            result = await conn.execute(text(f"PRAGMA table_info({table})"))
            existing = {row[1] for row in result}
            for column, ddl in new_columns.items():
                if column not in existing:
                    await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))


# 执行表新增列：错误字段（自动化模块失败分级）+ 触发来源（历史筛选/展示）
_EXECUTION_EXTRA_COLUMNS: dict[str, dict[str, str]] = {
    "open_list_execution": {
        "error_code": "VARCHAR(32)",
        "error_message": "VARCHAR(512)",
        "trigger_source": "VARCHAR(16) NOT NULL DEFAULT 'manual'",
        "trigger_ref": "VARCHAR(64)",
        "trigger_name": "VARCHAR(128)",
    },
    "upload_execution": {
        "error_code": "VARCHAR(32)",
        "error_message": "VARCHAR(512)",
        "trigger_source": "VARCHAR(16) NOT NULL DEFAULT 'manual'",
        "trigger_ref": "VARCHAR(64)",
        "trigger_name": "VARCHAR(128)",
    },
}

# 执行表新增索引（旧库升级时补建）
_EXECUTION_EXTRA_INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_openlist_execution_trigger_source "
    "ON open_list_execution (trigger_source)",
    "CREATE INDEX IF NOT EXISTS idx_upload_execution_trigger_source "
    "ON upload_execution (trigger_source)",
)


async def _ensure_execution_runtime_columns() -> None:
    """执行表补齐错误字段与触发来源列（旧库升级）。"""
    async with engine.begin() as conn:
        for table, new_columns in _EXECUTION_EXTRA_COLUMNS.items():
            result = await conn.execute(text(f"PRAGMA table_info({table})"))
            existing = {row[1] for row in result}
            for column, ddl in new_columns.items():
                if column not in existing:
                    await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        for statement in _EXECUTION_EXTRA_INDEXES:
            await conn.execute(text(statement))


async def _ensure_config_remote_prefix_column() -> None:
    """全局配置补齐 OpenList 远程目录前缀列（旧库升级）。"""
    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info(open_list_config)"))
        existing = {row[1] for row in result}
        if "openlist_remote_prefix" not in existing:
            await conn.execute(
                text("ALTER TABLE open_list_config ADD COLUMN openlist_remote_prefix VARCHAR(256) DEFAULT ''")
            )


# 进程重启时需要被标记为失败的执行表（含未来的 automation_run）
_RUNNING_STATUS_TABLES: tuple[str, ...] = (
    "open_list_execution",
    "upload_execution",
    "automation_run",
)


#: v5.0.0 下线 123 云盘直传后不再使用的表（凭据与 Token 缓存，一次性销毁）
_DROPPED_TABLES: tuple[str, ...] = ("upload_platform_config",)


async def _drop_removed_tables() -> None:
    """删除已下线功能的表（幂等）。

    这是升级过程中唯一的数据销毁动作：``upload_platform_config`` 只存失效的
    clientID/clientSecret 与缓存 Token，回退 4.21.0 需还原数据库备份。
    """
    async with engine.begin() as conn:
        for table in _DROPPED_TABLES:
            await conn.execute(text(f"DROP TABLE IF EXISTS {table}"))


def stale_running_statements(tables: set[str], finished_time: str) -> list[str]:
    """生成「进程重启中断」清理语句（纯函数，便于单元测试）。"""
    statements: list[str] = []
    for table in _RUNNING_STATUS_TABLES:
        if table not in tables:
            continue
        statements.append(
            f"UPDATE {table} SET status='fail', error_code='PROCESS_RESTART', "
            f"error_message='进程重启中断', finished_time='{finished_time}' "
            f"WHERE status='running'"
        )
    return statements


async def _reset_stale_running_executions() -> None:
    """启动清理：把上次进程遗留的 running 执行标记失败（error_code=PROCESS_RESTART）。"""
    async with engine.begin() as conn:
        rows = await conn.execute(text("select name from sqlite_master where type='table'"))
        tables = {row[0] for row in rows}
        statements = stale_running_statements(tables, beijing_now().strftime("%Y-%m-%d %H:%M:%S"))
        changed = 0
        for statement in statements:
            result = await conn.execute(text(statement))
            changed += int(result.rowcount or 0)
        if statements:
            logger.info("已清理重启遗留 running 执行：%s 条", changed)


async def _bind_orphan_tasks_to_default_server() -> None:
    """迁移：旧任务（server_id 为空）绑定到第一个启用服务器（幂等）。"""
    from sqlalchemy import select

    from app.core.models import OpenListServer, OpenListTask

    async with AsyncSessionLocal() as db:
        server = await db.scalar(
            select(OpenListServer)
            .where(OpenListServer.is_deleted == False)  # noqa: E712
            .order_by(OpenListServer.id)
            .limit(1)
        )
        if server is None:
            return
        result = await db.execute(
            select(OpenListTask).where(
                OpenListTask.server_id.is_(None),
                OpenListTask.is_deleted == False,  # noqa: E712
            )
        )
        tasks = list(result.scalars())
        if not tasks:
            return
        for task in tasks:
            task.server_id = server.id
        await db.commit()


async def _purge_legacy_upload_config() -> None:
    """v5.1.0：单服务器改造，升级时直接删除 123 云盘时期的旧配置（幂等）。

    不再提供「待重新配置」流程，以下数据一律清理：

    - 上传任务：``server_id`` 为空，或绑定的服务器已不存在/已删除；
    - 上传执行记录：``server_id`` 为空（123 云盘时期），或所属任务已被清理；
    - 绑定在待清理上传任务上的自动化任务及其运行记录。

    删除顺序遵循外键依赖：文件明细 → 执行记录 → 运行记录 → 自动化任务 → 上传任务。
    """
    legacy_task = (
        "SELECT id FROM upload_task WHERE server_id IS NULL "
        "OR server_id NOT IN (SELECT id FROM open_list_server WHERE is_deleted = 0)"
    )
    statements = [
        f"DELETE FROM upload_file_record WHERE execution_id IN "
        f"(SELECT id FROM upload_execution WHERE server_id IS NULL OR task_id IN ({legacy_task}))",
        f"DELETE FROM upload_execution WHERE server_id IS NULL OR task_id IN ({legacy_task})",
        f"DELETE FROM automation_run WHERE task_id IN "
        f"(SELECT id FROM automation_task WHERE upload_task_id IN ({legacy_task}))",
        f"DELETE FROM automation_task WHERE upload_task_id IN ({legacy_task})",
        f"DELETE FROM upload_task WHERE id IN ({legacy_task})",
    ]
    async with engine.begin() as conn:
        for statement in statements:
            await conn.execute(text(statement))


async def init_db() -> None:
    """建表、轻量迁移、清理旧配置并写入默认 OpenList 全局配置（幂等）。"""
    from app.core import models  # noqa: F401   # 注册全部模型到 Base
    from app.business.openlist.service import seed_default_openlist_config
    from app.business.uploader.service import seed_default_rename_rule

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _ensure_config_columns()
    await _ensure_config_remote_prefix_column()
    await _ensure_execution_columns()
    await _ensure_task_columns()
    await _ensure_upload_columns()
    await _ensure_execution_runtime_columns()
    await _ensure_task_status_columns()
    await _drop_obsolete_columns()
    await _drop_removed_tables()
    await _purge_legacy_upload_config()
    await _reset_stale_running_executions()
    async with AsyncSessionLocal() as session:
        await seed_default_openlist_config(session)
        await seed_default_rename_rule(session)
    await _bind_orphan_tasks_to_default_server()
