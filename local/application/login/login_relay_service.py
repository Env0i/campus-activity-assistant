# -*- coding: utf-8 -*-
"""手机重登中继的父进程侧：凭据预备、子进程会话、stdin 发送与公开状态投影。

凭据只活在当前进程内存：本机 js_api 预备、stdin 单次下发后清掉临时副本，
绝不写 prefs/文件/命令行/env/日志；手机 HTTP 白名单也读不到这份数据。
一个 Api 只有一个在途 relay（singleflight），与 _spawn/start_plan 同一把
关闭屏障锁；shutdown/stop_phone_access 有界取消。任何响应只暴露布尔与
安全状态，不回显账号密码。

@author Env0i
"""
from __future__ import annotations

import json
import queue
import secrets
import threading
from typing import Any, Callable

from application.login.login_relay_protocol import (
    STATE_CANCELED,
    STATE_FAILED,
    STATE_STARTING,
    STATE_SUCCESS,
    STATE_VERIFYING,
    STATE_WAITING_CODE,
    VALID_CODE_RE,
    accepts_origin,
    apply_relay_event,
    new_flow_record,
    parse_relay_line,
)
from application.ports import EventEmitPort, LogSinkPort
from domain.common.contracts import RelayState, ReloginResult
from domain.common.errors import ERR_BUSY, ERR_DEMO, ERR_NEEDS_LOCAL_SETUP, ERR_STALE_FLOW, ERR_TERMS_REQUIRED
from domain.login.login_rules import mask_account
from domain.phone.phone_rules import clip_text

# relay 公开状态的阶段名（手机/桌面据此显示，不含任何凭据）
STATE_IDLE = "idle"
STATE_NEEDS_LOCAL_SETUP = ERR_NEEDS_LOCAL_SETUP
STATE_PLAN_ACTIVE = "plan_active"

# 公开投影的终态：结论已定，旧验证码图/挑战号/剩余秒不再对外暴露
_TERMINAL_STATES = (STATE_IDLE, STATE_SUCCESS, STATE_FAILED, STATE_CANCELED)


def public_state(flow: dict[str, Any] | None, now: float | None = None) -> RelayState:
    """公开状态投影：只出布尔与安全码，任何凭据/图像外的秘密都不得出现。

    验证码没有倒计时和提交次数上限；保留字段名以兼容旧手机页面，但活动场
    返回 expires_in=None、max_attempts=0。success/failed/canceled/idle 终态只留结论：旧验证码图、挑战号与剩余秒
    一律清空；flow_id、状态名、安全错误码、尝试计数原样保留。

    submit_pending 表示「这一张已经发出去、还在等结论」：手机据此继续禁用
    提交按钮，避免网络异常后把同一张图再发一遍。终态恒 False。

    origin 说明这一场是谁发起的（auto=电脑自动、phone=手机人工）：手机据此判断
    该不该接管验证码。它只是一个来源标签，不含任何凭据。

    live 表示「这一场现在还在进行」。中继在没有在途流程时会返回上一场的结论
    快照，那是历史，不是本次结果：手机端只应按 live 播报「重登成功」，否则每次
    打开页面都会重播很早以前那一次的成功。终态（含刚收到的 success）也算结束，
    因为结论已经落地，剩下的只是 worker 收尾。
    """
    if flow is None:
        return {"ready": False, "state": STATE_IDLE, "flow_id": "",
                "challenge_id": "", "image": "", "expires_in": 0,
                "attempts": 0, "max_attempts": 0, "safe_error": "",
                "submit_pending": False, "origin": "", "live": False,
                "handoff": False}
    state = str(flow.get("state") or STATE_IDLE)
    terminal = state in _TERMINAL_STATES
    return {
        "ready": True,
        "state": state,
        "origin": str(flow.get("origin") or ""),
        "mode": str(flow.get("mode") or "manual"),
        "flow_id": str(flow.get("flow_id") or ""),
        "challenge_id": "" if terminal else str(flow.get("challenge_id") or ""),
        "image": "" if terminal else str(flow.get("image") or ""),
        "expires_in": 0 if terminal else None,
        "attempts": max(0, int(flow.get("attempts") or 0)),
        "max_attempts": 0,
        "safe_error": str(flow.get("safe_error") or ""),
        "submit_pending": False if terminal else bool(flow.get("submit_pending")),
        "live": not terminal,
        # 电脑自动发起的这一场已经交给用户输验证码：界面据此把「自动登录中」
        # 换回「登录已失效」并提示输入验证码。
        "handoff": False if terminal else bool(flow.get("handoff")),
    }


