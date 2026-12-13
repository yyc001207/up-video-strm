<script setup lang="ts">
/**
 * 自动追更 · 运行详情（/automation/realtime）。
 *
 * 页面骨架与 STRM / 云盘上传运行详情一致：工具条 → 进度摘要 → 日志终端。
 * 状态仍分三层、并列展示、互不冒充（推导见 `@/utils/automationState`）：
 * - 任务层：`GET /api/automation/active`（5s 轮询）→ 任务是否在跑、当前阶段、下一轮时间；
 * - 本轮层：WS live 帧 + 终态后 `GET /runs/{run_id}` → 轮次状态、计数、失败原因；
 * - 连接层：WS 连接状态 + 自动重连 → 只表达连接本身。
 *
 * 后端回放的历史帧带 `replay: true`，本页直接丢弃，避免把上一轮的终态当成本轮结束；
 * 最近一轮日志通过「查看最近一轮」按钮显式加载。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElNotification } from 'element-plus'
import { Clock, Delete, FolderOpened, Refresh, VideoPause } from '@element-plus/icons-vue'

import { automationApi, automationRunApi } from '@/api/automation'
import LogViewer from '@/components/LogViewer.vue'
import SearchInput from '@/components/SearchInput.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useLogDir } from '@/composables/useLogDir'
import { usePolling } from '@/composables/usePolling'
import { connectAutomationWs, disconnectWs, type WsState } from '@/utils/ws'
import { beijingMillis } from '@/utils/date'
import { clockText } from '@/utils/format'
import { deriveRunDetailView } from '@/utils/automationState'
import type { StatusTone } from '@/utils/status'
import { useRunningStore } from '@/stores/running'
import type { AutomationRunStatus, AutomationRuntimeState, AutomationTask, AutomationWsFrame } from '@/types/automation'

interface LogLine {
  seq: number
  level: string
  ts?: string
  message: string
}

type FilterLevel = 'all' | 'info' | 'warn' | 'error'

const MAX_LOG_LINES = 3000
const RUNTIME_POLL_MS = 5000
const RECONNECT_DELAYS = [1000, 3000, 5000, 5000, 5000]
const MAX_RECONNECT_ATTEMPTS = RECONNECT_DELAYS.length

/** 状态色调 → 胶囊配色（与 ui.scss 的 .pill--* 对齐）。 */
const TONE_CLASS: Record<StatusTone, string> = {
  success: 'pill--success',
  warning: 'pill--warn',
  danger: 'pill--fail',
  info: 'pill--info'
}

const route = useRoute()
const router = useRouter()
const runningStore = useRunningStore()
const { confirmDanger } = useConfirmAction()

const tasks = ref<AutomationTask[]>([])
const taskId = ref<number | null>(null)
const socket = ref<WebSocket | null>(null)
const connectionState = ref<WsState>('disconnected')
const reconnecting = ref(false)
const logLines = ref<LogLine[]>([])
const nextSeq = ref(1)
const autoScroll = ref(true)
const levelFilter = ref<FilterLevel>('all')
const keyword = ref('')
const loadingLatest = ref(false)

/** 任务层：运行态快照。 */
const runtime = ref<AutomationRuntimeState | null>(null)
/** 本轮层：当前/最近一轮。 */
const roundNo = ref(0)
const roundPhase = ref('')
const roundStatus = ref<AutomationRunStatus | null>(null)
const errorMessage = ref<string | null>(null)
const startedAt = ref<number | null>(null)
const now = ref(Date.now())

let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let reconnectAttempts = 0
let lastEndedRunId: number | null = null
let disposed = false

const currentTask = computed(() => tasks.value.find(item => item.id === taskId.value) ?? null)

const view = computed(() =>
  deriveRunDetailView({
    selected: taskId.value !== null,
    runtime: runtime.value,
    connection: connectionState.value,
    reconnecting: reconnecting.value,
    round: {
      status: roundStatus.value,
      phase: roundPhase.value === '' ? null : roundPhase.value,
      roundNo: roundNo.value
    }
  })
)

