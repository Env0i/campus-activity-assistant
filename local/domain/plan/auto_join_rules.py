# -*- coding: utf-8 -*-
"""按规则自动加入报名计划的纯判定与文案。

纯函数：不做 IO、不读墙钟、不起线程；当前时刻、已占用场次与冲突校验函数
由调用方传入。规则判断、到点进计划状态与后台刷新条件与前端保持同一口径。

@author Env0i
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
import math
from typing import Any
from datetime import datetime, timedelta, timezone

_SCHOOL_TZ = timezone(timedelta(hours=8))
_TERMINAL_TASK_STATES = {"success", "already_signed", "failed", "canceled"}
_PREREQ_ORDER = ("credentials", "ocr", "clock", "terms")
_ENTRY_OPEN_WINDOW_S = 600.0
_ENTRY_EDIT_GRACE_S = 180.0
_ENTRY_MISSED_S = 100.0
_REFRESH_INTERVAL_S = 600.0
_REFRESH_GUARD_S = 300.0
_MAX_TYPES = 20


def _school_epoch(value: object) -> float | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) != 19:
        return None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=_SCHOOL_TZ).timestamp()


def _parse_int(value: object, default: int = 0) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, float):
        if not math.isfinite(value) or value != int(value):
            return default
        num = int(value)
    elif isinstance(value, int):
        num = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        try:
            num = int(text)
        except ValueError:
            return default
    else:
        return default
    return num if num >= 0 else default


def _parse_nonneg_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, (int, float)):
        num = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        try:
            num = float(text)
        except ValueError:
            return default
    else:
        return default
    return num if math.isfinite(num) and num >= 0 else default


def _parse_points(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            num = float(text)
        except ValueError:
            return None
        return num if math.isfinite(num) else None
    return None


def _fmt_num(value: float) -> str:
    num = float(value)
    return str(int(num)) if num.is_integer() else str(num)


def normalize_settings(raw: object) -> dict:
    """把自动加入配置归一化为安全字典；非法字段回落默认值。"""
    src = raw if isinstance(raw, dict) else {}
    enabled = src.get("enabled") if isinstance(src.get("enabled"), bool) else False
    raw_types = src.get("types")
    types: list[str] = []
    seen_types: set[str] = set()
    if isinstance(raw_types, (list, tuple)):
        for entry in raw_types:
            if not isinstance(entry, str):
                continue
            cleaned = entry.strip()
            if not cleaned or cleaned in seen_types:
                continue
            seen_types.add(cleaned)
            types.append(cleaned)
            if len(types) >= _MAX_TYPES:
                break
    skip_raw = src.get("skip_no_cancel")
    skip_no_cancel = skip_raw if isinstance(skip_raw, bool) else True
    confirmed = src.get("confirmed_at")
    confirmed_at = confirmed if isinstance(confirmed, str) else ""
    return {
        "enabled": enabled,
        "types": types,
        "skip_no_cancel": skip_no_cancel,
        "daily_limit": _parse_int(src.get("daily_limit"), 0),
        "min_points": _parse_nonneg_float(src.get("min_points"), 0.0),
        "confirmed_at": confirmed_at,
    }


def missing_prereqs(facts: object) -> list[str]:
    """按固定顺序返回缺失的开启前提键列表。"""
    src = facts if isinstance(facts, dict) else {}
    return [key for key in _PREREQ_ORDER if not bool(src.get(key))]


def _conflict_partner_name(checked: dict) -> str:
    overlaps = checked.get("signed_overlaps") or []
    if overlaps and isinstance(overlaps[0], dict):
        signed = overlaps[0].get("signed") or {}
        if isinstance(signed, dict) and signed.get("name"):
            return str(signed["name"])
    for err in checked.get("errors") or []:
        if not isinstance(err, dict):
            continue
        if err.get("kind") == "signed_activity_overlap":
            signed = err.get("signed") or {}
            if isinstance(signed, dict) and signed.get("name"):
                return str(signed["name"])
        if err.get("kind") == "signed_activity_time_unknown" and err.get("name"):
            return str(err["name"])
    conflicts = checked.get("conflicts") or []
    if conflicts and isinstance(conflicts[0], dict):
        right = conflicts[0].get("right") or {}
        if isinstance(right, dict) and right.get("name"):
            return str(right["name"])
    return ""


def _evaluate_one(item: dict[str, Any], *, cfg: dict[str, Any],
                  in_plan_set: set[str], now: float, blocked_reason: str,
                  occupied: list[dict[str, Any]], picked_today: int,
                  picked_count: int,
                  validate: Callable[..., dict[str, Any]]) -> tuple[str, str, str]:
    """返回 (动作, reason, detail)：动作 ∈ {later, seen_only, notify, pick}。"""
    aid = str(item.get("id") or "")
    start_ep = _school_epoch(item.get("sign_start"))
    if start_ep is None:
        return "later", "", ""
    if bool(item.get("signed")) or aid in in_plan_set:
        return "seen_only", "", ""
    item_type = str(item.get("type") or "").strip() or "其他"
    if item_type not in cfg["types"]:
        return "seen_only", "", ""
    end_ep = _school_epoch(item.get("sign_end"))
    if end_ep is not None and end_ep <= now:
        return "seen_only", "", ""
    if now >= start_ep:
        return "notify", "already_open", ""
    if start_ep - now < _ENTRY_OPEN_WINDOW_S:
        return "notify", "too_close", ""
    if blocked_reason:
        return "notify", str(blocked_reason), ""
    if cfg["skip_no_cancel"]:
        cancel_allowed = item.get("cancel_allowed")
        if cancel_allowed is False:
            return "notify", "no_cancel", ""
        if cancel_allowed is None:
            return "later", "", ""
    if cfg["min_points"] > 0:
        pts = _parse_points(item.get("points"))
        if pts is None:
            return "later", "", ""
        if pts < cfg["min_points"]:
            return "notify", "points", ""
    checked = validate([item], now=now, signed_activities=occupied)
    if not checked.get("ok"):
        return "notify", "conflict", _conflict_partner_name(checked)
    if cfg["daily_limit"] > 0 and (picked_today + picked_count) >= cfg["daily_limit"]:
        return "notify", "daily_limit", ""
    return "pick", "", ""


def evaluate(items: Iterable[object] | None, *, settings: object,
             seen: Iterable[object] | None, declined: Iterable[object] | None,
             picked_ids: Iterable[object] | None,
             in_plan_ids: Iterable[object] | None,
             occupied_rows: Iterable[dict[str, Any]] | None, picked_today: int,
             now: float, blocked_reason: str,
             validate: Callable[..., dict[str, Any]]) -> dict[str, object]:
    """按开放先后逐场判断新活动：返回 seen_add / pick / notify / later。"""
    cfg = normalize_settings(settings)
    skip_ids = ({str(x) for x in (seen or ())}
                | {str(x) for x in (declined or ())}
                | {str(x) for x in (picked_ids or ())})
    in_plan_set = {str(x) for x in (in_plan_ids or ())}
    candidates = []
    for index, raw in enumerate(items or ()):
        if not isinstance(raw, dict):
            continue
        aid = str(raw.get("id") or "")
        if not aid or aid in skip_ids:
            continue
        ep = _school_epoch(raw.get("sign_start"))
        candidates.append((ep is None, ep if ep is not None else 0.0, index, raw))
    candidates.sort(key=lambda row: (row[0], row[1], row[2]))

    seen_add: list[str] = []
    pick: list[dict[str, Any]] = []
    notify: list[dict[str, object]] = []
    later: list[dict[str, Any]] = []
    occupied = list(occupied_rows or ())

    for _, _, _, item in candidates:
        aid = str(item.get("id") or "")
        action, reason, detail = _evaluate_one(
            item, cfg=cfg, in_plan_set=in_plan_set, now=now,
            blocked_reason=blocked_reason, occupied=occupied + pick,
            picked_today=int(picked_today or 0), picked_count=len(pick),
            validate=validate)
        if action == "later":
            later.append(item)
            continue
        seen_add.append(aid)
        if action == "notify":
            notify.append({"item": item, "reason": reason, "detail": detail})
        elif action == "pick":
            pick.append(item)
    return {"seen_add": seen_add, "pick": pick, "notify": notify, "later": later}


def recheck_picked(picked: Iterable[dict[str, Any]] | None,
                   items_by_id: dict[str, Any] | None, *, now: float,
                   signed_ids: Iterable[object] | None,
                   occupied_rows: Iterable[dict[str, Any]] | None,
                   validate: Callable[..., dict[str, Any]],
                   picked_rows: Iterable[dict[str, Any]] | None = ()) -> list[dict[str, str]]:
    """核对已选场次是否仍有效：消失、已报、已截止或改期撞时间则撤掉。

    「后选中」以 picked 名单先后为准：一场只和非规则占用、排在它前面且本轮
    已判定保留的规则已选比时间；排在后面的规则已选可能先被撤掉，不参与判断。
    """
    signed_set = {str(x) for x in (signed_ids or ())}
    items_map = items_by_id or {}
    picked_ids = [str((entry or {}).get("id") or "") for entry in picked or ()]
    picked_set = set(picked_ids)
    known = {str((row or {}).get("id") or ""): row
             for row in (picked_rows or ()) if isinstance(row, dict)}
    others = [row for row in (occupied_rows or ())
              if isinstance(row, dict)
              and str(row.get("id") or row.get("activity_id") or "") not in picked_set]
    kept: list[dict[str, Any]] = []
    out: list[dict[str, str]] = []
    for aid in picked_ids:
        item = items_map.get(aid)
        if not isinstance(item, dict):
            out.append({"id": aid, "verdict": "drop", "reason": "gone", "detail": ""})
            continue
        if aid in signed_set or bool(item.get("signed")):
            out.append({"id": aid, "verdict": "drop", "reason": "signed", "detail": ""})
            continue
        end_ep = _school_epoch(item.get("sign_end"))
        if end_ep is not None and end_ep <= now:
            out.append({"id": aid, "verdict": "drop", "reason": "closed", "detail": ""})
            continue
        if _school_epoch(item.get("sign_start")) is None:
            out.append({"id": aid, "verdict": "drop", "reason": "gone", "detail": ""})
            continue
        checked = validate([item], now=now, signed_activities=others + kept)
        if not checked.get("ok"):
            out.append({"id": aid, "verdict": "drop", "reason": "conflict",
                        "detail": _conflict_partner_name(checked)})
            continue
        kept.append(known.get(aid) or item)
        out.append({"id": aid, "verdict": "keep", "reason": "", "detail": ""})
    return out


def entry_due(sign_start_epoch: float | None, *, now: float | None,
              editing: bool) -> str:
    """判定规则已选场次此刻处于 wait / enter / missed 哪一阶段。"""
    if sign_start_epoch is None or now is None:
        return "wait"
    if now >= sign_start_epoch - _ENTRY_MISSED_S:
        return "missed"
    if now < sign_start_epoch - _ENTRY_OPEN_WINDOW_S:
        return "wait"
    if editing and now < sign_start_epoch - _ENTRY_EDIT_GRACE_S:
        return "wait"
    return "enter"


def refresh_due(facts: object) -> bool:
    """后端后台刷新时机判定：全部条件成立且距上次刷新满 600 秒才返回 True。"""
    src = facts if isinstance(facts, dict) else {}
    if not src.get("enabled") or src.get("demo") or not src.get("terms_ok"):
        return False
    if src.get("editing") or str(src.get("login_result") or "") != "valid":
        return False
    if (src.get("closing") or src.get("listing")
            or src.get("cancelling") or src.get("checking")
            or src.get("login_pending")):
        return False
    if "since_last_refresh_s" in src:
        since = src.get("since_last_refresh_s")
        if since is None or float(since) < _REFRESH_INTERVAL_S:
            return False
    else:
        last_mono = src.get("last_refresh_mono")
        now_mono = src.get("now_mono")
        if last_mono is None or now_mono is None or float(now_mono) - float(last_mono) < _REFRESH_INTERVAL_S:
            return False
    if src.get("plan_blocks_refresh"):
        return False
    tasks = src.get("plan_tasks")
    if tasks:
        now = src.get("now")
        for task in tasks:
            if not isinstance(task, dict):
                continue
            if str(task.get("status") or "") in _TERMINAL_TASK_STATES:
                continue
            open_ep = _school_epoch(task.get("sign_start"))
            if now is None or open_ep is None or (open_ep - float(now)) < _REFRESH_GUARD_S:
                return False
    return True


def reason_text(reason: str, detail: str = "", settings: object = None) -> str:
    """通知与提示里的未自动加入原因句。"""
    cfg = normalize_settings(settings)
    table = {
        "already_open": "已经开放了",
        "too_close": "离开放不到 10 分钟",
        "no_cancel": "这场报后不可退",
        "points": "实践分低于你设的 %s 分" % _fmt_num(cfg["min_points"]),
        "daily_limit": "今天已自动选中 %d 场，到了你设的上限" % int(cfg["daily_limit"]),
        "conflict": "和「%s」时间重叠" % (detail or "其他活动"),
        "prereq_terms": "还没同意新版条款",
        "prereq_credentials": "账号密码没有保存",
        "prereq_ocr": "验证码识别没有启用",
        "prereq_clock": "北京时间暂不可用",
        "prereq_login": "登录已失效，自动登录也暂停了",
    }
    return table.get(str(reason or ""), str(reason or ""))


def picked_text(name: str, open_text: str) -> str:
    return ("已按规则选中「%s」，%s 开放，开放前 10 分钟自动放进报名计划。不想报就点撤掉。"
            % (name, open_text))


def notify_text(name: str, open_text: str, reason: str) -> str:
    return "发现符合规则的「%s」，%s 开放；%s，没有自动加入。" % (name, open_text, reason)


def dropped_text(name: str, reason: str, detail: str = "") -> str:
    causes = {
        "gone": "从活动列表里消失了",
        "closed": "已经截止了",
        "conflict": "改了时间，和「%s」撞上了" % (detail or "其他活动"),
    }
    cause = causes.get(str(reason or ""), "不再符合条件")
    return "规则已选的「%s」%s，已撤掉。" % (name, cause)


def missed_text(name: str, reason: str) -> str:
    return "规则已选的「%s」没能在开放前放进报名计划（%s），这场没报。" % (name, reason)


def entered_text(name: str, enter_text: str) -> str:
    return "规则已选的「%s」已放进报名计划，%s 开放" % (name, enter_text)


def enter_login_action(login_result: str, relogin_ready: bool, relogin_paused: bool) -> str:
    """进计划之后按登录状态决定补登录的动作（决策 019 的 2026-12-05 修订）。

    "none"：登录还有效；"relogin"：失效但能自动重登，直接请求一次自动登录；
    "manual"：失效且自动登录补不回（暂停、没存账号或没装验证码识别），只能提醒手动登录。
    """
    if str(login_result or "") == "valid":
        return "none"
    if relogin_ready and not relogin_paused:
        return "relogin"
    return "manual"


def login_needed_text(name: str, open_text: str) -> str:
    """规则场次已进计划、但登录补不回来时的提醒正文。

    自动登录暂停、没存账号、没装验证码识别都会走到这里，正文只说电脑补不回自动登录；
    没有开放时刻就不写「{open_text} 开放」。
    """
    if open_text:
        return ("「%s」已放进报名计划，%s 开放。电脑现在没法自动登录，请在开放前打开工具重新登录。"
                % (name, open_text))
    return "「%s」已放进报名计划。电脑现在没法自动登录，请在开放前打开工具重新登录。" % (name,)
