<template>
  <div class="page page--fill list-page automation-tasks">
    <div class="toolbar">
      <div class="toolbar__left">
        <el-input
          v-model="keyword"
          class="toolbar__keyword"
          clearable
          :prefix-icon="Search"
          placeholder="搜索任务名称"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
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
          v-loading="loading"
          :data="tasks"
          row-key="id"
          @selection-change="handleSelectionChange"
        >
          <el-table-column type="selection" width="48" />
          <el-table-column label="任务" min-width="240">
            <template #default="{ row }">
              <div class="cell-primary">{{ row.name }}</div>
            </template>
          </el-table-column>
          <el-table-column label="上传任务" min-width="150">
            <template #default="{ row }">{{ row.upload_task_name || `#${row.upload_task_id}` }}</template>
          </el-table-column>
          <el-table-column label="STRM 任务" min-width="150">
            <template #default="{ row }">{{ row.openlist_task_name || `#${row.openlist_task_id}` }}</template>
          </el-table-column>
          <el-table-column label="运行参数" min-width="170">
            <template #default="{ row }">
              <div class="cell-primary">并发 {{ row.upload_concurrency }} · 重试 {{ row.upload_retry_times }}</div>
              <div class="cell-secondary">{{ modeLabel(row.openlist_mode) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag :type="row.is_running ? 'success' : 'info'" effect="light" round>
                {{ row.is_running ? '运行中' : '空闲' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最近扫描" min-width="190">
            <template #default="{ row }">
              <div class="cell-primary">{{ row.scan_time || '尚未扫描' }}</div>
              <div class="cell-secondary">第 {{ row.last_round_no }} 轮</div>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="170" fixed="right">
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
      <BulkBar v-if="selectedIds.length > 0" :count="selectedIds.length" class="task-bulk" @clear="selectedIds = []">
        <el-button type="danger" plain :icon="Delete" @click="handleBatchDelete">删除</el-button>
      </BulkBar>
      <div class="list-card__pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          background
          @current-change="load"
          @size-change="handleSearch"
        />
      </div>
    </el-card>

    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="560px">
      <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
        <el-form-item label="任务名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：某剧 自动上传 + 生成" maxlength="128" />
        </el-form-item>

        <el-form-item label="上传任务" prop="upload_task_id">
          <el-select
            v-model="form.upload_task_id"
            filterable
            placeholder="选择已配置的上传任务"
            style="width: 100%"
          >
            <el-option
              v-for="option in uploadOptions"
              :key="option.id"
              :label="option.name"
              :value="option.id"
              :disabled="!!option.bound_by"
            >
              <div class="option-row">
                <span>{{ option.name }}</span>
                <span class="option-row__hint">
                  {{
                    option.bound_by
                      ? `已绑定：${option.bound_by}`
                      : option.needs_reconfigure
                        ? '待重新配置（未绑定服务器）'
                        : option.remote_dir || '未设置远端目录'
                  }}
                </span>
              </div>
            </el-option>
          </el-select>
          <div v-if="selectedUploadNeedsReconfigure" class="form-tip form-tip--warn">
            该上传任务待重新配置：请先到「上传任务」页为它选择 OpenList 服务器与目录，否则无法执行
          </div>
        </el-form-item>

        <el-form-item label="STRM 任务" prop="openlist_task_id">
          <el-select
            v-model="form.openlist_task_id"
            filterable
            placeholder="选择已配置的 STRM 任务"
            style="width: 100%"
          >
            <el-option
              v-for="option in openlistOptions"
              :key="option.id"
              :label="option.name"
              :value="option.id"
              :disabled="!!option.bound_by"
            >
              <div class="option-row">
                <span>{{ option.name }}</span>
                <span class="option-row__hint">
                  {{ option.bound_by ? `已绑定：${option.bound_by}` : option.process_path || '未设置处理路径' }}
                </span>
              </div>
            </el-option>
          </el-select>
        </el-form-item>

        <div class="form-tip">
          保存时校验：上传任务与 STRM 任务必须同服务器，且上传任务的远端目录位于 STRM 任务扫描路径之下。
        </div>

        <el-divider content-position="left">上传参数</el-divider>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="上传并发数" prop="upload_concurrency">
              <el-input-number v-model="form.upload_concurrency" :min="1" :max="8" controls-position="right" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="失败重试次数" prop="upload_retry_times">
              <el-input-number v-model="form.upload_retry_times" :min="0" :max="10" controls-position="right" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-divider content-position="left">STRM 生成参数</el-divider>
        <el-form-item label="生成模式" prop="openlist_mode">
          <el-select v-model="form.openlist_mode" style="width: 100%">
            <el-option label="增量（仅新增/变更文件）" value="incremental" />
            <el-option label="全量重新生成" value="full" />
            <el-option label="仅生成 STRM" value="strm_only" />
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
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { Delete, Edit, Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  ElMessage,
  ElMessageBox,
  type FormInstance,
  type FormRules
} from 'element-plus'

import { automationApi } from '@/api/automation'
import BulkBar from '@/components/BulkBar.vue'
import EmptyState from '@/components/EmptyState.vue'
import type {
  AutomationOpenListMode,
  AutomationOpenListTaskOption,
  AutomationTask,
  AutomationTaskPayload,
  AutomationUploadTaskOption
} from '@/types/automation'

const loading = ref(false)
const tasks = ref<AutomationTask[]>([])
const total = ref(0)
const keyword = ref('')
const page = ref(1)
const pageSize = ref(20)
const selectedIds = ref<number[]>([])

// 列表仅提供表格视图，批量选择通过 selection-change 维护
function handleSelectionChange(rows: AutomationTask[]): void {
  selectedIds.value = rows.map(row => row.id)
}

function modeLabel(mode: AutomationOpenListMode): string {
  return mode === 'full' ? '全量生成' : mode === 'strm_only' ? '仅生成 STRM' : '增量生成'
}

const drawerVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()

const uploadOptions = ref<AutomationUploadTaskOption[]>([])
const openlistOptions = ref<AutomationOpenListTaskOption[]>([])

const emptyDescription = computed(() =>
  keyword.value.trim() ? '没有匹配的自动追更' : '暂无自动追更，创建后将串联「上传」与「STRM 生成」'
)
const drawerTitle = computed(() => (editingId.value ? '编辑自动追更' : '新建自动追更'))
/** 选中的上传任务是否待重新配置（旧任务未绑定服务器）。 */
const selectedUploadNeedsReconfigure = computed(() => {
  const option = uploadOptions.value.find(item => item.id === form.upload_task_id)
  return Boolean(option?.needs_reconfigure)
})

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

const formRules: FormRules = {
  name: [{ required: true, message: '请输入任务名称', trigger: 'blur' }],
  upload_task_id: [{ required: true, message: '请选择上传任务', trigger: 'change' }],
  openlist_task_id: [{ required: true, message: '请选择 STRM 任务', trigger: 'change' }]
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await automationApi.listTasks({
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      page_size: pageSize.value
    })
    tasks.value = res.data ?? []
    total.value = res.total ?? tasks.value.length
    if (tasks.value.some(task => task.is_running)) {
      scheduleRefresh()
    }
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  load()
}

let refreshTimer: ReturnType<typeof setTimeout> | null = null

function scheduleRefresh(): void {
  if (refreshTimer) return
  refreshTimer = setTimeout(() => {
    refreshTimer = null
    load()
  }, 5000)
}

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
  drawerVisible.value = true
  formRef.value?.clearValidate()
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
  drawerVisible.value = true
  formRef.value?.clearValidate()
}

async function handleSave(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  if (form.upload_task_id === null || form.openlist_task_id === null) return
  saving.value = true
  try {
    const payload: AutomationTaskPayload = { ...form, name: form.name.trim() }
    if (editingId.value) {
      await automationApi.updateTask(editingId.value, payload)
    } else {
      await automationApi.createTask(payload)
    }
    ElMessage.success(editingId.value ? '任务已更新' : '任务已创建')
    drawerVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function handleDelete(task: AutomationTask): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除自动追更「${task.name}」？`, '删除确认', {
      type: 'warning'
    })
  } catch {
    return
  }
  await automationApi.deleteTask(task.id)
  ElMessage.success('已删除')
  await load()
}

async function handleBatchDelete(): Promise<void> {
  if (selectedIds.value.length === 0) return
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${selectedIds.value.length} 个自动追更？`, '批量删除', {
      type: 'warning'
    })
  } catch {
    return
  }
  await automationApi.batchDeleteTasks(selectedIds.value)
  ElMessage.success('已删除')
  selectedIds.value = []
  await load()
}

onMounted(load)

onBeforeUnmount(() => {
  if (refreshTimer) {
    clearTimeout(refreshTimer)
    refreshTimer = null
  }
})
</script>

<style scoped lang="scss">
// 与列表页一致：页面级纵向间距由页面自身承担（.page--fill 基础样式不含 gap）。
.automation-tasks {
  gap: var(--up-strm-space-4);
}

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

.form-tip {
  margin-top: var(--up-strm-space-1);
  color: var(--el-text-color-placeholder);
  font-size: var(--up-strm-font-size-xs);
  line-height: 1.5;
}

.form-tip--warn {
  color: var(--el-color-warning);
}

.option-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
}

.option-row__hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
