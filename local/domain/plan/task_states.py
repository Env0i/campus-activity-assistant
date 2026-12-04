# -*- coding: utf-8 -*-
"""计划任务状态常量（纯类型，无运行时行为）。

状态流转：queued → waiting → submitting → success / already_signed / failed / canceled。
本子系统沿用单 l 拼写 "canceled"（与自动重登一致）；直发票据与取消规则是
双 l "cancelled"，边界见 ledger_states。TERMINAL_TASK_STATES 保持与既有
消费方逐字相同的成员集合（容器从 set 收紧为 frozenset，成员测试行为不变）。

@author Env0i
"""
from __future__ import annotations

from typing import Final, Literal

TASK_QUEUED: Final[str] = "queued"
TASK_WAITING: Final[str] = "waiting"
TASK_SUBMITTING: Final[str] = "submitting"
TASK_SUCCESS: Final[str] = "success"
TASK_ALREADY_SIGNED: Final[str] = "already_signed"
TASK_FAILED: Final[str] = "failed"
TASK_CANCELED: Final[str] = "canceled"

TaskState = Literal[
    "queued", "waiting", "submitting",
    "success", "already_signed", "failed", "canceled",
]

# 终态：到这几档就不会再有动作（再导出给 signup_plan 作为模块级导出名）
TERMINAL_TASK_STATES: Final[frozenset[str]] = frozenset({
    TASK_SUCCESS, TASK_ALREADY_SIGNED, TASK_FAILED, TASK_CANCELED,
})
# 已接纳还没到提交点的等待集合
ACTIVE_WAIT_STATES: Final[frozenset[str]] = frozenset({TASK_QUEUED, TASK_WAITING})
# 计划仍在运行的任务状态集合
RUNNING_STATES: Final[frozenset[str]] = frozenset({
    TASK_QUEUED, TASK_WAITING, TASK_SUBMITTING,
})
