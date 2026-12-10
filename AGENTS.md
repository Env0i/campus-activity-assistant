# AGENTS.md

本文件对本仓库内的所有 AI agent（Codex、Claude 和其他）以及人同时生效。Claude 另外还读 `CLAUDE.md`，那里只放 Claude 专用的补充。

## 这是什么

校园活动推送工具，服务目标学校的专升本学生端：把「今天要参加的」和「即将开放报名的」活动整理成卡片推到飞书，并能在报名开放的时刻自动提交。两个版本共用同一套接口知识与报名时序，但**不共享运行环境**：

| 目录 | 是什么 | 跑在哪 |
|---|---|---|
| `local/` | 本机图形界面（pywebview），多活动报名计划 | Windows，用户自己的电脑 |
| `server/` | 定时推送、群 @ 查询、私聊预报名、无人值守重登 | Linux + systemd + cron |
| `contracts/` | 学校接口的脱敏样例 | — |
| `docs/` | 架构、运维、登录、自动报名、飞书、配置，是工程真源 | — |
| `design/` | 决策记录（篇数见 `design/decisions/README.md`）、规格、流程、新工作台原型 | — |
| `site/` | 落地页源码，经 `tools/site/build_site.py` 组装、Actions 发布到 GitHub Pages | GitHub Pages |
| `tools/` | 发版、QA 和代码结构检查脚本 | — |

**当前阶段**：项目目前处于内测阶段，尚未对外正式推广，当前仅用于开发者自测与小部分目标用户使用。

## 硬边界

- **只服务本人账号**：不做多账号，不批量占位，不代他人报名。任何改动都不得越过这条。
- 除非任务明确要求，不引入新依赖。
- 除非任务明确要求，不改数据模型、登录态机制和学校接口契约。
- 只能提交用户已经明确指定的活动，或用户事先开启并设好条件的自动加入规则选中的活动；规则选中的每一场在提交前都要通知用户并留出撤销时间；不能无差别提交。

## 共享工作区与授权

当前工作区是共享目录下的 `share/code/campus-activity-assistant`，同一时间可能有别的协作者或 agent 在改同一份文件。

- **开工前后**：开工前跑 `git log --oneline -5` 和 `git status --short`，收工后再跑一次 `git status --short`。发现不是自己改的文件，不回滚、不清理、不覆盖，只在报告里列出文件名。
- **暂存**：只 `git add` 自己动过的文件，不用 `git add -A`。
- **要先授权的 Git 操作**：
  - 授权来自用户，或者来自 `/plan-execute` 计划里的明确要求。
  - 需要授权的操作有：commit、push（包括 `--force` 和 `--force-with-lease`）、rebase、amend、reset、clean、gc、filter-repo、merge、cherry-pick、大范围回滚，以及删除分支、tag、stash 或其他 refs。
- **永远不跑**：`git reset --hard`、`git checkout --`、`git clean -xdf`、`git gc --prune=now`、`git filter-repo`。这些命令会丢掉别人还没提交的工作，或者改写共享的对象库。
- **构建、测试和外部网络**：没有用户授权、计划里也没要求时，不跑构建和测试，也不做真实的外部网络操作。
- **多步骤任务**：先按 Plan Protocol 2.3.0 写计划；计划放 `.claude/plans/`、结果放 `.claude/results/`（`.claude/` 已 gitignore），开工用 `plan_run.py start`（门禁、基线、守卫一条命令）。子命令、门禁依赖与脚本位置见 `docs/DEVELOPMENT.md`「计划协议」。
- **需求有歧义时**：只在有歧义时才问。能自己判断的，把判断写进提交正文的「放弃了什么」。
- **收工**：提醒提交端净化 `.claude/`（对共享工作区可见），PowerShell 7 下是 `pwsh -NoProfile -File <bridge 目录>/scrub-share.ps1 -Repo <当前项目路径>`；PowerShell 5.1 的加载器写法、`-Repo` 省略规则与 `git bundle` 交接见 `docs/DEVELOPMENT.md`「收工净化」。
- **报告**：完成后只报告五件事：
  1. 改了什么
  2. 验证了什么
  3. 还有什么没验证
  4. 有没有 plan_amendments
  5. 是否需要用户授权 push

## 安全与敏感信息

- **硬拦截**：`.claude/settings.json` 的 `permissions.deny` 拦了 6 条 git 命令（`reset --hard`、`checkout --`、`clean -xd`、`clean -xdf`、`gc --prune=now`、`filter-repo`）和 8 条敏感路径（`local/data/`、`server/data/`、两个 `config.json`、`.env`、`_site_build.py`、`local/bin/`）。
  - 被拒不是故障，是规则生效；**不要换写法绕过**（例如改用 Bash 读 `local/data/`）。
  - 它只覆盖 Read 工具，挡不住所有路径，所以下面这些才是唯一准绳。
