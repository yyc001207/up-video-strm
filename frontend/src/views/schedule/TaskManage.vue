<script setup lang="ts">
/**
 * STRM 任务：云端处理路径 → 本地输出目录的映射清单。
 * 视觉与交互对齐设计原型「任务」页：页头（标题 + 数量徽标 + 一句说明 + 快速添加）
 * → QueryTable 四段式（查询 / 工具栏 / 表格 / 分页）。
 * 筛选与排序在客户端完成（单模块数据量小），任务编辑与父级目录新增复用 FormDrawer。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, Edit, FolderAdd, Plus, Refresh, Search, VideoPlay } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import { openFormDrawer } from '@/components/FormDrawer/FormDrawer.element'
import EmptyState from '@/components/EmptyState.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import DirTreePanel from '@/components/DirTreePanel.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useOpenlistStore } from '@/stores/openlist'
import { buildTaskName } from '@/utils/openlistPath'
import { beijingMillis, formatRelativeTime } from '@/utils/date'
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
const rawList = ref<OpenListTask[]>([])
const dataReady = ref(false)
const refreshing = ref(false)
const filteredTotal = ref(0)
const selectedIds = ref<number[]>([])
const hasQuery = ref(false)

/** 表格列：任务（名称 + 处理路径）/ 输出目录 / 限流 / 最近执行 / 操作。 */
const columns: QueryTableColumn[] = [
  { key: 'task', title: '任务', minWidth: 260 },
  { key: 'output', title: '输出目录', minWidth: 200, ellipsis: true },
  { key: 'throttle', title: '限流', width: 190 },
  { key: 'last', title: '最近执行', width: 210 },
  { key: 'actions', title: '操作', width: 156, align: 'right', fixed: 'right' }
]

