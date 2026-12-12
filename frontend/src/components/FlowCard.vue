<script setup lang="ts">
/**
 * 「今天」流水线卡：模块标识 + 状态点 → 标题 → 一句摘要 → 进度条 → 行动入口。
 * 视觉对齐设计原型 .flow-card（白底 / 1px 描边 / 16px 圆角 / 悬停抬升）。
 */
import { ArrowRight } from '@element-plus/icons-vue'

const props = withDefaults(
  defineProps<{
    moduleLabel: string
    headline: string
    summary: string
    actionText: string
    /** 0–100；null 表示没有可算的进度（不显示进度条）。 */
    progress?: number | null
    /** 用于状态色：running / success / fail / warning / neutral */
    tone?: 'running' | 'success' | 'fail' | 'warning' | 'neutral'
  }>(),
  { progress: null, tone: 'neutral' }
)

const emit = defineEmits<{ action: [] }>()

/** 状态点文案：与原型 flowTone 一致。 */
const TONE_LABEL: Record<string, string> = {
  running: '执行中',
  success: '上次成功',
  fail: '上次失败',
  warning: '需关注',
  neutral: '未运行'
}

/** 进度值取整，避免出现 33.333%。 */
const percent = () => Math.round(props.progress ?? 0)
</script>

<template>
  <button class="flow-card" type="button" @click="emit('action')">
    <span class="flow-top">
      <span class="flow-mod">
        <slot name="icon" />
        {{ moduleLabel }}
      </span>
      <span class="flow-tone" :class="`is-${tone}`">
        <i />
        {{ TONE_LABEL[tone] }}
      </span>
    </span>
    <span class="flow-title">{{ headline }}</span>
    <span class="flow-sum">{{ summary }}</span>
    <span v-if="progress !== null" class="flow-progress">
      <span class="bar"><i :style="{ width: `${percent()}%` }" /></span>
      <span class="pct">{{ percent() }}%</span>
    </span>
    <span class="flow-foot">
      <span>{{ actionText }}</span>
      <el-icon :size="14"><ArrowRight /></el-icon>
    </span>
  </button>
</template>

<style scoped lang="scss">
.flow-card {
  display: flex;
  flex-direction: column;
  gap: 11px;
  min-width: 0;
  padding: 18px 20px 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  background: var(--surface);
  box-shadow: var(--sh-1);
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.16s var(--ease),
    box-shadow 0.16s var(--ease),
    transform 0.16s var(--ease);
}

.flow-card:hover {
  border-color: var(--brand-line);
  box-shadow: var(--sh-2);
  transform: translateY(-1px);
}

.flow-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.flow-mod {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--t3);
  font-size: 12.5px;
}

.flow-mod .el-icon {
  color: var(--t4);
}

.flow-title {
  display: block;
  overflow: hidden;
  color: var(--t1);
  font-size: 17px;
  font-weight: 600;
  letter-spacing: -0.01em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.flow-sum {
  min-height: 42px;
  color: var(--t3);
  font-size: 12.5px;
  line-height: 1.7;
}

.flow-progress {
  display: flex;
  align-items: center;
  gap: 9px;
}

.flow-progress .bar {
  flex: 1;
  height: 5px;
}

.flow-progress .pct {
  color: var(--t4);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}

.flow-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  color: var(--brand);
  font-size: 12.5px;
}

.flow-tone {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--t3);
  font-size: 12px;
}

.flow-tone i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--t4);
}

.flow-tone.is-running {
  color: var(--brand);
}

.flow-tone.is-running i {
  background: var(--brand);
  box-shadow: 0 0 0 3px rgba(10, 89, 247, 0.14);
  animation: uv-pulse 1.6s infinite;
}

.flow-tone.is-success i {
  background: var(--success);
}

.flow-tone.is-fail i {
  background: var(--danger);
}

.flow-tone.is-warning i {
  background: var(--warning);
}

@media (prefers-reduced-motion: reduce) {
  .flow-card:hover {
    transform: none;
  }
}
</style>
