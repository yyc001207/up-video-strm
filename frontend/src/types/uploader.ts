/** 上传管理类型：上传目标是 OpenList（`fs/put`），本地目录结构原样保留。 */

/** 命名规则：`{season}`/`{episode}`/`{ext}` 模板；可附带自定义集数提取正则。 */
export interface UploadRenameRule {
  id: number
  name: string
  template: string
  /** 自定义集数提取正则（第 1 个分组为集号）；为空表示使用默认解析。 */
  episode_pattern: string | null
  created_time: string | null
  updated_time: string | null
}

export interface UploadRenameRuleCreate {
  name: string
  template: string
  /** 留空使用默认集数解析。 */
  episode_pattern?: string | null
}

export type UploadRenameRuleUpdate = Partial<UploadRenameRuleCreate>

/** 重命名预览请求/结果。 */
export interface UploadRenamePreviewRequest {
  filename: string
  season: number
  start_episode: number
  /** 留空时使用规则或默认集数解析。 */
  episode_pattern?: string | null
}

export interface UploadRenamePreviewResponse {
  matched: boolean
  reason?: string
  output_name?: string
  episode?: number
}

/** 上传任务。 */
import type { RunState } from './openlist'

export interface UploadTask {
  id: number
  name: string
  local_dir: string
  /** OpenList 远端目录绝对路径（以 `/` 开头，无尾斜杠），如 `/media/Show`。 */
  remote_dir: string
  /** 绑定的 OpenList 服务器 ID（单服务器项目自动绑定；历史数据可能为空）。 */
  server_id: number | null
  /** 服务器展示信息（后端返回 URL）。 */
  server_name: string | null
  season: number
  start_episode: number
  rename_rule_id: number | null
  rename_rule_name: string | null
  /** 任务状态：true 启用 / false 停用（与执行结果互相独立）。 */
  is_active: boolean
  /** 最近一次执行（列表接口返回；详情/创建接口不带此字段）。 */
  last_execution?: UploadExecutionSummary | null
  /** 运行状态与最近一次已结束的执行结果（任务层派生）。 */
  run_state?: RunState
  last_result?: string | null
  created_time: string | null
  updated_time: string | null
}

export interface UploadTaskCreate {
  name: string
  local_dir: string
  remote_dir: string
  /** 留空且仅有一个启用服务器时自动绑定。 */
  server_id?: number | null
  season: number
  start_episode: number
  rename_rule_id?: number | null
  /** 任务状态，新建默认启用。 */
  is_active?: boolean
}

export type UploadTaskUpdate = Partial<UploadTaskCreate>

// ---------------------------------------------------------------------------
// 执行与文件明细
// ---------------------------------------------------------------------------

/** 上传执行状态。 */
export type UploadExecutionStatus = 'running' | 'success' | 'fail' | 'cancelled'

/** 同名冲突策略：跳过 / 覆盖 / 追加后缀。 */
export type UploadConflictPolicy = 'skip' | 'overwrite' | 'suffix'

/** 上传执行记录（创建时固化任务参数，后续编辑任务不影响历史）。 */
export interface UploadExecution {
  id: number
  task_id: number
  task_name: string
  local_dir: string
  remote_dir: string
  /** 执行时服务器快照（旧执行为 null）。 */
  server_id: number | null
  season: number
  start_episode: number
  rename_rule_id: number | null
  template: string
  episode_pattern: string | null
  conflict_policy: UploadConflictPolicy
  concurrency: number
  retry_times: number
  dry_run: boolean
  status: UploadExecutionStatus
  file_total: number
  file_success: number
  file_skipped: number
  file_failed: number
  bytes_uploaded: number
  duration_seconds: number | null
  log_path: string | null
  started_time: string | null
  finished_time: string | null
  created_time: string | null
  error_code?: string | null
  error_message?: string | null
  /** 触发来源：manual 手动 / automation 自动追更触发 */
  trigger_source?: string | null
  trigger_ref?: string | null
  trigger_name?: string | null
}

/** 执行参数（批量创建时多任务共享）。 */
export interface UploadExecutionParams {
  conflict_policy: UploadConflictPolicy
  concurrency: number
  retry_times: number
  dry_run: boolean
}

export interface UploadExecutionCreate extends UploadExecutionParams {
  task_id: number
}

export interface UploadExecutionBatchCreate extends UploadExecutionParams {
  task_ids: number[]
}

/** 单个文件的处理明细。 */
export interface UploadFileRecord {
  id: number
  execution_id: number
  local_path: string
  remote_name: string
  /** 相对本地根目录的子目录（根层为 `''`）。 */
  relative_dir: string
  /** 远端完整路径（PUT 前写入，成功/跳过/失败都保留）。 */
  remote_path: string | null
  size: number
  md5: string
  status: 'pending' | 'uploading' | 'success' | 'skipped' | 'failed'
  phase: string
  reason: string | null
  remote_file_id: number | null
  replaced_file_id: number | null
  created_time: string | null
  updated_time: string | null
}

/** 运行详情帧（与后端 WS 推送保持一致）。 */
export interface UploadWsLogFrame {
  type: 'log'
  level: string
  message: string
  ts?: string | null
}

export interface UploadWsProgressData {
  total: number
  success: number
  skipped: number
  failed: number
  bytesUploaded: number
  current?: string
  currentDir?: string
}

export interface UploadWsProgressFrame {
  type: 'progress'
  data: UploadWsProgressData
}

export interface UploadWsStatusFrame {
  type: 'status'
  status: UploadExecutionStatus
  total?: number
  success?: number
  skipped?: number
  failed?: number
  bytes_uploaded?: number
}

export type UploadWsFrame = UploadWsLogFrame | UploadWsProgressFrame | UploadWsStatusFrame

/** 历史汇总：每个任务的最近一次执行与累计执行次数。 */
export interface UploadHistorySummaryItem {
  task_id: number
  task_name: string
  local_dir: string
  remote_dir: string
  season: number
  start_episode: number
  /** 任务状态：true 启用 / false 停用。 */
  is_active?: boolean
  /** 运行状态（任务层派生）：running 运行中 / idle 空闲 / never 未执行。 */
  run_state?: RunState
  /** 最近一次已结束的执行结果（运行中或无记录时为 null）。 */
  last_result?: string | null
  total_executions: number
  last_execution: UploadExecution | null
}




/** 任务列表回传的最近一次执行摘要（只用于「执行结果」列）。 */
export interface UploadExecutionSummary {
  id: number
  status: string
  started_time: string | null
  created_time: string | null
  finished_time: string | null
}
