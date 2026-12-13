/** OpenList STRM 生成接口封装。 */

import request from './index'
import type {
  BatchDirExecutionParams,
  ExecutionStatus,
  HistoryOverviewMeta,
  HistorySummaryItem,
  OpenListConfig,
  OpenListExecution,
  OpenListLog,
  OpenListServer,
  OpenListServerCreate,
  OpenListServerUpdate,
  OpenListTask,
  Res,
  ServerConnectionTestResult,
  ServerDirItem,
  TaskStatusFilter
} from '@/types/openlist'

export interface ExecutionStartParams {
  task_id: number
  is_incremental: boolean
  is_force: boolean
  strm_only: boolean
}

export interface ExecutionLaunchParams {
  execution_id: number
  task_id: number
}

export interface BatchExecutionTask {
  task_id: number
  is_incremental: boolean
  is_force: boolean
  strm_only: boolean
}

export interface BatchExecutionParams {
  tasks: BatchExecutionTask[]
}

export const openlistApi = {
  /** 读取连接与格式（token 不返回明文）。 */
  getConfig(): Promise<Res<OpenListConfig>> {
    return request.get('/openlist/config')
  },
  /** 保存连接与格式（视频/字幕格式 + 并发度）。 */
  updateConfig(data: Partial<OpenListConfig>): Promise<Res<OpenListConfig>> {
    return request.post('/openlist/config', data)
  },

  /** 服务器配置 CRUD。 */
  listServers(): Promise<Res<{ list: OpenListServer[] }>> {
    return request.get('/openlist/servers')
  },
  createServer(data: OpenListServerCreate): Promise<Res<OpenListServer>> {
    return request.post('/openlist/servers', data)
  },
  updateServer(id: number, data: OpenListServerUpdate): Promise<Res<OpenListServer>> {
    return request.post(`/openlist/servers/${id}`, data)
  },
  deleteServer(id: number): Promise<Res<null>> {
    return request.post('/openlist/servers/delete', { id })
  },
  /** 测试服务器连通性（编辑时 token 留空则使用已保存 Token）。 */
  testServerConnection(
    data: {
      server_url: string
      token?: string
      server_id?: number
    },
    config?: { silent?: boolean }
  ): Promise<Res<ServerConnectionTestResult>> {
    return request.post('/openlist/servers/test-connection', data, config)
  },
  /** 快速追加父级目录（仅校验新增部分，不动已有目录）。 */
  addServerParentDirs(serverId: number, parentDirs: string[], skipValidation = false): Promise<Res<OpenListServer>> {
    return request.post(`/openlist/servers/${serverId}/parent-dirs`, {
      parent_dirs: parentDirs,
      skip_validation: skipValidation
    })
  },
  /** 查询服务器某路径下一级子目录（缓存优先）。 */
  getServerDirs(serverId: number, path?: string): Promise<Res<{ path: string; list: ServerDirItem[] }>> {
    return request.get(`/openlist/servers/${serverId}/dirs`, { params: path ? { path } : {} })
  },
  /** 按关键字逐层搜索目录（缓存优先；放宽超时，深层目录搜索耗时较长）。 */
  searchServerDirs(serverId: number, keyword: string, path?: string): Promise<Res<{ path: string; list: ServerDirItem[] }>> {
    return request.get(`/openlist/servers/${serverId}/dirs/search`, {
      params: { keyword, ...(path ? { path } : {}) },
      timeout: 90000
    })
  },
  /** 手动刷新服务器某路径下一级子目录缓存。 */
  refreshServerDirs(serverId: number, path?: string): Promise<Res<{ path: string; list: ServerDirItem[]; count: number }>> {
    return request.post(`/openlist/servers/${serverId}/dirs/refresh`, { path: path || undefined })
  },
  /** 递归刷新服务器某路径下全部子目录缓存（含各层级）。 */
  refreshServerDirsAll(serverId: number, path?: string): Promise<Res<{ root: string; count: number; scanned: number }>> {
    return request.post(`/openlist/servers/${serverId}/dirs/refresh-all`, { path: path || undefined })
  },

  /** 任务列表（含最近一次执行；筛选、排序与分页由服务端完成，page 省略时返回全部）。 */
  listTasks(params: {
    keyword?: string
    status?: string
    /** 任务状态：enabled 启用（默认）/ disabled 停用 / all 全部。 */
    task_status?: TaskStatusFilter
    sort?: string
    order?: 'asc' | 'desc'
    page?: number
    pageSize?: number
  } = {}): Promise<Res<{ list: OpenListTask[] }>> {
    return request.get('/openlist/tasks', { params })
  },
  getTask(id: number): Promise<Res<OpenListTask>> {
    return request.get(`/openlist/tasks/${id}`)
  },
  createTask(data: { name: string; output_dir: string; process_path: string; pause_count?: number; pause_time?: string }): Promise<Res<OpenListTask>> {
    return request.post('/openlist/tasks', data)
  },
  updateTask(id: number, data: Partial<OpenListTask>): Promise<Res<OpenListTask>> {
    return request.post(`/openlist/tasks/${id}`, data)
  },
  deleteTask(id: number): Promise<Res<null>> {
    return request.post('/openlist/tasks/delete', { id })
  },
  batchDeleteTasks(ids: number[]): Promise<Res<null>> {
    return request.post('/openlist/tasks/batch-delete', { ids })
  },

  /** 启动执行。 */
  /** 创建执行记录（仅落库，不启动后台）。 */
  createExecution(params: ExecutionStartParams): Promise<Res<OpenListExecution>> {
    return request.post('/openlist/executions', params)
  },
  /** 批量创建执行记录（多任务，仅落库）。 */
  batchCreateExecutions(params: BatchExecutionParams): Promise<Res<{ list: OpenListExecution[] }>> {
    return request.post('/openlist/executions/batch', params)
  },
  /** 批量创建目录执行记录（多目录，不关联任务，仅落库）。 */
  batchCreateDirExecutions(params: BatchDirExecutionParams): Promise<Res<{ list: OpenListExecution[] }>> {
    return request.post('/openlist/executions/dirs', params)
  },
  /** 启动已创建的执行记录（前端先连日志，连接成功后再启动）。 */
  startExecution(params: ExecutionLaunchParams): Promise<Res<OpenListExecution>> {
    return request.post('/openlist/executions/start', params)
  },
  cancelExecution(executionId: number): Promise<Res<{ cancelled: boolean; status: ExecutionStatus }>> {
    return request.post('/openlist/executions/cancel', { execution_id: executionId })
  },
  /** 执行记录列表（分页）。 */
  listExecutions(
    params: { task_id?: number; status?: ExecutionStatus; page: number; pageSize: number },
    config?: { silent?: boolean }
  ): Promise<Res<{ list: OpenListExecution[] }>> {
    return request.get('/openlist/executions', { params, ...config })
  },
  getExecutionDetail(id: number, config?: { silent?: boolean }): Promise<Res<{ execution: OpenListExecution; logs: OpenListLog[] }>> {
    return request.get(`/openlist/executions/${id}`, config)
  },

  /** 运行记录：每个任务最近一次执行（服务端筛选、排序与分页）。 */
  historySummary(params: {
    keyword?: string
    status?: string
    /** 任务状态：enabled 启用（默认）/ disabled 停用 / all 全部。 */
    task_status?: TaskStatusFilter
    /** 最近执行时间范围（北京时间 YYYY-MM-DD，含首尾两天）。 */
    start_time?: string
    end_time?: string
    sort?: string
    order?: 'asc' | 'desc'
    page: number
    pageSize: number
  }): Promise<Res<{ list: HistorySummaryItem[]; meta: HistoryOverviewMeta }>> {
    return request.get('/openlist/history', { params })
  },
  /** 指定任务的全部执行记录（服务端状态筛选、排序与分页）。 */
  historyByTask(
    taskId: number,
    params: { page: number; pageSize: number; status?: string; order?: 'asc' | 'desc' }
  ): Promise<Res<{ list: OpenListExecution[] }>> {
    return request.get(`/openlist/history/task/${taskId}`, { params })
  },
  /** 执行日志（分页）。 */
  listExecutionLogs(executionId: number, page: number, pageSize: number): Promise<Res<{ list: OpenListLog[] }>> {
    return request.get(`/openlist/history/${executionId}/logs`, { params: { page, pageSize } })
  }
}
