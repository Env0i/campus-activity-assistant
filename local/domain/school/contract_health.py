# -*- coding: utf-8 -*-
"""学校接口结构健康自检：对照 contracts/school-api/ 校验外壳与核心字段。

纯函数，不做网络/文件 IO、不读墙钟。发现偏离只返回简短中文告警，
由基础设施或界面日志去重提示，不阻断正常拉取与展示。

@author Env0i
"""
from __future__ import annotations

LIST_CORE_FIELDS = ("id", "hdmc", "bmkssj", "bmjssj", "hdkssj", "hdjssj", "bmzt")
DETAIL_CORE_FIELDS = ("qxbm", "sfkybm", "sfxyqd", "sfxyqt", "cyrysjfs")
_REAL_DETAIL_MIN_KEYS = 10


def _is_int_like(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, str):
        text = value.strip()
        return text.isdigit() or (text.startswith("-") and text[1:].isdigit())
    return False


def check_list_activity_envelope(data: object) -> list[str]:
    """校验 listActivity 成功响应外壳：{code:1, data:{count, list}}。"""
    if not isinstance(data, dict):
        return ["listActivity 回包不是 JSON 对象"]
    if data.get("code") != 1:
        return []
    block = data.get("data")
    if not isinstance(block, dict):
        return ["listActivity.data 不是对象"]
    warnings: list[str] = []
    if not isinstance(block.get("list"), list):
        warnings.append("listActivity.data.list 缺失或不是数组")
    if "count" not in block or not _is_int_like(block.get("count")):
        warnings.append("listActivity.data.count 缺失或不是整数")
    return warnings


def check_list_activity_items(raw_rows: object) -> list[str]:
    """抽样校验 listActivity 原始条目核心字段与 bmzt 类型。"""
    if not isinstance(raw_rows, list) or not raw_rows:
        return []
    sample = [row for row in raw_rows[:10] if isinstance(row, dict)]
    if not sample:
        return ["listActivity 条目不是对象"]
    missing = [field for field in LIST_CORE_FIELDS
               if all(field not in row for row in sample)]
    warnings: list[str] = []
    if missing:
        warnings.append("listActivity 条目缺少字段：%s" % ", ".join(missing))
    bad_bmzt = any(
        "bmzt" in row and row["bmzt"] is not None
        and not isinstance(row["bmzt"], bool) and not _is_int_like(row["bmzt"])
        for row in sample
    )
    if bad_bmzt:
        warnings.append("listActivity.bmzt 取值类型异常")
    return warnings


def check_get_info_payload(raw: object) -> list[str]:
    """校验 getInfo 详情响应外壳及真实载荷的核心签到/取消/学分字段。"""
    if not isinstance(raw, dict):
        return ["getInfo 回包不是 JSON 对象"]
    if "code" in raw and str(raw.get("code")) in {"1", "1.0"}:
        data = raw.get("data")
        if not isinstance(data, dict):
            return ["getInfo.data 不是对象"]
    else:
        data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    if not isinstance(data, dict) or len(data) < _REAL_DETAIL_MIN_KEYS:
        return []
    missing = [field for field in DETAIL_CORE_FIELDS if field not in data]
    if missing:
        return ["getInfo 详情缺少字段：%s" % ", ".join(missing)]
    return []
