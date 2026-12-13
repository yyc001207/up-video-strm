<script setup lang="ts">
/**
 * 自动追更 · 开始执行（/automation/execution）。
 *
 * 与 STRM 生成 / 云盘上传共用三栏工作区（选择任务 / 执行参数 / 已选任务）。
 * 执行参数为 3 项时间参数：默认取所选任务的当前配置，多选且取值不一致时置空
 * （留空表示不修改），提交后写回任务并持续生效。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, Close, InfoFilled, List, Timer, VideoPlay } from '@element-plus/icons-vue'

import { automationApi, automationRunApi } from '@/api/automation'
import SearchInput from '@/components/SearchInput.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import type { AutomationStartPayload, AutomationTask } from '@/types/automation'
import { parseTaskIds } from '@/utils/execution'

const ROUTE_REALTIME = '/automation/realtime'
const ROUTE_HISTORY = '/automation/history'
const ROUTE_TASKS = '/automation/tasks'

/** 执行参数缺省值（与后端 AutomationTask 默认值一致）。 */
const DEFAULT_RUN_PARAMS = {
  idle_wait_timeout: 600,
  stage_timeout: 3600,
  interval_seconds: 60
}

/** 执行参数与任务字段的映射，选中任务时同步展示任务当前配置。 */
const RUN_PARAM_FIELDS = ['idle_wait_timeout', 'stage_timeout', 'interval_seconds'] as const

const router = useRouter()
const route = useRoute()
const { confirmDanger } = useConfirmAction()

const loading = ref(false)
const starting = ref(false)
const maintaining = ref(false)

const tasks = ref<AutomationTask[]>([])
const selectedTaskIds = ref<number[]>([])
const keyword = ref('')

/** 左栏排序选项：「字段:方向」，排序由服务端完成，默认创建时间倒序。 */
const TASK_SORT_OPTIONS = [
  { label: '创建时间 ↓', value: 'created_time:desc' },
  { label: '创建时间 ↑', value: 'created_time:asc' },
  { label: '任务名称', value: 'name:asc' },
  { label: '最近执行', value: 'last_run:desc' }
] as const

const taskSort = ref<string>('created_time:desc')

/** 「字段:方向」→ 接口排序参数。 */
function taskSortParams(): { sort: string; order: 'asc' | 'desc' } {
  const [sort, order] = taskSort.value.split(':')
  return { sort, order: order === 'asc' ? 'asc' : 'desc' }
}

/** 执行参数：默认取后端默认值；选中任务后同步为该任务当前配置，可修改（写回任务并持续生效）。 */
const idleWaitTimeout = ref<number | undefined>(DEFAULT_RUN_PARAMS.idle_wait_timeout)
const stageTimeout = ref<number | undefined>(DEFAULT_RUN_PARAMS.stage_timeout)
const intervalSeconds = ref<number | undefined>(DEFAULT_RUN_PARAMS.interval_seconds)
/** 多选任务且各任务参数不一致时置空并提示，留空表示不修改该任务的对应参数。 */
const mixedRunParams = ref(false)

/** 单服务器 / 自动追更列表不分页：直接在前端按关键字筛选。 */
const filteredTasks = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return tasks.value
  return tasks.value.filter(task => {
    return (
      task.name.toLowerCase().includes(kw) ||
      (task.upload_task_name || '').toLowerCase().includes(kw) ||
      (task.openlist_task_name || '').toLowerCase().includes(kw)
    )
  })
})

const selectedTasks = computed(() => tasks.value.filter(task => selectedTaskIds.value.includes(task.id)))
const canStart = computed(() => selectedTaskIds.value.length > 0 && !starting.value)

/** 全选仅作用于当前筛选结果里可选的任务：运行中的任务不可重复选择。 */
const selectableTasks = computed(() => filteredTasks.value.filter(task => !isLocked(task.id)))
const allSelectableSelected = computed(
  () =>
    selectableTasks.value.length > 0 &&
    selectableTasks.value.every(task => selectedTaskIds.value.includes(task.id))
)

/** 参数输入框占位文案：多选取值不一致时提示留空含义。 */
const paramPlaceholder = computed(() =>
  mixedRunParams.value ? '多任务取值不同，留空不修改' : '请填写'
)

function isRunning(task: AutomationTask): boolean {
  return task.is_running
}

function isSelected(taskId: number): boolean {
  return selectedTaskIds.value.includes(taskId)
}

/** 任务是否锁定：运行中的任务不可重复选择；提交过程中锁定全部选择。 */
function isLocked(taskId: number): boolean {
  const task = tasks.value.find(item => item.id === taskId)
  return starting.value || (task !== undefined && isRunning(task))
}

