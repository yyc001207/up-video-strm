/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 16:47:18
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 函数式抽屉实现，基于 ElDrawer
 */
import { ElButton, ElDrawer } from 'element-plus'
import { createVNode, h, nextTick, ref, render } from 'vue'
import type { VNode } from 'vue'
import { DrawerHandledError } from './types'
import { getFloatingAppContext } from '../appContext'
import type {
  DrawerActions,
  DrawerCloseReason,
  DrawerHandle,
  DrawerInstance,
  DrawerOptions,
  DrawerPlacement,
} from './types'

/** 对外 placement 与 Element Plus direction 的映射 */
const DRAWER_DIRECTIONS: Record<DrawerPlacement, 'rtl' | 'ltr' | 'ttb' | 'btt'> = {
  right: 'rtl',
  left: 'ltr',
  top: 'ttb',
  bottom: 'btt',
}

/**
 * 以函数调用方式打开一个基于 ElDrawer 的抽屉。
 *
 * 抽屉会自动挂载到 body 下的临时容器，确认或取消后自动卸载，无需在模板中声明组件。
 * 返回值同时是 Promise 与实例方法的组合：确认时 resolve 确认数据，取消或关闭时 resolve(false)；
 * 只有 onConfirm 抛错且未提供 onError 时，Promise 才会以该错误 reject，此时抽屉保持打开。
 *
 * @typeParam T 确认后 Promise 的 resolve 数据类型，默认 unknown
 * @param options 抽屉配置，包含标题、内容、常用属性映射、确认回调与错误回调
 * @returns 带 `close`、`cancel`、`setConfirmLoading` 方法的 Promise
 *
 * @example
 * // 文本提示
 * await openDrawer({ title: '提示', content: '操作已完成' })
 *
 * @example
 * // 异步保存，执行期间确认按钮自动 loading
 * await openDrawer({
 *   title: '编辑用户',
 *   content: '抽屉内容',
 *   onConfirm: () => saveUser(),
 * })
 */
