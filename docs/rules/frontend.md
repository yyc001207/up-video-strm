# docs/rules/frontend.md — 前端工程说明

> 核心规范见 [AGENTS.md](../../AGENTS.md)；项目总览见 [project.md](project.md)；后端实现见 [backend.md](backend.md)；模块任务流程见 [module-workflows.md](../module-workflows.md)。

## 技术栈

- Vue 3.5（`<script setup>` + TypeScript）+ Vite 8 + Element Plus 2.14（中文 locale `zhCn`，含 `@element-plus/icons-vue`）+ Pinia 4 + vue-router 5 + axios + dayjs + Sass
- Vite 开发服务器 `/api` 代理到后端并透传 WebSocket；包名 `up-video-strm-web`，npm / pnpm 均可
- 依赖清单：[frontend/package.json](../../frontend/package.json)

## 目录结构

```text
frontend/
├── src/
│   ├── main.ts / App.vue / router/index.ts  # 入口、壳层（手风琴侧栏 + 顶栏）、路由
│   ├── api/                # axios 实例 + openlist / uploader / automation / renamer / desktop / updater 接口封装
│   ├── stores/             # Pinia（openlist 业务 / running 运行状态聚合 / theme 主题）
│   ├── views/
│   │   ├── Today.vue       # 今天（默认页）：生成 / 上传 / 追更三张流水线卡 + 需要处理 + 最近活动
│   │   ├── schedule/       # STRM 生成模块：任务 / 开始执行 / 运行详情 / 运行记录 + components/DirTreePanel.vue
│   │   ├── upload/         # 云盘上传模块：任务 / 命名规则 / 开始执行 / 运行详情 / 运行记录
│   │   ├── automation/     # 自动追更模块：任务配置 / 开始执行 / 运行详情 / 运行记录
│   │   ├── renamer/        # 本地改名模块：批量改名（RenameFiles.vue）
│   │   ├── config/         # 连接与格式：服务器配置 + 视频/字幕格式 + 生成设置
│   │   └── Settings/       # 桌面设置页
│   ├── components/         # 通用组件（AppSidebar / TopBar / ActivityDrawer / CommandPalette / FlowCard / StatusPill / AvatarTile / EmptyState / ProgressRing / LogViewer / LogDrawerContent / SearchInput + Drawer / Modal / Form / FormDrawer / FormModal / QueryTable / SearchForm / Watermark / DirTreePanel；components-bak 为组件库参考目录，已从 tsconfig 排除）
│   ├── types/ / utils/     # 类型（openlist / uploader / automation / renamer / desktop / updater）、工具（date / ws / format / status / execution / updater）
│   ├── composables/        # 组合式函数（usePolling / useConfirmAction / useLogDir）：轮询、危险确认、日志目录的唯一入口
│   ├── __tests__/          # 纯函数与组合式函数单测（vitest，node 环境，不挂载组件）
│   └── styles/             # variables（鸿蒙 PC 令牌 + 历史令牌映射）/ ui（通用原语）/ element-reset（EP 变量映射）/ dark / global
├── index.html              # 标题「up-video-strm 控制台」+ 首屏主题预加载
├── vite.config.ts          # 别名 @ → src；dev server :5173；/api 代理 → 127.0.0.1:8000（ws 透传）
├── vitest.config.ts        # 单测：node 环境、@ 别名、只跑 src/__tests__/**/*.test.ts
├── .env.development / .env.production / tsconfig*.json
└── package.json / package-lock.json / pnpm-lock.yaml
```

## 路由与壳层

| 路由 | 页面文件 | 说明 |
|------|----------|------|
| `/` | `views/Today.vue` | 今天（默认页）：三张流水线卡 + 需要处理 + 最近活动 |
| `/schedule` | — | 重定向到 `/schedule/tasks` |
| `/schedule/tasks` | `views/schedule/TaskManage.vue` | 任务：任务 CRUD、快速添加、表格与批量删除 |
| `/schedule/execution` | `views/schedule/Execution.vue` | 开始执行：选任务、设执行模式并启动 |
| `/schedule/realtime` | `views/schedule/RealtimeLog.vue` | 运行详情：WebSocket 实时日志 |
| `/schedule/history` | `views/schedule/TaskHistory.vue` | 运行记录：任务概览（按任务统计）→ 执行记录两级，执行记录抽屉含完整日志 |
| `/schedule/config` | — | 旧路径兼容，重定向到 `/config` |
| `/config` | `views/config/GlobalConfig.vue` | 连接与格式：服务器配置 + 视频/字幕格式 + 生成设置 |
| `/upload` | — | 重定向到 `/upload/tasks` |
| `/upload/tasks` | `views/upload/TaskConfig.vue` | 任务：先选远端目录（复用 STRM 目录选择器，单选）再选本地目录，任务名称由远端目录自动生成；服务器全局唯一不提供选择；集数映射、命名规则（表格 + 批量删除） |
| `/upload/rename` | `views/upload/RenameRules.vue` | 命名规则 CRUD、可选自定义集数正则与模板预览 |
| `/upload/execution` | `views/upload/Execution.vue` | 开始执行：三栏工作区（选任务 / 执行参数 / 已选任务） |
| `/upload/realtime` | `views/upload/RealtimeLog.vue` | 运行详情：6 阶段进度、当前文件 / 当前目录 / 已上传字节与逐文件输出，支持批量排队 |
| `/upload/history` | `views/upload/TaskHistory.vue` | 运行记录：按任务汇总 → 执行记录 → 文件明细（相对目录 / 远端名称 / 远端路径）、日志回放 / 打开日志文件夹、重跑 |
| `/automation` | — | 重定向到 `/automation/tasks` |
| `/automation/tasks` | `views/automation/TaskConfig.vue` | 自动追更任务 CRUD：名称沿用所选 STRM 任务；绑定上传/STRM 任务（保存时校验同服务器 + 目录在扫描路径下）与上传/生成参数 |
| `/automation/execution` | `views/automation/Execution.vue` | 开始执行：批量启动/停止、运行阶段、3 项时间参数（写回任务配置） |
| `/automation/realtime` | `views/automation/RealtimeLog.vue` | 运行详情：任务 / 本轮 / 连接三层状态、自动重连、最近一轮日志显式加载 |
| `/automation/history` | `views/automation/TaskHistory.vue` | 运行记录：按任务/状态/时间范围筛选，详情抽屉（新增/跳过文件、A/B 执行摘要）、日志回放 |
| `/renamer` | `views/renamer/RenameFiles.vue` | 本地改名：扫描本机剧集目录 → 预览 SxxExx 目标名 → 勾选批量重命名（拆分季 / 从头编号 / 冲突策略 / 操作日志） |
| `/settings` | `views/Settings/index.vue` | 桌面设置（desktop 外壳导航仍按此路径跳转） |
| 其它 | — | 重定向到 `/` |

