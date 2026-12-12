<script setup lang="ts">
/**
 * 设置：桌面外壳、数据目录与版本信息。
 * 视觉对齐设计原型 .settings-page：提示条 → 常规（开关行）→ 数据与日志（键值行）→ 关于。
 * 桌面能力仅在 Windows 安装版可用；网页版下开关为只读展示。
 */
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { CopyDocument, FolderOpened, InfoFilled, Refresh, Sunrise } from '@element-plus/icons-vue'

import { desktopApi } from '@/api/desktop'
import { useThemeStore } from '@/stores/theme'
import type { DesktopInfo } from '@/types/desktop'

const theme = useThemeStore()
/** 前端版本号（vite define 注入，来源 package.json）。 */
const appVersion = __APP_VERSION__

const loading = ref(false)
const info = ref<DesktopInfo | null>(null)
const saving = ref('')

const THEME_OPTIONS: Array<{ key: 'auto' | 'light' | 'dark'; label: string }> = [
  { key: 'auto', label: '跟随系统' },
  { key: 'light', label: '浅色' },
  { key: 'dark', label: '深色' }
]

async function load(): Promise<void> {
  loading.value = true
  try {
    info.value = (await desktopApi.getInfo()).data
  } finally {
    loading.value = false
  }
}

/** 开机自启：写 HKCU Run，立即生效（下次登录时启动）。 */
async function handleAutostart(value: boolean | string | number): Promise<void> {
  saving.value = 'autostart'
  try {
    info.value = (await desktopApi.setAutostart(Boolean(value))).data
    ElMessage.success(Boolean(value) ? '已设置开机自启' : '已取消开机自启')
  } catch {
    await load()
  } finally {
    saving.value = ''
  }
}

/** 托盘偏好：保存到数据目录 desktop.json，下次启动生效。 */
async function handlePreference(
  key: 'start_minimized' | 'close_to_tray',
  value: boolean | string | number
): Promise<void> {
  saving.value = key
  try {
    info.value = (await desktopApi.savePreferences({ [key]: Boolean(value) })).data
    ElMessage.success('已保存，重启应用后生效')
  } catch {
    await load()
  } finally {
    saving.value = ''
  }
}

async function handleOpenDataDir(): Promise<void> {
  try {
    await desktopApi.openDataDir()
  } catch {
    /* 拦截器已提示 */
  }
}

/** Win11 折叠区修复：把本程序托盘图标写为「始终显示」。 */
async function handleFixTray(): Promise<void> {
  saving.value = 'tray'
  try {
    const res = await desktopApi.fixTray()
    if (res.data.promoted) {
      ElMessage.success('已写入固定标记，重启资源管理器或下次登录后生效')
    } else {
      ElMessage.warning('未找到托盘图标注册项，请先启动一次应用后重试')
    }
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = ''
  }
}

/** 打开系统任务栏设置，手动把托盘图标设为显示。 */
async function handleTaskbarSettings(): Promise<void> {
  try {
    await desktopApi.openTaskbarSettings()
  } catch {
    /* 拦截器已提示 */
  }
}

/** 复制路径到剪贴板。 */
async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择文本复制')
  }
}

onMounted(load)
</script>

