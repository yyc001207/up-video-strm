<!--
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-18 12:10:00
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-18 12:10:00
 * @Description: Element Plus 水印实现，基于 ElWatermark
-->
<script setup lang="ts">
import { ElWatermark } from 'element-plus'
import { computed } from 'vue'
import type { WatermarkFont, WatermarkProps } from './types'

defineOptions({ name: 'WatermarkElement' })

const props = withDefaults(defineProps<WatermarkProps>(), {
  content: 'vue-common',
  font: () => ({}),
  gap: (): [number, number] => [100, 100],
  rotate: -22,
  zIndex: 9,
})

/** 合并默认文字样式，调用方只传部分字段时其余保持默认 */
const font = computed<WatermarkFont>(() => ({
  color: 'rgba(31, 35, 41, 0.1)',
  fontSize: 14,
  ...props.font,
}))
</script>

<template>
  <ElWatermark
    :content="props.content"
    :font="font"
    :gap="props.gap"
    :offset="props.offset"
    :rotate="props.rotate"
    :z-index="props.zIndex"
    :image="props.image"
    :width="props.width"
    :height="props.height"
  >
    <slot />
  </ElWatermark>
</template>
