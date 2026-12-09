"""运行日志出口：把界面进程的关键动作拼成一行事件写进 grab.log（从 Api._log_event 搬出）。

行格式与 worker 同源（domain.worker.log_events），字段先过黑名单（不带账号、密码、验证码）。
时间戳优先用学校时间，取不到就退回本机时间；落盘、跨进程文件锁与写失败的兜底都在注入的
append_line 端口里，这里不碰文件、不持锁。演示模式完全离线，不写。

@author Env0i
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypedDict

from domain.worker import log_events


class EventLogPorts(TypedDict):
    demo: Callable[[], bool]
    school_time: Callable[[], str]
    local_time: Callable[[], str]
    append_line: Callable[[str], object]


class EventLog:
    def __init__(self, ports: EventLogPorts) -> None:
        self._ports = ports

    def write(self, event: str, level: str = "INFO", **fields: Any) -> None:
        ports = self._ports
        if ports["demo"]():
            return
        try:
            stamp = ports["school_time"]()
        except Exception:
            stamp = ports["local_time"]()
        line = "%s %s" % (stamp, log_events.format_event_line(
            event, "auto_relogin", level=level, fields=fields))
        ports["append_line"](line)