- 壳层（鸿蒙 PC 方向，视觉依据 [docs/prototype/linear-ui-refactor.html](../prototype/linear-ui-refactor.html)）：左侧 [AppSidebar.vue](../../frontend/src/components/AppSidebar.vue) 232px 单列（折叠 64px 图标轨道），结构为「工作区标识（logo + 名称 + 副标题 + 版本 chip）→ 分组导航 → 底部连接与格式 / 设置 / 收起 + 服务器摘要」。分组为「概览（今天）/ STRM 生成 / 云盘上传 / 自动追更」，另有一级菜单项「本地改名」（与「今天」一致，点击直接进入 `/renamer`，不参与手风琴；折叠态在图标轨道单独一组），展开态按组手风琴（同一时刻只展开一组，状态记在 `up-video-strm-nav-open-group`），单页分组只渲染静态组标题；折叠态渲染图标轨道，hover / focus 时浮出 `rail-pop` 子项菜单。窗口宽度小于 1080px（`NAV_LOCK_WIDTH`）自动收起并锁定（只提示、不展开），拉宽后解锁。折叠状态记在 `up-video-strm-sidebar-collapsed`。顶栏 [TopBar.vue](../../frontend/src/components/TopBar.vue) 56px：左侧「模块 › 页面」面包屑 + 页面简述（同名时只显示一次），右侧运行胶囊（`N 个任务运行中` 前带一个呼吸圆点 / `当前空闲` 不显示圆点，点击打开 [ActivityDrawer.vue](../../frontend/src/components/ActivityDrawer.vue)）、分隔线、搜索（Ctrl/Cmd + K 打开 [CommandPalette.vue](../../frontend/src/components/CommandPalette.vue)）、主题切换、刷新当前页面（App.vue 递增 `router-view` 渲染键重建页面）。`App.vue` 仅负责壳层、离线细横幅与 5s 运行状态轮询（页面隐藏时跳过，回到前台立即刷新），页面标题与简介只在顶栏面包屑出现，页面内不再渲染 `.page-head`；页面级操作按钮放进内容卡片（表格页统一放在 `QueryTable` 工具栏）。
- 展示名（路由不变）：任务调度 → STRM 生成，任务配置 → 任务，执行管理 → 开始执行，实时日志 → 运行详情，任务历史 → 运行记录；上传管理 → 云盘上传，重命名规则 → 命名规则；自动化任务 → 自动追更；改名工具 → 本地改名（页面名「批量改名」）；全局配置 → 连接与格式。默认进入「今天」（`/`），未匹配路由重定向 `/`。`document.title` 同步为「`<页面标题> - up-video-strm`」，默认「up-video-strm 控制台」。
- 「今天」首屏固定 5 个只读请求（`openlistApi.listTasks`、`openlistApi.listExecutions`、`uploaderApi.listExecutions`、`automationApi.listTasks`、`automationRunApi.active`，均 silent），任一失败只降级对应区块；无任务时展示「先从连接开始」三步空态；壳层 running store 的聚合请求不计入。
- 后端不可达时内容区顶部展示可关闭的离线细横幅，运行状态由 [stores/running.ts](../../frontend/src/stores/running.ts) 聚合（三模块运行中数量、`items` 运行条目、加权 `progress`、`lastUpdatedAt`，5s 轮询且页面隐藏时跳过；执行终态帧到达时由运行详情页立即刷新一次）。
- 原「五页签」语义改为独立路由页面：进入页面即按需加载，切换路由即刷新，不再依赖 tab 的 `reload`。
- 执行管理 → 实时日志通过路由 query 传参：任务调度为 `execs`（JSON 数组，元素 `{executionId, taskId, taskName, launch}`），上传管理为 `execs`（JSON 数组，元素 `{executionId, taskId, taskName}`）。实时日志页先建立 WebSocket，`onOpen` 后再调用 `startExecution`（保证先连日志再启动）；上传管理多个执行按队列串行启动与切换。
- 时间统一按**北京时间**解释与展示：一律使用 `utils/date.ts` 的 `formatDateTime`（`YYYY-MM-DD HH:mm:ss`）、`formatDate`（`YYYY-MM-DD`）或 `beijingMillis`（耗时计算），不要直接调用 dayjs 格式化；后端返回无时区墙钟字符串时按 `Asia/Shanghai` 解析，自带 Z / 偏移则先换算到北京时间。
- 列表页统一使用 `QueryTable`（`components/QueryTable/QueryTable.element.vue`）的四段式骨架：查询区（`SearchForm`）→ 分隔线 → 工具栏 → 表格 → 分页；页面根只用 `.page.page--list` 承担高度与内边距，卡片、查询区、工具栏、表格与分页的样式全部来自 `styles/ui.scss` 的 `.panel / .qt / .qt-* / .tbl` 原语，页面不再各自写 `.toolbar`、`.list-card` 或 `el-card` 列表骨架。查询区「重置」（含工具栏空态的「清除查询条件」与 `tableRef.reset()`）恢复 `initialSearch` 声明的**默认值**而不是清空：默认选项由页面通过 `initial-search` 传入（如任务状态 `task_status: 'enabled'`、执行状态 `status: 'all'`），未声明的字段才回到空值；重置同时清空表头筛选、回到第 1 页并清空行选择。
- 表格排序统一走表头图标：列配置 `sortable: true` 后由 `QueryTable` 透传 `sort-change`，`defaultSort`（`{ field: 列 key, order: 'asc' | 'desc' }`）同时设置首次请求的排序与表头箭头，页面在 `query` 里把 `params.sort` 映射成接口的 `sort / order`。
- 执行类页面的工作台（`.page--exec / .exec-grid / .exec-panel / .pick-row / .sel-row / .run-row`）已抽到 `styles/ui.scss`，STRM 生成、云盘上传、自动追更三个模块直接复用；其中「正在执行」面板（`.running-panel / .run-row`）仅 STRM 生成开始执行页使用，云盘上传与自动追更不再展示该卡片，运行态统一到运行详情 / 运行记录查看。
- 列表默认每页 20 条（可选 10 / 20 / 50），筛选或数据变化后回到第 1 页；滚动条只出现在表格卡片内部，页面上不得出现整页滚动条。`.page--list` 基础样式不含纵向 `gap`（列表页 `gap: 0`，由 QueryTable 卡片承担间距）。
- 例外：本地改名页（`/renamer`）内容量大，允许整页滚动——页面根使用 `.page`（`overflow: auto`）而非 `.page--fill` / `.page--list`，卡片作为 flex 子项不参与收缩（`flex: none` / `flex-shrink: 0`），卡片与表格内部不出现滚动条（4.20.1）。
- 三个模块运行记录的「明细」与「日志」抽屉底部保持一致：左侧「打开日志文件夹」，右侧「关闭」「查看运行详情」（`.drawer-footer` + `.drawer-footer__right`，页面内用 `space-between` 分列两端）。
- 表格行内操作为纯图标按钮（详见下一条）；工具栏里具名操作使用「图标 + 文字」（`.btn--sm`），刷新等无文字工具按钮用 `.btn--icon`，删除类加 `is-danger`。
- 列表筛选约定：QueryTable 查询区放「关键字 / 状态」，排序统一走表头升降序图标（不再在查询区放「排序」下拉）；三个模块的任务列表、运行记录一级与二级执行记录的筛选、排序与分页全部在服务端完成。任务列表默认按「创建时间」倒序，运行记录默认按「最后执行时间」倒序，从未执行的任务始终排在末尾。接口层仍接受 `start_time` / `end_time`（北京时间自然日，取「完成时间 → 开始时间 → 创建时间」中第一个可用值），但页面查询区**不提供时间筛选**，仅供接口 / 脚本使用；「未执行」不是执行状态枚举值，而是**无执行记录**的派生展示态，筛选时用哨兵值 `none`（STRM 任务列表 / 概览与上传列表 / 概览一致，后端按 `execution is None` 判定），页面统一显示「未执行」胶囊。
- 行内操作与查询按钮：表格「操作」列统一为**纯图标按钮**（`btn btn--text btn--icon` + `el-tooltip`，`aria-label` 与提示文案同名，尺寸 28×28、危险操作用 `is-danger`），不再显示文字；禁用态用外层 `.row-act` 的 `span` 包裹，保证悬浮提示仍可见（禁用按钮本身 `pointer-events: none`）。列宽按图标数量收紧（1 个 64px / 2 个 72px / 3 个 104px / 5 个 168px）。查询区的「搜索 / 重置」按钮由 `QueryTable` 固定传入 `Search` / `RefreshLeft` 图标（`SearchForm` 的 `searchIcon` / `resetIcon`），文字保留。
- 选择框约定：只有「任务状态」提供「全部任务」选项；执行结果 / 运行状态等选择框**不放「全部」**，清空即不筛该项（占位文案提示「全部结果 / 全部执行结果 / 全部运行状态」），清空后请求不带该参数。`initial-search` 里也不要给这类字段写 `'all'`——选项已无该项，Element Plus 会把原始值 `all` 直接显示出来。`initial-search` 里也不要给这类字段写 `'all'`——选项已无该项，Element Plus 会把原始值 `all` 直接显示出来。
- 查询区下拉即查：`SearchForm` 在 `handleUpdate` 中比对字段，改动字段属于 `type: 'select'` 时立即 `emit('search')`（关键字 / 日期范围仍走「搜索」按钮或回车），因此任务状态、执行状态、运行状态等选择框**选完立即查询**；下拉选项顺序统一为「全部任务 / 启用任务 / 停用任务」，默认值仍是启用任务。
- 状态命名约定：每个任务同时展示三个维度——**任务状态**（启用 / 停用，`is_active`）、**执行结果**（成功 / 失败 / 已取消，自动追更多「部分成功」，`last_result`）、**运行状态**（运行中 / 空闲 / 未执行，`run_state`）。运行中与未执行**不属于执行结果**；二级执行记录里的 `running` 显示为「进行中」，是记录级实时状态。三列不得共用「状态」这一含糊表头。状态的分层、取值、文案与可筛选性统一见 [status-model.md](status-model.md)，文案与筛选项必须取自 `src/utils/status.ts`（`TASK_STATUS_LABELS` / `EXECUTION_RESULT_FILTER_OPTIONS` / `EXECUTION_DETAIL_FILTER_OPTIONS` / `AUTOMATION_RUN_FILTER_OPTIONS` / `NO_EXECUTION_LABEL` / `UPLOAD_RECORD_STATUS_LABELS`），不要在页面里硬编码中文。 自动追更轮次的执行结果多一个 `partial`（部分成功），`StatusPill` 不支持该值，列表里必须用 `statusText/statusTone`（历史页）或等价的 `resultText/resultTone`（任务页）渲染，否则胶囊会空白只剩时间。
- 单元格插槽约定：`QueryTable` 的单元格插槽名逐字符等于 `cell-${column.key}`。列 key 带下划线时插槽必须同样带下划线（`#cell-task_status`）；更推荐用无下划线的 key + `dataIndex`（如 `{ key: 'active', dataIndex: 'is_active' }` → `#cell-active`）。写错时不会报错，只会静默渲染空串（见 `pitfalls.md` 第 4 条）。