const elapsedText = computed(() => {
  const start = startedAt.value
  if (start === null) return '—'
  return clockText(Math.max(0, Math.floor((now.value - start) / 1000)))
})

const filteredLines = computed<LogLine[]>(() => {
  const level = levelFilter.value
  const needle = keyword.value.trim().toLowerCase()
  return logLines.value.filter(line => {
    if (level !== 'all') {
      // progress 级别的日志在过滤时归入 info，避免被「信息」过滤漏掉。
      const effective = line.level === 'progress' ? 'info' : line.level
      if (effective !== level) return false
    }
    if (needle !== '' && !line.message.toLowerCase().includes(needle)) return false
    return true
  })
})

const controlsDisabled = computed(() => taskId.value === null)

function resetLogs(): void {
  logLines.value = []
  nextSeq.value = 1
}

function appendLine(level: string, message: string, ts?: string): void {
  logLines.value.push({ seq: nextSeq.value, level, ts: formatLogTime(ts), message })
  nextSeq.value += 1
  if (logLines.value.length > MAX_LOG_LINES) {
    logLines.value.splice(0, logLines.value.length - MAX_LOG_LINES)
  }
}

/** 后端日志 ts 为 'YYYY-MM-DD HH:MM:SS'，终端内只展示时间部分。 */
function formatLogTime(value: string | undefined): string | undefined {
  if (value === undefined || value === '') return undefined
  const match = /(\d{2}:\d{2}:\d{2})/.exec(value)
  return match === null ? undefined : match[1]
}

function isTerminalStatus(value: string | undefined): value is AutomationRunStatus {
  return value === 'success' || value === 'partial' || value === 'fail' || value === 'cancelled'
}

function onFrame(frame: AutomationWsFrame): void {
  // 回放帧是上一轮的历史状态，丢弃，避免误判「本轮已结束」。
  if (frame.replay === true) return
  if (frame.type === 'log') {
    appendLine(frame.level || 'info', frame.message, frame.ts)
    return
  }
  if (frame.type === 'progress') {
    // v5.0.0 起进度帧只承载阶段性提示（待校验/可见性计数已下线），无需落状态
    return
  }
  if (frame.type === 'status') {
    if (frame.phase) roundPhase.value = frame.phase
    if (typeof frame.round_no === 'number') roundNo.value = frame.round_no
    if (isTerminalStatus(frame.status)) {
      handleRoundEnd(frame)
    }
    return
  }
  ElNotification({
    title: '自动追更异常终止',
    message: frame.message,
    type: 'error',
    duration: 0
  })
}

/** 单轮结束：记录终态明细，但不断开连接（任务可能仍在循环）。 */
function handleRoundEnd(frame: Extract<AutomationWsFrame, { type: 'status' }>): void {
  const status = frame.status as AutomationRunStatus
  roundStatus.value = status
  if (typeof frame.round_no === 'number') roundNo.value = frame.round_no
  if (frame.error_message) errorMessage.value = frame.error_message
  const runId = frame.run_id ?? null
  if (runId !== null && lastEndedRunId !== runId) {
    lastEndedRunId = runId
    void loadRunDetail(runId)
    ElMessage.info(status === 'success' ? '本轮执行完成，等待下一轮' : '本轮执行结束，正在等待下一轮或退避重试')
  }
  // 任务循环仍在继续：刷新快照以拿到下一轮时间/新阶段，连接保持不变。
  void refreshRuntime()
}

async function loadRunDetail(runId: number): Promise<void> {
  try {
    const res = await automationRunApi.getRun(runId)
    const detail = res.data
    if (detail === undefined || detail === null) return
    if (typeof detail.round_no === 'number') roundNo.value = detail.round_no
    if (isTerminalStatus(detail.status)) roundStatus.value = detail.status
    errorMessage.value = detail.error_message ?? null
  } catch {
    /* 拦截器已提示；保留 WS 帧里的字段 */
  }
}

async function refreshRuntime(): Promise<void> {
  if (taskId.value === null) return
  try {
    const res = await automationRunApi.active()
    const state = (res.data ?? []).find(item => item.task_id === taskId.value) ?? null
    runtime.value = state
    if (state?.started_time) startedAt.value = beijingMillis(state.started_time)
  } catch {
    /* 轮询失败不打断页面；保持当前快照 */
  }
}

