import { describe, expect, it } from 'vitest'

import { buildTaskName } from '@/utils/openlistPath'

describe('buildTaskName（与后端 derive_task_name 同规则）', () => {
  it('普通目录取末级目录名', () => {
    expect(buildTaskName('/media/Show')).toBe('Show')
    expect(buildTaskName('media/Show/')).toBe('Show')
  })

  it('季文件夹取「上级文件夹名 + S季号」，季号原样保留', () => {
    expect(buildTaskName('/media/Show/Season 01')).toBe('ShowS01')
    expect(buildTaskName('/media/Show/season2')).toBe('ShowS2')
    expect(buildTaskName('/media/Show/S03')).toBe('ShowS03')
    expect(buildTaskName('/media/Show/s4')).toBe('ShowS4')
  })

  it('根层季文件夹没有上级目录时退回目录名', () => {
    expect(buildTaskName('/S01')).toBe('S01')
  })

  it('空路径返回空串', () => {
    expect(buildTaskName('')).toBe('')
    expect(buildTaskName('///')).toBe('')
  })

  it('名称截断到 128 字符', () => {
    expect(buildTaskName(`/media/${'x'.repeat(200)}`)).toHaveLength(128)
  })
})
