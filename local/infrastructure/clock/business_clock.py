#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立业务时钟：标准北京时间锚点 + 不受系统墙钟修改影响的经过时长。

设计要点（决策 012）：
- 业务当前时刻 = 网络授时锚点(epoch) + 应用内经过时长(elapsed) - 锚点时刻的 tick，
  系统 time.time 只用于诊断偏移，不参与该关系、有效期或授时日期选择。
- 公共 NTP 源（UDP 123）：ntp.aliyun.com / ntp1.aliyun.com / time.cloudflare.com；
  一轮三源共享 5 秒期限，每源至多一次请求；DNS/接收在有界后台槽位，调用方到期即返回。
- 样本校验：长度/版本/服务器模式/originate nonce/来源/LI/stratum/收发时间/处理耗时/era；
  至少两个源在同一 tick 上一致（差 ≤ 双方误差和 + 0.25s）才形成唯一簇，取最小 RTT。
- 不确定度含 RTT 半程、服务器根延迟/分散、计时分辨率与簇内差异；≤0.5s 才进 ready。
- 300 秒后台重校；未重校按 holdover 推进并计 100ppm 保守漂移；>900 秒或超阈值 → unavailable。
  任何失败都有原因，绝不回退系统墙钟。
- 快照：每实例独立临时目录原子写（不含凭证），worker 经 CAMPUS_CLOCK_SNAPSHOT/
  CAMPUS_CLOCK_OWNER 读取；同实例跨进程允许，不允许跨主程序会话复活。
- Windows 经过时长用 Win32 GetTickCount64（跨进程同源、含睡眠）；其他平台注入
  time.monotonic 兜底，禁止把进程 CPU 时间当经过时长。