async function loadTasks(silent = false): Promise<void> {
  try {
    // 运行详情只看历史与运行态：停用任务的运行记录同样需要能选中
    const res = await automationApi.listTasks({ page: 1, page_size: 100, task_status: 'all' })
    tasks.value = res.data ?? []
    if (taskId.value !== null && !tasks.value.some(item => item.id === taskId.value)) {
      taskId.value = null
    }
  } catch {
    if (!silent) ElMessage.error('加载自动追更任务失败')
  }
}

function clearReconnectTimer(): void {
  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
}

function disconnectSocket(): void {
  clearReconnectTimer()
  reconnecting.value = false
  if (socket.value !== null) {
    disconnectWs(socket.value)
    socket.value = null
  }
  connectionState.value = 'disconnected'
}

/** 连接断开时：任务仍在运行则按 1s/3s/5s 自动重连（最多 5 次）。 */
function scheduleReconnect(): void {
  if (disposed || taskId.value === null || runtime.value === null) return
  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    reconnecting.value = false
    ElMessage.warning('运行详情连接已断开，可点击「重连」重试')
    return
  }
  const delay = RECONNECT_DELAYS[reconnectAttempts]
  reconnectAttempts += 1
  reconnecting.value = true
  clearReconnectTimer()
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null
    if (disposed || taskId.value === null) return
    void refreshRuntime().then(() => {
      if (runtime.value !== null) subscribe()
    })
  }, delay)
}

function subscribe(): void {
  if (taskId.value === null) return
  clearReconnectTimer()
  if (socket.value !== null) {
    disconnectWs(socket.value)
    socket.value = null
  }
  connectionState.value = 'connecting'
  socket.value = connectAutomationWs(taskId.value, {
    onMessage: onFrame,
    onOpen: () => {
      connectionState.value = 'connected'
      reconnecting.value = false
      reconnectAttempts = 0
    },
    onClose: () => {
      socket.value = null
      connectionState.value = 'disconnected'
      if (disposed) return
      scheduleReconnect()
    },
    onError: () => {
      connectionState.value = 'disconnected'
    }
  })
}

function resetRoundState(): void {
  runtime.value = null
  roundNo.value = 0
  roundPhase.value = ''
  roundStatus.value = null
  errorMessage.value = null
  startedAt.value = null
  lastEndedRunId = null
  reconnectAttempts = 0
  resetLogs()
}

/** 选择任务后：先取运行快照，任务在运行则订阅 WS；否则保持空态并允许查看最近一轮。 */
async function openTask(): Promise<void> {
  if (disposed) return
  await Promise.all([refreshRuntime(), loadTasks(true)])
  if (disposed) return
  if (runtime.value !== null || currentTask.value?.is_running === true) {
    subscribe()
    return
  }
  disconnectSocket()
}

/** 显式加载最近一轮日志（替代旧的自动回放）。 */
async function loadLatestRound(): Promise<void> {
  if (taskId.value === null || loadingLatest.value) return
  loadingLatest.value = true
  try {
    const res = await automationRunApi.listRuns({ task_id: taskId.value, page: 1, page_size: 1 })
    const latest = (res.data ?? [])[0]
    if (latest === undefined) {
      ElMessage.info('还没有运行记录')
      return
    }
    const logs = await automationRunApi.runLogs(latest.id, 0, 2000)
    resetLogs()
    appendLine('info', `—— 第 ${latest.round_no} 轮历史日志（${latest.status}）——`)
    for (const line of logs.data.lines) {
      appendLine(line.level, line.message)
    }
    if (isTerminalStatus(latest.status)) roundStatus.value = latest.status
    roundNo.value = latest.round_no
    errorMessage.value = latest.error_message ?? null
    ElMessage.success(`已加载第 ${latest.round_no} 轮日志`)
  } catch {
    /* 拦截器已提示 */
  } finally {
    loadingLatest.value = false
  }
}

