# 各模块任务流程详解

本文说明 **up-video-strm 每个模块的一次「任务 / 执行」从触发到结束的完整链路**：用户在哪个页面做什么、前端调用了哪些接口、后端服务层与执行引擎按什么顺序工作、结果写到哪里、失败时如何收尾。

- 只看工程结构与规范：读 [rules/project.md](rules/project.md)、[rules/backend.md](rules/backend.md)、[rules/frontend.md](rules/frontend.md)。
- 只看界面操作步骤：读 [manual/用户手册.md](../manual/用户手册.md)。
- 待开发设计与历史方案：见 [pending-design-and-plans/](pending-design-and-plans/)。

模块划分：

| 模块 | 页面 | 业务层 | 执行日志目录 |
|------|------|--------|--------------|
| 任务调度（STRM 生成） | `/schedule/*` | `backend/app/business/openlist/` | `openlist_logs/` |
| 云盘上传 | `/upload/*` | `backend/app/business/uploader/` | `upload_logs/` |
| 自动追更 | `/automation/*` | `backend/app/business/automation/` | `automation_logs/` |
| 本地改名 | `/renamer` | `backend/app/business/renamer/` | `rename_logs/` |
| 连接与格式 / 今天 / 壳层 | `/config`、`/`、全局 | `openlist` + `uploader` 配置 + 前端 stores | — |

---

## 1. 通用运行模型

### 1.1 一次执行的角色

```text
浏览器页面（views/*）
   │  REST（axios，/api/*）
   ▼
API 路由（backend/app/api/*.py）── 只做参数校验与调用
   │
   ▼
业务服务层（business/*/service.py）── 校验、落库、登记、启动
   │  asyncio.create_task(...)
   ▼
执行引擎（business/*/execution_engine.py）── 后台流水线
   │  日志 / 进度 / 状态
   ▼
日志文件（*_logs/） + WebSocket 广播 + 数据库回写
   ▲
   │  ws://.../api/*/ws/...
浏览器实时日志页
```

### 1.2 执行类模块的统一三段式

任务调度与云盘上传的「开始执行」都按同一顺序操作，目的是**先建立日志通道，再启动任务，避免丢失开头的日志帧**：

1. **创建执行记录**（只落库，不启动）：`POST /api/openlist/executions`（或 `/batch`、`/dirs`）、`POST /api/uploader/executions`（或 `/batch`）。此时记录状态为 `running`，`started_time` 为空。
2. **连接 WebSocket**：`/api/openlist/ws/{execution_id}` 或 `/api/uploader/ws/{execution_id}`；连接建立后服务端先回放最近日志。
3. **启动执行**：`POST /api/openlist/executions/start`、`POST /api/uploader/executions/start`。
   - 服务层校验（记录存在、任务/服务器存在、未被删除、配置可用）；
   - **启动闸门**登记（见 1.3）；
   - `asyncio.create_task(run_generation / run_upload)` 进入后台；
   - 语义上立即返回「已启动」，结果通过 WS 与数据库观察。

云盘上传支持一次选多个任务：`POST /executions/batch` 批量建记录，前端在实时日志页按队列逐个「连 WS → start」，前一个结束后自动启动下一个。

自动追更不同：它启动的是**一个长期运行的自动化实例**（每任务一个循环），不是单次执行，见第 4 章。

### 1.3 执行闸门（同一任务互斥）

[backend/app/business/execution_registry.py](../backend/app/business/execution_registry.py) 在启动前按 `(模块, execution_id) -> task_id` 登记活跃执行：

- `try_register(kind, execution_id, task_id)`：同模块同 `task_id` 已有活跃执行时返回失败，接口返回 **400「任务正在执行，请等待当前执行结束」**（错误码 `TASK_BUSY` 的语义位置）。
- `task_id = 0` 的目录执行不互斥（同一服务器不同目录可以并行）。
- 引擎 `finally` 中 `release(...)` 注销；无论成功、失败还是取消都会释放。
- 进程重启时内存登记表清空，因此不会误锁。

### 1.4 状态、错误码与进程重启

**执行状态**（`open_list_execution.status` / `upload_execution.status`）：`running` → `success` / `fail` / `cancelled`。

**自动化轮次状态**（`automation_run.status`）：`running` → `success` / `partial` / `fail` / `cancelled`（`partial` 表示 B 上传有文件失败、但链路继续完成）。

**错误码**（写入 `error_code` / `error_message`，最多 500 字）：

| 错误码 | 产生位置 | 含义 |
|--------|----------|------|
| `A_FAILED` | STRM 引擎 | STRM 生成异常 |
| `A_CANCELLED` | STRM 引擎 / 自动化 | 用户取消 |
| `B_SCAN_ERROR` | 上传引擎 | 扫描 / 重命名失败，没有可上传文件 |
| `B_OPENLIST_ERROR` | 上传引擎 / 自动化 | OpenList 目录读取、建目录、`fs/put`、预热失败（原名 `B_CLOUD_ERROR`） |
| `B_STORAGE_READONLY` | 上传引擎 | 存储不支持上传（HTTP 405 / 只读文案） |
| `UPLOAD_TASK_RECONFIG_REQUIRED` | 上传引擎 | 防御性错误：上传任务缺少服务器绑定（升级会清理旧任务，正常不可达） |
| `B_NO_PROGRESS` | 上传引擎 | 全部文件上传失败，本轮无任何进展 |
| `B_CANCELLED` | 上传引擎 / 自动化 | 用户取消上传 |
| `IDLE_TIMEOUT` | 自动化 | 等待 A/B 空闲超时 |
| `MAPPING_INVALID` | 自动化 | 上传任务与 STRM 任务不同服务器，或上传目录不在扫描路径下（致命） |
| `OPENLIST_TIMEOUT` / `CHECK_DIR_INVALID` | （历史） | v5.0.0 前写入的错误码，仅做只读兼容展示 |
| `STAGE_TIMEOUT` | 自动化 | B/A 单阶段执行超时 |
| `CONFIG_INVALID` | 自动化 | 绑定任务 / 配置与任务配置不一致（致命） |
| `INTERNAL_ERROR` | 各引擎 | 未预期异常 |
| `PROCESS_RESTART` | `database.init_db` | 进程重启时残留的 `running` 被置为 `fail` |

