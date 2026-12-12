import { describe, expect, it } from 'vitest'

import { buildTaskName, joinOutputRoot } from '@/utils/openlistPath'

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

describe('joinOutputRoot（与后端 resolve_output_base 同规则）', () => {
  it('Windows 根目录用反斜杠拼接', () => {
    expect(joinOutputRoot('D:\\Media\\strm', '/emby/电视剧')).toBe('D:\\Media\\strm\\emby\\电视剧')
    expect(joinOutputRoot('D:/Media/strm/', '/emby')).toBe('D:\\Media\\strm\\emby')
  })

  it('非盘符根目录用正斜杠拼接', () => {
    expect(joinOutputRoot('/mnt/media', '/emby')).toBe('/mnt/media/emby')
  })

  it('根目录留空回退 output', () => {
    expect(joinOutputRoot('', '/emby')).toBe('output/emby')
    expect(joinOutputRoot(null, null)).toBe('output')
  })

  it('输出目录为根时只显示根目录', () => {
    expect(joinOutputRoot('D:\\Media\\strm', '/')).toBe('D:\\Media\\strm')
  })
})
