/**
 * 状态映射常量（唯一来源）。
 *
 * 只放「状态 → 文案/色调」这类纯数据；筛选选项（`STATUS_OPTIONS`）与页面专属文案
 * 仍保留在各自页面，避免把业务差异抹平。
 */
import type { AutomationRunStatus } from '@/types/automation'
import type { WsState } from '@/utils/ws'

/** 标签/状态色调，与 Element Plus 的 `el-tag` type 对齐。 */
export type StatusTone = 'success' | 'warning' | 'danger' | 'info'

/** 任务状态（`is_active`）文案：三个模块的任务列表共用。 */
export const TASK_STATUS_LABELS = {
  enabled: '启用',
  disabled: '停用'
} as const

/** 任务状态筛选选项：顺序固定「全部任务 / 启用任务 / 停用任务」。 */
export const TASK_STATUS_FILTER_OPTIONS = [
  { label: '全部任务', value: 'all' },
  { label: '启用任务', value: 'enabled' },
  { label: '停用任务', value: 'disabled' }
]

/** 执行结果（已结束的执行）：成功 / 失败 / 已取消（自动追更轮次另有「部分成功」）。 */
export const EXECUTION_RESULT_LABELS = {
  success: '成功',
  fail: '失败',
  cancelled: '已取消'
} as const

/** 运行状态（任务层派生）：运行中 / 空闲 / 未执行。 */
export const RUN_STATE_LABELS = {
  running: '运行中',
  idle: '空闲',
  never: '未执行'
} as const

/** 运行状态文案（缺省字段按「空闲」兜底，避免旧数据无值）。 */
export function runStateText(state?: string | null): string {
  if (state === 'running') return RUN_STATE_LABELS.running
  if (state === 'never') return RUN_STATE_LABELS.never
  return RUN_STATE_LABELS.idle
}

/** 运行状态胶囊色调：运行中蓝点、空闲灰、未执行更浅。 */
export function runStateTone(state?: string | null): string {
  if (state === 'running') return 'pill--running'
  if (state === 'never') return 'pill--cancelled'
  return 'pill--idle'
}

/** 运行状态筛选选项（不含「全部」，留空即全部）。 */
export const RUN_STATE_FILTER_OPTIONS = [
  { label: RUN_STATE_LABELS.running, value: 'running' },
  { label: RUN_STATE_LABELS.idle, value: 'idle' },
  { label: RUN_STATE_LABELS.never, value: 'never' }
]

/**
 * 一级概览的执行结果筛选选项：一个状态一个选项，不再用「异常」合并失败与已取消。
 * 不含「全部」——除任务状态外，选择框留空即表示查全部（占位文案负责提示）。
 */
export const EXECUTION_RESULT_FILTER_OPTIONS = [
  { label: '成功', value: 'success' },
  { label: '失败', value: 'fail' },
  { label: '已取消', value: 'cancelled' }
]

/** 二级执行记录的筛选选项：与概览同一套取值，同样不提供「全部」（留空即全部）。 */
export const EXECUTION_DETAIL_FILTER_OPTIONS = [
  { label: '成功', value: 'success' },
  { label: '失败', value: 'fail' },
  { label: '已取消', value: 'cancelled' }
]

/** 自动追更任务的执行结果筛选选项：多「部分成功」。 */
export const AUTOMATION_RESULT_FILTER_OPTIONS = [
  { label: '成功', value: 'success' },
  { label: '部分成功', value: 'partial' },
  { label: '失败', value: 'fail' },
  { label: '已取消', value: 'cancelled' }
]

/** 自动追更轮次的执行结果筛选选项：比其他模块多「部分成功」，同样不含「全部」。 */
export const AUTOMATION_RUN_FILTER_OPTIONS = [
  { label: '运行中', value: 'running' },
  { label: '成功', value: 'success' },
  { label: '部分成功', value: 'partial' },
  { label: '失败', value: 'fail' },
  { label: '已取消', value: 'cancelled' }
]

/** 上传执行内单个文件的状态文案（文件级表格）。 */
export const UPLOAD_RECORD_STATUS_LABELS: Record<string, string> = {
  pending: '待处理',
  uploading: '上传中',
  success: '成功',
  skipped: '跳过',
  failed: '失败'
}

/** 自动追更阶段文案：开始执行页 / 运行详情页共用。 */
export const PHASE_LABELS: Record<string, string> = {
  starting: '准备中',
  waiting_idle: '等待 A/B 空闲',
  waiting_upload: '上传中',
  preheating_openlist: '预热 OpenList 目录',
  /** 历史阶段：v5.0.0 已取消「等待可见」，仅用于旧运行记录回显。 */
  waiting_openlist_check: '校验 OpenList 可见性（历史）',
  waiting_openlist_task: 'STRM 调度中',
  interval: '等待下一轮',
  backoff: '失败退避中',
  idle: '空闲等待',
  stopped: '已停止',
  done: '已结束'
}

/**
 * 自动追更阶段文案（运行记录页）：历史页用词与实时页不同，保持原文，不做统一改写。
 */
export const PHASE_LABELS_HISTORY: Record<string, string> = {
  starting: '启动中',
  waiting_idle: '等待空闲',
  waiting_upload: '等待上传完成',
  preheating_openlist: '预热 OpenList 目录',
  /** 历史阶段：v5.0.0 已取消，仅用于旧运行记录回显。 */
  waiting_openlist_check: '等待 OpenList 可见（历史）',
  waiting_openlist_task: '等待 STRM 完成',
  interval: '轮次间隔',
  backoff: '失败退避',
  idle: '空闲等待',
  stopped: '已停止',
  done: '本轮完成'
}

/** WebSocket 连接状态文案与色调（三个运行详情页共用）。 */
export const CONNECTION_META: Record<WsState, { label: string; tone: StatusTone }> = {
  connecting: { label: '连接中', tone: 'info' },
  connected: { label: '已连接', tone: 'success' },
  disconnected: { label: '未连接', tone: 'danger' }
}

/** 自动追更轮次状态文案（运行记录与运行详情共用）。 */
export const AUTOMATION_RUN_STATUS_LABELS: Record<AutomationRunStatus, string> = {
  running: '运行中',
  success: '成功',
  partial: '部分成功',
  fail: '失败',
  cancelled: '已取消'
}
