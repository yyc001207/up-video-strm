<script setup lang="ts">
/**
 * 云盘上传执行明细抽屉内容：执行摘要 + 文件粒度明细表格与分页。
 * 挂载后按执行 id 拉取第一页文件记录，翻页由组件内部维护。
 */
import { onMounted, ref } from 'vue'
import { vLoading } from 'element-plus'
import { uploaderApi } from '@/api/uploader'
import EmptyState from '@/components/EmptyState.vue'
import StatusPill from '@/components/StatusPill.vue'
import { formatDateTime } from '@/utils/date'
import { uploadProgress } from '@/utils/execution'
import { durationText, triggerText } from '@/utils/format'
import { UPLOAD_RECORD_STATUS_LABELS } from '@/utils/status'
import type { UploadConflictPolicy, UploadExecution, UploadFileRecord } from '@/types/uploader'

const props = defineProps<{ execution: UploadExecution }>()

const CONFLICT_LABELS: Record<UploadConflictPolicy, string> = {
  skip: '跳过',
  overwrite: '覆盖',
  suffix: '追加后缀'
}

const RECORD_PAGE_SIZE = 20

const loading = ref(true)
const records = ref<UploadFileRecord[]>([])
const total = ref(0)
const page = ref(1)

function conflictText(policy: string): string {
  return CONFLICT_LABELS[policy as UploadConflictPolicy] ?? policy
}

async function loadRecords(): Promise<void> {
  loading.value = true
  try {
    const res = await uploaderApi.listFileRecords(props.execution.id, page.value, RECORD_PAGE_SIZE)
    records.value = res.data.list
    total.value = (res as unknown as { total?: number }).total ?? 0
  } catch {
    /* 错误提示由请求拦截器统一处理 */
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadRecords()
})
</script>

<template>
  <div v-loading="loading" class="records-body">
    <div class="exec-detail records-summary">
      <div class="detail-hero">
        <div>
          <h2>
            {{ execution.task_name }}
            <span class="sub-meta">执行结果</span>
            <StatusPill :status="execution.status" :breathe="false" />
          </h2>
          <div class="path">
            #{{ execution.id }} · {{ execution.local_dir || '—' }} →
            {{ execution.remote_dir || '—' }}
          </div>
        </div>
        <div class="acts">
          <span class="chip chip--sm">{{ conflictText(execution.conflict_policy) }}</span>
        </div>
      </div>

      <div class="stat-grid">
        <div>
          <span class="k">文件成功</span>
          <span class="v">
            {{ execution.file_success }}<small>/{{ execution.file_total }}</small>
          </span>
        </div>
        <div>
          <span class="k">跳过 / 失败</span>
          <span class="v">
            {{ execution.file_skipped }}<small>/{{ execution.file_failed }}</small>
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
        <span class="bar"><i :style="{ width: `${uploadProgress(execution) ?? 0}%` }" /></span>
        <span class="pct">{{ uploadProgress(execution) ?? 0 }}%</span>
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
          <dt>执行参数</dt>
          <dd>
            冲突策略 {{ conflictText(execution.conflict_policy) }} · 并发
            {{ execution.concurrency }} · 重试 {{ execution.retry_times }} 次
            <span v-if="execution.dry_run" class="chip chip--sm chip--accent">试运行</span>
          </dd>
        </div>
        <div class="kv">
          <dt>日志文件</dt>
          <dd class="kv-mono">{{ execution.log_path || 'upload_logs/' }}</dd>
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

    <el-table :data="records" row-key="id" class="records-table">
      <el-table-column label="本地文件" min-width="200" show-overflow-tooltip>
        <template #default="{ row }"><span class="cell-path">{{ row.local_path }}</span></template>
      </el-table-column>
      <el-table-column label="相对目录" width="130" show-overflow-tooltip>
        <template #default="{ row }"><span class="cell-path">{{ row.relative_dir || '/' }}</span></template>
      </el-table-column>
      <el-table-column label="远端名称" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">{{ row.remote_name }}</template>
      </el-table-column>
      <el-table-column label="远端路径" min-width="220" show-overflow-tooltip>
        <template #default="{ row }"><span class="cell-path">{{ row.remote_path || '—' }}</span></template>
      </el-table-column>
      <el-table-column label="大小" width="100" align="right">
        <template #default="{ row }">
          <span class="num-cell">{{ (row.size / 1024 / 1024).toFixed(2) }} MB</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">{{ UPLOAD_RECORD_STATUS_LABELS[row.status] ?? row.status }}</template>
      </el-table-column>
      <el-table-column label="原因" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">{{ row.reason || '—' }}</template>
      </el-table-column>
      <template #empty>
        <EmptyState title="暂无文件明细" compact />
      </template>
    </el-table>
    <div class="records-pager">
      <el-pagination
        v-model:current-page="page"
        :total="total"
        :page-size="RECORD_PAGE_SIZE"
        layout="total, prev, pager, next"
        @current-change="loadRecords"
      />
    </div>
  </div>
</template>

<style scoped lang="scss">
.records-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  overflow-y: auto;
}

.records-summary {
  flex: none;
}

.records-pager {
  display: flex;
  justify-content: flex-end;
}
</style>