## 页面与组件

- `Execution.vue`（STRM 生成）：三栏工作区 `page--exec / exec-grid / panel exec-panel`（左「选择任务」、中「执行参数」、右「已选任务」，宽度 3:1.5:1，`minmax(0,3fr) / minmax(240px,1.5fr) / minmax(240px,1fr)`，窄屏断点 3fr/1.5fr），左栏卡片头带「运行记录」入口。任务页带来 `?tasks=id1,id2` 时，页面加载完成后自动并入已选任务（`utils/execution.ts#parseTaskIds`）并清掉 query。左栏为搜索（`SearchInput`）+ 排序下拉（`.sort-select`：创建时间 ↓/↑、任务名称、最近执行，默认创建时间倒序）+ `.pick-row` 单选列表（`.cb` 勾选框、执行中锁定），底部 `.panel-foot` 显示「可选 N / 已选 N」与「全选可选」；中栏为执行模式 `.segmented`（增量 / 全量 / 仅 strm）+ 只读「参数快照」（并发、限流、输出根目录、远程前缀，取自 `store.config`）+ 互斥提示；右栏为已选清单、摘要与「清空 / 执行 N 个任务」。存在运行中任务时下方追加「正在执行」面板（`.run-row`：任务与触发来源、状态胶囊、进度条、视频计数、查看 / 取消），取消执行仍走统一确认。任务选择列表固定只请求启用任务（`store.fetchTasks` 内置 `task_status: 'enabled'`），停用任务不出现在卡片里，也不提供切换；任务页带入的停用任务会被跳过并提示。
- `GlobalConfig.vue`：单页 `.cfg-grid`（左服务器卡 1.35fr / 右格式卡 1fr / 下方 `GenerationSettings` 跨两列）。服务器卡头部为「服务器 + 状态点 + 在线/离线文案」与「刷新缓存 / 编辑 / 删除」，主体为 `server-url`（等宽字体 + 复制按钮）、`kv` 行（Token 状态胶囊、父级目录 `.dir-chips`）与缓存说明；无服务器时为空态 + 「新增服务器」。格式卡以 `.fmt-chips` 展示视频 / 字幕扩展名并按逗号拆分，附识别规则说明，编辑走抽屉。服务器新增 / 编辑改右侧抽屉（520px，地址、Token、父级目录、跳过校验、测试连通性，字段与按钮不变）。
- `TaskManage.vue`：`QueryTable` 四段式（查询区：任务名称搜索框（`SearchInput`）/ 执行状态 → 工具栏：任务列表计数、已选 N 与「批量执行」「批量删除」、「快速添加」主按钮、刷新 → 表格 → 分页）。筛选、排序与分页全部由服务端完成（`query` 直接带 `keyword / status / sort / order / page / pageSize` 请求接口）；列依次为「任务（名称 + 处理路径 + 执行中圆点）/ 输出目录 / 限流（任务覆盖值或继承全局）/ 任务状态 / 最近执行（状态胶囊 + 相对时间与结果）/ 创建时间 / 操作（图标按钮：执行或停止执行、编辑、停用·启用、删除）」，其中任务、最近执行、创建时间可点表头切换升降序，默认创建时间倒序。行内「执行」与选中态「批量执行」跳转 `/schedule/execution?tasks=id1,id2`，由开始执行页在任务加载后把任务并入「已选任务」并清掉 query（执行中的任务自动跳过并提示，入口同时禁用）；真正执行仍在开始执行页发起。任务编辑复用 `openFormDrawer`（名称 / 处理路径 / 输出目录 / 限流间隔 / 限流暂停），快速添加仍使用 `DirTreePanel.vue` 勾选目录批量建任务（抽屉内可预览、可删除单条、可新增父级目录）。查询区新增「任务状态」（全部任务 / 启用任务 / 停用任务，`initial-search` 默认 `task_status: 'enabled'`；选「全部任务」时请求带 `task_status=all`，后端不追加筛选、包含停用任务），表格新增「任务状态」列（启用 / 停用胶囊）；行内新增「停用 / 启用」切换（`POST /tasks/{id}` 只带 `is_active`）与「停止执行」（最近执行为执行中时取代「执行」按钮，`store.cancelExecution` 后立即重查，状态变为已取消）；停用任务行内「执行」置灰。
- `TaskHistory.vue`：两级结构。一级「任务概览」为按任务聚合（`QueryTable` 撑满容器，服务端筛选 / 排序 / 分页，默认按最后执行时间倒序，`最近执行` 列可点表头切换升降序；查询区任务名称（`SearchInput`）/ 任务状态 / 最近执行结果；列：任务、任务状态（启用 / 停用胶囊）、执行次数（成功 / 异常）、最近执行、累计视频、失败、查看记录），工具栏带任务 / 有记录 / 异常概览 chip（取自接口 `meta`）；统计取自接口 `stats`。二级为该任务全部执行记录（`QueryTable`，结果筛选、按执行时间排序、服务端分页；列：执行记录、任务、模式、视频进度、字幕、用时、执行结果、操作），工具栏左侧有「全部任务」返回与任务名 / 处理路径 / 记录总数，右侧为「开始执行 / 运行详情」。行内三个操作：「明细」打开 560px 抽屉（任务 / 状态、模式、视频与字幕成功数、用时、进度、开始结束、触发来源、处理路径、输出目录、日志文件、错误码，不含日志）；「日志」打开 720px 通用抽屉（`openDrawer` + `LogDrawerContent`），只渲染 `LogViewer` 终端（任务摘要、统计、进度与键值都在「明细」抽屉），底部为「打开日志文件夹 / 关闭 / 查看运行详情」；「重跑」按原执行固化的任务与模式经 `openlistApi.createExecution` / `batchCreateDirExecutions` 新建执行记录后跳转运行详情并启动，执行本身或同任务仍在运行时按钮置灰。一级查询区新增「任务状态」筛选（默认启用），一级表格新增「任务状态」列（启用 / 停用胶囊，目录执行汇总行为「—」）；概览计数随任务状态范围变化。
- `RealtimeLog.vue`（STRM 生成）：`.rt-page` 四段——工具条（标题、执行记录原生下拉、连接状态胶囊、启动中、状态胶囊 / 「无运行中任务」；右侧重连 / 清空 / 打开日志文件夹）→ 队列（批量排队时显示 `.q-chip`）→ `.rt-stats` 摘要（视频进度环 + 视频总数 / 视频成功 / 字幕成功 / 用时四项 + 右侧执行状态 / 当前任务 / 连接）→ 日志面板（`.log-toolbar` 级别筛选、关键字、返回开始执行 + `LogViewer`）。启动时序不变：先用路由 `execs` 建立 WebSocket，连接成功后再 `startExecution`。云盘上传与自动追更的运行详情复用同一套 `.rt-page` 骨架（样式已抽到 `styles/ui.scss`）。工具条右侧在当前执行仍运行时显示「停止执行」：确认后调用 `POST /api/openlist/executions/cancel`，页面立即把终态置为已取消并刷新顶栏运行胶囊。
- 通用组件：`AppSidebar.vue` / `TopBar.vue` / `ActivityDrawer.vue`（壳层与运行抽屉）、`QueryTable/QueryTable.element.vue`（卡片 + 四段式查询表格，内部为 Element Plus 表格与分页，搜索区复用 `SearchForm`；卡片不设整体左右内边距，查询区 / 工具栏 / 分页各留 20px，表格贴到卡片左右边缘）、`SearchInput.vue`（全站统一搜索框：`el-input` + 右侧搜索图标按钮，回车 / 点击触发 `search`，支持 `clearable / disabled / size`；配置式表单用 `FormFieldType` 的 `'search'` 渲染）、`Form/Form.element.vue`（配置式表单，供 `FormDrawer` / `FormModal` / `SearchForm` 组合）、`Drawer` / `Modal` / `FormDrawer` / `FormModal`（函数式浮层；页面所有抽屉 / 弹框统一通过 `openDrawer` / `openModal` / `openFormDrawer` / `openFormModal` 打开，不再直接使用 `el-drawer` / `el-dialog`；`DrawerFormFooter` / `DrawerDetailFooter` 为统一底部，`LogDrawerContent` 为日志抽屉内容；`openDrawer` / `openModal` 会把应用上下文绑定到浮层根节点，内容组件可直接使用全局注册的 Element Plus 组件、图标与 `v-loading`）、`Watermark/Watermark.element.vue`（水印，来自组件库同步）、`StatusPill.vue`（状态胶囊，映射到 `.pill--*`）、`EmptyState.vue`（`.empty` 空态：图标块 + 标题 + 说明 + 单行动）、`FlowCard.vue`（今天页流水线卡 + 进度条）、`LogViewer.vue`（固定深色终端：时间 / 级别 / 消息，自动滚动与「N 条新日志」胶囊，右键复制）、`AvatarTile.vue`、`ProgressRing.vue`、`CommandPalette.vue`、`DirTreePanel.vue`。
- `TaskConfig.vue`（云盘上传）：与 STRM 任务页同一套 `QueryTable` 四段式——查询区（任务名称搜索）→ 工具栏（任务列表计数、已选 N 与「批量执行」「删除」、「新建任务」、刷新）→ 表格 → 分页；筛选、排序与分页由服务端完成。列：任务（名称 + 本地目录）、远端目录、季数、起始集号、命名规则、创建时间、操作（执行 / 编辑 / 删除），任务与创建时间可点表头切换升降序（默认创建时间倒序）；行内「执行」与「批量执行」跳转 `/upload/execution?tasks=id1,id2`，由开始执行页并入已选。编辑仍为 520px 抽屉：远端目录复用 `components/DirTreePanel.vue` 的 `single` 模式（父级目录取连接与格式配置，点目录即选），选中后按 `utils/openlistPath.ts#buildTaskName` 自动生成只读任务名称；本地目录可点「浏览」调用桌面端 `window.pywebview.api.pick_directory()` 快速选择（网页版提示手动输入）；集号换算提示为「季内集号 = 绝对集号 − 起始集号 + 1」。查询区同样新增「任务状态」筛选（默认启用）、表格新增「任务状态」列与行内「停用 / 启用」；运行态由 `listExecutions({ status: 'running' })` 每 5s 轮询维护 `runningMap`（task_id → execution_id），命中时行内显示「停止执行」并调用 `POST /api/upload/executions/cancel`。
- `RenameRules.vue`（云盘上传）：`QueryTable` 列表（查询区按规则名称；工具栏计数、批量删除、新建、刷新；列：规则名称 / 命名模板 / 集数正则 / 更新时间 / 操作），编辑改为 560px 抽屉，保留模板变量 `{season}` / `{episode}` / `{ext}`、`:02` 补零说明与文件名预览（显示解析出的绝对集号或原因）；被任务引用的规则不可删除（后端返回具体规则名）。
- `Execution.vue`（云盘上传）：复用 STRM 开始执行的 `.page--exec / .exec-grid / .panel.exec-panel` 三栏骨架（左「选择任务」、中「执行参数」、右「已选任务」）。左栏搜索 + 排序下拉（`.pick-search .sort-select`，创建时间 ↓/↑、任务名称）+ `.pick-row` 勾选，底部「可选 N / 已选 N」与「全选可选」；中栏同名冲突用 `.segmented`（跳过 / 覆盖 / 追加后缀）、并发上传与失败重试为数字输入、试运行用 `.switch`，附参数说明；右栏已选清单、摘要与「清空 / 执行 N 个任务」。任务页 `?tasks=` 进入时自动并入已选并清掉 query。批量创建执行记录后跳转运行详情，由 WS 连接成功后逐个启动；本页不渲染「正在执行」面板。左栏任务列表固定请求 `task_status: 'enabled'`，停用任务不出现在选择卡片里。
- `RealtimeLog.vue`（云盘上传）：复用 `.rt-page` 骨架——工具条（标题、执行记录下拉、连接 / 启动中 / 状态胶囊，右侧重连 / 清空 / 打开日志文件夹）→ 队列（多执行时 `.q-chip`）→ `.rt-stats`（文件进度环 + 文件总数 / 成功 / 跳过 / 失败 + 右侧已上传 / 用时 / 当前文件 / 当前目录）→ `.log-shell`（级别、关键字、行数、返回开始执行 + `LogViewer`）。批量排队时一个执行结束后自动连下一个；状态帧结束后自动切到下一个，全部结束停留回放最近日志。「停止执行」在未收到终态时显示于工具条右侧，确认后调用 `POST /api/upload/executions/cancel` 并立即回显已取消。
- `TaskHistory.vue`（云盘上传）：两级结构，一级「任务概览」为 `QueryTable`（查询区：任务名称 / 任务状态 / 最近执行结果；工具栏：任务数量、任务 / 有记录 / 异常 chip、日志文件夹、开始执行、刷新；列：任务、任务状态、季数 / 起始集、最近执行、文件、耗时、执行次数、查看记录），筛选、排序与分页由服务端完成，默认按最后执行时间倒序，`最近执行` 列可切换升降序。二级为该任务执行记录（`QueryTable`，执行结果筛选、按执行时间排序、服务端分页；列：执行记录、执行结果、谁启动的、冲突策略、文件进度、跳过、失败、耗时、开始时间、操作），工具栏左侧「全部任务」返回与任务名 / 本地 → 远端目录，右侧日志文件夹 / 开始执行 / 运行详情 / 刷新。「明细」为 760px 通用抽屉（`openDrawer` + `UploadRecordsDrawer`）：顶部为执行摘要（任务 / 状态、文件成功 / 跳过与失败 / 用时、进度、开始结束、触发来源、执行参数、日志文件、错误码），下方为文件粒度表格（本地文件、相对目录、远端名称、远端路径、大小、状态、原因）；「日志」抽屉只渲染 `LogViewer` 终端（无摘要 / 统计 / 键值），底部为「打开日志文件夹 / 关闭 / 查看运行详情」；「重跑」按原执行固化参数新建执行并跳转运行详情（不继承试运行），执行中的记录按钮置灰。一级查询区新增「任务状态」筛选（默认启用），一级表格新增「任务状态」列（启用 / 停用胶囊）。
- 自动追更四页：`TaskConfig.vue`（`QueryTable` 服务端筛选 / 排序 / 分页：查询区按任务名称搜索，可按任务状态与运行状态筛选；工具栏计数、已选 N 与「批量执行」「删除」、「新建任务」、刷新；列：任务（轮次 + 运行中圆点）、上传任务、STRM 任务、运行参数、状态（运行中 / 空闲胶囊）、最近扫描（相对时间 + 第 N 轮，`title` 悬浮原始时间）、创建时间、操作（任务 / 最近扫描 / 创建时间可切换升降序，默认创建时间倒序）；行内「执行 / 批量执行」跳转 `/automation/execution?tasks=`；存在运行中任务且无勾选时每 5s 静默刷新当前页）、抽屉编辑（任务名称只读沿用所选 STRM 任务名称；上传 / STRM 任务被占用时置灰并显示绑定者；未选中时为 `null`；抽屉仅保留上传并发 / 失败重试 / 生成模式，3 项时间参数移至开始执行）、`Execution.vue`（复用 `.page--exec / .exec-grid` 三栏骨架：左「选择任务」（搜索 + 排序下拉：创建时间 ↓/↑、任务名称、最近执行 + `.pick-row`，运行中锁定；底部「全选可选」「重置指纹」）、中「执行参数」（空闲等待上限 / 阶段超时 / 轮次间隔：默认取所选任务的当前配置，多选且取值不一致时置空并提示「多任务取值不同，留空不修改」，提交时写回任务配置并持续生效；数字输入框固定 180px 宽）、右「已选任务」（摘要、清空 / 启动）；启动成功后自动跳转 `/automation/realtime?task_id=`；本页不渲染「正在执行」面板，运行态统一到运行详情 / 运行记录查看）、`RealtimeLog.vue`（复用 `.rt-page`：工具条为标题 + 任务下拉 + 任务 / 本轮 / 连接三枚胶囊 + 重连 / 查看最近一轮 / 清空 / 打开日志文件夹；摘要卡展示当前轮次 / 当前阶段 / 本轮状态 / 用时与右侧执行状态 / 当前任务 / 连接；三层状态互不冒充，推导集中在 `frontend/src/utils/automationState.ts` 的 `deriveRunDetailView` 并由 `src/__tests__/automationState.test.ts` 覆盖；`connectAutomationWs(taskId)` 连接 `/api/automation/ws/{task_id}`，回放帧带 `replay: true` 由页面直接丢弃；单轮终态后不断开，显示「下一轮 HH:mm:ss」，仅任务停止才断开；断线且任务仍运行时按 1s/3s/5s 自动重连（最多 5 次，标签「重连中」）；失败时摘要上方显示「本轮失败：原因」；历史日志显式加载；日志含 A/B 镜像行）、`TaskHistory.vue`（两级结构：一级「任务概览」为 `QueryTable`，查询区任务名称 / 任务状态 / 运行状态（运行中 / 空闲），工具栏任务数量、运行中 chip、日志文件夹、开始执行、刷新，列：任务（名称 + 上传 → STRM + 运行中圆点）、上传任务、STRM 任务、最近执行（只给相对时间，运行态由「运行状态」列承担）、轮次、任务状态（启用 / 停用胶囊）、运行状态（运行中 / 空闲胶囊）、查看记录，筛选、排序与分页由服务端完成，默认按最后执行时间倒序且「最近执行」列可切换升降序；二级为该任务执行记录（`QueryTable` 服务端分页与按运行时间升降序，查询区执行结果，工具栏「全部任务」返回、任务名与上传 → STRM、日志文件夹 / 开始执行 / 运行详情 / 刷新，列：执行记录、执行结果、阶段、新增 / 跳过文件、A/B 执行摘要、开始 / 结束时间、日志）；行内三个操作：「明细」打开 560px 抽屉（轮次 / 执行结果 / 阶段、新增与跳过文件、空闲等待、开始结束、A/B 执行摘要、错误码、日志文件，不含日志）；「日志」抽屉只渲染 `LogViewer`（轮次 / 状态 / 统计 / 键值 / A/B 执行都在「明细」），底部为「打开日志文件夹 / 关闭 / 查看运行详情」；「重跑」确认后调用 `automationRunApi.start` 立即启动该任务新一轮并跳转运行详情，页面每 5s 刷新 `GET /active` 维护运行中任务集合，本轮或任务循环在跑时按钮置灰）。任务状态：三页都新增「任务状态」维度（任务页筛选 + 列 + 行内「停用 / 启用」，运行记录一级新增「任务状态」列与「运行状态」列（原「状态」改名，避免与任务状态混淆）、筛选默认启用，开始执行固定只取 `task_status: 'enabled'`）；任务页运行中行内显示「停止执行」→ `automationRunApi.stop`，运行详情工具条在存在运行实例时显示「停止执行」；运行记录的运行详情下拉用 `task_status: 'all'`，保证停用任务的历史仍可查看。运行中仅允许改 `is_active`（停用后引擎在下一轮开始前退出）。
- 本地改名（`views/renamer/RenameFiles.vue` 单页）：「选择文件夹」面板头（标题 + 说明 + 「操作日志」）+ 路径输入 / 浏览 / 扫描、`.ren-stats` 扫描摘要 chip、`.ren-scan-note`、`.ren-warn` 告警+ 每剧集一张 `.panel`（`.show-head` 名称与结构、每季 `.season-head` 的「全选 / 从头开始编号」、一级结构且文件数 > 1 时的 `.ren-split` 拆分季行）+ 计划表 `.tbl.ren-tbl`（勾选 / 原文件名 / 可编辑目标名 / 状态 `.ren-chip`）+ 底部 `.ren-actions`（已勾选计数、冲突策略、保留语言标记、自动编号、重新扫描、开始重命名）。执行前校验 `.5` 特殊集、空目标名与目标重名，覆盖策略二次确认；执行按每批 20 条请求，进度弹窗用 `.progress-line` 与计数，完成后结果弹窗列出跳过 / 失败原因并自动重扫；操作日志抽屉读取 `GET /api/renamer/logs` 并可打开日志文件夹。
- 任务调度 / 上传管理的「开始执行」与「运行记录」表格均新增「谁启动的」列：`trigger_source === 'automation'` 时显示自动化任务名（`trigger_name`），否则显示「手动」；两者的运行记录工具栏均提供「日志文件夹」入口。

