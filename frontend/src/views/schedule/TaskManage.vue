<script setup lang="ts">
/**
 * STRM 任务：云端处理路径 → 本地输出目录的映射清单。
 * 视觉与交互对齐设计原型「任务」页：页头（标题 + 数量徽标 + 一句说明 + 快速添加）
 * → QueryTable 四段式（查询 / 工具栏 / 表格 / 分页）。
 * 筛选、排序与分页全部在服务端完成（表头图标切换升降序，默认创建时间倒序），
 * 任务编辑与父级目录新增复用 FormDrawer。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, Edit, FolderAdd, Plus, Refresh, Search, SwitchButton, VideoPause, VideoPlay } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import { openFormDrawer } from '@/components/FormDrawer/FormDrawer.element'
import EmptyState from '@/components/EmptyState.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import DirTreePanel from '@/components/DirTreePanel.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import {
  EXECUTION_RESULT_FILTER_OPTIONS,
  RUN_STATE_FILTER_OPTIONS,
  TASK_STATUS_FILTER_OPTIONS,
  TASK_STATUS_LABELS,
  runStateTone,
  runStateText
} from '@/utils/status'
import { usePolling } from '@/composables/usePolling'
import { useOpenlistStore } from '@/stores/openlist'
import { buildTaskName } from '@/utils/openlistPath'
import { formatDateTime, formatRelativeTime } from '@/utils/date'
import type { FormValues } from '@/components/Form/types'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import type { OpenListExecution, OpenListTask } from '@/types/openlist'

const store = useOpenlistStore()
const router = useRouter()
const { confirmDanger } = useConfirmAction()

const tableRef = ref<QueryTableExpose | null>(null)
const refreshing = ref(false)
const filteredTotal = ref(0)
const selectedIds = ref<number[]>([])
const hasQuery = ref(false)

/** 表格列：任务 / 输出目录 / 限流 / 任务状态 / 执行结果 / 运行状态 / 创建时间 / 操作。 */
const columns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 260, sortable: true },
  { key: 'output', title: '输出目录', minWidth: 200, ellipsis: true },
  { key: 'throttle', title: '限流', width: 190 },
  { key: 'active', title: '任务状态', width: 100 },
  { key: 'last', title: '执行结果', width: 170, sortable: true },
  { key: 'run_state', title: '运行状态', width: 110 },
  { key: 'created', title: '创建时间', width: 170, sortable: true },
  { key: 'actions', title: '操作', width: 168, align: 'right', fixed: 'right' }
]

/** 表头列 key → 后端排序字段；未配置的列不参与排序。 */
const SORT_FIELDS: Record<string, string> = {
  task: 'name',
  last: 'last_run',
  created: 'created_time'
}

/** 查询字段：任务名称 / 任务状态 / 执行状态（排序统一走表头图标）。 */
const searchFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '搜索任务名称或路径' },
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

/** 当前运行中的任务 id：行内显示运行圆点、锁定编辑。 */
const runningTaskIds = computed(() => store.runningTaskIds)

/** 每个任务的最近一次执行（优先运行中）。 */
function lastExecOf(task: OpenListTask): OpenListExecution | null {
  return task.last_execution ?? null
}

/** 「最近执行」单元格的副行文案：运行中显示进度，终态显示相对时间 + 结果。 */
function lastMeta(task: OpenListTask): string {
  const exec = lastExecOf(task)
  if (!exec) return '尚无执行记录'
  const when = formatRelativeTime(exec.started_time ?? exec.created_time)
  if (exec.status === 'running') {
    return `${exec.video_success_count}/${exec.video_total_count} · 执行中`
  }
  if (exec.status === 'success') return `${when} · ${exec.video_total_count} 个视频`
  const reason = exec.error_code || exec.error_message
  return `${when} · ${reason ? String(reason).slice(0, 20) : '未成功'}`
}

/** 限流单元格：任务自身覆盖值，未设置时标注继承全局。 */
function throttleText(task: OpenListTask): { main: string; sub: string } {
  const count = task.pause_count
  const seconds = task.pause_time ?? '0'
  if (count) return { main: `每 ${count} 个`, sub: `${seconds}s · 覆盖` }
  const fallbackCount = store.config?.pause_count ?? 20
  const fallbackSeconds = store.config?.pause_time ?? '0'
  return { main: `每 ${fallbackCount} 个`, sub: `继承全局 · ${fallbackSeconds}s` }
}

