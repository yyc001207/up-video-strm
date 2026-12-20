import { describe, expect, it } from 'vitest'

import { clampPercent, formatBytes } from '@/utils/updater'

describe('clampPercent', () => {
  it('正常值四舍五入并限制在 0–100', () => {
    expect(clampPercent(0)).toBe(0)
    expect(clampPercent(33.36)).toBe(33)
    expect(clampPercent(99.6)).toBe(100)
    expect(clampPercent(150)).toBe(100)
    expect(clampPercent(-3)).toBe(0)
  })

  it('非法值返回 0', () => {
    expect(clampPercent(null)).toBe(0)
    expect(clampPercent(undefined)).toBe(0)
    expect(clampPercent(Number.NaN)).toBe(0)
    expect(clampPercent(Number.POSITIVE_INFINITY)).toBe(0)
  })
})

describe('formatBytes', () => {
  it('按 1024 进制换算并保留合适精度', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(25_047_278)).toBe('23.9 MB')
    expect(formatBytes(150 * 1024 * 1024)).toBe('150 MB')
    expect(formatBytes(2 * 1024 ** 3)).toBe('2.0 GB')
  })

  it('非法或非正数显示 0 B', () => {
    expect(formatBytes(-1)).toBe('0 B')
    expect(formatBytes(null)).toBe('0 B')
    expect(formatBytes(Number.NaN)).toBe('0 B')
  })
})
