<script setup lang="ts">
/**
 * STRM 生成 · 运行记录（/schedule/history）。
 *
 * 两级结构对齐设计原型：
 *   一级「任务概览」：按任务汇总执行次数、最近执行、累计视频与失败数（服务端筛选/排序/分页，
 *   默认按最后执行时间倒序，表头图标切换升降序）；
 *   二级「执行记录」：某任务的全部执行（服务端分页与按执行时间升降序），点行打开「执行记录」抽屉——
 *   抽屉内为任务摘要、三项统计、进度、键值信息与完整日志，可跳转运行详情。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Document, FolderOpened, Refresh, RefreshRight, Tickets, VideoPlay, View } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

import { openlistApi } from '@/api/openlist'
import EmptyState from '@/components/EmptyState.vue'
import LogViewer from '@/components/LogViewer.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useLogDir } from '@/composables/useLogDir'
import { useOpenlistStore } from '@/stores/openlist'
import {
  EXECUTION_DETAIL_FILTER_OPTIONS,
  EXECUTION_RESULT_FILTER_OPTIONS,
  RUN_STATE_FILTER_OPTIONS,
  TASK_STATUS_FILTER_OPTIONS,
  TASK_STATUS_LABELS,
  runStateText,
  runStateTone
} from '@/utils/status'
import type { HistoryOverviewMeta, HistorySummaryItem, OpenListExecution, OpenListLog } from '@/types/openlist'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import { formatDateTime, formatRelativeTime } from '@/utils/date'
import { durationText, triggerText } from '@/utils/format'
import { joinOutputRoot } from '@/utils/openlistPath'

const router = useRouter()
const store = useOpenlistStore()
const { confirmDanger } = useConfirmAction()
const { open: openLogDir } = useLogDir('openlist')

// ---------------------------------------------------------------- 一级：任务概览

const listRef = ref<QueryTableExpose | null>(null)
const filteredTotal = ref(0)
const hasFilter = ref(false)
const refreshing = ref(false)

/** 概览派生指标：任务数、有记录数、最近异常数（服务端按全部任务统计）。 */
const overview = ref<HistoryOverviewMeta>({ total: 0, with_record: 0, abnormal: 0 })

const listColumns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 240 },
  { key: 'active', dataIndex: 'is_active', title: '任务状态', width: 100 },
  { key: 'run_state', title: '运行状态', width: 110 },
  { key: 'count', title: '执行次数', width: 170 },
  { key: 'last', title: '执行结果', width: 170, sortable: true },
  { key: 'videos', title: '累计视频', width: 110, align: 'right' },
  { key: 'fail', title: '失败', width: 90, align: 'right' },
  { key: 'actions', title: '操作', width: 64, align: 'right', fixed: 'right' }
]

const listFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '任务名称 / 处理路径' },
  {
    name: 'task_status',
    label: '任务状态',
    type: 'select',
    placeholder: '启用任务',
    options: TASK_STATUS_FILTER_OPTIONS
  },
  {
    name: 'status',
    label: '执行结果',
    type: 'select',
    placeholder: '全部结果',
    options: EXECUTION_RESULT_FILTER_OPTIONS
  },
  {
    name: 'run_status',
    label: '运行状态',
    type: 'select',
    placeholder: '全部运行状态',
    options: RUN_STATE_FILTER_OPTIONS
  }
]