## 设计与令牌

- 公共组件：`components/DirTreePanel.vue` 由 STRM 任务页与上传任务页共用（`v-model` 多选；上传页用 `single` 单选并以 `@pick` 回填远端目录）。
- 方向：鸿蒙 PC（华为 HarmonyOS 桌面）——品牌蓝 `#0A59F7`、浅灰底 `#F2F4F7`、白卡片、14/16px 卡片圆角、10px 控件圆角、克制的 1px 分隔线、系统字体栈 + 等宽数字；深色为深灰四层（`#14171C` 起）而非纯黑。完整原型见 [docs/prototype/linear-ui-refactor.html](../prototype/linear-ui-refactor.html)。
- 令牌分两层（`styles/variables.scss`）：
  1. **规范令牌**（新页面与新组件只用这层）：`--bg / --bg-soft / --surface / --surface-2 / --surface-3 / --hover / --hover-2 / --line / --line-2 / --line-3 / --t1..--t4 / --brand / --brand-2 / --brand-3 / --brand-soft / --brand-soft-2 / --brand-line / --success / --warning / --danger（均带 *-bg） / --r-xs..--r-2xl / --sh-1..--sh-3 / --ease / --font / --mono / --sidebar-w / --topbar-h / --note-*`。
  2. **历史令牌**（仅未改造页面沿用）：`--up-*` 颜色与 `--up-strm-*` 尺寸全部映射到规范令牌，颜色随主题自动跟随，不再单独维护色板。
