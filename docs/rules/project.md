# docs/rules/project.md — 项目总览与运行约定

> 核心开发规范见 [AGENTS.md](../../AGENTS.md)；后端/前端工程细节见 [backend.md](backend.md)、[frontend.md](frontend.md)；用户侧安装与操作说明见 [manual/用户手册.md](../../manual/用户手册.md)。

## 项目定位

**up-video-strm** 是 OpenList 任务调度独立服务（前后端一体）：扫描 OpenList / AList 云端目录，为视频生成 `.strm` 链接文件并下载字幕，供 Emby / Jellyfin 等媒体库使用。面向本地 / 家庭网络环境：**无登录**、SQLite（无 MySQL / Redis）、单个 uvicorn worker。

两种交付形态：

1. **Windows 桌面安装版**：PyInstaller onedir + Inno Setup 打包，双击即用，原生窗口 + 系统托盘。
2. **源码运行**：后端 `python run.py` + 前端 `npm run dev`，用于开发调试。

## 技术栈总览

| 层 | 技术 |
|----|------|
| 后端 | FastAPI + SQLAlchemy 2.0(async) + aiosqlite + httpx + Pydantic v2 |
| 前端 | Vue 3.5 `<script setup>` + TypeScript + Vite + Element Plus + Pinia + vue-router |
| 桌面外壳 | pywebview + Edge WebView2（原生窗口）、pystray（系统托盘） |
| 打包 | PyInstaller onedir + Inno Setup 6 |

## 端口约定

| 服务 | 默认端口 | 说明 |
|------|----------|------|
| 后端 | `8000`（源码）/ `18765`（安装包） | 源码运行 `uvicorn` 监听 `127.0.0.1:8000`；正式版与测试版安装包默认 `18765`，避开 8000/8080 等常用端口，均由 [backend/run.py](../../backend/run.py) 探测可用端口并顺延 |
| 前端开发服务器 | `5173` | `vite`，`/api` 代理到后端 |

> 端口被占用时须自动切换（见 [AGENTS.md](../../AGENTS.md) 规则 4），并保持前端代理目标与后端实际端口一致；端口变更须在启动日志与交付说明中告知用户。

## 运行方式

### 一、桌面安装版

- 由 [packaging/build.ps1](../../packaging/build.ps1) 产出正式版安装包，安装后运行 `up-video-strm.exe`；[packaging/build-test.ps1](../../packaging/build-test.ps1) 产测试版（`up-video-strm-test.exe`，与正式版并存）。
- 主线程打开原生窗口、后台线程运行 uvicorn；关闭窗口默认收进托盘。
- 正式版数据目录 `%LOCALAPPDATA%\up-video-strm`、测试版 `%LOCALAPPDATA%\up-video-strm-test`，均可用 `UP_VIDEO_STRM_HOME` 覆盖；详见「冻结运行差异」。

### 二、源码运行

```bash
# 后端（默认 server 模式：控制台 uvicorn，不弹窗口）
cd backend
python run.py

# 前端（开发服务器 :5173，/api 代理 → 127.0.0.1:8000，含 WebSocket 透传）
cd frontend
npm run dev
```

- 源码运行时数据相对 CWD：`backend/data`（数据库）、`backend/openlist_logs`、`backend/upload_logs`、`backend/automation_logs`、`backend/output`。
- 设置 `UP_VIDEO_STRM_UI=window` 可在源码模式也打开原生窗口（便于调试桌面外壳）。
- 前端产物同步到 `backend/frontend/dist` 后，后端自动托管前端页面（含 SPA 回退）。

## 打包发布

