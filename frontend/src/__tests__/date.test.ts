import { describe, expect, it } from 'vitest'

import { beijingMillis, formatRelativeTime, toBeijingDayRange } from '@/utils/date'

describe('toBeijingDayRange', () => {
  it('空范围返回 null', () => {
    expect(toBeijingDayRange(null)).toBeNull()
    expect(toBeijingDayRange(undefined)).toBeNull()
  })

  it('开始日取 00:00:00、结束日取 23:59:59（北京时间）', () => {
    const range = toBeijingDayRange(['2026-03-01', '2026-03-31'])
    expect(range).not.toBeNull()
    expect(range?.startMs).toBe(beijingMillis('2026-03-01 00:00:00'))
    expect(range?.endMs).toBe(beijingMillis('2026-03-31 23:59:59'))
  })

  it('跨年范围仍是升序', () => {
    const range = toBeijingDayRange(['2025-12-31', '2026-01-01'])
    expect(range?.startMs).not.toBeNull()
    expect(range?.endMs).not.toBeNull()
    expect((range?.startMs ?? 0) < (range?.endMs ?? 0)).toBe(true)
  })

  it('同一天的范围仍覆盖 00:00:00 ~ 23:59:59', () => {
    const range = toBeijingDayRange(['2026-11-07', '2026-11-07'])
    expect(range?.endMs).toBeGreaterThan(range?.startMs ?? 0)
  })
})

describe('formatRelativeTime', () => {
  /** 北京时间墙钟字符串 → 毫秒（用于构造 now 基准）。 */
  const base = beijingMillis('2026-12-12 14:00:00') ?? 0

  it('空值与非法值返回破折号', () => {
    expect(formatRelativeTime(null, base)).toBe('—')
    expect(formatRelativeTime('', base)).toBe('—')
    expect(formatRelativeTime('not-a-time', base)).toBe('—')
  })

  it('1 分钟内显示「刚刚」', () => {
    expect(formatRelativeTime('2026-12-12 13:59:30', base)).toBe('刚刚')
  })

  it('1 小时内显示分钟差', () => {
    expect(formatRelativeTime('2026-12-12 13:20:00', base)).toBe('40 分钟前')
  })

  it('当天更早显示时分', () => {
    expect(formatRelativeTime('2026-12-12 09:05:00', base)).toBe('09:05')
  })

  it('更早显示月日与时分', () => {
    expect(formatRelativeTime('2026-12-08 22:15:31', base)).toBe('12-08 22:15')
  })
})
