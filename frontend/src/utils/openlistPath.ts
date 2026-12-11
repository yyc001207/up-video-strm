/**
 * OpenList 目录相关纯函数（STRM 任务与上传任务共用）。
 *
 * `buildTaskName` 与后端 `business/uploader/paths.py#derive_task_name` 保持同一规则：
 * 季文件夹（Season 01 / S01 / season2 / s3）→「上级文件夹名 + S季号」，其余取末级目录名。
 */

/** 任务名称最大长度（与 `upload_task.name` 列一致）。 */
const MAX_TASK_NAME_LENGTH = 128

/** 任务名称：季文件夹（Season 01 / S01 / Season 1 等）→「上级文件夹名S季号」，其余取目录名。 */
export function buildTaskName(path: string): string {
  const parts = (path ?? '')
    .replace(/\\/g, '/')
    .split('/')
    .filter(Boolean)
  const base = parts[parts.length - 1] ?? ''
  // 匹配季文件夹：Season 01 / season2 / S01 / s3（不区分大小写），季号原样保留
  const seasonMatch = /^(?:season\s*|s)(\d+)$/i.exec(base)
  if (seasonMatch && parts.length >= 2) {
    return `${parts[parts.length - 2]}S${seasonMatch[1]}`.slice(0, MAX_TASK_NAME_LENGTH)
  }
  return base.slice(0, MAX_TASK_NAME_LENGTH)
}
