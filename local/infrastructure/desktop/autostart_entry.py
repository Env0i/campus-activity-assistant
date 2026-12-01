"""Windows 当前用户启动项（HKCU\\...\\Run）的读写。

只碰一个值，不建键、不动整键，也不碰 HKEY_LOCAL_MACHINE：写系统启动项
需要管理员权限，换机器也未必有权限，当前用户启动项在登录时会跑，正好对应
「登录 Windows 后自动在后台启动」。非 Windows 一律报不可用，不抛错——
开发机与 CI 要能导入、能跑测试。
"""
from __future__ import annotations

import sys
from pathlib import Path

ENTRY_NAME = "CampusActivityWatch"

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def available() -> bool:
    """当前平台能不能读写启动项。"""
    return sys.platform == "win32"


def read() -> str:
    """读启动项命令行；没有这一项、没有这个键或读失败都返回空串。"""
    if not available():
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, ENTRY_NAME)
    except OSError:
        return ""
    return str(value or "").strip()


def write(command: str) -> bool:
    """写启动项（覆盖同名值）；失败返回 False，不抛错。

    键不存在时先建：全新用户配置里那个 Run 键可能还没有，直接 OpenKey 会
    失败，而 CreateKey 既有就复用。
    """
    if not available() or not str(command or "").strip():
        return False
    import winreg

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.SetValueEx(key, ENTRY_NAME, 0, winreg.REG_SZ, str(command))
    except OSError:
        return False
    return True


def delete() -> bool:
    """删启动项；本来就没有也算成功（关开关要幂等）。"""
    if not available():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ENTRY_NAME)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def exists(path) -> bool:
    """启动项指向的程序还在不在（单文件版挪走后要据此提示）。"""
    try:
        return bool(str(path or "").strip()) and Path(str(path)).is_file()
    except OSError:
        return False
