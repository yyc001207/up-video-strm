<script setup lang="ts">
/**
 * 今天：一屏看清「生成 → 上传 → 追更」三件事。
 * 视觉对齐设计原型 .today-page：日期 + 大标题 + 三张流水线卡 + 「需要你处理 / 最近活动」两块面板。
 * 数据全部来自现有只读接口（5 个并行请求），任一块失败只降级该块，不编造内容。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Cpu, Film, MagicStick, Sunny } from '@element-plus/icons-vue'

import FlowCard from '@/components/FlowCard.vue'
import StatusPill from '@/components/StatusPill.vue'

import { openlistApi } from '@/api/openlist'
import { uploaderApi } from '@/api/uploader'
import { automationApi, automationRunApi } from '@/api/automation'
import type { OpenListExecution, OpenListTask } from '@/types/openlist'
import type { UploadExecution } from '@/types/uploader'
import type { AutomationActiveTask, AutomationTask } from '@/types/automation'
import { beijingMillis, formatRelativeTime } from '@/utils/date'
import { scheduleProgress, uploadProgress } from '@/utils/execution'
import { useRunningStore } from '@/stores/running'

const router = useRouter()
const running = useRunningStore()

const loading = ref(true)
const scheduleTasks = ref<OpenListTask[]>([])
const scheduleExecs = ref<OpenListExecution[]>([])
const uploadExecs = ref<UploadExecution[]>([])
const automationTasks = ref<AutomationTask[]>([])
const automationActive = ref<AutomationActiveTask[]>([])

const WEEK_CN = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

/** 今天日期：「12 月 12 日 · 星期六」。 */
const todayText = computed(() => {
  const now = new Date()
  return `${now.getMonth() + 1} 月 ${now.getDate()} 日 · ${WEEK_CN[now.getDay()]}`
})

const lastSchedule = computed(() => scheduleExecs.value[0] ?? null)
const lastUpload = computed(() => uploadExecs.value[0] ?? null)

const scheduleRunning = computed(() => running.scheduleCount)
const uploadRunning = computed(() => running.uploadCount)
const automationRunning = computed(() => automationActive.value.length)
const totalRunning = computed(() => scheduleRunning.value + uploadRunning.value + automationRunning.value)

const overview = computed(() =>
  totalRunning.value > 0 ? `${totalRunning.value} 个任务正在执行` : '当前没有正在执行的链路'
)

/** 三张流水线卡的文案与状态。 */
const scheduleCard = computed(() => ({
  headline: scheduleRunning.value > 0 ? `${scheduleRunning.value} 个任务正在生成` : '生成链路空闲',
  summary: lastSchedule.value
    ? `上次 ${formatRelativeTime(lastSchedule.value.started_time ?? lastSchedule.value.created_time)} · ${lastSchedule.value.video_success_count}/${lastSchedule.value.video_total_count} 个视频`
    : '还没有运行记录，可以先建一个任务试试。',
  tone: (scheduleRunning.value > 0
    ? 'running'
    : lastSchedule.value?.status === 'fail'
      ? 'fail'
      : lastSchedule.value
        ? 'success'
        : 'neutral') as 'running' | 'success' | 'fail' | 'warning' | 'neutral',
  progress: lastSchedule.value ? scheduleProgress(lastSchedule.value) : null
}))

const uploadCard = computed(() => ({
  headline: uploadRunning.value > 0 ? `${uploadRunning.value} 个任务正在上传` : '上传链路空闲',
  summary: lastUpload.value
    ? `上次 ${formatRelativeTime(lastUpload.value.started_time ?? lastUpload.value.created_time)} · 成功 ${lastUpload.value.file_success} / 共 ${lastUpload.value.file_total} 个文件`
    : '还没有上传记录，先把要追的剧集放进来。',
  tone: (uploadRunning.value > 0
    ? 'running'
    : lastUpload.value?.status === 'fail'
      ? 'fail'
      : lastUpload.value
        ? 'success'
        : 'neutral') as 'running' | 'success' | 'fail' | 'warning' | 'neutral',
  progress: lastUpload.value ? uploadProgress(lastUpload.value) : null
}))

const automationCard = computed(() => ({
  headline:
    automationTasks.value.length > 0
      ? `已配置 ${automationTasks.value.length} 个追更任务`
      : '还没有自动追更任务',
  summary:
    automationRunning.value > 0
      ? `${automationRunning.value} 个轮次进行中，追更会按轮次自动串起生成与上传。`
      : '把「生成」和「上传」串起来后，追更会自己按轮次跑。',
  tone: (automationRunning.value > 0 ? 'running' : 'neutral') as
    | 'running'
    | 'success'
    | 'fail'
    | 'warning'
    | 'neutral',
  progress: null
}))

interface AttentionItem {
  key: string
  title: string
  reason: string
  path: string
  tone: 'fail' | 'warn'
}

