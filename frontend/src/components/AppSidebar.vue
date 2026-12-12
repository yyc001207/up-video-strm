<script setup lang="ts">
/**
 * 左侧导航：232px 单列（折叠 64px 图标轨道），模块按组手风琴展开。
 * 结构对齐设计原型 docs/prototype/linear-ui-refactor.html：
 *   工作区标识 → 分组导航（展开态手风琴 / 折叠态悬浮菜单）→ 底部「连接与格式 / 设置 / 收起」+ 服务器摘要。
 * 窗口宽度小于 1080px 时自动收起并锁定（只提示、不展开），拉宽后解锁。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  Clock,
  Cpu,
  Edit,
  Expand,
  Film,
  Fold,
  FolderOpened,
  List,
  MagicStick,
  Monitor,
  Odometer,
  Setting,
  VideoPlay,
  Connection
} from '@element-plus/icons-vue'

import { useOpenlistStore } from '@/stores/openlist'
import { useRunningStore } from '@/stores/running'

const props = defineProps<{ collapsed: boolean }>()
const emit = defineEmits<{ toggle: [] }>()

const route = useRoute()
const router = useRouter()
const running = useRunningStore()
const openlist = useOpenlistStore()

/** 侧栏展开态宽度不足时自动收起：低于该宽度锁定折叠状态。 */
const NAV_LOCK_WIDTH = 1080

interface NavPage {
  path: string
  label: string
  icon: unknown
  /** 运行中数量来源：非空时在右侧显示运行胶囊。 */
  badge?: 'schedule' | 'upload' | 'automation' | 'history'
}

interface NavGroup {
  id: string
  label: string
  icon: unknown
  pages: NavPage[]
}

const GROUPS: NavGroup[] = [
  {
    id: 'schedule',
    label: 'STRM 生成',
    icon: Film,
    pages: [
      { path: '/schedule/tasks', label: '任务', icon: List },
      { path: '/schedule/execution', label: '开始执行', icon: VideoPlay },
      { path: '/schedule/realtime', label: '运行详情', icon: Monitor, badge: 'schedule' },
      { path: '/schedule/history', label: '运行记录', icon: Clock }
    ]
  },
  {
    id: 'upload',
    label: '云盘上传',
    icon: Cpu,
    pages: [
      { path: '/upload/tasks', label: '任务', icon: List },
      { path: '/upload/rename', label: '命名规则', icon: Edit },
      { path: '/upload/execution', label: '开始执行', icon: VideoPlay },
      { path: '/upload/realtime', label: '运行详情', icon: Monitor, badge: 'upload' },
      { path: '/upload/history', label: '运行记录', icon: Clock }
    ]
  },
  {
    id: 'automation',
    label: '自动追更',
    icon: MagicStick,
    pages: [
      { path: '/automation/tasks', label: '任务', icon: List },
      { path: '/automation/execution', label: '开始执行', icon: VideoPlay },
      { path: '/automation/realtime', label: '运行详情', icon: Monitor, badge: 'automation' },
      { path: '/automation/history', label: '运行记录', icon: Clock }
    ]
  }
]

/** 一级菜单项：与「今天」一致，点击即进入，不参与分组手风琴。 */
const RENAMER: NavPage = { path: '/renamer', label: '本地改名', icon: FolderOpened }

const FOOTER: NavPage[] = [
  { path: '/config', label: '连接与格式', icon: Connection },
  { path: '/settings', label: '设置', icon: Setting }
]

const OPEN_GROUP_KEY = 'up-video-strm-nav-open-group'

function readStorage(key: string, fallback = ''): string {
  try {
    return localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* 忽略隐私模式下的写入失败 */
  }
}

/** path → 所属模块。 */
const moduleOfPath = computed(() => {
  for (const group of GROUPS) {
    if (group.pages.some(item => route.path === item.path)) return group.id
  }
  return ''
})

const openGroup = ref(readStorage(OPEN_GROUP_KEY) || 'schedule')
const locked = ref(false)
/** 前端版本号（vite define 注入，来源 package.json）。 */
const appVersion = __APP_VERSION__

/** 实际折叠状态：窗口过窄时强制收起，忽略用户展开。 */
const isCollapsed = computed(() => props.collapsed || locked.value)

const isToday = computed(() => route.path === '/')

watch(
  () => route.path,
  () => {
    const module = moduleOfPath.value
    if (!module) return
    openGroup.value = module
    writeStorage(OPEN_GROUP_KEY, module)
  },
  { immediate: true }
)

