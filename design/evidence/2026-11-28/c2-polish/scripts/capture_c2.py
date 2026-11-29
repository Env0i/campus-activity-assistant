# -*- coding: utf-8 -*-
"""C2 精细化收尾证据：真实 local/ui 注入演示态与原型画板成对截图。

照 2026-11-25 那份采集脚本的做法：本机回环静态服务托管真实 local/ui 与
原型快照目录，Playwright 驱动系统 Edge 无头截图；全部路径按仓库相对位置
推导，不写主机路径、不连外网、不读真实配置。程序侧注入的演示数据全部
脱敏编造；原型侧只打开仓库里已有的画板页面。

用法：py -3.12 design/evidence/2026-11-28/c2-polish/scripts/capture_c2.py
"""
# @author Author
from __future__ import annotations

import functools
import http.server
import json
import socketserver
import threading
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = Path(__file__).resolve().parents[5]
UI_DIR = REPO_ROOT / "local" / "ui"
PROTO_DIR = REPO_ROOT / "design" / "prototype" / "workbench-2026-11"

# 固定业务时刻：2026-11-06 13:55:00（北京时间，UTC+8），与既有证据同一口径
NOW_EPOCH_S = int(datetime(2026, 11, 6, 5, 55, 0, tzinfo=timezone.utc).timestamp())
# 1x1 灰色 PNG：重新登录对话框的验证码图占位（真实图来自学校，这里只查版式）
CAPTCHA_DATA_URI = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
    "AAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

# 原型画板与画布尺寸（design/prototype/workbench-2026-11/canvas.json 同一口径）
PROTO_ARTBOARDS = {
    "PopClock": (1280, 800), "ClockHold": (1280, 800), "PopDown": (1280, 800),
    "PopLogin": (1280, 800), "PreWarn": (1280, 800), "Main": (1280, 800),
    "Running": (1280, 800), "Result": (1280, 800), "Settings": (1280, 800),
    "TimelineWide": (1280, 800), "Filters": (1280, 800),
    "TimelineFilters": (1280, 800), "FilterBar": (1280, 800),
    "MediumFull": (720, 800), "MediumPop": (768, 820),
    "MediumClock": (768, 820), "MediumLogin": (768, 820),
    "Polish": (1280, 1480),
}


