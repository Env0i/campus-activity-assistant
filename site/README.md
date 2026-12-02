# Admit 落地页源码（site/）

本目录是 GitHub Pages 发布的落地页源码，页面视觉、文案与交互以定稿原型 [design/prototype/landing-2026-12/](../design/prototype/landing-2026-12/README.md) 为 1:1 基准。以后修改页面先改原型，再同步回本目录。

## 本机组装与预览

本目录只放 HTML、CSS、JS 与字体子集；截图、图标与分享图在组装时由脚本从 `docs/images/` 和 `design/brand/` 复制进来，不在此处重复入库。

在仓库根运行：

```bash
py -3.12 tools/site/build_site.py
py -3.12 -m http.server 8792 --bind 127.0.0.1 --directory dist/site
```

然后打开 <http://127.0.0.1:8792/>：

- 加 `?as=phone` 或 `?as=pc` 强制切换手机/电脑态；
- 加 `?offline=1` 跳过 GitHub 最新版本接口，检查离线兜底；
- 正常打开时会自动读取 GitHub 最新 Release 并缓存 30 分钟，将下载按钮更新为对应资产直链与大小。

## 改字后重跑字体子集

`site/fonts/` 中的得意黑与 Inter 为按页面实际字符裁剪的子集。修改 `site/index.html` 或 `site/landing.js` 中的文字后，若引入了新字符，`build_site.py` 的字符覆盖自检会报错拦截；此时重跑字体子集脚本即可：

```bash
py -3.12 tools/site/subset_fonts.py --src design/prototype/workbench-2026-11/fonts
```

依赖 `fontTools` 与 `brotli`（已在 `requirements-dev.txt` 固定版本，仅用于开发期）。