/** 表头排序状态 → 接口排序参数（未配置映射的列不传）。 */
function sortParams(params: QueryTableParams): { sort?: string; order?: 'asc' | 'desc' } {
  const active = params.sort
  const field = active ? SORT_FIELDS[active.field] : undefined
  return field && active ? { sort: field, order: active.order } : {}
}

/** QueryTable 的数据源：关键字、任务状态、执行结果、运行状态与排序交给服务端，分页由服务端返回 total。 */
async function queryTasks(params: QueryTableParams): Promise<QueryTableResult<OpenListTask>> {
  const keyword = String(params.search.keyword ?? '').trim()
  const status = String(params.search.status ?? 'all') || 'all'
  const runStatus = String(params.search.run_status ?? 'all') || 'all'
  const taskStatus = String(params.search.task_status ?? 'enabled')
  const res = await openlistApi.listTasks({
    ...(keyword ? { keyword } : {}),
    ...(status !== 'all' ? { status } : {}),
    ...(runStatus !== 'all' ? { run_status: runStatus } : {}),
    task_status: taskStatus as 'enabled' | 'disabled' | 'all',
    ...sortParams(params),
    page: params.page,
    pageSize: params.pageSize
  })
  filteredTotal.value = res.total ?? res.data.list.length
  return { list: res.data.list, total: filteredTotal.value }
}

/** 查询/重置后更新「是否有生效条件」，用于空态文案与清除入口。 */
function syncQueryState(params: QueryTableParams): void {
  hasQuery.value = Boolean(String(params.search.keyword ?? '').trim())
    || (String(params.search.status ?? 'all') || 'all') !== 'all'
    || (String(params.search.run_status ?? 'all') || 'all') !== 'all'
    || String(params.search.task_status ?? 'enabled') !== 'enabled'
}

// ---------- 编辑 ----------

/** 打开编辑抽屉：字段顺序与原型一致（名称 → 处理路径 → 输出目录 → 限流）。 */
async function openEdit(task: OpenListTask): Promise<void> {
  const result = await openFormDrawer({
    title: `编辑任务 · ${task.name}`,
    size: 520,
    labelWidth: '96px',
    showReset: false,
    confirmText: '保存',
    fields: [
      { name: 'name', label: '任务名称', type: 'input', rules: [{ required: true, message: '请输入任务名称' }] },
      { name: 'process_path', label: '处理路径', type: 'input', rules: [{ required: true, message: '请输入处理路径' }] },
      { name: 'output_dir', label: '输出目录', type: 'input', rules: [{ required: true, message: '请输入输出目录' }] },
      { name: 'pause_count', label: '限流间隔', type: 'number', min: 1, max: 100000, placeholder: '留空则用全局' },
      { name: 'pause_time', label: '限流暂停', type: 'input', placeholder: '留空则用全局，如 0,3,5' }
    ],
    initialValues: {
      name: task.name,
      process_path: task.process_path,
      output_dir: task.output_dir,
      pause_count: task.pause_count ?? undefined,
      pause_time: task.pause_time ?? ''
    },
    onSubmit: async values => {
      await openlistApi.updateTask(task.id, buildPayload(values))
    }
  })
  if (result === false) return
  ElMessage.success('保存成功')
  await afterMutation()
}

/** 表单值 → 接口载荷：限流字段留空表示沿用「连接与格式 · 生成设置」。 */
function buildPayload(values: FormValues) {
  const pauseCount = values.pause_count
  const pauseTime = String(values.pause_time ?? '').trim()
  return {
    name: String(values.name ?? '').trim(),
    process_path: String(values.process_path ?? '').trim(),
    output_dir: String(values.output_dir ?? '').trim(),
    ...(typeof pauseCount === 'number' ? { pause_count: pauseCount } : {}),
    ...(pauseTime ? { pause_time: pauseTime } : {})
  }
}

// ---------- 执行 ----------

/**
 * 跳转「开始执行」并把任务加入已选任务。
 * 执行中的任务无法在开始执行页勾选，这里先跳过并提示。
 */
