<script setup lang="ts">
/**
 * 云盘上传 · 运行详情（/upload/realtime）。
 *
 * 页面骨架与 STRM 运行详情一致：工具条（执行记录 / 连接 / 状态 / 操作）→ 队列 →
 * 进度摘要（文件进度环 + 四项计数 + 当前文件信息）→ 日志终端。
 *
 * 启动时序不变：先按路由 `execs` 建立 WebSocket，连接成功后再调用「启动执行」，
 * 避免漏掉开头日志；批量排队时一个执行结束后自动连下一个。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, FolderOpened, Refresh, VideoPause } from '@element-plus/icons-vue'

import { uploaderApi } from '@/api/uploader'
import LogViewer from '@/components/LogViewer.vue'
import SearchInput from '@/components/SearchInput.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useLogDir } from '@/composables/useLogDir'
import { usePolling } from '@/composables/usePolling'
import { beijingMillis, parseBeijing } from '@/utils/date'
import { clockText } from '@/utils/format'
import { percentOf } from '@/utils/execution'
import { CONNECTION_META } from '@/utils/status'
import { connectUploadWs, disconnectWs, type WsState } from '@/utils/ws'
import { useRunningStore } from '@/stores/running'
import type {
  UploadExecution,
  UploadExecutionStatus,
  UploadWsFrame,
  UploadWsLogFrame,
  UploadWsProgressData,
  UploadWsStatusFrame
} from '@/types/uploader'

interface LogLine {
  seq: number
  level: string
  ts?: string
  message: string
}

interface RealtimeTarget {
  executionId: number
  taskId: number
  taskName: string
}

type FilterLevel = 'all' | 'info' | 'warn' | 'error'

const MAX_LOG_LINES = 3000
const CLOCK_INTERVAL_MS = 1000

const route = useRoute()
const router = useRouter()
const runningStore = useRunningStore()
const { confirmDanger } = useConfirmAction()
const { open: openLogDir } = useLogDir('upload')

const socket = ref<WebSocket | null>(null)
const connectionState = ref<WsState>('disconnected')
const targets = ref<RealtimeTarget[]>([])
const selectedExecutionId = ref<number | null>(null)
const launching = ref(false)
const logLines = ref<LogLine[]>([])
const nextSeq = ref(1)
const autoScroll = ref(true)
const levelFilter = ref<FilterLevel>('all')
const keyword = ref('')
const opening = ref(false)
const progress = ref<UploadWsProgressData>({
  total: 0,
  success: 0,
  skipped: 0,
  failed: 0,
  bytesUploaded: 0,
  current: '',
  currentDir: ''
})
const finalStatus = ref<UploadExecutionStatus | null>(null)
const startedAt = ref<number | null>(null)
const finishedAt = ref<number | null>(null)
const now = ref(Date.now())
const finishedIds = ref<number[]>([])

const selectedTarget = computed(
  () => targets.value.find(item => item.executionId === selectedExecutionId.value) ?? null
)

/** 是否有可查看的执行记录（无执行时不展示「运行中」状态）。 */
const hasTargets = computed(() => targets.value.length > 0)

const connectionMeta = computed(() => CONNECTION_META[connectionState.value])

const currentStatus = computed<UploadExecutionStatus>(() => finalStatus.value ?? 'running')

const executionOptions = computed(() =>
  targets.value.map((item, index) => ({
    id: item.executionId,
    label: `${index + 1}. ${item.taskName}`
  }))
)

const elapsedText = computed(() => {
  if (!startedAt.value) return '—'
  const end = finishedAt.value ?? now.value
  const seconds = Math.max(0, Math.floor((end - startedAt.value) / 1000))
  return clockText(seconds)
})

/** 文件进度：（成功 + 跳过）/ 文件总数。 */
const filePercent = computed(() => percentOf(progress.value.success + progress.value.skipped, progress.value.total) ?? 0)

