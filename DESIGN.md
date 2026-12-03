---
version: "1.0"
name: "Admit"
author: "Env0i"
license: "MIT"
description: "以车站候车厅浅灰底（#E8ECEF）、白色时刻表（#FFFFFF）、墨黑正文（#1A1F24）、深黑点阵计划栏（#121513）与入场券琥珀（#FFB020）为核心的克制功能主义设计系统；只用 1px 细边与三档轻投影分层，零彩色渐变、零装饰噪音。"
sources:
  - "design/brand/README.md"
  - "design/decisions/014-workbench-ui.md"
  - "design/decisions/017-workbench-refresh.md"
  - "design/decisions/020-second-classroom-score.md"
  - "design/decisions/022-name-and-windows-identity.md"
  - "design/specs/component-polish.md"
  - "docs/UI_SPEC.md"
  - "local/ui/styles.css"
  - "local/ui/led.js"
  - "local/ui/m/styles.css"
  - "site/landing.css"
  - "tools/site/subset_fonts.py"
  - "tools/site/build_site.py"
colors:
  hall: "#e8ecef"
  paper: "#ffffff"
  paper-2: "#f4f6f8"
  ink: "#1a1f24"
  ink-2: "#4e5964"
  ink-3: "#616c76"
  line: "#dde3e8"
  line-landing: "#d3dae0"
  line-2: "#c5cdd4"
  blue: "#1e5a8c"
  blue-2: "#174a75"
  blue-tint: "#e3edf6"
  board: "#121513"
  board-2: "#1b201c"
  board-line: "#2c332e"
  board-line-2: "#4b544d"
  on-board: "#ecefea"
  on-board-2: "#a7afa9"
  on-board-3: "#7e8781"
  on-board-3-mobile: "#8b948e"
  amber: "#ffb020"
  amber-dim: "#b98319"
  amber-ink: "#1d1505"
  red: "#ff5b48"
  green: "#45dc8a"
  led-off: "#232823"
  led-off-lit: "#3b4239"
  ok: "#146c43"
  ok-tint: "#e1f3e9"
  line-ok: "#b9dbc8"
  bad: "#b63227"
  bad-tint: "#fbe6e3"
  line-bad: "#ebb4ad"
  warn: "#8f5600"
  warn-tint: "#fff0d4"
  line-warn: "#e9c98a"
typography:
  font-ui: '"Inter", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", system-ui, sans-serif'
  font-ui-mobile: '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", system-ui, sans-serif'
  font-num: '"Inter", "Microsoft YaHei UI", sans-serif'
  font-num-mobile: 'Bahnschrift, "DIN Alternate", "Segoe UI", "Microsoft YaHei UI", sans-serif'
  font-title: '"Smiley Sans", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif'
  font-log: 'Consolas, "Cascadia Mono", monospace'
  desktop-base: "13px/1.5"
  desktop-scale: ["11px", "12px", "13px", "14px", "16px", "18px", "20px"]
  landing-hero: "clamp(42px, 5.6vw, 70px)"
  landing-h2: "clamp(30px, 4vw, 40px)"
  landing-body: "17px/1.75"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "14px"
  trust: "18px"
  ticket: "24px"
  pill: "999px"
  circle: "50%"
shadows:
  sh-1: "0 1px 2px rgba(17,29,38,.06)"
  sh-2: "0 12px 28px rgba(17,29,38,.18), 0 0 0 1px #c5cdd4"
  sh-3: "0 24px 64px rgba(17,29,38,.24)"
  landing-ticket: "0 18px 30px rgba(17,29,38,.16)"
motion:
  fast: "120ms"
  in: "160ms"
  drawer: "200ms"
  reduced-motion: "instant / static-end-state"
breakpoints:
  desktop-default: "1280x820"
  desktop-min: "720x680"
  desktop-wide: ">= 1040px"
  desktop-medium: "720px - 1039px"
  desktop-narrow: "< 720px"
  desktop-short: "height < 660px"
  desktop-list-container: "<= 45rem"
  mobile-max-width: "430px"
  mobile-compact: "<= 374px"
  landing-wrap: "1120px"
  landing-tablet: "<= 960px"
  landing-mobile: "<= 640px"
---

# DESIGN.md — Admit 设计系统规范

## 0. 权威关系与一句话风格指令

本文件汇总 **Admit** 已拍板的视觉设计规则与三端实现参数（桌面工作台 `local/ui/`、手机遥控页 `local/ui/m/`、品牌资产 `design/brand/`、落地页 `site/`），面向 AI Agent 与协作者作为快速视觉真源使用。本文件只做汇总与提炼，**不重新设计、不替代**上游决策记录（`design/decisions/`）与工程契约（`docs/UI_SPEC.md`、`design/specs/component-polish.md`）；若发生冲突，以 `docs/UI_SPEC.md` 和实装代码为准，再回修本文件。

> **喂给 AI 的 Admit 风格指令**
> 参考仓库 `DESIGN.md`：以候车厅浅灰 `{colors.hall}`（`#e8ecef`）为底、纯白 `{colors.paper}` 时刻表与卡片承接活动列表、深黑点阵 `{colors.board}`（`#121513` 叠 6×6 微弱点阵）作为计划栏与站牌底色。浅底主按钮用墨黑 `{colors.ink}`，交互蓝 `{colors.blue}` 只给选中、链接与焦点，入场券琥珀 `{colors.amber}`（`#ffb020`）只给入场券、点阵亮灯与深色底主动作，禁止把琥珀字直接放到浅灰/白底上。全站以 1px 细边与三档轻投影分层，零彩色渐变、零多余装饰动效；所有时刻与数字强制 `tabular-nums`，倒计时统一用 5×7 点阵屏；文案用第二人称口语中文短句，严禁出现学校名称与简称。

