# -*- coding: utf-8 -*-
"""自动加入服务的到点进计划与补登录。

AutoJoinEnterer 处理每轮的计划进场：分拣到点、错过、继续等；进程内函数
负责批量提交、成功与错误记录、成功后按登录状态补登录。
持锁期间只读写内存状态，绝不持锁调端口、做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, Callable

from application.plan.auto_join_context import AutoJoinContext, fmt_hhmm, parse_school_epoch
from application.plan.auto_join_notify import AutoJoinNotifier, make_item_notice
from application.plan.auto_join_types import AppendPlanPort, StartPlanPort
from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinRuntimeFacts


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


def submit_enter_batch(entries: list[dict], *, plan_snapshot, append_plan: AppendPlanPort,
                       start_plan: StartPlanPort, retry_policy: dict) -> tuple[bool, str, bool]:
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


class AutoJoinEnterer:
    """每轮的计划进场：分拣到点与错过、批量进计划、成功后补登录。"""

    def __init__(self, ctx: AutoJoinContext, notifier: AutoJoinNotifier, state_fn: Callable[[], dict]) -> None:
        self.ctx: AutoJoinContext = ctx
        self.notifier: AutoJoinNotifier = notifier
        self.state_fn: Callable[[], dict] = state_fn

    def process_entries(self) -> None:
        if (self.ctx.ports.get("demo") or (lambda: False))() or (now := self.ctx.clock_epoch()) is None:
            return
        # 规则开关关着时不进计划、也不发错过通知；端口调用在锁外完成
        settings = self.ctx.load_settings()
        if not settings["enabled"]:
            return
        now_m = self.ctx.now_mono()
        with self.ctx.lock:
            picked, paused = [dict(x) for x in self.ctx.mem["record"]["picked"]], self.ctx.is_paused_locked(now_m)
        if not picked:
            return
        _keep, enter, missed = partition_picked(picked, now=now, editing=paused)
        acts = (self.ctx.ports.get("activities") or (lambda: {}))() or {}
        if missed:
            with self.ctx.lock:
                notices = apply_missed_entries(self.ctx.mem["record"], self.ctx.mem["last_errors"], missed, acts, now)
                self.notifier.record_locked(notices)
            self.ctx.save_latest()
            self.notifier.push(notices)
        if enter:
            self.handle_enter(enter, acts)

    def handle_enter(self, enter: list[dict], acts: dict) -> None:
        runtime: AutoJoinRuntimeFacts = (self.ctx.ports.get("runtime_facts") or (lambda: {}))()
        prefs = (self.ctx.ports.get("load_prefs") or (lambda: {}))() or {}
        # 提交前再复核一次开关与仍在已选里的场次，盖住分拣后关开关或用户撤掉的情况；
        # 因不能持锁调端口，核对到提交之间仍有极短窗口无法关上，但此前的撤掉与关开关已生效。
        if not self.ctx.load_settings()["enabled"]:
            return
        with self.ctx.lock:
            picked_ids = {str(p.get("id") or "") for p in self.ctx.mem["record"]["picked"]}
            closed = self.ctx.mem["closed"]
        enter = [e for e in enter if str(e.get("id") or "") in picked_ids]
        if closed or not enter:
            return
        ok, err, started_new = submit_enter_batch(
            enter, plan_snapshot=runtime.get("plan_snapshot"), append_plan=self.ctx.ports["append_plan"],
            start_plan=self.ctx.ports["start_plan"], retry_policy=dict(prefs.get("retry_policy") or {}))
        emit: Callable[..., None] = self.ctx.ports.get("emit") or (lambda *_a: None)  # 下面直接 return 它的返回值，标明返回 None
        if ok:
            with self.ctx.lock:
                logs = apply_enter_success(self.ctx.mem["record"], self.ctx.mem["last_errors"], enter, acts)
                if started_new:
                    self.ctx.mem["editing_until"] = None
            self.ctx.save_latest()
            # 先进计划、再补登录：自动登录在跑时开始计划会被忙碌门挡住，反过来才安全。
            facts: AutoJoinRuntimeFacts = (self.ctx.ports.get("runtime_facts") or (lambda: {}))()
            extra, notices, relogin = after_enter_login(facts, enter, acts, self.ctx.clock_epoch())
            if relogin:
                (self.ctx.ports.get("request_relogin") or (lambda: None))()
            if notices:
                with self.ctx.lock:
                    self.notifier.record_locked(notices)
            self.notifier.push(notices, logs + extra)
            return emit("auto_join", {"notice": None, "state": self.state_fn()})
        with self.ctx.lock:
            changed = record_enter_errors(self.ctx.mem["last_errors"], enter, err)
        if changed:
            emit("auto_join", {"notice": None, "state": self.state_fn()})
