# GEMINI.md

本文件面向 Antigravity 与 Gemini CLI，作为 `AGENTS.md` 的极简增量补充。项目架构、硬边界、命令、测试与提交规范以根目录 `AGENTS.md` 为真源（Antigravity 会自动加载，本文件不重复导入）。

## 补全 `AGENTS.md` 24 KB 截断区的关键约束

`AGENTS.md` 当前超过 Antigravity 单文件 24,000 字节上限，尾部约 15.8 KB 在启动注入时会被截断。涉及以下事项时，须遵守摘要并按需读取 `AGENTS.md` 第 307 行至末尾：

- **文档与路径规范**：不在文档、注释、CHANGELOG、决策记录中写入临时目录具体路径或本机绝对路径（改用 `~`、`%LOCALAPPDATA%`、`%TEMP%`、`tempfile.gettempdir()` 或 `<占位符>`）；留存证据放 `design/evidence/<YYYY-MM-DD>/`（文字与脚本入库，截图忽略）；不追改历史记录。
- **`@author` 标注**：既有文件沿用原标注，新文件统一写 `@author Env0i`。
- **AOCI 仓库认知**：本仓库已启用 AOCI（`aoci.txt` + `aoci` MCP）。新任务开始前按 `AGENTS.md` 末尾 AOCI 规范先调 `aoci_rules` / `aoci_overview` 建立或恢复认知；修改受管理对象并达到最终稳定状态后，统一调用一次 `aoci_maintain` 维护认知（纯只读任务不调）。

## Antigravity 专属约定

- **原型与落地页预览**：预览 `design/prototype/workbench-2026-11/` 或 `dist/site/` 时，先用本地 HTTP 服务起站（如 `py -3.12 -m http.server 8790 --bind 127.0.0.1 --directory design/prototype/workbench-2026-11`），再通过 `browser` 子代理打开查看；正式客户端为 WebView2，断行以 Edge 为准。
- **测试与重构铁律**：`local/tests/` 测试文件总数硬上限 **39 个**，禁止新建 `test_*.py`；拆分 `local/app.py` (`Api`) 时只守 `domain/` 纯函数与最外层 UI 契约，不写中间接线守卫。
- **收工净化**：`.claude/` 对共享工作区可见，有写入时收工前提醒运行 `scrub-share.ps1`（命令见 `AGENTS.md`「收工」）。
