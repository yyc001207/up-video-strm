<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { CopyDocument, Delete, Edit, Plus, Refresh } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useOpenlistStore } from '@/stores/openlist'
import type { OpenListConfig, OpenListServer } from '@/types/openlist'
import GenerationSettings from './components/GenerationSettings.vue'

const store = useOpenlistStore()
const { confirmDanger } = useConfirmAction()

const loading = ref(false)
/** 单服务器模式：配置与唯一服务器统一取自 store（`server` = servers[0] ?? null）。 */
const config = computed<OpenListConfig | null>(() => store.config)
const server = computed<OpenListServer | null>(() => store.server)

/** 服务器连通状态：未配置 / 检测中 / 在线 / 离线。 */
type ServerStatus = 'none' | 'checking' | 'online' | 'offline'
const serverStatus = ref<ServerStatus>('none')
const statusTextMap: Record<ServerStatus, string> = {
  none: '未配置',
  checking: '检测中',
  online: '在线',
  offline: '离线'
}
const serverStatusText = computed(() => statusTextMap[serverStatus.value])
let statusTimer: number | undefined

// 服务器弹窗
const serverDialogVisible = ref(false)
const editingServerId = ref<number | null>(null)
const savingServer = ref(false)
const testingConnection = ref(false)
const refreshingCache = ref(false)
const serverForm = reactive({ server_url: '', token: '', parent_dirs: '', skip_validation: false })

// 视频/字幕格式编辑抽屉
const formatDrawerVisible = ref(false)
const savingFormats = ref(false)
const formatForm = reactive({ video_formats: '', subtitle_formats: '' })

async function load() {
  loading.value = true
  try {
    await store.fetchConfig()
  } finally {
    loading.value = false
  }
}

/** 探测当前服务器连通性（未配置时为 none）。 */
async function checkServerStatus() {
  const current = server.value
  if (!current) {
    serverStatus.value = 'none'
    return
  }
  serverStatus.value = 'checking'
  try {
    // silent：后台轮询状态失败时不弹全局错误消息，仅更新状态标签
    await openlistApi.testServerConnection({ server_url: current.server_url, server_id: current.id }, { silent: true })
    serverStatus.value = 'online'
  } catch {
    serverStatus.value = 'offline'
  }
}

function openCreateServer() {
  editingServerId.value = null
  serverForm.server_url = ''
  serverForm.token = ''
  serverForm.parent_dirs = ''
  serverForm.skip_validation = false
  serverDialogVisible.value = true
}

function openEditServer(target: OpenListServer) {
  editingServerId.value = target.id
  serverForm.server_url = target.server_url
  // 编辑时不回填 Token：留空表示保持原 Token 不变
  serverForm.token = ''
  serverForm.parent_dirs = (target.parent_dirs ?? []).join('\n')
  serverForm.skip_validation = false
  serverDialogVisible.value = true
}

/** 解析父级目录输入（每行一个路径，去空白去重）。 */
function parseParentDirs(): string[] {
  const dirs: string[] = []
  for (const line of serverForm.parent_dirs.split('\n')) {
    const path = line.trim()
    if (path && !dirs.includes(path)) dirs.push(path)
  }
  return dirs
}

async function handleTestConnection() {
  const serverUrl = serverForm.server_url.trim()
  if (!serverUrl) {
    ElMessage.warning('请填写服务器地址')
    return
  }
  testingConnection.value = true
  try {
    const result = await openlistApi.testServerConnection({
      server_url: serverUrl,
      token: serverForm.token.trim() || undefined,
      // 编辑已有服务器且 Token 留空时，后端用已保存的 Token 测试
      server_id: editingServerId.value ?? undefined
    })
    ElMessage.success(result.data.message)
  } catch {
    /* 拦截器提示 */
  } finally {
    testingConnection.value = false
  }
}

