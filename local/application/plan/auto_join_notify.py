# -*- coding: utf-8 -*-
"""自动加入服务的通知投递：运行记录、界面事件、托盘通知与飞书卡片。

AutoJoinNotifier 只做投递；通知内容由选场与到点进计划两个协作模块构造。
持锁期间只读写内存状态，绝不持锁调端口、做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

import json
import threading
import uuid
from typing import Callable, Sequence

from application.plan.auto_join_context import AutoJoinContext, fmt_mmdd_hhmm, parse_school_epoch

_MAX_NOTICES = 20
_TRAY_TITLES = {
    "picked": "已按规则选中 1 场",
    "notify": "有一场符合规则的活动",
    "dropped": "规则已选的一场撤掉了",
    "missed": "规则已选的一场没报上",
    "login_needed": "登录已失效，开放前请手动登录",
}


def make_item_notice(kind: str, aid: str, item: dict | None, reason: str, text: str, at: float) -> dict:
    act = item if isinstance(item, dict) else {}
    ep = parse_school_epoch(act.get("sign_start"))
    return {
        "id": "aj-%s" % uuid.uuid4().hex[:10], "kind": str(kind), "activity_id": str(aid),
        "name": str(act.get("name") or aid), "type": str(act.get("type") or "").strip() or "其他",
        "open_text": fmt_mmdd_hhmm(ep), "reason": str(reason or ""), "text": str(text or ""), "at": float(at),
    }


def feishu_card_body(notice: dict) -> bytes:
    kind = str(notice.get("kind") or "")
    title = _TRAY_TITLES.get(kind, "按规则自动加入提醒")
    body_text = str(notice.get("text") or "")
    if kind == "picked":
        if body_text.endswith("不想报就点撤掉。"):
            body_text = body_text[:-len("不想报就点撤掉。")] + "不想报就在电脑或手机上撤掉。"
        else:
            body_text += "\n不想报就在电脑或手机上撤掉。"
    elif kind == "notify":
        body_text += "\n想报就回电脑或手机加入计划。"
    card = {
        "config": {"wide_screen_mode": True},
        "header": {"template": "blue" if kind == "picked" else "orange",
                   "title": {"tag": "plain_text", "content": title}},
        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": body_text}}],
    }
    return json.dumps({"msg_type": "interactive", "card": card}, ensure_ascii=False).encode("utf-8")


def send_feishu_async(webhook: str, notice: dict, *, post_json, emit) -> None:
    if not webhook or not callable(post_json):
        return
    body = feishu_card_body(notice)

    def _run() -> None:
        try:
            post_json(webhook, body)
        except Exception as exc:  # noqa: BLE001 - 推送失败只记运行记录，不影响计划
            emit("log", "飞书推送失败：%s" % type(exc).__name__)

    threading.Thread(target=_run, daemon=True).start()


def dispatch_notice(*, notice: dict, state_fn, emit, notify_if_hidden,
                    feishu_url: str, post_json) -> None:
    emit("auto_join", {"notice": dict(notice), "state": state_fn()})
    emit("log", str(notice.get("text") or ""))
    title = _TRAY_TITLES.get(str(notice.get("kind") or ""), "自动加入提醒")
    if callable(notify_if_hidden):
        notify_if_hidden(title, str(notice.get("text") or ""))
    if feishu_url:
        send_feishu_async(feishu_url, notice, post_json=post_json, emit=emit)


class AutoJoinNotifier:
    """通知投递：按外观类的对外状态发界面事件、托盘通知与飞书卡片。"""

    def __init__(self, ctx: AutoJoinContext, state_fn: Callable[[], dict]) -> None:
        self.ctx: AutoJoinContext = ctx
        self.state_fn: Callable[[], dict] = state_fn

    def push(self, notices: list[dict], logs: Sequence[str] = ()) -> None:
        emit = self.ctx.ports.get("emit") or (lambda *_a: None)
        for line in logs:
            emit("log", line)
        feishu_url = str((self.ctx.ports.get("feishu_webhook") or (lambda: ""))() or "")
        for notice in notices:
            dispatch_notice(
                notice=notice, state_fn=self.state_fn, emit=emit,
                notify_if_hidden=self.ctx.ports.get("notify_if_hidden"),
                feishu_url=feishu_url, post_json=self.ctx.ports.get("post_json"))

    def record_locked(self, notices: list[dict]) -> None:
        self.ctx.mem["notices"].extend(notices)
        if len(self.ctx.mem["notices"]) > _MAX_NOTICES:
            self.ctx.mem["notices"] = self.ctx.mem["notices"][-_MAX_NOTICES:]