function pageActive(path: string): boolean {
  return route.path === path
}

function groupActive(group: NavGroup): boolean {
  return group.pages.some(page => pageActive(page.path))
}

function toggleGroup(group: NavGroup): void {
  if (isCollapsed.value) return
  openGroup.value = openGroup.value === group.id ? '' : group.id
  writeStorage(OPEN_GROUP_KEY, openGroup.value)
}

function go(path: string): void {
  if (route.path !== path) router.push(path)
}

function badgeValue(kind?: NavPage['badge']): number {
  if (kind === 'schedule') return running.scheduleCount
  if (kind === 'upload') return running.uploadCount
  if (kind === 'automation') return running.automationCount
  return 0
}

/** 底部服务器摘要：主机名 + 连接状态。 */
const serverHost = computed(() => {
  const url = openlist.server?.server_url
  if (!url) return '未配置服务器'
  return url.replace(/^https?:\/\//, '').replace(/\/$/, '')
})
const serverState = computed(() => (running.offline ? 'offline' : openlist.server ? 'online' : 'idle'))
const serverStateText = computed(() => {
  if (running.offline) return '离线'
  return openlist.server ? '在线' : '未配置'
})

function syncLocked(): void {
  locked.value = window.innerWidth < NAV_LOCK_WIDTH
}

onMounted(() => {
  syncLocked()
  window.addEventListener('resize', syncLocked)
  if (!openlist.config) void openlist.fetchConfig().catch(() => undefined)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncLocked)
})
</script>

<template>
  <aside class="sidebar" :class="{ 'is-collapsed': isCollapsed }">
    <div class="workspace">
      <div class="logo" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round">
          <path d="M4 7.5 12 3l8 4.5v9L12 21l-8-4.5z" />
          <path d="M12 12v9M12 12 4 7.5M12 12l8-4.5" />
        </svg>
      </div>
      <div class="ws-meta">
        <span class="ws-name">up-video-strm</span>
        <span class="ws-sub">本地优先 · 单机运行</span>
      </div>
      <span class="ver">v{{ appVersion }}</span>
    </div>

    <nav class="nav" aria-label="主导航">
      <template v-if="isCollapsed">
        <div class="rail-group">
          <button
            class="nav-item"
            type="button"
            :class="{ 'is-active': isToday }"
            :title="'今天'"
            @click="go('/')"
          >
            <el-icon :size="18"><Odometer /></el-icon>
          </button>
        </div>
        <div v-for="group in GROUPS" :key="group.id" class="rail-group">
          <button
            class="nav-item"
            type="button"
            :class="{ 'is-active': groupActive(group) }"
            :title="group.label"
            @click="go(group.pages[0].path)"
          >
            <el-icon :size="18"><component :is="group.icon" /></el-icon>
          </button>
          <div class="rail-pop">
            <div class="rail-pop-title">{{ group.label }}</div>
            <button
              v-for="page in group.pages"
              :key="page.path"
              class="nav-item"
              type="button"
              :class="{ 'is-active': pageActive(page.path) }"
              @click="go(page.path)"
            >
              <el-icon :size="16"><component :is="page.icon" /></el-icon>
              <span class="nav-txt">{{ page.label }}</span>
            </button>
          </div>
        </div>
        <div class="rail-group">
          <button
            class="nav-item"
            type="button"
            :class="{ 'is-active': pageActive(RENAMER.path) }"
            :title="RENAMER.label"
            @click="go(RENAMER.path)"
          >
            <el-icon :size="18"><component :is="RENAMER.icon" /></el-icon>
          </button>
        </div>
      </template>

      <template v-else>
        <div class="nav-group is-open">
          <div class="nav-group-head is-static"><span>概览</span></div>
          <div class="nav-items">
            <button
              class="nav-item"
              type="button"
              :class="{ 'is-active': isToday }"
              @click="go('/')"
            >
              <el-icon :size="18"><Odometer /></el-icon>
              <span class="nav-txt">今天</span>
            </button>
          </div>
        </div>

        <div
          v-for="group in GROUPS"
          :key="group.id"
          class="nav-group"
          :class="{ 'is-open': openGroup === group.id }"
        >
          <button
            v-if="group.pages.length > 1"
            class="nav-group-head"
            type="button"
            :aria-expanded="openGroup === group.id"
            @click="toggleGroup(group)"
          >
            <span>{{ group.label }}</span>
            <el-icon class="chev" :size="12"><ArrowRight /></el-icon>
          </button>
          <div v-else class="nav-group-head is-static"><span>{{ group.label }}</span></div>
          <div class="nav-items">
            <button
              v-for="page in group.pages"
              :key="page.path"
              class="nav-item"
              type="button"
              :class="{ 'is-active': pageActive(page.path) }"
              @click="go(page.path)"
            >
              <el-icon :size="18"><component :is="page.icon" /></el-icon>
              <span class="nav-txt">{{ page.label }}</span>
              <span v-if="badgeValue(page.badge) > 0" class="nav-live">
                <i />
                {{ badgeValue(page.badge) }}
              </span>
            </button>
          </div>
        </div>

        <!-- 本地改名：一级菜单，点击即进入 -->
        <div class="nav-group nav-group--flat">
          <button
            class="nav-item"
            type="button"
            :class="{ 'is-active': pageActive(RENAMER.path) }"
            @click="go(RENAMER.path)"
          >
            <el-icon :size="18"><component :is="RENAMER.icon" /></el-icon>
            <span class="nav-txt">{{ RENAMER.label }}</span>
          </button>
        </div>
      </template>
    </nav>

    <div class="sidebar-foot">
      <button
        v-for="item in FOOTER"
        :key="item.path"
        class="nav-item"
        type="button"
        :class="{ 'is-active': pageActive(item.path) }"
        :title="isCollapsed ? item.label : undefined"
        @click="go(item.path)"
      >
        <el-icon :size="18"><component :is="item.icon" /></el-icon>
        <span class="nav-txt">{{ item.label }}</span>
      </button>

      <button
        class="nav-item nav-collapse"
        :class="{ 'is-locked': locked }"
        type="button"
        :aria-disabled="locked"
        :title="locked ? `窗口宽度不足 ${NAV_LOCK_WIDTH}px，菜单已自动收起` : isCollapsed ? '展开菜单' : '收起菜单'"
        @click="!locked && emit('toggle')"
      >
        <el-icon :size="18"><Expand v-if="isCollapsed" /><Fold v-else /></el-icon>
        <span class="nav-txt">{{ locked ? '已自动收起' : '收起菜单' }}</span>
      </button>

      <div class="server-mini" :title="isCollapsed ? `${serverHost} · ${serverStateText}` : undefined">
        <span class="dot" :class="`dot--${serverState}`" />
        <span>{{ serverHost }}</span>
        <em :class="`is-${serverState}`">{{ serverStateText }}</em>
      </div>
    </div>
  </aside>
