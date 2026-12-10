# 前端现代 Web 最佳实践与现代化改造审计报告

- **日期**：2026-12-09
- **基线提交**：`1ba9e14`
- **作者**：`@author Env0i`
- **排期状态**：延后（当前主线正推进「代码工程化重构：状态机、单一规则与模块边界」，见 [engineering-refactor.md](../../proposals/engineering-refactor.md)；本报告作为只读基线台账归档，所列改造项留待重构主线收口后再分批启动）
- **参考标准**：Modern Web Guidance 规范库、`AGENTS.md`、`GEMINI.md`、`docs/DEVELOPMENT.md`、[决策 014 · 新工作台](../../decisions/014-workbench-ui.md)

---

## 1. 审计范围与执行摘要

### 1.1 审计范围

| 端 / 模块 | 覆盖路径 | 运行环境 |
|---|---|---|
| 桌面工作台 | `local/ui/`（HTML / CSS / ES Modules / `led.js`） | Windows WebView2（Edge Evergreen） |
| 手机遥控页与本地服务 | `local/ui/m/`、`local/infrastructure/phone/phone_http.py` | iOS Safari / Android Chrome / 主流移动浏览器 |
| 静态落地页与建站脚本 | `site/`、`tools/site/build_site.py` | GitHub Pages（桌面浏览器、手机浏览器及微信/QQ 内置 WebView） |
| 关联测试约束 | `local/tests/fixtures/ui_harness.py`、`local/tests/phone/test_phone_ui.py`、`local/tests/screens/test_ui_contracts.py` | Python 3.12 + Node 离线沙箱 |

### 1.2 核心结论

1. **确定性扫描结果**：`modern-web-guidance legacy-scan` 共扫描 136 个文件（`local/ui/` 133 个、`site/` 3 个），命中 **26** 条规则记录。逐条核对源码与判定准则后，确认 **25 条真阳性、1 条假阳性**（`local/ui/features/shell/actions-wire.js:373` 全局快捷键）；同时通过人工审计补充发现 **1 处工具漏报的同类缺陷**（`local/ui/features/list/actions-desc.js:39-41`）。
2. **最高优先级缺陷（P0）**：
   - **中文输入法（IME）误提交**：3 处文本/验证码/密码（可切明文）输入框在 `keydown` 监听 `Enter` 提交时未拦截 `event.isComposing || event.keyCode === 229`。
   - **键盘与焦点无障碍阻断**：桌面端功能引导第 2 步存在 `Tab` 焦点死锁，键盘用户无法勾选高亮行；手机端模态 Sheet 缺少背景 `inert` 与焦点圈闭；状态详情卡与顶栏按钮存在焦点与 ARIA 漏项。
   - **弹窗与表单细节缺陷**：全仓原生模态 `<dialog>` 缺少防背景滚动穿透样式（`overscroll-behavior: contain`）；`#rl-code` 使用了非标准属性 `inputmode="latin"`；落地页灯箱轻触关闭与 `.sha-copy` 复制失败提示不完整。
3. **中等与结构性改造机会（P1 / P2）**：涵盖 `replaceChildren()`、ES2023 非变异数组方法、原生 `<progress>`、CSS `:has()` 与现代隐藏/视口单位、Popover API / CSS Anchor Positioning 渐进替代手算坐标浮层、HTTP 安全头加固、字体预加载与现代图像格式等。

---

## 2. 项目工程边界与前置约束

本仓库存在明确的运行环境、打包与测试约束，后续按本报告落地改造时必须遵守以下边界：

1. **零新依赖与无打包器架构**（`AGENTS.md`）：禁止引入第三方运行时依赖或外部 Polyfill（如 `@oddbird/popover-polyfill`、`@oddbird/css-anchor-positioning`、`invokers-polyfill`、`input-switch-polyfill`、`DOMPurify`）；桌面端与手机端均无前端打包器。
2. **双端浏览器基线差异**：
   - 桌面端固定运行于 Windows WebView2（Chromium 内核），可优先采用现代 Chromium/Baseline 能力并以 `@supports` 或特性检测做渐进增强；
   - 手机遥控页与落地页面向外部移动浏览器及微信/QQ 内置浏览器，采用 ES2023 或新 DOM API 时须确认目标下限或保留特性检测兜底（例如 `site/landing.js:94-111` 的 `execCommand("copy")` 兜底与 Safari 下 `closedby` 兜底必须保留）。
