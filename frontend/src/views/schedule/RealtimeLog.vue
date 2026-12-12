<script setup lang="ts">
/**
 * 运行详情（/schedule/realtime）
 *
 * 三段式布局：顶部进度摘要（状态 / 连接状态 / 视频与字幕进度 / 耗时）、
 * 日志工具条（级别过滤 / 关键字 / 清屏 / 下载）、可复用日志终端（LogViewer）。
 *
 * 启动时序（与旧实现保持一致）：路由 query 传入 `execs` 与 `server`；
 * launch=true 的执行先建立 WebSocket（可先看到启动前的日志），连接建立后再调用
 * store.startExecution({ execution_id, task_id }) 真正启动任务；
 * launch=false 的执行只连接查看已运行的日志，不触发启动。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, FolderOpened, Refresh, Search } from '@element-plus/icons-vue'

import { desktopApi } from '@/api/desktop'
import LogViewer from '@/components/LogViewer.vue'
import StatusPill from '@/components/StatusPill.vue'
import { connectWs, disconnectWs, type WsState } from '@/utils/ws'
import { beijingMillis } from '@/utils/date'
import { clockText } from '@/utils/format'
import { CONNECTION_META } from '@/utils/status'
import { openlistApi } from '@/api/openlist'
import type {
  ExecutionStatus,
  OpenListExecution,
  WsFrame,
  WsLogFrame,
  WsProgressFrame,
  WsStatusFrame
} from '@/types/openlist'
import { useOpenlistStore } from '@/stores/openlist'

/** 单条日志（与 LogViewer 的 LogLine 契约一致）。 */
interface LogLine {
  seq: number
  level: string
  ts?: string
  message: string
}

/** 路由 query 中的执行项（由「开始执行」页跳转时传入）。 */
interface QueryExecution {
  executionId: number
  taskId: number | null
  taskName: string
  launch: boolean
}

/** 已解析出的连接目标（taskId 已在必要时回退到运行记录）。 */
interface OpenTarget {
  executionId: number
  taskId: number
  taskName: string
  launch: boolean
  running: OpenListExecution | undefined
}

/** 等待 WebSocket 建立后再启动的启动参数。 */
interface PendingLaunch {
  executionId: number
  taskId: number
}

type ProgressSnapshot = WsProgressFrame['data']

type FilterLevel = 'all' | 'info' | 'warn' | 'error'

/** 本地日志上限（与 LogViewer 默认值保持一致）。 */
const MAX_LOG_LINES = 3000

/**
 * 已启动执行的持久化 key：刷新页面时避免对同一批执行重复调用 start（后端无防重）。
 * 使用 sessionStorage，仅当前标签页有效。
 */
const LAUNCHED_STORAGE_KEY = 'up-strm:launched-executions'

const route = useRoute()
const store = useOpenlistStore()
const router = useRouter()

const socket = ref<WebSocket | null>(null)
const connectionState = ref<WsState>('disconnected')
const selectedExecutionId = ref<number | null>(null)
const selectedExecutionName = ref('')
/** 已真正启动过的执行，避免切换 / 刷新 / 重连时重复启动（后端创建记录即为 running，无法据此判断）。 */
const launchedIds = ref<number[]>(loadLaunchedIds())
const pendingLaunch = ref<PendingLaunch | null>(null)
const launching = ref(false)
const batchExecutions = ref<QueryExecution[]>([])

const logLines = ref<LogLine[]>([])
const nextSeq = ref(1)
const autoScroll = ref(true)
const levelFilter = ref<FilterLevel>('all')
const keyword = ref('')
const opening = ref(false)

const progress = ref<ProgressSnapshot>({
  totalVideos: 0,
  successVideos: 0,
  totalSubtitles: 0,
  successSubtitles: 0
})
const finalStatus = ref<ExecutionStatus | null>(null)
const startedAt = ref<number | null>(null)
const finishedAt = ref<number | null>(null)
const now = ref(Date.now())

