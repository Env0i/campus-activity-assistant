# -*- coding: utf-8 -*-
"""界面进程里的二课成绩查询：单飞、前置拒绝与 worker 结果解析。

结果只在内存里返回给桥接层：不写运行记录、不发事件、不落盘（决策 020）。
学号不在这一层出现——worker 从本机登录态自己取；这里只把学期参数和一所学校的
只读查询连起来。

@author Env0i
"""
from __future__ import annotations

import json
import threading

from domain.common.errors import ERR_BUSY, ERR_CLOSING


class ScoreService:
    def __init__(self, ports):
        self._ports = ports
        self._lock = threading.Lock()
        self._querying = False

    def query(self, term=""):
        """查一次本人二课成绩；同一时刻只许一个查询。"""
        gate = self._ports["terms_gate"]()
        if gate is not None:
            return dict(gate)
        if self._ports["demo"]():
            return self._ports["demo_score"]()
        with self._lock:
            if self._querying:
                return {"ok": False, "error": ERR_BUSY, "text": "正在查询，等这次查完"}
            if self._ports["closing"]():
                return {"ok": False, "error": ERR_CLOSING, "text": "程序正在关闭，先不查"}
            if self._ports["cancelling"]():
                return {"ok": False, "error": ERR_BUSY, "text": "正在取消报名，等它结束再查"}
            if self._ports["plan_soon"]():
                return {"ok": False, "error": "plan_soon",
                        "text": "快开抢了，先不查；等这一批报完再查"}
            self._querying = True
        try:
            result = self._run(term)
        finally:
            with self._lock:
                self._querying = False
        return result

    def _run(self, term):
        """起 worker 并把那一行 JSON 原样返回；失败换成人话。"""
        problem = self._ports["worker_problem"]()
        if problem:
            self._ports["diagnose_problem"](problem)
            return {"ok": False, "error": problem,
                    "text": self._ports["problem_text"](problem)}
        args = ["score", "--json"]
        if str(term or "").strip():
            args += ["--term", str(term).strip()]
        try:
            res = self._ports["run_worker"](args)
        except self._ports["closing_error"]:
            return {"ok": False, "error": ERR_CLOSING, "text": "程序正在关闭，先不查"}
        except OSError as exc:
            code = self._ports["component_error"](exc)
            self._ports["emit"]("log", "[X] 组件诊断 %s：%s: %s" % (code, type(exc).__name__, exc))
            return {"ok": False, "error": code,
                    "text": self._ports["problem_text"](code)}
        result = _parse_output(res)
        if result.get("ok"):
            result["queried_at"] = self._ports["clock_text"]()
        return result


def _parse_output(res):
    """worker stdout 的最后一行 JSON 就是协议；解析不了也给人话。"""
    stdout = str((res or {}).get("stdout") or "")
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except ValueError:
            break
        if isinstance(data, dict) and "ok" in data:
            return data
        break
    return {"ok": False, "error": "worker", "text": "成绩查询没有返回可用的结果，稍后再试"}