const attention = computed<AttentionItem[]>(() => {
  const items: AttentionItem[] = []
  for (const task of scheduleTasks.value) {
    if (task.last_execution?.status === 'fail') {
      items.push({
        key: `schedule-${task.id}`,
        title: task.name,
        reason: task.last_execution.error_message || '上次生成失败，去运行记录看原因',
        path: '/schedule/history',
        tone: 'fail'
      })
    }
  }
  if (lastUpload.value?.status === 'fail') {
    items.push({
      key: `upload-${lastUpload.value.id}`,
      title: lastUpload.value.task_name,
      reason: lastUpload.value.error_message || '上次上传失败，去运行记录看原因',
      path: '/upload/history',
      tone: 'fail'
    })
  }
  for (const task of automationTasks.value) {
    if (task.consecutive_failures >= 3) {
      items.push({
        key: `automation-fail-${task.id}`,
        title: task.name,
        reason: `连续失败 ${task.consecutive_failures} 次，已暂停自动执行`,
        path: '/automation/history',
        tone: 'warn'
      })
    }
  }
  return items.slice(0, 3)
})

interface ActivityItem {
  key: string
  /** 副行：「模块 · 完成数 / 总数 个视频（文件）」。 */
  meta: string
  name: string
  status: 'running' | 'success' | 'fail' | 'cancelled'
  time: string | null
  path: string
}

const activity = computed<ActivityItem[]>(() => {
  const merged: ActivityItem[] = [
    ...scheduleExecs.value.map(exec => ({
      key: `schedule-${exec.id}`,
      meta: `STRM 生成 · ${exec.video_success_count}/${exec.video_total_count} 个视频`,
      name: exec.task_name,
      status: exec.status,
      time: exec.started_time ?? exec.created_time,
      path: '/schedule/realtime'
    })),
    ...uploadExecs.value.map(exec => ({
      key: `upload-${exec.id}`,
      meta: `云盘上传 · ${exec.file_success}/${exec.file_total} 个文件`,
      name: exec.task_name,
      status: exec.status,
      time: exec.started_time ?? exec.created_time,
      path: '/upload/realtime'
    }))
  ]
  return merged
    .filter(item => item.time)
    .sort((a, b) => (beijingMillis(b.time) ?? 0) - (beijingMillis(a.time) ?? 0))
    .slice(0, 5)
})

const isEmpty = computed(
  () =>
    !loading.value &&
    scheduleTasks.value.length === 0 &&
    scheduleExecs.value.length === 0 &&
    uploadExecs.value.length === 0 &&
    automationTasks.value.length === 0
)

async function load(): Promise<void> {
  loading.value = true
  const results = await Promise.allSettled([
    openlistApi.listTasks(),
    openlistApi.listExecutions({ page: 1, pageSize: 20 }, { silent: true }),
    uploaderApi.listExecutions({ page: 1, pageSize: 20 }, { silent: true }),
    automationApi.listTasks({ page: 1, page_size: 20 }),
    automationRunApi.active()
  ])
  const [tasksResult, scheduleResult, uploadResult, automationResult, activeResult] = results
  if (tasksResult.status === 'fulfilled') scheduleTasks.value = tasksResult.value.data.list
  if (scheduleResult.status === 'fulfilled') scheduleExecs.value = scheduleResult.value.data.list
  if (uploadResult.status === 'fulfilled') uploadExecs.value = uploadResult.value.data.list
  if (automationResult.status === 'fulfilled') automationTasks.value = automationResult.value.data
  if (activeResult.status === 'fulfilled') automationActive.value = activeResult.value.data
  loading.value = false
}

