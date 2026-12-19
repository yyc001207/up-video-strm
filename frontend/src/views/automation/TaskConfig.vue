<script setup lang="ts">
/**
 * 自动追更 · 任务（/automation/tasks）。
 *
 * 结构对齐 STRM 任务页：QueryTable 四段式（查询 / 工具栏 / 表格 / 分页）。
 * 任务列表走服务端筛选、排序与分页（表头图标切换升降序，默认创建时间倒序），
 * 存在运行中任务时静默刷新当前页；行内「执行」与工具栏「批量执行」跳转开始执行页；
 * 编辑抽屉保留：名称沿用所选 STRM 任务、上传 / STRM 任务绑定与运行参数。
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Delete, Edit, Plus, Refresh, Search, SwitchButton, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'

import { automationApi, automationRunApi } from '@/api/automation'
import { openDrawer } from '@/components/Drawer/Drawer.element'
import DrawerFormFooter from '@/components/Drawer/DrawerFormFooter.vue'
import { DrawerHandledError } from '@/components/Drawer/types'
import EmptyState from '@/components/EmptyState.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import {
  AUTOMATION_RESULT_FILTER_OPTIONS,
  RUN_STATE_FILTER_OPTIONS,
  TASK_STATUS_FILTER_OPTIONS,
  TASK_STATUS_LABELS,
  runStateText,
  runStateTone
} from '@/utils/status'
import { usePolling } from '@/composables/usePolling'
import { formatDateTime, formatRelativeTime } from '@/utils/date'
import type {
  AutomationOpenListMode,
  AutomationOpenListTaskOption,
  AutomationTask,
  AutomationTaskPayload,
  AutomationUploadTaskOption
} from '@/types/automation'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import AutomationTaskDrawer from './components/AutomationTaskDrawer.vue'

const router = useRouter()
const { confirmDanger } = useConfirmAction()

const tableRef = ref<QueryTableExpose | null>(null)
const refreshing = ref(false)
const total = ref(0)
const selectedIds = ref<number[]>([])
const hasQuery = ref(false)
const runningCount = ref(0)
const keywordSnapshot = ref('')

const RESULT_TEXT: Record<string, string> = {
  running: '运行中',
  success: '成功',
  partial: '部分成功',
  fail: '失败',
  cancelled: '已取消'
}

const RESULT_TONE: Record<string, string> = {
  running: 'pill--running',
  success: 'pill--success',
  partial: 'pill--warn',
  fail: 'pill--fail',
  cancelled: 'pill--cancelled'
}

/** 执行结果文案（自动追更轮次含「部分成功」）。 */
function resultText(status: string): string {
  return RESULT_TEXT[status] ?? status
}

/** 执行结果胶囊色调。 */
function resultTone(status: string): string {
  return RESULT_TONE[status] ?? 'pill--idle'
}

const columns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 240, sortable: true },
  { key: 'upload', title: '上传任务', minWidth: 150 },
  { key: 'strm', title: 'STRM 任务', minWidth: 150 },
  { key: 'params', title: '运行参数', minWidth: 190 },
  { key: 'active', title: '任务状态', width: 100 },
  { key: 'result', title: '执行结果', width: 110 },
  { key: 'run_state', title: '运行状态', width: 120 },
  { key: 'scan', title: '最近扫描', width: 150, sortable: true },
  { key: 'created', title: '创建时间', width: 170, sortable: true },
  { key: 'actions', title: '操作', width: 168, align: 'right', fixed: 'right' }
]

/** 表头列 key → 后端排序字段；未配置的列不参与排序。 */
const SORT_FIELDS: Record<string, string> = {
  task: 'name',
  scan: 'scan_time',
  created: 'created_time'
}

const searchFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '搜索任务名称 / 绑定任务' },
  {
    name: 'task_status',
    label: '任务状态',
    type: 'select',
    placeholder: '启用任务',
    options: TASK_STATUS_FILTER_OPTIONS
  },
  {
    // 运行态只有这两个值，来自进程内运行实例表（不落库），与执行结果无关
    name: 'status',
    label: '执行结果',
    type: 'select',
    placeholder: '全部结果',
    options: AUTOMATION_RESULT_FILTER_OPTIONS
  },
  {
    name: 'run_status',
    label: '运行状态',
    type: 'select',
    placeholder: '全部运行状态',
    options: RUN_STATE_FILTER_OPTIONS
  }
]

/** 表头排序状态 → 接口排序参数（未配置映射的列不传）。 */
function sortParams(params: QueryTableParams): { sort?: string; order?: 'asc' | 'desc' } {
  const active = params.sort
  const field = active ? SORT_FIELDS[active.field] : undefined
  return field && active ? { sort: field, order: active.order } : {}
}