const bytesText = computed(() => {
  const bytes = progress.value.bytesUploaded
  if (bytes <= 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`
})

const filteredLines = computed<LogLine[]>(() => {
  const text = keyword.value.trim().toLowerCase()
  return logLines.value.filter(line => {
    if (levelFilter.value !== 'all' && line.level !== levelFilter.value) return false
    if (text && !line.message.toLowerCase().includes(text)) return false
    return true
  })
})

const canReconnect = computed(
  () => connectionState.value === 'disconnected' && currentStatus.value === 'running'
)

/** 停止执行入口：当前查看的执行仍在运行中（未收到终态）时可用。 */
const canStop = computed(() => hasTargets.value && finalStatus.value === null)
const stopping = ref(false)

const emptyText = computed(() => {
  if (!hasTargets.value) return '当前没有执行中的上传，请到开始执行发起执行'
  if (selectedExecutionId.value === null) return '请选择执行记录'
  if (connectionState.value === 'connecting') return '正在连接运行详情…'
  if (currentStatus.value !== 'running') return '执行已结束，日志已回放完毕'
  return '等待执行开始输出日志…'
})

function toNumber(value: unknown): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function formatLogTime(value: string | null | undefined): string | undefined {
  if (!value) return undefined
  return parseBeijing(value)?.format('HH:mm:ss') ?? undefined
}

function parseTargets(raw: unknown): RealtimeTarget[] {
  if (typeof raw !== 'string' || !raw) return []
  try {
    const parsed = JSON.parse(raw) as RealtimeTarget[]
    return parsed
      .map(item => ({
        executionId: Number(item.executionId),
        taskId: Number(item.taskId),
        taskName: String(item.taskName ?? `执行 #${item.executionId}`)
      }))
      .filter(item => Number.isInteger(item.executionId) && Number.isInteger(item.taskId))
  } catch {
    return []
  }
}

function resetLogs(): void {
  logLines.value = []
  nextSeq.value = 1
  progress.value = {
    total: 0,
    success: 0,
    skipped: 0,
    failed: 0,
    bytesUploaded: 0,
    current: '',
    currentDir: ''
  }
  finalStatus.value = null
  startedAt.value = null
  finishedAt.value = null
}

function appendLog(frame: UploadWsLogFrame): void {
  const line: LogLine = {
    seq: nextSeq.value++,
    level: frame.level || 'info',
    ts: formatLogTime(frame.ts),
    message: frame.message
  }
  logLines.value.push(line)
  if (logLines.value.length > MAX_LOG_LINES) {
    logLines.value.splice(0, logLines.value.length - MAX_LOG_LINES)
  }
}

function disconnectSocket(): void {
  disconnectWs(socket.value)
  socket.value = null
  connectionState.value = 'disconnected'
}

async function maybeStart(target: RealtimeTarget): Promise<void> {
  if (finalStatus.value) return
  const detail = await uploaderApi.getExecutionDetail(target.executionId)
  const execution = detail.data.execution
  if (execution.started_time) {
    startedAt.value = startedAt.value ?? beijingMillis(execution.started_time)
  }
  // 连接时执行已结束（例如刷新页面回放日志）：直接显示最终状态，避免页面停留在「运行中」。
  if (execution.status !== 'running') {
    finalStatus.value = execution.status
    finishedAt.value = finishedAt.value ?? Date.now()
    disconnectSocket()
    // 连接时执行已结束：同步纠正顶栏运行胶囊
    void runningStore.fetchCounts()
    return
  }
  if (execution.started_time) return
  launching.value = true
  try {
    await uploaderApi.startExecution(target.executionId, target.taskId)
    startedAt.value = Date.now()
    ElMessage.success(`已开始执行：${target.taskName}`)
  } finally {
    launching.value = false
  }
}

