<!--
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 11:26:51
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 配置式表单实现，统一渲染常用表单控件
-->
<script setup lang="ts">
import {
  ElAutocomplete,
  ElCascader,
  ElCheckbox,
  ElCheckboxGroup,
  ElCol,
  ElDatePicker,
  ElForm,
  ElFormItem,
  ElInput,
  ElInputNumber,
  ElMention,
  ElOption,
  ElRadio,
  ElRadioGroup,
  ElRate,
  ElRow,
  ElSelect,
  ElSlider,
  ElSwitch,
  ElTimePicker,
  ElTransfer,
  ElTreeSelect,
} from 'element-plus'
import type { FormInstance, FormItemRule } from 'element-plus'
import { computed, reactive, ref, watch } from 'vue'
import SearchInput from '../SearchInput.vue'
import type {
  FormField,
  FormFieldOption,
  FormFieldRule,
  FormFieldType,
  FormProps,
  FormValue,
  FormValues,
} from './types'

defineOptions({ name: 'FormElement' })

const props = withDefaults(defineProps<FormProps>(), {
  modelValue: () => ({}),
  columnCount: 1,
  rowGap: 24,
  labelPosition: 'right',
  labelWidth: 'auto',
  disabled: false,
  footerInline: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: FormValues]
  submit: [value: FormValues]
}>()

const formRef = ref<FormInstance>()

const values = reactive<FormValues>({ ...props.modelValue })

/** 挂载时的初始值，reset 未指定目标值时恢复到这份数据 */
const initialValues: FormValues = { ...props.modelValue }

watch(
  () => props.modelValue,
  (value) => {
    // 保持同一个响应式对象，组件库 Form 才能在变更事件中同步读到最新值
    Object.keys(values).forEach((key) => {
      if (!(key in value)) delete values[key]
    })
    Object.assign(values, value)
  },
  { deep: true },
)

/** 将 columnCount 限制在 1-24，保证能映射到 24 栅格 */
const normalizedColumns = computed(() => Math.min(24, Math.max(1, Math.floor(props.columnCount))))

/**
 * 每列的基础栅格数与需要多占 1 格的列数。
 * 例如 5 列时基础 4 格，前 4 列各多占 1 格，一行正好 24 格。
 */
const columnSpan = computed(() => ({
  base: Math.floor(24 / normalizedColumns.value),
  extra: 24 % normalizedColumns.value,
}))

/** 行间距样式，通过无单位 CSS 变量交给样式表换算，避免行内出现 px */
const formStyle = computed(() => ({
  '--config-form-row-gap': Math.max(0, props.rowGap),
}))

/** 需要展示的字段，visible 返回 false 的字段不渲染也不参与校验 */
const visibleFields = computed(() =>
  props.fields.filter((field) => (field.visible ? field.visible(values) : true)),
)

/**
 * 计算字段占用的栅格数，字段可通过 span 单独覆盖。
 * 非 24 约数的列数按行补齐：前 extra 列各多占 1 格，保证每行恰好 24 格。
 *
 * @param field 字段配置
 * @param index 字段在可见字段中的下标
 * @returns 1-24 之间的栅格数
 */
function fieldSpan(field: FormField, index: number): number {
  if (field.span !== undefined) return Math.min(24, Math.max(1, Math.floor(field.span)))
  const { base, extra } = columnSpan.value
  return index % normalizedColumns.value < extra ? base + 1 : base
}

/** 最后一行剩余栅格数，footerInline 为 true 时用于把 footer 放进同一行 */
const remainingSpan = computed(() => {
  const used = visibleFields.value.reduce((total, field, index) => total + fieldSpan(field, index), 0)
  const remainder = used % 24
  return remainder === 0 ? 0 : 24 - remainder
})

/**
 * 判断字段是否禁用，函数形式依赖当前表单值。
 *
 * @param field 字段配置
 * @returns 是否禁用
 */
function isFieldDisabled(field: FormField): boolean {
  if (props.disabled) return true
  if (typeof field.disabled === 'function') return field.disabled(values)
  return field.disabled === true
}

/**
 * 生成字段的默认提示文案。
 *
 * @param field 字段配置
 * @returns 输入类为「请输入」，其余为「请选择」
 */
function defaultMessage(field: FormField): string {
  const textLike = field.type === 'input'
    || field.type === 'search'
    || field.type === 'textarea'
    || field.type === 'number'
    || field.type === 'autocomplete'
    || field.type === 'mention'
  return textLike ? `请输入${field.label}` : `请选择${field.label}`
}

