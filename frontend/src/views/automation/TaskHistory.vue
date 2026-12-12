<script setup lang="ts">
/**
 * 自动追更 · 运行记录（/automation/history）。
 *
 * 两级结构对齐 STRM / 云盘上传运行记录：
 *   一级「任务记录概览」：按任务汇总最近扫描、轮次与运行状态，点「查看记录」进入二级；
 *   二级「执行记录」：该任务全部轮次（服务端分页），行内「日志」打开与 STRM 一致的
 *   执行记录抽屉（摘要 + 统计 + 键值 + 完整日志），可跳转运行详情。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Document, FolderOpened, Refresh, RefreshRight, Search, Tickets, VideoPlay, View } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

import { automationApi, automationRunApi } from '@/api/automation'
import EmptyState from '@/components/EmptyState.vue'
import LogViewer from '@/components/LogViewer.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useLogDir } from '@/composables/useLogDir'
import { usePolling } from '@/composables/usePolling'
import { AUTOMATION_RUN_STATUS_LABELS, PHASE_LABELS_HISTORY } from '@/utils/status'
import { beijingMillis } from '@/utils/date'
import type {
  AutomationExecutionBrief,
  AutomationRun,
  AutomationRunStatus,
  AutomationTask
} from '@/types/automation'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'

const router = useRouter()
const { confirmDanger } = useConfirmAction()
const { open: openLogDir } = useLogDir('automation')

const STATUS_TONE: Record<AutomationRunStatus, string> = {
  running: 'pill--running',
  success: 'pill--success',
  partial: 'pill--warn',
  fail: 'pill--fail',
  cancelled: 'pill--cancelled'
}

function statusText(status: string): string {
  return AUTOMATION_RUN_STATUS_LABELS[status as AutomationRunStatus] ?? status
}

function statusTone(status: string): string {
  return STATUS_TONE[status as AutomationRunStatus] ?? 'pill--idle'
}

function phaseText(phase: string): string {
  return PHASE_LABELS_HISTORY[phase] ?? phase
}

/** 执行摘要：成功/跳过/失败 展示文本。 */
function briefText(brief: AutomationExecutionBrief | null): string {
  if (!brief) return '—'
  return `#${brief.id} · ${statusText(brief.status)}`
}

// ---------------------------------------------------------------- 一级：任务记录概览

const tasks = ref<AutomationTask[]>([])
const tasksReady = ref(false)
const listRef = ref<QueryTableExpose | null>(null)
const filteredTotal = ref(0)
const hasFilter = ref(false)
const refreshing = ref(false)

const listColumns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 240 },
  { key: 'upload', title: '上传任务', minWidth: 150 },
  { key: 'strm', title: 'STRM 任务', minWidth: 150 },
  // { key: 'scan', title: '最近扫描', width: 190 },
  { key: 'round', title: '轮次', width: 100, align: 'right' },
  { key: 'status', title: '状态', width: 120 },
  { key: 'actions', title: '操作', width: 120, align: 'right', fixed: 'right' }
]

const listFields: SearchField[] = [
  { name: 'keyword', label: '任务', type: 'search', placeholder: '任务名称 / 上传任务 / STRM 任务' },
  {
    name: 'status',
    label: '状态',
    type: 'select',
    placeholder: '全部状态',
    options: [
      { label: '全部状态', value: 'all' },
      { label: '运行中', value: 'running' },
      { label: '空闲', value: 'idle' }
    ]
  }
]

const overview = computed(() => ({
  total: tasks.value.length,
  running: tasks.value.filter(task => task.is_running).length
}))

/** 自动追更任务数量有限：分页拉全量后在前端筛选与分页。 */
async function loadTasks(): Promise<void> {
  const collected: AutomationTask[] = []
  let page = 1
  for (;;) {
    const res = await automationApi.listTasks({ page, page_size: 100 })
    const rows = res.data ?? []
    collected.push(...rows)
    const total = res.total ?? collected.length
    if (rows.length === 0 || collected.length >= total || page >= 20) break
    page += 1
  }
  tasks.value = collected
  tasksReady.value = true
}

