"""登录后自动在后台启动时，建窗口之前与之后要做的事。

顺序有讲究：拿单实例锁的时候就判这次是不是后台启动、跑的还是不是当前版本——
是的话先把锁放开，把活交给当前版本，这一份连时钟、Api 与窗口都不建。窗口按
hidden=True 建出来之后，再把「窗口不在眼前」的状态置真、托盘就位，然后核对
启动项，最后才做「没跑完的计划」提醒。任何一步出错都只记日志，不拦住主流程：
能开起来比什么都重要。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from composition import wiring_autostart
from domain.desktop import autostart_rules as rules
from infrastructure.desktop import app_identity, single_instance


def new_guard(ns):
    """建一份单实例守卫；--demo 不占地盘，建不出来就照常启动（fail-open）。"""
    if getattr(ns, "DEMO", False):
        return None
    try:
        return ns._single_instance.SingleInstance(ns.DATA_DIR)
    except Exception as exc:  # noqa: BLE001 - 守卫坏了不能把唯一一份一起带走
        print("[!] 单实例守卫出错，照常启动：%s" % type(exc).__name__, file=sys.stderr)
        return None


def own_guard(instance_guard, ns):
    """守住第一份的位置；跑的不是当前版本就把活交出去。返回 (守卫, 退出码或 None)。

    转交必须先放开单实例锁再拉起新进程：新进程一起步就查单实例，锁还握在这一份
    手里就会被当成「第二份 + 后台启动」静默退出，结果两份都没起来。这一步也放在
    建 Api 之前——时钟与自动重登都是非守护线程，会让 SystemExit 退不干净，所以
    这里只把退出码交回去，由 main() 正常返回。

    拉起失败就把锁拿回来照常启动；拿不回来（期间又开了一份）按第二份处理。
    """
    if instance_guard is None:
        return None, None
    exe = _hand_over_target(ns)
    if exe is None:
        ns.atexit.register(instance_guard.close)
        return instance_guard, None
    instance_guard.close()
    if _spawn_detached(exe):
        return instance_guard, 0
    print("[!] 没能拉起当前版本，先用这一份启动", file=sys.stderr)
    instance_guard = new_guard(ns)
    if instance_guard is None:
        return None, None
    if instance_guard.acquire() == single_instance.SECOND:
        return instance_guard, second_instance(instance_guard)
    ns.atexit.register(instance_guard.close)
    return instance_guard, None


def second_instance(instance_guard) -> int:
    """撞上已经开着的那份：后台启动就静默退出，正常启动就唤回第一份。

    用户没点程序时唤回窗口或弹「工具已经开着」都是打扰，所以后台启动这条
    路直接退出、退出码保持 0，登录后拉起它的系统任务不会当成失败重试。
    """
    if rules.launch_mode(sys.argv, terms_ok=True):
        instance_guard.close()
        return 0
    return instance_guard.hand_over()


def prepare_launch(api, ns) -> bool:
    """建窗口之前定这次藏不藏窗：要不要先把活交出去，拿锁的时候已经判过了。

    返回 True 表示要建一个隐藏窗口。顺手把应用标识报给 Windows：任务栏分组与
    通知来源按它走，晚于窗口就按别处归了组（决策 022）。
    """
    app_identity.set_app_user_model_id()
    try:
        return _launch_hidden(ns)
    except Exception as exc:  # noqa: BLE001 - 判断失败按正常启动处理
        _log(api, f"后台启动的判断失败：{exc}")
        return False


def bootstrap(api, hidden: bool) -> None:
    """窗口建好、唤回监听也开好之后调一次：核对启动项，隐藏启动再补提醒。

    启动项每次都核对，不只是后台启动：安装版升级后旧版本目录会被清理，
    只在后台启动时核对的话，下一次登录的启动项就指向不存在的程序，
    自动启动静默失效。
    """
    try:
        if hidden:
            api._desktop_window.mark_hidden_launch()
        api._autostart.on_startup()
        if hidden:
            api._autostart.after_window_hidden()
    except Exception as exc:  # noqa: BLE001 - 启动动作失败不该让程序起不来
        _log(api, f"启动动作失败：{exc}")


def clear_unfinished(autostart) -> None:
    """程序正常收尾时清掉「没跑完」的记录；清不掉也不能拦住退出。

    进程被杀、关机、崩溃都走不到这里，记录照留，下次启动才会提醒。
    """
    try:
        autostart.clear()
    except Exception:  # noqa: BLE001 - 写不进去就留着，下次启动多提醒一次
        pass


def _hand_over_target(ns):
    """要把活交给当前版本时返回它的可执行文件，否则 None。

    只有安装版有版本目录可转交；单文件版与源码态没有「当前版本」的概念，
    一直跑自己。判断失败也按正常启动处理：旧窗口总比没有窗口好。
    """
    try:
        if not _launch_hidden(ns):
            return None
        if wiring_autostart.program_mode(ns) != rules.MODE_INSTALLED:
            return None
        paths = ns.update_version_paths()
        current = _current_version(paths)
        if not rules.should_hand_over(str(ns.APP_VERSION), current):
            return None
        exe = Path(paths["root"]) / current / Path(sys.executable).name
        return str(exe) if exe.is_file() else None
    except Exception:  # noqa: BLE001 - 判断失败按正常启动处理
        return None


def _spawn_detached(exe) -> bool:
    """拉起当前版本并让它脱离本进程；起不来返回 False。"""
    try:
        subprocess.Popen([str(exe), rules.BACKGROUND_FLAG], close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    except OSError:
        return False
    return True


def _current_version(paths: dict) -> str:
    try:
        data = json.loads(Path(paths["current_file"]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return ""
    return str(data.get("version") or "").strip() if isinstance(data, dict) else ""


def _launch_hidden(ns) -> bool:
    """这次是不是「登录后自动在后台启动」：--demo 一律不隐藏。

    条款没同意也不隐藏：后台启动不能替用户同意，得把窗口露出来请他先处理。
    """
    if getattr(ns, "DEMO", False):
        return False
    return rules.launch_mode(sys.argv, terms_ok=_terms_ok(ns))


def _terms_ok(ns) -> bool:
    """条款同意没有：与 Api 的条款门同一口径（接受的版本等于当前条款版本）。

    转交判断在建 Api 之前，那时候没有 Api 可问，所以直接读偏好；读不到按
    没同意处理，把窗口露出来。
    """
    try:
        prefs = ns.load_prefs()
    except Exception:  # noqa: BLE001 - 读不到按没同意处理，显示窗口
        return False
    if not isinstance(prefs, dict):
        return False
    return str(prefs.get("terms_version") or "") == str(ns.TERMS_VERSION)


def _log(api, text: str) -> None:
    try:
        api._emit("log", {"text": text})
    except Exception:  # noqa: BLE001
        pass
