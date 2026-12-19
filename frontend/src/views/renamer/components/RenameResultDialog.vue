<script setup lang="ts">
/**
 * 重命名结果弹框内容：成功 / 跳过 / 失败汇总与问题文件明细表。
 */
import { computed } from 'vue'
import type { RenameFileResult, RenameResultStatus } from '@/types/renamer'

const props = defineProps<{ results: RenameFileResult[] }>()

const resultSummary = computed(() => {
  const groups = { renamed: 0, skipped: 0, failed: 0 }
  for (const item of props.results) groups[item.status] += 1
  return groups
})

const problemResults = computed(() => props.results.filter(item => item.status !== 'renamed'))

function statusText(status: RenameResultStatus): string {
  if (status === 'renamed') return '已重命名'
  if (status === 'skipped') return '已跳过'
  return '失败'
}
</script>

<template>
  <div class="ren-result-sum">
    <span>成功 <b class="is-ok">{{ resultSummary.renamed }}</b></span>
    <span>跳过 <b>{{ resultSummary.skipped }}</b></span>
    <span>失败 <b class="is-fail">{{ resultSummary.failed }}</b></span>
  </div>
  <div v-if="problemResults.length" class="tbl ren-result-tbl">
    <div class="tbl-head">
      <div class="cell">原文件名</div>
      <div class="cell">目标文件名</div>
      <div class="cell">状态</div>
      <div class="cell">原因</div>
    </div>
    <div v-for="(row, index) in problemResults" :key="index" class="trow">
      <div class="cell mono">{{ row.name }}</div>
      <div class="cell mono">{{ row.new_name }}</div>
      <div class="cell">
        <span class="ren-chip" :class="row.status === 'skipped' ? 'is-muted' : 'is-danger'">
          {{ statusText(row.status) }}
        </span>
      </div>
      <div class="cell dim">{{ row.reason || row.note || '—' }}</div>
    </div>
  </div>
  <div v-else class="ren-result-sum is-all-ok">全部文件已按目标名称重命名完成。</div>
</template>

<style scoped lang="scss">
.ren-result-sum {
  display: flex;
  gap: 16px;
  padding: 2px 0 14px;
  color: var(--t3);
  font-size: 13px;
}

.ren-result-sum b {
  font-size: 17px;
  font-weight: 600;
}

.ren-result-sum b.is-ok {
  color: var(--success);
}

.ren-result-sum b.is-fail {
  color: var(--danger);
}

.ren-result-sum.is-all-ok {
  padding: 4px 0 12px;
  color: var(--success);
}

.ren-result-tbl {
  --cols: minmax(140px, 1fr) minmax(130px, 1fr) 84px minmax(120px, 1fr);

  overflow: hidden;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
}

.ren-result-tbl .tbl-head,
.ren-result-tbl .trow {
  padding: 0 12px;
}

.ren-result-tbl .cell {
  overflow: hidden;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ren-result-tbl .trow {
  cursor: default;
}

.ren-chip {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 6px;
  font-size: 11.5px;
  white-space: nowrap;
  background: var(--surface-3);
  color: var(--t3);
}

.ren-chip.is-brand {
  background: var(--brand-soft);
  color: var(--brand);
}

.ren-chip.is-success {
  background: var(--success-bg);
  color: var(--success);
}

.ren-chip.is-warn {
  background: var(--warning-bg);
  color: var(--warning);
}

.ren-chip.is-danger {
  background: var(--danger-bg);
  color: var(--danger);
}

.ren-chip.is-muted {
  background: var(--surface-3);
  color: var(--t3);
}

@media (max-width: 700px) {
  .tbl.ren-result-tbl {
    --cols: minmax(110px, 1fr) 116px 74px minmax(96px, 1fr);

    min-width: 500px;
  }
}
</style>
