#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多活动报名计划的纯本地协调核心。

这里刻意不依赖 pywebview、Playwright 或学校站点：报名开放时间只负责分批，
活动举办起止时间只负责冲突校验，实际提交由 app.py 注入的 runner 完成。

@author Env0i
"""
from __future__ import annotations

from datetime import datetime
import threading
import time
from typing import Callable, Iterable

# 学校时间只有一份解析口径（UTC+8）；本机 saved_at/生命周期文本不走这里。
# 源码态 local/ 在 sys.path 上时用裸导入（与 grab.py 一致）；作为
# local.signup_plan 包导入（测试/工具）时退回相对导入。
try:
    from infrastructure.clock.time_contract import TIME_FORMAT, parse_school_time, school_epoch, default_now
except ImportError:  # pragma: no cover - 取决于导入方式
    from .infrastructure.clock.time_contract import (TIME_FORMAT, parse_school_time, school_epoch,
                                default_now)
# 校时失效由 business_clock 定义；协调器只捕获这一种，不吞其它异常
try:
    from infrastructure.clock.business_clock import ClockUnavailable
except ImportError:  # pragma: no cover
    from .infrastructure.clock.business_clock import ClockUnavailable
try:
    from domain.plan.plan_validation import signed_occupancy as _signed_occupancy, validate_plan_rows
    from domain.plan.task_states import ACTIVE_WAIT_STATES, RUNNING_STATES, TASK_ALREADY_SIGNED, TASK_CANCELED, TASK_FAILED, TASK_QUEUED, TASK_SUBMITTING, TASK_SUCCESS, TASK_WAITING, TERMINAL_TASK_STATES
except ImportError:  # pragma: no cover
    from .domain.plan.plan_validation import signed_occupancy as _signed_occupancy, validate_plan_rows
    from .domain.plan.task_states import ACTIVE_WAIT_STATES, RUNNING_STATES, TASK_ALREADY_SIGNED, TASK_CANCELED, TASK_FAILED, TASK_QUEUED, TASK_SUBMITTING, TASK_SUCCESS, TASK_WAITING, TERMINAL_TASK_STATES
try:
    from signup_task_spec import TaskSpec
except ImportError:  # pragma: no cover - 取决于导入方式
    from .signup_task_spec import TaskSpec


# 报名模式三分类：预报名 / 立即报名（抢名额）/ 已截止，都是正式产品模式
SIGNUP_MODES = ("pre_register", "instant_signup", "closed")

# 一次性运行时 checkpoint：第一次写入后固定，迟到/重放事件不得改写；
# attempts/last_reason 是进度字段，跟随最新一次提交。
# retry_deadline 允许单调变大（黄金风暴 404 自适应扩窗只改 worker 有效截止），
# 但不允许被迟到/重放事件改小——计划快照的 retry_for_s/sign_end/max_attempts
# 永远冻结在接纳时刻，扩窗绝不改写它们。
CHECKPOINT_FIELDS = ("run_started_at", "page_opened_at", "watch_started_at")
GROWABLE_FIELDS = ("retry_deadline",)


def parse_timestamp(value: object) -> datetime | None:
    """解析学校返回的时间；缺失、非法值都返回 None，不猜当前日期。

    返回带东八区时区的 datetime：同一串学校时间在任何本机时区下
    `.timestamp()` 都必须相等。
    """
    return parse_school_time(value)


def classify_signup_mode(sign_start: str, sign_end: str,
                         now: float | None = None) -> str:
    """按报名窗口把活动分成三种执行模式（前后端共用的唯一口径）。

    - sign_end 能解析且已过去 → closed：报名资格已结束，只读查看；
    - sign_start 在未来 → pre_register：预报名，等学校原定开放时刻提交；
    - 其余（已开放，含 sign_end 缺失/非法）→ instant_signup：
      立即报名/抢名额，从本次启动立即执行。
    截止缺失沿用 worker 的安全回退，不误当成已截止；
    活动举办时间 act_start/act_end 不参与分类——它只用于冲突检查。
    """
    now = default_now() if now is None else now
    end = parse_timestamp(sign_end)
    if end is not None and end.timestamp() <= now:
        return "closed"
    start = parse_timestamp(sign_start)
    if start is not None and start.timestamp() > now:
        return "pre_register"
    return "instant_signup"


def intervals_overlap(start_a: datetime, end_a: datetime,
                      start_b: datetime, end_b: datetime) -> bool:
    """按半开区间判断举办时间是否重叠，首尾相接不算冲突。"""
    return start_a < end_b and start_b < end_a


def validate_plan(activities: Iterable[dict], now: float | None = None,
                  signed_activities: Iterable[dict] | None = None) -> dict:
    """校验计划并返回冲突双方；结果可直接序列化给 UI。

    报名截止 sign_end 已过的活动报 sign_end_passed：报名资格看报名截止，
    活动举办时间只用于冲突与完整性检查，不因举办时间已开始/结束而拦截。
    signed_activities 是学校列表里 signed=true 的全量活动（不是本次选择）：
    它代表已占用的举办时段，必须与本次选择按 act_start/act_end 半开区间比较；
    缺少举办时段时保守阻止，不静默放行。
    """
    rows = list(activities or [])
    now_ts = default_now() if now is None else now
    return validate_plan_rows(
        rows, now_ts, signed_activities,
        parse_ts=parse_timestamp,
        classify_mode=classify_signup_mode,
        overlap_fn=intervals_overlap,
        make_spec=TaskSpec.from_activity,
    )


def group_by_sign_start(specs: Iterable[TaskSpec]) -> list[list[TaskSpec]]:
    """按完整报名开放时间分组，返回从早到晚的并发批次。"""
    groups: dict[datetime, list[TaskSpec]] = {}
    for spec in specs:
        when = parse_timestamp(spec.sign_start)
        if when is None:
            continue
        groups.setdefault(when, []).append(spec)
    return [groups[key] for key in sorted(groups)]


class PlanCoordinator:
    """按开放批次运行任务，并隔离每个任务的状态与取消信号。"""

    def __init__(self, plan_id: str, specs: Iterable[TaskSpec],
                 runner: Callable[[TaskSpec, threading.Event, Callable[[str, dict | None], None]], dict],
                 emit: Callable[[str, dict], None],
                 now: Callable[[], float] | None = None,
                 sleep: Callable[[float], None] | None = None) -> None:
        self.plan_id = str(plan_id)
        self.specs = list(specs)
        self.runner = runner
        self.emit = emit
        self.now = now or default_now
        self.sleep = sleep or time.sleep
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._events = {spec.task_id: threading.Event() for spec in self.specs}
        self._states = {spec.task_id: TASK_QUEUED for spec in self.specs}
        # 运行时 checkpoint（本次启动/页面打开/盯按钮/重试截止）：worker 事件
        # 到达时写入，页面重载后从 plan snapshot 恢复真实节点，不用当前时间
        # 伪造历史。checkpoint 先到先得；attempts/last_reason 跟随最新提交。
        self._details: dict[str, dict] = {}
        self._thread: threading.Thread | None = None
        # 运行中追加用：已启动场次、追加时刻、「调度已收尾」标记；只在 _lock 内读写。
        self._started: set[str] = set()
        self._appended_at: dict[str, float] = {}
        self._finished = False
        # 锁顺序（P2-1）：协调器状态锁只保护内存，绝不跨出本对象调用 emit。
        # 发布事件统一在释放状态锁之后、由独立的 _emit_lock 串行化：
        #   Api 锁 → 协调器锁（snapshot）与 协调器锁 → Api 锁（emit）不再构成环。
        self._emit_lock = threading.Lock()
        self._emit_errors: list[str] = []
        # 不可变状态快照：Api 的 busy 判定只读这一个字符串，不取协调器锁
        self._status_cache = "ready"

    def published_status(self) -> str:
        """锁外可读的计划状态（只返回已发布的不可变字符串）。"""
        return str(self._status_cache)

    def _publish(self, kind: str, payload: dict) -> None:
        """串行发布事件；回调异常隔离，绝不让任务线程死在桥接上（D-05）。"""
        with self._emit_lock:
            try:
                self.emit(kind, payload)
            except Exception as exc:      # noqa: BLE001 - 回调异常只记录，不杀任务
                self._emit_errors.append("%s: %s" % (kind, type(exc).__name__))

    def start(self) -> None:
        """只启动一个协调线程；批次内部再各起一个任务线程。"""
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("计划已经在运行")
            payload = self._plan_payload("ready")
            self._status_cache = "ready"
            self._thread = threading.Thread(target=self._run, name="signup-plan", daemon=True)
        # 事件在状态锁外发布：桥接回调可能同步读 Api 快照（P2-1）
        self._publish("plan", payload)
        self._thread.start()

    def cancel_task(self, task_id: str) -> bool:
        payload = None
        with self._lock:
            event = self._events.get(str(task_id))
            state = self._states.get(str(task_id))
            if event is None or state in TERMINAL_TASK_STATES:
                return False
            event.set()
            if state in ACTIVE_WAIT_STATES:
                payload = self._set_state_locked(str(task_id), TASK_CANCELED,
                                                {"reason": "你取消了这一场"})
        if payload is not None:
            self._publish("task", payload)
        return True

    def stop(self) -> bool:
        payloads = []
        with self._lock:
            if self._stop.is_set():
                return False
            self._stop.set()
            for task_id, event in self._events.items():
                event.set()
                if self._states.get(task_id) in ACTIVE_WAIT_STATES:
                    payload = self._set_state_locked(task_id, TASK_CANCELED,
                                                     {"reason": "计划已停止"})
                    if payload is not None:
                        payloads.append(payload)
            # 即使没有可取消场次，停止本身也改变计划状态
            self._status_cache = self._plan_status_locked()
        for payload in payloads:
            self._publish("task", payload)
        return True

    def snapshot(self) -> dict:
        with self._lock:
            return self._plan_payload(self._plan_status_locked())

    def add_tasks(self, specs: Iterable[TaskSpec]) -> bool:
        """运行中追加场次：整批接纳或整批拒绝（已停止、已收尾、编号重复）。
        锁内只改内存；事件在锁外按「先 plan 再逐场 task」发布（P2-1）。
        """
        added = list(specs)
        if not added or self._stop.is_set() or self._finished:
            return False
        try:
            appended_at = self.now()
        except ClockUnavailable:
            return False
        with self._lock:
            if self._stop.is_set() or self._finished:
                return False
            known = {spec.task_id for spec in self.specs}
            incoming = {spec.task_id for spec in added}
            if len(incoming) != len(added) or "" in incoming or known & incoming:
                return False
            for spec in added:
                self.specs.append(spec)
                self._events[spec.task_id] = threading.Event()
                self._states[spec.task_id] = TASK_WAITING
                if spec.signup_mode == "instant_signup":
                    self._appended_at[spec.task_id] = appended_at
            self._status_cache = self._plan_status_locked()
            payload = self._plan_payload(self._status_cache)
            payloads = [self._apply_state_locked(spec.task_id, TASK_WAITING) for spec in added]
        self._publish("plan", payload)
        for item in payloads:
            if item is not None:
                self._publish("task", item)
        return True

    def next_prepare_epoch(self) -> "float | None":
        """仍未终态场次里最早的准备时刻（业务 epoch）；没有返回 None。
        供父层在最早准备点前 20 秒请求一次时钟重校（决策 012）。"""
        with self._lock:
            pending = [spec for spec in self.specs
                       if self._states.get(spec.task_id) not in TERMINAL_TASK_STATES]
            if not pending:
                return None
            return min(self._prepare_ts(spec) for spec in pending)

    def _run(self) -> None:
        # 每场按自己的准备时刻调度：instant_signup 立即拉起，pre_register 在开放前 lead_s 秒。
        # 调度循环每轮重取未启动场次，运行中追加的更早场次因此能插到前面；
        # 没有未启动场次、且已启动线程都落定之后才收尾（见 _next_batch_locked）。
        # 校时失效：不启动新 worker，取消未启动场次；已启动场次由各自的
        # worker 时钟门禁收尾，这里绝不置它们的取消信号。plan_done 只发一次。
        running: list[threading.Thread] = []
        clock_lost = ""
        try:
            self._started_at = self.now()
            queued = [spec for spec in self.specs if self._states.get(spec.task_id) == TASK_QUEUED]
            for spec in queued:
                self._set_state(spec.task_id, TASK_WAITING)
            while not self._stop.is_set():
                with self._lock:
                    prepare_ts = self._next_batch_locked()
                    done = prepare_ts is None and not any(t.is_alive() for t in running)
                    if done:
                        self._finished = True
                if done:
                    break
                if prepare_ts is None:
                    self.sleep(0.05)      # 只等已启动线程落定；等待期间不读时钟
                    continue
                if self.now() < prepare_ts:
                    self.sleep(min(0.2, max(0.01, prepare_ts - self.now())))
                    continue
                with self._lock:
                    if self._stop.is_set():
                        break
                    due = self._take_due_locked(prepare_ts)
                self._start_batch(due, running)
        except ClockUnavailable as exc:
            clock_lost = str(exc)
            # 不启动新 worker；未启动场次如实标「本场未启动」，不冒充学校拒绝。
            # 已启动场次由各自 worker 的时钟门禁收尾，这里不碰它们的取消信号。
            with self._lock:
                self._finished = True
                unstarted = [task_id for task_id, state in self._states.items()
                             if state in ACTIVE_WAIT_STATES]
            for task_id in unstarted:
                self._set_state(task_id, TASK_CANCELED,
                                {"reason": "北京时间暂不可用，本场未启动"})
        finally:
            # 不在批次间 join：任务线程独立跑完（重试中的场次不阻塞后续调度）；
            # 收尾统一等待全部落定，再发唯一一次 plan_done。校时失效时 join 有界，
            # 不让一个永不结束的等待把 plan_done 藏起来。
            with self._lock:
                self._finished = True
            limit = max(60.0, float(max([int(s.retry_for_s or 0) for s in self.specs] or [0]))) + 30.0
            self._join_threads(running, None if not clock_lost else limit)
            self._publish("plan_done", self._build_done_payload(clock_lost))

    def _start_batch(self, due: list[TaskSpec], running: list[threading.Thread]) -> None:
        """起一批到点场次；线程登记到调用方的 running，由 finally 统一等待。"""
        threads = [threading.Thread(target=self._run_one, args=(spec,),
                                    name="signup-task-%s" % spec.task_id, daemon=True)
                   for spec in due]
        running.extend(threads)
        for thread in threads:
            thread.start()

    def _next_batch_locked(self) -> "float | None":
        """锁内取还没启动、还没终态场次里最早的准备时刻；没有返回 None。"""
        earliest = None
        for spec in self.specs:
            task_id = spec.task_id
            if task_id in self._started or self._states.get(task_id) in TERMINAL_TASK_STATES:
                continue
            if self._events[task_id].is_set():
                continue
            prepare_ts = self._prepare_ts(spec)
            if earliest is None or prepare_ts < earliest:
                earliest = prepare_ts
        return earliest

    def _take_due_locked(self, prepare_ts: float) -> list[TaskSpec]:
        """锁内领走准备时刻已到的场次并记为已启动；同一刻的一起返回。"""
        due = []
        for spec in self.specs:
            task_id = spec.task_id
            if task_id in self._started or self._states.get(task_id) in TERMINAL_TASK_STATES:
                continue
            if self._events[task_id].is_set():
                continue
            if self._prepare_ts(spec) == prepare_ts:
                self._started.add(task_id)
                due.append(spec)
        return due

    def _build_done_payload(self, clock_lost: str) -> dict:
        status = self._plan_status()
        payload = {"plan_id": self.plan_id, "status": status, "ok": status == "completed",
                   "clock_unavailable": clock_lost or None, "summary": self._summary()}
        if self._emit_errors:
            # 回调异常是事实：作为可审阅字段随终态交出去，不静默吞掉
            payload["emit_errors"] = list(self._emit_errors)
        return payload

    @staticmethod
    def _join_threads(threads: list, timeout_s: "float | None" = None) -> None:
        """默认等全部场次落定；给了 timeout_s 时按总时长有界等待（失效收尾用）。"""
        if timeout_s is None:
            for thread in threads:
                thread.join()
            return
        deadline = time.monotonic() + max(0.0, float(timeout_s))
        for thread in threads:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(remaining)

    def _prepare_ts(self, spec: TaskSpec) -> float:
        """任务的 worker 启动时刻（支持注入 now 的 fake clock）。

        instant_signup → 计划启动时刻（追加的立即场以追加时刻为准，见 add_tasks）；
        pre_register → 原定开放前 lead_s 秒（提前准备窗口）；
        模式未指定（旧快照/直接构造）沿用旧行为等到 sign_start；
        开放时刻缺失/非法退回计划启动时刻，可执行性由校验层保证。
        """
        if spec.signup_mode == "instant_signup":
            # 计划内原有的立即场从计划启动时刻起算；运行中追加的从追加时刻起算
            return self._appended_at.get(spec.task_id, self._started_at)
        start = parse_timestamp(spec.sign_start)
        if start is None:
            return self._started_at
        lead = max(0, int(spec.lead_s or 0)) if spec.signup_mode == "pre_register" else 0
        return start.timestamp() - lead

    def _run_one(self, spec: TaskSpec) -> None:
        self._set_state(spec.task_id, TASK_SUBMITTING)
        try:
            result = self.runner(spec, self._events[spec.task_id],
                                 lambda status, detail=None: self._set_state(spec.task_id, status, detail)) or {}
        except Exception as exc:  # runner 失败只影响当前任务，其他批次继续
            result = {"status": TASK_FAILED, "reason": type(exc).__name__}
        status = str(result.get("status") or (TASK_CANCELED if self._events[spec.task_id].is_set() else TASK_FAILED))
        if status not in TERMINAL_TASK_STATES:
            status = TASK_FAILED
        self._set_state(spec.task_id, status, result)

    def _set_state(self, task_id: str, status: str, detail: dict | None = None) -> None:
        """状态写入与事件发布分离：先锁内改状态，再锁外发布（P2-1）。"""
        payload = self._set_state_locked(task_id, status, detail)
        if payload is not None:
            self._publish("task", payload)

    def _set_state_locked(self, task_id: str, status: str,
                          detail: dict | None = None) -> "dict | None":
        """服务外部入口：自己取状态锁，再交给 _apply_state_locked。"""
        with self._lock:
            return self._apply_state_locked(task_id, status, detail)

    def _apply_state_locked(self, task_id: str, status: str,
                            detail: dict | None = None) -> "dict | None":
        """调用方持 self._lock；只更新状态与快照，不做任何回调。"""
        if task_id not in self._states:
            return None
        if self._states[task_id] in TERMINAL_TASK_STATES and status not in TERMINAL_TASK_STATES:
            return None
        self._states[task_id] = status
        spec = next((item for item in self.specs if item.task_id == task_id), None)
        if not spec:
            return None
        # detail 合并进运行时快照：checkpoint 字段先到先得（重放/迟到的
        # 同名字段不得改写已发生的节点，空值不落库）；其余字段跟随最新。
        merged = self._details.setdefault(task_id, {})
        for key, value in (detail or {}).items():
            if key == "status":
                continue
            if key in CHECKPOINT_FIELDS and (value in (None, "", 0, False)
                                             or merged.get(key) is not None):
                continue
            if key in GROWABLE_FIELDS:
                # 自适应扩窗只允许有效截止变大：迟到/重放的更小值不得改小
                existing = merged.get(key)
                if value in (None, "", 0, False):
                    continue
                if existing is not None and float(value) < float(existing):
                    continue
            merged[key] = value
        payload = {
            "plan_id": self.plan_id,
            "task_id": task_id,
            "activity_id": spec.activity_id,
            "name": spec.name,
            "sign_start": spec.sign_start,
            "sign_end": spec.sign_end,
            "signup_mode": spec.signup_mode,
            "retry_for_s": spec.retry_for_s,
            "max_attempts": spec.max_attempts,
            "status": status,
        }
        payload.update(merged)
        # 状态缓存与状态写入同一临界区：Api 的 busy 判定不需要再取本锁
        self._status_cache = self._plan_status_locked()
        return payload

    def _plan_status(self) -> str:
        with self._lock:
            return self._plan_status_locked()

    def _plan_status_locked(self) -> str:
        states = list(self._states.values())
        if self._stop.is_set():
            return "stopped"
        if any(state in RUNNING_STATES for state in states):
            return "running"
        if any(state in {TASK_FAILED, TASK_CANCELED} for state in states) and any(state in {TASK_SUCCESS, TASK_ALREADY_SIGNED} for state in states):
            return "partial"
        if all(state in {TASK_SUCCESS, TASK_ALREADY_SIGNED} for state in states):
            return "completed"
        return "failed"

    def _summary(self) -> dict:
        counts: dict[str, int] = {}
        for state in self._states.values():
            counts[state] = counts.get(state, 0) + 1
        return {"total": len(self._states), "counts": counts}

    def _plan_payload(self, status: str) -> dict:
        # 静态 TaskSpec + 动态 timeline detail 一起输出：页面重载恢复时
        # 拿得到完整运行时数据（checkpoint/模式/策略），不退回估算时间。
        # detail 在合并序里靠后，与 task 事件「payload.update(detail)」同序。
        return {
            "plan_id": self.plan_id,
            "status": status,
            "tasks": [
                dict(spec.as_dict(), status=self._states.get(spec.task_id, TASK_QUEUED),
                     **self._details.get(spec.task_id, {}))
                for spec in self.specs
            ],
        }
