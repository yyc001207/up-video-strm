<script setup lang="ts">
/**
 * 自动追更 · 运行记录（/automation/history）。
 *
 * 结构对齐 STRM / 云盘上传运行记录：QueryTable 四段式（查询 / 工具栏 / 表格 / 分页）。
 * 任务 / 状态 / 时间范围筛选交给服务端，分页也由服务端完成；
 * 详情抽屉展示阶段、新增 / 跳过文件数、A/B 执行摘要与错误信息，日志抽屉使用 LogViewer 回放。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { FolderOpened, Refresh, Search, View } from '@element-plus/icons-vue'

import { automationApi, automationRunApi } from '@/api/automation'
import EmptyState from '@/components/EmptyState.vue'
import LogViewer from '@/components/LogViewer.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import { useLogDir } from '@/composables/useLogDir'
import { AUTOMATION_RUN_STATUS_LABELS, PHASE_LABELS_HISTORY } from '@/utils/status'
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
const { open: openLogDir } = useLogDir('automation')

const tableRef = ref<QueryTableExpose | null>(null)
const tasks = ref<AutomationTask[]>([])
const total = ref(0)
const refreshing = ref(false)
const hasFilter = ref(false)

const STATUS_TONE: Record<AutomationRunStatus, string> = {
  running: 'pill--running',
  success: 'pill--success',
  partial: 'pill--warn',
  fail: 'pill--fail',
  cancelled: 'pill--cancelled'
}

const columns: QueryTableColumn[] = [
  { key: 'task', title: '任务 / 轮次', minWidth: 220 },
  { key: 'status', title: '状态', width: 110 },
  { key: 'phase', title: '阶段', width: 150 },
  { key: 'new', title: '新增文件', width: 100, align: 'right' },
  { key: 'skipped', title: '跳过文件', width: 100, align: 'right' },
  { key: 'brief', title: 'A / B 执行', minWidth: 200 },
  { key: 'started', title: '开始时间', width: 170 },
  { key: 'finished', title: '结束时间', width: 170 },
  { key: 'actions', title: '操作', width: 132, align: 'right', fixed: 'right' }
]

const statusField: SearchField = {
  name: 'status',
  label: '状态',
  type: 'select',
  placeholder: '全部状态',
  options: [
    { label: '全部状态', value: 'all' },
    { label: '运行中', value: 'running' },
    { label: '成功', value: 'success' },
    { label: '部分成功', value: 'partial' },
    { label: '失败', value: 'fail' },
    { label: '已取消', value: 'cancelled' }
  ]
}

const searchFields = computed<SearchField[]>(() => [
  {
    name: 'task',
    label: '任务',
    type: 'select',
    placeholder: '全部任务',
    options: [
      { label: '全部任务', value: 'all' },
      ...tasks.value.map(task => ({ label: task.name, value: String(task.id) }))
    ]
  },
  statusField,
  { name: 'range', label: '时间范围', type: 'dateRange' }
])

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

/** 服务端分页：任务 / 状态 / 时间范围都交给后端，参数保持现有接口约定。 */
async function queryRuns(params: QueryTableParams): Promise<QueryTableResult<AutomationRun>> {
  const taskValue = String(params.search.task ?? 'all')
  const status = String(params.search.status ?? 'all')
  const rawRange = params.search.range
  const range = Array.isArray(rawRange) && rawRange.length === 2 ? [rawRange[0], rawRange[1]] : null
  const res = await automationRunApi.listRuns({
    task_id: taskValue === 'all' ? undefined : Number(taskValue),
    status: status === 'all' ? undefined : status,
    start_time: range?.[0],
    end_time: range?.[1],
    page: params.page,
    page_size: params.pageSize
  })
  total.value = res.total ?? (res.data?.length ?? 0)
  return { list: res.data ?? [], total: total.value }
}

function syncFilterState(params: QueryTableParams): void {
  const range = params.search.range
  hasFilter.value =
    String(params.search.task ?? 'all') !== 'all' ||
    String(params.search.status ?? 'all') !== 'all' ||
    (Array.isArray(range) && range.length === 2)
}