async function handleSaveServer() {
  if (!serverForm.server_url.trim()) {
    ElMessage.warning('请填写服务器地址')
    return
  }
  const parentDirs = parseParentDirs()
  savingServer.value = true
  try {
    if (editingServerId.value != null) {
      await openlistApi.updateServer(editingServerId.value, {
        server_url: serverForm.server_url.trim(),
        token: serverForm.token.trim() || undefined,
        parent_dirs: parentDirs,
        skip_validation: serverForm.skip_validation
      })
    } else {
      await openlistApi.createServer({
        server_url: serverForm.server_url.trim(),
        token: serverForm.token.trim() || undefined,
        parent_dirs: parentDirs,
        skip_validation: serverForm.skip_validation
      })
    }
    ElMessage.success('服务器配置已保存')
    serverDialogVisible.value = false
    await load()
    await checkServerStatus()
  } catch {
    /* 拦截器提示 */
  } finally {
    savingServer.value = false
  }
}

/** 手动刷新该服务器所有父级目录的一级子目录缓存。 */
async function handleRefreshCache(target: OpenListServer) {
  refreshingCache.value = true
  try {
    const dirs = target.parent_dirs ?? []
    const paths: Array<string | undefined> = dirs.length ? dirs : [undefined]
    const results = await Promise.all(paths.map(p => openlistApi.refreshServerDirs(target.id, p)))
    const total = results.reduce((sum, r) => sum + (r.data.count ?? 0), 0)
    ElMessage.success(
      dirs.length
        ? `目录缓存已刷新（${results.length} 个父级目录，共 ${total} 个子目录）`
        : `目录缓存已刷新（共 ${total} 个子目录）`
    )
    await checkServerStatus()
  } catch {
    /* 拦截器提示 */
  } finally {
    refreshingCache.value = false
  }
}

/** 复制服务器地址或路径到剪贴板。 */
async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择文本复制')
  }
}

async function handleDeleteServer(target: OpenListServer) {
  const ok = await confirmDanger({
    title: '删除服务器',
    message: `删除服务器「${target.server_url}」？该操作不可恢复。`,
    confirmText: '删除'
  })
  if (!ok) return
  try {
    await openlistApi.deleteServer(target.id)
    ElMessage.success('已删除')
    await load()
    await checkServerStatus()
  } catch {
    /* 拦截器提示 */
  }
}

function openEditFormats() {
  const current = config.value
  if (!current) return
  formatForm.video_formats = current.video_formats ?? ''
  formatForm.subtitle_formats = current.subtitle_formats ?? ''
  formatDrawerVisible.value = true
}

/** 只提交视频/字幕格式：后端其余字段为 None 时保持原值，不会覆盖运行参数。 */
async function handleSaveFormats() {
  savingFormats.value = true
  try {
    await openlistApi.updateConfig({
      video_formats: formatForm.video_formats.trim(),
      subtitle_formats: formatForm.subtitle_formats.trim()
    })
    ElMessage.success('格式设置已保存')
    formatDrawerVisible.value = false
    await load()
  } catch {
    /* 拦截器提示 */
  } finally {
    savingFormats.value = false
  }
}

onMounted(async () => {
  await load()
  await checkServerStatus()
  // 页面停留期间定时刷新服务器状态（60s）
  statusTimer = window.setInterval(() => {
    void checkServerStatus()
  }, 60000)
})

onUnmounted(() => {
  if (statusTimer !== undefined) {
    window.clearInterval(statusTimer)
    statusTimer = undefined
  }
})

defineExpose({ reload: load })
</script>

