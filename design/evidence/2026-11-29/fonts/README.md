# 字体方案（E 方案）取证

- **日期**：2026-11-29
- **基线**：决策 014 的 2026-11-28 C2 精细化修订之后；原型 `design/prototype/workbench-2026-11/` 的 Fonts 画板第 E 套与 `Main.dc.html` 开头三个字体变量。
- **结论**：界面英文与数字换 Inter、标题换得意黑，中文仍走系统微软雅黑 UI；手机页 `local/ui/m/` 不换字体。时间轴时间字不碰圆点，倒计时与顶栏时间不换行，计划栏大标题不被截断。

## 复现

```powershell
py -3.12 design/evidence/2026-11-29/fonts/scripts/capture_fonts.py
```

脚本复用 `design/evidence/2026-11-28/c2-polish/scripts/capture_c2.py` 的静态服务、演示态注入与截图函数，只挑字体核对要用的镜头；不连外网，不读真实配置。PNG 不入库，留在本机比对。

## 成对截图对照

| 程序侧 | 原型画板 | 看什么 |
|---|---|---|
| `Main-app.png`（1280×800） | `Main-proto.png` | 品牌名与计划栏大标题的得意黑；时间轴时间字与圆点的间距；倒计时与顶栏 HH:MM:SS 单行 |
| `Running-app.png` | `Running-proto.png` | 运行中点阵倒计时与任务卡时间不换行 |
| `Result-app.png` | `Result-proto.png` | 结果页数字与统计格不跳宽 |
| `PopClock-app.png` | `PopClock-proto.png` | 时间卡点阵时分秒、日期与明细行不溢出 |
| `PreWarn-app.png` | `PreWarn-proto.png` | 开始前提醒分组卡与按钮文字不溢出 |
| `MediumFull-app.png`（720×800） | `MediumFull-proto.png` | 最窄电脑窗口顶栏单行、计划栏大标题不截断 |

字体文件与许可证在 `local/ui/fonts/`，四个文件的 sha256 由 `local/tests/screens/test_ui_main_window.py` 的字体契约用例守着。
