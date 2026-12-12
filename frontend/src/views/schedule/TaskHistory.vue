<script setup lang="ts">
/**
 * STRM 生成 · 运行记录（/schedule/history）。
 *
 * 两级结构（对齐设计原型「运行记录」）：
 *   一级 = 按任务聚合的最近一次执行（QueryTable，客户端筛选与分页）；
 *   二级 = 该任务的全部执行记录（QueryTable，服务端分页），行内可回放日志、打开日志文件夹。
 */
import { computed, onMounted, ref } from 'vue'
import { ArrowLeft, FolderOpened, Refresh, View } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import EmptyState from '@/components/EmptyState.vue'
import LogViewer from '@/components/LogViewer.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useLogDir } from '@/composables/useLogDir'
import { useOpenlistStore } from '@/stores/openlist'
import type { HistorySummaryItem, OpenListExecution, OpenListLog } from '@/types/openlist'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import { beijingMillis, formatDateTime, toBeijingDayRange } from '@/utils/date'
import { countText, durationText, triggerText } from '@/utils/format'

const store = useOpenlistStore()
const { open: openLogDir } = useLogDir('openlist')

// ---------- 一级：按任务汇总 ----------

const summaryList = ref<HistorySummaryItem[]>([])
const dataReady = ref(false)
const listRef = ref<QueryTableExpose | null>(null)
const filteredTotal = ref(0)
const hasFilter = ref(false)

const listColumns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 260 },
  { key: 'status', title: '最近状态', width: 140 },
  { key: 'videos', title: '视频', width: 96, align: 'right' },
  { key: 'subtitles', title: '字幕', width: 96, align: 'right' },
  { key: 'duration', title: '耗时', width: 110 },
  { key: 'time', title: '执行时间', width: 172 },
  { key: 'actions', title: '操作', width: 96, align: 'right', fixed: 'right' }
]

const listFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'input', placeholder: '搜索任务名称' },
  { name: 'status', label: '执行状态', type: 'select', placeholder: '全部状态', options: STATUS_FIELD_OPTIONS() },
  { name: 'range', label: '时间范围', type: 'dateRange' }
]

/** 状态筛选项（含「未执行」哨兵）。 */
function STATUS_FIELD_OPTIONS() {
  return [
    { label: '全部状态', value: '' },
    { label: '成功', value: 'success' },
    { label: '失败', value: 'fail' },
    { label: '已取消', value: 'cancelled' },
    { label: '未执行', value: 'unexecuted' }
  ]
}

/** 该任务最近一次执行的时间戳：优先完成时间，其次开始/创建时间。 */
function executionMillis(item: HistorySummaryItem): number | null {
  const exec = item.execution
  if (!exec) return null
  return beijingMillis(exec.finished_time ?? exec.started_time ?? exec.created_time)
}

async function loadSummary(): Promise<void> {
  const res = await openlistApi.historySummary()
  summaryList.value = res.data.list
  dataReady.value = true
}

/** 一级数据源：关键字 / 状态 / 时间范围筛选后切片。 */
async function querySummary(params: QueryTableParams): Promise<QueryTableResult<HistorySummaryItem>> {
  if (!dataReady.value) await loadSummary()

  const keyword = String(params.search.keyword ?? '').trim().toLowerCase()
  const status = String(params.search.status ?? '')
  const range = params.search.range as string[] | undefined
  const bounds = toBeijingDayRange(range && range.length === 2 ? [range[0], range[1]] : null)

  const rows = summaryList.value.filter(item => {
    if (keyword && !item.task_name.toLowerCase().includes(keyword)) return false
    if (status === 'unexecuted') {
      if (item.execution) return false
    } else if (status && item.execution?.status !== status) {
      return false
    }
    if (bounds) {
      const millis = executionMillis(item)
      if (millis == null) return false
      if (bounds.startMs != null && millis < bounds.startMs) return false
      if (bounds.endMs != null && millis > bounds.endMs) return false
    }
    return true
  })

  filteredTotal.value = rows.length
  const start = (params.page - 1) * params.pageSize
  return { list: rows.slice(start, start + params.pageSize), total: rows.length }
}

/** 一级筛选是否有生效条件（用于空态文案与「清除筛选」）。 */
function syncFilterState(params: QueryTableParams): void {
  const range = params.search.range as string[] | undefined
  hasFilter.value =
    Boolean(String(params.search.keyword ?? '').trim()) ||
    Boolean(String(params.search.status ?? '')) ||
    Boolean(range && range.length === 2)
}