<template>
  <div class="page config-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">连接与格式</h1>
        <p class="page-desc">
          服务器连接、视频与字幕格式、生成设置。服务器全局唯一，任务保存时自动绑定；格式与生成设置对全部任务生效。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn--sm btn--ghost" type="button" :disabled="loading" @click="load">
          <el-icon :size="14"><Refresh /></el-icon>
          刷新
        </button>
      </div>
    </div>

    <div class="cfg-grid">
      <!-- 服务器 -->
      <section v-loading="loading" class="panel">
        <div class="panel-head">
          <div class="panel-title">
            服务器
            <span class="server-head-status">
              <span class="dot" :class="`dot--${serverStatus === 'none' ? 'idle' : serverStatus}`" />
              <span class="panel-sub">{{ serverStatusText }}</span>
            </span>
          </div>
          <div v-if="server" class="head-actions">
            <button class="btn btn--sm" type="button" :disabled="refreshingCache" @click="handleRefreshCache(server)">
              <el-icon :size="14"><Refresh /></el-icon>
              刷新缓存
            </button>
            <button class="btn btn--sm" type="button" @click="openEditServer(server)">
              <el-icon :size="14"><Edit /></el-icon>
              编辑
            </button>
            <button class="btn btn--sm btn--danger" type="button" @click="handleDeleteServer(server)">
              <el-icon :size="14"><Delete /></el-icon>
              删除
            </button>
          </div>
        </div>

        <div class="panel-body">
          <template v-if="server">
            <div class="server-url">
              <span class="u">{{ server.server_url }}</span>
              <button
                class="btn btn--icon btn--sm btn--ghost"
                type="button"
                title="复制地址"
                @click="copyText(server.server_url)"
              >
                <el-icon :size="14"><CopyDocument /></el-icon>
              </button>
            </div>

            <dl class="kv-list">
              <div class="kv">
                <dt>访问 Token</dt>
                <dd>
                  <span class="pill" :class="server.has_token ? 'pill--success' : 'pill--fail'">
                    <i />
                    {{ server.has_token ? '已配置' : '未配置' }}
                  </span>
                </dd>
              </div>
              <div class="kv">
                <dt>父级目录</dt>
                <dd>
                  <div v-if="server.parent_dirs?.length" class="dir-chips">
                    <span v-for="dir in server.parent_dirs" :key="dir" class="chip chip--mono">{{ dir }}</span>
                  </div>
                  <span v-else class="dim">未配置父级目录</span>
                </dd>
              </div>
            </dl>

            <div class="cache-line">
              <span class="dot dot--idle" />
              目录缓存由「刷新缓存」重建；父级目录可在编辑中修改。
            </div>
          </template>

          <div v-else-if="!loading" class="empty cfg-empty">
            <div class="ico">
              <el-icon :size="24"><Connection /></el-icon>
            </div>
            <h4>尚未配置 OpenList 服务器</h4>
            <p>填写服务器地址与 Token 后即可拉取云端目录、建任务并生成 STRM。</p>
            <div class="acts">
              <button class="btn btn--sm btn--primary" type="button" @click="openCreateServer">
                <el-icon :size="14"><Plus /></el-icon>
                新增服务器
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 视频与字幕格式 -->
      <section class="panel">
        <div class="panel-head">
          <div class="panel-title">
            视频与字幕格式
            <span class="panel-sub">扫描时按扩展名识别</span>
          </div>
          <button class="btn btn--sm" type="button" :disabled="!config" @click="openEditFormats">
            <el-icon :size="14"><Edit /></el-icon>
            编辑
          </button>
        </div>

        <div class="panel-body">
          <dl v-if="config" class="fmt-list">
            <div class="fmt-group">
              <span class="lb">视频格式</span>
              <div class="fmt-chips">
                <span
                  v-for="ext in (config.video_formats || '').split(',')"
                  :key="`v-${ext}`"
                  class="code-chip"
                >{{ ext.trim() || '—' }}</span>
              </div>
            </div>
            <div class="fmt-group">
              <span class="lb">字幕格式</span>
              <div class="fmt-chips">
                <span
                  v-for="ext in (config.subtitle_formats || '').split(',')"
                  :key="`s-${ext}`"
                  class="code-chip"
                >{{ ext.trim() || '—' }}</span>
              </div>
            </div>
            <div class="fmt-group fmt-hint">
              <span class="lb">识别规则</span>
              <p class="hint">扩展名不区分大小写；未列出的扩展名会被跳过，不参与 STRM 生成。</p>
            </div>
          </dl>
          <div v-else class="empty cfg-empty">
            <h4>暂无格式设置</h4>
            <p>先保存一次服务器配置。</p>
          </div>
        </div>
      </section>

      <!-- 生成设置：全宽 -->
      <GenerationSettings />
    </div>

    <!-- 服务器编辑：与原型一致改为右侧抽屉 -->
    <el-drawer
      v-model="serverDialogVisible"
      :title="editingServerId != null ? '编辑服务器' : '新增服务器'"
      size="520px"
      destroy-on-close
    >
      <el-form label-width="100px">
        <el-form-item label="服务器地址">
          <el-input v-model="serverForm.server_url" placeholder="http://192.168.199.238:5244" maxlength="512" />
          <div class="remark">OpenList/AList 等 API 地址</div>
        </el-form-item>
        <el-form-item label="访问 Token">
          <el-input
            v-model="serverForm.token"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="editingServerId != null ? '已设置，留空保持不变' : '请输入 Token'"
            maxlength="512"
          />
          <div class="remark">编辑时不回填，留空表示保持原 Token 不变</div>
        </el-form-item>
        <el-form-item label="父级目录">
          <el-input
            v-model="serverForm.parent_dirs"
            type="textarea"
            :rows="3"
            placeholder="每行一个目录，自动补全 / 前缀，如：&#10;emby/音乐&#10;电影"
          />
          <div class="remark">无需手写 /（如 emby/音乐 → /emby/音乐）；保存时校验格式、存在性与读写权限</div>
        </el-form-item>
        <el-form-item label="跳过校验">
          <el-switch v-model="serverForm.skip_validation" />
          <div class="remark">服务器暂时不可达时可跳过存在性/读写校验，格式校验始终执行</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn btn--sm" type="button" :disabled="testingConnection" @click="handleTestConnection">
            测试连通性
          </button>
          <div class="dialog-footer__right">
            <button class="btn btn--sm" type="button" @click="serverDialogVisible = false">取消</button>
            <button class="btn btn--sm btn--primary" type="button" :disabled="savingServer" @click="handleSaveServer">
              保存
            </button>
          </div>
        </div>
      </template>
    </el-drawer>

    <el-drawer v-model="formatDrawerVisible" title="编辑视频与字幕格式" size="460px" destroy-on-close>
      <el-form label-width="96px">
        <el-form-item label="视频格式">
          <el-input v-model="formatForm.video_formats" placeholder="mp4,mkv,avi,wmv,flv,mov,webm,ts" maxlength="512" />
          <div class="remark">英文逗号分隔</div>
        </el-form-item>
        <el-form-item label="字幕格式">
          <el-input v-model="formatForm.subtitle_formats" placeholder="srt,ass,ssa,sub,vtt" maxlength="512" />
          <div class="remark">英文逗号分隔</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="drawer-footer">
          <button class="btn btn--sm" type="button" @click="formatDrawerVisible = false">取消</button>
          <button class="btn btn--sm btn--primary" type="button" :disabled="savingFormats" @click="handleSaveFormats">
            保存
          </button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