- **不读、不建、不复制、不提交**：
  - `local/data/`、`server/data/`
  - `local/config.json`、`server/config.json`
  - `.env`、会话、cookie、storage state、token、凭据、私钥
- **不入库**：`dist/` 和 `reports/` 是构建和运行产物。
- **不要动 Git 共享配置**：`.git/config` 和 `.git/hooks` 由同一台机器上的几个工作区共用。
- **真实站点地址**：只从环境变量 `SCHOOL_ORIGIN` 读；没有这个变量就用占位地址，不把真实地址写进仓库。
- **不写进代码、文档、计划、结果、日志、提交信息的内容**：
  - 账号、密码、验证码、token，以及登录文件的内容
  - 学号、真实姓名、邮箱、学校名称
  - 主机路径

## 开工前读什么

- **决策记录**：先读 `design/decisions/` 里和本次改动相关的那篇，索引见那里的 README；已拍板的规则不重新设计，发现过时或有错就提出修订，不绕过。
- **冲突时**：`docs/` 和 `design/` 冲突时，以 `docs/` 的契约和代码为准，再回 `design/` 改记录。
- **界面原型**：界面工作以 `design/prototype/workbench-2026-11/` 为 1:1 基准（决策 014），打开方式见该目录 README；正式窗口是 WebView2，断行以 Edge 为准。

## 命令

以下命令都在仓库根执行。本机测试环境是 Python 3.12（Windows 上是 `py -3.12`），README 写的最低版本是 3.10。

推送到远端后，持续集成会自动跑下面全部测试与检查（.github/workflows/ci.yml），含 `tools/release/tests`。

**提交钩子**：clone 或换机器后先跑一次 `git config core.hooksPath .githooks`，否则 `.githooks/` 里的检查不会触发，而且不报错。钩子可被 `--no-verify` 跳过，CI 才是最后一道关。

```bash
# 本机版全量；仓库在共享盘上，要跑几分钟
python -m unittest discover -s local/tests -p "test_*.py" -v
# 单个文件；加 -k 按用例名片段过滤
python -m unittest discover -s local/tests -p "test_signup_plan.py" -v
python -m unittest discover -s local/tests -p "test_signup_plan.py" -k <用例名片段> -v

# 服务器版：单独一类，不能冒充本机版验收
python -m pytest server/tests
python -m pytest server/tests/test_watchlist_safety.py -k <用例名片段>

# 发版审计：打包、依赖锁、安装脚本与发版产物检查；CI 每次推送也跑一遍
python -m pytest tools/release/tests -q

# Node 离线测试：不连网，不读真实配置
node server/bot/test_bot_runtime.js
node server/bot/test_handled_messages.js
node server/deploy/login/test_atomic_json.js

# 语法检查；前端脚本拆成了多个文件（含 features 两层目录），要逐个 node --check
python -m compileall local server
ls local/ui/*.js local/ui/*/*.js local/ui/*/*/*.js | xargs -n 1 node --check

# 依赖安装（持续集成同款）：本机版基础依赖、两个高级功能依赖、服务器版依赖、pytest
python -m pip install -r local/requirements.txt
python -m pip install -r local/requirements-advanced-ocr.txt
python -m pip install -r local/requirements-advanced-phone.txt
python -m pip install -r server/requirements.txt
python -m pip install pytest

# 代码结构：大小名单只读比对；名单只许变短
python tools/code_shape/check.py
# 开发依赖（ruff、mypy），不进安装包
python -m pip install -r requirements-dev.txt
# 只查不改的静态检查
ruff check local server tools
# 静态类型检查（配置见 pyproject.toml）
python -m mypy

# 不登录，用假活动跑界面
python local/app.py --demo
```

落地页与发版命令（`--prepare`、`--publish`、`--fetch-base`、`rehearse_upgrade`）见 `docs/DEVELOPMENT.md`「发版与落地页命令」。`--publish` 是对外发布，必须用户授权；拉取增量基线需联网，执行前须用户授权。

## 测试注意

- **重构与测试体积硬约束（防止测试膨胀）**：
  - **冻结测试文件总数**：`local/tests/` 下核心测试文件已按业务域收敛为 **39 个**。除新增顶层独立业务域外，**禁止新建任何 `test_*.py` 文件**；新用例必须写入对应业务域的既有测试文件中。
  - **只守两头，不守中间接线**：优先编写 `local/domain/` 纯函数表驱动单测（零 Mock、零线程、零 I/O）与最外层前后端返回结构契约。**禁止编写**锁定内部方法调用链、私有属性名、monkeypatch 路径（如 `test_api_patch_targets`）或模块接线关系的过渡守卫测试。
  - **拆分 `app.Api` 的标准动作**：先把复杂状态判断抽成 `domain/` 纯函数并单测，再让 `Api` 对应方法改成 3 行以内的薄转发壳（委托给 `application/` 服务）；不要靠重复实例化整个 `Api` 加重度 `unittest.mock` 来测三层逻辑。
  - **发版与构建审计分离**：打包、依赖锁、安装脚本与发版产物检查统一放在 `tools/release/tests/`，不混入日常 `local/tests`。
