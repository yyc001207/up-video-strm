<script setup lang="ts">
/**
 * 应用壳层：232px 侧栏 + 56px 顶栏 + 内容区。
 * 页面标题与简述统一放在顶栏面包屑，内容区不再重复标题。
 * 全局每 5s 轮询运行状态（页面隐藏时跳过，回到前台立即刷新）；离线时内容区顶部出现一条细横幅。
 * 顶栏「刷新」通过 bump 渲染键重建当前页面，等价于原型里的刷新按钮。
 */
import { computed, onBeforeUnmount, onMounted, ref, watchEffect } from 'vue'
import { useRoute } from 'vue-router'

import AppSidebar from '@/components/AppSidebar.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import TopBar from '@/components/TopBar.vue'
import { usePolling } from '@/composables/usePolling'
import { RUNNING_POLL_MS, useRunningStore } from '@/stores/running'

const COLLAPSE_KEY = 'up-video-strm-sidebar-collapsed'

const route = useRoute()
const runningStore = useRunningStore()

const collapsed = ref(readCollapsed())
const offlineDismissed = ref(false)
const paletteOpen = ref(false)
const reloadKey = ref(0)

const pageTitle = computed(() => (route.meta.title as string | undefined) ?? '')
const showOfflineAlert = computed(() => runningStore.offline && !offlineDismissed.value)

watchEffect(() => {
  const title = pageTitle.value
  document.title = title ? `${title} - up-video-strm` : 'up-video-strm 控制台'
})

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

function toggleCollapsed(): void {
  collapsed.value = !collapsed.value
  try {
    localStorage.setItem(COLLAPSE_KEY, collapsed.value ? '1' : '0')
  } catch {
    /* 忽略隐私模式下的写入失败 */
  }
}

async function refreshRunning(): Promise<void> {
  try {
    await runningStore.fetchCounts()
    offlineDismissed.value = false
  } catch {
    /* fetchCounts 内部已记录离线状态 */
  }
}

/** 顶栏刷新：重建当前页面组件（与原型「刷新当前页面」一致）。 */
function handleRefresh(): void {
  reloadKey.value += 1
  void refreshRunning()
}

// 运行状态轮询：页面隐藏时跳过（与旧实现一致），卸载时由 usePolling 自动停止
const runningPoll = usePolling(refreshRunning, { interval: RUNNING_POLL_MS })

/** 回到前台立即刷新一次，避免页面隐藏期间结束的任务在顶栏多停留一轮轮询。 */
function handleVisibilityChange(): void {
  if (!document.hidden) void refreshRunning()
}

/** 全局快捷键：Ctrl/Cmd + K 打开命令面板，Esc 关闭。 */
function handleGlobalKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    paletteOpen.value = !paletteOpen.value
    return
  }
  if (event.key === 'Escape' && paletteOpen.value) {
    paletteOpen.value = false
  }
}

// 一次性清理旧版列表视图/上次页面的遗留存储键
const LEGACY_STORAGE_KEYS = [
  'up-video-strm-task-view',
  'up-video-strm-upload-task-view',
  'up-video-strm-automation-task-view',
  'up-video-strm-nav-last-page'
]

onMounted(() => {
  LEGACY_STORAGE_KEYS.forEach(key => localStorage.removeItem(key))
  void refreshRunning()
  document.addEventListener('keydown', handleGlobalKeydown)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  runningPoll.start()
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', handleGlobalKeydown)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
})
</script>

<template>
  <div class="app">
    <AppSidebar :collapsed="collapsed" @toggle="toggleCollapsed" />
    <CommandPalette v-model="paletteOpen" />

    <div class="main">
      <TopBar @open-search="paletteOpen = true" @refresh="handleRefresh" />

      <div v-if="showOfflineAlert" class="app-offline" role="status">
        <span class="app-offline__dot" />
        <span class="app-offline__text">后端连接中断，正在自动重试；页面上的数据可能不是最新。</span>
        <button class="app-offline__ack" type="button" @click="offlineDismissed = true">知道了</button>
      </div>

      <main class="view">
        <router-view :key="reloadKey" />
      </main>
    </div>
  </div>
</template>

<style scoped lang="scss">
.app {
  display: flex;
  height: 100%;
  overflow: hidden;
  background: var(--bg);
}

.main {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  overflow-x: hidden;
}

.app-offline {
  display: flex;
  flex: none;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 24px;
  border-bottom: 1px solid var(--note-line);
  background: var(--note-bg);
  color: var(--note-text);
  font-size: 12px;
}

.app-offline__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--warning);
}

.app-offline__text {
  flex: 1;
}

.app-offline__ack {
  border: 0;
  background: transparent;
  color: inherit;
  font-size: inherit;
  font-weight: 600;
  cursor: pointer;
}
</style>