**进程重启清理**：应用启动时 `init_db()` 建表 / 列迁移后执行 `_reset_stale_running_executions()`，把遗留 `running` 的执行置为 `fail` 并写 `PROCESS_RESTART` / 「进程重启中断」；**不自动恢复**任何执行或自动化任务，需要用户重新启动。

### 1.5 日志与实时通道

- **日志文件是权威源**：
  - 任务调度：`openlist_logs/execution_{id}.log`
  - 云盘上传：`upload_logs/execution_{id}.log`
  - 自动追更：`automation_logs/automation_run_{run_id}.log`
  - 本地改名：`rename_logs/rename.log`（追加式操作日志，非按次分文件）
- **WebSocket 帧**（`app/websocket/manager.py` 管理连接，键为 int 或 str）：
  - `{"type": "log", "level": "info|warning|error", "message": "...", "ts": "..."}`
  - `{"type": "progress", "data": {...}}`：任务调度 / 上传的进度快照；只有变化才推送
  - `{"type": "status", "status": "...", counts...}`：终态帧；任务调度 / 上传收到后前端断开连接
  - 自动化另有 `{"type": "alert", ...}`（异常终止通知）与 `progress` 的轮次快照；连接建立时回放的帧带 `replay: true`
- **历史日志读取**：任务调度 `GET /api/openlist/history/{execution_id}/logs`、上传 `GET /api/uploader/executions/{id}/logs`、自动化 `GET /api/automation/runs/{run_id}/logs`，均按行分页/读取日志文件。

### 1.6 时间与过滤约定

- 所有时间以**北京时间**墙钟存储与展示：后端 `app/core/beijing.py` 的 `beijing_now()`；前端 `frontend/src/utils/date.ts` 的 `formatDateTime` / `formatDate`。
- 历史按时间范围筛选时，日期按北京时间自然日闭区间 `[开始日 00:00:00, 结束日 23:59:59]`。

---

## 2. 任务调度：STRM 生成

### 2.1 页面入口

| 页面 | 路由 | 作用 |
|------|------|------|
| 任务 | `/schedule/tasks` | 任务的增删改查、快速添加（目录树）、行内执行 / 批量执行（跳转开始执行并带入已选）、批量删除 |
| 开始执行 | `/schedule/execution` | 选任务 / 选执行模式 / 启动 |
| 运行详情 | `/schedule/realtime` | WebSocket 实时日志与进度 |
| 运行记录 | `/schedule/history` | 任务概览（执行次数 / 累计视频 / 失败统计）→ 执行记录 → 明细 / 日志抽屉 / 重跑（执行中置灰） |

### 2.2 数据对象

- `open_list_config`：单例全局配置（服务器地址、Token、父级目录、输出根目录、视频/字幕格式、最大并发、限流暂停等）。
- `open_list_task`：`server_id`、`name`、`process_path`（云端处理路径）、`output_dir`（本地输出目录）、`pause_count` / `pause_time`（任务级限流，可空，空则用全局）。
- `open_list_execution`：执行快照（任务名、处理路径、输出目录、模式 `is_incremental` / `is_force` / `strm_only`、计数字段、`error_code`、触发来源、日志路径、起止时间）。

### 2.3 前置配置（连接与格式）

1. 在 `/config` 保存服务器地址与 Token；「测试连接」直接读云端根目录，不落库。
2. 勾选/维护父级目录集合（`/servers/{id}/parent-dirs` 分段校验），目录浏览接口优先用内存缓存（TTL 300s），可手动刷新。
3. 设置输出根目录（`open_list_config.output_root`，可空）与视频/字幕扩展名；任务输出目录以 `/` 开头时相对输出根目录解析。
4. 设置生成参数：最大并发（`max_concurrent`，对应引擎信号量）、限流暂停、SSL 校验。

### 2.4 任务配置

- 新建任务时选择服务器、处理路径（云端目录）、输出目录、任务级限流；处理路径的目录树由 `/servers/{id}/dirs` 提供。
- 任务列表返回最近一次执行摘要，用于列表状态点与「运行记录」页。
- 删除任务前检查是否被自动追更任务绑定（[automation/refs.py](../backend/app/business/automation/refs.py)），命中返回 400。

### 2.5 执行流程