- 通用原语（`styles/ui.scss`，全局类名，供页面直接使用）：`.btn(--primary/--danger/--ghost/--text/--sm/--icon)`、`.panel(-head/-title/-sub/-body/-foot)`、`.pill--*`、`.dot--*`、`.chip(--mono/--accent/--ghost/--sm)`、`.code-chip`、`.field / .input / .search`、`.switch / .sw / .cb / .segmented`、`.qt / .qt-search / .qt-toolbar / .qt-pager`、`.tbl / .tbl-head / .trow`、`.bar`、`.empty`。三个模块共用的骨架也已下沉：开始执行 `.page--exec / .exec-grid / .exec-panel / .pick-row / .sel-row / .run-row`，运行详情 `.rt-page / .rt-toolbar / .rt-stats / .rt-side / .rt-figures / .conn / .rt-queue / .q-chip / .log-shell / .log-toolbar / .log-body`，运行记录抽屉 `.exec-detail / .detail-hero / .stat-grid / .kv-list / .detail-term / .drawer-footer`，列表单元格 `.cell-main / .cell-path / .cell-status / .sub-meta / .num-cell / .row-actions--always`。页面只写自己的专有布局，不再各自定义按钮、卡片、状态胶囊。
- 颜色一律使用规范令牌（Element Plus 组件在 `styles/element-reset.scss` 中把 `--el-*` 映射到同一套令牌）；圆角 6 / 8 / 10 / 14 / 16 / 20；字号 12 / 12.5 / 13 / 13.5 / 14 / 15 / 17 / 22 / 24 / 26；侧栏 232（折叠 64）、顶栏 56。
- 表格统一：表头 44px（12.5px、`--surface-2` 底）、行高 54px、左/右内边距 20px、计数列右对齐 `tabular-nums`、`0/0` 显示为 `—`、末列可 `fixed="right"`。
- 交互细节：`:focus-visible` 焦点环（深色提亮），但 Element Plus 表单控件（`.el-input / .el-select / .el-textarea / .el-input-number`）内部禁用全局 outline，避免聚焦时出现「外层边框 + 内层小框」的双层蓝框（深色模式尤其明显）；尊重 `prefers-reduced-motion`；删除类确认统一走 `useConfirmAction`，文案写明对象、数量与不可恢复。
- 设计依据：[docs/prototype/linear-ui-refactor.html](../prototype/linear-ui-refactor.html)（同目录旧方案 v4.19.0-ui-next-plan.md 已被本次重构取代）。