def build_activities() -> list[dict]:
    """构造脱敏样例：覆盖倒计时、同抢、选中、重叠、睡眠错过、已报名、已截止与缺报名截止的场次。"""
    return [
        {
            "id": "act-open-signed",
            "name": "校园志愿服务领航营（已报名可取消）",
            "type": "志愿公益",
            "sign_start": "2026-11-06 08:00:00",
            "sign_end": "2026-11-06 20:00:00",
            "act_start": "2026-11-07 14:00:00",
            "act_end": "2026-11-07 16:00:00",
            "place": "大学生活动中心报告厅",
            "points": "2",
            "wage": "10",
            "reward_state": "ready",
            "mode": "pre_register",
            "signed": True,
            "cancel_allowed": True,
            "qxbm": 1,
            "cancel_deadline": "2026-11-06 19:30:00",
            "checkin_required": True,
            "checkin_start": "2026-11-07 13:45:00",
            "checkin_end": "2026-11-07 14:15:00",
            "checkout_required": True,
            "checkout_start": "2026-11-07 15:50:00",
            "checkout_end": "2026-11-07 16:15:00",
            "audience_code": "3",
            "audience": "年级：2026；分公司：示例第一分公司、示例第二分公司、示例第三分公司、示例第四分公司、示例第五分公司",
            "description": "面向热心公益服务的同学开展志愿岗前培训与实务交流，现场包含小组演练与服务时长认定说明。",
        },
        {
            "id": "act-soon-1",
            "name": "青年创新创业实训沙龙",
            "type": "创新创业",
            "sign_start": "2026-11-06 14:00:00",
            "sign_end": "2026-11-06 18:00:00",
            "act_start": "2026-11-08 09:00:00",
            "act_end": "2026-11-08 11:30:00",
            "place": "创新工场 203 路演厅",
            "points": "1.5",
            "wage": "20",
            "reward_state": "ready",
            "mode": "pre_register",
            "cancel_allowed": True,
            "signed": False,
            "checkin_required": True,
            "checkin_start": "2026-11-08 08:45:00",
            "checkin_end": "2026-11-08 09:15:00",
            "checkout_required": False,
            "audience_code": "2",
            "audience": "2026 级",
            "description": "邀请往届竞赛获奖团队复盘项目路演、商业计划书撰写要点与答辩节奏控制。",
        },
        {
            "id": "act-soon-2",
            "name": "专升本学长经验分享会",
            "type": "学术讲座",
            "sign_start": "2026-11-06 14:00:00",
            "sign_end": "2026-11-06 18:30:00",
            "act_start": "2026-11-08 10:00:00",
            "act_end": "2026-11-08 12:00:00",
            "place": "图书馆二楼学术报告厅",
            "points": "1",
            "wage": "",
            "reward_state": "ready",
            "mode": "",
            "cancel_allowed": False,
            "signed": False,
            "checkin_required": None,
            "attendance_state": "pending",
            "checkout_required": False,
            "audience_code": "2",
            "audience": "全体专升本学生",
            "description": (
                "第一段：聚焦专升本课程衔接、实验学分认证与时间管理方法，现场提供选课路线示例与常见坑点清单。\n\n"
                "第二段：结合往年学业规划数据与跨专业修读案例，拆解不同专业培养方案的学时安排、二课分获取节奏以及毕业资格复核关键节点。\n\n"
                "第三段：预留四十分钟自由提问与一对一材料核对环节，参会同学请提前十五分钟进场完成签到核验，散场后按指引签退领取证明。"
            ),
        },
        {
            "id": "act-later-clash",
            "name": "数字素养与文献检索进阶课",
            "type": "文体活动",
            "sign_start": "2026-11-06 16:30:00",
            "sign_end": "2026-11-06 21:00:00",
            "act_start": "2026-11-07 14:30:00",
            "act_end": "2026-11-07 16:30:00",
            "place": "明德楼 B402",
            "points": "",
            "wage": "30",
            "reward_state": "ready",
            "mode": "instant_signup",
            "cancel_allowed": False,
            "signed": False,
            "checkin_required": True,
            "checkin_start": "2026-11-07 14:20:00",
            "checkin_end": "2026-11-07 14:40:00",
            "checkout_required": False,
            "audience_code": "0",
            "audience": "全校",
            "description": "",
        },
        {
            "id": "act-no-close",
            "name": "散文朗读分享夜",
            "type": "人文阅读",
            "sign_start": "2026-11-06 16:30:00",
            "sign_end": "",
            "act_start": "2026-11-09 15:00:00",
            "act_end": "2026-11-09 17:00:00",
            "place": "博学楼 A108",
            "points": "1",
            "wage": "",
            "reward_state": "ready",
            "mode": "pre_register",
            "cancel_allowed": True,
            "signed": False,
            "checkin_required": False,
            "checkout_required": False,
            "audience_code": "2",
            "audience": "全体专升本学生",
            "description": "朗读爱好者的小型分享夜，报名截止时间学校还没公布。",
        },
        {
            "id": "act-sleep-missed-known",
            "name": "秋季心理健康主题工作坊",
            "type": "学术讲座",
            "sign_start": "2026-11-06 12:30:00",
            "sign_end": "2026-11-06 19:00:00",
            "act_start": "2026-11-09 15:00:00",
            "act_end": "2026-11-09 17:00:00",
            "place": "博学楼 A108",
            "points": "1",
            "wage": "",
            "reward_state": "ready",
            "mode": "instant_signup",
            "cancel_allowed": True,
            "signed": False,
            "missed_by_sleep": True,
            "description": None,
        },
        {
            "id": "act-sleep-missed-unknown",
            "name": "清晨阳光体育打卡启动仪式",
            "type": "文体活动",
            "sign_start": "2026-11-06 09:00:00",
            "sign_end": "2026-11-06 11:00:00",
            "act_start": "2026-11-10 07:30:00",
            "act_end": "2026-11-10 08:30:00",
            "place": "田径场主席台",
            "points": "1",
            "wage": "",
            "reward_state": "ready",
            "mode": "pre_register",
            "signed": False,
            "missed_by_sleep": True,
            "audience_code": "5",
            "audience": "仅限示例社团在册成员",
            "description": "早锻炼积分打卡首场启动活动。",
        },
    ]


def make_bootstrap(items: list[dict]) -> dict:
    return {
        "demo": False,
        "version": "2.4.0",
        "feishu_webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/example-only",
        "terms": {"version": "v1", "accepted_version": "v1", "unknown": False, "declined": False},
        "lifecycle": {"closed_for_s": 3720, "close_quality": "normal"},
        "business_clock": {
            "schema": 1,
            "owner_id": "evidence-capture",
            "generation": 1,
            "state": "ready",
            "epoch_s": NOW_EPOCH_S,
            "tick_s": 0,
            "sampled_tick_s": 0,
            "uncertainty_s": 0.04,
            "source": "ntp",
            "age_s": 2,
            "reason": "已与公共北京时间校准",
        },
        "login": {
            "present": True, "result": "valid", "ok": True, "checking": False,
            "hours_left": 9.4,
            "last_check_at": "2026-11-06 13:50:00", "last_check_state": "valid",
            "estimated_expires_at": NOW_EPOCH_S + 10 * 3600,
            "estimate_reason": "ok",
        },
        "prefs": {
            "welcome_seen": True,
            "tour_version": 3,
            "filter": {"q": "", "status": "all", "time": "all", "sort": "open",
                       "checkin": "all", "checkout": "all", "types": []},
            "retry_policy": {"retry_for_s": 120, "max_attempts": 0},
        },
        "retry_options": {"default": 120, "choices": [
            {"value": 120, "label": "2 分钟"}, {"value": 600, "label": "10 分钟"},
            {"value": 1800, "label": "30 分钟"}, {"value": 3600, "label": "1 小时"},
            {"value": -1, "label": "自动延长（最多 25 分钟）"},
            {"value": 0, "label": "直到报名截止"},
        ]},
        "advanced_features": {
            "ocr": {"installed": True, "ready": True, "state": "ready"},
            "phone": {"running": False},
            "auto_login": {"ready": False, "saved_account": False, "ocr_ready": False},
        },
        "activities": items,
    }


