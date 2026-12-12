# 界面与原型一致性修复 —— 完成记录

- 原记录：2026-12-12 17:31（任务因频率限制中断时的暂停状态）
- 恢复与交付：2026-12-12 17:55（本次已完成后端用例、逐页截图复核、版本递增、文档同步与提交）
- 交付版本：`5.3.0`（MINOR，非正式版本）；用户复核后按反馈修订为 `5.3.1`（PATCH，见「六」）；仅本地提交，未 push

---

## 一、任务目标（用户提出的 8 项）

1. 菜单中「本地改名」在展开状态下无法点击 → 改为与「今天」一致的一级菜单。
2. 表单组件标签垂直位置统一居中，避免部分偏上/偏下。
3. STRM 生成任务：复选框选中样式畸形、图标偏上需修正；补充「执行」「批量执行」按钮。
4. 开始执行页三个卡片宽度按 `3:1:1`（5.3.1 按用户复核意见改为 `3:1.5:1`）。
5. 运行记录页按原型整体重新调整：执行历史列表撑满容器，日志详情按原型重构。
6. 项目内搜索框统一替换为 Element Plus 搜索框组件，搜索图标放在输入框右侧。
7. 连接与格式页「编辑服务器」按原型改为抽屉组件。

---

## 二、最终落地

| # | 检查点 | 落地文件 | 说明 |
|---|--------|----------|------|
| 1 | 本地改名一级菜单 | `frontend/src/components/AppSidebar.vue` | 从分组 `NAV_GROUPS` 移出，新增常量 `RENAMER` 作为一级项；展开态用 `.nav-group--flat` 渲染，折叠态在图标轨道追加一项，点击 `go('/renamer')` 直接进入，不参与手风琴 |
| 2 | 表单标签居中 | `frontend/src/styles/element-reset.scss` | `.el-form-item__label` 改 `inline-flex + align-items:center + min-height:38px`，`.el-form-item__content` 设 `align-items:center`；`label-position=top` 时退回块级排版 |
| 3a | 复选框畸形 / 图标偏上 | `frontend/src/styles/element-reset.scss` | `--el-checkbox-border-radius: 5px`；对勾沿用 EP 的 `top/left:50% + translate(-45%,-60%)` 居中，只保留 `width:3px / height:7px / border-width:0 1px 1px 0`（5.3.1 修正：不再覆盖 left/top，避免对勾偏到左上角） |
| 3b | 执行 / 批量执行 | `frontend/src/views/schedule/TaskManage.vue` | 新增 `runTasks()`（批量建执行记录 → 带 `execs` 跳 `/schedule/realtime`，与开始执行页同一时序）、`handleBatchRun()`；工具栏选中态加「批量执行」，行操作加「立即执行」图标按钮（执行中禁用）；操作列宽 132→156；搜索字段改 `type:'search'` |
| 4 | 三卡片 3:1.5:1 | `frontend/src/views/schedule/Execution.vue` | 5.3.1 起 `.exec-grid` 为 `minmax(0,3fr) minmax(240px,1.5fr) minmax(240px,1fr)`；窄屏断点同步改为 `3fr / 1.5fr` |
| 5 | 运行记录页重构 | `frontend/src/views/schedule/TaskHistory.vue` | 两级结构（按任务聚合 → 单任务执行明细）均用 `QueryTable`，`page--list` 让列表撑满容器；新增 `hist-back` 返回、概览 chip（任务 / 有记录 / 异常）；列含执行次数、视频、失败次数等统计；日志详情改为 `el-drawer`（660px），含 `detail-hero` + `stat-grid` + `progress-line` + `kv kv--wide` + `LogViewer` 终端 + `term-foot` + 底部「打开日志文件夹 / 关闭 / 查看运行详情」 |
| 5b | 后端统计字段 | `backend/app/business/openlist/service.py` | `history_summary` 每项新增 `stats`；新增 `_EMPTY_STATS` 与 `_execution_stats()`（按 `task_id` 聚合 `total_executions / successful_executions / failed_executions / total_videos / total_video_success`，`task_id=0` 目录执行单独成组，逻辑删除不计入） |
| 5c | 前端类型 | `frontend/src/types/openlist.ts` | 新增 `HistorySummaryStats`，`HistorySummaryItem.stats?` 可选（兼容旧接口） |
| 5d | 输出目录拼接 | `frontend/src/utils/openlistPath.ts`、`TaskHistory.vue` | 新增纯函数 `joinOutputRoot`（与后端 `resolve_output_base` 同规则，Windows 盘符用反斜杠），抽屉内显示「输出根目录 + 任务输出目录」的完整本地路径（经用户确认补齐） |
| 6 | 搜索框统一 | 新增 `frontend/src/components/SearchInput.vue` | 基于 `el-input`，`#suffix` 放右侧搜索图标按钮，回车 / 点击触发 `search`，支持 `clearable / disabled / size='small'` |
| 6b | 表单支持搜索字段 | `frontend/src/components/Form/types.ts`、`Form/Form.element.vue` | `FormFieldType` 加 `'search'`，渲染 `SearchInput` 并接 `@search="handleSubmit"`；`placeholder()` 的文本类判断纳入 search |
| 6c | 各页面替换 | `TaskManage.vue`、`Execution.vue`、`RealtimeLog.vue`、`RenameFiles.vue`、`TaskHistory.vue` | 任务页查询字段、开始执行页选择任务、运行详情日志筛选、改名页路径输入、运行记录查询区统一走 `SearchInput`；移除对应的原生 `<input>` 与 `Search` 图标导入 |
| 7 | 编辑服务器改抽屉 | `frontend/src/views/config/GlobalConfig.vue` | `el-dialog` → `el-drawer`（`size="520px"`，`destroy-on-close`），弹窗内容（地址 / Token / 父级目录 / 跳过校验 / 测试连通性 / 底部按钮）不变 |