/** 服务端筛选、排序与分页：关键字、任务状态、运行状态与排序交给后端，分页由后端返回 total。 */
async function queryTasks(params: QueryTableParams): Promise<QueryTableResult<AutomationTask>> {
  const keyword = String(params.search.keyword ?? '').trim()
  const taskStatus = String(params.search.task_status ?? 'enabled')
  const status = String(params.search.status ?? 'all') || 'all'
  const runStatus = String(params.search.run_status ?? 'all') || 'all'
  const res = await automationApi.listTasks({
    ...(keyword ? { keyword } : {}),
    task_status: taskStatus as 'enabled' | 'disabled' | 'all',
    ...(status !== 'all' ? { status } : {}),
    ...(runStatus !== 'all' ? { run_status: runStatus } : {}),
    ...sortParams(params),
    page: params.page,
    page_size: params.pageSize
  })
  const rows = res.data ?? []
  total.value = res.total ?? rows.length
  runningCount.value = rows.filter(task => task.is_running).length
  keywordSnapshot.value = keyword
  return { list: rows, total: total.value }
}

function syncQueryState(params: QueryTableParams): void {
  hasQuery.value = Boolean(String(params.search.keyword ?? '').trim())
    || String(params.search.task_status ?? 'enabled') !== 'enabled'
}

function modeLabel(mode: AutomationOpenListMode): string {
  return mode === 'full' ? '全量生成' : mode === 'strm_only' ? '仅生成 STRM' : '增量生成'
}

/** 手动刷新：以当前条件重查。 */
async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await tableRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

/** 增删改后以当前条件重查。 */
async function afterMutation(): Promise<void> {
  await tableRef.value?.refresh()
}

/** 切换任务状态：停用后不可被调度，运行中的任务会在下一轮开始前自行停止。 */
async function handleToggleActive(task: AutomationTask): Promise<void> {
  const nextActive = !task.is_active
  if (!nextActive) {
    const ok = await confirmDanger({
      title: '停用任务',
      message: task.is_running
        ? `停用自动追更「${task.name}」？停用后不再调度，当前运行会在本轮结束后停止。`
        : `停用自动追更「${task.name}」？停用后不可被调度或手动触发。`,
      confirmText: '停用'
    })
    if (!ok) return
  }
  await automationApi.updateTask(task.id, { is_active: nextActive })
  ElMessage.success(nextActive ? '任务已启用' : '任务已停用')
  await afterMutation()
}

/** 停止执行：终止该任务当前运行流程，本轮运行状态更新为已取消。 */
async function handleStop(task: AutomationTask): Promise<void> {
  const ok = await confirmDanger({
    title: '停止执行',
    message: `停止自动追更「${task.name}」的当前运行？本轮运行状态将更新为已取消，已上传/已生成的内容保留。`,
    confirmText: '停止执行',
    cancelText: '继续运行'
  })
  if (!ok) return
  try {
    await automationRunApi.stop(task.id)
    ElMessage.success('已请求停止，本轮运行状态将更新为已取消')
  } finally {
    await afterMutation()
  }
}

// ---------- 执行 ----------

/** 跳转「开始执行」并带入任务（运行中的任务在开始执行页会被置灰跳过）。 */
async function goExecution(taskIds: number[]): Promise<void> {
  if (taskIds.length === 0) return
  await router.push({ path: '/automation/execution', query: { tasks: taskIds.join(',') } })
}

// ---------- 编辑 ----------

const editingId = ref<number | null>(null)
const contentRef = ref<InstanceType<typeof AutomationTaskDrawer> | null>(null)

const uploadOptions = ref<AutomationUploadTaskOption[]>([])
const openlistOptions = ref<AutomationOpenListTaskOption[]>([])

const drawerTitle = computed(() => (editingId.value ? '编辑自动追更' : '新建自动追更'))
/** 任务名称：直接沿用所选 STRM 任务的名称。 */
const derivedName = computed(
  () => openlistOptions.value.find(item => item.id === form.openlist_task_id)?.name ?? ''
)

function createDefaultForm(): AutomationTaskPayload {
  return {
    name: '',
    upload_task_id: null,
    openlist_task_id: null,
    upload_concurrency: 2,
    upload_retry_times: 3,
    openlist_mode: 'incremental'
  }
}

const form = reactive<AutomationTaskPayload>(createDefaultForm())

/** STRM 任务变化时同步名称（名称不是独立字段）。 */
watch(derivedName, value => {
  form.name = value
})

async function loadOptions(includeTaskId?: number): Promise<void> {
  const res = await automationApi.bindOptions(includeTaskId)
  uploadOptions.value = res.data.upload_tasks
  openlistOptions.value = res.data.openlist_tasks
}

function resetForm(): void {
  Object.assign(form, createDefaultForm())
}

async function openCreate(): Promise<void> {
  editingId.value = null
  resetForm()
  await loadOptions()
  openTaskDrawer()
}

