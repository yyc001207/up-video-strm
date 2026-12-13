<script setup lang="ts">
/**
 * 云盘上传 · 运行记录（/upload/history）。
 *
 * 两级结构对齐 STRM 运行记录：
 *   一级「任务概览」：按任务汇总最近一次上传与累计执行次数（服务端筛选/排序/分页，
 *   默认按最后执行时间倒序，表头图标切换升降序）；
 *   二级「执行记录」：某任务全部执行（服务端分页与按执行时间升降序），行内可查看明细、日志与重跑；
 *   文件明细与执行日志均为抽屉，日志统一使用 LogViewer 终端回放。
 */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Document, FolderOpened, Refresh, RefreshRight, Search, Tickets, VideoPlay, View } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

import { uploaderApi } from '@/api/uploader'
import EmptyState from '@/components/EmptyState.vue'
import LogViewer from '@/components/LogViewer.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useLogDir } from '@/composables/useLogDir'
import type { HistoryOverviewMeta } from '@/types/openlist'
import type {
  UploadConflictPolicy,
  UploadExecution,
  UploadFileRecord,
  UploadHistorySummaryItem
} from '@/types/uploader'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import { formatDateTime, formatRelativeTime } from '@/utils/date'
import { countText, durationText, triggerText } from '@/utils/format'
import { uploadProgress } from '@/utils/execution'

const router = useRouter()
const { confirmDanger } = useConfirmAction()
const { open: openLogDir } = useLogDir('upload')

const CONFLICT_LABELS: Record<UploadConflictPolicy, string> = {
  skip: '跳过',
  overwrite: '覆盖',
  suffix: '追加后缀'
}

const RECORD_STATUS_LABELS: Record<string, string> = {
  pending: '待处理',
  uploading: '上传中',
  success: '成功',
  skipped: '跳过',
  failed: '失败'
}

// ---------------------------------------------------------------- 一级：任务概览

const listRef = ref<QueryTableExpose | null>(null)
const filteredTotal = ref(0)
const hasFilter = ref(false)
const refreshing = ref(false)

const listColumns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 260 },
  { key: 'active', dataIndex: 'is_active', title: '任务状态', width: 100 },
  { key: 'season', title: '季数 / 起始集', width: 140 },
  { key: 'last', title: '最近执行', width: 170, sortable: true },
  { key: 'files', title: '文件', width: 120, align: 'right' },
  { key: 'duration', title: '耗时', width: 110 },
  { key: 'count', title: '执行次数', width: 100, align: 'right' },
  { key: 'actions', title: '操作', width: 64, align: 'right', fixed: 'right' }
]

const listFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '任务名称 / 本地目录 / 远端目录' },
  {
    name: 'task_status',
    label: '任务状态',
    type: 'select',
    placeholder: '启用任务',
    options: [
      { label: '全部任务', value: 'all' },
      { label: '启用任务', value: 'enabled' },
      { label: '停用任务', value: 'disabled' }
    ]
  },
  {
    name: 'status',
    label: '最近执行结果',
    type: 'select',
    placeholder: '全部结果',
    options: [
      { label: '全部结果', value: 'all' },
      { label: '成功', value: 'success' },
      { label: '失败', value: 'fail' },
      { label: '已取消', value: 'cancelled' },
      { label: '未执行', value: 'none' }
    ]
  },
  { name: 'range', label: '执行时间', type: 'dateRange' }
]

/** 概览派生指标：任务数、有记录数、最近异常数（服务端按全部任务统计）。 */
const overview = ref<HistoryOverviewMeta>({ total: 0, with_record: 0, abnormal: 0 })