/**
 * 生成字段占位提示。
 *
 * @param field 字段配置
 * @returns 自定义占位提示，未设置时按字段类型生成
 */
function placeholder(field: FormField): string {
  return field.placeholder ?? defaultMessage(field)
}

/**
 * 字段校验触发时机：输入框在失焦时校验，其余控件在值变化时校验。
 *
 * @param field 字段配置
 * @returns 触发时机
 */
function ruleTrigger(field: FormField): 'blur' | 'change' {
  const textLike = field.type === 'input'
    || field.type === 'search'
    || field.type === 'textarea'
    || field.type === 'number'
    || field.type === 'autocomplete'
    || field.type === 'mention'
  return textLike ? 'blur' : 'change'
}

/**
 * 生成单条规则的提示文案。
 *
 * @param field 字段配置
 * @param rule 内置规则
 * @returns 提示文案
 */
function ruleMessage(field: FormField, rule: FormFieldRule): string {
  if (rule.message) return rule.message
  if (rule.required) return defaultMessage(field)
  if (rule.min !== undefined) return `${field.label}不能少于 ${rule.min} 个字符`
  if (rule.max !== undefined) return `${field.label}不能超过 ${rule.max} 个字符`
  if (rule.pattern) return `${field.label}格式不正确`
  return `${field.label}校验未通过`
}

/**
 * 把内置规则转换为 ElFormItem 规则，并拼接原生规则。
 *
 * @param field 字段配置
 * @returns ElFormItem 可用的规则列表
 */
function fieldRules(field: FormField): FormItemRule[] {
  const trigger = ruleTrigger(field)
  const rules: FormItemRule[] = (field.rules ?? []).map((rule) => {
    if (rule.validator) {
      return {
        trigger,
        validator: (_rule: unknown, value: unknown, callback: (error?: string | Error) => void) => {
          Promise.resolve(rule.validator?.(value, values))
            .then(() => callback())
            .catch((error: unknown) => {
              callback(error instanceof Error ? error : new Error(String(error)))
            })
        },
      }
    }
    return {
      trigger,
      required: rule.required,
      min: rule.min,
      max: rule.max,
      pattern: rule.pattern,
      message: ruleMessage(field, rule),
    }
  })
  const nativeRules = (field.nativeRules ?? []) as FormItemRule[]
  return [...rules, ...nativeRules]
}

const asyncOptions = ref<Record<string, FormFieldOption[]>>({})
const optionsLoading = ref<Record<string, boolean>>({})
const loadedFields = new Set<string>()
const optionRequestSeq = new Map<string, number>()
const dependencySnapshots = new Map<string, string>()

/**
 * 判断两个表单值是否等价，空字符串与 undefined 都表示未填写。
 *
 * @param left 当前值
 * @param right 新值
 * @returns 是否等价
 */
function isSameFormValue(left: FormValue, right: FormValue): boolean {
  if (left === right) return true
  return (left === '' && right === undefined) || (left === undefined && right === '')
}

/**
 * 把返回的字段合并到表单，返回是否有实际变化。
 *
 * @param patch 需要合并的字段
 * @returns 是否发生变化
 */
function mergeValues(patch: FormValues): boolean {
  let changed = false
  Object.entries(patch).forEach(([key, value]) => {
    if (isSameFormValue(values[key], value)) return
    values[key] = value
    changed = true
  })
  return changed
}

/**
 * 选项加载完成后同步表单值：清空已不在选项中的值，并应用 onOptionsLoaded 返回的字段。
 *
 * @param field 字段配置
 * @param options 最新选项
 */
function applyLoadedOptions(field: FormField, options: FormFieldOption[]) {
  let changed = false
  const current = values[field.name]
  if (
    typeof current === 'string' &&
    current !== '' &&
    !options.some((option) => option.value === current)
  ) {
    values[field.name] = undefined
    changed = true
  }
  const patch = field.onOptionsLoaded?.(options, { ...values })
  if (patch && mergeValues(patch)) changed = true
  if (!changed) return
  emit('update:modelValue', { ...values })
}

/**
 * 加载字段的异步选项。
 *
 * @param field 字段配置
 * @param force 是否强制重新加载，依赖字段变化时使用
 */