</template>

<style scoped lang="scss">
.sidebar {
  position: relative;
  z-index: 20;
  display: flex;
  flex: none;
  flex-direction: column;
  width: var(--sidebar-w);
  padding: 0 10px 12px;
  border-right: 1px solid var(--line);
  background: var(--surface);
  transition:
    width 0.18s var(--ease),
    padding 0.18s var(--ease);
}

.sidebar.is-collapsed {
  width: var(--sidebar-w-collapsed);
  padding: 0 8px 10px;
}

// ---- 工作区标识 ----
.workspace {
  display: flex;
  flex: none;
  align-items: center;
  gap: 10px;
  height: 58px;
  padding: 0 6px;
}

.is-collapsed .workspace {
  justify-content: center;
  padding: 0;
}

.logo {
  display: grid;
  flex: none;
  width: 30px;
  height: 30px;
  place-items: center;
  border-radius: 9px;
  background: linear-gradient(150deg, #3d7bff, #0a59f7);
  box-shadow:
    0 2px 6px rgba(10, 89, 247, 0.28),
    inset 0 1px 0 rgba(255, 255, 255, 0.3);
  color: #fff;
}

.logo svg {
  width: 16px;
  height: 16px;
}

.ws-meta {
  flex: 1;
  min-width: 0;
}

.ws-name {
  display: block;
  color: var(--t1);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: -0.01em;
  white-space: nowrap;
}

.ws-sub {
  display: block;
  color: var(--t4);
  font-size: 11px;
  line-height: 1.4;
}

.ver {
  padding: 3px 6px;
  border-radius: var(--r-xs);
  background: var(--surface-3);
  color: var(--t3);
  font: 11px/1 var(--mono);
}

.is-collapsed .ws-meta,
.is-collapsed .ver {
  display: none;
}

// ---- 导航 ----
.nav {
  flex: 1;
  padding-bottom: 8px;
  overflow-y: auto;
}

.is-collapsed .nav {
  padding-top: 8px;
  overflow: visible;
}

.nav-group {
  margin-top: 18px;
}

// 一级项（本地改名）：与分组之间留出同样间距，但不显示组标题
.nav-group--flat {
  margin-top: 18px;
}

.nav-group:first-child {
  margin-top: 4px;
}

.is-collapsed .nav-group {
  margin-top: 14px;
}

.nav-group-head {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  height: 30px;
  margin: 2px 0;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r-sm);
  background: none;
  color: var(--t4);
  font-size: 11.5px;
  font-weight: 500;
  letter-spacing: 0.02em;
  text-align: left;
  cursor: pointer;
}

