/** OpenList STRM 生成相关类型定义（与后端 openlist 模块字段保持一致）。 */

/** 后端统一响应包装：code===200 时 data 为业务数据。 */
export interface Res<T = unknown> {
  code: number
  msg?: string
  data: T
  total?: number
}

export interface OpenListServer {
  id: number
  server_url: string
  parent_dirs: string[]
  is_active: boolean
  has_token: boolean
}

export interface OpenListServerCreate {
  server_url: string
  token?: string
  parent_dirs?: string[]
  skip_validation?: boolean
}

export interface OpenListServerUpdate {
  server_url?: string
  token?: string
  is_active?: boolean
  parent_dirs?: string[]
  skip_validation?: boolean
}

/** 服务器连通性测试结果。 */
export interface ServerConnectionTestResult {
  message: string
}

export interface OpenListConfig {
  id: number | null
  servers: OpenListServer[]
  video_formats: string
  subtitle_formats: string
  max_concurrent: number
  pause_count: number
  pause_time: string
  disable_ssl_verify: boolean
  output_dir_prefix: string
  output_root: string
  openlist_remote_prefix: string
}

/** 任务状态筛选：enabled 启用（页面默认）/ disabled 停用 / all 全部。 */
export type TaskStatusFilter = 'enabled' | 'disabled' | 'all'

/** 运行状态（任务层派生）：running 运行中 / idle 空闲 / never 未执行。 */
export type RunState = 'running' | 'idle' | 'never'

export interface OpenListTask {
  id: number
  server_id: number | null
  server_url: string
  name: string
  output_dir: string
  process_path: string
  pause_count: number | null
  pause_time: string | null
  /** 任务状态：true 启用 / false 停用（与执行状态互相独立）。 */
  is_active: boolean
  /** 运行状态与最近一次已结束的执行结果（列表接口返回）。 */
  run_state?: RunState
  last_result?: string | null
  created_time: string | null
  updated_time: string | null
  last_execution: OpenListExecution | null
}

export type ExecutionStatus = 'running' | 'success' | 'fail' | 'cancelled'

export interface OpenListExecution {
  id: number
  task_id: number
  task_name: string
  process_path: string
  output_dir: string
  server_id: number | null
  status: ExecutionStatus
  video_success_count: number
  video_total_count: number
  subtitle_success_count: number
  subtitle_total_count: number
  is_incremental: boolean
  is_force: boolean
  strm_only: boolean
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

/** 目录执行单元：云端处理路径 + 输出目录。 */
export interface DirExecutionItem {
  path: string
  output_dir: string
}

export interface BatchDirExecutionParams {
  dirs: DirExecutionItem[]
  is_incremental: boolean
  is_force: boolean
  strm_only: boolean
}

/** 服务器路径下一级子目录（缓存条目）。 */
export interface ServerDirItem {
  name: string
  path: string
  modified: string | null
}

export interface OpenListLog {
  id: number
  execution_id: number
  log_level: 'info' | 'warn' | 'error' | 'progress'
  content: string
  metadata: Record<string, unknown> | null
  created_time: string | null
}

/** 单个任务的执行统计（后端聚合，供运行记录一级列表使用）。 */
export interface HistorySummaryStats {
  /** 执行总次数 */
  total_executions: number
  /** 成功次数 */
  successful_executions: number
  /** 失败次数 */
  failed_executions: number
  /** 累计视频总数 */
  total_videos: number
  /** 累计成功视频数 */
  total_video_success: number
}

export interface HistorySummaryItem {
  task_id: number
  task_name: string
  output_dir: string
  process_path: string
  /** 任务状态（「目录执行」汇总行没有任务，返回 null）。 */
  is_active?: boolean | null
  /** 运行状态（任务层派生）：running 运行中 / idle 空闲 / never 未执行。 */
  run_state?: RunState
  /** 最近一次已结束的执行结果（运行中或无记录时为 null）。 */
  last_result?: string | null
  execution: OpenListExecution | null
  /** 执行统计，旧接口未返回时按 0 处理 */
  stats?: HistorySummaryStats
}

/** 运行记录概览计数（服务端按全部任务统计，不受筛选影响） */
export interface HistoryOverviewMeta {
  total: number
  with_record: number
  abnormal: number
}

/** WebSocket 实时帧（按 type 分派）。 */
export interface WsLogFrame {
  type: 'log'
  level: 'info' | 'warn' | 'error' | 'progress'
  message: string
  ts: string
}

export interface WsProgressFrame {
  type: 'progress'
  data: {
    totalVideos: number
    successVideos: number
    totalSubtitles: number
    successSubtitles: number
  }
}

export interface WsStatusFrame {
  type: 'status'
  status: ExecutionStatus
  video_success_count: number
  video_total_count: number
  subtitle_success_count: number
  subtitle_total_count: number
}

export type WsFrame = WsLogFrame | WsProgressFrame | WsStatusFrame


