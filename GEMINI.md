# GEMINI.md

本文件面向 Antigravity 与 Gemini CLI，作为 `AGENTS.md` 的极简增量补充。项目架构、硬边界、命令、测试与提交规范以根目录 `AGENTS.md` 为真源（Antigravity 会自动加载，本文件不重复导入）。

## Antigravity 专属约定

- **原型与落地页预览**：预览 `design/prototype/workbench-2026-11/` 或 `dist/site/` 时，先用本地 HTTP 服务起站（如 `py -3.12 -m http.server 8790 --bind 127.0.0.1 --directory design/prototype/workbench-2026-11`），再通过 `browser` 子代理打开查看；正式客户端为 WebView2，断行以 Edge 为准。
- **测试与重构铁律**：`local/tests/` 测试文件总数硬上限 **39 个**，禁止新建 `test_*.py`；拆分 `local/app.py` (`Api`) 时只守 `domain/` 纯函数与最外层 UI 契约，不写中间接线守卫。
- **收工净化**：`.claude/` 对共享工作区可见，有写入时收工前提醒运行 `scrub-share.ps1`（命令见 `docs/DEVELOPMENT.md`「收工净化」）。