// ---------- 二级：某任务的全部执行 ----------

const detailTaskId = ref<number | null>(null)
const detailTaskName = ref('')
const detailProcessPath = ref('')
const detailRef = ref<QueryTableExpose | null>(null)
const viewingDetail = computed(() => detailTaskId.value !== null)

const detailColumns: QueryTableColumn[] = [
  { key: 'id', title: '编号', width: 90, dataIndex: 'id' },
  { key: 'status', title: '状态', width: 120 },
  { key: 'trigger', title: '谁启动的', width: 150 },
  { key: 'videos', title: '视频', width: 96, align: 'right' },
  { key: 'subtitles', title: '字幕', width: 96, align: 'right' },
  { key: 'duration', title: '耗时', width: 110 },
  { key: 'time', title: '执行时间', width: 172 },
  { key: 'actions', title: '操作', width: 150, align: 'right', fixed: 'right' }
]

/** 二级数据源：服务端分页。 */
async function queryDetail(params: QueryTableParams): Promise<QueryTableResult<OpenListExecution>> {
  if (detailTaskId.value === null) return { list: [], total: 0 }
  const res = await openlistApi.historyByTask(detailTaskId.value, params.page, params.pageSize)
  const total = (res as unknown as { total?: number }).total ?? 0
  return { list: res.data.list, total }
}

function openDetail(item: HistorySummaryItem): void {
  detailTaskId.value = item.task_id
  detailTaskName.value = item.task_name
  detailProcessPath.value = item.process_path ?? ''
  void detailRef.value?.refresh()
}

function backToList(): void {
  detailTaskId.value = null
  void listRef.value?.refresh()
}

// ---------- 日志回放 ----------

const logVisible = ref(false)
const logLoading = ref(false)
const logs = ref<OpenListLog[]>([])
const logExecution = ref<OpenListExecution | null>(null)

/** 后端日志 → LogViewer 行（时间只保留时分秒）。 */
const logLines = computed(() =>
  logs.value.map((log, index) => ({
    seq: index + 1,
    level: log.log_level,
    ts: formatDateTime(log.created_time).slice(11),
    message: log.content
  }))
)

async function openLogs(row: OpenListExecution): Promise<void> {
  logExecution.value = row
  logVisible.value = true
  logLoading.value = true
  logs.value = []
  try {
    const res = await openlistApi.listExecutionLogs(row.id, 1, 500)
    logs.value = res.data.list
  } finally {
    logLoading.value = false
  }
}

async function handleRefresh(): Promise<void> {
  await loadSummary()
  await listRef.value?.refresh()
}

onMounted(async () => {
  await Promise.all([loadSummary(), store.fetchConfig()])
})
</script>

