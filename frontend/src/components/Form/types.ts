/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 11:26:40
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: 配置式表单的字段、校验规则与组件 props 类型
 */
/** 配置式表单支持的字段类型 */
export type FormFieldType =
  | 'input'
  | 'search'
  | 'textarea'
  | 'number'
  | 'switch'
  | 'select'
  | 'radio'
  | 'checkbox'
  | 'date'
  | 'dateRange'
  | 'datetime'
  | 'time'
  | 'cascader'
  | 'treeSelect'
  | 'slider'
  | 'rate'
  | 'autocomplete'
  | 'mention'
  | 'transfer'

/** 选项，cascader / treeSelect 通过 children 表达层级 */
export interface FormFieldOption {
  label: string
  value: string
  /** 子选项，cascader / treeSelect 使用 */
  children?: FormFieldOption[]
  /** 是否禁用 */
  disabled?: boolean
  /** 允许各 UI 库的 Cascader / TreeSelect 扩展字段 */
  [key: string]: unknown
}

/** 表单值：文本为字符串，数字为 number，开关为布尔值，多选与日期范围为字符串数组 */
export type FormValue = string | number | boolean | string[] | undefined

export type FormValues = Record<string, FormValue>

/**
 * 自定义校验函数。
 * 校验通过时不返回内容；抛出 Error 或在 Promise 中 reject 表示失败，错误信息作为提示文案。
 */
export type FormFieldValidator = (value: unknown, values: FormValues) => void | Promise<void>

/** 内置校验规则，一条规则只表达一种校验 */
export interface FormFieldRule {
  /** 是否必填 */
  required?: boolean
  /** 校验失败提示，未设置时按规则自动生成 */
  message?: string
  /** 文本最小长度，input / textarea 使用 */
  min?: number
  /** 文本最大长度，input / textarea 使用 */
  max?: number
  /** 正则校验，input 使用 */
  pattern?: RegExp
  /** 自定义校验，可读取当前表单值做条件判断 */
  validator?: FormFieldValidator
}

/** UI 组件库原生校验规则，结构由对应组件库决定 */
export type FormNativeRule = object

/** 单个表单字段的配置 */
export interface FormField {
  /** 字段名，对应 modelValue 的 key，同一份配置内需唯一 */
  name: string
  /** 标签文案 */
  label: string
  /** 字段类型 */
  type: FormFieldType
  /** 占位提示，未设置时按字段类型自动生成 */
  placeholder?: string
  /** 字段占用的栅格数，未设置时按 columns 均分 */
  span?: number
  /** 是否禁用，函数形式可依赖当前表单值 */
  disabled?: boolean | ((values: FormValues) => boolean)
  /** 是否显示，返回 false 时字段不渲染也不参与校验 */
  visible?: (values: FormValues) => boolean
  /**
   * 字段值变化后触发。
   * 返回的对象会合并到表单，用于「选择 A 后自动带出 B」这类联动赋值。
   */
  onChange?: (value: FormValue, values: FormValues) => FormValues | void
  /** 最小值，number / slider 使用；slider 默认 0 */
  min?: number
  /** 最大值，number / slider / rate 使用；slider 默认 100，rate 默认 5 */
  max?: number
  /** 步长，number / slider 使用；rate 传 0.5 时支持半星 */
  step?: number
  /** 内置常用校验规则 */
  rules?: FormFieldRule[]
  /** UI 库原生校验规则，与内置规则同时生效 */
  nativeRules?: FormNativeRule[]
  /** 静态选项，select / radio / checkbox / cascader / treeSelect / autocomplete / mention / transfer 使用 */
  options?: FormFieldOption[]
  /** 异步加载选项，接收当前表单值，可依赖其他字段；结果会覆盖 options */
  loadOptions?: (values: FormValues) => Promise<FormFieldOption[]>
  /** 依赖的字段名，依赖值变化时重新加载选项，未设置时只加载一次 */
  reloadOn?: string[]
  /** 异步选项加载完成后触发，返回的对象会合并到表单，可用于选中默认选项 */
  onOptionsLoaded?: (options: FormFieldOption[], values: FormValues) => FormValues | void
  /** 异步加载选项失败时触发 */
  onOptionsError?: (error: unknown) => void
}

export interface FormProps {
  /** 字段配置 */
  fields: FormField[]
  /** 当前表单值，支持 v-model */
  modelValue?: FormValues
  /** 每行展示的字段数，推荐 1-4，支持 1-24，避免与表格列配置 columns 混淆 @default 1 */
  columnCount?: number
  /** 字段行之间的垂直间距，单位 px @default 24 */
  rowGap?: number
  /** 标签位置 @default 'right' */
  labelPosition?: 'left' | 'right' | 'top'
  /** 标签宽度，labelPosition 为 left / right 时生效 @default 'auto' */
  labelWidth?: string
  /** 是否禁用整个表单 @default false */
  disabled?: boolean
  /**
   * footer 插槽是否放进最后一行剩余栅格。
   * 剩余栅格大于 0 时与最后一行字段同行，否则回到下一行。
   * 插槽作用域参数 inline 表示当前是否同行，可用于调整间距。
   * @default false
   */
  footerInline?: boolean
}