async function handleFinishedFrame(frame: UploadWsStatusFrame): Promise<void> {
  finalStatus.value = frame.status
  finishedAt.value = Date.now()
  disconnectSocket()
  // 终态到达后立即刷新顶栏运行胶囊，避免多等一轮全局轮询
  void runningStore.fetchCounts()
  if (!finishedIds.value.includes(selectedExecutionId.value ?? -1)) {
    finishedIds.value.push(selectedExecutionId.value ?? -1)
  }
  if (frame.success !== undefined) {
    progress.value = {
      ...progress.value,
      success: toNumber(frame.success),
      skipped: toNumber(frame.skipped ?? progress.value.skipped),
      failed: toNumber(frame.failed ?? progress.value.failed)
    }
  }
  const next = targets.value.find(item => !finishedIds.value.includes(item.executionId))
  if (next) {
    await connectTarget(next)
  }
}

function handleFrame(frame: UploadWsFrame): void {
  if (frame.type === 'log') {
    appendLog(frame)
    return
  }
  if (frame.type === 'progress') {
    progress.value = {
      total: toNumber(frame.data?.total),
      success: toNumber(frame.data?.success),
      skipped: toNumber(frame.data?.skipped),
      failed: toNumber(frame.data?.failed),
      bytesUploaded: toNumber(frame.data?.bytesUploaded),
      current: String(frame.data?.current ?? ''),
      currentDir: String(frame.data?.currentDir ?? '')
    }
    return
  }
  if (frame.type === 'status') {
    void handleFinishedFrame(frame)
  }
}

async function connectTarget(target: RealtimeTarget): Promise<void> {
  disconnectSocket()
  selectedExecutionId.value = target.executionId
  resetLogs()
  connectionState.value = 'connecting'
  socket.value = connectUploadWs(target.executionId, {
    onOpen: () => {
      connectionState.value = 'connected'
      void maybeStart(target).catch(error => {
        ElMessage.warning((error as Error).message || '启动执行失败')
      })
    },
    onMessage: handleFrame,
    onClose: () => {
      connectionState.value = 'disconnected'
    },
    onError: () => {
      connectionState.value = 'disconnected'
    }
  })
}

function handleExecutionChange(executionId: number): void {
  const target = targets.value.find(item => item.executionId === executionId)
  if (target) void connectTarget(target)
}

/** 原生下拉 → 执行记录切换（value 为字符串，需要转成数字）。 */
function handleSelectChange(event: Event): void {
  const value = (event.target as HTMLSelectElement).value
  if (!value) return
  handleExecutionChange(Number(value))
}

async function handleReconnect(): Promise<void> {
  if (selectedTarget.value) await connectTarget(selectedTarget.value)
}

function handleClear(): void {
  logLines.value = []
  nextSeq.value = 1
}

/** 停止执行：终止当前上传流程，并把这次运行的执行状态更新为已取消。 */
async function handleStop(): Promise<void> {
  const target = selectedTarget.value
  if (!target || stopping.value) return
  const ok = await confirmDanger({
    title: '停止执行',
    message: `停止「${target.taskName}」的当前上传？已上传的文件会保留，执行状态将更新为已取消。`,
    confirmText: '停止执行',
    cancelText: '继续执行'
  })
  if (!ok) return
  stopping.value = true
  try {
    await uploaderApi.cancelExecution(target.executionId)
    finalStatus.value = 'cancelled'
    finishedAt.value = Date.now()
    disconnectSocket()
    void runningStore.fetchCounts()
    ElMessage.success('已停止执行，执行状态更新为已取消')
  } catch {
    /* 拦截器已提示 */
  } finally {
    stopping.value = false
  }
}

async function handleOpenLogDir(): Promise<void> {
  if (opening.value) return
  opening.value = true
  try {
    await openLogDir()
  } finally {
    opening.value = false
  }
}

function handleBackToExecution(): void {
  void router.push('/upload/execution')
}