function toggleTask(task: AutomationTask): void {
  if (isLocked(task.id)) return
  const index = selectedTaskIds.value.indexOf(task.id)
  if (index >= 0) {
    selectedTaskIds.value.splice(index, 1)
  } else {
    selectedTaskIds.value.push(task.id)
  }
}

function handleRowKeydown(event: KeyboardEvent, task: AutomationTask): void {
  if (event.target !== event.currentTarget) return
  event.preventDefault()
  toggleTask(task)
}

function toggleSelectAll(): void {
  if (starting.value) return
  if (allSelectableSelected.value) {
    const selectableIds = new Set(selectableTasks.value.map(task => task.id))
    selectedTaskIds.value = selectedTaskIds.value.filter(id => !selectableIds.has(id))
    return
  }
  const merged = new Set(selectedTaskIds.value)
  for (const task of selectableTasks.value) merged.add(task.id)
  selectedTaskIds.value = [...merged]
}

function clearSelection(): void {
  selectedTaskIds.value = []
}

function removeSelected(taskId: number): void {
  selectedTaskIds.value = selectedTaskIds.value.filter(id => id !== taskId)
}

function buildPayload(): AutomationStartPayload {
  const payload: AutomationStartPayload = {}
  if (idleWaitTimeout.value !== undefined) payload.idle_wait_timeout = idleWaitTimeout.value
  if (stageTimeout.value !== undefined) payload.stage_timeout = stageTimeout.value
  if (intervalSeconds.value !== undefined) payload.interval_seconds = intervalSeconds.value
  return payload
}

/** 选中任务变化时同步执行参数：单选取该任务当前值；多选取共同值，取值不一致则置空（不修改）。 */
function syncRunParams(): void {
  const list = selectedTasks.value
  if (list.length === 0) {
    idleWaitTimeout.value = DEFAULT_RUN_PARAMS.idle_wait_timeout
    stageTimeout.value = DEFAULT_RUN_PARAMS.stage_timeout
    intervalSeconds.value = DEFAULT_RUN_PARAMS.interval_seconds
    mixedRunParams.value = false
    return
  }
  const common = (field: (typeof RUN_PARAM_FIELDS)[number]): number | undefined => {
    const first = list[0]?.[field]
    return list.every(task => task[field] === first) ? first : undefined
  }
  idleWaitTimeout.value = common('idle_wait_timeout')
  stageTimeout.value = common('stage_timeout')
  intervalSeconds.value = common('interval_seconds')
  mixedRunParams.value = RUN_PARAM_FIELDS.some(field => common(field) === undefined)
}

watch(selectedTasks, syncRunParams)

async function loadTasks(silent = false): Promise<void> {
  if (!silent) loading.value = true
  try {
    // 开始执行只展示启用任务：停用任务不得被选择（该限制固定不可更改）
    const res = await automationApi.listTasks({
      ...taskSortParams(),
      task_status: 'enabled',
      page: 1,
      page_size: 100
    })
    tasks.value = res.data ?? []
    // 任务可能被删除：清理已不合法的选中项。
    const validIds = new Set(tasks.value.map(task => task.id))
    selectedTaskIds.value = selectedTaskIds.value.filter(id => validIds.has(id))
  } finally {
    if (!silent) loading.value = false
  }
}

/** 切换排序：任务列表由服务端按新排序重取（已选任务按 id 保留）。 */
watch(taskSort, async () => {
  await loadTasks()
})

/** 任务页「执行 / 批量执行」带 `?tasks=1,2` 进入：加载后并入已选并清掉 query。 */
async function applyPresetSelection(): Promise<void> {
  const preset = parseTaskIds(route.query.tasks)
  if (preset.length === 0) return
  const selectable = new Set(tasks.value.filter(task => !isRunning(task)).map(task => task.id))
  const merged = new Set(selectedTaskIds.value)
  let skipped = 0
  for (const id of preset) {
    if (selectable.has(id)) merged.add(id)
    else skipped += 1
  }
  selectedTaskIds.value = [...merged]
  await router.replace({ query: {} })
  if (skipped > 0) ElMessage.info(`已跳过 ${skipped} 个运行中的任务`)
}