/** 一级数据源：关键字 / 任务状态 / 最近状态 / 执行时间范围交给服务端，按最后执行时间升降序并服务端分页。 */
async function querySummary(params: QueryTableParams): Promise<QueryTableResult<UploadHistorySummaryItem>> {
  const keyword = String(params.search.keyword ?? '').trim()
  const status = String(params.search.status ?? 'all')
  const taskStatus = String(params.search.task_status ?? 'enabled')
  const rawRange = params.search.range
  const range =
    Array.isArray(rawRange) && rawRange.length === 2
      ? ([rawRange[0], rawRange[1]] as [string, string])
      : null
  const res = await uploaderApi.historySummary({
    ...(keyword ? { keyword } : {}),
    ...(status !== 'all' ? { status } : {}),
    task_status: taskStatus as 'enabled' | 'disabled' | 'all',
    ...(range ? { start_time: range[0], end_time: range[1] } : {}),
    sort: 'last_run',
    order: params.sort?.order ?? 'desc',
    page: params.page,
    pageSize: params.pageSize
  })
  overview.value = res.data.meta
  filteredTotal.value = res.total ?? res.data.list.length
  return { list: res.data.list, total: filteredTotal.value }
}

function syncFilterState(params: QueryTableParams): void {
  const range = params.search.range
  hasFilter.value =
    Boolean(String(params.search.keyword ?? '').trim()) ||
    String(params.search.status ?? 'all') !== 'all' ||
    String(params.search.task_status ?? 'enabled') !== 'enabled' ||
    (Array.isArray(range) && range.length === 2)
}

async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await listRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

// ---------------------------------------------------------------- 二级：执行记录

const detailTaskId = ref<number | null>(null)
const detailTaskName = ref('')
const detailLocalDir = ref('')
const detailRemoteDir = ref('')
const detailRef = ref<QueryTableExpose | null>(null)
const detailTotal = ref(0)
const viewingDetail = computed(() => detailTaskId.value !== null)

const detailColumns: QueryTableColumn[] = [
  { key: 'rec', title: '执行记录', width: 190 },
  { key: 'status', title: '执行结果', width: 120 },
  { key: 'trigger', title: '谁启动的', minWidth: 150 },
  { key: 'policy', title: '冲突策略', width: 100 },
  { key: 'files', title: '文件', width: 150, align: 'right' },
  { key: 'skipped', title: '跳过', width: 90, align: 'right' },
  { key: 'failed', title: '失败', width: 90, align: 'right' },
  { key: 'duration', title: '耗时', width: 100 },
  { key: 'started', title: '开始时间', width: 170, sortable: true },
  { key: 'actions', title: '操作', width: 104, align: 'right', fixed: 'right' }
]

const detailFields: SearchField[] = [
  {
    name: 'status',
    label: '执行结果',
    type: 'select',
    placeholder: '全部执行结果',
    options: [
      { label: '全部执行结果', value: 'all' },
      { label: '成功', value: 'success' },
      { label: '失败', value: 'fail' },
      { label: '已取消', value: 'cancelled' },
      { label: '执行中', value: 'running' }
    ]
  }
]

/** 二级数据源：状态筛选、按执行时间排序与分页全部交给服务端。 */
async function queryDetail(params: QueryTableParams): Promise<QueryTableResult<UploadExecution>> {
  if (detailTaskId.value === null) return { list: [], total: 0 }
  const status = String(params.search.status ?? 'all')
  const res = await uploaderApi.historyByTask(detailTaskId.value, {
    page: params.page,
    pageSize: params.pageSize,
    ...(status !== 'all' ? { status } : {}),
    order: params.sort?.order ?? 'desc'
  })
  detailTotal.value = res.total ?? res.data.list.length
  return { list: res.data.list, total: detailTotal.value }
}

function openDetail(item: UploadHistorySummaryItem): void {
  detailTaskId.value = item.task_id
  detailTaskName.value = item.task_name
  detailLocalDir.value = item.local_dir ?? ''
  detailRemoteDir.value = item.remote_dir ?? ''
  void detailRef.value?.refresh()
}

function backToList(): void {
  detailTaskId.value = null
  void listRef.value?.refresh()
}

function seasonText(season: number, startEpisode: number): string {
  return `S${String(season).padStart(2, '0')} · 起 ${startEpisode}`
}

function conflictText(policy: string): string {
  return CONFLICT_LABELS[policy as UploadConflictPolicy] ?? policy
}

async function goExecution(): Promise<void> {
  await router.push('/upload/execution')
}

// ---------------------------------------------------------------- 文件明细抽屉