配套可视化色板与组件预览页见 [design/design-preview.html](design/design-preview.html)（浏览器直接打开即可，完全离线）。

---

## 1. Overview & Brand Identity（视觉定调与品牌标志）

### 1.1 核心隐喻
- **车站候车厅 + 时刻表 + 深色 LED 站牌 + 入场券**：「Admit」取自老式门票 `ADMIT ONE`——报上了，就是拿到了一张票。
- **三端一体、场景分流**：
  1. **桌面端工作台**（`local/ui/`）：双栏并排（左侧白色时刻表 + 右侧深黑点阵计划栏），Windows WebView2 桌面窗体。
  2. **手机伴随页**（`local/ui/m/`）：单栏遥控端（教室看进度、启停计划、输验证码），沿用同一套色板与圆角。
  3. **落地页**（`site/`）：给专升本同学「看懂是什么 → 放心 → 下载」的静态主页，由首屏三张入场券、可动手小演示、翻车瞬间兜底、我的二课刻度尺与 SmartScreen 图解组成。

### 1.2 品牌标志规格（`design/brand/`）
| 变体 | 适用尺寸 | `viewBox` | 关键几何与色值 |
|---|---|---|---|
| **主标志** `logo.svg` | `≥ 40px` | `0 0 256 256` | 票面 `{colors.amber}`（`x=16..240, y=52..204`），外圆角 `{rounded.ticket}`（`24`），两侧半圆缺口 `r=26`；撕线 `x=178, y=76..180`（`{colors.board}` `32%` 不透明度，`stroke-width="8"`, `dasharray="0 17.33"`）；对勾 `M60 127 L88 155 L136 103`（`{colors.board}`，`stroke-width="20"`）。 |
| **小尺寸版** `logo-small.svg` | `≤ 32px`（托盘、页签、手机顶栏 `24px`、演示栏 `22px`、落地页脚 `26px`） | `0 0 64 64` | 按 16px 网格对齐（4 单位 = 1px）。外圈 `{colors.amber-dim}`（`#b98319`）留出 1px 深琥珀描边保轮廓；内票面 `{colors.amber}`；缺口收小、**去掉撕线**、对勾居中加粗 `M20 32 L28 40 L44 24`（`stroke-width="8"`）。 |
| **底板变体** `logo-tile.svg` / `logo-tile-square.svg` | 应用图标 / iOS `apple-touch-icon`（`180px`）/ Android `maskable-512` | `0 0 256 256` | `{colors.board}` 底板（圆角版 `rx="56"` 缩放 `0.71`；满版方形版无圆角缩放 `0.68`，落入中心 80% 安全区）。 |
| **单色版** `logo-mono.svg` / `logo-mono-white.svg` | 单色场景 | `0 0 256 256` | 票面纯 `{colors.board}` 或 `#ffffff`，撕线与对勾通过 SVG `<mask>` 镂空。 |
| **横版标志** `lockup.svg` / `lockup-dark.svg` | README / Release / 宣传 | `0 0 360 112` | 左主标志 + 右 `Admit` 字标（`64px`, `font-weight: 700` [系 SVG 回退系统字体历史写法，UI 中得意黑仍严禁加粗], `letter-spacing: 2`）；对外优先使用渲染图 `design/brand/png/lockup*.png`。 |

- **最小尺寸与留白**：最小 `16px`；`≤ 32px` 强制使用小尺寸版（20px 仅在 125% 缩放托盘出现，略糊属正常）。四周至少留出「缺口宽度」（约票高 `1/6`）的空白。
- **标志四禁**：① 禁止旋转、拉伸、加阴影或渐变；② 禁止给票面或对勾换色；③ 禁止放在琥珀色或其他高饱和底色上；④ 禁止去掉勾只留票。

### 1.3 应用命名与双写分域（决策 022）
- **写 `Admit`**：窗口标题、顶栏品牌名、托盘悬停提示、系统通知来源、手机页标题（`Admit · 手机`）与手机顶栏、落地页品牌名。
- **写 `Admit 二课`**：Windows 开始菜单、桌面快捷方式、「应用和功能」、「启动应用」、安装向导标题、EXE 版本信息（`ProductName`；文件说明为 `Admit 二课` / `Admit 二课 后台进程` / `Admit 二课 启动器`）。
- **身份与不变项**：发布者 `Env0i`，`AppUserModelID: Env0i.Admit`。内部文件名（`campus-activity-watch.exe`、`CampusActivityWatch`、`%LOCALAPPDATA%\TianSoftActivityPreRegistration`）保持不变。历史名称与学校名/简称**严禁**出现在运行时界面。

---

## 2. Colors & Contrast Rules（色板、语义分工与对比度红线）