async function loadFieldOptions(field: FormField, force = false) {
  if (!field.loadOptions) return
  if (!force && (loadedFields.has(field.name) || optionsLoading.value[field.name])) return
  const seq = (optionRequestSeq.get(field.name) ?? 0) + 1
  optionRequestSeq.set(field.name, seq)
  loadedFields.add(field.name)
  optionsLoading.value = { ...optionsLoading.value, [field.name]: true }
  try {
    const options = await field.loadOptions({ ...values })
    // 依赖字段快速变化时，只保留最后一次请求的结果
    if (optionRequestSeq.get(field.name) !== seq) return
    asyncOptions.value = { ...asyncOptions.value, [field.name]: options }
    applyLoadedOptions(field, options)
  } catch (error) {
    if (optionRequestSeq.get(field.name) !== seq) return
    loadedFields.delete(field.name)
    field.onOptionsError?.(error)
  } finally {
    if (optionRequestSeq.get(field.name) === seq) {
      optionsLoading.value = { ...optionsLoading.value, [field.name]: false }
    }
  }
}

/**
 * 检查依赖字段的值，变化后重新加载对应选项。
 */
function syncDependentOptions() {
  props.fields.forEach((field) => {
    if (!field.reloadOn?.length) return
    const snapshot = JSON.stringify(field.reloadOn.map((name) => values[name]))
    if (dependencySnapshots.get(field.name) === snapshot) return
    dependencySnapshots.set(field.name, snapshot)
    void loadFieldOptions(field, true)
  })
}

watch(
  () => props.fields,
  (fields) => {
    fields.forEach((field) => {
      if (field.reloadOn?.length) {
        dependencySnapshots.set(
          field.name,
          JSON.stringify(field.reloadOn.map((name) => values[name])),
        )
      }
      void loadFieldOptions(field)
    })
  },
  { immediate: true },
)

watch(values, () => {
  syncDependentOptions()
})

/**
 * 获取字段最终展示的选项。
 * 配置了 loadOptions 时优先使用异步结果，请求完成前回退到静态 options。
 *
 * @param field 字段配置
 * @returns 选项列表
 */
function fieldOptions(field: FormField): FormFieldOption[] {
  if (field.loadOptions) return asyncOptions.value[field.name] ?? field.options ?? []
  return field.options ?? []
}

/**
 * 生成 ElAutocomplete 的候选回调，按输入内容过滤选项。
 *
 * @param field 字段配置
 * @returns fetch-suggestions 回调
 */
function autoCompleteFetcher(field: FormField) {
  return (query: string, callback: (items: Array<{ value: string }>) => void) => {
    const keyword = query.trim().toLowerCase()
    const items = fieldOptions(field)
      .filter((option) => !keyword || option.label.toLowerCase().includes(keyword))
      .map((option) => ({ value: option.label }))
    callback(items)
  }
}

/**
 * 生成穿梭框的数据源，key 与 label 分别对应选项的 value 与 label。
 *
 * @param field 字段配置
 * @returns ElTransfer 数据源
 */
function transferData(field: FormField) {
  return fieldOptions(field).map((option) => ({
    key: option.value,
    label: option.label,
    disabled: option.disabled === true,
  }))
}

/**
 * 判断字段的异步选项是否正在加载。
 *
 * @param field 字段配置
 * @returns 是否加载中
 */
function isOptionsLoading(field: FormField): boolean {
  return optionsLoading.value[field.name] === true
}

/**
 * 生成下拉占位提示，加载期间显示加载文案。
 *
 * @param field 字段配置
 * @returns 占位提示
 */
function selectPlaceholder(field: FormField): string {
  return isOptionsLoading(field) ? '加载中...' : placeholder(field)
}

/**
 * 归一化控件回传值：开关转为布尔值，其余字段只接受字符串。
 *
 * @param type 字段类型
 * @param value 控件回传值
 * @returns 归一化后的表单值
 */
function normalizeValue(type: FormFieldType, value: unknown): FormValue {
  if (type === 'switch') return value === true
  if (type === 'number' || type === 'slider' || type === 'rate') {
    return typeof value === 'number' ? value : undefined
  }
  if (type === 'checkbox' || type === 'dateRange' || type === 'cascader' || type === 'transfer') {
    return Array.isArray(value)
      ? value.filter((item): item is string => typeof item === 'string')
      : []
  }
  return typeof value === 'string' ? value : undefined
}

