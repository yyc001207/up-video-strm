/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 16:47:03
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: 函数式抽屉的共享类型，定义关闭原因、实例方法与 Promise 返回值
 */
import type { Component, Ref, VNode } from 'vue'

/**
 * 基础内容类型：普通文本或 VNode（h() / JSX 编译结果）。
 * 如果内容是一个 Vue 组件，请使用 contentComponent 传入。
 */
export type DrawerContent = string | VNode

/** 关闭原因：cancel 表示点击取消按钮；close 表示关闭按钮、遮罩或 ESC */
export type DrawerCloseReason = 'cancel' | 'close'

/**
 * 派生组件使用的错误标记：onConfirm 抛出该错误时视为已处理。
 * 抽屉保持打开，不触发 onError，Promise 保持 pending，等待用户重试或取消。
 *
 * @example
 * onConfirm: async () => {
 *   if (!(await form.validate())) throw new DrawerHandledError('表单校验未通过')
 * }
 */
export class DrawerHandledError extends Error {
  constructor(message = '操作已处理') {
    super(message)
    this.name = 'DrawerHandledError'
  }
}

/** 抽屉弹出方向 */
export type DrawerPlacement = 'right' | 'left' | 'top' | 'bottom'

/** 自定义底部按钮可用的操作集合 */
export interface DrawerActions<T = unknown> {
  /** 触发确认，等价于点击默认确认按钮，会执行 onConfirm 并处理异步加载 */
  confirm: () => void
  /** 取消并 resolve(false)，等价于点击默认取消按钮 */
  cancel: () => void
  /** 手动关闭并 resolve 指定结果，不触发 onCancel */
  close: (result?: T) => void
  /** 手动切换确认按钮的加载状态 */
  setConfirmLoading: (loading: boolean) => void
  /** 当前确认按钮是否处于加载状态，可用于禁用自定义按钮 */
  confirmLoading: boolean
}

/** 默认底部中的额外按钮配置，渲染在取消与确认按钮之间 */
export interface DrawerFooterButton<T = unknown> {
  /** 按钮文案，同时作为列表渲染的 key，需保持唯一 */
  text: string
  /** 按钮类型：default 普通、primary 主按钮、danger 危险操作 @default 'default' */
  type?: 'default' | 'primary' | 'danger'
  /** 是否禁用 @default false */
  disabled?: boolean
  /**
   * 点击回调。
   *
   * @param actions 抽屉操作集合，可复用确认、取消与加载状态
   */
  onClick?: (actions: DrawerActions<T>) => void
}

/**
 * 抽屉实例方法。
 * openDrawer 返回的 Promise 上也挂载了同名方法，可以直接 handle.close()。
 */
export interface DrawerInstance<T = unknown> {
  /**
   * 手动关闭抽屉，并以 result 作为 Promise 的 resolve 值。
   * 如果 T 本身可能是 false，close(false) 与取消、关闭的返回值无法区分。
   *
   * @param result 关闭后返回给调用方的数据
   */
  close: (result?: T) => void
  /** 手动取消抽屉，Promise resolve(false)，并触发 onCancel('cancel') */
  cancel: () => void
  /**
   * 手动切换确认按钮的加载状态，适用于在 onConfirm 之外自行控制异步流程。
   *
   * @param loading 是否显示加载状态
   */
  setConfirmLoading: (loading: boolean) => void
}

/**
 * openDrawer 的返回值：既是 Promise，又挂载了实例方法。
 *
 * Promise 在确认时 resolve 确认数据，取消或关闭时 resolve(false)；
 * 只有 onConfirm 抛错且未提供 onError 时才会以该错误 reject，此时抽屉保持打开。
 * reject 之后抽屉仍可正常关闭，但重试或取消不会再改变 Promise 的返回值。
 *
 * @typeParam T Promise resolve 的数据类型
 *
 * @example
 * const handle = openDrawer<{ id: number }>({ content: '内容' })
 * handle.close({ id: 1 })
 * const data = await handle
 * if (data === false) {
 *   // 用户取消或关闭
 * }
 */