```text
执行页选择任务 + 模式
   │
   ├─ POST /api/openlist/executions（单任务）
   │   或 /executions/batch（多任务）
   │   或 /executions/dirs（按服务器父级目录批量目录执行，task_id=0）
   ▼
跳转 /schedule/realtime?execs=[{executionId, taskId, taskName, launch}]
   │
   ├─ 建立 WebSocket /api/openlist/ws/{execution_id}（服务端回放最近日志）
   ▼
POST /api/openlist/executions/start
   │
   ├─ 校验：执行记录 / 任务 / 服务器 / 配置可用
   ├─ registry.try_register(OPENLIST, execution_id, task_id)  ← 同任务互斥
   ▼
asyncio.create_task(run_generation(...))
   │
   ├─ 等待全局并发信号量（max_concurrent）
   ├─ 建日志文件 + LogPump（日志 → WS + 文件）
   ├─ STRMGenerator.execute(force=is_force, strm_only=strm_only, cleanup=True)
   ├─ 状态回写 + WS status 帧
   └─ finally：registry.release + 信号量释放
```

执行模式：

| 模式 | 参数 | 行为 |
|------|------|------|
| 增量 | `is_incremental=True, is_force=False` | 只创建缺失的 `.strm`，已存在的跳过 |
| 全量 | `is_force=True` | 重新生成 / 覆盖已存在的 `.strm`，并重新下载字幕 |
| 仅 strm | `strm_only=True`（配合强制生成） | 只更新 `.strm`，已存在的字幕不重复下载 |

`is_incremental` 随执行记录保存（历史/重跑按原参数还原）。

### 2.6 生成器内部步骤

`STRMGenerator`（[strm_generator.py](../backend/app/business/openlist/strm_generator.py)）：

1. 以任务处理路径（或目录执行的 `process_path`）为根，逐层调用 OpenList `list_files` 递归扫描。
2. 过滤扩展名：视频文件按全局「视频格式」；字幕按全局「字幕格式」。
3. 视频 → 在输出目录写 `.strm`：
   - 输出相对路径 = 云路径相对处理路径；
   - 文件内容为 `{base}/d/{quote(云路径)}`；
   - 已存在且非强制则跳过，日志「跳过 STRM (已存在)」。
4. 字幕 → 下载到输出目录同位置；已存在时按模式跳过；下载失败只记该文件错误，不中断整个任务。
5. **失效清理**（`cleanup=True`）：删除云端已不存在的 `.strm` / 字幕 / 空目录；若某个子树扫描失败，则跳过该子树的清理，避免误删。
6. **限流**：每处理 N 个文件暂停指定时间（任务级优先，否则全局）。
7. **取消**：生成器按 `str(execution_id)` 轮询 `TaskStatusManager`，响应后尽快退出。

统计字段：`totalVideos / successVideos / errorVideos / totalSubtitles / successSubtitles / errorSubtitles`，结束写回执行记录并广播 `progress` + `status`。

### 2.7 取消、失败与历史

- 取消：`POST /api/openlist/executions/cancel` → `TaskStatusManager.cancel(str(execution_id))`；引擎检测到后状态 `cancelled`、错误码 `A_CANCELLED`。
- 失败：捕获异常 → `fail` + `A_FAILED`，日志文件保留完整堆栈信息。
- 运行记录：
  - `GET /api/openlist/history`：每个任务最近一次执行 + `stats` 聚合（执行总次数 / 成功 / 失败 / 累计视频总数与成功数，逻辑删除不计入；`task_id=0` 的目录执行单独成组）；
  - `GET /api/openlist/history/task/{task_id}`：该任务全部执行；
  - `GET /api/openlist/history/{execution_id}/logs`：该执行日志分页；
  - 「日志文件夹」入口调用桌面接口打开 `openlist_logs/`。

### 2.8 边界情况

- 同一任务已有活跃执行 → 400（闸门）。
- 服务器被删除 / 配置不完整 → 启动前校验失败，不创建后台任务。
- 进程重启 → 残留 `running` 置 `fail` + `PROCESS_RESTART`，不自动重启。
- 目录执行（`task_id=0`）不受任务互斥限制，可与其他执行并行（仍受全局并发信号量约束）。

---

## 3. 云盘上传

### 3.1 页面入口

| 页面 | 路由 | 作用 |
|------|------|------|
| 任务 | `/upload/tasks` | 上传任务（先选远端目录、再选本地目录；名称由远端目录自动生成；服务器全局唯一；季数、起始集号、命名规则）；行内执行 / 批量执行跳转开始执行并带入已选 |
| 命名规则 | `/upload/rename` | 模板 CRUD、集数正则、预览 |
| 开始执行 | `/upload/execution` | 选任务 / 执行参数 / 启动；支持 `?tasks=1,2` 从任务页带入 |
| 运行详情 | `/upload/realtime` | 文件进度与逐文件日志、批量排队（与 STRM 运行详情同骨架） |
| 运行记录 | `/upload/history` | 按任务汇总 → 执行记录 → 执行明细（摘要 + 文件明细）、日志回放（仅日志）、重跑 |

### 3.2 数据对象

- （v5.0.0 已删除）`upload_platform_config`：原 123 云盘 Client ID / Secret 与缓存 Token，升级时 `DROP TABLE`。
- `upload_rename_rule`：命名规则（模板、可选自定义集数正则）。
- `upload_task`：`name`（缺省时由 `remote_dir` 按 STRM 命名规则派生）、`local_dir`、`remote_dir`、`server_id`（单服务器自动绑定）、`season`、`start_episode`、`rename_rule_id`。
  升级时 `_purge_legacy_upload_config()` 会删除 `server_id` 为空或服务器已删除的旧任务及其执行记录。
