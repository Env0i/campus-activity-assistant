# -*- coding: utf-8 -*-
"""组件下载/安装事务的状态机常量（纯类型，无运行时行为）。

状态流转：available → downloading → verifying → installed；
available/downloading → cancelled；任意阶段 → failed；installed → removing → missing。
本子系统沿用双 l 拼写 "cancelled"（与直发票据一致；自动重登与计划任务是
单 l "canceled"，边界见各自常量模块）。

@author Env0i
"""
from __future__ import annotations

from typing import Final, Literal

COMPONENT_AVAILABLE: Final[str] = "available"
COMPONENT_DOWNLOADING: Final[str] = "downloading"
COMPONENT_VERIFYING: Final[str] = "verifying"
COMPONENT_INSTALLED: Final[str] = "installed"
COMPONENT_CANCELLED: Final[str] = "cancelled"
COMPONENT_FAILED: Final[str] = "failed"
COMPONENT_REMOVING: Final[str] = "removing"
COMPONENT_MISSING: Final[str] = "missing"

ComponentState = Literal[
    "available", "downloading", "verifying", "installed",
    "cancelled", "failed", "removing", "missing",
]

# 忙碌阻断元组：这些相位上「移除/重装」动作被拦（与消费方拦截判断逐字一致）
COMPONENT_BLOCKING_STATES: Final[tuple[str, ...]] = ("downloading", "verifying", "removing")