/** 一级数据源：关键字、任务状态、执行结果与运行状态交给服务端，按最后执行时间升降序并服务端分页。 */
async function querySummary(params: QueryTableParams): Promise<QueryTableResult<HistorySummaryItem>> {
  const keyword = String(params.search.keyword ?? '').trim()
  const status = String(params.search.status ?? 'all') || 'all'
  const runStatus = String(params.search.run_status ?? 'all') || 'all'
  const taskStatus = String(params.search.task_status ?? 'enabled')
  const res = await openlistApi.historySummary({
    ...(keyword ? { keyword } : {}),
    ...(status !== 'all' ? { status } : {}),
    ...(runStatus !== 'all' ? { run_status: runStatus } : {}),
    task_status: taskStatus as 'enabled' | 'disabled' | 'all',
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
  hasFilter.value =
    Boolean(String(params.search.keyword ?? '').trim()) ||
    (String(params.search.status ?? 'all') || 'all') !== 'all' ||
    (String(params.search.run_status ?? 'all') || 'all') !== 'all' ||
    String(params.search.task_status ?? 'enabled') !== 'enabled'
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
const detailProcessPath = ref('')
const detailStats = ref<HistorySummaryItem['stats']>()
const detailRef = ref<QueryTableExpose | null>(null)
const detailTotal = ref(0)
const viewingDetail = computed(() => detailTaskId.value !== null)

const detailColumns: QueryTableColumn[] = [
  { key: 'rec', title: '执行记录', width: 190, sortable: true },
  { key: 'task', title: '任务', minWidth: 200 },
  { key: 'mode', title: '模式', width: 96 },
  { key: 'videos', title: '视频', width: 130 },
  { key: 'subtitles', title: '字幕', width: 110, align: 'right' },
  { key: 'duration', title: '用时', width: 100 },
  { key: 'status', title: '执行结果', width: 120 },
  { key: 'actions', title: '操作', width: 104, align: 'right', fixed: 'right' }
]

const detailFields: SearchField[] = [
  {
    name: 'status',
    label: '执行结果',
    type: 'select',
    placeholder: '全部执行结果',
    options: EXECUTION_DETAIL_FILTER_OPTIONS
  }
]

/** 二级数据源：状态筛选、按执行时间排序与分页全部交给服务端。 */
async function queryDetail(params: QueryTableParams): Promise<QueryTableResult<OpenListExecution>> {
  if (detailTaskId.value === null) return { list: [], total: 0 }
  const status = String(params.search.status ?? 'all') || 'all'
  const res = await openlistApi.historyByTask(detailTaskId.value, {
    page: params.page,
    pageSize: params.pageSize,
    ...(status !== 'all' ? { status } : {}),
    order: params.sort?.order ?? 'desc'
  })
  detailTotal.value = res.total ?? res.data.list.length
  return { list: res.data.list, total: detailTotal.value }
}

function openDetail(item: HistorySummaryItem): void {
  detailTaskId.value = item.task_id
  detailTaskName.value = item.task_name
  detailProcessPath.value = item.process_path ?? ''
  detailStats.value = item.stats
  void detailRef.value?.refresh()
}

function backToList(): void {
  detailTaskId.value = null
  detailStats.value = undefined
  void listRef.value?.refresh()
}

/** 执行模式文案：仅 strm / 全量 / 增量。 */
function modeText(execution: OpenListExecution): string {
  if (execution.strm_only) return '仅 strm'
  return execution.is_force ? '全量' : '增量'
}

/** 视频进度百分比。 */
function execPercent(execution: OpenListExecution): number {
  if (!execution.video_total_count) return 0
  return Math.round((execution.video_success_count / execution.video_total_count) * 100)
}

// ---------------------------------------------------------------- 明细 / 重跑

const detailVisible = ref(false)
const detailExecution = ref<OpenListExecution | null>(null)
const retryingId = ref<number | null>(null)

/** 执行中（含同任务的其他执行）不可重跑，避免命中后端互斥闸门。 */
function isExecutionRunning(execution: OpenListExecution): boolean {
  if (execution.status === 'running') return true
  return execution.task_id > 0 && store.runningTaskIds.has(execution.task_id)
}

function openExecutionDetail(execution: OpenListExecution): void {
  detailExecution.value = execution
  detailVisible.value = true
}

/** 按原执行固化的参数重跑：新建执行记录后跳转运行详情，由 WS 连接成功后启动。 */
async function handleRetry(execution: OpenListExecution): Promise<void> {
  if (isExecutionRunning(execution) || retryingId.value !== null) return
  const ok = await confirmDanger({
    title: '重新执行',
    message: `将按原参数（模式：${modeText(execution)}、处理路径：${execution.process_path || '—'}）重新创建并启动执行，是否继续？`,
    confirmText: '重新执行'
  })
  if (!ok) return
  retryingId.value = execution.id
  try {
    const created = execution.task_id > 0
      ? (await openlistApi.createExecution({
          task_id: execution.task_id,
          is_incremental: execution.is_incremental,
          is_force: execution.is_force,
          strm_only: execution.strm_only
        })).data
      : (await openlistApi.batchCreateDirExecutions({
          dirs: [{ path: execution.process_path, output_dir: execution.output_dir }],
          is_incremental: execution.is_incremental,
          is_force: execution.is_force,
          strm_only: execution.strm_only
        })).data.list[0]
    if (!created) {
      ElMessage.warning('未能创建新的执行记录，请重试')
      return
    }
    ElMessage.success('已创建新的执行记录，正在跳转运行详情')
    await router.push({
      path: '/schedule/realtime',
      query: {
        execs: JSON.stringify([
          {
            executionId: created.id,
            taskId: created.task_id,
            taskName: created.task_name,
            launch: true
          }
        ])
      }
    })
  } catch {
    /* 拦截器已提示 */
  } finally {
    retryingId.value = null
  }
}

// ---------------------------------------------------------------- 执行记录抽屉

const drawerOpen = ref(false)
const current = ref<OpenListExecution | null>(null)
const logsLoading = ref(false)
const logs = ref<OpenListLog[]>([])

/** 后端日志 → LogViewer 行（时间只保留时分秒）。 */
const logLines = computed(() =>
  logs.value.map((log, index) => ({
    seq: index + 1,
    level: log.log_level,
    ts: formatDateTime(log.created_time).slice(11),
    message: log.content
  }))
)

async function openExecution(execution: OpenListExecution): Promise<void> {
  current.value = execution
  drawerOpen.value = true
  logsLoading.value = true
  logs.value = []
  try {
    const res = await openlistApi.listExecutionLogs(execution.id, 1, 500)
    logs.value = res.data.list
  } finally {
    logsLoading.value = false
  }
}

/** 打开该执行的运行详情页（只查看，不重新启动）。 */
async function goRealtime(execution: OpenListExecution): Promise<void> {
  const items = [
    {
      executionId: execution.id,
      taskId: execution.task_id,
      taskName: execution.task_name,
      launch: false
    }
  ]
  drawerOpen.value = false
  detailVisible.value = false
  await router.push({ path: '/schedule/realtime', query: { execs: JSON.stringify(items) } })
}

function goExecution(): void {
  void router.push('/schedule/execution')
}

onMounted(async () => {
  await Promise.all([store.fetchConfig(), store.fetchRunning(true).catch(() => {
    /* 顶栏缓存失败不影响运行记录加载 */
  })])
})
</script>

<template>
  <!-- 一级：任务概览 -->
  <div v-if="!viewingDetail" class="page page--list history-page">
    <QueryTable
      ref="listRef"
      :columns="listColumns"
      :fields="listFields"
      :initial-search="{ task_status: 'enabled' }"
      :default-sort="{ field: 'last', order: 'desc' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="task_id"
      fit-height
      empty-text="暂无任务记录"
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
          <div class="l2" :title="row.process_path">{{ row.process_path || '—' }}</div>
        </div>
      </template>

      <template #cell-active="{ row }">
        <span v-if="row.is_active === null || row.is_active === undefined" class="sub-meta">—</span>
        <span v-else class="pill" :class="row.is_active ? 'pill--success' : 'pill--idle'">
          <i />
          {{ row.is_active ? TASK_STATUS_LABELS.enabled : TASK_STATUS_LABELS.disabled }}
        </span>
      </template>

      <template #cell-count="{ row }">
        <div class="cell-main">
          <div class="l1 count-main">{{ row.stats?.total_executions ?? 0 }} 次</div>
          <div class="sub-meta">
            成功 {{ row.stats?.successful_executions ?? 0 }} · 异常 {{ row.stats?.failed_executions ?? 0 }}
          </div>
        </div>
      </template>

      <template #cell-run_state="{ row }">
        <span class="pill" :class="runStateTone(row.run_state)">
          <i />{{ runStateText(row.run_state) }}
        </span>
      </template>

      <template #cell-last="{ row }">
        <div class="cell-status">
          <StatusPill v-if="row.last_result" :status="row.last_result" :breathe="false" />
          <span v-else class="sub-meta">—</span>
          <span class="sub-meta">
            {{
              row.execution
                ? formatRelativeTime(row.execution.started_time ?? row.execution.created_time)
                : '尚无执行记录'
            }}
          </span>
        </div>
      </template>

      <template #cell-videos="{ row }">
        <span class="num-cell">{{ row.stats?.total_videos ?? 0 }}</span>
      </template>

      <template #cell-fail="{ row }">
        <span class="num-cell" :class="{ 'is-danger': (row.stats?.failed_executions ?? 0) > 0 }">
          {{ (row.stats?.failed_executions ?? 0) || '—' }}
        </span>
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
          :title="hasFilter ? '没有符合条件的任务' : '还没有任务记录'"
          :description="
            hasFilter
              ? '调整任务名称、任务状态或最近执行结果后重新查询，处理路径也参与关键字匹配。'
              : '先创建任务并执行一次，这里会按任务汇总执行次数、最近状态与异常数量。'
          "
          :action-text="hasFilter ? '清除查询条件' : '去添加任务'"
          @action="hasFilter ? listRef?.reset() : router.push('/schedule/tasks')"
        />
      </template>
    </QueryTable>
  </div>

  <!-- 二级：某任务的执行记录 -->
  <div v-else class="page page--list history-page">
    <QueryTable
      ref="detailRef"
      :columns="detailColumns"
      :fields="detailFields"
      :initial-search="{}"
      :default-sort="{ field: 'rec', order: 'desc' }"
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
            {{ detailTaskName }} · {{ detailProcessPath || '—' }} · 共
            {{ detailStats?.total_executions ?? detailTotal }} 条
          </span>
        </div>
        <div class="qt-tools">
          <span class="chip chip--sm">
            成功 <b class="is-success">{{ detailStats?.successful_executions ?? 0 }}</b>
          </span>
          <span class="chip chip--sm">
            异常 <b class="is-danger">{{ detailStats?.failed_executions ?? 0 }}</b>
          </span>
          <span class="chip chip--sm">累计视频 <b>{{ detailStats?.total_video_success ?? 0 }}</b></span>
          <span class="toolbar-divider" />
          <button class="btn btn--sm" type="button" @click="goExecution">
            <el-icon :size="14"><VideoPlay /></el-icon>
            开始执行
          </button>
          <button class="btn btn--sm btn--ghost" type="button" @click="router.push('/schedule/realtime')">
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
            <span class="dim rec-time">{{ String(row.started_time ?? row.created_time ?? '').slice(5, 16) }}</span>
          </div>
          <div class="l2">{{ triggerText(row) }}</div>
        </div>
      </template>

      <template #cell-task="{ row }">
        <div class="cell-main">
          <div class="l1"><span class="nm" :title="row.task_name">{{ row.task_name }}</span></div>
          <div class="l2" :title="row.process_path">{{ row.process_path || '—' }}</div>
        </div>
      </template>

      <template #cell-mode="{ row }">
        <span class="chip chip--sm">{{ modeText(row) }}</span>
      </template>

      <template #cell-videos="{ row }">
        <div class="cell-main">
          <div class="vid-line">
            <span class="mono">{{ row.video_success_count }}</span>
            <span class="dim"> / {{ row.video_total_count }}</span>
          </div>
          <span class="bar bar--thin bar--row vid-bar">
            <i :style="{ width: `${execPercent(row)}%` }" />
          </span>
        </div>
      </template>

      <template #cell-subtitles="{ row }">
        <span class="num-cell mono">
          {{ row.subtitle_success_count }}<span class="dim"> / {{ row.subtitle_total_count }}</span>
        </span>
      </template>

      <template #cell-duration="{ row }">
        <span class="sub-meta">{{ durationText(row.duration_seconds) }}</span>
      </template>

      <template #cell-status="{ row }">
        <!-- 执行结果只表达已结束的结局；本条还在跑时显示「—」，进度看左侧计数 / 进度列 -->
        <StatusPill v-if="row.status !== 'running'" :status="row.status" :breathe="false" />
        <span v-else class="sub-meta">—</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions row-actions--always">
          <el-tooltip content="执行明细（参数、统计与进度）" placement="top" :show-after="240">
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                aria-label="执行明细"
                @click.stop="openExecutionDetail(row)"
              >
                <el-icon :size="14"><View /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip content="执行日志" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="执行日志" @click.stop="openExecution(row)">
                <el-icon :size="14"><Tickets /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip
            :content="isExecutionRunning(row) ? '任务正在执行，暂不能重跑' : '按原参数重跑'"
            placement="top"
            :show-after="240"
          >
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                aria-label="重跑"
                :disabled="isExecutionRunning(row) || retryingId === row.id"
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

  <!-- 执行明细抽屉：参数快照 + 统计 + 键值（日志在「日志」抽屉里） -->
  <el-drawer
    v-model="detailVisible"
    :title="detailExecution ? `执行明细 #${detailExecution.id}` : '执行明细'"
    size="560px"
    destroy-on-close
  >
    <div v-if="detailExecution" class="exec-detail">
      <div class="detail-hero">
        <div>
          <h2>
            {{ detailExecution.task_name }}
            <span class="sub-meta">执行结果</span>
            <StatusPill :status="detailExecution.status" :breathe="false" />
          </h2>
          <div class="path">#{{ detailExecution.id }} · {{ detailExecution.process_path || '—' }}</div>
        </div>
        <div class="acts">
          <span class="chip chip--sm">{{ modeText(detailExecution) }}</span>
        </div>
      </div>

      <div class="stat-grid">
        <div>
          <span class="k">视频成功</span>
          <span class="v">
            {{ detailExecution.video_success_count }}<small>/{{ detailExecution.video_total_count }}</small>
          </span>
        </div>
        <div>
          <span class="k">字幕成功</span>
          <span class="v">
            {{ detailExecution.subtitle_success_count }}<small>/{{ detailExecution.subtitle_total_count }}</small>
          </span>
        </div>
        <div>
          <span class="k">用时</span>
          <span class="v v--text">
            {{ detailExecution.status === 'running' ? '进行中' : durationText(detailExecution.duration_seconds) }}
          </span>
        </div>
      </div>

      <div v-if="detailExecution.status === 'running' || detailExecution.status === 'success'" class="progress-line">
        <span class="bar"><i :style="{ width: `${execPercent(detailExecution)}%` }" /></span>
        <span class="pct">{{ execPercent(detailExecution) }}%</span>
      </div>

      <dl class="kv-list">
        <div class="kv">
          <dt>开始 / 结束</dt>
          <dd class="kv-mono">
            {{ formatDateTime(detailExecution.started_time) }} →
            {{ detailExecution.finished_time ? formatDateTime(detailExecution.finished_time) : '进行中' }}
          </dd>
        </div>
        <div class="kv">
          <dt>触发来源</dt>
          <dd>{{ triggerText(detailExecution) }}</dd>
        </div>
        <div class="kv">
          <dt>执行模式</dt>
          <dd>{{ modeText(detailExecution) }}</dd>
        </div>
        <div class="kv">
          <dt>处理路径</dt>
          <dd class="kv-mono">{{ detailExecution.process_path || '—' }}</dd>
        </div>
        <div class="kv">
          <dt>输出目录</dt>
          <dd class="kv-mono">
            {{ joinOutputRoot(store.config?.output_root, detailExecution.output_dir) }}
          </dd>
        </div>
        <div class="kv">
          <dt>日志文件</dt>
          <dd class="kv-mono">{{ detailExecution.log_path || 'openlist_logs/' }}</dd>
        </div>
        <div v-if="detailExecution.error_code" class="kv">
          <dt>错误码</dt>
          <dd>
            <span class="err-code">{{ detailExecution.error_code }}</span>
            <div v-if="detailExecution.error_message" class="hint err-hint">
              {{ detailExecution.error_message }}
            </div>
          </dd>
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
          <button class="btn btn--sm" type="button" @click="detailVisible = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!detailExecution"
            @click="detailExecution && goRealtime(detailExecution)"
          >
            查看运行详情
          </button>
        </div>
      </div>
    </template>
  </el-drawer>

  <!-- 执行日志抽屉：只显示该次执行的日志 -->
  <el-drawer
    v-model="drawerOpen"
    :title="current ? `执行日志 #${current.id}` : '执行日志'"
    size="720px"
    destroy-on-close
  >
    <div v-loading="logsLoading" class="log-drawer">
      <LogViewer :lines="logLines" :max-lines="5000" empty-text="该执行没有日志行" />
    </div>

    <template #footer>
      <div class="drawer-footer">
        <button class="btn btn--sm" type="button" @click="openLogDir()">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <div class="drawer-footer__right">
          <button class="btn btn--sm" type="button" @click="drawerOpen = false">关闭</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!current"
            @click="current && goRealtime(current)"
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

.qt-title-sub {
  margin-left: 6px;
}

.toolbar-divider {
  width: 1px;
  height: 18px;
  background: var(--line);
}

.chip b {
  color: var(--t1);
  font-weight: 600;
}

.chip b.is-success {
  color: var(--success);
}

.chip b.is-danger,
.is-danger {
  color: var(--danger);
}

.row-clickable {
  cursor: pointer;
}

.row-clickable:hover .l1 .nm {
  color: var(--brand);
}

.count-main {
  font-size: 13px;
  font-weight: 600;
}

.sub-meta {
  color: var(--t4);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}

.num-cell {
  font-variant-numeric: tabular-nums;
}

.cell-status {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.row-actions--always {
  opacity: 1;
}

.rec-main {
  gap: 8px;
}

.rec-id {
  font-size: 13px;
}

.rec-time {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.vid-line {
  color: var(--t1);
  font-size: 12.5px;
}

.vid-bar {
  margin-top: 5px;
}

// ---- 执行记录抽屉 ----
.exec-detail {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.detail-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.detail-hero h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--t1);
  font-size: 19px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.detail-hero .path {
  margin-top: 6px;
  color: var(--t4);
  font-family: var(--mono);
  font-size: 12px;
  word-break: break-all;
}

.detail-hero .acts {
  display: flex;
  flex: none;
  gap: 8px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.stat-grid > div {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface-2);
}

.stat-grid .k {
  color: var(--t3);
  font-size: 12px;
}

.stat-grid .v {
  color: var(--t1);
  font-size: 20px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.stat-grid .v small {
  margin-left: 2px;
  color: var(--t4);
  font-size: 12px;
  font-weight: 400;
}

.stat-grid .v--text {
  font-size: 15px;
  line-height: 27px;
}

.kv-list {
  margin: 0;
}

.kv-mono {
  font-family: var(--mono);
  font-size: 12px;
  word-break: break-all;
}

.err-hint {
  margin-top: 5px;
}

.drawer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.drawer-footer__right {
  display: flex;
  gap: 10px;
}

.log-drawer {
  height: 60vh;
}

@media (max-width: 700px) {
  .stat-grid {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