async function goExecution(taskIds: number[]): Promise<void> {
  const runnable = taskIds.filter(id => !runningTaskIds.value.has(id))
  const skipped = taskIds.length - runnable.length
  if (runnable.length === 0) {
    ElMessage.warning('所选任务均处于执行中，请等待当前执行结束')
    return
  }
  if (skipped > 0) ElMessage.info(`已跳过 ${skipped} 个正在执行的任务`)
  await router.push({
    path: '/schedule/execution',
    query: { tasks: runnable.join(',') }
  })
}

/** 批量执行已选任务：全部带入开始执行页。 */
async function handleBatchRun(): Promise<void> {
  await goExecution([...selectedIds.value])
}

/** 切换任务状态：停用后不可被调度或手动触发执行（执行状态与历史记录不受影响）。 */
async function handleToggleActive(task: OpenListTask): Promise<void> {
  const nextActive = !task.is_active
  if (!nextActive) {
    const ok = await confirmDanger({
      title: '停用任务',
      message: `停用任务「${task.name}」？停用后不可被调度或手动触发执行，执行状态与历史记录不受影响。`,
      confirmText: '停用'
    })
    if (!ok) return
  }
  await openlistApi.updateTask(task.id, { is_active: nextActive })
  ElMessage.success(nextActive ? '任务已启用' : '任务已停用')
  await afterMutation()
}

/** 停止执行：终止该任务当前执行，并把这次运行的执行状态更新为已取消。 */
async function handleStop(task: OpenListTask): Promise<void> {
  const execution = lastExecOf(task)
  if (!execution || execution.status !== 'running') return
  const ok = await confirmDanger({
    title: '停止执行',
    message: `停止任务「${task.name}」的当前执行？已生成的文件会保留，执行状态将更新为已取消。`,
    confirmText: '停止执行',
    cancelText: '继续执行'
  })
  if (!ok) return
  try {
    await store.cancelExecution(execution.id)
    ElMessage.success('已停止执行，执行状态更新为已取消')
  } finally {
    await tableRef.value?.refresh()
  }
}

// ---------- 删除 ----------

