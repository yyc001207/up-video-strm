<script setup lang="ts">
/**
 * STRM 生成 · 开始执行（/schedule/execution）。
 *
 * 三栏工作区（对齐设计原型 .exec-grid）：左「选择任务」、中「执行参数」、右「已选任务」。
 * 任务页「执行 / 批量执行」通过 `?tasks=1,2` 进入本页，加载后自动并入已选任务。
 * 执行时序保持不变：本页只调用 batchCreateExecution 落库，随后带参跳转运行详情页，
 * 由运行详情页在 WebSocket 连接成功后再调用 startExecution（避免漏日志）。
 * 「正在执行」面板仅在存在运行中任务时出现，保留取消执行的唯一入口。
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, Close, InfoFilled, List, Refresh, VideoPlay } from '@element-plus/icons-vue'

import SearchInput from '@/components/SearchInput.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { usePolling } from '@/composables/usePolling'
import { useOpenlistStore } from '@/stores/openlist'
import { useRunningStore } from '@/stores/running'
import type { OpenListExecution, OpenListTask } from '@/types/openlist'
import { formatDateTime } from '@/utils/date'
import { parseTaskIds } from '@/utils/execution'
import { countText, triggerText } from '@/utils/format'

/** 执行模式：用互斥分段控件表达，映射到后端三个布尔开关。 */
type ExecutionMode = 'incremental' | 'full' | 'strm-only'

interface ModeFlags {
  is_incremental: boolean
  is_force: boolean
  strm_only: boolean
}

/** 跳转运行详情页的单个执行入参（与运行详情页约定一致）。 */
interface LaunchNavItem {
  executionId: number
  taskId: number
  taskName: string
  launch: boolean
}

const MODE_OPTIONS: Array<{ label: string; value: ExecutionMode }> = [
  { label: '增量', value: 'incremental' },
  { label: '全量', value: 'full' },
  { label: '仅 strm', value: 'strm-only' }
]

const MODE_FLAGS: Record<ExecutionMode, ModeFlags> = {
  incremental: { is_incremental: true, is_force: false, strm_only: false },
  full: { is_incremental: false, is_force: true, strm_only: false },
  'strm-only': { is_incremental: true, is_force: false, strm_only: true }
}

const MODE_HINT: Record<ExecutionMode, string> = {
  incremental: '跳过已存在的 STRM 与字幕，只处理新增内容，耗时最短。',
  full: '忽略已有产物，重新生成全部 STRM 与字幕，耗时最长。',
  'strm-only': '只更新 STRM 文件，不重新下载已存在的字幕。'
}

const ROUTE_REALTIME = '/schedule/realtime'
const ROUTE_HISTORY = '/schedule/history'
const POLL_INTERVAL_MS = 5000

const router = useRouter()
const route = useRoute()
const store = useOpenlistStore()
const runningStore = useRunningStore()
const { confirmDanger } = useConfirmAction()

const loading = ref(false)
const runningLoading = ref(false)
const starting = ref(false)
const cancellingId = ref<number | null>(null)

const selectedTaskIds = ref<number[]>([])
const keyword = ref('')
const execMode = ref<ExecutionMode>('incremental')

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

/** 单服务器模式：任务列表直接展示全部任务，不再按服务器筛选。 */
const filteredTasks = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return store.tasks
  return store.tasks.filter(task => {
    return (
      task.name.toLowerCase().includes(kw) ||
      (task.process_path || '').toLowerCase().includes(kw) ||
      (task.output_dir || '').toLowerCase().includes(kw)
    )
  })
})
const selectedTasks = computed(() =>
  store.tasks.filter(task => selectedTaskIds.value.includes(task.id))
)
/** 已选任务的视频总数：按各任务最近一次执行的视频数估算。 */
const totalVideos = computed(() =>
  selectedTasks.value.reduce((sum, task) => sum + (task.last_execution?.video_total_count ?? 0), 0)
)
const canStart = computed(() => selectedTaskIds.value.length > 0)

/** 全选仅作用于当前筛选结果里可选的任务：执行中的任务不可重复选择。 */
const selectableTasks = computed(() => filteredTasks.value.filter(task => !isLocked(task.id)))
const allSelectableSelected = computed(
  () =>
    selectableTasks.value.length > 0 &&
    selectableTasks.value.every(task => selectedTaskIds.value.includes(task.id))
)