def _noop_log(event: str, **fields: Any) -> None:
    return None


class LoginRelayService:
    """手机重登中继：单飞会话管理 + 子进程 stdin/stdout 桥。"""

    def __init__(self, *, spawn: Callable[[list[str]], Any], now: Callable[[], float],
                 emit: EventEmitPort | None = None, log: LogSinkPort | None = None,
                 on_success: Callable[..., Any] | None = None,
                 on_finish: Callable[[], Any] | None = None,
                 classify_captcha: Callable[[str], str] | None = None,
                 manual_after: int = 0) -> None:
        self._spawn = spawn          # (args) -> 进程树句柄（stdin/stdout 在 proc 上）
        self._now = now              # 单调秒读数（deadline 用）
        self._emit: EventEmitPort = emit or (lambda _kind, _payload: None)
        self._log: LogSinkPort = log or _noop_log
        self._on_success: Callable[..., Any] = on_success or (lambda: None)
        self._success_takes_origin = accepts_origin(self._on_success)
        self._on_finish: Callable[[], Any] = on_finish or (lambda: None)
        self._classify_captcha = classify_captcha
        self._manual_after = max(0, int(manual_after))
        self._lock = threading.Lock()
        self._staged: dict[str, str] | None = None  # {"username","password"}：仅进程内存
        self._flow: dict[str, Any] | None = None    # 当前在途 flow（dict）
        self._last: RelayState | None = None        # 最近一场的公开终态（手机显示收尾结论）
        self._proc: Any = None
        self._stdin: Any = None
        self._reader: threading.Thread | None = None
        self._pump_thread: threading.Thread | None = None
        self._closed = False
        self._threads: list[threading.Thread] = []

    # ---------- 本机凭据预备（desktop js_api） ----------
    def prepare(self, username: Any, password: Any) -> ReloginResult:
        """暂存账号密码到进程内存；响应只回 ready 布尔，绝不回显内容。"""
        user = str(username or "")
        secret = str(password or "")
        if not user or not secret:
            with self._lock:
                self._staged = None
            return {"ok": False, "ready": False, "error": ERR_NEEDS_LOCAL_SETUP}
        with self._lock:
            self._staged = {"username": user, "password": secret}
        return {"ok": True, "ready": True}

    def prepared(self) -> bool:
        with self._lock:
            return self._staged is not None

    def has_staged(self) -> bool:
        """这次运行内存里有没有暂存的账号密码（settings-gap B4，只读）。"""
        return self.prepared()

    def staged_hint(self) -> str:
        """暂存账号的打码形式（如 st****01），没有时空串；只读，绝不含密码。"""
        with self._lock:
            staged = self._staged
            name = staged.get("username") if staged else ""
        return mask_account(name)

    def clear_staged(self) -> None:
        with self._lock:
            self._staged = None

    # ---------- 会话生命周期 ----------
    def _reserve_flow_locked(self, *, plan_active: bool, terms_ok: bool, demo: bool,
                             worker_command: Any, origin: str,
                             manual: bool) -> tuple[dict[str, Any] | None, dict[str, str] | None, ReloginResult | None]:
        if self._closed:
            return None, None, {"ok": False, "error": "canceled"}
        if demo:
            return None, None, {"ok": False, "error": ERR_DEMO,
                                "text": "演示模式不联网，不会启动重新登录。"}
        if self._flow is not None:
            return None, None, {"ok": False, "error": ERR_BUSY, "text": "已有一次重新登录在进行"}
        if not terms_ok:
            return None, None, {"ok": False, "error": ERR_TERMS_REQUIRED,
                                "text": "请先在电脑上同意使用条款"}
        if plan_active:
            return None, None, {"ok": False, "error": STATE_PLAN_ACTIVE,
                                "text": "报名计划仍在运行：先停止并等终态，再重新登录"}
        if self._staged is None:
            return None, None, {"ok": False, "error": STATE_NEEDS_LOCAL_SETUP,
                                "text": "请先在电脑上准备账号密码"}
        if worker_command is None:
            return None, None, {"ok": False, "error": "spawn_failed", "text": "缺少 worker 命令"}
        creds = dict(self._staged)
        flow_id = secrets.token_hex(8)
        auto_ready = (not manual) and callable(self._classify_captcha)
        flow = new_flow_record(flow_id, origin, auto_ready)
        # spawn 前预留；不能持服务锁调用 Api，否则与关闭屏障反向成环。
        self._flow = flow
        return flow, creds, None

    def _spawn_relay_proc(self, flow: dict[str, Any], creds: dict[str, str],
                          worker_command: Any) -> tuple[Any, Any, Any, ReloginResult | None]:
        try:
            tree = self._spawn(list(worker_command) + ["--relay"])
        except Exception as exc:  # noqa: BLE001 - 只回类型，不回堆栈
            creds.clear()
            self._finish(flow)
            return None, None, None, {"ok": False, "error": "spawn_failed",
                                      "text": "重新登录进程没能启动：%s" % type(exc).__name__}
        proc = getattr(tree, "proc", tree)
        stdin = getattr(proc, "stdin", None)
        if stdin is None:
            creds.clear()
            try:
                tree.terminate()
            except Exception:  # noqa: BLE001
                pass
            self._finish(flow)
            return None, None, None, {"ok": False, "error": "spawn_failed",
                                      "text": "重新登录进程没有输入管道"}
        return tree, proc, stdin, None

    def begin(self, *, plan_active: bool = False, terms_ok: bool = True,
              demo: bool = False, worker_command: Any = None,
              origin: str = "phone", manual: bool = False) -> ReloginResult:
        """开始一场中继：单飞、条款、计划活跃都在这里拦下。

        origin 记录发起方（phone=手机、auto=无人值守 OCR）：手机入口的
        撤销只清 phone 场，独立 OCR 重登不受手机开关影响。
        """
        with self._lock:
            flow, creds, err = self._reserve_flow_locked(
                plan_active=plan_active, terms_ok=terms_ok, demo=demo,
                worker_command=worker_command, origin=origin, manual=manual)
        if err is not None:
            return err
        assert flow is not None and creds is not None
        tree, proc, stdin, err = self._spawn_relay_proc(flow, creds, worker_command)
        if err is not None:
            return err
        with self._lock:
            canceled = self._flow is not flow or self._closed
            if not canceled:
                flow.update(tree=tree, stdin=stdin)
                self._proc = tree
                self._stdin = stdin
        if canceled:
            creds.clear()
            tree.terminate()
            self._on_finish()
            return {"ok": False, "error": "canceled"}
        # 首行下发凭据后立刻清掉这份临时副本；预备库保留到关闭/显式清除
        sent = self._send(flow, {"kind": "credentials", "flow_id": flow["flow_id"],
                    "username": creds["username"], "password": creds["password"]})
        creds.clear()
        if not sent:
            self.cancel()
            return {"ok": False, "error": "spawn_failed"}
        self._reader = threading.Thread(target=self._read_stdout,
                                        args=(flow, proc), name="relay-out", daemon=True)
        self._pump_thread = threading.Thread(target=self._pump, args=(flow,),
                                             name="relay-pump", daemon=True)
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()]
            self._threads.extend((self._reader, self._pump_thread))
            self._reader.start()
            self._pump_thread.start()
        return {"ok": True, "flow_id": flow["flow_id"]}

    def submit(self, flow_id: Any, challenge_id: Any, code: Any, origin: str = "phone") -> dict[str, Any]:
        with self._lock:
            flow = self._flow
            stdin = self._stdin
        if flow is None:
            return {"ok": False, "error": "no_flow", "text": "当前没有进行中的重新登录"}
        if str(flow_id or "") != str(flow.get("flow_id") or ""):
            return {"ok": False, "error": ERR_STALE_FLOW, "text": "这次重新登录已经结束"}
        if stdin is None:
            return {"ok": False, "error": "no_flow", "text": "重新登录进程已结束"}
        status = self._send_submit(flow, {"kind": "submit", "flow_id": flow.get("flow_id"),
                    "challenge_id": str(challenge_id or ""),
                    "code": str(code or "")}, origin=str(origin or "phone"))
        if status == "duplicate":
            return {"ok": False, "error": "duplicate_submit", "text": "验证码正在提交，请等待结果"}
        return {"ok": status == "sent"}

    def cancel(self, origin: str | None = None) -> dict[str, Any]:
        """取消在途 relay。origin 给定时只动该来源的场。

        手机停止/手机撤销传 origin="phone"：独立 OCR 重登（auto）不受手机
        开关牵连；关闭收尾不带 origin，任何场都收。
        """
        with self._lock:
            flow = self._flow
            if (flow is not None and origin is not None
                    and str(flow.get("origin") or "phone") != str(origin)):
                return {"ok": True, "skipped": "foreign_origin"}
            tree = self._proc
            self._flow = None
            self._proc = None
            self._stdin = None
            if flow is not None:
                flow["state"] = STATE_CANCELED
                flow["reader_done"].set()
                self._last = public_state(flow, self._now())
        if tree is not None:
            try:
                tree.terminate()
            except Exception:  # noqa: BLE001
                pass
        if flow is not None:
            self._on_finish()
        return {"ok": True}

    def shutdown(self) -> None:
        """关闭工具时收口：取消中继并清除预备凭据。"""
        with self._lock:
            self._closed = True
        self.cancel()
        self.clear_staged()
        for thread in list(self._threads):
            if thread is not threading.current_thread():
                thread.join(timeout=1.0)

    def state(self) -> RelayState:
        with self._lock:
            flow = self._flow
            if flow is not None:
                return public_state(flow, self._now())
            if self._last is None:
                return public_state(None)
            # 上一场的结论留档是给手机看收尾信息的，但它不是「这一场」：
            # live 一律置 False，手机端据此不再把历史成功播成本次结果。
            last: RelayState = {**self._last, "live": False}
            return last

    def observe_line(self, line: str) -> None:
        """_pump 识别 [login] 结构行后转交这里；无在途 flow 时静默丢弃。"""
        with self._lock:
            flow = self._flow
        if flow is not None:
            self._handle_line(flow, str(line or ""))

    # ---------- 内部：stdout 读取与结构行分发 ----------
    def _send(self, flow: dict[str, Any], payload: dict[str, Any]) -> bool:
        line = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            if self._flow is not flow or flow.get("stdin") is None:
                return False
            try:
                flow["stdin"].write(line + "\n")
                flow["stdin"].flush()
                return True
            except Exception:  # noqa: BLE001 - 管道断了由收口逻辑处理
                return False

    def _send_submit(self, flow: dict[str, Any], payload: dict[str, Any], *,
                     automatic: bool = False, origin: str = "phone") -> str:
        """串行化验证码提交，避免同一张图在父进程并发写入多次。"""
        with self._lock:
            if self._flow is not flow or flow.get("stdin") is None:
                return "stale"
            if str(payload.get("challenge_id") or "") != str(flow.get("challenge_id") or ""):
                return "stale"
            if automatic and flow.get("mode") != "auto":
                return "stale"
            if not automatic and flow.get("mode") == "auto":
                return "auto"
            if flow.get("submit_pending"):
                return "duplicate"
            flow["submit_pending"] = True
            try:
                flow["stdin"].write(json.dumps(payload, ensure_ascii=False) + "\n")
                flow["stdin"].flush()
                if not automatic:
                    # 人工输码：记下是谁输的（手机 phone / 电脑 desktop），成功说明据此写
                    flow["origin"] = origin
                return "sent"
            except Exception:  # noqa: BLE001 - 管道断了由收口逻辑处理
                flow["submit_pending"] = False
                return "failed"

    def _read_stdout(self, flow: dict[str, Any], proc: Any) -> None:
        try:
            for line in proc.stdout or []:
                flow["lines"].put(line.rstrip("\r\n"))
        finally:
            flow["reader_done"].set()

    def _pump(self, flow: dict[str, Any]) -> None:
        """逐行取 [login] 结构行更新 flow；结束时收口，不回调 HTTP 客户端。"""
        while True:
            try:
                line = flow["lines"].get(timeout=0.2)
            except queue.Empty:
                if flow["reader_done"].is_set():
                    break
                continue
            if not line:
                continue
            self._handle_line(flow, line)
        self._finish(flow)

    def _run_auto_ocr(self, flow: dict[str, Any], snapshot: RelayState) -> RelayState:
        """在锁外识别验证码并尝试自动提交，失败或越界则交接人工。"""
        try:
            code = (str(self._classify_captcha(snapshot["image"]) or "")
                    if self._classify_captcha is not None else "")
        except Exception:
            code = ""
        if not VALID_CODE_RE.fullmatch(code):
            with self._lock:
                if self._flow is flow and flow.get("challenge_id") == snapshot["challenge_id"]:
                    flow["mode"] = "manual"
                    flow["handoff"] = True
                    snapshot = public_state(flow, self._now())
            ocr_result = "invalid"
        elif self._send_submit(flow, {
                "kind": "submit", "flow_id": snapshot["flow_id"],
                "challenge_id": snapshot["challenge_id"], "code": code}, automatic=True) == "sent":
            with self._lock:
                if self._flow is flow:
                    flow["state"] = STATE_VERIFYING
                    snapshot = public_state(flow, self._now())
            ocr_result = "submitted"
        else:
            ocr_result = "failed"
        self._log("auto_relogin_ocr_attempt",
                  attempt=int(snapshot.get("attempts") or 0), result=ocr_result)
        return snapshot

    def _handle_line(self, flow: dict[str, Any], line: str) -> None:
        parsed = parse_relay_line(line, str(flow.get("flow_id") or ""))
        if parsed is None:
            return
        kind, data = parsed
        with self._lock:
            if self._flow is not flow or flow["state"] in (
                    STATE_SUCCESS, STATE_FAILED, STATE_CANCELED):
                return
            outcome = apply_relay_event(flow, kind, data, self._manual_after)
            if outcome["ignore"]:
                return
            snapshot = public_state(flow, self._now())
        if outcome["handoff_attempts"] is not None:
            self._log("auto_relogin_handoff", attempts=outcome["handoff_attempts"])
        if outcome["rejected_reason"] is not None:
            self._log("auto_relogin_ocr_attempt",
                      attempt=int(snapshot.get("attempts") or 0),
                      result=outcome["rejected_reason"])
        if (kind == "challenge" and snapshot.get("mode") == "auto"
                and callable(self._classify_captcha) and snapshot["image"]):
            snapshot = self._run_auto_ocr(flow, snapshot)
        if outcome["success"]:
            self._notify_success(flow)
        self._emit("phone_relogin", snapshot)

    def _notify_success(self, flow: dict[str, Any]) -> None:
        """成功回调只触发一次，并带上「这一场是谁完成的」。

        auto=无人值守（ddddocr 或上次留下的码），phone=手机人工输入。
        回调签名可能是零参（旧调用方），也可能是收一个来源标签：两种都支持，
        绝不因为签名差异把「登录真的成功了」这件事丢掉。
        """
        raw = str((flow or {}).get("origin") or "phone")
        origin = "auto_ocr" if raw == "auto" else "phone_manual"
        try:
            if self._success_takes_origin:
                self._on_success(origin)
            else:
                self._on_success()
        except TypeError:
            # 兜底：签名判断猜错时也别把「登录成功」这个事实丢掉
            try:
                self._on_success()
            except Exception:
                pass
        except Exception:
            pass

    def _finish(self, flow: dict[str, Any]) -> None:
        with self._lock:
            if self._flow is not flow:
                return
        if flow.get("state") in (STATE_STARTING, STATE_WAITING_CODE,
                                 STATE_VERIFYING):
            flow["state"] = STATE_FAILED
            flow["safe_error"] = flow.get("safe_error") or "eof"
        tree = flow.get("tree")
        if tree is not None:
            try:
                tree.terminate()
            except Exception:  # noqa: BLE001
                pass
        snapshot = public_state(flow, self._now())
        with self._lock:
            if self._flow is not flow:
                return
            self._flow = None
            self._proc = None
            self._stdin = None
            self._last = snapshot
        self._emit("phone_relogin", snapshot)
        try:
            self._on_finish()
        except Exception:  # noqa: BLE001
            pass