async function init(): Promise<void> {
  const parsed = parseTargets(route.query.execs)
  if (parsed.length > 0) {
    targets.value = parsed
    await connectTarget(parsed[0])
    return
  }
  const res = await uploaderApi.listExecutions({ status: 'running', page: 1, pageSize: 50 })
  const running = res.data.list
  if (running.length === 0) return
  targets.value = running.map((item: UploadExecution) => ({
    executionId: item.id,
    taskId: item.task_id,
    taskName: item.task_name
  }))
  await connectTarget(targets.value[0])
}

// 计时器与运行态刷新都走 usePolling（全站唯一允许计时的入口）
const clockPoll = usePolling(
  () => {
    now.value = Date.now()
  },
  { interval: CLOCK_INTERVAL_MS, visibleOnly: false }
)

onMounted(() => {
  void init().catch(error => ElMessage.error((error as Error).message || '运行详情初始化失败'))
  clockPoll.start()
})

onBeforeUnmount(() => {
  clockPoll.stop()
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
          {{ option.label }}
        </option>
      </select>
      <span
        class="conn"
        :class="`conn--${connectionMeta.tone === 'success' ? 'on' : connectionMeta.tone === 'warning' ? 'wait' : 'off'}`"
      >
        <i />
        {{ connectionMeta.label }}
      </span>
      <span v-if="launching" class="conn conn--wait"><i />启动中</span>
      <StatusPill v-if="hasTargets" :status="currentStatus" :breathe="false" />
      <span v-else class="chip chip--sm">无运行中任务</span>

      <div class="right">
        <button v-if="canReconnect" class="btn btn--sm btn--ghost" type="button" @click="handleReconnect">
          <el-icon :size="14"><Refresh /></el-icon>
          重连
        </button>
        <button
          v-if="canStop"
          class="btn btn--sm btn--danger"
          type="button"
          :disabled="stopping"
          title="停止执行（执行状态将更新为已取消）"
          @click="handleStop"
        >
          <el-icon :size="14"><VideoPause /></el-icon>
          {{ stopping ? '停止中…' : '停止执行' }}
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

    <div v-if="targets.length > 1" class="rt-queue">
      <span>队列</span>
      <div class="q-line">
        <button
          v-for="item in targets"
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
          <div class="ring" :style="{ '--v': filePercent }" />
          <span>{{ filePercent }}%</span>
        </div>
        <span class="rt-ring-label">文件进度</span>
      </div>

      <div class="rt-figures">
        <div class="figure">
          <span class="k">文件总数</span>
          <span class="v">{{ progress.total }}</span>
          <span class="sub">{{ selectedTarget?.taskName || '—' }}</span>
        </div>
        <div class="figure">
          <span class="k">成功</span>
          <span class="v ok">{{ progress.success }}</span>
          <span class="sub">已上传 {{ bytesText }}</span>
        </div>
        <div class="figure">
          <span class="k">跳过</span>
          <span class="v">{{ progress.skipped }}</span>
          <span class="sub">{{ filePercent }}% 已处理</span>
        </div>
        <div class="figure">
          <span class="k">失败</span>
          <span class="v">{{ progress.failed }}</span>
          <span class="sub">失败文件保留原因</span>
        </div>
      </div>

      <div class="rt-side">
        <div class="row">
          <span class="k">已上传</span>
          <span class="v">{{ bytesText }}</span>
        </div>
        <div class="row">
          <span class="k">用时</span>
          <span class="v">{{ elapsedText }}</span>
        </div>
        <div class="row">
          <span class="k">当前文件</span>
          <span class="v truncate" :title="progress.current || '—'">{{ progress.current || '—' }}</span>
        </div>
        <div class="row">
          <span class="k">当前目录</span>
          <span class="v truncate" :title="progress.currentDir || '—'">{{ progress.currentDir || '—' }}</span>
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
        <div class="log-search">
          <SearchInput v-model="keyword" size="small" placeholder="筛选关键字" />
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
          :empty-text="emptyText"
        />
      </div>
    </section>
  </div>
</template>
