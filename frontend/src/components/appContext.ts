/**
 * 函数式浮层（openDrawer / openModal）的应用上下文。
 *
 * 浮层内容通过独立的 render 根挂载，默认拿不到 createApp 时注册的全局组件、
 * 指令（如 el-icon、v-loading、全局图标）以及路由 / Pinia 注入；在应用启动时
 * 记录 app._context 并赋给浮层根 vnode，使内容组件与普通页面组件拥有一致的解析能力。
 */
import type { AppContext } from 'vue'

let appContext: AppContext | null = null

/** 记录应用上下文，由 main.ts 在注册插件与全局组件后调用。 */
export function setFloatingAppContext(context: AppContext): void {
  appContext = context
}

/** 获取应用上下文；未初始化时返回 null，浮层内容退化为仅能解析局部导入的组件。 */
export function getFloatingAppContext(): AppContext | null {
  return appContext
}
