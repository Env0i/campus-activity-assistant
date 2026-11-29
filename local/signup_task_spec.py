#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""报名计划的场次快照：TaskSpec 与它的活动字段冻结规则。

从 signup_plan.py 拆出来给协调器腾出行数；字段、默认值、from_activity 与
as_dict 与拆分前一字不差。只依赖学校时间解析口径，不做 IO、不读墙钟
（接纳时刻一律由调用方传入）。

@author Author
"""
from __future__ import annotations

from dataclasses import dataclass

try:
    from infrastructure.clock.time_contract import school_epoch, default_now
except ImportError:  # pragma: no cover - 取决于导入方式
    from .infrastructure.clock.time_contract import school_epoch, default_now


@dataclass(frozen=True)
class TaskSpec:
    """协调器需要的最小活动快照，避免后续列表刷新改变任务目标。

    sign_end / retry_for_s / max_attempts 是计划级重试策略：
    同一计划里每场共用策略，sign_end 仍按活动各自的截止时间截断。
    这四个字段（含 retry_started_at）在接纳时刻冻结，重载不丢、批间不改；
    黄金风暴 404 自适应扩窗只放宽当前 worker 的有效 deadline，绝不回写
    本快照、不改计划批次、不越过 sign_end 硬截止，也不改变用户停止语义。
    """

    task_id: str
    activity_id: str
    name: str
    sign_start: str
    act_start: str
    act_end: str
    headed: bool = False
    sign_end: str = ""
    retry_for_s: int = 120
    max_attempts: int = 0
    # 报名模式在计划创建时定格：之后时间推移不改写快照里的模式与文案
    signup_mode: str = ""
    # 预报名提前准备窗口（秒）：协调器在 sign_start-lead_s 启动 worker，
    # worker 先打开详情页、开放前 5 秒进入盯按钮；快照携带，重载不丢
    lead_s: int = 100
    # 计划接纳时冻结的重试窗口起点（epoch 秒）：未来场=原定开放，
    # 已开放场=接纳时刻。worker 用它当 --retry-start——鉴权、解包、页面加载
    # 花掉的时间都消耗这段预算，慢页面不得把截止整体后移（R04）
    retry_started_at: float = 0.0
    # 场次来源：空串为用户自选，"rule" 为自动加入，"user_append" 为运行中手动加进计划
    origin: str = ""

    @classmethod
    def from_activity(cls, activity: dict, task_id: str, headed: bool = False,
                      retry_for_s: int = 120, max_attempts: int = 0,
                      now: float | None = None, lead_s: int = 100,
                      origin: str = "") -> "TaskSpec":
        # 模式分类留在 signup_plan（前后端共用的唯一口径）；这里延迟导入，
        # 避免 signup_plan → signup_task_spec → signup_plan 的循环。
        try:
            from signup_plan import classify_signup_mode
        except ImportError:  # pragma: no cover - 取决于导入方式
            from .signup_plan import classify_signup_mode
        sign_start = str(activity.get("sign_start") or "")
        sign_end = str(activity.get("sign_end") or "")
        # 接纳时刻只取一次：同一计划里所有场次共用同一个 accepted_at，
        # 不能每场各取一次 time.time()（那会让先构建的场次窗口更长）
        accepted = float(default_now() if now is None else now)
        mode = classify_signup_mode(sign_start, sign_end, accepted)
        start_epoch = school_epoch(sign_start)
        # 未来场固定从原定开放起算；已开放场从计划接纳时刻起算
        frozen_start = start_epoch if (mode == "pre_register" and start_epoch is not None) \
            else accepted
        return cls(
            task_id=str(task_id),
            activity_id=str(activity.get("id") or ""),
            name=str(activity.get("name") or "活动"),
            sign_start=sign_start,
            act_start=str(activity.get("act_start") or ""),
            act_end=str(activity.get("act_end") or ""),
            headed=bool(headed),
            sign_end=sign_end,
            retry_for_s=int(retry_for_s),
            max_attempts=int(max_attempts),
            signup_mode=mode,
            lead_s=int(lead_s),
            retry_started_at=float(frozen_start),
            origin=str(origin or ""),
        )

    def as_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "activity_id": self.activity_id,
            "name": self.name,
            "sign_start": self.sign_start,
            "act_start": self.act_start,
            "act_end": self.act_end,
            "headed": self.headed,
            "sign_end": self.sign_end,
            "retry_for_s": self.retry_for_s,
            "max_attempts": self.max_attempts,
            "signup_mode": self.signup_mode,
            "lead_s": self.lead_s,
            "retry_started_at": self.retry_started_at,
            "origin": self.origin,
        }