- **不联网**：所有测试都替换掉了学校请求。部分用例按 `local.xxx` 导入，所以要从仓库根运行。
- **创建 `app.Api`**：新用例必须经过 `local/tests/fixtures/api_threads.py` 的 `stop_auto_relogin_on_cleanup`。原因是 `Api` 一构造就会启动自动重登线程；不收掉的话，全量会越跑越慢，计时类用例会变红。
- **时间**：
  - 学校时间字段按学校时区造（`time_contract.SCHOOL_TZ`）。
  - 业务时钟用 `FakeBusinessClock` 或 `configure_time_source` 注入，不读本机墙钟。
  - 不这样做，换个时区跑就会错位。
- **界面测试**：契约测试（按加载序拼接脚本后做文本断言）与 node 沙箱行为测试并存，两种要一起看；拼接清单、ESM 过渡期的拼接规则、沙箱口径与新测试文件的写法见 `docs/DEVELOPMENT.md`「测试细则」。
- **脚本式的 server 测试**：`server/tests/` 里有三个脚本没有 `test_` 函数，pytest 收集不到；其中 `test_dedup.py` 会临时改写 `server/data/state.json`，不要跑；三个脚本的名单见 `docs/DEVELOPMENT.md`「测试细则」。
- **临时目录**：一律放在 `tempfile.gettempdir()` 下面；server 测试也可以用环境变量 `CAMPUS_TEST_ROOT` 指定。
  - `<tmp>` 只是文档里的占位符，不是路径。夹具里出现 `<tmp>` 字面量就是缺陷，改成 `tempfile.gettempdir()` 不算「改测试路径凑绿」（用户 2026-11-06 定）。
- **不为变绿改测试**：除上面这种情况外，不改断言、不加 skip、不改测试路径。因为环境原因跳过或报错的用例（例如没装 webview），如实写进报告。

## 学校的固定事实

- 目标学校能报名的活动类型只有四类：思想成长、实践学习、就业创业、宿舍文化。顺序固定，常驻在 `local/ui/features/list/state-types.js` 的 `SCHOOL_ACTIVITY_TYPES`；服务器机器人 `server/bot/bot.js` 的 `TYPE_WORDS` 同步这一份。
- 学校数据里出现的新类型照显，缺类型算「其他」。
- 以后用户给出的学校固定事实都记在这一节。改依赖它的功能之前先回来核对，不要凭「代码里不该写死」自己改回泛化。

## 架构

细节以 `docs/ARCHITECTURE.md` 为准，这里只列必须记住的：

- `local/`（Windows 图形界面）和 `server/`（Linux cron、systemd、飞书机器人）不共享运行时代码，两边各有一份 `site_target.py` 与学校请求代码；改学校接口契约时两边都要查。
- 本机版是界面进程加一次性 worker 进程：要联网的事不在界面进程做，worker 的输出就是协议（往 `grab.py` 加打印前先查清谁在解析）。
- 依赖只能向下：`domain/` ← `application/` ← `infrastructure/`，由 `app.py` 注入，`test_layer_boundaries` 守着；`app.py` 保留的旧模块级再导出不要删（测试按 `app.X` 打补丁）。
- 业务时刻一律走 `business_clock`，不读也不改系统时间；时钟不可用不能开始报名。
- 前端没有打包器，`index.html` 的加载顺序就是依赖关系。
- 服务器版去重用两份状态，互不覆盖；机器人只有 `BOT_ROLE=combined` 一个角色，群里只读、owner 私聊才动手。
- 版本号真源是根目录的 `VERSION`。

## 代码结构规则

这些规则由 `local/tests/architecture/` 下的 `test_code_shape.py`、`test_layer_boundaries.py`、`test_ui_layers.py` 守着，量法、名单和命令的细节见 `tools/code_shape/README.md`。

- **大小**：
  - 新文件不超过 500 行，新函数不超过 60 行。
  - 存量超限的记在 `tools/code_shape/baseline.json`，只许变短，变长就红；超过 800 行的文件与超过 100 行的函数在名单里带一句理由。
  - 测试文件不限行数，单个测试函数（`test_` 开头）不超过 60 行。
  - 一个类里在三个及以上方法中赋值的实例属性不超过 5 个。
- **后端分层**：
  - `domain` 只 import 标准库和 domain；`application` 只 import 标准库、domain、application；这两层不 import 第三方包。
  - `infrastructure` 可以 import 标准库、第三方包、domain、infrastructure。
  - 三层都不 import `local/` 根目录下的模块，依赖由 `app.py` 注入。
