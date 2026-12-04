# Python 类型体系与契约工程化对齐

## 状态

proposed（基于 2026-12-03 只读对标审计报告与红蓝对抗复核形成，承接 [engineering-refactor.md](engineering-refactor.md) 第 5 节「mypy 从 `domain/`、`application/` 和新代码开始」的既定方向，尚未进入代码实现。）

## 目标

让本机版 Python 核心层在**不破坏零构建链、PyInstaller 冻结打包与 Python 3.10 最低兼容**的前提下，补齐距离业界标准工程（PEP 484 / PEP 544 / Cosmic Python）的最后一块系统性短板：

1. **启用静态类型守卫**：结束全仓 `TypedDict` / `Protocol` / `Final` / `Literal` 零命中、`local/domain/` 注解率仅 27% 的现状，用 `mypy` per-module 从纯函数领域层起步并接入钩子与 CI。
2. **收口跨层数据与状态机契约**：为全仓高频 `{ok, error, text}` 返回形状建立单一 `TypedDict` 真源；将四个真实状态机（自动重登 `_phase`、组件安装、计划任务、报名台账）与跨文件错误码收口为 `Final` 常量与 `Literal` 类型，杜绝裸字符串拼写漂移。
3. **随行清扫 P0 工程卫生**：在不干扰主线的前提下，同步补齐双端活动类型同步断言、服务器版学校接口样例回归、桌面/服务端依赖清单口径纠偏与组合根副作用文档。

## 非目标

- **不做全仓一次 strict `mypy`**：静态估算起步约 1800–3100 条报错，只能按 `domain/` → `application/` → 随拆 `Api` 分批推进。
- **不引入运行期第三方依赖**：不引入 Pydantic、DI 框架、Python `logging` 栈或 formatter；全部类型构造物仅用 Python 3.10 标准库 `typing`。
- **不改 `src/` 布局、不迁移 `ruff.toml`**：`local/` 与 `server/` 双端独立且 PyInstaller 与测试契约依赖现路径；`test_code_shape.py` 直接校验 `ruff.toml`，`pyproject.toml` 本次仅承载 `[tool.mypy]`（不写 `[project]` 安装元数据）。
- **不为枚举而枚举**：不在 Python 3.10↔3.12 跨版本路径上用 `(str, Enum)` 替换前端或 worker stdout 消费词（规避 `str(Enum)` / f-string 跨版本序列化陷阱）；跨语言与冻结协议词汇一律使用 `Final` 字符串常量 + `Literal[...]`。
- **不改数据模型、学校接口契约、登录态机制、worker stdout 协议与 39 个核心测试文件冻结规则**。
- **不强行修改 `local/app.py` 兼容壳**：`app.py` 当前 baseline 仅余 2 行，其 90 处 `-> dict` 注解与既有「步骤 2 拆 Api」同车推进。

## 方案概述

### 主线：三阶段标准类型架构对齐

#### 阶段 1：静态类型底座与 `local/domain/` 全量类型化（对应审计 P1-3）
- **工具链**：在 `requirements-dev.txt` 新增精确锁版的 `mypy`（仅开发期，不进安装包）；根目录新增最小 `pyproject.toml` 承载 `[tool.mypy]`（`python_version = "3.10"`，per-module 仅对 `local.domain.*` 启用 `disallow_untyped_defs = true` 与严格检查，其余模块默认放行）。
- **契约真源**：在 `local/domain/common/` 新增 `contracts.py`，用 `TypedDict`（Python 3.10 兼容写法，可选键用 `total=False` 子类）定义 `{ok, error, text}` 跨层结果基类与通用响应形状。
- **领域层补全**：为 `local/domain/` 全部 32 个模块补齐函数参数与返回值注解，确保 `py -3.12 -m mypy local/domain` 零报错、不触碰业务行为。
- **门禁接入**：将 `mypy`（按 `pyproject.toml` 范围）接入 `.github/workflows/ci.yml` 与 `.githooks/pre-commit`（未装 `mypy` 时本机友好提示，CI 强制拦截）。

#### 阶段 2：四大核心状态机与高频错误码常量化（对应审计 P1-4）
- 统一采用 **`Final` 字符串常量 + `Literal[...]`**（原值一字不变，零运行时行为变化）：
  1. 自动重登 `_phase`（8 值，`auto_relogin.py` 与 `relogin_entry.py` 共用单一常量组）
  2. 组件安装状态机（8 值，`advanced_component_service.py` 与 `component_actions.py` 共用）
  3. 计划任务状态机（`signup_plan.py` 当前 497/500 行，采用净零行替换策略）
  4. 报名台账状态（5 值，`signup_ledger.py`）