3. **测试 DOM 桩阻塞**：`local/tests/fixtures/ui_harness.py:305-369` 与 `local/tests/phone/test_phone_ui.py:88-106` 的 `makeEl` 均未实现 `replaceChildren()`。在将业务代码中的清空循环或 `innerHTML = ""` 替换为 `replaceChildren()` 前，必须先补齐测试桩并保证 `_children` 与 `textContent` 同步清空。
4. **静态契约测试锁定**：`local/tests/screens/test_ui_contracts.py:10141-10149` 锁定了更新进度条的 `role="progressbar"`、`aria-valuemax="100"` 与 `#update-progress-fill`；`:11052` 锁定了开关的 `role="switch"`。受 `AGENTS.md`「不为变绿改测试」约束，调整此类标记必须获用户授权后同步修订契约。
5. **落地页构建与字体子集联动**：`tools/site/build_site.py:23, 35-38, 65-68` 硬编码仅打包 4 张 PNG（`SCREENSHOTS`），且 `_RefCollector` 仅校验 `href` 与 `src`（不校验 `srcset`）；`site/fonts/chars.txt` 严格限定子集字符（例如不含「昨」字）。任何新增中文文案或改用 `<picture>` / WebP / AVIF，均须同步更新字体子集脚本与建站脚本，并核对 `site/README.md` 对应的原型基线。
6. **业务时钟与视觉原型不可违背**：`local/ui/` 的时间展示遵循 `SCHOOL_TZ` 与 `business_clock`，不得将 `view-settings.js:39-42` 等纯字符串截取改写为依赖本机时区的 `new Date()`；界面布局与视觉交互须以 `design/prototype/workbench-2026-11/` 为 1:1 基准。

---

## 3. 确定性规则扫描（`legacy-scan`）逐条核实

> `legacy-scan` 仅覆盖指导库中具备确定性检测规则的子集（38 份指南 / 52 条规则，约占全库 20%）。

| 序号 | 规则 ID | 文件与行号 | 现状代码 | 核实结论 | 改造要求与前置条件 |
|---:|---|---|---|---|---|
| 1 | `ime-safe-enter-submit` | `local/ui/features/login/actions-relogin.js:364` | `#rl-pass` `keydown` 监听 `Enter` | 真阳性（中风险） | `#lg-eye`（`view-relogin.js:97`）可将密码框切为 `type="text"`，切明文后 IME 按 Enter 确认会误提交；补 `event.isComposing \|\| event.keyCode === 229` |
| 2 | `ime-safe-enter-submit` | `local/ui/features/login/actions-relogin.js:374` | `#rl-code` `keydown` 监听 `Enter` | 真阳性（高风险） | 验证码输入框为 `type="text"`，中文输入法按 Enter 上屏即误提交；补 `event.isComposing \|\| event.keyCode === 229` |
| 3 | `ime-safe-enter-submit` | `local/ui/features/shell/actions-wire.js:373` | `if (event.key === "Enter" && !typing)` | **假阳性（排除）** | 挂在 `document` 且第 364 行已通过 `!typing` 排除 `input, select, textarea`，属全局热键 |
| 4 | `ime-safe-enter-submit` | `local/ui/m/ui/ui-shell.js:141` | `#pair-code` `keydown` 监听 `Enter` | 真阳性（低风险） | 虽配 `inputmode="numeric"` 与非数字过滤，仍建议补 IME 组合态守卫 |
| 5 | `js/copying-array-methods` | `local/ui/features/list/state-filters.js:190` | `items.slice().sort(...)` | 真阳性 | 桌面端 WebView2 可直接改为 `items.toSorted(...)` |
| 6 | `js/copying-array-methods` | `local/ui/features/plan/state.js:120` | `Array.from(S.selected).slice().sort().join(",")` | 真阳性 | `Array.from` 已建新数组，`.slice()` 冗余；可改为 `Array.from(S.selected).toSorted().join(",")` |
| 7 | `js/copying-array-methods` | `local/ui/m/model/model-run.js:296-297` | `(items \|\| []).slice().sort(...)` | 真阳性（需定兼容基线） | `toSorted()` 要求 Chrome 110+ / Safari 16.0+；若手机端需兼容 iOS 15 或老旧 WebView，暂缓替换 |
| 8 | `js/copying-array-methods` | `local/ui/m/ui/ui-shell.js:123` | `notices.slice().reverse().find(...)` | 真阳性（需定兼容基线） | `findLast()` 要求 Chrome 97+ / Safari 15.4+；确认手机基线后替换 |
| 9–10 | `js/replace-children` | `local/ui/features/list/view-desc.js:7`、`local/ui/features/list/view-types.js:87` | `while (box.firstChild) box.removeChild(box.firstChild)` | 真阳性（测试桩阻塞） | 须先在 `local/tests/fixtures/ui_harness.py:305-369` 为 `makeEl` 补齐 `replaceChildren()` |
| 11–12 | `js/replace-children` | `local/ui/led.js:41`、`local/ui/led.js:112` | `while (el.firstChild) el.removeChild(el.firstChild)` | 真阳性 | 可直接替换为 `replaceChildren()` |
| 13–22 | `js/replace-children-innerhtml` | `view-list.js:41`、`view-conflict-tip.js:75`、`view-draft.js:32, 134, 164`、`view-led.js:22`、`view-rule.js:105`、`view.js:158`、`view-auto-join.js:50, 66` | 10 处独立 `el.innerHTML = ""` | 真阳性（测试桩阻塞） | 均为独立清空操作（`view-auto-join.js:50, 66` 后接 `appendChild`）；补齐 `ui_harness.py` 测试桩后统一改为 `replaceChildren()` |
| 23–25 | `progress` | `local/ui/index.html:289`（`#phone-loading`）、`:351`（`#ocr-loading`）、`:469`（`#update-progress-bar`） | `<div role="progressbar" aria-valuenow="0"><i></i></div>` | 真阳性（契约阻塞） | 可替换为 `<progress value="0" max="100">` + 伪元素定制；须先获授权同步更新 `test_ui_contracts.py` 等契约测试 |
| 26 | `dialog` | `site/landing.js:437-439` | `if (e.target === lightbox) lightbox.close()` | 真阳性（含 Safari 兜底） | `<dialog id="lightbox">` 增设 `closedby="any"`，回退监听包裹在 `!('closedBy' in HTMLDialogElement.prototype)` 内并改用 `pointerdown`/`pointerup` 外框判定 |
| 漏报补充 | `dialog` | `local/ui/features/list/actions-desc.js:39-41` | `if (event.target === dlg) closeDescDialog()` | **真阳性（工具漏报）** | 与 `site/landing.js:437` 同构，可对 `#dlg-desc` 补充 `closedby="any"` 并保留特性检测兜底 |

