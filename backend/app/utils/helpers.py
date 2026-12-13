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