.nav-group-head:hover {
  background: var(--hover);
  color: var(--t2);
}

.nav-group-head.is-static {
  cursor: default;
}

.nav-group-head.is-static:hover {
  background: none;
  color: var(--t4);
}

.nav-group-head .chev {
  width: 12px;
  height: 12px;
  margin-left: auto;
  transition: transform 0.18s var(--ease);
}

.nav-group.is-open .nav-group-head .chev {
  transform: rotate(90deg);
}

.nav-items {
  display: none;
}

.nav-group.is-open .nav-items {
  display: block;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  width: 100%;
  height: 38px;
  margin-bottom: 2px;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r);
  background: none;
  color: var(--t2);
  font-size: 13.5px;
  text-align: left;
  cursor: pointer;
  transition:
    background 0.16s var(--ease),
    color 0.16s var(--ease);
}

.nav-item .el-icon {
  flex: none;
  color: var(--t3);
  transition: color 0.16s var(--ease);
}

.nav-item .nav-txt {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-item:hover {
  background: var(--hover);
  color: var(--t1);
}

.nav-item:hover .el-icon {
  color: var(--t2);
}

.nav-item.is-active {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 600;
}

.nav-item.is-active .el-icon {
  color: var(--brand);
}

// 运行中徽标
.nav-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 7px;
  border-radius: 999px;
  background: var(--success-bg);
  color: var(--success);
  font-size: 11px;
}

.nav-live i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentcolor;
  animation: uv-pulse 1.8s infinite;
}

// ---- 折叠轨道 + 悬浮菜单 ----
.rail-group {
  position: relative;
  margin-bottom: 4px;
}

.rail-group .nav-item {
  justify-content: center;
  padding: 0;
  margin-bottom: 0;
}

.is-collapsed .nav-item {
  justify-content: center;
  padding: 0;
}

.is-collapsed .nav-item .nav-txt {
  display: none;
}

.rail-pop {
  position: absolute;
  left: calc(100% + 8px);
  top: -6px;
  z-index: 60;
  display: none;
  width: 196px;
  padding: 6px;
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  background: var(--surface);
  box-shadow: var(--sh-2);
}

.rail-pop::before {
  content: '';
  position: absolute;
  left: -8px;
  top: 0;
  bottom: 0;
  width: 8px;
}

.rail-group:hover .rail-pop,
.rail-group:focus-within .rail-pop {
  display: block;
}

.rail-pop-title {
  padding: 5px 9px 4px;
  color: var(--t4);
  font-size: 11px;
  letter-spacing: 0.02em;
}

.rail-pop .nav-item {
  justify-content: flex-start;
  height: 34px;
  margin-bottom: 1px;
  padding: 0 9px;
  font-size: 13px;
}

.rail-pop .nav-item .nav-txt {
  display: block;
}

// ---- 底部 ----
.sidebar-foot {
  flex: none;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.nav-collapse.is-locked {
  opacity: 0.45;
  cursor: not-allowed;
}

.nav-collapse.is-locked:hover {
  background: none;
  color: var(--t2);
}

.server-mini {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 2px 3px 0;
  padding: 9px 10px;
  border-radius: var(--r);
  background: var(--surface-2);
  color: var(--t3);
  font: 11px/1.4 var(--mono);
}

.server-mini span:not(.dot) {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.server-mini em {
  color: var(--t4);
  font-family: var(--font);
  font-size: 11px;
  font-style: normal;
}

.server-mini em.is-online {
  color: var(--success);
}

.server-mini em.is-offline {
  color: var(--danger);
}

.is-collapsed .server-mini {
  justify-content: center;
  padding: 8px 0;
}

.is-collapsed .server-mini span:not(.dot),
.is-collapsed .server-mini em {
  display: none;
}
</style>
