# -*- coding: utf-8 -*-
"""按规则自动加入服务的通知投递、规则执行与到点进计划辅助。

拆出列表核对/筛选、到点进计划批处理与飞书/托盘投递细节，保持 auto_join.py 简短
（两文件都只依赖标准库与 domain.plan.auto_join_rules）。

@author Env0i
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import secrets
import threading
import uuid

from application.plan.auto_join_types import AutoJoinRuntimeFacts
from domain.plan import auto_join_rules

SCHOOL_TZ = timezone(timedelta(hours=8))
TERMINAL_TASKS = {"success", "already_signed", "failed", "canceled"}
_TRAY_TITLES = {
    "picked": "已按规则选中 1 场",
    "notify": "有一场符合规则的活动",
    "dropped": "规则已选的一场撤掉了",
    "missed": "规则已选的一场没报上",
    "login_needed": "登录已失效，开放前请手动登录",
}


def copy_record(rec: dict) -> dict:
    """落盘用的记录副本：只留 seen/picked/declined/daily，其余是运行时字段。"""
    return {
        "seen": list(rec.get("seen") or []),
        "picked": [dict(x) for x in (rec.get("picked") or []) if isinstance(x, dict)],
        "declined": list(rec.get("declined") or []),
        "daily": dict(rec.get("daily") or {"date": "", "count": 0}),
    }


def parse_school_epoch(value: object) -> float | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 19:
        return None
    try:
        parsed = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=SCHOOL_TZ).timestamp()


def fmt_mmdd_hhmm(epoch: float | None) -> str:
    return datetime.fromtimestamp(float(epoch), SCHOOL_TZ).strftime("%m-%d %H:%M") if epoch is not None else ""


def fmt_hhmm(epoch: float | None) -> str:
    return datetime.fromtimestamp(float(epoch), SCHOOL_TZ).strftime("%H:%M") if epoch is not None else ""


def school_date(epoch: float | None) -> str:
    return datetime.fromtimestamp(float(epoch), SCHOOL_TZ).strftime("%Y-%m-%d") if epoch is not None else ""


def school_datetime(epoch: float | None) -> str:
    return datetime.fromtimestamp(float(epoch), SCHOOL_TZ).strftime("%Y-%m-%d %H:%M:%S") if epoch is not None else ""


def format_picked(entry: dict, item: dict | None, last_errors: dict) -> dict:
    aid = str(entry.get("id") or "")
    act = item if isinstance(item, dict) else {}
    sign_s = str(entry.get("sign_start") or act.get("sign_start") or "")
    ep = parse_school_epoch(sign_s)
    return {
        "id": aid, "name": str(act.get("name") or aid),
        "type": str(act.get("type") or "").strip() or "其他",
        "open_text": fmt_mmdd_hhmm(ep),
        "enter_text": fmt_hhmm(ep - 600.0) if ep is not None else "",
        "last_error": str(last_errors.get(aid) or ""),
        "sign_start": sign_s,
        "act_start": str(act.get("act_start") or ""), "act_end": str(act.get("act_end") or ""),
    }


def make_item_notice(kind: str, aid: str, item: dict | None, reason: str, text: str, at: float) -> dict:
    act = item if isinstance(item, dict) else {}
    ep = parse_school_epoch(act.get("sign_start"))
    return {
        "id": "aj-%s" % uuid.uuid4().hex[:10], "kind": str(kind), "activity_id": str(aid),
        "name": str(act.get("name") or aid), "type": str(act.get("type") or "").strip() or "其他",
        "open_text": fmt_mmdd_hhmm(ep), "reason": str(reason or ""), "text": str(text or ""), "at": float(at),
    }


def feishu_card_body(notice: dict) -> bytes:
    kind = str(notice.get("kind") or "")
    title = _TRAY_TITLES.get(kind, "按规则自动加入提醒")
    body_text = str(notice.get("text") or "")
    if kind == "picked":
        if body_text.endswith("不想报就点撤掉。"):
            body_text = body_text[:-len("不想报就点撤掉。")] + "不想报就在电脑或手机上撤掉。"
        else:
            body_text += "\n不想报就在电脑或手机上撤掉。"
    elif kind == "notify":
        body_text += "\n想报就回电脑或手机加入计划。"
    card = {
        "config": {"wide_screen_mode": True},
        "header": {"template": "blue" if kind == "picked" else "orange",
                   "title": {"tag": "plain_text", "content": title}},
        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": body_text}}],
    }
    return json.dumps({"msg_type": "interactive", "card": card}, ensure_ascii=False).encode("utf-8")


def send_feishu_async(webhook: str, notice: dict, *, post_json, emit) -> None:
    if not webhook or not callable(post_json):
        return
    body = feishu_card_body(notice)

    def _run() -> None:
        try:
            post_json(webhook, body)
        except Exception as exc:  # noqa: BLE001 - 推送失败只记运行记录，不影响计划
            emit("log", "飞书推送失败：%s" % type(exc).__name__)

    threading.Thread(target=_run, daemon=True).start()


def dispatch_notice(*, notice: dict, state_fn, emit, notify_if_hidden,
                    feishu_url: str, post_json) -> None:
    emit("auto_join", {"notice": dict(notice), "state": state_fn()})
    emit("log", str(notice.get("text") or ""))
    title = _TRAY_TITLES.get(str(notice.get("kind") or ""), "自动加入提醒")
    if callable(notify_if_hidden):
        notify_if_hidden(title, str(notice.get("text") or ""))
    if feishu_url:
        send_feishu_async(feishu_url, notice, post_json=post_json, emit=emit)


def blocked_reason(facts: dict, runtime: AutoJoinRuntimeFacts) -> str:
    if not facts["terms"]:
        return "prereq_terms"
    if not facts["credentials"]:
        return "prereq_credentials"
    if not facts["ocr"]:
        return "prereq_ocr"
    if not facts["clock"]:
        return "prereq_clock"
    if str(runtime.get("login_result") or "") != "valid":
        if not runtime.get("relogin_ready") or runtime.get("relogin_paused"):
            return "prereq_login"
    return ""


def occupied_for_items(acts: dict, snap: dict | None,
                       picked: list[dict]) -> tuple[set[str], set[str], list[dict], list[dict]]:
    """返回 (已报名 id, 计划里未终态 id, 非规则占用行, 规则已选行)。

    规则已选单独返回，不混进占用行：核对时只让排在前面、本轮保留的规则已选
    参与后面那场的冲突判断。
    """
    in_plan: set[str] = set()
    signed_ids = {aid for aid, row in acts.items() if row.get("signed")}
    rows = [dict(row) for row in acts.values() if row.get("signed")]
    for task in (snap or {}).get("tasks") or ():
        if not isinstance(task, dict) or str(task.get("status") or "") in TERMINAL_TASKS:
            continue
        aid = str(task.get("activity_id") or "")
        if aid:
            in_plan.add(aid)
            rows.append(dict(acts[aid]) if aid in acts else {
                "id": aid, "name": str(task.get("name") or aid),
                "act_start": str(task.get("act_start") or ""),
                "act_end": str(task.get("act_end") or ""),
            })
    picked_rows = [dict(acts[str(p.get("id") or "")]) for p in picked
                   if str(p.get("id") or "") in acts]
    return signed_ids, in_plan, rows, picked_rows


def apply_recheck_drops(record: dict, last_errors: dict, verdicts: list[dict],
                        acts: dict, by_id: dict, now: float) -> tuple[bool, list[dict], list[str]]:
    dropped = {v["id"]: v for v in verdicts if v["verdict"] == "drop"}
    if not dropped:
        return False, [], []
    record["picked"] = [p for p in record["picked"] if str(p.get("id") or "") not in dropped]
    notices: list[dict] = []
    logs: list[str] = []
    for aid, info in dropped.items():
        last_errors.pop(aid, None)
        item = acts.get(aid) or by_id.get(aid) or {"id": aid}
        name = str(item.get("name") or aid)
        if info["reason"] == "signed":
            logs.append("规则已选的「%s」已报名，从待选列表移除" % name)
        else:
            msg = auto_join_rules.dropped_text(name, info["reason"], info.get("detail") or "")
            notices.append(make_item_notice("dropped", aid, item, info["reason"], msg, now))
    return True, notices, logs


def apply_evaluate_result(record: dict, res: dict, cfg: dict, now: float) -> tuple[bool, list[dict]]:
    if not (res["seen_add"] or res["pick"] or res["notify"]):
        return False, []
    seen_set = set(record["seen"])
    for aid in res["seen_add"]:
        if aid not in seen_set:
            record["seen"].append(aid)
            seen_set.add(aid)
    notices: list[dict] = []
    for item in res["pick"]:
        aid = str(item["id"])
        record["picked"].append({"id": aid, "sign_start": str(item.get("sign_start") or "")})
        record["daily"]["count"] = int(record["daily"].get("count") or 0) + 1
        ep = parse_school_epoch(item.get("sign_start"))
        msg = auto_join_rules.picked_text(str(item.get("name") or aid), fmt_mmdd_hhmm(ep))
        notices.append(make_item_notice("picked", aid, item, "", msg, now))
    for info in res["notify"]:
        item = info["item"]
        ep = parse_school_epoch(item.get("sign_start"))
        why = auto_join_rules.reason_text(info["reason"], info.get("detail") or "", cfg)
        msg = auto_join_rules.notify_text(str(item.get("name") or item["id"]), fmt_mmdd_hhmm(ep), why)
        notices.append(make_item_notice("notify", str(item["id"]), item, info["reason"], msg, now))
    return True, notices


def apply_missed_entries(record: dict, last_errors: dict, missed: list[dict],
                         acts: dict, now: float) -> list[dict]:
    missed_ids = {str(e["id"]) for e in missed}
    record["picked"] = [p for p in record["picked"] if str(p.get("id") or "") not in missed_ids]
    notices: list[dict] = []
    for entry in missed:
        aid = str(entry["id"])
        err = last_errors.pop(aid, "")
        ep = parse_school_epoch(entry.get("sign_start"))
        if not err:
            err = "开放前程序没在运行" if (ep is not None and now >= ep) else "离开放不到 100 秒"
        item = acts.get(aid) or {"id": aid, "sign_start": entry.get("sign_start") or ""}
        msg = auto_join_rules.missed_text(str(item.get("name") or aid), err)
        notices.append(make_item_notice("missed", aid, item, "missed", msg, now))
    return notices


def partition_picked(picked: list[dict], *, now: float | None,
                     editing: bool) -> tuple[list[dict], list[dict], list[dict]]:
    keep, enter, missed = [], [], []
    for entry in picked:
        ep = parse_school_epoch(entry.get("sign_start"))
        stage = auto_join_rules.entry_due(ep, now=now, editing=editing)
        if stage == "missed":
            missed.append(entry)
        elif stage == "enter":
            enter.append(entry)
        else:
            keep.append(entry)
    return keep, enter, missed


def submit_enter_batch(entries: list[dict], *, plan_snapshot, append_plan,
                       start_plan, retry_policy: dict) -> tuple[bool, str, bool]:
    batch = [{"id": str(e["id"])} for e in entries if e.get("id")]
    if not batch:
        return False, "没有可加入的活动", False
    running = (isinstance(plan_snapshot, dict)
               and str(plan_snapshot.get("status") or "") in {"ready", "running"})
    if running:
        res = append_plan(batch, source="rule")
        ok = bool(isinstance(res, dict) and res.get("ok"))
        return ok, "" if ok else str((res or {}).get("text") or (res or {}).get("error") or "没能加进计划"), False
    req_id = "rule-%s" % secrets.token_hex(6)
    res = start_plan(batch, False, retry_policy, req_id, source="rule")
    ok = bool(isinstance(res, dict) and res.get("ok"))
    return ok, "" if ok else str((res or {}).get("text") or (res or {}).get("error") or "没能开始计划"), ok


def apply_baseline(record: dict, rows: list[dict]) -> None:
    seen_set = set(record["seen"])
    for row in rows:
        aid = str(row.get("id") or "")
        if aid and aid not in seen_set:
            record["seen"].append(aid)
            seen_set.add(aid)


def apply_enter_success(record: dict, last_errors: dict, enter: list[dict], acts: dict) -> list[str]:
    enter_ids = {str(e["id"]) for e in enter}
    record["picked"] = [p for p in record["picked"] if str(p.get("id") or "") not in enter_ids]
    logs: list[str] = []
    for entry in enter:
        aid = str(entry["id"])
        last_errors.pop(aid, None)
        item = acts.get(aid) or {"id": aid, "sign_start": entry.get("sign_start") or ""}
        ep = parse_school_epoch(entry.get("sign_start") or item.get("sign_start"))
        logs.append(auto_join_rules.entered_text(str(item.get("name") or aid), fmt_hhmm(ep)))
    return logs


def after_enter_login(runtime: AutoJoinRuntimeFacts, enter: list[dict], acts: dict,
                      now: float | None) -> tuple[list[str], list[dict], bool]:
    """规则场次进计划成功后按登录状态补登录（决策 019 的 2026-12-05 修订）。

    返回（要写的运行记录、要发的通知、是否请求自动登录）。顺序是先进的计划、再补登录：
    自动登录在跑时开始计划会被忙碌门挡住，反过来才安全。登录还有效就什么都不做。
    """
    facts = runtime if isinstance(runtime, dict) else {}
    action = auto_join_rules.enter_login_action(
        str(facts.get("login_result") or ""), bool(facts.get("relogin_ready")),
        bool(facts.get("relogin_paused")))
    if action == "none":
        return [], [], False
    if action == "relogin":
        return ["登录已失效，已发起自动登录"], [], True
    notices: list[dict] = []
    for entry in enter or []:
        aid = str(entry.get("id") or "")
        if not aid:
            continue
        item = acts.get(aid) or {"id": aid, "sign_start": entry.get("sign_start") or ""}
        ep = parse_school_epoch(entry.get("sign_start") or item.get("sign_start"))
        notices.append(make_item_notice(
            "login_needed", aid, item, "login",
            auto_join_rules.login_needed_text(str(item.get("name") or aid), fmt_hhmm(ep)),
            float(now or 0.0)))
    return [], notices, False


def record_enter_errors(last_errors: dict, enter: list[dict], err: str) -> bool:
    changed = False
    for entry in enter:
        aid = str(entry["id"])
        if last_errors.get(aid) != err:
            last_errors[aid] = err
            changed = True
    return changed


def refresh_facts(cfg: dict, demo: bool, facts_pr: dict, runtime: AutoJoinRuntimeFacts, editing: bool,
                  effective_m: float | None, now_m: float, now: float | None) -> dict:
    snap = runtime.get("plan_snapshot")
    return {
        "enabled": cfg["enabled"], "demo": demo, "terms_ok": facts_pr["terms"],
        "editing": editing, "login_result": runtime.get("login_result") or "",
        "closing": runtime.get("closing"), "listing": runtime.get("listing"),
        "cancelling": runtime.get("cancelling"), "checking": runtime.get("checking"),
        "login_pending": runtime.get("login_pending"), "last_refresh_mono": effective_m,
        "now_mono": now_m, "plan_tasks": (snap or {}).get("tasks") if isinstance(snap, dict) else [], "now": now,
    }


def next_wake_timeout(picked: list[dict], *, now: float | None, editing: bool) -> float:
    timeout = 30.0
    if now is None or not picked:
        return timeout
    for entry in picked:
        ep = parse_school_epoch(entry.get("sign_start"))
        if ep is None:
            continue
        milestone = ep - (180.0 if (editing and ep - 600.0 <= now) else 600.0)
        if milestone > now:
            timeout = min(timeout, max(0.05, milestone - now))
    return timeout