- **前端分层**：`state/` 不引用 `views/`、`controllers/`、`app.js` 里定义的名字；`views/` 不引用 `controllers/`、`app.js` 里定义的名字，不发桥接请求。迁成模块的文件按文件名认层（状态层、视图层、编排层、公共层），层规则、十个功能目录与白名单细则见 `docs/DEVELOPMENT.md`「前端模块分层细则」。
- **名单只减不增**：
  - 不往 `baseline.json`、分层白名单、`ruff.toml` 的 `per-file-ignores` 里加项，确实需要时先问用户。
  - 消掉前端白名单的一项只有两种做法——把定义搬到正确的层，或者改成状态变了由视图订阅重画；不能把上层函数当参数或回调塞进下层。
  - 每发一版跑一次 `python tools/code_shape/check.py --tighten` 收紧记录值。
- **ruff**：只查不改，不用 `ruff format`，不用自动修复，不为消告警改存量代码。

## 提交规范

提交本身要先授权，见「共享工作区与授权」。

首行写 `type(scope): 结果`，`type` 用下面之一：

- `feat` 新功能 · `fix` 修缺陷 · `refactor` 改结构不改行为 · `perf` 性能
- `test` 测试 · `docs` 文档 · `build` 构建与依赖 · `ci` 流水线 · `chore` 杂项
- `deploy` 发版（本仓库自定义）

按改动性质选，不要一律用 `chore`：搬模块、抽服务、改状态机是 `refactor`；`chore` 只留给不影响源码行为的杂项，比如改 `.gitignore`、升依赖、动工具配置。

正文只写 diff 里看不出的三件事，按这个顺序：

1. 改了什么，为什么改（根因）
2. **放弃了什么**，以及为什么放弃
3. **什么条件下会再坏**

**破坏性变更**：改了对外接口、数据格式或调用约定时，`type` 后加 `!`（如 `refactor(api)!: …`），并在正文最后一行写 `BREAKING CHANGE: <受影响的东西>`。没有就不写。

尾注固定两行，**中间不留空行**。空行会让 `Agent:` 掉出 trailer 区，`git log --format=%(trailers)` 和 GitHub 都取不到：

```
Agent: <模型名>
Co-Authored-By: <模型名> <邮箱>
```

**要短**：

- 首行冒号后不超过 25 个字，只写结果。
- 正文每段一两句，不用列表；不算尾注，全文不超过 200 字。
- 不复述 diff 里看得到的东西，比如改了哪些文件、加了哪些用例、搬了哪些章节。
- 写不短，多半是一次提交做了几件事，应该拆开提交。

## 文档与记录规范

### 不记录会被清理的路径

`<tmp>` 每周清理一次，写进文档的引用必然失效，等于留了一条死链。

- 不在文档、注释、CHANGELOG、决策记录里写 `<tmp>/...`，也不写任何临时目录下的具体文件路径。
- 记录验证过程时，写**日期、结论和复现命令**，不写「报告在哪个文件夹」。
- 每次验证在 `design/evidence/<YYYY-MM-DD>/` 下写一份结论台账（Markdown：日期、结论、复现命令、没覆盖到的项）；不再为一个批次建子目录堆原始输出、导出副本或截图清单。复现脚本只在一条命令写不下时才入库，和台账放同一层；截图图片（`*.png` / `*.jpg` / `*.webp`）仍被 `.gitignore` 忽略、只留本地。
- 临时目录只出现在「怎么跑」的命令里，用 `%TEMP%`（Windows）或 `tempfile.gettempdir()`，**不写死盘符**。

理由不只是链接会失效。agent 会照着文档里的路径去读，读不到就自己编一个解释，再基于错误的前提改代码。

### 不写本机绝对路径

禁止写 `C:/Users/<用户名>/...`、`D:/Env/...` 这类只在某一台机器上成立的路径，改用 `~`、`%LOCALAPPDATA%` 或 `<占位符>`。

### 旧记录不追改

`CHANGELOG.md`、`design/decisions/`、`design/specs/` 里历史上写入的临时路径属于过程记录，不回改，改了就等于伪造记录。这条只约束新增内容。

### `@author` 标注

既有文件沿用原有的 `@author` 标注，不要改；新文件写 `@author Env0i`。

## 参考

- 设计口径：`design/decisions/`，篇数和索引见 `design/decisions/README.md`。改动前先读对应的那篇。
- 数据流与模块职责：`docs/ARCHITECTURE.md`
- 开发与协作细则（计划协议、收工净化、测试细则、前端模块分层、发版与落地页命令）：`docs/DEVELOPMENT.md`
- 版本号真源：`VERSION`