async function openEdit(task: AutomationTask): Promise<void> {
  editingId.value = task.id
  resetForm()
  Object.assign(form, {
    name: task.name,
    upload_task_id: task.upload_task_id,
    openlist_task_id: task.openlist_task_id,
    upload_concurrency: task.upload_concurrency,
    upload_retry_times: task.upload_retry_times,
    openlist_mode: task.openlist_mode
  } satisfies AutomationTaskPayload)
  await loadOptions(task.id)
  form.name = derivedName.value
  openTaskDrawer()
}

/** 打开自动追更任务抽屉，校验、提交与刷新由 onConfirm 统一处理。 */
function openTaskDrawer(): void {
  openDrawer<void>({
    title: drawerTitle.value,
    size: 560,
    contentComponent: AutomationTaskDrawer,
    contentRef,
    contentProps: {
      form,
      uploadOptions: uploadOptions.value,
      openlistOptions: openlistOptions.value
    },
    footerRender: DrawerFormFooter,
    footerProps: { confirmText: '保存' },
    onConfirm: async instance => {
      const valid = await contentRef.value?.validate()
      if (!valid) throw new DrawerHandledError('表单校验未通过')
      if (form.upload_task_id === null || form.openlist_task_id === null) {
        throw new DrawerHandledError('绑定任务不完整')
      }
      if (!derivedName.value) throw new DrawerHandledError('未选择 STRM 任务')
      const payload: AutomationTaskPayload = { ...form, name: derivedName.value }
      if (editingId.value) {
        await automationApi.updateTask(editingId.value, payload)
      } else {
        await automationApi.createTask(payload)
      }
      ElMessage.success(editingId.value ? '任务已更新' : '任务已创建')
      instance.close()
      await afterMutation()
    },
    onError: () => {
      /* 错误提示由请求拦截器统一处理，抽屉保持打开 */
    }
  })
}