/** 查询字段：任务名称 / 执行状态 / 排序（与原型查询区一致）。 */
const searchFields: SearchField[] = [
  { name: 'keyword', label: '任务名称', type: 'search', placeholder: '搜索任务名称或路径' },
  {
    name: 'status',
    label: '执行状态',
    type: 'select',
    placeholder: '全部状态',
    options: [
      { label: '全部状态', value: 'all' },
      { label: '执行中', value: 'running' },
      { label: '成功', value: 'success' },
      { label: '异常', value: 'fail' },
      { label: '未运行', value: 'none' }
    ]
  },
  {
    name: 'sort',
    label: '排序',
    type: 'select',
    placeholder: '最近执行',
    options: [
      { label: '最近执行', value: 'recent' },
      { label: '任务名称', value: 'name' },
      { label: '创建顺序', value: 'id' }
    ]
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

/** 拉取全量任务（筛选、排序与分页都在客户端完成）。 */
async function refreshList(): Promise<void> {
  refreshing.value = true
  try {
    const [tasksRes] = await Promise.all([openlistApi.listTasks(), store.fetchConfig()])
    rawList.value = tasksRes.data.list
    dataReady.value = true
  } finally {
    refreshing.value = false
  }
}

/** QueryTable 的数据源：按已生效的查询条件过滤、排序并切片。 */
async function queryTasks(params: QueryTableParams): Promise<QueryTableResult<OpenListTask>> {
  if (!dataReady.value) await refreshList()

  const keyword = String(params.search.keyword ?? '').trim().toLowerCase()
  const status = String(params.search.status ?? 'all')
  const sort = String(params.search.sort ?? 'recent')

  let rows = rawList.value.slice()
  if (keyword) {
    rows = rows.filter(task =>
      `${task.name} ${task.process_path} ${task.output_dir}`.toLowerCase().includes(keyword)
    )
  }
  if (status !== 'all') {
    rows = rows.filter(task => {
      const exec = lastExecOf(task)
      if (status === 'none') return !exec
      if (status === 'fail') return exec?.status === 'fail' || exec?.status === 'cancelled'
      return exec?.status === status
    })
  }
  if (sort === 'name') rows.sort((a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN'))
  else if (sort === 'id') rows.sort((a, b) => a.id - b.id)
  else {
    rows.sort((a, b) => {
      const ta = beijingMillis(lastExecOf(a)?.started_time) ?? 0
      const tb = beijingMillis(lastExecOf(b)?.started_time) ?? 0
      return tb - ta || a.id - b.id
    })
  }

  filteredTotal.value = rows.length
  const start = (params.page - 1) * params.pageSize
  return { list: rows.slice(start, start + params.pageSize), total: rows.length }
}

/** 查询/重置后更新「是否有生效条件」，用于空态文案与清除入口。 */
function syncQueryState(params: QueryTableParams): void {
  hasQuery.value = Boolean(String(params.search.keyword ?? '').trim())
    || String(params.search.status ?? 'all') !== 'all'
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

const launching = ref(false)

/**
 * 立即执行：为任务各建一条执行记录，再跳转运行详情页由日志连接成功后启动。
 * 与「开始执行」页保持同一时序，避免漏日志。
 */
async function runTasks(tasks: OpenListTask[]): Promise<void> {
  const runnable = tasks.filter(task => !runningTaskIds.value.has(task.id))
  const skipped = tasks.length - runnable.length
  if (runnable.length === 0) {
    ElMessage.warning('所选任务均处于执行中，请等待当前执行结束')
    return
  }
  if (skipped > 0) ElMessage.info(`已跳过 ${skipped} 个正在执行的任务`)
  if (launching.value) return
  launching.value = true
  try {
    const executions = await store.batchCreateExecution(
      runnable.map(task => ({ task_id: task.id, is_incremental: true, is_force: false, strm_only: false }))
    )
    if (executions.length === 0) {
      ElMessage.warning('未创建任何执行记录，请重试')
      return
    }
    const nameMap = new Map<number, string>(store.tasks.map(task => [task.id, task.name]))
    const items = executions.map(execution => ({
      executionId: execution.id,
      taskId: execution.task_id,
      taskName: nameMap.get(execution.task_id) ?? execution.task_name ?? `任务 #${execution.task_id}`,
      launch: true
    }))
    await router.push({ path: '/schedule/realtime', query: { execs: JSON.stringify(items) } })
  } finally {
    launching.value = false
  }
}

/** 批量执行已选任务。 */
async function handleBatchRun(): Promise<void> {
  const picked = rawList.value.filter(task => selectedIds.value.includes(task.id))
  await runTasks(picked)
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

/** 增删改后刷新任务缓存与表格。 */
async function afterMutation(): Promise<void> {
  await Promise.all([refreshList(), store.fetchTasks()])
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

/** 手动刷新：先拉全量数据，再让表格以当前条件重查。 */
async function handleRefresh(): Promise<void> {
  await refreshList()
  await tableRef.value?.refresh()
}

onMounted(async () => {
  await refreshList()
  await store.fetchTasks()
})
</script>

<template>
  <div class="page page--list task-manage">
    <div class="page-head">
      <div>
        <h1 class="page-title">
          任务
          <span class="count-badge">{{ rawList.length }}</span>
        </h1>
        <p class="page-desc">
          维护云端处理路径与本地输出目录。任务自动绑定唯一服务器，限流留空时沿用「连接与格式 · 生成设置」。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn--primary" type="button" @click="openQuickAdd">
          <el-icon :size="16"><FolderAdd /></el-icon>
          快速添加
        </button>
      </div>
    </div>

    <QueryTable
      ref="tableRef"
      :columns="columns"
      :fields="searchFields"
      :initial-search="{ status: 'all', sort: 'recent' }"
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
            <button class="btn btn--sm" type="button" :disabled="launching" @click="handleBatchRun">
              <el-icon :size="14"><VideoPlay /></el-icon>
              批量执行
            </button>
            <button class="btn btn--sm btn--danger" type="button" @click="handleBatchDelete">
              <el-icon :size="14"><Delete /></el-icon>
              删除
            </button>
            <span class="toolbar-divider" />
          </template>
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

      <template #cell-last="{ row }">
        <div class="cell-status">
          <StatusPill
            v-if="lastExecOf(row)"
            :status="lastExecOf(row)!.status"
            :breathe="false"
          />
          <span v-else class="pill pill--idle"><i />未运行</span>
          <span class="sub-meta" :title="lastMeta(row)">{{ lastMeta(row) }}</span>
        </div>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <button
            class="btn btn--icon btn--sm"
            type="button"
            :title="runningTaskIds.has(row.id) ? '任务正在执行' : '立即执行'"
            :disabled="runningTaskIds.has(row.id) || launching"
            @click.stop="runTasks([row])"
          >
            <el-icon :size="15"><VideoPlay /></el-icon>
          </button>
          <button class="btn btn--icon btn--sm" type="button" title="编辑任务" @click.stop="openEdit(row)">
            <el-icon :size="15"><Edit /></el-icon>
          </button>
          <button
            class="btn btn--icon btn--sm danger"
            type="button"
            title="删除任务"
            @click.stop="handleDelete(row)"
          >
            <el-icon :size="15"><Delete /></el-icon>
          </button>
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
            <el-table-column label="操作" width="70" fixed="right">
              <template #default="{ row }">
                <button class="btn btn--text is-danger" type="button" @click="removeQuickPreview(row.path)">删除</button>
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