- `upload_execution`：执行参数快照（冲突策略、并发、重试、试运行）、统计、错误码、触发来源。
- `upload_file_record`：每个文件一行（本地路径、远端名、大小、MD5、状态、阶段、原因、云端 fileId）。

### 3.3 凭据与命名规则

- 保存凭据后，Token 按凭据缓存：仅当 Client ID / Secret 真正变化时清空缓存，有效期内复用；并发刷新加锁。删除凭据会同时清空缓存 Token。
- 命名规则模板变量 `{season}` / `{episode}` / `{ext}`，支持补零写法（如 `{episode:02}`）；预览接口用文件名即时演示解析结果。
- 集数解析顺序：`第03集` → `S01E03` → `EP03` → `[03]` → `03 - 标题` 等，排除分辨率与哈希数字；配置了 `episode_pattern` 时以正则第 1 个分组为集号。
- 被任务引用的规则不可删除，后端返回具体规则名。

### 3.4 任务配置

- 云端目录通过 `GET /api/uploader/remote/dirs` 逐级浏览选择（只读、不自动建目录）。
- 集号换算：季内集号 = 绝对集号 − 起始集号 + 1。
- 删除任务前检查自动追更绑定（引用保护）。

### 3.5 执行流程（六阶段流水线）

```text
执行页选择任务 + 参数（冲突策略 / 并发 / 重试 / 试运行）
   │
   ├─ POST /api/uploader/executions 或 /executions/batch（只落库）
   ▼
/realtime：建 WS → 逐个 start
   │
POST /api/uploader/executions/start
   │
   ├─ 校验 + 闸门 registry.try_register(UPLOAD, execution_id, task_id)
   ▼
run_upload → _run_pipeline：
   ① 扫描       scan_files(local_dir, 全局视频格式)，保留 relative_dir（本地子目录结构）
   ② 过滤       跳过下载中/临时文件（.!qB / .part / .crdownload 等），日志提示忽略数
   ③ 重命名     plan_rename（季数 / 起始集号 / 模板 / episode_pattern）→ 生成远端名
   ④ 清单       视频 + 字幕配对结果写入 upload_file_record（pending / ready），
                同时算出 remote_path = remote_dir + relative_dir + 远端名
   ⑤ 查重       按远端目录分组，每目录一次 fs/list(per_page=0)；按冲突策略决定
                上传 / 跳过 / 覆盖 / 追加后缀（同批同目录重名一律追加序号）
   ⑥ 上传       fs/mkdir 建目录后逐文件 fs/put，按 concurrency 并发，失败重试 retry_times 次
   ▼
汇总写回执行记录 + 逐文件状态更新 + WS status
```

各阶段产物：

| 阶段 | 记录 `phase` | 记录 `status` | 日志示例 |
|------|--------------|---------------|----------|
| 扫描 / 过滤 | — | 扫描失败计入 `failed` | 「扫描完成：识别视频文件 N 个，字幕文件 N 个，异常 N 个」 |
| 重命名 | `rename` | `failed`（解析失败） | 「跳过 xxx：无法识别集数」 |
| 清单 | `ready` | `pending` | 「清单生成完成：待上传 N 个文件」 |
| 查重 | `check` | `skipped` / `pending` | 「冲突检查完成：待上传 N 个，跳过 N 个」 |
| 上传 | `upload` | `success` / `failed` | 「上传失败 xxx：...」 |
| 结束 | 不变 | 不变 | 「任务结束：状态=成功，成功 N 个，跳过 N 个，失败 N 个，剩余待处理 N 个，用时 N 秒」 |

### 3.6 字幕随视频上传

字幕不单独配置扩展名，固定识别 `srt / ass / ssa / vtt / sub / idx / sup`：

1. 扫描阶段同时扫描字幕文件（不随全局「视频格式」变化）。
2. 只为**已成功生成视频计划**的文件配对字幕，规则：
   - 同一目录；
   - 优先「视频主干前缀 + 语言标记」：`Show.S01E03.mkv` ↔ `Show.S01E03.chs.ass`；
   - 否则按同集数（含任务 `episode_pattern`）取公共前缀最长的视频兜底。
3. 目标名保留语言标记：`S01E03` + `chs` + `.ass` → `S01E03.chs.ass`；相同目标名（忽略大小写）只保留一个，其余计为未匹配。
4. 字幕作为独立 `upload_file_record` 与视频加入同一份清单：查重、冲突策略、并发、重试与视频一致；**字幕失败只记该条 failed，不影响视频**。
5. 未匹配字幕只写日志（「未匹配到视频的字幕 N 个（不随本次上传）」），不上传。
6. 试运行同样会列出字幕清单。

### 3.7 上传实现与冲突策略

- 冲突策略：
  - `skip`：远端已有同名 → `skipped`，不上传；
  - `overwrite`：先 `fs/remove` 远端同名文件再上传（删除失败则该文件失败，不继续传）；
  - `suffix`：同名生成 `xxx_1.mp4`、`xxx_2.mp4`（避开远端已有名与本批已用名，上限 1000 次）。
- 同批同目录重名：即使策略是 `skip` / `overwrite` 也追加序号，避免相互覆盖；比较统一用 `casefold()`。
- 单文件上传：`PUT /api/fs/put`，Header 带 URL 编码的 `File-Path`、`Content-Length`（必填）与 `Content-Type`，
  用同步客户端 + 带 `fileno()` 的读取器，**不产生 chunked**；单次总超时 `min(7200, max(600, size/51200))` 秒。