const recordsVisible = ref(false)
const recordsLoading = ref(false)
const records = ref<UploadFileRecord[]>([])
const recordsTotal = ref(0)
const recordsPage = ref(1)
const recordsExecutionId = ref<number | null>(null)
/** 当前打开明细的执行快照：抽屉顶部展示执行摘要。 */
const recordsExecution = ref<UploadExecution | null>(null)
const RECORD_PAGE_SIZE = 20

async function loadRecords(): Promise<void> {
  if (recordsExecutionId.value === null) return
  recordsLoading.value = true
  try {
    const res = await uploaderApi.listFileRecords(recordsExecutionId.value, recordsPage.value, RECORD_PAGE_SIZE)
    records.value = res.data.list
    recordsTotal.value = (res as unknown as { total?: number }).total ?? 0
  } finally {
    recordsLoading.value = false
  }
}

async function openRecords(row: UploadExecution): Promise<void> {
  recordsExecutionId.value = row.id
  recordsExecution.value = row
  recordsPage.value = 1
  recordsVisible.value = true
  await loadRecords()
}

function handleRecordsPageChange(): void {
  void loadRecords()
}

// ---------------------------------------------------------------- 执行日志抽屉

const logVisible = ref(false)
const logLoading = ref(false)
const logExecution = ref<UploadExecution | null>(null)
const logs = ref<{ id: number; log_level: string; content: string; created_time: string | null }[]>([])

/** 后端日志 → LogViewer 行（时间只保留时分秒）。 */
const logLines = computed(() =>
  logs.value.map((log, index) => ({
    seq: index + 1,
    level: log.log_level,
    ts: formatDateTime(log.created_time).slice(11),
    message: log.content
  }))
)

async function openLogs(row: UploadExecution): Promise<void> {
  logExecution.value = row
  logVisible.value = true
  logLoading.value = true
  logs.value = []
  try {
    const res = await uploaderApi.listExecutionLogs(row.id, 1, 500)
    logs.value = res.data.list
  } finally {
    logLoading.value = false
  }
}

/** 打开该执行的运行详情页（只查看，不重新启动）。 */
async function goRealtime(row: UploadExecution): Promise<void> {
  logVisible.value = false
  recordsVisible.value = false
  await router.push({
    name: 'UploadRealtime',
    query: {
      execs: JSON.stringify([
        { executionId: row.id, taskId: row.task_id, taskName: row.task_name }
      ])
    }
  })
}

// ---------------------------------------------------------------- 重跑

const retryingId = ref<number | null>(null)

/** 执行中的记录不可重跑，避免命中后端互斥闸门。 */
function isRetryDisabled(row: UploadExecution): boolean {
  return row.status === 'running' || retryingId.value === row.id
}

/** 以原执行的固化参数重跑：新建执行记录后跳转运行详情，由 WS 连接后启动。 */
async function handleRetry(row: UploadExecution): Promise<void> {
  if (isRetryDisabled(row)) return
  const ok = await confirmDanger({
    title: '重新执行',
    message: `将按原参数（冲突策略：${CONFLICT_LABELS[row.conflict_policy]}、并发 ${row.concurrency}、重试 ${row.retry_times} 次）重新创建并启动执行，是否继续？`,
    confirmText: '重新执行'
  })
  if (!ok) return
  retryingId.value = row.id
  try {
    const res = await uploaderApi.retryExecution(row.id)
    const created = res.data
    ElMessage.success('已创建新的执行记录，正在跳转运行详情')
    await router.push({
      name: 'UploadRealtime',
      query: {
        execs: JSON.stringify([
          { executionId: created.id, taskId: created.task_id, taskName: created.task_name }
        ])
      }
    })
  } catch {
    /* 拦截器已提示 */
  } finally {
    retryingId.value = null
  }
}
</script>