---

## 4. 分端现代 Web 最佳实践深度审计

### 4.1 桌面工作台（`local/ui/`）

| 编号 | 级别 | 领域 | 文件与行号 | 现状问题 | 现代 Web 建议与前置条件 |
|---|---|---|---|---|---|
| D-01 | P0 | 表单 / IME | `local/ui/features/login/actions-relogin.js:363-376` | `#rl-pass`（切换明文后）与 `#rl-code` 监听 `Enter` 提交时未检测 IME 组合状态 | 增加 `if (event.isComposing \|\| event.keyCode === 229) return;` |
| D-02 | P0 | 表单语义 | `local/ui/index.html:604` | `#rl-code` 使用了非 HTML 标准值 `inputmode="latin"` | 改为 `inputmode="text"` 或移除该属性 |
| D-03 | P0 | 无障碍 / 焦点 | `local/ui/features/shell/actions-tour.js:33-44, 62-75` | 引导第 2 步（`step.interactive`）仅放行鼠标点击 `S.tour.rowEl`，`tourTrapTab()` 将 `Tab` 锁死在卡片 3 个按钮内，键盘用户无法勾选高亮行 | 在 `step.interactive && S.tour.rowEl` 时将高亮行内可聚焦控件纳入 Tab 环绕范围 |
| D-04 | P0 | 无障碍 / 焦点 | `local/ui/index.html:547, 554`、`local/ui/features/shell/view-status-cards.js:58-65` | `#login-pop` 与 `#phone-pop` 缺少 `tabindex="-1"`，点击固定（`pinned === true`）时不将焦点移入卡片（`#clock-pop` 已有该行为） | 补齐 `tabindex="-1"` 并在点击固定时聚焦卡片，保持三张详情卡键盘体验一致 |
| D-05 | P0 | 无障碍 / ARIA | `local/ui/index.html:28-29` | `#btn-settings` 缺少初始 `aria-expanded="false"`；`#btn-help` 缺少 `aria-haspopup="dialog"` 与 `aria-controls="help"` | 补齐上述 ARIA 状态与关联属性 |
| D-06 | P0 | 无障碍 / 键盘 | `local/ui/index.html:573-582`、`local/ui/features/login/actions-relogin.js` | `.lg-way` 声明为 `role="radiogroup"` 与 `<button role="radio">`，但缺少方向键切换与 roving `tabindex` | 补齐方向键切换逻辑，或改为原生 `<input type="radio">` + CSS `:has(:checked)` 样式 |
| D-07 | P0 | 弹窗交互 | `local/ui/styles.css:631-636`、`local/ui/features/list/actions-desc.js:39-41` | 10 个原生模态 `<dialog>` 均未配置背景滚动穿透防护；`#dlg-desc` 手写 `event.target === dlg` 遮罩关闭 | 在 `styles.css` 增补 `dialog:modal { overscroll-behavior: contain; }` 与 `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }`；`#dlg-desc` 补充 `closedby="any"` 及特性检测回退 |
| D-08 | P1 | 菜单与焦点 | `local/ui/features/list/actions-filters.js:23-52` | `.fmenu` 打开时不聚焦首个菜单项；`fitMenuInList()` 仅处理水平右侧溢出（`.flip`），未处理底部视口溢出 | 键盘打开时聚焦首个选项；长期可迁至原生 `popover="auto"` + CSS Anchor Positioning（`@supports (position-area: block-end)`） |
| D-09 | P1 | HTML 语义 | `local/ui/index.html:17, 36-37, 67, 718` | 全页主文档缺少 `<h1>`（正文从 `<h2 id="selected">` 开始）；搜索筛选区用 `<div class="filters">` 而非 `<search>`；`#btn-desc-close` 未用 `<form method="dialog">` | 结合视觉基线与契约测试评估补齐 `<h1>` 与 `<search>` 地标；`#btn-desc-close` 可改用 `<form method="dialog">` |
| D-10 | P1 | 表单关联 | `local/ui/index.html:37, 484, 584-585, 604` | 多处输入框采用嵌套 `<label>` 而未写显式 `for`/`id`；顶栏与部分按钮依赖悬停 `title`（`:26-29`、`view-settings.js:61`） | 为输入框补齐显式 `for="<id>"` 提升语音控制兼容；重要提示不依赖纯 `title` |
| D-11 | P1 | CSS 现代化 | `local/ui/styles.css:57, 500, 935, 1053, 1075, 1166, 1201, 1432, 1443, 1484, 1611` | `.chan.on` 靠 JS 维护类名；5 处视觉隐藏仍用已废弃 `clip: rect(0 0 0 0)`；3 处浮层/弹窗仅用 `100vh` 缺 `100dvh`；3 处输入框用 `:focus` 而非 `:focus-visible` | `.chan.on` 改为 `.chan:has(:checked)`；`clip` 改为 `clip-path: inset(50%)`；补配 `100dvh`；收敛为 `:focus-visible` |
| D-12 | P1 | 性能与安全 | `local/ui/styles.css:10, 15, 435`、`view-list.js:225`、`view-conflict-tip.js:14, 18-20` | 本地字体设为 `font-display: block`；两处 `innerHTML` 拼接了内联 `style="..."`；大列表全量同步布局 | 字体可改为 `font-display: swap`；内联样式抽为 CSS 类/自定义属性；超长列表可审慎评估 `.tl-node` 上的 `content-visibility: auto`（须验证不破坏引导 `getBoundingClientRect()`） |
| D-13 | P2 | 浮层架构 | `local/ui/index.html:267, 520, 530, 545-559, 698`、`styles.css:633, 1280` | 抽屉（`#settings`、`#score`）、状态卡、`#cx-tip`、`#tour` 依赖 `z-index` 与 JS 坐标计算；浮层/抽屉缺少退场动画 | 后续可评估 `<dialog popover="manual">`、Popover API、`@starting-style` + `transition-behavior: allow-discrete`；**保留 `#plan-stop-ask` 仅遮罩计划栏、`#tour` 第 2 步不锁定列表、`#aj-switch` 保持 `role="switch"`** |

