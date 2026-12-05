# -*- coding: utf-8 -*-
"""独立于手机开关的自动恢复调度，只消费注入的检查结果与会话终态。

@author Env0i
"""
from __future__ import annotations

import threading

from domain.common.errors import ERR_BUSY
from domain.login.login_rules import auto_login_state
from domain.login.relogin_states import (
    RELOGIN_BACKOFF,
    RELOGIN_DEFERRED,
    RELOGIN_IDLE,
    RELOGIN_PAUSED,
    RELOGIN_STARTING,
    RELOGIN_SUCCESS,
    RELOGIN_TERMINAL_PHASES,
    RELOGIN_UNKNOWN,
    RELOGIN_WAITING,
)


class AutoReloginMonitor:
    def __init__(self, *, now, check, start, eligible, state, period=60, paused=None,
                 log=None, ready=None, on_change=None, on_failed=None):
        self._now = now
        self._log = log
        # 保存的密码被学校拒绝过就暂停：不再拿同一份密码去撞，等用户写入新密码
        self._paused = paused
        self._check = check
        self._start_relogin = start
        self._eligible = eligible
        self._state = state
        self._ready = ready
        self._on_change = on_change
        # 这一轮自动登录最终没成功时叫一次；同一轮不重复，登录恢复有效后再失效才会再叫。
        # pending 是有还没发出去的失败通知，notified 是这一轮已经发过。
        self._on_failed = on_failed
        self._failed_round = {"pending": False, "notified": False}
        self._period = period
        self._next_check = now() + period
        self._retry_at = 0
        self._expired = False
        self._inflight = False
        self._flow_id = ""
        self._failures = 0
        self._phase = RELOGIN_WAITING
        # 自动发起的一场已经转人工：界面据此把「自动登录中」换回失效提醒
        self._handoff = False
        self._generation = 0
        self._working = False
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        # 最近一次「自动发起重登」的事实，只记时间与方法，不记账号/验证码
        self._last_used_at = None      # 从未用过就是 None，0 表示「刚刚」
        self._last_used_method = ""
        self._last_view_signature = None

    def _log_event(self, event, **fields):
        if self._log is None:
            return
        try:
            self._log(event, **fields)
        except Exception:
            # 日志写不进去不影响调度
            pass

    def start(self):
        with self._lock:
            if self._thread is not None or self._stop.is_set():
                return
            self._thread = threading.Thread(target=self._run, name="auto-relogin", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    def _run(self):
        while not self._stop.wait(1):
            self.tick()
            self.notify_if_changed()

    def view(self, expired=None):
        with self._lock:
            state_expired = self._expired
            inflight = self._inflight
            handoff = self._handoff
            failures = self._failures
            retry_in_s = max(0, int(self._retry_at - self._now()))
        relay: dict[str, object] = {}
        try:
            relay = self._state() or {}
        except Exception:
            relay = {}
        expired = state_expired if expired is None else bool(expired)
        ready = (True, "")
        if expired and self._ready is not None:
            try:
                ready = self._ready()
            except Exception:
                ready = (False, "unknown")
        block = ready[1] if isinstance(ready, (tuple, list)) and len(ready) > 1 else ""
        return auto_login_state(expired=expired, ready=ready, block=block, relay=relay,
                                inflight=inflight, handoff=handoff, failures=failures,
                                retry_in_s=retry_in_s)

    def notify_if_changed(self):
        # 失败通知和界面推送同一拍发出：两者都要在锁外调外部回调，重入时不会握着锁
        self._notify_failed_round()
        view = self.view()
        with self._lock:
            retry_at = self._retry_at if view["auto_state"] == "backoff" else None
            signature = (view["auto_state"], view["auto_block"], retry_at)
            if signature == self._last_view_signature:
                return
            self._last_view_signature = signature
        if self._on_change is not None:
            try:
                self._on_change(view)
            except Exception:
                pass

    def observe_check(self, result):
        with self._lock:
            self._expired = result == "expired"
            self._next_check = self._now() + self._period
            if result == "valid":
                # 登录又有效了：下一段失效要能再发一次「自动登录也没成功」
                self._clear_failed_round()

    def request_recover(self):
        """报名进程确认登录失效、在等新登录态（决策 015）：下一拍立即自动登录一次。

        已经有一轮自动登录在跑就不重复发起；会跳过失败后的退避等待。
        """
        with self._lock:
            if self._inflight:
                return
            self._expired = True
            self._retry_at = 0

    def reset(self):
        with self._lock:
            self._generation += 1
            self._expired = self._inflight = False
            self._flow_id = ""
            self._failures = 0
            self._retry_at = 0
            self._next_check = self._now() + self._period
            self._phase = RELOGIN_WAITING
            self._handoff = False
            self._clear_failed_round()

    def snapshot(self):
        with self._lock:
            return {"state": self._phase, "inflight": self._inflight,
                    "failures": self._failures,
                    "handoff": self._handoff,
                    "retry_in": max(0, int(self._retry_at - self._now())),
                    # 单调钟只对「多久以前」有意义；原样给时间戳会让界面误当墙钟
                    "last_used_ago_s": (max(0, int(self._now() - self._last_used_at))
                                        if self._last_used_at is not None else None),
                    "last_used_method": self._last_used_method}

    def _paused_round(self):
        """暂停且登录已经失效：这一轮不会再自动重试，交给通知端口。

        在锁内调用，只改字段；找上门的外部回调一律由 _notify_failed_round 在锁外发。
        """
        self._phase = RELOGIN_PAUSED
        self._failed_round["pending"] = self._expired

    def _clear_failed_round(self):
        """这一轮翻篇了（重置、登录恢复有效、重登成功）：下一段失效要能再通知。"""
        self._failed_round.update(pending=False, notified=False)

    def _failed(self, now):
        self._failed_round["pending"] = True
        self._failures += 1
        wait = (60, 120, 300, 900)[min(self._failures - 1, 3)]
        self._retry_at = now + wait
        self._inflight = False
        self._phase = RELOGIN_BACKOFF
        self._log_event("auto_relogin_backoff", retry_in_s=wait)

    def _is_paused(self, generation) -> bool:
        """暂停开关：这一轮不再自动重试，由 _paused_round 记下要通知；端口在锁外问。"""
        if self._paused is None or not self._paused():
            return False
        with self._lock:
            if generation == self._generation:
                self._paused_round()
        return True

    def _notify_failed_round(self):
        """本轮最终没成功就通知一次；同一轮只叫一次，登录恢复有效后才重新计。

        判断与取标记在锁内，调端口在锁外：端口会发托盘与飞书，重入调度器时
        不能还握着这把锁。
        """
        with self._lock:
            first = self._failed_round["pending"] and not self._failed_round["notified"]
            self._failed_round["pending"] = False
            if first:
                self._failed_round["notified"] = True
        if first and self._on_failed is not None:
            try:
                self._on_failed()
            except Exception:
                pass

    def tick(self):
        # 只占调度槽；外部回调可能重入 Api/monitor，绝不在锁内调用。
        with self._lock:
            if self._working or self._stop.is_set():
                return
            self._working = True
            generation = self._generation
            inflight, flow_id = self._inflight, self._flow_id
        try:
            now = self._now()
            if inflight:
                state = self._state()
                with self._lock:
                    if generation != self._generation:
                        return
                    if state.get("flow_id") != flow_id:
                        # flow 被换掉了。区分两种原因：别的来源（手机发起、桌面
                        # 手动重登）接管 —— 那是人主动接手，不是自动重登失败；
                        # 自己的流程凭空消失 —— 才算这一轮没跑成。
                        taken_over = bool(state.get("live")) and bool(
                            state.get("flow_id"))
                        if taken_over:
                            self._inflight = False
                            self._phase = RELOGIN_IDLE
                        else:
                            self._failed(now)
                    elif state.get("state") == RELOGIN_SUCCESS:
                        self._inflight = self._expired = False
                        self._failures = 0
                        self._retry_at = 0
                        self._phase = RELOGIN_SUCCESS
                        self._handoff = False
                        self._next_check = now + self._period
                        self._clear_failed_round()
                    elif state.get("state") in RELOGIN_TERMINAL_PHASES:
                        self._failed(now)
                    else:
                        # 自动发起的一场在流程里转了人工（验证码认不出来）：这是交接，
                        # 不是失败，失败计数与退避都不动，只让界面能读出来。
                        if str(state.get("mode") or "") == "manual":
                            self._handoff = True
                        self._phase = str(state.get("state") or RELOGIN_STARTING)
                return
            if self._is_paused(generation):
                return
            if not self._eligible():
                return
            with self._lock:
                if generation != self._generation or self._stop.is_set():
                    return
                recover = self._expired and now >= self._retry_at
                check = not self._expired and now >= self._next_check
                if check:
                    self._next_check = now + self._period
            if recover:
                result = self._start_relogin()
                with self._lock:
                    if generation != self._generation:
                        return
                    if result.get("ok"):
                        self._inflight = True
                        self._flow_id = str(result.get("flow_id") or "")
                        self._phase = RELOGIN_STARTING
                        self._handoff = False
                        # 只记「什么时候、用什么方式」发起，方便界面解释最近一次自动恢复
                        self._last_used_at = now
                        self._last_used_method = "auto_ocr"
                    elif result.get("error") == ERR_BUSY:
                        # 拉列表/检查这类瞬时忙碌把发起挡回去了：不算失败，也不进退避，
                        # 下一拍再试（否则要白等 60 秒才开始登录）。
                        if self._phase != RELOGIN_DEFERRED:
                            self._log_event("auto_relogin_deferred", cause="busy")
                        self._phase = RELOGIN_DEFERRED
                    else:
                        self._failed(now)
            elif check:
                self._check()
        except Exception:
            # 门禁/状态故障按未知处理；不读取文件、不把异常内容带进公开状态。
            with self._lock:
                if generation == self._generation:
                    if self._expired:
                        self._failed(self._now())
                    else:
                        self._phase = RELOGIN_UNKNOWN
        finally:
            with self._lock:
                self._working = False
