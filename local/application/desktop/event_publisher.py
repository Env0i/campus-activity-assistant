"""事件出口：给后端事件补上请求 ID、记进手机缓冲，再推给桌面窗口（从 Api._emit 搬出）。

check/activities 两类事件的请求 ID 与终态留档仍归登录恢复、活动列表两个服务，
手机缓冲归手机服务，窗口归窗口服务；这里只经端口读写，不持锁、不碰 Api。

@author Env0i
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, TypedDict


class EventPublisherPorts(TypedDict):
    check_request_id: Callable[[], str]
    list_request_id: Callable[[], str]
    remember_check: Callable[[dict[str, Any]], object]
    remember_list: Callable[[dict[str, Any]], object]
    phone_relay_view: Callable[[], dict[str, Any]]
    record_phone_event: Callable[[str, Any], object]
    window: Callable[[], Any]


class EventPublisher:
    def __init__(self, ports: EventPublisherPorts) -> None:
        self._ports = ports

    def emit(self, kind: str, payload: Any) -> None:
        ports = self._ports
        # check/activities 统一带上本轮请求 ID：界面按 ID 丢弃迟到的旧轮事件，
        # 不靠「最后一次谁先到」猜（R11）
        if isinstance(payload, dict) and "request_id" not in payload:
            if kind == "check":
                payload = dict(payload, request_id=ports["check_request_id"]())
            elif kind == "activities":
                payload = dict(payload, request_id=ports["list_request_id"]())
        # 手机事件缓冲：窗口为空也可发布（有界 400 条、脱敏、独立锁、锁外投递）；
        # 只入内存缓冲，绝不回调任何 HTTP 客户端，也不在这里碰 Api/协调器锁
        phone_payload = ports["phone_relay_view"]() if kind == "phone_relogin" else payload
        ports["record_phone_event"](kind, phone_payload)
        window = ports["window"]()
        if not window:
            return
        # 终态快照留档：去重跳过时若原操作已经结束，直接把结果交回去，
        # 不让界面等一个永远不会再发的旧 ID 事件（C06）
        if isinstance(payload, dict) and kind == "check":
            ports["remember_check"]({"request_id": str(payload.get("request_id") or ""),
                                     "payload": dict(payload)})
        elif isinstance(payload, dict) and kind == "activities":
            ports["remember_list"]({"request_id": str(payload.get("request_id") or ""),
                                    "payload": dict(payload)})
        js = "window.onBackend && window.onBackend.%s(%s)" % (
            kind, json.dumps(payload, ensure_ascii=False))
        try:
            window.evaluate_js(js)
        except Exception:
            pass
