"""Data models, date parsing, countdown calculation, recurrence, and sorting for GlassDDL."""

from __future__ import annotations

import calendar
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

DUE_FMT = "%Y-%m-%d %H:%M"
VALID_TAGS = ("blue", "red", "orange", "purple", "green")
VALID_REPEATS = ("none", "daily", "weekdays", "weekly", "monthly")
REPEAT_LABELS: dict[str, str] = {
    "none": "不重复",
    "daily": "每天",
    "weekdays": "工作日",
    "weekly": "每周",
    "monthly": "每月",
}
_NONE_TOKENS = {"", "none", "null", "无", "无截止", "-"}


def now_str(now: Optional[datetime] = None) -> str:
    """Return formatted local timestamp string."""
    dt = now or datetime.now()
    return dt.strftime(DUE_FMT)


def new_task_id() -> str:
    """Return an 8-character lowercase hex identifier."""
    return uuid.uuid4().hex[:8]


@dataclass
class Task:
    """Represents a single schedule item or deadline task."""

    title: str
    due: Optional[str] = None
    completed: bool = False
    completed_at: Optional[str] = None
    tag: str = "blue"
    note: str = ""
    repeat: str = "none"
    remind_before_min: Optional[int] = None
    focus_sessions: int = 0
    starred: bool = False
    subtasks: list[dict[str, Any]] = field(default_factory=list)
    id: str = field(default_factory=new_task_id)
    created_at: str = field(default_factory=now_str)

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        if self.tag not in VALID_TAGS:
            self.tag = "blue"
        if self.repeat not in VALID_REPEATS:
            self.repeat = "none"
        if self.note is None:
            self.note = ""
        else:
            self.note = self.note.strip()
        if self.remind_before_min is not None:
            try:
                self.remind_before_min = int(self.remind_before_min)
            except (TypeError, ValueError):
                self.remind_before_min = None
        try:
            self.focus_sessions = max(0, int(self.focus_sessions))
        except (TypeError, ValueError):
            self.focus_sessions = 0
        self.starred = bool(self.starred)
        cleaned_subs: list[dict[str, Any]] = []
        for item in self.subtasks or []:
            if isinstance(item, dict):
                txt = str(item.get("text") or "").strip()
                if txt:
                    cleaned_subs.append({"text": txt, "done": bool(item.get("done", False))})
            elif isinstance(item, str) and item.strip():
                cleaned_subs.append({"text": item.strip(), "done": False})
        self.subtasks = cleaned_subs

    def to_dict(self) -> dict[str, Any]:
        """Serialize task into a JSON-compatible dict."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        """Deserialize a task from a dict, tolerating missing optional fields."""
        remind_raw = data.get("remind_before_min")
        return cls(
            id=str(data.get("id") or new_task_id()),
            title=str(data.get("title") or ""),
            due=data.get("due") or None,
            completed=bool(data.get("completed", False)),
            completed_at=data.get("completed_at") or None,
            tag=str(data.get("tag") or "blue"),
            note=str(data.get("note") or ""),
            repeat=str(data.get("repeat") or "none"),
            remind_before_min=int(remind_raw) if remind_raw is not None else None,
            focus_sessions=int(data.get("focus_sessions") or 0),
            starred=bool(data.get("starred", False)),
            subtasks=list(data.get("subtasks") or []),
            created_at=str(data.get("created_at") or now_str()),
        )


def parse_due(text: Optional[str], now: Optional[datetime] = None) -> Optional[str]:
    """Parse flexible due-date expressions into ``YYYY-MM-DD HH:MM`` or ``None``."""
    if text is None:
        return None
    raw = text.strip()
    if raw.lower() in _NONE_TOKENS:
        return None

    ref = now or datetime.now()

    rel_match = re.fullmatch(r"\+(\d+)\s*([mhdw])", raw, re.IGNORECASE)
    if rel_match:
        amount = int(rel_match.group(1))
        unit = rel_match.group(2).lower()
        delta_map = {
            "m": timedelta(minutes=amount),
            "h": timedelta(hours=amount),
            "d": timedelta(days=amount),
            "w": timedelta(weeks=amount),
        }
        return (ref + delta_map[unit]).strftime(DUE_FMT)

    kw_match = re.fullmatch(
        r"(today|tomorrow|今天|明天)(?:\s+(\d{1,2}):(\d{2}))?",
        raw,
        re.IGNORECASE,
    )
    if kw_match:
        kw = kw_match.group(1).lower()
        base_day = ref.date() if kw in ("today", "今天") else (ref + timedelta(days=1)).date()
        hour = int(kw_match.group(2)) if kw_match.group(2) is not None else 23
        minute = int(kw_match.group(3)) if kw_match.group(3) is not None else 59
        try:
            dt = datetime(base_day.year, base_day.month, base_day.day, hour, minute)
        except ValueError as exc:
            raise ValueError(f"无效的时间: {raw}") from exc
        return dt.strftime(DUE_FMT)

    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(raw, fmt).strftime(DUE_FMT)
        except ValueError:
            pass

    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            dt = datetime.strptime(raw, fmt).replace(hour=23, minute=59)
            return dt.strftime(DUE_FMT)
        except ValueError:
            pass

    short_match = re.fullmatch(
        r"(\d{1,2})-(\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?",
        raw,
    )
    if short_match:
        month = int(short_match.group(1))
        day = int(short_match.group(2))
        hour = int(short_match.group(3)) if short_match.group(3) is not None else 23
        minute = int(short_match.group(4)) if short_match.group(4) is not None else 59
        try:
            dt = datetime(ref.year, month, day, hour, minute)
        except ValueError as exc:
            raise ValueError(f"无效的日期时间: {raw}") from exc
        if dt.date() < ref.date():
            try:
                dt = datetime(ref.year + 1, month, day, hour, minute)
            except ValueError:
                pass
        return dt.strftime(DUE_FMT)

    raise ValueError(
        f"无法解析截止时间 '{raw}'，支持格式如: 2026-12-20 18:00、12-20、+2h、+3d、今天 20:00、明天"
    )


def parse_due_datetime(due: Optional[str]) -> Optional[datetime]:
    """Parse a stored ``YYYY-MM-DD HH:MM`` string into a datetime."""
    if not due:
        return None
    try:
        return datetime.strptime(due, DUE_FMT)
    except ValueError:
        return None


def next_due_for_repeat(
    due: Optional[str],
    repeat: str,
    now: Optional[datetime] = None,
) -> Optional[str]:
    """Compute the next occurrence due string for a recurring task."""
    if repeat not in VALID_REPEATS or repeat == "none":
        return None

    ref = now or datetime.now()
    base = parse_due_datetime(due)
    if base is None:
        base = datetime(ref.year, ref.month, ref.day, 23, 59)

    if repeat == "daily":
        nxt = base + timedelta(days=1)
        while nxt <= ref:
            nxt += timedelta(days=1)
        return nxt.strftime(DUE_FMT)

    if repeat == "weekdays":
        nxt = base + timedelta(days=1)
        while nxt.weekday() >= 5 or nxt <= ref:
            nxt += timedelta(days=1)
        return nxt.strftime(DUE_FMT)

    if repeat == "weekly":
        nxt = base + timedelta(days=7)
        while nxt <= ref:
            nxt += timedelta(days=7)
        return nxt.strftime(DUE_FMT)

    if repeat == "monthly":
        year, month = base.year, base.month
        target_day = base.day
        while True:
            month += 1
            if month > 12:
                month = 1
                year += 1
            last_day = calendar.monthrange(year, month)[1]
            nxt = datetime(year, month, min(target_day, last_day), base.hour, base.minute)
            if nxt > ref:
                return nxt.strftime(DUE_FMT)

    return None


def _format_span(total_seconds: int) -> str:
    """Format a non-negative second span into a compact Chinese duration."""
    minutes = max(1, total_seconds // 60)
    if minutes < 60:
        return f"{minutes}m"
    hours, rem_m = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {rem_m}m" if rem_m else f"{hours}h"
    days, rem_h = divmod(hours, 24)
    if days < 7 and rem_h:
        return f"{days}天 {rem_h}h"
    return f"{days} 天"


def countdown_info(task: Task, now: Optional[datetime] = None) -> tuple[str, str]:
    """Return ``(label, urgency)`` for display in UI and CLI."""
    if task.completed:
        return ("已完成", "done")

    due_dt = parse_due_datetime(task.due)
    if due_dt is None:
        return ("无截止", "none")

    ref = now or datetime.now()
    diff_seconds = int((due_dt - ref).total_seconds())
    if diff_seconds < 0:
        return (f"已逾期 {_format_span(-diff_seconds)}", "overdue")
    if diff_seconds < 60:
        return ("即将到期", "urgent")

    span = _format_span(diff_seconds)
    hours = diff_seconds / 3600.0
    if hours <= 24:
        return (f"剩 {span}", "urgent")
    if hours <= 72:
        return (f"剩 {span}", "soon")
    return (f"剩 {span}", "normal")


def sort_tasks(tasks: list[Task]) -> list[Task]:
    """Order incomplete tasks by earliest due date, then completed tasks by completion time desc."""
    pending = [t for t in tasks if not t.completed]
    done = [t for t in tasks if t.completed]

    pending.sort(
        key=lambda t: (
            not t.starred,
            t.due is None,
            t.due or "9999-12-31 23:59",
            t.created_at,
        )
    )
    done.sort(
        key=lambda t: (t.completed_at or t.created_at),
        reverse=True,
    )
    return pending + done


_TAG_HASH_RE = re.compile(r"(?:^|\s)#(blue|red|orange|purple|green)\b", re.IGNORECASE)
_REPEAT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("每天", "daily"),
    ("每日", "daily"),
    ("工作日", "weekdays"),
    ("每周", "weekly"),
    ("每月", "monthly"),
)
_QUICK_TIME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(today|tomorrow|今天|明天)(?:\s+(\d{1,2}:\d{2}))?\s+(.+)$", re.IGNORECASE),
    re.compile(r"^(.+?)\s+(today|tomorrow|今天|明天)(?:\s+(\d{1,2}:\d{2}))?\s*$", re.IGNORECASE),
    re.compile(r"^\s*(\+\d+\s*[mhdw])\s+(.+)$", re.IGNORECASE),
    re.compile(r"^(.+?)\s+(\+\d+\s*[mhdw])\s*$", re.IGNORECASE),
    re.compile(r"^\s*(\d{4}-\d{1,2}-\d{1,2}(?:\s+\d{1,2}:\d{2})?)\s+(.+)$"),
    re.compile(r"^(.+?)\s+(\d{4}-\d{1,2}-\d{1,2}(?:\s+\d{1,2}:\d{2})?)\s*$"),
    re.compile(r"^\s*(\d{1,2}-\d{1,2}(?:\s+\d{1,2}:\d{2})?)\s+(.+)$"),
    re.compile(r"^(.+?)\s+(\d{1,2}-\d{1,2}(?:\s+\d{1,2}:\d{2})?)\s*$"),
)


def smart_parse_quick_input(text: str, now: Optional[datetime] = None) -> dict[str, Any]:
    """Parse natural quick-add input like ``明天 18:00 交实验报告 #red 每周``."""
    work = text.strip()
    tag = "blue"
    repeat = "none"
    due: Optional[str] = None

    m_tag = _TAG_HASH_RE.search(work)
    if m_tag:
        tag = m_tag.group(1).lower()
        work = (work[:m_tag.start()] + " " + work[m_tag.end():]).strip()

    for kw, rep in _REPEAT_KEYWORDS:
        if kw in work:
            repeat = rep
            work = re.sub(rf"\s*{re.escape(kw)}\s*", " ", work).strip()
            break

    for idx, pat in enumerate(_QUICK_TIME_PATTERNS):
        m = pat.match(work)
        if not m:
            continue
        if idx == 0:
            due_expr = f"{m.group(1)} {m.group(2)}" if m.group(2) else m.group(1)
            candidate_title = m.group(3).strip()
        elif idx == 1:
            candidate_title = m.group(1).strip()
            due_expr = f"{m.group(2)} {m.group(3)}" if m.group(3) else m.group(2)
        elif idx in (2, 4, 6):
            due_expr = m.group(1)
            candidate_title = m.group(2).strip()
        else:
            candidate_title = m.group(1).strip()
            due_expr = m.group(2)
        try:
            due = parse_due(due_expr, now=now)
            work = candidate_title
            break
        except ValueError:
            due = None

    return {
        "title": work or text.strip(),
        "due": due,
        "tag": tag,
        "repeat": repeat,
    }
