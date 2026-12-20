<script setup lang="ts">
/**
 * 设置：桌面外壳、数据目录、版本信息与软件更新。
 * 视觉对齐设计原型 .settings-page：提示条 → 常规（开关行）→ 数据与日志（键值行）→ 关于（含检查更新 / 下载 / 运行安装包）。
 * 桌面能力仅在 Windows 安装版可用；网页版下开关为只读展示。
 */
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { CopyDocument, Download, FolderOpened, InfoFilled, Refresh, Sunrise } from '@element-plus/icons-vue'

import { desktopApi } from '@/api/desktop'
import { updaterApi } from '@/api/updater'
import { usePolling } from '@/composables/usePolling'
import { useThemeStore } from '@/stores/theme'
import type { DesktopInfo } from '@/types/desktop'
import type { UpdateCheckResult, UpdateDownloadStatus } from '@/types/updater'
import { formatDateTime } from '@/utils/date'
import { clampPercent, formatBytes } from '@/utils/updater'

const theme = useThemeStore()
/** 前端版本号（vite define 注入，来源 package.json）。 */
const appVersion = __APP_VERSION__

const loading = ref(false)
const info = ref<DesktopInfo | null>(null)
const saving = ref('')

/** 软件更新：检查结果、下载任务状态与安装中标记。 */
const checking = ref(false)
const checkResult = ref<UpdateCheckResult | null>(null)
const checkError = ref('')
const download = ref<UpdateDownloadStatus | null>(null)
const installing = ref(false)

const downloading = computed(() => download.value?.state === 'downloading')
const downloadPercent = computed(() => clampPercent(download.value?.percent))
const checkButtonLabel = computed(() => {
  if (checking.value) return '检查中…'
  return checkResult.value ? '重新检查' : '检查更新'
})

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

/** 轮询下载进度：结束（完成 / 失败）后停止定时器。 */
async function refreshDownloadStatus(): Promise<void> {
  try {
    const res = await updaterApi.status()
    download.value = res.data
    if (res.data.state !== 'downloading') statusPoll.stop()
  } catch {
    statusPoll.stop()
  }
}

const statusPoll = usePolling(refreshDownloadStatus, { interval: 800, visibleOnly: true })

/** 检查更新：后端默认直连 GitHub API，失败后自动切换代理地址。 */
async function handleCheck(): Promise<void> {
  if (checking.value || downloading.value) return
  checking.value = true
  checkError.value = ''
  try {
    const res = await updaterApi.check()
    checkResult.value = res.data
    if (
      download.value?.version &&
      download.value.version !== res.data.latest_version
    ) {
      statusPoll.stop()
      download.value = null
    }
  } catch {
    checkError.value = '检查更新失败，请确认网络可访问 GitHub 后重试'
  } finally {
    checking.value = false
  }
}

/** 下载当前最新版本对应的安装包（后台任务 + 进度轮询）。 */
async function handleDownload(): Promise<void> {
  const asset = checkResult.value?.asset
  if (!asset || downloading.value) return
  try {
    const res = await updaterApi.download(asset.name)
    download.value = res.data
    if (res.data.state === 'downloading') {
      statusPoll.start()
      await refreshDownloadStatus()
    }
  } catch {
    /* 拦截器已提示 */
  }
}

/** 运行已下载的安装包；安装程序会提示关闭当前应用。 */
async function handleInstall(): Promise<void> {
  if (installing.value || download.value?.state !== 'done') return
  installing.value = true
  try {
    const res = await updaterApi.install()
    ElMessage.success(res.data.message || '已启动安装程序')
  } catch {
    /* 拦截器已提示 */
  } finally {
    installing.value = false
  }
}

onMounted(async () => {
  await load()
  await refreshDownloadStatus()
  if (download.value?.state === 'downloading') {
    statusPoll.start()
  } else if (download.value?.state === 'idle') {
    download.value = null
  }
})
</script>

