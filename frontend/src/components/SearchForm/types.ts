/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-02 11:37:34
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: 搜索表单的字段、按钮与表单值类型
 */
import type { Component } from 'vue'
import type { FormField, FormFieldOption, FormValue, FormValues } from '../Form/types'

/** 搜索字段类型，直接复用 Form 的字段类型 */
export type SearchFieldType = FormField['type']

/** 下拉、单选、多选共用的选项 */
export type SearchFieldOption = FormFieldOption

/** 单个搜索字段的配置，直接复用 Form 的字段配置 */
export type SearchField = FormField

export type SearchFormValue = FormValue

export type SearchFormValues = FormValues

export interface SearchFormProps {
  /** 字段配置 */
  fields: SearchField[]
  /** 当前表单值，支持 v-model */
  modelValue?: SearchFormValues
  /** 每行展示的字段数，映射到 Form 的 columnCount，推荐 1-4 @default 4 */
  columns?: number
  /** 字段行之间的垂直间距，透传给 Form @default 24 */
  rowGap?: number
  /** 标签宽度，auto 表示按最长标签自适应 @default auto */
  labelWidth?: string
  /** 是否显示重置按钮 @default true */
  showReset?: boolean
  /** 是否反转默认按钮顺序，开启后搜索在左、重置在右 @default false */
  reverseActions?: boolean
  /** 搜索按钮文案 @default 搜索 */
  searchText?: string
  /** 重置按钮文案 @default 重置 */
  resetText?: string
  /** 搜索按钮图标组件，渲染在文案前，可传入任意图标组件 */
  searchIcon?: Component
  /** 重置按钮图标组件，渲染在文案前，可传入任意图标组件 */
  resetIcon?: Component
}
