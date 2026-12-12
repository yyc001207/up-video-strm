# 界面与原型一致性修复 —— 任务暂停状态记录

- 记录时间：2026-12-12 17:31（北京时间）
- 暂停原因：上一轮执行中因模型使用频率限制（429）中断；恢复后本轮只做状态核验与记录，**未继续修改业务代码**。
- 当前阶段：代码改动已写入工作区但**尚未提交、尚未交付**。最近一次已交付版本仍为 `5.2.0`（commit `3efa5d3` 代码 / `65092c0` 文档）。
- 恢复入口：直接阅读本文件「七、恢复步骤」，改动都在工作区，无需回滚。

---

## 一、本轮任务目标（用户提出的 8 项）

1. 菜单中「本地改名」在展开状态下无法点击 → 改为与「今天」一致的一级菜单。
2. 表单组件标签垂直位置统一居中，避免部分偏上/偏下。
3. STRM 生成任务：复选框选中样式畸形、图标偏上需修正；补充「执行」「批量执行」按钮。
4. 开始执行页三个卡片宽度按 `3:1:1`。
5. 运行记录页按原型整体重新调整：执行历史列表撑满容器，日志详情按原型重构。
6. 项目内搜索框统一替换为 Element Plus 搜索框组件，搜索图标放在输入框右侧。
7. 连接与格式页「编辑服务器」按原型改为抽屉组件。

（第 3 项含两个子项，合计 8 个检查点）

---

## 二、已完成（代码已写入，但未提交）

| # | 检查点 | 落地文件 | 说明 |
|---|--------|----------|------|
| 1 | 本地改名一级菜单 | `frontend/src/components/AppSidebar.vue` | 从分组 `NAV_GROUPS` 移出，新增常量 `RENAMER` 作为一级项；展开态用 `.nav-group--flat` 渲染，折叠态在图标轨道追加一项，点击 `go('/renamer')` 直接进入，不参与手风琴 |
| 2 | 表单标签居中 | `frontend/src/styles/element-reset.scss` | `.el-form-item__label` 改 `inline-flex + align-items:center + min-height:38px`，`.el-form-item__content` 设 `align-items:center`；`label-position=top` 时退回块级排版 |
| 3a | 复选框畸形 / 图标偏上 | `frontend/src/styles/element-reset.scss` | `--el-checkbox-border-radius: 5px`；`.el-checkbox__inner::after` 改为 `top:2px / 3x7 / border-width:1px`，对勾垂直居中；补齐 `.el-checkbox__input.is-checked` 品牌色填充 |
| 3b | 执行 / 批量执行 | `frontend/src/views/schedule/TaskManage.vue` | 新增 `runTasks()`（批量建执行记录 → 带 `execs` 跳 `/schedule/realtime`，与开始执行页同一时序）、`handleBatchRun()`；工具栏选中态加「批量执行」，行操作加「立即执行」图标按钮（执行中禁用）；操作列宽 132→156；搜索字段改 `type:'search'` |
| 4 | 三卡片 3:1:1 | `frontend/src/views/schedule/Execution.vue` | `.exec-grid` 改 `minmax(0,3fr) minmax(240px,1fr) minmax(240px,1fr)`；窄屏断点同步改为 `3fr / 1fr` |
| 5 | 运行记录页重构 | `frontend/src/views/schedule/TaskHistory.vue`（大改，约 +719/-202 行） | 两级结构（按任务聚合 → 单任务执行明细）均用 `QueryTable`，`page--list` 让列表撑满容器；新增 `hist-back` 返回、概览 chip（任务 / 有记录 / 异常）；列含执行次数、视频、失败次数等统计；日志详情改为 `el-drawer`（660px），含 `detail-hero` + `stat-grid` + `progress-line` + `kv kv--wide` + `LogViewer` 终端 + `term-foot` + 底部「打开日志文件夹 / 关闭 / 查看运行详情」，对照原型 `openHistDrawer()` |
| 5b | 后端统计字段 | `backend/app/business/openlist/service.py` | `history_summary` 每项新增 `stats`；新增 `_EMPTY_STATS` 与 `_execution_stats()`（按 `task_id` 聚合 `total_executions / successful_executions / failed_executions / total_videos / total_video_success`，`task_id=0` 目录执行单独成组）；`from sqlalchemy import case, func, select` |
| 5c | 前端类型 | `frontend/src/types/openlist.ts` | 新增 `HistorySummaryStats`，`HistorySummaryItem.stats?` 可选（兼容旧接口） |
| 6 | 搜索框统一 | 新增 `frontend/src/components/SearchInput.vue` | 基于 `el-input`，`#suffix` 放右侧搜索图标按钮，回车 / 点击触发 `search`，支持 `clearable / disabled / size='small'` |
| 6b | 表单支持搜索字段 | `frontend/src/components/Form/types.ts`、`Form/Form.element.vue` | `FormFieldType` 加 `'search'`，渲染 `SearchInput` 并接 `@search="handleSubmit"`；`placeholder()` 的文本类判断纳入 search |
| 6c | 各页面替换 | `TaskManage.vue`、`Execution.vue`、`RealtimeLog.vue`、`RenameFiles.vue`、`TaskHistory.vue` | 任务页查询字段、开始执行页选择任务、运行详情日志筛选、改名页路径输入、运行记录查询区统一走 `SearchInput`；移除对应的原生 `<input>` 与 `Search` 图标导入 |
| 7 | 编辑服务器改抽屉 | `frontend/src/views/config/GlobalConfig.vue` | `el-dialog` → `el-drawer`（`size="520px"`，`destroy-on-close`），弹窗内容（地址 / Token / 父级目录 / 跳过校验 / 测试连通性 / 底部按钮）不变 |

