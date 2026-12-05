# -*- coding: utf-8 -*-
"""自动加入服务的内存状态形状（纯类型，无运行时行为）。

收的是 AutoJoinService 持锁读写的那份内存状态的形状（AutoJoinMemory）。
键的类型按现有写入点写：recheck_items 与 eval_items 没有待处理列表时是 None。
值类型按来源写：record 是经 load_record / save_record 端口存取的本地记录，
recheck_items 与 eval_items 是活动列表给的行，这两样内部键值异构，按宽类型记；
notices 是本目录函数产出的通知，值只原样转发，按 object 记。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypedDict

if TYPE_CHECKING:
    import threading


class AutoJoinMemory(TypedDict):
    """自动加入服务持锁读写的整份内存状态。"""

    loaded: bool
    record: dict[str, Any]
    recheck_items: list[dict[str, Any]] | None
    eval_items: list[dict[str, Any]] | None
    baseline_pending: bool
    last_refresh_mono: float | None
    last_refresh_req_mono: float | None
    editing_until: float | None
    last_errors: dict[str, str]
    notices: list[dict[str, object]]
    last_clock_now: float | None
    started: bool
    closed: bool
    thread: threading.Thread | None