<template>
  <!-- 一级：任务概览 -->
  <div v-if="!viewingDetail" class="page page--list history-page">
    <QueryTable
      ref="listRef"
      :columns="listColumns"
      :fields="listFields"
      :initial-search="{ status: 'all', task_status: 'enabled' }"
      :default-sort="{ field: 'last', order: 'desc' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="task_id"
      fit-height
      empty-text="暂无上传历史"
      :query="querySummary"
      @search="syncFilterState"
      @reset="syncFilterState"
    >
      <template #toolbar>
        <div class="qt-title">
          任务概览
          <span class="qt-count">{{ filteredTotal }}</span>
          <span class="panel-sub qt-title-sub">按最后执行时间排序，点表头切换升降序</span>
        </div>
        <div class="qt-tools">
          <span class="chip chip--sm">任务 <b>{{ overview.total }}</b></span>
          <span class="chip chip--sm">有记录 <b>{{ overview.with_record }}</b></span>
          <span v-if="overview.abnormal" class="chip chip--sm">
            异常 <b class="is-danger">{{ overview.abnormal }}</b>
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
            <span class="nm" :title="row.task_name">{{ row.task_name }}</span>
          </div>
          <div class="l2" :title="`${row.local_dir || '—'} → 云端 ${row.remote_dir || '—'}`">
            {{ row.local_dir || '—' }}
          </div>
        </div>
      </template>

      <template #cell-active="{ row }">
        <span v-if="row.is_active === null || row.is_active === undefined" class="sub-meta">—</span>
        <span v-else class="pill" :class="row.is_active ? 'pill--success' : 'pill--idle'">
          <i />
          {{ row.is_active ? '启用' : '停用' }}
        </span>
      </template>

      <template #cell-season="{ row }">
        <span class="sub-meta">{{ seasonText(row.season, row.start_episode) }}</span>
      </template>

      <template #cell-last="{ row }">
        <div class="cell-status">
          <StatusPill v-if="row.last_execution" :status="row.last_execution.status" :breathe="false" />
          <span v-else class="pill pill--idle"><i />未执行</span>
          <span class="sub-meta">
            {{
              row.last_execution
                ? formatRelativeTime(row.last_execution.started_time ?? row.last_execution.created_time)
                : '尚无执行记录'
            }}
          </span>
        </div>
      </template>

      <template #cell-files="{ row }">
        <span class="num-cell">
          {{ row.last_execution ? countText(row.last_execution.file_success, row.last_execution.file_total) : '—' }}
        </span>
      </template>

      <template #cell-duration="{ row }">
        <span class="sub-meta">{{ row.last_execution ? durationText(row.last_execution.duration_seconds) : '—' }}</span>
      </template>

      <template #cell-count="{ row }">
        <span class="num-cell">{{ row.total_executions }} 次</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions row-actions--always">
          <el-tooltip content="查看该任务的执行记录" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="查看记录" @click.stop="openDetail(row)">
                <el-icon :size="14"><Document /></el-icon>
              </button>
            </span>
          </el-tooltip>
        </div>
      </template>

      <template #empty>
        <EmptyState
          :title="hasFilter ? '没有符合条件的任务' : '还没有上传历史'"
          :description="
            hasFilter
              ? '调整任务名称、任务状态、最近执行结果或执行时间后重新查询，本地目录与远端目录也参与关键字匹配。'
              : '执行一次上传任务后，这里会按任务汇总最近状态、文件数与执行次数。'
          "
          :action-text="hasFilter ? '清除查询条件' : '开始执行'"
          @action="hasFilter ? listRef?.reset() : goExecution()"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasFilter" /><VideoPlay v-else /></el-icon>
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
      :default-sort="{ field: 'started', order: 'desc' }"
      :search-columns="2"
      :page-size="20"
      :page-sizes="[20]"
      row-key="id"
      fit-height
      empty-text="该任务还没有执行记录"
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
            {{ detailTaskName }} · {{ detailLocalDir || '—' }} → {{ detailRemoteDir || '—' }}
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
          <button class="btn btn--sm btn--ghost" type="button" @click="router.push('/upload/realtime')">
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

      <template #cell-rec="{ row }">
        <div class="cell-main">
          <div class="l1 rec-main">
            <span class="mono rec-id">#{{ row.id }}</span>
            <span class="dim sub-meta">{{ String(row.started_time ?? row.created_time ?? '').slice(5, 16) }}</span>
          </div>
          <div class="l2">{{ triggerText(row) }}</div>
        </div>
      </template>

      <template #cell-status="{ row }">
        <StatusPill :status="row.status" :breathe="false" />
      </template>

      <template #cell-trigger="{ row }">
        <span class="chip chip--sm" :class="{ 'chip--accent': row.trigger_source === 'automation' }">
          {{ triggerText(row) }}
        </span>
      </template>

      <template #cell-policy="{ row }">
        <span class="chip chip--sm">{{ conflictText(row.conflict_policy) }}</span>
      </template>

      <template #cell-files="{ row }">
        <div class="cell-main">
          <div class="vid-line">
            <span class="mono">{{ row.file_success }}</span>
            <span class="dim"> / {{ row.file_total }}</span>
          </div>
          <span class="bar bar--thin bar--row vid-bar">
            <i :style="{ width: `${uploadProgress(row) ?? 0}%` }" />
          </span>
        </div>
      </template>

      <template #cell-skipped="{ row }">
        <span class="num-cell">{{ row.file_skipped }}</span>
      </template>

      <template #cell-failed="{ row }">
        <span class="num-cell" :class="{ 'is-danger': row.file_failed > 0 }">{{ row.file_failed || '—' }}</span>
      </template>

      <template #cell-duration="{ row }">
        <span class="sub-meta">{{ durationText(row.duration_seconds) }}</span>
      </template>

      <template #cell-started="{ row }">
        <span class="sub-meta">{{ formatDateTime(row.started_time) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions row-actions--always">
          <el-tooltip content="执行明细与文件明细" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="执行明细" @click.stop="openRecords(row)">
                <el-icon :size="14"><View /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip content="执行日志" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="执行日志" @click.stop="openLogs(row)">
                <el-icon :size="14"><Tickets /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip
            :content="isRetryDisabled(row) ? '执行中，暂不能重跑' : '按原参数重跑'"
            placement="top"
            :show-after="240"
          >
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                aria-label="重跑"
                :disabled="isRetryDisabled(row)"
                @click.stop="handleRetry(row)"
              >
                <el-icon :size="14"><RefreshRight /></el-icon>
              </button>
            </span>
          </el-tooltip>
        </div>
      </template>
    </QueryTable>
  </div>

  <!-- 文件粒度明细 -->
  <el-drawer
    v-model="recordsVisible"
    :title="`执行明细 #${recordsExecutionId ?? ''}`"
    size="760px"
    destroy-on-close
  >
    <div v-loading="recordsLoading" class="records-body">
      <div v-if="recordsExecution" class="exec-detail records-summary">
        <div class="detail-hero">
          <div>
            <h2>
              {{ recordsExecution.task_name }}
              <span class="sub-meta">执行结果</span>
              <StatusPill :status="recordsExecution.status" :breathe="false" />
            </h2>
            <div class="path">
              #{{ recordsExecution.id }} · {{ recordsExecution.local_dir || '—' }} →
              {{ recordsExecution.remote_dir || '—' }}
            </div>
          </div>
          <div class="acts">
            <span class="chip chip--sm">{{ conflictText(recordsExecution.conflict_policy) }}</span>
          </div>
        </div>

        <div class="stat-grid">
          <div>
            <span class="k">文件成功</span>
            <span class="v">
              {{ recordsExecution.file_success }}<small>/{{ recordsExecution.file_total }}</small>
            </span>
          </div>
          <div>
            <span class="k">跳过 / 失败</span>
            <span class="v">
              {{ recordsExecution.file_skipped }}<small>/{{ recordsExecution.file_failed }}</small>
            </span>
          </div>
          <div>
            <span class="k">用时</span>
            <span class="v v--text">
              {{ recordsExecution.status === 'running' ? '进行中' : durationText(recordsExecution.duration_seconds) }}
            </span>
          </div>
        </div>

        <div v-if="recordsExecution.status === 'running' || recordsExecution.status === 'success'" class="progress-line">
          <span class="bar"><i :style="{ width: `${uploadProgress(recordsExecution) ?? 0}%` }" /></span>
          <span class="pct">{{ uploadProgress(recordsExecution) ?? 0 }}%</span>
        </div>

        <dl class="kv-list">
          <div class="kv">
            <dt>开始 / 结束</dt>
            <dd class="kv-mono">
              {{ formatDateTime(recordsExecution.started_time) }} →
              {{ recordsExecution.finished_time ? formatDateTime(recordsExecution.finished_time) : '进行中' }}
            </dd>
          </div>
          <div class="kv">
            <dt>触发来源</dt>
            <dd>{{ triggerText(recordsExecution) }}</dd>
          </div>
          <div class="kv">
            <dt>执行参数</dt>
            <dd>
              冲突策略 {{ conflictText(recordsExecution.conflict_policy) }} · 并发
              {{ recordsExecution.concurrency }} · 重试 {{ recordsExecution.retry_times }} 次
              <span v-if="recordsExecution.dry_run" class="chip chip--sm chip--accent">试运行</span>
            </dd>
          </div>
          <div class="kv">
            <dt>日志文件</dt>
            <dd class="kv-mono">{{ recordsExecution.log_path || 'upload_logs/' }}</dd>
          </div>
          <div v-if="recordsExecution.error_code" class="kv">
            <dt>错误码</dt>
            <dd>
              <span class="err-code">{{ recordsExecution.error_code }}</span>
              <div v-if="recordsExecution.error_message" class="hint err-hint">
                {{ recordsExecution.error_message }}
              </div>
            </dd>
          </div>
        </dl>
      </div>

      <el-table :data="records" row-key="id" class="records-table">
        <el-table-column label="本地文件" min-width="200" show-overflow-tooltip>
          <template #default="{ row }"><span class="cell-path">{{ row.local_path }}</span></template>
        </el-table-column>
        <el-table-column label="相对目录" width="130" show-overflow-tooltip>
          <template #default="{ row }"><span class="cell-path">{{ row.relative_dir || '/' }}</span></template>
        </el-table-column>
        <el-table-column label="远端名称" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.remote_name }}</template>
        </el-table-column>
        <el-table-column label="远端路径" min-width="220" show-overflow-tooltip>
          <template #default="{ row }"><span class="cell-path">{{ row.remote_path || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="大小" width="100" align="right">
          <template #default="{ row }">
            <span class="num-cell">{{ (row.size / 1024 / 1024).toFixed(2) }} MB</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">{{ RECORD_STATUS_LABELS[row.status] ?? row.status }}</template>
        </el-table-column>
        <el-table-column label="原因" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.reason || '—' }}</template>
        </el-table-column>
        <template #empty>
          <EmptyState title="暂无文件明细" compact />
        </template>
      </el-table>
      <div class="records-pager">
        <el-pagination
          v-model:current-page="recordsPage"
          :total="recordsTotal"
          :page-size="RECORD_PAGE_SIZE"
          layout="total, prev, pager, next"
          @current-change="handleRecordsPageChange"
        />
      </div>
    </div>

    <template #footer>
      <div class="drawer-footer">
        <button class="btn btn--sm" type="button" @click="openLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <div class="drawer-footer__right">
          <button class="btn btn--sm" type="button" @click="recordsVisible = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!recordsExecution"
            @click="recordsExecution && goRealtime(recordsExecution)"
          >
            查看运行详情
          </button>
        </div>
      </div>
    </template>
  </el-drawer>

  <!-- 执行日志抽屉：只显示该次执行的日志 -->
  <el-drawer
    v-model="logVisible"
    :title="logExecution ? `执行日志 #${logExecution.id}` : '执行日志'"
    size="720px"
    destroy-on-close
  >
    <div v-loading="logLoading" class="log-drawer">
      <LogViewer :lines="logLines" :max-lines="5000" empty-text="该执行没有日志行" />
    </div>

    <template #footer>
      <div class="drawer-footer">
        <button class="btn btn--sm" type="button" @click="openLogDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <div class="drawer-footer__right">
          <button class="btn btn--sm" type="button" @click="logVisible = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!logExecution"
            @click="logExecution && goRealtime(logExecution)"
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

.chip b.is-danger,
.is-danger {
  color: var(--danger);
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

.vid-line {
  color: var(--t1);
  font-size: 12.5px;
}

.vid-bar {
  margin-top: 5px;
}

.records-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  overflow-y: auto;
}

.records-summary {
  flex: none;
}

.records-pager {
  display: flex;
  justify-content: flex-end;
}

.log-drawer {
  height: 60vh;
}

// 抽屉底部：左侧打开日志文件夹，右侧关闭 / 查看运行详情
.drawer-footer {
  justify-content: space-between;
}
</style>
