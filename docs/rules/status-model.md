# 状态模型（单一参照）

> 本文件定义「状态」的分层、取值、页面文案、可筛选性与流转规则。
> 代码里**中文文案的唯一来源**是 [frontend/src/utils/status.ts](../../frontend/src/utils/status.ts) 与
> [StatusPill.vue](../../frontend/src/components/StatusPill.vue)；后端只存英文枚举值，不存中文。
> 新增或改名状态时，必须同步：后端枚举 → `status.ts` → 筛选选项 → 本表 → `manual/用户手册.md`。

## 1. 五层状态

| 层 | 对象 | 字段 | 取值 | 说明 |
|----|------|------|------|------|
| 任务 | STRM / 上传 / 自动追更 任务 | `is_active` | `enabled` / `disabled` | 是否允许被执行；与历史结果无关 |
| 执行 | `open_list_execution` | `status` | `running` / `success` / `fail` / `cancelled` | 一次生成的结果 |
| 执行 | `upload_execution` | `status` | 同上 | 一次上传的结果 |
| 执行 | `automation_run` | `status` | `running` / `success` / `partial` / `fail` / `cancelled` | 自动追更一轮的结果，多「部分成功」 |
| 执行（派生） | 三个模块的任务视图 | 无字段 | `none`（哨兵） | **未执行**：该任务没有任何执行记录，不落库 |
| 轮次 | `automation_run` | `phase` | `starting` / `waiting_idle` / `waiting_upload` / `preheating_openlist` / `waiting_openlist_task` / `interval` / `backoff` / `idle` / `stopped` / `done`（+ 历史 `waiting_openlist_check`） | 一轮之内走到哪一步 |
| 运行态 | 自动追更任务 | 进程内 `registry`（接口字段 `is_running`） | `running` / `idle` | **不落库**，重启即空 |
| 文件 | `upload_file_record` | `status` | `pending` / `uploading` / `success` / `skipped` / `failed` | 单文件粒度，视频与字幕各自独立 |
| 系统 | 前端 `WsState` | — | `connecting` / `connected` / `disconnected` | 连接状态，另有 UI 文案「重连中」 |
| 系统 | OpenList 服务器 | 检测结果 | `none` / `checking` / `online` / `offline` | 侧栏摘要与设置页 |

## 2. 页面文案对照

| 层 | 取值 | 页面文案 |
|----|------|----------|
| 任务 | `enabled` / `disabled` | 启用 / 停用（胶囊 + 「任务状态」列/筛选） |
| 执行 | `running` / `success` / `fail` / `cancelled` | 运行中 / 成功 / 失败 / 已取消 |
| 执行 | `partial` | 部分成功（仅自动追更轮次） |
| 执行（派生） | `none` | 未执行 |
| 文件 | `pending` / `uploading` / `success` / `skipped` / `failed` | 待处理 / 上传中 / 成功 / 跳过 / 失败 |
| 运行态 | `running` / `idle` | 运行中 / 空闲 |
| 阶段 | 见上表 | 实时页与运行记录页用词不同，均为只读展示，不参与筛选 |

## 3. 可筛选性对照（查询区）