/** 一级数据源：任务关键字与运行状态筛选后客户端分页。 */
async function queryTasks(params: QueryTableParams): Promise<QueryTableResult<AutomationTask>> {
  if (!tasksReady.value) await loadTasks()

  const keyword = String(params.search.keyword ?? '').trim().toLowerCase()
  const status = String(params.search.status ?? 'all')

  const rows = tasks.value.filter(task => {
    if (keyword) {
      const haystack = `${task.name} ${task.upload_task_name ?? ''} ${task.openlist_task_name ?? ''}`.toLowerCase()
      if (!haystack.includes(keyword)) return false
    }
    if (status === 'running') return task.is_running
    if (status === 'idle') return !task.is_running
    return true
  })
  rows.sort((a, b) => (beijingMillis(b.scan_time) ?? 0) - (beijingMillis(a.scan_time) ?? 0) || a.id - b.id)

  filteredTotal.value = rows.length
  const start = (params.page - 1) * params.pageSize
  return { list: rows.slice(start, start + params.pageSize), total: rows.length }
}

function syncFilterState(params: QueryTableParams): void {
  hasFilter.value =
    Boolean(String(params.search.keyword ?? '').trim()) ||
    String(params.search.status ?? 'all') !== 'all'
}

async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await loadTasks()
    await listRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

// ---------------------------------------------------------------- 二级：执行记录

const detailTaskId = ref<number | null>(null)
const detailTaskName = ref('')
const detailUploadName = ref('')
const detailStrmName = ref('')
const detailRef = ref<QueryTableExpose | null>(null)
const detailTotal = ref(0)
const viewingDetail = computed(() => detailTaskId.value !== null)

const detailColumns: QueryTableColumn[] = [
  { key: 'round', title: '执行记录', width: 190 },
  { key: 'status', title: '状态', width: 110 },
  { key: 'phase', title: '阶段', width: 150 },
  { key: 'new', title: '新增文件', width: 100, align: 'right' },
  { key: 'skipped', title: '跳过文件', width: 100, align: 'right' },
  { key: 'brief', title: 'A / B 执行', minWidth: 220 },
  { key: 'started', title: '开始时间', width: 170 },
  { key: 'finished', title: '结束时间', width: 170 },
  { key: 'actions', title: '操作', width: 220, align: 'right', fixed: 'right' }
]

const detailFields: SearchField[] = [
  {
    name: 'status',
    label: '结果',
    type: 'select',
    placeholder: '全部结果',
    options: [
      { label: '全部结果', value: 'all' },
      { label: '运行中', value: 'running' },
      { label: '成功', value: 'success' },
      { label: '部分成功', value: 'partial' },
      { label: '失败', value: 'fail' },
      { label: '已取消', value: 'cancelled' }
    ]
  },
  { name: 'range', label: '时间范围', type: 'dateRange' }
]

/** 二级数据源：固定任务 id，状态与时间范围交给服务端，分页也由服务端完成。 */
async function queryDetail(params: QueryTableParams): Promise<QueryTableResult<AutomationRun>> {
  if (detailTaskId.value === null) return { list: [], total: 0 }
  const status = String(params.search.status ?? 'all')
  const rawRange = params.search.range
  const range =
    Array.isArray(rawRange) && rawRange.length === 2
      ? ([rawRange[0], rawRange[1]] as [string, string])
      : null
  const res = await automationRunApi.listRuns({
    task_id: detailTaskId.value,
    status: status === 'all' ? undefined : status,
    start_time: range?.[0],
    end_time: range?.[1],
    page: params.page,
    page_size: params.pageSize
  })
  detailTotal.value = res.total ?? (res.data?.length ?? 0)
  return { list: res.data ?? [], total: detailTotal.value }
}

