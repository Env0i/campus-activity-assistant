# -*- coding: utf-8 -*-
"""二课成绩的纯规则：八类顺序、分值与合格口径、明细分组、活动得分与学期选择。

只吃已经映射好的数据：学号、姓名、班级在 infrastructure 的映射里就丢掉了，这里也
不会再出现。分数线是用户自己填的，本模块只把它当输入算「还差多少」，不判断奖学金
资格。不做 IO、不读墙钟（决策 020）。

@author Env0i
"""
from __future__ import annotations

from collections.abc import Iterable
import math
from typing import Any

# 学校八类的固定顺序与名称：*Jg 与明细分组都按这一份，界面不再另维护一份清单。
CATEGORIES = (
    ("sxcz", "思想成长"),
    ("sjxx", "实践学习"),
    ("jycy", "就业创业"),
    ("sswh", "宿舍文化"),
    ("ydjk", "运动健康"),
    ("jshj", "竞赛获奖"),
    ("zttg", "主题投稿"),
    ("xqzj", "学期总结"),
)
CATEGORY_ORDER = {name: index for index, (_key, name) in enumerate(CATEGORIES)}


def points(value: object) -> float | None:
    """学校分数字符串转一位小数；空、布尔、读不出的都返回 None。"""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return round(number, 1) if math.isfinite(number) else None


def term_text(year: object, term_name: object) -> str:
    """(xn, xq) →「2026-2027 第一学期」；缺一个就只写有的那个，都空时为空串。"""
    parts = [str(item).strip() for item in (year, term_name) if str(item or "").strip()]
    return " ".join(parts)


def pick_term(terms: Iterable[object] | None, wanted: str = "") -> tuple[Any, Any] | None:
    """按 wanted → current → 第一个的顺序选学期，返回 (xn, xq)；列表为空返回 None。"""
    rows = [row for row in terms or []
            if isinstance(row, dict)
            and str(row.get("year") or "").strip()
            and str(row.get("term_name") or "").strip()]
    if not rows:
        return None
    want = str(wanted or "").strip()
    if want:
        for row in rows:
            if term_text(row.get("year"), row.get("term_name")) == want:
                return row["year"], row["term_name"]
    for row in rows:
        if row.get("current"):
            return row["year"], row["term_name"]
    return rows[0]["year"], rows[0]["term_name"]


def normalize_report(raw: object) -> dict[str, object]:
    """学校成绩单 → 界面要的结构；空值按不合格（与学校页面口径一致）。"""
    data = raw if isinstance(raw, dict) else {}
    categories = []
    failed = []
    for key, name in CATEGORIES:
        passed = str(data.get(key + "Jg") or "").strip() == "合格"
        categories.append({"key": key, "name": name,
                           "score": points(data.get(key)), "passed": passed})
        if not passed:
            failed.append(name)
    minus = points(data.get("ljjf"))
    return {"term": term_text(data.get("xn"), data.get("xq")),
            "total": points(data.get("zf")),
            "passed": str(data.get("jg") or "").strip() == "合格",
            "minus": 0.0 if minus is None else minus,
            "categories": categories,
            "failed_names": failed}


def normalize_items(raw: object) -> dict[str, object]:
    """加减分明细 → 按类型固定顺序、同类型按分值从高到低的分组。"""
    data = raw if isinstance(raw, dict) else {}
    bonus = data["bonus"] if "bonus" in data else data.get("bonusList")
    minus = data["minus"] if "minus" in data else data.get("minusList")
    return {"bonus": _item_rows(bonus), "minus": _item_rows(minus)}


def _item_rows(rows: object) -> list[dict[str, Any]]:
    """一组的条目：事项名空着的不显示；分值读不出按 0 参与排序。"""
    out: list[dict[str, Any]] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("mc") or "").strip()
        if not name:
            continue
        out.append({"type": str(row.get("lx") or "").strip(), "name": name,
                    "points": points(row.get("sjdf"))})
    out.sort(key=lambda item: (CATEGORY_ORDER.get(item["type"], len(CATEGORY_ORDER)),
                               -(item["points"] or 0.0)))
    return out


def normalize_my_activities(rows: object,
                            pending_ids: Iterable[object] = ()) -> list[dict[str, Any]]:
    """我的活动 → 名称、类型、MM-DD 与分；待认定以 rdzt=0 的 id 集合为准。

    不看待认定记录的 sjdf 长什么样（契约里那条还是草案）：「0」是真实的 0.0 分，
    只有 id 出现在待认定列表里才写「还没认定」。按举办时间从近到远。
    """
    pending = {str(item) for item in pending_ids or () if item not in (None, "")}
    out: list[dict[str, Any]] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("hdmc") or "").strip()
        if not name:
            continue
        start = str(row.get("hdkssj") or "")
        rid = str(row.get("id") or "")
        out.append({"name": name, "type": str(row.get("hdlx") or "").strip(),
                    "date": _month_day(start),
                    "points": None if rid in pending else points(row.get("sjdf")),
                    "_start": start})
    out.sort(key=lambda item: item["_start"], reverse=True)
    for item in out:
        item.pop("_start", None)
    return out


def _month_day(text: object) -> str:
    """「2026-11-05 18:30:00」→「11-05」；认不出返回空串。"""
    parts = str(text or "").strip().split(" ")[0].split("-")
    if len(parts) >= 3 and parts[1] and parts[2]:
        return "%s-%s" % (parts[1], parts[2])
    return ""


def sum_points(items: Iterable[dict[str, Any]] | None) -> float:
    """一组明细的分值小计（一位小数）：没分值的条目跳过。"""
    total = sum(float(item.get("points") or 0.0) for item in items or [])
    return round(total, 1)
