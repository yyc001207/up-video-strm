<script setup lang="ts">
/**
 * 「连接与格式 · 生成设置」卡片。
 *
 * 由任务页迁移而来：默认运行参数全局生效，任务未单独设置时使用。
 * 卡片只读展示，点「编辑」在抽屉中修改（保存后刷新 openlist store）。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Edit, FolderOpened } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import { useOpenlistStore } from '@/stores/openlist'

const store = useOpenlistStore()

const saving = ref(false)
const drawerVisible = ref(false)
const form = reactive({
  max_concurrent: 1,
  pause_count: 50,
  pause_time: '0,3,5',
  disable_ssl_verify: false,
  output_dir_prefix: '',
  output_root: '',
  openlist_remote_prefix: ''
})

const configured = computed(() => store.config !== null)

function openDrawer() {
  const current = store.config
  form.max_concurrent = current?.max_concurrent || 1
  form.pause_count = current?.pause_count || 50
  form.pause_time = current?.pause_time || '0,3,5'
  form.disable_ssl_verify = current?.disable_ssl_verify ?? false
  form.output_dir_prefix = current?.output_dir_prefix ?? ''
  form.output_root = current?.output_root ?? ''
  form.openlist_remote_prefix = current?.openlist_remote_prefix ?? ''
  drawerVisible.value = true
}

/** 桌面版唤起系统文件夹选择框；浏览器版没有该能力，提示手动填写。 */
async function pickOutputRoot() {
  const bridge = (
    window as unknown as {
      pywebview?: { api?: { pick_directory?: (startDir?: string) => Promise<string> } }
    }
  ).pywebview
  if (!bridge?.api?.pick_directory) {
    ElMessage.warning('当前不是桌面版，请手动填写路径')
    return
  }
  try {
    const picked = await bridge.api.pick_directory(form.output_root.trim() || '')
    if (picked) form.output_root = picked
  } catch {
    ElMessage.error('打开文件夹选择框失败')
  }
}

/** 只提交本卡字段，视频/字幕格式保持不变。 */
async function handleSave() {
  saving.value = true
  try {
    await openlistApi.updateConfig({
      max_concurrent: form.max_concurrent,
      pause_count: form.pause_count,
      pause_time: form.pause_time.trim(),
      disable_ssl_verify: form.disable_ssl_verify,
      output_dir_prefix: form.output_dir_prefix.trim(),
      output_root: form.output_root.trim(),
      openlist_remote_prefix: form.openlist_remote_prefix.trim()
    })
    ElMessage.success('生成设置已保存')
    drawerVisible.value = false
    await store.fetchConfig()
  } catch {
    /* 拦截器提示 */
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  if (!store.config) await store.fetchConfig()
})
</script>