- 重试：401/403 不重试；404 重建目录后重试 1 次；405 或只读存储 → `B_STORAGE_READONLY`；429/5xx/网络错误退避重试，最多 `retry_times + 1` 次。
- 建目录：`build_dir_chain()` 自上而下串行创建，已存在用 `fs/list` 复核；建目录失败只影响该目录下文件。
- 并发：执行级 `concurrency`（1–8）控制同时上传文件数；全局上传执行并发由信号量控制（默认 2）。
- 取消：轮询 `TaskStatusManager`（键 `str(execution_id)`）；读取器检查取消事件抛 `B_CANCELLED`，尽力 `fs/remove` 清理半截文件。

### 3.8 收尾与历史

- 结束状态：`success` / `fail` / `cancelled`；`fail` 时按情况写 `B_SCAN_ERROR` / `B_OPENLIST_ERROR` / `B_STORAGE_READONLY` / `B_NO_PROGRESS` / `UPLOAD_TASK_RECONFIG_REQUIRED`。
- 执行记录汇总：文件总数 / 成功 / 跳过 / 失败 / 已上传字节 / 耗时 / 日志路径。
- 历史：
  - `GET /api/uploader/history`：按任务汇总（最近执行 + 执行次数）；
  - `GET /api/uploader/history/task/{task_id}`：某任务全部执行；
  - `GET /api/uploader/executions/{id}` / `/records`：执行详情与文件明细分页；
  - `POST /api/uploader/executions/{id}/retry`：以原参数新建执行（不自动启动）；
  - 文件明细失败项可在历史详情中查看原因。

### 3.9 边界情况

- 本地目录不存在 / 不可读 → 启动前或扫描阶段失败（`B_SCAN_ERROR`）。
- 远端目录读取失败 / 建目录失败 / `fs/put` 失败 → `B_OPENLIST_ERROR`，记录逐文件失败原因；
  存储不支持上传（405）→ `B_STORAGE_READONLY`。
- 试运行只生成清单与查重结果，不上传、`skipped = 全部清单数`。
- 进程重启 → 残留执行置 `fail` + `PROCESS_RESTART`；`upload_file_record` 停留在最后一次写入的状态。

---

## 4. 自动追更

### 4.1 页面入口

| 页面 | 路由 | 作用 |
|------|------|------|
| 任务 | `/automation/tasks` | 名称沿用所选 STRM 任务；绑定上传/STRM 任务（保存时校验同服务器 + 目录在扫描路径下）、上传与生成参数；行内 / 批量执行跳转开始执行 |
| 开始执行 | `/automation/execution` | 批量启动/停止、3 项时间参数；支持 `?tasks=1,2` 从任务页带入 |
| 运行详情 | `/automation/realtime` | 任务 / 本轮 / 连接三层状态、A/B 日志镜像（与 STRM 运行详情同骨架） |
| 运行记录 | `/automation/history` | 任务概览 → 该任务执行记录（服务端分页），明细（摘要 / 统计 / 键值 / A/B 执行）/ 日志（仅日志终端）/ 重跑（运行中置灰） |

### 4.2 数据对象

- `automation_task`：`name`（直接沿用绑定 STRM 任务的名称）、`upload_task_id`、`openlist_task_id`、`upload_concurrency`、`upload_retry_times`、`openlist_mode`（incremental / full / strm_only）、3 项时间参数（`idle_wait_timeout` / `stage_timeout` / `interval_seconds`）、`scan_fingerprint`、`scan_time`、`last_round_no`、`consecutive_failures`。
  `check_dir` / `wait_interval_seconds` / `openlist_wait_timeout` / `pending_files` / `pending_fingerprint` 列在 v5.0.0 保留但**不再读写**（旧任务 `check_dir` 写空串）。
- `automation_run`：一轮一行（轮次号、状态、阶段、B/A 执行 ID、新增/跳过文件数、空闲等待耗时、错误码、日志路径）。

### 4.3 绑定与映射校验

1. 一个上传任务 / STRM 任务同一时间只能被一个自动化任务绑定：创建/编辑时校验（部分唯一索引 + 400），绑定下拉会把已被占用的任务置灰并显示占用者。
2. 保存时做一次简单映射校验（不探测、不建目录）：
   - 上传任务必须已绑定 OpenList 服务器（升级会清理旧任务；缺失时提示重新创建上传任务）；
   - 上传任务与 STRM 任务必须在同一服务器；
   - 上传任务 `remote_dir` 必须位于 STRM 任务 `process_path` 之下。
3. 启动前 `service.validate_binding` 再复核一次，避免绑定后上传任务被改成未绑定状态。

### 4.4 启动与停止

- 启动：`POST /api/automation/tasks/{id}/start`（或批量 `batch-start`）
  1. 执行参数（3 项，均可留空表示不修改）由 `service.apply_run_params` 写回任务配置并持续生效；
  2. `execution_engine.start_task(task_id, force_round=True)`：同任务已在运行 → 400「任务正在运行」；
  3. 创建后台循环 `_run_loop`，运行态登记为 `starting`。
- 停止：`POST /api/automation/tasks/{id}/stop` → 设置停止事件；当前轮若正在跑 B/A 会走取消分支（`B_CANCELLED` / `A_CANCELLED`），循环退出，运行态清空。
- 进程重启：残留 `running` 轮次置 `fail` + `PROCESS_RESTART`；**不自动恢复**，需重新启动。