/** 参数快照：来自「连接与格式 · 生成设置」，只读展示。 */
const config = computed(() => store.config)

/** 当前模式的说明文案。 */
const modeHint = computed(() =>
  `${MODE_OPTIONS.find(item => item.value === execMode.value)?.label ?? ''}：${MODE_HINT[execMode.value]}`
)

/** 全选 / 取消全选。 */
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

let disposed = false

function isSelected(taskId: number): boolean {
  return selectedTaskIds.value.includes(taskId)
}

/** 任务是否锁定：执行中不可重复选择；提交过程中锁定全部选择。 */
function isLocked(taskId: number): boolean {
  return starting.value || store.runningTaskIds.has(taskId)
}

function toggleTask(task: OpenListTask): void {
  if (isLocked(task.id)) return
  const index = selectedTaskIds.value.indexOf(task.id)
  if (index >= 0) {
    selectedTaskIds.value.splice(index, 1)
  } else {
    selectedTaskIds.value.push(task.id)
  }
}

function clearSelection(): void {
  selectedTaskIds.value = []
}

/** 从已选任务卡片移除单个任务。 */
function removeSelected(taskId: number): void {
  selectedTaskIds.value = selectedTaskIds.value.filter(id => id !== taskId)
}

/**
 * 行级键盘操作：仅当焦点在行本身时响应，避免行内 checkbox 聚焦时回车/空格被行重复处理。
 */
function handleRowKeydown(event: KeyboardEvent, task: OpenListTask): void {
  if (event.target !== event.currentTarget) return
  event.preventDefault()
  toggleTask(task)
}

function lastExecutionText(task: OpenListTask): string {
  const last = task.last_execution
  if (!last) return '尚无执行记录'
  return `${last.video_total_count} 个视频`
}

async function refreshRunning(silent = false): Promise<void> {
  if (!silent) runningLoading.value = true
  try {
    // silent 同时透传到 axios 请求：轮询失败不再弹窗，交给全局错误治理
    await store.fetchRunning(silent)
  } catch {
    /* 拦截器已提示 */
  } finally {
    if (!silent) runningLoading.value = false
  }
}

// 「正在执行」面板 5s 轮询；静默刷新避免遮罩遮挡（与旧实现一致，页面隐藏时仍刷新）
const runningPoll = usePolling(() => refreshRunning(true), {
  interval: POLL_INTERVAL_MS,
  visibleOnly: false
})

async function load(): Promise<void> {
  loading.value = true
  try {
    await Promise.all([store.fetchConfig(), store.fetchTasks(taskSortParams()), refreshRunning()])
  } catch {
    /* 拦截器已提示 */
  } finally {
    loading.value = false
  }
}

/** 切换排序：任务列表由服务端按新排序重取（已选任务按 id 保留）。 */
watch(taskSort, async () => {
  await store.fetchTasks(taskSortParams())
})

/**
 * 任务页「执行 / 批量执行」带 `?tasks=1,2` 进入本页：
 * 加载完成后把可选任务并入已选，并清掉 query，避免刷新时反复加入。
 */
async function applyPresetSelection(): Promise<void> {
  const preset = parseTaskIds(route.query.tasks)
  if (preset.length === 0) return
  const selectable = new Set(
    store.tasks.filter(task => !store.runningTaskIds.has(task.id)).map(task => task.id)
  )
  const merged = new Set(selectedTaskIds.value)
  let skipped = 0
  for (const id of preset) {
    if (selectable.has(id)) merged.add(id)
    else skipped += 1
  }
  selectedTaskIds.value = [...merged]
  await router.replace({ query: {} })
  if (skipped > 0) ElMessage.info(`已跳过 ${skipped} 个不可选任务`)
}