### 2.1 浅色系（候车厅画布与时刻表）
| Token | 色值 | 职责 |
|---|---|---|
| `{colors.hall}` | `#e8ecef` | 桌面主窗背景、手机 `body` 背景、落地页大厅底色与顶栏半透明毛玻璃（`rgba(232,236,239,.86)`） |
| `{colors.paper}` | `#ffffff` | 活动卡片、时刻表容器、弹窗/抽屉正文、手机白底卡、落地页流程区与下载表 |
| `{colors.paper-2}` | `#f4f6f8` | 次级浅底：时间轴分组条 `.grp`、活动卡第三层 `.l3`、分段容器 `.seg`、设置抽屉底、落地页被拦截卡 |
| `{colors.ink}` | `#1a1f24` | 主正文、浅底实心主按钮 `.btn-solid` 背景 |
| `{colors.ink-2}` | `#4e5964` | 次级正文、卡片副信息、地点与签到/签退、导航链接默认态 |
| `{colors.ink-3}` | `#616c76` | 三级弱化信息、字段标签键名、已截止标记（浅底仍须保证可读对比度） |
| `{colors.line}` / `{colors.line-landing}` | `#dde3e8` / `#d3dae0` | 浅色区 1px 常规描边与分隔线（桌面/手机用 `#dde3e8`，落地页用 `#d3dae0`） |
| `{colors.line-2}` | `#c5cdd4` | 浅色区强 1px 描边：按钮、胶囊、输入框、悬浮层外框、时间轴竖线 |

### 2.2 交互蓝（唯一职能：选中 / 链接 / 焦点）
| Token | 色值 | 职责 |
|---|---|---|
| `{colors.blue}` | `#1e5a8c` | 选中左竖条与复选框 `accent-color`、生效筛选胶囊、焦点环 `:focus-visible`、超链接、进行中进度点/条、二课最低分刻度竖线 |
| `{colors.blue-2}` | `#174a75` | 蓝色按钮与链接的 hover / active 加深态 |
| `{colors.blue-tint}` | `#e3edf6` | 选中行微蓝底、生效筛选胶囊、自动加入 `.aj-tag`、选中方式卡片 |

### 2.3 深色站牌系（计划栏 / 点阵屏 / 深色抽屉头 / 落地页深色区）
| Token | 色值 | 职责 |
|---|---|---|
| `{colors.board}` | `#121513` | 计划栏、弹窗/抽屉/详情卡深色头、手机底栏 `.bar`、落地页 `.btn` 主钮/功能区 `.features`/放心用 `.trust`/小演示计划栏/迷你二课；常叠加 6×6px 点阵底纹（`radial-gradient(circle at 1.5px 1.5px, rgba(255,255,255,.045) 1px, transparent 1.4px) 0 0/6px 6px`） |
| `{colors.board-2}` | `#1b201c` | 深色面板内二级卡片底色（`.task-row`、`.tk`、`.fgroup`、`.oops`、`.demo-plan li`） |
| `{colors.board-line}` | `#2c332e` | 深色面板内 1px 细边、禁用按钮底、二课刻度轨道 |
| `{colors.board-line-2}` | `#4b544d` | 深色面板强描边（幽灵按钮 `.bb-ghost`、路线图空心节点、深色下拉框） |
| `{colors.on-board}` | `#ecefea` | 深色底主文字、浅底黑字按钮文字 |
| `{colors.on-board-2}` | `#a7afa9` | 深色底次级文字、副说明 |
| `{colors.on-board-3}` | `#7e8781` | 深色底弱化文字/图标（手机端为 `#8b948e`） |
| `{colors.amber}` | `#ffb020` | 入场券正面、点阵默认亮灯、深色主按钮底（配字 `{colors.amber-ink}` `#1d1505`）、深色 `.b-tag`/`.chip`、深色头左 3px 竖条、二课总分填充 |
| `{colors.amber-dim}` | `#b98319` | 点阵暗态（校准中/草稿暗屏）、部分完成/待核对计划栏 2px 描边、≤32px Logo 外圈、时间轴当前圆点外圈 |
| `{colors.red}` | `#ff5b48` | 深色提交中/急迫点阵、热态节点、计划失败 2px 描边、深色缺失红条（浅字提示配 `#ff9d8f`） |
| `{colors.green}` | `#45dc8a` | 深色成功点阵 `✓`、计划全成 2px 描边、二课达标/合格亮绿 |
| `{colors.led-off}` / `{colors.led-off-lit}` | `#232823` / `#3b4239` | 点阵灭灯圆点填充；全灭/未加载态 `data-tone="off"` 亮灯色 |

### 2.4 浅底语义色与 1px 语义描边
| 语义 | 主字/主色 | 浅底 Tint | 1px 语义描边 | 用途 |
|---|---|---|---|---|
| **成功 ok** | `{colors.ok}` `#146c43` | `{colors.ok-tint}` `#e1f3e9` | `{colors.line-ok}` `#b9dbc8` | 已登录胶囊、已报名记号、自动加入开关、推荐标签、已校准徽章 |
| **失败 bad** | `{colors.bad}` `#b63227` | `{colors.bad-tint}` `#fbe6e3` | `{colors.line-bad}` `#ebb4ad` | 失效胶囊、离线/登录失效横幅（深红字 `#7e2119`）、停止/危险按钮 `.btn-stop`/`.b-stop`、二课不合格 |
| **警告 warn** | `{colors.warn}` `#8f5600` | `{colors.warn-tint}` `#fff0d4` | `{colors.line-warn}` `#e9c98a` | 警示横幅（深棕字 `#6b4100`）、同抢 N 场徽标、时间冲突提醒、实践分文字、待确认胶囊 |