### 4.5 每轮循环决策

```text
循环开始
 ├─ 已请求停止？→ 退出
 ├─ 加载任务与绑定信息；绑定任务/服务器被删 → 停止
 ├─ 计算本地目录指纹（路径 + 大小 + mtime_ns，按视频格式过滤，跳过下载中文件）
 ├─ 目录内文件数 = 0？ ─是─▶ 更新指纹、广播「忽略下载中文件 N 个」→ 睡 interval
 ├─ 非强制且指纹与上次一致？ ─是─▶ 睡 interval（不建运行记录）
 └─ 否则执行一轮
```

### 4.6 单轮执行阶段

| 阶段（`automation_run.phase`） | 动作 | 失败处理 |
|-------------------------------|------|----------|
| `waiting_idle` | 等待绑定的 A/B 任务没有活跃执行（超时 `idle_wait_timeout`） | `IDLE_TIMEOUT`（非致命） |
| `waiting_upload` | 触发 B 上传：冲突策略固定 `skip`，使用任务的上传并发/重试；执行记录写 `trigger_source=automation` + `trigger_ref` + `trigger_name` | B 致命错误（配置/扫描）→ 终止；B 全失败 → 轮次失败且不触发 A |
| `preheating_openlist` | 预热目录缓存：取本轮 `upload_file_record.remote_path` 的父目录（无记录时用上传任务 `remote_dir`），从 STRM 任务 `process_path` 起逐级 `fs/list(refresh=True)` | 重试 3 次（指数退避）仍失败 → `B_OPENLIST_ERROR`，不触发 A |
| `waiting_openlist_task` | 预热完成后触发 A（按 `openlist_mode`），等待 A 终态 | A 失败 → `A_FAILED`（轮次失败，指纹不提交） |
| `done` | 收尾：成功才提交指纹、重置连续失败计数 | — |

关键规则：

- 没有「等待 OpenList 可见」阶段：`fs/put` 成功 ≠ A 的下一次 `fs/list` 立刻能读到，所以改为先预热目录缓存再触发 A。
- B 全部跳过也照样预热并触发 A（幂等、开销小），用于恢复上一轮 A 失败。
- B 部分失败：已成功文件先产出 STRM，轮次记 `partial`，**不提交指纹**，下一轮自动重试失败文件（成功文件在 B 查重时跳过）。
- A 失败：同样不提交指纹，下一轮自动重试。
- 只有「A 成功且 B 全部成功」才提交 `scan_fingerprint`，连续失败计数清零。
- 不做产出核对：A 成功即认为本轮完成；漏文件由下一轮或手动重跑任务兜底。

### 4.7 预热细节

- 目录链：`process_path` 起，到每个目标目录的完整祖先链，去重保序（目标不在 `process_path` 下时退化为从根开始的全链）。
- 逐个目录 `fs/list(refresh=True)`，单个目录最多重试 3 次（1s / 2s / 4s 指数退避，带抖动），仍失败则本轮 `fail` + `B_OPENLIST_ERROR`。
- 只保证目录缓存，不做二次轮询；实测缓存仍不同步时，才评估「A 扫描加 refresh」（需另行确认）。
- 每次 `list_files` 使用 `max_retries=2`；目录不可访问判 `CHECK_DIR_INVALID`（致命，通知并停止）。
- 超时缺失清单写入 `automation_run.missed_files`，并在运行详情「本轮失败：原因」中展示。

### 4.8 失败分级、退避与终止

- **致命错误**（`fatal=True`）：`CHECK_DIR_INVALID`、B 配置/扫描类错误、绑定任务缺失（`CONFIG_INVALID`）→ 立即结束循环，托盘通知 + 网页 `alert`。
- **非致命失败**：`consecutive_failures += 1`，退避 `min(interval_seconds * 2^failures, 300)` 秒后继续。
- 连续失败达到 **3** 次 → 终止循环并通知（日志写明「连续 N 轮失败，已停止：原因」）。
- 多轮成功会清零连续失败计数；主动停止不触发异常通知。

### 4.9 通知、日志镜像与历史

- 日志镜像：等待 A/B 执行期间，[relay.py](../backend/app/business/automation/relay.py) 尾随 A/B 日志文件，按行转写进本轮自动化日志，前缀 `[A#id]` / `[B#id]`，因此自动化实时日志能看到完整链路。
- WebSocket：`/api/automation/ws/{task_id}`，帧含 log / progress / status / alert；连接时回放最近帧并标记 `replay: true`（前端丢弃回放帧，避免把上一轮终态当成本轮结束）。单轮结束不断开，任务停止才断开；断线且任务仍在运行时按 1s/3s/5s 自动重连（最多 5 次）。
- 运行记录：
  - `GET /api/automation/runs`（按任务 / 状态 / 时间范围筛选，服务端分页）；
  - `GET /api/automation/runs/{id}`：详情（错误码、A/B 执行摘要）；
  - `GET /api/automation/runs/{id}/logs`：该轮日志；
  - `POST /tasks/{id}/reset-fingerprint`：重置扫描指纹。

---

## 5. 本地改名

### 5.1 页面入口

单页 `/renamer`「批量改名」：选择文件夹 → 扫描 → 预览并修改目标名 → 勾选 → 批量执行 → 结果与操作日志。

### 5.2 扫描（`POST /api/renamer/scan`）