async function handleStart(): Promise<void> {
  if (selectedTaskIds.value.length === 0) {
    ElMessage.warning('请至少选择一个任务')
    return
  }
  if (starting.value) return

  // 轮询可能发现已选任务被其他入口启动：跳过执行中的任务，避免重复执行
  const requestedIds = selectedTaskIds.value.filter(taskId => !store.runningTaskIds.has(taskId))
  const skippedCount = selectedTaskIds.value.length - requestedIds.length
  if (requestedIds.length === 0) {
    ElMessage.warning('所选任务均处于执行中，请等待当前执行结束')
    return
  }
  if (skippedCount > 0) {
    ElMessage.info(`已跳过 ${skippedCount} 个正在执行的任务`)
  }

  const flags = MODE_FLAGS[execMode.value]
  starting.value = true
  try {
    const executions = await store.batchCreateExecution(
      requestedIds.map(taskId => ({
        task_id: taskId,
        ...flags
      }))
    )
    if (executions.length === 0) {
      ElMessage.warning('未创建任何执行记录，请重试')
      return
    }
    const taskNameMap = new Map<number, string>(store.tasks.map(task => [task.id, task.name]))
    const items: LaunchNavItem[] = executions.map(execution => ({
      executionId: execution.id,
      taskId: execution.task_id,
      taskName: taskNameMap.get(execution.task_id) ?? execution.task_name ?? `任务 #${execution.task_id}`,
      launch: true
    }))
    await router.push({
      path: ROUTE_REALTIME,
      query: { execs: JSON.stringify(items) }
    })
  } catch {
    /* 拦截器已提示 */
  } finally {
    starting.value = false
  }
}

async function handleViewLog(execution: OpenListExecution): Promise<void> {
  const items: LaunchNavItem[] = [
    {
      executionId: execution.id,
      taskId: execution.task_id,
      taskName: execution.task_name,
      launch: false
    }
  ]
  await router.push({ path: ROUTE_REALTIME, query: { execs: JSON.stringify(items) } })
}

async function handleCancel(execution: OpenListExecution): Promise<void> {
  if (cancellingId.value !== null) return
  const ok = await confirmDanger({
    title: '取消执行',
    message: `确认取消任务「${execution.task_name}」的当前执行？已生成的文件会保留。`,
    confirmText: '取消执行',
    cancelText: '继续执行'
  })
  if (!ok) return
  cancellingId.value = execution.id
  try {
    await store.cancelExecution(execution.id)
    ElMessage.success('已请求取消')
    // 取消后立即刷新顶栏运行胶囊
    void runningStore.fetchCounts()
  } catch {
    /* 拦截器已提示 */
  } finally {
    cancellingId.value = null
  }
}

/** 运行中行进度百分比。 */
function runPercent(execution: OpenListExecution): number {
  if (!execution.video_total_count) return 0
  return Math.round((execution.video_success_count / execution.video_total_count) * 100)
}

function goConfig(): void {
  void router.push('/config')
}

function goTasks(): void {
  void router.push('/schedule/tasks')
}

onMounted(async () => {
  await load()
  if (disposed) return
  await applyPresetSelection()
  if (disposed) return
  runningPoll.start()
})