### 经用户确认的取舍

- 原型宽抽屉 / 日志终端为自绘 DOM；实现保持复用 `el-drawer` 与 `LogViewer` 组件（符合「优先复用通用组件」原则）。
- 抽屉「输出目录」按原型补齐「输出根目录 + 任务输出目录」拼接。

---

## 三、本轮验证结果

- 后端：新增 `backend/tests/test_openlist_history_stats.py`（3 项：单任务聚合、无执行任务归零、目录执行单独成组）通过；`pytest tests/` 全量 **274 passed + 62 subtests**（此前暂停记录中的 `PermissionError` 为沙箱环境问题，本轮已全绿）。
- 前端：`npx vue-tsc -b --force` 通过；`npm test` **10 个文件 / 76 项全绿**（新增 `joinOutputRoot` 4 项）；`npm run build` 通过（仅 chunk >500kB 既有提示）。
- 接口：`GET /api/openlist/history` 返回 `stats`（实测 5 次执行 / 15 个视频）。
- 截图核对（浅色 + 深色，共 20+ 张）：侧栏一级菜单（展开 / 折叠）、任务页复选框选中态与批量工具条、任务编辑抽屉标签居中、开始执行 3:1.5:1、运行记录两级列表与日志抽屉、连接与格式服务器抽屉、各页搜索框右侧图标，全部与原型一致。
- 自动化截图注记：Element Plus 表格的隐藏列克隆节点（`.hidden-columns`，`visibility:hidden`）也会渲染单元格插槽，脚本按文本点击时需限定在 `.el-table__body` 内，否则会点到空行触发错误请求；这是测试脚本的定位问题，不是页面缺陷。

---

## 四、已知保留项

- 原生 `<input>` 仍有 3 处，均**非搜索框**，属合理保留：`components/CommandPalette.vue:124`（命令面板输入）、`views/renamer/RenameFiles.vue`（拆分季集数输入、目标文件名编辑输入）。
- 历史汇总 `stats` 前端按可选字段处理（`stats?`），旧后端返回时显示 0，不影响兼容。

---

## 五、交付清单

- 版本：`5.3.0`（`bump_version.py minor`，四处一致）；复核修订后为 `5.3.1`（`bump_version.py patch`）。
- CHANGELOG：已追加 `[5.3.0]` 与 `[5.3.1]` 条目。
- 文档：`docs/rules/frontend.md`、`docs/module-workflows.md`、`manual/用户手册.md`、`README.md` 已同步。
- Git：代码与文档分笔提交，未 `git push`。
- 测试文件 `backend/tests/test_openlist_history_stats.py` 位于被 `.gitignore` 忽略的 `backend/tests/`，按规范不提交。