export function openDrawer<T = unknown>(options: DrawerOptions<T>): DrawerHandle<T> {
  const container = document.createElement('div')
  document.body.appendChild(container)

  const visible = ref(false)
  const confirming = ref(false)
  let opened = false
  let settled = false
  let cleaned = false

  let resolvePromise: (value: T | false | PromiseLike<T | false>) => void = () => undefined
  let rejectPromise: (reason?: unknown) => void = () => undefined

  const promise = new Promise<T | false>((resolve, reject) => {
    resolvePromise = resolve
    rejectPromise = reject
  })

  /**
   * 卸载抽屉并移除临时容器。
   * 通过 cleaned 标记保证重复调用安全，通常由 Drawer 的 closed 事件触发。
   */
  function cleanup() {
    if (cleaned) return
    cleaned = true
    render(null, container)
    container.remove()
  }

  /**
   * 关闭抽屉。
   * 如果抽屉还没有完成首次打开，直接卸载；否则先关闭抽屉，等待过渡结束后再卸载。
   */
  function closeDialog() {
    if (!opened) {
      cleanup()
      return
    }
    visible.value = false
  }

  /**
   * 以 resolve 结束抽屉生命周期，只生效一次。
   *
   * @param result 确认时返回的数据，取消或关闭时为 false
   */
  function settle(result: T | false) {
    if (settled) return
    settled = true
    resolvePromise(result)
    closeDialog()
  }

  /**
   * 以真实错误 reject Promise，但不关闭抽屉，用户可以重试或取消。
   * 仅在 onConfirm 抛错且调用方未提供 onError 时使用，避免错误被静默吞掉。
   * Promise 已经结束，之后的重试或取消不会再改变返回值。
   *
   * @param error onConfirm 抛出的错误
   */
  function fail(error: unknown) {
    rejectPromise(error)
  }

  /** 抽屉实例方法，调用方也可以直接使用 openDrawer 返回值上的同名方法 */
  const instance: DrawerInstance<T> = {
    /**
     * 手动关闭抽屉，并以传入的数据作为 Promise 的 resolve 值。
     *
     * @param result 关闭后返回给调用方的数据
     */
    close(result) {
      settle(result as T)
    },
    /** 手动取消抽屉，Promise resolve(false)，并触发 onCancel('cancel') */
    cancel() {
      dismiss('cancel')
    },
    /**
     * 手动切换确认按钮的加载状态，适用于在 onConfirm 之外自行控制异步流程。
     *
     * @param loading 是否显示加载状态
     */
    setConfirmLoading(loading) {
      confirming.value = loading
    },
  }

  /**
   * 取消或关闭抽屉，Promise resolve(false)，并通过 onCancel 回调告知关闭原因。
   *
   * @param reason cancel 表示点击取消按钮，close 表示关闭按钮、遮罩或 ESC
   */
  function dismiss(reason: DrawerCloseReason) {
    if (settled) return
    settle(false)
    options.onCancel?.(reason)
  }

  /** 处理关闭按钮、点击遮罩与 ESC 触发的关闭，统一以 close 作为关闭原因 */
  function handleCancel() {
    dismiss('close')
  }

  /**
   * 执行确认逻辑。
   * 未配置 onConfirm 时立即 resolve；配置后等待其返回值，期间确认按钮保持 loading。
   * onConfirm 抛错时恢复按钮状态并回调 onError，抽屉保持打开；
   * 未提供 onError 时以该错误 reject，抽屉保持打开，用户可以重试或取消。
   */
  async function handleConfirm() {
    if (settled || confirming.value) return
    if (!options.onConfirm) {
      settle(undefined as T)
      return
    }
    confirming.value = true
    try {
      const result = await options.onConfirm(instance)
      confirming.value = false
      settle(result)
    } catch (error) {
      confirming.value = false
      // 派生组件用该类型表示错误已处理：保持抽屉打开，不触发 onError，也不改变 Promise 状态
      if (error instanceof DrawerHandledError) return
      if (options.onError) {
        options.onError(error)
        return
      }
      fail(error)
    }
  }

  /**
   * 暴露给自定义 footer 的操作集合。
   * confirmLoading 使用 getter，保证每次渲染读取到最新的加载状态。
   */
  const actions: DrawerActions<T> = {
    confirm: handleConfirm,
    cancel: () => instance.cancel(),
    close: (result) => instance.close(result),
    setConfirmLoading: instance.setConfirmLoading,
    get confirmLoading() {
      return confirming.value
    },
  }

  /**
   * 将内容转换为默认插槽内容。
   * 优先渲染 contentComponent，并通过 contentProps 透传参数、contentRef 绑定组件 ref；
   * 未提供组件时渲染 content（字符串或 VNode）。
   *
   * @returns 可渲染的字符串、VNode，未传内容时返回 null
   */
  function renderContent(): string | VNode | null {
    const { content, contentComponent, contentProps, contentRef } = options
    if (contentComponent) {
      const props = contentRef ? { ...contentProps, ref: contentRef } : contentProps
      return h(contentComponent, props)
    }
    if (content === undefined) return null
    return content
  }

  /**
   * 渲染默认底部按钮。
   * footer 为函数时完全交给调用方；footer 为 false 时不会注册该插槽，此处返回 null 作为兜底。
   *
   * @returns 底部 VNode 或 null
   */
  function renderFooter(): VNode | null {
    if (options.footerRender) {
      const footerProps = options.footerRef
        ? { ...options.footerProps, actions, ref: options.footerRef }
        : { ...options.footerProps, actions }
      return h(options.footerRender, footerProps)
    }
    if (typeof options.footer === 'function') return options.footer(actions)
    return h(
      'div',
      { style: { display: 'flex', justifyContent: 'flex-end', gap: '8px' } },
      [
        options.showCancel === false
          ? null
          : h(ElButton, { onClick: actions.cancel }, () => options.cancelText ?? '取消'),
        ...(options.extraFooterButtons ?? []).map((button) =>
          h(
            ElButton,
            {
              key: button.text,
              type: button.type,
              disabled: button.disabled,
              onClick: () => button.onClick?.(actions),
            },
            () => button.text,
          ),
        ),
        h(
          ElButton,
          { type: 'primary', loading: confirming.value, onClick: handleConfirm },
          () => options.confirmText ?? '确定',
        ),
      ],
    )
  }

  /** 注册默认内容插槽；未隐藏底部时再注册 footer 插槽 */
  const slots: Record<string, () => unknown> = { default: renderContent }
  if (options.footer !== false) {
    slots.footer = renderFooter
  }

  /**
   * 宿主组件：把外部配置与响应式状态转换为 ElDrawer 的 props 与插槽。
   * 使用组件而非一次性 VNode，确保 visible、confirming 变化时能触发重新渲染。
   */
  const vnode = createVNode({
    name: 'VcDrawerElementHost',
    setup() {
      return () =>
        h(
          ElDrawer,
          {
            modelValue: visible.value,
            title: options.title,
            size: options.size ?? 400,
            direction: DRAWER_DIRECTIONS[options.placement ?? 'right'],
            modal: options.mask ?? true,
            closeOnClickModal: options.maskClosable ?? true,
            closeOnPressEscape: options.closeOnEsc ?? true,
            showClose: options.showClose ?? true,
            appendToBody: true,
            class: options.className,
            'onUpdate:modelValue': (value: boolean) => {
              if (!value) handleCancel()
            },
            onClosed: cleanup,
          },
          slots,
        )
    },
  })

  // 绑定应用上下文，使内容组件与 footerRender 能解析全局组件、指令与路由 / Pinia 注入
  vnode.appContext = getFloatingAppContext()
  // 先挂载宿主组件，下一帧再打开，保证 Drawer 的打开过渡能正常触发
  render(vnode, container)
  nextTick(() => {
    // 挂载期间已被 close/cancel 时不再打开
    if (settled) return
    opened = true
    visible.value = true
  })

  // Promise 上挂载实例方法，既可以直接 await，也可以通过 handle.close() 手动关闭
  return Object.assign(promise, {
    close: instance.close,
    cancel: instance.cancel,
    setConfirmLoading: instance.setConfirmLoading,
  }) as DrawerHandle<T>
}