<template>
  <section class="panel cfg-gen">
    <div class="panel-head">
      <div class="panel-title">
        生成设置
        <span class="panel-sub">全局生效，任务未单独设置时使用</span>
      </div>
      <button class="btn btn--sm" type="button" :disabled="!configured" @click="openDrawer">
        <el-icon :size="14"><Edit /></el-icon>
        编辑
      </button>
    </div>

    <div class="panel-body">
      <dl v-if="configured" class="gen-grid">
        <div class="gen-item">
          <span class="k">最大并发</span>
          <span class="v">{{ store.config?.max_concurrent || 1 }} <small>个任务</small></span>
          <span class="dim">超出排队等待</span>
        </div>
        <div class="gen-item">
          <span class="k">限流间隔</span>
          <span class="v">{{ store.config?.pause_count || 50 }} <small>个文件</small></span>
          <span class="dim">每 N 个文件暂停一次</span>
        </div>
        <div class="gen-item">
          <span class="k">限流暂停时间</span>
          <span class="v">{{ store.config?.pause_time || '0,3,5' }} <small>秒</small></span>
          <span class="dim">逗号分隔随机取一项</span>
        </div>
        <div class="gen-item">
          <span class="k">SSL 校验</span>
          <span class="v" :class="store.config?.disable_ssl_verify ? 'is-warn' : 'is-ok'">
            {{ store.config?.disable_ssl_verify ? '不校验' : '校验证书' }}
          </span>
          <span class="dim">内网自签名可关闭</span>
        </div>
        <div class="gen-item">
          <span class="k">输出目录前缀</span>
          <span class="v mono">{{ store.config?.output_dir_prefix || '—' }}</span>
          <span class="dim">拼接在输出目录前</span>
        </div>
        <div class="gen-item">
          <span class="k">输出根目录</span>
          <span class="v mono">{{ store.config?.output_root || '默认 output' }}</span>
          <span class="dim">/ 开头的输出目录相对此处</span>
        </div>
        <div class="gen-item">
          <span class="k">OpenList 远程目录前缀</span>
          <span class="v mono">{{ store.config?.openlist_remote_prefix || '—' }}</span>
          <span class="dim">自动追更比对云端文件时拼接</span>
        </div>
      </dl>

      <div v-else class="empty gen-empty">
        <p>还没有生成设置。先跑一次生成，或现在就把输出目录定下来。</p>
        <div class="acts">
          <button class="btn btn--sm btn--primary" type="button" @click="openDrawer">
            <el-icon :size="14"><Edit /></el-icon>
            配置生成设置
          </button>
        </div>
      </div>
    </div>

    <el-drawer v-model="drawerVisible" title="编辑生成设置" size="520px" destroy-on-close>
      <el-form label-width="130px">
        <el-form-item label="同时执行任务个数">
          <el-input-number v-model="form.max_concurrent" :min="1" :max="100" />
          <div class="remark">限制同时运行的任务数量，超出排队等待</div>
        </el-form-item>
        <el-form-item label="限流间隔文件数">
          <el-input-number v-model="form.pause_count" :min="1" :max="100000" />
          <div class="remark">每隔 N 个文件限流暂停一次</div>
        </el-form-item>
        <el-form-item label="限流暂停时间">
          <el-input v-model="form.pause_time" placeholder="0,3,5" maxlength="512" />
          <div class="remark">秒，逗号分隔；随机暂停其中一项；填 0 表示不限流</div>
        </el-form-item>
        <el-form-item label="禁用 SSL 验证">
          <el-switch v-model="form.disable_ssl_verify" />
          <div class="remark">默认关闭（校验证书）；内网自签名 HTTPS 时开启可禁用验证</div>
        </el-form-item>
        <el-form-item label="输出目录前缀">
          <el-input v-model="form.output_dir_prefix" placeholder="如：/volume1/media（默认空）" maxlength="128" />
          <div class="remark">快速添加任务时拼接到输出目录前，默认空则不拼接</div>
        </el-form-item>
        <el-form-item label="输出根目录">
          <div class="path-row">
            <el-input v-model="form.output_root" placeholder="留空=程序目录下 output；如 D://Media//strm" maxlength="512" />
            <button class="btn btn--sm" type="button" @click="pickOutputRoot">
              <el-icon :size="14"><FolderOpened /></el-icon>
              选择
            </button>
          </div>
          <div class="remark">任务输出目录以 / 开头时相对此目录生成；留空时相对程序目录下的 output 生成</div>
        </el-form-item>
        <el-form-item label="OpenList 远程目录前缀">
          <el-input v-model="form.openlist_remote_prefix" placeholder="如：/volume1/media（默认空）" maxlength="256" />
          <div class="remark">自动追更比对云端文件时拼接在任务输出目录前；留空表示从根目录直接匹配</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="drawer-footer">
          <button class="btn btn--sm" type="button" @click="drawerVisible = false">取消</button>
          <button class="btn btn--sm btn--primary" type="button" :disabled="saving" @click="handleSave">保存</button>
        </div>
      </template>
    </el-drawer>
  </section>
</template>

<style scoped lang="scss">
// 生成设置：4 列指标卡，第 7 项跨 2 列铺满（≤1100 回退为自适应列）
.gen-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}

.gen-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 86px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface-2);
}

.gen-item:nth-child(7):last-child {
  grid-column: span 2;
}

.gen-item .k {
  color: var(--t3);
  font-size: 12px;
}

.gen-item .v {
  color: var(--t1);
  font-size: 17px;
  font-weight: 600;
  line-height: 1.35;
  word-break: break-all;
}

.gen-item .v small {
  color: var(--t4);
  font-size: 12px;
  font-weight: 400;
}

.gen-item .v.mono {
  font-family: var(--mono);
  font-size: 13px;
  font-weight: 500;
}

.gen-item .v.is-ok {
  color: var(--success);
}

.gen-item .v.is-warn {
  color: var(--warning);
}

.gen-item .dim {
  color: var(--t4) !important;
  font-size: 11.5px;
  line-height: 1.4;
}

.gen-empty {
  padding: 28px 24px;
}

.path-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.path-row :deep(.el-input) {
  flex: 1;
}

.remark {
  color: var(--t3);
  font-size: 12px;
  line-height: 1.55;
}

.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 1100px) {
  .gen-grid {
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  }

  .gen-item:nth-child(7):last-child {
    grid-column: auto;
  }
}
</style>
