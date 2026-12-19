/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 16:35:38
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 表单提交弹框，组合 Modal 与 Form 处理校验与提交
 */
import { h, ref } from 'vue'
import FormElement from '../Form/Form.element.vue'
import type { FormValues } from '../Form/types'
import { openModal } from '../Modal/Modal.element'
import { ModalHandledError } from '../Modal/types'
import type { ModalActions } from '../Modal/types'
import type { FormModalActions, FormModalHandle, FormModalOptions } from './types'

/**
 * 以函数调用方式打开一个带配置式表单的提交弹框，基于 ElDialog 与 Form 实现。
 *
 * 弹框底部内置重置按钮；点击提交后先校验表单，校验通过执行 onSubmit，
 * 异步提交期间提交按钮保持 loading，成功后关闭弹框并 resolve 提交结果。
 * 提交失败且未提供 onError 时，Promise 会以该错误 reject，弹框保持打开。
 *
 * @typeParam T 提交成功后 Promise 的 resolve 数据类型，默认 unknown
 * @param options 弹框与表单配置
 * @returns 带 `close`、`cancel`、`setConfirmLoading` 方法的 Promise；取消或关闭时 resolve(false)
 *
 * @example
 * const data = await openFormModal({
 *   title: '新建用户',
 *   fields: [
 *     { name: 'name', label: '姓名', type: 'input', rules: [{ required: true }] },
 *   ],
 *   onSubmit: (values) => createUser(values),
 * })
 */
export function openFormModal<T = unknown>(options: FormModalOptions<T>): FormModalHandle<T> {
  const formRef = ref<InstanceType<typeof FormElement> | null>(null)
  /** 表单当前值，由 Form 的 update:modelValue 事件持续同步 */
  let values: FormValues = { ...options.initialValues }

  /** 重置表单，供自定义底部调用 */
  function resetForm() {
    formRef.value?.reset()
  }

  /**
   * 在弹框操作集合基础上补充表单重置。
   * confirmLoading 通过 getter 转发，保证自定义底部读取时仍能响应加载状态变化。
   *
   * @param actions 弹框操作集合
   * @returns 含 reset 的表单弹框操作集合
   */
  function withReset(actions: ModalActions<T>): FormModalActions<T> {
    return {
      confirm: actions.confirm,
      cancel: actions.cancel,
      close: actions.close,
      setConfirmLoading: actions.setConfirmLoading,
      get confirmLoading() {
        return actions.confirmLoading
      },
      reset: resetForm,
    }
  }

  /**
   * 构造自定义底部。
   * footerRender 渲染组件优先于 footer 渲染函数，二者都会收到含 reset 的操作集合；
   * footerRender 的 props 支持 onXxx 监听组件 emit 的自定义事件。
   *
   * @returns 传给 openModal 的 footer 配置
   */
  function createFooter() {
    if (options.footer === false) return false
    if (options.footerRender) {
      const FooterRender = options.footerRender
      return (actions: ModalActions<T>) => {
        const footerProps = options.footerRef
          ? { ...options.footerProps, actions: withReset(actions), ref: options.footerRef }
          : { ...options.footerProps, actions: withReset(actions) }
        return h(FooterRender, footerProps)
      }
    }
    const footer = options.footer
    if (typeof footer === 'function') {
      return (actions: ModalActions<T>) => footer(withReset(actions))
    }
    return undefined
  }

  return openModal<T>({
    title: options.title,
    width: options.width ?? 560,
    centered: options.centered,
    maskClosable: options.maskClosable ?? false,
    closeOnEsc: options.closeOnEsc,
    className: options.className,
    onCancel: options.onCancel,
    footer: createFooter(),
    contentComponent: FormElement,
    contentRef: formRef,
    contentProps: {
      fields: options.fields,
      modelValue: { ...options.initialValues },
      columnCount: options.columnCount,
      rowGap: options.rowGap,
      labelPosition: options.labelPosition,
      labelWidth: options.labelWidth,
      disabled: options.disabled,
      'onUpdate:modelValue': (next: FormValues) => {
        values = next
      },
    },
    confirmText: options.confirmText ?? '提交',
    cancelText: options.cancelText ?? '取消',
    extraFooterButtons:
      options.showReset === false
        ? undefined
        : [
            {
              text: options.resetText ?? '重置',
              onClick: () => formRef.value?.reset(),
            },
          ],
    onConfirm: async () => {
      const form = formRef.value
      if (!form) throw new Error('表单尚未初始化')
      const valid = await form.validate()
      if (!valid) {
        options.onInvalid?.()
        // 校验失败属于已处理错误：保持弹框打开，不触发 onError，也不改变 Promise 状态
        throw new ModalHandledError('表单校验未通过')
      }
      return options.onSubmit({ ...values })
    },
    onError: options.onError,
  })
}