.config-page {
  max-width: none;
  padding: 20px 24px 28px;
}

.cfg-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(320px, 1fr);
  gap: 16px;
  align-items: stretch;
}

.cfg-grid > .panel {
  height: 100%;
}

// 生成设置卡跨满两列（原型 .cfg-gen）
.cfg-grid > :deep(.cfg-gen) {
  grid-column: 1 / -1;
}

.head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.server-head-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.server-url {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding-bottom: 4px;
}

.server-url .u {
  color: var(--t1);
  font-family: var(--mono);
  font-size: 13px;
}

.kv-list {
  margin: 0;
}

.dir-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.cache-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
  color: var(--t4);
  font-size: 12px;
}

.fmt-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin: 0;
}

.fmt-group {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.fmt-group .lb {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--t3);
  font-size: 12px;
}

.fmt-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.fmt-chips .code-chip {
  min-width: 34px;
  text-align: center;
}

.fmt-hint {
  margin-top: auto;
}

.cfg-empty {
  padding: 34px 16px;
}

.dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.dialog-footer__right {
  display: flex;
  gap: 8px;
}

.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.remark {
  color: var(--t3);
  font-size: 12px;
  line-height: 1.55;
}

@media (max-width: 1280px) {
  .cfg-grid {
    grid-template-columns: 1fr;
  }

  .config-page {
    padding: 18px 18px 24px;
  }
}
</style>
