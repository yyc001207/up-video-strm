/** 自动追更（模块 C）类型定义：任务、绑定选项与运行记录。
 *
 * v5.0.0 起取消「校验目录」与「OpenList 可见性等待」：B 上传完成后预热目标目录再触发 A。 */

export type AutomationOpenListMode = 'incremental' | 'full' | 'strm_only'

/** 自动追更（列表 / 详情）。时间字段由后端按北京时间格式化为字符串。 */
export interface AutomationTask {
  id: number
  name: string
  upload_task_id: number
  upload_task_name: string
  openlist_task_id: number
  openlist_task_name: string
  upload_concurrency: number
  upload_retry_times: number
  openlist_mode: AutomationOpenListMode
  idle_wait_timeout: number
  stage_timeout: number
  interval_seconds: number
  last_round_no: number
  consecutive_failures: number
  scan_time: string | null
  /** 最近一次运行时间（无运行记录时为 null） */
  last_run_time: string | null
  is_running: boolean
  /** 任务状态：true 启用 / false 停用（与运行状态互相独立）。 */
  is_active: boolean
  /** 运行状态（任务层派生）：running 运行中 / idle 空闲 / never 未执行。 */
  run_state?: 'running' | 'idle' | 'never'
  /** 最近一轮已结束的执行结果（运行中或无记录时为 null）。 */
  last_result?: string | null
  created_time: string | null
  updated_time: string | null
}

/** 新建 / 编辑提交字段（选择框未选中时为 null，避免回显 0）。 */
export interface AutomationTaskPayload {
  name: string
  upload_task_id: number | null
  openlist_task_id: number | null
  upload_concurrency: number
  upload_retry_times: number
  openlist_mode: AutomationOpenListMode
  /** 任务状态：新建默认启用，编辑时可切换。 */
  is_active?: boolean
}

export type AutomationTaskSaveResult = AutomationTask

export interface AutomationUploadTaskOption {
  id: number
  name: string
  remote_dir: string
  server_id: number | null
  bound_by: string | null
}

export interface AutomationOpenListTaskOption {
  id: number
  name: string
  process_path: string
  output_dir: string
  server_id: number | null
  bound_by: string | null
}

export interface AutomationBindOptions {
  upload_tasks: AutomationUploadTaskOption[]
  openlist_tasks: AutomationOpenListTaskOption[]
}

// ---------- 开始执行 / 运行历史 / 运行详情（阶段③） ----------

export type AutomationRunStatus = 'running' | 'success' | 'partial' | 'fail' | 'cancelled'

/** 自动追更一轮运行记录。 */
export interface AutomationRun {
  id: number
  task_id: number
  task_name: string
  round_no: number
  status: AutomationRunStatus
  phase: string
  upload_execution_id: number | null
  openlist_execution_id: number | null
  new_file_count: number
  pending_file_count: number
  checked_file_count: number
  skipped_file_count: number
  wait_seconds: number
  idle_wait_seconds: number
  missed_files: string[]
  error_code: string | null
  error_message: string | null
  log_path: string | null
  started_time: string | null
  finished_time: string | null
  created_time: string | null
  upload: AutomationExecutionBrief | null
  openlist: AutomationExecutionBrief | null
}

/** 运行记录关联的 A/B 执行摘要。 */
export interface AutomationExecutionBrief {
  id: number
  status: string
  error_code: string | null
  error_message: string | null
  started_time: string | null
  finished_time: string | null
  log_path: string | null
  file_total?: number
  file_success?: number
  file_skipped?: number
  file_failed?: number
}

/** 运行中的自动追更（进程内运行态快照）。 */
export interface AutomationActiveTask {
  task_id: number
  task_name: string | null
  phase: string | null
  run_id: number | null
  round_no: number | null
  next_round_at: string | null
  log_path: string | null
  started_time: string | null
}

/** 开始执行页的执行参数：写入所选任务并持续生效，留空沿用任务当前值。 */
export interface AutomationStartPayload {
  idle_wait_timeout?: number
  stage_timeout?: number
  interval_seconds?: number
}

export interface AutomationBatchStartItem {
  task_id: number
  ok: boolean
  message: string
}

export interface AutomationRunLogLine {
  index: number
  level: string
  message: string
}

export interface AutomationRunLogResult {
  total: number
  lines: AutomationRunLogLine[]
}

/** 自动追更 WS 帧：日志 / 进度 / 状态 / 异常通知。 */
export type AutomationWsFrame =
  | { type: 'log'; level: string; message: string; ts: string; replay?: boolean }
  | { type: 'progress'; data: Record<string, unknown>; replay?: boolean }
  | {
      type: 'status'
      status?: string
      run_id?: number
      round_no?: number
      phase?: string
      error_code?: string | null
      error_message?: string | null
      replay?: boolean
    }
  | { type: 'alert'; status?: string; message: string; task_id?: number; replay?: boolean }

/** 任务运行态快照（`GET /api/automation/active` 单条，代码内简称 runtime）。 */
export type AutomationRuntimeState = AutomationActiveTask