## 复用判据

完整方案与实测重复点见 [docs/pending-design-and-plans/v4.19.5-frontend-reuse-plan.md](../pending-design-and-plans/v4.19.5-frontend-reuse-plan.md)；落地时的硬性规则：

- **纯函数（鼓励抽）**：不 import Vue / DOM / router / store / api，输入输出都是纯数据；同一逻辑出现第 2 份实现即合并并删除原实现；必须有单测；放在 `src/utils/<domain>.ts`。现有：`utils/format.ts`（`triggerText` / `countText` / `durationText` / `clockText`）、`utils/status.ts`（`PHASE_LABELS` / `PHASE_LABELS_HISTORY` / `CONNECTION_META` / `AUTOMATION_RUN_STATUS_LABELS`）、`utils/execution.ts`（`percentOf` / `scheduleProgress` / `uploadProgress`）、`utils/date.ts#toBeijingDayRange`、`utils/openlistPath.ts`（`buildTaskName` / `joinOutputRoot`）。
- **组合式函数（谨慎抽）**：只封装状态机语义（启动 / 停止、去重、清理），参数 ≤ 3、返回值 ≤ 8，不 import store、不接收组件实例；页面仍负责取数、错误处理、文案；必须先在一页试点证明页面变短且行为等价。现有：
  - `composables/usePolling.ts`：`usePolling(task, { interval = 5000, immediate = false, visibleOnly = true })` → `{ start, stop, tick }`；同一时刻只保留一条定时器，上一轮未完成时跳过，`visibleOnly` 时 `document.hidden` 跳过，组件卸载自动停止。**全站唯一允许调用 `setInterval` 的位置**（依赖第三方库内部计时的除外）。
  - `composables/useConfirmAction.ts`：`useConfirmAction()` → `{ confirmDanger({ title, message, confirmText?, cancelText? }) }`；统一 `warning` + `el-button--danger`，取消 / 关闭返回 `false`。**全站唯一允许直接调用 `ElMessageBox.confirm` 的位置**。
  - `composables/useLogDir.ts`：`useLogDir('openlist' | 'upload' | 'automation' | 'rename')` → `{ open() }`；带重入保护，失败提示沿用后端文案（由请求拦截器展示），页面不再各写 try/catch。**全站唯一允许调用 `desktopApi.openLogDir` 的位置**。