function openDetail(task: AutomationTask): void {
  detailTaskId.value = task.id
  detailTaskName.value = task.name
  detailUploadName.value = task.upload_task_name
  detailStrmName.value = task.openlist_task_name
  void detailRef.value?.refresh()
}

function backToList(): void {
  detailTaskId.value = null
  void listRef.value?.refresh()
}

// ---------------------------------------------------------------- 明细 / 重跑

const activeTaskIds = ref<Set<number>>(new Set())
const retryingId = ref<number | null>(null)

/** 刷新运行中的自动追更任务：重跑按钮据此置灰。 */
async function loadActive(): Promise<void> {
  try {
    const res = await automationRunApi.active()
    activeTaskIds.value = new Set((res.data ?? []).map(item => item.task_id))
  } catch {
    /* 拦截器已提示 */
  }
}

/** 执行中（本轮或任务循环）不可重跑。 */
function isRunRunning(row: AutomationRun): boolean {
  return row.status === 'running' || activeTaskIds.value.has(row.task_id)
}

/**
 * 重跑：立即启动该自动追更任务的新一轮（沿用任务当前配置），
 * 启动成功后跳转运行详情观察本轮链路。
 */
async function handleRetry(row: AutomationRun): Promise<void> {
  if (isRunRunning(row) || retryingId.value !== null) return
  const ok = await confirmDanger({
    title: '重新执行',
    message: `将立即启动自动追更「${row.task_name}」的新一轮执行（沿用任务当前参数），是否继续？`,
    confirmText: '重新执行'
  })
  if (!ok) return
  retryingId.value = row.id
  try {
    await automationRunApi.start(row.task_id, {})
    ElMessage.success('已启动新的执行轮次，正在跳转运行详情')
    await router.push({ path: '/automation/realtime', query: { task_id: String(row.task_id) } })
  } catch {
    /* 拦截器已提示 */
  } finally {
    retryingId.value = null
  }
}

// ---------------------------------------------------------------- 执行明细抽屉

const runDetailVisible = ref(false)
const runDetailLoading = ref(false)
const runDetail = ref<AutomationRun | null>(null)

async function openRunDetail(row: AutomationRun): Promise<void> {
  runDetail.value = row
  runDetailVisible.value = true
  runDetailLoading.value = true
  try {
    const res = await automationRunApi.getRun(row.id)
    if (res.data) runDetail.value = res.data
  } finally {
    runDetailLoading.value = false
  }
}

// ---------------------------------------------------------------- 执行记录抽屉

const drawerVisible = ref(false)
const drawerLoading = ref(false)
const current = ref<AutomationRun | null>(null)
const logs = ref<{ index: number; level: string; message: string }[]>([])

const viewerLines = computed(() =>
  logs.value.map((line, index) => ({
    seq: line.index > 0 ? line.index : index + 1,
    level: line.level,
    message: line.message
  }))
)

/** 打开抽屉：先展示列表行快照，再补齐详情与日志。 */
async function openRun(row: AutomationRun): Promise<void> {
  current.value = row
  drawerVisible.value = true
  drawerLoading.value = true
  logs.value = []
  try {
    const [detailRes, logRes] = await Promise.all([
      automationRunApi.getRun(row.id),
      automationRunApi.runLogs(row.id, 0, 1000)
    ])
    if (detailRes.data) current.value = detailRes.data
    logs.value = logRes.data.lines
  } finally {
    drawerLoading.value = false
  }
}

function openRealtime(row: AutomationRun): void {
  drawerVisible.value = false
  runDetailVisible.value = false
  void router.push({ path: '/automation/realtime', query: { task_id: String(row.task_id) } })
}

async function goExecution(): Promise<void> {
  await router.push('/automation/execution')
}

// 运行中的任务每 5s 刷新一次：用于重跑按钮的置灰判断
const activePoll = usePolling(loadActive, { interval: 5000, visibleOnly: true })

onMounted(() => {
  void loadActive()
  activePoll.start()
})
</script>

