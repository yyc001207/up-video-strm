# 版本记录（CHANGELOG）

本文件专门记录 **up-video-strm** 的版本演进：每个交付版本的级别、日期、变更要点与提交号，以及版本级别为何这样判定。开发规范与交付流程见 [AGENTS.md](AGENTS.md)。

## 版本规则

版本号遵循 [SemVer](https://semver.org/lang/zh-CN/) `MAJOR.MINOR.PATCH`。唯一版本源是 `backend/app/version.py` 的 `__version__`，由 `packaging/bump_version.py` 同步到 `frontend/package.json`、`frontend/package-lock.json`、`packaging/version_info.txt`（四处必须一致，打包脚本会校验）。

| 位 | 何时递增 | 本项目实例 |
|----|----------|------------|
| `MAJOR` | 不兼容变更：接口移除/改名、配置或数据库结构破坏性调整、部署方式变更 | 3.0.0 单服务器化；4.0.0 移除接口字段与配置项 |
| `MINOR` | 新增功能：新页面、新接口、新交互、新配置项 | 2.1.0 前端 UI 重构；3.1.0 连通性测试；4.1.0 测试版打包 |
| `PATCH` | 缺陷修复、样式/文案微调、性能优化、依赖安全更新 | 2.0.1 重命名与 Docker 清理 |

- 一次交付只递增一次；多个改动合并按最高级别递增。
- 每次递增必须在本文件「未发布」下方新增对应条目，记录版本号、日期、级别与 commit。
- 纯文档 / 规范整理不递增版本，也不单独发版。
- **正式 / 非正式与安装包标识**：只有发布标签 `v<版本>` 对应的版本才算「正式版本」，其余（含本地打出的「正式包」）均为「非正式版本」；安装包标识只分「测试 / 正式」两类并附版本号。本文件条目按该口径表述，细则见 [docs/rules/project.md § 版本类别与安装包标识](docs/rules/project.md#版本类别与安装包标识)。
- 仓库内可追溯的起点为 **2.0.0**（首个 Git 提交），更早的产品历史不在本仓库。

## 时间线标注说明

每个版本条目标题末尾的括号（如 `（正式版本）` / `（非正式版本）`）按下列口径标注（规则见 [docs/rules/project.md](docs/rules/project.md#版本类别与安装包标识)）：

- **正式版本**：存在发布标签 `v<版本>` 且已发布 Release（本地只能校验标签，Release 状态以发布页为准）。当前满足：4.10.3、4.11.0、4.16.0、4.19.5、4.19.7、4.20.0、4.20.1、4.21.0、5.1.0、5.5.5、5.6.0。
- **非正式版本**：其余全部版本，包括本地用 `build.ps1` 打出的「正式包」。
- 非版本条目（如「文档整理」）不做标注；同一版本后续补打标签并发布 Release 时，把该条目标为「正式版本」并更新上面的清单。

## 未发布（Unreleased）

- 暂无。

## [5.12.0] - 2026-12-20（非正式版本）

**级别：MINOR（设置页新增软件更新：检查 GitHub Release、下载并运行安装包）** · 代码见 `0a4adf6`

- **后端更新模块**：新增 `backend/app/business/updater.py` 与 `backend/app/api/updater.py`（路由前缀 `/api/updater`）——`GET /check` 请求 GitHub 最新 Release 并比较版本；`POST /download` 启动后台下载（校验 `asset_name`，缓存过期时自动重新拉取最新 Release）；`GET /status` 返回进度 / 来源 / 路径；`POST /install` 仅运行 `updates/` 目录内的 `.exe`（Windows，`os.startfile`）。
- **网络策略**：默认直连 `api.github.com` 与 Release 资产的 `browser_download_url`，直连失败后按序切换代理前缀 `https://gh-proxy.com/`、`https://ghproxy.net/`（完整 GitHub URL 直接拼接）；检查结果与下载状态均回传「直连 / 代理（域名）」来源；API 超时 8s（连接 4s），下载读超时 30s（连接 8s）。
- **安装包选择与校验**：正式版匹配 `up-video-strm-<版本>-win-x64-setup.exe`（缺失时回退非测试版安装包），测试版只匹配 `up-video-strm-test-<版本>-win-x64-setup.exe`；下载流式写入 `<数据目录>/updates/<资产名>.part`，按 Release 资产 `size` 与 `sha256` 摘要校验通过后替换为最终文件，失败清理 `.part` 并切换下一来源；下载过程按来源回传当前来源与进度。
- **设置页**：「关于」下新增「软件更新」：检查更新按钮、当前 / 最新版本与检查来源、更新说明、匹配安装包大小；下载进度条与来源、失败提示与重试、完成后显示保存路径与「运行安装包」；下载中每 800ms 经 `usePolling` 静默轮询状态，终态自动停止。新增 `api/updater.ts`、`types/updater.ts`、`utils/updater.ts`（`clampPercent` / `formatBytes` 纯函数）。
- **文档与忽略规则**：README 特性表、用户手册 §3.15「检查更新与安装」与 §5.8 升级方式、`docs/rules/backend.md` / `frontend.md` 同步；`.gitignore` 增加 `backend/updates/`。
- **测试**：后端 `backend/tests/test_updater.py` 17 项（版本比较、资产选择、直连 / 代理回退、全部失败、大小与 sha256 校验、下载任务状态流转、安装路径与平台校验）全部通过；前端 `npm run type-check`、`npm test`（84 项，新增 `updater.test.ts` 4 项）、`npm run build` 全部通过。

## [5.11.4] - 2026-12-19（正式版本）

**级别：PATCH（同步通用组件库并统一页面浮层为通用组件封装）** · 代码见 `c70c398`

- **通用组件同步**：从 `components-bak` 同步 `Drawer` / `Modal` / `FormDrawer` / `FormModal` 更新——`DrawerActions` / `ModalActions` 支持泛型与 `close`、`setConfirmLoading`，新增 `footerRender` / `footerProps` / `footerRef` 自定义底部，表单抽屉 / 弹框补充 `FormDrawerActions` / `FormModalActions`（含 `reset`）与底部配置；新增 `Watermark/Watermark.element.vue` 与 `types.ts`（Element Plus 版水印）。`Form` / `QueryTable` / `SearchForm` 保留项目内已有增强（`search` 字段、`defaultSort`、重置回 `initialSearch`、下拉即查、卡片骨架），未被旧版参考文件覆盖。
- **浮层替换**：页面与壳层中全部 `el-drawer` / `el-dialog` 直接使用改为通用组件——`openDrawer` / `openModal` 打开抽屉与弹框，`DrawerFormFooter`（取消 / 确认）、`DrawerDetailFooter`（日志文件夹 / 关闭 / 查看运行详情）、`LogDrawerContent`（日志加载 + `LogViewer`）作为通用底部与内容；涉及 `GlobalConfig`、`GenerationSettings`、`RenameFiles`、`schedule/upload/automation` 三个 `TaskConfig` / `TaskHistory`、`RenameRules`、`TaskManage` 与 `ActivityDrawer` / `TopBar`，抽屉尺寸、标题、底部按钮、遮罩 / ESC / 关闭按钮行为、销毁重建与表单校验保持原样。
- **通用组件实现调整**：`openDrawer` / `openModal` 将应用上下文绑定到浮层根 vnode（`components/appContext.ts`，`main.ts` 注册），内容组件与 `footerRender` 可直接使用全局注册的 Element Plus 组件、图标、`v-loading` 及路由 / Pinia 注入；`StatusPill` 的 `status` 类型放宽以兼容后端字符串；`UploadHistorySummaryItem` 补齐 `run_state` / `last_result` 字段；`tsconfig.app.json` 排除 `components-bak` 参考目录。
- **文档**：`docs/rules/frontend.md` 更新目录结构、通用组件说明与两个运行记录页的抽屉实现描述。
- **测试**：新增 `floatingContext.test.ts`；`npx vue-tsc -b --force`、`npm run test`（80 项）、`npm run build` 全部通过；无头浏览器冒烟覆盖配置、上传任务 / 命名规则、自动追更任务、STRM 快速添加与三个模块运行记录明细 / 日志抽屉，控制台无错误。

## [5.11.3] - 2026-12-13（正式版本）

**级别：PATCH（统一二级执行记录的「执行结果」口径）** · 代码见 `5f09939`

- **口径统一**：三个模块的二级列表（STRM 执行记录、云盘上传执行记录、自动追更轮次）一致——**执行结果只表达已结束的结局**；本条记录还在跑时该列显示「—」，进度分别看视频 / 字幕列、文件进度列、阶段列。
- **代码**：STRM 与云盘上传二级的 `#cell-status` 对 `status === 'running'` 显示「—」，与自动追更上一版行为对齐；筛选本就不提供「进行中」。
- **文档**：`manual/用户手册.md` 3.7 / 3.12 二级列说明补「未结束显示 —」，与 `status-model.md` 第 2 节一致。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.11.2] - 2026-12-13（非正式版本）

**级别：PATCH（自动追更执行记录的执行结果不再出现「运行中」）** · 代码见 `9debc30`

- **现象**：自动追更「运行记录」二级（轮次列表）的执行结果列仍会出现「运行中」，与三维口径（执行结果只表达已结束的结局）不符。
- **修复**：未结束的轮次在该列显示「—」，进度由同行的「阶段」列表达；查询区的执行结果筛选去掉「运行中」选项（保留成功 / 部分成功 / 失败 / 已取消）。
- **文档**：`docs/rules/status-model.md` 第 2 节与列表矩阵改为「未结束显示 `—`」，`manual/用户手册.md` 3.13.4 二级列说明同步。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.11.1] - 2026-12-13（非正式版本）

**级别：PATCH（修复自动追更「执行结果」胶囊空白：`partial` 不被 StatusPill 支持）** · 代码见 `756d1e4`

- **现象**：自动追更任务概览/任务列表的「执行结果」列只显示「4 分钟前」，没有结果胶囊。
- **根因**：自动追更轮次的结果多了 `partial`（部分成功），而 `StatusPill` 只认 `running / success / fail / cancelled / queued / never / pending`。传入 `partial` 时组件算出未定义的色调与文案，渲染出一个**空白胶囊**，视觉上就只剩下面的相对时间。
- **修复**：两处改用自动追更自己的文案/色调映射——运行记录一级用 `statusText/statusTone`，任务列表用新增的 `resultText/resultTone`（覆盖 `partial`），不再走 `StatusPill`；顺带移除任务页已无用的 import。
- **文档**：`docs/rules/frontend.md` 状态约定补一句「`partial` 必须走 `statusText/statusTone` 或 `resultText/resultTone`，否则胶囊空白」。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.11.0] - 2026-12-13（非正式版本）

**级别：MINOR（任务状态体系改为三维：任务状态 / 执行结果 / 运行状态）** · 代码见 `2d44965`

- **三维拆分**：新增任务层「运行状态」`run_state`（`running` 运行中 / `idle` 空闲 / `never` 未执行）；「运行中」「未执行」从执行结果中移除，执行结果只保留已结束的 `success / fail / cancelled`（自动追更另有 `partial`）。任务列表与运行记录（一级概览）都返回 `is_active`、`last_result`、`run_state` 三个字段，并同时展示三列、各自可筛。
- **接口**：三个模块的任务列表与运行记录概览新增 `run_status` 参数；`status` 改为只筛执行结果（`fail` 只匹配失败）。旧调用 `status=running|none`（自动追更 `idle`）自动折算到 `run_status`，响应结构不变，保持兼容。
- **派生规则**（`app/utils/helpers.py`）：`derive_run_state` 按最近一次执行判定运行状态，`split_status_params` 负责新旧参数兼容；自动追更的运行中仍取自进程内运行实例表，`idle/never` 由轮次记录判定；`last_result` 在运行中或无记录时为 `null`。
- **前端**：`status.ts` 新增 `RUN_STATE_LABELS` / `RUN_STATE_FILTER_OPTIONS` / `runStateText` / `runStateTone` 与 `AUTOMATION_RESULT_FILTER_OPTIONS`，执行结果选项收敛为成功 / 失败 / 已取消；六个列表页新增运行状态列与筛选，执行结果列在运行中/未执行时显示「—」；二级执行记录保留记录级「进行中」胶囊，但筛选不再提供进行中/未执行。
- **文档**：重写 `docs/rules/status-model.md`（三维定义、派生规则、接口参数与兼容、筛选对照），同步 `docs/rules/backend.md` 第 15 条、`docs/rules/frontend.md` 状态命名约定、`manual/用户手册.md`（1.4 核心概念、3.7 / 3.9.3 列表与查询区）。
- **测试**：新增 `test_three_state_model`（三维字段与筛选）、更新自动追更运行状态用例为 `run_status` 语义，后端相关回归 64 项通过；前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.10.1] - 2026-12-13（非正式版本）

**级别：PATCH（修复选择框残留 `all`：初始查询不再写入已移除的取值）** · 代码见 `aca7a76`

- **现象**：去掉「全部」选项后，STRM 任务页、三个运行记录页（一级与二级）的「执行结果 / 运行状态」选择框里仍显示原始值 `all`。
- **根因**：`initial-search` 仍写着 `status: 'all'`。Element Plus 的 `el-select` 在选项列表里找不到同值选项时，会把原始值直接当文本渲染，所以界面上出现 `all`；点「重置」回填默认值后又会出现。
- **修复**：六处 `initial-search` 去掉 `status: 'all'`（一级保留 `task_status: 'enabled'`，二级改为 `{}`）。查询参数不变——`String(search.status ?? 'all') || 'all'` 在没有该字段时仍然视为「不筛」。
- **说明**：运行详情/执行日志页的「日志级别」是原生 `<select>`（全部级别 / 信息 / 警告 / 错误），属于日志过滤器且必须有取值，暂保留；如需也改成「不选即全部」可换成可清空的下拉。
- **文档**：`docs/rules/frontend.md` 的选择框约定补一句「`initial-search` 不要给这类字段写 `'all'`，否则原始值会直接显示」。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.10.0] - 2026-12-13（非正式版本）

**级别：MINOR（云盘上传任务列表新增执行结果与筛选；自动追更任务列表新增运行状态筛选；选择框去除「全部」项）** · 代码见 `aec69d5`

- **云盘上传任务列表新增「执行结果」**：表格新增一列（最近一次执行的胶囊，从未执行显示「未执行」），查询区新增「执行结果」筛选；后端 `GET /api/upload/tasks` 新增 `status` 参数（`running / success / fail / cancelled / none`，按最近一次执行过滤），并随行回传 `last_execution` 摘要（新增 `_latest_executions` 批量取数，避免 N+1）。
- **自动追更任务列表新增「运行状态」筛选**：查询区新增「运行状态」（运行中 / 空闲，取自进程内运行实例表，`status` 参数沿用既有接口能力）。
- **选择框去「全部」项**：除「任务状态」保留「全部任务」外，执行结果 / 运行状态等选择框一律不再提供「全部」项——清空即表示不筛该项，占位文案（全部结果 / 全部执行结果 / 全部运行状态）负责提示；六个查询区与二级筛选把空值统一归一为 `all`，清空后请求不再携带该参数。
- **文档**：`docs/rules/status-model.md`（可筛选性表补上传任务两列并注明「留空 = 全部」）、`docs/rules/frontend.md`（新增选择框约定，补两个任务页的查询区与列描述）、`docs/rules/backend.md`（上传任务列表 `status` 与 `last_execution`）、`manual/用户手册.md`（1.3 列表规则、3.9.3 上传任务页、3.13.1 自动追更任务页）。
- **测试**：`tests/test_status_filters.py` 新增上传任务列表用例（按执行结果筛选 + `last_execution` 回传），相关后端回归 46 项通过；前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.9.1] - 2026-12-13（非正式版本）

**级别：PATCH（列表页移除时间筛选；自动追更「最近扫描」样式对齐时间列）** · 代码见 `2bd0497`

