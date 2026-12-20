/** 应用更新展示用的纯函数：进度百分比与文件大小格式化。 */

/** 把后端进度限制在 0–100 并取整；非法值返回 0。 */
export function clampPercent(value: number | null | undefined): number {
  const num = Number(value)
  if (!Number.isFinite(num)) return 0
  return Math.round(Math.min(100, Math.max(0, num)))
}

/** 文件大小格式化：B / KB / MB / GB，非法或非正数显示 0 B。 */
export function formatBytes(bytes: number | null | undefined): string {
  const value = Number(bytes)
  if (!Number.isFinite(value) || value <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  let size = value
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024
    unit += 1
  }
  const text = unit === 0 ? String(Math.round(size)) : size >= 100 ? size.toFixed(0) : size.toFixed(1)
  return `${text} ${units[unit]}`
}
