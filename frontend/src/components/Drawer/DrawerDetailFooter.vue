<script setup lang="ts">
/**
 * 运行记录「明细 / 日志」抽屉的统一底部：
 * 左侧「打开日志文件夹」，右侧「关闭」与「查看运行详情」。
 */
import { ElIcon } from 'element-plus'
import { FolderOpened } from '@element-plus/icons-vue'

/** 底部按钮实际使用的操作集合（兼容任意泛型参数的 DrawerActions） */
interface FooterActions {
  cancel: () => void
}

defineProps<{
  /** 浮层注入的操作集合 */
  actions: FooterActions
  /** 打开当前模块日志目录 */
  onOpenLogDir: () => void
  /** 关闭抽屉并跳转运行详情 */
  onViewRealtime: () => void
}>()
</script>

<template>
  <div class="drawer-footer drawer-detail-footer">
    <button class="btn btn--sm" type="button" @click="onOpenLogDir">
      <ElIcon :size="14"><FolderOpened /></ElIcon>
      打开日志文件夹
    </button>
    <div class="drawer-footer__right">
      <button class="btn btn--sm" type="button" @click="actions.cancel()">关闭</button>
      <button class="btn btn--sm btn--primary" type="button" @click="onViewRealtime">
        查看运行详情
      </button>
    </div>
  </div>
</template>

<style scoped>
.drawer-detail-footer {
  align-items: center;
  justify-content: space-between;
}
</style>