async function handleDelete(task: OpenListTask): Promise<void> {
  const ok = await confirmDanger({
    title: '删除任务',
    message: `删除任务「${task.name}」？该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!ok) return
  await openlistApi.deleteTask(task.id)
  ElMessage.success('已删除')
  await afterMutation()
}

async function handleBatchDelete(): Promise<void> {
  const count = selectedIds.value.length
  if (count === 0) return
  const ok = await confirmDanger({
    title: '批量删除任务',
    message: `删除选中的 ${count} 个任务？该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!ok) return
  await openlistApi.batchDeleteTasks(selectedIds.value)
  ElMessage.success(`已删除 ${count} 个任务`)
  selectedIds.value = []
  tableRef.value?.clearSelection()
  await afterMutation()
}

/** 增删改后刷新全局缓存（供开始执行页复用）并让当前页重查。 */
async function afterMutation(): Promise<void> {
  await Promise.all([store.fetchConfig(), store.fetchTasks()])
  await tableRef.value?.refresh()
}

// ---------- 快速添加（按目录批量生成任务） ----------

const quickOpen = ref(false)
const quickParentDir = ref('')
const quickSelected = ref<string[]>([])
const quickCreating = ref(false)
const quickPauseCount = ref<number | null>(null)
const quickPauseTime = ref('')
const quickIncludeParent = ref(false)
const quickWithParent = ref(false)

const quickParentOptions = computed(() => store.server?.parent_dirs ?? [])

/**
 * 输出目录推导：全局「输出目录前缀」+（可选父级目录 + ）相对父级目录的路径。
 * 带父级目录：以父级目录开头（如 /emby/电视剧）；不带：以一级子目录开头（如 /电视剧）。
 */
function deriveQuickOutputDir(parentDir: string, path: string, withParent: boolean): string {
  const parentStripped = parentDir.replace(/^\/+/, '').replace(/\/+$/, '')
  let rel = path
  if (parentStripped && path.startsWith(parentStripped)) {
    rel = path.slice(parentStripped.length).replace(/^\/+/, '')
  }
  if (!rel) rel = path
  const relClean = rel.replace(/^\/+/, '')
  const base = withParent && parentStripped ? `${parentStripped}/${relClean}` : relClean
  const prefix = (store.config?.output_dir_prefix ?? '').trim().replace(/\/+$/, '')
  return prefix ? `${prefix}/${base}` : `/${base}`
}

/** 勾选目录 → 将创建的任务预览（可包含父级目录本身）。 */
const quickPreview = computed(() => {
  const items = quickSelected.value.map(path => ({
    path,
    name: buildTaskName(path),
    process_path: `/${path.replace(/^\/+/, '')}`,
    output_dir: deriveQuickOutputDir(quickParentDir.value, path, quickWithParent.value)
  }))
  if (quickIncludeParent.value && quickParentDir.value) {
    const parentPath = quickParentDir.value
    if (!items.some(item => item.path === parentPath)) {
      items.unshift({
        path: parentPath,
        name: buildTaskName(parentPath),
        process_path: `/${parentPath.replace(/^\/+/, '')}`,
        output_dir: '/'
      })
    }
  }
  return items
})

function openQuickAdd(): void {
  quickSelected.value = []
  quickIncludeParent.value = false
  quickWithParent.value = false
  quickPauseCount.value = null
  quickPauseTime.value = ''
  quickParentDir.value = quickParentOptions.value[0] ?? ''
  quickOpen.value = true
}

// 切换父级目录：清空已选目录
watch(quickParentDir, () => {
  quickSelected.value = []
})

/** 预览中删除一条：更新数据源（树勾选由 DirTreePanel 的 watch(selected) 自动同步）。 */
function removeQuickPreview(path: string): void {
  if (quickIncludeParent.value && path === quickParentDir.value) {
    quickIncludeParent.value = false
    return
  }
  quickSelected.value = quickSelected.value.filter(item => item !== path)
}

/** 批量创建任务：勾选几个目录就创建几条。 */
async function handleQuickAdd(): Promise<void> {
  if (quickPreview.value.length === 0) {
    ElMessage.warning('请先在目录树中勾选目录')
    return
  }
  quickCreating.value = true
  try {
    const payloads = quickPreview.value.map(item => ({
      name: item.name,
      process_path: item.process_path,
      output_dir: item.output_dir,
      ...(quickPauseCount.value != null ? { pause_count: quickPauseCount.value } : {}),
      ...(quickPauseTime.value.trim() ? { pause_time: quickPauseTime.value.trim() } : {})
    }))
    await Promise.all(payloads.map(payload => openlistApi.createTask(payload)))
    ElMessage.success(`已添加 ${payloads.length} 条任务`)
    quickOpen.value = false
    quickSelected.value = []
    await afterMutation()
  } finally {
    quickCreating.value = false
  }
}

/** 快速新增父级目录：每行一个，去空白去重。 */
function parseParentDirs(text: string): string[] {
  const dirs: string[] = []
  for (const line of text.split('\n')) {
    const path = line.trim()
    if (path && !dirs.includes(path)) dirs.push(path)
  }
  return dirs
}

async function openQuickAddParentDir(): Promise<void> {
  const serverId = store.server?.id
  if (serverId == null) {
    ElMessage.warning('请先在连接与格式中新增服务器')
    return
  }
  const result = await openFormDrawer({
    title: '快速新增父级目录',
    size: 480,
    labelPosition: 'top',
    showReset: false,
    confirmText: '保存',
    fields: [
      {
        name: 'dirs',
        label: '父级目录',
        type: 'textarea',
        placeholder: '每行一个目录，自动补全 / 前缀，如：\nemby/动漫\n音乐',
        rules: [{ required: true, message: '请输入父级目录' }]
      }
    ],
    onSubmit: async values => {
      const dirs = parseParentDirs(String(values.dirs ?? ''))
      if (dirs.length === 0) throw new Error('请输入父级目录')
      await openlistApi.addServerParentDirs(serverId, dirs)
      await store.fetchConfig()
      quickParentDir.value = dirs[0]
    }
  })
  if (result === false) return
  ElMessage.success('父级目录已新增')
}

/** 手动刷新：配置与全局任务缓存一并更新，表格以当前条件重查。 */
async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await Promise.all([store.fetchConfig(), store.fetchTasks()])
    await tableRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

// 运行中任务每 5s 刷新一次：任务结束后「执行中」圆点、最近执行状态与编辑锁定能及时解除
const runningPoll = usePolling(
  async () => {
    const before = new Set(store.runningTaskIds)
    try {
      await store.fetchRunning(true)
    } catch {
      /* 拦截器已提示 */
      return
    }
    const after = store.runningTaskIds
    const changed =
      before.size !== after.size || [...before].some(id => !after.has(id))
    if (!changed) return
    // 运行态发生变化（启动 / 结束）：重查当前页，让「最近执行」胶囊同步到最新状态
    await tableRef.value?.refresh()
  },
  { interval: 5000, visibleOnly: true }
)

onMounted(async () => {
  await Promise.all([store.fetchConfig(), store.fetchTasks()])
  runningPoll.start()
})
</script>

<template>
  <div class="page page--list task-manage">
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
      empty-text="暂无任务"
      :query="queryTasks"
      @search="syncQueryState"
      @reset="syncQueryState"
      @selection-change="rows => (selectedIds = rows.map(row => row.id))"
    >
      <template #toolbar>
        <div class="qt-title">
          任务列表
          <span class="qt-count">{{ filteredTotal }}</span>
        </div>
        <div class="qt-tools">
          <template v-if="selectedIds.length > 0">
            <span class="qt-selected">已选 <b>{{ selectedIds.length }}</b> 项</span>
            <span class="toolbar-divider" />
            <button class="btn btn--sm" type="button" @click="handleBatchRun">
              <el-icon :size="14"><VideoPlay /></el-icon>
              批量执行
            </button>
            <button class="btn btn--sm btn--danger" type="button" @click="handleBatchDelete">
              <el-icon :size="14"><Delete /></el-icon>
              删除
            </button>
            <span class="toolbar-divider" />
          </template>
          <button class="btn btn--sm btn--primary" type="button" @click="openQuickAdd">
            <el-icon :size="14"><FolderAdd /></el-icon>
            快速添加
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
            <span v-if="runningTaskIds.has(row.id)" class="live-dot" title="任务正在执行" />
          </div>
          <div class="l2" :title="row.process_path">{{ row.process_path || '—' }}</div>
        </div>
      </template>

      <template #cell-output="{ row }">
        <span class="cell-path" :title="row.output_dir">{{ row.output_dir || '—' }}</span>
      </template>

      <template #cell-throttle="{ row }">
        <div class="cell-main">
          <div class="l1 throttle-main">{{ throttleText(row).main }}</div>
          <div class="l2">{{ throttleText(row).sub }}</div>
        </div>
      </template>

      <template #cell-active="{ row }">
        <span class="pill" :class="row.is_active ? 'pill--success' : 'pill--idle'">
          <i />
          {{ row.is_active ? TASK_STATUS_LABELS.enabled : TASK_STATUS_LABELS.disabled }}
        </span>
      </template>

      <template #cell-last="{ row }">
        <div class="cell-status">
          <StatusPill v-if="row.last_result" :status="row.last_result" :breathe="false" />
          <span v-else class="sub-meta">—</span>
          <span class="sub-meta" :title="lastMeta(row)">{{ lastMeta(row) }}</span>
        </div>
      </template>

      <template #cell-run_state="{ row }">
        <span class="pill" :class="runStateTone(row.run_state)">
          <i />{{ runStateText(row.run_state) }}
        </span>
      </template>

      <template #cell-created="{ row }">
        <span class="sub-meta">{{ formatDateTime(row.created_time) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <el-tooltip
            v-if="lastExecOf(row)?.status === 'running'"
            content="停止执行（执行状态将更新为已取消）"
            placement="top"
            :show-after="240"
          >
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
            :content="!row.is_active ? '任务已停用，请先启用' : runningTaskIds.has(row.id) ? '任务正在执行' : '执行（加入开始执行）'"
            placement="top"
            :show-after="240"
          >
            <span class="row-act">
              <button
                class="btn btn--text btn--icon"
                type="button"
                aria-label="执行"
                :disabled="!row.is_active || runningTaskIds.has(row.id)"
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
          :title="hasQuery ? '没有符合条件的任务' : '还没有任务'"
          :description="
            hasQuery
              ? '调整任务名称或执行状态后重新查询，处理路径与输出目录也参与关键字匹配。'
              : '快速添加：在目录树中勾选目录即可批量生成任务。'
          "
          :action-text="hasQuery ? '清除查询条件' : '快速添加'"
          @action="hasQuery ? tableRef?.reset() : openQuickAdd()"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasQuery" /><FolderAdd v-else /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>

    <!-- 快速添加：按目录批量生成任务 -->
    <el-drawer v-model="quickOpen" title="快速添加任务（按目录）" size="800px" destroy-on-close>
      <el-form label-width="96px">
        <el-form-item label="父级目录">
          <div class="parent-row">
            <el-select v-model="quickParentDir" placeholder="请选择父级目录" class="parent-select">
              <el-option v-for="dir in quickParentOptions" :key="dir" :label="dir" :value="dir" />
            </el-select>
            <button class="btn btn--sm" type="button" @click="openQuickAddParentDir">
              <el-icon :size="14"><Plus /></el-icon>
              新增
            </button>
          </div>
          <div v-if="!store.server" class="field-msg">请先在「连接与格式」新增服务器</div>
          <div v-else-if="!quickParentOptions.length" class="field-msg">
            当前服务器未配置父级目录，可点击「新增」快速添加
          </div>
        </el-form-item>

        <el-form-item label="选择目录">
          <DirTreePanel v-model="quickSelected" :server-id="store.server?.id ?? null" :parent-dir="quickParentDir" />
          <el-checkbox v-model="quickIncludeParent" :disabled="!quickParentDir" class="quick-option">
            同时把父级目录「{{ quickParentDir || '—' }}」本身作为一条任务
          </el-checkbox>
          <el-checkbox v-model="quickWithParent" :disabled="!quickParentDir" class="quick-option">
            输出目录带父级目录（选中以父级目录开头，如 /emby/电视剧；不选以一级子目录开头，如 /电视剧）
          </el-checkbox>
          <div class="field-msg">勾选目录后点击下方「添加任务」，每个目录生成一条任务</div>
        </el-form-item>

        <el-form-item label="限流间隔">
          <el-input-number v-model="quickPauseCount" :min="1" :max="100000" placeholder="用全局" class="pause-count" />
          <div class="field-msg">留空则使用连接与格式；每隔 N 个文件暂停一次</div>
        </el-form-item>

        <el-form-item label="限流暂停">
          <el-input v-model="quickPauseTime" placeholder="用全局，如 0,3,5" maxlength="512" />
          <div class="field-msg">秒，逗号分隔；随机暂停其中一项；填 0 表示不限流</div>
        </el-form-item>

        <el-form-item v-if="quickPreview.length" label="添加预览">
          <el-table :data="quickPreview" size="small" max-height="220">
            <el-table-column label="任务名称" prop="name" min-width="110" show-overflow-tooltip />
            <el-table-column label="处理路径" prop="process_path" min-width="150" show-overflow-tooltip />
            <el-table-column label="输出目录" prop="output_dir" min-width="150" show-overflow-tooltip />
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <button class="btn btn--text is-danger" type="button" @click="removeQuickPreview(row.path)">
                  <el-icon :size="13"><Delete /></el-icon>
                  删除
                </button>
              </template>
            </el-table-column>
          </el-table>
        </el-form-item>
      </el-form>

      <template #footer>
        <div class="drawer-footer">
          <button class="btn btn--sm" type="button" @click="quickOpen = false">取消</button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="quickPreview.length === 0 || quickCreating"
            @click="handleQuickAdd"
          >
            添加 {{ quickPreview.length }} 条任务
          </button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
// 列表骨架与查询表格样式来自 styles/ui.scss 的 .page--list / .qt / .tbl 原语。
.task-manage {
  gap: 0;
}

.toolbar-divider {
  width: 1px;
  height: 18px;
  background: var(--line);
}

.throttle-main {
  color: var(--t2);
  font-family: var(--mono);
  font-size: 12px;
}

.cell-status {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.sub-meta {
  max-width: 100%;
  overflow: hidden;
  color: var(--t4);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.parent-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.parent-select {
  flex: 1;
  min-width: 0;
}

.quick-option {
  margin-top: 8px;
}

.pause-count {
  width: 200px;
}

.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
</style>
