<script setup lang="ts">
/**
 * 「连接与格式 · 生成设置」卡片。
 *
 * 由任务页迁移而来：默认运行参数全局生效，任务未单独设置时使用。
 * 卡片只读展示，点「编辑」在抽屉中修改（保存后刷新 openlist store）。
 */
import { computed, onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { Edit } from '@element-plus/icons-vue'

import { openlistApi } from '@/api/openlist'
import { openDrawer } from '@/components/Drawer/Drawer.element'
import DrawerFormFooter from '@/components/Drawer/DrawerFormFooter.vue'
import { useOpenlistStore } from '@/stores/openlist'
import GenerationSettingsDrawer from './GenerationSettingsDrawer.vue'

const store = useOpenlistStore()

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

/** 打开编辑抽屉，保存与刷新逻辑由 onConfirm 统一处理。 */
function openEditDrawer() {
  const current = store.config
  form.max_concurrent = current?.max_concurrent || 1
  form.pause_count = current?.pause_count || 50
  form.pause_time = current?.pause_time || '0,3,5'
  form.disable_ssl_verify = current?.disable_ssl_verify ?? false
  form.output_dir_prefix = current?.output_dir_prefix ?? ''
  form.output_root = current?.output_root ?? ''
  form.openlist_remote_prefix = current?.openlist_remote_prefix ?? ''
  openDrawer<void>({
    title: '编辑生成设置',
    size: 520,
    contentComponent: GenerationSettingsDrawer,
    contentProps: { form, onPick: pickOutputRoot },
    footerRender: DrawerFormFooter,
    footerProps: { confirmText: '保存' },
    onConfirm: async instance => {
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
      instance.close()
      await store.fetchConfig()
    },
    onError: () => {
      /* 错误提示由请求拦截器统一处理，抽屉保持打开 */
    }
  })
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
      <button class="btn btn--sm" type="button" :disabled="!configured" @click="openEditDrawer">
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
          <button class="btn btn--sm btn--primary" type="button" @click="openEditDrawer">
            <el-icon :size="14"><Edit /></el-icon>
            配置生成设置
          </button>
        </div>
      </div>
    </div>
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

@media (max-width: 1100px) {
  .gen-grid {
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  }

  .gen-item:nth-child(7):last-child {
    grid-column: auto;
  }
}
</style>