<template>
  <div class="page settings-page" v-loading="loading">
    <div v-if="info && !info.is_desktop" class="settings-tip">
      <el-icon :size="15"><InfoFilled /></el-icon>
      <div><b>当前为网页版（源码运行）</b>：开机自启、托盘等桌面能力不可用，下方开关为只读展示。</div>
    </div>

    <!-- 常规 -->
    <section class="panel settings-card">
      <div class="panel-head">
        <div class="panel-title">
          常规
          <span class="panel-sub">写入本机后立即生效，托盘偏好重启后生效</span>
        </div>
        <button class="btn btn--icon btn--sm btn--ghost" type="button" title="刷新设置" :disabled="loading" @click="load">
          <el-icon :size="15"><Refresh /></el-icon>
        </button>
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

      <!-- 软件更新 -->
      <div class="update-block">
        <div class="update-head">
          <div class="set-label">
            <span class="set-title">软件更新</span>
            <span class="set-desc">
              从 GitHub Release 检查最新版本并下载安装包；默认直连 GitHub，失败后自动切换代理地址。
            </span>
          </div>
          <div class="set-actions">
            <button
              class="btn btn--sm btn--primary"
              type="button"
              :disabled="checking || downloading"
              @click="handleCheck"
            >
              <el-icon :size="14"><Refresh /></el-icon>
              {{ checkButtonLabel }}
            </button>
          </div>
        </div>

        <div v-if="checkError" class="update-error">{{ checkError }}</div>

        <div v-if="checkResult" class="update-result">
          <div class="update-line">
            <span class="update-ver">当前 v{{ checkResult.current_version }}</span>
            <span class="update-arrow">→</span>
            <span class="update-ver" :class="{ 'is-new': checkResult.has_update }">
              最新 v{{ checkResult.latest_version }}
            </span>
            <span v-if="checkResult.has_update" class="pill pill--warn"><i />发现新版本</span>
            <span v-else class="pill pill--success"><i />已是最新版本</span>
            <span class="update-source">检查来源：{{ checkResult.source_label }}</span>
          </div>

          <template v-if="checkResult.has_update">
            <div class="update-meta">
              <span>{{ checkResult.release_name }}</span>
              <span v-if="checkResult.published_at">发布于 {{ formatDateTime(checkResult.published_at) }}</span>
            </div>

            <pre v-if="checkResult.notes" class="update-notes">{{ checkResult.notes }}</pre>

            <div v-if="!checkResult.asset" class="update-missing">
              该版本未提供适用于当前版本的安装包，
              <a :href="checkResult.release_url" target="_blank" rel="noopener">前往 GitHub Release 查看</a>
            </div>

            <template v-else>
              <div class="update-asset">
                <span class="update-asset-name">{{ checkResult.asset.name }}</span>
                <span class="update-asset-size">{{ formatBytes(checkResult.asset.size) }}</span>
              </div>

              <div v-if="download && download.state === 'downloading'" class="update-progress">
                <div class="progress-line">
                  <span class="bar"><i :style="{ width: `${downloadPercent}%` }" /></span>
                  <span class="pct">{{ downloadPercent }}%</span>
                </div>
                <div class="update-progress-meta">
                  {{ download.source_label ? `来源：${download.source_label}` : '正在连接下载源…' }}
                  · {{ formatBytes(download.received) }} /
                  {{ formatBytes(download.total || checkResult.asset.size) }}
                </div>
              </div>

              <div v-else-if="download?.state === 'error'" class="update-error">
                {{ download.message || '下载失败，请重试' }}
              </div>

              <div v-else-if="download?.state === 'done'" class="update-done">
                <span class="pill pill--success"><i />安装包已下载</span>
                <span class="update-source">来源：{{ download.source_label }}</span>
                <span class="update-path" :title="download.path">{{ download.path }}</span>
              </div>

              <div class="update-actions">
                <button
                  v-if="download?.state === 'done'"
                  class="btn btn--sm btn--primary"
                  type="button"
                  :disabled="installing"
                  @click="handleInstall"
                >
                  <el-icon :size="14"><Download /></el-icon>
                  {{ installing ? '启动中…' : '运行安装包' }}
                </button>
                <button
                  v-else
                  class="btn btn--sm btn--primary"
                  type="button"
                  :disabled="downloading || checking"
                  @click="handleDownload"
                >
                  <el-icon :size="14"><Download /></el-icon>
                  {{ downloading ? '下载中…' : download?.state === 'error' ? '重试下载' : '下载更新' }}
                </button>
                <span v-if="download?.state === 'done'" class="update-tip">
                  安装程序会提示关闭当前应用；数据目录与配置保留。
                </span>
              </div>
            </template>
          </template>
        </div>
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

.update-block {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 20px;
  border-top: 1px solid var(--line);
}

.update-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
}

.update-result {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  background: var(--surface-2);
}

.update-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
}

.update-ver {
  color: var(--t1);
  font-size: 13.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.update-ver.is-new {
  color: var(--brand);
}

.update-arrow {
  color: var(--t4);
  font-size: 12px;
}

.update-source {
  margin-left: auto;
  color: var(--t4);
  font-size: 12px;
}

.update-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  color: var(--t3);
  font-size: 12px;
}

.update-notes {
  max-height: 160px;
  margin: 0;
  overflow: auto;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r);
  background: var(--surface);
  color: var(--t2);
  font-family: var(--font);
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.update-missing {
  color: var(--t3);
  font-size: 12.5px;
  line-height: 1.7;
}

.update-missing a {
  color: var(--brand);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.update-asset {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  color: var(--t3);
  font-size: 12px;
}

.update-asset-name {
  color: var(--t1);
  font-family: var(--mono);
  font-size: 12px;
  word-break: break-all;
}

.update-progress-meta {
  margin-top: 6px;
  color: var(--t4);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.update-error {
  color: var(--danger);
  font-size: 12.5px;
  line-height: 1.65;
}

.update-done {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.update-done .update-source {
  margin-left: 0;
}

.update-path {
  min-width: 0;
  color: var(--t4);
  font-family: var(--mono);
  font-size: 11.5px;
  word-break: break-all;
}

.update-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.update-tip {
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
  .set-row,
  .update-head {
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
