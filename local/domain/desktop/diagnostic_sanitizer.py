# -*- coding: utf-8 -*-
"""脱敏诊断包清洗纯函数：移除站点主机名、凭据、学号与本机用户路径。

纯函数，零 IO、不读墙钟。所有敏感字段一律替换为占位符，用于导出诊断包。

@author Env0i
"""
from __future__ import annotations

import re

SENSITIVE_KEYS = frozenset({
    "token", "access_token", "refresh_token", "auth_token", "x_token",
    "cookie", "cookies", "session", "session_id", "phpsessid", "jsessionid",
    "password", "passwd", "pwd", "secret", "client_key", "raw_key",
    "webhook", "feishu_webhook", "student_no", "xh", "xm",
    "username", "account", "user_name", "real_name", "phone", "email",
})

_URL_SECRET_RE = re.compile(
    r"(https?://[^/\s\"']+/[^\s\"']*?(?:hook|bot/v2/hook|webhook)/)([^\s\"'/?#]+)",
    re.IGNORECASE,
)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:token|key|secret|sign|cookie|auth|ticket|code|xh)=)([^&#\s\"']+)",
    re.IGNORECASE,
)
_KV_SECRET_RE = re.compile(
    r"(\b(?:token|cookie|password|passwd|pwd|secret|student_no|xh|authorization|bearer)"
    r"\s*[:=]\s*[\"']?)([^\s,;\"'&}]+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]+", re.IGNORECASE)
_WIN_USER_RE = re.compile(r"([A-Za-z]:\\Users\\)([^\\/\s\"']+)")
_WIN_USER_SLASH_RE = re.compile(r"([A-Za-z]:/Users/)([^/\s\"']+)")
_POSIX_USER_RE = re.compile(r"(/(?:Users|home)/)([^/\s\"']+)")


def sanitize_text(text: str, *, school_host: str = "") -> str:
    """对日志或说明文本做多轮模式脱敏，避免泄露主机路径、站点域名和凭据。"""
    out = str(text or "")
    host = str(school_host or "").strip()
    if host:
        out = re.sub(re.escape(host), "<SCHOOL_HOST>", out, flags=re.IGNORECASE)
    out = _URL_SECRET_RE.sub(r"\1<REDACTED>", out)
    out = _QUERY_SECRET_RE.sub(r"\1<REDACTED>", out)
    out = _BEARER_RE.sub(r"\1<REDACTED>", out)
    out = _KV_SECRET_RE.sub(r"\1<REDACTED>", out)
    out = _WIN_USER_RE.sub(r"\1<USER>", out)
    out = _WIN_USER_SLASH_RE.sub(r"\1<USER>", out)
    out = _POSIX_USER_RE.sub(r"\1<USER>", out)
    return out


def _mask_key_value(key: str, value: object, *, school_host: str) -> object:
    lower = str(key or "").strip().lower()
    if lower in SENSITIVE_KEYS:
        if "webhook" in lower and isinstance(value, str) and value.strip():
            return sanitize_text(value, school_host=school_host)
        return "<REDACTED>" if value not in (None, "") else value
    return sanitize_mapping(value, school_host=school_host)


def sanitize_mapping(obj: object, *, school_host: str = "") -> object:
    """递归清洗字典/列表（如 ui.json），脱敏敏感键值与路径字符串。"""
    if isinstance(obj, dict):
        return {
            str(k): _mask_key_value(str(k), v, school_host=school_host)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [sanitize_mapping(item, school_host=school_host) for item in obj]
    if isinstance(obj, str):
        return sanitize_text(obj, school_host=school_host)
    return obj


def redact_tail_lines(text: str, *, school_host: str = "",
                      max_lines: int = 1000) -> str:
    """截取文本末尾 max_lines 行并逐行脱敏。"""
    lines = str(text or "").splitlines()
    tail = lines[-max(1, int(max_lines)):] if lines else []
    cleaned = [sanitize_text(line, school_host=school_host) for line in tail]
    return "\n".join(cleaned) + ("\n" if cleaned else "")
