"""自动启动的设置项规则：拼启动项、判状态、决定后台启动与版本转交。

纯函数，不读注册表、不碰文件系统、不读墙钟；读写都在 infrastructure 层。
启动项的内容是「带引号的完整程序路径 + 空格 + --background」，Windows
按这个命令行拉起程序，程序自己再按 argv 判断是不是后台启动。
"""
from __future__ import annotations

from collections.abc import Iterable
import re
from pathlib import Path

BACKGROUND_FLAG = "--background"

# 冻结态两种形态之外还有源码态；取值对外就是这三个，界面按它们出文案。
MODE_INSTALLED = "installed"
MODE_STANDALONE = "standalone"
MODE_SOURCE = "source"
MODES = (MODE_INSTALLED, MODE_STANDALONE, MODE_SOURCE)

STATUS_OFF = "off"
STATUS_OK = "ok"
STATUS_REWRITE = "rewrite"
STATUS_MOVED = "moved"
STATUS_UNSUPPORTED = "unsupported"
STATUSES = (STATUS_OFF, STATUS_OK, STATUS_REWRITE, STATUS_MOVED, STATUS_UNSUPPORTED)

_QUOTED = re.compile(r'^"([^"]+)"')


def entry_command(exe_path: str | Path) -> str:
    """拼启动项：带引号的完整程序路径，后面接后台标记。

    路径一律加引号，程序目录里可能有空格；不加引号时 Windows 会把路径
    按空格切开，拉起的是别的程序或直接失败。
    """
    return f'"{Path(exe_path)}" {BACKGROUND_FLAG}'


def entry_target(entry: str) -> str:
    """从启动项里取出程序路径：优先取引号里的整段，没有引号就取第一个空格前。"""
    text = str(entry or "").strip()
    if not text:
        return ""
    matched = _QUOTED.match(text)
    if matched:
        return matched.group(1)
    return text.split(" ")[0]


def entry_status(*, entry: str, exe_path: str | Path,
                 mode: str, exists: bool) -> str:
    """判启动项状态，界面按它决定显示什么。

    - 源码态：启动项开关不提供服务，界面显示「源码运行时不支持」。
    - 没有启动项：off。
    - 指向当前程序：ok。
    - 安装版指向别处：rewrite，下次启动静默改成当前程序（安装版每次启动
      都核对，指错就改，用户不需要手动修）。
    - 安装版指向另一份同名程序（文件名一致但不在这个版本目录，例如挪到
      别的目录的安装版）：moved，只提示不自动改，免得把用户的另一份程序
      改指向。
    - 单文件版指向别处：moved，单文件版挪走后无法判断是不是同一份程序，
      一律只提示「改成现在这个」。
    """
    text = str(entry or "").strip()
    if mode not in (MODE_INSTALLED, MODE_STANDALONE):
        return STATUS_UNSUPPORTED
    if not text:
        return STATUS_OFF
    target = entry_target(text)
    if _same_path(target, exe_path):
        return STATUS_OK
    if mode == MODE_STANDALONE:
        return STATUS_MOVED
    if exists and _same_name(target, exe_path):
        return STATUS_MOVED
    return STATUS_REWRITE


def should_hand_over(running_version: str, current_version: str) -> bool:
    """后台启动的这份不是当前版本时，要不要转交给当前版本。

    两个版本都拿不到时不转交：宁可让用户看到旧窗口，也不要在信息不全时
    起第二个进程。
    """
    running = str(running_version or "").strip()
    current = str(current_version or "").strip()
    if not running or not current:
        return False
    return running != current


def launch_mode(argv: Iterable[str] | None, terms_ok: bool) -> bool:
    """这次启动是不是「登录后自动在后台启动」。

    - 不带 --background：正常启动，显示窗口。
    - 条款没同意：一律按正常启动处理，显示窗口让用户先同意（后台启动不能
      替用户点同意，也不能在没同意时做学校动作）。
    - 带 --background 且条款已同意：隐藏启动。
    """
    if not terms_ok:
        return False
    return any(str(arg).strip() == BACKGROUND_FLAG for arg in (argv or ()))


def _same_path(left: object, right: object) -> bool:
    a = str(left or "").strip().replace("/", "\\").rstrip("\\").casefold()
    b = str(Path(str(right or ""))).replace("/", "\\").rstrip("\\").casefold()
    return bool(a) and a == b


def _same_name(left: object, right: object) -> bool:
    a = Path(str(left or "").replace("\\", "/")).name.casefold()
    b = Path(str(right or "").replace("\\", "/")).name.casefold()
    return bool(a) and a == b
