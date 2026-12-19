<script setup lang="ts">
/**
 * 抽屉 / 弹框的「取消 + 确认」底部，配合 openDrawer / openModal 的 footerRender 使用。
 * 确认按钮的加载态取自 actions.confirmLoading，页面通过 onConfirm 异步提交即可自动联动。
 */
import { computed } from 'vue'

/** 底部按钮实际使用的操作集合（兼容任意泛型参数的 DrawerActions / ModalActions） */
interface FooterActions {
  confirm: () => void
  cancel: () => void
  confirmLoading: boolean
}

const props = withDefaults(
  defineProps<{
    /** 浮层注入的操作集合 */
    actions: FooterActions
    /** 确认按钮文案，可传函数以响应页面状态变化 @default 保存 */
    confirmText?: string | (() => string)
    /** 取消按钮文案 @default 取消 */
    cancelText?: string
    /** 是否显示取消按钮 @default true */
    showCancel?: boolean
    /** 确认按钮是否禁用，可传函数以响应页面状态变化 @default false */
    confirmDisabled?: boolean | (() => boolean)
  }>(),
  {
    confirmText: '保存',
    cancelText: '取消',
    showCancel: true,
    confirmDisabled: false,
  },
)

const resolvedConfirmText = computed(() =>
  typeof props.confirmText === 'function' ? props.confirmText() : props.confirmText,
)

const resolvedConfirmDisabled = computed(() =>
  typeof props.confirmDisabled === 'function'
    ? props.confirmDisabled()
    : props.confirmDisabled,
)
</script>

<template>
  <div class="drawer-footer">
    <button v-if="showCancel" class="btn btn--sm" type="button" @click="actions.cancel()">
      {{ cancelText }}
    </button>
    <button
      class="btn btn--sm btn--primary"
      type="button"
      :disabled="actions.confirmLoading || resolvedConfirmDisabled"
      @click="actions.confirm()"
    >
      {{ resolvedConfirmText }}
    </button>
  </div>
</template>
