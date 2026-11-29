# -*- coding: utf-8 -*-
"""字体方案（E 方案）取证：真实 local/ui 的六张界面与原型同名画板成对截图。

复用 2026-11-28 C2 那份采集脚本的服务、注入与截图函数，只挑字体核对要用的镜头：
1280×800 的主界面、运行中、结果、时间卡、开始前提醒，720×800 的 MediumFull。
不写主机路径、不连外网、不读真实配置。

用法：py -3.12 design/evidence/2026-11-29/fonts/scripts/capture_fonts.py
"""
# @author Author
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE.parent
REPO_ROOT = Path(__file__).resolve().parents[5]
SOURCE = REPO_ROOT / "design" / "evidence" / "2026-11-28" / "c2-polish" / "scripts" / "capture_c2.py"


def load_capture():
    """把上一批的采集脚本当模块导入：函数与常量都直接复用。"""
    spec = importlib.util.spec_from_file_location("capture_c2", SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules["capture_c2"] = module
    spec.loader.exec_module(module)
    module.OUT_DIR = OUT_DIR
    return module


def capture_app_wide(cap, browser, items) -> None:
    """1280×800：时间卡、开始前提醒、主界面、运行中、结果五张。"""
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    page = ctx.new_page()
    page.add_init_script(cap.make_desktop_init_script(cap.make_bootstrap(items)))
    page.goto("http://127.0.0.1:%d/index.html" % cap.UI_PORT, wait_until="networkidle")
    cap.wait_ready_desktop(page)
    page.wait_for_timeout(2000)
    cap.inject_sleep_missed(page)
    page.wait_for_timeout(120)

    cap.open_clock_card(page)
    cap.assert_clock_card_clean(page, "PopClock")
    cap.shot(page, "PopClock-app.png")
    cap.close_cards(page)

    page.evaluate("""() => {
      S.online = false;
      S.retryPolicy.retry_for_s = 0;
      if (typeof render === "function") render();
    }""")
    cap.set_credential(page, saved=True, ocr_ready=True)
    cap.select_items(page, ["act-soon-2", "act-no-close"])
    page.evaluate("() => { if (typeof paintChecks === 'function') paintChecks(); }")
    page.wait_for_timeout(150)
    cap.assert_tickets_visible(page, "PreWarn")
    cap.shot(page, "PreWarn-app.png")

    page.evaluate("""() => {
      S.online = true;
      S.retryPolicy.retry_for_s = 120;
      S.selected = new Set(["act-soon-1", "act-later-clash", "act-no-close"]);
      if (typeof render === "function") render();
    }""")
    cap.set_phone_state(page, "connected")
    page.mouse.move(0, 0)          # 移开鼠标，撤掉悬停打开的状态卡
    page.wait_for_timeout(300)
    cap.close_cards(page)          # 主界面取景不留任何状态卡浮层
    page.wait_for_timeout(120)
    cap.shot(page, "Main-app.png")

    page.evaluate("""() => {
      window.setBusy(true);
      S.plan.id = "plan-evidence";
      S.plan.status = "running";
      S.plan.gen = 1;
      S.plan.source = "";
      S.plan.tasks = new Map([
        ["tk-1", { task_id: "tk-1", activity_id: "act-soon-1", status: "waiting", attempts: 0,
                   sign_start: "2026-11-06 14:00:00", signup_mode: "pre_register", path: "direct" }],
        ["tk-2", { task_id: "tk-2", activity_id: "act-later-clash", status: "waiting", attempts: 0,
                   sign_start: "2026-11-06 16:30:00", signup_mode: "instant_signup", path: "direct" }],
        ["tk-3", { task_id: "tk-3", activity_id: "act-no-close", status: "waiting", attempts: 0,
                   sign_start: "2026-11-06 16:30:00", signup_mode: "pre_register", path: "direct" }],
      ]);
      if (typeof render === "function") render();
    }""")
    page.wait_for_timeout(200)
    assert page.evaluate("() => document.querySelectorAll('#route .stn').length") >= 5
    cap.shot(page, "Running-app.png")

    page.evaluate("""() => {
      window.setBusy(false);
      S.busy = false;
      S.plan.status = "partial";
      S.plan.tasks = new Map([
        ["tk-1", { task_id: "tk-1", activity_id: "act-soon-1", status: "success", attempts: 1,
                   sign_start: "2026-11-06 14:00:00", signup_mode: "pre_register", path: "direct",
                   last_reason: "报名成功" }],
        ["tk-2", { task_id: "tk-2", activity_id: "act-later-clash", status: "failed", attempts: 2,
                   sign_start: "2026-11-06 16:30:00", signup_mode: "instant_signup", path: "direct",
                   stop_reason: "unconfirmed" }],
      ]);
      S.selected.delete("act-soon-1");
      S.resultOpen = true;
      if (typeof syncResultSelection === "function") syncResultSelection();
      if (typeof render === "function") render();
    }""")
    page.wait_for_timeout(200)
    assert page.evaluate("() => document.querySelectorAll('#plan-stats div').length") >= 2
    cap.shot(page, "Result-app.png")
    ctx.close()


def capture_app_medium(cap, browser, items) -> None:
    """720×800：最窄电脑窗口的整页（顶栏单行、计划栏标题不截断）。"""
    ctx = browser.new_context(viewport={"width": 720, "height": 800}, device_scale_factor=1)
    page = ctx.new_page()
    page.add_init_script(cap.make_desktop_init_script(cap.make_bootstrap(items)))
    page.goto("http://127.0.0.1:%d/index.html" % cap.UI_PORT, wait_until="networkidle")
    cap.wait_ready_desktop(page)
    page.wait_for_timeout(2000)
    page.evaluate("() => { window.applyBand(); }")
    page.evaluate("""() => {
      S.login.auto = { state: "backoff", block: "", retryInS: 540, at: performance.now() };
      S.login.ok = false;
      S.login.result = "expired";
      if (typeof paintLogin === "function") paintLogin();
      const st = window.PhonePanel && window.PhonePanel.state;
      if (st) {
        st.running = true; st.link = "disconnected"; st.paired_count = 1; st.live_session = true;
        st.channel = "tailscale"; st.last_contact_ago_s = 540;
      }
      if (typeof paintStatusCards === "function") paintStatusCards();
      S.selected = new Set(["act-soon-1"]);
      if (typeof render === "function") render();
    }""")
    page.wait_for_timeout(200)
    cap.assert_topbar_single_line(page, "MediumFull")
    cap.shot(page, "MediumFull-app.png")
    ctx.close()


def main() -> None:
    cap = load_capture()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old_png in OUT_DIR.glob("*.png"):
        old_png.unlink()
    items = cap.build_activities()
    ui_httpd, cap.UI_PORT = cap.start_server(cap.UI_DIR)
    proto_httpd, cap.PROTO_PORT = cap.start_server(cap.PROTO_DIR)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                capture_app_wide(cap, browser, items)
                capture_app_medium(cap, browser, items)
                cap.run_proto_side(browser)
            finally:
                browser.close()
    finally:
        ui_httpd.shutdown()
        proto_httpd.shutdown()
    pngs = sorted(p.name for p in OUT_DIR.glob("*.png"))
    print("captured", len(pngs), "files:", ", ".join(pngs))


if __name__ == "__main__":
    main()
