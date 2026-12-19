<script setup lang="ts">
/**
 * 批量重命名进度弹框内容：进度条与计数，停止后续批次由弹框底部按钮控制。
 */
import { computed } from 'vue'

interface RenameProgressState {
  done: number
  total: number
  renamed: number
  skipped: number
  failed: number
}

const props = defineProps<{ progress: RenameProgressState }>()

const percent = computed(() =>
  props.progress.total ? Math.round((props.progress.done / props.progress.total) * 100) : 0,
)
</script>

<template>
  <div class="ren-progress-box">
    <div class="progress-line">
      <span class="bar">
        <i :style="{ width: `${percent}%` }" />
      </span>
      <span class="pct">{{ percent }}%</span>
    </div>
    <div class="ren-progress-meta">
      已处理 {{ progress.done }} / {{ progress.total }} · 成功 {{ progress.renamed }} · 跳过
      {{ progress.skipped }} · 失败 {{ progress.failed }}
    </div>
  </div>
</template>

<style scoped lang="scss">
.ren-progress-box {
  padding: 4px 0;
}

.ren-progress-meta {
  margin-top: 12px;
  color: var(--t3);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}
</style>