/**
 * 写入字段值并同步 v-model，供内置控件与字段插槽共用。
 *
 * @param field 字段配置
 * @param value 归一化后的表单值
 */
function applyFieldValue(field: FormField, value: FormValue) {
  values[field.name] = value
  const patch = field.onChange?.(value, { ...values })
  if (patch) mergeValues(patch)
  emit('update:modelValue', { ...values })
}

/**
 * 更新单个字段的值，并同步到 v-model。
 *
 * @param field 字段配置
 * @param value 控件回传的值
 */
function setFieldValue(field: FormField, value: unknown) {
  applyFieldValue(field, normalizeValue(field.type, value))
}

/**
 * 生成字段插槽使用的赋值函数，插槽值不做类型归一化。
 *
 * @param field 字段配置
 * @returns 接收控件值并写回表单的函数
 */
function createValueSetter(field: FormField) {
  return (value: FormValue) => applyFieldValue(field, value)
}

/** 获取字符串值，输入框、下拉与日期使用；空字符串按未填写处理，保证控件显示 placeholder */
function stringValue(field: FormField): string | undefined {
  const value = values[field.name]
  return typeof value === 'string' && value !== '' ? value : undefined
}

/** 获取开关值 */
function booleanValue(field: FormField): boolean {
  return values[field.name] === true
}

/** 获取数字值，数字输入框使用 */
function numberValue(field: FormField): number | undefined {
  const value = values[field.name]
  return typeof value === 'number' ? value : undefined
}

/** 获取数组值，多选与日期范围使用 */
function arrayValue(field: FormField): string[] {
  const value = values[field.name]
  return Array.isArray(value) ? value : []
}

/** 获取日期范围值，保证是二元组 */
function rangeValue(field: FormField): [string, string] | undefined {
  const value = values[field.name]
  return Array.isArray(value) && value.length === 2 ? [value[0], value[1]] : undefined
}

/** 触发原生表单提交，供搜索等场景接收回车 */
function handleSubmit() {
  emit('submit', { ...values })
}

/**
 * 校验全部字段，不抛出异常。
 *
 * @returns 校验通过返回 true，失败返回 false
 */
async function validate(): Promise<boolean> {
  if (!formRef.value) return false
  try {
    await formRef.value.validate()
    return true
  } catch {
    return false
  }
}

/**
 * 恢复初始值并清空校验状态。
 *
 * @param next 指定要恢复的表单值，未传时使用组件挂载时的初始值
 */
function reset(next?: FormValues) {
  const target = next ?? initialValues
  Object.keys(values).forEach((key) => {
    if (!(key in target)) delete values[key]
  })
  Object.assign(values, target)
  emit('update:modelValue', { ...values })
  // 下拉等控件会在值变化后异步触发一次校验，等校验结束后再清空提示
  setTimeout(() => {
    formRef.value?.clearValidate()
  }, 0)
}

/** 清空全部校验提示，不修改表单值 */
function clearValidate() {
  formRef.value?.clearValidate()
}

defineExpose({ validate, reset, clearValidate })
</script>