### 2.5 色彩分工与对比度红线
1. **浅底禁琥珀**：`{colors.amber}`（`#ffb020`）文字与大面积底色**严禁**直接放在 `{colors.hall}` 或 `{colors.paper}` 上（浅灰底对比度仅约 `1.7:1`）。浅底需要暖色强调时，必须降为 `{colors.warn-tint}`（`#fff0d4`）配 `{colors.warn}`（`#8f5600`）。
2. **浅底主钮黑、深底主钮琥珀、蓝只管选中**：浅底主操作按钮用 `{colors.ink}`；深底主操作按钮用 `{colors.amber}` 配 `#1d1505`；`{colors.blue}` 严禁拿来当常规装饰色。
3. **满员与待核对不用红色**：名额已满用中性色，含「待核对」的计划板外框用 `{colors.amber-dim}`，不替系统宣判失败；点阵屏琥珀色只代表时间与倒计时，不代表警告。
4. **对比度底线**：主要文字对比度须 `≥ 4.5:1`（WCAG AA）；法律条款阅读器深色头不用琥珀左竖线，改用中性半透明白线 `rgba(236,239,234,.28)`，按文档体排版。

---

## 3. Typography & Font Policy（字体栈、七档字号与子集规范）

### 3.1 三端字体加载策略
| 端 | 字体策略 | 理由与工程红线 |
|---|---|---|
| **桌面端** `local/ui/` | `local/ui/fonts/` 离线随包打包 `smiley-sans.woff2` 与 `inter.woff2`（`font-display: block`），附带 SIL OFL 1.1 许可 | 桌面窗体必须 **100% 离线可用**，严禁联网请求外部字体 CDN。 |
| **手机页** `local/ui/m/` | **不加载自定义字体**，正文直接退回系统微软雅黑/苹方，数字用 `Bahnschrift, "DIN Alternate"` | 省去约 1.5 MB 隧道/局域网传输体积，避免弱网阻塞。 |
| **落地页** `site/` | 由 `tools/site/subset_fonts.py` 生成裁切子集 `SmileySans-subset.woff2` 与 `Inter-subset.woff2`（`font-display: swap`） | 得意黑原包约 1.1 MB，子集必须 **≤ 150 KB**（当前 78.5 KB / 648 字），Inter 子集只含 ASCII + 标点（当前 73.9 KB / 106 字），并复制两份 OFL 许可到 `site/fonts/`。 |

### 3.2 字体使用规则与数字对齐
- **得意黑 `{typography.font-title}`**：单字重（`font-weight: 400`），**严禁额外加粗（`font-weight >= 600`）**。在桌面端**仅用于**顶栏品牌名 `.brand-name` 与计划栏大标题 `.b-title`；在落地页用于品牌、`h1`、`h2`、翻车卡与功能标题、票面主标题。
- **等宽数字对齐**：所有时钟、倒计时、开放时刻、计数、二课学分（`.num`、`.tl-t`、`.ms-val`、`steps time`）一律开启 `font-variant-numeric: tabular-nums`（桌面 `body` 全局开 `"tnum" 1`），数字跳动不得引起布局抖动。
- **手机输入框防缩放**：手机页所有表单输入（`.field input`、`.txt-in`、`.search input`、`.pair-in`）字号不得低于 `16px`（`1rem`），防止 iOS Safari 聚焦自动放大页面。

### 3.3 字号层级
- **桌面工作台七档字号**（除点阵与展示大字外，非等宽文字收敛在七档内）：
  - `11px`：辅助标签、时钟小标、同抢徽标、分段计数、日志行、键帽 `kbd`
  - `12px`：卡片二/三/四层、筛选胶囊、分组头、计划栏 `.b-tag`、设置副说明
  - `13px`：全局 `body` 默认基准（`line-height: 1.5`）、横幅、计划栏正文、二课类别名
  - `14px`：活动卡标题（`600/1.4`）、深色主按钮（`700`）、卡片倒计时、条款阅读正文（`1.75–1.8`）
  - `16px`：顶栏时钟数字、空态标题、引导卡标题、窄档时间轴时刻
  - `18px`：时间轴开放时刻（`600/1.1`, `letter-spacing: -0.025em`）、弹窗/抽屉深色头标题
  - `20px`：顶栏品牌名（得意黑 `400`, `letter-spacing: 0.03em`）、计划栏标题（注：宽档现代码 `.b-title` 为 `22px`）
  - **展示大字**：结果大数字 `48px/1`、步骤序号 `30px/1`、版本号 `24px/1`、详情卡大字 `22px`
- **手机遥控页**：`body` `14px/1.6`，辅助层级 `11 / 12 / 13 / 14 / 16 / 18px`，验证码输入 `20px`（`letter-spacing: 0.3em`），结果大数字 `44px/1`（`font-stretch: 85%`）。
- **落地页**：正文 `17px/1.75`（`≤ 640px` 降为 `16px`），`h1` `clamp(42px, 5.6vw, 70px)`（`line-height: 1.12`），`h2` `clamp(30px, 4vw, 40px)`（`line-height: 1.2`），二课小行 `h3` `clamp(26px, 3vw, 32px)`。

---

## 4. Layout & Responsive Behavior（三端布局与断点）

### 4.1 桌面端工作台（`local/ui/`）
- **窗口尺寸**：默认 `1280×820`，最小 `720×680`（逻辑像素；1920×1080 屏幕 100%/125% 半屏贴靠为 `960px / 768px` 宽，均落入中档）。
- **四档断点**：
  - **宽档**（`≥ 1040px`）：双栏并排——左侧时刻表 `flex: 1 1 auto` + 右侧计划栏固定宽 `25rem`（`400px`），栏间 `gap: 12px`，外边距 `--gutter: 16px`。
  - **中档**（`720px – 1039px`）：单栏时刻表 + 底部深色计划条 `.dock`（点「查看计划」切换全宽 `.board`）；顶栏按钮文字隐藏只留图标；`< 860px` 隐藏「北京时间」文字；`< 800px` 隐藏品牌文字只留图标（**不得在窄档改换第二个应用短名**）。
  - **窄档**（`< 720px`）：时间轴竖线贴左（`left: 11px`），开放时刻折至节点上方，详情卡 `.pop-card` 铺满去顶三角。
  - **矮档**（`height < 660px`）：点阵屏缩高至 `44px`（`max-width: 13rem`），计划栏内部滚动、主按钮钉底。
