<script setup lang="ts">
/**
 * 云盘上传 · 开始执行（/upload/execution）。
 *
 * 与 STRM 生成开始执行共用同一套三栏工作区（选择任务 / 执行参数 / 已选任务），
 * 下方「正在执行」面板 5s 轮询并保留取消入口。
 *
 * 执行时序不变：本页只调用批量创建执行记录接口落库，随后带参跳转运行详情页，
 * 由运行详情页在 WebSocket 连接成功后再逐个启动（排队串行），确保完整记录日志。
 * 任务页「执行 / 批量执行」通过 `?tasks=1,2` 进入本页，加载后自动并入已选任务。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, Close, InfoFilled, List, Refresh, VideoPlay } from '@element-plus/icons-vue'

import { uploaderApi } from '@/api/uploader'
import SearchInput from '@/components/SearchInput.vue'
import StatusPill from '@/components/StatusPill.vue'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { usePolling } from '@/composables/usePolling'
import type { UploadConflictPolicy, UploadExecution, UploadTask } from '@/types/uploader'
import { formatDateTime } from '@/utils/date'
import { parseTaskIds, uploadProgress } from '@/utils/execution'
import { countText, triggerText } from '@/utils/format'

interface RealtimeTarget {
  executionId: number
  taskId: number
  taskName: string
}

const CONFLICT_OPTIONS: { value: UploadConflictPolicy; label: string; hint: string }[] = [
  { value: 'skip', label: '跳过', hint: '云端已存在同名文件时保留原文件，不覆盖。' },
  { value: 'overwrite', label: '覆盖', hint: '先上传新文件，成功后再删除云端旧文件。' },
  { value: 'suffix', label: '追加后缀', hint: '同名时自动改为 xxx_1.mp4、xxx_2.mp4。' }
]

const ROUTE_REALTIME = '/upload/realtime'
const ROUTE_HISTORY = '/upload/history'
const ROUTE_TASKS = '/upload/tasks'
const POLL_INTERVAL_MS = 5000

const router = useRouter()
const route = useRoute()
const { confirmDanger } = useConfirmAction()

const loading = ref(false)
const runningLoading = ref(false)
const executing = ref(false)
const cancellingId = ref<number | null>(null)

const tasks = ref<UploadTask[]>([])
const running = ref<UploadExecution[]>([])
const selectedIds = ref<number[]>([])
const keyword = ref('')
const conflictPolicy = ref<UploadConflictPolicy>('skip')
const concurrency = ref(2)
const retryTimes = ref(3)
const dryRun = ref(false)

const runningTaskIds = computed(() => new Set(running.value.map(item => item.task_id)))

const filteredTasks = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return tasks.value
  return tasks.value.filter(task => {
    return (
      task.name.toLowerCase().includes(kw) ||
      (task.local_dir || '').toLowerCase().includes(kw) ||
      (task.remote_dir || '').toLowerCase().includes(kw)
    )
  })
})

/** 全选仅作用于当前筛选结果里可选的任务：执行中的任务不可重复选择。 */
const selectableTasks = computed(() => filteredTasks.value.filter(task => !isLocked(task.id)))
const allSelectableSelected = computed(
  () =>
    selectableTasks.value.length > 0 &&
    selectableTasks.value.every(task => selectedIds.value.includes(task.id))
)

const selectedTasks = computed(() => tasks.value.filter(task => selectedIds.value.includes(task.id)))
const canStart = computed(() => selectedIds.value.length > 0)
const conflictHint = computed(
  () => CONFLICT_OPTIONS.find(option => option.value === conflictPolicy.value)?.hint ?? ''
)

function isSelected(taskId: number): boolean {
  return selectedIds.value.includes(taskId)
}

/** 任务是否锁定：执行中不可重复选择；提交过程中锁定全部选择。 */
function isLocked(taskId: number): boolean {
  return executing.value || runningTaskIds.value.has(taskId)
}

