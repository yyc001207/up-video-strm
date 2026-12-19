<script setup lang="ts">
/**
 * 顶栏 56px：左侧面包屑（模块 › 页面 + 页面简述），右侧运行胶囊与工具按钮。
 * 运行胶囊显示「N 个任务运行中 / 当前空闲」，点击打开运行抽屉；
 * 右侧依次为搜索入口（Ctrl/Cmd + K）、主题切换、刷新当前页面。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowRight, Moon, Refresh, Search, Sunny } from '@element-plus/icons-vue'

import ActivityDrawer from '@/components/ActivityDrawer.vue'
import { openDrawer } from '@/components/Drawer/Drawer.element'
import type { DrawerHandle } from '@/components/Drawer/types'
import { useRunningStore } from '@/stores/running'
import { useThemeStore } from '@/stores/theme'

const route = useRoute()
const running = useRunningStore()
const theme = useThemeStore()
const emit = defineEmits<{ (e: 'open-search'): void; (e: 'refresh'): void }>()

let activityDrawer: DrawerHandle<void> | null = null

/** 打开「正在执行」抽屉：内容由 ActivityDrawer 承载，无底部按钮。 */
function openActivityDrawer(): void {
  const handle = openDrawer<void>({
    title: '正在执行',
    size: 420,
    contentComponent: ActivityDrawer,
    contentProps: {
      onClose: () => {
        handle.close()
      }
    },
    footer: false
  })
  activityDrawer = handle
  void handle.then(() => {
    if (activityDrawer === handle) activityDrawer = null
  })
}

const MODULE_LABEL: Record<string, string> = {
  schedule: 'STRM 生成',
  upload: '云盘上传',
  automation: '自动追更',
  renamer: '本地改名',
  config: '连接与格式',
  settings: '设置'
}

const moduleId = computed(() => route.path.split('/')[1] ?? '')
const moduleLabel = computed(() => MODULE_LABEL[moduleId.value] ?? '概览')
const pageLabel = computed(() => (route.meta.title as string | undefined) ?? '今天')
const pageDescription = computed(() => (route.meta.description as string | undefined) ?? '')
const runCount = computed(() => running.total)
/** 模块名与页面名相同时（如「连接与格式」）只显示一次，避免面包屑重复。 */
const showModule = computed(() => moduleLabel.value !== pageLabel.value)
</script>

<template>
  <header class="topbar">
    <div class="crumb">
      <template v-if="showModule">
        <span class="crumb-mod">{{ moduleLabel }}</span>
        <el-icon class="crumb-sep" :size="14"><ArrowRight /></el-icon>
      </template>
      <span class="crumb-cur">{{ pageLabel }}</span>
      <span v-if="pageDescription" class="crumb-hint">{{ pageDescription }}</span>
    </div>

    <div class="topbar-actions">
      <button
        class="run-capsule"
        :class="{ 'is-idle': runCount === 0 }"
        type="button"
        :title="runCount > 0 ? '查看运行详情' : '当前没有正在执行的任务'"
        @click="openActivityDrawer"
      >
        <span v-if="runCount > 0" class="run-dot" aria-hidden="true" />
        <template v-if="runCount > 0"><b>{{ runCount }}</b> 个任务运行中</template>
        <template v-else>当前空闲</template>
      </button>

      <span class="top-divider" />

      <button
        class="btn btn--icon btn--ghost"
        type="button"
        title="搜索页面（Ctrl + K）"
        @click="emit('open-search')"
      >
        <el-icon :size="17"><Search /></el-icon>
      </button>
      <button
        class="btn btn--icon btn--ghost"
        type="button"
        :title="theme.isDark ? '切换到浅色外观' : '切换到深色外观'"
        @click="theme.toggle()"
      >
        <el-icon :size="17"><Sunny v-if="theme.isDark" /><Moon v-else /></el-icon>
      </button>
      <button class="btn btn--icon btn--ghost" type="button" title="刷新当前页面" @click="emit('refresh')">
        <el-icon :size="17"><Refresh /></el-icon>
      </button>
    </div>
  </header>
</template>

<style scoped lang="scss">
.topbar {
  position: relative;
  z-index: 15;
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  height: var(--topbar-h);
  padding: 0 16px 0 22px;
  border-bottom: 1px solid var(--line);
  background: var(--topbar-bg);
  backdrop-filter: blur(12px);
}

.crumb {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
}

.crumb-sep {
  flex: none;
  color: var(--t4);
}

.crumb-mod {
  color: var(--t3);
  white-space: nowrap;
}

.crumb-cur {
  overflow: hidden;
  color: var(--t1);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.crumb-hint {
  margin-left: 10px;
  overflow: hidden;
  color: var(--t4);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.topbar-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 6px;
}

.top-divider {
  width: 1px;
  height: 20px;
  margin: 0 4px;
  background: var(--line);
}

.run-capsule {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 12px;
  border: 0;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.16s var(--ease);
}

.run-capsule:hover {
  background: var(--brand-line);
}

.run-capsule b {
  font-weight: 600;
}

// 运行中只用一个呼吸圆点表达，不再使用旋转进度环；空闲时不显示圆点
.run-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentcolor;
  animation: uv-pulse 1.6s infinite;
}

.run-capsule.is-idle {
  background: var(--surface-3);
  color: var(--t3);
}

@media (prefers-reduced-motion: reduce) {
  .run-dot {
    animation: none;
  }
}
</style>
