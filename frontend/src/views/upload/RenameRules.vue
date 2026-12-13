<script setup lang="ts">
/**
 * 云盘上传 · 命名规则（/upload/rename）。
 *
 * 与任务页共用 QueryTable 四段式骨架：查询区（规则名称）→ 工具栏（计数 / 批量删除 / 新建）→
 * 表格 → 分页；筛选与分页在客户端完成。编辑改为抽屉（与任务页一致），
 * 抽屉内保留模板变量说明、自定义集数正则与文件名预览。
 */
import { computed, reactive, ref } from 'vue'
import { Delete, Edit, Plus, Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { uploaderApi } from '@/api/uploader'
import EmptyState from '@/components/EmptyState.vue'
import QueryTable from '@/components/QueryTable/QueryTable.element.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import type {
  UploadRenamePreviewResponse,
  UploadRenameRule,
  UploadRenameRuleCreate
} from '@/types/uploader'
import type {
  QueryTableColumn,
  QueryTableExpose,
  QueryTableParams,
  QueryTableResult,
  SearchField
} from '@/components/QueryTable/types'
import { formatDateTime } from '@/utils/date'

const { confirmDanger } = useConfirmAction()

const tableRef = ref<QueryTableExpose | null>(null)
const rules = ref<UploadRenameRule[]>([])
const dataReady = ref(false)
const refreshing = ref(false)
const filteredTotal = ref(0)
const selectedIds = ref<number[]>([])
const hasQuery = ref(false)

/** 表格列：规则名称 / 命名模板 / 集数正则 / 更新时间 / 操作。 */
const columns: QueryTableColumn[] = [
  { key: 'name', title: '规则名称', minWidth: 160 },
  { key: 'template', title: '命名模板', minWidth: 240 },
  { key: 'pattern', title: '集数正则', minWidth: 180 },
  { key: 'updated', title: '更新时间', width: 180 },
  { key: 'actions', title: '操作', width: 72, align: 'right', fixed: 'right' }
]

const searchFields: SearchField[] = [
  { name: 'keyword', label: '规则名称', type: 'search', placeholder: '搜索规则名称' }
]

async function refreshList(): Promise<void> {
  refreshing.value = true
  try {
    const res = await uploaderApi.listRenameRules()
    rules.value = res.data
    dataReady.value = true
  } finally {
    refreshing.value = false
  }
}

/** 数据源：按规则名称关键字过滤后客户端分页。 */
async function queryRules(params: QueryTableParams): Promise<QueryTableResult<UploadRenameRule>> {
  if (!dataReady.value) await refreshList()
  const keyword = String(params.search.keyword ?? '').trim().toLowerCase()
  const rows = keyword
    ? rules.value.filter(rule => rule.name.toLowerCase().includes(keyword))
    : rules.value.slice()
  filteredTotal.value = rows.length
  const start = (params.page - 1) * params.pageSize
  return { list: rows.slice(start, start + params.pageSize), total: rows.length }
}

function syncQueryState(params: QueryTableParams): void {
  hasQuery.value = Boolean(String(params.search.keyword ?? '').trim())
}

async function handleRefresh(): Promise<void> {
  await refreshList()
  await tableRef.value?.refresh()
}

const drawerVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()
const form = reactive<UploadRenameRuleCreate>({
  name: '',
  template: 'S{season:02}E{episode:02}.{ext}',
  episode_pattern: ''
})

const formRules: FormRules = {
  name: [{ required: true, message: '请输入规则名称', trigger: 'blur' }],
  template: [{ required: true, message: '请输入命名模板', trigger: 'blur' }]
}

const preview = reactive({
  filename: 'Show.S01E13.mp4',
  season: 2,
  start_episode: 13,
  result: null as UploadRenamePreviewResponse | null
})

const drawerTitle = computed(() => (editingId.value === null ? '新建命名规则' : '编辑命名规则'))

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.template = 'S{season:02}E{episode:02}.{ext}'
  form.episode_pattern = ''
  preview.result = null
  formRef.value?.clearValidate()
  drawerVisible.value = true
}

