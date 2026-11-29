# -*- coding: utf-8 -*-
"""自动加入本机记录存储：只存见过、规则已选、撤掉与当天选中计数。

读不出或格式异常返回空记录，绝不把坏文件抛成启动故障；写入复用
prefs_store.atomic_write，不落盘活动名、通知文字或任何账号信息。

@author Author
"""
from __future__ import annotations

import json
from pathlib import Path

from infrastructure.stores import prefs_store

SEEN_LIMIT = 3000
PICKED_LIMIT = 50
DECLINED_LIMIT = 1000


def empty_record() -> dict:
    return {
        "seen": [],
        "picked": [],
        "declined": [],
        "daily": {"date": "", "count": 0},
    }


def _dedupe_ids(values: object, limit: int) -> list[str]:
    if not isinstance(values, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in values:
        if not isinstance(raw, str):
            continue
        aid = raw.strip()
        if not aid or aid in seen:
            continue
        seen.add(aid)
        out.append(aid)
    return out[-limit:] if len(out) > limit else out


def _normalize_picked(values: object) -> list[dict]:
    if not isinstance(values, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for raw in values:
        if not isinstance(raw, dict):
            continue
        aid_raw = raw.get("id")
        if not isinstance(aid_raw, str):
            continue
        aid = aid_raw.strip()
        if not aid or aid in seen:
            continue
        seen.add(aid)
        sign_start = raw.get("sign_start")
        out.append({
            "id": aid,
            "sign_start": sign_start if isinstance(sign_start, str) else "",
        })
    return out[-PICKED_LIMIT:] if len(out) > PICKED_LIMIT else out


def normalize_record(raw: object) -> dict:
    if not isinstance(raw, dict):
        return empty_record()
    daily_raw = raw.get("daily")
    daily_src = daily_raw if isinstance(daily_raw, dict) else {}
    date_val = daily_src.get("date")
    date_str = date_val if isinstance(date_val, str) else ""
    count_val = daily_src.get("count")
    count = (count_val if isinstance(count_val, int)
             and not isinstance(count_val, bool) and count_val >= 0 else 0)
    return {
        "seen": _dedupe_ids(raw.get("seen"), SEEN_LIMIT),
        "picked": _normalize_picked(raw.get("picked")),
        "declined": _dedupe_ids(raw.get("declined"), DECLINED_LIMIT),
        "daily": {"date": date_str, "count": count},
    }


def load(path: Path) -> dict:
    """读取自动加入记录；文件缺失、被损或格式不对一律返回空记录。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return empty_record()
    return normalize_record(data)


def save(path: Path, record: dict) -> None:
    """按四项上限截断后原子写入自动加入记录。"""
    prefs_store.atomic_write(Path(path), normalize_record(record))