function handleReconnect(): void {
  if (taskId.value === null) return
  clearReconnectTimer()
  reconnectAttempts = 0
  void refreshRuntime().then(() => {
    if (runtime.value !== null) {
      subscribe()
    } else {
      ElMessage.info('任务当前未运行，可点击「查看最近一轮」或前往「运行记录」')
    }
  })
}

function handleClear(): void {
  resetLogs()
}

/** 停止执行入口：当前任务存在运行实例时可用（停止后本轮运行状态为已取消）。 */
const canStop = computed(() => taskId.value !== null && runtime.value !== null)
const stopping = ref(false)

async function handleStop(): Promise<void> {
  const id = taskId.value
  if (id === null || stopping.value) return
  const name = currentTask.value?.name || `任务 #${id}`
  const ok = await confirmDanger({
    title: '停止执行',
    message: `停止「${name}」的当前运行？本轮运行状态将更新为已取消，已上传/已生成的内容保留。`,
    confirmText: '停止执行',
    cancelText: '继续运行'
  })
  if (!ok) return
  stopping.value = true
  try {
    await automationRunApi.stop(id)
    ElMessage.success('已请求停止，本轮运行状态将更新为已取消')
    void runningStore.fetchCounts()
    await refreshRuntime()
  } catch {
    /* 拦截器已提示 */
  } finally {
    stopping.value = false
  }
}

const { open: openLogDir } = useLogDir('automation')
const openingLogDir = ref(false)

async function handleOpenLogDir(): Promise<void> {
  openingLogDir.value = true
  try {
    await openLogDir()
  } finally {
    openingLogDir.value = false
  }
}

function handleBackToExecution(): void {
  void router.push('/automation/execution')
}

watch(taskId, id => {
  disconnectSocket()
  resetRoundState()
  if (id !== null) void openTask()
})

/** 任务停止后（快照变空）主动断开连接；轮次结束不在这里。 */
watch(runtime, value => {
  if (value === null && connectionState.value === 'connected') {
    disconnectSocket()
    // 任务已停止：立即刷新顶栏运行胶囊
    void runningStore.fetchCounts()
  }
})

const runtimePoll = usePolling(refreshRuntime, { interval: RUNTIME_POLL_MS, visibleOnly: true })
const clockPoll = usePolling(
  () => {
    now.value = Date.now()
  },
  { interval: 1000, visibleOnly: false }
)

onMounted(async () => {
  await loadTasks(true)
  if (disposed) return
  const queryTaskId = Number(route.query.task_id)
  const preferred =
    Number.isInteger(queryTaskId) && queryTaskId > 0 && tasks.value.some(item => item.id === queryTaskId)
      ? queryTaskId
      : (tasks.value.find(item => item.is_running)?.id ?? tasks.value[0]?.id ?? null)
  runtimePoll.start()
  clockPoll.start()
  taskId.value = preferred
})

onBeforeUnmount(() => {
  disposed = true
  runtimePoll.stop()
  clockPoll.stop()
  disconnectSocket()
})
</script>