function openEdit(rule: UploadRenameRule): void {
  editingId.value = rule.id
  form.name = rule.name
  form.template = rule.template
  form.episode_pattern = rule.episode_pattern ?? ''
  preview.result = null
  formRef.value?.clearValidate()
  drawerVisible.value = true
}

async function afterMutation(): Promise<void> {
  await refreshList()
  await tableRef.value?.refresh()
}

async function handleSave(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) {
    return
  }
  saving.value = true
  try {
    const payload: UploadRenameRuleCreate = {
      name: form.name.trim(),
      template: form.template.trim(),
      episode_pattern: form.episode_pattern?.trim() || null
    }
    if (editingId.value === null) {
      await uploaderApi.createRenameRule(payload)
      ElMessage.success('命名规则已创建')
    } else {
      await uploaderApi.updateRenameRule(editingId.value, payload)
      ElMessage.success('命名规则已保存')
    }
    drawerVisible.value = false
    await afterMutation()
  } finally {
    saving.value = false
  }
}

async function handleDelete(rule: UploadRenameRule): Promise<void> {
  const confirmed = await confirmDanger({
    title: '删除命名规则',
    message: `将删除命名规则「${rule.name}」，使用该规则的任务需先改用其他规则。该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!confirmed) return
  await uploaderApi.deleteRenameRule(rule.id)
  ElMessage.success('命名规则已删除')
  await afterMutation()
}

/** 批量删除：仍被任务引用的规则后端返回 400，错误信息由请求拦截器直接提示。 */
async function handleBatchDelete(): Promise<void> {
  const ids = [...selectedIds.value]
  if (ids.length === 0) {
    return
  }
  const confirmed = await confirmDanger({
    title: '批量删除命名规则',
    message: `确定删除选中的 ${ids.length} 个命名规则？删除后不可恢复。`,
    confirmText: '删除'
  })
  if (!confirmed) return
  try {
    const res = await uploaderApi.batchDeleteRenameRules(ids)
    ElMessage.success(`已删除 ${res.data.deleted} 个命名规则`)
    selectedIds.value = []
    tableRef.value?.clearSelection()
    await afterMutation()
  } catch {
    /* 错误信息由请求拦截器统一提示（如规则仍被任务引用） */
  }
}

async function handlePreview(): Promise<void> {
  const res = await uploaderApi.previewRename({
    filename: preview.filename.trim(),
    season: preview.season,
    start_episode: preview.start_episode,
    episode_pattern: form.episode_pattern?.trim() || null
  })
  preview.result = res.data
}
</script>

<template>
  <div class="page page--list upload-rules">
    <QueryTable
      ref="tableRef"
      :columns="columns"
      :fields="searchFields"
      :search-columns="4"
      :page-size="20"
      :page-sizes="[10, 20, 50]"
      row-key="id"
      selectable
      fit-height
      empty-text="暂无命名规则"
      :query="queryRules"
      @search="syncQueryState"
      @reset="syncQueryState"
      @selection-change="rows => (selectedIds = rows.map(row => row.id))"
    >
      <template #toolbar>
        <div class="qt-title">
          命名规则
          <span class="qt-count">{{ filteredTotal }}</span>
          <span class="panel-sub qt-title-sub">模板变量：{season} / {episode} / {ext}，支持 :02 补零</span>
        </div>
        <div class="qt-tools">
          <template v-if="selectedIds.length > 0">
            <span class="qt-selected">已选 <b>{{ selectedIds.length }}</b> 项</span>
            <span class="toolbar-divider" />
            <button class="btn btn--sm btn--danger" type="button" @click="handleBatchDelete">
              <el-icon :size="14"><Delete /></el-icon>
              删除
            </button>
            <span class="toolbar-divider" />
          </template>
          <button class="btn btn--sm btn--primary" type="button" @click="openCreate">
            <el-icon :size="14"><Plus /></el-icon>
            新建规则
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

      <template #cell-name="{ row }">
        <div class="cell-main">
          <div class="l1"><span class="nm">{{ row.name }}</span></div>
        </div>
      </template>

      <template #cell-template="{ row }">
        <span class="code-chip">{{ row.template }}</span>
      </template>

      <template #cell-pattern="{ row }">
        <span v-if="row.episode_pattern" class="code-chip">{{ row.episode_pattern }}</span>
        <span v-else class="dim">默认规则</span>
      </template>

      <template #cell-updated="{ row }">
        <span class="sub-meta">{{ formatDateTime(row.updated_time) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions">
          <el-tooltip content="编辑规则" placement="top" :show-after="240">
            <span class="row-act">
              <button class="btn btn--text btn--icon" type="button" aria-label="编辑规则" @click.stop="openEdit(row)">
                <el-icon :size="14"><Edit /></el-icon>
              </button>
            </span>
          </el-tooltip>
          <el-tooltip content="删除规则" placement="top" :show-after="240">
            <span class="row-act">
              <button
                class="btn btn--text btn--icon is-danger"
                type="button"
                aria-label="删除规则"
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
          :title="hasQuery ? '没有符合条件的命名规则' : '还没有命名规则'"
          :description="
            hasQuery
              ? '调整规则名称后重新查询。'
              : '新建规则：用模板变量拼出 SxxExx 文件名，并可选择自定义集数提取正则。'
          "
          :action-text="hasQuery ? '清除查询条件' : '新建规则'"
          @action="hasQuery ? tableRef?.reset() : openCreate()"
        >
          <template #icon>
            <el-icon :size="24"><Search v-if="hasQuery" /><Plus v-else /></el-icon>
          </template>
        </EmptyState>
      </template>
    </QueryTable>

    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="560px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
        <el-form-item label="规则名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：默认 SxxExx" maxlength="64" />
        </el-form-item>
        <el-form-item label="命名模板" prop="template">
          <el-input v-model="form.template" placeholder="S{season:02}E{episode:02}.{ext}" />
          <div class="form-tip">
            可用变量：{season}（输出季数）、{episode}（换算后的季内集号）、{ext}（扩展名）；必须同时包含
            episode 与 ext，最终输出需为 SxxExx.ext 形式。
          </div>
        </el-form-item>
        <el-form-item label="集数提取正则（可选）">
          <el-input
            v-model="form.episode_pattern"
            placeholder="留空使用默认规则；至少包含 1 个分组，取第 1 个分组作为集号"
            clearable
            maxlength="256"
          />
          <div class="form-tip">
            留空表示使用默认集数解析；填写后只按该正则提取（取第 1 个分组），例如
            <code>- (\d{1,4}) \(</code> 可从 <code>Show - 13 (1080p).mp4</code> 中提取 13。
          </div>
        </el-form-item>

        <div class="preview">
          <div class="preview__header">
            <span class="preview__title">预览</span>
            <button class="btn btn--sm" type="button" @click="handlePreview">预览</button>
          </div>
          <div class="preview__form">
            <el-input v-model="preview.filename" placeholder="原始文件名，如 Show.S01E13.mp4" />
            <el-input-number v-model="preview.season" :min="1" :max="99" controls-position="right" />
            <el-input-number v-model="preview.start_episode" :min="1" :max="9999" controls-position="right" />
          </div>
          <div v-if="preview.result" class="preview__result">
            <template v-if="preview.result.matched">
              <span class="preview__ok">{{ preview.result.output_name }}</span>
              <span class="preview__meta">（绝对集号 {{ preview.result.episode }}）</span>
            </template>
            <span v-else class="preview__fail">{{ preview.result.reason || '无法解析集数' }}</span>
          </div>
        </div>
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
  </div>
</template>

<style scoped lang="scss">
.upload-rules {
  gap: 0;
}

.form-tip {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
}

.preview {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed var(--line-2);
  border-radius: var(--r);

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  &__title {
    color: var(--t1);
    font-size: 13px;
    font-weight: 600;
  }

  &__form {
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }

  &__result {
    margin-top: 8px;
    font-size: 13px;
  }

  &__ok {
    color: var(--success);
    font-family: var(--mono);
    font-weight: 600;
  }

  &__meta {
    color: var(--t3);
  }

  &__fail {
    color: var(--warning);
  }
}
</style>
