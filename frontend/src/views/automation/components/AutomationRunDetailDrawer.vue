<script setup lang="ts">
/**
 * 自动追更执行明细抽屉内容：先展示列表行快照，挂载后补齐轮次详情。
 */
import { onMounted, ref } from 'vue'
import { vLoading } from 'element-plus'
import { automationRunApi } from '@/api/automation'
import {
  AUTOMATION_RUN_STATUS_LABELS,
  PHASE_LABELS_HISTORY
} from '@/utils/status'
import type {
  AutomationExecutionBrief,
  AutomationRun,
  AutomationRunStatus
} from '@/types/automation'

const props = defineProps<{ run: AutomationRun }>()

const STATUS_TONE: Record<AutomationRunStatus, string> = {
  running: 'pill--running',
  success: 'pill--success',
  partial: 'pill--warn',
  fail: 'pill--fail',
  cancelled: 'pill--cancelled'
}

function statusText(status: string): string {
  return AUTOMATION_RUN_STATUS_LABELS[status as AutomationRunStatus] ?? status
}

function statusTone(status: string): string {
  return STATUS_TONE[status as AutomationRunStatus] ?? 'pill--idle'
}

function phaseText(phase: string): string {
  return PHASE_LABELS_HISTORY[phase] ?? phase
}

/** 执行摘要：成功/跳过/失败 展示文本。 */
function briefText(brief: AutomationExecutionBrief | null): string {
  if (!brief) return '—'
  return `#${brief.id} · ${statusText(brief.status)}`
}

const loading = ref(true)
const detail = ref<AutomationRun>(props.run)

onMounted(async () => {
  try {
    const res = await automationRunApi.getRun(props.run.id)
    if (res.data) detail.value = res.data
  } catch {
    /* 错误提示由请求拦截器统一处理 */
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-loading="loading" class="exec-detail">
    <div class="detail-hero">
      <div>
        <h2>
          {{ detail.task_name }}
          <span class="sub-meta">执行结果</span>
          <span class="pill" :class="statusTone(detail.status)"><i />{{ statusText(detail.status) }}</span>
        </h2>
        <div class="path">#{{ detail.id }} · 第 {{ detail.round_no }} 轮 · {{ phaseText(detail.phase) }}</div>
      </div>
      <div class="acts">
        <span class="chip chip--sm">{{ phaseText(detail.phase) }}</span>
      </div>
    </div>

    <div class="stat-grid">
      <div>
        <span class="k">新增文件</span>
        <span class="v">{{ detail.new_file_count }}</span>
      </div>
      <div>
        <span class="k">跳过文件</span>
        <span class="v">{{ detail.skipped_file_count }}</span>
      </div>
      <div>
        <span class="k">空闲等待</span>
        <span class="v v--text">{{ detail.idle_wait_seconds }} 秒</span>
      </div>
    </div>

    <dl class="kv-list">
      <div class="kv">
        <dt>开始 / 结束</dt>
        <dd class="kv-mono">{{ detail.started_time ?? '—' }} → {{ detail.finished_time ?? '—' }}</dd>
      </div>
      <div class="kv">
        <dt>上传执行</dt>
        <dd>
          <template v-if="detail.upload">
            <span class="mono">{{ briefText(detail.upload) }}</span>
            <span v-if="detail.upload.error_code" class="err-code">{{ detail.upload.error_code }}</span>
            <div class="hint kv-mono">
              {{ detail.upload.started_time ?? '—' }} → {{ detail.upload.finished_time ?? '—' }}
            </div>
          </template>
          <span v-else class="dim">—</span>
        </dd>
      </div>
      <div class="kv">
        <dt>STRM 执行</dt>
        <dd>
          <template v-if="detail.openlist">
            <span class="mono">{{ briefText(detail.openlist) }}</span>
            <span v-if="detail.openlist.error_code" class="err-code">{{ detail.openlist.error_code }}</span>
            <div class="hint kv-mono">
              {{ detail.openlist.started_time ?? '—' }} → {{ detail.openlist.finished_time ?? '—' }}
            </div>
          </template>
          <span v-else class="dim">—</span>
        </dd>
      </div>
      <div v-if="detail.error_code" class="kv">
        <dt>错误码</dt>
        <dd>
          <span class="err-code">{{ detail.error_code }}</span>
          <div v-if="detail.error_message" class="hint err-hint">{{ detail.error_message }}</div>
        </dd>
      </div>
      <div class="kv">
        <dt>日志文件</dt>
        <dd class="kv-mono">{{ detail.log_path || 'automation_logs/' }}</dd>
      </div>
    </dl>
  </div>
</template>
