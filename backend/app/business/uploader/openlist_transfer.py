"""上传管理：OpenList 文件传输（``fs/mkdir`` + ``fs/list`` + ``fs/put``）。

复用 [openlist_api.OpenListAPI](../../openlist/openlist_api.py) 的会话与鉴权，
本模块只补齐上传侧能力：

- ``ensure_dirs()``：自上而下串行建目录，已存在判定用 ``fs/list`` 复核（不依赖错误文案）；
- ``list_dir()``：一次 ``fs/list``（``per_page=0``）拿到整目录条目，目录不存在视为空；
- ``put_file()``：``PUT /api/fs/put`` 流式上传，显式 ``Content-Length``，**禁止 chunked**。

必须绕开的接口事实（见方案 §4）：

1. ``Overwrite: false`` 会先读完请求体再返回 403，不能用来判「跳过」，查重必须先 ``fs/list``；
2. 同名覆盖先 ``fs/remove`` 再上传，本模块不负责覆盖决策（由执行引擎处理）；
3. ``Content-Length`` 必填：这里用同步 ``httpx.Client`` + 带 ``fileno()`` 的读取器，
   httpx 会由 ``fstat`` 得到长度，既不会走 chunked，也能校验真实字节数。
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Callable, Optional
from urllib.parse import quote

import httpx

from app.business.openlist.openlist_api import OpenListAPI
from app.core.logger import logger

DEFAULT_RETRY_TIMES = 3
CONNECT_TIMEOUT_SECONDS = 10.0
WRITE_TIMEOUT_SECONDS = 60.0
READ_TIMEOUT_SECONDS = 300.0
POOL_TIMEOUT_SECONDS = 10.0
MIN_TOTAL_TIMEOUT_SECONDS = 600.0
MAX_TOTAL_TIMEOUT_SECONDS = 7200.0
#: 估算总超时用的保守速率（约 50 KB/s），大文件按此放宽但封顶 2 小时
ASSUMED_BYTES_PER_SECOND = 51200
CHUNK_SIZE = 1024 * 1024

ERROR_OPENLIST = "B_OPENLIST_ERROR"
ERROR_STORAGE_READONLY = "B_STORAGE_READONLY"
ERROR_CANCELLED = "B_CANCELLED"

_READONLY_HINTS = ("current storage doesn't support upload", "storage doesn't support upload", "readonly", "read-only")

logger_ = logging.getLogger("up-video-strm")


class OpenListTransferError(Exception):
    """上传/目录操作失败；``code`` 直接用于执行记录的 ``error_code``。"""

    def __init__(self, message: str, code: str = ERROR_OPENLIST) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _Cancelled(Exception):
    """读取过程中检测到取消；仅在内部流转，最终转成 ``B_CANCELLED``。"""


class _AttemptTimeout(Exception):
    """单次上传超过估算总超时。"""


class _CountingReader:
    """带进度与取消检查的文件读取器。

    ``fileno()`` / ``tell()`` / ``seek()`` 让 httpx 能通过 ``fstat`` 取到真实长度，
    从而显式发送 ``Content-Length`` 而不是 ``Transfer-Encoding: chunked``。
    """

    def __init__(
        self,
        path: str,
        *,
        on_progress: Optional[Callable[[int], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        deadline: Optional[float] = None,
    ) -> None:
        self._fh = open(path, "rb")
        self._on_progress = on_progress
        self._cancel_check = cancel_check
        self._deadline = deadline
        self.bytes_read = 0

    def read(self, size: int = -1) -> bytes:
        if self._cancel_check is not None and self._cancel_check():
            raise _Cancelled("已取消")
        if self._deadline is not None and time.monotonic() > self._deadline:
            raise _AttemptTimeout("上传超过估算总超时")
        chunk = self._fh.read(size)
        if chunk:
            self.bytes_read += len(chunk)
            if self._on_progress is not None:
                self._on_progress(self.bytes_read)
        return chunk

    def fileno(self) -> int:
        return self._fh.fileno()

    def __iter__(self):
        """让 httpx 识别为「可迭代的文件对象」；实际读取走 ``read()``。"""
        while True:
            chunk = self.read(CHUNK_SIZE)
            if not chunk:
                return
            yield chunk

    def tell(self) -> int:
        return self._fh.tell()

    def seek(self, *args) -> int:
        return self._fh.seek(*args)

    def close(self) -> None:
        try:
            self._fh.close()
        except OSError:  # pragma: no cover - 关闭失败无影响
            pass


def total_timeout_for(size: int) -> float:
    """按文件大小估算单次上传的总超时：``min(7200, max(600, size/51200))``。"""
    estimate = max(MIN_TOTAL_TIMEOUT_SECONDS, float(size) / ASSUMED_BYTES_PER_SECOND)
    return min(MAX_TOTAL_TIMEOUT_SECONDS, estimate)


class OpenListTransfer:
    """基于 ``OpenListAPI`` 的上传客户端（调用方负责创建与复用）。"""

    def __init__(
        self,
        api: OpenListAPI,
        *,
        exe_logger: Optional[logging.Logger] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.api = api
        self.logger = exe_logger or logger_
        self._transport = transport

    # ---------- 目录 ----------

    def _log(self, level: str, message: str) -> None:
        getattr(self.logger, level, self.logger.info)(message)

    async def list_dir(self, path: str, *, refresh: bool = False) -> dict[str, bool]:
        """列出目录条目：``{name: is_dir}``；目录不存在返回空字典。"""
        try:
            data = await self.api.list_files(path, per_page=0, refresh=refresh, max_retries=1)
        except Exception as exc:  # noqa: BLE001 - 统一映射为业务错误
            if _is_not_found(exc):
                return {}
            raise OpenListTransferError(f"读取目录失败（{path}）：{exc}") from exc
        content = data.get("content") or []
        return {str(item.get("name") or ""): bool(item.get("is_dir")) for item in content if item.get("name")}

    async def dir_exists(self, path: str) -> bool:
        try:
            await self.api.list_files(path, per_page=1, max_retries=1)
            return True
        except Exception as exc:  # noqa: BLE001 - not found 视为不存在，其余上抛
            if _is_not_found(exc):
                return False
            raise OpenListTransferError(f"读取目录失败（{path}）：{exc}") from exc

    async def ensure_dirs(self, paths: list[str]) -> None:
        """自上而下串行创建目录；已存在则跳过（用 ``fs/list`` 复核，不看错误文案）。"""
        for path in paths:
            if await self.dir_exists(path):
                continue
            try:
                await self.api.create_dir(path)
                self._log("info", f"已创建目录：{path}")
            except Exception as exc:  # noqa: BLE001 - 并发创建已存在时按成功处理
                if _is_already_exists(exc):
                    continue
                raise OpenListTransferError(f"创建目录失败（{path}）：{exc}") from exc

    async def remove_file(self, path: str) -> None:
        """删除远端文件；不存在视为成功（覆盖策略的幂等清理）。"""
        try:
            await self.api.remove_path(path)
        except Exception as exc:  # noqa: BLE001 - 已不存在则无需清理
            if _is_not_found(exc):
                return
            raise OpenListTransferError(f"删除远端文件失败（{path}）：{exc}") from exc

    # ---------- 上传 ----------

    async def put_file(
        self,
        local_path: str,
        remote_path: str,
        *,
        cancel_check: Optional[Callable[[], bool]] = None,
        on_progress: Optional[Callable[[int], None]] = None,
        retry_times: int = DEFAULT_RETRY_TIMES,
        repair_dirs: bool = True,
    ) -> int:
        """上传单个文件，返回实际发送字节数；失败抛 ``OpenListTransferError``。

        重试策略（见方案 §7.3）：401/403 与只读存储不重试；404 重建目录后重试 1 次；
        429/5xx/网络错误退避重试，最多 ``retry_times + 1`` 次；超时/网络错误从头重传。
        """
        size = os.stat(local_path).st_size
        total_timeout = total_timeout_for(size)
        attempts = max(1, int(retry_times) + 1)
        last_error: Optional[OpenListTransferError] = None

        for attempt in range(1, attempts + 1):
            if cancel_check is not None and cancel_check():
                raise OpenListTransferError("已取消", ERROR_CANCELLED)
            reader = _CountingReader(
                local_path,
                on_progress=on_progress,
                cancel_check=cancel_check,
                deadline=time.monotonic() + total_timeout,
            )
            try:
                await asyncio.to_thread(self._put_once, reader, remote_path, size)
                return reader.bytes_read
            except _Cancelled as exc:
                await self._cleanup_partial(remote_path)
                raise OpenListTransferError("已取消", ERROR_CANCELLED) from exc
            except OpenListTransferError as exc:
                last_error = exc
                self._log("warning", f"上传 {remote_path} 第 {attempt} 次失败：{exc.message}")
                if exc.code == ERROR_STORAGE_READONLY or not getattr(exc, "retryable", False):
                    raise
                if getattr(exc, "rerun_dirs", False) and repair_dirs:
                    await self._repair_dirs(remote_path)
            except (_AttemptTimeout, httpx.HTTPError, OSError) as exc:
                last_error = OpenListTransferError(f"上传失败（{remote_path}）：{exc}")
                self._log("warning", f"上传 {remote_path} 第 {attempt} 次中断：{exc}")
            finally:
                reader.close()

            if attempt < attempts:
                await asyncio.sleep(min(0.5 * (2 ** (attempt - 1)), 5.0))

        raise last_error or OpenListTransferError(f"上传失败（{remote_path}）：未知错误")

    def _put_once(self, reader: _CountingReader, remote_path: str, size: int) -> None:
        """同步执行一次 ``PUT /api/fs/put``（在子线程中调用）。"""
        url = f"{self.api.base_url}/api/fs/put"
        headers = {
            "Authorization": self.api.token,
            "File-Path": quote(remote_path, safe="/"),
            "Content-Type": "application/octet-stream",
            "Content-Length": str(size),
        }
        timeout = httpx.Timeout(
            connect=CONNECT_TIMEOUT_SECONDS,
            read=max(READ_TIMEOUT_SECONDS, total_timeout_for(size)),
            write=max(WRITE_TIMEOUT_SECONDS, total_timeout_for(size)),
            pool=POOL_TIMEOUT_SECONDS,
        )
        with self._client(timeout) as client:
            response = client.put(url, content=reader, headers=headers)
        self._raise_for_response(response, remote_path)

    def _client(self, timeout: httpx.Timeout) -> httpx.Client:
        return httpx.Client(
            verify=self.api.verify,
            timeout=timeout,
            transport=self._transport,
            follow_redirects=False,
        )

    def _raise_for_response(self, response: httpx.Response, remote_path: str) -> None:
        status = response.status_code
        message = _response_message(response)
        lowered = message.lower()
        if status in (401, 403):
            raise _fatal(OpenListTransferError(f"鉴权失败（HTTP {status}）：{message}"))
        if status == 404:
            error = OpenListTransferError(f"远端路径不存在（HTTP 404）：{remote_path}")
            error.rerun_dirs = True  # type: ignore[attr-defined]
            error.retryable = True  # type: ignore[attr-defined]
            raise error
        if status == 405 or any(hint in lowered for hint in _READONLY_HINTS):
            raise _fatal(OpenListTransferError(f"存储不支持上传：{message}", ERROR_STORAGE_READONLY))
        if status == 429 or status >= 500 or status == 0:
            error = OpenListTransferError(f"OpenList 返回 HTTP {status}：{message}")
            error.retryable = True  # type: ignore[attr-defined]
            raise error
        if status != 200:
            raise _fatal(OpenListTransferError(f"OpenList 返回 HTTP {status}：{message}"))
        payload = _safe_json(response)
        if payload is None:
            raise _fatal(OpenListTransferError(f"OpenList 返回非 JSON 响应（HTTP {status}）"))
        if int(payload.get("code") or 0) != 200:
            code = int(payload.get("code") or 0)
            text = str(payload.get("message") or message or "未知错误")
            if any(hint in text.lower() for hint in _READONLY_HINTS):
                raise _fatal(OpenListTransferError(f"存储不支持上传：{text}", ERROR_STORAGE_READONLY))
            error = OpenListTransferError(f"OpenList 上传失败（code={code}）：{text}")
            error.retryable = code == 500 or code == 429
            error.rerun_dirs = code == 404
            raise error

    async def _repair_dirs(self, remote_path: str) -> None:
        """404 后重建父目录链（回退到根，逐级复核）。"""
        parent = remote_path.rsplit("/", 1)[0] or "/"
        segments = [segment for segment in parent.split("/") if segment]
        chain = ["/" + "/".join(segments[: index + 1]) for index in range(len(segments))]
        try:
            await self.ensure_dirs(chain)
            self._log("info", f"已重建目录链：{parent}")
        except OpenListTransferError as exc:
            self._log("warning", f"重建目录链失败：{exc.message}")

    async def _cleanup_partial(self, remote_path: str) -> None:
        """取消后尽力删除半截文件，失败只记日志。"""
        try:
            await self.api.remove_path(remote_path)
        except Exception as exc:  # noqa: BLE001 - 清理失败不影响取消语义
            self._log("warning", f"清理未完成文件失败（{remote_path}）：{exc}")


def _fatal(error: OpenListTransferError) -> OpenListTransferError:
    error.retryable = False  # type: ignore[attr-defined]
    return error


def _is_not_found(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "not found" in text or "object not found" in text or "目录不存在" in text


def _is_already_exists(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "exist" in text or "已存在" in text


def _safe_json(response: httpx.Response) -> Optional[dict]:
    try:
        payload = response.json()
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _response_message(response: httpx.Response) -> str:
    payload = _safe_json(response)
    if payload is not None:
        text = str(payload.get("message") or "").strip()
        if text:
            return text
    text = (response.text or "").strip()
    return text[:200]