<template>
  <div v-if="!viewingDetail" class="page page--list history-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">
          运行记录
          <span class="count-badge">{{ summaryList.length }}</span>
        </h1>
        <p class="page-desc">
          按任务汇总最近一次执行与累计次数，点击任务进入执行记录查看日志；需要重跑请到「开始执行」重新选择任务。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn--sm" type="button" @click="openLogDir()">
          <el-icon :size="14"><FolderOpened /></el-icon>
          日志文件夹
        </button>
      </div>
    </div>

    <QueryTable
      ref="listRef"
      :columns="listColumns"
      :fields="listFields"
      :initial-search="{ status: '' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="task_id"
      fit-height
      empty-text="暂无运行记录"
      :query="querySummary"
      @search="syncFilterState"
      @reset="syncFilterState"
    >
      <template #toolbar>
        <div class="qt-title">
          任务列表
          <span class="qt-count">{{ filteredTotal }}</span>
        </div>
        <div class="qt-tools">
          <button class="btn btn--icon btn--sm btn--ghost" type="button" title="刷新列表" @click="handleRefresh">
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
        </div>
      </template>

      <template #cell-task="{ row }">
        <div class="cell-main">
          <div class="l1">
            <a class="inline-link nm" :title="row.task_name" @click="openDetail(row)">{{ row.task_name }}</a>
          </div>
          <div class="l2" :title="row.process_path">{{ row.process_path || '—' }}</div>
        </div>
      </template>

      <template #cell-status="{ row }">
        <StatusPill v-if="row.execution" :status="row.execution.status" :breathe="false" />
        <span v-else class="pill pill--idle"><i />未执行</span>
      </template>

      <template #cell-videos="{ row }">
        <span class="num-cell">{{ row.execution ? countText(row.execution.video_success_count, row.execution.video_total_count) : '—' }}</span>
      </template>

      <template #cell-subtitles="{ row }">
        <span class="num-cell">{{ row.execution ? countText(row.execution.subtitle_success_count, row.execution.subtitle_total_count) : '—' }}</span>
      </template>

      <template #cell-duration="{ row }">
        <span class="sub-meta">{{ row.execution ? durationText(row.execution.duration_seconds) : '—' }}</span>
      </template>

      <template #cell-time="{ row }">
        <span class="sub-meta">{{ row.execution ? formatDateTime(row.execution.started_time) : '—' }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <button class="btn btn--text" type="button" :disabled="!row.execution" @click="openDetail(row)">详情</button>
        </div>
      </template>

      <template #empty>
        <EmptyState
          :title="hasFilter ? '没有匹配的运行记录' : '暂无运行记录'"
          :description="
            hasFilter
              ? '调整任务名称、执行状态或时间范围后重新查询。'
              : '执行任务后才会生成记录，先去「开始执行」跑一次。'
          "
          :action-text="hasFilter ? '清除筛选' : '前往开始执行'"
          @action="hasFilter ? listRef?.reset() : $router.push('/schedule/execution')"
        >
          <template #icon>
            <el-icon :size="24"><View /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>
  </div>

  <div v-else class="page page--list history-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">
          <button class="btn btn--icon btn--sm btn--ghost back-btn" type="button" title="返回列表" @click="backToList">
            <el-icon :size="15"><ArrowLeft /></el-icon>
          </button>
          {{ detailTaskName }}
          <span class="count-badge">执行历史</span>
        </h1>
        <p class="page-desc">{{ detailProcessPath || '—' }}</p>
      </div>
      <div class="page-actions">
        <button class="btn btn--sm" type="button" @click="openLogDir()">
          <el-icon :size="14"><FolderOpened /></el-icon>
          日志文件夹
        </button>
      </div>
    </div>

    <QueryTable
      ref="detailRef"
      :columns="detailColumns"
      :show-search="false"
      :page-size="20"
      :page-sizes="[20]"
      row-key="id"
      fit-height
      empty-text="该任务还没有执行记录"
      :query="queryDetail"
    >
      <template #toolbar>
        <div class="qt-title">执行记录</div>
        <div class="qt-tools">
          <button
            class="btn btn--icon btn--sm btn--ghost"
            type="button"
            title="刷新"
            @click="detailRef?.refresh()"
          >
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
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

      <template #cell-videos="{ row }">
        <span class="num-cell">{{ countText(row.video_success_count, row.video_total_count) }}</span>
      </template>

      <template #cell-subtitles="{ row }">
        <span class="num-cell">{{ countText(row.subtitle_success_count, row.subtitle_total_count) }}</span>
      </template>

      <template #cell-duration="{ row }">
        <span class="sub-meta">{{ durationText(row.duration_seconds) }}</span>
      </template>

      <template #cell-time="{ row }">
        <span class="sub-meta">{{ formatDateTime(row.started_time) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <button class="btn btn--text" type="button" @click="openLogs(row)">日志</button>
          <button class="btn btn--icon btn--sm btn--ghost" type="button" title="打开日志文件夹" @click="openLogDir()">
            <el-icon :size="14"><FolderOpened /></el-icon>
          </button>
        </div>
      </template>
    </QueryTable>
  </div>

  <!-- 日志回放：复用终端组件 -->
  <el-drawer v-model="logVisible" :title="`执行日志 #${logExecution?.id ?? ''}`" size="640px" destroy-on-close>
    <div v-loading="logLoading" class="log-drawer">
      <LogViewer :lines="logLines" :max-lines="5000" empty-text="暂无日志" />
    </div>
  </el-drawer>
</template>

<style scoped lang="scss">
.history-page {
  gap: 0;
}

.back-btn {
  margin-right: 2px;
}

.cell-status {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.sub-meta {
  color: var(--t4);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.num-cell {
  display: block;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.log-drawer {
  height: 100%;
  min-height: 420px;
}
</style>
