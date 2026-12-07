# -*- coding: utf-8 -*-
"""自动加入服务的共享状态包：状态锁、保存锁、唤醒事件、端口与内存记录。

外观类与各协作模块都直接读写这里的 mem 与 ports——这是只搬家不改行为的
取舍，状态封装留给后续批次。本模块还承接学校时间文本与落盘记录副本，
外观类的对外状态与各协作模块共用这些函数。
持有状态锁期间只读写内存状态，绝不调端口、做 IO、发事件或取保存锁；
保存锁只在 save_latest 里使用，加锁顺序固定为先保存锁、后状态锁。

@author Env0i
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import threading
import time
from typing import TYPE_CHECKING

from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinMemory, AutoJoinPorts

SCHOOL_TZ = timezone(timedelta(hours=8))


def _mono_default() -> float:
    return time.monotonic()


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


class AutoJoinContext:
    """自动加入的共享状态：状态锁、保存锁、唤醒事件、端口表与整份内存记录。"""

    def __init__(self, ports: AutoJoinPorts):
        self.lock = threading.Lock()
        # 专用于串行化落盘，顺序固定为先保存锁后状态锁，防止并发保存乱序覆盖
        self.save_lock = threading.Lock()
        self.wake = threading.Event()
        # ports.copy() 保留 TypedDict 的类型；dict(...) 会把它退化成 dict[str, object]
        self.ports: AutoJoinPorts = ports.copy()
        self.mem: AutoJoinMemory = {
            "loaded": False,
            "record": {"seen": [], "picked": [], "declined": [], "daily": {"date": "", "count": 0}},
            "recheck_items": None, "eval_items": None, "baseline_pending": False,
            "last_refresh_mono": None, "last_refresh_req_mono": None, "editing_until": None,
            "last_errors": {}, "notices": [], "last_clock_now": None,
            "started": False, "closed": False, "thread": None,
        }

    def now_mono(self) -> float:
        return float((self.ports.get("now_mono") or _mono_default)())

    def clock_epoch(self) -> float | None:
        now_fn = self.ports.get("clock_now")
        if callable(now_fn):
            try:
                val = float(now_fn())
                with self.lock:
                    self.mem["last_clock_now"] = val
                return val
            except Exception:
                pass
        with self.lock:
            return self.mem["last_clock_now"]

    def ensure_loaded(self) -> None:
        with self.lock:
            if self.mem["loaded"]:
                return
        loader = self.ports.get("load_record")
        loaded = copy_record(loader() if callable(loader) else {})
        with self.lock:
            if not self.mem["loaded"]:
                self.mem["record"] = loaded
                self.mem["loaded"] = True

    def save_latest(self) -> None:
        """在保存锁内读取最新内存记录后落盘，避免并发修改导致旧快照覆盖新记录。"""
        saver = self.ports.get("save_record")
        if not callable(saver):
            return
        with self.save_lock:
            with self.lock:
                latest = copy_record(self.mem["record"])
            saver(latest)

    def keep_awake(self, acquire: bool) -> None:
        fn = self.ports.get("keep_awake")
        ka = fn() if callable(fn) else fn
        if ka is not None:
            ka.acquire("auto_join") if acquire else ka.release("auto_join")

    def load_settings(self) -> dict:
        prefs: dict[str, object] = (self.ports.get("load_prefs") or (lambda: {}))()
        return auto_join_rules.normalize_settings(prefs.get("auto_join") if isinstance(prefs, dict) else None)

    def prereq_facts(self) -> dict:
        return {
            "credentials": bool((self.ports.get("credentials_saved") or (lambda: False))()),
            "ocr": bool((self.ports.get("ocr_ready") or (lambda: False))()),
            "clock": bool((self.ports.get("clock_ready") or (lambda: False))()),
            "terms": bool((self.ports.get("terms_ok") or (lambda: False))()),
        }

    def is_paused_locked(self, now_m: float) -> bool:
        until = self.mem["editing_until"]
        if until is None:
            return False
        if now_m >= until:
            self.mem["editing_until"] = None
            return False
        return True

    def roll_daily_locked(self, now: float | None) -> int:
        daily = self.mem["record"]["daily"]
        if now is None:
            return int(daily.get("count") or 0)
        today = school_date(now)
        if str(daily.get("date") or "") != today:
            daily["date"], daily["count"] = today, 0
        return int(daily.get("count") or 0)