### 已通过的验证（本轮实测）
- `npx vue-tsc -b --force`：通过（无输出，退出码 0）。
- `npm test`：10 个测试文件、**72 项全绿**（`date.test.ts` 9 项，含 `formatRelativeTime` 5 条）。
- `npm run build`：通过（仅 chunk >500kB 的既有提示）。
- `GET /api/openlist/history`：重启后端后已返回 `stats`，实测 `{"total_executions":5,"successful_executions":5,"failed_executions":0,"total_videos":15,"total_video_success":15}`，说明后端 `_execution_stats()` 生效。
- `GET /api/health`：200。

### 已做过的截图核对（后端重启**之前**截取，位于 `%TEMP%/uvshots/R_*.png`）
`R_today.png`、`R_schedule_tasks.png`、`R_schedule_execution.png`、`R_schedule_history.png`；其中任务页、开始执行页、运行记录页三张已人工查看。当时 8000 端口是旧后端进程，历史接口尚无 `stats`，故运行记录页截图显示的是旧数据形态，**需在后端重启后重新截图复核**。

---

## 三、未完成 / 待办（恢复后优先做）

### A. 交付前必做（AGENTS.md 硬性要求）
1. **逐页截图复核**：后端已于本轮重启加载新代码，但尚未在浅色 / 深色两套主题下重新核对全部 7 项涉及页面（尤其运行记录两级列表、日志抽屉、连接与格式服务器抽屉、侧栏一级菜单、任务页复选框与执行按钮、开始执行 3:1:1、各搜索框右侧图标）。
   - 截图环境：`backend/.venv/Scripts/python.exe run.py` + `npx vite --port 5173`（注意 5173 已被现有 vite 占用，不要再起一次，直接用），Chrome `--headless=new --blink-settings=preferredColorScheme=1`。
2. **后端用例**：本轮改了 `backend/app/business/openlist/service.py`，尚未新增针对 `_execution_stats()` / `history_summary.stats` 的测试用例，也未跑完整后端测试套件。
   - 本轮试跑 `backend/tests/test_upload_history.py` 的 8 项**全部失败**，但失败点是 `PermissionError: [WinError 5] 拒绝访问`（沙箱 shim 的 `TemporaryDirectory` 清理 `tmp*/videos` 目录），属环境性失败、与本次改动无关；恢复后建议换环境或换用例验证，并单独确认这不是新代码引入的回归。
