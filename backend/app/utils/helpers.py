"""通用工具函数。"""

import re
from typing import Optional

_WINDOWS_UNSAFE = re.compile(r'[\\/:*?"<>|\r\n\t]')


def normalize_sort(
    sort: Optional[str],
    order: Optional[str],
    allowed: tuple[str, ...],
    default: str,
) -> tuple[str, bool]:
    """校验列表排序参数，非法值回落到默认值。

    @param sort 前端传入的排序字段
    @param order 前端传入的排序方向（asc / desc）
    @param allowed 允许排序的字段白名单
    @param default 字段非法或缺失时使用的默认字段
    @return ``(字段, 是否倒序)``；方向缺失或非法时按倒序处理（列表默认新在前）
    """
    field = (sort or "").strip() or default
    if field not in allowed:
        field = default
    return field, (order or "").strip().lower() != "asc"


def derive_run_state(latest_status: Optional[str]) -> str:
    """任务运行状态（任务层派生值）：running 运行中 / idle 空闲 / never 未执行。

    @param latest_status 最近一次执行的 ``status``（没有执行记录时传 None）
    @return ``running`` / ``idle`` / ``never``
    """
    if latest_status is None:
        return "never"
    return "running" if latest_status == "running" else "idle"


def split_status_params(status: Optional[str], run_status: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """兼容旧参数：``status=running|none`` 曾用于表达运行状态，现拆到 ``run_status``。

    @return (执行结果筛选值, 运行状态筛选值)，两者均为 None 表示不筛
    """
    result = (status or "").strip().lower() or None
    state = (run_status or "").strip().lower() or None
    if result in ("running", "none", "never"):
        state = state or ("running" if result == "running" else "never")
        result = None
    return result, state


def task_status_filter(column, task_status: Optional[str]):
    """任务状态筛选条件：enabled 启用 / disabled 停用 / all 或空值不筛选。

    @param column 任务表的 ``is_active`` 列
    @param task_status 前端传入的任务状态（缺省按「启用」处理，与页面默认查询一致）
    @return SQLAlchemy 筛选条件（``all`` 时返回 None）
    """
    value = (task_status or "enabled").strip().lower()
    if value in ("all", ""):
        return None
    if value == "disabled":
        return column == False  # noqa: E712 - SQLAlchemy 需要显式比较
    return column == True  # noqa: E712


def sanitize_filename(name: str) -> str:
    """清洗文件名/路径段：移除文件系统非法字符与首尾空白/点。

    仅按段清洗，保留 ``/`` 路径分隔符（调用方在拆分后再拼接）。
    空结果返回 ``_``，避免产生空段。
    """
    cleaned = _WINDOWS_UNSAFE.sub("", str(name))
    cleaned = cleaned.strip().strip(".")
    return cleaned or "_"