- **移除时间筛选**：按确认口径，三个运行记录页（STRM / 云盘上传 / 自动追更）的一级概览与二级执行记录都不再提供「执行时间 / 时间范围」，查询区只保留任务名称、任务状态、执行结果 / 运行状态；空态判定与请求参数同步去掉时间条件。接口层 `start_time` / `end_time` 保留（北京时间自然日、含首尾两天），仅供脚本调用，页面不再暴露。
- **最近扫描样式**：自动追更任务列表的「最近扫描」由「粗体原始时间 + 最近第 N 轮」改为与最近执行 / 创建时间一致的时间样式——相对时间为主（`title` 悬浮原始时间）、副行「第 N 轮」，列宽 190 → 150。
- **文档**：`docs/rules/status-model.md`（可筛选性表去除时间列并注明接口仍支持）、`docs/rules/frontend.md`（查询区与筛选约定、顺带修正上一版遗留的「行内按钮图标+文字」过期描述）、`docs/rules/backend.md`（注明页面不提供时间筛选）、`manual/用户手册.md`（列表规则、3.7 / 3.12 / 3.13.1 / 3.13.4 同步）。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过；后端接口未改动，时间筛选用例保持通过。

## [5.9.0] - 2026-12-13（非正式版本）

**级别：MINOR（建立状态模型单一参照；执行结果筛选项一值一项，失败与已取消分开可选；状态文案集中管理）** · 代码见 `03153c0`

- **新增 `docs/rules/status-model.md`**：把状态分成五层（任务状态 / 执行结果 / 轮次阶段 / 文件状态 / 系统连接），逐项写明字段、取值、页面文案、可筛选性与流转；并列出新增状态时必须同步的四步。
- **执行结果筛选项统一**：六个查询区不再出现「异常」合并项，改为一值一项——全部结果 / 执行中 / 成功 / 失败 / 已取消 / 未执行（二级为「全部执行结果」开头，自动追更二级含「部分成功」）。STRM 任务列表与运行记录概览的 `status=fail` 由「失败 + 已取消」改为**精确匹配失败**；概览的异常计数 `meta.abnormal` 仍是统计口径（失败 + 已取消），与筛选项解耦。
- **状态文案集中**：`src/utils/status.ts` 新增 `TASK_STATUS_LABELS`、`TASK_STATUS_FILTER_OPTIONS`、`EXECUTION_RESULT_LABELS`、`EXECUTION_RESULT_FILTER_OPTIONS`、`EXECUTION_DETAIL_FILTER_OPTIONS`、`AUTOMATION_RUN_FILTER_OPTIONS`、`NO_EXECUTION_LABEL`、`UPLOAD_RECORD_STATUS_LABELS`；六个页面（三个任务页 + 三个运行记录页）的筛选项与启用/停用、未执行胶囊改为引用常量，页面内不再硬编码中文。上传运行记录的 `RECORD_STATUS_LABELS` 迁移到该文件。
- **文档**：`docs/rules/frontend.md` 的状态命名约定改为指向 `status-model.md` 并要求文案取自 `status.ts`；`docs/rules/backend.md` 新增第 15 条「状态筛选语义」；`manual/用户手册.md` 最近执行结果选项同步为「全部结果 / 执行中 / 成功 / 失败 / 已取消 / 未执行」。
- **测试**：新增 `backend/tests/test_status_filters.py`（2 项：STRM 失败/已取消分别过滤且异常计数不变、上传保持精确匹配）；`test_list_sorting.py` 中「异常含已取消」的旧断言更新为新语义；相关回归 30 项通过。前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.8.1] - 2026-12-13（非正式版本）

**级别：PATCH（补全「未执行」的定位并统一文案：它是派生展示态，不是执行状态值）** · 代码见 `2b28391`

- **口径澄清**：「未执行」不在执行状态枚举（`running / success / fail / cancelled`）里，它表示**该任务还没有任何执行记录**；筛选时以哨兵值 `none` 传入，后端按 `execution is None` 判定，`meta` 统计里对应「未执行」任务。
- **文案统一**：STRM 任务列表、STRM 运行记录、云盘上传运行记录原先混用「未运行 / 未执行」，现统一为「未执行」（筛选选项与状态胶囊一致）；云盘上传运行记录此前筛选写「未执行」、单元格写「未运行」，已对齐。自动追更的「最近执行」仍用「尚未运行」，因为其单元是轮次（运行），与执行不同层。
- **文档**：`docs/rules/frontend.md` 修正哨兵值描述（旧文写的任务调度 `unexecuted` 实际代码为 `none`），`manual/用户手册.md` 3.7 最近执行结果选项同步为「未执行」。
- **测试**：前端 `npm run type-check`、`npm run build` 通过（纯文案与文档改动，未触及查询逻辑）。

## [5.8.0] - 2026-12-13（非正式版本）

**级别：MINOR（STRM / 自动追更任务概览新增「执行时间」筛选；自动追更最近执行去重；搜索栏标签统一为「任务名称」）** · 代码见 `5ae5e6d`

- **执行时间筛选**：`GET /api/openlist/history` 与 `GET /api/automation/tasks` 新增 `start_time` / `end_time`（北京时间日期，含首尾两天，按「最近一次执行 / 运行时间」过滤），与云盘上传运行记录保持一致；STRM 与自动追更的任务概览查询区新增「执行时间」`dateRange`，选择后即查，清空即取消该条件。
- **自动追更「最近执行」去重**：该列只展示相对时间（悬浮显示原始时间），运行中 / 空闲不再重复出现——运行态由「运行状态」列承担，避免一列里两个同义值。
- **搜索栏标签**：三个运行记录页查询区原「任务」标签统一改为「任务名称」，与任务页一致。
- **文档**：`docs/rules/backend.md`（两个接口的时间参数口径）、`docs/rules/frontend.md`（三页查询区与最近执行列描述）、`manual/用户手册.md`（3.7 / 3.12 / 3.13.4 同步）。
- **测试**：后端新增 `tests/test_history_time_range.py`（3 项：含首尾边界、跨日排除、自动追更按最近运行时间过滤），相关回归 45 项通过；前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.7.5] - 2026-12-13（非正式版本）

**级别：PATCH（修复运行记录「任务状态」列不显示；统一自动追更「最近执行」样式）** · 代码见 `f302a35`

- **修复「任务状态」列空白**：`QueryTable` 的单元格插槽名必须逐字符等于 `cell-${column.key}`，此前列 key 用了下划线 `task_status` 却把插槽写成 `#cell-task-status`，`v-if` 失配后静默退回空文本。三个运行记录页改为 `{ key: 'active', dataIndex: 'is_active' }` + `#cell-active`（与三个任务页写法一致），启用 / 停用胶囊正常显示；目录执行汇总行仍显示「—」。
- **自动追更「最近执行」样式统一**：原先把完整时间塞进 `.l1` 粗体、轮次塞进 `.l2`，与另两页不一致；改为与 STRM / 云盘上传相同的 `.cell-status` 结构——运行态胶囊（运行中 / 空闲 / 未运行）+ 相对时间（`formatRelativeTime`），轮次仍由独立的「轮次」列展示。
- **防复发**：`QueryTable` 插槽处补注释说明命名规则；`docs/rules/frontend.md` 增加「单元格插槽约定」；`docs/rules/pitfalls.md` 新增第 4 条「插槽名写错整列静默空白」（含索引）并补全缺失的第 3 条索引。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.7.4] - 2026-12-13（非正式版本）

**级别：PATCH（运行记录页状态展示与文案拆分：任务状态 / 运行状态 / 执行结果）** · 代码见 `02106a7`

- **任务概览新增「任务状态」列**：三个运行记录页一级表格新增独立列（启用 / 停用胶囊），直接呈现任务当前开关状态；原任务名后的「已停用」chip 移除，避免与列重复。STRM 运行记录的「目录执行」汇总行无任务，该列显示「—」。
- **执行记录「状态」改称「执行结果」**：二级执行记录表头、查询区筛选（`执行结果` / `全部执行结果`）、明细抽屉标题旁标签（任务名 + `执行结果` + 胶囊）统一为「执行结果」，与「任务状态」彻底区分；接口字段仍为 `status`，仅改展示文案与字段映射。
- **自动追更一级「状态」改称「运行状态」**：原一级列表的「状态（运行中 / 空闲）」实际是循环态，改名为「运行状态」并与新增的「任务状态」列并列；筛选占位与选项同步为「全部运行状态」。
- **筛选与空态文案**：一级「最近状态」改为「最近执行结果」，二级「结果」改为「执行结果」，各页空态提示同步为「任务状态 / 最近执行结果 / 运行状态」。
- **数据与接口不变**：仅调整展示层文案、列与筛选标签；`is_active` / `status` 字段与查询参数语义保持原样。
- **文档**：`docs/rules/frontend.md`（新增状态命名约定、三个运行记录页列与筛选描述）、`manual/用户手册.md`（1.4 核心概念新增任务状态 / 执行结果 / 运行状态，3.7 / 3.12 / 3.13.4 同步）。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.7.3] - 2026-12-13（非正式版本）

**级别：PATCH（「全部任务」真正包含停用任务；下拉选择后立即查询；选项顺序调整）** · 代码见 `c49106e`

- **修复「全部任务」不含停用任务**：此前查询条件为 `all` 时前端不传 `task_status`，后端按缺省值 `enabled` 处理，导致「全部任务」实际只显示启用任务。现在六个列表页（三套任务页 + 三套运行记录页）始终显式传 `task_status`（`all` / `enabled` / `disabled`），`all` 由后端不加任何任务状态条件，启用与停用任务都会返回。
- **选择即查询**：`SearchForm` 检测到改动字段属于下拉（`type: 'select'`）时立即 `emit('search')`，任务状态、执行状态、运行状态等选择框**选完即按新条件重查**，无需再点「搜索」；关键字与时间范围仍走「搜索」按钮 / 回车，避免逐字输入频繁请求。
- **选项顺序**：任务状态下拉统一为「全部任务 / 启用任务 / 停用任务」，默认值仍为「启用任务」（页面 `initial-search` 不变）。
- **文档**：`docs/rules/backend.md`（`all` 语义与「必须显式传参」）、`docs/rules/frontend.md`（下拉即查约定与选项顺序）、`manual/用户手册.md`（列表页统一规则与各运行记录查询区说明）同步。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过；后端 `task_status=all` 的筛选用例已覆盖（310 项）。

## [5.7.2] - 2026-12-13（非正式版本）

**级别：PATCH（表格操作列改为纯图标 + 悬浮提示；搜索 / 重置按钮补图标）** · 代码见 `c74a53a`

- **表格行内操作图标化**：全部列表页（STRM / 云盘上传 / 自动追更的任务页与运行记录页、命名规则）的「操作」列由「图标 + 文字」改为纯图标按钮，鼠标悬浮用 `el-tooltip` 显示作用（执行 / 停止执行 / 编辑 / 停用·启用 / 删除 / 查看记录 / 明细 / 日志 / 重跑），危险操作用红色图标；禁用态用 `.row-act` 外层包裹，保证提示仍可见，并补 `aria-label` 便于读屏。
- **列宽收紧**：按图标数量收紧操作列（1 个 64px / 2 个 72px / 3 个 104px / 5 个 168px），表格可视区域更宽。
- **查询按钮**：`QueryTable` 的「搜索 / 重置」按钮补 `Search` / `RefreshLeft` 图标，文字保留，全站列表页统一。
- **样式**：`styles/ui.scss` 新增 `.row-actions .btn--icon.btn--text`（28×28）与 `.row-act` 包裹规则。
- **文档**：`docs/rules/frontend.md`（行内操作与查询按钮约定）、`manual/用户手册.md`（列表页统一规则）同步。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.7.1] - 2026-12-13（非正式版本）

**级别：PATCH（查询区「重置」改为回到默认条件，不再把选择框清空；旧任务状态数据一律按启用处理）** · 代码见 `7e07111`、`6fede5a`

- **列表查询区重置**：`QueryTable` 的重置（查询区「重置」按钮、空态的「清除查询条件」与 `tableRef.reset()`）由「清空所有条件」改为「恢复 `initialSearch` 声明的默认值」——例如任务页默认只看「启用任务」，重置后仍停在「启用任务」；执行状态、任务状态等下拉回到各自默认选项，未声明默认值的字段才回到空值。
- **一致性**：重置同时清空表头筛选、回到第 1 页并清空行选择；`initialSearch` 的语义在类型注释中明确为「首次查询与重置的默认值」。
- **旧数据默认启用**：任务状态列迁移时 `ALTER ... NOT NULL DEFAULT 1` 由 SQLite 回填全部旧行，升级前的任务一律为「启用」；若列已存在但历史值为 NULL（早期手工改表 / 中断升级）则回填为 1，已停用（0）的任务不被改写；三张任务表的模型层同步加 `server_default='1'`，新库与旧库的库级默认一致。
- **文档**：`docs/rules/frontend.md`（QueryTable 通用规则）、`docs/rules/backend.md`（任务状态与迁移口径）、`manual/用户手册.md`（列表页统一规则）补充重置与旧数据口径。
- **测试**：前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过；后端 `pytest` 310 项全部通过（新增旧库回填与 NULL 回填用例）。

## [5.7.0] - 2026-12-13（非正式版本）

**级别：MINOR（三个模块新增独立的「任务状态」启用/停用、任务状态筛选与运行中「停止执行」）** · 代码见 `b1a26d7`

- **任务状态字段**：`open_list_task` / `upload_task` / `automation_task` 新增 `is_active`（启用 / 停用，默认启用），与原有「执行状态」完全独立，执行状态取值与展示逻辑保持不变；旧库启动时自动补列，旧任务默认启用。任务接口（创建 / 编辑）支持 `is_active`，序列化统一回传该字段。
- **筛选**：三个模块的任务页与运行记录页新增「任务状态」筛选（启用任务 / 停用任务 / 全部任务），默认只查启用任务；任务页新增「任务状态」列，运行记录页停用任务在任务列显示「已停用」标签。服务端新增 `task_status` 查询参数（`enabled` / `disabled` / `all`，缺省 `enabled`），任务概览与执行记录概览都支持。
- **停用即不可执行**：STRM 任务与上传任务的创建执行、批量创建、启动、重跑，以及自动追更的启动 / 批量启动，遇到停用任务一律拒绝并提示「任务已停用，请先启用后再执行」；批量创建改为先整体校验再落库，不留孤儿 `running` 记录；自动追更停用后引擎在下一轮开始前自行退出，运行中仅允许切换任务状态。
- **开始执行只展示启用任务**：三个模块的开始执行页任务选择卡片固定只请求启用任务，停用任务不出现也不可勾选（限制固定不可更改）；运行详情与「今天」页仍可查看停用任务的历史。
- **停止执行**：任务页（三个模块）与运行详情页新增「停止执行」按钮。STRM / 上传执行点击后立即把该次运行置为「已取消」并写 `finished_time` / `error_code`，执行流程在下一个文件/目录边界终止；自动追更调用停止接口，本轮运行状态记为已取消。已生成 / 已上传的内容保留。
- **文档**：`docs/rules/backend.md`、`docs/rules/frontend.md`、`manual/用户手册.md` 同步任务状态、筛选、停用校验与停止执行说明。
- **测试**：后端 `pytest` 307 项全部通过（新增 `backend/tests/test_task_status_and_stop.py` 16 项）；前端 `npm run type-check`、`npm run test`（78 项）、`npm run build` 全部通过。

## [5.6.0] - 2026-12-12（正式版本）

**级别：MINOR（任务列表新增创建时间列与表头排序、运行记录按最后执行时间排序）** · 代码见 `ae0ce6b`