let timer: ReturnType<typeof setInterval> | null = null
/** 组件已卸载标记：避免异步初始化在卸载后仍建立连接 / 改写状态。 */
let disposed = false

function emptyProgress(): ProgressSnapshot {
  return { totalVideos: 0, successVideos: 0, totalSubtitles: 0, successSubtitles: 0 }
}

function toNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
}

function loadLaunchedIds(): number[] {
  try {
    const raw = sessionStorage.getItem(LAUNCHED_STORAGE_KEY)
    if (raw === null) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    const ids: number[] = []
    for (const value of parsed) {
      const id = toNumber(value)
      if (id !== null) ids.push(id)
    }
    return ids
  } catch {
    return []
  }
}

function persistLaunchedIds(): void {
  try {
    sessionStorage.setItem(LAUNCHED_STORAGE_KEY, JSON.stringify(launchedIds.value))
  } catch {
    /* 存储不可用时忽略，只影响刷新后的去重 */
  }
}

/** 解析路由 query 中的 execs（容错数字 / 字符串形式的 id）。 */
function parseExecutions(raw: unknown): QueryExecution[] {
  if (typeof raw !== 'string' || raw.trim() === '') return []
  try {
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    const list: QueryExecution[] = []
    for (const item of parsed) {
      if (item === null || typeof item !== 'object') continue
      const record = item as Record<string, unknown>
      const executionId = toNumber(record.executionId)
      if (executionId === null) continue
      list.push({
        executionId,
        taskId: toNumber(record.taskId),
        taskName: typeof record.taskName === 'string' ? record.taskName : '',
        launch: record.launch === true
      })
    }
    return list
  } catch {
    return []
  }
}

function parseTime(value: string | null | undefined): number | null {
  if (!value) return null
  return beijingMillis(value)
}

/** 后端日志 ts 为 'YYYY-MM-DD HH:MM:SS'，终端内只展示时间部分。 */
function formatLogTime(value: string | null | undefined): string | undefined {
  if (value === null || value === undefined) return undefined
  const match = /(\d{2}:\d{2}:\d{2})/.exec(value)
  return match === null ? undefined : match[1]
}

const executionOptions = computed<{ id: number; name: string }[]>(() => {
  const options: { id: number; name: string }[] = []
  const known = new Set<number>()
  for (const item of batchExecutions.value) {
    options.push({ id: item.executionId, name: item.taskName || `执行 #${item.executionId}` })
    known.add(item.executionId)
  }
  for (const execution of store.runningExecutions) {
    if (known.has(execution.id)) continue
    options.push({ id: execution.id, name: execution.task_name || `执行 #${execution.id}` })
    known.add(execution.id)
  }
  const selected = selectedExecutionId.value
  if (selected !== null && !known.has(selected)) {
    options.push({ id: selected, name: selectedExecutionName.value || `执行 #${selected}` })
  }
  return options
})

const connectionMeta = computed(() => CONNECTION_META[connectionState.value])

const currentStatus = computed<ExecutionStatus>(() => finalStatus.value ?? 'running')

/** 执行状态文案（进度卡与筛选一致，不依赖 StatusDot）。 */
const STATUS_TEXT: Record<ExecutionStatus, string> = {
  running: '运行中',
  success: '成功',
  fail: '失败',
  cancelled: '已取消'
}

const statusText = computed(() =>
  selectedExecutionId.value === null ? '—' : STATUS_TEXT[currentStatus.value]
)

const showStatus = computed(
  () => selectedExecutionId.value !== null && (finalStatus.value !== null || connectionState.value !== 'disconnected')
)

const canReconnect = computed(
  () => selectedExecutionId.value !== null && connectionState.value === 'disconnected' && finalStatus.value === null
)

/** 视频进度百分比：无总数时按 0 处理并隐藏环形进度。 */
const videoPercent = computed(() => {
  const total = progress.value.totalVideos
  if (!total) return 0
  return Math.round((progress.value.successVideos / total) * 100)
})

