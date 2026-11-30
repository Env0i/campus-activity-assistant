# -*- coding: utf-8 -*-
"""worker 成绩命令：学期、成绩单、加减分明细与我的活动得分，stdout 只有一行 JSON。

查询顺序固定（决策 020）：学期列表 → 选学期 → 成绩单 → 加减分明细 → 我的活动
（先按 rdzt=0 取待认定的 id 集合，再按 rdzt=None 取全部）。学号依次取本机登录态、
本机保存的账号（学校登录账号就是学号）与 /auth/info 的 data.xh，只交给成绩单请求：
不写日志、不进输出；姓名与班级在 infrastructure 的映射里已经丢掉。
学校查询、登录探测、输出改道与日志全部由调用方注入，本模块不 import grab 或
infrastructure，也不读业务时钟。

@author Env0i
"""
from __future__ import annotations

import json
import sys
import time

from domain.score import score_rules


def add_score_parser(subparsers, handler):
    """score 子命令：stdout 恒只输出一行 JSON，给图形界面调用。"""
    parser = subparsers.add_parser(
        "score", help="查询本人二课成绩与活动得分（stdout 只有一行 JSON）")
    parser.add_argument("--json", action="store_true", required=True,
                        help="输出 JSON（本子命令恒只输出一行 JSON，给图形界面调用）")
    parser.add_argument("--term", default="",
                        help="学期，形如「2026-2027 第一学期」，默认学校当前学期")
    parser.set_defaults(func=handler)


def run_score(args, *, queries, check_token, load_session, saved_account, post, log,
              stdout_to_stderr):
    """跑完整个查询再打印那一行 JSON；成功返回 0，失败返回 2。"""
    started = time.perf_counter()
    result = _query(args, queries=queries, check_token=check_token,
                    load_session=load_session, saved_account=saved_account, post=post,
                    log=log, stdout_to_stderr=stdout_to_stderr)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    print("[score] %.2fs" % (time.perf_counter() - started), file=sys.stderr, flush=True)
    return 0 if result.get("ok") else 2


def _query(args, *, queries, check_token, load_session, saved_account, post, log,
           stdout_to_stderr):
    """登录 → 学号（登录态 → 本机账号 → auth/info）→ 四个只读查询；异常只留类型名。"""
    with stdout_to_stderr(True):
        try:
            ok, detail = check_token()
        except Exception as exc:  # noqa: BLE001 - 探测本身连不上学校
            log("[score] 成绩查询失败：%s" % type(exc).__name__)
            return {"ok": False, "error": "network",
                    "text": "连不上学校，稍后再试；登录态也可能已失效。"}
        if not ok:
            log("[score] 成绩查询失败：login")
            return {"ok": False, "error": "login", "text": _login_text(detail)}
        session = load_session() or {}
        xh = str(session.get("student_no") or "").strip()
        if not xh:
            xh = _saved_student_no(saved_account, log)
        probe_error = None
        if not xh:
            try:
                xh = str(queries.fetch_student_no(post) or "").strip()
            except Exception as exc:  # noqa: BLE001 - 兜底探测连不上学校
                probe_error = exc
                log("[score] 取学号失败：%s" % type(exc).__name__)
        if not xh:
            if probe_error is not None:
                return {"ok": False, "error": "network",
                        "text": "连不上学校，稍后再试；登录态也可能已失效。"}
            log("[score] 成绩查询失败：login（本机登录态里没有学号）")
            return {"ok": False, "error": "login",
                    "text": "本机登录态里没有学号，先在顶栏重新登录，再点「重新查询」。"}
        try:
            return _collect(args, queries, post, xh, log)
        except Exception as exc:  # noqa: BLE001 - 网络/解析异常都只报类型名
            log("[score] 成绩查询失败：%s" % type(exc).__name__)
            return {"ok": False, "error": "network",
                    "text": "连不上学校，稍后再试；登录态也可能已失效。"}


def _saved_student_no(saved_account, log):
    """本机保存的账号就是学校登录用的学号；读不出来当没有，后面还有 auth/info。"""
    try:
        return str(saved_account() or "").strip()
    except Exception as exc:  # noqa: BLE001 - 凭据文件读不出来不该让查询直接失败
        log("[score] 读本机账号失败：%s" % type(exc).__name__)
        return ""


def _collect(args, queries, post, xh, log):
    """四个查询按固定顺序跑；成绩单没有不算失败，学期列表为空才算。"""
    terms = queries.fetch_terms(post)
    if not terms:
        log("[score] 成绩查询失败：SiteUnavailable")
        return {"ok": False, "error": "site", "text": "学校没有返回学期列表，稍后再查。"}
    picked = score_rules.pick_term(terms, getattr(args, "term", "") or "")
    if picked is None:
        log("[score] 成绩查询失败：SiteUnavailable")
        return {"ok": False, "error": "site", "text": "学校没有返回可用的学期，稍后再查。"}
    xn, xq = picked
    report = queries.fetch_report(post, xn, xq, xh)
    items = queries.fetch_score_items(post, xn, xq) or {}
    pending = queries.fetch_my_activities(post, xn, xq, rdzt=0) or []
    pending_ids = [row.get("id") for row in pending if isinstance(row, dict)]
    rows = queries.fetch_my_activities(post, xn, xq) or []
    log("[score] 成绩查询完成")
    return {"ok": True, "terms": terms,
            "term": score_rules.term_text(xn, xq),
            "report": score_rules.normalize_report(report) if report else None,
            "items": score_rules.normalize_items(items),
            "activities": score_rules.normalize_my_activities(rows, pending_ids)}


def _login_text(detail):
    """登录失败的两种人话：没登录过 / 登录已失效；不回显学校原文。"""
    text = str(detail or "")
    if "过期" in text or "失效" in text:
        return "登录已失效，先在顶栏重新登录，再点「重新查询」。"
    return "还没登录，先在顶栏登录一次，再点「重新查询」。"
