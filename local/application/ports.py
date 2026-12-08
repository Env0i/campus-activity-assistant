# -*- coding: utf-8 -*-
"""高频 application 服务共享端口 Protocol（纯类型，无运行时行为）。

只依赖标准库 typing 与 domain.common.contracts，不直接引入任何
infrastructure 或具体实现模块，供组合根注入与静态类型检查共用。

@author Env0i
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Protocol, TypedDict

from domain.common.contracts import PlanSnapshot, RelayState, ReloginResult


class LockPort(Protocol):
    """线程锁或可重入锁的最小上下文管理协议。"""

    def __enter__(self) -> Any: ...
    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any: ...


class CoordinationPort(Protocol):
    """运行期协调状态端口：关闭屏障、忙碌标志与在途进程句柄。"""

    closing: bool
    advanced_busy: bool
    checking: bool
    listing: bool
    cancelling: bool
    proc: Any
    plan_procs: dict[Any, Any]

    def is_busy_locked(self) -> bool: ...


class LogSinkPort(Protocol):
    """结构化运行日志端口。"""

    def __call__(self, event: str, **fields: Any) -> Any: ...


class EventEmitPort(Protocol):
    """前后端事件推送端口。"""

    def __call__(self, kind: str, payload: Any) -> Any: ...


class ComponentServicePort(Protocol):
    """单个高级组件下载/安装事务服务端口。"""

    def start(self) -> dict[str, Any]: ...
    def cancel(self) -> dict[str, Any]: ...
    def remove(self) -> dict[str, Any]: ...
    def snapshot(self) -> dict[str, Any]: ...


class LoginRelayPort(Protocol):
    """手机重登中继服务端口。"""

    def prepare(self, username: Any, password: Any) -> ReloginResult: ...
    def prepared(self) -> bool: ...
    def has_staged(self) -> bool: ...
    def clear_staged(self) -> None: ...
    def begin(self, *, plan_active: bool = ..., terms_ok: bool = ...,
              demo: bool = ..., worker_command: Any = ...,
              origin: str = ..., manual: bool = ...) -> ReloginResult: ...
    def cancel(self, origin: str | None = ...) -> dict[str, Any]: ...
    def state(self) -> RelayState: ...


class AutoReloginPort(Protocol):
    """自动重登后台调度器端口。"""

    def snapshot(self) -> dict[str, Any]: ...
    def request_recover(self) -> None: ...
    def reset(self) -> None: ...


class LoginRecoveryPort(Protocol):
    """重登恢复状态载体端口（跨入口共享，只活在当前进程内存）。"""

    relay_creds_source: str
    pending_save: dict[str, str] | None
    once_creds_rejected: bool
    auto_relogin_started_at: float | None
    last_check: dict[str, Any]


class PlanCoordinatorPort(Protocol):
    """报名计划协调器端口。"""

    plan_id: str

    def start(self) -> None: ...
    def snapshot(self) -> PlanSnapshot: ...
    def published_status(self) -> str: ...
    def add_tasks(self, specs: Iterable[Any]) -> bool: ...


class ActivityListPort(Protocol):
    """活动列表缓存端口。"""

    activities: dict[str, dict[str, Any]]


class PlanAdmissionPorts(TypedDict):
    """计划准入端口表（build_plan_manager 提供）。"""

    terms_gate: Callable[..., dict[str, Any] | None]
    start_inner: Callable[..., dict[str, Any]]
    demo: Callable[[], bool]
    clock_ready: Callable[[], bool]
    clock_now: Callable[[], Any]
    worker_problem: Callable[[], str]
    worker_problem_text: Callable[[str], str]
    classify: Callable[[str, str, float], str]
    validate: Callable[..., dict[str, Any]]
    task_spec: Callable[..., Any]
    coordinator: Callable[..., Any]
    run_task: Callable[..., Any]
    spawn_failure: type[BaseException]
    closing_error: type[BaseException]
    confirm_signed: Callable[[str, Any], Any]
    emit: Callable[[str, Any], None]
    keep_awake: Callable[[], Any]
    reserved_rows: Callable[..., list[dict[str, Any]]]
    notify_done: Callable[[Any], Any]


class ReloginEntryPorts(TypedDict):
    """重登入口端口表（build_relogin_entry 提供）。"""

    terms_gate: Callable[[], dict[str, Any] | None]
    emit: EventEmitPort
    log_event: LogSinkPort
    # 中继对象的方法形状见 LoginRelayPort；本服务的公开返回仍按 dict 声明，这里先不收紧
    relay: Callable[[], Any]
    monitor: Callable[[], AutoReloginPort]
    plan: Callable[[], PlanCoordinatorPort | None]
    demo: Callable[[], bool]
    load_prefs: Callable[[], Any]
    ocr_ready: Callable[[Any], bool]
    has_credentials: Callable[[], bool]
    load_credentials: Callable[[], dict[str, Any]]
    save_credentials: Callable[[str, str], object]
    clear_credentials: Callable[[], object]
    credentials_bad: Callable[[], bool]
    store_available: Callable[[], bool]
    worker_command: Callable[[str], Any]
    clock_now: Callable[[], float]
    epoch_of: Callable[[dict[str, Any]], float | None]
    clock_bounds: Callable[[], tuple[float, float]]
    session_token: Callable[[], str]
    save_anchor: Callable[[str, float, float], object]
    note_origin: Callable[[str], object]
    refresh_check: Callable[[], object]
    wait_s: Callable[[], float]
    manual_after: Callable[[], int]