/** 字幕进度百分比。 */
const subtitlePercent = computed(() => {
  const total = progress.value.totalSubtitles
  if (!total) return 0
  return Math.round((progress.value.successSubtitles / total) * 100)
})


const elapsedText = computed(() => {
  const start = startedAt.value
  if (start === null) return '—'
  const end = finishedAt.value ?? now.value
  const seconds = Math.max(0, Math.floor((end - start) / 1000))
  return clockText(seconds)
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

const emptyText = computed(() => {
  if (selectedExecutionId.value === null) return '请从「开始执行」页启动任务，或在顶部选择执行记录'
  if (finalStatus.value !== null) return '该执行已结束，可前往「运行记录」查看完整日志'
  if (connectionState.value === 'connected') return '等待日志输出…'
  return '暂无日志'
})

function findRunningExecution(executionId: number): OpenListExecution | undefined {
  return store.runningExecutions.find(item => item.id === executionId)
}

function findBatchItem(executionId: number): QueryExecution | undefined {
  return batchExecutions.value.find(item => item.executionId === executionId)
}

function buildTarget(
  executionId: number,
  taskId: number | null,
  taskName: string,
  launch: boolean
): OpenTarget {
  const running = findRunningExecution(executionId)
  const effectiveTaskId = taskId !== null && taskId > 0 ? taskId : running?.task_id ?? 0
  const name = taskName.trim() !== '' ? taskName : running?.task_name ?? ''
  return {
    executionId,
    taskId: effectiveTaskId,
    taskName: name !== '' ? name : `执行 #${executionId}`,
    launch,
    running
  }
}

/** launch=true 且本次页面尚未启动过该执行时才需要启动。 */
function needLaunch(target: OpenTarget): boolean {
  return target.launch && !launchedIds.value.includes(target.executionId)
}

function markLaunched(executionId: number): void {
  if (launchedIds.value.includes(executionId)) return
  launchedIds.value.push(executionId)
  persistLaunchedIds()
}

function removeBatchItem(executionId: number): void {
  batchExecutions.value = batchExecutions.value.filter(item => item.executionId !== executionId)
}

function disconnectSocket(): void {
  if (socket.value !== null) {
    disconnectWs(socket.value)
    socket.value = null
  }
}

function appendLog(frame: WsLogFrame): void {
  logLines.value.push({
    seq: nextSeq.value,
    level: frame.level,
    ts: formatLogTime(frame.ts),
    message: frame.message
  })
  nextSeq.value += 1
  if (logLines.value.length > MAX_LOG_LINES) {
    logLines.value.splice(0, logLines.value.length - MAX_LOG_LINES)
  }
}

function handleFrame(frame: WsFrame): void {
  if (frame.type === 'log') {
    appendLog(frame)
    return
  }
  if (frame.type === 'progress') {
    progress.value = { ...frame.data }
    return
  }
  handleStatusFrame(frame)
}

function handleStatusFrame(frame: WsStatusFrame): void {
  progress.value = {
    totalVideos: frame.video_total_count,
    successVideos: frame.video_success_count,
    totalSubtitles: frame.subtitle_total_count,
    successSubtitles: frame.subtitle_success_count
  }
  if (frame.status === 'running') return

  finalStatus.value = frame.status
  finishedAt.value = Date.now()
  pendingLaunch.value = null
  disconnectSocket()
  connectionState.value = 'disconnected'
  const executionId = selectedExecutionId.value
  if (executionId !== null) removeBatchItem(executionId)
  void store.fetchRunning().catch(() => {
    /* 请求拦截器已提示 */
  })
  ElMessage.info(
    frame.status === 'success' ? '任务执行完成，可前往「运行记录」查看日志' : '任务执行已结束，可前往「运行记录」查看日志'
  )
}

async function launchIfPending(): Promise<void> {
  const pending = pendingLaunch.value
  if (pending === null || launching.value) return
  launching.value = true
  try {
    await store.startExecution({
      execution_id: pending.executionId,
      task_id: pending.taskId
    })
    markLaunched(pending.executionId)
    pendingLaunch.value = null
    const running = findRunningExecution(pending.executionId)
    startedAt.value = parseTime(running?.started_time ?? null) ?? Date.now()
    if (finalStatus.value === null) ElMessage.success('任务已开始执行')
  } catch {
    ElMessage.error('任务启动失败，请检查配置后重试')
  } finally {
    launching.value = false
  }
}

function handleSocketOpen(): void {
  connectionState.value = 'connected'
  void launchIfPending()
}

function handleSocketClose(): void {
  socket.value = null
  connectionState.value = 'disconnected'
  if (finalStatus.value === null && selectedExecutionId.value !== null) {
    ElMessage.warning('运行详情连接已断开，可点击「重新连接」')
  }
}

function handleSocketError(): void {
  // 具体提示由 onClose 统一给出，这里只更新连接状态，避免重复弹出。
  connectionState.value = 'disconnected'
}

/** 先断开旧连接、重置视图状态，再建立新的 WebSocket；launch=true 时在 onOpen 后启动任务。 */
function startConnection(target: OpenTarget, launch: boolean): void {
  if (disposed) return
  disconnectSocket()
  selectedExecutionId.value = target.executionId
  selectedExecutionName.value = target.taskName
  logLines.value = []
  nextSeq.value = 1
  finalStatus.value = null
  progress.value = emptyProgress()
  finishedAt.value = null
  startedAt.value = parseTime(target.running?.started_time ?? null) ?? (launch ? null : Date.now())
  pendingLaunch.value = launch
    ? { executionId: target.executionId, taskId: target.taskId }
    : null
  autoScroll.value = true
  connectionState.value = 'connecting'
  socket.value = connectWs(target.executionId, {
    onMessage: handleFrame,
    onOpen: handleSocketOpen,
    onClose: handleSocketClose,
    onError: handleSocketError
  })
}

/** 展示已结束执行（初始进入或重连时发现已结束）的最终状态，避免一直停留在「连接中」。 */
async function showFinishedDetail(executionId: number, resetLogs: boolean): Promise<void> {
  removeBatchItem(executionId)
  disconnectSocket()
  connectionState.value = 'disconnected'
  pendingLaunch.value = null
  selectedExecutionId.value = executionId
  if (selectedExecutionName.value === '') selectedExecutionName.value = `执行 #${executionId}`
  if (resetLogs) {
    logLines.value = []
    nextSeq.value = 1
    progress.value = emptyProgress()
    finalStatus.value = null
    startedAt.value = null
    finishedAt.value = null
  }
  try {
    const res = await openlistApi.getExecutionDetail(executionId)
    if (disposed) return
    const execution = res.data.execution
    selectedExecutionName.value = execution.task_name || selectedExecutionName.value
    finalStatus.value = execution.status
    progress.value = {
      totalVideos: execution.video_total_count,
      successVideos: execution.video_success_count,
      totalSubtitles: execution.subtitle_total_count,
      successSubtitles: execution.subtitle_success_count
    }
    startedAt.value = parseTime(execution.started_time) ?? startedAt.value
    finishedAt.value = parseTime(execution.finished_time) ?? Date.now()
  } catch {
    /* 请求拦截器已提示，保留当前可见状态 */
  }
  ElMessage.info('该执行已结束，可前往「运行记录」查看日志')
}

/** 初始进入页面：可启动或仍在运行的执行直接连接；已结束的执行展示最终状态。 */
async function openInitial(target: OpenTarget): Promise<void> {
  const launch = needLaunch(target)
  if (launch || target.running !== undefined) {
    startConnection(target, launch)
    return
  }
  await showFinishedDetail(target.executionId, true)
}

async function handleExecutionChange(executionId: number): Promise<void> {  if (executionId === selectedExecutionId.value) return
  try {
    await store.fetchRunning()
  } catch {
    return
  }
  const batchItem = findBatchItem(executionId)
  const fallbackName = executionOptions.value.find(option => option.id === executionId)?.name ?? `执行 #${executionId}`
  const target = buildTarget(
    executionId,
    batchItem?.taskId ?? null,
    batchItem?.taskName || fallbackName,
    batchItem?.launch ?? false
  )
  const launch = needLaunch(target)
  if (!launch && target.running === undefined) {
    ElMessage.info('该执行已结束，可前往「运行记录」查看日志')
    removeBatchItem(executionId)
    return
  }
  if (launch && target.taskId <= 0) {
    ElMessage.error('缺少任务信息，无法启动执行')
    removeBatchItem(executionId)
    return
  }
  startConnection(target, launch)
}

async function handleReconnect(): Promise<void> {
  const executionId = selectedExecutionId.value
  if (executionId === null) return
  try {
    await store.fetchRunning()
  } catch {
    return
  }
  const batchItem = findBatchItem(executionId)
  const target = buildTarget(
    executionId,
    batchItem?.taskId ?? null,
    selectedExecutionName.value,
    batchItem?.launch ?? false
  )
  const launch = needLaunch(target)
  if (!launch && target.running === undefined) {
    // 断线期间执行已结束：保留已有日志，补充最终状态。
    await showFinishedDetail(executionId, false)
    return
  }
  startConnection(target, launch)
}

function handleClear(): void {
  logLines.value = []
  nextSeq.value = 1
}

async function handleOpenLogDir(): Promise<void> {
  if (opening.value) return
  opening.value = true
  try {
    await desktopApi.openLogDir('openlist')
    ElMessage.success('已打开日志文件夹')
  } catch {
    /* 拦截器已提示（非桌面环境时会提示不支持） */
  } finally {
    opening.value = false
  }
}

/** 原生下拉 → 执行记录切换（value 为字符串，需要转成数字）。 */
function handleSelectChange(event: Event): void {
  const value = (event.target as HTMLSelectElement).value
  if (!value) return
  void handleExecutionChange(Number(value))
}

function handleBackToExecution(): void {
  void router.push('/schedule/execution')
}

async function init(): Promise<void> {
  try {
    await store.fetchRunning()
  } catch {
    return
  }
  if (disposed) return
  const items = parseExecutions(route.query.execs)
  if (items.length > 0) {
    batchExecutions.value = items
    const first: QueryExecution | undefined = items[0]
    if (first === undefined) return
    const running = findRunningExecution(first.executionId)
    const target = buildTarget(
      first.executionId,
      first.taskId,
      first.taskName || running?.task_name || '',
      first.launch
    )
    await openInitial(target)
    return
  }
  // 直接刷新 / 手动打开页面：展示第一条运行中的执行（只查看日志，不启动）。
  const firstRunning: OpenListExecution | undefined = store.runningExecutions[0]
  if (firstRunning === undefined) return
  const target = buildTarget(firstRunning.id, firstRunning.task_id, firstRunning.task_name, false)
  await openInitial(target)
}

onMounted(() => {
  timer = setInterval(() => {
    now.value = Date.now()
  }, 1000)
  void init().catch(() => {
    /* 请求拦截器已提示 */
  })
})

onBeforeUnmount(() => {
  disposed = true
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
  disconnectSocket()
})
</script>

<template>
  <div class="page rt-page">
    <div class="rt-toolbar">
      <h1 class="rt-title">运行详情</h1>
      <select
        class="input rt-select"
        :value="selectedExecutionId ?? ''"
        :disabled="executionOptions.length === 0"
        aria-label="选择执行记录"
        @change="handleSelectChange"
      >
        <option v-if="executionOptions.length === 0" value="">无执行记录</option>
        <option v-for="option in executionOptions" :key="option.id" :value="option.id">
          {{ option.name }}
        </option>
      </select>
      <span class="conn" :class="`conn--${connectionMeta.tone === 'success' ? 'on' : connectionMeta.tone === 'warning' ? 'wait' : 'off'}`">
        <i />
        {{ connectionMeta.label }}
      </span>
      <span v-if="launching" class="conn conn--wait"><i />启动中</span>
      <StatusPill v-if="showStatus" :status="currentStatus" :breathe="false" />
      <span v-else class="chip chip--sm">无运行中任务</span>

      <div class="right">
        <button v-if="canReconnect" class="btn btn--sm btn--ghost" type="button" @click="handleReconnect">
          <el-icon :size="14"><Refresh /></el-icon>
          重连
        </button>
        <button class="btn btn--sm btn--ghost" type="button" @click="handleClear">
          <el-icon :size="14"><Delete /></el-icon>
          清空
        </button>
        <button class="btn btn--sm btn--ghost" type="button" :disabled="opening" @click="handleOpenLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
      </div>
    </div>

    <div v-if="batchExecutions.length > 1" class="rt-queue">
      <span>队列</span>
      <div class="q-line">
        <button
          v-for="item in batchExecutions"
          :key="item.executionId"
          class="q-chip"
          :class="{ 'is-active': item.executionId === selectedExecutionId }"
          type="button"
          @click="handleExecutionChange(item.executionId)"
        >
          <i />
          {{ item.taskName || `执行 #${item.executionId}` }}
        </button>
      </div>
    </div>

    <section class="panel rt-stats">
      <div class="rt-ring">
        <div class="ring-wrap">
          <div class="ring" :style="{ '--v': videoPercent }" />
          <span>{{ videoPercent }}%</span>
        </div>
        <span class="rt-ring-label">视频进度</span>
      </div>

      <div class="rt-figures">
        <div class="figure">
          <span class="k">视频总数</span>
          <span class="v">{{ progress.totalVideos }}</span>
          <span class="sub">共 {{ progress.totalSubtitles }} 个字幕</span>
        </div>
        <div class="figure">
          <span class="k">视频成功</span>
          <span class="v ok">{{ progress.successVideos }}</span>
          <span class="sub">{{ videoPercent }}% 已完成</span>
        </div>
        <div class="figure">
          <span class="k">字幕成功</span>
          <span class="v">{{ progress.successSubtitles }}</span>
          <span class="sub">{{ subtitlePercent }}% 已完成</span>
        </div>
        <div class="figure">
          <span class="k">用时</span>
          <span class="v">{{ elapsedText }}</span>
          <span class="sub">{{ statusText }}</span>
        </div>
      </div>

      <div class="rt-side">
        <div class="row">
          <span class="k">执行状态</span>
          <span class="v">{{ statusText }}</span>
        </div>
        <div class="row">
          <span class="k">当前任务</span>
          <span class="v truncate" :title="selectedExecutionName">{{ selectedExecutionName || '—' }}</span>
        </div>
        <div class="row">
          <span class="k">连接</span>
          <span class="v">{{ connectionMeta.label }}</span>
        </div>
      </div>
    </section>

    <section class="panel log-shell">
      <div class="log-toolbar">
        <span class="log-title">实时日志</span>
        <select v-model="levelFilter" class="input log-level" aria-label="日志级别">
          <option value="all">全部级别</option>
          <option value="info">信息</option>
          <option value="warn">警告</option>
          <option value="error">错误</option>
        </select>
        <div class="search log-search">
          <el-icon :size="14"><Search /></el-icon>
          <input v-model="keyword" class="input" placeholder="筛选关键字" />
        </div>
        <div class="right">
          <button
            v-if="selectedExecutionId !== null"
            class="btn btn--sm btn--ghost"
            type="button"
            @click="handleBackToExecution"
          >
            返回开始执行
          </button>
        </div>
      </div>
      <div class="panel-body log-body">
        <LogViewer
          v-model:auto-scroll="autoScroll"
          :lines="filteredLines"
          :max-lines="MAX_LOG_LINES"
          :empty-text="emptyText"
        />
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
.rt-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  max-width: none;
  padding: 16px 22px 18px;
  overflow: hidden;
}

// ---- 工具条 ----
.rt-toolbar {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.rt-title {
  color: var(--t1);
  font-size: 17px;
  font-weight: 600;
}

.rt-select {
  width: 190px;
  height: 32px;
  font-size: 13px;
}

.rt-toolbar .right {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.conn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 10px;
  border-radius: 999px;
  background: var(--surface-3);
  color: var(--t3);
  font-size: 12px;
}

.conn i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentcolor;
}

.conn--on {
  background: var(--success-bg);
  color: var(--success);
}

.conn--on i {
  animation: uv-pulse 2s infinite;
}

.conn--wait {
  background: var(--warning-bg);
  color: var(--warning);
}

.conn--off {
  background: var(--surface-3);
  color: var(--t3);
}

// ---- 队列 ----
.rt-queue {
  display: flex;
  flex: none;
  flex-wrap: nowrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--t4);
  font-size: 12px;
}