function toggleTask(task: UploadTask): void {
  if (isLocked(task.id)) return
  const index = selectedIds.value.indexOf(task.id)
  if (index >= 0) {
    selectedIds.value.splice(index, 1)
  } else {
    selectedIds.value.push(task.id)
  }
}

/** 行级键盘操作：仅当焦点在行本身时响应，避免行内 checkbox 聚焦时被行重复处理。 */
function handleRowKeydown(event: KeyboardEvent, task: UploadTask): void {
  if (event.target !== event.currentTarget) return
  event.preventDefault()
  toggleTask(task)
}

function toggleSelectAll(): void {
  if (executing.value) return
  if (allSelectableSelected.value) {
    const selectableIds = new Set(selectableTasks.value.map(task => task.id))
    selectedIds.value = selectedIds.value.filter(id => !selectableIds.has(id))
    return
  }
  const merged = new Set(selectedIds.value)
  for (const task of selectableTasks.value) merged.add(task.id)
  selectedIds.value = [...merged]
}

function clearSelection(): void {
  selectedIds.value = []
}

function removeSelected(taskId: number): void {
  selectedIds.value = selectedIds.value.filter(id => id !== taskId)
}

/** 任务副行：服务器 · 远端目录 · 季数起始集。 */
function taskMeta(task: UploadTask): string {
  const season = `S${String(task.season).padStart(2, '0')}`
  const server = task.server_name || '—'
  const dir = task.remote_dir || '（未设置远端目录）'
  return `${server} · ${dir} · ${season} 起第 ${task.start_episode} 集`
}

/** 运行中行进度百分比。 */
function runPercent(execution: UploadExecution): number {
  return uploadProgress(execution) ?? 0
}

async function loadTasks(): Promise<void> {
  const res = await uploaderApi.listTasks()
  tasks.value = res.data
  const validIds = new Set(tasks.value.map(task => task.id))
  selectedIds.value = selectedIds.value.filter(id => validIds.has(id))
}

async function loadRunning(silent = false): Promise<void> {
  if (!silent) runningLoading.value = true
  try {
    // silent 同时透传到 axios 请求：轮询失败不再弹窗，交给全局错误治理
    const res = await uploaderApi.listExecutions({ status: 'running', page: 1, pageSize: 50 }, { silent })
    running.value = res.data.list
  } catch {
    /* 拦截器已提示 */
  } finally {
    if (!silent) runningLoading.value = false
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    await Promise.all([loadTasks(), loadRunning()])
  } catch {
    /* 拦截器已提示 */
  } finally {
    loading.value = false
  }
}

/** 任务页「执行 / 批量执行」带 `?tasks=1,2` 进入：加载后并入已选并清掉 query。 */
async function applyPresetSelection(): Promise<void> {
  const preset = parseTaskIds(route.query.tasks)
  if (preset.length === 0) return
  const selectable = new Set(tasks.value.filter(task => !runningTaskIds.value.has(task.id)).map(task => task.id))
  const merged = new Set(selectedIds.value)
  let skipped = 0
  for (const id of preset) {
    if (selectable.has(id)) merged.add(id)
    else skipped += 1
  }
  selectedIds.value = [...merged]
  await router.replace({ query: {} })
  if (skipped > 0) ElMessage.info(`已跳过 ${skipped} 个不可选任务`)
}

