# -*- coding: utf-8 -*-
"""授时源槽位、两档冷却与空轮排期判定。

@author Env0i
"""
from __future__ import annotations

import threading
from typing import NamedTuple

# 失败退避目标为 5、10、20、之后 30 秒；实际等待还受最早可问时刻约束。
# 网络抖动通常几十秒内恢复，退避避免打爆时间服务器，也让界面有机会恢复。
# 退避只影响后台自动重试；手动可越过失败冷却，但仍受成功冷却与防连点约束。
RETRY_DELAYS_S = (5.0, 10.0, 20.0)
RETRY_MAX_DELAY_S = 30.0
FAILURE_COOLDOWN_S = 15.0            # 失败/无应答冷却：不频于 15 秒问同一台授时服务器
MANUAL_DEBOUNCE_S = 5.0              # 手动校准 5 秒内防连点


def retry_delay_s(failure_count: int) -> float:
    """按连续失败次数给出下一次自动重试的等待秒数。"""
    if failure_count <= 0:
        return 0.0
    if failure_count <= len(RETRY_DELAYS_S):
        return RETRY_DELAYS_S[failure_count - 1]
    return RETRY_MAX_DELAY_S


class _SyncOutcome(NamedTuple):
    retry_attempt: int
    retry_at_tick: float | None
    last_failure_source: str
    last_failure_reason: str


class _SourceSlot:
    """单源有界槽位：DNS/接收在后台线程，主调到期即返回；迟到的结果按代次丢弃。"""

    def __init__(self, source: str):
        self.source = source
        self.inflight = False
        self.last_attempt_tick = -1e18
        self.last_outcome = ""
        self.lock = threading.Lock()

    def _cooldown_for(self, ok_cd: float, fail_cd: float, manual: bool) -> float:
        if self.last_outcome == "ok":
            return ok_cd
        return 0.0 if (manual or self.last_outcome != "fail") else fail_cd

    def _remaining_locked(self, now_tick: float, ok_cd: float,
                          fail_cd: float, manual: bool) -> float:
        cd = self._cooldown_for(ok_cd, fail_cd, manual)
        if cd <= 0.0 or self.last_attempt_tick <= -1e17:
            return 0.0
        return max(0.0, cd - (now_tick - self.last_attempt_tick))

    def can_attempt(self, now_tick: float, ok_cd: float,
                    fail_cd: float | None = None, *, manual: bool = False) -> bool:
        fcd = ok_cd if fail_cd is None else fail_cd
        with self.lock:
            return not self.inflight and (
                now_tick - self.last_attempt_tick) >= self._cooldown_for(ok_cd, fcd, manual)

    def cooldown_remaining(self, now_tick: float, ok_cd: float,
                           fail_cd: float, *, manual: bool = False) -> float:
        with self.lock:
            return self._remaining_locked(now_tick, ok_cd, fail_cd, manual)

    def available_in_s(self, now_tick: float, ok_cd: float,
                       fail_cd: float, sync_timeout_s: float) -> float:
        """在途源先等本轮期限；其余源等自己的剩余冷却。"""
        with self.lock:
            if self.inflight:
                return max(0.0, self.last_attempt_tick + sync_timeout_s - now_tick)
            return self._remaining_locked(now_tick, ok_cd, fail_cd, False)

    def is_inflight(self) -> bool:
        with self.lock:
            return self.inflight

    def mark_outcome(self, ok: bool) -> None:
        with self.lock:
            self.last_outcome = "ok" if ok else "fail"


def earliest_available_delay_s(slots, now_tick: float, ok_cd: float,
                               fail_cd: float, sync_timeout_s: float,
                               *, minimum_s: float = 1.0) -> float:
    """空轮至少等一秒，并等到最早一个来源可能重新可问。"""
    delays = [s.available_in_s(now_tick, ok_cd, fail_cd, sync_timeout_s) for s in slots]
    return max(minimum_s, min(delays or [minimum_s]))


def retry_gate_open(now_tick: float, retry_at_tick: float | None, forced: bool) -> bool:
    """强制位只越过退避；未排期或已到退避点时放行。"""
    if forced:
        return True
    if retry_at_tick is None:
        return True
    return now_tick >= retry_at_tick


def sync_outcome(slots, now_tick: float, ok_cd: float, fail_cd: float,
                 sync_timeout_s: float, *, succeeded: bool,
                 retry_attempt: int, source_errors: dict) -> _SyncOutcome:
    """按本轮结果计算退避与失败字段；空轮不进入这里。"""
    if succeeded:
        return _SyncOutcome(0, None, "", "")
    retry_attempt += 1
    earliest = earliest_available_delay_s(
        slots, now_tick, ok_cd, fail_cd, sync_timeout_s, minimum_s=0.0)
    retry_at = now_tick + max(retry_delay_s(retry_attempt), earliest)
    if source_errors:
        source, reason = next(iter(source_errors.items()))
    else:
        # 样本不合簇：没有具体异常可报，不编造来源或原因
        source = ""
        reason = ""
    return _SyncOutcome(retry_attempt, retry_at, source, reason)


def _manual_empty_skip(slots, now_tick: float, ok_cd: float, fail_cd: float) -> dict:
    """在途不是刚校准成功；只有全部处于成功冷却才报告冷却。"""
    if any(s.is_inflight() for s in slots):
        return {"ok": True, "skipped": "busy"}
    remains = [s.cooldown_remaining(now_tick, ok_cd, fail_cd, manual=True) for s in slots]
    return {"ok": True, "skipped": "cooldown",
            "retry_in_s": round(max(0.0, min(remains or [0.0])), 2)}


def sync_gate(slots, now_tick: float, ok_cd: float, fail_cd: float,
              sync_timeout_s: float, *, manual: bool,
              last_manual_tick: float, manual_debounce_s: float) -> tuple:
    """选出可问来源；空轮给出人工原因或后台排期秒数。"""
    slots = list(slots)
    eligible = [s for s in slots if s.can_attempt(
        now_tick, ok_cd, fail_cd, manual=manual)]
    if eligible:
        if manual and (now_tick - last_manual_tick) < manual_debounce_s:
            return {"ok": True, "skipped": "debounce"}, [], 0.0
        return None, eligible, 0.0
    if manual:
        return _manual_empty_skip(slots, now_tick, ok_cd, fail_cd), [], 0.0
    delay = earliest_available_delay_s(slots, now_tick, ok_cd, fail_cd, sync_timeout_s)
    return {"ok": True, "skipped": "cooldown", "retry_in_s": round(delay, 2)}, [], delay
