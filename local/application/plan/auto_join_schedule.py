# -*- coding: utf-8 -*-
"""自动加入服务的后台线程与刷新调度。

AutoJoinScheduler 管线程的起停、唤醒、等待时长与按需刷新；进程内函数
负责刷新事实与下次唤醒时间。持锁期间只读写内存状态，绝不持锁调端口、
做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Callable

from application.plan.auto_join_context import AutoJoinContext, parse_school_epoch
from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinRuntimeFacts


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


class AutoJoinScheduler:
    """后台线程、等待时长与按需刷新；tick 是外观类的一轮执行。"""

    def __init__(self, ctx: AutoJoinContext, tick: Callable[[], None]) -> None:
        self.ctx: AutoJoinContext = ctx
        self.tick: Callable[[], None] = tick

    def start_worker(self) -> None:
        with self.ctx.lock:
            if self.ctx.mem["closed"] or self.ctx.mem["started"]:
                return
            t = threading.Thread(target=self.worker_loop, daemon=True, name="auto-join")
            # 在状态锁内先启动线程、成功后再登记，避免 close() 读到未启动的线程而 join 报错；
            # worker_loop 第一步取同一把状态锁，会等这里出锁后才继续，不会死锁。
            t.start()
            self.ctx.mem["started"] = True
            self.ctx.mem["thread"] = t

    def close(self) -> None:
        with self.ctx.lock:
            self.ctx.mem["closed"] = True
            t = self.ctx.mem["thread"]
        self.wake_worker()
        if t is not None and t is not threading.current_thread():
            t.join(timeout=1.5)

    def wake_worker(self) -> None:
        self.ctx.wake.set()
        wake_port = self.ctx.ports.get("wake")
        if callable(wake_port):
            wake_port()

    def worker_loop(self) -> None:
        while True:
            with self.ctx.lock:
                if self.ctx.mem["closed"]:
                    return
                self.ctx.wake.clear()
            try:
                self.tick()
            except Exception as exc:  # noqa: BLE001 - 单轮异常只记不崩溃线程
                (self.ctx.ports.get("emit") or (lambda *_a: None))("log", "自动加入调度异常：%s" % type(exc).__name__)
            timeout = self.compute_wait_timeout()
            with self.ctx.lock:
                if self.ctx.mem["closed"] or self.ctx.wake.is_set():
                    continue
            wait_port = self.ctx.ports.get("wait")
            wait_port(timeout) if callable(wait_port) else self.ctx.wake.wait(timeout)

    def compute_wait_timeout(self) -> float:
        now, now_m = self.ctx.clock_epoch(), self.ctx.now_mono()
        with self.ctx.lock:
            picked = [dict(x) for x in self.ctx.mem["record"]["picked"]]
            editing = self.ctx.is_paused_locked(now_m)
        return next_wake_timeout(picked, now=now, editing=editing)

    def maybe_refresh(self) -> None:
        cfg, demo = self.ctx.load_settings(), bool((self.ctx.ports.get("demo") or (lambda: False))())
        if not cfg["enabled"] or demo:
            return
        runtime: AutoJoinRuntimeFacts
        runtime, facts_pr, now, now_m = (
            (self.ctx.ports.get("runtime_facts") or (lambda: {}))(), self.ctx.prereq_facts(),
            self.ctx.clock_epoch(), self.ctx.now_mono())
        with self.ctx.lock:
            last_m, req_m = self.ctx.mem["last_refresh_mono"], self.ctx.mem["last_refresh_req_mono"]
            effective_m = max(last_m, req_m) if (last_m is not None and req_m is not None) else (last_m if last_m is not None else req_m)
            editing = self.ctx.is_paused_locked(now_m)
        if not auto_join_rules.refresh_due(refresh_facts(cfg, demo, facts_pr, runtime, editing, effective_m, now_m, now)):
            return
        with self.ctx.lock:
            self.ctx.mem["last_refresh_req_mono"] = now_m
        (self.ctx.ports.get("list_now") or (lambda: None))()
