# -*- coding: utf-8 -*-
"""跨层返回契约的单一真源（TypedDict，纯类型，无运行时行为）。

domain/application/infrastructure 到界面与 worker 的高频返回形状是
``{"ok": bool, "error": str, "text": str}``。这里用 Python 3.10 兼容写法定义它：
可选键用 total=False 子类表达（NotRequired 是 3.11+，不能用）。
只抽真实出现两次以上的结构，不做过度抽象；不引入 (str, Enum)，
避免 3.10/3.12 在 str 序列化上的行为差异。

@author Env0i
"""
from __future__ import annotations

from typing import Protocol, TypedDict


class ResultBase(TypedDict):
    """一切操作结果共有的唯一必选键：有没有成功。"""

    ok: bool


class ActionResult(ResultBase, total=False):
    """通用操作结果：失败时给机器可读的 error 与给人看的 text。

    TypedDict 字面量不允许额外键：返回载荷比这三个键更多的函数
    不适用本契约，应按形状另立 TypedDict 或用 dict[str, object]。
    """

    error: str
    text: str


class TaskSpecLike(Protocol):
    """注入的计划任务对象最小属性面（结构化匹配，不绑定具体实现类）。

    TaskSpec 的真正实现住在 local/ 根模块，domain 不许 import；
    这里只声明冲突判定与遥测真正读取的四个字段。
    """

    activity_id: str
    name: str
    act_start: str
    act_end: str