<template>
  <ElForm
    ref="formRef"
    class="config-form"
    :style="formStyle"
    :model="values"
    :label-position="labelPosition"
    :label-width="labelWidth"
    :disabled="disabled"
    @submit.prevent="handleSubmit"
  >
    <ElRow :gutter="16">
      <ElCol
        v-for="(field, index) in visibleFields"
        :key="field.name"
        :span="fieldSpan(field, index)"
        :xs="24"
      >
        <ElFormItem :label="field.label" :prop="field.name" :rules="fieldRules(field)">
          <slot
            :name="`field-${field.name}`"
            :field="field"
            :value="values[field.name]"
            :disabled="isFieldDisabled(field)"
            :set-value="createValueSetter(field)"
          >
            <SearchInput
              v-if="field.type === 'search'"
              :model-value="stringValue(field) ?? ''"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
              @search="handleSubmit"
            />
            <ElInput
              v-else-if="field.type === 'input'"
              :model-value="stringValue(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElAutocomplete
              v-else-if="field.type === 'autocomplete'"
              :model-value="stringValue(field)"
              :fetch-suggestions="autoCompleteFetcher(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElMention
              v-else-if="field.type === 'mention'"
              :model-value="stringValue(field)"
              :options="fieldOptions(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElInput
              v-else-if="field.type === 'textarea'"
              type="textarea"
              :rows="2"
              :model-value="stringValue(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElInputNumber
              v-else-if="field.type === 'number'"
              :model-value="numberValue(field)"
              :placeholder="placeholder(field)"
              :min="field.min"
              :max="field.max"
              :step="field.step"
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElSwitch
              v-else-if="field.type === 'switch'"
              :model-value="booleanValue(field)"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElSelect
              v-else-if="field.type === 'select'"
              :model-value="stringValue(field)"
              :placeholder="selectPlaceholder(field)"
              :loading="isOptionsLoading(field)"
              :disabled="isFieldDisabled(field) || isOptionsLoading(field)"
              :class="{ 'is-options-loading': isOptionsLoading(field) }"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            >
              <ElOption
                v-for="option in fieldOptions(field)"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </ElSelect>
            <ElRadioGroup
              v-else-if="field.type === 'radio'"
              :model-value="stringValue(field)"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
            >
              <ElRadio
                v-for="option in fieldOptions(field)"
                :key="option.value"
                :value="option.value"
              >
                {{ option.label }}
              </ElRadio>
            </ElRadioGroup>
            <ElCheckboxGroup
              v-else-if="field.type === 'checkbox'"
              :model-value="arrayValue(field)"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
            >
              <ElCheckbox
                v-for="option in fieldOptions(field)"
                :key="option.value"
                :value="option.value"
              >
                {{ option.label }}
              </ElCheckbox>
            </ElCheckboxGroup>
            <ElDatePicker
              v-else-if="field.type === 'date'"
              :model-value="stringValue(field)"
              type="date"
              value-format="YYYY-MM-DD"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElDatePicker
              v-else-if="field.type === 'dateRange'"
              :model-value="rangeValue(field)"
              type="daterange"
              value-format="YYYY-MM-DD"
              start-placeholder="开始日期"
              end-placeholder="结束日期"
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElDatePicker
              v-else-if="field.type === 'datetime'"
              :model-value="stringValue(field)"
              type="datetime"
              value-format="YYYY-MM-DD HH:mm:ss"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElTimePicker
              v-else-if="field.type === 'time'"
              :model-value="stringValue(field)"
              value-format="HH:mm:ss"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElCascader
              v-else-if="field.type === 'cascader'"
              :model-value="arrayValue(field)"
              :options="fieldOptions(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElTreeSelect
              v-else-if="field.type === 'treeSelect'"
              :model-value="stringValue(field)"
              :data="fieldOptions(field)"
              :placeholder="placeholder(field)"
              :disabled="isFieldDisabled(field)"
              :render-after-expand="false"
              clearable
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElTransfer
              v-else-if="field.type === 'transfer'"
              :model-value="arrayValue(field)"
              :data="transferData(field)"
              :titles="['待选', '已选']"
              filterable
              :disabled="isFieldDisabled(field)"
              style="width: 100%"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElSlider
              v-else-if="field.type === 'slider'"
              :model-value="numberValue(field)"
              :min="field.min ?? 0"
              :max="field.max ?? 100"
              :step="field.step ?? 1"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
            />
            <ElRate
              v-else
              :model-value="numberValue(field)"
              :max="field.max ?? 5"
              :allow-half="field.step === 0.5"
              :disabled="isFieldDisabled(field)"
              @update:model-value="setFieldValue(field, $event)"
            />
          </slot>
        </ElFormItem>
      </ElCol>
      <ElCol
        v-if="footerInline && remainingSpan > 0 && $slots.footer"
        :span="remainingSpan"
        :xs="24"
        class="config-form__footer-cell"
      >
        <slot name="footer" :inline="true" />
      </ElCol>
    </ElRow>
    <template v-if="$slots.footer && (!footerInline || remainingSpan === 0)">
      <slot name="footer" :inline="false" />
    </template>
  </ElForm>
</template>

<style scoped>
.config-form {
  width: 100%;
}

.config-form :deep(.el-form-item) {
  margin-bottom: calc(var(--config-form-row-gap, 24) * 1px);
}

.config-form :deep(.el-form-item__label) {
  white-space: nowrap;
}

.config-form :deep(.el-select) {
  transition: opacity 0.2s ease;
}

.config-form :deep(.el-select.is-options-loading) {
  opacity: 0.6;
}

.config-form__footer-cell {
  display: flex;
  justify-content: flex-end;
  align-items: flex-start;
}
</style>
