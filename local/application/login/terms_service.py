"""条款授权：学校联网动作的最终防线，以及同意与撤回两次偏好写入。

界面按钮只是第一道：脚本、快捷键、事件重放都能绕过按钮，所以真实判定放在后端。
本服务只拿得到下面六个端口——读写 ui.json 偏好、当前条款版本、演示模式、时间文本、
计划是否在跑——碰不到登录文件、账号密码、运行日志与线程。判断规则在
domain.login.terms_rules。

@author Env0i
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, TypedDict

from domain.login import terms_rules


class TermsPorts(TypedDict):
    demo: Callable[[], bool]
    version: Callable[[], str]
    load_prefs: Callable[[], Mapping[str, Any] | None]
    update_prefs: Callable[[dict[str, Any]], bool]
    now_text: Callable[[], str]
    plan_active: Callable[[], bool]


class TermsService:
    def __init__(self, *, ports: TermsPorts) -> None:
        self._ports = ports

    def gate(self, request_id: str = "") -> dict[str, Any] | None:
        """学校联网动作的统一条款门禁；返回 None 才放行。

        未同意、版本不匹配、偏好读不出（load_prefs 兜底返回空）都按未授权处理：
        调用方据此不启动线程、worker、学校请求或计划协调器。演示模式完全离线，不受此限。
        """
        if self._ports["demo"]():
            return None
        version = self._ports["version"]()
        state = terms_rules.terms_state(self._ports["load_prefs"](), version)
        if state["accepted_version"] == version:
            return None
        payload = dict(terms_rules.terms_unknown_payload(), terms=state)
        if request_id:
            # 带上原 request_id：界面按 ID 对账，不把拒绝当成新一轮在途
            payload["request_id"] = request_id
        return payload

    def accept(self, document_version: object = "") -> dict[str, Any]:
        """同意使用条款：先核验界面实际读到的文档版本，再经偏好原子事务落盘。

        同意必须绑定用户读到的那份全文：document_version 为空、旧版、未知新版或类型非法，
        都说明界面副本与程序要求不同源（混合资源或旧 HTML），此时零写入直接拒绝，
        否则界面提示不匹配却已留下当前版同意，刷新后会放行。版本判定必须在取时间与写入
        之前，拒绝路径零副作用。拿不到跨进程锁时如实返回失败，让界面留在条款弹窗里重试。
        """
        version = self._ports["version"]()
        if not (isinstance(document_version, str) and document_version == version):
            return {
                "ok": False,
                "error": "terms_version_mismatch",
                "text": "界面显示的条款版本与程序要求的版本不一致，请重新下载完整版本后再确认。",
                "terms": terms_rules.terms_state(self._ports["load_prefs"](), version),
            }
        stamp = self._ports["now_text"]()
        if not self._ports["update_prefs"]({"terms_version": version, "terms_accepted_at": stamp}):
            return {"ok": False, "error": "prefs_busy",
                    "text": "条款同意状态暂未保存，另一个窗口正在保存数据；请再点一次。"}
        return {"ok": True, "terms": terms_rules.terms_state(self._ports["load_prefs"](), version)}

    def withdraw(self) -> dict[str, Any]:
        """撤回条款同意：清空已同意版本、记下撤回时刻，学校动作随即回到条款门之后。

        计划在跑或已就绪时拒绝：撤回会让后面的场次登录和提交全被拦住，等于悄悄停掉计划，
        必须先由用户自己停止。只写三个条款键，保存的账号密码与登录信息一概不动。
        """
        if self._ports["plan_active"]():
            return {"ok": False, "error": "plan_running",
                    "text": "计划运行中不能撤回，先停止计划。"}
        stamp = self._ports["now_text"]()
        if not self._ports["update_prefs"]({"terms_version": "", "terms_accepted_at": "",
                                            "terms_withdrawn_at": stamp}):
            return {"ok": False, "error": "prefs_busy",
                    "text": "撤回没有保存，另一个窗口正在保存数据；请再点一次。"}
        # 撤回时刻只随这次回执给界面显示；快照仍只回报三个键（条款契约不变）
        state = terms_rules.terms_state(self._ports["load_prefs"](), self._ports["version"]())
        return {"ok": True, "terms": dict(state, withdrawn_at=stamp)}