- **卡片容器查询**：`.list` 设为 `container: list / inline-size`，卡片第三层 `.l3.l3-4` 在 `> 45rem` 时呈一行四格，在 `≤ 45rem` 时自动切为两行两格。
- **骨架尺寸**：顶栏 `56px`（`≤ 720px` 高时 `50px`）；右侧抽屉 `.draw`（设置与我的二课互斥）宽 `min(34rem, 100vw)`；底部运行记录收起 `38px`、展开 `196px`；条款全文窗宽 `min(960px, 100vw - 32px)` 且内文列固定 `540px`。

### 4.2 手机遥控页（`local/ui/m/`）
- **单栏容器**：`max-width: 430px` 居中，`gap: 12px`，`overflow-x: hidden`；默认内距 `12px 12px calc(96px + env(safe-area-inset-bottom))`，`≤ 374px` 缩为 `10px 8px`。
- **Safe Area**：启用 `viewport-fit=cover`；页面底留白、固定底栏 `.bar`、Sheet 页脚 `.sh-f` 三处必须累加 `env(safe-area-inset-bottom)`。
- **最小触控目标**：主按钮、图标钮 `.ic`、输入框、选择框、列表折叠摘要一律 `≥ 44×44px`（`2.75rem`）；紧促次级按钮（告警内钮、chip、分段钮、单行「取消这一场」）为 `36px`（`2.25rem`），规则已选「撤掉」钮为 `32px`（`2rem`）。

### 4.3 落地页（`site/`）
- **容器与顶栏**：最大宽 `{breakpoints.landing-wrap}`（`1120px`），左右内边距 `24px`（`≤ 640px` 缩为 `18px`）。顶栏高 `72px`、`position: sticky; top: 0`；所有带 `id` 的区块与锚点标题设置 `scroll-margin-top: 88px` 避让吸顶顶栏。
- **响应收束**：
  - `≤ 960px`：首屏、流程区、二课、特性、下载行、SmartScreen 图解、页脚全部切为单列，翻车 4 卡 `.oops-grid` 收为 2 列，流程演示取消 sticky。
  - `≤ 640px`：顶栏只留品牌 + GitHub 链接（隐藏其余锚点），翻车卡收为 1 列，小演示切单列并隐藏顶部时钟。

---

## 5. Elevation, Shapes & Motion（圆角、层次与动效克制）

### 5.1 五档圆角刻度
禁止在刻度外随意写圆角数字：
- `{rounded.xs}` (`4px`)：小标签 `.b-tag` / `.chip` / `.state-tag` / `.tl-batch` / `.aj-tag` / `.flag`、键帽 `kbd`、复选框、落地页「翻车」微标与进度条
- `{rounded.sm}` (`6px`)：输入框、下拉框、分段项、行内小按钮、卡片第三层 `.l3`、提示条 `.note-*`、SmartScreen 蓝窗
- `{rounded.md}` (`8px`)：常规按钮 `.btn` / `.bb`、活动卡片 `.card-4l` / `.row`、计划栏票卡 `.tk` / `.task-row`、横幅 `.banner`、搜索框、抽屉内报错条
- `{rounded.lg}` (`12px`)：时刻表 `.table`、计划栏 `.board`、底部计划条 `.dock`、运行记录 `.logbar`、详情卡 `.pop-card`、筛选菜单 `.fmenu`、落地页截图框 `.shot`、手机端 `.sheet` 顶角（`12px 12px 0 0`）
- `{rounded.xl}` (`14px`)：原生对话框 `.dlg`、落地页大卡片（`.dl-list`、`.fgroup`、`.demo`、`.oops`、`.mini-score`、`.ss`）
- 特殊值：`{rounded.trust}`（`18px`，落地页桌面端 `.trust`）、`{rounded.ticket}`（`24px`，入场券 SVG 外角）、`{rounded.pill}`（`999px`，状态胶囊/筛选胶囊/开关）、`{rounded.circle}`（`50%`，状态点/`?` 钮/LED 圆点）、`0`（手机全宽吸底栏 `.bar`）

### 5.2 分层手法与三档阴影
- **以 1px 细边为主，拒绝大面积厚重阴影**：静止容器不加外阴影，浅底用 `1px solid {colors.line}` 或 `box-shadow: 0 0 0 1px {colors.line}`，深底用 `inset 0 0 0 1px {colors.board-line}`。
- **三档外投影**（只给悬停微浮、弹出层、模态层）：
  - `{shadows.sh-1}`：列表卡悬停、激活分段项
  - `{shadows.sh-2}`：浮层详情卡 `.pop-card`、筛选菜单 `.fmenu`、冲突气泡 `.tipb`、引导卡 `.tour-card`
  - `{shadows.sh-3}`：对话框 `.dlg` 与右侧抽屉 `.draw`（抽屉另加 `-1px 0 0 {colors.line-2}`）
- **焦点环规范**：浅底元素聚焦使用 `2px solid {colors.blue}`（`outline-offset: 2px~3px`），输入框聚焦描边变 `{colors.blue}` 加 `0 0 0 3px rgba(30,90,140,.18)`，输入出错使用 `0 0 0 3px rgba(182,50,39,.14)`；深色板内元素（计划栏、底栏、小演示提交钮、迷你二课）聚焦环一律切为 `{colors.amber}`。焦点框不写死圆角，跟随元素自身圆角。

