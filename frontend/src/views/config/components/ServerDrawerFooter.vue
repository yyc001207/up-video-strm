<script setup lang="ts">
/**
 * 服务器抽屉底部：左侧「测试连通性」，右侧「取消 / 保存」。
 * 保存按钮的加载态取自 actions.confirmLoading，测试按钮的禁用态取自页面的响应式 state。
 */
interface FooterActions {
  confirm: () => void
  cancel: () => void
  confirmLoading: boolean
}

defineProps<{
  actions: FooterActions
  state: { testing: boolean }
  onTest: () => void
}>()
</script>

<template>
  <div class="dialog-footer">
    <button class="btn btn--sm" type="button" :disabled="state.testing" @click="onTest">
      测试连通性
    </button>
    <div class="dialog-footer__right">
      <button class="btn btn--sm" type="button" @click="actions.cancel()">取消</button>
      <button
        class="btn btn--sm btn--primary"
        type="button"
        :disabled="actions.confirmLoading"
        @click="actions.confirm()"
      >
        保存
      </button>
    </div>
  </div>
</template>

<style scoped lang="scss">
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
</style>
