# -*- coding: utf-8 -*-
"""计划运行中追加场次的用例：校验、按运行中计划冻结的策略造快照、交给协调器。

只做编排，不碰界面与进程：条款、登录、时钟与活动缓存都经 PlanAdmission 的
端口；重复与冲突判断复用 domain.plan.plan_rules 的纯函数。

@author Env0i
"""
from __future__ import annotations

from typing import Any, cast

from application.plan.plan_admission import PlanAdmission
from domain.common.errors import ERR_CLOSING
from domain.plan import plan_rules


def _no_running_plan() -> dict:
    return {"ok": False, "error": "no_running_plan",
            "text": "现在没有正在运行的计划，这次没有追加。"}


def _clock_error() -> dict:
    return {"ok": False, "error": "clock",
            "text": "北京时间还没有校准，这次没有追加；稍后重试。"}


def _clock_now_or_error(admission: PlanAdmission):
    try:
        return admission.ports["clock_now"](), None
    except Exception as exc:
        if type(exc).__name__ == "ClockUnavailable":
            return None, _clock_error()
        raise


def _add_tasks_or_error(plan, specs, demo, admission: PlanAdmission):
    if plan.add_tasks(specs):
        return None
    if not demo:
        if not admission.ports["clock_ready"]():
            return _clock_error()
        _, err = _clock_now_or_error(admission)
        if err is not None:
            return err
    return _no_running_plan()


def plan_activity_rows(tasks) -> list[dict]:
    """计划快照里的场次 → 占时段的冲突基线；已取消、已失败的场次不占时段。"""
    rows = []
    for task in tasks or []:
        task = task if isinstance(task, dict) else {}
        if str(task.get("status") or "") in {"failed", "canceled"}:
            continue
        activity_id = str(task.get("activity_id") or "")
        if not activity_id:
            continue
        rows.append({"id": activity_id,
                     "name": str(task.get("name") or "活动"),
                     "sign_start": str(task.get("sign_start") or ""),
                     "sign_end": str(task.get("sign_end") or ""),
                     "act_start": str(task.get("act_start") or ""),
                     "act_end": str(task.get("act_end") or "")})
    return rows


def _build_append_specs(admission: PlanAdmission, snapshot, normalized, accepted_at, source):
    tasks = snapshot.get("tasks") or []
    first = tasks[0] if tasks else {}
    retry_for = first.get("retry_for_s")
    max_attempts = first.get("max_attempts")
    origin = "rule" if source == "rule" else ("user_append" if source == "user" else "")
    return [admission.ports["task_spec"](
                item, "task-%02d-%s" % (len(tasks) + index + 1, item["id"]),
                bool(first.get("headed")),
                retry_for_s=120 if retry_for is None else int(retry_for),
                max_attempts=0 if max_attempts is None else int(max_attempts),
                now=accepted_at, origin=origin)
            for index, item in enumerate(normalized)]


def append_to_running_plan(admission: PlanAdmission, items, source="rule") -> dict:
    """把 items 追加进正在跑的计划；返回 {ok, error?, plan_id?, added?}。

    先过条款门与「有没有正在跑的计划」，再按开始计划同款顺序检查关闭、时钟、
    登录、归一化与截止；冲突只报与新活动有关的条目。立即报名（已开放）的场次
    不在本函数里拦——是否只提醒由第二批的自动加入规则决定。
    """
    gate = admission.ports["terms_gate"]()
    if gate is not None:
        return dict(gate)
    view = admission.running_plan()
    if view is None:
        return _no_running_plan()
    plan, closing = view
    # 项目规则「持锁不调端口」：状态、快照与端口都在锁外读（并发守卫只认锁内读引用）；
    # 若计划在这之间结束，后续 plan.add_tasks 会拒绝并照旧返回「没有正在运行的计划」。
    if plan.published_status() not in {"ready", "running"}:
        return _no_running_plan()
    snapshot = plan.snapshot()
    demo = admission.ports["demo"]()
    clock_ready = demo or admission.ports["clock_ready"]()
    if closing:
        return {"ok": False, "error": ERR_CLOSING, "text": "程序正在关闭，这次没有追加。"}
    if not clock_ready:
        return _clock_error()
    login_error = admission.login_gate(source)
    if login_error is not None:
        return dict(login_error)
    accepted_at, clock_err = _clock_now_or_error(admission)
    if clock_err is not None:
        return clock_err
    normalized, error = plan_rules.normalize_plan_items(
        items, admission.activities(), accepted_at)
    if error is not None:
        return dict(error)
    # normalize_plan_items 保证「没有错误载荷就一定有归一化列表」，但这层跨语句的约束
    # 静态检查表达不出来，下面两处按它本来的类型断言
    error = plan_rules.closed_items_error(cast(list[dict[str, Any]], normalized), accepted_at, admission.ports["classify"])
    if error is not None:
        return dict(error)
    signed = admission.signed_rows()
    reserved_fn = admission.ports.get("reserved_rows")
    exclude_ids = {item["id"] for item in cast(list[dict[str, Any]], normalized)} if source == "rule" else ()
    reserved = list(reserved_fn(exclude_ids) or []) if reserved_fn else []
    checked = plan_rules.append_check(
        normalized, plan_activity_rows(snapshot.get("tasks")), signed + reserved,
        accepted_at, admission.ports["validate"])
    if not checked.get("ok"):
        return plan_rules.annotate_reserved_conflict(
            dict(checked, text="追加的场次与计划冲突，这次没有追加。"), reserved)
    specs = _build_append_specs(admission, snapshot, normalized, accepted_at, source)
    err = _add_tasks_or_error(plan, specs, demo, admission)
    if err is not None:
        return err
    return {"ok": True, "plan_id": plan.plan_id,
            "added": [spec.task_id for spec in specs],
            "tasks": [{"task_id": spec.task_id, "activity_id": spec.activity_id}
                      for spec in specs]}


def append_each(admission, activity_ids, source="user") -> dict:
    """一次追加多场：按传入顺序逐场调 append_to_running_plan。

    前一场加进计划后，后一场的冲突检查自然把它算进去；返回 {ok, added, skipped}，
    added 是加进去的活动 id，skipped 里每场带 {id, error, text}，界面据此把没加进去的
    留在草稿并写明原因。不改 append_to_running_plan 的整批语义：规则来源仍整批调用它。
    """
    ids = [str(aid) for aid in activity_ids] if isinstance(activity_ids, (list, tuple)) else []
    if not ids:
        return {"ok": False, "text": "先至少勾选一场活动", "added": [], "skipped": []}
    added: list[str] = []
    skipped: list[dict[str, str]] = []
    for activity_id in ids:
        result = append_to_running_plan(admission, [{"id": activity_id}], source=source)
        if result.get("ok"):
            added.append(activity_id)
        else:
            skipped.append({"id": activity_id,
                            "error": str(result.get("error") or ""),
                            "text": str(result.get("text") or "这一场没能加进计划")})
    return {"ok": bool(added), "added": added, "skipped": skipped}
