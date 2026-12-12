<script setup lang="ts">
/**
 * 搜索输入框：Element Plus `el-input` + 右侧搜索按钮。
 *
 * 全站搜索框统一走这里，避免各页面各写一个原生 input。
 * - 输入即回传（`update:modelValue`），回车或点右侧图标触发 `search`。
 * - 保留 Element Plus 的清除按钮与禁用态，样式由 `styles/element-reset.scss` 统一提供。
 */
import { Search } from '@element-plus/icons-vue'

const props = withDefaults(
  defineProps<{
    modelValue?: string
    placeholder?: string
    disabled?: boolean
    /** 是否显示清除按钮 @default true */
    clearable?: boolean
    /** 尺寸，small 用于工具条与表格内的紧凑搜索 @default 'default' */
    size?: 'default' | 'small'
  }>(),
  { modelValue: '', placeholder: '搜索', disabled: false, clearable: true, size: 'default' }
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  search: [value: string]
}>()

function update(value: string): void {
  emit('update:modelValue', value)
}

function submit(): void {
  if (props.disabled) return
  emit('search', props.modelValue)
}
</script>

<template>
  <el-input
    class="search-input"
    :class="{ 'search-input--small': size === 'small' }"
    :model-value="modelValue"
    :placeholder="placeholder"
    :disabled="disabled"
    :clearable="clearable"
    @update:model-value="update"
    @keyup.enter="submit"
    @clear="update('')"
  >
    <template #suffix>
      <button
        class="search-input__btn"
        type="button"
        :disabled="disabled"
        aria-label="搜索"
        @click="submit"
      >
        <el-icon :size="15"><Search /></el-icon>
      </button>
    </template>
  </el-input>
</template>

<style scoped lang="scss">
.search-input {
  width: 100%;
}

.search-input :deep(.el-input__wrapper) {
  padding-right: 4px;
}

.search-input__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: 0;
  border-radius: var(--r-xs);
  background: transparent;
  color: var(--t4);
  cursor: pointer;
  transition:
    background 0.14s var(--ease),
    color 0.14s var(--ease);
}

.search-input__btn:hover:not(:disabled) {
  background: var(--brand-soft);
  color: var(--brand);
}

.search-input__btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.search-input--small :deep(.el-input__wrapper) {
  min-height: 32px;
}
</style>
