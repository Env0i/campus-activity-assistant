# -*- coding: utf-8 -*-
"""自动重登调度的相位常量（纯类型，无运行时行为）。

AutoReloginMonitor._phase 的取值全集：相位只在调度器内赋值，
"verifying" 与 "failed" 来自中继状态透传（state.get("state")），一并收进
Literal 供消费方比较。本子系统沿用单 l 拼写 "canceled"（与计划任务状态
一致）；直发票据与取消规则是双 l "cancelled"，边界见 ledger_states。

@author Env0i
"""
from __future__ import annotations

from typing import Final, Literal

RELOGIN_WAITING: Final[str] = "waiting"
RELOGIN_PAUSED: Final[str] = "paused"
RELOGIN_BACKOFF: Final[str] = "backoff"
RELOGIN_IDLE: Final[str] = "idle"
RELOGIN_SUCCESS: Final[str] = "success"
RELOGIN_STARTING: Final[str] = "starting"
RELOGIN_DEFERRED: Final[str] = "deferred"
RELOGIN_UNKNOWN: Final[str] = "unknown"

# 相位全集：8 个调度器相位 + 中继透传的 verifying / failed（不在调度器内赋值，
# 但 relogin_entry 与 tick 的比较要用）
ReloginPhase = Literal[
    "waiting", "paused", "backoff", "idle", "success", "starting",
    "deferred", "unknown", "verifying", "failed",
]

# 终态相位：调度器看到中继给出这三种就按本轮失败收尾
RELOGIN_TERMINAL_PHASES: Final[tuple[str, ...]] = ("failed", "canceled", "idle")
# 进行中相位：入口据此判断「现在别再开一场」
RELOGIN_ACTIVE_PHASES: Final[tuple[str, ...]] = ("starting", "verifying")
