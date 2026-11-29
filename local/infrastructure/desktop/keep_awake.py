# -*- coding: utf-8 -*-
"""计划在跑时向系统声明「需要保持运行」，阻止电脑因空闲自动睡眠。

SetThreadExecutionState 的声明跟着调用它的线程走，所以声明与撤销都由同一个
按需启动的守护线程串行执行；只声明系统保持运行，不要求屏幕常亮。非 Windows
或系统调用失败时不抛出，只把原因记在 last_error——防睡眠失败不能影响报名。

@author Author
"""
from __future__ import annotations

import sys
import threading

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _default_set_thread_execution_state(flags: int):
    """真实系统调用；非 Windows 直接报错，由调用方记进 last_error。"""
    if sys.platform != "win32":
        raise OSError("非 Windows 平台没有 SetThreadExecutionState")
    import ctypes

    kernel32 = ctypes.windll.kernel32
    if not kernel32.SetThreadExecutionState(ctypes.c_uint(flags)):
        raise OSError("SetThreadExecutionState 返回 0")


class KeepAwake:
    """按 reason 申请与撤销「保持运行」；同一 reason 重复申请只算一次。"""

    def __init__(self, set_state=None):
        self._set_state = set_state or _default_set_thread_execution_state
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread = None
        self._reasons = set()
        self._requests = []
        self._closed = False
        self._last_error = ""
        self._declared = False          # 只由守护线程读写：系统当前是否被声明

    @property
    def active_reasons(self) -> tuple:
        with self._lock:
            return tuple(sorted(self._reasons))

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    def acquire(self, reason: str) -> None:
        self._request(reason, True)

    def release(self, reason: str) -> None:
        self._request(reason, False)

    def close(self) -> None:
        """撤销声明并让守护线程退出；已经关闭时只等线程收尾。"""
        with self._lock:
            if not self._closed:
                self._closed = True
                self._reasons.clear()
                if self._thread is not None:
                    self._wake.set()
            thread = self._thread
        if thread is not None:
            thread.join(2.0)

    def _request(self, reason, add: bool) -> None:
        """登记请求并等守护线程处理完；关闭后申请与撤销都无事发生。"""
        done = threading.Event()
        with self._lock:
            if self._closed:
                return
            if add:
                self._reasons.add(str(reason))
            else:
                self._reasons.discard(str(reason))
            self._requests.append(done)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="keep-awake",
                                                daemon=True)
                self._thread.start()
            self._wake.set()
        done.wait(2.0)

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                requests, self._requests = self._requests, []
                closed = self._closed
                declared = bool(self._reasons)
            self._apply(declared)
            for request in requests:
                request.set()
            if closed and not declared:
                return

    def _apply(self, desired: bool) -> None:
        if desired == self._declared:
            return
        flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if desired else ES_CONTINUOUS
        try:
            self._set_state(flags)
        except Exception as exc:      # noqa: BLE001 - 声明失败只记录，不打断报名
            with self._lock:
                self._last_error = "%s: %s" % (type(exc).__name__, exc)
            return
        self._declared = desired


# 进程里唯一的实例：组合根把它注入计划服务，界面与 worker 都不直接持有
KEEP_AWAKE = KeepAwake()