<template>
  <!-- 一级：任务记录概览 -->
  <div v-if="!viewingDetail" class="page page--list history-page">
    <QueryTable
      ref="listRef"
      :columns="listColumns"
      :fields="listFields"
      :initial-search="{ status: 'all' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="id"
      fit-height
      empty-text="暂无可查看的任务"
      :query="queryTasks"
      @search="syncFilterState"
      @reset="syncFilterState"
    >
      <template #toolbar>
        <div class="qt-title">
          任务概览
          <span class="qt-count">{{ filteredTotal }}</span>
          <span class="panel-sub qt-title-sub">按最近扫描排序</span>
        </div>
        <div class="qt-tools">
          <span class="chip chip--sm">任务 <b>{{ overview.total }}</b></span>
          <span v-if="overview.running" class="chip chip--sm">
            运行中 <b class="is-success">{{ overview.running }}</b>
          </span>
          <span class="toolbar-divider" />
          <button class="btn btn--sm" type="button" @click="openLogDir">
            <el-icon :size="14"><FolderOpened /></el-icon>
            日志文件夹
          </button>
          <button class="btn btn--sm" type="button" @click="goExecution">
            <el-icon :size="14"><VideoPlay /></el-icon>
            开始执行
          </button>
          <button
            class="btn btn--icon btn--sm btn--ghost"
            type="button"
            title="刷新任务概览"
            :disabled="refreshing"
            @click="handleRefresh"
          >
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
        </div>
      </template>

      <template #cell-task="{ row }">
        <div class="cell-main row-clickable" @click="openDetail(row)">
          <div class="l1">
            <span class="nm" :title="row.name">{{ row.name }}</span>
            <span v-if="row.is_running" class="live-dot" title="任务正在运行" />
          </div>
          <div class="l2" :title="`${row.upload_task_name} → ${row.openlist_task_name}`">
            {{ row.upload_task_name || '—' }} → {{ row.openlist_task_name || '—' }}
          </div>
        </div>
      </template>

      <template #cell-upload="{ row }">
        <span class="cell-path" :title="row.upload_task_name">{{ row.upload_task_name || '—' }}</span>
      </template>

      <template #cell-strm="{ row }">
        <span class="cell-path" :title="row.openlist_task_name">{{ row.openlist_task_name || '—' }}</span>
      </template>

      <template #cell-scan="{ row }">
        <div class="cell-main">
          <div class="l1">{{ row.scan_time || '尚未扫描' }}</div>
          <div class="l2">第 {{ row.last_round_no }} 轮</div>
        </div>
      </template>

      <template #cell-round="{ row }">
        <span class="num-cell">{{ row.last_round_no }}</span>
      </template>

      <template #cell-status="{ row }">
        <span v-if="row.is_running" class="pill pill--running"><i />运行中</span>
        <span v-else class="pill pill--idle"><i />空闲</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions row-actions--always">
          <button class="btn btn--text" type="button" @click.stop="openDetail(row)">
            <el-icon :size="13"><Document /></el-icon>
            查看记录
          </button>
        </div>
      </template>

      <template #empty>
        <EmptyState
          :title="hasFilter ? '没有符合条件的任务' : '还没有可查看的任务'"
          :description="
            hasFilter
              ? '调整任务关键字或状态后重新查询。'
              : '先创建自动追更任务并启动一轮，这里会按任务汇总运行记录。'
          "
          :action-text="hasFilter ? '清除查询条件' : '去添加任务'"
          @action="hasFilter ? listRef?.reset() : router.push('/automation/tasks')"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasFilter" /><View v-else /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>
  </div>

  <!-- 二级：某任务的执行记录 -->
  <div v-else class="page page--list history-page">
    <QueryTable
      ref="detailRef"
      :columns="detailColumns"
      :fields="detailFields"
      :initial-search="{ status: 'all' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="id"
      fit-height
      empty-text="该任务还没有运行记录"
      :query="queryDetail"
    >
      <template #toolbar>
        <div class="qt-title hist-title">
          <button class="btn btn--sm btn--ghost hist-back" type="button" @click="backToList">
            <el-icon :size="14"><ArrowLeft /></el-icon>
            全部任务
          </button>
          <span>执行记录</span>
          <span class="qt-count">{{ detailTotal }}</span>
          <span class="panel-sub qt-title-sub hist-sub">
            {{ detailTaskName }} · {{ detailUploadName || '—' }} → {{ detailStrmName || '—' }}
          </span>
        </div>
        <div class="qt-tools">
          <button class="btn btn--sm" type="button" @click="openLogDir">
            <el-icon :size="14"><FolderOpened /></el-icon>
            日志文件夹
          </button>
          <button class="btn btn--sm" type="button" @click="goExecution">
            <el-icon :size="14"><VideoPlay /></el-icon>
            开始执行
          </button>
          <button
            class="btn btn--sm btn--ghost"
            type="button"
            @click="router.push({ path: '/automation/realtime', query: { task_id: String(detailTaskId) } })"
          >
            运行详情
          </button>
          <button
            class="btn btn--icon btn--sm btn--ghost"
            type="button"
            title="刷新运行记录"
            @click="detailRef?.refresh()"
          >
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
        </div>
      </template>

      <template #cell-round="{ row }">
        <div class="cell-main">
          <div class="l1 rec-main">
            <span class="mono rec-id">#{{ row.id }}</span>
            <span class="dim sub-meta">第 {{ row.round_no }} 轮</span>
          </div>
          <div class="l2">{{ phaseText(row.phase) }}</div>
        </div>
      </template>

      <template #cell-status="{ row }">
        <span class="pill" :class="statusTone(row.status)"><i />{{ statusText(row.status) }}</span>
      </template>

      <template #cell-phase="{ row }">
        <span class="chip chip--sm">{{ phaseText(row.phase) }}</span>
      </template>

      <template #cell-new="{ row }">
        <span class="num-cell">{{ row.new_file_count }}</span>
      </template>

      <template #cell-skipped="{ row }">
        <span class="num-cell">{{ row.skipped_file_count }}</span>
      </template>

      <template #cell-brief="{ row }">
        <div class="cell-main">
          <div class="l1 brief-line">上传：<span class="dim">{{ briefText(row.upload) }}</span></div>
          <div class="l2">STRM：{{ briefText(row.openlist) }}</div>
        </div>
      </template>

      <template #cell-started="{ row }">
        <span class="sub-meta">{{ row.started_time ?? '—' }}</span>
      </template>

      <template #cell-finished="{ row }">
        <span class="sub-meta">{{ row.finished_time ?? '—' }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions row-actions--always">
          <button class="btn btn--text" type="button" @click.stop="openRunDetail(row)">
            <el-icon :size="13"><View /></el-icon>
            明细
          </button>
          <button class="btn btn--text" type="button" @click.stop="openRun(row)">
            <el-icon :size="13"><Tickets /></el-icon>
            日志
          </button>
          <button
            class="btn btn--text"
            type="button"
            :title="isRunRunning(row) ? '任务正在运行，暂不能重跑' : '立即启动新一轮'"
            :disabled="isRunRunning(row) || retryingId === row.id"
            @click.stop="handleRetry(row)"
          >
            <el-icon :size="13"><RefreshRight /></el-icon>
            重跑
          </button>
        </div>
      </template>

      <template #empty>
        <EmptyState
          title="该任务还没有运行记录"
          description="启动一轮自动追更后，这里会按轮次记录上传 + STRM 链路结果。"
          action-text="去开始执行"
          @action="goExecution()"
        />
      </template>
    </QueryTable>
  </div>

  <!-- 执行明细抽屉：摘要 + 统计 + 键值（日志在「日志」抽屉里） -->
  <el-drawer
    v-model="runDetailVisible"
    :title="runDetail ? `执行明细 #${runDetail.id}` : '执行明细'"
    size="560px"
    destroy-on-close
  >
    <div v-if="runDetail" v-loading="runDetailLoading" class="exec-detail">
      <div class="detail-hero">
        <div>
          <h2>
            {{ runDetail.task_name }}
            <span class="pill" :class="statusTone(runDetail.status)"><i />{{ statusText(runDetail.status) }}</span>
          </h2>
          <div class="path">#{{ runDetail.id }} · 第 {{ runDetail.round_no }} 轮 · {{ phaseText(runDetail.phase) }}</div>
        </div>
        <div class="acts">
          <span class="chip chip--sm">{{ phaseText(runDetail.phase) }}</span>
        </div>
      </div>

      <div class="stat-grid">
        <div>
          <span class="k">新增文件</span>
          <span class="v">{{ runDetail.new_file_count }}</span>
        </div>
        <div>
          <span class="k">跳过文件</span>
          <span class="v">{{ runDetail.skipped_file_count }}</span>
        </div>
        <div>
          <span class="k">空闲等待</span>
          <span class="v v--text">{{ runDetail.idle_wait_seconds }} 秒</span>
        </div>
      </div>

      <dl class="kv-list">
        <div class="kv">
          <dt>开始 / 结束</dt>
          <dd class="kv-mono">{{ runDetail.started_time ?? '—' }} → {{ runDetail.finished_time ?? '—' }}</dd>
        </div>
        <div class="kv">
          <dt>上传执行</dt>
          <dd>
            <template v-if="runDetail.upload">
              <span class="mono">{{ briefText(runDetail.upload) }}</span>
              <span v-if="runDetail.upload.error_code" class="err-code">{{ runDetail.upload.error_code }}</span>
              <div class="hint kv-mono">
                {{ runDetail.upload.started_time ?? '—' }} → {{ runDetail.upload.finished_time ?? '—' }}
              </div>
            </template>
            <span v-else class="dim">—</span>
          </dd>
        </div>
        <div class="kv">
          <dt>STRM 执行</dt>
          <dd>
            <template v-if="runDetail.openlist">
              <span class="mono">{{ briefText(runDetail.openlist) }}</span>
              <span v-if="runDetail.openlist.error_code" class="err-code">{{ runDetail.openlist.error_code }}</span>
              <div class="hint kv-mono">
                {{ runDetail.openlist.started_time ?? '—' }} → {{ runDetail.openlist.finished_time ?? '—' }}
              </div>
            </template>
            <span v-else class="dim">—</span>
          </dd>
        </div>
        <div v-if="runDetail.error_code" class="kv">
          <dt>错误码</dt>
          <dd>
            <span class="err-code">{{ runDetail.error_code }}</span>
            <div v-if="runDetail.error_message" class="hint err-hint">{{ runDetail.error_message }}</div>
          </dd>
        </div>
        <div class="kv">
          <dt>日志文件</dt>
          <dd class="kv-mono">{{ runDetail.log_path || 'automation_logs/' }}</dd>
        </div>
      </dl>
    </div>

    <template #footer>
      <div class="drawer-footer">
        <button class="btn btn--sm" type="button" @click="openLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <div class="drawer-footer__right">
          <button class="btn btn--sm" type="button" @click="runDetailVisible = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!runDetail"
            @click="runDetail && openRealtime(runDetail)"
          >
            查看运行详情
          </button>
        </div>
      </div>
    </template>
  </el-drawer>

  <!-- 执行记录抽屉：摘要 + 统计 + 键值 + 完整日志（与 STRM 运行记录一致） -->
  <el-drawer
    v-model="drawerVisible"
    :title="current ? `执行记录 #${current.id}` : '执行记录'"
    size="660px"
    destroy-on-close
  >
    <div v-if="current" class="exec-detail">
      <div class="detail-hero">
        <div>
          <h2>
            {{ current.task_name }}
            <span class="pill" :class="statusTone(current.status)"><i />{{ statusText(current.status) }}</span>
          </h2>
          <div class="path">#{{ current.id }} · 第 {{ current.round_no }} 轮 · {{ phaseText(current.phase) }}</div>
        </div>
        <div class="acts">
          <span class="chip chip--sm">{{ phaseText(current.phase) }}</span>
        </div>
      </div>

      <div class="stat-grid">
        <div>
          <span class="k">新增文件</span>
          <span class="v">{{ current.new_file_count }}</span>
        </div>
        <div>
          <span class="k">跳过文件</span>
          <span class="v">{{ current.skipped_file_count }}</span>
        </div>
        <div>
          <span class="k">空闲等待</span>
          <span class="v v--text">{{ current.idle_wait_seconds }} 秒</span>
        </div>
      </div>

      <dl class="kv-list">
        <div class="kv">
          <dt>开始 / 结束</dt>
          <dd class="kv-mono">
            {{ current.started_time ?? '—' }} → {{ current.finished_time ?? '—' }}
          </dd>
        </div>
        <div class="kv">
          <dt>上传执行</dt>
          <dd>
            <template v-if="current.upload">
              <span class="mono">{{ briefText(current.upload) }}</span>
              <span v-if="current.upload.error_code" class="err-code">{{ current.upload.error_code }}</span>
              <div class="hint kv-mono">
                {{ current.upload.started_time ?? '—' }} → {{ current.upload.finished_time ?? '—' }}
              </div>
            </template>
            <span v-else class="dim">—</span>
          </dd>
        </div>
        <div class="kv">
          <dt>STRM 执行</dt>
          <dd>
            <template v-if="current.openlist">
              <span class="mono">{{ briefText(current.openlist) }}</span>
              <span v-if="current.openlist.error_code" class="err-code">{{ current.openlist.error_code }}</span>
              <div class="hint kv-mono">
                {{ current.openlist.started_time ?? '—' }} → {{ current.openlist.finished_time ?? '—' }}
              </div>
            </template>
            <span v-else class="dim">—</span>
          </dd>
        </div>
        <div v-if="current.error_code" class="kv">
          <dt>错误码</dt>
          <dd>
            <span class="err-code">{{ current.error_code }}</span>
            <div v-if="current.error_message" class="hint err-hint">{{ current.error_message }}</div>
          </dd>
        </div>
        <div class="kv">
          <dt>日志文件</dt>
          <dd class="kv-mono">{{ current.log_path || 'automation_logs/' }}</dd>
        </div>
      </dl>

      <div class="param-block">
        <span class="lab">完整日志 · 共 {{ viewerLines.length }} 行</span>
        <div v-loading="drawerLoading" class="detail-term">
          <LogViewer :lines="viewerLines" :max-lines="5000" empty-text="该轮没有日志行" />
        </div>
        <div class="term-foot">
          <span>日志文件为权威源，WebSocket 断线不影响执行</span>
          <span class="mono">{{ current.log_path || 'automation_logs/' }}</span>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="drawer-footer">
        <button class="btn btn--sm" type="button" @click="openLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <div class="drawer-footer__right">
          <button class="btn btn--sm" type="button" @click="drawerVisible = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!current"
            @click="current && openRealtime(current)"
          >
            查看运行详情
          </button>
        </div>
      </div>
    </template>
  </el-drawer>
</template>

<style scoped lang="scss">
.history-page {
  gap: 0;
}

.chip b {
  color: var(--t1);
  font-weight: 600;
}

.chip b.is-success,
.is-success {
  color: var(--success);
}

.hist-title {
  flex: 1;
  min-width: 0;
}

.hist-back {
  flex: none;
  margin-left: -8px;
}

.hist-sub {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rec-main {
  gap: 8px;
}

.rec-id {
  font-size: 13px;
}

.brief-line {
  font-size: 12.5px;
  font-weight: 400;
}
</style>
