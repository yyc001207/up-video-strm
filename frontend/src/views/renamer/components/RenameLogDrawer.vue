<script setup lang="ts">
/**
 * 操作日志抽屉内容：工具栏（打开日志文件夹 / 刷新）与日志列表，挂载时自动加载。
 */
import { onMounted, ref } from 'vue'
import { FolderOpened, Refresh } from '@element-plus/icons-vue'
import { renamerApi } from '@/api/renamer'
import { useLogDir } from '@/composables/useLogDir'
import type { RenameLogEntry } from '@/types/renamer'

const logsLoading = ref(false)
const logs = ref<RenameLogEntry[]>([])
const { open: openLogFolder } = useLogDir('rename')

async function loadLogs(): Promise<void> {
  logsLoading.value = true
  try {
    const res = await renamerApi.logs(200)
    logs.value = res.data.logs
  } catch {
    /* 失败提示由请求拦截器统一处理 */
  } finally {
    logsLoading.value = false
  }
}

onMounted(() => {
  void loadLogs()
})
</script>

<template>
  <div class="ren-log-toolbar">
    <button class="btn btn--sm" type="button" @click="openLogFolder">
      <el-icon :size="14"><FolderOpened /></el-icon>
      打开日志文件夹
    </button>
    <button class="btn btn--sm" type="button" :disabled="logsLoading" @click="loadLogs">
      <el-icon :size="14"><Refresh /></el-icon>
      刷新
    </button>
  </div>
  <div v-if="!logs.length && !logsLoading" class="empty">
    <p>暂无操作日志</p>
  </div>
  <div v-for="(entry, index) in logs" :key="index" class="ren-log-item" :class="`lv-${entry.level}`">
    <div class="h">
      <span>{{ entry.ts }}</span>
      <span class="lv">{{ entry.level }}</span>
    </div>
    <div class="m">{{ entry.message }}</div>
  </div>
</template>

<style scoped lang="scss">
.ren-log-toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 6px;
}

.ren-log-item {
  padding: 10px 0;
  border-top: 1px solid var(--line);
}

.ren-log-item:first-of-type {
  border-top: 0;
}

.ren-log-item .h {
  display: flex;
  justify-content: space-between;
  color: var(--t4);
  font: 11px/1.6 var(--mono);
}

.ren-log-item .m {
  margin-top: 3px;
  color: var(--t2);
  font-size: 12.5px;
  line-height: 1.6;
}

.ren-log-item.lv-warn .h .lv {
  color: var(--warning);
}

.ren-log-item.lv-error .m {
  color: var(--danger);
}
</style>
