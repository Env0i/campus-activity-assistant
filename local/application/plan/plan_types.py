# -*- coding: utf-8 -*-
"""计划目录共用的类型形状（纯类型，无运行时行为）。

收的是运行与监督单活动任务时注入的对象形状：
- MonitoredTaskSpec：监督器直接读字段的任务对象；其余字段经 getattr 取，缺了有默认值；
- ProcessTreePort：受管进程树的最小接口，真实实现在 infrastructure，application 不 import；
- StatusReporter：任务状态上报端口；其余是注入端口的 Callable 别名。
subprocess 与 Mapping 只在类型检查时导入，运行期只导入 typing。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Protocol, TypeAlias

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Mapping


class MonitoredTaskSpec(Protocol):
    """监督器直接读取的两个任务字段。"""

    name: str
    sign_end: str


class ProcessTreePort(Protocol):
    """受管进程树：看门狗超时或取消时终止，收尾时关闭。

    proc 是按文本模式启动的子进程：输出读线程按行读字符串。
    """

    proc: subprocess.Popen[str]
    def terminate(self) -> bool: ...
    def close(self) -> None: ...


ClockReader: TypeAlias = Callable[[], float]
"""业务时钟读数端口；时钟不可用时抛注入的 clock_unavailable 异常类。"""


class StatusReporter(Protocol):
    """任务状态上报端口：阶段名加上这一轮变化的字段（值类型各异，只原样转发）。

    写成带 __call__ 的 Protocol 而不是 Callable 别名：它是必填参数，但监督代码里
    保留了一句判空，那是现有代码、本批不改；函数类型做真值判断会被静态检查
    认定为恒为真。
    """

    def __call__(self, phase: str, fields: Mapping[str, object]) -> None: ...


EventReporter: TypeAlias = Callable[[str, object], None]
"""结构化事件端口：事件名加载荷，载荷类型随事件而异。"""

LoginWaitNotifier: TypeAlias = Callable[[], None]
"""worker 进入等登录时的通知端口。"""