| 控件按下态 `:active` | 背景 / 阴影取值 |
|---|---|
| 浅底实心主钮 / 描边钮 | `#0d1013` + `inset 0 1px 2px rgba(0,0,0,.35)` / `#e9edf1` + 边框 `#a9b3bc` |
| 浅底幽灵钮 / 危险红钮 | `rgba(26,31,36,.12)` / `#82231b` |
| 深底琥珀主钮 / 深底描边钮 | `#eea213` + `inset 0 1px 2px rgba(0,0,0,.25)` / `rgba(255,255,255,.12)` |

### 5.3 动效与降级
- **应用内交互节奏**：悬停/按下/勾选/菜单入场 `{motion.fast}`（`120ms`）；弹窗入场 `{motion.in}`（`160ms`, `scale(.985)→1`）；抽屉滑入 `{motion.drawer}`（`200ms ease-out`, `translateX(24px)→0`）；**关闭一律无退出动画**。
- **落地页动效禁区**：整页**仅首屏三张入场券**打开时自动倒数 3 秒并依次盖章（点票或「再看一遍」可重放），其余交互演示与二课刻度尺必须用户点击才动，不加抽票/撕票/滚动视差特效。
- **系统减弱动画（`prefers-reduced-motion: reduce`）**：应用内将全部动画与过渡压至 `.01ms` / `none`；落地页直接绘制 `00:00` 并停留在三张票都已盖章的静态终态（`.stamped.s1.s2`）。

---

## 6. Signature Components（核心组件配方）

### 6.1 跨端核心件：5×7 点阵倒计时屏（LED）与深色计划板 `.board`
- **点阵屏规格**（`local/ui/led.js`、`local/ui/m/styles.css`、`site/landing.js`）：
  - 5×7 SVG 或等比 CSS 网格；点距 `1` 单位，点半径 `0.36`，字符间距 `1` 列；字库包含 `0–9`、`-`、空格（5×7），`:`（1×7），`✓`、`✕`（7×7），「我的二课」动态补 `.`（1×7）。
  - 灭灯点 `{colors.led-off}`（`#232823`）**必须全部渲染**，确保数字变更不跳宽。
  - 五色档：`amber`（默认倒数/时间/未达标二课总分，带 `drop-shadow(0 0 3px rgba(255,176,32,.55))`）、`dim`（校准中/草稿暗屏/加载 `--.-`）、`red`（最后 10 秒/提交中/失败 `✕`，带 `rgba(255,91,72,.6)`）、`green`（全成功 `✓`/达标二课总分，带 `rgba(69,220,138,.5)`）、`off`（无时间/条款未同意，亮灯色 `#3b4239`）。
  - 手机配对点阵输入板：6 位配对码按 `3+空格+3` 居中排布，未填位显示 `-`，光标位脉冲闪烁并自动跳过空格位，透明 `<input>` 覆盖在点阵屏上实现「点屏幕即输入」。
- **深色计划板 `.board`**：`{colors.board}` 叠 6×6 点阵底纹 + `{rounded.lg}` + `inset 0 0 0 1px {colors.board-line}`；顶部左置 `.b-tag` / `.chip`（高 `22–28px`，圆角 `4–5px`，底 `rgba(255,176,32,.13)`，琥珀圆点 + 琥珀字），终态切 `2px` 内描边（全成 `{colors.green}` / 全败 `{colors.red}` / 部分或待核对 `{colors.amber-dim}`）。

### 6.2 桌面工作台特色件（`local/ui/`）
- **顶栏三胶囊 + `.pop-card` 详情卡**：北京时间、登录态、手机访问状态（开启时才露）各成独立 `32px` 圆胶囊；点击弹出 `22rem` 宽 `.pop-card`（统一深色头 `.sc-h` + 白色明细行 `.sc-rows`，宽 ≥ 720px 带 12px 顶边指向三角）。顶部持续提示横幅（`.banner`）一次只显一条（9 级优先级）。
- **活动时间轴与固定四层卡片 `.card-4l`**：
  - 左侧 `80px` 开放时刻列 + `2px` 竖线 + `12px` 四态节点（已开放实心橙 `#d96b00`、下一批琥珀带光圈、等待空心灰、待公布虚线）；同刻 ≥ 2 场未开放标 `{colors.warn-tint}`「同抢 N 场」；「现在 HH:MM」为 `1.5px` 橙线 `#e07b12`。
  - 卡片四层严格固定：`.l1`（15px 勾选框 / 已报名绿圆勾 / 已截止灰圆杠 + 活动名最多 2 行 + `19px` `?` 简介钮 + 实践分｜虚拟工资合体徽标 `.rw`）→ `.l2`（类型 7×7 方点标签 + 报名模式 + 退报规则 + 截止时刻 + 右侧倒计时/状态；撞时间标 `1px dashed {colors.ink-3}` `.state-clash` 并支持 `384px` 冲突时间轴气泡 `.tipb`；规则已选挂蓝底 `.aj-tag` 与 `2px` 蓝框）→ `.l3`（四格：举办/地点/签到/签退）→ `.l4`（冲突/睡眠错过/同步中/取消二次确认区）。
