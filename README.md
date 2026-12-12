# up-video-strm

**up-video-strm** 是面向 OpenList / AList 的 **任务调度独立服务（前后端一体）**：扫描云端目录，为视频生成 `.strm` 链接文件并下载字幕，供 Emby / Jellyfin 等媒体库使用。既可作为 Windows 桌面应用（原生窗口 + 系统托盘）直接运行，也可以从源码启动前后端进行开发与调试。

- **本地优先、无登录**：本地直接访问，无 JWT / 权限体系
- **单文件存储**：SQLite 本地数据库，无需 MySQL / Redis
- **前后端一体**：FastAPI 后端 + Vue 3 前端，后端检测到前端构建产物时自动托管页面（含 SPA 回退）
- **桌面化运行**：PyInstaller + Inno Setup 打包的安装包，双击即用，支持系统托盘、开机自启与单实例

> 📖 安装、配置、执行、日志、设置与常见问题，见 [用户手册](manual/用户手册.md)。

## 特性概览

| 模块 | 说明 |
|------|------|
| 今天 | 默认首页：一屏看清生成 / 上传 / 追更三件事、需要处理的事与最近活动 |
| 连接与格式 | 侧栏底部的单页模块：单台 OpenList / AList 服务器（地址、Token、启停），父级目录保存时校验并缓存一级子目录，可手动刷新缓存；视频/字幕格式 |
| STRM 生成 · 任务 | 任务自动绑定唯一服务器；支持「快速添加」（目录树勾选 / 搜索 / 下钻）、行内「执行」与选中态「批量执行」（跳转开始执行并自动加入已选任务）、编辑 / 删除 / 批量删除；生成参数（并发度、限流、SSL 校验、输出目录前缀与根目录）在「连接与格式 · 生成设置」统一维护 |
| STRM 生成 · 开始执行 | 多选任务批量执行、取消；支持执行参数覆盖 |
| STRM 生成 · 运行详情 | WebSocket 实时推送进度与日志，多任务切换查看 |
| STRM 生成 · 运行记录 | 先按任务概览（执行次数 / 最近执行 / 累计视频 / 失败统计），再进入该任务的执行记录；日志抽屉含输出目录完整路径、日志回放与打开日志文件夹 |
| 云盘上传 | 上传目标为 OpenList（`fs/put`）：上传任务（先选远端目录、再选本地目录，任务名称由远端目录按 STRM 命名规则自动生成，服务器为全局唯一，本地子目录结构原样保留）、命名规则（`SxxExx` 模板预览）、开始执行（冲突策略 / 并发 / 重试 / 试运行）、运行详情、运行记录（文件明细 / 相对目录与远端路径 / 打开日志文件夹 / 重跑） |
| 云盘上传 · 执行 | 六阶段流水线（扫描 → 过滤 → 重命名 → 预上传清单 → 重复检查 → 上传）；同目录字幕（`srt`/`ass`/`ssa`/`vtt` 等）按主干前缀或同集数配对后随视频一起上传并保留语言标记；同名冲突支持跳过 / 覆盖 / 追加后缀，进度与日志经 WebSocket 实时推送 |
| 自动追更 | 任务名称直接沿用绑定的 STRM 任务名称；把「上传任务」与「STRM 任务」串联为轮询链路——本地新增 → 上传到 OpenList → 预热目标目录缓存 → 触发 STRM 生成；含任务配置、开始执行、运行详情与运行记录 |
| 本地改名 | 独立的本地文件批量重命名模块（不需要服务器）：扫描剧集文件夹 → 识别集数 / 季数 / 语言标记并预览 `SxxExx` 目标名 → 勾选批量改名；支持一级 / 二级目录结构、`S00` / `Special` / `OVA` / `OAD` 等特别篇目录按 `S00Exx` 命名、按集数拆分季并移动文件、从头编号、冲突跳过 / 自动编号 / 覆盖、`.5` 特殊集手动确认与操作日志 |
| 桌面版 | 原生 WebView2 窗口、系统托盘常驻、开机自启、启动/关闭最小化到托盘、单实例唤起 |
| 界面交互 | 单列手风琴侧栏（「今天」「本地改名」为一级入口）+ 56px 顶栏运行胶囊；行式任务列表与批量操作；全站搜索框统一为「输入框 + 右侧放大镜」；日志终端自动跟随、右键复制；`Ctrl + K` 命令面板搜索页面（兼容旧名称） |
| 界面主题 | 鸿蒙 PC 风格设计令牌（品牌蓝 + 浅灰底 + 白卡片）；浅色 / 深色 / 跟随系统一键切换，本地记忆、首屏无闪烁 |