---

## 六、交付后修订（5.3.1）

用户复核反馈三项，已修复并交付 `5.3.1`：

1. **复选框选中态畸形**：5.3.0 覆盖了 EP 的 `left/top`，同时 `border-width:1px` 把 EP 置零的上边/左边重新加回来，对勾偏到左上角且呈方框。改为沿用 EP 的 `top/left:50% + translate(-45%,-60%)` 居中方案，只保留 `width:3px / height:7px / border-width:0 1px 1px 0`。
2. **开始执行三卡片比例**：由 `3:1:1` 改为 `3:1.5:1`（`minmax(0,3fr) / minmax(240px,1.5fr) / minmax(240px,1fr)`，窄屏 `3fr / 1.5fr`）；实测宽度 688 / 344 / 240。
3. **列表表格左右空隙**：`QueryTable` 卡片原先把 20px 内边距加在 `.qt` 整体上，导致表格左右留白。改为卡片不设整体左右内边距，查询区 / 工具栏 / 分页各留 20px，表格贴到卡片左右边缘；`.qt-divider` 与 `.qt-pager` 的负外边距同步移除。实测表格左边缘与卡片仅差 1px 边框。

验证：浅色 / 深色截图核对通过；`vue-tsc`、`npm test`（76 项）、`npm run build` 全绿。

---

## 七、交付后修订（5.3.2）

用户要求「标题和简介已在面包屑体现，所有页面都不要 page-head，按钮放进内容卡片；表格页操作按钮放在表格组件操作区」，已按此调整并交付 `5.3.2`：

- **页头下线**：任务、运行记录（一级 / 二级）、开始执行、连接与格式、设置、本地改名共 7 处 `.page-head` 全部移除；同步删除 `styles/ui.scss` 的 `.page-head / .page-title / .page-desc / .page-actions / .count-badge` 与 `styles/global.scss` 的 `.page--list .page-head`。
- **按钮落位**：任务页「快速添加」→ QueryTable 工具栏；运行记录一级「开始执行」、二级「全部任务 / 开始执行 / 运行详情」→ 表格工具栏（任务名、处理路径、记录总数并入工具栏标题）；开始执行「运行记录」→ 左栏卡片头；连接与格式「刷新」→ 服务器卡片头图标按钮；设置「刷新」→「常规」卡片头；本地改名「操作日志」→「选择文件夹」卡片头。
- **验证**：浅色 / 深色截图核对 7 个页面；1200px 窄屏下运行记录二级工具栏无溢出；`vue-tsc`、`npm test`（76 项）、`npm run build` 全绿。

---

## 八、交付后修订（5.3.3）

用户要求「任务页面的执行按钮点击后应该跳转到开始执行页，添加到已选任务中」，已调整并交付 `5.3.3`：

- **任务页**：行内「立即执行」改名「执行」，与「批量执行」统一跳转 `/schedule/execution?tasks=id1,id2`；不再在任务页创建执行记录。执行中的任务仍跳过并提示。
- **开始执行页**：新增 `?tasks=` 预选逻辑，任务加载完成后并入「已选任务」，随后 `router.replace` 清掉 query；新增纯函数 `utils/execution.ts#parseTaskIds` 并补 2 条单测。
- **验证**：实际点击行内执行与批量执行，均落到 `/schedule/execution`，左侧任务行选中、「已选任务」卡显示任务、按钮为「执行 1 个任务」；`vue-tsc`、`npm test`（78 项）、`npm run build` 全绿。

---

## 九、交付后修订（5.3.4）

用户要求清理今天页面的页头，已移除 `.today-head`（日期、「今天」大标题与一句话概览）及对应样式，并删除不再使用的 `todayText / overview / totalRunning` 计算属性与 `WEEK_CN` 常量；页面直接从三张流水线卡开始。浅色 / 深色截图核对通过；`vue-tsc`、`npm test`（78 项）、`npm run build` 全绿。
