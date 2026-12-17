"""Course timetable models, .ics/.csv/.json importers, and atomic persistence."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Optional

from .models import VALID_TAGS
from .storage import atomic_write_json, resolve_data_dir

WEEKDAY_NAMES_ZH = {
    1: "周一",
    2: "周二",
    3: "周三",
    4: "周四",
    5: "周五",
    6: "周六",
    7: "周日",
}

_WEEKDAY_ALIASES: dict[str, int] = {
    "1": 1,
    "mon": 1,
    "monday": 1,
    "mo": 1,
    "周一": 1,
    "星期一": 1,
    "礼拜一": 1,
    "一": 1,
    "2": 2,
    "tue": 2,
    "tuesday": 2,
    "tu": 2,
    "周二": 2,
    "星期二": 2,
    "礼拜二": 2,
    "二": 2,
    "3": 3,
    "wed": 3,
    "wednesday": 3,
    "we": 3,
    "周三": 3,
    "星期三": 3,
    "礼拜三": 3,
    "三": 3,
    "4": 4,
    "thu": 4,
    "thursday": 4,
    "th": 4,
    "周四": 4,
    "星期四": 4,
    "礼拜四": 4,
    "四": 4,
    "5": 5,
    "fri": 5,
    "friday": 5,
    "fr": 5,
    "周五": 5,
    "星期五": 5,
    "礼拜五": 5,
    "五": 5,
    "6": 6,
    "sat": 6,
    "saturday": 6,
    "sa": 6,
    "周六": 6,
    "星期六": 6,
    "礼拜六": 6,
    "六": 6,
    "7": 7,
    "0": 7,
    "sun": 7,
    "sunday": 7,
    "su": 7,
    "周日": 7,
    "周天": 7,
    "星期日": 7,
    "星期天": 7,
    "日": 7,
}

_ICS_BYDAY = {"MO": 1, "TU": 2, "WE": 3, "TH": 4, "FR": 5, "SA": 6, "SU": 7}


def _color_for_course(name: str) -> str:
    digest = hashlib.md5(name.strip().encode("utf-8")).digest()
    return VALID_TAGS[digest[0] % len(VALID_TAGS)]


def _normalize_hhmm(raw: str) -> str:
    text = raw.strip().replace("：", ":")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", text)
    if not m:
        raise ValueError(f"无效的课程时间 '{raw}'，期望 HH:MM")
    h, mn = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mn <= 59):
        raise ValueError(f"无效的课程时间 '{raw}'")
    return f"{h:02d}:{mn:02d}"


def parse_weekday(raw: Any) -> int:
    """Parse weekday string or number into 1..7 (Monday..Sunday)."""
    if isinstance(raw, int) and 1 <= raw <= 7:
        return raw
    key = str(raw).strip().lower()
    if key in _WEEKDAY_ALIASES:
        return _WEEKDAY_ALIASES[key]
    raise ValueError(f"无法识别的星期值: {raw}")


def parse_weeks_expr(text: Any) -> list[int]:
    """Parse week expressions like ``1-16``, ``1-16单``, ``2-16双``, ``1,3,5-8``."""
    if text is None:
        return []
    if isinstance(text, list):
        return sorted({int(w) for w in text if str(w).isdigit() and int(w) > 0})
    raw = str(text).strip()
    if not raw or raw.lower() in ("all", "全", "每周", "-"):
        return []

    weeks: set[int] = set()
    for part in re.split(r"[,，;；\s]+", raw):
        token = part.strip()
        if not token:
            continue
        parity: Optional[str] = None
        if token.endswith(("单", "odd", "O")):
            parity = "odd"
            token = re.sub(r"(单|odd|O)$", "", token).strip()
        elif token.endswith(("双", "even", "E")):
            parity = "even"
            token = re.sub(r"(双|even|E)$", "", token).strip()
        token = token.replace("周", "").strip()
        range_m = re.fullmatch(r"(\d+)\s*[-~～]\s*(\d+)", token)
        if range_m:
            start, end = int(range_m.group(1)), int(range_m.group(2))
            if start > end:
                start, end = end, start
            for w in range(max(1, start), end + 1):
                if parity == "odd" and w % 2 == 0:
                    continue
                if parity == "even" and w % 2 == 1:
                    continue
                weeks.add(w)
        elif token.isdigit():
            w = int(token)
            if w > 0:
                weeks.add(w)
    return sorted(weeks)


@dataclass
class CourseItem:
    """Represents a recurring class slot in the weekly timetable."""

    name: str
    weekday: int  # 1=Monday .. 7=Sunday
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    location: str = ""
    teacher: str = ""
    weeks: list[int] = field(default_factory=list)
    color: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.weekday = parse_weekday(self.weekday)
        self.start_time = _normalize_hhmm(self.start_time)
        self.end_time = _normalize_hhmm(self.end_time)
        self.location = (self.location or "").strip()
        self.teacher = (self.teacher or "").strip()
        self.weeks = parse_weeks_expr(self.weeks)
        if self.color not in VALID_TAGS:
            self.color = _color_for_course(self.name or "course")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CourseItem":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:8]),
            name=str(data.get("name") or ""),
            weekday=parse_weekday(data.get("weekday", 1)),
            start_time=str(data.get("start_time") or "08:00"),
            end_time=str(data.get("end_time") or "09:40"),
            location=str(data.get("location") or ""),
            teacher=str(data.get("teacher") or ""),
            weeks=data.get("weeks") or [],
            color=str(data.get("color") or ""),
        )

    def matches_week(self, week_num: Optional[int]) -> bool:
        if week_num is None or not self.weeks:
            return True
        return week_num in self.weeks


def _unfold_ics_lines(raw_text: str) -> list[str]:
    """Unfold RFC 5545 folded lines (CRLF/LF followed by space or tab)."""
    lines: list[str] = []
    for raw_line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        else:
            lines.append(raw_line)
    return lines


def _parse_ics_dt(val: str) -> Optional[datetime]:
    """Parse ICS DTSTART/DTEND values like 20260907T080000Z or 20260907T080000."""
    clean = val.strip().rstrip("Z")
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            return datetime.strptime(clean, fmt)
        except ValueError:
            pass
    if re.fullmatch(r"\d{8}", clean):
        return datetime.strptime(clean, "%Y%m%d")
    return None


def import_ics(path: Path, semester_start: Optional[str] = None) -> list[CourseItem]:
    """Import courses from an iCalendar (.ics) file (WakeUp / XU / standard ICS)."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = _unfold_ics_lines(text)

    sem_date: Optional[date] = None
    if semester_start:
        try:
            sem_date = datetime.strptime(semester_start, "%Y-%m-%d").date()
        except ValueError:
            sem_date = None

    events: list[dict[str, str]] = []
    current: Optional[dict[str, str]] = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT":
            if current is not None:
                events.append(current)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        key_part, val = line.split(":", 1)
        prop_name = key_part.split(";", 1)[0].upper()
        val_clean = val.replace("\\n", " ").replace("\\,", ",").strip()
        if prop_name not in current:
            current[prop_name] = val_clean

    grouped: dict[tuple[str, int, str, str, str], CourseItem] = {}
    for ev in events:
        summary = ev.get("SUMMARY", "").strip()
        dt_start = _parse_ics_dt(ev.get("DTSTART", ""))
        if not summary or dt_start is None:
            continue
        dt_end = _parse_ics_dt(ev.get("DTEND", "")) or (dt_start + timedelta(minutes=90))
        location = ev.get("LOCATION", "").strip()
        desc = ev.get("DESCRIPTION", "").strip()

        teacher = ""
        m_teacher = re.search(r"(?:教师|老师|Teacher)[:：\s]*([^\s,;，；]+)", desc)
        if m_teacher:
            teacher = m_teacher.group(1)

        weekday = dt_start.isoweekday()
        rrule = ev.get("RRULE", "")
        if rrule:
            m_byday = re.search(r"BYDAY=([A-Z]{2})", rrule)
            if m_byday and m_byday.group(1) in _ICS_BYDAY:
                weekday = _ICS_BYDAY[m_byday.group(1)]

        week_num: Optional[int] = None
        if sem_date is not None:
            delta_days = (dt_start.date() - sem_date).days
            if delta_days >= 0:
                week_num = delta_days // 7 + 1

        start_str = dt_start.strftime("%H:%M")
        end_str = dt_end.strftime("%H:%M")
        key = (summary, weekday, start_str, end_str, location)
        if key not in grouped:
            grouped[key] = CourseItem(
                name=summary,
                weekday=weekday,
                start_time=start_str,
                end_time=end_str,
                location=location,
                teacher=teacher,
                weeks=[week_num] if week_num else [],
            )
        elif week_num and week_num not in grouped[key].weeks:
            grouped[key].weeks.append(week_num)
            grouped[key].weeks.sort()

    return list(grouped.values())


