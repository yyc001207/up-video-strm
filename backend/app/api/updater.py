"""应用更新路由：检查更新 / 下载安装包 / 下载进度 / 运行安装包。

GitHub 请求默认直连，失败后由业务层自动回退代理地址；
下载为后台任务，前端轮询 ``GET /api/updater/status`` 获取进度。
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.business import updater
from app.utils.responses import success_response

router = APIRouter()


class DownloadRequest(BaseModel):
    asset_name: Optional[str] = None


@router.get("/check", summary="检查更新（GitHub Release，直连失败自动切换代理）")
async def check_update():
    return success_response(data=await updater.check_for_update())


@router.post("/download", summary="下载最新 Release 安装包（后台任务，直连失败自动切换代理）")
async def download_update(data: Optional[DownloadRequest] = None):
    asset_name = data.asset_name if data is not None else None
    return success_response(data=await updater.start_download(asset_name))


@router.get("/status", summary="查询更新安装包下载进度")
async def download_status():
    return success_response(data=updater.get_status())


@router.post("/install", summary="运行已下载的更新安装包")
async def install_update():
    return success_response(data=updater.install_downloaded())