### 4.2 手机遥控页（`local/ui/m/`）与受限服务（`phone_http.py`）

| 编号 | 级别 | 领域 | 文件与行号 | 现状问题 | 现代 Web 建议与前置条件 |
|---|---|---|---|---|---|
| M-01 | P0 | 模态隔离 | `local/ui/m/index.html:165-166`、`local/ui/m/ui/ui-shell.js:18-73, 155-160`、`local/ui/m/styles.css:234-257` | `#sheet-root` / `#sheet-box` 使用 `div[role="dialog"][aria-modal="true"]`，打开时未给背景 `#app` 设置 `inert`，未实现 Tab 焦点圈闭，也缺少 `overscroll-behavior: contain` | 优先迁至原生 `<dialog>` + `showModal()`；若保留自定义 Sheet，则切换 `#app.inert`、补 Tab 循环与 `overscroll-behavior: contain` |
| M-02 | P0 | 表单 / IME | `local/ui/m/ui/ui-shell.js:141` | `#pair-code` 回车提交缺少 IME 组合态判断 | 补齐 `if (event.isComposing \|\| event.keyCode === 229) return;` |
| M-03 | P1 | 表单与 CSS | `local/ui/m/index.html:134-135, 195-196, 237-240, 262-278`、`local/ui/m/styles.css:627, 631, 649-650` | 输入框缺少显式 `for`/`id`；样式表缺少 `color-scheme: light;`；`:627, 631` 输入框用 `:focus`（全局 `:focus-visible` 已在 `:179` 定义）；`prefers-reduced-motion` 使用了过粗的 `* { ... !important }` | 补齐 `for`/`id` 与 `color-scheme: light;`；输入框对齐 `:focus-visible`；按组件收敛减弱动画规则 |
| M-04 | P1 | 脚本加载 | `local/ui/m/index.html:325-336` | 末尾按序加载 12 个同步经典 `<script>` | 为 12 个 `<script>` 增加 `defer`（不改变执行顺序、不引入打包器，兼容 `phone_http.py` 白名单路由） |
| M-05 | P1 | HTTP 安全头 | `local/infrastructure/phone/phone_http.py:46-54`、`local/ui/m/ui/ui-plan.js:238, 245` | 现有 CSP 已较强，但未显式写 `object-src 'none'; base-uri 'none'; form-action 'self'` 与 `X-Frame-Options: DENY`；`ui-plan.js` 仍有 2 处 `innerHTML` | 增补上述低风险 CSP 指令与 `X-Frame-Options: DENY`；消除 `ui-plan.js` 2 处 `innerHTML` 后可评估启用 `require-trusted-types-for 'script'`。**保留 `Cache-Control: no-store` 安全策略；禁止对 `*.trycloudflare.com` 临时隧道输出 `HSTS includeSubDomains; preload`** |

