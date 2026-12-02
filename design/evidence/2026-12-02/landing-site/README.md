# 落地页组装后冒烟台账（2026-12-02）

对 `dist/site/`（经 `py -3.12 tools/site/build_site.py` 组装）起本机回环 `http.server`，以系统 Edge 无头模式在 1440px 与 390px 两个视口逐项冒烟。截图保存在本目录（按 `.gitignore` 的 `/design/evidence/**/*.png` 不入库）。

## 字体子集与组装自检

- **字体子集**（`py -3.12 tools/site/subset_fonts.py --src design/prototype/workbench-2026-11/fonts`）：
  - 得意黑（`SmileySans`）：`1123.9 KB -> 78.5 KB`（648 字符，低于 150 KB 上限）
  - `Inter`：`344.0 KB -> 73.9 KB`（106 字符）
- **正常组装**：`py -3.12 tools/site/build_site.py` 退出码 `0`，四项自检（本地引用、字体字符覆盖、站点地址脱敏、禁止产物）全 `[OK]`，组装 15 个文件到 `dist/site/`。
- **负面自检 1（删 `phone.png`）**：临时副本删除 `phone.png` 后运行 `build_site.py`，退出码 `1`，报 `[FAIL] [本地引用] 引用缺失：assets/phone.png`。
- **负面自检 2（加入子集外字符）**：临时副本往 `index.html` 加入子集外字符 `龘` 后运行 `build_site.py`，退出码 `1`，报 `[FAIL] [字体字符覆盖] 字体子集缺少 1 个字符（示例：龘），请重跑 py -3.12 tools/site/subset_fonts.py`。

## 冒烟清单结论

| # | 项目 | 视口 / 模式 | 结果 | 说明 |
|---|---|---|---|---|
| 1 | 首屏三张票倒数盖章 | 1440px `?as=pc` | 通过 | 初始未盖章，倒数结束 `.ticket.stamped.s1.s2` 到位，无水平溢出；见 `desktop-1440-hero.png` |
| 2 | 顶栏吸顶下载按钮 | 1440px `?as=pc` | 通过 | 顶栏 `.btn-sm` 可见，链接随最新 Release 更新 |
| 3 | 小演示预选、冲突拦截、倒数重试与重来 | 1440px `?as=pc` | 通过 | 进场预选 `a`/`b`、`c`（宿舍文化节布置）虚线拦截提示撞时间、开始按钮可用；点开始后简历门诊先显「没回应，重试…」再变「第 2 次提交报上，13:00:01」；点「重来一遍」复原；见 `desktop-1440-demo.png` |
| 4 | 我的二课刻度尺互动 | 1440px `?as=pc` | 通过 | 点两下 `+2 分` 后顶部总分 `83.0 -> 87.0`、两行转绿、提示「八类都到最低分了」，点「重来」还原 `83.0`；冒烟初轮发现 `site/landing.js` 笔误 `add.dataset.cat`，已改为 `add.dataset.add` 并复验通过；见 `desktop-1440-score.png` |
| 5 | 在线读取最新 Release 与 30 分钟缓存 | 1440px `?as=pc` | 通过 | 本机匿名请求直连时遇到 GitHub 出口限流 `403`，页面安静回落至 Releases 页、零页面报错；用 `gh api` 实取当版 `v1.4.1` JSON 回放验证：三个下载链接全部解析为 `/releases/download/v1.4.1/...` 直链，首屏显示 `1.4.1 安装版 50.4 MB，今天更新，需要 Windows 10 或 11（64 位）。`，刷新页面命中 `localStorage` 缓存（`api_hits=0`）；见 `desktop-1440-download.png` |
| 6 | 离线兜底与无写死版本号 | 1440px `?as=pc&offline=1` | 通过 | 三个下载链接均保持 `/releases/latest`，`#hero-ver` 仅显示系统要求，DOM 不含写死的 `1.4.1`，控制台 0 报错 |
| 7 | 手机态与剪贴板拦截兜底 | 390px `?as=phone&offline=1` | 通过 | 首屏切换为「复制网页地址」，底部下载区不出现下载按钮，无水平溢出；模拟 `clipboard.writeText` 抛错且 `execCommand` 返回 `false` 后，首屏与底部按钮各自就近展开 `.copy-box` 只读框并填入带网址说明，控制台 0 报错；见 `phone-390-hero.png`、`phone-390-download.png` |
| 8 | 减少动态效果 | 1440px `reduced_motion=reduce` | 通过 | 进场即停在三张票都盖好章的样子（`stamped/s1/s2` 全就绪）；见 `reduced-motion.png` |

## 本目录截图文件（未入库）

- `desktop-1440-hero.png`
- `desktop-1440-demo.png`
- `desktop-1440-score.png`
- `desktop-1440-download.png`
- `phone-390-hero.png`
- `phone-390-download.png`
- `reduced-motion.png`