| 页面 | 查询项 | 参数 | 选项顺序 |
|------|--------|------|----------|
| STRM 任务 | 任务状态 | `task_status` | 全部任务 / 启用任务 / 停用任务 |
| STRM 任务 | 最近执行结果 | `status` | 执行中 / 成功 / 失败 / 已取消 / 未执行（留空 = 全部） |
| STRM 运行记录（一级） | 任务状态、最近执行结果 | `task_status` / `status` | 同上（执行结果留空 = 全部） |
| STRM 运行记录（二级） | 执行结果 | `status` | 执行中 / 成功 / 失败 / 已取消（留空 = 全部） |
| 云盘上传 任务 | 任务状态、执行结果 | `task_status` / `status` | 全部任务 / 启用任务 / 停用任务；执行中 / 成功 / 失败 / 已取消 / 未执行（留空 = 全部） |
| 云盘上传 运行记录（一级） | 任务状态、最近执行结果 | `task_status` / `status` | 同 STRM（执行结果留空 = 全部） |
| 云盘上传 运行记录（二级） | 执行结果 | `status` | 同 STRM 二级（留空 = 全部） |
| 自动追更 任务 | 任务状态、运行状态 | `task_status` / `status`（`running`/`idle`） | 全部任务 / 启用任务 / 停用任务；运行中 / 空闲（留空 = 全部） |
| 自动追更 运行记录（一级） | 任务状态、运行状态 | `task_status` / `status`（`running`/`idle`） | 任务状态；运行中 / 空闲（留空 = 全部） |
| 自动追更 运行记录（二级） | 执行结果 | `status` | 运行中 / 成功 / 部分成功 / 失败 / 已取消（留空 = 全部） |
| 开始执行（三页） | 只取启用任务 | `task_status=enabled` | 固定，无切换入口 |

选择框约定：**只有「任务状态」带「全部任务」选项**，其余选择框（执行结果、运行状态）都不放「全部」——清空即表示不筛该项，占位文案负责提示；清空后请求不携带该参数。

文件状态与阶段**不可筛选**，只在明细/表格中展示。界面不提供时间筛选：`GET /api/openlist/history`、`/api/upload/history`、`/api/automation/tasks` 与 `/api/automation/runs` 仍接受 `start_time` / `end_time`（北京时间自然日，含首尾两天），供接口与脚本使用。

## 4. 流转

```text
执行（STRM / 上传）：running ──► success | fail | cancelled
自动追更轮次：      running ──► success | partial | fail | cancelled
```

- 「失败」与「已取消」是**两个独立可选值**（v5.9.0 起 `status=fail` 不再包含 `cancelled`）；概览的「异常」是**统计口径**（失败 + 已取消），不是筛选值。
- 点「停止执行」会立即把执行结果写成 `cancelled` 并填 `finished_time`，引擎在下一个文件/目录边界收尾；已生成/已上传内容保留。
- 任务状态与执行结果互不影响：停用不改写任何历史 `status`；执行失败也不会自动停用任务。
- 「运行中」有两种来源：执行表的 `status=running`（落库），以及自动追更任务的进程内运行实例（不落库）。两者不要混用。

## 5. 实现不变量

1. **一个状态一个筛选项**：禁止再用「异常」这类合并项（`fail` 精确匹配）；概览计数 `meta.abnormal` 仍按失败 + 已取消统计。
2. **未执行是派生态**：用哨兵 `none` 传参，后端按「无执行记录」判定，不写库。
3. **文案只在前端**：后端返回英文枚举；页面标签必须取自 `status.ts`（`TASK_STATUS_LABELS` / `EXECUTION_RESULT_*` / `AUTOMATION_RUN_*` / `PHASE_LABELS*` / `CONNECTION_META`），不要在各页面硬编码中文。
4. **表头不得出现裸「状态」**：三套限定词——任务状态（开关）、执行结果（一次运行）、运行状态（自动追更循环）。
5. **新增状态的四步**：后端枚举 → `status.ts` 文案与筛选选项 → 本文档第 1/3 张表 → 用户手册对应页面。

## 6. 相关文件

- 后端枚举：`backend/app/core/models/openlist/execution.py`、`uploader/execution.py`、`uploader/file_record.py`、`automation/run.py`
- 后端筛选：`backend/app/business/openlist/service.py#list_tasks/history_summary`、`uploader/service.py#history_summary`、`automation/service.py#list_tasks/list_runs`、`backend/app/utils/helpers.py#task_status_filter`
- 前端文案与选项：`frontend/src/utils/status.ts`、`frontend/src/components/StatusPill.vue`
- 前端页面：三个模块的 `TaskManage/TaskConfig`、`TaskHistory`、`RealtimeLog`、`Execution`