def _read_csv_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def import_csv(path: Path) -> list[CourseItem]:
    """Import courses from a CSV file with Chinese or English headers."""
    text = _read_csv_text(path)
    reader = csv.DictReader(text.splitlines())
    if not reader.fieldnames:
        return []

    def pick(row: dict[str, str], *keys: str) -> str:
        lower_map = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        for k in keys:
            if k.lower() in lower_map and lower_map[k.lower()]:
                return lower_map[k.lower()]
        return ""

    courses: list[CourseItem] = []
    for row in reader:
        name = pick(row, "name", "course", "课程", "课程名称", "课程名")
        weekday_raw = pick(row, "weekday", "day", "星期", "周几")
        start_raw = pick(row, "start_time", "start", "开始时间", "上课时间")
        end_raw = pick(row, "end_time", "end", "结束时间", "下课时间")
        if not name or not weekday_raw or not start_raw:
            continue
        if not end_raw:
            st = datetime.strptime(_normalize_hhmm(start_raw), "%H:%M")
            end_raw = (st + timedelta(minutes=90)).strftime("%H:%M")
        courses.append(
            CourseItem(
                name=name,
                weekday=parse_weekday(weekday_raw),
                start_time=start_raw,
                end_time=end_raw,
                location=pick(row, "location", "room", "教室", "地点"),
                teacher=pick(row, "teacher", "instructor", "教师", "老师"),
                weeks=parse_weeks_expr(pick(row, "weeks", "week", "周次", "周数")),
                color=pick(row, "color", "tag", "颜色"),
            )
        )
    return courses


