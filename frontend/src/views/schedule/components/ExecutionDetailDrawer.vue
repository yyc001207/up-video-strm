<script setup lang="ts">
/**
 * STRM 执行明细抽屉内容：参数快照、统计、进度与键值（日志在「日志」抽屉里）。
 */
import StatusPill from '@/components/StatusPill.vue'
import { formatDateTime } from '@/utils/date'
import { durationText, triggerText } from '@/utils/format'
import { joinOutputRoot } from '@/utils/openlistPath'
import type { OpenListExecution } from '@/types/openlist'

const props = defineProps<{
  execution: OpenListExecution
  outputRoot?: string
}>()

/** 执行模式文案：仅 strm / 全量 / 增量。 */
function modeText(execution: OpenListExecution): string {
  if (execution.strm_only) return '仅 strm'
  return execution.is_force ? '全量' : '增量'
}

/** 视频进度百分比。 */
function execPercent(execution: OpenListExecution): number {
  if (!execution.video_total_count) return 0
  return Math.round((execution.video_success_count / execution.video_total_count) * 100)
}

const outputDir = () => joinOutputRoot(props.outputRoot, props.execution.output_dir)
</script>

<template>
  <div class="exec-detail">
    <div class="detail-hero">
      <div>
        <h2>
          {{ execution.task_name }}
          <span class="sub-meta">执行结果</span>
          <StatusPill :status="execution.status" :breathe="false" />
        </h2>
        <div class="path">#{{ execution.id }} · {{ execution.process_path || '—' }}</div>
      </div>
      <div class="acts">
        <span class="chip chip--sm">{{ modeText(execution) }}</span>
      </div>
    </div>

    <div class="stat-grid">
      <div>
        <span class="k">视频成功</span>
        <span class="v">
          {{ execution.video_success_count }}<small>/{{ execution.video_total_count }}</small>
        </span>
      </div>
      <div>
        <span class="k">字幕成功</span>
        <span class="v">
          {{ execution.subtitle_success_count }}<small>/{{ execution.subtitle_total_count }}</small>
        </span>
      </div>
      <div>
        <span class="k">用时</span>
        <span class="v v--text">
          {{ execution.status === 'running' ? '进行中' : durationText(execution.duration_seconds) }}
        </span>
      </div>
    </div>

    <div v-if="execution.status === 'running' || execution.status === 'success'" class="progress-line">
      <span class="bar"><i :style="{ width: `${execPercent(execution)}%` }" /></span>
      <span class="pct">{{ execPercent(execution) }}%</span>
    </div>

    <dl class="kv-list">
      <div class="kv">
        <dt>开始 / 结束</dt>
        <dd class="kv-mono">
          {{ formatDateTime(execution.started_time) }} →
          {{ execution.finished_time ? formatDateTime(execution.finished_time) : '进行中' }}
        </dd>
      </div>
      <div class="kv">
        <dt>触发来源</dt>
        <dd>{{ triggerText(execution) }}</dd>
      </div>
      <div class="kv">
        <dt>执行模式</dt>
        <dd>{{ modeText(execution) }}</dd>
      </div>
      <div class="kv">
        <dt>处理路径</dt>
        <dd class="kv-mono">{{ execution.process_path || '—' }}</dd>
      </div>
      <div class="kv">
        <dt>输出目录</dt>
        <dd class="kv-mono">{{ outputDir() }}</dd>
      </div>
      <div class="kv">
        <dt>日志文件</dt>
        <dd class="kv-mono">{{ execution.log_path || 'openlist_logs/' }}</dd>
      </div>
      <div v-if="execution.error_code" class="kv">
        <dt>错误码</dt>
        <dd>
          <span class="err-code">{{ execution.error_code }}</span>
          <div v-if="execution.error_message" class="hint err-hint">
            {{ execution.error_message }}
          </div>
        </dd>
      </div>
    </dl>
  </div>
</template>
