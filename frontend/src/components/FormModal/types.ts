/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 16:35:31
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: 表单提交弹框的配置与返回值类型，复用 Form 与 Modal 的类型
 */
import type { Component, Ref, VNode } from 'vue'
import type { FormField, FormValues } from '../Form/types'
import type { ModalActions, ModalCloseReason, ModalHandle } from '../Modal/types'

/** openFormModal 的返回值，与 Modal 一致：既是 Promise，也可调用 close / cancel / setConfirmLoading */
export type FormModalHandle<T = unknown> = ModalHandle<T>

/** 表单提交弹框底部操作集合，在 ModalActions 基础上补充表单重置 */
export interface FormModalActions<T = unknown> extends ModalActions<T> {
  /** 重置表单为 initialValues 并清空校验提示，弹框保持打开 */
  reset: () => void
}

/**
 * openFormModal 的配置。
 *
 * @typeParam T 提交成功后 Promise 的 resolve 数据类型
 */
export interface FormModalOptions<T = unknown> {
  /** 弹框标题 */
  title?: string
  /** 表单字段配置，直接复用 Form 的 FormField */
  fields: FormField[]
  /** 表单初始值，底部重置按钮恢复为这份数据 @default {} */
  initialValues?: FormValues
  /** 弹框宽度 @default 560 */
  width?: number | string
  /** 是否垂直居中 @default false */
  centered?: boolean
  /** 自定义类名，作用于弹框外层容器 */
  className?: string
  /** 点击遮罩是否关闭，表单场景默认不关闭避免误触丢失输入 @default false */
  maskClosable?: boolean
  /** 按 ESC 是否关闭 @default true */
  closeOnEsc?: boolean
  /** 每行展示的字段数，透传给 Form，推荐 1-4 @default 1 */
  columnCount?: number
  /** 字段行之间的垂直间距，透传给 Form @default 16 */
  rowGap?: number
  /** 标签位置，透传给 Form @default 'right' */
  labelPosition?: 'left' | 'right' | 'top'
  /** 标签宽度，透传给 Form @default 'auto' */
  labelWidth?: string
  /** 是否禁用整个表单 @default false */
  disabled?: boolean
  /** 确认按钮文案 @default 提交 */
  confirmText?: string
  /** 取消按钮文案 @default 取消 */
  cancelText?: string
  /** 是否显示底部重置按钮 @default true */
  showReset?: boolean
  /** 重置按钮文案 @default 重置 */
  resetText?: string
  /**
   * 底部区域：false 隐藏，函数用于通过 render 方式完全自定义，默认渲染取消/重置/提交按钮。
   * 函数接收表单操作集合（含 reset），可在返回的 VNode 上绑定任意事件；优先级低于 footerRender。
   */
  footer?: boolean | ((actions: FormModalActions<T>) => VNode)
  /**
   * 底部渲染组件：传入 Vue 组件（可使用 defineComponent + render 函数或 SFC 组件）后完全接管 footer 区域，
   * 优先级高于 footer。组件会收到 actions 属性（含 reset），可通过 emit 触发自定义事件，
   * 并在 footerProps 中传入 onXxx 监听。
   */
  footerRender?: Component
  /** footerRender 透传的 props，可传入 onXxx 监听 footerRender 组件触发的自定义事件 */
  footerProps?: Record<string, unknown>
  /** 获取 footerRender 组件通过 defineExpose 暴露的方法 */
  footerRef?: Ref<unknown>
  /**
   * 校验通过后执行提交。
   * 返回普通值时立即关闭并 resolve 该值；返回 Promise 时确认按钮保持 loading，完成后关闭并 resolve。
   * 抛错或 Promise reject 时弹框保持打开，并触发 onError。
   */
  onSubmit: (values: FormValues) => T | Promise<T>
  /** 表单校验未通过时触发，弹框保持打开且不会执行 onSubmit */
  onInvalid?: () => void
  /** onSubmit 执行失败时触发，弹框保持打开；未提供时 Promise 以该错误 reject，弹框同样保持打开 */
  onError?: (error: unknown) => void
  /** 取消或关闭时触发，reason 为 cancel（取消按钮）或 close（关闭按钮、遮罩、ESC） */
  onCancel?: (reason: ModalCloseReason) => void
}
