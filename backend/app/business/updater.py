"""应用更新：检查 GitHub Release、下载安装包并运行安装程序。

网络策略（GitHub 国内网络操作约定）：
- 默认直连 GitHub API 与 Release 下载地址（``api.github.com`` / ``github.com``）；
- 直连失败后按序拼接代理前缀重试（``gh-proxy.com``、``ghproxy.net``）；
- 每次请求单独设置超时，下载失败只清理本次 ``.part`` 文件并切换下一来源；
- 下载完成按 Release 资产 ``size`` 与 ``digest``（sha256）校验，校验通过才落为最终文件。
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

import aiofiles
import httpx

from app.core.exceptions import BadRequestException
from app.core.logger import logger
from app.core.paths import TEST_PROFILE, build_profile, data_root
from app.version import __version__

GITHUB_REPO = "yyc001207/up-video-strm"
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASE_PAGE = f"https://github.com/{GITHUB_REPO}/releases"

# 代理前缀：直接拼接完整 GitHub URL（API 与 Release 下载共用）；默认直连优先
PROXY_PREFIXES: tuple[str, ...] = (
    "https://gh-proxy.com/",
    "https://ghproxy.net/",
)

API_TIMEOUT = httpx.Timeout(8.0, connect=4.0)
DOWNLOAD_TIMEOUT = httpx.Timeout(30.0, connect=8.0)
DOWNLOAD_CHUNK_SIZE = 256 * 1024
USER_AGENT = f"up-video-strm/{__version__}"
API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": USER_AGENT,
    "X-GitHub-Api-Version": "2022-11-28",
}
DOWNLOAD_HEADERS = {
    "Accept": "application/octet-stream",
    "User-Agent": USER_AGENT,
}

_VERSION_RE = re.compile(
    r"^[vV]?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)


@dataclass(frozen=True)
class SourceCandidate:
    """单个请求来源：直连或代理。"""

    kind: str  # direct / proxy
    url: str
    label: str


@dataclass(frozen=True)
class DownloadOutcome:
    """下载结果：最终文件路径、字节数与命中的来源。"""

    path: Path
    size: int
    source: SourceCandidate


def normalize_version(value: str) -> str:
    """去掉标签前缀 ``v`` / ``V`` 与首尾空白。"""
    return str(value or "").strip().lstrip("vV")


def _version_key(value: str) -> tuple[tuple[int, int, int], int]:
    """解析语义化版本：返回数字段与正式版标记（正式版高于预发布版）。"""
    match = _VERSION_RE.match(str(value or "").strip())
    if not match:
        raise ValueError(f"无法解析版本号：{value}")
    nums = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    stable = 0 if match.group(4) else 1
    return nums, stable


def compare_versions(left: str, right: str) -> int:
    """比较两个版本号：left > right 返回 1，相等 0，小于 -1。"""
    left_key = _version_key(left)
    right_key = _version_key(right)
    if left_key == right_key:
        return 0
    return 1 if left_key > right_key else -1


def source_candidates(target_url: str) -> list[SourceCandidate]:
    """直连优先，随后按 ``PROXY_PREFIXES`` 顺序生成代理候选。"""
    result = [SourceCandidate("direct", target_url, "直连")]
    for prefix in PROXY_PREFIXES:
        host = urlsplit(prefix).hostname or prefix
        result.append(SourceCandidate("proxy", f"{prefix}{target_url}", f"代理（{host}）"))
    return result


def select_asset(
    assets: Any, version: str, profile: Optional[str] = None
) -> Optional[dict[str, Any]]:
    """按构建配置选择当前系统对应的 Windows 安装包资产。

    - 正式版：优先 ``up-video-strm-<版本>-win-x64-setup.exe``，缺失时取任意非测试版安装包；
    - 测试版：只取 ``up-video-strm-test-<版本>-win-x64-setup.exe``，不混装正式版安装包。
    """
    if not isinstance(assets, list):
        return None
    items = [item for item in assets if isinstance(item, dict)]
    ver = normalize_version(version)
    current_profile = profile or build_profile()
    names = [str(item.get("name") or "") for item in items]

    if current_profile == TEST_PROFILE:
        expected = f"up-video-strm-test-{ver}-win-x64-setup.exe"
        return next((item for item in items if item.get("name") == expected), None)

    expected = f"up-video-strm-{ver}-win-x64-setup.exe"
    exact = next((item for item in items if item.get("name") == expected), None)
    if exact is not None:
        return exact
    for item, name in zip(items, names):
        if (
            name.startswith("up-video-strm-")
            and not name.startswith("up-video-strm-test-")
            and name.endswith("-win-x64-setup.exe")
        ):
            return item
    return None


def _serialize_asset(asset: dict[str, Any]) -> dict[str, Any]:
    """对外返回的资产摘要（不暴露下载地址，由后端决定代理链路）。"""
    return {
        "name": str(asset.get("name") or ""),
        "size": int(asset.get("size") or 0),
        "digest": str(asset.get("digest") or ""),
    }


def _is_safe_asset_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.hostname in {"github.com", "objects.githubusercontent.com"}
    )


async def _fetch_latest(
    client: httpx.AsyncClient, candidates: list[SourceCandidate]
) -> tuple[dict[str, Any], SourceCandidate]:
    last_error = "网络异常"
    for candidate in candidates:
        try:
            response = await client.get(candidate.url, headers=API_HEADERS)
            if response.status_code != 200:
                raise RuntimeError(f"HTTP {response.status_code}")
            payload = response.json()
            if not isinstance(payload, dict) or not payload.get("tag_name"):
                raise RuntimeError("返回内容缺少 tag_name")
            return payload, candidate
        except (httpx.HTTPError, ValueError, RuntimeError) as exc:
            last_error = str(exc) or exc.__class__.__name__
            logger.warning(
                "获取 GitHub Release 失败（%s）：%s", candidate.label, last_error
            )
    raise BadRequestException(
        f"检查更新失败：直连与代理均无法访问 GitHub（{last_error}），请检查网络后重试"
    )


async def fetch_latest_release(
    client: Optional[httpx.AsyncClient] = None,
) -> tuple[dict[str, Any], SourceCandidate]:
    """请求 GitHub 最新 Release；直连失败后自动回退代理。"""
    candidates = source_candidates(GITHUB_API_URL)
    if client is not None:
        return await _fetch_latest(client, candidates)
    async with httpx.AsyncClient(timeout=API_TIMEOUT, follow_redirects=True) as own:
        return await _fetch_latest(own, candidates)


def build_check_result(
    release: dict[str, Any],
    candidate: SourceCandidate,
    current_version: Optional[str] = None,
    profile: Optional[str] = None,
) -> dict[str, Any]:
    """把 GitHub Release 转为检查更新接口响应。"""
    current = normalize_version(current_version or __version__)
    tag_name = str(release.get("tag_name") or "").strip()
    latest = normalize_version(tag_name)
    if not latest:
        raise BadRequestException("检查更新失败：GitHub Release 缺少版本号")
    try:
        has_update = compare_versions(latest, current) > 0
    except ValueError as exc:
        raise BadRequestException(f"检查更新失败：{exc}") from exc

    asset = select_asset(release.get("assets") or [], latest, profile)
    if asset is not None:
        download_url = str(asset.get("browser_download_url") or "")
        if not _is_safe_asset_url(download_url):
            asset = None

    release_url = str(release.get("html_url") or "").strip()
    if not release_url.startswith("https://"):
        release_url = f"{GITHUB_RELEASE_PAGE}/tag/{tag_name}" if tag_name else GITHUB_RELEASE_PAGE

    return {
        "current_version": current,
        "latest_version": latest,
        "has_update": has_update,
        "release_name": str(release.get("name") or tag_name or latest),
        "tag_name": tag_name,
        "release_url": release_url,
        "published_at": str(release.get("published_at") or ""),
        "notes": str(release.get("body") or ""),
        "asset": _serialize_asset(asset) if asset is not None else None,
        "source": candidate.kind,
        "source_label": candidate.label,
    }


# 最近一次检查结果缓存：供下载接口复用同一份 Release，避免重复请求 API
_last_release: Optional[dict[str, Any]] = None
_last_source: Optional[SourceCandidate] = None

# 下载任务状态（进程内单任务，前端 1s 轮询 /status）
_idle_status: dict[str, Any] = {
    "state": "idle",
    "version": "",
    "asset_name": "",
    "received": 0,
    "total": 0,
    "percent": 0.0,
    "source": "",
    "source_label": "",
    "path": "",
    "message": "",
}
_status: dict[str, Any] = dict(_idle_status)
_download_task: Optional[asyncio.Task[None]] = None


def updates_dir() -> Path:
    """更新安装包保存目录：数据目录下 ``updates/``（源码运行落在当前工作目录）。"""
    root = data_root()
    return (root if root is not None else Path.cwd()) / "updates"


def get_status() -> dict[str, Any]:
    """当前下载任务状态快照。"""
    return dict(_status)


async def check_for_update(
    client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    """检查更新并缓存最新 Release 供后续下载使用。"""
    global _last_release, _last_source
    release, candidate = await fetch_latest_release(client)
    _last_release = release
    _last_source = candidate
    return build_check_result(release, candidate)


def _select_download_asset(
    release: dict[str, Any], asset_name: Optional[str]
) -> dict[str, Any]:
    version = normalize_version(str(release.get("tag_name") or ""))
    asset = select_asset(release.get("assets") or [], version)
    if asset is None:
        raise BadRequestException("最新版本未提供适用于当前版本的安装包")
    selected_name = str(asset.get("name") or "")
    if asset_name and asset_name != selected_name:
        raise BadRequestException("安装包已更新，请重新检查更新后再下载")
    return asset


def _set_progress(received: int, total: int) -> None:
    _status["received"] = received
    effective_total = total or int(_status.get("total") or 0)
    if effective_total > 0:
        _status["total"] = effective_total
        _status["percent"] = round(
            min(received, effective_total) / effective_total * 100, 1
        )


async def download_asset(
    asset: dict[str, Any],
    dest_dir: Path,
    on_progress: Optional[Callable[[int, int], None]] = None,
    on_source: Optional[Callable[[SourceCandidate], None]] = None,
    *,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> DownloadOutcome:
    """下载 Release 资产：直连优先，失败后按序切换代理，校验大小与 sha256。"""
    download_url = str(asset.get("browser_download_url") or "")
    name = Path(str(asset.get("name") or "")).name
    if not name or not _is_safe_asset_url(download_url):
        raise RuntimeError("Release 资产缺少有效的下载地址")
    expected_size = int(asset.get("size") or 0)
    digest = str(asset.get("digest") or "").strip().lower()
    expected_sha = digest[7:] if digest.startswith("sha256:") else ""

    dest_dir.mkdir(parents=True, exist_ok=True)
    final_path = dest_dir / name
    part_path = dest_dir / f"{name}.part"
    last_error = "网络异常"

    for candidate in source_candidates(download_url):
        part_path.unlink(missing_ok=True)
        if on_progress is not None:
            # 切换来源时进度归零，避免沿用上一来源已下载的字节数
            on_progress(0, expected_size)
        try:
            hasher = hashlib.sha256()
            received = 0
            client_kwargs: dict[str, Any] = {
                "timeout": DOWNLOAD_TIMEOUT,
                "follow_redirects": True,
            }
            if transport is not None:
                client_kwargs["transport"] = transport
            async with httpx.AsyncClient(**client_kwargs) as client:
                async with client.stream(
                    "GET", candidate.url, headers=DOWNLOAD_HEADERS
                ) as response:
                    if response.status_code != 200:
                        raise RuntimeError(f"HTTP {response.status_code}")
                    if on_source is not None:
                        on_source(candidate)
                    header_total = 0
                    try:
                        header_total = int(response.headers.get("content-length") or 0)
                    except ValueError:
                        header_total = 0
                    total = expected_size or header_total
                    async with aiofiles.open(part_path, "wb") as fh:
                        async for chunk in response.aiter_bytes(DOWNLOAD_CHUNK_SIZE):
                            if not chunk:
                                continue
                            await fh.write(chunk)
                            hasher.update(chunk)
                            received += len(chunk)
                            if on_progress is not None:
                                on_progress(received, total)
            if expected_size and received != expected_size:
                raise RuntimeError(
                    f"文件大小不符（期望 {expected_size} 字节，实际 {received} 字节）"
                )
            if expected_sha and hasher.hexdigest() != expected_sha:
                raise RuntimeError("SHA-256 校验失败，安装包可能不完整")
            os.replace(part_path, final_path)
            return DownloadOutcome(path=final_path, size=received, source=candidate)
        except (httpx.HTTPError, OSError, RuntimeError, ValueError) as exc:
            last_error = str(exc) or exc.__class__.__name__
            logger.warning(
                "下载更新安装包失败（%s）：%s", candidate.label, last_error
            )
            try:
                part_path.unlink(missing_ok=True)
            except OSError:
                pass
    raise RuntimeError(f"直连与代理均下载失败（{last_error}）")


async def _run_download(release: dict[str, Any], asset: dict[str, Any]) -> None:
    version = normalize_version(str(release.get("tag_name") or ""))

    def _set_source(candidate: SourceCandidate) -> None:
        _status.update(
            source=candidate.kind,
            source_label=candidate.label,
            message=f"正在从{candidate.label}下载…",
        )

    try:
        outcome = await download_asset(
            asset, updates_dir(), _set_progress, on_source=_set_source
        )
        _status.update(
            state="done",
            version=version,
            path=str(outcome.path),
            received=outcome.size,
            total=outcome.size or int(_status.get("total") or 0),
            percent=100.0,
            source=outcome.source.kind,
            source_label=outcome.source.label,
            message="下载完成，可运行安装包进行更新",
        )
        logger.info(
            "更新安装包下载完成：%s（来源：%s）", outcome.path, outcome.source.label
        )
    except asyncio.CancelledError:
        _status.update(state="error", message="下载已取消")
        raise
    except Exception as exc:  # noqa: BLE001  # 后台任务失败写入状态供前端展示
        message = str(exc) or "下载失败"
        _status.update(state="error", message=message)
        logger.warning("更新安装包下载失败：%s", message)


async def start_download(asset_name: Optional[str] = None) -> dict[str, Any]:
    """启动后台下载最新 Release 安装包；已有进行中的任务时直接返回其状态。"""
    global _download_task, _last_release, _last_source
    if _download_task is not None and not _download_task.done():
        return get_status()

    cached = _last_release is not None
    release = _last_release
    if release is None:
        release, candidate = await fetch_latest_release()
        _last_release = release
        _last_source = candidate
    try:
        asset = _select_download_asset(release, asset_name)
    except BadRequestException:
        if not cached:
            raise
        # 缓存可能来自上次检查（期间发布了新版本）：重新拉取一次再校验
        release, candidate = await fetch_latest_release()
        _last_release = release
        _last_source = candidate
        asset = _select_download_asset(release, asset_name)

    version = normalize_version(str(release.get("tag_name") or ""))
    _status.clear()
    _status.update(
        state="downloading",
        version=version,
        asset_name=str(asset.get("name") or ""),
        received=0,
        total=int(asset.get("size") or 0),
        percent=0.0,
        source="",
        source_label="",
        path="",
        message="正在下载更新安装包…",
    )
    _download_task = asyncio.create_task(_run_download(release, asset))
    return get_status()


def _is_windows() -> bool:
    return sys.platform == "win32"


def install_downloaded() -> dict[str, Any]:
    """运行已下载的安装包（Windows）；安装程序会提示关闭当前应用。"""
    path_text = str(_status.get("path") or "")
    if _status.get("state") != "done" or not path_text:
        raise BadRequestException("请先下载更新安装包")
    if not _is_windows():
        raise BadRequestException("仅 Windows 环境支持运行安装包")
    base = updates_dir().resolve()
    path = Path(path_text).resolve()
    try:
        in_updates_dir = path.is_relative_to(base)
    except ValueError:
        in_updates_dir = False
    if not in_updates_dir or path.suffix.lower() != ".exe" or not path.is_file():
        raise BadRequestException("已下载的安装包不存在，请重新下载")
    try:
        getattr(os, "startfile")(str(path))
    except OSError as exc:
        raise BadRequestException(f"启动安装程序失败：{exc}") from exc
    return {
        "started": True,
        "path": str(path),
        "message": "已启动安装程序，请按向导完成更新；安装程序会提示关闭当前应用",
    }


def reset_state_for_tests() -> None:
    """仅测试使用：清空缓存的 Release 与下载状态。"""
    global _last_release, _last_source, _download_task
    _last_release = None
    _last_source = None
    _download_task = None
    _status.clear()
    _status.update(_idle_status)