- **计划栏结果态**：`48px/1` 等宽大数字 `.stats`（只显非零项，按固定顺序：已报名 / 名额已满 / 报名未成功 / 错过了 / 待核对 / 已取消），运行中支持竖排五站路线图 `.route`（本次启动 → 准备好提交 → 原定开放 → 本次尝试截止 → 向学校核对）。
- **我的二课抽屉**：深色成绩条配 `46px` 点阵总分 + 总分刻度尺（`{colors.amber}` 填充，学校及格线 `#8fc1ec` 竖线，我的目标 `#ffffff` 竖线，两线均未设时不画尺）+ 八类四列横条（缺分条用 `{colors.bad}` 红条 + `--blue` 最低分竖线，合格项用 `14px` 绿圆勾）。

### 6.3 手机遥控页特色件（`local/ui/m/`）
- **底部吸底操作条 `.bar`**：全宽固定底栏（无圆角，`safe-area`），深色点阵底；常规态左两行状态 + 右单一主钮（断网不禁用停止/刷新）；结果态切换为 `.bar.stack` 纵排双钮（「重新选择未成功的场次」+「完成，回到活动列表」）。
- **单实例底部 Sheet + 确认槽 `#confirm-panel`**：一次只开一张 Sheet（`max-height: 88%`，上圆角 `12px`），人工重登验证中锁死关闭钮；所有危险/关键确认一律走 Sheet 内双钮确认槽（左白 `.b-line` + 右红 `.b-stop`），**禁止原生 `window.confirm()`**。
- **6 档严格互斥告警优先链**：离线 > 条款未同意 > 登录失效 > 电脑列表失败 > 时钟待校准 > 配对成功，同一时刻只亮最高优先级一条。

### 6.4 落地页特色件（`site/`）
- **首屏三张叠放入场券 SVG（`#ticket`）**：`600×428` 视图框，三张 `600×340` 入场券纵向各错 `44px`，色阶由后到前 `#E29A1C → #F2A81E → #FFB020`，后两张用 `clipPath` 只露票头；前票右存根嵌 `128×72` 点阵屏，倒数 3 秒后盖墨黑对勾，后两张依次翻为「已提交」。
- **可动手小演示（`#demo`）**：进场预选 13:00 两场，立刻演示「宿舍文化节布置」被虚线拦住撞时间；点开始后快进 5 秒倒数，其中一场刻意演示「没回应，重试…」后第 2 次报上。
- **翻车 4 卡（`.oops-grid`）+ 折叠 12 项**：深黑区用 4 个真实翻车场景（首卡为「整点页面转圈打不开 → 不等页面，到点直接提交」）讲透核心价值，完整 12 项收进 `<details>` 折叠。
- **二课迷你刻度尺（`#mini-score`）**：用真实数据痛点（总分 83.0 已过 60 分线，但思想成长、就业创业各差 2 分导致不合格）做成可点 `+2 分` 互动条，补满转绿且明确只写「八类都到最低分了」。
- **SmartScreen 两步蓝框（`.ss-win`）**：用 `#0b5cad` 模拟 Windows Defender 蓝窗，挂 `1`「更多信息」、`2`「仍要运行」琥珀圆标，说明未买代码签名原因并引向 GitHub 源码与 SHA-256。
- **手机端降级与三级复制兜底**：非 Windows PC 或 `?as=phone` 隐藏全部 `.exe`/`.zip` 下载入口，提示发给「文件传输助手」并引向 `#remote`；复制内容带引导语，依次走 `navigator.clipboard` → `document.execCommand` → 就近展开只读 `.copy-box` 全选。
- **OG 分享图**：1200×630 无头渲染（`docs/images/og-card.png` → `assets/og.png`），仅保留品牌、左标题与右三张已盖章入场券，不含用户界面数据。

---

## 7. Copywriting & Honesty Boundaries（文案口径与诚实边界）

### 7.1 口语化与字数红线（桌面端 & 手机端 & 落地页共用）
- **语态**：中文、第二人称「你」、口语短句；不用「请 / 您」，不堆感叹号，不用公文腔（勿 / 此 / 即刻 / 非 / 曾 / 期间 / 关乎）。
- **去技术黑话**：不用「token / 接口 / 子进程 / 退出码 / API / WebView」；错误提示必须回答两件事——「发生了什么 + 现在能做什么」。
- **字数上限与统一用词**：
  - 桌面横幅标题 **≤ 10 字**、说明 **≤ 28 字**；设置副标题 **≤ 24 字**；日期前缀统一 `MM-DD`。
  - **标准用词**：`重新登录`（不用重登）、`自动登录`、`刷新`（不用刷新状态）、`报名计划`、`待核对`、`直接提交`（不用直发）、`页面点击`、`名额已满`（不用没抢到）。

### 7.2 诚实与安全边界（严禁越过）
1. **匿名学校**：任何界面、截图、落地页、文案、Meta 标签**严禁出现真实学校名及简称**，落地页也**不得使用「目标学校」这类工程叫法**，统一写「给专升本同学用的二课报名小工具」。
2. **四类活动固定顺序**：筛选列表与规则设置中，学校固定四类活动按**思想成长 → 实践学习 → 就业创业 → 宿舍文化**排列，即使当前列表为空也保留顺序；学校新类型照显，缺类型算「其他」。
3. **二课成绩只认学校**：合格与否永远以学校返回为准（空值按不合格），不替学校下「合格」结论，不判断奖学金；最低分与目标分明示为用户自填；只在电脑端点击才查、仅存内存不落盘、不上手机/飞书/日志。
4. **独立北京时间不可冒充**：时钟不可用时显示 `待校准` / `--:--:--` 并禁止开始报名；手机页严禁用本机墙钟 `Date.now()` 推算开放状态或倒计时。
5. **不编造数字与评价**：落地页一律写整秒（如 `13:00:00`），不编精确毫秒数或夸大成功率；在拿到真实反馈与接入真实统计前，不写虚假用户评价与下载数。
6. **四种空态与状态不混用**：筛选空 / 学校 0 场 / 未加载 / 组件缺失严格区分，学校 0 场须注明「这不是登录问题」；网络超时归「暂时无法确认」，绝不说成登录过期；登录胶囊不显示剩余时长；学校返回的活动简介/面向范围字符串严禁拼入 `innerHTML`（统一走 `textContent`）。
7. **只服务本人与可控自动加入**：绝不做多账号、批量占位或代他人报名；只能提交用户明确指定的场次或经确认开启的自动加入规则选中的场次，且规则选中的每一场在提交前必须通知用户并留出撤销时间。