> 各功能的操作步骤与说明统一见 [用户手册](manual/用户手册.md)，此处不再重复。

## 快速开始

### 方式一：Windows 安装包（推荐）

适合只想使用、不搭建开发环境的情况：无需安装 Python / Node。

1. 获取 `up-video-strm-<版本>-win-x64-setup.exe`（使用 [构建与打包](#构建与打包) 自行产出）。
2. 双击安装包，按向导完成安装（按当前用户安装，**免管理员权限**；安装目录为 `%LOCALAPPDATA%\Programs\up-video-strm`）。
3. 从开始菜单或桌面快捷方式启动，直接弹出应用窗口，**不经过浏览器、没有控制台窗口**。

- 系统要求：Windows 10 / 11 x64；应用窗口依赖 Microsoft Edge WebView2 运行时（Windows 10/11 通常自带，缺失时安装程序与启动都会给出提示）。
- 内置后端默认监听 `127.0.0.1:18765`（正式版/测试版一致，避开 `8000`/`8080` 等常用端口），端口占用时自动向后顺延，窗口地址始终使用实际端口。
- 运行数据统一存放在 `%LOCALAPPDATA%\up-video-strm`，卸载不会删除，重装沿用。
- 详细说明：[安装与启动](manual/用户手册.md#31-安装启动与托盘)、[桌面设置](manual/用户手册.md#312-设置与主题)。

### 方式二：源码运行

适合开发与调试，需要 Python 与 Node.js。

环境要求：

- Python >= 3.11
- Node.js >= 18 + npm（或 pnpm）

后端：

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt

python run.py                     # 默认 http://127.0.0.1:8000
```

- API 文档：`http://127.0.0.1:8000/docs`；健康检查：`GET /api/health`
- 首次启动会自动创建 SQLite 数据库 `backend/data/up_video_strm.db` 并写入默认全局配置，无需手动迁移
- 配置项见 `backend/.env.example`（SQLite 路径 / 日志目录 / CORS）；`DEBUG=true` 开启热重载
- 默认端口 `8000`，被占用时自动顺延到 `8001`、`8002`…，启动日志会打印实际地址

前端：

```bash
cd frontend
npm install                       # 或 pnpm install
npm run dev                       # 开发服务器 :5173，/api 代理到 http://127.0.0.1:8000（含 WebSocket）
```

生产构建与托管：

```bash
npm run build                     # vue-tsc 类型检查 + vite build，产出 frontend/dist/
npm run preview                   # 本地预览构建产物
```

前端 API 基址由 `VITE_API_BASE_URL` 控制（默认 `/api`）。后端检测到 `backend/frontend/dist` 存在时会自动托管前端页面（含 SPA 回退）；单独部署前端时需自行反代或同源部署。

> 源码运行时后端默认是控制台服务模式；若后端端口被占用自动顺延，需同步调整 `frontend/vite.config.ts` 中 `/api` 代理目标，避免页面请求打到错误端口。

## 文档导航

| 文档 | 内容 |
|------|------|
| [manual/用户手册.md](manual/用户手册.md) | 使用者视角：功能概述、业务流程、各页面操作步骤、常见场景、注意事项与常见问题 |
| [docs/module-workflows.md](docs/module-workflows.md) | 各模块任务流程详解：STRM 生成、云盘上传（含字幕）、自动追更、本地改名、连接与格式 / 今天页，以及执行闸门、状态与错误码、日志与 WebSocket 等横切能力 |
| [docs/rules/project.md](docs/rules/project.md) | 工程总览：定位、技术栈、端口、运行方式、打包发布、冻结运行差异 |
| [docs/rules/backend.md](docs/rules/backend.md) | 后端目录结构、业务模块、数据层、关键流程、环境变量、冻结运行 |
| [docs/rules/frontend.md](docs/rules/frontend.md) | 前端技术栈、目录结构、页面组件、接口与状态 |
| [docs/rules/pitfalls.md](docs/rules/pitfalls.md) | 踩坑记录：已真实发生的环境/工具坑（现象、根因、正确做法、自检命令），防同类问题复发 |
| [CHANGELOG.md](CHANGELOG.md) | 版本演进记录：各版本的级别、变更要点与版本判定依据 |
| [docs/pending-design-and-plans/v4.3.0-upload-module-plan.md](docs/pending-design-and-plans/v4.3.0-upload-module-plan.md) | 上传管理模块设计计划：信息架构、数据模型、执行流水线、123 云盘对接与测试约束 |
| [docs/pending-design-and-plans/v4.13.0-automation-module-plan.md](docs/pending-design-and-plans/v4.13.0-automation-module-plan.md) | 自动化任务模块设计计划：四模块平级、B→OpenList 校验→A 链路、等待机制与触发来源 |
| [docs/prototype/linear-ui-refactor.html](docs/prototype/linear-ui-refactor.html) | 当前界面原型的唯一依据（鸿蒙 PC 方向）：设计令牌、壳层、8 个页面的结构 / 间距 / 颜色 / 组件状态；v5.2.0 前端按此实现 |
| [docs/pending-design-and-plans/v4.19.1-ui-next-fix-plan.md](docs/pending-design-and-plans/v4.19.1-ui-next-fix-plan.md) | 新版 UI 落地问题修复方案（v4.19.0 复盘）：深色对比度、导航交互、页面标题、参数卡裁切、浅色卡片去白化等 9 项与全站样式复查 |
| [docs/pending-design-and-plans/v4.9.0-ui-review-round2.md](docs/pending-design-and-plans/v4.9.0-ui-review-round2.md) | 第二轮 UI 评审与修复方案（v4.9.0–4.9.1 已实施）：全局错误治理、运行状态聚合、列表筛选与布局一致性（历史记录） |
| [docs/pending-design-and-plans/v4.19.5-frontend-reuse-plan.md](docs/pending-design-and-plans/v4.19.5-frontend-reuse-plan.md) | 前端复用重构方案（方案，待批准）：只抽纯函数与 headless composable，禁止中间商组件；含重复点实测、判据、验收与「明确不做」清单 |
| [docs/pending-design-and-plans/v4.19.6-pending-items.md](docs/pending-design-and-plans/v4.19.6-pending-items.md) | 待定事项：已形成结论但未批准实施的改动计划与待确认取舍（当前：日志组件与日志管线抽取） |
| [docs/pending-design-and-plans/v5.0.0-openlist-upload-plan.md](docs/pending-design-and-plans/v5.0.0-openlist-upload-plan.md) | 上传目标迁移方案（5.0.0，已实施）：123 云盘直传 → OpenList `fs/put`、目录结构保留上传、自动追更改「预热目录 + 触发 A」 |
| [docs/pending-design-and-plans/v5.0.0-progress-2026-12-11.md](docs/pending-design-and-plans/v5.0.0-progress-2026-12-11.md) | v5.0.0 实施进度记录：已完成 commit、暂停点、待改文件与风险清单 |
| [docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md](docs/pending-design-and-plans/v2.1.0-ui-redesign-plan.md) | 早期界面重构方案（v2.1.0 已实施）：布局、导航、日志与响应式基线（历史记录） |
| [AGENTS.md](AGENTS.md) | 开发规范与交付前检查清单 |
| [LICENSE](LICENSE) | MIT 许可证 |

## 项目结构

```text
up-video-strm/
├── backend/                    # FastAPI 后端（SQLite）
│   ├── app/
│   │   ├── main.py             # 应用入口（路由挂载、前端托管、健康检查）
│   │   ├── desktop.py          # 原生窗口外壳（pywebview + WebView2）
│   │   ├── api/                # openlist / uploader / automation / renamer 业务路由、desktop 桌面设置路由
│   │   ├── business/           # openlist（STRM 生成）、uploader（云盘上传）、automation（自动追更）、renamer（本地改名）与执行启动闸门
│   │   ├── core/               # settings / database / models / paths / desktop_prefs
│   │   ├── utils/              # 响应封装与工具
│   │   └── websocket/          # 实时日志连接管理
│   ├── tests/                  # 冒烟测试（unittest，本地，不纳入版本管理）
│   ├── frontend/dist/          # 前端构建产物（由 build.ps1 自动同步生成）
│   ├── requirements.txt / requirements-dev.txt
│   ├── pytest.ini
│   ├── run.py                  # 启动入口（源码 / 冻结运行通用）
│   └── .env.example
├── frontend/                   # Vue 3 + Vite + Element Plus 前端
│   └── src/                    # views / components / stores / api / types / utils / styles
├── packaging/                  # Windows 打包：up-video-strm.spec / build.ps1 / installer.iss / bump_version.py
├── docs/                       # 工程规则（rules/）、模块任务流程（module-workflows.md）与待开发设计 / 计划（pending-design-and-plans/）
├── manual/                     # 用户手册与界面截图
├── CHANGELOG.md                # 版本记录
├── AGENTS.md
├── LICENSE
└── README.md
```

## 构建与打包

Windows 安装包由 [packaging/build.ps1](packaging/build.ps1) 一键构建；测试版由 [packaging/build-test.ps1](packaging/build-test.ps1) 构建（内部以 `-Profile test` 复用同一脚本）。

构建机要求：Windows x64 + Node.js >= 18 + Python **3.12**（项目锁定 `pydantic==2.6.0`，其 `pydantic-core` 无 3.13 预编译轮子），并安装 Inno Setup 6（缺失时脚本会停在中间目录并给出提示）。

首次准备 Python 打包环境：

```bash
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r ..\packaging\requirements-build.txt
```

一键构建：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

脚本依次执行：`npm run build` → 同步前端产物到 `backend/frontend/dist` → PyInstaller（onedir，[packaging/up-video-strm.spec](packaging/up-video-strm.spec)）→ Inno Setup 生成安装包（[packaging/installer.iss](packaging/installer.iss)）→ 清理中间目录。

常用参数：

| 参数 | 作用 |
|------|------|
| `-Profile prod\|test` | 构建正式版 / 测试版，默认 `prod`；测试版隔离数据与安装，可并存 |
| `-SkipFrontend` | 复用已有前端产物，跳过 `npm run build` |
| `-SkipInstaller` | 只构建 onedir 中间目录，不生成安装包（调试用） |
| `-KeepStage` | 保留 `dist/<应用名>/` 中间目录（正式版 `up-video-strm`，测试版 `up-video-strm-test`） |
| `-Dev` | 只构建 onedir 并保留，直接运行 `dist\up-video-strm\up-video-strm.exe`（正式版）或 `dist\up-video-strm-test\up-video-strm-test.exe`（测试版） |
| `-Python <path>` | 指定打包用 Python；默认取 `backend\.venv\Scripts\python.exe`，其次 PATH 上的 `python` |

产物：

| 路径 | 说明 |
|------|------|
| `dist/up-video-strm-<版本>-win-x64-setup.exe` | 正式包（标识：正式）：按当前用户安装、免管理员、含开始菜单/桌面快捷方式与可选开机自启（数据目录卸载保留） |
| `dist/up-video-strm-test-<版本>-win-x64-setup.exe` | 测试包（标识：测试）：独立名称/安装目录/数据目录/自启动项/单实例，可与正式包同时安装运行 |
| `dist/up-video-strm/` | 正式版 PyInstaller onedir 中间目录（供 Inno Setup 收集文件，编译完成后自动删除；`-KeepStage` 可保留） |
| `dist/up-video-strm-test/` | 测试版 PyInstaller onedir 中间目录（同上，自动删除；`-KeepStage` 可保留） |

> **版本类别 ≠ 安装包标识**：只有发布标签 `v<版本>` 对应的版本才算「正式版本」，本地 `build.ps1` 打出的包虽标识为「正式」但属「非正式版本」；安装包标识只有「测试 / 正式」两类并附版本号。细则见 [docs/rules/project.md](docs/rules/project.md#版本类别与安装包标识)。

### 测试版（数据与正式版隔离）

测试版用于验证新功能而不影响正式使用：exe 名（`up-video-strm-test.exe`）、安装目录（`%LOCALAPPDATA%\Programs\up-video-strm-test`）、数据目录（`%LOCALAPPDATA%\up-video-strm-test`）、快捷方式、自启动项、单实例互斥体均与正式版区分，可同时安装、同时运行。版本号与正式版相同，产物名带 `-test`。

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build-test.ps1
```

构建时会把 `build_profile.json` 标记烘焙进应用资源目录，冻结运行时据此选择隔离数据目录，无需额外配置；源码运行不受影响。

版本号与打包约定：

- 唯一版本源是 `backend/app/version.py` 的 `__version__`；请通过 `packaging/bump_version.py` 修改（同步 `frontend/package.json`、`frontend/package-lock.json` 与 `packaging/version_info.txt`）。
- 打包前 `build.ps1` 会校验上述几处版本号一致，不一致直接失败。
- 正式版安装包使用固定 AppId，属于同一产品的升级；升级时先卸载旧版本（数据目录保留）再安装新版本。测试版使用独立 AppId 与名称，可与正式版并存。
- 若双击安装包提示「应用程序控制策略已阻止此文件」，说明系统启用了 Smart App Control / WDAC：开发期可用 `-Dev` 构建后直接运行 `dist\up-video-strm\up-video-strm.exe`；正式分发需要代码签名，或在系统设置中关闭 Smart App Control（关闭后需重装系统才能重新开启）。

### 发布（GitHub Actions）

推送 `v*` 标签时由 GitHub Actions 自动构建正式版安装包并发布到 GitHub Release；**分支 push 与 PR 不会触发**。

```bash
# 1) 先 bump 版本并提交（版本号必须与标签一致，流水线会校验）
backend/.venv/Scripts/python.exe packaging/bump_version.py minor
git add -A && git commit -m "chore: 发布 v<版本>"
# 2) 打并推送匹配的标签（推送标签即发布）
git tag v<版本>
git push origin v<版本>
```

流水线（[.github/workflows/release.yml](.github/workflows/release.yml)）依次：校验标签与版本一致 → 安装 Node/Python/Inno Setup → `npm ci` 与 Python 打包依赖 → 构建安装包 → 上传 artifact → 创建 Release 并附加 `up-video-strm-<版本>-win-x64-setup.exe`。仓库需启用 Actions；标签与版本不一致时流水线直接失败。

## 测试

后端测试使用标准库 `unittest`（无额外测试依赖）：

```bash
cd backend
python -m unittest discover -s tests -v
```

测试文件位于 `backend/tests/`，不纳入版本管理；提交前必须全部通过。

## 许可证

本项目采用 [MIT License](LICENSE)，可自由使用、修改与分发（含商用），需保留版权声明。