export interface DrawerHandle<T = unknown> extends Promise<T | false>, DrawerInstance<T> {}

export interface DrawerOptions<T = unknown> {
  /** 抽屉标题 */
  title?: string
  /** 基础内容：普通文本或 VNode */
  content?: DrawerContent
  /** 组件内容：Vue 组件，传入后优先于 content 渲染 */
  contentComponent?: Component
  /** contentComponent 透传的 props */
  contentProps?: Record<string, unknown>
  /** 内容为组件时，通过 ref 获取 contentComponent defineExpose 的方法 */
  contentRef?: Ref<unknown>
  /** 抽屉尺寸，left / right 作为宽度，top / bottom 作为高度 @default 400 */
  size?: number | string
  /** 弹出方向 @default 'right' */
  placement?: DrawerPlacement
  /** 是否显示遮罩层 @default true */
  mask?: boolean
  /** 点击遮罩是否关闭 @default true */
  maskClosable?: boolean
  /** 按 ESC 是否关闭 @default true */
  closeOnEsc?: boolean
  /** 是否显示右上角关闭按钮 @default true */
  showClose?: boolean
  /**
   * 底部区域：false 隐藏，函数用于通过 render 方式完全自定义，默认渲染取消/确认按钮。
   * 函数接收操作集合，可在返回的 VNode 上绑定任意事件；优先级低于 footerRender。
   */
  footer?: boolean | ((actions: DrawerActions<T>) => VNode)
  /**
   * 底部渲染组件：传入 Vue 组件（可使用 defineComponent + render 函数或 SFC 组件）后完全接管 footer 区域，
   * 优先级高于 footer。组件会收到 actions 属性，可通过 emit 触发自定义事件，并在 footerProps 中传入 onXxx 监听。
   */
  footerRender?: Component
  /** footerRender 透传的 props，可传入 onXxx 监听 footerRender 组件触发的自定义事件 */
  footerProps?: Record<string, unknown>
  /** 获取 footerRender 组件通过 defineExpose 暴露的方法 */
  footerRef?: Ref<unknown>
  /** 确认按钮文案 @default 确定 */
  confirmText?: string
  /** 取消按钮文案 @default 取消 */
  cancelText?: string
  /** 是否显示取消按钮 @default true */
  showCancel?: boolean
  /** 额外底部按钮，渲染在取消与确认按钮之间，无需重写整个 footer */
  extraFooterButtons?: DrawerFooterButton<T>[]
  /** 自定义类名，作用于抽屉外层容器 */
  className?: string
  /**
   * 点击确认后执行。
   * 返回普通值时立即 resolve；返回 Promise 时确认按钮保持 loading，完成后 resolve。
   * 抛错或 Promise reject 时抽屉保持打开，并触发 onError；
   * 未提供 onError 时以该错误 reject 返回的 Promise，抽屉同样保持打开。
   * 抛出 DrawerHandledError 时视为已处理：抽屉保持打开，不触发 onError，Promise 保持 pending。
   *
   * @param instance 当前抽屉实例，可在回调内手动 close/cancel
   * @returns resolve 给调用方的数据
   */
  onConfirm?: (instance: DrawerInstance<T>) => T | Promise<T>
  /**
   * onConfirm 执行失败时触发，用于展示表单校验或请求错误。
   * 提供后调用方可在抽屉内展示错误并让用户重试；未提供时 Promise 会以该错误 reject，抽屉保持打开。
   *
   * @param error onConfirm 抛出的错误
   */
  onError?: (error: unknown) => void
  /**
   * 取消或关闭抽屉时触发，用于区分关闭原因。
   * 取消与关闭都会让 Promise resolve(false)，不会 reject。
   *
   * @param reason cancel 表示点击取消按钮，close 表示关闭按钮、遮罩或 ESC
   */
  onCancel?: (reason: DrawerCloseReason) => void
}
