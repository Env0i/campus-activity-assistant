# -*- coding: utf-8 -*-
"""领域层共享语义类型（无行为，仅标识）。

@author Env0i
"""
from __future__ import annotations

from typing import Final, Literal


class ClosingError(RuntimeError):
    """Api 关闭屏障拒绝新 worker 创建：属「取消/正在关闭」语义。

    调用方必须把它与组件异常分开处理——关闭拒绝不得归类为 worker_* 组件码
    （重下/重检都解决不了「程序正在退出」），也不得冒充报名失败向上抛。
    """


# ---- 跨文件高频共享错误码（Final[str] + Literal；单文件私有码不进这里，避免做成上帝枚举）----
# 字符串值与既有实现逐字一致：这些值是前端分支与调用方判断的依据，改值即破坏契约。
ERR_BUSY: Final[str] = "busy"
ERR_CLOSING: Final[str] = "closing"
ERR_DEMO: Final[str] = "demo"
ERR_PREFS_BUSY: Final[str] = "prefs_busy"
ERR_NEEDS_LOCAL_SETUP: Final[str] = "needs_local_setup"
ERR_NOT_AVAILABLE: Final[str] = "not_available"
ERR_STALE_FLOW: Final[str] = "stale_flow"
ERR_TERMS_REQUIRED: Final[str] = "terms_required"

CommonErrorCode = Literal[
    "busy", "closing", "demo", "prefs_busy",
    "needs_local_setup", "not_available", "stale_flow", "terms_required",
]
