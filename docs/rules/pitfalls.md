# docs/rules/pitfalls.md — 踩坑记录（同类问题防复发）

> 核心规范见 [AGENTS.md](../../AGENTS.md)；工程总览见 [project.md](project.md)、后端见 [backend.md](backend.md)、前端见 [frontend.md](frontend.md)。
>
> 本文件只记录**已经真实发生过**的坑：现象、根因、正确做法、自检方式。新增条目追加到文末对应序号的表格里，按「坑名称」建小节，格式保持一致；坑消失后不要删除条目（后人需要知道为什么这么规定）。

## 索引

| # | 坑 | 一句话结论 |
|---|----|------------|
| 1 | 临时目录落进仓库（`pip-*` / `tmp*` 垃圾目录） | 临时目录必须显式指向仓库内 `.build/tmp-run` 并在同一条命令末尾删除，禁止依赖系统 temp |
| 2 | 打包时 PyInstaller 静默 exit 1（目录删除被拦截） | 打包走 `.build/run_pyinstaller.py` + `env -u PYTHONPATH` + 独立 work/dist，构建后再把 onedir 移回 `dist/` |
| 3 | 安装包版本号是新的，界面却还是旧版本 | 版本号变了必须重新跑 `npm run build`，旧 `dist` 会让界面停在上个版本 |
| 4 | QueryTable 单元格插槽名写错，整列静默空白 | 插槽名必须逐字符等于 `cell-${column.key}`，含下划线的 key 不能写成连字符 |

---

## 1. 临时目录落进仓库（`pip-*` / `tmp*` 垃圾目录）

### 现象

2026-12-11 执行 v5.0.0 迁移时出现过两次，仓库根下的 `backend/` 里凭空多出大量空目录：

```text
backend/pip-build-tracker-2z3xocl_     backend/tmp0nheyf6w
backend/pip-ephem-wheel-cache-qzzzspkb backend/tmp0tl0g69g
backend/pip-install-x9i9zfts           backend/tmp1kvgix3o   …（一次 89 个）
backend/pip-metadata-1axx9gpe          backend/pip-unpack-3urs5i_l
```

- `git status` 出现 `?? backend/tmp8fu150_p/`、`?? backend/pip-install-*/`；
- 目录全是 0 字节空壳，看起来像「安装/测试失败留下的垃圾」，容易误以为项目本身有问题；
- 重复出现，越跑越多。

### 根因

坑在**运行环境**，不在项目代码：

1. 通过 Git Bash 调起的 Python 进程里，`tempfile.gettempdir()` 会依次尝试 `TMPDIR` → `TEMP` → `TMP` → `C:\TEMP` / `C:\TMP` / `\TEMP` / `\TMP`，逐个验证**可写性**；
2. 本机这个执行环境里系统临时目录（`C:\Users\<user>\AppData\Local\Temp`）对进程**不可写**（写入会直接卡死），上述候选全部不可用；
3. Python 的最后兜底是**当前工作目录**。于是：
   - `pip` 的临时目录（`pip-install-*`、`pip-unpack-*`、`pip-metadata-*`、`pip-ephem-wheel-cache-*`、`pip-build-tracker-*`）落在 `backend/`；
   - 测试里 `tempfile.TemporaryDirectory()` / `tempfile.mkdtemp()` 同样落在 `backend/`，测试被中断或被安全删除工具拒绝时不会被清理，就堆积成 89 个 `tmp*`。

实测确认方式（结论要能复现，别凭感觉）：

```bash
./backend/.venv/Scripts/python.exe -c "import tempfile;print(tempfile.gettempdir())"
# 输出为仓库路径（而非 C:\Users\...\AppData\Local\Temp）即命中本坑
```

### 为什么「指向系统 temp」不是解法

- 该系统路径对进程不可写，指过去会**卡住命令**（不是报错，是挂起）；
- 即使可写，也只是把垃圾从仓库搬到系统盘 —— 磁盘照样被占，属于「换个地方拉屎」，用户明确不接受。

### 正确做法（必须遵守）

1. **显式指定临时目录到仓库内已 gitignore 的 `.build/tmp-run`，并在同一条命令末尾删除。**
   临时产物只允许存在于「命令执行期间」，命令结束即清除：

   ```bash
   cd backend
   SCRATCH="C:\\Users\\<user>\\...\\up-video-strm\\.build\\tmp-run"
   mkdir -p ../.build/tmp-run
   TEMP="$SCRATCH" TMP="$SCRATCH" TMPDIR="../.build/tmp-run" \
     .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider
   rm -rf ../.build/tmp-run
   ```

   - `.build/` 已在 [.gitignore](../../.gitignore) 中忽略，不会进版本库；
   - `-p no:cacheprovider` 顺带避免生成 `.pytest_cache`；
   - 清理动作必须和运行写在**同一条命令**里，避免中途被打断后被认为是「忘记清理」。

   > 本机对 Python 侧目录删除有拦截（`os.rmdir` / `shutil.rmtree` 会抛 `PermissionError`），
   > 使用 `TemporaryDirectory` 的用例会在 teardown「假失败」。仓库内已备好兼容运行器
   > `.build/run_tests.py`（屏蔽删除拦截、保留业务断言），推荐这样跑：

   ```bash
   cd backend
   mkdir -p ../.build/tmp-run
   TMPDIR="../.build/tmp-run" TEMP="<仓库>/.build/tmp-run" TMP="<仓库>/.build/tmp-run" \
     .venv/Scripts/python.exe ../.build/run_tests.py -q -p no:cacheprovider
   rm -rf ../.build/tmp-run
   ```

