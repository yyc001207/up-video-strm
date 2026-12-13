<script setup lang="ts">
/**
 * 云盘上传 · 任务（/upload/tasks）。
 *
 * 结构对齐 STRM 生成任务页：QueryTable 四段式（查询 / 工具栏 / 表格 / 分页），
 * 筛选、排序与分页全部在服务端完成（表头图标切换升降序，默认创建时间倒序）。
 * 行内「执行」与工具栏「批量执行」跳转开始执行页并带入已选任务；
 * 编辑仍使用抽屉（远端目录沿用 DirTreePanel 单选，本地目录可调用桌面端选择框）。
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Delete, Edit, FolderOpened, Plus, Refresh, Search, SwitchButton, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { uploaderApi } from '@/api/uploader'
import EmptyState from '@/components/EmptyState.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import DirTreePanel from '@/components/DirTreePanel.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import StatusPill from '@/components/StatusPill.vue'
import {
  EXECUTION_RESULT_FILTER_OPTIONS,
  RUN_STATE_FILTER_OPTIONS,
  TASK_STATUS_FILTER_OPTIONS,
  TASK_STATUS_LABELS,
  runStateText,
  runStateTone
} from '@/utils/status'
import { usePolling } from '@/composables/usePolling'
import { useOpenlistStore } from '@/stores/openlist'
import type { UploadRenameRule, UploadTask, UploadTaskCreate } from '@/types/uploader'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import { buildTaskName } from '@/utils/openlistPath'
import { formatDateTime } from '@/utils/date'
import { normalizeRemoteDir } from '@/utils/uploadPath'

const store = useOpenlistStore()
const router = useRouter()
const { confirmDanger } = useConfirmAction()

/** 单服务器项目：服务器不提供选择，统一取「连接与格式」中唯一服务器。 */
const singleServer = computed(() => store.server)

const tableRef = ref<QueryTableExpose | null>(null)
const rules = ref<UploadRenameRule[]>([])
const refreshing = ref(false)
const filteredTotal = ref(0)
const selectedIds = ref<number[]>([])
const hasQuery = ref(false)

/** 表格列：任务（名称 + 本地目录）/ 远端目录 / 季数 / 起始集号 / 命名规则 / 任务状态 / 执行结果 / 创建时间 / 操作。 */
const columns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 260, sortable: true },
  { key: 'remote', title: '远端目录', minWidth: 200, ellipsis: true },
  { key: 'season', title: '季数', width: 88, align: 'right' },
  { key: 'episode', title: '起始集号', width: 100, align: 'right' },
  { key: 'rule', title: '命名规则', minWidth: 140 },
  { key: 'active', title: '任务状态', width: 100 },
  { key: 'status', title: '执行结果', width: 110 },
  { key: 'run_state', title: '运行状态', width: 110 },
  { key: 'created', title: '创建时间', width: 170, sortable: true },
  { key: 'actions', title: '操作', width: 168, align: 'right', fixed: 'right' }
]

/** 表头列 key → 后端排序字段；未配置的列不参与排序。 */
const SORT_FIELDS: Record<string, string> = {
  task: 'name',
  created: 'created_time'
}

/** 查询字段：任务名称 / 任务状态（排序统一走表头图标）。 */
const searchFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '搜索任务名称或本地目录' },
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

/** 拉取命名规则（任务编辑抽屉的下拉选项）。 */
async function loadRules(): Promise<void> {
  const res = await uploaderApi.listRenameRules()
  rules.value = res.data
}

/** 表头排序状态 → 接口排序参数（未配置映射的列不传）。 */
function sortParams(params: QueryTableParams): { sort?: string; order?: 'asc' | 'desc' } {
  const active = params.sort
  const field = active ? SORT_FIELDS[active.field] : undefined
  return field && active ? { sort: field, order: active.order } : {}
}

