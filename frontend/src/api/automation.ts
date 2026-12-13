/** 自动追更接口封装（模块 C：任务 CRUD / 绑定选项 / 执行与运行历史）。 */

import request from './index'
import type { Res, TaskStatusFilter } from '@/types/openlist'
import type {
  AutomationActiveTask,
  AutomationBatchStartItem,
  AutomationBindOptions,
  AutomationRun,
  AutomationRunLogResult,
  AutomationStartPayload,
  AutomationTask,
  AutomationTaskPayload,
  AutomationTaskSaveResult
} from '@/types/automation'

export const automationApi = {
  listTasks: (params: {
    keyword?: string
    status?: string
    /** 任务状态：enabled 启用（默认）/ disabled 停用 / all 全部。 */
    task_status?: TaskStatusFilter
    /** 最近执行时间范围（北京时间 YYYY-MM-DD，含首尾两天）。 */
    start_time?: string
    end_time?: string
    sort?: string
    order?: 'asc' | 'desc'
    page?: number
    page_size?: number
  }) => request.get<unknown, Res<AutomationTask[]>>('/automation/tasks', { params }),
  getTask: (id: number) => request.get<unknown, Res<AutomationTask>>(`/automation/tasks/${id}`),
  createTask: (data: AutomationTaskPayload) =>
    request.post<unknown, Res<AutomationTaskSaveResult>>('/automation/tasks', data),
  updateTask: (id: number, data: Partial<AutomationTaskPayload>) =>
    request.put<unknown, Res<AutomationTaskSaveResult>>(`/automation/tasks/${id}`, data),
  deleteTask: (id: number) => request.delete<unknown, Res<null>>(`/automation/tasks/${id}`),
  batchDeleteTasks: (ids: number[]) =>
    request.post<unknown, Res<{ deleted: number }>>('/automation/tasks/batch-delete', { ids }),
  bindOptions: (includeTaskId?: number) =>
    request.get<unknown, Res<AutomationBindOptions>>('/automation/bind-options', {
      params: includeTaskId ? { include_task_id: includeTaskId } : undefined
    })
}

// ---------- 开始执行 / 运行历史（阶段③） ----------

export const automationRunApi = {
  start: (id: number, data?: AutomationStartPayload) =>
    request.post<unknown, Res<{ started: boolean; task_id: number }>>(`/automation/tasks/${id}/start`, data ?? {}),
  batchStart: (taskIds: number[], data?: AutomationStartPayload) =>
    request.post<unknown, Res<AutomationBatchStartItem[]>>('/automation/tasks/batch-start', {
      task_ids: taskIds,
      ...(data ?? {})
    }),
  stop: (id: number) => request.post<unknown, Res<{ stopping: boolean }>>(`/automation/tasks/${id}/stop`),
  active: () => request.get<unknown, Res<AutomationActiveTask[]>>('/automation/active'),
  resetFingerprint: (id: number) =>
    request.post<unknown, Res<AutomationTask>>(`/automation/tasks/${id}/reset-fingerprint`),
  listRuns: (params: {
    task_id?: number
    status?: string
    start_time?: string
    end_time?: string
    order?: 'asc' | 'desc'
    page?: number
    page_size?: number
  }) => request.get<unknown, Res<AutomationRun[]>>('/automation/runs', { params }),
  getRun: (id: number) => request.get<unknown, Res<AutomationRun>>(`/automation/runs/${id}`),
  runLogs: (id: number, offset = 0, limit = 200) =>
    request.get<unknown, Res<AutomationRunLogResult>>(`/automation/runs/${id}/logs`, {
      params: { offset, limit }
    })
}
