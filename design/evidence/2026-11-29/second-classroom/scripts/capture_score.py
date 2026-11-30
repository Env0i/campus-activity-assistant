# -*- coding: utf-8 -*-
"""决策 020「我的二课」证据：真实 local/ui 注入假桥接，与原型 Score 画板成对截图。

照 2026-11-28 c2 证据同一套做法：本机回环静态服务托管真实 local/ui 与原型目录，
Playwright 驱动系统 Edge 无头截图。程序侧只注入脱敏编造的成绩；不连外网、不读
真实配置、不写临时目录路径。差一点的地方写在同目录 README 的差异表里。

用法：py -3.12 design/evidence/2026-11-29/second-classroom/scripts/capture_score.py
"""
# @author Author
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve()
OUT_DIR = HERE.parent.parent
REPO_ROOT = HERE.parents[5]
UI_DIR = REPO_ROOT / "local" / "ui"
PROTO_DIR = REPO_ROOT / "design" / "prototype" / "workbench-2026-11"
C2_SCRIPT = REPO_ROOT / "design" / "evidence" / "2026-11-28" / "c2-polish" / "scripts" / "capture_c2.py"

TERMS = [
    {"year": "2026-2027", "term_name": "第一学期", "current": True},
    {"year": "2025-2026", "term_name": "第二学期", "current": False},
]
CURRENT = "2026-2027 第一学期"
PREV = "2025-2026 第二学期"
# 当前学期：学校及格线 60、八类里只填三门最低分，我的目标 90（与原型 Score 画板同一份数）
GOALS = {"by_term": {CURRENT: {"school": {"total": 60, "categories": {"sxcz": 10, "jycy": 6, "jshj": 4}},
                              "target": 90}}}

CATEGORIES = [
    {"key": "sxcz", "name": "思想成长", "score": 8.0, "passed": False},
    {"key": "sjxx", "name": "实践学习", "score": 21.0, "passed": True},
    {"key": "jycy", "name": "就业创业", "score": 4.0, "passed": False},
    {"key": "sswh", "name": "宿舍文化", "score": 16.0, "passed": True},
    {"key": "ydjk", "name": "运动健康", "score": 30.0, "passed": True},
    {"key": "jshj", "name": "竞赛获奖", "score": 0.0, "passed": True},
    {"key": "zttg", "name": "主题投稿", "score": 4.0, "passed": True},
    {"key": "xqzj", "name": "学期总结", "score": 0.0, "passed": True},
]

ITEMS = {
    "bonus": [
        {"type": "思想成长", "name": "主题讲座：青年与时代", "points": 2.0},
        {"type": "实践学习", "name": "校园开放日志愿服务", "points": 3.0},
        {"type": "就业创业", "name": "简历门诊：一对一改简历", "points": 2.0},
        {"type": "宿舍文化", "name": "宿舍文明月评比", "points": 2.0},
    ],
    "minus": [{"type": "实践学习", "name": "活动未签退", "points": 1.0}],
}

ACTIVITIES = [
    {"name": "人工智能与未来职业", "type": "实践学习", "date": "11-05", "points": 2.0},
    {"name": "志愿服务培训", "type": "实践学习", "date": "11-06", "points": 4.0},
    {"name": "就业指导午间沙龙", "type": "就业创业", "date": "11-08", "points": None},
    {"name": "学术诚信专题报告", "type": "思想成长", "date": "11-02", "points": 1.0},
]

UI_URL = ""
PROTO_URL = ""