<template>
  <div class="page settings-page" v-loading="loading">
    <div class="page-head">
      <div>
        <h1 class="page-title">设置</h1>
        <p class="page-desc">桌面外壳、数据目录与版本信息。桌面能力仅在 Windows 安装版中可用。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn--sm btn--ghost" type="button" @click="load">
          <el-icon :size="14"><Refresh /></el-icon>
          刷新
        </button>
      </div>
    </div>

    <div v-if="info && !info.is_desktop" class="settings-tip">
      <el-icon :size="15"><InfoFilled /></el-icon>
      <div><b>当前为网页版（源码运行）</b>：开机自启、托盘等桌面能力不可用，下方开关为只读展示。</div>
    </div>

    <!-- 常规 -->
    <section class="panel settings-card">
      <div class="panel-head">
        <div class="panel-title">常规</div>
        <span class="panel-sub">写入本机后立即生效，托盘偏好重启后生效</span>
      </div>
      <div v-if="info" class="settings-rows">
        <div class="set-row">
          <div class="set-label">
            <span class="set-title">外观</span>
            <span class="set-desc">默认跟随 Windows 主题；深色使用深灰底，避免纯黑背景与高对比刺眼。</span>
          </div>
          <div class="set-actions">
            <div class="segmented" role="group" aria-label="外观">
              <button
                v-for="option in THEME_OPTIONS"
                :key="option.key"
                type="button"
                :class="{ 'is-active': theme.mode === option.key }"
                @click="theme.setMode(option.key)"
              >
                {{ option.label }}
              </button>
            </div>
          </div>
        </div>

        <div class="set-row">
          <div class="set-label">
            <span class="set-title">开机自动启动</span>
            <span class="set-desc">登录 Windows 后自动在后台启动服务（不弹窗口）。写入 HKCU Run，立即生效。</span>
          </div>
          <div class="set-actions">
            <el-switch
              :model-value="info.autostart"
              :loading="saving === 'autostart'"
              :disabled="!info.autostart_supported"
              @change="handleAutostart"
            />
          </div>
        </div>

        <div class="set-row">
          <div class="set-label">
            <span class="set-title">启动时最小化到托盘</span>
            <span class="set-desc">双击启动时不显示窗口，只在托盘常驻；左键托盘图标可打开。</span>
          </div>
          <div class="set-actions">
            <el-switch
              :model-value="info.start_minimized"
              :loading="saving === 'start_minimized'"
              :disabled="!info.is_desktop"
              @change="(v: boolean | string | number) => handlePreference('start_minimized', v)"
            />
          </div>
        </div>

        <div class="set-row">
          <div class="set-label">
            <span class="set-title">关闭窗口时最小化到托盘</span>
            <span class="set-desc">点 × 后服务继续运行；关闭后需从托盘菜单「退出」才会结束。</span>
          </div>
          <div class="set-actions">
            <el-switch
              :model-value="info.close_to_tray"
              :loading="saving === 'close_to_tray'"
              :disabled="!info.is_desktop"
              @change="(v: boolean | string | number) => handlePreference('close_to_tray', v)"
            />
          </div>
        </div>

        <div class="set-row">
          <div class="set-label">
            <span class="set-title">托盘图标显示</span>
            <span class="set-desc">
              Windows 11 默认把新图标折叠进「^」，可写入固定标记（重启资源管理器后生效），或到任务栏设置手动开启。
            </span>
          </div>
          <div class="set-actions">
            <button class="btn btn--sm" type="button" :disabled="!info.is_desktop || saving === 'tray'" @click="handleFixTray">
              <el-icon :size="14"><Sunrise /></el-icon>
              {{ saving === 'tray' ? '写入中…' : '固定到任务栏' }}
            </button>
            <button class="btn btn--text" type="button" :disabled="!info.is_desktop" @click="handleTaskbarSettings">
              任务栏设置
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- 数据与日志 -->
    <section class="panel settings-card">
      <div class="panel-head">
        <div class="panel-title">数据与日志</div>
        <button class="btn btn--sm" type="button" :disabled="!info?.is_desktop" @click="handleOpenDataDir">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开数据目录
        </button>
      </div>

      <template v-if="info">
        <div class="set-kv">
          <span class="k">数据目录</span>
          <span class="v mono">
            <span class="set-path">
              <span class="p" :title="info.data_dir">{{ info.data_dir }}</span>
              <button
                class="btn btn--icon btn--sm btn--ghost"
                type="button"
                title="复制路径"
                @click="copyText(info.data_dir)"
              >
                <el-icon :size="13"><CopyDocument /></el-icon>
              </button>
            </span>
          </span>
        </div>
        <div class="set-kv">
          <span class="k">日志文件</span>
          <span class="v mono">
            <span class="set-path">
              <span class="p" :title="info.log_file">{{ info.log_file }}</span>
              <button
                class="btn btn--icon btn--sm btn--ghost"
                type="button"
                title="复制路径"
                @click="copyText(info.log_file)"
              >
                <el-icon :size="13"><CopyDocument /></el-icon>
              </button>
            </span>
          </span>
        </div>
        <div class="set-kv">
          <span class="k">程序路径</span>
          <span class="v mono">
            {{ info.is_desktop ? info.exe_path || '—' : '—（网页版无独立程序）' }}
          </span>
        </div>
      </template>
    </section>

    <!-- 关于 -->
    <section class="panel settings-card">
      <div class="panel-head">
        <div class="panel-title">关于</div>
      </div>
      <div class="set-about">
        <div>
          <div class="ver-big">v{{ info?.version ?? appVersion }}</div>
          <div class="sub">up-video-strm · 本地优先，数据留在自己电脑上</div>
        </div>
        <span v-if="info?.is_desktop" class="pill pill--success"><i />Windows 桌面版</span>
        <span v-else class="chip">网页版</span>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
.settings-page {
  max-width: none;
  padding: 20px 24px 28px;
}

.settings-tip {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
  padding: 13px 16px;
  border: 1px solid var(--note-line);
  border-radius: var(--r-lg);
  background: var(--note-bg);
  color: var(--note-text);
  font-size: 12.5px;
  line-height: 1.65;
}

.settings-tip .el-icon {
  flex: none;
  margin-top: 1px;
  color: var(--warning);
}

.settings-tip b {
  font-weight: 600;
}

.settings-card {
  margin-bottom: 16px;
}

.settings-card .panel-head {
  padding: 14px 20px;
}

.settings-rows {
  padding: 0 20px 6px;
}

.set-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
  padding: 16px 0;
  border-top: 1px solid var(--line);
}

.set-row:first-child {
  border-top: 0;
}

.set-label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.set-title {
  color: var(--t1);
  font-size: 13.5px;
  font-weight: 500;
}

.set-desc {
  max-width: 560px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.65;
}

.set-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 8px;
}

.set-kv {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 14px;
  align-items: start;
  padding: 14px 20px;
  border-top: 1px solid var(--line);
}

.set-kv .k {
  color: var(--t3);
  font-size: 12.5px;
  line-height: 1.7;
}

.set-kv .v {
  min-width: 0;
  color: var(--t1);
  font-size: 12.5px;
  line-height: 1.7;
  word-break: break-all;
}

.set-kv .v.mono {
  color: var(--t2);
  font-family: var(--mono);
  font-size: 12px;
}

.set-path {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.set-path .p {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.set-about {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 16px 20px;
}

.set-about .ver-big {
  color: var(--t1);
  font-size: 20px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.set-about .sub {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
}

@media (max-width: 1280px) {
  .settings-page {
    padding: 18px 18px 24px;
  }

  .settings-rows {
    padding: 0 16px 4px;
  }
}

@media (max-width: 900px) {
  .set-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .set-actions {
    width: 100%;
    justify-content: flex-start;
  }

  .settings-card .panel-head {
    flex-wrap: wrap;
  }
}
</style>
