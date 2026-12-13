/** OpenList 状态：连接与格式、服务器、预设、任务、执行与运行详情连接。 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import {
  openlistApi,
  type BatchExecutionParams,
  type ExecutionLaunchParams,
  type ExecutionStartParams
} from '@/api/openlist'
import type {
  DirExecutionItem,
  OpenListConfig,
  OpenListExecution,
  OpenListServer,
  OpenListTask
} from '@/types/openlist'

export const useOpenlistStore = defineStore('openlist', () => {
  const config = ref<OpenListConfig | null>(null)
  const servers = ref<OpenListServer[]>([])
  const tasks = ref<OpenListTask[]>([])
  const runningExecutions = ref<OpenListExecution[]>([])
  const activeExecutionIds = ref<number[]>([])

  const runningTaskIds = computed(() => new Set(runningExecutions.value.map(e => e.task_id)))

  /** 单服务器模式：当前唯一服务器（未配置时为 null）。 */
  const server = computed<OpenListServer | null>(() => servers.value[0] ?? null)

  /** 运行中执行数量，供侧栏导航徽标与顶栏状态胶囊使用。 */
  const runningCount = computed(() => runningExecutions.value.length)

  async function fetchConfig(): Promise<void> {
    const res = await openlistApi.getConfig()
    config.value = res.data
    servers.value = res.data.servers ?? []
  }

  /** 拉取任务列表（排序交给服务端，默认创建时间倒序）。
   *
   * 固定只取「启用」任务：本缓存供开始执行页的任务选择卡片使用，
   * 停用任务不得出现在开始执行的候选里（该限制固定不可更改）。
   */
  async function fetchTasks(params: { sort?: string; order?: 'asc' | 'desc' } = {}): Promise<void> {
    const res = await openlistApi.listTasks({ ...params, task_status: 'enabled' })
    tasks.value = res.data.list
  }

  async function fetchRunning(silent = false): Promise<void> {
    const res = await openlistApi.listExecutions(
      { status: 'running', page: 1, pageSize: 50 },
      { silent }
    )
    runningExecutions.value = res.data.list
  }

  /** 创建执行记录（仅落库，返回 execution_id 供前端先连日志）。 */
  async function createExecution(params: ExecutionStartParams): Promise<OpenListExecution> {
    const res = await openlistApi.createExecution(params)
    activeExecutionIds.value = [res.data.id]
    return res.data
  }

  /** 批量创建执行记录（多任务，仅落库），返回全部执行记录。 */
  async function batchCreateExecution(tasksToRun: BatchExecutionParams['tasks']): Promise<OpenListExecution[]> {
    const res = await openlistApi.batchCreateExecutions({ tasks: tasksToRun })
    activeExecutionIds.value = res.data.list.map(e => e.id)
    return res.data.list
  }

  /** 批量创建目录执行记录（多目录，不关联任务，仅落库），返回全部执行记录。 */
  async function batchCreateDirExecution(
    dirs: DirExecutionItem[],
    flags: { is_incremental: boolean; is_force: boolean; strm_only: boolean }
  ): Promise<OpenListExecution[]> {
    const res = await openlistApi.batchCreateDirExecutions({
      dirs,
      is_incremental: flags.is_incremental,
      is_force: flags.is_force,
      strm_only: flags.strm_only
    })
    activeExecutionIds.value = res.data.list.map(e => e.id)
    return res.data.list
  }

  /** 启动已创建的执行记录（日志连接成功后再调用）。 */
  async function startExecution(params: ExecutionLaunchParams): Promise<OpenListExecution> {
    const res = await openlistApi.startExecution(params)
    await fetchRunning()
    return res.data
  }

  async function cancelExecution(executionId: number): Promise<void> {
    await openlistApi.cancelExecution(executionId)
    await fetchRunning()
  }

  return {
    config,
    servers,
    server,
    tasks,
    runningExecutions,
    activeExecutionIds,
    runningTaskIds,
    runningCount,
    fetchConfig,
    fetchTasks,
    fetchRunning,
    createExecution,
    batchCreateExecution,
    batchCreateDirExecution,
    startExecution,
    cancelExecution
  }
})