def load_c2():
    """按路径加载 c2 证据脚本，复用它的静态服务与溢出断言。"""
    spec = importlib.util.spec_from_file_location("capture_c2", C2_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C2 = load_c2()


def score_payload(report: bool = True) -> dict:
    """假桥接返回的成绩：总分 83、八类两门不合格，与原型 Score 画板同一份数。"""
    data = {
        "ok": True,
        "terms": TERMS,
        "term": CURRENT,
        "queried_at": "14:20",
        "report": None,
        "items": {"bonus": [], "minus": []},
        "activities": [],
    }
    if report:
        data["report"] = {
            "term": CURRENT, "total": 83.0, "passed": False, "minus": 0.0,
            "categories": CATEGORIES, "failed_names": ["思想成长", "就业创业"],
        }
        data["items"] = ITEMS
        data["activities"] = ACTIVITIES
    return data


def make_init_script(boot: dict) -> str:
    """注入 pywebview 桥替身：bootstrap/check/list 照真实契约回包，成绩查询可切模式与延时。"""
    boot_json = json.dumps(boot, ensure_ascii=False)
    ok_json = json.dumps(score_payload(True), ensure_ascii=False)
    empty_json = json.dumps(score_payload(False), ensure_ascii=False)
    return """
(() => {
  const boot = %s;
  const full = %s;
  const empty = %s;
  window.__scoreCalls = [];
  window.__savedPrefs = null;
  window.__scoreMode = "ok";
  window.__scoreDelay = 0;
  const base = {
    bootstrap: async () => boot,
    clock_snapshot: async () => boot.business_clock,
    clock_now: async () => boot.business_clock,
    check: async (roundId) => {
      setTimeout(() => window.onBackend && window.onBackend.check({
        round: roundId, ok: true, valid: true, present: true, result: "valid", hours_left: 9.4,
        last_check_at: "2026-11-29 14:12:00", last_check_state: "valid",
        clock: { state: "ok", offset_s: 0.2, uncertainty_s: 0.2, checked_at: 0, detail: "" },
      }), 10);
      return { ok: true, queued: true };
    },
    list_activities: async (roundId) => {
      setTimeout(() => window.onBackend && window.onBackend.activities({ round: roundId, ok: true, items: [] }), 10);
      return { ok: true, queued: true };
    },
    second_classroom: async (term) => {
      window.__scoreCalls.push(String(term || ""));
      const wait = Number(window.__scoreDelay) || 0;
      if (wait) await new Promise((done) => setTimeout(done, wait));
      if (window.__scoreMode === "login") {
        return { ok: false, error: "login", text: "登录已失效，先在顶栏重新登录，再点「重新查询」。" };
      }
      const body = window.__scoreMode === "empty" ? empty : full;
      return Object.assign({}, body, { term: String(term || "") || body.term });
    },
    save_prefs: async (patch) => { window.__savedPrefs = patch; return { ok: true }; },
    front_ready: async () => ({ ok: true }),
    window_visibility: async () => ({ ok: true, hidden: false }),
  };
  window.pywebview = { api: new Proxy(base, { get: (t, k) => (k in t ? t[k] : async () => ({ ok: true })) }) };
  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(() => window.dispatchEvent(new Event("pywebviewready")), 20);
  });
})();
""" % (boot_json, ok_json, empty_json)


def shot(page, name: str) -> None:
    # 抽屉正文自己滚：截图前一律回到顶部，取景才和原型一致
    page.evaluate("() => { const b = document.querySelector('#score-body'); if (b) b.scrollTop = 0; }")
    C2.assert_no_horizontal_overflow(page, name)
    page.screenshot(path=str(OUT_DIR / name))
    print("captured", name)


def text_of(page, selector: str) -> str:
    node = page.query_selector(selector)
    return node.inner_text() if node else ""


def contrast(fg: str, bg: str) -> float:
    """按 WCAG 相对亮度算前景/背景对比度；只接受 rgb()/rgba() 的实色。"""
    def lum(color: str) -> float:
        parts = [int(part) for part in color[color.index("(") + 1:color.index(")")].split(",")[:3]]
        channels = []
        for part in parts:
            value = part / 255
            channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    bright, dark = sorted((lum(fg), lum(bg)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


def new_page(browser, width: int, height: int, prefs: dict):
    boot = C2.make_bootstrap([])
    boot["prefs"].update(prefs)
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    page = ctx.new_page()
    page.add_init_script(make_init_script(boot))
    page.goto(UI_URL + "/index.html", wait_until="networkidle")
    page.wait_for_function("() => window.__modulesReady === true && typeof S === 'object' && S.score && S.prefs")
    return ctx, page


def label_hidden(page) -> bool:
    """中窄档把按钮文字做成视觉隐藏（1px + clip），不是 display:none。"""
    return bool(page.evaluate("""() => {
      const el = document.querySelector('#btn-score .lbl');
      if (!el) return true;
      const cs = getComputedStyle(el);
      return cs.display === 'none' || el.getBoundingClientRect().width <= 2;
    }"""))


def open_score(page) -> None:
    page.click("#btn-score")
    page.wait_for_function("() => !document.querySelector('#score').hidden")
    page.wait_for_timeout(450)   # 抽屉开合有过渡，等它落定再取景


def wait_data(page) -> None:
    page.wait_for_function("() => S.score.data && !S.score.loading")


def wait_error(page) -> None:
    page.wait_for_function("() => S.score.error && !S.score.loading")


def shot_status_states(page) -> None:
    """四种状态：查询中、登录失效、这学期没有成绩单（第四种「有成绩」在前面的正常镜头里）。"""
    page.evaluate("() => { window.__scoreMode = 'ok'; window.__scoreDelay = 1500; }")
    page.click("#score-foot [data-score-action='query']")
    page.wait_for_function("() => !!document.querySelector('#score-body .skel')")
    shot(page, "Score-loading-1280.png")
    page.wait_for_function("() => S.score.data && !S.score.loading")

    page.evaluate("() => { window.__scoreMode = 'login'; window.__scoreDelay = 0; }")
    page.click("#score-foot [data-score-action='query']")
    wait_error(page)
    assert "登录已失效" in text_of(page, "#score-body"), "错误态没有标题"
    shot(page, "Score-login-error-1280.png")

    page.evaluate("() => { window.__scoreMode = 'empty'; }")
    page.click("#score-foot [data-score-action='query']")
    wait_data(page)
    assert "这学期还没有成绩单" in text_of(page, "#score-body"), "空成绩单没有说明"
    shot(page, "Score-noreport-1280.png")


def run_lines_side(browser) -> None:
    ctx, page = new_page(browser, 1280, 800, {"score_goals": GOALS})
    assert not label_hidden(page), "宽档顶栏应显示「我的二课」四个字"
    shot(page, "Score-topbar-1280.png")

    open_score(page)
    wait_data(page)
    assert page.evaluate("() => S.score.data.term") == CURRENT
    options = page.eval_on_selector_all("#score-term option", "els => els.map(e => e.textContent)")
    assert options == [CURRENT, "2025-2026 第二学期"], options
    rule = text_of(page, ".rule")
    assert "学校及格线 60" in rule, rule
    assert "还差 7.0" in rule, rule
    assert len(page.query_selector_all(".rule-tick")) == 2, "学校线与我的目标各一道刻度"
    shot(page, "Score-lines-1280.png")

    page.select_option("#score-term", "2025-2026 第二学期")
    page.wait_for_function("() => window.__scoreCalls.indexOf('2025-2026 第二学期') >= 0 && !S.score.loading")
    page.select_option("#score-term", CURRENT)
    wait_data(page)

    page.click("[data-score-action='edit']")
    page.wait_for_function("() => S.score.editing === true")
    page.fill("input[data-score-line='sjxx']", "300")
    page.wait_for_function("() => document.querySelector('#btn-score-save').disabled === true")
    err = text_of(page, "#score-edit-err")
    assert "没填对" in err, err
    shot(page, "Score-edit-1280.png")

    page.fill("input[data-score-line='sjxx']", "20")
    page.click("#btn-score-save")
    page.wait_for_function("() => window.__savedPrefs !== null")
    saved = page.evaluate("() => window.__savedPrefs")
    assert saved == {"score_goals": {"by_term": {CURRENT: {"school": {
        "total": 60, "categories": {"sxcz": 10, "jycy": 6, "jshj": 4, "sjxx": 20}}, "target": 90}}}}, saved
    page.wait_for_function("() => S.score.editing === false")
    assert page.query_selector(".rule") is not None, "保存后按新线重画"

    page.click("[data-score-action='tab'][data-tab='mine']")
    page.wait_for_function("() => S.score.tab === 'mine'")
    assert "还没认定" in text_of(page, "#score-body")
    shot(page, "Score-mine-1280.png")

    page.click("[data-score-action='tab'][data-tab='items']")
    page.wait_for_function("() => S.score.tab === 'items'")
    shot_status_states(page)
    ctx.close()


def run_carry_side(browser) -> None:
    """这学期还没填过：编辑态带入最近一个学期的学校要求，并注明来源；我的目标不带入。"""
    ctx, page = new_page(browser, 1280, 800, {"score_goals": {"by_term": {PREV: {
        "school": {"total": 60, "categories": {"sxcz": 10, "jycy": 6}},
        "target": 85}}}})
    open_score(page)
    wait_data(page)
    assert page.query_selector(".rule-tick.goal") is None, "我的目标不该跟学校要求一起带入"
    assert "学校及格线 60" in text_of(page, ".rule"), "带入的学校线要画刻度"
    page.click("[data-score-action='edit']")
    page.wait_for_function("() => S.score.editing === true")
    body = text_of(page, "#score-body")
    assert "已带入 " + PREV in body, body[:300]
    assert page.input_value("input[data-score-total]") == "60"
    assert page.input_value("input[data-score-target]") == ""
    style = page.evaluate("() => { const s = getComputedStyle(document.querySelector('input[data-score-total]'));"
                          " return { fg: s.color, bg: s.backgroundColor }; }")
    assert contrast(style["fg"], style["bg"]) >= 4.5, "带入的 60 要看得清：%r" % style
    shot(page, "Score-carry-1280.png")
    ctx.close()


def run_target_side(browser) -> None:
    """只填我的目标：刻度尺上只有白刻度，八类横条不画目标。"""
    ctx, page = new_page(browser, 1280, 800, {"score_goals": {"by_term": {CURRENT: {
        "school": None, "target": 90}}}})
    open_score(page)
    wait_data(page)
    rule = text_of(page, ".rule")
    assert "我的目标 90" in rule and "还差 7.0" in rule, rule
    assert page.query_selector(".rule-tick") is not None, "目标应画白刻度"
    assert page.query_selector(".rule-tick.goal") is not None, "目标刻度带 goal 类"
    assert page.query_selector(".sc-tick") is None, "目标不画进八类横条"
    shot(page, "Score-target-1280.png")
    ctx.close()


def run_no_lines_side(browser) -> None:
    ctx, page = new_page(browser, 1280, 800, {})
    open_score(page)
    wait_data(page)
    assert page.query_selector(".rule") is None, "没填线时不该画刻度尺"
    body = text_of(page, "#score-body")
    assert "还差 -" not in body, "没填线时不该算出负数差值：" + body[:200]
    assert "还差 0" not in body, "没填最低分时不该写「还差 0」：" + body[:200]
    assert body.count("不合格") >= 1, "没填线时八类行应写学校结论"
    shot(page, "Score-nolines-1280.png")
    ctx.close()


def run_narrow_side(browser) -> None:
    ctx, page = new_page(browser, 720, 800, {"score_goals": GOALS})
    open_score(page)
    wait_data(page)
    shot(page, "Score-720.png")
    page.click("#btn-score-close")
    page.wait_for_function("() => document.querySelector('#score').hidden")
    assert label_hidden(page), "窄档顶栏只留图标（文字视觉隐藏，读屏仍可读）"
    shot(page, "Score-topbar-720.png")
    ctx.close()


def run_proto_side(browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 1080}, device_scale_factor=1)
    page = ctx.new_page()
    page.goto(PROTO_URL + "/Score.dc.html", wait_until="networkidle")
    page.wait_for_function("() => document.body && document.body.innerText.trim().length > 60")
    page.wait_for_timeout(400)
    shot(page, "Score-proto-1280.png")
    ctx.close()


def main() -> None:
    global UI_URL, PROTO_URL
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.png"):
        old.unlink()

    ui_httpd, ui_port = C2.start_server(UI_DIR)
    proto_httpd, proto_port = C2.start_server(PROTO_DIR)
    UI_URL = "http://127.0.0.1:%d" % ui_port
    PROTO_URL = "http://127.0.0.1:%d" % proto_port
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                run_lines_side(browser)
                run_carry_side(browser)
                run_target_side(browser)
                run_no_lines_side(browser)
                run_narrow_side(browser)
                run_proto_side(browser)
            finally:
                browser.close()
    finally:
        ui_httpd.shutdown()
        proto_httpd.shutdown()

    pngs = sorted(p.name for p in OUT_DIR.glob("*.png"))
    print("Captured %d PNGs:" % len(pngs), pngs)
    assert len(pngs) == 13, "预期 13 张（12 张程序侧 + 1 张原型画板），实际 %d" % len(pngs)


if __name__ == "__main__":
    main()