---

## 8. Do's and Don'ts（AI 编码护栏）

### Colors
- **Do**：浅底主按钮用 `{colors.ink}`；深底主按钮用 `{colors.amber}` 配 `#1d1505`；语义边框统一使用 `{colors.line-ok}` / `{colors.line-warn}` / `{colors.line-bad}` / `{colors.board-line-2}`。
- **Don't**：**绝不在浅灰/白底直接使用 `{colors.amber}` 文字**；绝不用彩色渐变背景或霓虹发光；绝不给「名额已满」或「待核对」标红色。

### Typography
- **Do**：所有数字、时刻、倒计时开启 `tabular-nums`；桌面端文字收敛在七档字号（`11/12/13/14/16/18/20`）；得意黑只设 `font-weight: 400`。
- **Don't**：绝不给得意黑加粗；绝不把得意黑套用到卡片标题或正文中；手机输入框绝不低于 `16px`。

### Components & Interaction
- **Do**：桌面宽档保证左侧时刻表 + `25rem` 计划栏双栏无横向滚动条；手机端主触控目标 `≥ 44px` 且三处落 `env(safe-area-inset-bottom)`；确认操作桌面走页内/弹窗、手机走 Sheet 确认槽。
- **Don't**：绝不用原生 `window.confirm()` / `alert()`；绝不做窗口内浮动 Toast；做决定的弹窗绝不放右上角 `×`；手机端绝不提供「取消已报名」写操作；落地页绝不在首屏票叠之外再加自动动画。

### Copywriting & Honesty
- **Do**：在手机端隐去桌面 `.exe` 下载链接并引导到「文件传输助手」和手机遥控；落地页动态读取 GitHub 最新版资产并缓存 30 分钟。
- **Don't**：绝不在静态 HTML 里写死版本号和安装包大小；绝不编造毫秒耗时、用户好评或代报多账号功能。

### Engineering & Build
- **Do**：前端修改保持零打包器、零外部 CDN、纯原生 HTML/CSS/JS；修改 `site/` 文案后重跑 `subset_fonts.py` 并运行 `build_site.py` 四项自检；提交前确保 `SCHOOL_ORIGIN` 主机名零泄露。
- **Don't**：绝不把桌面 `local/ui/styles.css` 与落地页 `site/landing.css` 混为一谈；绝不违反 `tools/code_shape/` 的模块层规则与大小基线。

---

## 9. Agent Workflow & Known Gaps（使用指引与已知细微差异）

### 9.1 Agent 修改界面工作流
1. **每次聚焦单个组件**：先确认所属端（桌面 `local/ui/` / 手机 `local/ui/m/` / 落地页 `site/`），引用本文件的 token 名与对应文件里的真实 CSS 变量（**注意三端独立维护各自 CSS，未共用构建管线**）。
2. **先核原型与决策**：桌面端工作台改动须对照 `docs/UI_SPEC.md`、决策 014/017/020/022 与 `design/specs/component-polish.md`；落地页修改须**先改定稿原型 `design/prototype/landing-2026-12/`，再同步到 `site/`**。
3. **渲染与验证基准**：正式桌面窗体内核为 **Windows Edge / WebView2（Chromium 110+）**，断行与显示以 Edge 为准，100%/150% DPI 缩放下无重叠与横向溢出。
4. **落地页改字必检**：改动 `site/index.html` 或 `site/landing.js` 后，先跑 `py -3.12 tools/site/subset_fonts.py --src design/prototype/workbench-2026-11/fonts`（确保得意黑子集 `≤ 150 KB`），再跑 `py -3.12 tools/site/build_site.py` 过本地引用、字符覆盖、`SCHOOL_ORIGIN` 脱敏与禁止产物四项自检。

### 9.2 已知存量细微差异（如实记录，不擅自「顺手统一」）
| 差异项 | 桌面端 `local/ui/styles.css` | 手机端 `local/ui/m/styles.css` | 落地页 `site/landing.css` | 说明 |
|---|---|---|---|---|
| 常规细边框 `--line` | `#dde3e8` | `#dde3e8` | `#d3dae0` | 落地页大厅灰底上边线略深一档，保持现状 |
| 深色三级弱化字 | `--on-board-3: #7e8781` | `--on-3: #8b948e` | 直接写 `#7e8781` | 手机户外强光下三级字略提亮，属有意为之 |
| 计划栏标题 `.b-title` 字号 | 宽档代码 `22px`（窄/矮档 `20px`） | `16px` (`1rem`) | 演示标题 `22px`（`demo-count`） | `component-polish.md` 记为 `20px` 档，宽档实装为 `22px` |
| 字体加载方式 | `local/ui/fonts/` 完整离线包 | 不加载（系统字体） | `site/fonts/` 按字符裁切子集 | 按传输成本与离线要求分端设计，不可互换 |