3. **版本号与 CHANGELOG**：版本仍为 `5.2.0`（四处一致未变）；本轮属功能变更，交付前需 `backend/.venv/Scripts/python.exe packaging/bump_version.py minor`（或按最终定级），并在 `CHANGELOG.md` 顶部追加版本条目 + 维护「未发布」小节。
4. **文档同步**：`docs/rules/frontend.md`、`manual/用户手册.md`、`README.md` 尚未同步本轮改动（新增 `SearchInput.vue` 通用组件、Form 新增 `'search'` 字段类型、任务页执行/批量执行、运行记录两级结构与统计列、服务器编辑改抽屉、开始执行 3:1:1、侧栏一级菜单）。
5. **Git commit**：12 个已修改文件 + 1 个新文件全部**未暂存、未提交**；按规范逐项 `git add`，一次 commit 只做一件事，提交信息用 `feat:` / `fix:` 前缀 + 中文描述；不执行 `git push`。
6. 复核「交付前检查清单」全部条目后再宣布完成。

### B. 已知的原型细节差异（需确认是否要补齐）
- 原型 `openHistDrawer()` 的「输出目录」用 `joinRoot(state.config.output_root, e.output_dir)` 拼接展示；当前抽屉直接显示 `current.output_dir`，未拼接输出根目录。
- 原型抽屉用自绘 `openDrawer({wide:true})`，当前复用 `el-drawer`（符合「优先复用通用组件」原则，但宽抽屉视觉需截图比对）。
- 原型日志终端为自绘 `.term`，当前复用 `LogViewer`（同一决策）。
- 原生 `<input>` 仍有 3 处，均**非搜索框**，属合理保留：`components/CommandPalette.vue:124`（命令面板输入）、`views/renamer/RenameFiles.vue:651`（拆分季集数输入）、`:727`（目标文件名编辑输入）。若用户要求「所有输入框」都换 EP 组件，需另行确认。
- 历史汇总 `stats` 前端按可选字段处理（`stats?`），旧后端返回时显示 0，不影响兼容。

### C. 环境状态
- 8000：后端在跑（PID 21572，已加载本轮后端代码）。
- 5173：vite 在跑（PID 30168，监听 `[::1]`）；本轮再次启动失败（`R1BFNC`，`Port 5173 is already in use`），**不是代码问题**，现有 vite 通过 HMR 已加载最新前端改动。
- 临时目录 `%TEMP%/uvshots/` 内为截图与 `dom.html`；`%TEMP%/uvtest` 测试目录已在上一轮清理。
- 未执行 `git push`；未执行任何回退操作。

---

## 四、工作区改动清单（`git status --short`，本轮记录时）

```
 M backend/app/business/openlist/service.py
 M frontend/src/components/AppSidebar.vue
 M frontend/src/components/Form/Form.element.vue
 M frontend/src/components/Form/types.ts
 M frontend/src/styles/element-reset.scss
 M frontend/src/types/openlist.ts
 M frontend/src/views/config/GlobalConfig.vue
 M frontend/src/views/renamer/RenameFiles.vue
 M frontend/src/views/schedule/Execution.vue
 M frontend/src/views/schedule/RealtimeLog.vue
 M frontend/src/views/schedule/TaskHistory.vue
 M frontend/src/views/schedule/TaskManage.vue
?? frontend/src/components/SearchInput.vue
```

`git diff --stat`：12 files changed, 766 insertions(+), 202 deletions(-)（不含未跟踪的 `SearchInput.vue`）。

---

## 五、恢复步骤（建议顺序）

1. 读本文件 + `AGENTS.md`，确认交付清单要求。
2. 用现有 8000 / 5173 服务逐页截图复核 7 项改动（浅色 + 深色），发现不一致先修再继续；`SearchInput` 右侧图标、复选框对勾、3:1:1 宽度、运行记录撑满、服务器抽屉是重点。
3. 补后端 `history_summary.stats` 用例并跑通后端测试（注意上述沙箱 PermissionError 的环境限制）。
4. `npx vue-tsc -b --force`、`npm test`、`npm run build` 再各跑一遍确保全绿。
5. 按最终改动级别 `bump_version.py` 递增版本，追加 `CHANGELOG.md` 条目。
6. 同步 `docs/rules/frontend.md`、`manual/用户手册.md`、`README.md`，逐条对照文档与代码行为。
7. 逐项 `git add` 后分两笔提交（代码 / 文档），不 push。
8. 验证后停止临时启动的服务、清理临时截图目录。
