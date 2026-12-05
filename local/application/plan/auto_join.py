# -*- coding: utf-8 -*-
"""按规则自动加入报名计划的后台服务。

负责规则设置管理、首次开关基线与防睡眠维持、后台刷新调度、列表核对与筛选、
开放前 10 分钟分批送进计划、修改计划暂停以及站内/托盘/飞书通知推送。
持锁期间只读写内存状态，绝不持锁调端口、做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Callable, Sequence

from application.plan import auto_join_entry as _entry
from domain.common.errors import ERR_DEMO
from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinMemory, AutoJoinPorts, AutoJoinRuntimeFacts

_MAX_NOTICES = 20
_EDIT_PAUSE_S = 1800.0


def _mono_default() -> float:
    return time.monotonic()


class AutoJoinService:
    """按规则自动加入服务：只依赖注入端口，不直接碰基础设施模块。"""

    def __init__(self, *, ports: AutoJoinPorts):
        self._lock = threading.Lock()
        self._wake = threading.Event()
        # ports.copy() 保留 TypedDict 的类型；dict(...) 会把它退化成 dict[str, object]
        self._ports: AutoJoinPorts = ports.copy()
        self._mem: AutoJoinMemory = {
            "loaded": False,
            "record": {"seen": [], "picked": [], "declined": [], "daily": {"date": "", "count": 0}},
            "recheck_items": None, "eval_items": None, "baseline_pending": False,
            "last_refresh_mono": None, "last_refresh_req_mono": None, "editing_until": None,
            "last_errors": {}, "notices": [], "last_clock_now": None,
            "started": False, "closed": False, "thread": None,
        }

    def _now_mono(self) -> float:
        return float((self._ports.get("now_mono") or _mono_default)())

    def _clock_epoch(self) -> float | None:
        now_fn = self._ports.get("clock_now")
        if callable(now_fn):
            try:
                val = float(now_fn())
                with self._lock:
                    self._mem["last_clock_now"] = val
                return val
            except Exception:
                pass
        with self._lock:
            return self._mem["last_clock_now"]

    def _ensure_loaded(self) -> None:
        with self._lock:
            if self._mem["loaded"]:
                return
        loader = self._ports.get("load_record")
        loaded = _entry.copy_record(loader() if callable(loader) else {})
        with self._lock:
            if not self._mem["loaded"]:
                self._mem["record"] = loaded
                self._mem["loaded"] = True

    def _save_record_copy(self, rec: dict) -> None:
        saver = self._ports.get("save_record")
        if callable(saver):
            saver(_entry.copy_record(rec))

    def _keep_awake(self, acquire: bool) -> None:
        fn = self._ports.get("keep_awake")
        ka = fn() if callable(fn) else fn
        if ka is not None:
            ka.acquire("auto_join") if acquire else ka.release("auto_join")

    def _load_settings(self) -> dict:
        prefs: dict[str, object] = (self._ports.get("load_prefs") or (lambda: {}))()
        return auto_join_rules.normalize_settings(prefs.get("auto_join") if isinstance(prefs, dict) else None)

    def _prereq_facts(self) -> dict:
        return {
            "credentials": bool((self._ports.get("credentials_saved") or (lambda: False))()),
            "ocr": bool((self._ports.get("ocr_ready") or (lambda: False))()),
            "clock": bool((self._ports.get("clock_ready") or (lambda: False))()),
            "terms": bool((self._ports.get("terms_ok") or (lambda: False))()),
        }

    def _is_paused_locked(self, now_m: float) -> bool:
        until = self._mem["editing_until"]
        if until is None:
            return False
        if now_m >= until:
            self._mem["editing_until"] = None
            return False
        return True

    def _roll_daily_locked(self, now: float | None) -> int:
        daily = self._mem["record"]["daily"]
        if now is None:
            return int(daily.get("count") or 0)
        today = _entry.school_date(now)
        if str(daily.get("date") or "") != today:
            daily["date"], daily["count"] = today, 0
        return int(daily.get("count") or 0)

    def start(self) -> None:
        self._ensure_loaded()
        demo = bool((self._ports.get("demo") or (lambda: False))())
        if not demo and self._load_settings()["enabled"]:
            self._keep_awake(True)
        self._start_worker()

    def _start_worker(self) -> None:
        with self._lock:
            if self._mem["closed"] or self._mem["started"]:
                return
            self._mem["started"] = True
            t = threading.Thread(target=self._worker_loop, daemon=True, name="auto-join")
            self._mem["thread"] = t
        t.start()

    def close(self) -> None:
        with self._lock:
            self._mem["closed"] = True
            t = self._mem["thread"]
        self._wake_worker()
        if t is not None and t is not threading.current_thread():
            t.join(timeout=1.5)
        self._keep_awake(False)

    def _wake_worker(self) -> None:
        self._wake.set()
        wake_port = self._ports.get("wake")
        if callable(wake_port):
            wake_port()

    def _worker_loop(self) -> None:
        while True:
            with self._lock:
                if self._mem["closed"]:
                    return
                self._wake.clear()
            try:
                self.run_once()
            except Exception as exc:  # noqa: BLE001 - 单轮异常只记不崩溃线程
                (self._ports.get("emit") or (lambda *_a: None))("log", "自动加入调度异常：%s" % type(exc).__name__)
            timeout = self._compute_wait_timeout()
            with self._lock:
                if self._mem["closed"] or self._wake.is_set():
                    continue
            wait_port = self._ports.get("wait")
            wait_port(timeout) if callable(wait_port) else self._wake.wait(timeout)

    def _compute_wait_timeout(self) -> float:
        now, now_m = self._clock_epoch(), self._now_mono()
        with self._lock:
            picked = [dict(x) for x in self._mem["record"]["picked"]]
            editing = self._is_paused_locked(now_m)
        return _entry.next_wake_timeout(picked, now=now, editing=editing)

    def on_list(self, items) -> None:
        self._ensure_loaded()
        now_m = self._now_mono()
        rows = [dict(it) for it in (items or ()) if isinstance(it, dict)]
        with self._lock:
            self._mem["last_refresh_mono"] = now_m
            self._mem["recheck_items"] = rows
            self._mem["eval_items"] = list(rows)
        self._wake_worker()

    def editing(self, on: bool) -> dict:
        self._ensure_loaded()
        now_m = self._now_mono()
        with self._lock:
            self._mem["editing_until"] = (now_m + _EDIT_PAUSE_S) if on else None
            paused = self._is_paused_locked(now_m)
        if not on:
            self._wake_worker()
        return {"ok": True, "paused": paused}

    def _validate_enable(self, raw_dict: dict, cur_cfg: dict, new_cfg: dict,
                         confirmed_at: str) -> tuple[dict | None, str]:
        missing = auto_join_rules.missing_prereqs(self._prereq_facts())
        if missing:
            saved = dict(new_cfg, enabled=False, confirmed_at=confirmed_at)
            (self._ports.get("update_prefs") or (lambda _p: True))({"auto_join": saved})
            return {"ok": False, "error": "prereq", "missing": missing,
                    "text": "请先完成所需前提条件", "state": self.state()}, confirmed_at
        if not cur_cfg["enabled"] and not confirmed_at:
            if not raw_dict.get("confirmed"):
                return {"ok": False, "error": "confirm",
                        "text": "首次开启按规则自动加入前需要确认", "state": self.state()}, confirmed_at
            now = self._clock_epoch()
            confirmed_at = _entry.school_datetime(now) if now is not None else "confirmed"
        return None, confirmed_at

    def set_settings(self, raw) -> dict:
        self._ensure_loaded()
        if (self._ports.get("demo") or (lambda: False))():
            return {"ok": False, "error": ERR_DEMO, "text": "演示模式不会自动加入", "state": self.state()}
        raw_dict = raw if isinstance(raw, dict) else {}
        cur_cfg = self._load_settings()
        new_cfg = auto_join_rules.normalize_settings(raw_dict)
        confirmed_at = cur_cfg["confirmed_at"] or new_cfg["confirmed_at"]
        if new_cfg["enabled"]:
            err, confirmed_at = self._validate_enable(raw_dict, cur_cfg, new_cfg, confirmed_at)
            if err is not None:
                return err
        elif cur_cfg["enabled"]:
            with self._lock:
                picked_cnt = len(self._mem["record"]["picked"])
            if picked_cnt and not raw_dict.get("confirm_drop"):
                return {"ok": False, "error": "confirm_drop", "count": picked_cnt,
                        "text": "还有 %d 场规则已选活动未进计划" % picked_cnt, "state": self.state()}
        return self._apply_settings(cur_cfg, dict(new_cfg, confirmed_at=confirmed_at), raw_dict)

    def _apply_settings(self, cur_cfg: dict, saved_cfg: dict, raw_dict: dict) -> dict:
        (self._ports.get("update_prefs") or (lambda _p: True))({"auto_join": saved_cfg})
        to_save = None
        if cur_cfg["enabled"] and not saved_cfg["enabled"] and raw_dict.get("confirm_drop"):
            with self._lock:
                self._mem["record"]["picked"] = []
                self._mem["last_errors"].clear()
                self._mem["baseline_pending"] = False
                to_save = _entry.copy_record(self._mem["record"])
        elif not cur_cfg["enabled"] and saved_cfg["enabled"]:
            acts = (self._ports.get("activities") or (lambda: {}))() or {}
            with self._lock:
                if acts:
                    seen_set = set(self._mem["record"]["seen"])
                    for aid in acts:
                        if str(aid) not in seen_set:
                            self._mem["record"]["seen"].append(str(aid))
                            seen_set.add(str(aid))
                    self._mem["baseline_pending"] = False
                    to_save = _entry.copy_record(self._mem["record"])
                else:
                    self._mem["baseline_pending"] = True
        if to_save is not None:
            self._save_record_copy(to_save)
        self._keep_awake(bool(saved_cfg["enabled"]))
        if saved_cfg["enabled"]:
            self._start_worker()
        self._wake_worker()
        st = self.state()
        (self._ports.get("emit") or (lambda *_a: None))("auto_join", {"notice": None, "state": st})
        return {"ok": True, "state": st}

    def unpick(self, activity_id: str) -> dict:
        self._ensure_loaded()
        aid, removed, to_save = str(activity_id or ""), False, None
        with self._lock:
            kept = [row for row in self._mem["record"]["picked"] if str(row.get("id") or "") != aid]
            if len(kept) != len(self._mem["record"]["picked"]):
                removed = True
                self._mem["record"]["picked"] = kept
                self._mem["last_errors"].pop(aid, None)
                if aid and aid not in self._mem["record"]["declined"]:
                    self._mem["record"]["declined"].append(aid)
                to_save = _entry.copy_record(self._mem["record"])
        if to_save is not None:
            self._save_record_copy(to_save)
        st = self.state()
        if removed:
            (self._ports.get("emit") or (lambda *_a: None))("auto_join", {"notice": None, "state": st})
            self._wake_worker()
            return {"ok": True, "state": st}
        return {"ok": False, "text": "这场已经不在规则已选里了", "state": st}

    def note_cancel(self, plan_id: str, task_id: str) -> None:
        self._ensure_loaded()
        snap_fn = self._ports.get("plan_snapshot")
        snap = snap_fn(str(plan_id)) if callable(snap_fn) else None
        aid = next((str(t.get("activity_id") or "") for t in ((snap or {}).get("tasks") or ())
                    if str((t or {}).get("task_id") or "") == str(task_id) and (t or {}).get("origin") == "rule"), "")
        if not aid:
            return
        with self._lock:
            if aid not in self._mem["record"]["declined"]:
                self._mem["record"]["declined"].append(aid)
            to_save = _entry.copy_record(self._mem["record"])
        self._save_record_copy(to_save)

    def reserved_rows(self, exclude_ids=()) -> list[dict]:
        self._ensure_loaded()
        excl = {str(x) for x in (exclude_ids or ())}
        with self._lock:
            ids = [str(r.get("id") or "") for r in self._mem["record"]["picked"] if str(r.get("id") or "") not in excl]
        if not ids:
            return []
        acts = (self._ports.get("activities") or (lambda: {}))() or {}
        return [dict(acts[aid]) for aid in ids if aid in acts]

    def state(self) -> dict:
        self._ensure_loaded()
        cfg = self._load_settings()
        demo = bool((self._ports.get("demo") or (lambda: False))())
        missing = auto_join_rules.missing_prereqs(self._prereq_facts())
        feishu = bool((self._ports.get("feishu_webhook") or (lambda: ""))())
        acts = (self._ports.get("activities") or (lambda: {}))() or {}
        now, now_m = self._clock_epoch(), self._now_mono()
        with self._lock:
            today_cnt, paused = self._roll_daily_locked(now), self._is_paused_locked(now_m)
            picked_raw = [dict(row) for row in self._mem["record"]["picked"]]
            last_errors, notices = dict(self._mem["last_errors"]), [dict(n) for n in self._mem["notices"]]
        return {
            "ok": True, "demo": demo, "settings": cfg, "missing": missing, "feishu": feishu,
            "today": today_cnt, "paused": paused, "notices": notices,
            "picked": [_entry.format_picked(r, acts.get(str(r.get("id") or "")), last_errors) for r in picked_raw],
        }

    def run_once(self) -> None:
        self._ensure_loaded()
        self._process_pending_list()
        self._process_entries()
        self._maybe_refresh()

    def _push_notices(self, notices: list[dict], logs: Sequence[str] = ()) -> None:
        emit = self._ports.get("emit") or (lambda *_a: None)
        for line in logs:
            emit("log", line)
        feishu_url = str((self._ports.get("feishu_webhook") or (lambda: ""))() or "")
        for notice in notices:
            _entry.dispatch_notice(
                notice=notice, state_fn=self.state, emit=emit,
                notify_if_hidden=self._ports.get("notify_if_hidden"),
                feishu_url=feishu_url, post_json=self._ports.get("post_json"))

    def _record_notices_locked(self, notices: list[dict]) -> None:
        self._mem["notices"].extend(notices)
        if len(self._mem["notices"]) > _MAX_NOTICES:
            self._mem["notices"] = self._mem["notices"][-_MAX_NOTICES:]

    def _process_pending_list(self) -> None:
        with self._lock:
            recheck_rows, eval_rows, pending_base = (
                self._mem["recheck_items"], self._mem["eval_items"], self._mem["baseline_pending"])
        if recheck_rows is None and eval_rows is None:
            return
        cfg = self._load_settings()
        demo = bool((self._ports.get("demo") or (lambda: False))())
        if pending_base and recheck_rows is not None and cfg["enabled"]:
            return self._consume_baseline(recheck_rows)
        acts = (self._ports.get("activities") or (lambda: {}))() or {}
        for row in eval_rows or ():
            if row.get("id"):
                acts[str(row["id"])] = dict(row)
        now = self._clock_epoch()
        if now is None:
            return
        notices_out: list[dict]
        logs_out: list[str]
        notices_out, logs_out = [], []
        if recheck_rows is not None:
            with self._lock:
                self._mem["recheck_items"] = None
            self._run_recheck(recheck_rows, acts, now, notices_out, logs_out)
        if cfg["enabled"] and not demo and eval_rows is not None:
            now_m = self._now_mono()
            with self._lock:
                paused = self._is_paused_locked(now_m)
            if not paused:
                with self._lock:
                    self._mem["eval_items"] = None
                self._run_evaluate(eval_rows, cfg, acts, now, notices_out)
        else:
            with self._lock:
                self._mem["eval_items"] = None
        self._push_notices(notices_out, logs_out)

    def _consume_baseline(self, rows: list[dict]) -> None:
        with self._lock:
            _entry.apply_baseline(self._mem["record"], rows)
            self._mem["baseline_pending"] = False
            self._mem["recheck_items"] = self._mem["eval_items"] = None
            to_save = _entry.copy_record(self._mem["record"])
        self._save_record_copy(to_save)

    def _run_recheck(self, rows: list[dict], acts: dict, now: float,
                     notices_out: list[dict], logs_out: list[str]) -> None:
        runtime: AutoJoinRuntimeFacts = (self._ports.get("runtime_facts") or (lambda: {}))()
        with self._lock:
            picked = [dict(x) for x in self._mem["record"]["picked"]]
        if not picked:
            return
        signed_ids, _in_plan, occ, picked_rows = _entry.occupied_for_items(
            acts, runtime.get("plan_snapshot"), picked)
        by_id = {str(r["id"]): r for r in rows if r.get("id")}
        verdicts = auto_join_rules.recheck_picked(
            picked, by_id, now=now, signed_ids=signed_ids, occupied_rows=occ,
            picked_rows=picked_rows, validate=self._ports["validate"])
        with self._lock:
            changed, notices, logs = _entry.apply_recheck_drops(
                self._mem["record"], self._mem["last_errors"], verdicts, acts, by_id, now)
            if changed:
                self._record_notices_locked(notices)
                to_save = _entry.copy_record(self._mem["record"])
        if changed:
            self._save_record_copy(to_save)
            notices_out.extend(notices)
            logs_out.extend(logs)

    def _run_evaluate(self, rows: list[dict], cfg: dict, acts: dict, now: float, notices_out: list[dict]) -> None:
        runtime: AutoJoinRuntimeFacts = (self._ports.get("runtime_facts") or (lambda: {}))()
        blocked = _entry.blocked_reason(self._prereq_facts(), runtime)
        with self._lock:
            rec, today_cnt = _entry.copy_record(self._mem["record"]), self._roll_daily_locked(now)
        _signed, in_plan, occ, _picked_rows = _entry.occupied_for_items(
            acts, runtime.get("plan_snapshot"), rec["picked"])
        res = auto_join_rules.evaluate(
            rows, settings=cfg, seen=rec["seen"], declined=rec["declined"],
            picked_ids=[p.get("id") for p in rec["picked"]], in_plan_ids=in_plan,
            occupied_rows=occ, picked_today=today_cnt, now=now, blocked_reason=blocked,
            validate=self._ports["validate"])
        with self._lock:
            self._roll_daily_locked(now)
            changed, notices = _entry.apply_evaluate_result(self._mem["record"], res, cfg, now)
            if changed:
                self._record_notices_locked(notices)
                to_save = _entry.copy_record(self._mem["record"])
        if changed:
            self._save_record_copy(to_save)
            notices_out.extend(notices)

    def _process_entries(self) -> None:
        if (self._ports.get("demo") or (lambda: False))() or (now := self._clock_epoch()) is None:
            return
        now_m = self._now_mono()
        with self._lock:
            picked, paused = [dict(x) for x in self._mem["record"]["picked"]], self._is_paused_locked(now_m)
        if not picked:
            return
        _keep, enter, missed = _entry.partition_picked(picked, now=now, editing=paused)
        acts = (self._ports.get("activities") or (lambda: {}))() or {}
        if missed:
            with self._lock:
                notices = _entry.apply_missed_entries(self._mem["record"], self._mem["last_errors"], missed, acts, now)
                self._record_notices_locked(notices)
                to_save = _entry.copy_record(self._mem["record"])
            self._save_record_copy(to_save)
            self._push_notices(notices)
        if enter:
            self._handle_enter(enter, acts)

    def _handle_enter(self, enter: list[dict], acts: dict) -> None:
        runtime: AutoJoinRuntimeFacts = (self._ports.get("runtime_facts") or (lambda: {}))()
        prefs = (self._ports.get("load_prefs") or (lambda: {}))() or {}
        ok, err, started_new = _entry.submit_enter_batch(
            enter, plan_snapshot=runtime.get("plan_snapshot"), append_plan=self._ports["append_plan"],
            start_plan=self._ports["start_plan"], retry_policy=dict(prefs.get("retry_policy") or {}))
        emit: Callable[..., None] = self._ports.get("emit") or (lambda *_a: None)  # 下面直接 return 它的返回值，标明返回 None
        if ok:
            with self._lock:
                logs = _entry.apply_enter_success(self._mem["record"], self._mem["last_errors"], enter, acts)
                if started_new:
                    self._mem["editing_until"] = None
                to_save = _entry.copy_record(self._mem["record"])
            self._save_record_copy(to_save)
            # 先进计划、再补登录：自动登录在跑时开始计划会被忙碌门挡住，反过来才安全。
            facts: AutoJoinRuntimeFacts = (self._ports.get("runtime_facts") or (lambda: {}))()
            extra, notices, relogin = _entry.after_enter_login(facts, enter, acts, self._clock_epoch())
            if relogin:
                (self._ports.get("request_relogin") or (lambda: None))()
            if notices:
                with self._lock:
                    self._record_notices_locked(notices)
            self._push_notices(notices, logs + extra)
            return emit("auto_join", {"notice": None, "state": self.state()})
        with self._lock:
            changed = _entry.record_enter_errors(self._mem["last_errors"], enter, err)
        if changed:
            emit("auto_join", {"notice": None, "state": self.state()})

    def _maybe_refresh(self) -> None:
        cfg, demo = self._load_settings(), bool((self._ports.get("demo") or (lambda: False))())
        if not cfg["enabled"] or demo:
            return
        runtime: AutoJoinRuntimeFacts
        runtime, facts_pr, now, now_m = (
            (self._ports.get("runtime_facts") or (lambda: {}))(), self._prereq_facts(),
            self._clock_epoch(), self._now_mono())
        with self._lock:
            last_m, req_m = self._mem["last_refresh_mono"], self._mem["last_refresh_req_mono"]
            effective_m = max(last_m, req_m) if (last_m is not None and req_m is not None) else (last_m if last_m is not None else req_m)
            editing = self._is_paused_locked(now_m)
        if not auto_join_rules.refresh_due(_entry.refresh_facts(cfg, demo, facts_pr, runtime, editing, effective_m, now_m, now)):
            return
        with self._lock:
            self._mem["last_refresh_req_mono"] = now_m
        (self._ports.get("list_now") or (lambda: None))()