async function execute(): Promise<void> {
  if (selectedIds.value.length === 0) {
    ElMessage.warning('请先在左侧勾选要执行的任务')
    return
  }
  if (executing.value) return

  // 轮询可能发现已选任务被其他入口启动：跳过执行中的任务，避免重复执行
  const requestedIds = selectedIds.value.filter(taskId => !runningTaskIds.value.has(taskId))
  const skippedCount = selectedIds.value.length - requestedIds.length
  if (requestedIds.length === 0) {
    ElMessage.warning('所选任务均处于执行中，请等待当前执行结束')
    return
  }
  if (skippedCount > 0) {
    ElMessage.info(`已跳过 ${skippedCount} 个正在执行的任务`)
  }

  executing.value = true
  try {
    const res = await uploaderApi.batchCreateExecutions({
      task_ids: requestedIds,
      conflict_policy: conflictPolicy.value,
      concurrency: concurrency.value,
      retry_times: retryTimes.value,
      dry_run: dryRun.value
    })
    if (dryRun.value) {
      ElMessage.success(`已为 ${res.data.length} 个任务生成上传清单（试运行，不上传）`)
      clearSelection()
      await load()
      return
    }
    const targets: RealtimeTarget[] = res.data.map(item => ({
      executionId: item.id,
      taskId: item.task_id,
      taskName: item.task_name
    }))
    await router.push({ path: ROUTE_REALTIME, query: { execs: JSON.stringify(targets) } })
  } catch {
    /* 拦截器已提示 */
  } finally {
    executing.value = false
  }
}

async function handleCancel(execution: UploadExecution): Promise<void> {
  if (cancellingId.value !== null) return
  const ok = await confirmDanger({
    title: '取消执行',
    message: `确认取消任务「${execution.task_name}」的当前上传执行？已上传的文件会保留。`,
    confirmText: '取消执行',
    cancelText: '继续执行'
  })
  if (!ok) return
  cancellingId.value = execution.id
  try {
    await uploaderApi.cancelExecution(execution.id)
    ElMessage.success('已请求取消')
    await loadRunning()
  } catch {
    /* 拦截器已提示 */
  } finally {
    cancellingId.value = null
  }
}

function openRealtime(row: UploadExecution): void {
  const targets: RealtimeTarget[] = [{ executionId: row.id, taskId: row.task_id, taskName: row.task_name }]
  void router.push({ path: ROUTE_REALTIME, query: { execs: JSON.stringify(targets) } })
}

function goTasks(): void {
  void router.push(ROUTE_TASKS)
}

// 下拉只保留对话框内使用；「正在执行」面板 5s 轮询（页面隐藏时仍刷新）
const runningPoll = usePolling(() => loadRunning(true), {
  interval: POLL_INTERVAL_MS,
  visibleOnly: false
})