- 收口跨文件高频错误码常量（如 `busy`、`closing`、`demo`、`prefs_busy`、`needs_local_setup`、`not_available`、`stale_flow`、`terms_required`）。
- 明确 `canceled` / `cancelled` 双拼写边界注释（不强改既有外部协议值）；收敛 `component_actions.py` 中 `reason` / `error` 双键的构造点（保留既有测试断言的双键输出）。

#### 阶段 3：`application/` 高频服务接入 `TypedDict` 与 `Protocol`（对应审计 P1-5）
- 将 `local/domain/common/contracts.py` 的 `TypedDict` 向上推入 `component_actions.py`、`login_relay_service.py`、`relogin_entry.py`、`plan_admission.py` 等高频服务，并为关键注入端口补充 `typing.Protocol`。
- 逐目录扩充 `pyproject.toml` 中 `mypy` 的受控模块列表；`local/app.py` 注解留待「步骤 2 拆 Api」分批随行。

#### 阶段 4：`application/` 其余 43 个模块分 3 批纳入 `mypy`（用户 2026-12-04 定口径）
- **时机**：`local/app.py` 拆 Mixin 合入 `main` 并跑过一次真窗口冒烟之后再开，避免类型改动与拆分改动叠在一起排查。
- **严格度**：`mypy` 默认档，按模块打开 `check_untyped_defs`，不上 `--strict`；零 `# type: ignore`。
- **3.10 下限**：沿用下文「语法铁律」，可选键一律用 `TypedDict(total=False)` 子类，不引入 `typing_extensions`（那等于加新依赖）。
- **每批只改类型**：diff 只许出现注解、导入与类型定义（`TypedDict`、`Protocol`、`Final`、`Literal`、`TypeAlias`）；类型检查暴露的真实缺陷另起一笔提交修，不混在类型批次里。
- 建议做法（尚未确认）：注入端口优先用 `Callable` 别名，成组端口才写 `Protocol`；按风险排批，状态最复杂的 `plan/`、`signup/`、`login/` 在第一批。

### 伴随支线：P0 工程卫生清扫（与主线解耦，可并行或前置）
- **P0-1**：`local/tests/school/test_school_contract.py` 增加桌面 `SCHOOL_ACTIVITY_TYPES` 与机器人 `TYPE_WORDS` 集合同步纯文本断言（不进 node 沙箱）。
- **P0-2**：新增 `server/tests/test_fetch_contract_samples.py` 对拍 `contracts/school-api/` 与 `fetch.normalize`。
- **P0-3**：移除桌面端死依赖 `pillow`（`local/requirements.txt`、`local/build/make_portable.py` 及 `local/README.md` 三处旧说明）。
- **P0-4**：`server/requirements.txt` 补齐 `auto_login.py` 顶层硬依赖 `pillow` 与 `numpy` 并统一注释口径（不动零余量 `auto_login.py`）。
- **P0-5**：`.gitignore` 显式补 `.pytest_cache/` 与 `.ruff_cache/`。
- **P0-6**：`FeatureSpec` 新增带默认值的 `pip_spec` 字段，为 `ddddocr` / `segno` 补版本下限（不动既有 `package` 断言）。
- **P0-7**：同步 `AGENTS.md` 路径与 `docs/ARCHITECTURE.md` 双组合根及装配期副作用清单。

### Python 3.10 语法铁律（适用于全部阶段）
- **允许**：`from __future__ import annotations`、`TypedDict`（可选键用 `total=False` 子类）、`Protocol`、`Final`、`Literal`、`TypeAlias`、`dataclass(frozen=True, slots=True)`。
- **禁止**：`StrEnum`（3.11+）、`Self`（3.11+）、`Required`/`NotRequired`（3.11+）、PEP 695 `type` 语句与新泛型语法（3.12+）。

## 待确认问题

1. **P0-6 `pip_spec` 残留口径**：采用只钉单包下限 `ddddocr>=1.6.1` / `segno>=1.6`（推荐，保持单包安装语义，接受 `onnxruntime` 由 `ddddocr` 元数据自拉），还是改为双包安装串？
2. **阶段 1 `mypy` 版本与授权**：安装 `mypy` 进开发环境与更新 `requirements-dev.txt` 需用户明确授权后由执行计划落地。
3. **阶段 1 是否在 `local/domain/` 存量文件补注解**：对 32 个纯函数文件补类型注解属零行为机械改动，需确认豁免于“不改存量代码”的常规约束。

## 转入 decisions 的条件

- 阶段 1 完成且 `py -3.12 -m mypy local/domain`、`tools/code_shape/check.py`、`ruff check` 与全量离线单测通过并合入 `main`；
- 阶段 1–3 的类型与状态机规范写入 `AGENTS.md`（与现有分层规则并列）后，本提案按 `proposals/README.md` 生命周期迁出归档。
