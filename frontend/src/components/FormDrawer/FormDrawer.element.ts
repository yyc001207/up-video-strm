/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-03 16:47:47
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 表单提交抽屉，组合 Drawer 与 Form 处理校验与提交
 */
import { ref } from 'vue'
import { openDrawer } from '../Drawer/Drawer.element'
import { DrawerHandledError } from '../Drawer/types'
import FormElement from '../Form/Form.element.vue'
import type { FormValues } from '../Form/types'
import type { FormDrawerHandle, FormDrawerOptions } from './types'

/**
 * 以函数调用方式打开一个带配置式表单的提交抽屉，基于 ElDrawer 与 Form 实现。
 *
 * 抽屉底部内置重置按钮；点击提交后先校验表单，校验通过执行 onSubmit，
 * 异步提交期间提交按钮保持 loading，成功后关闭抽屉并 resolve 提交结果。
 * 表单场景下点击遮罩默认不关闭，避免误触丢失输入。
 * 提交失败且未提供 onError 时，Promise 会以该错误 reject，抽屉保持打开。
 *
 * @typeParam T 提交成功后 Promise 的 resolve 数据类型，默认 unknown
 * @param options 抽屉与表单配置
 * @returns 带 `close`、`cancel`、`setConfirmLoading` 方法的 Promise；取消或关闭时 resolve(false)
 *
 * @example
 * const data = await openFormDrawer({
 *   title: '新建用户',
 *   fields: [
 *     { name: 'name', label: '姓名', type: 'input', rules: [{ required: true }] },
 *   ],
 *   onSubmit: (values) => createUser(values),
 * })
 */
export function openFormDrawer<T = unknown>(options: FormDrawerOptions<T>): FormDrawerHandle<T> {
  const formRef = ref<InstanceType<typeof FormElement> | null>(null)
  /** 表单当前值，由 Form 的 update:modelValue 事件持续同步 */
  let values: FormValues = { ...options.initialValues }

  return openDrawer<T>({
    title: options.title,
    size: options.size ?? 480,
    placement: options.placement,
    maskClosable: options.maskClosable ?? false,
    closeOnEsc: options.closeOnEsc,
    className: options.className,
    onCancel: options.onCancel,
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
        // 校验失败属于已处理错误：保持抽屉打开，不触发 onError，也不改变 Promise 状态
        throw new DrawerHandledError('表单校验未通过')
      }
      return options.onSubmit({ ...values })
    },
    onError: options.onError,
  })
}