### 4.3 落地页（`site/`）与建站脚本（`tools/site/build_site.py`）

| 编号 | 级别 | 领域 | 文件与行号 | 现状问题 | 现代 Web 建议与前置条件 |
|---|---|---|---|---|---|
| S-01 | P0 | 弹窗 / 灯箱 | `site/index.html:337-345`、`site/landing.js:435-440`、`site/landing.css:352-361` | `#lightbox` 手写 `e.target === lightbox` 关闭（点 padding 或拖选易误关）；缺 `92dvh` 与防背景滚动穿透样式；`#lb-close` 靠 JS 监听关闭 | 增加 `closedby="any"` 与 `<form method="dialog">`；Safari 回退包裹在 `!('closedBy' in HTMLDialogElement.prototype)` 内并用 `pointerdown`/`pointerup` 判定；补充 `92dvh` 与 `dialog.lb:modal` / `::backdrop` `overscroll-behavior: contain` |
| S-02 | P0 | 无障碍语义 | `site/index.html:210, 231, 238`、`site/landing.js:428-434` | 使用 `<figure class="zoomable" tabindex="0" role="button">` 模拟按钮，并在 `keydown` 触发空格（与原生 `<button>` 的 `keyup` 行为不符） | 改为 `<figure>` 内嵌 `<button type="button">` 包裹 `<img>` 并删除手写键盘监听（须同步核对原型基线） |
| S-03 | P0 | 复制交互 | `site/landing.js:94-106, 414-426` | `.sha-copy` 复制失败时静默无反馈；`legacyCopy()` 删除临时 `<textarea>` 后未恢复原焦点 | 补齐 `.sha-copy` 失败提示（若增新汉字须重跑字体子集）；`legacyCopy()` 保留 `execCommand("copy")` 兜底并在清理后恢复焦点 |
| S-04 | P1 | 现代 JS API | `site/landing.js:93, 140-145, 153, 200-213, 306` | 手动字符串切分 URL 与 `startsWith` 校验 Release 链接；手写 `AbortController` + `setTimeout` 超时；`plan.innerHTML` 字符串拼接 | 用 `new URL()` 清理分享链接与校验 `origin`/`pathname`；带特性检测采用 `AbortSignal.timeout()`；`plan` 改用 DOM 创建 + `replaceChildren()`；若 `formatUpdated()` 改用 `Intl.RelativeTimeFormat("zh-CN", ...)` 须用 `{ numeric: "always" }`（`site/fonts/chars.txt` 不含「昨」字） |
| S-05 | P1 | 资源与性能 | `site/index.html:16, 135-139, 210, 231, 238, 347`、`site/landing.css`、`tools/site/build_site.py:23, 35-38, 65-68` | 首屏子集字体未 `preload`；`landing.js` 未加 `defer`；缺 `color-scheme: light;`；小演示复选框缺显式 `for`/`id`；4 张截图为大体积 PNG | 增加首屏子集字体 `<link rel="preload" as="font" type="font/woff2" crossorigin>`、`landing.js` 加 `defer`、补 `color-scheme: light;` 与 `for`/`id`；**若升级 `<picture>`（AVIF/WebP + PNG 兜底），须同步改造 `tools/site/build_site.py` 的 `SCREENSHOTS` 打包清单与 `_RefCollector` 的 `srcset` 校验** |

