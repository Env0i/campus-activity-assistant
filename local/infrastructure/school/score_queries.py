# -*- coding: utf-8 -*-
"""学校二课接口的只读查询与最小映射（决策 020）。

五个路径是白名单，别的接口一律不碰：学期列表、成绩单、加减分明细、我的活动；
登录态里没有学号时才多读一次 /auth/info 的 data.xh，其余身份字段读完就丢。
映射时只留上层要用的字段——xh、xm、gsmc、xzb、qymc、jxb、nj、cyrId 与成绩单/明细
里的 id 全部丢掉，所以日志、桥接返回和界面都拿不到学号与姓名。post 由调用方注入
（grab.py 的 _post），本模块不做网络、不读文件、不读墙钟。

@author Env0i
"""
from __future__ import annotations

TERM_PATH = "/upms/term/select/list"
REPORT_PATH = "/rjySjcj/detail"
ITEMS_PATH = "/rjySjcj/listScoreSituation"
MY_ACTIVITY_PATH = "/rjyHdCyr/listMyActivity"
AUTH_INFO_PATH = "/auth/info"

MAX_PAGES = 10
MY_ACTIVITY_PAGE_SIZE = 20
CATEGORY_KEYS = ("sxcz", "sjxx", "jycy", "sswh", "ydjk", "jshj", "zttg", "xqzj")


def _data(payload):
    """code=1 的 data；接口报错或 data 为空都返回 None，由上层分情况处理。"""
    if not isinstance(payload, dict) or payload.get("code") != 1:
        return None
    data = payload.get("data")
    return data if data else None


def _flag(value):
    """学校的布尔字段既可能是 true 也可能是 1/"1"，统一按真值处理。"""
    return value in (True, 1, "1", "true", "True")


def fetch_student_no(post):
    """登录态没存学号时的兜底：/auth/info 的 data.xh；报错或没给都返回空串。

    只返回学号本身，姓名、班级、院系等字段读完就丢，不缓存、不打印。
    """
    data = _data(post(AUTH_INFO_PATH, {}))
    if not isinstance(data, dict):
        return ""
    return str(data.get("xh") or "").strip()


def fetch_terms(post):
    """学期列表 [{year, term_name, current}]；空列表或接口报错返回 None。"""
    data = _data(post(TERM_PATH, {}))
    rows = []
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, dict):
            continue
        year = str(row.get("year") or "").strip()
        name = str(row.get("termName") or "").strip()
        if not year or not name:
            continue
        rows.append({"year": year, "term_name": name,
                     "current": _flag(row.get("defFlag"))})
    return rows or None


def fetch_report(post, xn, xq, xh):
    """本学期成绩单：只留 xn/xq/zf/jg/ljjf 与八类 key、*Jg；没有成绩单返回 None。"""
    data = _data(post(REPORT_PATH, {"xn": xn, "xq": xq, "xh": xh}))
    if not isinstance(data, dict):
        return None
    report = {}
    for key in ("xn", "xq", "zf", "jg", "ljjf"):
        report[key] = data.get(key)
    for key in CATEGORY_KEYS:
        report[key] = data.get(key)
        report[key + "Jg"] = data.get(key + "Jg")
    return report


def fetch_score_items(post, xn, xq):
    """加减分明细 {bonusList, minusList}，每条只留 {lx, mc, sjdf}。"""
    data = _data(post(ITEMS_PATH, {"xn": xn, "xq": xq}))
    if not isinstance(data, dict):
        return None
    return {"bonusList": _rows(data.get("bonusList")),
            "minusList": _rows(data.get("minusList"))}


def _rows(value):
    """明细行：只留类型、事项名与分值字段，id 与别的列一并丢掉。"""
    out = []
    for row in value if isinstance(value, list) else []:
        if not isinstance(row, dict):
            continue
        out.append({"lx": row.get("lx"), "mc": row.get("mc"), "sjdf": row.get("sjdf")})
    return out


def fetch_my_activities(post, xn, xq, page_size=MY_ACTIVITY_PAGE_SIZE, rdzt=None):
    """我的活动得分：分页取完（最多 10 页），每条只留与认定相关的列。"""
    rows = []
    for page in range(1, MAX_PAGES + 1):
        body = {"hdmc": "", "pageNum": page, "pageSize": page_size, "rdzt": rdzt,
                "xn": xn, "xq": xq}
        data = _data(post(MY_ACTIVITY_PATH, body))
        if not isinstance(data, dict):
            return None
        chunk = data.get("list")
        chunk = chunk if isinstance(chunk, list) else []
        for row in chunk:
            if not isinstance(row, dict):
                continue
            rows.append({"id": row.get("id"), "hdmc": row.get("hdmc"),
                         "hdlx": row.get("hdlx"), "hdkssj": row.get("hdkssj"),
                         "hdjssj": row.get("hdjssj"), "sjdf": row.get("sjdf")})
        try:
            count = int(data.get("count") or 0)
        except (TypeError, ValueError):
            count = 0
        if not chunk or len(rows) >= count:
            break
    return rows