- **任务列表（STRM / 云盘上传 / 自动追更）**：新增「创建时间」列，任务名称、最近执行（自动追更为「最近扫描」）与创建时间均可点表头图标切换升降序，默认按创建时间倒序；查询区的「排序」下拉移除，避免与表头排序两套状态并存。
- **服务端排序**：三个模块的任务列表与运行记录一级、二级执行记录的筛选、排序与分页全部迁到服务端（此前 STRM / 云盘上传任务页与运行记录一级为前端全量处理）。接口新增 `sort` / `order` 参数（非法字段回落默认值），任务列表 `page` 省略时返回全部，供开始执行页的勾选列表复用。
- **运行记录**：一级「任务概览」默认按最后执行时间倒序、`最近执行` 列可切换升降序，从未执行的任务统一排在末尾；二级执行记录按执行时间升降序（上传为「开始时间」列、STRM 为「执行记录」列、自动追更为「执行记录」列）。自动追更运行记录一级新增「最近执行」列（取最近一轮运行时间），状态筛选（运行中 / 空闲）改由服务端处理。
- **概览计数**：STRM / 云盘上传运行记录一级的任务数、有记录数、异常数改由接口 `meta` 返回（不受筛选影响），分页后统计数据不再随当前页变化。
- **开始执行页**：三个模块左栏搜索框右侧新增排序下拉（创建时间 ↓/↑、任务名称，自动追更与 STRM 另含「最近执行」），默认创建时间倒序，排序由服务端完成。
- **QueryTable**：新增 `defaultSort` 属性，首次请求即带上初始排序并同步表头箭头。
- **文档**：`docs/rules/frontend.md`、`docs/rules/backend.md`、`manual/用户手册.md` 同步排序交互与接口参数说明。
- **测试**：新增 `backend/tests/test_list_sorting.py`（排序白名单、时间 / 名称 / 最近执行排序、空值排末尾、状态与关键字筛选、分页、运行记录 meta）；后端 291 项单测全部通过，`vue-tsc` 与 `npm run build` 通过。

## [5.5.6] - 2026-12-12（非正式版本）

**级别：PATCH（暗黑模式选择框双层蓝框修复）** · 代码见 `b587486`

- **焦点样式**：全局 `:focus-visible` 轮廓不再作用于 Element Plus 表单控件（`.el-input / .el-select / .el-textarea / .el-input-number`）；此前聚焦 `el-select` 时，外层焦点光晕与内部输入框的全局 outline 叠加，暗黑模式下出现「外层蓝框 + 内层小圆角蓝框」。
- **效果**：选择框聚焦时只保留控件自身的 1px 蓝色描边与 3px 柔和光晕，浅色 / 深色表现一致。
- **文档**：`docs/rules/frontend.md` 交互细节补充该约定。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过；暗黑模式下浏览器验证选择框无内层轮廓。

## [5.5.5] - 2026-12-12（正式版本）

**级别：PATCH（运行记录明细 / 日志抽屉底部按钮补齐与对齐）** · 代码见 `8fa75a8`

- **云盘上传 · 执行明细**：抽屉底部新增三个按钮——左侧「打开日志文件夹」，右侧「关闭」「查看运行详情」，与日志抽屉一致。
- **底部布局**：云盘上传、自动追更运行记录的明细 / 日志抽屉统一为两端布局（左「打开日志文件夹」、右「关闭」「查看运行详情」）；STRM 运行记录维持同一布局。
- **文档**：`docs/rules/frontend.md`、`manual/用户手册.md` 同步抽屉底部按钮说明。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.5.4] - 2026-12-12（非正式版本）

**级别：PATCH（运行记录抽屉拆分：明细承载摘要，日志只显示日志）** · 代码见 `77d265a`

- **STRM 生成 · 运行记录**：日志抽屉移除任务摘要、三项统计、进度、开始 / 结束等键值区，只保留 720px 日志终端；摘要、统计与键值继续在「明细」抽屉查看。
- **自动追更 · 运行记录**：日志抽屉同样只保留日志终端，轮次 / 状态 / 统计 / 键值 / A/B 执行摘要统一在「明细」抽屉。
- **云盘上传 · 运行记录**：执行摘要（任务 / 状态、文件成功 / 跳过与失败 / 用时、进度、开始结束、触发来源、执行参数、日志文件、错误码）移入「执行明细」抽屉顶部，下方保留文件级表格；日志抽屉只显示日志终端。
- **样式**：三个日志抽屉统一 720px，并清理 STRM 运行记录页已无引用的 `detail-term / term-foot` 样式。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步抽屉职责划分。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过；浏览器验证云盘上传「明细 / 日志」抽屉内容拆分正确。

## [5.5.3] - 2026-12-12（非正式版本）

**级别：PATCH（查看记录图标改为空心，统一行内图标风格）** · 代码见 `88b2735`

- **图标统一**：运行记录一级「查看记录」图标由实底 `List` 换成空心 `Document`，与执行 / 编辑 / 删除 / 明细 / 日志 / 重跑的空心图标风格一致。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.5.2] - 2026-12-12（非正式版本）

**级别：PATCH（表格行内操作按钮统一为图标 + 文字）** · 代码见 `e4af3b7`

- **行内操作统一**：所有表格行内操作改为 `.btn--text` 的「13px 图标 + 文字」——执行（播放）、编辑（铅笔）、删除（垃圾桶）、查看记录（列表）、明细（眼睛）、日志（单据）、重跑（刷新）；不再出现纯图标或纯文字混用。
- **列宽同步**：任务页操作列 156 → 230，命名规则 132 → 160，STRM / 自动追更执行记录 196 → 220，云盘上传运行记录一级 108 → 124，快捷添加预览 70 → 100，保证图标 + 文字不换行。
- **文档**：`docs/rules/frontend.md` 的行内操作约定同步为「图标 + 文字」。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.5.1] - 2026-12-12（非正式版本）

**级别：PATCH（表格行内操作按钮统一为纯文字）** · 代码见 `5a7fdfc`

- **行内操作统一**：STRM 任务、云盘上传任务、命名规则、自动追更任务页的「执行 / 编辑 / 删除」由纯图标改为 `.btn--text` 纯文字；云盘上传运行记录的「明细 / 重跑」去掉图标；删除类文字按钮统一使用 `is-danger`。至此所有表格行内操作（执行 / 编辑 / 删除 / 查看记录 / 明细 / 日志 / 重跑）均为纯文字按钮。
- **工具栏**：保留「具名操作图标 + 文字、刷新用图标按钮」的既有层级，与行内操作区分主次，不参与本次统一。
- **样式清理**：删除 `styles/ui.scss` 中已无引用的 `.row-actions .btn--icon*` 规则。
- **文档**：`docs/rules/frontend.md` 增加表格行内操作按钮约定；`manual/用户手册.md` 移除图标描述。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.5.0] - 2026-12-12（非正式版本）

**级别：MINOR（运行记录新增明细与重跑：STRM 生成 / 自动追更）** · 代码见 `199ec34`

- **STRM 生成 · 运行记录**：二级执行记录行内新增「明细」与「重跑」。「明细」抽屉展示任务 / 状态、执行模式、视频与字幕成功数、用时、进度、开始结束、触发来源、处理路径、输出目录、日志文件与错误信息（不含日志）；「重跑」按该次执行固化的任务与模式通过 `createExecution` / `batchCreateDirExecutions` 新建执行记录，确认后跳转运行详情并自动启动（目录执行按原处理路径与输出目录重建）。该执行或同任务仍在执行时「重跑」置灰，避免命中互斥闸门。
- **自动追更 · 运行记录**：二级执行记录行内新增「明细」与「重跑」。「明细」抽屉展示轮次 / 状态 / 阶段、新增与跳过文件、空闲等待、开始结束、A/B 执行摘要、错误码与日志文件（不含日志）；「重跑」确认后调用 `POST /automation/tasks/{id}/start` 立即启动该任务新一轮并跳转运行详情；页面每 5s 刷新 `GET /active`，本轮或任务循环在跑时「重跑」置灰。
- **云盘上传 · 运行记录**：重跑按钮在执行中的记录上置灰，避免重复创建执行。
- **修复**：云盘上传重跑函数声明处的格式问题（`handleRetry` 首行与函数体粘连）。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步明细 / 重跑说明。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.4.2] - 2026-12-12（非正式版本）

**级别：PATCH（顶栏运行胶囊与运行中状态刷新修复）** · 代码见 `5da4f9b`

- **顶栏运行胶囊**：移除持续旋转的进度环，空闲时不显示圆点；运行中改为 7px 呼吸圆点，不再一直转圈（`prefers-reduced-motion` 下静止）。
- **运行状态刷新**：全局运行状态轮询由 30s 缩短为 5s，页面回到前台立即刷新一次；STRM / 云盘上传运行详情收到执行终态帧时立即刷新顶栏计数，STRM 开始执行取消后也同步刷新。
- **STRM 任务页**：运行中任务每 5s 刷新；运行集合变化（启动或结束）时重拉任务列表，让「执行中」圆点、「最近执行」胶囊与编辑锁定及时更新。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步 5s 轮询与顶栏圆点说明。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.4.1] - 2026-12-12（非正式版本）

**级别：PATCH（界面调整：开始执行移除正在执行卡片、运行记录对齐 STRM 两级与抽屉结构）** · 代码见 `62e7f30`

- **云盘上传 / 自动追更 · 开始执行**：移除「正在执行」卡片及相关 5s 轮询、取消 / 批量停止入口与行内运行态，页面统一为三栏工作区；任务列表、参数与启动逻辑保持不变。云盘上传的试运行改为与正式执行一样跳转运行详情并启动清单生成，避免创建执行记录后无人启动。
- **云盘上传 · 运行记录**：二级列表的「日志」抽屉改为与 STRM 执行记录一致的结构——摘要（任务名 / 状态胶囊 / 本地 → 远端）+ 三项统计（文件成功 / 跳过与失败 / 用时）+ 文件进度 + 键值（开始结束、触发来源、执行参数、日志文件、错误码）+ `LogViewer` 完整日志 + 底部「打开日志文件夹 / 关闭 / 查看运行详情」。
- **自动追更 · 运行记录**：改为与 STRM 一致的两级页面——一级「任务概览」按任务汇总最近扫描、轮次与状态，点「查看记录」进入二级；二级展示该任务全部执行记录（服务端分页，状态 / 时间范围筛选，列含轮次、阶段、新增 / 跳过文件、A/B 执行摘要），行内「日志」打开与 STRM 同构的执行记录抽屉（摘要 / 三项统计 / 键值 / A/B 执行 / `LogViewer`）。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过。

## [5.4.0] - 2026-12-12（非正式版本）

**级别：MINOR（界面重构：云盘上传 / 自动追更两个模块对齐 STRM 模块骨架与交互）** · 代码见 `691d92a`

- **云盘上传 · 任务**：改为 `QueryTable` 四段式（查询区：任务名称 / 排序；工具栏：任务计数、已选 N、批量执行 / 删除、新建任务、刷新；表格；分页），筛选排序客户端完成；列调整为任务（名称 + 本地目录）/ 远端目录 / 季数 / 起始集号 / 命名规则 / 操作；行内新增「执行」，与「批量执行」一起跳转 `/upload/execution?tasks=` 并自动并入已选任务。
- **云盘上传 · 命名规则**：改为 `QueryTable`（查询区规则名称；工具栏计数、批量删除、新建、刷新；列：规则名称 / 命名模板 / 集数正则 / 更新时间 / 操作）；编辑由对话框改为 560px 抽屉，保留模板说明与文件名预览。
- **云盘上传 · 开始执行**：采用与 STRM 相同的三栏工作区（选择任务 / 执行参数 / 已选任务）；同名冲突改用分段控件，并发 / 重试改为参数块，试运行改为开关；执行中的任务在左栏锁定；「正在执行」面板改为行式进度条，保留查看与取消。
- **云盘上传 · 运行详情**：改用 `.rt-page` 骨架（工具条 / 队列 / 进度摘要 / 日志终端）；进度摘要为文件进度环 + 文件总数 / 成功 / 跳过 / 失败，侧栏显示已上传、用时、当前文件与目录；连接、启动、排队时序不变。
- **云盘上传 · 运行记录**：改为两级 `QueryTable`（一级任务概览：任务 / 最近状态 / 执行时间范围筛选，工具栏含任务 / 有记录 / 异常统计；二级该任务执行记录，服务端分页，列含文件进度与谁启动的）；文件明细抽屉保留，日志抽屉改用 `LogViewer` 终端回放，「重跑」改走统一危险确认。
- **自动追更 · 任务**：改为 `QueryTable`（服务端分页；查询区任务名称；工具栏计数、批量执行 / 删除、新建、刷新；列：任务 / 上传任务 / STRM 任务 / 运行参数 / 状态 / 最近扫描 / 操作）；行内新增「执行」入口；存在运行中任务且无勾选时每 5s 静默刷新当前页；编辑抽屉结构保留。
- **自动追更 · 开始执行**：采用三栏工作区；左栏勾选与锁定、底部「全选可选 / 重置指纹」；中栏 3 项时间参数固定 180px 宽并保留「多任务取值不同」提示；右栏摘要与启动；「正在执行」改为行式面板，头部提供全选 / 已选计数 / 批量停止；支持 `?tasks=` 带入任务；轮询改用 `usePolling`，无运行任务时不发请求。
- **自动追更 · 运行详情**：改用 `.rt-page` 骨架；工具条并排任务 / 本轮 / 连接三枚胶囊；摘要卡展示当前轮次、当前阶段、本轮状态、用时与侧栏执行状态 / 当前任务 / 连接；失败提示改为页内错误条；三层状态推导与自动重连逻辑不变。
- **自动追更 · 运行记录**：改为 `QueryTable`（任务 / 状态 / 时间范围筛选，服务端分页；工具栏日志文件夹与刷新）；行内「详情」抽屉改为摘要 + 三项统计 + 键值 + A/B 执行摘要，「日志」抽屉改用 `LogViewer` 回放。
- **通用样式**：`styles/ui.scss` 新增三个模块共用的执行工作区（`.page--exec / .exec-grid / .exec-panel / .pick-row / .sel-row / .run-row`）、运行详情（`.rt-page / .rt-stats / .rt-side / .conn / .q-chip / .log-shell`）与运行记录抽屉（`.exec-detail / .detail-hero / .stat-grid / .kv-list / .drawer-footer`）原语；STRM 开始执行 / 运行详情删除与全局原语重复的 794 行 scoped 样式，改为直接复用；删除 `styles/global.scss` 已无引用的 `.toolbar / .list-page / .list-card` 历史列表骨架，删除不再使用的 `BulkBar.vue` / `StatusDot.vue`。
- **兼容性**：接口、数据库结构、配置项与执行时序均未变化；执行记录、日志文件与参数快照格式不变，升级无需迁移。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步页面结构与操作说明。
- **测试**：`vue-tsc -b --force` 通过、前端单测 78 项全部通过、`npm run build` 通过；云盘上传任务 / 开始执行与自动追更运行详情页面在浏览器中人工验证通过。

## [5.3.4] - 2026-12-12（非正式版本）

**级别：PATCH（界面布局调整：今天页页头下线）** · 代码见本次提交

- **今天页**：移除 `.today-head`（日期、大标题「今天」与一句话概览），页面直接从三张流水线卡开始；标题与简介统一由顶栏面包屑承载。同步删除对应样式与 `todayText / overview` 等不再使用的计算属性。
- **文档**：`manual/用户手册.md` 与界面修复完成记录同步。

## [5.3.3] - 2026-12-12（非正式版本）

**级别：PATCH（交互微调：任务页执行入口改为跳转开始执行并自动带入已选任务）** · 代码见本次提交