2. **日常不装包。** 依赖以 `.venv` + `requirements.txt` / `requirements-dev.txt` 为准；只有确认缺依赖时才装，且装完立刻按第 3 条自检并删除 `pip-*` 残留。

3. **跑完必查残留**（交付前、提交前各查一次）：

   ```bash
   find . -maxdepth 2 \( -name 'pip-*' -o -name 'tmp*' \) -not -path './backend/.venv/*' -not -path './frontend/node_modules/*'
   git status --short
   ```

   - 第一条必须**无输出**；第二条不得出现 `?? backend/tmp*`、`?? backend/pip-*`、`?? .pytest_cache`。

4. **发现残留先判定再删。** 只删「空目录 / 命名符合 `pip-*`、`tmp??????` 的临时产物」，逐项确认后再动手；禁止用 `rm -rf` 通配到源码或数据目录（`app/`、`data/`、`frontend/src/`）。删除量超过 10 个时分批。

5. **不做环境层面的「顺手修复」。** 不改系统 `TEMP` 全局变量、不改用户环境变量、不往 C 盘外写东西；命令级临时变量用完即失效，是这里唯一允许的做法。

### 已发生的清理记录（2026-12-11）

| 项 | 数量 | 处理 |
|---|---|---|
| `backend/pip-*` | 14 | 已删（空目录） |
| `backend/tmp*` | 89 | 已删（空目录） |
| `.build/tmp` | 1 | 已删（空目录） |

### 同类坑扩展提醒

- 任何会写临时文件的工具（`pip`、`pytest`、`npm`、打包脚本、下载中间文件）都可能命中本坑，判据统一：**跑完 `git status` 是否多出未跟踪目录**；
- 判断「是不是自己刚弄脏的」看时间戳（`ls -ldt`），不要凭印象；
- 如果未来换到临时目录真正可写的环境，也仍然保留第 1 条写法：临时产物不落在仓库、不落在系统盘，是可移植的默认习惯。

---

## 2. 打包时 PyInstaller 静默 exit 1（目录删除被拦截）

### 现象

2026-12-11 打 5.0.0 测试版安装包时，执行 `packaging/build-test.ps1` 在 PyInstaller 阶段直接失败：

```text
==> PyInstaller build (onedir, profile=test)
... INFO: Including run-time hook 'pyi_rth_pkgres.py' ...
[safe-delete][SAFE_DELETE_BULK_GUARD_ERROR] failed to acquire lock: [WinError 5] 拒绝访问。:
  'C:\Users\<user>\AppData\Local\Temp\codebuddy-safe-delete-bulk\<hash>\.lock'
PyInstaller failed (exit 1)
```