---

## 5. 延后排期与分批实施路线

当前主线正集中推进 [代码工程化重构：状态机、单一规则与模块边界](../../proposals/engineering-refactor.md)，为避免与主线重构交错引入回归风险，**本报告所列全部改造项延后执行**。待当前重构主线收口并完成真窗口验收后，建议按以下三批推进：

1. **第一批（低风险缺陷修复，零契约破坏）**
   - 范围：`D-01`、`D-02`、`D-03`、`D-04`、`D-05`、`D-07`、`M-02`、`S-01`、`S-03`、`S-04`（含 URL 校验与超时简化）。
   - 准入/验收：不改测试契约结构；跑通 `node --check`、本机 UI 单测、手机页单测与落地页 `build_site.py` 自检。
2. **第二批（测试桩补齐后的中量现代化）**
   - 范围：先补齐 `ui_harness.py` 与 `test_phone_ui.py` 的 `replaceChildren()` DOM 桩，随后统一落地 14 处清空改造、桌面端 `.toSorted()`、`D-06`、`D-08`、`D-10`、`D-11`、`M-03`、`M-04`、`M-05`（低风险响应头）、`S-02`、`S-05`（字体预加载与 `defer`）。
   - 准入/验收：全量本机单测、代码形状检查（`tools/code_shape/check.py`）、`ruff` 与前端分层守卫通过。
3. **第三批（需统筹原型、契约授权与建站脚本的结构升级）**
   - 范围：`M-01`（手机 Sheet `<dialog>` 化）、原生 `<progress>` 替换（须授权更新契约测试）、`D-09`、`D-12`、`D-13`（Popover API / CSS Anchor Positioning 渐进增强）、`S-05` 多格式图片与 `build_site.py` 适配、以及收口 `innerHTML` 模板以启用 Trusted Types。

---

## 6. 复现命令与未覆盖项

### 6.1 复现命令（仓库根 PowerShell，只读）

```powershell
npx.cmd -y modern-web-guidance@latest legacy-scan local\ui --json
npx.cmd -y modern-web-guidance@latest legacy-scan site --json
npx.cmd -y modern-web-guidance@latest retrieve "dialog,ime-safe-enter-submit,js,progress"
npx.cmd -y modern-web-guidance@latest retrieve "html,css,accessibility,security,performance"
npx.cmd -y modern-web-guidance@latest retrieve "menu,navigation-drawer,accordion,copy-button,switch,tooltip"
npx.cmd -y modern-web-guidance@latest retrieve "viewport-aware-dropdowns,position-aware-tooltips,persistent-app-tours"
```

### 6.2 未覆盖项

- 本次审计严格保持只读，未运行任何构建或测试命令（`unittest`、`pytest`、`node` 离线测试、`compileall`、`node --check`、`ruff`、`mypy`、`tools/site/build_site.py`）。
- 未在真实 Windows WebView2、iOS Safari、Android 浏览器及微信/QQ 内置浏览器中执行运行期布局、焦点环与屏幕阅读器（NVDA / Narrator / VoiceOver）真机验证。
