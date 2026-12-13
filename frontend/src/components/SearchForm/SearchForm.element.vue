<!--
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-02 11:37:40
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 搜索表单，基于 Form 补充搜索/重置按钮与事件
-->
<script setup lang="ts">
import { ElButton, ElIcon } from 'element-plus'
import { computed, ref, watch } from 'vue'
import FormElement from '../Form/Form.element.vue'
import type { SearchFormProps, SearchFormValues } from './types'

defineOptions({ name: 'SearchFormElement' })

const props = withDefaults(defineProps<SearchFormProps>(), {
  modelValue: () => ({}),
  columns: 4,
  labelWidth: 'auto',
  showReset: true,
  reverseActions: false,
  searchText: '搜索',
  resetText: '重置',
})

const emit = defineEmits<{
  'update:modelValue': [value: SearchFormValues]
  search: [value: SearchFormValues]
  reset: []
}>()

const formRef = ref<InstanceType<typeof FormElement> | null>(null)
const values = ref<SearchFormValues>({ ...props.modelValue })

/** 默认按钮渲染顺序，reverseActions 为 true 时搜索在前 */
const actionOrder = computed<Array<'reset' | 'search'>>(() =>
  props.reverseActions ? ['search', 'reset'] : ['reset', 'search'],
)

watch(
  () => props.modelValue,
  (value) => {
    values.value = { ...value }
  },
  { deep: true },
)

/** 下拉字段名集合：这些字段改动后立即触发搜索，无需再点「搜索」。 */
const selectFields = computed(() =>
  new Set(props.fields.filter((field) => field.type === 'select').map((field) => field.name)),
)

/**
 * 同步派生表单的值并触发 v-model。
 *
 * 下拉（选择框）改动后立即派发 `search`，让列表在选择瞬间按新条件重查；
 * 输入框 / 时间范围仍需点「搜索」，避免逐字输入时频繁请求。
 *
 * @param next 最新表单值
 */
function handleUpdate(next: SearchFormValues) {
  const previous = values.value
  const changed = Object.keys(next).filter((key) => next[key] !== previous[key])
  values.value = next
  emit('update:modelValue', { ...next })
  if (changed.some((key) => selectFields.value.has(key))) {
    emit('search', { ...next })
  }
}

/** 触发搜索事件，向外传递当前表单快照 */
function handleSearch() {
  emit('search', { ...values.value })
}

/**
 * 触发重置事件。
 *
 * 这里先把本地值清空并通知 v-model；使用方（`QueryTable`）收到 `reset` 后
 * 会立即把 `initialSearch` 的默认值写回，因此界面最终停在页面声明的默认条件上。
 */
function handleReset() {
  if (formRef.value) {
    formRef.value.reset({})
  } else {
    values.value = {}
    emit('update:modelValue', {})
  }
  emit('reset')
}
</script>

<template>
  <div class="search-form">
    <FormElement
      ref="formRef"
      :model-value="values"
      :fields="fields"
      :column-count="columns"
      :row-gap="rowGap"
      :label-width="labelWidth"
      footer-inline
      @update:model-value="handleUpdate"
      @submit="handleSearch"
    >
      <template #footer="{ inline }">
        <div class="search-form__actions" :class="{ 'search-form__actions--inline': inline }">
          <slot name="actions" :search="handleSearch" :reset="handleReset" :inline="inline">
            <template v-for="action in actionOrder" :key="action">
              <ElButton v-if="action === 'reset' && showReset" @click="handleReset">
                <ElIcon v-if="resetIcon"><component :is="resetIcon" /></ElIcon>
                <span v-if="resetText">{{ resetText }}</span>
              </ElButton>
              <ElButton v-else-if="action === 'search'" type="primary" native-type="submit">
                <ElIcon v-if="searchIcon"><component :is="searchIcon" /></ElIcon>
                <span v-if="searchText">{{ searchText }}</span>
              </ElButton>
            </template>
          </slot>
        </div>
      </template>
    </FormElement>
  </div>
</template>

<style scoped>
.search-form {
  width: 100%;
}

.search-form__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
}

.search-form__actions--inline {
  margin-top: 0;
}
</style>
