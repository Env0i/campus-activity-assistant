# -*- coding: utf-8 -*-
"""隐藏到后台时把 WebView2 的内存占用目标降一档（决策 021 第 10 条）。

隐藏的窗口还要接着跑脚本、收后端推来的事件，所以用 MemoryUsageTargetLevel
的 Low/Normal，不用 TrySuspend/Resume——后者会停掉脚本与定时器，界面就收不到
运行日志。只有 Windows 上有 WebView2，别的平台直接当作拿不到。

窗口没加载完之前不能碰原生控件：后台启动那次是建完窗口、界面循环还没转起来
就调这里，那时去读 CoreWebView2 会把启动线程卡住。所以只记下该有的档位，
等页面的 loaded 事件到了再设。

@author Env0i
"""
from __future__ import annotations

import os

_TARGET_LEVELS = None
# 还没加载完的窗口与它该有的档位：[(window, low)]
_PENDING = []
# 已经挂过 loaded 事件的窗口：同一个窗口只挂一次
_HOOKED = []
# 页面已经加载完的窗口：这时才动原生控件
_READY = []


def set_memory_level(window, low: bool) -> bool:
    """设为 Low（隐藏）或 Normal（叫回）；返回 False 表示这台机器上没这条路。"""
    if os.name != 'nt':
        return False
    if any(item is window for item in _READY):
        return _apply(window, low)
    return _defer(window, low)


def _apply(window, low: bool) -> bool:
    """设一次档位；窗口没建好或拿不到控件都返回 False。

    WebView2 的对象归界面线程所有，跨线程直接读 CoreWebView2 会卡住整个进程，
    所以只在这里取窗体（普通字段），读控件和赋值都排到界面线程上做。
    """
    form = getattr(window, 'native', None)
    if form is None:
        return False
    try:
        control = form.webview
    except Exception:  # noqa: BLE001 - 控件字段拿不到就当作不支持
        return False
    if control is None:
        return False
    try:
        if getattr(form, 'InvokeRequired', False):
            box = []
            from System import Action
            form.Invoke(Action(lambda: box.append(_assign(control, low))))
            return bool(box) and bool(box[0])
        return _assign(control, low)
    except Exception:  # noqa: BLE001 - 排不进界面线程就当作不支持
        return False


def _assign(control, low: bool) -> bool:
    """在界面线程上读控件、设档位；控件还没初始化好返回 False。"""
    try:
        core = control.CoreWebView2
        if core is None:
            return False
        levels = _target_levels()
        core.MemoryUsageTargetLevel = levels.Low if low else levels.Normal
    except Exception:  # noqa: BLE001 - 原生对象拿不到就当作不支持
        return False
    return True


def _defer(window, low: bool) -> bool:
    """窗口还没加载完：记下档位，等页面加载完补设一次。"""
    try:
        event = window.events.loaded
    except Exception:  # noqa: BLE001 - 没有事件对象就当作不支持
        return False
    _PENDING[:] = [(item, level) for item, level in _PENDING if item is not window]
    _PENDING.append((window, low))
    if any(item is window for item in _HOOKED):
        return True
    try:
        event += lambda *args, **kwargs: _loaded(window)
    except Exception:  # noqa: BLE001 - 挂不上事件就当作不支持
        return False
    _HOOKED.append(window)
    return True


def _loaded(window) -> None:
    """页面加载完：这一份窗口从此可以设档位，把排队的那一档设下去。"""
    if not any(item is window for item in _READY):
        _READY.append(window)
    _HOOKED[:] = [item for item in _HOOKED if item is not window]
    for index, (item, low) in enumerate(_PENDING):
        if item is window:
            del _PENDING[index]
            _apply(window, low)
            return


def _target_levels():
    """MemoryUsageTargetLevel 枚举：第一次用时才导入，导不进来按拿不到处理。"""
    global _TARGET_LEVELS
    if _TARGET_LEVELS is None:
        import webview.platforms.edgechromium  # noqa: F401 - 先加载 .NET 程序集
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as levels
        _TARGET_LEVELS = levels
    return _TARGET_LEVELS
