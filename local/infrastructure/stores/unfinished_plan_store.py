"""没跑完的计划记录（数据目录 `plan_unfinished.json`）。

只存场次编号、名称与开放时刻，不存账号、不存登录态；文件用偏好存储的
原子写，写一半断电不会留下半个 JSON。读不到、格式不对一律当没有记录——
提醒不上总比带着坏文件起不来好。
"""
from __future__ import annotations

import json
from pathlib import Path

from infrastructure.stores import prefs_store


def load(path) -> dict:
    """读记录；缺失、损坏或结构不对都返回空记录。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return {"rows": [], "dismissed": False}
    return _normalize(data)


def save(path, record: dict) -> bool:
    """原子写记录；失败返回 False，不抛错。"""
    try:
        prefs_store.atomic_write(Path(path), _normalize(record))
    except OSError:
        return False
    return True


def clear(path) -> bool:
    """删记录；本来就没有也算成功（计划结束、正常退出都要幂等）。"""
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        return False
    return True


def _normalize(raw) -> dict:
    rows = []
    if isinstance(raw, dict):
        for row in raw.get("rows") or []:
            if not isinstance(row, dict):
                continue
            ident = str(row.get("id") or "").strip()
            raw_start = row.get("sign_start")
            if raw_start is None:
                continue
            try:
                start = int(raw_start)
            except (TypeError, ValueError):
                continue
            if not ident:
                continue
            rows.append({"id": ident, "name": str(row.get("name") or "").strip(),
                         "sign_start": start})
    return {"rows": rows, "dismissed": bool(isinstance(raw, dict) and raw.get("dismissed"))}
