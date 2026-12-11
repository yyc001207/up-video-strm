"""上传管理：本地文件扫描（执行阶段 1–2）。

遍历任务本地目录（``recursive`` 控制是否递归），按全局配置的「视频格式」过滤，
跳过隐藏/系统文件，记录文件大小与**相对子目录**（根层为空串）。

约定：

- 递归扫描始终保留本地目录结构（v5.0.0 取消拍平模式），``relative_dir`` 原样随
  扫描 → 重命名 → 字幕配对 → 上传全程传递；
- 不再计算 MD5（123 云盘的 etag 秒传已下线），扫描只取 ``stat`` 大小；
- 扫描不中断：单个文件读取失败会进入 ``errors`` 列表，由执行引擎记录为失败。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

DEFAULT_VIDEO_EXTENSIONS = ("mp4", "mkv", "avi", "wmv", "flv", "mov", "webm", "ts")
"""全局「视频格式」未配置时的兜底扩展名列表。"""

_SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
_PARTIAL_SUFFIXES = (
    ".part",
    ".parts",
    ".!qb",
    ".!ut",
    ".crdownload",
    ".aria2",
    ".download",
    ".partial",
    ".tmp",
)
"""下载中/临时文件后缀：qBittorrent 默认给未完成文件加 ``.!qB``，Transmission 用 ``.part``，
浏览器用 ``.crdownload``，aria2 用 ``.aria2``。这些文件不参与扫描与指纹统计。"""


def is_partial_file(name: str) -> bool:
    """文件名是否带「下载中」临时后缀（忽略大小写）。"""
    return name.lower().endswith(_PARTIAL_SUFFIXES)


@dataclass(frozen=True)
class ScannedFile:
    """一个通过格式过滤的本地视频/字幕文件。"""

    path: Path
    name: str
    ext: str
    size: int
    relative_dir: str = ""
    """相对任务本地根目录的子目录（以 ``/`` 分隔，根层为 ``''``）。"""


def normalize_extensions(raw: object) -> tuple[str, ...]:
    """把「mp4,mkv,avi」字符串或列表规范化为小写、去点的扩展名元组。"""
    if raw is None:
        return DEFAULT_VIDEO_EXTENSIONS
    if isinstance(raw, str):
        items: Iterable[str] = raw.split(",")
    elif isinstance(raw, (list, tuple, set)):
        items = [str(item) for item in raw]
    else:
        return DEFAULT_VIDEO_EXTENSIONS
    extensions: list[str] = []
    for item in items:
        ext = str(item).strip().lower().lstrip(".")
        if ext and ext not in extensions:
            extensions.append(ext)
    return tuple(extensions or DEFAULT_VIDEO_EXTENSIONS)


def _is_skipped(name: str) -> bool:
    return name.startswith(".") or name.lower() in _SKIP_NAMES


def _relative_dir(root: Path, file_path: Path) -> str:
    """相对根目录的子目录（统一 ``/`` 分隔、无首尾分隔符、根层为 ``''``）。"""
    try:
        relative = file_path.parent.relative_to(root)
    except ValueError:  # pragma: no cover - 仅在符号链接越界时出现
        return ""
    text = relative.as_posix().strip("/")
    return "" if text == "." else text


def scan_files(
    local_dir: str,
    extensions: object = None,
    *,
    recursive: bool = True,
) -> tuple[list[ScannedFile], list[tuple[str, str]], int]:
    """扫描本地目录，返回 ``(文件列表, [(路径, 失败原因)], 忽略的下载中文件数)``。

    - 目录不存在/不可读 → 直接返回单条错误，不抛异常，由调用方决定执行失败；
    - 非目标扩展名、隐藏/系统文件 → 跳过且不算错误；
    - 下载中/临时文件（``.!qB``、``.part``、``.crdownload`` 等）→ 跳过，只累计数量供日志提示；
    - 单个文件读取失败（权限/占用等）→ 记入错误列表，继续扫描；
    - 排序键 ``(relative_dir, name.lower())``，保证同目录内按文件名、目录按字典序。
    """
    root = Path(local_dir).expanduser()
    if not root.is_dir():
        return [], [(str(root), "本地目录不存在或不是文件夹")], 0

    allowed = set(normalize_extensions(extensions))
    files: list[ScannedFile] = []
    errors: list[tuple[str, str]] = []
    ignored_partial = 0

    def _iter_entries(directory: Path, recurse: bool) -> Iterable[Path]:
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if _is_skipped(entry.name):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if recurse:
                                yield from _iter_entries(Path(entry.path), recurse)
                        elif entry.is_file(follow_symlinks=False):
                            yield Path(entry.path)
                    except OSError as exc:  # pragma: no cover - 目录权限异常
                        errors.append((str(entry.path), f"读取失败：{exc}"))
        except OSError as exc:
            errors.append((str(directory), f"读取失败：{exc}"))

    for file_path in _iter_entries(root, recursive):
        if is_partial_file(file_path.name):
            ignored_partial += 1
            continue
        ext = file_path.suffix.lower().lstrip(".")
        if ext not in allowed:
            continue
        try:
            size = file_path.stat().st_size
        except OSError as exc:
            errors.append((str(file_path), f"读取失败：{exc}"))
            continue
        files.append(
            ScannedFile(
                path=file_path,
                name=file_path.name,
                ext=ext,
                size=size,
                relative_dir=_relative_dir(root, file_path),
            )
        )

    files.sort(key=lambda item: (item.relative_dir, item.name.lower()))
    return files, errors, ignored_partial
