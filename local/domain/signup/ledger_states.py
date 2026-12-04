# -*- coding: utf-8 -*-
"""直发票据的登记状态常量（纯类型，无运行时行为）。

状态流转：reserved → started → settled；not_started 取消置 cancelled；
failed 事件置 lost（仍可被迟到的确定应答结算改判）。台账与取消规则沿用
双 l 拼写 "cancelled"（协议值不改）；自动重登与计划任务是单 l "canceled"，
边界见各自常量模块。

@author Env0i
"""
from __future__ import annotations

from typing import Final, Literal

LEDGER_RESERVED: Final[str] = "reserved"
LEDGER_STARTED: Final[str] = "started"
LEDGER_SETTLED: Final[str] = "settled"
LEDGER_CANCELLED: Final[str] = "cancelled"
LEDGER_LOST: Final[str] = "lost"

LedgerState = Literal["reserved", "started", "settled", "cancelled", "lost"]
