/** 应用更新接口：检查 GitHub Release、下载/运行安装包。 */

import request from './index'
import type { ApiRes } from '@/types/desktop'
import type {
  UpdateCheckResult,
  UpdateDownloadStatus,
  UpdateInstallResult
} from '@/types/updater'

export const updaterApi = {
  /** 检查更新：后端默认直连 GitHub API，失败后自动切换代理地址。 */
  check(): Promise<ApiRes<UpdateCheckResult>> {
    return request.get('/updater/check', { timeout: 45000 })
  },
  /** 启动后台下载最新 Release 安装包；已有下载任务时返回当前状态。 */
  download(assetName: string): Promise<ApiRes<UpdateDownloadStatus>> {
    return request.post('/updater/download', { asset_name: assetName })
  },
  /** 轮询下载进度（静默，不弹全局错误提示）。 */
  status(): Promise<ApiRes<UpdateDownloadStatus>> {
    return request.get('/updater/status', { silent: true })
  },
  /** 运行已下载的安装包（Windows；安装程序会提示关闭当前应用）。 */
  install(): Promise<ApiRes<UpdateInstallResult>> {
    return request.post('/updater/install')
  }
}