onMounted(async () => {
  await load()
  await applyPresetSelection()
  runningPoll.start()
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
            <span class="mono dim">已选 {{ selectedIds.length }}</span>
            <button class="btn btn--sm btn--ghost" type="button" @click="router.push(ROUTE_HISTORY)">
              <el-icon :size="14"><List /></el-icon>
              运行记录
            </button>
          </div>
        </div>

        <div class="panel-body">
          <div class="pick-search">
            <SearchInput v-model="keyword" placeholder="搜索任务名称 / 本地目录 / 远端目录" />
          </div>

          <div v-if="tasks.length === 0" class="pick-empty">
            还没有上传任务。<br />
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
                <span class="pt" :title="taskMeta(task)">{{ taskMeta(task) }}</span>
              </span>
              <span class="tail">
                <span v-if="runningTaskIds.has(task.id)" class="pill pill--running">
                  <i />
                  执行中
                </span>
              </span>
            </div>
          </div>

          <div v-if="tasks.length > 0" class="panel-foot exec-panel-foot">
            <span>可选 {{ selectableTasks.length }} 个 · 已选 {{ selectedIds.length }} 个</span>
            <button
              class="btn btn--text"
              type="button"
              :disabled="selectableTasks.length === 0 || executing"
              @click="toggleSelectAll"
            >
              <el-icon :size="14"><Check /></el-icon>
              {{ allSelectableSelected ? '取消全选' : '全选可选' }}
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
            <span class="lab">同名冲突</span>
            <div class="segmented is-block" role="group" aria-label="同名冲突策略">
              <button
                v-for="option in CONFLICT_OPTIONS"
                :key="option.value"
                type="button"
                :class="{ 'is-active': conflictPolicy === option.value }"
                :disabled="executing"
                @click="conflictPolicy = option.value"
              >
                {{ option.label }}
              </button>
            </div>
            <p class="param-hint">{{ conflictHint }}</p>
          </div>

          <div class="param-block">
            <span class="lab">并发上传</span>
            <input
              v-model.number="concurrency"
              class="input param-number"
              type="number"
              min="1"
              max="8"
              :disabled="executing"
            />
            <p class="param-hint">同时上传的文件数，过大可能触发云端限流。</p>
          </div>

          <div class="param-block">
            <span class="lab">失败重试</span>
            <input
              v-model.number="retryTimes"
              class="input param-number"
              type="number"
              min="0"
              max="10"
              :disabled="executing"
            />
            <p class="param-hint">单个文件上传失败后的重试次数。</p>
          </div>

          <div class="param-block">
            <span class="lab">试运行</span>
            <label class="switch">
              <input v-model="dryRun" type="checkbox" :disabled="executing" />
              <i />
              只生成上传清单，不实际上传
            </label>
          </div>

          <p class="param-note">
            <el-icon :size="14"><InfoFilled /></el-icon>
            创建执行记录后跳转运行详情页，日志连接成功后才开始逐个执行，确保完整记录本次执行日志。
          </p>
        </div>
      </aside>

      <!-- 右栏：已选任务 -->
      <section class="panel exec-panel exec-panel--selected">
        <div class="panel-head">
          <div class="panel-title">已选任务</div>
          <span class="mono dim">{{ selectedIds.length }}</span>
        </div>

        <div class="panel-body">
          <div v-if="selectedTasks.length === 0" class="pick-empty">在左侧勾选要上传的任务</div>
          <div v-else class="sel-list">
            <div v-for="(task, index) in selectedTasks" :key="task.id" class="sel-row">
              <span class="ord">{{ index + 1 }}</span>
              <span class="nm" :title="taskMeta(task)">{{ task.name }}</span>
              <button
                class="btn btn--icon btn--sm btn--ghost rm"
                type="button"
                :disabled="executing"
                aria-label="移除该任务"
                @click="removeSelected(task.id)"
              >
                <el-icon :size="13"><Close /></el-icon>
              </button>
            </div>
          </div>

          <div class="sel-summary">
            已选 <b>{{ selectedIds.length }}</b> 个任务
          </div>

          <div class="sel-actions">
            <button
              class="btn"
              type="button"
              :disabled="selectedIds.length === 0 || executing"
              @click="clearSelection"
            >
              清空
            </button>
            <button class="btn btn--primary" type="button" :disabled="!canStart || executing" @click="execute">
              <el-icon :size="15"><VideoPlay /></el-icon>
              {{ executing ? '正在创建执行记录…' : `执行 ${selectedIds.length} 个任务` }}
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- 正在执行：仅在存在运行中任务时出现，保留取消执行入口 -->
    <section v-if="running.length > 0" class="panel running-panel">
      <div class="panel-head">
        <div class="panel-title">
          正在执行
          <span class="panel-sub">{{ running.length }} 个任务运行中</span>
        </div>
        <button class="btn btn--sm btn--ghost" type="button" :disabled="runningLoading" @click="loadRunning()">
          <el-icon :size="14"><Refresh /></el-icon>
          刷新
        </button>
      </div>
      <div class="running-body">
        <div v-for="execution in running" :key="execution.id" class="run-row">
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
            <b>{{ countText(execution.file_success, execution.file_total) }}</b>
            文件
          </div>
          <div class="acts">
            <button class="btn btn--sm btn--ghost" type="button" @click="openRealtime(execution)">查看</button>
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

<style scoped lang="scss">
.param-number {
  width: 140px;
}

@media (max-width: 860px) {
  .param-number {
    width: 100%;
  }
}
</style>
