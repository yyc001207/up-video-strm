import { describe, expect, it } from 'vitest'

import {
  joinRemotePath,
  normalizeRemoteDir,
  parentRemoteDir,
  relativeDirLabel,
  relativeSegments,
  trimRemotePath
} from '@/utils/uploadPath'

describe('normalizeRemoteDir', () => {
  it('补前缀、合并斜杠、去尾斜杠', () => {
    expect(normalizeRemoteDir('media/Show')).toBe('/media/Show')
    expect(normalizeRemoteDir('/media//Show/')).toBe('/media/Show')
    expect(normalizeRemoteDir('\\media\\Show\\')).toBe('/media/Show')
    expect(normalizeRemoteDir('  /media/Show  ')).toBe('/media/Show')
  })

  it('空值与根目录', () => {
    expect(normalizeRemoteDir('')).toBe('')
    expect(normalizeRemoteDir('/')).toBe('/')
  })
})

describe('relativeSegments', () => {
  it('拆分并忽略空段与危险段', () => {
    expect(relativeSegments('/第一季/S01/')).toEqual(['第一季', 'S01'])
    expect(relativeSegments('')).toEqual([])
    expect(relativeSegments('../etc')).toEqual(['etc'])
  })
})

describe('joinRemotePath', () => {
  it('根层与子目录拼接', () => {
    expect(joinRemotePath('/media/Show', '', 'S01E01.mp4')).toBe('/media/Show/S01E01.mp4')
    expect(joinRemotePath('/media/Show/', '第一季', 'S01E01.mp4')).toBe(
      '/media/Show/第一季/S01E01.mp4'
    )
    expect(joinRemotePath('/', 'S01', 'a.mp4')).toBe('/S01/a.mp4')
  })

  it('目录或文件名缺失时返回空串', () => {
    expect(joinRemotePath('', '', 'a.mp4')).toBe('')
    expect(joinRemotePath('/media', '', '')).toBe('')
  })
})

describe('parentRemoteDir', () => {
  it('取父目录', () => {
    expect(parentRemoteDir('/media/Show/a.mp4')).toBe('/media/Show')
    expect(parentRemoteDir('/a.mp4')).toBe('/')
    expect(parentRemoteDir('a.mp4')).toBe('/')
  })
})

describe('trimRemotePath', () => {
  it('未超长原样返回', () => {
    expect(trimRemotePath('/media/a.mp4', 64)).toBe('/media/a.mp4')
  })

  it('超长保留首尾并省略中间', () => {
    const path = `/media/${'很长的目录名'.repeat(20)}/S01E01.mp4`
    const trimmed = trimRemotePath(path, 40)
    expect(trimmed.length).toBeLessThanOrEqual(41)
    expect(trimmed.startsWith('/media/')).toBe(true)
    expect(trimmed.includes('…')).toBe(true)
    expect(trimmed.endsWith('S01E01.mp4')).toBe(true)
  })
})

describe('relativeDirLabel', () => {
  it('根层显示 /', () => {
    expect(relativeDirLabel('')).toBe('/')
    expect(relativeDirLabel('第一季/S01')).toBe('第一季/S01')
  })
})
