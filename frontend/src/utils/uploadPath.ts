/**
 * 上传远端路径工具（纯函数，单独可测）。
 *
 * 与后端 `business/uploader/paths.py` 保持同一拼接口径：
 * `远端路径 = remote_dir + relative_dir + 文件名`，根层相对目录为空串。
 */

/** 规范化远端目录：补 `/` 前缀、合并重复斜杠、去尾斜杠；根目录返回 `/`。 */
export function normalizeRemoteDir(value: string): string {
  const text = (value ?? '').trim().replace(/\\/g, '/')
  if (!text) return ''
  const merged = text.replace(/\/{2,}/g, '/')
  const absolute = merged.startsWith('/') ? merged : `/${merged}`
  if (absolute === '/') return '/'
  return absolute.replace(/\/+$/, '') || '/'
}

/** 拆分相对目录：忽略首尾分隔符与空段。 */
export function relativeSegments(relativeDir: string): string[] {
  return (relativeDir ?? '')
    .replace(/\\/g, '/')
    .split('/')
    .map(segment => segment.trim())
    .filter(segment => segment !== '' && segment !== '.' && segment !== '..')
}

/** 拼接远端完整路径；`remoteDir` 为空时返回空串（表单未选目录的占位）。 */
export function joinRemotePath(remoteDir: string, relativeDir: string, name: string): string {
  const base = normalizeRemoteDir(remoteDir)
  if (!base || !name) return ''
  const segments = [...relativeSegments(relativeDir), name]
  return base === '/' ? `/${segments.join('/')}` : `${base}/${segments.join('/')}`
}

/** 取父目录；顶层文件返回 `/`。 */
export function parentRemoteDir(path: string): string {
  const text = (path ?? '').trim()
  if (!text.includes('/')) return '/'
  const parent = text.slice(0, text.lastIndexOf('/'))
  return parent === '' ? '/' : parent
}

/**
 * 展示裁剪：超长路径保留头部与尾部，中间省略（避免只看到根目录）。
 * 例：`/media/Show/第一季/…/S01E01.mp4`。
 */
export function trimRemotePath(path: string, maxLength = 64): string {
  const text = (path ?? '').trim()
  if (maxLength <= 0 || text.length <= maxLength) return text
  const keepHead = Math.max(4, Math.floor(maxLength * 0.45))
  const keepTail = Math.max(4, maxLength - keepHead - 1)
  return `${text.slice(0, keepHead)}…${text.slice(-keepTail)}`
}

/** 相对目录的展示值：根层显示 `/`。 */
export function relativeDirLabel(relativeDir: string): string {
  const segments = relativeSegments(relativeDir)
  return segments.length === 0 ? '/' : segments.join('/')
}
