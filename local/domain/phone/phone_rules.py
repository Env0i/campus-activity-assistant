# -*- coding: utf-8 -*-
"""手机受限访问的纯规则：绑定地址、Host/Origin、动作白名单、状态投影。

只做校验与投影：不起 socket、不读墙钟（此刻一律由调用方传入）、不碰 Api。
敏感字段（token/password/cookie/凭据/路径）在投影里一律剔除；文本截断防日志
被撑爆；验证码图（data:image/png;base64,）合法且有界时整段保留，非法/超限
不放行。所有判断返回可判定的值或错误码，不抛异常给上层拼堆栈。

@author Env0i
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
import base64
import binascii
import ipaddress
import json
import math
import re
from typing import Any, NoReturn

# 受限 HTTP 服务的固定端口（测试可用 0 换临时端口，生产恒 8765）
HTTP_PORT = 8765
# 配对码：6 位密码学随机数字，5 分钟有效，一码一次
PAIR_TTL_S = 300.0
PAIR_CODE_LEN = 6
# 会话 cookie：256 位随机、仅内存、8 小时；校验不刷新寿命
SESSION_TTL_S = 8 * 3600
# 请求体上限与事件缓冲上限
MAX_BODY_BYTES = 64 * 1024
EVENT_BUFFER_LIMIT = 400
# 配对失败限速：单 IP 连错 3 次锁 60 秒；全局连错 3 次也锁（换 IP 也算）
IP_FAIL_LIMIT = 3
IP_LOCK_S = 60.0
GLOBAL_FAIL_LIMIT = 3
# cookie / 头名字（HttpOnly + SameSite=Strict + Path=/，HTTP 上不谎加 Secure）
COOKIE_NAME = "campus_phone_sid"
CSRF_HEADER = "X-Campus-Csrf"
CSRF_COOKIE_NAME = "campus_phone_csrf"
# 设备信任 cookie：只在 Tailscale 通道签发（地址固定），一年有效；
# 它换的是「重开工具后不用回电脑重新配对」，不延长 8 小时的活动会话。
DEVICE_COOKIE_NAME = "campus_phone_device"
DEVICE_TTL_S = 365 * 24 * 3600
# 投影里永远不许出现的键名片段（大小写不敏感）
SENSITIVE_SUBSTRINGS = ("token", "password", "passwd", "cookie", "secret",
                        "credential", "storage_state", "csrf", "pair_code")
SENSITIVE_EXACT = {"path", "paths", "installer_path", "session_file",
                   "username", "account", "code"}
# 状态投影里整个剔除的顶层块：帮助路径、更新信息都是电脑专属
DROP_TOP_KEYS = {"help", "update", "update_check"}
TEXT_LIMIT = 200
# 验证码图上限与 worker（login_relay.MAX_IMAGE_BYTES）同一口径：base64 段长度
MAX_IMAGE_BYTES = 128 * 1024
_DATA_IMAGE_PNG = "data:image/png;base64,"
# PNG 魔数与 worker（login_relay.PNG_MAGIC）同一口径：解码内容不带它就不放行
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CODE_RE = re.compile(r"^[0-9A-Za-z]{4}$")


# ---- 绑定与来源校验 -------------------------------------------------------
def is_allowed_bind(host: object) -> bool:
    """只许 loopback（127/8、localhost）或显式 Tailscale CGNAT（100.64/10）IPv4。

    拒绝 0.0.0.0、公网、普通局域网（10/8、172.16/12、192.168/16）与 IPv6：
    本服务是个人受限适配层，不是公网服务器，不改防火墙也不启隧道。
    """
    text = str(host or "").strip()
    if not text:
        return False
    if text.lower() == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return False
    if addr.version != 4:
        return False
    return addr.is_loopback or addr in ipaddress.ip_network("100.64.0.0/10")


def literal_origin(host: object, port: int = HTTP_PORT) -> str:
    """服务当前字面 origin：只有这一个值能通过 Host/Origin 校验。"""
    return "http://%s:%d" % (str(host).strip(), int(port))


def host_matches(host_header: object, host: object,
                 port: int = HTTP_PORT) -> bool:
    """Host 必须是「字面地址:端口」或裸字面地址（部分客户端省略默认端口）。"""
    raw = str(host_header or "").strip().lower()
    want = str(host or "").strip().lower()
    if not raw or not want:
        return False
    return raw == "%s:%d" % (want, int(port)) or raw == want


def origin_matches(origin_header: object, host: object,
                   port: int = HTTP_PORT) -> bool:
    """Origin 必须与服务当前字面 origin 逐字相等：拒绝 CORS 与无 Origin。"""
    raw = str(origin_header or "").strip()
    return bool(raw) and raw == literal_origin(host, port)


def hosts_allowed(host_header: object, hosts: Iterable[object] | None,
                  port: int = HTTP_PORT) -> bool:
    """Host 命中白名单里任一「字面地址:端口」即可。

    白名单只装我们自己写死的字面量（MagicDNS 名 + 绑定地址），不采信请求里的值，
    所以不会给 DNS rebinding 留口子；备用地址之所以要列进来，是因为手机解析不到
    MagicDNS 时还得能用 100.x 打开。
    """
    return any(host_matches(host_header, host, port)
               for host in hosts or () if str(host or "").strip())


def origins_allowed(origin_header: object, hosts: Iterable[object] | None,
                    port: int = HTTP_PORT) -> bool:
    """Origin 命中白名单里任一「字面地址:端口」即可（规则同 hosts_allowed）。"""
    return any(origin_matches(origin_header, host, port)
               for host in hosts or () if str(host or "").strip())


# ---- 请求体与动作白名单 ---------------------------------------------------
def parse_json_body(raw: bytes | bytearray | None) -> tuple[dict[str, Any] | None, str]:
    """请求体 → (对象, 错误码)。上限 64KiB、严格 UTF-8、必须 JSON 对象、拒 NaN。"""
    if raw is None:
        return None, "empty_body"
    if not isinstance(raw, (bytes, bytearray)):
        return None, "bad_body"
    if len(raw) > MAX_BODY_BYTES:
        return None, "body_too_large"
    try:
        text = bytes(raw).decode("utf-8", "strict")
    except UnicodeDecodeError:
        return None, "bad_utf8"
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except ValueError:
        return None, "bad_json"
    if not isinstance(data, dict):
        return None, "bad_json"
    return data, ""


def _reject_constant(name: str) -> NoReturn:
    # NaN / Infinity 不是合法业务数值：拒绝而不是悄悄变成 None
    raise ValueError("constant %s" % name)


def _finite_number(value: Any) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number)


# 动作 → 允许的参数键。严格字典白名单：多一个键都拒绝，
# 远程不得反射任意 Api 方法，shutdown/open_data/update 等永远不在表内。
ACTION_PARAMS = {
    "list_activities": {"request_id"},
    "check": {"request_id"},
    "start_plan": {"items", "headed", "retry_policy", "request_id"},
    "start_request_state": {"request_id"},
    "cancel_start_request": {"request_id"},
    "stop_plan": {"plan_id"},
    "cancel_task": {"plan_id", "task_id"},
    "save_retry_policy": {"retry_policy"},
    # 窗口藏到后台以后，手机上点「显示电脑窗口」把界面叫回来（无参数、无副作用）
    "show_window": set(),
    # relay 三动作（login-relay 任务接入 Api）：白名单先占位，未实现时明确报错
    # 手机上可以输账号密码（save 表示登录成功后保存到电脑）；不传就用电脑上的
    "phone_relogin_begin": {"username", "password", "save"},
    "phone_relogin_submit": {"flow_id", "challenge_id", "code"},
    "phone_relogin_cancel": {"flow_id"},
    "auto_join_unpick": {"activity_id"},
}
# save_prefs 从手机只许改 retry_policy：不许 terms、路径或任意键
RETRY_POLICY_KEYS = {"retry_for_s", "max_attempts"}


def normalize_action(action: object, args: object) -> tuple[dict[str, Any] | None, str]:
    """动作白名单校验：返回 (规范化参数, 错误码)。未知动作/多键/坏类型都拒。"""
    name = str(action or "")
    if name not in ACTION_PARAMS:
        return None, "action_not_allowed"
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return None, "bad_args"
    allowed = ACTION_PARAMS[name]
    unknown = set(args.keys()) - allowed
    if unknown:
        return None, "args_not_allowed"
    clean: dict[str, Any] = {}
    for key, value in args.items():
        if key in ("request_id", "plan_id", "task_id", "challenge_id", "flow_id", "activity_id"):
            if not isinstance(value, str) or not _ID_RE.fullmatch(value):
                return None, "bad_args"
            clean[key] = value
        elif key == "code":
            if not isinstance(value, str) or not _CODE_RE.fullmatch(value):
                return None, "bad_args"
            clean[key] = value
        elif key == "headed":
            if not isinstance(value, bool):
                return None, "bad_args"
            clean[key] = value
        elif key == "items":
            if not isinstance(value, list) or not value:
                return None, "bad_args"
            items = []
            for item in value:
                if not isinstance(item, dict):
                    return None, "bad_args"
                item_id = item.get("id")
                if not isinstance(item_id, str) or not _ID_RE.fullmatch(item_id):
                    return None, "bad_args"
                picked = {"id": item_id}
                if "request_id" in item:
                    rid = item["request_id"]
                    if not isinstance(rid, str) or not _ID_RE.fullmatch(rid):
                        return None, "bad_args"
                    picked["request_id"] = rid
                items.append(picked)
            clean[key] = items
        elif key == "retry_policy":
            if not isinstance(value, dict):
                return None, "bad_args"
            if set(value.keys()) - RETRY_POLICY_KEYS:
                return None, "args_not_allowed"
            policy = {}
            if "retry_for_s" in value:
                if not _finite_number(value["retry_for_s"]):
                    return None, "bad_args"
                policy["retry_for_s"] = int(value["retry_for_s"])
            if "max_attempts" in value:
                if not _finite_number(value["max_attempts"]):
                    return None, "bad_args"
                policy["max_attempts"] = int(value["max_attempts"])
            clean[key] = policy
        elif key == "username":
            if (not isinstance(value, str) or not 0 < len(value.strip()) <= 64
                    or any(ord(ch) < 32 for ch in value)):
                return None, "bad_args"
            clean[key] = value.strip()
        elif key == "password":
            if not isinstance(value, str) or not 0 < len(value) <= 128:
                return None, "bad_args"
            clean[key] = value
        elif key == "save":
            if not isinstance(value, bool):
                return None, "bad_args"
            clean[key] = value
        else:
            clean[key] = value
    return clean, ""


# ---- 状态与事件投影 -------------------------------------------------------
def _is_sensitive_key(key: object) -> bool:
    name = str(key or "").lower()
    if name in SENSITIVE_EXACT:
        return True
    return any(part in name for part in SENSITIVE_SUBSTRINGS)


def clip_text(value: object, limit: int = TEXT_LIMIT) -> object:
    """文本限长：日志/事件里的长串不会把手机页面和缓冲撑爆。"""
    if not isinstance(value, str):
        return value
    return value if len(value) <= limit else value[:limit] + "…"


def project_text(value: object) -> object:
    """叶子值投影：验证码图整段放行或整体不放行；普通文本仍 200 字符限长。

    data:image/png;base64, 图的门禁与 worker 的 extract_captcha_image 同
    一张：前缀 + 严格 base64 + base64 段 ≤ MAX_IMAGE_BYTES（128 KiB）+
    解码内容带 PNG 魔数。合法且有界的整段返回——截断会毁掉验证码；空内容、
    非 PNG 或超限整体返回空串，绝不截半段放行。
    """
    if isinstance(value, str) and value.startswith(_DATA_IMAGE_PNG):
        raw = value.split(",", 1)[1]
        if len(raw) <= MAX_IMAGE_BYTES:
            try:
                blob = base64.b64decode(raw, validate=True)
            except (binascii.Error, ValueError):
                return ""
            if not blob.startswith(_PNG_MAGIC):
                return ""
            return value
        return ""
    return clip_text(value)


def strip_sensitive(value: object) -> object:
    """递归剔除敏感键并投影文本/验证码图；结构保持可 JSON 序列化。"""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in DROP_TOP_KEYS or _is_sensitive_key(key):
                continue
            out[key] = strip_sensitive(item)
        return out
    if isinstance(value, list):
        return [strip_sensitive(item) for item in value]
    return project_text(value)


def project_state(raw: object) -> object:
    """手机可读的本机权威状态：剔除 help/update/凭据/路径，不透传 bootstrap。"""
    return strip_sensitive(raw if isinstance(raw, dict) else {})


_REDACT_STOPS = (r'\s"' + "'" + r"`<>()\[\]{}|" + "（）【】「」『』《》“”‘’，。；：！？、")
# 不用 (?i)：忽略大小写时 \u0080-\uffff 区间会折叠到 s、k 而把它们排除在外
_URL_RE = re.compile(r"(?<![A-Za-z0-9])(?:[Hh][Tt][Tt][Pp][Ss]?|[Ff][Ii][Ll][Ee])://[^%s\u0080-\uffff]+" % _REDACT_STOPS)
# 路径里可能有空格（Program Files）：空格后的那个词里还带 \ 或 / 就仍算路径，继续吃；
# 否则在空格处停。宁可多掩，不可漏。
_SPACED_TAIL = r"(?: +[^%s*?]*[\\/][^%s*?]*)*" % (_REDACT_STOPS, _REDACT_STOPS)
_WIN_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^%s*?]*" % _REDACT_STOPS + _SPACED_TAIL)
_UNC_PATH_RE = re.compile(
    r"(?<![\\\w])\\\\[^%s\\/*?]+(?:\\[^%s\\*?]*)*" % (_REDACT_STOPS, _REDACT_STOPS)
    + _SPACED_TAIL)
_TAIL_PUNCT = ".,;:!?"
URL_MASK = "（网址已隐藏）"
PATH_MASK = "（路径已隐藏）"


def _mask_keep_tail(mask: str) -> Callable[[re.Match[str]], str]:
    def repl(match: re.Match[str]) -> str:
        text = match.group(0)
        tail = text[len(text.rstrip(_TAIL_PUNCT)):]
        return mask + tail
    return repl


def redact_log_text(value: object) -> object:
    """运行记录文字脱敏：http(s) 网址与 Windows 绝对路径（含 UNC）整段隐去。

    纯函数：非字符串原样返回，data: 图片不动。网址只认 ASCII 字符，遇空白、
    引号、括号、中文全角标点或第一个非 ASCII 字符为止；路径同理，但允许中文
    目录名。句末的 . , ; : ! ? 留在掩码后面。先脱敏再限长，避免截半截泄露。
    """
    if not isinstance(value, str) or value.startswith("data:"):
        return value
    text = _URL_RE.sub(_mask_keep_tail(URL_MASK), value)
    text = _UNC_PATH_RE.sub(_mask_keep_tail(PATH_MASK), text)
    return _WIN_PATH_RE.sub(_mask_keep_tail(PATH_MASK), text)


def _redact_log_payload(payload: object) -> object:
    if isinstance(payload, str):
        return redact_log_text(payload)
    if isinstance(payload, dict):
        return {key: (redact_log_text(item) if key in ("text", "detail", "message", "line")
                      else item) for key, item in payload.items()}
    return payload


def project_event(kind: object, payload: object) -> dict[str, object]:
    """事件投影：同样剔除敏感字段并截断文本，供有界缓冲回放。

    只有运行记录（kind == "log"）的文字额外隐去网址与本机路径：手机经隧道
    访问时事件会过第三方转发。其他事件的业务字段不动。
    """
    if str(kind or "") == "log":
        payload = _redact_log_payload(payload)
    return {"kind": str(kind or ""), "payload": strip_sensitive(payload) if payload is not None else None}


# ---- 配对 / 会话纯判定 ----------------------------------------------------
def valid_pair_code(code: object) -> bool:
    """配对码形状：恰好 PAIR_CODE_LEN 位数字（生成端用密码学随机）。"""
    text = str(code or "")
    return bool(re.fullmatch(r"\d{%d}" % PAIR_CODE_LEN, text))


def pair_code_fresh(created_at: Any, now: Any) -> bool:
    """配对码在 5 分钟内才算新鲜；缺时间戳/超时都按过期处理。"""
    try:
        made = float(created_at)
        moment = float(now)
    except (TypeError, ValueError):
        return False
    return 0 <= moment - made <= PAIR_TTL_S


def session_alive(session: object, now: Any) -> bool:
    """会话在 8 小时内才算有效；校验不刷新寿命（created_at 只写一次）。"""
    if not isinstance(session, dict):
        return False
    made_raw = session.get("created_at")
    if made_raw is None:
        return False
    try:
        made = float(made_raw)
        moment = float(now)
    except (TypeError, ValueError):
        return False
    return 0 <= moment - made <= SESSION_TTL_S


def lock_active(locked_until: Any, now: Any) -> bool:
    try:
        return float(now) < float(locked_until)
    except (TypeError, ValueError):
        return False


def cookie_header_value(token: str) -> str:
    """会话 cookie 文本：HttpOnly + SameSite=Strict + Path=/，HTTP 上不加 Secure。"""
    return "%s=%s; HttpOnly; SameSite=Strict; Path=/" % (COOKIE_NAME, token)


def csrf_cookie_header_value(token: str) -> str:
    """可读 CSRF 标记保留一年供首屏发现设备信任；它本身不授予会话权限。"""
    return "%s=%s; SameSite=Strict; Path=/; Max-Age=%d" % (
        CSRF_COOKIE_NAME, token, DEVICE_TTL_S)


def device_cookie_header_value(token: str) -> str:
    """设备信任 cookie：HttpOnly 且一年有效；只证明「这台手机配对过」。"""
    return "%s=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (
        DEVICE_COOKIE_NAME, token, DEVICE_TTL_S)


# ---- 手机连接状态（桌面面板）----------------------------------------------
# 手机 2 分钟没来就算断开：不是会话寿命（那个由 SESSION_TTL_S 管），只管「现在连没连着」
PHONE_IDLE_DISCONNECT_S = 120


def phone_link_state(running: bool, has_contacted: bool,
                     last_contact_ago_s: Any, clock_ok: bool = True) -> str:
    """桌面面板的连接状态投影：off / waiting / connected / disconnected / unknown。

    没在跑为 off；时钟不可用为 unknown；本次开启后还没有过来访为 waiting；
    最近一次来访距今小于 120 秒为 connected，达到即为 disconnected。配对过
    但会话已过期时来访时间拿不到：那不是「还没来」，也不是时钟坏了，按已断开。
    """
    if not running:
        return "off"
    if not clock_ok:
        return "unknown"
    if not has_contacted:
        return "waiting"
    try:
        ago = float(last_contact_ago_s)
    except (TypeError, ValueError):
        return "disconnected"
    return "disconnected" if ago >= PHONE_IDLE_DISCONNECT_S else "connected"


# ---- 事件回放（重连对账）--------------------------------------------------
def select_events(events: list[dict[str, Any]],
                  cursor: Any) -> tuple[list[dict[str, Any]], bool]:
    """按序号回放：cursor 太旧或超前返回 (全量, True)；否则返回 (增量, False)。

    事件缓冲只有 400 条，断线太久时旧事件已被挤掉——这时必须整体重置，
    让手机重新拉权威快照，而不是漏掉中间状态装作连续。
    游标比服务端最新序号还大（H3）说明电脑端重启过、序号从 1 重来：这时手机拿着
    上一轮的大游标，增量回放会一直是空，静默丢掉新一轮的事件，同样整体重置。
    """
    seqs = [int(event.get("seq") or 0) for event in events]
    if not seqs:
        return [], False
    try:
        wanted = int(cursor)
    except (TypeError, ValueError):
        return list(events), True
    if wanted < 0:
        return list(events), True
    oldest = min(seqs)
    if wanted < oldest - 1:
        return list(events), True
    if wanted > max(seqs):
        return list(events), True
    return [event for event in events if int(event.get("seq") or 0) > wanted], False