async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await tableRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

async function loadTasks(): Promise<void> {
  const res = await automationApi.listTasks({ page: 1, page_size: 100 })
  tasks.value = res.data ?? []
}

// ---------------------------------------------------------------- 运行详情抽屉

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<AutomationRun | null>(null)

async function openDetail(row: AutomationRun): Promise<void> {
  detail.value = row
  detailVisible.value = true
  detailLoading.value = true
  try {
    const res = await automationRunApi.getRun(row.id)
    detail.value = res.data
  } finally {
    detailLoading.value = false
  }
}

// ---------------------------------------------------------------- 日志抽屉

const logVisible = ref(false)
const logLoading = ref(false)
const logLines = ref<{ index: number; level: string; message: string }[]>([])
const logRun = ref<AutomationRun | null>(null)

const viewerLines = computed(() =>
  logLines.value.map((line, index) => ({
    seq: line.index > 0 ? line.index : index + 1,
    level: line.level,
    message: line.message
  }))
)

async function openLogs(row: AutomationRun): Promise<void> {
  logRun.value = row
  logVisible.value = true
  logLoading.value = true
  logLines.value = []
  try {
    const res = await automationRunApi.runLogs(row.id, 0, 1000)
    logLines.value = res.data.lines
  } finally {
    logLoading.value = false
  }
}

function openRealtime(row: AutomationRun): void {
  void router.push({ path: '/automation/realtime', query: { task_id: String(row.task_id) } })
}

onMounted(loadTasks)
</script>

