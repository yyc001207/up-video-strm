# 状态模型（单一参照）

> 每个任务同时维护**三个状态维度**，互不覆盖：
>
> | 维度 | 层 | 字段 | 取值 | 含义 |
> |------|----|------|------|------|
> | 任务状态 | 任务 | `is_active` | `enabled` 启用 / `disabled` 停用 | 是否允许被调度或手动执行 |
> | 执行结果 | 执行 | `last_result`（派生） | `success` 成功 / `fail` 失败 / `cancelled` 已取消（自动追更另有 `partial` 部分成功） | **已结束**的那次执行 / 轮次的结局 |
> | 运行状态 | 任务（派生） | `run_state`（派生） | `running` 运行中 / `idle` 空闲 / `never` 未执行 | 任务当前是否在跑、是否跑过 |
>
> 「运行中」与「未执行」**不属于执行结果**：正在跑的执行还没有结果（`last_result = null`），从未执行的任务同理；二者只体现在运行状态里。
> 中文文案唯一来源是 [frontend/src/utils/status.ts](../../frontend/src/utils/status.ts) 与
> [StatusPill.vue](../../frontend/src/components/StatusPill.vue)；后端只存英文枚举。

## 1. 取值与文案

| 维度 | 取值 | 页面文案 | 说明 |
|------|------|----------|------|
| 任务状态 | `enabled` / `disabled` | 启用 / 停用 | 与运行状态、执行结果完全独立 |
| 执行结果 | `success` | 成功 | |
| | `fail` | 失败 | 只表示失败，不含已取消 |
| | `cancelled` | 已取消 | 主动停止或超时取消 |
| | `partial` | 部分成功 | 仅自动追更轮次 |
| 运行状态 | `running` | 运行中 | 当前有执行 / 轮次在跑 |
| | `idle` | 空闲 | 有过执行记录，当前没在跑 |
| | `never` | 未执行 | 从未执行过 |

派生规则：`run_state = running` 当且仅当最近一次执行（自动追更为进程内运行实例）仍在运行；否则有记录为 `idle`、无记录为 `never`。`last_result` 只取已结束执行的 `status`，运行中 / 无记录时为 `null`。

## 2. 记录级状态（二级执行记录）

二级「执行记录 / 运行记录」每行是一条执行记录，其 `status` 仍可能是 `running`。按三维口径，**执行结果只表达已结束的结局**：未结束的记录该列显示「—」（自动追更另有「阶段」列体现进度），筛选只提供成功 / 失败 / 已取消（自动追更轮次另有部分成功），不提供进行中 / 未执行。

## 3. 列表展示与筛选

| 页面 | 任务状态 | 执行结果 | 运行状态 |
|------|----------|----------|----------|
| 三个任务列表 | 列 + 筛选（全部 / 启用 / 停用） | 列 + 筛选（成功 / 失败 / 已取消；自动追更多「部分成功」） | 列 + 筛选（运行中 / 空闲 / 未执行） |
| 三个运行记录（一级概览） | 列 + 筛选 | 列（最近一次结果 + 相对时间）+ 筛选 | 列 + 筛选 |
| 三个运行记录（二级执行记录） | — | 列（记录级；未结束显示「—」）+ 筛选（不含进行中） | — |

选择框约定：**只有任务状态带「全部任务」**；执行结果与运行状态不放「全部」，清空即不筛（占位文案提示「全部结果 / 全部运行状态」）。

## 4. 接口参数

| 参数 | 取值 | 适用接口 |
|------|------|----------|
| `task_status` | `enabled`（缺省）/ `disabled` / `all` | 三个模块的任务列表、运行记录概览 |
| `status` | `success` / `fail` / `cancelled`（自动追更任务与轮次另有 `partial`） | 同上；任务列表按「最近一次执行 / 轮次」筛选 |
| `run_status` | `running` / `idle` / `never` | 同上 |
| `start_time` / `end_time` | 北京时间日期，含首尾两天 | 接口层保留，页面查询区不提供 |

兼容：旧调用方把 `status=running|none`（自动追更的 `idle` 亦同）当运行状态用时，后端自动转成 `run_status`（`none|never → never`、`running → running`、`idle → idle`），返回结构不变。

## 5. 其他状态（非任务维度）

| 层 | 字段 | 取值 |
|----|------|------|
| 轮次阶段 | `automation_run.phase` | `starting` / `waiting_idle` / `waiting_upload` / `preheating_openlist` / `waiting_openlist_task` / `interval` / `backoff` / `idle` / `stopped` / `done`（+ 历史 `waiting_openlist_check`） |
| 上传文件 | `upload_file_record.status` | `pending` / `uploading` / `success` / `skipped` / `failed` |
| WebSocket | 前端 `WsState` | `connecting` / `connected` / `disconnected` |
| OpenList 服务器 | 检测结果 | `none` / `checking` / `online` / `offline` |

## 6. 实现不变量

1. **三维不复用**：列表同时展示三列；表头不得出现裸「状态」。
2. **运行中 / 未执行不进执行结果**：`execution.status == running` 或无执行时 `last_result = null`；`run_state` 由最近一次执行推导。
3. **一个值一个筛选项**：禁止合并「异常」；`fail` 只匹配失败。
4. **文案只在前端**：页面标签取自 `status.ts`（`TASK_STATUS_LABELS` / `EXECUTION_RESULT_*` / `RUN_STATE_*` / `runStateText` / `runStateTone`）。
5. **自动追更运行中来自进程内运行实例表**（不落库），`idle` / `never` 由 `automation_run` 记录判定。
6. **新增状态四步**：后端枚举 → `status.ts` → 本文档 → 用户手册。

## 7. 相关文件

- 后端：`app/core/models/{openlist,uploader,automation}/*.py`、`app/utils/helpers.py#derive_run_state/split_status_params`、三个模块 `service.py` 的 `list_tasks / history_summary`
- 前端：`src/utils/status.ts`、`src/components/StatusPill.vue`、六个列表页（`TaskManage / TaskConfig` × 3、`TaskHistory` × 3）
