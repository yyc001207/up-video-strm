<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { Delete, Edit, FolderOpened, Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  ElMessage,
  type FormInstance,
  type FormRules,
  type TableInstance
} from 'element-plus'

import { uploaderApi } from '@/api/uploader'
import BulkBar from '@/components/BulkBar.vue'
import DirTreePanel from '@/components/DirTreePanel.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useOpenlistStore } from '@/stores/openlist'
import type { UploadRenameRule, UploadTask, UploadTaskCreate } from '@/types/uploader'
import { buildTaskName } from '@/utils/openlistPath'
import { normalizeRemoteDir } from '@/utils/uploadPath'

const store = useOpenlistStore()
const loading = ref(false)
const tasks = ref<UploadTask[]>([])
const rules = ref<UploadRenameRule[]>([])

/** 单服务器项目：服务器不提供选择，统一取「连接与格式」中唯一服务器。 */
const singleServer = computed(() => store.server)

// 列表筛选 / 选择 / 分页（客户端处理）
const keyword = ref('')
const selectedIds = ref<number[]>([])
const page = ref(1)
const pageSize = ref(20)

const tableRef = ref<TableInstance>()
const { confirmDanger } = useConfirmAction()

function handleSelectionChange(rows: UploadTask[]): void {
  selectedIds.value = rows.map(row => row.id)
}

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

/** 名称关键字过滤（不区分大小写的包含匹配）。 */
const filteredTasks = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) {
    return tasks.value
  }
  return tasks.value.filter(task => task.name.toLowerCase().includes(kw))
})

const pagedTasks = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredTasks.value.slice(start, start + pageSize.value)
})

const emptyDescription = computed(() =>
  keyword.value.trim() ? '没有匹配的上传任务' : '还没有上传任务，先创建一个吧'
)

// 搜索条件或每页条数变化时回到第一页
watch([keyword, pageSize], () => {
  page.value = 1
})

// 数据量变化（删除/刷新）时把页码收敛到最后一页

watch(filteredTasks, value => {
  const maxPage = Math.max(1, Math.ceil(value.length / pageSize.value))
  if (page.value > maxPage) {
    page.value = maxPage
  }
})

function resetSelection(): void {
  selectedIds.value = []
  tableRef.value?.clearSelection()
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const [taskRes, ruleRes] = await Promise.all([
      uploaderApi.listTasks(),
      uploaderApi.listRenameRules()
    ])
    tasks.value = taskRes.data
    rules.value = ruleRes.data
  } finally {
    loading.value = false
  }
}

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
    await load()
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
  await load()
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
    resetSelection()
    await load()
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
  try {
    if (store.servers.length === 0) {
      await store.fetchConfig()
    }
  } finally {
    await load()
  }
})
</script>

<template>
  <div class="page page--fill list-page upload-tasks">
    <div class="toolbar">
      <div class="toolbar__left">
        <el-input
          v-model="keyword"
          class="toolbar__keyword"
          clearable
          :prefix-icon="Search"
          placeholder="搜索任务名称"
          @keyup.enter="page = 1"
          @clear="page = 1"
        />
      </div>
      <div class="toolbar__right">
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建任务</el-button>
      </div>
    </div>

    <el-card shadow="never" class="list-card">
      <div class="list-card__table">
        <el-table
          ref="tableRef"
          v-loading="loading"
          :data="pagedTasks"
          row-key="id"
          @selection-change="handleSelectionChange"
        >
          <el-table-column type="selection" width="48" />
          <el-table-column label="任务" min-width="260">
            <template #default="{ row }">
              <div class="cell-primary">{{ row.name }}</div>
              <div class="cell-secondary" :title="row.local_dir">{{ row.local_dir }}</div>
            </template>
          </el-table-column>
          <el-table-column label="服务器" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.server_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="远端目录" prop="remote_dir" min-width="180" show-overflow-tooltip />
          <el-table-column label="季数" width="80" align="right">
            <template #default="{ row }">S{{ String(row.season).padStart(2, '0') }}</template>
          </el-table-column>
          <el-table-column label="起始集号" prop="start_episode" width="96" align="right" />
          <el-table-column label="命名规则" min-width="140">
            <template #default="{ row }">{{ row.rename_rule_name || '默认规则' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" :icon="Edit" @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" :icon="Delete" @click="handleDelete(row)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState :title="emptyDescription" compact @action="openCreate" />
          </template>
        </el-table>
      </div>
      <BulkBar v-if="selectedIds.length > 0" :count="selectedIds.length" class="task-bulk" @clear="resetSelection">
        <el-button type="danger" plain :icon="Delete" @click="handleBatchDelete">删除</el-button>
      </BulkBar>
      <div class="list-card__pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="filteredTasks.length"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          background
        />
      </div>
    </el-card>

    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="520px">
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
              <el-input-number
                v-model="form.start_episode"
                :min="1"
                :max="9999"
                controls-position="right"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <div class="form-tip">
          集号换算：季内集号 = 解析出的绝对集号 − 源起始集号 + 1（如起始 13 时 S01E13 → S02E01）。
        </div>
        <el-form-item label="命名规则" prop="rename_rule_id">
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
          <el-button @click="drawerVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="remoteDialogVisible" title="选择远端目录" width="680px" append-to-body>
      <el-form label-width="96px">
        <el-form-item label="父级目录">
          <el-select v-model="remoteParentDir" placeholder="请选择父级目录" style="width: 100%" @change="handleParentDirChange">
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
  display: flex;
  flex-direction: column;
  gap: var(--up-strm-space-3);

  // 列表：行间以分隔线组织，外框由容器承担
  .task-list {
    display: flex;
    flex-direction: column;
    min-height: 120px;
    border: 1px solid var(--el-border-color-lighter);
    border-radius: var(--up-strm-radius-lg);
    background: var(--el-bg-color);
    overflow: hidden;
  }

  .task-bulk {
    margin-top: var(--up-strm-space-3);
  }

  // 工具栏布局见 styles/global.scss 的 .toolbar 原语
  .toolbar__keyword {
    width: 220px;
  }

  .cell-main {
    color: var(--el-text-color-primary);
    font-weight: 500;
  }

  .cell-sub {
    margin-top: 2px;
    overflow: hidden;
    color: var(--el-text-color-secondary);
    font-size: var(--up-strm-font-size-xs);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .local-picker,
  .remote-picker {
    display: flex;
    gap: var(--up-strm-space-2);
    width: 100%;
  }

  .form-tip {
    margin-top: var(--up-strm-space-1);
    color: var(--el-text-color-placeholder);
    font-size: var(--up-strm-font-size-xs);
    line-height: 1.5;
  }
}
</style>