async function handleDelete(task: AutomationTask): Promise<void> {
  const ok = await confirmDanger({
    title: '删除自动追更',
    message: `确认删除自动追更「${task.name}」？该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!ok) return
  await automationApi.deleteTask(task.id)
  ElMessage.success('已删除')
  await afterMutation()
}

async function handleBatchDelete(): Promise<void> {
  const ids = [...selectedIds.value]
  if (ids.length === 0) return
  const ok = await confirmDanger({
    title: '批量删除自动追更',
    message: `确认删除选中的 ${ids.length} 个自动追更？该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!ok) return
  await automationApi.batchDeleteTasks(ids)
  ElMessage.success(`已删除 ${ids.length} 个任务`)
  selectedIds.value = []
  tableRef.value?.clearSelection()
  await afterMutation()
}

// 运行中任务每 5s 静默刷新当前页；有选中项时暂停，避免打断批量操作
const runningPoll = usePolling(
  async () => {
    if (runningCount.value === 0 || selectedIds.value.length > 0) return
    await tableRef.value?.refresh()
  },
  { interval: 5000, visibleOnly: true }
)

onMounted(() => {
  // QueryTable 挂载时自动触发首次查询，这里只启动运行中任务的静默刷新
  runningPoll.start()
})

onBeforeUnmount(() => {
  runningPoll.stop()
})
</script>

<template>
  <div class="page page--list automation-tasks">
    <QueryTable
      ref="tableRef"
      :columns="columns"
      :fields="searchFields"
      :initial-search="{ task_status: 'enabled' }"
      :default-sort="{ field: 'created', order: 'desc' }"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="id"
      selectable
      fit-height
      empty-text="暂无自动追更"
      :query="queryTasks"
      @search="syncQueryState"
      @reset="syncQueryState"
      @selection-change="rows => (selectedIds = rows.map(row => row.id))"
    >
      <template #toolbar>
        <div class="qt-title">
          自动追更列表
          <span class="qt-count">{{ total }}</span>
          <span class="panel-sub qt-title-sub">上传 + STRM 串联</span>
        </div>
        <div class="qt-tools">
          <template v-if="selectedIds.length > 0">
            <span class="qt-selected">已选 <b>{{ selectedIds.length }}</b> 项</span>
            <span class="toolbar-divider" />
            <button class="btn btn--sm" type="button" @click="goExecution([...selectedIds])">
              <el-icon :size="14"><VideoPlay /></el-icon>
              批量执行
            </button>
            <button class="btn btn--sm btn--danger" type="button" @click="handleBatchDelete">
              <el-icon :size="14"><Delete /></el-icon>
              删除
            </button>
            <span class="toolbar-divider" />
          </template>
          <button class="btn btn--sm btn--primary" type="button" @click="openCreate">
            <el-icon :size="14"><Plus /></el-icon>
            新建任务
          </button>
          <button
            class="btn btn--icon btn--sm btn--ghost"
            type="button"
            title="刷新列表"
            :disabled="refreshing"
            @click="handleRefresh"
          >
            <el-icon :size="15"><Refresh /></el-icon>
          </button>
        </div>
      </template>

      <template #cell-task="{ row }">
        <div class="cell-main">
          <div class="l1">
            <span class="nm" :title="row.name">{{ row.name }}</span>
            <span v-if="row.is_running" class="live-dot" title="任务正在运行" />
          </div>
          <div class="l2">第 {{ row.last_round_no }} 轮</div>
        </div>
      </template>

      <template #cell-upload="{ row }">
        <span class="cell-path" :title="row.upload_task_name">
          {{ row.upload_task_name || `#${row.upload_task_id}` }}
        </span>
      </template>

      <template #cell-strm="{ row }">
        <span class="cell-path" :title="row.openlist_task_name">
          {{ row.openlist_task_name || `#${row.openlist_task_id}` }}
        </span>
      </template>

      <template #cell-params="{ row }">
        <div class="cell-main">
          <div class="l1 params-main">并发 {{ row.upload_concurrency }} · 重试 {{ row.upload_retry_times }}</div>
          <div class="l2">{{ modeLabel(row.openlist_mode) }}</div>
        </div>
      </template>

      <template #cell-active="{ row }">
        <span class="pill" :class="row.is_active ? 'pill--success' : 'pill--idle'">
          <i />
          {{ row.is_active ? TASK_STATUS_LABELS.enabled : TASK_STATUS_LABELS.disabled }}
        </span>
      </template>

      <template #cell-result="{ row }">
        <span v-if="row.last_result" class="pill" :class="resultTone(row.last_result)">
          <i />{{ resultText(row.last_result) }}
        </span>
        <span v-else class="sub-meta">—</span>
      </template>

      <template #cell-run_state="{ row }">
        <span class="pill" :class="runStateTone(row.run_state)">
          <i />{{ runStateText(row.run_state) }}
        </span>
      </template>

      <template #cell-scan="{ row }">
        <!-- 与最近执行 / 创建时间保持同一套时间样式：相对时间为主，原始时间走 title 悬浮 -->
        <div class="cell-status">
          <span v-if="row.scan_time" class="sub-meta" :title="row.scan_time">
            {{ formatRelativeTime(row.scan_time) }}
          </span>
          <span v-else class="sub-meta">尚未扫描</span>
          <span v-if="row.scan_time" class="sub-meta dim">第 {{ row.last_round_no }} 轮</span>
        </div>
      </template>

      <template #cell-created="{ row }">
        <span class="sub-meta">{{ formatDateTime(row.created_time) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <el-tooltip v-if="row.is_running" content="停止执行（本轮运行状态将更新为已取消）" placement="top" :show-after="240">
            <span class="row-act">
              <button
                class="btn btn--text btn--icon is-danger"
                type="button"
                aria-label="停止执行"
                @click.stop="handleStop(row)"
              >
                <el-icon :size="14"><VideoPause /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip
            v-else
            :content="row.is_active ? '执行（加入开始执行）' : '任务已停用，请先启用'"
            placement="top"
            :show-after="240"
          >
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                aria-label="执行"
                :disabled="!row.is_active"
                @click.stop="goExecution([row.id])"
              >
                <el-icon :size="14"><VideoPlay /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip content="编辑任务" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="编辑任务" @click.stop="openEdit(row)">
                <el-icon :size="14"><Edit /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip :content="row.is_active ? '停用任务' : '启用任务'" placement="top" :show-after="240">
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                :aria-label="row.is_active ? '停用任务' : '启用任务'"
                @click.stop="handleToggleActive(row)"
              >
                <el-icon :size="14"><SwitchButton /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip content="删除任务" placement="top" :show-after="240">
            <span class="row-act">
              <button
                class="btn btn--text btn--icon is-danger"
                type="button"
                aria-label="删除任务"
                @click.stop="handleDelete(row)"
              >
                <el-icon :size="14"><Delete /></el-icon>
              </button>
            </span>
          </el-tooltip>
        </div>
      </template>

      <template #empty>
        <EmptyState
          :title="hasQuery ? '没有匹配的自动追更' : '还没有自动追更'"
          :description="
            hasQuery
              ? `没有找到包含「${keywordSnapshot}」的任务，调整关键字后重新查询。`
              : '新建任务：绑定一个上传任务与一个 STRM 任务，保存时校验同服务器且目录在扫描路径下。'
          "
          :action-text="hasQuery ? '清除查询条件' : '新建任务'"
          @action="hasQuery ? tableRef?.reset() : openCreate()"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasQuery" /><Plus v-else /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>
  </div>
</template>

<style scoped lang="scss">
.automation-tasks {
  gap: 0;
}

.params-main {
  color: var(--t2);
  font-family: var(--mono);
  font-size: 12px;
}
</style>
