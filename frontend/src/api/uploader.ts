/** 上传管理接口封装：命名规则、上传任务（绑定 OpenList 服务器与目录）、执行与运行详情。 */

import request from './index'
import type { HistoryOverviewMeta, Res, TaskStatusFilter } from '@/types/openlist'
import type {
  UploadConflictPolicy,
  UploadExecution,
  UploadExecutionStatus,
  UploadFileRecord,
  UploadHistorySummaryItem,
  UploadRenamePreviewRequest,
  UploadRenamePreviewResponse,
  UploadRenameRule,
  UploadRenameRuleCreate,
  UploadRenameRuleUpdate,
  UploadTask,
  UploadTaskCreate,
  UploadTaskUpdate
} from '@/types/uploader'

export const uploaderApi = {
  listRenameRules: () => request.get<unknown, Res<UploadRenameRule[]>>('/upload/rules'),
  createRenameRule: (data: UploadRenameRuleCreate) =>
    request.post<unknown, Res<UploadRenameRule>>('/upload/rules', data),
  updateRenameRule: (id: number, data: UploadRenameRuleUpdate) =>
    request.put<unknown, Res<UploadRenameRule>>(`/upload/rules/${id}`, data),
  deleteRenameRule: (id: number) => request.delete<unknown, Res<null>>(`/upload/rules/${id}`),
  batchDeleteRenameRules: (ids: number[]) =>
    request.post<unknown, Res<{ deleted: number }>>('/upload/rules/batch-delete', { ids }),
  previewRename: (data: UploadRenamePreviewRequest) =>
    request.post<unknown, Res<UploadRenamePreviewResponse>>('/upload/rules/preview', data),

  listTasks: (params: {
    keyword?: string
    /** 任务状态：enabled 启用（默认）/ disabled 停用 / all 全部。 */
    task_status?: TaskStatusFilter
    /** 最近一次执行结果：running / success / fail / cancelled / none（从未执行）。 */
    status?: string
    sort?: string
    order?: 'asc' | 'desc'
    page?: number
    pageSize?: number
  } = {}) => request.get<unknown, Res<{ list: UploadTask[] }>>('/upload/tasks', { params }),
  createTask: (data: UploadTaskCreate) => request.post<unknown, Res<UploadTask>>('/upload/tasks', data),
  updateTask: (id: number, data: UploadTaskUpdate) =>
    request.put<unknown, Res<UploadTask>>(`/upload/tasks/${id}`, data),
  deleteTask: (id: number) => request.delete<unknown, Res<null>>(`/upload/tasks/${id}`),
  batchDeleteTasks: (ids: number[]) =>
    request.post<unknown, Res<{ deleted: number }>>('/upload/tasks/batch-delete', { ids }),

  createExecution: (data: {
    task_id: number
    conflict_policy: UploadConflictPolicy
    concurrency: number
    retry_times: number
    dry_run: boolean
  }) => request.post<unknown, Res<UploadExecution>>('/upload/executions', data),
  batchCreateExecutions: (data: {
    task_ids: number[]
    conflict_policy: UploadConflictPolicy
    concurrency: number
    retry_times: number
    dry_run: boolean
  }) => request.post<unknown, Res<UploadExecution[]>>('/upload/executions/batch', data),
  startExecution: (executionId: number, taskId: number) =>
    request.post<unknown, Res<UploadExecution>>('/upload/executions/start', {
      execution_id: executionId,
      task_id: taskId
    }),
  cancelExecution: (executionId: number) =>
    request.post<unknown, Res<{ cancelled: boolean; status: UploadExecutionStatus }>>(
      '/upload/executions/cancel',
      { execution_id: executionId }
    ),
  listExecutions: (
    params: { task_id?: number; status?: UploadExecutionStatus; page: number; pageSize: number },
    config?: { silent?: boolean }
  ) => request.get<unknown, Res<{ list: UploadExecution[] }>>('/upload/executions', { params, ...config }),
  getExecutionDetail: (executionId: number, config?: { silent?: boolean }) =>
    request.get<unknown, Res<{ execution: UploadExecution; records: UploadFileRecord[] }>>(
      `/upload/executions/${executionId}`,
      config
    ),
  listFileRecords: (executionId: number, page: number, pageSize: number) =>
    request.get<unknown, Res<{ list: UploadFileRecord[] }>>(`/upload/executions/${executionId}/records`, {
      params: { page, pageSize }
    }),
  listExecutionLogs: (executionId: number, page: number, pageSize: number) =>
    request.get<unknown, Res<{ list: { id: number; log_level: string; content: string; created_time: string | null }[] }>>(
      `/upload/executions/${executionId}/logs`,
      { params: { page, pageSize } }
    ),

  historySummary: (params: {
    keyword?: string
    status?: string
    /** 任务状态：enabled 启用（默认）/ disabled 停用 / all 全部。 */
    task_status?: TaskStatusFilter
    start_time?: string
    end_time?: string
    sort?: string
    order?: 'asc' | 'desc'
    page: number
    pageSize: number
  }) =>
    request.get<unknown, Res<{ list: UploadHistorySummaryItem[]; meta: HistoryOverviewMeta }>>(
      '/upload/history',
      { params }
    ),
  historyByTask: (
    taskId: number,
    params: { page: number; pageSize: number; status?: string; order?: 'asc' | 'desc' }
  ) =>
    request.get<unknown, Res<{ list: UploadExecution[] }>>(`/upload/history/task/${taskId}`, {
      params
    }),
  /** 以原执行的固化参数重新创建一条执行记录（不启动）。 */
  retryExecution: (executionId: number) =>
    request.post<unknown, Res<UploadExecution>>(`/upload/executions/${executionId}/retry`)
}