async function handleStart(): Promise<void> {
  if (selectedTaskIds.value.length === 0) {
    ElMessage.warning('请至少选择一个任务')
    return
  }
  if (starting.value) return

  // 列表可能在打开期间变化：跳过运行中的任务，避免重复执行。
  const requestedIds = selectedTaskIds.value.filter(taskId => !isLocked(taskId))
  const skippedCount = selectedTaskIds.value.length - requestedIds.length
  if (requestedIds.length === 0) {
    ElMessage.warning('所选任务均处于运行中，请等待当前轮次结束')
    return
  }
  if (skippedCount > 0) {
    ElMessage.info(`已跳过 ${skippedCount} 个正在运行的任务`)
  }

  starting.value = true
  try {
    const payload = buildPayload()
    if (requestedIds.length === 1) {
      await automationRunApi.start(requestedIds[0], payload)
    } else {
      const res = await automationRunApi.batchStart(requestedIds, payload)
      const failed = (res.data ?? []).filter(item => !item.ok)
      if (failed.length) {
        ElMessage.warning(`已启动 ${requestedIds.length - failed.length} 个，失败 ${failed.length} 个`)
      }
    }
    // 启动成功后自动跳转到对应任务的运行详情，便于立即观察本轮链路日志。
    await router.push({ path: ROUTE_REALTIME, query: { task_id: String(requestedIds[0]) } })
  } catch {
    /* 拦截器已提示 */
  } finally {
    starting.value = false
  }
}

/** 重置扫描指纹：下次轮询将重新检测本地目录变化。 */
async function handleResetFingerprint(): Promise<void> {
  if (selectedTaskIds.value.length === 0) {
    ElMessage.warning('请先选择任务')
    return
  }
  if (maintaining.value) return
  const ok = await confirmDanger({
    title: '重置指纹',
    message: `确认重置 ${selectedTaskIds.value.length} 个任务的扫描指纹？下一轮将重新检测本地目录变化。`,
    confirmText: '重置'
  })
  if (!ok) return
  maintaining.value = true
  try {
    for (const taskId of selectedTaskIds.value) {
      await automationRunApi.resetFingerprint(taskId)
    }
    ElMessage.success('已重置扫描指纹')
    await loadTasks(true)
  } catch {
    /* 拦截器已提示 */
  } finally {
    maintaining.value = false
  }
}

function goTasks(): void {
  void router.push(ROUTE_TASKS)
}

onMounted(async () => {
  await loadTasks()
  await applyPresetSelection()
})
</script>