def make_clock_snap(gen: int, state: str, age_s: int = 0, **extra) -> dict:
    """构造一份带代次的业务时钟快照：holdover 用大 age_s，不可用带失败来源。"""
    snap = {
        "schema": 1, "owner_id": "evidence-capture", "generation": gen,
        "state": state, "epoch_s": NOW_EPOCH_S, "tick_s": 0, "sampled_tick_s": 0,
        "uncertainty_s": 0.04, "source": "ntp", "age_s": age_s,
        "reason": "已与公共北京时间校准" if state == "ready" else "连不上授时服务",
        "sync_status": "succeeded" if state == "ready" else "failed",
    }
    snap.update(extra)
    return snap


def make_desktop_init_script(boot_payload: dict) -> str:
    """注入 pywebview 桥替身：bootstrap/check/list 照真实契约回包，未列出的方法统一回 ok。"""
    boot_json = json.dumps(boot_payload, ensure_ascii=False)
    items_json = json.dumps(boot_payload["activities"], ensure_ascii=False)
    clock_json = json.dumps(boot_payload["business_clock"], ensure_ascii=False)
    return f"""
(() => {{
  const boot = {boot_json};
  const items = {items_json};
  const clock = {clock_json};
  window.__clockStub = clock;
  const base = {{
    bootstrap: async () => boot,
    clock_snapshot: async () => window.__clockStub || clock,
    clock_now: async () => window.__clockStub || clock,
    check: async (roundId) => {{
      setTimeout(() => window.onBackend && window.onBackend.check({{
        round: roundId, ok: true, valid: true, present: true, result: "valid", hours_left: 9.4,
        last_check_at: "2026-11-06 13:50:00", last_check_state: "valid",
        estimated_expires_at: {NOW_EPOCH_S + 10 * 3600}, estimate_reason: "ok",
        clock: {{ state: "ok", offset_s: 0.4, uncertainty_s: 0.2, checked_at: {NOW_EPOCH_S - 120},
                 detail: "学校 HTTP 时间与北京时间相差约 0.4 秒" }},
      }}), 10);
      return {{ ok: true, queued: true }};
    }},
    list_activities: async (roundId) => {{
      setTimeout(() => window.onBackend && window.onBackend.activities({{
        round: roundId, ok: true, items,
      }}), 15);
      return {{ ok: true, queued: true }};
    }},
    save_prefs: async () => ({{ ok: true }}),
    front_ready: async () => ({{ ok: true }}),
    cancel_activity: async (id) => ({{ ok: true, activity_id: id }}),
    check_update: async () => ({{ ok: true, latest: "2.4.0", has_update: false }}),
    probe_ocr: async () => ({{ ok: true, state: "ready" }}),
    window_visibility: async () => ({{ ok: true, hidden: false }}),
  }};
  window.pywebview = {{
    api: new Proxy(base, {{ get: (t, k) => (k in t ? t[k] : async () => ({{ ok: true }})) }}),
  }};
  document.addEventListener("DOMContentLoaded", () => {{
    setTimeout(() => window.dispatchEvent(new Event("pywebviewready")), 20);
  }});
}})();
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".json": "application/json; charset=utf-8",
    }

    def log_message(self, format: str, *args) -> None:
        return


def start_server(root: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def assert_no_horizontal_overflow(page, label: str) -> None:
    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
    assert not overflow, f"{label}: 存在横向溢出"


def wait_ready_desktop(page) -> None:
    """等真实启动链走完：模块就绪、登录有效、时钟已校准、列表行已画。"""
    page.wait_for_function(
        "() => window.__modulesReady === true && typeof window.onBackend === 'object' "
        "&& typeof S !== 'undefined' && S.login && S.login.ok === true && !S.login.checking "
        "&& typeof clockUiState === 'function' && clockUiState() === 'ready'"
    )
    page.wait_for_selector(".row")


def inject_sleep_missed(page) -> None:
    """睡眠错过行：注入心跳睡眠窗口与上一轮失败任务，红字照真实判定画出。"""
    page.evaluate(f"""() => {{
      S.sleepWindow = {{ from: {NOW_EPOCH_S - 21600}, to: {NOW_EPOCH_S - 300} }};
      S.plan.tasks = new Map([
        ["tk-sleep-1", {{ task_id: "tk-sleep-1", activity_id: "act-sleep-missed-known",
          status: "failed", attempts: 0, sign_start: "2026-11-06 12:30:00",
          name: "秋季心理健康主题工作坊" }}],
        ["tk-sleep-2", {{ task_id: "tk-sleep-2", activity_id: "act-sleep-missed-unknown",
          status: "failed", attempts: 0, sign_start: "2026-11-06 09:00:00",
          name: "清晨阳光体育打卡启动仪式" }}],
      ]);
      if (typeof render === "function") render();
    }}""")
    page.wait_for_timeout(120)


def select_items(page, ids: list[str]) -> None:
    page.evaluate(f"""() => {{
      S.selected = new Set({json.dumps(ids)});
      if (typeof render === "function") render();
    }}""")
    page.wait_for_timeout(120)


def open_clock_card(page) -> None:
    """点顶栏时间按钮把详情卡固定打开（与原型的 popPin 一致）。"""
    page.click("#clock")
    page.wait_for_selector("#clock-pop:not([hidden])")
    page.wait_for_timeout(160)


def open_login_card(page) -> None:
    page.click("#pill")
    page.wait_for_selector("#login-pop:not([hidden])")
    page.wait_for_timeout(160)


def close_cards(page) -> None:
    page.evaluate("() => { if (typeof closeStatusCards === 'function') closeStatusCards(false); }")
    page.wait_for_timeout(80)


def ingest_clock(page, snap: dict) -> None:
    """经真实摄入函数换时钟快照（权威代次只增，后台轮询不会倒退覆盖）。"""
    page.evaluate(f"""() => {{
      window.__clockStub = {json.dumps(snap)};
      window.ingestBusinessClock({json.dumps(snap)}, {{ authoritative: true, rttMs: 4 }});
    }}""")
    page.wait_for_timeout(150)


def set_phone_state(page, look: str) -> None:
    """顶栏手机标识的演示态：connected 已连接 / disconnected 已断开 / off 收起。"""
    page.evaluate(f"""() => {{
      const st = window.PhonePanel && window.PhonePanel.state;
      if (!st) return;
      if ({json.dumps(look)} === "off") {{ st.running = false; }}
      else {{
        st.running = true; st.link = {json.dumps(look)};
        st.paired_count = 1; st.live_session = true; st.channel = "tailscale";
        st.address = "https://tailscale.example/ts-evidence";
        st.last_contact_ago_s = {json.dumps(look)} === "disconnected" ? 540 : 20;
      }}
      if (typeof paintStatusCards === "function") paintStatusCards();
    }}""")
    page.wait_for_timeout(100)


def set_credential(page, saved: bool, ocr_ready: bool) -> None:
    """登录恢复账号事实：登录卡「失效以后」与开始前提醒读同一份快照。
    手机面板的 advanced 优先于 S.advanced，两处都要写（口径见 autoLoginCredential）。"""
    cred_json = json.dumps({"saved": saved, "staged": False,
                            "ocr_ready": ocr_ready, "paused": False})
    page.evaluate(f"""() => {{
      const cred = {cred_json};
      S.advanced = {{
        ocr: {{ installed: true, ready: true, state: "ready" }},
        phone: {{ running: false }},
        auto_login: {{ ready: cred.ocr_ready, saved_account: cred.saved, ocr_ready: cred.ocr_ready }},
        credential: cred,
      }};
      const st = window.PhonePanel && window.PhonePanel.state;
      if (st) st.advanced = {{ credential: cred, ocr: {{ installed: true, ready: true, state: "ready" }} }};
      if (typeof paintLogin === "function") paintLogin();
    }}""")
    page.wait_for_timeout(80)


def assert_clock_card_clean(page, label: str) -> None:
    """时间卡新契约：没有右上 × 关闭钮；点阵由 led.js 真的画了出来。"""
    bad = page.evaluate("""() => {
      const pop = document.querySelector("#clock-pop");
      if (!pop) return ["卡片未打开"];
      if (pop.querySelector("#clock-pop-close") || pop.querySelector(".clock-pop-close")) return ["存在 clock-pop-close"];
      const led = document.querySelector("#clock-pop-led");
      if (!led) return ["缺少点阵容器"];
      if (!(led.children.length > 0)) return ["点阵未渲染"];
      return [];
    }""")
    assert not bad, f"{label}: {bad}"


def assert_tickets_visible(page, label: str) -> None:
    """有提醒时已选场次不许被挤出视口：至少两张票卡完整落在视口内。"""
    info = page.evaluate("""() => {
      const tickets = Array.from(document.querySelectorAll("#plan-tickets .tk"));
      const vh = window.innerHeight, vw = window.innerWidth;
      const inside = tickets.filter((el) => {
        const r = el.getBoundingClientRect();
        return r.top >= 0 && r.bottom <= vh && r.left >= 0 && r.right <= vw && r.height > 0;
      }).length;
      return { total: tickets.length, inside: inside,
               warns: document.querySelectorAll("#plan-prewarn li").length };
    }""")
    assert info["warns"] >= 2, f"{label}: 开始前提醒应至少两条，实际 {info['warns']}"
    assert info["inside"] >= 2, f"{label}: 完整可见的票卡只有 {info['inside']} 张（共 {info['total']} 张）"


def assert_topbar_single_line(page, label: str) -> None:
    """新下限 720：顶栏所有直接子元素垂直中心一致（同一行），品牌名只留标志（视觉隐藏）。"""
    bad = page.evaluate("""() => {
      const top = document.querySelector("header.top");
      if (!top) return ["缺少顶栏"];
      const kids = Array.from(top.children).filter((el) => {
        const cs = getComputedStyle(el);
        return cs.display !== "none" && cs.visibility !== "hidden";
      });
      const centers = kids.map((el) => {
        const r = el.getBoundingClientRect();
        return r.top + r.height / 2;
      });
      const problems = [];
      if (centers.length && Math.max(...centers) - Math.min(...centers) > 4) {
        problems.push("顶栏子元素不在一行");
      }
      const name = top.querySelector(".brand-name");
      if (name) {
        const r = name.getBoundingClientRect();
        if (r.width > 2 || r.height > 2) problems.push("品牌名未做视觉隐藏");
      }
      return problems;
    }""")
    assert not bad, f"{label}: {bad}"


def assert_dialog_fits(page, sel: str, label: str) -> None:
    """新下限下的对话框：整体不溢出；可见按钮不越出视口，内部滚动区里的按钮不算截断。"""
    bad = page.evaluate(f"""() => {{
      const dlg = document.querySelector({json.dumps(sel)});
      if (!dlg) return ["对话框不存在"];
      const opened = dlg.open || !dlg.hidden;
      if (!opened) return ["对话框未打开"];
      const inScrollArea = (el) => {{
        let node = el.parentElement;
        while (node && node !== document.body) {{
          if (node.scrollHeight > node.clientHeight + 2 &&
              ["auto", "scroll", "hidden"].indexOf(getComputedStyle(node).overflowY) >= 0) return true;
          node = node.parentElement;
        }}
        return false;
      }};
      const problems = [];
      dlg.querySelectorAll("button").forEach((btn) => {{
        const r = btn.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return;
        if (r.right > window.innerWidth + 1 || r.left < -1) {{
          problems.push("按钮横向越界:" + (btn.textContent || "").trim().slice(0, 8));
          return;
        }}
        if (!inScrollArea(btn) && (r.bottom > window.innerHeight + 1 || r.top < -1)) {{
          problems.push("按钮纵向越界:" + (btn.textContent || "").trim().slice(0, 8));
        }}
      }});
      return problems;
    }}""")
    assert not bad, f"{label}: {bad}"


def shot(page, name: str) -> None:
    assert_no_horizontal_overflow(page, name)
    page.screenshot(path=str(OUT_DIR / name))
    print("captured", name)


def run_program_side(browser, items: list[dict]) -> None:
    boot = make_bootstrap(items)
    init_js = make_desktop_init_script(boot)

    # ---- 宽档 1280x800：详情卡、计划栏、列表与筛选胶囊条 ----
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    page = ctx.new_page()
    page.add_init_script(init_js)
    page.goto("http://127.0.0.1:%d/index.html" % UI_PORT, wait_until="networkidle")
    wait_ready_desktop(page)
    page.wait_for_timeout(2000)   # 等「已更新」闪光过去，顶栏回到常态
    inject_sleep_missed(page)
    page.wait_for_timeout(120)

    # PopClock：ready 态深色头时间卡，点阵可见
    open_clock_card(page)
    assert_clock_card_clean(page, "PopClock")
    shot(page, "PopClock-app.png")
    close_cards(page)

    # PopLogin：登录卡有效态，「失效以后」「手机重新登录」两行按快照出现
    set_phone_state(page, "connected")
    set_credential(page, saved=True, ocr_ready=False)
    open_login_card(page)
    rows = page.evaluate("""() => {
      const out = {};
      document.querySelectorAll('#login-pop-rows dt').forEach((d) => {
        out[d.textContent] = d.nextElementSibling ? d.nextElementSibling.textContent : "";
      });
      return out;
    }""")
    assert "失效以后" in rows and rows["失效以后"] == "你输验证码就能重新登录", \
        f"PopLogin: 「失效以后」取值不对 {rows}"
    assert "手机重新登录" in rows, f"PopLogin: 登录卡缺「手机重新登录」行，实际 {rows.keys()}"
    shot(page, "PopLogin-app.png")
    close_cards(page)

    # ClockHold：沿用上次校准（注入 holdover 快照），已选 1 场对原型
    select_items(page, ["act-soon-1"])
    ingest_clock(page, make_clock_snap(2, "ready", age_s=600))
    ui_state = page.evaluate("() => clockUiState()")
    assert ui_state == "holdover", f"ClockHold: 注入后时钟态应为 holdover，实际 {ui_state}"
    open_clock_card(page)
    assert_clock_card_clean(page, "ClockHold")
    shot(page, "ClockHold-app.png")
    close_cards(page)

    # PopDown：时间没校准（带失败来源），卡里出现失败三行与「--:--:--」
    ingest_clock(page, make_clock_snap(3, "unavailable", last_failure_source="ntp",
                                       last_failure_reason="timeout", retry_in_s=0, retry_attempt=0))
    ui_state = page.evaluate("() => clockUiState()")
    assert ui_state == "unavailable", f"PopDown: 注入后时钟态应为 unavailable，实际 {ui_state}"
    open_clock_card(page)
    assert_clock_card_clean(page, "PopDown")
    shot(page, "PopDown-app.png")
    close_cards(page)

    # 恢复 ready：后续镜头都回到已校准
    ingest_clock(page, make_clock_snap(4, "ready"))

    # PreWarn：两条开始前提醒进主体分组卡，已选两张票卡完整可见
    page.evaluate("""() => {
      S.online = false;
      S.retryPolicy.retry_for_s = 0;
      if (typeof render === "function") render();
    }""")
    set_credential(page, saved=True, ocr_ready=True)
    select_items(page, ["act-soon-2", "act-no-close"])
    page.evaluate("() => { if (typeof paintChecks === 'function') paintChecks(); }")
    page.wait_for_timeout(150)
    assert_tickets_visible(page, "PreWarn")
    shot(page, "PreWarn-app.png")

    # 还原：联网、常规尝试时长，选中三场对原型 Main 草稿
    page.evaluate("""() => {
      S.online = true;
      S.retryPolicy.retry_for_s = 120;
      S.selected = new Set(["act-soon-1", "act-later-clash", "act-no-close"]);
      if (typeof render === "function") render();
    }""")
    set_phone_state(page, "connected")
    page.wait_for_timeout(120)
    shot(page, "Main-app.png")

    # Running：计划运行中，竖排路线图 + 点阵倒计时 + 任务卡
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
    route_rows = page.evaluate("() => document.querySelectorAll('#route .stn').length")
    assert route_rows >= 5, f"Running: 竖排路线应有 5 站，实际 {route_rows}"
    shot(page, "Running-app.png")

    # Result：部分成功与待核对（结果页统计格 + 任务卡）；成功的场次按真实链路移出选择集合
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
    stats = page.evaluate("() => document.querySelectorAll('#plan-stats div').length")
    assert stats >= 2, f"Result: 结果统计格应至少 2 格，实际 {stats}"
    shot(page, "Result-app.png")
    page.evaluate("""() => {
      S.plan.status = "";
      S.resultOpen = false;
      S.selected = new Set(["act-soon-1"]);
      if (typeof render === "function") render();
    }""")
    inject_sleep_missed(page)
    page.wait_for_timeout(100)

    # Settings：抽屉滚到「程序」组，版本号 2.4.0 与标题同一行
    page.evaluate("() => { window.openSettings(); }")
    page.wait_for_timeout(200)
    page.evaluate("""() => {
      const head = document.getElementById("set-prog");
      if (head) head.scrollIntoView({ block: "start" });
    }""")
    page.wait_for_timeout(150)
    version_inline = page.evaluate("""() => {
      const el = document.getElementById("help-version");
      return el ? el.textContent : "";
    }""")
    assert version_inline == "2.4.0", f"Settings: 版本号应为 2.4.0，实际 {version_inline!r}"
    shot(page, "Settings-app.png")
    page.evaluate("() => { window.closeSettings(false); }")
    page.wait_for_timeout(100)

    # TimelineWide：列表滚到底，已报名 / 已截止两组画状态记号
    page.evaluate("""() => {
      const list = document.getElementById("list");
      if (list) list.scrollTop = list.scrollHeight;
    }""")
    page.wait_for_timeout(150)
    marks = page.evaluate("""() => ({
      signed: document.querySelectorAll(".c-mark.m-signed").length,
      closed: document.querySelectorAll(".c-mark.m-off").length,
    })""")
    assert marks["signed"] >= 1 and marks["closed"] >= 1, f"TimelineWide: 状态记号缺失 {marks}"
    shot(page, "TimelineWide-app.png")

    # Filters：点开「开放时间」胶囊菜单
    page.evaluate("() => { document.getElementById('list').scrollTop = 0; }")
    page.click("#fc-time")
    page.wait_for_selector("#time:not([hidden])")
    page.wait_for_timeout(120)
    shot(page, "Filters-app.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(80)

    # TimelineFilters：点开「活动类型」多选菜单
    page.click("#fc-types")
    page.wait_for_selector("#more-types:not([hidden])")
    page.wait_for_function("() => document.querySelectorAll('#more-types [data-type]').length >= 4")
    page.wait_for_timeout(120)
    shot(page, "TimelineFilters-app.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(80)

    # FilterBar：两条条件生效（蓝胶囊 + ×），排序切到「按活动名」，行尾「全部清除」
    page.click("#fc-time")
    page.wait_for_selector("#time:not([hidden])")
    page.click('#time button[data-value="today"]')
    page.wait_for_timeout(100)
    page.click("#fc-checkin")
    page.wait_for_selector("#checkin:not([hidden])")
    page.click('#checkin button[data-value="yes"]')
    page.wait_for_timeout(100)
    page.click("#sort")
    page.wait_for_timeout(120)
    state = page.evaluate("""() => ({
      time: document.getElementById("fc-time-value").textContent,
      checkin: document.getElementById("fc-checkin-value").textContent,
      sort: document.getElementById("sort-label").textContent,
      clear: !document.getElementById("fbar-clear").hidden,
      onCaps: document.querySelectorAll("#filter-bar .fc.on").length,
      xs: ["#fc-time-x", "#fc-checkin-x"].filter((s) => !document.querySelector(s).hidden).length,
    })""")
    assert state["time"] == "今天" and state["checkin"] == "需要", f"FilterBar: 胶囊值不对 {state}"
    assert state["sort"] == "按活动名" and state["clear"], f"FilterBar: 排序或全部清除不对 {state}"
    assert state["onCaps"] == 2 and state["xs"] == 2, f"FilterBar: 生效胶囊与 × 数量不对 {state}"
    shot(page, "FilterBar-app.png")
    page.evaluate("() => { if (typeof clearFilters === 'function') clearFilters(); }")
    page.wait_for_timeout(100)
    ctx.close()

    # ---- 新下限 720x800：最坏顶栏与四类对话框 ----
    ctx_b = browser.new_context(viewport={"width": 720, "height": 800}, device_scale_factor=1)
    pb = ctx_b.new_page()
    pb.add_init_script(init_js)
    pb.goto("http://127.0.0.1:%d/index.html" % UI_PORT, wait_until="networkidle")
    wait_ready_desktop(pb)
    pb.wait_for_timeout(2000)   # 等「已更新」闪光过去，顶栏回到常态
    pb.evaluate("() => { window.applyBand(); }")
    pb.evaluate("""() => {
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
    pb.wait_for_timeout(200)
    assert_topbar_single_line(pb, "MediumFull")
    shot(pb, "MediumFull-app.png")

    # 关窗三选
    pb.evaluate("""() => {
      window.openWindowCloseDialog({ plan_running: true, waiting_count: 2,
        next_batch_at: "14:00:00", phone_running: true, phone_live: true, tray_ok: true });
    }""")
    pb.wait_for_timeout(150)
    assert_dialog_fits(pb, "#dlg-close", "MediumClose")
    shot(pb, "MediumClose-app.png")
    pb.click("#btn-close-cancel")
    pb.wait_for_timeout(100)

    # 帮助
    pb.evaluate("() => { window.showHelp(); }")
    pb.wait_for_timeout(150)
    assert_dialog_fits(pb, "#help", "MediumHelp")
    shot(pb, "MediumHelp-app.png")
    pb.evaluate("() => { const d = document.getElementById('help'); if (d.open) d.close(); }")
    pb.wait_for_timeout(100)

    # 设置抽屉
    pb.evaluate("() => { window.openSettings(); }")
    pb.wait_for_timeout(200)
    assert_dialog_fits(pb, "#settings", "MediumSettings")
    shot(pb, "MediumSettings-app.png")
    pb.evaluate("() => { window.closeSettings(false); }")
    pb.wait_for_timeout(100)

    # 重新登录验证码框：登录入口开框，再经中继事件落到验证码一步
    pb.evaluate("() => { window.loginEntry(); }")
    pb.wait_for_selector("#dlg-relogin[open]")
    pb.wait_for_timeout(120)
    pb.evaluate(f"""() => {{
      window.onBackend.phone_relogin({{ flow_id: "ev-cap", state: "waiting_code",
        mode: "manual", image: {json.dumps(CAPTCHA_DATA_URI)}, handoff: true,
        attempts: 1, handoff_attempts: 1 }});
    }}""")
    pb.wait_for_timeout(150)
    cap_open = pb.evaluate("""() => {
      const sec = document.getElementById("rl-cap");
      const dlg = document.getElementById("dlg-relogin");
      return sec && !sec.hidden && dlg.open;
    }""")
    assert cap_open, "MediumRelogin: 验证码一步未打开"
    assert_dialog_fits(pb, "#dlg-relogin", "MediumRelogin")
    shot(pb, "MediumRelogin-app.png")
    pb.click("#btn-rl-cancel")
    pb.wait_for_timeout(100)

    # ---- 中档 768x820：三张画板对应的程序态 ----
    pb.set_viewport_size({"width": 768, "height": 820})
    pb.evaluate("() => { window.applyBand(); }")
    pb.wait_for_timeout(150)
    # 回到登录有效、手机已连接的常态：对原型 MediumPop / MediumClock / MediumLogin 三张画板
    pb.evaluate("""() => {
      window.setBusy(false);
      S.busy = false;
      S.plan.tasks = new Map();
      S.plan.status = "";
      S.resultOpen = false;
      S.selected = new Set(["act-soon-1"]);
      S.login.present = true;
      S.login.result = "valid";
      S.login.ok = true;
      S.login.checking = false;
      S.login.auto = { state: "idle", block: "", retryInS: null, at: 0 };
      if (typeof paintLogin === "function") paintLogin();
      const st = window.PhonePanel && window.PhonePanel.state;
      if (st) {
        st.running = true; st.link = "connected"; st.paired_count = 1; st.live_session = true;
        st.channel = "tailscale"; st.last_contact_ago_s = 20;
      }
      if (typeof paintStatusCards === "function") paintStatusCards();
      if (typeof render === "function") render();
    }""")
    pb.wait_for_timeout(200)

    # MediumPop：登录详情卡
    open_login_card(pb)
    shot(pb, "MediumPop-app.png")
    close_cards(pb)

    # MediumClock：时间详情卡
    open_clock_card(pb)
    assert_clock_card_clean(pb, "MediumClock")
    shot(pb, "MediumClock-app.png")
    close_cards(pb)

    # MediumLogin：登录框（两种方式并排）
    pb.evaluate("() => { window.loginEntry(); }")
    pb.wait_for_selector("#dlg-relogin[open]")
    pb.wait_for_timeout(150)
    login_shown = pb.evaluate("() => { const s = document.getElementById('rl-login'); return s && !s.hidden; }")
    assert login_shown, "MediumLogin: 登录表单一步未打开"
    shot(pb, "MediumLogin-app.png")
    pb.evaluate("() => { const d = document.getElementById('dlg-relogin'); if (d.open) d.close(); }")
    ctx_b.close()

    # ---- 主按钮三态：常态 / 悬停 / 按下（CSS :active），对 Polish 画板按钮一节 ----
    ctx_c = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    pz = ctx_c.new_page()
    pz.add_init_script(init_js)
    pz.goto("http://127.0.0.1:%d/index.html" % UI_PORT, wait_until="networkidle")
    wait_ready_desktop(pz)
    pz.wait_for_timeout(2000)   # 等「已更新」闪光过去，顶栏回到常态
    pz.evaluate("""() => {
      S.selected = new Set(["act-soon-1"]);
      if (typeof render === "function") render();
    }""")
    pz.wait_for_timeout(200)
    enabled = pz.evaluate("() => !document.getElementById('btn-plan').disabled")
    assert enabled, "BtnPrimary: 主按钮应可用（已选 1 场、登录与时间都就绪）"
    plan_btn = pz.locator("#btn-plan")
    plan_btn.screenshot(path=str(OUT_DIR / "BtnPrimary-normal-app.png"))
    print("captured BtnPrimary-normal-app.png")
    pz.hover("#btn-plan")
    pz.wait_for_timeout(220)
    plan_btn.screenshot(path=str(OUT_DIR / "BtnPrimary-hover-app.png"))
    print("captured BtnPrimary-hover-app.png")
    box = plan_btn.bounding_box()
    pz.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pz.mouse.down()
    pz.wait_for_timeout(200)
    plan_btn.screenshot(path=str(OUT_DIR / "BtnPrimary-pressed-app.png"))
    print("captured BtnPrimary-pressed-app.png")
    pz.mouse.up()
    ctx_c.close()


def run_proto_side(browser) -> list[str]:
    """原型画板逐张截图；画板页面直接按原尺寸打开（查看器同款 URL）。"""
    shots = []
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    page = ctx.new_page()
    for name, (w, h) in PROTO_ARTBOARDS.items():
        path = PROTO_DIR / f"{name}.dc.html"
        if not path.exists():
            print("skip (missing):", name)
            continue
        page.set_viewport_size({"width": w, "height": h})
        page.goto(f"http://127.0.0.1:{PROTO_PORT}/{name}.dc.html", wait_until="networkidle")
        try:
            page.wait_for_function(
                "() => { const b = document.body; return b && b.innerText.trim().length > 60; }",
                timeout=8000,
            )
        except Exception:
            raise AssertionError(f"{name}: 画板页面没有渲染出内容（support.js 是否在位）")
        page.wait_for_timeout(400)
        if name == "TimelineWide":
            # 画板正文里的可滚动列表滚到底，对程序侧「滚到底看记号」的取景
            page.evaluate("""() => {
              const cands = Array.from(document.querySelectorAll("*")).filter((el) =>
                el.scrollHeight > el.clientHeight + 40 && el.clientHeight > 150 &&
                getComputedStyle(el).overflowY !== "visible");
              cands.forEach((el) => { el.scrollTop = el.scrollHeight; });
            }""")
            page.wait_for_timeout(300)
        if name == "Settings":
            # 设置画板滚到「版本与更新」一行，对程序侧「程序组」取景
            page.evaluate("""() => {
              const all = Array.from(document.querySelectorAll("*"))
                .filter((el) => el.children.length === 0 && el.textContent.trim().indexOf("版本与更新") >= 0);
              if (!all.length) return;
              let el = all[0];
              for (const cand of all) {
                if (cand.textContent.length < el.textContent.length) el = cand;
              }
              if (el.scrollIntoView) el.scrollIntoView({ block: "center" });
            }""")
            page.wait_for_timeout(300)
        overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, f"{name}-proto: 画板横向溢出"
        page.screenshot(path=str(OUT_DIR / f"{name}-proto.png"))
        shots.append(f"{name}-proto.png")
        print("captured", f"{name}-proto.png")
    ctx.close()
    return shots


UI_PORT = 0
PROTO_PORT = 0


def main() -> None:
    global UI_PORT, PROTO_PORT
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old_png in OUT_DIR.glob("*.png"):
        old_png.unlink()

    items = build_activities()
    ui_httpd, UI_PORT = start_server(UI_DIR)
    proto_httpd, PROTO_PORT = start_server(PROTO_DIR)
    assert PROTO_DIR.joinpath("support.js").exists(), "原型 support.js 不在位，无法截原型画板"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                run_program_side(browser, items)
                proto_shots = run_proto_side(browser)
            finally:
                browser.close()
    finally:
        ui_httpd.shutdown()
        proto_httpd.shutdown()

    pngs = sorted(p.name for p in OUT_DIR.glob("*.png"))
    print(f"Captured {len(pngs)} PNGs:", pngs)
    expect = 24 + len(proto_shots)
    assert len(pngs) >= expect, f"预期至少 {expect} 张，实际 {len(pngs)}"


if __name__ == "__main__":
    main()
