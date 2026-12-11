"""上传管理：OpenList 远端路径工具（拼接、规范化、目录链）。

约定（见 docs/pending-design-and-plans/v5.0.0-openlist-upload-plan.md §7.4）：

- 远端路径 = ``remote_dir`` + ``relative_dir`` + 重命名后的文件名；
- 路径段禁止空段、``.``、``..``、分隔符、控制字符与 Windows 非法字符；
- 总长度 ≤ 1024，路径层级 ≤ 8；
- ``relative_dir`` 描述本地文件相对任务本地根目录的子目录，根层为 ``''``；
- 任务名称由远端目录按 STRM 任务命名规则派生（``derive_task_name``），前端不再手工输入。
"""

from __future__ import annotations

import re
from typing import Iterable

from app.core.exceptions import BadRequestException

MAX_REMOTE_PATH_LENGTH = 1024
"""远端路径（含文件名）最大长度。"""

MAX_REMOTE_DEPTH = 8
"""远端路径最大层级（``/a/b/c`` 记 3 层）。"""

#: Windows 文件名非法字符；远端路径按「可双系统同步」的保守口径校验
_ILLEGAL_CHARS = frozenset('<>:"|?*\\')
_ILLEGAL_HINT = '<>:"|?*\\'


def validate_segment(segment: str) -> str:
    """校验单个路径段（目录名 / 文件名），非法时抛出 ``BadRequestException``。"""
    value = (segment or "").strip()
    if not value:
        raise BadRequestException("路径段不能为空")
    if value in (".", ".."):
        raise BadRequestException(f"路径段不允许为 . 或 ..：{value}")
    if "/" in value:
        raise BadRequestException(f"路径段不允许包含分隔符 /：{value}")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise BadRequestException(f"路径段不允许包含控制字符：{value}")
    bad = sorted({char for char in value if char in _ILLEGAL_CHARS})
    if bad:
        raise BadRequestException(f"路径段包含非法字符 {_ILLEGAL_HINT}：{value}")
    return value


def normalize_remote_dir(remote_dir: str) -> str:
    """规范化远端目录：以 ``/`` 开头、无重复/尾部分隔符、拒绝根目录与非法段。"""
    text = (remote_dir or "").strip().replace("\\", "/")
    if not text:
        raise BadRequestException("OpenList 目标目录不能为空")
    text = re.sub(r"/{2,}", "/", text)
    if not text.startswith("/"):
        text = "/" + text
    text = text.rstrip("/") or "/"
    if text == "/":
        raise BadRequestException("OpenList 目标目录不能是根目录")
    segments = [segment for segment in text.split("/") if segment]
    for segment in segments:
        validate_segment(segment)
    if len(segments) > MAX_REMOTE_DEPTH:
        raise BadRequestException(f"目标目录层级超过 {MAX_REMOTE_DEPTH} 层：{text}")
    if len(text) > MAX_REMOTE_PATH_LENGTH:
        raise BadRequestException(f"目标目录长度超过 {MAX_REMOTE_PATH_LENGTH}：{text}")
    return text


def relative_segments(relative_dir: str) -> list[str]:
    """把相对目录拆成已校验的路径段；根层（``''``）返回空列表。"""
    text = (relative_dir or "").strip().replace("\\", "/").strip("/")
    if not text:
        return []
    return [validate_segment(segment) for segment in text.split("/") if segment]


def join_remote_path(remote_dir: str, relative_dir: str, name: str) -> str:
    """拼接远端完整路径：``remote_dir + relative_dir + name``（逐段校验）。"""
    base = normalize_remote_dir(remote_dir)
    segments = [*relative_segments(relative_dir), validate_segment(name)]
    path = "/".join([base, *segments])
    depth = len([segment for segment in path.split("/") if segment])
    if depth > MAX_REMOTE_DEPTH:
        raise BadRequestException(f"远端路径层级超过 {MAX_REMOTE_DEPTH} 层：{path}")
    if len(path) > MAX_REMOTE_PATH_LENGTH:
        raise BadRequestException(f"远端路径长度超过 {MAX_REMOTE_PATH_LENGTH}：{path}")
    return path


def build_dir_chain(remote_dir: str, relative_dir: str) -> list[str]:
    """返回需要落地的目录链（自上而下，含 ``remote_dir`` 本身，不含文件名）。

    ``/media/Show`` + ``S01`` → ``['/media/Show', '/media/Show/S01']``；
    相对目录为空时只返回 ``['/media/Show']``。
    """
    chain = [normalize_remote_dir(remote_dir)]
    for segment in relative_segments(relative_dir):
        chain.append(f"{chain[-1]}/{segment}")
    if len(chain) > MAX_REMOTE_DEPTH:
        raise BadRequestException(f"远端目录层级超过 {MAX_REMOTE_DEPTH} 层：{chain[-1]}")
    return chain


def parent_remote_dir(remote_path: str) -> str:
    """取远端路径的父目录（预热与排障用）；根下文件返回 ``/``。"""
    text = (remote_path or "").strip()
    if not text or "/" not in text:
        return "/"
    parent = text.rsplit("/", 1)[0]
    return parent or "/"


def unique_dirs(paths: Iterable[str]) -> list[str]:
    """按出现顺序去重（保留顺序，便于日志可读）。"""
    seen: list[str] = []
    for path in paths:
        if path and path not in seen:
            seen.append(path)
    return seen


#: STRM 任务的季文件夹命名：``Season 01`` / ``season2`` / ``S01`` / ``s3``
_SEASON_DIR_RE = re.compile(r"^(?:season\s*|s)(\d+)$", re.IGNORECASE)

MAX_TASK_NAME_LENGTH = 128
"""任务名称最大长度（与 ``upload_task.name`` 列一致）。"""


def derive_task_name(remote_dir: str) -> str:
    """按 STRM 任务命名规则，由远端目录派生任务名称。

    规则（与前端 ``utils/openlistPath.ts#buildTaskName`` 一致）：

    - 末级是季文件夹（``Season 01`` / ``S01`` / ``season2`` / ``s3``）→「上级文件夹名 + S季号」；
    - 其余取末级目录名；
    - 结果截断到 ``MAX_TASK_NAME_LENGTH``。
    """
    parts = [part for part in (remote_dir or "").replace("\\", "/").split("/") if part]
    if not parts:
        return ""
    base = parts[-1]
    match = _SEASON_DIR_RE.match(base)
    if match and len(parts) >= 2:
        return f"{parts[-2]}S{match.group(1)}"[:MAX_TASK_NAME_LENGTH]
    return base[:MAX_TASK_NAME_LENGTH]
