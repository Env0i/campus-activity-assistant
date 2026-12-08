"""条款同意的纯规则：同意快照与「未同意当前版本」的拒绝载荷。

只看 ui.json 偏好里的两个条款键（terms_version / terms_accepted_at），不碰登录文件、
不写运行日志、不读墙钟；当前条款版本由调用方传入，真源是 local/app.py 的 TERMS_VERSION。

@author Env0i
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from domain.common.errors import ERR_TERMS_REQUIRED


def terms_state(prefs: Mapping[str, Any] | None, version: str) -> dict[str, str]:
    """条款同意快照：bootstrap 带给界面，界面按「已同意版本 != 当前版本」判定门禁。

    偏好读不出（None 或空）一律按未同意处理。
    """
    source = prefs or {}
    return {
        "version": version,
        "accepted_version": str(source.get("terms_version") or ""),
        "accepted_at": str(source.get("terms_accepted_at") or ""),
    }


def terms_unknown_payload() -> dict[str, Any]:
    """条款还没同意或状态不可知时的统一拒绝载荷（界面据此提示重试，不猜）。"""
    return {"ok": False, "error": ERR_TERMS_REQUIRED,
            "text": "还没确认当前版本的使用条款；点「查看条款」阅读后再继续。"}