<template>
  <div class="page page--list history-page">
    <QueryTable
      ref="tableRef"
      :columns="columns"
      :fields="searchFields"
      :initial-search="{ task: 'all', status: 'all' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="id"
      fit-height
      empty-text="暂无运行记录"
      :query="queryRuns"
      @search="syncFilterState"
      @reset="syncFilterState"
    >
      <template #toolbar>
        <div class="qt-title">
          运行记录
          <span class="qt-count">{{ total }}</span>
          <span class="panel-sub qt-title-sub">按轮次记录上传 + STRM 链路</span>
        </div>
        <div class="qt-tools">
          <button class="btn btn--sm" type="button" @click="openLogDir">
            <el-icon :size="14"><FolderOpened /></el-icon>
            日志文件夹
          </button>
          <button
            class="btn btn--icon btn--sm btn--ghost"
            type="button"
            title="刷新运行记录"
            :disabled="refreshing"
            @click="handleRefresh"
          >
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
        </div>
      </template>

      <template #cell-task="{ row }">
        <div class="cell-main">
          <div class="l1"><span class="nm" :title="row.task_name">{{ row.task_name }}</span></div>
          <div class="l2">第 {{ row.round_no }} 轮 · 编号 #{{ row.id }}</div>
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
          <button class="btn btn--text" type="button" @click.stop="openDetail(row)">
            详情
            <el-icon :size="12"><View /></el-icon>
          </button>
          <button class="btn btn--text" type="button" @click.stop="openLogs(row)">日志</button>
        </div>
      </template>

      <template #empty>
        <EmptyState
          :title="hasFilter ? '没有匹配的运行记录' : '还没有运行记录'"
          :description="
            hasFilter
              ? '调整任务、状态或时间范围后重新查询。'
              : '启动自动追更后，每一轮上传 + STRM 链路都会在这里生成一条记录。'
          "
          :action-text="hasFilter ? '清除查询条件' : '开始执行'"
          @action="hasFilter ? tableRef?.reset() : router.push('/automation/execution')"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasFilter" /><View v-else /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>

    <!-- 运行详情 -->
    <el-drawer v-model="detailVisible" :title="`运行详情 #${detail?.id ?? ''}`" size="640px" destroy-on-close>
      <div v-loading="detailLoading" class="exec-detail">
        <template v-if="detail">
          <div class="detail-hero">
            <div>
              <h2>
                {{ detail.task_name }}
                <span class="pill" :class="statusTone(detail.status)"><i />{{ statusText(detail.status) }}</span>
              </h2>
              <div class="path">#{{ detail.id }} · 第 {{ detail.round_no }} 轮 · {{ phaseText(detail.phase) }}</div>
            </div>
            <div class="acts">
              <span class="chip chip--sm">{{ phaseText(detail.phase) }}</span>
            </div>
          </div>

          <div class="stat-grid">
            <div>
              <span class="k">新增文件</span>
              <span class="v">{{ detail.new_file_count }}</span>
            </div>
            <div>
              <span class="k">跳过文件</span>
              <span class="v">{{ detail.skipped_file_count }}</span>
            </div>
            <div>
              <span class="k">空闲等待</span>
              <span class="v v--text">{{ detail.idle_wait_seconds }} 秒</span>
            </div>
          </div>

          <dl class="kv-list">
            <div class="kv">
              <dt>开始 / 结束</dt>
              <dd class="kv-mono">
                {{ detail.started_time ?? '—' }} → {{ detail.finished_time ?? '—' }}
              </dd>
            </div>
            <div class="kv">
              <dt>上传执行</dt>
              <dd>
                <template v-if="detail.upload">
                  <span class="mono">{{ briefText(detail.upload) }}</span>
                  <span v-if="detail.upload.error_code" class="err-code">{{ detail.upload.error_code }}</span>
                  <div class="hint kv-mono">
                    {{ detail.upload.started_time ?? '—' }} → {{ detail.upload.finished_time ?? '—' }}
                  </div>
                </template>
                <span v-else class="dim">—</span>
              </dd>
            </div>
            <div class="kv">
              <dt>STRM 执行</dt>
              <dd>
                <template v-if="detail.openlist">
                  <span class="mono">{{ briefText(detail.openlist) }}</span>
                  <span v-if="detail.openlist.error_code" class="err-code">{{ detail.openlist.error_code }}</span>
                  <div class="hint kv-mono">
                    {{ detail.openlist.started_time ?? '—' }} → {{ detail.openlist.finished_time ?? '—' }}
                  </div>
                </template>
                <span v-else class="dim">—</span>
              </dd>
            </div>
            <div v-if="detail.error_code" class="kv">
              <dt>错误码</dt>
              <dd>
                <span class="err-code">{{ detail.error_code }}</span>
                <div v-if="detail.error_message" class="hint err-hint">{{ detail.error_message }}</div>
              </dd>
            </div>
            <div class="kv">
              <dt>日志文件</dt>
              <dd class="kv-mono">{{ detail.log_path || 'automation_logs/' }}</dd>
            </div>
          </dl>

          <div class="drawer-actions">
            <button class="btn btn--sm" type="button" @click="openLogs(detail)">
              <el-icon :size="14"><View /></el-icon>
              查看日志
            </button>
            <button class="btn btn--sm btn--ghost" type="button" @click="openRealtime(detail)">打开运行详情</button>
          </div>
        </template>
      </div>
    </el-drawer>

    <!-- 该轮日志文件回放 -->
    <el-drawer v-model="logVisible" :title="`运行日志 #${logRun?.id ?? ''}`" size="720px" destroy-on-close>
      <div v-loading="logLoading" class="log-drawer">
        <LogViewer :lines="viewerLines" :max-lines="5000" empty-text="该轮暂无日志文件" />
      </div>
      <template #footer>
        <div class="drawer-footer">
          <button class="btn btn--sm" type="button" @click="openLogDir">
            <el-icon :size="14"><FolderOpened /></el-icon>
            打开日志文件夹
          </button>
          <div class="drawer-footer__right">
            <button class="btn btn--sm" type="button" @click="logVisible = false">关闭</button>
          </div>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
.history-page {
  gap: 0;
}

.brief-line {
  font-size: 12.5px;
  font-weight: 400;
}

.drawer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.log-drawer {
  height: 60vh;
}
</style>