@author Env0i
"""
from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
import uuid

if not __package__:  # pragma: no cover - 直接以脚本模式跑 --probe 时按包导入同级模块
    _local_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _local_root not in sys.path:
        sys.path.insert(0, _local_root)
    import infrastructure.clock  # noqa: F401
    __package__ = "infrastructure.clock"

from .clock_client import (
    HOLDOVER_DRIFT_PPM, READY_UNCERTAINTY_S, ClockClient, ClockUnavailable,
    _elapsed_tick as _elapsed_tick,
)
from .sntp_packet import (
    ERA_CANDIDATES, ERA_MAX_YEAR, ERA_MIN_YEAR,
    FAILURE_BAD_PACKET, FAILURE_DNS, FAILURE_PEER, FAILURE_REASONS,
    FAILURE_TIMEOUT, FAILURE_TRANSPORT, MAX_ROOT_DELAY_S, NTP_UNIX_DELTA,
    SNTP_PORT, SNTPPacketError,
    _beijing_year_candidates as _beijing_year_candidates,
    _new_nonce as _new_nonce,
    _ntp_timestamp as _ntp_timestamp,
    build_client_packet, classify_failure, parse_server_packet,
)
from .source_slots import FAILURE_COOLDOWN_S, MANUAL_DEBOUNCE_S, RETRY_DELAYS_S, RETRY_MAX_DELAY_S
from .source_slots import _SourceSlot, retry_delay_s, retry_gate_open, sync_gate, sync_outcome

__all__ = [
    "ClockUnavailable", "BusinessClock", "ClockClient", "SNTPPacketError",
    "SNTP_PORT", "NTP_UNIX_DELTA", "ERA_CANDIDATES", "ERA_MIN_YEAR", "ERA_MAX_YEAR",
    "MAX_ROOT_DELAY_S", "CLUSTER_TOLERANCE_S", "READY_UNCERTAINTY_S",
    "HOLDOVER_DRIFT_PPM", "TICK_RESOLUTION_S", "RETRY_DELAYS_S", "RETRY_MAX_DELAY_S",
    "FAILURE_COOLDOWN_S", "MANUAL_DEBOUNCE_S",
    "FAILURE_TIMEOUT", "FAILURE_DNS", "FAILURE_BAD_PACKET", "FAILURE_PEER",
    "FAILURE_TRANSPORT", "FAILURE_REASONS",
    "retry_delay_s", "classify_failure", "build_client_packet", "parse_server_packet",
]

CLUSTER_TOLERANCE_S = 0.25           # 簇内允许差异 = 双方误差和 + 0.25
# GetTickCount64 文档说明分辨率通常 10–16ms（默认计时器周期 15.625ms）。
# 固定 1ms 会低报误差；取一个完整周期覆盖「发包」「收包」两次取样。
TICK_RESOLUTION_S = 0.015625

def _default_owner_id() -> str:
    return uuid.uuid4().hex[:16]


def _call_elapsed_tick() -> float:
    """调用时解析 _elapsed_tick，保留测试对 business_clock._elapsed_tick 的打桩生效。"""
    return float(_elapsed_tick())


def _maximal_consistent_groups(aligned: list) -> list[frozenset[int]]:
    """找出所有两两一致（成员 >= 2）的极大时间样本组。"""
    size = len(aligned)
    consistent = [[False] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1, size):
            ok = abs(aligned[i]["epoch_at"] - aligned[j]["epoch_at"]) <= \
                aligned[i]["err"] + aligned[j]["err"] + CLUSTER_TOLERANCE_S
            consistent[i][j] = consistent[j][i] = ok
    groups = []
    for mask in range(1, 1 << size):
        members = [k for k in range(size) if mask & (1 << k)]
        if len(members) < 2:
            continue
        if all(consistent[a][b] for idx, a in enumerate(members)
               for b in members[idx + 1:]):
            groups.append(frozenset(members))
    return [group for group in groups
            if not any(group < other for other in groups)]


def _select_cluster_candidate(results: list) -> tuple[dict | None, float | None, str]:
    """对齐本轮样本到同一时刻并挑出唯一最高支持度簇；无唯一解时返回失败原因。"""
    if not results:
        return None, None, "本轮没有可用的时间源响应"
    ref_tick = max(item["tick"] for item in results)
    # 把各样本推进到同一比较时刻，消除收包先后差
    aligned = [dict(item, epoch_at=item["epoch"] + (ref_tick - item["tick"]))
               for item in results]
    candidates = []
    for group in _maximal_consistent_groups(aligned):
        members = sorted(group)
        best = min((aligned[k] for k in members), key=lambda x: x["rtt"])
        spread = max(abs(aligned[k]["epoch_at"] - best["epoch_at"]) for k in members)
        uncertainty = best["err"] + spread
        if uncertainty > READY_UNCERTAINTY_S:
            continue
        candidates.append({"sample": best, "support": len(members),
                           "uncertainty": uncertainty})
    if not candidates:
        return None, ref_tick, "未能形成一致时间簇"
    top = max(c["support"] for c in candidates)
    highest = [c for c in candidates if c["support"] == top]
    if len(highest) > 1:
        # 两个同等支持数、成员不同的极大组（如 A-B 与 B-C 各自成立但 A-C 矛盾）：
        # 没有唯一答案，不能按枚举顺序任选第一个。
        return None, ref_tick, "存在互相矛盾且支持数相同的时间组"
    return min(highest, key=lambda c: c["sample"]["rtt"]), ref_tick, ""


class BusinessClock:
    """应用时钟：sync 后 ready，断网/分歧进入 holdover 或 unavailable，绝不回退墙钟。"""

    def __init__(self, *, sources=None, tick_fn=None, transport=None,
                 snapshot_dir=None, owner_id=None, sync_timeout_s: float = 5.0,
                 resync_interval_s: float = 300.0, holdover_max_s: float = 900.0,
                 per_source_cooldown_s: float = 64.0,
                 failure_cooldown_s: float | None = None,
                 manual_debounce_s: float = MANUAL_DEBOUNCE_S,
                 background: bool = False) -> None:
        self._sources = list(sources or ("ntp.aliyun.com", "ntp1.aliyun.com",
                                         "time.cloudflare.com"))
        self._tick = tick_fn or _call_elapsed_tick
        self._transport = transport          # 测试注入；生产为 _udp_transport 闭包
        self._sync_timeout_s = float(sync_timeout_s)
        self._resync_interval_s = float(resync_interval_s)
        self._holdover_max_s = float(holdover_max_s)
        self._cooldown_s = float(per_source_cooldown_s)
        self._fail_cooldown_s = (min(FAILURE_COOLDOWN_S, self._cooldown_s)
                                 if failure_cooldown_s is None else float(failure_cooldown_s))
        self._manual_debounce_s = float(manual_debounce_s)
        self._last_manual_tick = -1e18
        self._owner_id = owner_id or _default_owner_id()
        # RLock：_publish_snapshot 持锁调用 snapshot() 这类内部读取需要可重入
        self._lock = threading.RLock()
        # 同步单飞锁：同一实例同一时刻只跑一轮采样；并发的第二次调用只回报现状
        self._sync_lock = threading.Lock()
        # 快照发布锁：唯一临时文件 + os.replace 必须串行，关闭后不再有新写
        self._snapshot_lock = threading.Lock()
        self._round_seq = 0                  # 本轮采样序号（只增）
        self._published_round = 0            # 已发布过的最新采样序号
        self._anchor_epoch = None            # 收到响应那刻的 UTC 估计
        self._anchor_tick = None             # 同一时刻的经过 tick
        self._anchor_uncertainty = None
        self._anchor_source = None
        self._generation = 0
        self._state = "unavailable"          # syncing/ready/holdover/unavailable
        self._reason = "尚未校时"
        self._last_sync_tick = None
        self._closed = False
        self._slots = {s: _SourceSlot(s) for s in self._sources}
        self._wakeup = threading.Event()
        if snapshot_dir is None:
            base = os.environ.get("TEMP") or tempfile.gettempdir()
            snapshot_dir = os.path.join(base, "campus-clock-%s" % self._owner_id)
        self._snapshot_dir = str(snapshot_dir)
        os.makedirs(self._snapshot_dir, exist_ok=True)
        self._sync_status = "pending"        # 首轮未开始不等于校准失败
        # 失败退避只在后台循环生效；手动只越过失败冷却，强制重校只越过退避。
        self._retry_attempt = 0              # 连续失败轮数，成功后清零
        self._retry_at_tick = None           # 下一次自动重试的最早 tick
        self._force_resync = False           # request_resync 置位，允许越过退避闸门
        self._last_failure_source = ""       # 最近一轮失败的来源名（不是地址）
        self._last_failure_reason = ""       # 白名单原因，见 FAILURE_REASONS
        self._source_errors = {}             # 本轮各源的失败原因（每轮开头清空）
        if background:
            self._bg = threading.Thread(target=self._background_loop,
                                        name="business-clock", daemon=True)
            self._bg.start()
        else:
            self._bg = None

    # ---- 经过时长 ----
    def elapsed_s(self) -> float:
        """应用内经过时长（秒）：睡眠期间继续累计，系统回拨不影响。"""
        return self._tick()

    # ---- 状态与读取 ----
    def _effective_state_locked(self) -> tuple[str, float, str]:
        """按年龄推算当前状态与有效不确定度（ready/holdover 都可读）。"""
        if self._anchor_epoch is None:
            return "unavailable", 0.0, self._reason
        age = self.elapsed_s() - self._anchor_tick
        if age < 0:
            age = 0.0
        if age > self._holdover_max_s:
            return "unavailable", 0.0, "锚点超过 %g 秒未重校" % self._holdover_max_s
        drift = HOLDOVER_DRIFT_PPM * 1e-6 * age
        uncertainty = self._anchor_uncertainty + drift
        if uncertainty > READY_UNCERTAINTY_S:
            return "unavailable", 0.0, "不确定度漂移超过 %g 秒" % READY_UNCERTAINTY_S
        if age > self._resync_interval_s:
            return "holdover", uncertainty, "沿用上次校时（%d 秒未重校）" % int(age)
        return "ready", uncertainty, "北京时间已同步"

    def state(self) -> str:
        with self._lock:
            return self._effective_state_locked()[0]

    def now(self) -> float:
        """业务 UTC epoch 秒。不可信时抛 ClockUnavailable，绝不返回系统时间。"""
        with self._lock:
            state, _, reason = self._effective_state_locked()
            if state == "unavailable":
                raise ClockUnavailable(reason)
            return self._anchor_epoch + (self.elapsed_s() - self._anchor_tick)

    def bounds(self) -> tuple[float, float]:
        """业务时刻区间：(下界, 上界)，含测量误差、簇内差异与 holdover 漂移。"""
        with self._lock:
            state, uncertainty, reason = self._effective_state_locked()
            if state == "unavailable":
                raise ClockUnavailable(reason)
            now = self._anchor_epoch + (self.elapsed_s() - self._anchor_tick)
            return now - uncertainty, now + uncertainty

    def snapshot(self) -> dict:
        """无凭证时钟快照（schema=1）。字段固定，供 worker 跨进程读取。"""
        with self._lock:
            state, uncertainty, reason = self._effective_state_locked()
            return {"schema": 1, "owner_id": self._owner_id,
                    "generation": self._generation, "state": state,
                    "epoch_s": self._anchor_epoch, "tick_s": self._anchor_tick,
                    "sampled_tick_s": self._tick(),
                    "uncertainty_s": uncertainty, "source": self._anchor_source,
                    "age_s": (self.elapsed_s() - self._anchor_tick)
                             if self._anchor_tick is not None else None,
                    "reason": reason, "sync_status": self._sync_status,
                    "sync_round": self._round_seq,
                    "retry_attempt": self._retry_attempt,
                    "retry_in_s": (max(0.0, self._retry_at_tick - self.elapsed_s())
                                   if self._retry_at_tick is not None else 0.0),
                    "last_failure_source": self._last_failure_source,
                    "last_failure_reason": self._last_failure_reason}

    @property
    def owner_id(self) -> str:
        return self._owner_id

    @property
    def generation(self) -> int:
        with self._lock:
            return self._generation

    @property
    def reason(self) -> str:
        with self._lock:
            return self._effective_state_locked()[2]

    # ---- 同步 ----
    def _publish_locked(self, epoch_at_recv: float, tick_at_recv: float,
                        uncertainty: float, source: str) -> None:
        self._anchor_epoch = epoch_at_recv
        self._anchor_tick = tick_at_recv
        self._anchor_uncertainty = uncertainty
        self._anchor_source = source
        self._generation += 1
        self._state = "ready"
        self._reason = "北京时间已同步"
        self._last_sync_tick = tick_at_recv

    def _sync_gate_locked(self, now_tick: float, *, manual: bool) -> tuple:
        return sync_gate(self._slots.values(), now_tick, self._cooldown_s,
                         self._fail_cooldown_s, self._sync_timeout_s, manual=manual,
                         last_manual_tick=self._last_manual_tick,
                         manual_debounce_s=self._manual_debounce_s)

    def manual_sync_skip(self) -> dict | None:
        """手动预检：在途返回 busy，成功冷却返回 cooldown，连点返回 debounce。"""
        with self._lock:
            return self._sync_gate_locked(self.elapsed_s(), manual=True)[0]

    def sync_manual(self, timeout_s: float | None = None) -> str:
        """用户手动触发的校准：可越过失败冷却，保留成功冷却与 5 秒防连点。"""
        return self.sync(timeout_s=timeout_s, manual=True)

    def _begin_sync_locked(self, *, manual: bool) -> tuple[bool, int, list, float]:
        with self._lock:
            if self._closed:
                raise ClockUnavailable("时钟已关闭")
            attempt_tick = self._tick()
            skip, eligible, empty_delay = self._sync_gate_locked(attempt_tick, manual=manual)
            if skip is not None:
                if not manual:
                    self._retry_at_tick = attempt_tick + empty_delay
                return False, self._generation, [], attempt_tick
            if manual:
                self._last_manual_tick = attempt_tick
            prev_gen = self._generation
            self._sync_status = "syncing"
            return True, prev_gen, eligible, attempt_tick

    def sync(self, timeout_s: float | None = None, *, manual: bool = False) -> str:
        """一轮有界同步：三源各至多一次请求，共享期限；返回结束时的状态。

        单飞：已有其它轮在跑时不再叠加第二轮，直接回报当前有效状态——
        手动重校与后台重校并发不会产生两批互相覆盖的样本。
        期限按真实单调钟记账（join/收尾）；业务 tick 只承担经过时长，不承担墙钟。
        不形成唯一一致簇或超时 → 保持/进入 holdover 或 unavailable，不回退墙钟。"""
        if not self._sync_lock.acquire(blocking=False):
            return self.state()
        ran = False
        try:
            ran, prev_gen, eligible, attempt_tick = self._begin_sync_locked(manual=manual)
            if not ran:
                return self.state()
            return self._sync_round(timeout_s, eligible=eligible, attempt_tick=attempt_tick)
        finally:
            try:
                if ran:
                    # 即使传输失败或关闭抛错，界面也能区分正在尝试与已经失败。
                    with self._lock:
                        succeeded = self._generation > prev_gen
                        self._sync_status = "succeeded" if succeeded else "failed"
                        self._note_sync_outcome_locked(succeeded)
                    self._publish_snapshot()
            finally:
                self._sync_lock.release()

    def _note_source_error(self, source: str, reason: str) -> None:
        """记下单源失败原因；只留本轮第一条，避免三源抖动互相覆盖。"""
        if reason not in FAILURE_REASONS:
            reason = FAILURE_TRANSPORT
        with self._lock:
            self._source_errors.setdefault(source, reason)

    def _note_sync_outcome_locked(self, succeeded: bool) -> None:
        """按本轮结果排下一次自动重试：取退避与最早可问源剩余冷却的较大值。"""
        outcome = sync_outcome(
            self._slots.values(), self.elapsed_s(), self._cooldown_s,
            self._fail_cooldown_s, self._sync_timeout_s, succeeded=succeeded,
            retry_attempt=self._retry_attempt, source_errors=self._source_errors)
        self._retry_attempt = outcome.retry_attempt
        self._retry_at_tick = outcome.retry_at_tick
        self._last_failure_source = outcome.last_failure_source
        self._last_failure_reason = outcome.last_failure_reason

    def _sync_round(self, timeout_s: float | None = None, *,
                    eligible: list | None = None, attempt_tick: float | None = None) -> str:
        real_deadline = time.monotonic() + float(timeout_s or self._sync_timeout_s)
        with self._lock:
            if self._closed:
                raise ClockUnavailable("时钟已关闭")
            self._round_seq += 1
            round_id = self._round_seq
            if self._anchor_epoch is None:
                self._reason = "正在获取北京时间"
            self._source_errors = {}         # 每轮重新收集，不继承上一轮原因
        tick_now = self._tick() if attempt_tick is None else attempt_tick
        # 只用于每源冷却记账，不参与 RTT
        slots = list(eligible) if eligible is not None else list(self._slots.values())
        results = []
        threads = []
        for slot in slots:
            with slot.lock:
                if slot.inflight:
                    continue
                slot.inflight = True
                slot.last_attempt_tick = tick_now
                slot.last_outcome = "fail"
            thread = threading.Thread(
                target=self._one_source, name="clock-%s" % slot.source,
                args=(slot, real_deadline, round_id, results), daemon=True)
            threads.append(thread)
            thread.start()
        for thread in threads:
            remaining = real_deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(remaining)
        self._accept_cluster(results, round_id)
        # sync() 的 finally 在标记本轮完成后统一发布，避免文件仍写着 syncing。
        with self._lock:
            return self._effective_state_locked()[0]

    def _one_source(self, slot: _SourceSlot, real_deadline: float,
                    round_id: int, results: list) -> None:
        """单源槽位：真实传输走已连接 UDP（DNS 在本线程内），测试注入 transport。
        实际发包/收包 tick 由传输层返回：DNS 耗时不算 RTT，也不共用别源的发送时刻。
        迟到返回/关闭后：results 只在本次 sync 代次内被消费，天然丢弃。"""
        try:
            transport = self._transport or self._udp_transport
            remaining = real_deadline - time.monotonic()
            if remaining <= 0:
                return
            packet, nonce = build_client_packet()
            call_tick = self._tick()      # 旧式二元素传输的发包时刻兜底
            out = transport(slot.source, bytes(packet), remaining)
            data, send_tick, recv_tick, peer_ok = self._timing_of(out, call_tick)
            if not peer_ok:
                self._note_source_error(slot.source, FAILURE_PEER)
                return          # 来源不是已解析的 endpoint：不当作本轮样本
            if self._closed or time.monotonic() > real_deadline:
                return          # 迟到的响应：不得进入本轮样本，更不得覆盖新代次
            parsed = parse_server_packet(data, nonce, slot.source)
            rtt = recv_tick - send_tick
            if rtt < 0:
                return
            if parsed["root_delay"] > MAX_ROOT_DELAY_S:
                return                      # 根延迟过大：不作样本
            server_delta = parsed["server_xmit"] - parsed["server_recv"]
            if server_delta > rtt + 0.05:
                return                      # 服务器处理耗时超过本地 RTT 界
            # 网络往返 = 本地 RTT - 服务器处理耗时（RFC 5905 §8）。
            # 处理耗时已经包含在 server_xmit 里，只再加网络半程；
            # 计时分辨率可能让网络时长出现 -50ms 内的负值：夹到 0（不早于
            # server_xmit）保守处理，但不因此缩小 rtt/2 的误差界。
            network_round_trip = rtt - server_delta
            network_half = max(0.0, network_round_trip / 2.0)
            epoch_at_recv = parsed["server_xmit"] + network_half
            err = rtt / 2.0 + parsed["root_delay"] / 2.0 + parsed["dispersion"] \
                + TICK_RESOLUTION_S
            slot.mark_outcome(True)
            results.append({"source": slot.source, "epoch": epoch_at_recv,
                            "tick": recv_tick, "rtt": rtt, "err": err,
                            "round": round_id})
        except Exception as exc:
            # 单源失败只少一个候选；原因不外泄为登录失效或回退墙钟
            self._note_source_error(slot.source, classify_failure(exc))
            import traceback
            if os.environ.get("CAMPUS_CLOCK_DEBUG"):
                traceback.print_exc()
            return
        finally:
            with slot.lock:
                slot.inflight = False

    def _timing_of(self, out, call_tick: float) -> tuple:
        """从传输层结果取实际发/收 tick 与来源校验结论。

        生产传输返回 (data, send_tick, recv_tick, peer_ok)：DNS 之后的真实时刻，
        peer_ok=False 表示响应不是来自已解析的 endpoint；
        旧式二元素结果 (data, recv_tick) 用调用前 tick 兜底，只服务注入式装置。
        """
        if not isinstance(out, (tuple, list)) or len(out) < 2:
            raise OSError("时钟传输结果格式不对")
        if len(out) >= 4:
            return out[0], float(out[1]), float(out[2]), bool(out[3])
        return out[0], float(call_tick), float(out[1]), True

    def _udp_transport(self, source: str, packet: bytes, timeout_s: float):
        """真实传输：DNS 结束后才取发包 tick，并显式核对响应来源。

        返回 (data, send_tick, recv_tick, peer_ok)；DNS 阻塞由本线程承载，
        close() 不 join 该线程，所以永久 DNS 也不会拖住关闭。
        """
        infos = socket.getaddrinfo(source, SNTP_PORT, family=socket.AF_INET,
                                   type=socket.SOCK_DGRAM)
        if not infos:
            raise OSError("解析不到时间服务地址")
        family, socktype, proto, _canon, sockaddr = infos[0]
        with socket.socket(family, socktype, proto) as sock:
            sock.settimeout(max(0.2, timeout_s))
            send_tick = self._tick()        # DNS 已完成，这里才是真实发包时刻
            sock.sendto(packet, sockaddr)
            data, peer = sock.recvfrom(1024)
            recv_tick = self._tick()
        return data, send_tick, recv_tick, peer == sockaddr

    def _accept_cluster(self, results: list, round_id: int) -> bool:
        """枚举两两一致的子集，仅比较极大组；同支持数的矛盾组一律拒绝。"""
        best, ref_tick, reason = _select_cluster_candidate(results)
        if best is None:
            with self._lock:
                if self._anchor_epoch is None:
                    self._reason = reason
            return False
        with self._lock:
            if self._closed:
                return False
            if round_id < self._published_round:
                return False        # 新轮已发布：旧轮结果永不再写
            # 对齐后的 epoch 对应 ref_tick，不是样本自己的收包 tick：
            # 两者混用会把「对齐推进的时长」再加一次。
            self._publish_locked(best["sample"]["epoch_at"], ref_tick,
                                 best["uncertainty"],
                                 "NTP:%s+%d源" % (best["sample"]["source"],
                                                  best["support"]))
        return True

    # ---- 快照与后台 ----
    def _snapshot_path(self) -> str:
        return os.path.join(self._snapshot_dir, "campus-clock-%s.json" % self._owner_id)

    def _publish_snapshot(self, round_id: int | None = None) -> None:
        """原子写不含凭证的快照；唯一临时文件 + 发布锁，关闭后不得再写。

        旧轮（round_id 小于已发布轮次）不得覆盖新结果——不能只靠事后加代次
        把旧采样伪装成新采样。临时文件带 pid+随机串，避免两个写者互相踩。
        """
        with self._snapshot_lock:
            with self._lock:
                if self._closed:
                    return
                if round_id is not None and round_id < self._published_round:
                    return
                snap = self.snapshot()
                path = self._snapshot_path()
                if round_id is not None:
                    self._published_round = max(self._published_round, round_id)
            tmp = "%s.tmp-%d-%s" % (path, os.getpid(), uuid.uuid4().hex[:8])
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(snap, fh, ensure_ascii=False)
                os.replace(tmp, path)
            except OSError:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def request_resync(self) -> None:
        """有未来任务时提前 20 秒请求一次后台重校；尊重每源冷却。"""
        with self._lock:
            self._force_resync = True     # 任务触发的重校只越过退避，不越过冷却
        self._wakeup.set()

    def _retry_gate_open(self, now_tick: float, forced: bool) -> bool:
        """后台循环用：没到退避点且没有被强制重校时，不发起新一轮。"""
        return retry_gate_open(now_tick, self._retry_at_tick, forced)

    def _background_loop(self) -> None:
        # 启动即先同步一次：不能让界面在 300 秒内一直「正在获取北京时间」
        try:
            self.sync()
        except Exception:
            pass
        while True:
            with self._lock:
                wait = self._resync_interval_s
                if self._retry_at_tick is not None:
                    remain = self._retry_at_tick - self.elapsed_s()
                    wait = max(0.0, min(wait, remain))
            self._wakeup.wait(timeout=wait)
            self._wakeup.clear()
            if self._closed:
                return
            with self._lock:
                forced = self._force_resync
                self._force_resync = False
                now_tick = self.elapsed_s()
                open_now = self._retry_gate_open(now_tick, forced)
            if not open_now:
                continue      # 还没到退避点：被别的唤醒提前排出也不打乱节奏
            try:
                self.sync()
            except Exception:
                pass
            with self._lock:
                if self._closed:
                    return

    def close(self) -> None:
        """停止后台重校；不等永久阻塞的 DNS，关闭后不再写快照。

        先置关闭标记，再等一次发布锁：正在写的快照会写完，之后不会再有新写；
        最后只清理本实例自己留下的临时文件（不删除快照本身，worker 可能仍在读）。
        """
        with self._lock:
            self._closed = True
        self._wakeup.set()
        with self._snapshot_lock:
            pass
        self._cleanup_temps()

    def _cleanup_temps(self) -> None:
        """只清理本实例（owner_id 命名）创建的临时文件；目录与他人文件不动。"""
        prefix = os.path.basename(self._snapshot_path()) + ".tmp-"
        try:
            names = os.listdir(self._snapshot_dir)
        except OSError:
            return
        for name in names:
            if name.startswith(prefix):
                try:
                    os.remove(os.path.join(self._snapshot_dir, name))
                except OSError:
                    pass


def _probe_json() -> int:
    """--probe --json：只探公共 NTP 并退出；不加载 runtime_paths、不碰凭证。"""
    clock = BusinessClock(background=False)
    started = time.monotonic()
    try:
        state = clock.sync()
    except Exception as exc:
        state = "unavailable"
        clock._reason = "探针异常：%s" % exc
    result = {"ok": state == "ready", "state": state,
              "owner_id": clock.owner_id, "generation": clock.generation,
              "reason": clock.reason, "elapsed_probe_s":
              round(time.monotonic() - started, 3)}
    try:
        result["epoch_s"] = clock.now()
        lower, upper = clock.bounds()
        result["bounds"] = [lower, upper]
        result["uncertainty_s"] = round(upper - lower, 3) / 2
        result["os_offset_s"] = round(clock.now() - time.time(), 3)  # 仅诊断
    except ClockUnavailable:
        pass
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


def _main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--probe" in argv:
        return _probe_json()
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(_main())