<template>
  <div class="page rt-page">
    <div class="rt-toolbar">
      <h1 class="rt-title">运行详情</h1>
      <select
        v-model="taskId"
        class="input rt-select auto-select"
        aria-label="选择自动追更"
        :disabled="tasks.length === 0"
      >
        <option :value="null" disabled>选择自动追更</option>
        <option v-for="task in tasks" :key="task.id" :value="task.id">
          {{ task.name }}{{ task.is_running ? '（运行中）' : '' }}
        </option>
      </select>
      <span class="pill chip--align" :class="TONE_CLASS[view.taskTone]"><i />{{ view.taskLabel }}</span>
      <span class="pill chip--align" :class="TONE_CLASS[view.roundTone]"><i />{{ view.roundLabel }}</span>
      <span class="pill chip--align" :class="TONE_CLASS[view.connectionTone]"><i />{{ view.connectionLabel }}</span>

      <div class="right">
        <button
          v-if="canStop"
          class="btn btn--sm btn--danger"
          type="button"
          :disabled="stopping"
          title="停止执行（本轮运行状态将更新为已取消）"
          @click="handleStop"
        >
          <el-icon :size="14"><VideoPause /></el-icon>
          {{ stopping ? '停止中…' : '停止执行' }}
        </button>
        <button
          class="btn btn--sm btn--ghost"
          type="button"
          :disabled="!view.canReconnect"
          @click="handleReconnect"
        >
          <el-icon :size="14"><Refresh /></el-icon>
          重连
        </button>
        <button
          class="btn btn--sm btn--ghost"
          type="button"
          :disabled="controlsDisabled || loadingLatest"
          @click="loadLatestRound"
        >
          <el-icon :size="14"><Clock /></el-icon>
          查看最近一轮
        </button>
        <button class="btn btn--sm btn--ghost" type="button" :disabled="controlsDisabled" @click="handleClear">
          <el-icon :size="14"><Delete /></el-icon>
          清空
        </button>
        <button class="btn btn--sm btn--ghost" type="button" :disabled="openingLogDir" @click="handleOpenLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
      </div>
    </div>

    <div v-if="errorMessage" class="rt-error">本轮失败：{{ errorMessage }}</div>

    <section class="panel rt-stats">
      <div class="rt-figures">
        <div class="figure">
          <span class="k">当前轮次</span>
          <span class="v">{{ roundNo || '—' }}</span>
          <span class="sub">{{ view.roundLabel }}</span>
        </div>
        <div class="figure">
          <span class="k">当前阶段</span>
          <span class="v v--text">{{ view.phaseLabel }}</span>
          <span class="sub">{{ view.taskLabel }}</span>
        </div>
        <div class="figure">
          <span class="k">本轮状态</span>
          <span class="v v--text">{{ view.roundLabel }}</span>
          <span class="sub">{{ currentTask?.name || '—' }}</span>
        </div>
        <div class="figure">
          <span class="k">用时</span>
          <span class="v">{{ elapsedText }}</span>
          <span class="sub">{{ view.nextRoundText || '暂无下一轮计划' }}</span>
        </div>
      </div>

      <div class="rt-side">
        <div class="row">
          <span class="k">执行状态</span>
          <span class="v truncate" :title="view.taskLabel">{{ view.taskLabel }}</span>
        </div>
        <div class="row">
          <span class="k">当前任务</span>
          <span class="v truncate" :title="currentTask?.name">{{ currentTask?.name || '—' }}</span>
        </div>
        <div class="row">
          <span class="k">连接</span>
          <span class="v">{{ view.connectionLabel }}</span>
        </div>
      </div>
    </section>

    <section class="panel log-shell">
      <div class="log-toolbar">
        <span class="log-title">实时日志</span>
        <select v-model="levelFilter" class="input log-level" aria-label="日志级别" :disabled="controlsDisabled">
          <option value="all">全部级别</option>
          <option value="info">信息</option>
          <option value="warn">警告</option>
          <option value="error">错误</option>
        </select>
        <div class="log-search">
          <SearchInput v-model="keyword" size="small" placeholder="筛选关键字" :disabled="controlsDisabled" />
        </div>
        <span class="sub-meta">{{ filteredLines.length }} 行</span>
        <div class="right">
          <button class="btn btn--sm btn--ghost" type="button" @click="handleBackToExecution">
            返回开始执行
          </button>
        </div>
      </div>
      <div class="panel-body log-body">
        <LogViewer
          v-model:auto-scroll="autoScroll"
          :lines="filteredLines"
          :max-lines="MAX_LOG_LINES"
          :empty-text="view.emptyText"
        />
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
.auto-select {
  width: 220px;
}

.chip--align {
  height: 24px;
}

.rt-error {
  flex: none;
  padding: 10px 14px;
  border: 1px solid var(--danger-bg);
  border-radius: var(--r);
  background: var(--danger-bg);
  color: var(--danger);
  font-size: 12.5px;
  line-height: 1.6;
}

.figure .v--text {
  font-size: 16px;
  letter-spacing: 0;
}

@media (max-width: 860px) {
  .auto-select {
    width: 160px;
  }
}
</style>