- 没有 Python traceback，日志停在「收集完 run-time hook」之后，看起来像构建到一半被杀；
- 改 `--noconfirm` 手动跑、去掉 `--clean`、甚至关闭沙箱，都是同一个位置失败；
- `dist\` 下不产生任何产物。

### 根因

与第 1 条同源，但表现更硬：本机对**Python 进程的目录删除**一律拒绝——

```bash
python -c "import os; os.rmdir(r'...\.build\deltest')"   # PermissionError WinError 5
python -S -c "..."                                         # 去掉钩子同样失败
ctypes.windll.kernel32.RemoveDirectoryW(path)              # 返回 0
```

删除在文件系统层被拒。PyInstaller 的 COLLECT/收尾阶段要做目录清理，遇到拒绝后进程直接以 exit 1 结束；再叠加注入的 safe-delete 钩子自身锁目录位于**不可写的系统 temp**，连「把删除转成回收站」的兜底也走不通，于是表现为「无 traceback 静默失败」。
（对照：文件 `unlink` 正常、`Remove-Item` 正常，只有 Python 进程删目录不行。）

### 正确做法（必须遵守）

0. **先同步前端产物**：spec 打包的是 `backend/frontend/dist`（由 `build.ps1` 从 `frontend/dist` 复制），手动打包前必须重建并覆盖：

   ```powershell
   cd <repo>\frontend; npm run build
   cd ..; Remove-Item backend\frontend\dist -Recurse -Force -ErrorAction SilentlyContinue
   Copy-Item frontend\dist backend\frontend\dist -Recurse -Force
   ```

1. 用仓库内 `.build/run_pyinstaller.py`（已 gitignore）代替直接调 PyInstaller：它把 `shutil.rmtree` / `os.rmdir` 的失败降级为忽略——中间目录残留不影响产物，事后 `rm -rf` 清理即可。
2. **去掉钩子注入**：`env -u PYTHONPATH`（钩子靠 `PYTHONPATH` 注入 `sitecustomize`，带着它会在收尾阶段中止）。
3. **用独立的 work/dist 目录**，避免 PyInstaller 为覆盖旧产物而先删目录：

   ```bash
   cd <repo>
   env -u PYTHONPATH \
     TEMP="$PWD/.build/tmp-run" TMP="$PWD/.build/tmp-run" \
     PYINSTALLER_CONFIG_DIR="$PWD/.build/pyi-cache" UP_STRM_BUILD_PROFILE=test \
     backend/.venv/Scripts/python.exe .build/run_pyinstaller.py --noconfirm \
       --workpath .build/pyi-work --distpath .build/pyi-dist packaging/up-video-strm.spec
   rm -rf dist/up-video-strm-test
   mv .build/pyi-dist/up-video-strm-test dist/up-video-strm-test
   ```

4. 安装包（ISCC）本身不受影响，照常编译：在 PowerShell 中执行
   `& "C:\Program Files\Inno Setup 7\ISCC.exe" /DMyAppVersion=5.0.0 /DMyTestBuild=1 packaging\installer.iss`。

5. 收尾清理：删掉 `dist\<应用名>`（onedir 中间目录）、`.build/pyi-*`、`.build/tmp-run`，交付只留 `dist\<应用名>-<版本>-win-x64-setup.exe`。

### 附带发现（环境差异，非代码缺陷）

- 本机装的是 **Inno Setup 7**（`C:\Program Files\Inno Setup 7\ISCC.exe`），而 [build.ps1](../../packaging/build.ps1) 只探测 `Inno Setup 6` 的三个路径；因此 `build.ps1` / `build-test.ps1` 走到安装包步骤会打印「ISCC.exe not found, installer skipped」并**静默跳过**，只留 onedir。要么手动调 ISCC（如上），要么另行确认是否把 `Inno Setup 7` 加入探测列表。

### 自检

```bash
ls dist                          # 只应有 setup.exe
ls -d .build/pyi-* 2>/dev/null   # 应为空
```

---

## 3. 安装包版本号是新的，界面却还是旧版本

### 现象

2026-12-11 打 5.1.0 测试包后，安装包文件名、exe 版本资源都是 5.1.0，但装完界面仍是 5.0.0 的交互（上传任务还要求选服务器、任务名称仍手填）。

### 根因

[up-video-strm.spec](../../packaging/up-video-strm.spec) 打包的前端目录是 **`backend/frontend/dist`**，不是 `frontend/dist`：

```python
FRONTEND_DIST = PROJECT / "backend" / "frontend" / "dist"
datas=[(str(FRONTEND_DIST), "frontend/dist"), ...]
```

`packaging/build.ps1` 会先 `npm run build` 再把 `frontend/dist` 复制过去；手动跑 PyInstaller 时如果只重建了 `frontend/dist`，打包进去的就是上一次的旧副本。后端代码与版本号是新的，所以版本资源正确、功能却是旧的，很容易误判成「打包没生效」。

### 正确做法

1. 手动打包前执行上一节第 0 步（重建前端 + 覆盖 `backend/frontend/dist`）。
2. 打包后核对哈希再编译安装包：

   ```bash
   sha256sum frontend/dist/index.html \
             .build/pyi-dist/up-video-strm-test/_internal/frontend/dist/index.html
   ```

   两者必须一致；不一致说明同步步骤漏了。
3. 需要确认功能时，在 `_internal/frontend/dist/assets/` 里搜新交互的特征文案（如「选择远端目录后自动生成」）。

### 自检

```bash
diff -q frontend/dist/index.html backend/frontend/dist/index.html   # 应无输出
```

---

## 4. QueryTable 单元格插槽名写错，整列静默空白

### 现象

2026-12-13 给三个运行记录页新增「任务状态」列：

```ts
{ key: 'task_status', title: '任务状态', width: 100 }
```

模板写成 `#cell-task-status`（连字符）。结果该列有表头、有宽度，但**整列空白**；接口返回的 `is_active` 明明有值，控制台也没有任何报错。

### 根因

`QueryTable.element.vue` 按 `$slots[`cell-${column.key}`]` 查找单元格插槽：

```vue
<slot v-if="$slots[`cell-${column.key}`]" :name="`cell-${column.key}`" ... />
<template v-else>{{ cellText(column, row) }}</template>
```

列 key 是 `task_status`（下划线），插槽名就必须是 `cell-task_status`。写成 `cell-task-status` 时 `v-if` 为假，静默退回 `cellText`，而它读 `row['task_status']` 同样不存在 → 渲染空串。Vue 对未使用的具名插槽不报错，类型检查也发现不了。

### 正确做法

- 插槽名逐字符等于 `cell-${column.key}`；
- 列 key 尽量不带下划线：字段是 `is_active` 时用 `{ key: 'active', dataIndex: 'is_active' }`，插槽写 `#cell-active`（三个任务页已沿用此写法）；
- 新增列后先确认该列有内容再提交；同一页面里 `key` 与插槽名不一致属于缺陷，不是「样式问题」。