function go(path: string): void {
  router.push(path)
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="page today-page">
    <div class="today-head">
      <span class="today-date">
        <el-icon :size="14"><Sunny /></el-icon>
        {{ todayText }}
      </span>
      <h1 class="today-title">今天</h1>
      <p class="today-intro">
        {{ overview }}
        <span class="dim today-intro__hint">生成 → 上传 → 追更，一屏看清。</span>
      </p>
    </div>

    <div class="flow-grid">
      <FlowCard
        module-label="STRM 生成"
        :headline="scheduleCard.headline"
        :summary="scheduleCard.summary"
        action-text="去看生成任务"
        :progress="scheduleCard.progress"
        :tone="scheduleCard.tone"
        @action="go('/schedule/tasks')"
      >
        <template #icon>
          <el-icon :size="15"><Film /></el-icon>
        </template>
      </FlowCard>
      <FlowCard
        module-label="云盘上传"
        :headline="uploadCard.headline"
        :summary="uploadCard.summary"
        action-text="去看上传任务"
        :progress="uploadCard.progress"
        :tone="uploadCard.tone"
        @action="go('/upload/tasks')"
      >
        <template #icon>
          <el-icon :size="15"><Cpu /></el-icon>
        </template>
      </FlowCard>
      <FlowCard
        module-label="自动追更"
        :headline="automationCard.headline"
        :summary="automationCard.summary"
        action-text="去看追更配置"
        :progress="automationCard.progress"
        :tone="automationCard.tone"
        @action="go('/automation/tasks')"
      >
        <template #icon>
          <el-icon :size="15"><MagicStick /></el-icon>
        </template>
      </FlowCard>
    </div>

    <section v-if="isEmpty" class="panel">
      <div class="empty today-empty">
        <div class="ico">
          <el-icon :size="24"><Sunny /></el-icon>
        </div>
        <h4>先从连接开始</h4>
        <p>三步就能跑起来：连接 OpenList 与云盘 → 新建一个任务 → 点击开始执行。这里会变成你的每日总览。</p>
        <div class="acts">
          <button class="btn btn--sm btn--primary" type="button" @click="go('/config')">
            去连接与格式
          </button>
          <button class="btn btn--sm" type="button" @click="go('/schedule/tasks')">新建任务</button>
        </div>
      </div>
    </section>

    <div v-else class="today-grid">
      <section class="panel today-block">
        <div class="panel-head">
          <div class="panel-title">需要你处理</div>
          <span class="panel-sub">最多 3 条</span>
        </div>
        <div class="today-block-body">
          <template v-if="attention.length">
            <div v-for="item in attention" :key="item.key" class="today-row">
              <span class="att-dot" :class="{ 'is-warn': item.tone === 'warn' }" />
              <div class="main">
                <span class="t" :title="item.title">{{ item.title }}</span>
                <span class="d" :title="item.reason">{{ item.reason }}</span>
              </div>
              <button class="btn btn--text" type="button" @click="go(item.path)">
                去处理
                <el-icon :size="14"><ArrowRight /></el-icon>
              </button>
            </div>
          </template>
          <div v-else class="today-empty">
            <b>没有需要处理的事</b>
            最近一次执行都正常。
          </div>
        </div>
      </section>

      <section class="panel today-block">
        <div class="panel-head">
          <div class="panel-title">最近活动</div>
          <span class="panel-sub">最近 5 条</span>
        </div>
        <div class="today-block-body">
          <template v-if="activity.length">
            <div v-for="item in activity" :key="item.key" class="today-row">
              <StatusPill :status="item.status" :breathe="false" />
              <div class="main">
                <span class="t" :title="item.name">{{ item.name }}</span>
                <span class="d">{{ item.meta }}</span>
              </div>
              <span class="meta">{{ formatRelativeTime(item.time) }}</span>
              <button class="btn btn--text" type="button" @click="go(item.path)">看详情</button>
            </div>
          </template>
          <div v-else class="today-empty">
            <b>还没有运行记录</b>
            点任意模块的「开始执行」后，这里会出现最近的活动。
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped lang="scss">
.today-page {
  max-width: none;
  padding: 20px 24px 28px;
}

.today-head {
  flex: none;
  margin-bottom: 18px;
}

.today-date {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--t4);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.today-title {
  margin-top: 8px;
  color: var(--t1);
  font-size: 26px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.today-intro {
  margin-top: 7px;
  color: var(--t3);
  font-size: 13px;
  line-height: 1.7;
}

.today-intro__hint {
  margin-left: 8px;
}

.flow-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.today-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.12fr);
  gap: 16px;
  align-items: start;
}

.today-block {
  display: flex;
  flex-direction: column;
}

.today-block .panel-head {
  padding: 14px 18px;
}

.today-block-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.today-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 18px;
  border-top: 1px solid var(--line);
  transition: background 0.14s var(--ease);
}

.today-row:first-child {
  border-top: 0;
}

.today-row:hover {
  background: var(--hover);
}

.today-row .main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.today-row .t {
  overflow: hidden;
  color: var(--t1);
  font-size: 13px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.today-row .d {
  overflow: hidden;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.today-row .meta {
  flex: none;
  color: var(--t4);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.att-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--danger);
  box-shadow: 0 0 0 3px rgba(217, 58, 43, 0.1);
}

.att-dot.is-warn {
  background: #d99a1f;
  box-shadow: 0 0 0 3px rgba(217, 154, 31, 0.12);
}

.today-empty {
  padding: 34px 18px;
  color: var(--t4);
  font-size: 12.5px;
  line-height: 1.8;
  text-align: center;
}

.today-empty b {
  display: block;
  margin-bottom: 3px;
  color: var(--t2);
  font-size: 13px;
  font-weight: 500;
}

// 空态：与原型一致，去掉 .empty 默认的上下大留白
.today-empty.empty {
  padding: 64px 24px;
}

@media (max-width: 1280px) {
  .today-page {
    padding: 18px 18px 24px;
  }

  .flow-grid,
  .today-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 700px) {
  .flow-grid {
    gap: 12px;
  }

  .today-row {
    flex-wrap: wrap;
  }
}
</style>