1. 校验目录存在、是目录、不是磁盘根；最多扫描 **500** 个文件。
2. 识别目录结构：
   - 一级：根目录下直接是文件名 → 每部剧一季；
   - 二级：根目录下是剧集文件夹 → 再下一级是季文件夹。
3. 解析季数（`S01` / `Season 2` / `第3季`；`S00` / `Special` / `特别篇` / `OVA` / `OAD` 等特别篇识别为 **S00**）、集数（`SxxExx` → `EP` → `E` → `第 N 集` → `[N]` / `(N)` → 兜底数字，排除年份与分辨率数字）、语言标记、`.5` 半集。
4. 目标名 `SxxExx[.lang].ext`；冲突标记：`exists`（目标已存在）、`duplicate`（本批目标重名）、`chain`（目标与另一待改名文件互换/链式）、`noop`（已是目标名）、`caseonly`（仅大小写不同）、`ok`。
5. 返回剧集 / 季 / 文件、统计（可见数、季数、无法识别、冲突、noop、半集数）与警告；计划按根目录缓存最近 **20** 次，供执行校验。

### 5.3 前端预览与编辑

- 默认勾选可改名的文件（有集数、非 noop、非半集）；无法识别的文件仅在打开「自动编号」时可选。
- 支持：
  - 每季「从头开始」（按选中顺序重新编号，`.5` 特殊处理）；
  - 一级结构按「每季集数」拆分季文件夹（格式 Season 01 / S01 / 第N季）并可选移动文件；
  - 自动编号（无法识别的文件按序号命名）；
  - 保留/去除语言标记（默认保留）；
  - 手工修改目标名（修改后高亮，可重置）。
- 执行前校验：`.5` 集必须手工填写、目标名非空、选中项目标不重名、拆分季合计等于文件数。

### 5.4 执行（`POST /api/renamer/rename`）

1. 前端每批 **20** 条提交（后端单批上限 500）。
2. 后端校验：必须先用同一根目录扫描过（计划缓存命中）；仅允许重命名计划中的文件；目标名合法且必须位于扫描根目录内。
3. 冲突策略：
   - `skip`：目标已存在 → 跳过并给原因；
   - `overwrite`：删除目标后覆盖（前端二次确认）；
   - `autonum`：自动生成 `S01E01 (2).mp4` 形式的名字。
4. 仅大小写不同的改名走「临时文件名 → 目标名」两步，避免 Windows 大小写不敏感导致失败；同盘移动自动创建目标季文件夹。
5. 每批即时返回 `renamed / skipped / failed` 明细；全部批次结束后前端自动重新扫描刷新；操作写入 `rename_logs/rename.log`，页面「操作日志」抽屉读取最近日志。

### 5.5 边界情况

- 目录在扫描后被其他程序改动 → 执行时按实际文件情况返回失败/跳过原因，不阻塞其他文件。
- 目标名包含非法字符或路径分隔符 → 校验拒绝。
- 目标在根目录之外 → 拒绝（安全边界）。
- 进程重启 → 计划缓存丢失，必须重新扫描后才能改名。

---

## 6. 连接与格式、今天页与壳层

### 6.1 连接与格式（`/config`）

- **服务器配置**（任务调度）：单服务器卡片，展示连通状态（进入页面与每 60s 探测）、地址、Token 是否配置、父级目录；可编辑、刷新目录缓存、删除。
- **生成设置**：最大并发、限流暂停、SSL 校验、输出目录前缀与根目录、OpenList 远程目录前缀；保存只提交本卡字段。
- **视频与字幕格式**：驱动任务调度生成的过滤扩展名，也是上传扫描 / 自动追更指纹的视频格式来源。
- v5.0.0 起 123 云盘凭据卡片已下线（上传目标改为 OpenList，服务器在「服务器配置」里维护）。

### 6.2 今天页（`/`）

固定 5 个只读请求聚合首页，均静默失败、各自降级：

1. `openlistApi.listTasks`（STRM 任务与最近执行）
2. `openlistApi.listExecutions`（最近执行）
3. `uploaderApi.listExecutions`（最近上传执行）
4. `automationApi.listTasks`（自动追更任务）
5. `automationRunApi.active`（运行中的自动追更）

三张流水线卡（生成 / 上传 / 追更）+「需要处理」+「最近活动」；无任务时展示「先从连接开始」三步空态。

### 6.3 壳层与运行状态

- `App.vue`：壳层、离线细横幅、5s 运行状态轮询（页面隐藏时跳过，回到前台立即刷新）。
- `stores/running.ts`：聚合三模块运行中数量、运行条目 `items`、加权进度 `progress`、`lastUpdatedAt`；顶栏运行胶囊与 ActivityDrawer 使用。
- 侧栏 / 顶栏 / 命令面板（Ctrl+K）只做导航与展示，不直接调用业务接口。

---

## 7. 横切能力

### 7.1 日志与 WebSocket

- 每个执行类模块都有独立 `execution_logger`：把 Python logging 记录转成 WS 帧并写文件；文件是权威源，历史读取只读文件。
- 连接管理：[app/websocket/manager.py](../backend/app/websocket/manager.py) 支持 `int`（执行 id）与 `str`（自动化任务 `automation:{task_id}`）键；连接后发送最近 N 条帧。
- 前端 `utils/ws.ts` 与页面负责重连策略；自动化页面把「连接状态」「本轮状态」「任务运行状态」分开呈现（见 4.9）。

### 7.2 桌面外壳