- **任务页执行入口**：行内「立即执行」改名「执行」，与选中态「批量执行」都不再直接创建执行记录并跳运行详情，改为跳转 `/schedule/execution?tasks=id1,id2`；开始执行页加载任务后自动把任务并入「已选任务」并清掉 query，执行中的任务自动跳过并提示，入口同时禁用。真正启动仍在开始执行页确认执行模式后发起。
- **工具与测试**：`utils/execution.ts` 新增 `parseTaskIds`（逗号分隔、去重、忽略非正整数），前端新增 2 条单测（共 78 项）。
- **文档**：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md`、`README.md` 同步。

## [5.3.2] - 2026-12-12（非正式版本）

**级别：PATCH（界面布局调整：下线页面内页头、页面级操作按钮并入内容卡片）** · 代码见本次提交

- **页头下线**：移除任务、运行记录（一级 / 二级）、开始执行、连接与格式、设置、本地改名页面的 `.page-head`（标题、简介与页面级按钮），标题与简介统一由顶栏面包屑承载；同步删除 `styles/ui.scss` 的 `.page-head / .page-title / .page-desc / .page-actions / .count-badge` 原语与 `styles/global.scss` 的列表页页头规则。
- **按钮并入卡片**：任务页「快速添加」移入 QueryTable 工具栏；运行记录一级「开始执行」与二级「全部任务 / 开始执行 / 运行详情」移入表格工具栏（任务名、处理路径、记录总数也并入工具栏标题）；开始执行页「运行记录」移入左栏卡片头；连接与格式页「刷新」改为服务器卡片头的图标按钮；设置页「刷新」移入「常规」卡片头；本地改名页「操作日志」移入「选择文件夹」卡片头。
- **文档**：`docs/rules/frontend.md`、`manual/用户手册.md` 与界面修复完成记录同步。

## [5.3.1] - 2026-12-12（非正式版本）

**级别：PATCH（界面缺陷修复与样式微调：复选框对勾、三卡片比例、列表卡片边距）** · 代码见本次提交

- **复选框对勾修复**：5.3.0 覆盖了 Element Plus 的 `left/top`，导致选中态对勾偏移到左上角、看起来像方框。改为沿用 EP 的 `top/left:50% + translate(-45%,-60%)` 居中方案，只保留 `width:3px / height:7px / border-width:0 1px 1px 0`，浅色与深色下对勾均为正常 V 形且居中。
- **开始执行比例调整**：三卡片宽度由 `3:1:1` 改为 `3:1.5:1`（`minmax(0,3fr) / minmax(240px,1.5fr) / minmax(240px,1fr)`，窄屏断点 `3fr / 1.5fr`）。
- **QueryTable 卡片边距重构**：`.qt` 不再给卡片整体左右内边距，改由查询区、工具栏、分页各自保留 20px，表格贴到卡片左右边缘；`.qt-divider` / `.qt-pager` 的负外边距同步移除。任务页与运行记录页表格不再出现左右空隙（首列表头仍保持 20px 文字内边距，与工具栏对齐）。
- **文档**：`docs/rules/frontend.md` 与 `manual/用户手册.md` 同步比例与卡片边距说明。

## [5.3.0] - 2026-12-12（非正式版本）

**级别：MINOR（界面与原型一致性修复：侧栏一级菜单、复选框与表单标签对齐、任务执行入口、运行记录两级重构与统计接口、全站搜索框、服务器编辑抽屉）** · 代码见本次提交

- **侧栏**：`本地改名` 从「STRM 生成」分组移出，改与「今天」一致的一级菜单项（展开态 `.nav-group--flat`、折叠态图标轨道单独一组），点击直接进入 `/renamer`，不再参与手风琴展开。
- **表单与复选框**：`.el-form-item__label` 改为 `inline-flex + align-items:center + min-height:38px`（`label-position=top` 退回块级排版），标签与 38px 控件垂直居中；复选框圆角 5px，对勾改为 `top:2px / 3×7 / 1px` 垂直居中。
- **任务页执行入口**：新增行内「立即执行」与选中态「批量执行」，与「开始执行」页同一时序（先批量建执行记录，再带 `execs` 跳运行详情）；执行中的任务自动跳过并禁用入口；操作列 132→156。
- **开始执行 3:1:1**：`.exec-grid` 改为 `minmax(0,3fr) minmax(240px,1fr) minmax(240px,1fr)`，窄屏断点同步为 `3fr / 1fr`。
- **运行记录两级重构**：一级按任务聚合（执行次数 / 最近执行 / 累计视频 / 失败，`QueryTable` 撑满容器）、二级为某任务全部执行记录；新增概览 chip 与「全部任务」返回；日志详情改为 660px `el-drawer`，含摘要、三项统计、进度、键值（输出目录按「输出根目录 + 任务输出目录」拼接）、`LogViewer` 终端与「打开日志文件夹 / 查看运行详情」。
- **后端统计接口**：`GET /api/openlist/history` 每项新增 `stats`（`total_executions / successful_executions / failed_executions / total_videos / total_video_success`），由 `_execution_stats()` 按 `task_id` 聚合（`task_id=0` 目录执行单独成组，逻辑删除不计入）；前端类型新增 `HistorySummaryStats`。
- **搜索框统一**：新增通用组件 `components/SearchInput.vue`（`el-input` + 右侧搜索图标按钮，回车 / 点击触发 `search`，支持 `clearable / disabled / size`）；`FormFieldType` 新增 `'search'`；任务、开始执行、运行详情、本地改名、运行记录页面统一替换原生搜索框。
- **服务器编辑改抽屉**：连接与格式页「编辑服务器」由 `el-dialog` 改为 `el-drawer`（520px，`destroy-on-close`），字段与底部按钮不变。
- **工具与测试**：`utils/openlistPath.ts` 新增 `joinOutputRoot`（与后端 `resolve_output_base` 同规则，Windows 盘符用反斜杠拼接）；前端新增 4 条单测（共 76 项），后端新增 `history_summary.stats` 用例（全量 274 项 + 62 subtests 全绿）。
- **文档**：`docs/rules/frontend.md`、`manual/用户手册.md`、`README.md` 同步本轮改动。

## [5.2.0] - 2026-12-12（非正式版本）

**级别：MINOR（前端 UI 全面重构：新令牌、新壳层、8 个页面按原型重写，新增相对时间工具与版本注入）** · 代码见 `3efa5d3`

- **视觉基础换成鸿蒙 PC 方向**：以 [docs/prototype/linear-ui-refactor.html](docs/prototype/linear-ui-refactor.html) 为唯一依据，`styles/variables.scss` 重写为两层令牌——规范令牌（`--bg / --surface / --line / --t1..--t4 / --brand* / --r-* / --sh-* / --font / --mono / --sidebar-w / --topbar-h`）与历史令牌（`--up-*`、`--up-strm-*` 全部映射到规范令牌）。`styles/element-reset.scss` 与 `styles/dark.scss` 把 Element Plus 全量映射到同一套令牌（按钮 36px / 输入 38px / 表头 44px / 行高 54px / 分页 32px / 抽屉对话框 20px 圆角）；新增 `styles/ui.scss` 通用原语层（`.btn / .panel / .pill / .chip / .input / .segmented / .cb / .sw / .qt / .tbl / .bar / .empty` 等），页面不再各自定义按钮、卡片与状态胶囊。
- **壳层**：侧栏改为「工作区标识 + 分组导航 + 底部连接与格式 / 设置 / 收起 + 服务器摘要」，展开态手风琴、折叠态 64px 图标轨道与 hover 浮出菜单，窗口 < 1080px 自动收起并锁定；顶栏 56px 改为「模块 › 页面」面包屑 + 运行胶囊（`N 个任务运行中` / `当前空闲`）+ 搜索 / 主题 / 刷新图标按钮，刷新通过递增 `router-view` 渲染键重建当前页面。
- **页面按原型重写（结构 + 视觉，业务逻辑与接口不变）**：今天（日期 + 大标题 + 三张流水线卡 + 需要你处理 / 最近活动两块面板）、任务（页头 + `QueryTable` 四段式，客户端筛选排序，编辑走 `openFormDrawer`）、开始执行（三栏工作区 + 只读参数快照 + 已选清单，「正在执行」面板按需出现以保留取消入口）、运行详情（`.rt-stats` 进度环与四项指标 + 日志面板）、运行记录（按任务聚合 → 执行记录两级，均用 `QueryTable`）、连接与格式（服务器卡 + 格式卡 + 生成设置跨两列）、本地改名（路径 → 计划表 → 执行 → 结果 → 日志，计划表改自绘 `.tbl.ren-tbl`）、设置（常规开关行 + 数据与日志键值行 + 关于）。
- **通用组件调整（保持通用性，不含页面业务）**：`QueryTable` 改为「卡片 + `.qt` 四段式」骨架并补齐列对齐与勾选框样式；`StatusPill` 改为原型 `.pill` 胶囊；`EmptyState` 改为 `.empty` 空态；`FlowCard` 改为流水线卡 + 进度条（原进度环由页面不再使用）；`LogViewer` 换成原型终端配色并支持纯文本空态；`TopBar` / `AppSidebar` 按新壳层重写。
- **新增与清理**：`utils/date.ts` 新增纯函数 `formatRelativeTime`（含 5 条单测）；`vite.config.ts` 通过 define 注入 `__APP_VERSION__`（取自 `package.json`），侧栏与设置页版本展示不再各自硬编码；删除任务页「新建任务」弹窗入口（统一走「快速添加」）与行内「复制」操作、移除开始执行页固定「正在执行」区块，页面统一使用 `useConfirmAction` 做删除确认。云盘上传与自动追更页面结构、样式与逻辑保持原样，仅随令牌更新配色。

## [5.1.0] - 2026-12-11（正式版本）

**级别：MINOR（新交互与校验调整、升级时清理旧配置）** · 代码见 `f6cdbe4` / `d41481f` / 本次提交

- **上传任务改为「先目录后本地」**：创建抽屉移除 OpenList 服务器选择（单服务器项目固定取「连接与格式」中的唯一服务器），字段顺序调整为「远端目录 → 本地目录 → 任务名称」；远端目录复用 STRM 任务同一目录选择器 `components/DirTreePanel.vue` 的 `single` 模式（父级目录同样取自连接与格式），仅允许单选。
- **任务名称自动生成**：新增 `utils/openlistPath.ts#buildTaskName`（STRM 任务页与上传任务页共用），按 STRM 命名规则由所选远端目录生成「上级文件夹名 + S季号」或目录名；后端 `paths.derive_task_name` 提供同规则兜底（`UploadTaskCreate.name` 可留空）。修改远端目录且未显式给名时名称随之更新。
- **自动追更任务名称沿用 STRM 任务**：抽屉移除名称输入，只读展示所选 STRM 任务名称；切换 STRM 任务时同步；后端 `AutomationTaskCreate.name` 缺省时取绑定 STRM 任务名称，改绑时同步。
- **校验与状态收紧**：单服务器项目下创建上传任务必须能解析到唯一启用服务器，否则直接拒绝；移除 `needs_reconfigure` 派生字段、旧任务重配分支，以及列表/执行页「待重新配置」标签与拦截；执行引擎保留「任务缺服务器绑定」的防御性报错。
- **升级清理旧配置（数据销毁，需备份才能回退 5.0.x）**：`init_db` 新增 `_purge_legacy_upload_config()`，幂等删除 `server_id` 为空或服务器已删除的上传任务、其执行记录与文件明细，以及绑定这些任务的自动化任务与运行记录；不再保留「待重新配置」的中间态。
- **文档与测试**：README、`docs/rules/backend.md`、`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步；后端补充名称派生、旧配置清理与绑定命名用例，前端新增 `openlistPath` 单测。
- **界面原型演示（随版本交付，不影响程序）**：`docs/prototype/linear-ui-refactor.html` 更新为鸿蒙 PC 风格，覆盖今天、STRM 生成、连接与格式、本地改名与设置；支持深色模式（深灰而非纯黑）、页面骨架屏、菜单展开/收起（手风琴与悬浮菜单）、运行记录两级与单条记录日志回放。

## [5.0.0] - 2026-12-11（非正式版本）

**级别：MAJOR（不兼容变更：移除公开接口与配置项、删除数据表、变更自动追更链路、上传目标整体替换）** · 代码见 `dcda4e2` / `475b2a8` / `67d318f` / 本次提交

- **上传目标改为 OpenList**：123 云盘开放平台直传（秒传 / 分片 / 异步）整体下线，改用 `fs/mkdir` + `fs/list` + `fs/put`。
  - 新增 `backend/app/business/uploader/openlist_transfer.py`：`ensure_dirs`（幂等建目录）、`list_dir`（一次 `per_page=0`）、`put_file`（同步 httpx + 带 `fileno()` 的读取器，显式 `Content-Length`，不产生 chunked）、`remove_file`；401/403 不重试、405/只读存储映射 `B_STORAGE_READONLY`、404 重建目录后重试、429/5xx 退避重试、取消清理半截文件。
  - 新增 `backend/app/business/uploader/paths.py`：远端路径拼接与校验（空段、`.`、`..`、分隔符、控制字符、Windows 非法字符；长度 ≤1024、层级 ≤8）。
- **保留本地目录结构**：`upload_file_record.relative_dir` 随扫描 → 重命名 → 字幕配对 → 上传全程传递，远端路径 = `remote_dir + relative_dir + 重命名文件名`；不再有拍平模式。
- **上传任务绑定 OpenList 服务器**：`upload_task.server_id` / `upload_execution.server_id` 新增；旧任务（`server_id` 为空）派生「待重新配置」，执行入口强制拦截，编辑时必须同时提交服务器与远端目录。
- **自动追更不再等待云端可见**：删除 `waiting_openlist_check` 阶段与 `_wait_visible`；改为上传完成后对本轮目标目录及其祖先链逐个 `fs/list(refresh=True)` 预热，再触发 STRM。上传全部跳过也会预热并触发（用于恢复上一轮失败）；上传部分失败或生成失败都不提交指纹，下一轮自动重试。
- **删除 123 云盘凭据**：`backend/app/business/uploader/pan123_client.py`、`core/models/uploader/config.py`、`core/secret_store.py` 与 `upload_platform_config` 表（`init_db` 执行 `DROP TABLE IF EXISTS`，唯一的数据销毁动作，回退 4.x 需还原数据库备份）。
- **接口移除**：`/api/upload/config`（GET/PUT/DELETE）、`/api/upload/config/test-connection`、`/api/upload/remote/dirs`、`/api/automation/tasks/check-dir`、`/api/automation/tasks/{id}/pending/clear`、`/api/automation/runs/{id}/retry-failed`。
- **配置收紧**：自动化任务删除「校验目录」，时间参数 5 项 → 3 项（空闲等待上限 / 阶段超时 / 轮次间隔）；绑定保存时校验「同服务器 + 上传目录在 STRM 扫描路径下」（`MAPPING_INVALID`）。
- **错误码调整**：`B_CLOUD_ERROR` → `B_OPENLIST_ERROR`；新增 `B_STORAGE_READONLY`、`UPLOAD_TASK_RECONFIG_REQUIRED`；旧码 `OPENLIST_TIMEOUT` / `CHECK_DIR_INVALID` 只读兼容。
- **前端**：上传任务页改为「服务器选择 + OpenList 目录树单选」，`DirTreePanel` 提升为公共组件（新增 `single` 模式），删除 `RemoteDirPanel.vue`；全局配置删除 123 卡片；上传/自动化各页删除待校验、缺失文件、校验目录与可见性参数；Today 页移除待校验展示；新增 `utils/uploadPath.ts` 与对应单测。
- **文档**：README、`docs/rules/backend.md`、`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md` 同步；新增 `docs/rules/pitfalls.md`（临时目录污染仓库的环境坑）与 v5.0.0 实施进度记录。
- **测试**：后端 262 例 + 62 subtests 全绿（新增 `test_upload_paths.py`、`test_openlist_transfer.py`，重写上传流水线与自动化链路用例）；前端 62 例 + `vue-tsc` + `npm run build` 全绿。


## [4.21.0] - 2026-11-08（正式版本）

**级别：MINOR（新增功能：云盘上传时同目录字幕随视频一起上传）** · 代码见本次提交

- 云盘上传执行支持字幕随视频一起上传：扫描阶段在视频之外同时识别固定字幕扩展名（`srt` / `ass` / `ssa` / `vtt` / `sub` / `idx` / `sup`，不随全局「视频格式」变化）。
- 新增 `backend/app/business/uploader/subtitles.py`：
  - 只配对与视频同目录的字幕；优先按「视频主干前缀 + 语言标记」匹配（`Show.S01E03.mkv` 配 `Show.S01E03.chs.ass`），否则按同集数（复用视频的集数解析，含任务自定义 `episode_pattern`）取公共前缀最长的视频兜底；
  - 目标名保留语言标记：`S01E03.chs.ass`、`S01E03.eng.srt`，同一目标名（忽略大小写）只保留一个，其余不传；
  - 未匹配到视频的字幕只写日志、不上传。
- 上传执行引擎把字幕作为独立文件记录并入同一份预上传清单，查重 / 冲突策略 / 并发 / 重试与视频一致；单条字幕失败只影响自身，不影响视频，日志新增「扫描完成：识别视频文件 N 个，字幕文件 M 个」「字幕：原名 -> 新名」「未匹配到视频的字幕 N 个（不随本次上传）」。
- 测试：新增 `backend/tests/test_upload_subtitles.py`（13 例：语言标记与目标名、主干前缀/同集数/跨目录/多版本视频/重复目标配对、试运行清单、实际上传、字幕冲突跳过、字幕失败不影响视频、日志断言）。

## [4.20.1] - 2026-11-08（正式版本）

**级别：PATCH（缺陷修复：特别篇目录命名、页面滚动体验、升级后入口缓存）** · 代码见本次提交

- 本地改名：`S00`、`Season 00`、`Special` / `特别篇`、`OVA` / `OAD` 等特别篇目录按特别篇处理，目标名统一为 `S00Exx`，不再被误判为第 1 季；扫描结果的季头会标注「特别篇」。
- 本地改名：页面改为整页滚动（内容较多时使用页面级滚动条），卡片与表格内部不再出现滚动条；表格不再固定 `max-height` 裁切内容。
- 修复升级安装后看不到新页面（如 4.20.0 的「批量改名」）：`main.py` 对入口 `index.html` 返回 `Cache-Control: no-cache, no-store`，桌面窗口首屏地址带 `?v=<版本号>`，避免 WebView2 复用旧版本入口缓存加载旧 bundle。
- 测试：新增 `backend/tests/test_frontend_cache.py`（入口 HTML 与 SPA 回退不缓存）；本地改名用例补充 S00 解析。

## [4.20.0] - 2026-11-08（正式版本）

**级别：MINOR（新增独立模块：本地改名，含新页面、新接口与新日志目录）** · 代码见本次提交

- 新增「本地改名」模块（侧栏第四个模块，页面「批量改名」，路由 `/renamer`）：把散乱的剧集 / 字幕文件名统一整理为 `SxxExx.lang.ext`，全程只操作本机文件，不依赖 OpenList / 123 云盘。
- 后端新增 `backend/app/business/renamer/`：
  - `planner.py`：视频 / 字幕扩展名、集数解析（`S01E05` → `EP05` → `E05` → `第05集` → `[05]` → `(05)` → 兜底数字，排除年份与分辨率）、季数解析、语言标记识别、`.5` 特殊集、目标名生成、一级 / 二级目录结构识别、目标冲突标记（`exists` / `duplicate` / `chain` / `noop` / `caseonly`）与自动编号；
  - `service.py`：扫描（目录校验、拒绝磁盘根、单目录最多 500 文件、计划缓存）、批量重命名（冲突策略 `skip` / `autonum` / `overwrite`、只允许重命名已扫描文件、目标必须在根目录内、仅大小写调整走两步改名）、操作日志 `rename_logs/rename.log`；
  - `schema.py`：扫描 / 重命名请求模型。
- 新增接口：`POST /api/renamer/scan`、`POST /api/renamer/rename`、`GET /api/renamer/logs`（`backend/app/api/renamer.py`，`main.py` 挂载 `/api/renamer`）。
- 配置与桌面能力：`settings.rename_log_dir`（环境变量 `RENAME_LOG_DIR`，默认 `./rename_logs`）、`.gitignore` 忽略 `backend/rename_logs/`、桌面接口 `POST /api/desktop/open-log-dir` 新增 `kind=rename`。
- 前端新增 `views/renamer/RenameFiles.vue` 单页：选择 / 扫描文件夹、按剧集与季分组的预览表格（勾选 / 原文件名 / 可编辑目标名 / 状态标签）、全选与「从头开始」重编号、一级结构「按集数拆分季」并可选移动文件、冲突策略与语言标记开关、`.5` 手动确认、目标重名校验、每批 20 条的执行进度与停止、结果汇总、完成后自动重扫、操作日志抽屉；新增 `types/renamer.ts`、`api/renamer.ts`；路由、侧栏、顶栏模块名、命令面板与 `useLogDir` / `openLogDir` 的 `rename` 类型同步。
- 测试：新增 `backend/tests/test_renamer.py` 34 项（解析、结构扫描、冲突标记、各类改名与限制），全量后端 202 项通过；前端 `vue-tsc -b --force` 通过、`npm run build` 成功。
- 文档：README 特性表与项目结构、`docs/rules/backend.md`（本地改名业务层、关键流程 11、`RENAME_LOG_DIR`）、`docs/rules/frontend.md`（目录结构、路由、壳层、页面说明、复用判据）、`manual/用户手册.md`（1.2 模块表、1.3 侧栏、2.10 处理流程、3.14 操作步骤、5.11 限制、7 日志目录）。

## [4.19.7] - 2026-11-08（正式版本）

**级别：PATCH（缺陷修复，交互语义修正，接口仅新增可选字段）** · 代码见本次提交

- 修复「启动自动追更后运行详情误报本轮执行已结束」：后端 WS 回放帧统一标记 `replay: true`（`backend/app/api/automation.py` 的 `_replay_frames`），前端 `onFrame` 直接丢弃，不再把上一轮终态当成本轮结束。
- 运行详情页改为「任务 / 本轮 / 连接」三层状态并列、互不冒充：任务层由 `GET /api/automation/active` 5s 轮询（运行中 · 阶段 / 已停止），本轮层由 WS live 帧 + 终态后 `GET /runs/{run_id}`（第 N 轮 · 状态 / 失败原因），连接层只表达 WS。状态推导抽为纯函数 `frontend/src/utils/automationState.ts` 的 `deriveRunDetailView`，新增 `src/__tests__/automationState.test.ts` 覆盖空闲等待 / 轮次间隔 / 失败退避 / 等待 A/B / 已停止 / 断线 / 重连等组合。
- 单轮终态后不再断开：显示「下一轮 HH:mm:ss」并保持连接，只有任务停止才断开；断线且任务仍在运行时按 1s / 3s / 5s 自动重连（最多 5 次，标签「重连中」）；历史日志改为「查看最近一轮」显式加载，不再自动回放。
- 终态 `status` 帧透传 `error_code / error_message / missed`（`execution_engine._finish_run`），页面无需再查库即可展示「本轮失败：原因」；空态文案按任务阶段区分（目录暂无完整视频 / 等待下一轮 / 退避重试 / 等待 A/B 空闲 / 未启动）。
- 页面控件（任务切换、级别、关键字、清空）禁用只依赖是否选中任务，不再由连接状态误伤。
- 文档：`docs/rules/frontend.md` 自动化运行详情与路由表、`manual/用户手册.md` 3.13.3、`docs/pending-design-and-plans/v4.19.6-pending-items.md` P-002 标记已实施。
- 测试：后端 `test_automation_phase3.py` 21 项（含回放标记与终态字段）；前端 `npm test` 8 个文件 52 个用例。

## [4.19.6] - 2026-11-07（非正式版本）

**级别：PATCH（缺陷修复，接口与交互不变）** · 代码见本次提交

- 修复下载中的临时文件可能被误当完整视频：`backend/app/business/uploader/scanner.py` 新增 `is_partial_file()` 与 `_PARTIAL_SUFFIXES`（`.!qB`、`.part`、`.parts`、`.!ut`、`.crdownload`、`.aria2`、`.download`、`.partial`、`.tmp`，忽略大小写），扫描时跳过并累计数量；`scan_files()` 改为返回 `(files, errors, ignored_partial)`。
- 自动化指纹扫描同步跳过下载中文件：`backend/app/business/automation/change_detector.py` 的 `collect_stats()` / `compute_fingerprint()` 增加忽略计数，避免文件大小/修改时间在下载过程中持续变化导致每轮误触发。
- 日志提示：上传执行日志新增「忽略下载中文件 N 个（下载完成后下一轮会自动纳入）」；自动追更本轮只有下载中文件时通过 `execution_logger.broadcast_notice` 广播一行提示，不建运行记录。
- 文档：`docs/rules/backend.md`、`manual/用户手册.md`（2.9 / 2.6 / 5.10）同步说明；`docs/pending-design-and-plans/v4.19.6-pending-items.md` 新增 P-002（自动追更启动后运行详情误报「本轮执行已结束」的待确认修复方案）。
- 测试：新增 `backend/tests/test_upload_scanner.py`（下载中后缀识别、扫描跳过与计数、目录不存在错误）；`test_automation_phase3.py` 覆盖指纹扫描忽略计数。

## [4.19.5] - 2026-11-07（正式版本）

**级别：PATCH（纯逻辑抽取，交互与文案不变）** · 代码见本次提交

- 新增组合式函数：`frontend/src/composables/usePolling.ts`（单定时器、上一轮未完成跳过、`visibleOnly` 页面隐藏跳过、卸载自动停止）、`useConfirmAction.ts`（统一 `warning` + danger 主按钮，取消返回 `false`）、`useLogDir.ts`（打开日志文件夹唯一入口，重入保护，失败提示沿用后端文案）。
- 试点接入四页：`App.vue` 运行数 30s 轮询、`views/schedule/Execution.vue` 正在执行 5s 轮询（保持旧实现「页面隐藏时仍刷新」）、`views/upload/TaskConfig.vue` 两个删除确认、`views/schedule/TaskHistory.vue` 日志文件夹按钮；页面不再各写 `setInterval` / `ElMessageBox.confirm` / `openLogDir` 的 try-catch。
- 新增 `src/__tests__/usePolling.test.ts`、`useConfirmAction.test.ts`、`useLogDir.test.ts` 共 12 个用例（`npm test` 现为 7 个文件 36 个用例）。

## [4.19.4] - 2026-11-07（非正式版本）

**级别：PATCH（纯逻辑抽取，交互与文案不变）** · 代码见本次提交

- 新增纯函数模块：`frontend/src/utils/format.ts`（`triggerText` / `countText` / `durationText` / `clockText`）、`utils/status.ts`（`PHASE_LABELS`、`PHASE_LABELS_HISTORY`、`CONNECTION_META`、`AUTOMATION_RUN_STATUS_LABELS`）、`utils/execution.ts`（`percentOf` / `scheduleProgress` / `uploadProgress`）；`utils/date.ts` 新增 `toBeijingDayRange`。
- 三个模块的 11 处页面/store（开始执行、运行记录、运行详情、今天、运行状态 store）删除本地同名实现，统一改为 import；日期范围边界不再各写 `00:00:00 / 23:59:59`。
- 引入 vitest（node 环境，仅纯函数单测）：`frontend/vitest.config.ts`、`src/__tests__/` 4 个文件共 24 用例，新增 `npm test` / `npm run test:watch`。
- 行为不变；唯一可见差异：运行详情「用时」超过 1 小时时统一显示 `1:01:05`（此前云盘上传页显示 `61:05`）。
- 文档：`docs/rules/frontend.md` 新增「复用判据」与单测命令；`docs/pending-design-and-plans/v4.19.5-frontend-reuse-plan.md` 标记 P0 完成并记录两处范围调整。

## [4.19.3] - 2026-11-07（非正式版本）

**级别：PATCH（顶栏面包屑改为「模块 · 页面」、执行参数卡去掉内部滚动条）** · 代码见本次提交

- 顶栏：第一行改为「模块 · 页面」（如「云盘上传 · 开始执行」「自动追更 · 运行详情」），第二行只显示页面简述；「今天」「设置」等无模块归属的页面仍只显示页面标题。
- 开始执行：云盘上传与自动追更的执行参数卡片高度改为随内容自适应（`min-height: clamp(380px, 52vh, 560px)`，内容更高时整体继续撑开），不再出现内部滚动条，参数区左右内边距恢复一致；STRM 生成页保持原固定高度。
- 文档：`docs/rules/frontend.md` 与 `manual/用户手册.md` 同步顶栏两行文案与执行参数卡高度说明。

## [文档整理] - 2026-11-07（不递增版本）

- 删除过期设计文档（三份自动化模块评审记录、前端抽象复核方案与组件抽取方案），并清理 `README.md`、`docs/pending-design-and-plans/v4.13.0-automation-module-plan.md` 中的失效链接与状态说明。
- 按真实代码校正：`docs/rules/frontend.md` 组件清单移除已删除的 `TaskItem`；`docs/rules/backend.md` 补桌面接口 `fix-tray` / `open-taskbar-settings`；`docs/rules/project.md` 补源码日志目录 `upload_logs` / `automation_logs`；`README.md` 项目结构与「运行记录」说明改为当前实际形态。
- 设计文档状态回填：`v4.13.0-automation-module-plan.md` 标记已实现（v4.13.x）、`v4.9.0-ui-review-round2.md` 标记第 7 节已实施（v4.9.1）、`v4.19.1-ui-next-fix-plan.md` 标记已实施（v4.19.1）、`v4.19.0-ui-next-plan.md` 注明任务列表已在 4.19.2 改为表格。

## [4.19.2] - 2026-11-07（非正式版本）

**级别：PATCH（任务列表统一为表格、侧栏收起按钮下移、二级菜单收起漏字修复）** · 代码见本次提交

- 任务列表：STRM 生成 / 云盘上传 / 自动追更三张任务页统一为表格视图（选择列、主副行信息、状态标签与带图标的操作列），不再提供卡片 / 列表视图及切换控件；批量删除仍由勾选后的底部批量条提供，并删除不再使用的 `TaskItem` 组件。
- 侧栏：展开 / 收起按钮从品牌行移到底部（展开时带「收起导航」文字，折叠后仅图标居中），品牌行只保留 Logo 与产品名。
- 二级菜单：展开 / 收起改为 Vue `<Transition :css="false">` + JS 高度过渡（先锁定当前高度，再过渡到 0 / 目标高度），动画完整播放后才移除节点；不再依赖 `visibility` 等离散属性中途切换，收起过程无残留内容、闪动或提前消失。
- 文档：`docs/rules/frontend.md`、`manual/用户手册.md` 同步任务表格与侧栏按钮位置说明。

## [4.19.1] - 2026-11-07（非正式版本）

**级别：PATCH（新版 UI 落地问题修复：暗色对比度、表面层级、壳层与列表细节）** · 代码见本次提交

- 暗色对比度：补齐暗色 `--up-primary-50 / 100 / 200` 浅色阶，导航选中、徽标、运行胶囊、状态胶囊、选中任务行、文本选中在暗色下不再「浅底浅字」。
- 表面层级：新增四级暖表面令牌 `--up-surface-page / card / panel / overlay`（页面 / 卡片 / 内嵌 / 浮层），Element Plus 的页面、卡片、浮层、内嵌、dialog / drawer 背景全部派生自它们；浅色模式消除纯白大色块，暗色外观不变。
- 头像对比度：6 个头像色加深并提为 `--up-avatar-1..6` 令牌，白字对比度全部 ≥4.9:1；侧栏 Logo 由失效渐变改为实色主色。
- 壳层：页面标题去重（删除内容区 `PageHeader`，简述移到顶栏第二行，顶栏 48 → 60px）；侧栏「继续上次页面」移除，展开 / 收起按钮统一到品牌栏顶部（32×32），箭头常显并随状态旋转，子项高度用 `grid-template-rows` 过渡，导航文字不再加粗；顶栏去玻璃拟态、内边距与内容区对齐（32px）、`Ctrl K` 提示 11px。
- 任务列表：移除「卡片 / 表格」视图切换与表格视图，统一为行式列表（64px 行高、行间分隔线、外框由容器承担），操作按钮补图标，勾选框在悬停 / 选中 / 键盘聚焦时可见；同时清理旧的本地视图偏好键。
- 执行参数：三个「开始执行」页的参数面板内容可滚动并留出 20px 底部间距，说明文字不再贴住卡片边框。
- 其余：壳层高度改用 `100%`（替代 `100vh`），避免窗口缩放时溢出。

## [4.19.0] - 2026-11-07（非正式版本）

**级别：MINOR（新版 UI 第二批：列表卡片化、日志终端、命令面板与文案）** · 代码见本次提交

- 任务列表卡片化：STRM 生成、云盘上传、自动追更三张任务页统一支持「卡片 / 表格」视图切换（偏好本地记忆），卡片使用新的任务行组件（头像 / 主副行 / 状态胶囊 / 悬停勾选），选中后底部出现批量操作条；批量删除从工具栏移入批量条。
- 生成设置迁移：「默认运行参数」从 STRM 生成任务页移到「连接与格式 · 生成设置」独立卡片，任务页不再占首屏。
- 日志终端（运行详情）：固定深色终端底与等宽字体、时间 / 级别定宽列、消息不换行横向滚动；默认自动跟随，上滚暂停并浮出「N 条新日志 ↓」胶囊；右键可复制单行或全部日志。
- 新增命令面板：顶栏搜索入口与 `Ctrl / Cmd + K` 打开，输入页面名即可跳转，兼容「执行管理 / 任务历史」等旧名称。
- 文案与状态词按新方案统一：状态胶囊（运行中 / 成功 / 失败 / 已取消 / 还没跑过 / 待处理 N）、「谁启动的」列、空态与批量操作确认写明对象与数量。
- 其余：执行管理 / 运行记录页沿用新的卡片与表格骨架，工具栏统一为「筛选在左、操作在右」。

## [4.18.0] - 2026-11-07（非正式版本）

**级别：MINOR（新版 UI 第一批：设计令牌、壳层与「今天」首页）** · 代码见本次提交

- 新增「暖调媒体」v2 设计令牌：暖紫主色 + 蜜桃点缀、奶油底色、8/10/16/20/999 圆角、暖色阴影与统一字号/间距/动效；Element Plus 变量、暗色主题与全局样式同步重写。
- 新增基础组件：进度环、状态胶囊、头像块、空状态、页头、流程卡片。
- 壳层重写：232px 单列手风琴侧栏（折叠 72px，记住上次页面）、48px 吸顶顶栏（面包屑、运行胶囊 + 右侧运行抽屉、连接状态、主题切换）、离线细横幅；移除原「模块 · 页面」双栏导航。
- 新增「今天」默认首页：三张流程卡片、最多 3 条「需要你处理」、最多 5 条「最近活动」与首次使用引导，首屏 5 个只读请求。
- 展示名统一改写（路由不变）：全局配置 → 连接与格式；任务调度 → STRM 生成；任务配置 → 任务；执行管理 → 开始执行；实时日志 → 运行详情；任务历史 → 运行记录；上传管理 → 云盘上传；重命名规则 → 命名规则；自动化任务 → 自动追更。
- 默认入口由「连接与格式」改为「今天」，未知地址回到今天；`/settings` 路由保持不变（桌面端托盘「设置」仍可直达）。
- 说明：任务/执行/记录等页面内部的列表与工作台样式仍按旧版运行，将在后续版本（P3～P5）继续迁移。

## [4.17.1] - 2026-11-06（非正式版本）

**级别：PATCH（修复 123 云盘 token 被重复申请导致超限）** · 代码见本次提交

- 保存 123 云盘凭据时仅在 Client ID / Client Secret 真正变化时才清空缓存 token，避免前端每次保存都触发重新申请。
- 令牌刷新增加并发锁：多个请求同时发现 token 失效时只申请一次，其余请求复用刷新结果。
- 「测试连通性」在凭据未变化且缓存 token 有效时直接复用，不再每次都申请新 token；使用已保存凭据测试成功后会持久化新 token。
- token 申请次数超限（`tokens number has exceeded the limit`）时返回可读提示：稍后重试，长期未恢复可在 123 云盘开放平台重置 Client Secret。

## [4.17.0] - 2026-11-06（非正式版本）

**级别：MINOR（新增搜索与批量停止、日志页状态收敛）** · 代码见本次提交

- 上传管理「任务配置 · 选择云端目录」弹框新增搜索框：对当前目录已加载的文件夹实时模糊过滤（不区分大小写），切换目录自动清空关键字，无匹配时显示「没有匹配的文件夹」空态。
- 自动化任务「执行管理 · 正在执行」表新增选择列与顶部批量操作栏（全选 / 取消全选、已选数量、批量停止）：批量停止逐个调用停止接口，完成后刷新列表并清理已失效的选中项。
- 自动化任务「实时日志」状态收敛：未连接（无运行中任务可订阅）时清空日志区域、禁用任务与级别下拉及关键字输入，状态显示「无运行中任务」；不再自动回放最近一轮日志，历史日志改由「任务历史」查看。
- 同步更新 `docs/rules/frontend.md` 与 `manual/用户手册.md`（3.8.2 云端目录搜索、3.12.2 批量停止、3.12.3 未连接态说明）。

## [4.16.0] - 2026-11-06（正式版本）

**级别：MINOR（安装包端口约定调整）** · 代码见本次提交

- 安装包（正式版与测试版）内置后端默认端口改为 **18765**，不再使用 `8000`、`8080` 等常用端口，避免与其他本机服务冲突；端口占用时仍自动向后顺延，窗口地址使用实际端口。
- 源码运行（开发）默认端口保持 `8000`；`UP_VIDEO_STRM_PORT` 仍可显式指定首选端口。
- 同步更新 `AGENTS.md`、README、`docs/rules/project.md`、`docs/rules/backend.md` 与 `manual/用户手册.md` 的端口说明，并新增 `backend/tests/test_run_port.py` 覆盖端口选择逻辑。

## [4.15.1] - 2026-11-06（非正式版本）

**级别：PATCH（缺陷修复与样式修正）** · 代码见本次提交

- 自动化任务「执行管理」的执行参数默认值不再是空输入框：页面默认显示 5 项标准值，选中任务后自动同步为该任务的当前配置（多选且取值不一致时置空并提示，留空表示不修改各任务原值）。
- 修复执行参数数字输入框撑满父容器宽度的问题：输入框固定 180px 宽。

## [4.15.0] - 2026-11-06（非正式版本）

**级别：MINOR（自动化任务交互与参数归属调整）** · 代码见本次提交

- 任务配置页移除上传任务「（B）」与 STRM 任务「（A）」的字母后缀，统一展示为「上传任务」「STRM 任务」。
- 修复新建任务抽屉中上传 / STRM 任务选择框未选中时回显 `0` 的问题：未选中统一为空状态。
- 可见性轮询间隔、可见性等待上限、空闲等待上限、阶段超时、轮次间隔 5 项时间参数从任务配置移至「执行管理」执行参数；启动时填写的值写回所选任务并持续生效（留空沿用任务当前值）。
- 执行管理的执行参数不再包含上传任务 / STRM 任务参数（生成模式、上传并发、失败重试）。
- 「重置指纹」「清空待校验」按钮迁移到「选择任务」卡片底部，缩短操作路径。

## [4.14.0] - 2026-11-06（非正式版本）

**级别：MINOR（新增时间范围筛选与多处交互调整）** · 代码见本次提交

- 自动化任务「执行管理」改为与「任务调度 · 执行管理」一致的三栏工作区（左「选择任务」、中「执行参数」、右「已选任务」）+ 下方「正在执行」表格；启动成功后自动跳转到该任务的实时日志页。
- 自动化任务「实时日志」对齐「任务调度 · 实时日志」：顶部进度摘要（轮次 / 待校验 / 已校验 / 缺失文件 / 当前阶段 / 执行状态 / 用时与当前任务）、统一日志工具条（级别 / 关键字 / 行数 / 返回执行管理）与「重连 / 清空 / 打开日志文件夹」按钮。
- 自动化任务「任务历史」新增时间范围筛选；后端 `GET /api/automation/runs` 新增 `start_time` / `end_time`（北京时间日期，含首尾两天，`started_time` 为空时按 `created_time` 兜底）。
- 自动化任务「任务配置」页操作功能区与列表卡之间补标准页面间距。
- 默认入口改为「全局配置」：根路径 `/` 与未匹配路由统一重定向到 `/config`。
- 移除顶栏右侧的运行状态胶囊（不保留替代入口）。
- 「任务调度 · 任务历史」与「上传管理 · 任务历史」工具栏新增「日志文件夹」入口。

## [4.13.2] - 2026-11-06（非正式版本）

**级别：PATCH（缺陷修复）** · 代码见本次提交

- 修复自动化任务轮次成功、日志显示「已清空待校验文件」后，实时日志页顶部仍显示「待校验 1」的问题：轮次收尾的 status 帧现在携带 `pending`，页面收到后立即归零。
- 自动化执行管理在检测到轮次结束（进入等待下一轮 / 退避 / 空闲）或任务停止时，静默刷新一次任务行，使「待校验」计数与运行状态同步，不增加轮询。

## [4.13.1] - 2026-11-06（非正式版本）

**级别：PATCH（缺陷修复与轮询收敛）** · 代码见本次提交

- 修复自动化任务启动接口 500：`registry.set_runtime` 与 `execution_engine.start_task` 重复传 `task_id` 导致 `TypeError`，异常发生在后台任务登记之后，出现「接口报错但任务已启动」；同时全局异常处理器补充 `logger.exception` 堆栈记录。
- 自动化实时日志 / 历史日志新增 A/B 执行日志镜像（`[A#id]` / `[B#id]` 前缀），可在自动化页面直接看到本轮上传与 STRM 的详细执行行。
- 收敛轮询：自动化执行管理仅在有运行中任务且页面可见时每 5s 轮询 `GET /active`；运行状态胶囊改为 30s 且页面隐藏时跳过；任务配置仍只在存在运行中任务时 5s 刷新。
- 任务调度 / 上传管理的执行管理与任务历史表格新增「触发方式」列（手动 / 自动化任务名），与后端 `trigger_source`/`trigger_name` 字段对应。

## [4.13.0] - 2026-11-06（非正式版本）

**级别：MINOR（新增「自动化任务」独立模块与相关接口/页面）** · 代码见本次提交

- 新增侧栏第四个平级模块**「自动化任务」**：把上传任务（B）与 STRM 任务（A）串联为轮询链路——本地目录指纹判断 → 等待 A/B 空闲 → 上传到 123 云盘 → 校验 OpenList 可见性 → 触发 STRM 生成；失败保留待校验文件，下一轮优先补偿。
- 任务配置：绑定唯一的上传/STRM 任务（被占用选项置灰并显示绑定者）、校验目录自动推导与「检测」（一致性 / 可达性 / 文件样例）、上传并发/失败重试/生成模式/可见性轮询与等待上限/空闲等待/阶段超时/轮次间隔；列表支持搜索、批量删除与运行中 5s 自动刷新。
- 执行管理：批量启动、停止、重置指纹、清空待校验、本轮参数覆盖；展示运行阶段、下一轮时间、待校验文件数、轮次与连续失败次数。
- 实时日志：WebSocket `/api/automation/ws/{task_id}`，回放最近 200 帧，log/progress/status/alert 帧；异常终止推送网页常驻通知与托盘通知，主动停止不通知。
- 任务历史：按任务/状态筛选与服务端分页，展示轮次、阶段、新增/待校验/已校验/跳过、缺失文件与 A/B 执行摘要；详情抽屉含错误码/错误信息/缺失文件清单、日志回放与「重试失败」（写回待校验，不自动启动）。
- 后端新增 `automation_task` / `automation_run` 模型与索引；链式执行引擎（2s 轮询、阶段超时取消 + 30s 宽限、退避与连续 3 次失败终止、进程重启不自动恢复）；每日保留清理（运行记录 90 天/每任务 1000 条、日志 90 天/每任务 200 个）。
- 其他：自动化任务运行数计入顶栏运行状态胶囊与侧栏徽标；`/api/desktop/open-log-dir` 支持打开 `automation_logs`；`docs/rules/backend.md`、`docs/rules/frontend.md`、用户手册与 README 同步更新。

## [4.12.0] - 2026-11-06（非正式版本）

**级别：MINOR（新增配置项与执行记录字段，为自动化任务模块做准备）** · 代码见本次提交

- 任务调度「默认运行参数」新增 **OpenList 远程目录前缀**（`open_list_config.openlist_remote_prefix`），供后续自动化任务按前缀定位云端目录；页面卡片与编辑抽屉同步展示、可编辑。
- 任务调度与上传管理的执行记录新增 `error_code` / `error_message`（失败原因分级）与 `trigger_source` / `trigger_ref` / `trigger_name`（触发来源，手动/自动化），历史与实时日志接口一并返回；列表排序改为按 `coalesce(started_time, created_time)` 倒序，未开始执行的记录也能稳定排序。
- 新增跨模块**活跃执行注册表**：同模块同一任务已有活跃执行时，再次启动返回 400「任务正在执行，请等待当前执行结束」；目录执行（`task_id=0`）互不排斥；引擎结束（含异常/取消）统一注销。
- 新增**进程重启清理**：启动时把遗留 `running` 的执行置为 `fail`，写入 `error_code=PROCESS_RESTART`、`error_message=进程重启中断`，不自动恢复执行。
- 新增**引用保护**：A/B 任务或服务器被自动化任务绑定时，删除操作返回 400 并提示先解除绑定（`automation_task` 表尚未创建时直接放行）。
- 新增 `AUTOMATION_LOG_DIR` 配置项（默认 `./automation_logs`），`/api/desktop/open-log-dir` 支持 `kind=automation`；桌面态新增可注入的全局通知器（`desktop.set_notifier` / `desktop.notify`），供自动化任务异常终止时发托盘通知。
- WebSocket 连接管理的执行键放宽为 `int | str`（内部统一按字符串归一化），为自动化任务实时日志预留。
- 清理：移除残留的 `app/business/autoflow/__pycache__`，`.gitignore` 增加 `backend/upload_logs/`、`backend/automation_logs/`。

## [4.11.0] - 2026-11-06（正式版本）

**级别：MINOR（交互行为调整）** · 代码见本次提交

- 托盘图标默认行为改为**收进 Windows 11 任务栏「^」溢出区**：启动时（在注册托盘图标之前）把 `HKCU\Control Panel\NotifyIconSettings\<hash>` 的 `IsPromoted` 写为 `0`，升级后首次启动即生效，不再像旧版本那样每次启动把图标固定到任务栏常驻区；用户手动调整后，重启应用仍恢复默认收起。
- 移除启动时「图标在折叠区」的一次性气泡提示（折叠已是默认行为）。
- 设置页「修复托盘图标」保留，仍可显式将图标固定到常驻区（本次运行有效）。
- 新增 `backend/tests/test_tray_win.py`（6 个用例，用假 `winreg` 校验按可执行文件路径匹配条目与 `IsPromoted` 写入）；后端全量 103 tests OK。
- 文档：`manual/用户手册.md`（§2 系统托盘、§10 设置表、FAQ）、`docs/rules/backend.md`（tray_win 职责）。
- 验证：`python -m compileall app` 通过；后端全量 unittest 通过。

## [4.10.3] - 2026-11-05（正式版本）

**级别：PATCH（文案调整）** · 代码见本次提交

- 移除「上传管理 · 实时日志」打开且没有正在执行的上传时的弹窗提示（「当前没有正在执行的上传，请到执行管理发起执行」）；页面仍通过工具条状态与日志区空态展示当前无任务，不再额外弹窗打扰。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步两份 dist。

## [4.10.2] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复）** · 代码见本次提交

- 修复「任务调度 · 实时日志」进度卡的「执行状态」在没有选中任何执行时错误显示「运行中」的问题：未选择执行时显示「—」，仅在选中的执行尚未结束（或回放尚未收到结束帧）时显示「运行中」。
- 文档：`manual/用户手册.md` §7 补充该显示规则。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步两份 dist。

## [4.10.1] - 2026-11-05（非正式版本）

**级别：PATCH（样式与交互统一）** · 代码见本次提交

- 「任务调度 · 实时日志」按「上传管理 · 实时日志」的设计规范重做页面结构：顶部说明段 → 工具条（执行选择、连接状态、启动中、执行状态点 / 「无运行中任务」，右侧「重连 / 清空 / 打开日志文件夹」）→ 进度卡（视频总数 / 视频成功 / 字幕总数 / 字幕成功 / 执行状态 / 用时 / 当前任务）→ 日志工具条（级别、关键字、行数，右侧「返回执行管理」）→ 日志终端；两页类名与样式一致。
- 两模块实时日志的级别筛选项统一为「全部级别 / 信息 / 警告 / 错误」（此前上传为 INFO / WARN / ERROR），宽度同步为 128px。
- 「上传管理 · 任务历史」列表页按「任务调度 · 任务历史」对齐：补页面功能说明、任务名主行 + 本地目录副行（悬停显示云端目录）、状态列宽 110、文件计数右对齐宽 96、执行时间与耗时列宽一致、右侧固定「详情」按钮；工具栏筛选项宽度统一为 200 / 280 / 140。
- 文档：`manual/用户手册.md`（§7 实时日志结构、§9 上传实时日志与任务历史结构）、`docs/rules/frontend.md`（两模块实时日志共用骨架、上传历史对齐说明）。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步两份 dist。

## [4.10.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增交互与列表页规范）** · 代码见本次提交

- 任务调度「执行管理」：「选择任务」卡支持关键字过滤，底部右侧新增「全选 / 取消全选」（仅作用于当前筛选结果中的可选任务，运行中任务不参与），左侧显示「可选 N · 已选 N」。
- 上传管理「执行管理」：按任务调度执行管理整页对齐（同一套 `exec-*` 骨架与栅格常量），三卡头部补标题与用途说明；「选择任务」卡支持名称 / 目录搜索与「全选 / 取消全选」；「已选任务」卡头部与摘要均显示已选数量，保留移除与清空；参数卡底部补参数用途说明。
- 上传管理「任务配置」「重命名规则」：工具栏新增名称搜索与「批量删除」（后端新增 `POST /api/upload/tasks/batch-delete`、`POST /api/upload/rules/batch-delete`，被任务引用的规则拒绝删除并返回规则名）；列表改为客户端分页 20 / 10 / 50。
- 任务调度与上传管理「任务历史」：新增「任务名称 / 时间范围 / 任务状态（成功 / 失败 / 已取消 / 未执行）」三项组合筛选、客户端分页，并补页面功能说明；时间范围按北京时间自然日包含首尾。
- 列表页规范：`frontend/src/styles/global.scss` 新增 `.list-page / .list-card / .list-card__table / .list-card__pager` 骨架，所有列表页统一分页与「滚动条只在卡片内部」；上传实时日志页顶部补说明文案。
- 测试：新增 `backend/tests/test_upload_batch_delete.py`；`test_smoke.py` 中前端标题断言同步为「up-video-strm 控制台」。
- 文档：`manual/用户手册.md`（全选、筛选、分页、批量删除、滚动约束）、`docs/rules/frontend.md`（列表页骨架与筛选约定、两执行页对齐）。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步两份 dist；后端全量 unittest 通过。

## [4.9.2] - 2026-11-05（非正式版本）

**级别：PATCH（交互细节修复）** · 代码见本次提交

- 上传管理「执行管理」三张卡片高度随内容变化的问题：勾选/取消任务时「已选任务」卡片在有数据与空态之间切换导致整行高度跳变。现与任务调度「执行管理」保持一致——卡片区整行高度固定为 `clamp(380px, 52vh, 560px)`、三卡等高拉伸，内容超出时在卡片内部滚动（任务列表 / 已选列表），空态在剩余空间内垂直居中；「正在执行」表加 `max-height: 320`，行数变化不再撑高页面。窄屏（≤1280px）堆叠时恢复内容自适应高度。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步 `frontend/dist` / `backend/frontend/dist`。

## [4.9.1] - 2026-11-05（非正式版本）

**级别：PATCH（回归缺陷修复 + 一致性收敛）** · 代码见本次提交

按 [docs/pending-design-and-plans/v4.9.0-ui-review-round2.md](docs/pending-design-and-plans/v4.9.0-ui-review-round2.md) 第 7 节修复回归问题：

- 执行管理（调度 / 上传）竖向压缩缺陷：两页根节点是 flex 列容器，卡片区默认 `flex-shrink: 1`，窗口变矮时被压扁导致「正在执行」卡片重叠、上传页 running 卡被压到 2px；现为卡片区（调度 `.exec-workspace`、上传 `.upload-execution__cards` 与 `.running-card`）显式 `flex: none`，内容过高时由外层滚动，全高度下卡片完整可见。
- 工具栏布局原语收敛到 `frontend/src/styles/global.scss` 的 `.toolbar`（含 `__left/__right`，右侧 `margin-left: auto` 恒贴右），五个列表页删除各自重复定义，仅保留页面专有规则（`.toolbar__keyword`、`.toolbar__hint`）；同时重建并同步 `frontend/dist` 与 `backend/frontend/dist`，排除「看到的仍是旧构建产物」。
- 侧栏导航选中态：移除 `font-weight: 600`（Windows 微软雅黑映射为 Bold 会加宽文字、观感像换字体），改为「主色文字 + 12% 主色底 + 左侧 2px 主色指示条」。
- 顶栏标题改为「模块 · 页面」（如「任务调度 · 任务配置」）；单页模块同名只显示一次（全局配置），无模块归属显示页面名（设置）；新增动态 `document.title`（`<页面标题> - up-video-strm`，默认「up-video-strm 控制台」）。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功并同步两份 dist。

## [4.9.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增交互与 UI 治理）** · 代码见本次提交

按 [docs/pending-design-and-plans/v4.9.0-ui-review-round2.md](docs/pending-design-and-plans/v4.9.0-ui-review-round2.md) 完成第二轮 UI 评审修复：

- 全局错误治理：axios 响应拦截器错误提示按文案 3 秒去重，避免并发/轮询失败时 toast 轰炸；请求支持 `{ silent: true }`（轮询全部静默，手动操作才提示）；后端不可达时顶栏下方展示可关闭的 `el-alert`「无法连接后端服务，正在自动重试…」，恢复后自动消失。
- 运行状态聚合：新增 `frontend/src/stores/running.ts`，每 10s 静默聚合「任务调度」与「上传管理」的 `running` 执行数；顶栏状态胶囊改为三态（连接失败 / 运行中 N / 空闲）并按来源分流到对应实时日志页；两个模块「实时日志」导航项均带运行数徽标。
- 执行管理（调度 / 上传）：三卡片栅格统一为 `1.6fr / 0.9fr(300px起) / 1fr(280px起)`，堆叠断点统一 1280px；模式文案改「增量 / 全量 / 仅 strm」。
- 首访空态分层：任务配置在「默认运行参数」未配置时参数卡给 CTA、表格空态只给说明，已配置后空态 CTA 改「创建第一个任务」；上传任务配置空态文案同步。
- 重命名规则页：模板变量提示移入「命名模板」表单项并去掉负边距，`.toolbar__hint` 改次要色。
- 刷新控件统一：列表页刷新统一放工具栏右侧组首位（任务配置 / 任务历史 / 上传任务配置、上传重命名规则），任务配置补刷新；目录树与云端目录面板刷新按钮统一 `small`；设置页刷新 `link` 去掉 primary。
- 实时日志：顶部进度区域间距统一，耗时数值固定最小宽度避免基线松散；全局配置页空态图 60px、两卡栅格顶部对齐消除右侧留白；浏览器标签页标题改为「up-video-strm 控制台」。
- 文档：`manual/用户手册.md`（顶栏状态胶囊/离线提示、导航徽标说明）与 `docs/rules/frontend.md`（壳层、运行状态 store、错误去重与 silent、标题）同步。
- 验证：`npx vue-tsc -b --force` 0 错误；`npm run build` 成功（后端无改动）。

## [4.8.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增交互与配置项）** · 代码见本次提交

- 修正默认集数解析把噪音数字当集数的问题：此前文件名 `[Dynamis One] Seitokai ni mo Ana wa Aru! - 13 (Baha 1920x1080 AVC AAC MP4) [5AAEB1E9].mp4` 会因哈希 `5AAEB1E9` 中的 `E9` 被解析为第 9 集；现在 `E`/`EP` 需落在非字母数字边界后，方括号内独立数字视为集号，兜底只取最后一段独立数字，分辨率 `1080p` 与哈希不再参与解析。
- 重命名规则新增可选「集数提取正则」（`episode_pattern`）：留空使用默认解析；填写后只按该正则提取第 1 个分组作为集号，不再回退默认规则。规则保存时校验（可编译、至少 1 个分组），非法返回 400；任务创建执行时把正则快照进执行记录，重跑沿用。
- 规则页新增正则输入与说明、列表新增「集数正则」列，预览支持自定义正则；旧库启动时自动为 `upload_rename_rule` / `upload_execution` 补列。
- 单测：新增默认正则回归（哈希/分辨率不误判）、自定义正则校验与规则预览用例，后端全量 **94 tests OK**。
- 文档：`manual/用户手册.md`、`docs/rules/backend.md`、`docs/rules/frontend.md`、`docs/pending-design-and-plans/v4.3.0-upload-module-plan.md` 同步。

## [4.7.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增交互与接口）** · 代码见本次提交

- 日志收尾信息补全：上传执行在重命名阶段输出 `重命名：原文件 -> 新文件`（如 `重命名：Show.S01E13.mp4 -> S02E01.mp4`），上传前输出 `开始上传：共 N 个文件（并发 M）`，上传后输出 `上传完成：成功/跳过/失败/剩余待处理`，结束时输出 `任务结束：状态=成功|失败|部分完成|已取消 … 用时 N 秒`。
- 实时日志状态一致性：无执行记录时上传实时日志显示「无运行中任务」而非「运行中」；WebSocket 建连后若执行已结束，直接显示最终状态并断开连接（刷新回放不再卡在「运行中」）。
- 全系统日志操作统一为「打开日志文件夹」：新增 `POST /api/desktop/open-log-dir`（`kind=openlist|upload`，在资源管理器打开对应日志目录，非 Windows/网页版返回 400），移除任务调度与上传管理的 `log-download` 接口与前端下载方法；实时日志工具条与任务历史行操作按钮同步替换。
- 文档：`manual/用户手册.md`、`docs/rules/frontend.md`、`docs/rules/backend.md`、`README.md`、`docs/pending-design-and-plans/v4.3.0-upload-module-plan.md`、`docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md` 同步日志目录、上传业务层与打开日志文件夹说明。
- 单测：新增 `backend/tests/test_desktop_open_log_dir.py`（4 用例）与流水线日志断言，后端全量 **86 tests OK**。

## [4.6.1] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复）** · 代码见本次提交

- 修复上传管理「上传失败：123 云盘返回非 JSON 数据（HTTP 404）」：上传接口路径由错误的 `/api/v1/upload/*` 改为官方 `/upload/v1/file/*`（`create` / `get_upload_url` / `list_upload_parts` / `upload_complete` / `upload_async_result`），请求头 `Platform` 改为官方要求的 `open_platform`，`create` 的父目录字段改为 `parentFileID`。
- 已在 123 云盘 `/test` 目录用真实凭据完成上传冒烟（探针文件上传成功后删除），并回填 `docs/pending-design-and-plans/v4.3.0-upload-module-plan.md` §5.2 的官方端点与实测结论。
- 单测补充 mock 传输层对官方路径与 `Platform` 头的断言；后端全量 80 tests OK。

## [4.6.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增接口与交互）** · 代码见本次提交

- 「全局配置 → 123 云盘」卡片在「编辑」右侧新增「删除」按钮：二次确认后调用新增的 `DELETE /api/upload/config` 清空 Client ID、Client Secret 与缓存的 Token（未配置时按钮不显示），删除后上传管理需重新配置凭据。
- 统一全局配置页三张卡片的操作按钮为**镂空（`plain`）风格**：服务器卡「刷新缓存 / 编辑」、视频与字幕格式卡「编辑」、123 云盘卡「测试连接 / 编辑 / 删除」（删除为 `danger plain`）；空态 CTA（新增服务器 / 立即配置）同步为 `primary plain`。
- 文档：`manual/用户手册.md` 与 `docs/rules/frontend.md` 同步删除入口、按钮风格与接口说明。

## [4.5.1] - 2026-11-05（非正式版本）

**级别：PATCH（交互缺陷修复）** · 代码见本次提交

- 修复「全局配置 → 123 云盘」弹框中点击「测试连接」成功后**已填写的 Client ID / Client Secret 被清空**的问题：测试本身不保存配置，原先成功后重新拉取配置会覆盖弹框表单；现改为只提示「连接成功」，表单内容保持不变，需点「保存」才生效。
- 文档：`manual/用户手册.md` 补充「测试不保存配置、表单保持不变」说明。

## [4.5.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增发布能力）** · 代码见本次提交

- 新增 GitHub Actions 发布流水线 `.github/workflows/release.yml`：**仅在推送 `v*` 标签时触发**，自动构建 Windows 正式版安装包并发布到 GitHub Release（附加 `up-video-strm-<版本>-win-x64-setup.exe`，自动生成发布说明）。
- 流水线先校验 `v<版本>` 与 `backend/app/version.py` 一致，不一致直接失败；分支 push / PR 不触发构建。
- 文档：README 与 `docs/rules/project.md` 补充发布流程说明（先 bump 版本并提交，再打/推匹配标签）。

## [4.4.2] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复）** · 代码见本次提交

- 修复「云端目录」选择弹框点击目录后 `parent_id` 恒为 0、一直显示根目录的问题：123 云盘官方文件对象里的 ID 字段是 **`fileID`**（大写 D），此前按 `fileId` 解析得到 0。新增 `get_file_id()` 兼容 `fileID` / `fileId` / `file_id`，目录列表、目录路径解析、重复检查与上传结果解析统一使用该函数。
- 修复全局配置页 123 云盘卡片撑满整页高度并出现滚动条的问题：移除 `.global-config__card { height: 100% }`，卡片高度随内容自适应。
- 测试：新增 `get_file_id` 字段变体单测，并让目录列表 mock 使用真实字段 `fileID`（后端全量 79 个用例通过）。

## [4.4.1] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复）** · 代码见本次提交

- 修复上传任务「云端目录」选择面板一次性递归加载导致接口请求爆炸的问题：`RemoteDirPanel.vue` 由懒加载树改为**逐级导航**——打开时只请求根目录一次，点击目录行进入下级时仅请求一次，不做任何预加载；提供面包屑与「返回上级」，底部醒目展示当前目录并确认回填。
- 文档：`docs/rules/frontend.md`、`manual/用户手册.md` 同步为逐级导航描述。

## [4.4.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增交互与全局时间约定）** · 代码见本次提交

### 统一北京时间（全局约定）

- 后端新增 `backend/app/core/beijing.py`（`BEIJING_TZ` / `beijing_now()`）：模型创建/更新时间默认值、业务写入与执行日志时间全部改为北京时间（SQLite 的 `func.now()` 为 UTC，不再用于默认值）；`pan123_client` 的 Token 过期时间、OpenList 文件修改时间也统一转北京时间。
- 前端 `frontend/src/utils/date.ts` 重写：所有时间按 `Asia/Shanghai` 解释（无时区墙钟字符串直接按北京时间，自带 Z / 偏移则先换算），统一 `formatDateTime`（`YYYY-MM-DD HH:mm:ss`）、`formatDate`（`YYYY-MM-DD`）与 `beijingMillis`（耗时计算）；各页面时间展示全部走该工具。

### 界面优化

- 全局配置「123 云盘」改为「摘要卡 + 编辑弹框」：卡片展示 Client ID、脱敏 Client Secret、Token 状态与过期时间，卡头提供测试连接 / 编辑；未配置时为空态「立即配置」；弹框内编辑 Client ID / Secret。
- 上传任务配置：本地目录新增「浏览」系统目录选择（桌面版）；云端目录不再默认填入 `/test`；云端目录选择改为懒加载目录树，支持逐级下钻、单击选中，底部醒目展示已选路径。
- 上传执行管理：选择任务 / 执行参数 / 已选任务三张卡片高度随内容自适应（列表超高时卡片内部滚动）。
- 任务调度实时日志：级别过滤、关键字搜索、清屏、下载日志等工具条从底部移到日志终端上方。

### 文档

- `manual/用户手册.md`（时间约定、123 云盘、上传任务目录选择、实时日志工具条位置、执行卡片高度）、`docs/rules/frontend.md` 同步更新。

## [4.3.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增模块）** · 代码 `0e2b21a`

### 新增：上传管理模块（与全局配置、任务调度平级）

- 侧栏新增「上传管理」（`/upload/*`）：任务配置、重命名规则、执行管理、实时日志、任务历史五个页面；面向 123 云盘，执行流程为扫描 → 过滤 → 重命名 → 预上传清单 → 重复检查 → 上传，同名冲突支持跳过（默认）/ 覆盖 / 追加后缀。

### 上传管理（阶段一：凭据与 API 客户端）

- 新增 `upload_platform_config` 表与 `/api/upload/config` 接口：123 云盘 Client ID / Client Secret 配置，密钥使用 Windows DPAPI 加密存储、接口只回显脱敏值；Token 缓存到期前 5 分钟自动刷新。
- 新增 `pan123_client.py`：123 云盘开放平台客户端（申请 Token、分页列目录、按路径解析目录且不自动创建、创建/分片/完成上传与异步结果、删除文件）。
- 全局配置页新增「123 云盘」卡：凭据脱敏回显、Token 状态、测试连接与保存。
- 文档：`manual/用户手册.md` §3、`docs/rules/frontend.md` 同步。

### 上传管理（阶段二：任务与重命名规则）

- 数据表 `upload_rename_rule`（命名模板）、`upload_task`（本地目录 / 云端目录 / 输出季数 / 源起始集号 / 规则引用），首次启动自动 seed 默认规则 `S{season:02}E{episode:02}.{ext}`。
- 重命名与集数映射：从文件名解析绝对集号（`S01E13` / `第13集` / `EP13` / `[13]` 等），输出名 `S{季:02}E{季内集:02}.{ext}`，季内集号 = 绝对集号 − 源起始集号 + 1；规则预校验必须含 episode 与 ext 且渲染为 `SxxExx.ext`。
- `/api/upload/rules`（CRUD + 预览）、`/api/upload/tasks`（CRUD）、`/api/upload/remote/dirs`（列云端目录）接口。
- 前端新增「上传管理」平级模块：任务配置页（表格 + 抽屉编辑 + 云端目录浏览）与重命名规则页（规则 CRUD + 预览）。
- 文档：`manual/用户手册.md` 新增 §9 上传管理（后续章节顺延）、`docs/rules/frontend.md` 同步。

### 上传管理（阶段三：执行流水线、执行管理与实时日志）

- 数据表 `upload_execution`（创建时固化任务参数：本地/云端目录、季数与起始集号、模板、冲突策略、并发、重试、试运行）与 `upload_file_record`（文件级明细：状态/阶段/原因/远端 fileId/被替换 fileID）。
- 六阶段执行流水线（扫描 → 视频过滤 → 重命名 → 预上传清单 → 重复检查 → 上传）：同名冲突支持跳过（默认）/ 覆盖（`duplicate=2` 先传新后删旧）/ 追加后缀（`_1`、`_2`）；按执行参数限制单执行并发与单文件重试；试运行只生成清单不查重上传；取消通过 `TaskStatusManager` 半实时生效。
- 日志只写文件（`data/upload_logs/execution_{id}.log`）并经 WS 推送 log/progress/status 帧，心跳/回放复用日志文件尾部。
- `/api/upload/executions*`（创建/批量创建/启动/取消/列表/详情/文件明细/日志/下载）与 `/api/upload/ws/{execution_id}` 接口。
- 前端新增「上传管理 → 运行」分组：执行管理页（三卡片：选择任务 / 执行参数 / 已选任务 + 正在执行列表）与实时日志页（连接状态、六阶段进度摘要、日志终端、级别/关键字过滤、下载日志、批量排队逐个启动）。
- 测试：`backend/tests/test_upload_pipeline.py` 覆盖试运行、跳过/覆盖/后缀三策略、单文件失败与启动/取消；后端全量 unittest 通过。
- 文档：`manual/用户手册.md` §9 增补执行管理与实时日志、`docs/rules/frontend.md` 路由与页面说明同步。

### 上传管理（阶段四：历史与收尾）

- 历史接口：`GET /api/upload/history`（按任务汇总：任务信息 + 最近执行 + 累计次数）、`GET /api/upload/history/task/{task_id}`（分页执行记录）、`POST /api/upload/executions/{id}/retry`（按原执行固化参数新建执行，整任务重跑）。
- 前端新增「上传管理 → 记录 → 任务历史」页：按任务汇总 → 任务执行记录 → 文件粒度明细抽屉（本地文件 / 远端名称 / 大小 / 状态 / 原因 / fileId）+ 日志回放 / 下载 + 重跑（确认后跳转实时日志自动启动）。
- 测试：`backend/tests/test_upload_history.py` 覆盖空历史、最近执行与计数、按任务分页、未知任务、重跑参数固化（不继承试运行）、任务删除后不可重跑；后端全量 78 个 unittest 通过。
- 文档：`manual/用户手册.md` §9 增补任务历史、`docs/rules/frontend.md`、`README.md` 同步。
- 版本：`bump_version.py minor` 4.2.0 → 4.3.0（四处一致）；前端 `vue-tsc` 与 `npm run build` 通过。

## [4.2.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增模块 + 交互调整）** · 代码 `1abe694`

### 调整

- 全局配置升级为与「任务调度」**平级的独立模块**（路由 `/config`，侧栏排在任务调度之上；旧 `/schedule/config` 保留重定向）：模块内只保留服务器配置与视频/字幕格式，格式编辑改为右侧抽屉。
- 原全局配置的其他运行参数（并发度、限流间隔/暂停时间、SSL 校验、输出目录前缀/根目录）迁至**任务配置**页顶部「默认运行参数」卡与编辑抽屉，语义仍为全局默认。
- 壳层导航支持「单页模块不显示分组标题」，模块顺序改为数据驱动（全局配置 → 任务调度）。

## [4.1.2] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复）** · 代码 `88d8ebc`

### 修复

- 中文 Windows 下执行 `pip install -r packaging/requirements-build.txt` 报 `UnicodeDecodeError: 'gbk' codec can't decode byte 0x96`：该文件含中文注释但未声明编码，pip 按系统默认 GBK 解码失败。按 PEP 263 在首行加入 `# -*- coding: utf-8 -*-`，pip 可正确解析并安装 PyInstaller 等打包依赖（已用 `pip install --dry-run` 验证解析通过）。

## [4.1.1] - 2026-11-05（非正式版本）

**级别：PATCH（缺陷修复 + 布局调整）** · 代码 `2274002`、`8f218eb`

### 修复

- 升级后旧数据库点击「执行任务」返回 500：旧库遗留的 `open_list_execution.strip_series` 为 `NOT NULL` 且无默认值，新代码不再写该列，`INSERT` 触发 `IntegrityError`。启动时由 `obsolete_column_statements()` 生成 `ALTER TABLE ... DROP COLUMN`（SQLite ≥ 3.35），清理 `open_list_execution.strip_series`/`server_name`、`open_list_config.log_to_db`、`open_list_server.name`，升级用户无需重建数据库。

### 变更

- 执行管理改为「选择任务 / 执行参数 / 已选任务」三卡片一行展示；「已选任务」卡片承载逐条移除、清空选择、摘要与「执行任务」按钮，移除底部常驻操作条；窄屏（< 1100px）回退为纵向堆叠。「正在执行」表格与业务流程不变。

### 文档

- `manual/用户手册.md` §6 执行管理、`docs/rules/frontend.md`、`docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md` §3.1 与验收清单、`docs/rules/backend.md` 数据层同步。

## [4.1.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增能力）** · 代码 `b22fbc2`

- 新增测试版打包：`packaging/build-test.ps1`（内部以 `-Profile test` 复用 `build.ps1`）产出 `up-video-strm-test.exe` 与 `dist/up-video-strm-test-<版本>-win-x64-setup.exe`；应用名、安装目录、数据目录（`%LOCALAPPDATA%\up-video-strm-test`）、快捷方式、自启动项、单实例互斥体均与正式版隔离，可同时安装运行。
- `build.ps1` 新增 `-Profile prod|test`（默认 `prod`，行为不变）；`installer.iss` 通过 `MyTestBuild` 切换 AppId/安装目录/产物名；`paths.py` 新增 `APP_DIR_NAME` 与 `build_profile()`，测试版应用携带 `build_profile.json` 构建标记，`run.py`/`desktop.py`/`desktop_prefs.py`/`main.py` 的应用名统一取自 `APP_DIR_NAME`。
- 测试：新增 `backend/tests/test_build_profile.py`（6 例：源码/冻结、prod/test 标记、数据目录隔离、应用名），`test_smoke.py` 同步打包命名断言。
- 文档：README「构建与打包」新增测试版说明与 `-Profile` 参数；`docs/rules/project.md` 同步打包发布与冻结运行差异。

## [4.0.0] - 2026-11-05（非正式版本）

**级别：MAJOR（不兼容）** · 代码 `1d2fe82` · 文档 `5cc2e17`

**为什么是 MAJOR**：移除了对外接口字段（服务器 `name`、任务/执行响应中的 `server_name`、全局配置的 `log_to_db`），属于「接口移除 + 配置结构破坏性调整」，按规则必须递增 MAJOR。

### 不兼容变更

- 删除服务器「名称」字段：`OpenListServerCreate` / `OpenListServerUpdate` / `OpenListServerResponse`、`OpenListServer` 模型、前端类型与表单/卡片全部移除；删除确认改用服务器地址标识。
- 删除全局配置 `log_to_db`：`OpenListConfigUpdate` / `OpenListConfigResponse`、`get_config` / `get_config_for_run`、前端类型与摘要卡同步移除。
- 任务 / 执行响应不再返回 `server_name`。

### 新增

- 服务器配置卡片标题右侧显示连通状态：在线（绿）/ 离线（红）/ 未配置（灰）/ 检测中（黄）；进入页面探测一次，之后每 60s 轮询（后台失败静默）。
- 「编辑配置」由弹窗改为右侧抽屉（520px，底部固定「取消 / 保存」）。
- axios 请求新增 `silent` 选项：后台轮询等场景失败不弹全局错误提示。

### 变更

- 执行日志只写文件，移除 `LogPump` 的批量落库分支（WebSocket 推送 + 追加文件）。
- 数据库旧列 `config.log_to_db`、`server.name`、`execution.server_name` 物理保留但不再读写，升级不丢历史数据。

### 文档

- 用户手册：全局配置参数表移除日志入库项、编辑配置改为抽屉；服务器配置去掉「名称」字段与卡片名称展示，改为标题右侧状态标签说明。
- `docs/rules/frontend.md`：同步 `GlobalConfig.vue` 页面职责。

## [3.1.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增功能）** · 代码 `de27dff` · 文档 `f34bc75`

- 新增服务器连通性测试：后端 `POST /openlist/servers/test-connection`（可带 `server_id` 复用已保存 Token），前端服务器弹窗提供「测试连通性」按钮。
- 成功时返回「连接成功」及根目录条目数；失败时返回具体原因（超时、地址不可达、Token 无效等）。

## [3.0.0] - 2026-11-05（非正式版本）

**级别：MAJOR（不兼容）** · 代码 `afb63b3` · 文档 `b48bff3`

**为什么是 MAJOR**：接口请求/响应字段变更，并删除配置项（系列层优化），属于破坏性调整。

### 不兼容变更

- 服务器配置单服务器化：创建第二个服务器会被拒绝；任务创建、执行/目录执行批量创建均可省略 `server_id`，自动绑定唯一启用服务器；相关 schema 的 `server_id` 改为可选。
- 移除「系列层优化」：前后端彻底删除 `strip_series` / `stripSeries`（schema、执行引擎、STRM 生成器、前端类型与请求体）；数据库旧列保留但不再读写。
- 执行接口响应不再返回 `strip_series`。

### 变更

- 前端移除所有服务器选择器、筛选条件与多服务器相关文案。

### 文档

- 用户手册与工程规范同步单服务器化与系列层移除说明。

## [2.1.0] - 2026-11-05（非正式版本）

**级别：MINOR（新增功能）** · 代码 `9491fbe` · 文档 `3a5ea57`

- 前端按 [docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md](docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md) 重建：
  - 侧栏壳层（220/64 可折叠、模块 → 分组 → 页面数据驱动）+ 顶栏页面标题/描述/运行状态胶囊；
  - 路由拆分为 `/schedule/{config,tasks,execution,history,realtime}` 与 `/settings`；
  - 五个页面重写：执行管理（双栏）、全局配置（8/4 布局）、任务管理（工具栏分组）、任务历史（状态点 + 页面级详情）、实时日志（三段式）；
  - 新增设计令牌与 Element Plus 变量映射、`zh-cn` 语言包、焦点环与减动效支持，新增 `StatusDot.vue` / `LogViewer.vue`。

## [2.0.1] - 2026-11-04（非正式版本）

**级别：PATCH（修正 / 清理）** · 代码 `34b5af7` · 文档 `6ad41a2`

- 项目整体重命名 `video-strm` → `up-video-strm`：进程名、窗口标题、数据目录（`%LOCALAPPDATA%\up-video-strm`）、数据库名 `up_video_strm.db`、打包产物与前端包名；旧数据目录 / 旧库原地沿用做兼容。
- 移除 Docker 与相关发布物：Dockerfile、docker-compose、镜像相关文档与 CI 引用；文档去掉部署 / 镜像章节。
- 版本号 2.0.0 → 2.0.1。

## [2.0.0] - 2026-11-04（非正式版本）

**级别：基线（Git 首个提交 `3b09166`）**

- 仓库纳入 Git 时的既有状态：FastAPI + SQLite 后端、Vue 3 + Element Plus 前端、pywebview 桌面外壳、PyInstaller + Inno Setup 打包，已具备 STRM 生成与任务调度核心功能。更早的产品版本历史不在本仓库，故作为基线记录。
