"""没跑完的手动计划记录：把计划快照压成待提醒的场次，再挑出还没到点的。

只在电脑重启把计划打断之后有用：重启前没开放的场次不会替你接着报，
开起来时用托盘与飞书提醒一声，界面再给一条横幅。计划正常结束、被停止、
被清空或程序正常退出时记录就该消失，所以这里只判两类东西——哪些场次还
没到开放时间、以及记录该不该留。
"""
from __future__ import annotations

import datetime as dt
from typing import Any

# 计划任务的终态：到了这几个状态就不会再有动作，不必提醒。
TERMINAL_TASK_STATES = frozenset({"success", "already_signed", "failed", "canceled"})

# 学校时间一律按学校时区解释（东八区），不读本机时区。
SCHOOL_TZ = dt.timezone(dt.timedelta(hours=8))

# 记录里最多留这么多场：横幅与通知都只是提醒，不是完整台账。
MAX_ROWS = 20

# 关得干不干净：只有异常退出才留记录，正常关窗与正常退出都清掉。
CLEAN_CLOSE = "clean"


def open_text(epoch: float | int | str) -> str:
    """把开放时刻写成横幅里的「MM-DD HH:MM」。"""
    try:
        moment = dt.datetime.fromtimestamp(float(epoch), SCHOOL_TZ)
    except (TypeError, ValueError, OSError):
        return ""
    return moment.strftime("%m-%d %H:%M")


def rows_to_record(plan_snapshot: dict[str, Any] | None) -> list[dict[str, str | int]]:
    """从计划快照里挑出「还没到开放时间、也还没到终态」的场次。

    计划快照就是界面收到的那份（`{"plan_id", "status", "tasks": [...]}`），
    任务的 status 由协调器维护；没有开放时间的场次（比如活动列表里缺字段）
    没法判断重启后会不会错过，就不记。
    """
    tasks = (plan_snapshot or {}).get("tasks") or []
    rows: list[dict[str, str | int]] = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        status = str(task.get("status") or "").strip()
        if status in TERMINAL_TASK_STATES:
            continue
        start = school_epoch(task.get("sign_start"))
        if start is None:
            continue
        ident = str(task.get("activity_id") or task.get("task_id") or "").strip()
        if not ident:
            continue
        rows.append({"id": ident, "name": str(task.get("name") or "").strip(),
                     "sign_start": int(start)})
    rows.sort(key=lambda row: row["sign_start"])
    return rows[:MAX_ROWS]


def reminder_rows(record: object, close_quality: str,
                  now_epoch: float | int | str | None) -> list[dict[str, str | int]]:
    """重启后还值得提醒的场次：只留开放时间还在前面的。

    上次关得干净（用户在界面上正常关窗、计划也结束了）就不提醒——那条
    记录本身该被清掉，这里再兜一层。记录被用户点掉（dismissed）同样不提醒。
    """
    if str(close_quality or "").strip() == CLEAN_CLOSE:
        return []
    if not isinstance(record, dict) or record.get("dismissed"):
        return []
    try:
        now = float(now_epoch or 0)
    except (TypeError, ValueError):
        now = 0.0
    rows: list[dict[str, str | int]] = []
    for row in record.get("rows") or []:
        if not isinstance(row, dict):
            continue
        start = _as_float(row.get("sign_start"))
        if start is None or start <= now:
            continue
        rows.append({"id": str(row.get("id") or ""), "name": str(row.get("name") or ""),
                     "sign_start": int(start)})
    rows.sort(key=lambda row: row["sign_start"])
    return rows[:MAX_ROWS]


def notice_text(rows: list[dict[str, object]] | None) -> str:
    """横幅与通知共用的提醒文字：先说要紧的，再说清楚没做什么。"""
    count = len(rows or [])
    if count <= 0:
        return ""
    return f"上次的报名计划没跑完。电脑重启前还有 {count} 场没到开放时间，没有替你接着报。"


def school_epoch(text: object) -> float | None:
    """把学校时间文字换成 epoch 秒；认不出来就返回 None。

    学校给的是「2026-11-08 14:00:00」这种不带时区的本地时间，按东八区解释；
    也容忍 ISO 的 T 分隔与末尾时区偏移，免得换个写法的活动被当成没有开放
    时间而漏提醒。
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    normalized = raw.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            moment = dt.datetime.strptime(normalized[:19], fmt)
        except ValueError:
            continue
        return moment.replace(tzinfo=SCHOOL_TZ).timestamp()
    return None


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
