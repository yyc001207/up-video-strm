/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-18 12:10:00
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-18 12:10:00
 * @Description: 水印组件的文字样式与 props 类型
 */

/** 水印文字，数组表示多行 */
export type WatermarkContent = string | string[]

/** 水印文字样式 */
export interface WatermarkFont {
  /** 文字颜色 */
  color?: string
  /** 文字大小，数字按 px 处理 */
  fontSize?: number | string
  /** 文字粗细 */
  fontWeight?: 'normal' | 'bold' | 'lighter' | 'bolder' | number
  /** 文字风格 */
  fontStyle?: 'none' | 'normal' | 'italic' | 'oblique'
  /** 字体 */
  fontFamily?: string
}

export interface WatermarkProps {
  /** 水印文字，数组表示多行 @default vue-common */
  content?: WatermarkContent
  /** 文字样式，未设置的字段使用组件默认值 */
  font?: WatermarkFont
  /** 水印之间的间距 [水平, 垂直] @default [100, 100] */
  gap?: [number, number]
  /** 水印相对容器左上角的偏移 [水平, 垂直]，未设置时取 gap 的一半 */
  offset?: [number, number]
  /** 旋转角度，单位度 @default -22 */
  rotate?: number
  /** 水印层级 @default 9 */
  zIndex?: number
  /** 图片水印地址，设置后优先于文字 */
  image?: string
  /** 水印宽度，未设置时按文字内容自动计算 */
  width?: number
  /** 水印高度，未设置时按文字内容自动计算 */
  height?: number
}