- 一键脚本：正式版 [packaging/build.ps1](../../packaging/build.ps1)（`-Profile prod`，默认）；测试版 [packaging/build-test.ps1](../../packaging/build-test.ps1)（内部以 `-Profile test` 复用同一脚本）。流程：前端构建 → 同步产物到 `backend/frontend/dist` → PyInstaller onedir（[up-video-strm.spec](../../packaging/up-video-strm.spec)）→ Inno Setup（[installer.iss](../../packaging/installer.iss)）→ 清理中间目录。
- 交付物：正式版 `dist/up-video-strm-<版本>-win-x64-setup.exe`，测试版 `dist/up-video-strm-test-<版本>-win-x64-setup.exe`；中间目录 `dist/up-video-strm[-test]/` 编译后自动清理（`-KeepStage` 保留）。
- 安装包按当前用户安装、免管理员：正式版 `%LOCALAPPDATA%\Programs\up-video-strm`、测试版 `%LOCALAPPDATA%\Programs\up-video-strm-test`。正式版 AppId 固定、属同一产品升级；测试版使用独立 AppId/名称/自启动项/单实例，可与正式版并存。
- 测试版携带构建标记 `build_profile.json`，冻结运行时据此选择隔离的数据目录，无需额外配置。
- 构建机要求、常用参数、产物说明见 [README.md 构建与打包](../../README.md#构建与打包)；版本号约定见 [AGENTS.md](../../AGENTS.md) 规则 7（唯一源 `backend/app/version.py`，`build.ps1` 打包前校验四处一致）。
- 发布流水线：[.github/workflows/release.yml](../../.github/workflows/release.yml)，**仅在推送 `v*` 标签时触发**（分支 push / PR 不构建）。流程：校验 `v<版本>` 与 `backend/app/version.py` 一致 → 安装 Node/Python/Inno Setup → 前端构建 → `build.ps1` 打包 → 上传 artifact → 创建 GitHub Release 并附加安装包。发布前先 bump 版本并提交，再推送匹配的标签。

### Release 说明规范

GitHub Release 的说明是用户升级前唯一必读的变更摘要，必须汇总，不能只贴当前版本或自动生成的提交列表。

**范围**

- 从**上一个正式版本**（最近一个已发布 Release 的 `v*` 标签）起，到本次版本为止的**全部版本**，一次汇总；跨 `MAJOR` / `MINOR` / `PATCH` 合并。
- 不得只写当前版本，也不得把各版本条目原样堆叠；`CHANGELOG.md` 是范围核对依据，不是复制来源。

**结构与必写内容（按顺序）**

1. **升级前必读**：不可逆的数据清理、备份要求、必须重建的对象、被移除的接口、行为变更与回退限制。破坏性操作必须放在最前并加醒目标记。
2. **关键变更**：按能力域分组（如上传、追更、数据与校验、错误码），写清「改了什么、边界、默认值」。
3. **问题修复**：列真实缺陷与修复方式，不写「优化体验」一类空话。
4. **兼容性影响**：接口 / 数据库 / 配置项 / 错误码 / 行为变化 / 回退路径，逐项说明。
5. **界面、文档与测试**（按实际）：界面改动、文档同步范围、测试与构建结果。
6. **完整对比**：`https://github.com/<owner>/<repo>/compare/<上一个正式 tag>...<当前 tag>`。

**去重**

同一主题（上传链路、自动追更、旧配置清理、界面等）合并成一条主线叙述；版本号只在确有必要区分「哪个版本引入」时标注，避免同一变更出现两次。

**发布与 CI 的关系**

- `.github/workflows/release.yml` 在推送 `v*` 标签时触发构建，并用 `softprops/action-gh-release`（`generate_release_notes: true`）创建或**更新** Release；自动生成的提交列表会**覆盖**已有正文。
- 因此发布负责人必须在 CI 运行结束（Release 已附加安装包）后，用汇总说明更新该 Release 的正文：
  `PATCH /repos/{owner}/{repo}/releases/{id}`，body 为上述汇总文本。
- 更新后再核对一次正文与附件，确认安装包挂在同一个 Release 下，避免出现两个同标签 Release。

**发布前校验**

- `git rev-parse v<版本>^{}` 指向预期提交，`backend/app/version.py` 与标签一致。
- 汇总范围与 `CHANGELOG.md` 的版本序列一致（上一个正式版本之后的所有条目均被覆盖）。
- 正文六个部分齐全、无重复段落；破坏性说明在开头。
- 发布后用 API 或页面复核正文未被 CI 覆盖。

**需要重发时**

1. 删除该标签对应的 GitHub Release；
2. 删除远端标签（`DELETE /git/refs/tags/<tag>`）与本地标签（`git tag -d <tag>`）；
3. 在同一条提交上重建 annotated 标签并推送；
4. 重新执行上述汇总说明与 CI 流程，确保同一版本只保留一个 Release。

### 版本类别与安装包标识

**这两个维度必须分开表述**，混用会导致文档口径不一致：版本类别说的是「这个版本发没发布」，安装包标识说的是「这个包是哪种构建」。

#### 一、版本类别（仅两类，只用于文档口径）

| 类别 | 判定标准（唯一依据） |
|------|----------------------|
| **正式版本** | 存在对应的发布标签 `v<版本>`（`MAJOR.MINOR.PATCH` 与 `backend/app/version.py` 一致），且该标签已发布过 Release |
| **非正式版本** | 除上述之外的一切：未打标签的提交、本地用 `build.ps1` 打出的「正式包」、测试版安装包、开发/联调中间产物 |

判定命令（可执行，结果为非空即正式版本）：

```bash
git tag --list "v<版本>"        # 例：git tag --list "v5.0.0"
git describe --tags --exact-match 2>/dev/null   # 当前提交恰好是某个标签时输出标签名
```

要点：

- **「正式包」不等于「正式版本」**。本地执行 `build.ps1`（未打标签、未发布 Release）产出的是**非正式版本**，只是安装包标识为「正式」。
- 版本类别不改变版本号递增、CHANGELOG 记录、打包参数与发布流程；它只规定文档/交付说明怎么写。

#### 二、安装包标识（仅两类：测试 / 正式，均附版本号）

| 标识 | 产物文件名 | 构建入口 | 安装身份 |
|------|------------|----------|----------|
| **正式** | `dist/up-video-strm-<版本>-win-x64-setup.exe` | `packaging/build.ps1`（`-Profile prod`） | `up-video-strm` / 固定 AppId |
| **测试** | `dist/up-video-strm-test-<版本>-win-x64-setup.exe` | `packaging/build-test.ps1`（`-Profile test`） | `up-video-strm-test` / 独立 AppId |

约束：

- 安装包标识**只有测试、正式两种**，一律附加版本号；不新增 `beta`、`rc`、`nightly`、`preview` 等第三类标识，也不得自造后缀。
- 标识由构建配置（`prod` / `test`）决定，与「是否发布」无关；同一个版本号可以同时存在两份包（正式包 + 测试包）。
- 文件名、AppName、安装目录、数据目录、AppId 沿用现有实现，本规则不要求改动打包脚本。

#### 三、文档与交付说明写法

| 场景 | 必须怎么写 |
|------|------------|
| 该版本有 `v<版本>` 标签且已发布 Release | 「`<版本>`（正式版本）」 |
| 本地/CI 打出正式包但未打标签 | 「`<版本>`（非正式版本 · 本地正式包）」 |
| 打出测试包（无论是否打标签） | 「`<版本>`（非正式版本 · 测试包）」 |
| 提及安装包文件名 | 直接写文件名（已含测试/正式标识与版本号），不再另加类别词 |

禁止的写法：把本地构建称为「正式发布」；用「稳定版」「线上版」「内测版」等词替代上述两类；在同一句里用「正式」既指包又指发布状态（必须分别写成「正式包」「正式版本」）。

#### 四、当前口径示例（2026-12-11）

- 版本 `5.0.0` 已 bump 并提交，但**未打 `v5.0.0` 标签** → 文档口径为「**5.0.0（非正式版本）**」。
- 其安装包 `up-video-strm-test-5.0.0-win-x64-setup.exe` → 标识为「**测试包**」，完整表述为「5.0.0（非正式版本 · 测试包）」。
- 若之后本地执行 `build.ps1` 得到 `up-video-strm-5.0.0-win-x64-setup.exe` → 标识为「正式包」，但版本类别仍是「非正式版本」。
- 只有 `git tag v5.0.0` 且发布 Release 之后，`5.0.0` 才成为「正式版本」。

## 冻结运行差异

与源码运行相比，安装版（PyInstaller 冻结态）的差异集中在 [backend/run.py](../../backend/run.py)、[backend/app/core/paths.py](../../backend/app/core/paths.py) 与 [backend/app/core/settings.py](../../backend/app/core/settings.py)：

| 方面 | 冻结态行为 |
|------|-----------|
| 数据目录 | 正式版固定为 `%LOCALAPPDATA%\up-video-strm`，测试版为 `%LOCALAPPDATA%\up-video-strm-test`（由资源目录内 `build_profile.json` 区分；`UP_VIDEO_STRM_HOME` 均可覆盖）；启动后 `os.chdir(数据目录)`，`./data`、`./openlist_logs`、`./upload_logs`、`./automation_logs`、`./output` 等相对路径均落在数据目录下 |
| 资源定位 | `resource_dir()` 返回 `_MEIPASS`（onedir 为 `_internal`）定位打包的前端产物；exe 同级 `frontend/dist` 也可作为托管目录；`build_profile.json`（`prod`/`test`）记录构建类型 |
| 端口回退 | 源码首选 `8000`、安装包首选 `18765`（`UP_VIDEO_STRM_PORT` 可改），被占用时顺延探测最多 20 个端口，全失败则报错退出 |
| 进程模型 | 不派生子进程：后台线程运行 uvicorn，主线程运行原生窗口；exe 为 GUI 进程（无控制台），stdio 重定向到 `logs/app.log`（超 5 MB 轮转） |
| 单实例 | Windows 命名互斥体 `Local\up-video-strm-single-instance`（测试版 `Local\up-video-strm-test-single-instance`）保证唯一实例，再次启动通过命名事件唤起已有窗口 |
| 配置读取 | `.env` 依次读取数据目录与 exe 同级（后者优先）；启动器环境变量（`UP_VIDEO_STRM_HOST` 等）只从进程环境读取，不读 `.env` |
| 前端托管 | [backend/app/main.py](../../backend/app/main.py) 依次尝试 exe 同级与资源目录下的 `frontend/dist`，存在即挂载静态资源并做 SPA 回退 |

> 旧版本数据目录与数据库的兼容行为见 [manual/用户手册.md](../../manual/用户手册.md#58-升级与备份)。
