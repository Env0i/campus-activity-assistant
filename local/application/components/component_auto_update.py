# -*- coding: utf-8 -*-
"""主程序升级后随主程序自动更新已启用的过时组件。

只处理 status == outdated 的组件：没启用过的不动，下载与等待由调用方通过参数注入。

@author Env0i
"""
from __future__ import annotations


def run(*, features, title, frozen, demo, prefs, state_of, download,
        wait_idle=None, log=None) -> list:
    """把「用户启用过、只差版本」的组件换新，每项只试一次，不重试。

    只处理 status == outdated：没启用过的不动（尊重用户当初的选择），
    其它错误（文件损坏、平台不支持）也不在这里偷偷重装——那会把真实故障
    盖掉。download 返回 busy 或失败时只写一句运行记录，留给设置里一键更新。
    返回尝试过的键，方便测试和运行记录核对顺序。
    """
    attempted: list[str] = []
    if not frozen or demo:
        return attempted
    rows = state_of(prefs) or {}
    for key in features:
        row = rows.get(key) or {}
        if not row.get("enabled") or row.get("status") != "outdated":
            continue
        label = title(key)
        attempted.append(key)
        if log:
            log("%s组件需要随主程序更新，开始自动更新。" % label)
        try:
            result = download(key) or {}
        except Exception as exc:
            result = {"ok": False, "error": type(exc).__name__}
        if not result.get("ok"):
            error = str(result.get("error") or "")
            if log:
                log("%s组件没有自动更新%s，可以在设置里点「更新组件」。" % (
                    label, "（%s）" % error if error else ""))
            continue
        # 必须等这一项真正落定再开下一项：同一个下载事务不能并发
        outcome = wait_idle(key) if wait_idle else "installed"
        if outcome == "installed":
            if log:
                log("%s组件已更新。" % label)
        elif log:
            log("%s组件还没有更新完，可以在设置里点「更新组件」。" % label)
    return attempted