onUnmounted(() => {
  disposed = true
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
            <span class="panel-sub">执行中的任务不可重复选择</span>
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
          <template v-if="store.server">
            <div class="pick-search">
              <SearchInput v-model="keyword" placeholder="搜索任务名称 / 路径" />
              <select v-model="taskSort" class="input input--mini sort-select" aria-label="任务排序">
                <option v-for="option in TASK_SORT_OPTIONS" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </div>

            <div v-if="store.tasks.length === 0" class="pick-empty">
              暂无任务。<br />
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
                  <span class="pt" :title="task.process_path">{{ task.process_path }}</span>
                </span>
                <span class="tail">
                  <span class="c">{{ lastExecutionText(task) }}</span>
                  <span v-if="store.runningTaskIds.has(task.id)" class="pill pill--running">
                    <i />
                    执行中
                  </span>
                </span>
              </div>
            </div>

            <div v-if="store.tasks.length > 0" class="panel-foot exec-panel-foot">
              <span>可选 {{ selectableTasks.length }} 个 · 已选 {{ selectedTaskIds.length }} 个</span>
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
          </template>
          <div v-else class="pick-empty">
            暂无可用服务器配置。<br />
            <button class="btn btn--sm btn--primary" type="button" style="margin-top: 9px" @click="goConfig">
              前往连接与格式
            </button>
          </div>
        </div>
      </section>

      <!-- 中栏：执行参数 -->
      <aside class="panel exec-panel">
        <div class="panel-head">
          <div class="panel-title">
            执行参数
            <span class="panel-sub">应用到全部选中任务</span>
          </div>
        </div>

        <div class="panel-body">
          <div class="param-block">
            <span class="lab">执行模式</span>
            <div class="segmented is-block" role="group" aria-label="执行模式">
              <button
                v-for="option in MODE_OPTIONS"
                :key="option.value"
                type="button"
                :class="{ 'is-active': execMode === option.value }"
                :disabled="starting"
                @click="execMode = option.value"
              >
                {{ option.label }}
              </button>
            </div>
            <p class="param-hint">{{ modeHint }}</p>
          </div>

          <div class="param-block">
            <span class="lab">参数快照 · 只读</span>
            <div class="snap">
              <div>
                <span class="k">并发任务</span>
                <span class="v">{{ config?.max_concurrent ?? '—' }} 个</span>
              </div>
              <div>
                <span class="k">限流</span>
                <span class="v">每 {{ config?.pause_count ?? '—' }} 个 / {{ config?.pause_time ?? '—' }}s</span>
              </div>
              <div>
                <span class="k">输出根目录</span>
                <span class="v" :title="config?.output_root ?? 'output'">
                  {{ (config?.output_root || 'output').replace(/^.*[\\/]/, '…/') }}
                </span>
              </div>
              <div>
                <span class="k">远程前缀</span>
                <span class="v">{{ config?.openlist_remote_prefix || '—' }}</span>
              </div>
            </div>
            <div class="hint snap-hint">
              在
              <a class="inline-link" @click="goConfig">连接与格式 · 生成设置</a>
              统一修改
            </div>
          </div>

          <p class="param-note">
            <el-icon :size="14"><InfoFilled /></el-icon>
            同一任务已有活跃执行时会被互斥拦截（TASK_BUSY），这里会提前置灰，避免无效点击。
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
          <div v-if="selectedTasks.length === 0" class="pick-empty">在左侧勾选要执行的任务</div>
          <div v-else class="sel-list">
            <div v-for="(task, index) in selectedTasks" :key="task.id" class="sel-row">
              <span class="ord">{{ index + 1 }}</span>
              <span class="nm" :title="task.name">{{ task.name }}</span>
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

          <div class="sel-summary" title="视频数按各任务最近一次执行的视频总数估算">
            已选 <b>{{ selectedTaskIds.length }}</b> 个任务 · 共 <b>{{ totalVideos }}</b> 个视频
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
            <button
              class="btn btn--primary"
              type="button"
              :disabled="!canStart || starting"
              @click="handleStart"
            >
              <el-icon :size="15"><VideoPlay /></el-icon>
              {{ starting ? '正在创建执行记录…' : `执行 ${selectedTaskIds.length} 个任务` }}
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- 正在执行：仅在存在运行中任务时出现，保留取消执行入口 -->
    <section v-if="store.runningExecutions.length > 0" class="panel running-panel">
      <div class="panel-head">
        <div class="panel-title">
          正在执行
          <span class="panel-sub">{{ store.runningExecutions.length }} 个任务运行中</span>
        </div>
        <button class="btn btn--sm btn--ghost" type="button" :disabled="runningLoading" @click="refreshRunning()">
          <el-icon :size="14"><Refresh /></el-icon>
          刷新
        </button>
      </div>
      <div class="running-body">
        <div v-for="execution in store.runningExecutions" :key="execution.id" class="run-row">
          <div class="meta">
            <span class="nm" :title="execution.task_name">{{ execution.task_name }}</span>
            <span class="pt">{{ triggerText(execution) }} · {{ formatDateTime(execution.started_time) }}</span>
          </div>
          <StatusPill :status="execution.status" />
          <div class="progress-line">
            <span class="bar"><i :style="{ width: `${runPercent(execution)}%` }" /></span>
            <span class="pct">{{ runPercent(execution) }}%</span>
          </div>
          <div class="cnt">
            <b>{{ countText(execution.video_success_count, execution.video_total_count) }}</b>
            视频
          </div>
          <div class="acts">
            <button class="btn btn--sm btn--ghost" type="button" @click="handleViewLog(execution)">查看</button>
            <button
              class="btn btn--icon btn--sm btn--ghost"
              type="button"
              title="取消执行"
              :disabled="cancellingId === execution.id"
              @click="handleCancel(execution)"
            >
              <el-icon :size="14"><Close /></el-icon>
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
