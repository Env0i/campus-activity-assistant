# -*- coding: utf-8 -*-
"""按规则自动加入报名计划的后台服务（外观类）。

只保留规则设置管理、对外状态与公开方法；共享状态、锁与学校时间文本在
auto_join_context，列表核对与筛选在 auto_join_select，到点进计划与补登录在
auto_join_enter，通知投递在 auto_join_notify，后台线程与刷新调度在
auto_join_schedule。五个协作模块与外观类共用同一把锁；
持锁期间只读写内存状态，绝不持锁调端口、做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from application.plan.auto_join_context import AutoJoinContext, copy_record, format_picked, school_datetime
from application.plan.auto_join_enter import AutoJoinEnterer
from application.plan.auto_join_notify import AutoJoinNotifier
from application.plan.auto_join_schedule import AutoJoinScheduler
from application.plan.auto_join_select import AutoJoinSelector
from domain.common.errors import ERR_DEMO
from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinPorts

_EDIT_PAUSE_S = 1800.0


class AutoJoinService:
    """按规则自动加入服务：只依赖注入端口，不直接碰基础设施模块。"""

    def __init__(self, *, ports: AutoJoinPorts):
        self._ctx = AutoJoinContext(ports)
        self._notifier = AutoJoinNotifier(self._ctx, state_fn=self.state)
        self._selector = AutoJoinSelector(self._ctx, self._notifier)
        self._enterer = AutoJoinEnterer(self._ctx, self._notifier, state_fn=self.state)
        self._scheduler = AutoJoinScheduler(self._ctx, tick=self.run_once)
        # 测试替身靠 _lock 判断是否持锁：它就是六个模块共用的那把锁
        self._lock = self._ctx.lock

    def start(self) -> None:
        self._ctx.ensure_loaded()
        demo = bool((self._ctx.ports.get("demo") or (lambda: False))())
        if not demo and self._ctx.load_settings()["enabled"]:
            self._ctx.keep_awake(True)
        self._scheduler.start_worker()

    def close(self) -> None:
        self._scheduler.close()
        self._ctx.keep_awake(False)

    def on_list(self, items) -> None:
        self._ctx.ensure_loaded()
        now_m = self._ctx.now_mono()
        rows = [dict(it) for it in (items or ()) if isinstance(it, dict)]
        with self._ctx.lock:
            self._ctx.mem["last_refresh_mono"] = now_m
            self._ctx.mem["recheck_items"] = rows
            self._ctx.mem["eval_items"] = list(rows)
        self._scheduler.wake_worker()

    def editing(self, on: bool) -> dict:
        self._ctx.ensure_loaded()
        now_m = self._ctx.now_mono()
        with self._ctx.lock:
            self._ctx.mem["editing_until"] = (now_m + _EDIT_PAUSE_S) if on else None
            paused = self._ctx.is_paused_locked(now_m)
        if not on:
            self._scheduler.wake_worker()
        return {"ok": True, "paused": paused}

    def _validate_enable(self, raw_dict: dict, cur_cfg: dict, new_cfg: dict,
                         confirmed_at: str) -> tuple[dict | None, str]:
        missing = auto_join_rules.missing_prereqs(self._ctx.prereq_facts())
        if missing:
            saved = dict(new_cfg, enabled=False, confirmed_at=confirmed_at)
            (self._ctx.ports.get("update_prefs") or (lambda _p: True))({"auto_join": saved})
            return {"ok": False, "error": "prereq", "missing": missing,
                    "text": "请先完成所需前提条件", "state": self.state()}, confirmed_at
        if not cur_cfg["enabled"] and not confirmed_at:
            if not raw_dict.get("confirmed"):
                return {"ok": False, "error": "confirm",
                        "text": "首次开启按规则自动加入前需要确认", "state": self.state()}, confirmed_at
            now = self._ctx.clock_epoch()
            confirmed_at = school_datetime(now) if now is not None else "confirmed"
        return None, confirmed_at

    def set_settings(self, raw) -> dict:
        self._ctx.ensure_loaded()
        if (self._ctx.ports.get("demo") or (lambda: False))():
            return {"ok": False, "error": ERR_DEMO, "text": "演示模式不会自动加入", "state": self.state()}
        raw_dict = raw if isinstance(raw, dict) else {}
        cur_cfg = self._ctx.load_settings()
        new_cfg = auto_join_rules.normalize_settings(raw_dict)
        confirmed_at = cur_cfg["confirmed_at"] or new_cfg["confirmed_at"]
        if new_cfg["enabled"]:
            err, confirmed_at = self._validate_enable(raw_dict, cur_cfg, new_cfg, confirmed_at)
            if err is not None:
                return err
        elif cur_cfg["enabled"]:
            with self._ctx.lock:
                picked_cnt = len(self._ctx.mem["record"]["picked"])
            if picked_cnt and not raw_dict.get("confirm_drop"):
                return {"ok": False, "error": "confirm_drop", "count": picked_cnt,
                        "text": "还有 %d 场规则已选活动未进计划" % picked_cnt, "state": self.state()}
        return self._apply_settings(cur_cfg, dict(new_cfg, confirmed_at=confirmed_at), raw_dict)

    def _apply_settings(self, cur_cfg: dict, saved_cfg: dict, raw_dict: dict) -> dict:
        (self._ctx.ports.get("update_prefs") or (lambda _p: True))({"auto_join": saved_cfg})
        to_save = None
        if cur_cfg["enabled"] and not saved_cfg["enabled"] and raw_dict.get("confirm_drop"):
            with self._ctx.lock:
                self._ctx.mem["record"]["picked"] = []
                self._ctx.mem["last_errors"].clear()
                self._ctx.mem["baseline_pending"] = False
                to_save = copy_record(self._ctx.mem["record"])
        elif not cur_cfg["enabled"] and saved_cfg["enabled"]:
            acts = (self._ctx.ports.get("activities") or (lambda: {}))() or {}
            with self._ctx.lock:
                if acts:
                    seen_set = set(self._ctx.mem["record"]["seen"])
                    for aid in acts:
                        if str(aid) not in seen_set:
                            self._ctx.mem["record"]["seen"].append(str(aid))
                            seen_set.add(str(aid))
                    self._ctx.mem["baseline_pending"] = False
                    to_save = copy_record(self._ctx.mem["record"])
                else:
                    self._ctx.mem["baseline_pending"] = True
        if to_save is not None:
            self._ctx.save_record_copy(to_save)
        self._ctx.keep_awake(bool(saved_cfg["enabled"]))
        if saved_cfg["enabled"]:
            self._scheduler.start_worker()
        self._scheduler.wake_worker()
        st = self.state()
        (self._ctx.ports.get("emit") or (lambda *_a: None))("auto_join", {"notice": None, "state": st})
        return {"ok": True, "state": st}

    def unpick(self, activity_id: str) -> dict:
        self._ctx.ensure_loaded()
        aid, removed, to_save = str(activity_id or ""), False, None
        with self._ctx.lock:
            kept = [row for row in self._ctx.mem["record"]["picked"] if str(row.get("id") or "") != aid]
            if len(kept) != len(self._ctx.mem["record"]["picked"]):
                removed = True
                self._ctx.mem["record"]["picked"] = kept
                self._ctx.mem["last_errors"].pop(aid, None)
                if aid and aid not in self._ctx.mem["record"]["declined"]:
                    self._ctx.mem["record"]["declined"].append(aid)
                to_save = copy_record(self._ctx.mem["record"])
        if to_save is not None:
            self._ctx.save_record_copy(to_save)
        st = self.state()
        if removed:
            (self._ctx.ports.get("emit") or (lambda *_a: None))("auto_join", {"notice": None, "state": st})
            self._scheduler.wake_worker()
            return {"ok": True, "state": st}
        return {"ok": False, "text": "这场已经不在规则已选里了", "state": st}

    def note_cancel(self, plan_id: str, task_id: str) -> None:
        self._ctx.ensure_loaded()
        snap_fn = self._ctx.ports.get("plan_snapshot")
        snap = snap_fn(str(plan_id)) if callable(snap_fn) else None
        aid = next((str(t.get("activity_id") or "") for t in ((snap or {}).get("tasks") or ())
                    if str((t or {}).get("task_id") or "") == str(task_id) and (t or {}).get("origin") == "rule"), "")
        if not aid:
            return
        with self._ctx.lock:
            if aid not in self._ctx.mem["record"]["declined"]:
                self._ctx.mem["record"]["declined"].append(aid)
            to_save = copy_record(self._ctx.mem["record"])
        self._ctx.save_record_copy(to_save)

    def reserved_rows(self, exclude_ids=()) -> list[dict]:
        self._ctx.ensure_loaded()
        excl = {str(x) for x in (exclude_ids or ())}
        with self._ctx.lock:
            ids = [str(r.get("id") or "") for r in self._ctx.mem["record"]["picked"] if str(r.get("id") or "") not in excl]
        if not ids:
            return []
        acts = (self._ctx.ports.get("activities") or (lambda: {}))() or {}
        return [dict(acts[aid]) for aid in ids if aid in acts]

    def state(self) -> dict:
        self._ctx.ensure_loaded()
        cfg = self._ctx.load_settings()
        demo = bool((self._ctx.ports.get("demo") or (lambda: False))())
        missing = auto_join_rules.missing_prereqs(self._ctx.prereq_facts())
        feishu = bool((self._ctx.ports.get("feishu_webhook") or (lambda: ""))())
        acts = (self._ctx.ports.get("activities") or (lambda: {}))() or {}
        now, now_m = self._ctx.clock_epoch(), self._ctx.now_mono()
        with self._ctx.lock:
            today_cnt, paused = self._ctx.roll_daily_locked(now), self._ctx.is_paused_locked(now_m)
            picked_raw = [dict(row) for row in self._ctx.mem["record"]["picked"]]
            last_errors, notices = dict(self._ctx.mem["last_errors"]), [dict(n) for n in self._ctx.mem["notices"]]
        return {
            "ok": True, "demo": demo, "settings": cfg, "missing": missing, "feishu": feishu,
            "today": today_cnt, "paused": paused, "notices": notices,
            "picked": [format_picked(r, acts.get(str(r.get("id") or "")), last_errors) for r in picked_raw],
        }

    def run_once(self) -> None:
        self._ctx.ensure_loaded()
        self._selector.process_pending_list()
        self._enterer.process_entries()
        self._scheduler.maybe_refresh()