- `run.py`：冻结态 `chdir` 到数据目录、stdio 重定向、后台 uvicorn、主线程 `desktop.py` 原生窗口；单实例互斥；端口占用自动顺延。
- `desktop.py`：窗口关闭默认收进托盘；托盘菜单「打开主界面 / 设置… / 快捷设置 / 打开数据目录 / 退出」；首屏地址带 `?v=<版本号>`。
- `api/desktop.py`：`info / autostart / preferences / fix-tray / open-taskbar-settings / open-data-dir / open-log-dir`；`open-log-dir` 支持 `kind=openlist|upload|automation|rename`，仅桌面态可用。

### 7.3 升级与缓存

- SPA 回退对 `index.html` 返回 `Cache-Control: no-cache, no-store, must-revalidate`；带哈希的 `/assets/*` 仍按文件缓存。
- 原生窗口首屏地址带版本号，升级安装后换新 URL，避免 WebView2 复用旧入口 HTML 导致新页面不可见。

---

## 8. 排查速查表

| 现象 | 先看哪里 | 常见原因 |
|------|----------|----------|
| 点「启动」提示任务正在执行 | 执行闸门 | 同任务已有活跃执行（等结束或取消） |
| 启动后没有日志 | 运行详情页连接状态 / 后端 `*_logs/execution_{id}.log` | WS 未连上、执行启动即失败（看执行记录 `error_code`） |
| 执行记录一直 `running` | 后端 `logs/app.log`；进程是否重启 | 进程崩溃/被杀，重启后会被置 `fail` + `PROCESS_RESTART` |
| 上传全部失败 | `upload_logs`；`upload_file_record.reason` | Token/目录错误（`B_CLOUD_ERROR`）、本地目录不可读 |
| 字幕没上传 | 上传日志「未匹配到视频的字幕」 | 字幕不在同目录、前缀/集数匹配不上 |
| 自动追更一直不动 | `/automation/execution` 运行阶段、运行记录 | 等待 A/B 空闲、指纹未变化（本地无新增文件） |
| 自动追更报 `B_OPENLIST_ERROR` | 轮次日志的「目录预热失败」行 | OpenList 不可达或目录被删；预热重试 3 次后仍失败 |
| 上传任务无法启动 | 上传任务列表的服务器列 / 执行日志 | 升级已清理旧任务；若服务器列显示「—」说明绑定缺失，重新创建上传任务 |
| 自动追更停止 | 运行记录错误码、托盘通知 | 连续 3 轮失败或致命配置错误 |
| 改名后文件名不对 | `/renamer` 重扫结果、`rename_logs/rename.log` | 集数解析、语言标记、拆分季设置 |
| 安装升级后看不到新页面 | WebView2 缓存、`index.html` 缓存头 | 旧入口 HTML 被缓存（4.20.1 已修，重新安装/刷新） |

---

## 9. 代码与接口索引

### 9.1 后端

| 模块 | 路由 | 服务层 | 引擎 |
|------|------|--------|------|
| STRM 生成 | [api/openlist.py](../backend/app/api/openlist.py) | [business/openlist/service.py](../backend/app/business/openlist/service.py) | [execution_engine.py](../backend/app/business/openlist/execution_engine.py)、[strm_generator.py](../backend/app/business/openlist/strm_generator.py) |
| 云盘上传 | [api/uploader.py](../backend/app/api/uploader.py) | [business/uploader/service.py](../backend/app/business/uploader/service.py) | [execution_engine.py](../backend/app/business/uploader/execution_engine.py)、[scanner.py](../backend/app/business/uploader/scanner.py)、[subtitles.py](../backend/app/business/uploader/subtitles.py)、[rename_engine.py](../backend/app/business/uploader/rename_engine.py) |
| 自动追更 | [api/automation.py](../backend/app/api/automation.py) | [business/automation/service.py](../backend/app/business/automation/service.py) | [execution_engine.py](../backend/app/business/automation/execution_engine.py)、[adapters.py](../backend/app/business/automation/adapters.py)、[change_detector.py](../backend/app/business/automation/change_detector.py) |
| 本地改名 | [api/renamer.py](../backend/app/api/renamer.py) | [business/renamer/service.py](../backend/app/business/renamer/service.py) | [planner.py](../backend/app/business/renamer/planner.py)（纯逻辑） |
| 桌面接口 | [api/desktop.py](../backend/app/api/desktop.py) | [desktop.py](../backend/app/desktop.py) | — |

### 9.2 前端

| 模块 | 页面 | 接口封装 |
|------|------|----------|
| STRM 生成 | `views/schedule/{TaskManage,Execution,RealtimeLog,TaskHistory}.vue` | `api/openlist.ts` |
| 云盘上传 | `views/upload/{TaskConfig,RenameRules,Execution,RealtimeLog,TaskHistory}.vue` | `api/uploader.ts` |
| 自动追更 | `views/automation/{TaskConfig,Execution,RealtimeLog,TaskHistory}.vue` | `api/automation.ts` |
| 本地改名 | `views/renamer/RenameFiles.vue` | `api/renamer.ts` |
| 连接与格式 | `views/config/GlobalConfig.vue`、`views/config/components/GenerationSettings.vue` | `api/openlist.ts`、`api/uploader.ts` |
| 今天 / 壳层 | `views/Today.vue`、`components/AppSidebar.vue`、`TopBar.vue`、`ActivityDrawer.vue`、`CommandPalette.vue` | `stores/running.ts`、`api/desktop.ts` |
