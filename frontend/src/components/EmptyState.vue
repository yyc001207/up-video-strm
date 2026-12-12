<script setup lang="ts">
/** 空态：图标块 + 标题 + 一句说明 + 至多一个主行动（对齐原型 .empty）。 */
import { ArrowRight, Box } from '@element-plus/icons-vue'

withDefaults(
  defineProps<{
    title: string
    description?: string
    actionText?: string
    /** 紧凑模式用于卡片内的小空态。 */
    compact?: boolean
  }>(),
  { description: '', actionText: '', compact: false }
)

const emit = defineEmits<{ action: [] }>()
</script>

<template>
  <div class="empty" :class="{ 'empty--compact': compact }">
    <div class="ico">
      <slot name="icon">
        <el-icon :size="24"><Box /></el-icon>
      </slot>
    </div>
    <h4>{{ title }}</h4>
    <p v-if="description">{{ description }}</p>
    <div v-if="actionText || $slots.actions" class="acts">
      <button v-if="actionText" class="btn btn--sm btn--primary" type="button" @click="emit('action')">
        {{ actionText }}
        <el-icon :size="14"><ArrowRight /></el-icon>
      </button>
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped lang="scss">
.empty--compact {
  padding: 32px 16px;
}

.empty--compact .ico {
  width: 42px;
  height: 42px;
  border-radius: 12px;
}

.empty--compact .ico :deep(svg) {
  width: 20px;
  height: 20px;
}
</style>