- **组件（默认不抽）**：需同时满足「≥3 处使用且语义一致、内部承载非平凡决策、删除后每个使用点至少多写 10 行、props ≤ 5 且 slots ≤ 2、不是第三方 props 同构转发」；已存在且合格的维持现状（`StatusPill` / `EmptyState` / `LogViewer` / `FlowCard`）。
- **否决**：同构转发、只有布局、只有一个使用点 → 撤回本批并删除文件；单批 ≤ 3 个新文件、≤ 15 个调用点。
- **不改交互**：详情页 / 抽屉形态、弹窗形态、状态组件合并等交互变更不随复用批一起做，需另立方案确认。

## 接口与状态

- axios 实例：[api/index.ts](../../frontend/src/api/index.ts)（响应拦截统一拆包 `code === 200`；错误提示按文案 3s 去重；请求 config 传 `{ silent: true }` 时不弹提示，供轮询使用）；业务接口：[api/openlist.ts](../../frontend/src/api/openlist.ts)；桌面接口：[api/desktop.ts](../../frontend/src/api/desktop.ts)（含 `openLogDir('openlist' | 'upload' | 'automation' | 'rename')`，调用 `POST /api/desktop/open-log-dir` 在资源管理器中打开对应日志目录；网页版返回 400 提示仅 Windows 本地环境支持）。
- 后端 API 基址由 `VITE_API_BASE_URL` 控制（默认 `/api`）。
- Pinia store：[stores/openlist.ts](../../frontend/src/stores/openlist.ts)（业务，含 `runningCount` 与 `fetchRunning(silent)`）、[stores/running.ts](../../frontend/src/stores/running.ts)（壳层运行状态聚合：三模块运行中数量、运行条目 `items`、加权进度 `progress`（运行数 ≤5 且每条目有分母时才算）、`lastUpdatedAt`、离线判定；5s 轮询且页面隐藏时跳过，回到前台立即刷新，失败时清空条目）、[stores/theme.ts](../../frontend/src/stores/theme.ts)（浅色/深色/跟随系统，localStorage 记忆，键名 `up-video-strm-theme`，首屏无闪烁）。
- WebSocket 工具：[utils/ws.ts](../../frontend/src/utils/ws.ts)，连接 `ws://.../api/openlist/ws/{execution_id}`；`connectAutomationWs(taskId)` 连接 `ws://.../api/automation/ws/{task_id}`。
- 桌面外壳导航桥：[main.ts](../../frontend/src/main.ts) 把路由挂到 `window.__upVideoStrmNavigate(path)`，托盘菜单「设置…」通过它直接切页而不整页重载（后端 [desktop.py](../../backend/app/desktop.py) 调用）。
- 应用更新接口：[api/updater.ts](../../frontend/src/api/updater.ts)（`check` / `download` / `status` / `install`，`types/updater.ts` 定义字段）；设置页「关于 → 软件更新」默认直连检查 GitHub Release，下载中通过 `usePolling` 每 800ms 静默轮询 `/api/updater/status`（页面隐藏跳过，终态自动停止），完成后调用 `/install` 运行安装包；`utils/updater.ts` 提供 `clampPercent` / `formatBytes` 纯函数（`src/__tests__/updater.test.ts` 覆盖）。

## 常用命令

安装、启动与构建命令见 [README.md 快速开始](../../README.md#方式二源码运行)（`npm run build` = `vue-tsc` + `vite build`）。

- 本地完整类型检查：`npx vue-tsc -b --force`（`tsconfig.json` 为 solution 风格，裸 `vue-tsc` 不会真正检查 `src`）。
- 纯函数单测：`npm test`（`vitest run`，node 环境，用例在 `src/__tests__/`）；监听模式 `npm run test:watch`。`tsconfig.app.json` 已排除 `src/__tests__`，单测不参与应用类型检查。
- TypeScript 6 起 `baseUrl` 弃用，`tsconfig.app.json` 已显式设置 `ignoreDeprecations: "6.0"`。
- 受限环境（如沙箱）中 Vite 构建可能因 `exec("net use")` 报 `spawn EPERM`，需放宽文件/进程权限后重试。

> 开发服务器与后端端口被占用时须自动切换，并保持 [vite.config.ts](../../frontend/vite.config.ts) 代理目标与后端实际端口一致（见 [AGENTS.md](../../AGENTS.md) 规则 4）。