/** QueryTable 的数据源：关键字、任务状态、执行结果与排序交给服务端，分页由服务端返回 total。 */
async function queryTasks(params: QueryTableParams): Promise<QueryTableResult<UploadTask>> {
  const keyword = String(params.search.keyword ?? '').trim()
  const taskStatus = String(params.search.task_status ?? 'enabled')
  const status = String(params.search.status ?? 'all') || 'all'
  const runStatus = String(params.search.run_status ?? 'all') || 'all'
  const res = await uploaderApi.listTasks({
    ...(keyword ? { keyword } : {}),
    task_status: taskStatus as 'enabled' | 'disabled' | 'all',
    ...(status !== 'all' ? { status } : {}),
    ...(runStatus !== 'all' ? { run_status: runStatus } : {}),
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
    || String(params.search.task_status ?? 'enabled') !== 'enabled'
    || (String(params.search.status ?? 'all') || 'all') !== 'all'
    || (String(params.search.run_status ?? 'all') || 'all') !== 'all'
}

/** 手动刷新：命名规则、服务器信息与运行态一并更新，表格以当前条件重查。 */
async function handleRefresh(): Promise<void> {
  refreshing.value = true
  try {
    await Promise.all([loadRules(), store.fetchConfig(), loadRunning()])
    await tableRef.value?.refresh()
  } finally {
    refreshing.value = false
  }
}

/** 增删改后刷新命名规则、服务器信息与运行态，再以当前条件重查表格。 */
async function afterMutation(): Promise<void> {
  await Promise.all([loadRules(), store.fetchConfig(), loadRunning()])
  await tableRef.value?.refresh()
}

// ---------- 运行态（停止执行入口） ----------

/** 运行中的上传执行：task_id → execution_id，用于展示「停止执行」并定位执行记录。 */
const runningMap = ref<Record<number, number>>({})

async function loadRunning(): Promise<void> {
  try {
    const res = await uploaderApi.listExecutions({ status: 'running', page: 1, pageSize: 50 })
    const next: Record<number, number> = {}
    for (const item of res.data.list) next[item.task_id] = item.id
    runningMap.value = next
  } catch {
    /* 拦截器已提示 */
  }
}

/** 运行态每 5s 刷新；有执行进入终态时重查当前页，让「停止执行」及时收起。 */
const runningPoll = usePolling(
  async () => {
    const before = Object.keys(runningMap.value).length
    await loadRunning()
    if (before !== Object.keys(runningMap.value).length) await tableRef.value?.refresh()
  },
  { interval: 5000, visibleOnly: true }
)

/** 切换任务状态：停用后不可被调度或手动触发执行（执行状态与历史记录不受影响）。 */
async function handleToggleActive(task: UploadTask): Promise<void> {
  const nextActive = !task.is_active
  if (!nextActive) {
    const ok = await confirmDanger({
      title: '停用任务',
      message: `停用任务「${task.name}」？停用后不可被调度或手动触发执行，执行状态与历史记录不受影响。`,
      confirmText: '停用'
    })
    if (!ok) return
  }
  await uploaderApi.updateTask(task.id, { is_active: nextActive })
  ElMessage.success(nextActive ? '任务已启用' : '任务已停用')
  await afterMutation()
}

/** 停止执行：终止该任务当前执行，并把这次运行的执行状态更新为已取消。 */
async function handleStop(task: UploadTask): Promise<void> {
  const executionId = runningMap.value[task.id]
  if (!executionId) return
  const ok = await confirmDanger({
    title: '停止执行',
    message: `停止任务「${task.name}」的当前上传？已上传的文件会保留，执行状态将更新为已取消。`,
    confirmText: '停止执行',
    cancelText: '继续执行'
  })
  if (!ok) return
  try {
    await uploaderApi.cancelExecution(executionId)
    ElMessage.success('已停止执行，执行状态更新为已取消')
  } finally {
    await loadRunning()
    await tableRef.value?.refresh()
  }
}

// ---------- 执行 ----------

/** 跳转「开始执行」并把任务加入已选任务（与 STRM 任务页同一入口语义）。 */
async function goExecution(taskIds: number[]): Promise<void> {
  if (taskIds.length === 0) return
  await router.push({ path: '/upload/execution', query: { tasks: taskIds.join(',') } })
}

async function handleBatchRun(): Promise<void> {
  await goExecution([...selectedIds.value])
}

// ---------- 编辑 ----------

const drawerVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()
const form = reactive<{
  name: string
  local_dir: string
  remote_dir: string
  server_id: number | null
  season: number
  start_episode: number
  rename_rule_id: number | null
}>({
  name: '',
  local_dir: '',
  remote_dir: '',
  server_id: null,
  season: 1,
  start_episode: 1,
  rename_rule_id: null
})

interface DesktopBridge {
  api?: {
    pick_directory?: (startDir?: string) => Promise<string | null>
  }
}

/** 桌面版通过 pywebview 打开系统目录选择框；网页版退化为手动输入。 */
async function pickLocalDir(): Promise<void> {
  const bridge = (window as unknown as { pywebview?: DesktopBridge }).pywebview
  if (!bridge?.api?.pick_directory) {
    ElMessage.warning('目录快速选择仅在桌面版可用，请手动输入本地目录')
    return
  }
  const picked = await bridge.api.pick_directory(form.local_dir.trim() || undefined)
  if (picked) {
    form.local_dir = picked
  }
}

const rulesOptions = computed(() => rules.value.map(rule => ({ label: rule.name, value: rule.id })))

const formRules: FormRules = {
  name: [{ required: true, message: '请先选择远端目录（名称自动生成）', trigger: 'change' }],
  local_dir: [{ required: true, message: '请输入本地目录', trigger: 'blur' }],
  remote_dir: [{ required: true, message: '请选择远端目录', trigger: 'change' }],
  season: [{ required: true, message: '请输入输出季数', trigger: 'change' }],
  start_episode: [{ required: true, message: '请输入源起始集号', trigger: 'change' }]
}

const remoteDialogVisible = ref(false)

/** 目录树根：优先使用「连接与格式」配置的父级目录，未配置时从根目录开始。 */
const parentDirOptions = computed(() => {
  const dirs = singleServer.value?.parent_dirs ?? []
  return dirs.length > 0 ? dirs : ['/']
})
const remoteParentDir = ref('/')

const drawerTitle = computed(() => (editingId.value === null ? '新建上传任务' : '编辑上传任务'))

/** 目录树单选：与表单的 remote_dir 双向同步（树节点路径不带前导 /）。 */
const dirSelection = computed<string[]>({
  get: () => (form.remote_dir ? [form.remote_dir.replace(/^\/+/, '')] : []),
  set: value => {
    form.remote_dir = value[0] ? normalizeRemoteDir(value[0]) : ''
  }
})

function defaultParentDir(remoteDir = ''): string {
  const options = parentDirOptions.value
  if (!remoteDir) return options[0] ?? '/'
  return (
    options.find(dir => remoteDir === dir || remoteDir.startsWith(`${dir.replace(/\/+$/, '')}/`)) ??
    options[0] ??
    '/'
  )
}

function resetForm(): void {
  form.name = ''
  form.local_dir = ''
  form.remote_dir = ''
  form.server_id = singleServer.value?.id ?? null
  form.season = 1
  form.start_episode = 1
  form.rename_rule_id = null
  remoteParentDir.value = defaultParentDir()
  formRef.value?.clearValidate()
}

function openCreate(): void {
  editingId.value = null
  resetForm()
  drawerVisible.value = true
}

function openEdit(task: UploadTask): void {
  editingId.value = task.id
  form.name = task.name
  form.local_dir = task.local_dir
  form.remote_dir = task.remote_dir
  form.server_id = task.server_id ?? singleServer.value?.id ?? null
  form.season = task.season
  form.start_episode = task.start_episode
  form.rename_rule_id = task.rename_rule_id
  remoteParentDir.value = defaultParentDir(task.remote_dir)
  formRef.value?.clearValidate()
  drawerVisible.value = true
}

/** 切换父级目录：已选远端目录失效（路径属于具体父级），名称一并清空。 */
function handleParentDirChange(): void {
  form.remote_dir = ''
  form.name = ''
}

/** 目录树单选选中：回填远端目录，并按 STRM 任务命名规则自动生成任务名称。 */
function handleDirPick(path: string): void {
  form.remote_dir = normalizeRemoteDir(path)
  form.name = buildTaskName(form.remote_dir)
  remoteDialogVisible.value = false
}

async function handleSave(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) {
    return
  }
  const serverId = form.server_id ?? singleServer.value?.id ?? null
  if (serverId === null) {
    ElMessage.error('尚未配置 OpenList 服务器，请先在「连接与格式」中新增后再创建上传任务')
    return
  }
  saving.value = true
  try {
    const payload: UploadTaskCreate = {
      name: (form.name || buildTaskName(form.remote_dir)).trim(),
      local_dir: form.local_dir.trim(),
      remote_dir: normalizeRemoteDir(form.remote_dir),
      server_id: serverId,
      season: form.season,
      start_episode: form.start_episode,
      rename_rule_id: form.rename_rule_id ?? null
    }
    if (editingId.value === null) {
      await uploaderApi.createTask(payload)
      ElMessage.success('上传任务已创建')
    } else {
      await uploaderApi.updateTask(editingId.value, payload)
      ElMessage.success('上传任务已保存')
    }
    drawerVisible.value = false
    await afterMutation()
  } finally {
    saving.value = false
  }
}

async function handleDelete(task: UploadTask): Promise<void> {
  const confirmed = await confirmDanger({
    title: '删除上传任务',
    message: `将删除上传任务「${task.name}」及其配置（不影响已上传到 OpenList 的文件），该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!confirmed) return
  await uploaderApi.deleteTask(task.id)
  ElMessage.success('上传任务已删除')
  await afterMutation()
}

/** 批量删除：确认后按选中的 id 一次提交，成功后清空选择并刷新。 */
async function handleBatchDelete(): Promise<void> {
  const ids = [...selectedIds.value]
  if (ids.length === 0) {
    return
  }
  const confirmed = await confirmDanger({
    title: '批量删除任务',
    message: `确定删除选中的 ${ids.length} 个任务？删除后不可恢复。`,
    confirmText: '删除'
  })
  if (!confirmed) return
  try {
    const res = await uploaderApi.batchDeleteTasks(ids)
    ElMessage.success(`已删除 ${res.data.deleted} 个任务`)
    selectedIds.value = []
    tableRef.value?.clearSelection()
    await afterMutation()
  } catch {
    /* 错误信息由请求拦截器统一提示 */
  }
}

const remoteTip = computed(() => {
  if (!singleServer.value) {
    return '尚未配置 OpenList 服务器，请先在「连接与格式」中新增'
  }
  if (!form.remote_dir) {
    return '先选择远端目录，任务名称会自动生成；本地子目录结构会在远端原样保留'
  }
  return `远端路径 = ${form.remote_dir}/<本地子目录>/<重命名后的文件名>`
})

onMounted(async () => {
  await Promise.all([loadRules(), store.fetchConfig(), loadRunning()])
  runningPoll.start()
})

onBeforeUnmount(() => {
  runningPoll.stop()
})
</script>

<template>
  <div class="page page--list upload-tasks">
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
          <div class="l1"><span class="nm" :title="row.name">{{ row.name }}</span></div>
          <div class="l2" :title="row.local_dir">{{ row.local_dir || '—' }}</div>
        </div>
      </template>

      <template #cell-remote="{ row }">
        <span class="cell-path" :title="row.remote_dir">{{ row.remote_dir || '—' }}</span>
      </template>

      <template #cell-season="{ row }">
        <span class="num-cell">S{{ String(row.season).padStart(2, '0') }}</span>
      </template>

      <template #cell-episode="{ row }">
        <span class="num-cell">{{ row.start_episode }}</span>
      </template>

      <template #cell-rule="{ row }">
        <span class="chip chip--sm">{{ row.rename_rule_name || '默认规则' }}</span>
      </template>

      <template #cell-active="{ row }">
        <span class="pill" :class="row.is_active ? 'pill--success' : 'pill--idle'">
          <i />
          {{ row.is_active ? TASK_STATUS_LABELS.enabled : TASK_STATUS_LABELS.disabled }}
        </span>
      </template>

      <template #cell-status="{ row }">
        <StatusPill v-if="row.last_result" :status="row.last_result" :breathe="false" />
        <span v-else class="sub-meta">—</span>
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
          <el-tooltip v-if="runningMap[row.id]" content="停止执行（执行状态将更新为已取消）" placement="top" :show-after="240">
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
          :title="hasQuery ? '没有符合条件的任务' : '还没有上传任务'"
          :description="
            hasQuery
              ? '调整任务名称后重新查询，本地目录与远端目录也参与关键字匹配。'
              : '新建任务：先选择远端目录（名称自动生成），再选择本地目录并设置集数映射。'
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

    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="520px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
        <el-form-item label="远端目录" prop="remote_dir">
          <div class="remote-picker">
            <el-input v-model="form.remote_dir" readonly placeholder="点击「浏览」选择远端目录" />
            <el-button :icon="FolderOpened" :disabled="!singleServer" @click="remoteDialogVisible = true">
              浏览
            </el-button>
          </div>
          <div class="form-tip">{{ remoteTip }}</div>
        </el-form-item>
        <el-form-item label="本地目录" prop="local_dir">
          <div class="local-picker">
            <el-input v-model="form.local_dir" placeholder="例如：D:\\videos\\某剧" />
            <el-button :icon="FolderOpened" @click="pickLocalDir">浏览</el-button>
          </div>
        </el-form-item>
        <el-form-item label="任务名称" prop="name">
          <el-input :model-value="form.name" disabled placeholder="选择远端目录后自动生成" />
          <div class="form-tip">与 STRM 任务命名规则一致：季文件夹取「上级文件夹名 + S季号」，其余取目录名</div>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="输出季数" prop="season">
              <el-input-number v-model="form.season" :min="1" :max="99" controls-position="right" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="源起始集号" prop="start_episode">
              <el-input-number v-model="form.start_episode" :min="1" :max="9999" controls-position="right" />
            </el-form-item>
          </el-col>
        </el-row>
        <div class="form-tip">
          集号换算：季内集号 = 解析出的绝对集号 − 源起始集号 + 1（如起始 13 时 S01E13 → S02E01）。
        </div>
        <el-form-item label="命名规则" prop="rename_rule_id" class="rule-item">
          <el-select v-model="form.rename_rule_id" clearable placeholder="默认规则" style="width: 100%">
            <el-option
              v-for="option in rulesOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="drawer-footer">
          <button class="btn btn--sm" type="button" @click="drawerVisible = false">取消</button>
          <button class="btn btn--sm btn--primary" type="button" :disabled="saving" @click="handleSave">
            保存
          </button>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="remoteDialogVisible" title="选择远端目录" width="680px" append-to-body>
      <el-form label-width="96px">
        <el-form-item label="父级目录">
          <el-select
            v-model="remoteParentDir"
            placeholder="请选择父级目录"
            style="width: 100%"
            @change="handleParentDirChange"
          >
            <el-option v-for="dir in parentDirOptions" :key="dir" :label="dir" :value="dir" />
          </el-select>
          <div class="form-tip">与 STRM 任务使用同一目录选择器；上传任务只能选择一个目录</div>
        </el-form-item>
        <el-form-item label="选择目录">
          <DirTreePanel
            v-model="dirSelection"
            :server-id="form.server_id ?? singleServer?.id ?? null"
            :parent-dir="remoteParentDir"
            single
            @pick="handleDirPick"
          />
        </el-form-item>
      </el-form>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
.upload-tasks {
  gap: 0;
}

.local-picker,
.remote-picker {
  display: flex;
  gap: 8px;
  width: 100%;
}

.form-tip {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
}

.rule-item {
  margin-top: 12px;
}
</style>
