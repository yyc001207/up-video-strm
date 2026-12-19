<script setup lang="ts">
/** 状态胶囊：柔和底 + 同色文字 + 6px 圆点，高 24、圆角 999（对齐原型 .pill）。 */
import { computed } from 'vue'

export type PillStatus =
  | 'running'
  | 'queued'
  | 'success'
  | 'fail'
  | 'cancelled'
  | 'never'
  | 'pending'

const props = withDefaults(
  defineProps<{
    /** 状态值：内置取值提供文案与配色映射，后端返回的其他字符串按未命中处理 */
    status: PillStatus | (string & {})
    /** 「待处理 N」中的数量；为 0 时只显示「待处理」以外的固定文案会被忽略。 */
    count?: number
    /** 运行中/排队中的圆点是否呼吸（默认开启）。 */
    breathe?: boolean
  }>(),
  { count: undefined, breathe: true }
)

const LABELS: Record<string, string> = {
  running: '运行中',
  queued: '排队中',
  success: '成功',
  fail: '失败',
  cancelled: '已取消',
  never: '还没跑过',
  pending: '待处理'
}

/** 状态 → 胶囊配色（原型 .pill--* 的语义映射）。 */
const TONE: Record<string, string> = {
  running: 'running',
  queued: 'cancelled',
  success: 'success',
  fail: 'fail',
  cancelled: 'cancelled',
  never: 'idle',
  pending: 'warn'
}

const label = computed(() => {
  if (props.status === 'pending' && typeof props.count === 'number') {
    return `${LABELS.pending} ${props.count}`
  }
  return LABELS[props.status]
})

const tone = computed(() => TONE[props.status])
const breathing = computed(() => props.breathe && props.status === 'running')
</script>

<template>
  <span class="pill" :class="[`pill--${tone}`, { 'is-breathing': breathing }]">
    <i />
    <span>{{ label }}</span>
  </span>
</template>

<style scoped lang="scss">
.pill.is-breathing i {
  animation: uv-pulse 1.6s infinite;
}
</style>