.q-line {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow: hidden;
}

.q-chip {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 10px;
  border: 0;
  border-radius: 999px;
  background: var(--surface-3);
  color: var(--t2);
  font-size: 12px;
  cursor: pointer;
}

.q-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--t4);
}

.q-chip.is-active {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 500;
}

.q-chip.is-active i {
  background: var(--brand);
}

// ---- 进度摘要 ----
.rt-stats {
  display: flex;
  flex: none;
  flex-direction: row;
  align-items: center;
  gap: 26px;
  padding: 16px 20px;
}

.rt-ring {
  display: flex;
  flex: none;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  width: 66px;
}

.rt-ring-label {
  color: var(--t4);
  font-size: 11px;
}

.ring-wrap {
  position: relative;
  display: grid;
  place-items: center;
}

.ring {
  --v: 0;

  display: grid;
  flex: none;
  width: 56px;
  height: 56px;
  place-items: center;
  border-radius: 50%;
  background: conic-gradient(var(--brand) calc(var(--v) * 1%), var(--line) 0);
  transition: background 0.4s linear;
}

.ring::after {
  content: '';
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background: var(--surface);
}

.ring-wrap > span {
  position: absolute;
  color: var(--t1);
  font: 600 11px/1 var(--mono);
}

.rt-figures {
  display: grid;
  flex: 1;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
}