<template>
  <div class="page page--exec">
    <div class="exec-grid">
      <!-- 左栏：选择任务 -->
      <section v-loading="loading" class="panel exec-panel">
        <div class="panel-head">
          <div class="panel-title">
            选择任务
            <span class="panel-sub">运行中的任务不可重复选择</span>
          </div>
          <div class="panel-head-side">
            <span class="mono dim">已选 {{ selectedTaskIds.length }}</span>
            <button class="btn btn--sm btn--ghost" type="button" @click="router.push(ROUTE_HISTORY)">
              <el-icon :size="14"><List /></el-icon>
              运行记录
            </button>
          </div>
        </div>

        <div class="panel-body">
          <div class="pick-search">
            <SearchInput v-model="keyword" placeholder="搜索任务名称 / 上传任务 / STRM 任务" />
            <select v-model="taskSort" class="input input--mini sort-select" aria-label="任务排序">
              <option v-for="option in TASK_SORT_OPTIONS" :key="option.value" :value="option.value">
                {{ option.label }}
              </option>
            </select>
          </div>

          <div v-if="tasks.length === 0" class="pick-empty">
            还没有自动追更任务。<br />
            <button class="btn btn--sm btn--primary" type="button" style="margin-top: 9px" @click="goTasks">
              前往任务
            </button>
          </div>
          <div v-else-if="filteredTasks.length === 0" class="pick-empty">没有匹配的任务</div>
          <div v-else class="pick-list">
            <div
              v-for="task in filteredTasks"
              :key="task.id"
              class="pick-row"
              :class="{
                'is-selected': isSelected(task.id),
                'is-locked': isLocked(task.id) && !isSelected(task.id)
              }"
              role="checkbox"
              :aria-checked="isSelected(task.id)"
              :aria-disabled="isLocked(task.id)"
              :aria-label="task.name"
              tabindex="0"
              @click="toggleTask(task)"
              @keydown.enter="handleRowKeydown($event, task)"
              @keydown.space="handleRowKeydown($event, task)"
            >
              <span class="cb" :class="{ 'is-checked': isSelected(task.id) }" aria-hidden="true">
                <el-icon :size="12"><Check /></el-icon>
              </span>
              <span class="info">
                <span class="nm">{{ task.name }}</span>
                <span class="pt" :title="`${task.upload_task_name} → ${task.openlist_task_name}`">
                  {{ task.upload_task_name || '未命名上传任务' }} → {{ task.openlist_task_name || '未命名 STRM 任务' }}
                </span>
              </span>
              <span class="tail">
                <span v-if="isRunning(task)" class="pill pill--running">
                  <i />
                  运行中
                </span>
              </span>
            </div>
          </div>

          <div v-if="tasks.length > 0" class="panel-foot exec-panel-foot">
            <span>可选 {{ selectableTasks.length }} 个 · 已选 {{ selectedTaskIds.length }} 个</span>
            <div class="foot-ops">
              <button
                class="btn btn--text"
                type="button"
                :disabled="selectedTaskIds.length === 0 || maintaining"
                @click="handleResetFingerprint"
              >
                <el-icon :size="14"><Timer /></el-icon>
                重置指纹
              </button>
              <button
                class="btn btn--text"
                type="button"
                :disabled="selectableTasks.length === 0 || starting"
                @click="toggleSelectAll"
              >
                <el-icon :size="14"><Check /></el-icon>
                {{ allSelectableSelected ? '取消全选' : '全选可选' }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 中栏：执行参数 -->
      <aside class="panel exec-panel">
        <div class="panel-head">
          <div class="panel-title">
            执行参数
            <span class="panel-sub">写回所选任务并持续生效</span>
          </div>
        </div>

        <div class="panel-body">
          <div class="param-block">
            <span class="lab">空闲等待超时（秒）</span>
            <el-input-number
              v-model="idleWaitTimeout"
              class="param-number"
              :min="60"
              :max="3600"
              :disabled="starting"
              :placeholder="paramPlaceholder"
              controls-position="right"
            />
            <p class="param-hint">等待绑定的上传 / STRM 任务空闲的最长时间。</p>
          </div>

          <div class="param-block">
            <span class="lab">阶段超时（秒）</span>
            <el-input-number
              v-model="stageTimeout"
              class="param-number"
              :min="60"
              :max="7200"
              :disabled="starting"
              :placeholder="paramPlaceholder"
              controls-position="right"
            />
            <p class="param-hint">单个阶段（上传 / 预热 / STRM）的最长执行时间。</p>
          </div>

          <div class="param-block">
            <span class="lab">轮次间隔（秒）</span>
            <el-input-number
              v-model="intervalSeconds"
              class="param-number"
              :min="10"
              :max="3600"
              :disabled="starting"
              :placeholder="paramPlaceholder"
              controls-position="right"
            />
            <p class="param-hint">上一轮结束到下一轮开始的等待时间。</p>
          </div>

          <p class="param-note">
            <el-icon :size="14"><InfoFilled /></el-icon>
            启动后立即执行一轮（跳过指纹检查）；进入运行详情页后随时可查看链路日志。
          </p>
        </div>
      </aside>

      <!-- 右栏：已选任务 -->
      <section class="panel exec-panel exec-panel--selected">
        <div class="panel-head">
          <div class="panel-title">已选任务</div>
          <span class="mono dim">{{ selectedTaskIds.length }}</span>
        </div>

        <div class="panel-body">
          <div v-if="selectedTasks.length === 0" class="pick-empty">在左侧勾选要启动的自动追更</div>
          <div v-else class="sel-list">
            <div v-for="(task, index) in selectedTasks" :key="task.id" class="sel-row">
              <span class="ord">{{ index + 1 }}</span>
              <span class="nm" :title="`${task.upload_task_name} → ${task.openlist_task_name}`">{{ task.name }}</span>
              <button
                class="btn btn--icon btn--sm btn--ghost rm"
                type="button"
                :disabled="starting"
                aria-label="移除该任务"
                @click="removeSelected(task.id)"
              >
                <el-icon :size="13"><Close /></el-icon>
              </button>
            </div>
          </div>

          <div class="sel-summary">
            已选 <b>{{ selectedTaskIds.length }}</b> 个任务
          </div>

          <div class="sel-actions">
            <button
              class="btn"
              type="button"
              :disabled="selectedTaskIds.length === 0 || starting"
              @click="clearSelection"
            >
              清空
            </button>
            <button class="btn btn--primary" type="button" :disabled="!canStart || starting" @click="handleStart">
              <el-icon :size="15"><VideoPlay /></el-icon>
              {{ starting ? '正在启动…' : `启动 ${selectedTaskIds.length} 个任务` }}
            </button>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped lang="scss">
.foot-ops {
  display: flex;
  align-items: center;
  gap: 4px;
}

.param-number {
  width: 180px;
}

@media (max-width: 1280px) {
  .param-number {
    width: 100%;
  }
}
</style>
