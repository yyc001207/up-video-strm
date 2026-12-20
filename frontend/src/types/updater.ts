/** 应用更新接口类型（与后端 /api/updater 字段保持一致）。 */

export interface UpdateAsset {
  name: string
  size: number
  digest: string
}

export interface UpdateCheckResult {
  current_version: string
  latest_version: string
  has_update: boolean
  release_name: string
  tag_name: string
  release_url: string
  published_at: string
  notes: string
  asset: UpdateAsset | null
  /** direct / proxy */
  source: string
  source_label: string
}

export interface UpdateDownloadStatus {
  state: 'idle' | 'downloading' | 'done' | 'error'
  version: string
  asset_name: string
  received: number
  total: number
  percent: number
  source: string
  source_label: string
  path: string
  message: string
}

export interface UpdateInstallResult {
  started: boolean
  path: string
  message: string
}
