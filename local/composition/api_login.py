"""Api 的登录、条款与重登桥接方法（从 local/app.py 的 Api 拆出）。

本文件收 ApiLoginMixin：条款门禁与同意、登录/检查、自动重登门、重登入口转发。

pywebview 按 dir(obj) 收集公开方法，Mixin 继承的普通实例方法与 Api 自有方法
等价暴露；因此这里只许普通实例方法，不许公开 @staticmethod、公开内部类或带
__module__ 的公开类属性，新 property 与内部辅助一律下划线开头。

方法体读 app.py 模块级名字一律经 _app_mod() 在调用时取：写 ns.X，或函数开头
写同名局部。_make_* 保持「return _wiring_x.build_y(self, _app_mod())」的固定
写法，锁图守卫靠它穿透进 wiring 文件追踪端口锁。锁图守卫把本类方法并入 Api
统计，锁等级与冻结表都按 Api 归属比较。

@author Env0i
"""

from __future__ import annotations

from composition import wiring_login as _wiring_login
from composition.app_helpers import _app_mod


class ApiLoginMixin:
    def _make_login_recovery(self):
        return _wiring_login.build_login_recovery(self, _app_mod())

    def _make_relogin_entry(self):
        return _wiring_login.build_relogin_entry(self, _app_mod())

    def _make_relay_service(self):
        self._relay_proc_tree = None
        return _wiring_login.build_relay_service(self, _app_mod())

    def _make_auto_relogin(self):
        return _wiring_login.build_auto_relogin(self, _app_mod())

    # ---------- 条款授权（学校动作的最终防线） ----------
    def _terms_gate(self, request_id: str = "") -> "dict | None":
        """学校联网动作的统一条款门禁；返回 None 才放行。

        界面按钮只是第一道：脚本、快捷键、事件重放都能绕过按钮，所以真实
        判定放在后端。只读 ui.json 的 terms_version / terms_accepted_at，
        不读登录文件、不写运行日志；演示模式（DEMO）完全离线，不受此限。

        未同意、版本不匹配、偏好读不出（load_prefs 兜底返回空）都按
        **未授权**处理：不启动线程、worker、学校请求或计划协调器。
        """
        ns = _app_mod()
        if ns.DEMO:
            return None
        state = ns.terms_state(ns.load_prefs())
        if state["accepted_version"] == ns.TERMS_VERSION:
            return None
        payload = dict(ns.terms_unknown_payload(), terms=state)
        if request_id:
            # 带上原 request_id：界面按 ID 对账，不把拒绝当成新一轮在途
            payload["request_id"] = request_id
        return payload

    # ---------- 重登入口与自动重登门（实现在 application.login.relogin_entry） ----------
    # 这些名字是 AutoReloginMonitor、手机动作表与谁挡谁矩阵的接线点，这里只保留
    # 三行以内的转发；状态归属与逐条判断见该服务与 domain/login/login_rules 的纯函数。
    def save_relogin_credentials(self, username: str = "", password: str = "") -> dict:
        return self._relogin_entry.save_relogin_credentials(username, password)

    def clear_relogin_credentials(self) -> dict:
        return self._relogin_entry.clear_relogin_credentials()

    def _silent_relogin_ready(self) -> tuple[bool, str]:
        return self._relogin_entry._silent_relogin_ready()

    def _silent_relogin_state(self) -> tuple[bool, str]:
        return self._relogin_entry._silent_relogin_state()

    def _auto_relogin_eligible(self) -> bool:
        return self._relogin_entry._auto_relogin_eligible()

    def _once_credentials_staged(self) -> bool:
        return self._relogin_entry._once_credentials_staged()

    def _auto_relogin_paused(self) -> bool:
        return self._relogin_entry._auto_relogin_paused()

    def _request_auto_relogin(self) -> None:
        return self._relogin_entry._request_auto_relogin()

    def _relogin_wait_s(self) -> float:
        return self._relogin_entry._relogin_wait_s()

    def _relogin_ocr_ready(self) -> bool:
        return self._relogin_entry._relogin_ocr_ready()

    def _manual_relogin_wanted(self, relay=None) -> bool:
        return self._relogin_entry._manual_relogin_wanted(relay)

    def _begin_auto_relogin(self) -> dict:
        return self._relogin_entry._begin_auto_relogin()

    def _begin_auto_relogin_once(self) -> dict:
        return self._relogin_entry._begin_auto_relogin_once()

    def _classify_captcha(self, image: str) -> str:
        ns = _app_mod()
        prefs = ns.load_prefs()
        if not ns._advanced_features.feature_ready(prefs, ns._advanced_features.RELOGIN_OCR, root=ns.DATA_DIR):
            return ""
        return ns._advanced_features.classify_captcha(image, root=ns.DATA_DIR)

    def check(self, request_id: str='') -> dict:
        return self._login_recovery.check(request_id)

    def _do_check(self) -> None:
        return self._login_recovery.do_check()

    def _note_login_conclusion(self, conclusion: str) -> None:
        return self._login_recovery.note_conclusion(conclusion)

    def _push_login_expired(self) -> None:
        """配了飞书机器人才推；推送体在 LoginRecovery——「推不推」的判定也在那里。"""
        ns = _app_mod()
        return self._login_recovery.push_expired(webhook=ns._feishu_webhook(),
                                                 emit=self._emit)

    def _do_check_inner(self) -> None:
        return self._login_recovery.do_check_inner()

    # ---------- 动作 ----------
    def login(self) -> dict:
        ns = _app_mod()
        if ns.DEMO:
            # 演示模式不打开学校登录页、不写 session（R20）
            return {"ok": False, "demo": True,
                    "text": "演示模式不联网：这里不会打开学校登录页。"
                            "要看真实登录，请不带 --demo 启动。"}
        with self._lock:
            if self._closing:
                # 不带 error 码：前端不得把关闭取消当成组件问题挂横幅
                return {"ok": False, "text": "程序正在关闭，已取消本次登录"}
            if self._plan and self._plan.published_status() in {"running", "ready"}:
                return {"ok": False, "text": "报名计划正在运行，先停止计划再登录"}
        # 条款门禁：登录要打开学校登录页并写回会话，未获授权不起 worker
        gate = self._terms_gate()
        if gate is not None:
            return gate
        return self._spawn(ns.worker_command("login"), "登录", kind="login")

    def _commit_pending_save(self) -> None:
        return self._relogin_entry._commit_pending_save()

    def _relogin_late_answer(self) -> "dict | None":
        return self._relogin_entry._relogin_late_answer()

    def _relogin_entry_gate(self) -> "dict | None":
        return self._relogin_entry._relogin_entry_gate()

    def _relogin_manual_case(self) -> str:
        return self._relogin_entry._relogin_manual_case()

    def _begin_typed_relogin(self, username: str, password: str, save: bool,
                             origin: str) -> dict:
        return self._relogin_entry._begin_typed_relogin(username, password, save, origin)

    # ---------- 电脑上的重新登录（与手机共用一场登录流程） ----------
    def relogin_begin(self, username: str = "", password: str = "", save: bool = False) -> dict:
        return self._relogin_entry.relogin_begin(username, password, save)

    def relogin_submit(self, flow_id: str = "", challenge_id: str = "", code: str = "") -> dict:
        """电脑上输的验证码。"""
        return self._relay.submit(flow_id, challenge_id, code, origin="desktop")

    def relogin_cancel(self, flow_id: str = "") -> dict:
        return self._relogin_entry.relogin_cancel(flow_id)

    def relogin_auto_once(self) -> dict:
        return self._relogin_entry.relogin_auto_once()

    def _spawn_relay_worker(self, args: list[str]):
        return self._worker_service.spawn_relay(args)

    def _relay_finished(self) -> None:
        return self._login_recovery.relay_finished()

    def accept_terms(self, document_version: str = "") -> dict:
        """同意使用条款：先核验界面实际读到的文档版本，再经 ui.json 原子偏好事务落盘。

        同意必须绑定「用户读到的那份全文」：document_version 为空、旧版、
        未知新版或类型非法，都说明界面副本与程序要求不同源（混合资源或旧
        HTML），此时零写入直接拒绝——否则界面提示不匹配却已留下当前版同意，
        刷新后会放行。只写 terms_version / terms_accepted_at 两个键——不读写
        任何登录文件，不把同意状态写进运行日志；拿不到跨进程锁时如实返回
        失败，让界面留在条款弹窗里重试。
        """
        ns = _app_mod()
        TERMS_VERSION = ns.TERMS_VERSION
        # 版本判定必须在 time.strftime 与 update_prefs 之前：拒绝路径零副作用
        if not (isinstance(document_version, str)
                and document_version == TERMS_VERSION):
            return {
                "ok": False,
                "error": "terms_version_mismatch",
                "text": "界面显示的条款版本与程序要求的版本不一致，请重新下载完整版本后再确认。",
                "terms": ns.terms_state(ns.load_prefs()),
            }
        stamp = ns.time.strftime("%Y-%m-%d %H:%M:%S", ns.time.localtime())
        if not ns.update_prefs({"terms_version": TERMS_VERSION,
                             "terms_accepted_at": stamp}):
            return {"ok": False, "error": "prefs_busy",
                    "text": "条款同意状态暂未保存，另一个窗口正在保存数据；请再点一次。"}
        return {"ok": True, "terms": ns.terms_state(ns.load_prefs())}

    def withdraw_terms(self) -> dict:
        """撤回条款同意：清空已同意版本、记下撤回时刻，学校动作随即回到条款门之后。

        计划在跑或已就绪时拒绝：撤回会让后面的场次登录和提交全被拦住，等于悄悄停掉计划，
        必须先由用户自己停止。只写 ui.json 的三个条款键——保存的账号密码、登录信息一概
        不动，重新同意后照常可用；不起线程、不写运行日志。
        """
        ns = _app_mod()
        if self.plan_active_for_close():
            return {"ok": False, "error": "plan_running",
                    "text": "计划运行中不能撤回，先停止计划。"}
        stamp = ns.time.strftime("%Y-%m-%d %H:%M:%S", ns.time.localtime())
        if not ns.update_prefs({"terms_version": "", "terms_accepted_at": "",
                             "terms_withdrawn_at": stamp}):
            return {"ok": False, "error": "prefs_busy",
                    "text": "撤回没有保存，另一个窗口正在保存数据；请再点一次。"}
        # 撤回时刻只随这次回执给界面显示；terms_state 仍只回报三个键（条款契约不变）
        return {"ok": True, "terms": dict(ns.terms_state(ns.load_prefs()), withdrawn_at=stamp)}

    def _anchor_login_success(self, origin: str = "") -> None:
        return self._relogin_entry._anchor_login_success(origin)
