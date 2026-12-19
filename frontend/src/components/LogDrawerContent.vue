<script setup lang="ts">
/**
 * 执行日志抽屉内容：挂载后按传入加载函数拉取日志，期间展示 loading，复用 LogViewer 终端。
 */
import { vLoading } from 'element-plus'
import { onMounted, ref } from 'vue'
import LogViewer from './LogViewer.vue'
import type { LogLine } from './LogViewer.vue'

const props = withDefaults(
  defineProps<{
    /** 拉取日志行的方法，由页面按模块接口提供 */
    load: () => Promise<LogLine[]>
    /** 无日志时的空态文案 @default 暂无日志 */
    emptyText?: string
  }>(),
  { emptyText: '暂无日志' },
)

const loading = ref(true)
const lines = ref<LogLine[]>([])

onMounted(async () => {
  try {
    lines.value = await props.load()
  } catch {
    /* 错误提示由请求拦截器统一处理，失败时展示空态 */
    lines.value = []
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-loading="loading" class="log-drawer">
    <LogViewer :lines="lines" :max-lines="5000" :empty-text="emptyText" />
  </div>
</template>

<style scoped>
.log-drawer {
  height: 60vh;
}
</style>