def import_json(path: Path) -> list[CourseItem]:
    """Import courses from a JSON file (list of course dicts or WakeUp-style export)."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "courses" in data:
        data = data["courses"]
    if not isinstance(data, list):
        raise ValueError("JSON 课表格式错误：应为课程对象数组")
    return [CourseItem.from_dict(item) for item in data if isinstance(item, dict) and item.get("name")]


def import_timetable_file(path: Path, semester_start: Optional[str] = None) -> list[CourseItem]:
    """Dispatch timetable import by file suffix (.ics / .csv / .json)."""
    suffix = path.suffix.lower()
    if suffix == ".ics":
        return import_ics(path, semester_start=semester_start)
    if suffix == ".csv":
        return import_csv(path)
    if suffix == ".json":
        return import_json(path)
    raise ValueError(f"不支持的课表格式 '{suffix}'，请使用 .ics / .csv / .json")


def export_sample_csv(path: Path) -> None:
    """Write a ready-to-edit UTF-8-BOM CSV timetable template."""
    content = (
        "课程名称,星期,开始时间,结束时间,教室,教师,周次\n"
        "机器学习,周一,08:00,09:40,东上院102,张老师,1-16\n"
        "操作系统,周三,10:00,11:40,中院205,李老师,1-16\n"
        "算法设计与分析,周四,14:00,15:40,电院3-201,王老师,1-16\n"
        "专业英语讨论,周五,10:00,11:40,线上会议,Chen,2-16双\n"
    )
    path.write_text(content, encoding="utf-8-sig")


def export_sample_ics(path: Path) -> None:
    """Write a minimal sample .ics timetable file."""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    d_str = monday.strftime("%Y%m%d")
    content = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//GlassDDL//Timetable//CN\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:机器学习\r\n"
        f"DTSTART:{d_str}T080000\r\n"
        f"DTEND:{d_str}T094000\r\n"
        "LOCATION:东上院102\r\n"
        "DESCRIPTION:教师: 张老师\r\n"
        "RRULE:FREQ=WEEKLY;COUNT=16\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    path.write_text(content, encoding="utf-8")


class TimetableStore:
    """Manages persistent course timetable storage in ``timetable.json``."""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = resolve_data_dir(base_dir)
        self.file_path = self.base_dir / "timetable.json"

    def load(self) -> list[CourseItem]:
        if not self.file_path.exists():
            return []
        try:
            data = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        courses = [CourseItem.from_dict(item) for item in data if isinstance(item, dict)]
        courses.sort(key=lambda c: (c.weekday, c.start_time, c.name))
        return courses

    def save(self, courses: list[CourseItem]) -> None:
        ordered = sorted(courses, key=lambda c: (c.weekday, c.start_time, c.name))
        atomic_write_json(self.file_path, [c.to_dict() for c in ordered])

    def add_course(self, course: CourseItem) -> CourseItem:
        courses = self.load()
        courses.append(course)
        self.save(courses)
        return course

    def delete_course(self, course_id: str) -> Optional[CourseItem]:
        courses = self.load()
        for idx, c in enumerate(courses):
            if c.id == course_id or c.id.startswith(course_id):
                removed = courses.pop(idx)
                self.save(courses)
                return removed
        return None

    def replace_all(self, courses: list[CourseItem]) -> int:
        self.save(courses)
        return len(courses)

    def merge_courses(self, incoming: list[CourseItem]) -> int:
        existing = self.load()
        seen = {(c.name, c.weekday, c.start_time, c.end_time) for c in existing}
        added = 0
        for c in incoming:
            sig = (c.name, c.weekday, c.start_time, c.end_time)
            if sig not in seen:
                existing.append(c)
                seen.add(sig)
                added += 1
        self.save(existing)
        return added

    def clear_all(self) -> None:
        self.save([])

    @staticmethod
    def current_week_number(target_date: date, semester_start: Optional[str]) -> Optional[int]:
        if not semester_start:
            return None
        try:
            start = datetime.strptime(semester_start, "%Y-%m-%d").date()
        except ValueError:
            return None
        delta = (target_date - start).days
        if delta < 0:
            return None
        return delta // 7 + 1

    def courses_for_day(
        self,
        target_date: Optional[date] = None,
        semester_start: Optional[str] = None,
    ) -> list[CourseItem]:
        d = target_date or date.today()
        wd = d.isoweekday()
        wk = self.current_week_number(d, semester_start)
        return [
            c
            for c in self.load()
            if c.weekday == wd and c.matches_week(wk)
        ]

    def next_upcoming_course(
        self,
        now: Optional[datetime] = None,
        semester_start: Optional[str] = None,
    ) -> Optional[CourseItem]:
        ref = now or datetime.now()
        hhmm = ref.strftime("%H:%M")
        for c in self.courses_for_day(ref.date(), semester_start):
            if c.end_time > hhmm:
                return c
        return None


def course_status(course: CourseItem, target_date: date, now: Optional[datetime] = None) -> tuple[str, str]:
    """Return ``(label, state)`` for a CourseItem relative to ``now``."""
    ref = now or datetime.now()
    if target_date < ref.date():
        return ("已结束", "past")
    if target_date > ref.date():
        return ("未开始", "future")

    st_h, st_m = map(int, course.start_time.split(":"))
    ed_h, ed_m = map(int, course.end_time.split(":"))
    start_dt = datetime.combine(target_date, time(st_h, st_m))
    end_dt = datetime.combine(target_date, time(ed_h, ed_m))

    if ref < start_dt:
        mins = int((start_dt - ref).total_seconds() // 60)
        if mins < 60:
            return (f"{max(1, mins)}m 后上课", "soon")
        h, m = divmod(mins, 60)
        return (f"{h}h{m:02d}m 后" if m else f"{h}h 后", "upcoming")
    if start_dt <= ref <= end_dt:
        left_m = max(1, int((end_dt - ref).total_seconds() // 60))
        return (f"上课中 · 剩{left_m}m", "active")
    return ("已下课", "past")