.figure {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.figure .k {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--t3);
  font-size: 12px;
}

.figure .v {
  color: var(--t1);
  font-size: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  line-height: 1.2;
}

.figure .v.ok {
  color: var(--success);
}

.figure .sub {
  color: var(--t4);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}

.rt-side {
  display: flex;
  flex: none;
  flex-direction: column;
  gap: 7px;
  width: 220px;
  padding-left: 22px;
  border-left: 1px solid var(--line);
}

.rt-side .row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 12.5px;
}

.rt-side .row .k {
  color: var(--t3);
}

.rt-side .row .v {
  overflow: hidden;
  color: var(--t1);
  font-size: 12.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

// ---- 日志 ----
.log-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.log-toolbar {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--line);
}

.log-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding-right: 4px;
  color: var(--t2);
  font-size: 13px;
  font-weight: 600;
}

.log-level {
  width: 112px;
  height: 32px;
  font-size: 13px;
}

.log-search {
  width: 200px;
}

.log-search .input {
  height: 32px;
  padding-left: 30px;
  font-size: 13px;
}

.log-search > .el-icon {
  position: absolute;
  left: 10px;
  color: var(--t4);
  pointer-events: none;
}


.log-toolbar .right {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

.log-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 12px;
}

@media (max-width: 1020px) {
  .rt-stats {
    flex-wrap: wrap;
    gap: 18px;
  }

  .rt-side {
    flex-direction: row;
    flex-wrap: wrap;
    width: 100%;
    padding: 12px 0 0;
    border-top: 1px solid var(--line);
    border-left: 0;
    gap: 10px 24px;
  }
}

@media (max-width: 860px) {
  .rt-page {
    padding: 12px 14px 14px;
  }

  .log-search {
    width: 150px;
  }
}

@media (max-width: 700px) {
  .rt-figures {
    grid-template-columns: repeat(2, 1fr);
  }

  .rt-stats {
    gap: 16px;
    padding: 14px;
  }
}
</style>
