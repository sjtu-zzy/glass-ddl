"""Smart DDL and course class reminder engine with per-window deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional

from .models import Task, parse_due_datetime
from .timetable import CourseItem


@dataclass(frozen=True)
class AlertItem:
    """Represents a single pending desktop notification."""

    title: str
    body: str
    kind: str  # "ddl_soon" | "ddl_due" | "course"
    task_id: Optional[str] = None


class ReminderEngine:
    """Evaluates tasks and today's courses to emit deduplicated reminders."""

    def __init__(self) -> None:
        self._sent_keys: set[str] = set()

    def reset(self) -> None:
        self._sent_keys.clear()

    def check_due_alerts(
        self,
        tasks: list[Task],
        courses: list[CourseItem],
        now: Optional[datetime] = None,
        *,
        ddl_before_min: int = 30,
        course_before_min: int = 15,
        semester_start: Optional[str] = None,
    ) -> list[AlertItem]:
        """Return newly triggered alerts that have not been sent yet."""
        ref = now or datetime.now()
        alerts: list[AlertItem] = []

        # 1. Task DDL reminders
        for task in tasks:
            if task.completed or not task.due:
                continue
            due_dt = parse_due_datetime(task.due)
            if due_dt is None:
                continue

            before = task.remind_before_min if task.remind_before_min is not None else ddl_before_min
            if before < 0:
                continue

            diff_min = (due_dt - ref).total_seconds() / 60.0
            if 0 < diff_min <= before:
                key = f"task:soon:{task.id}:{task.due}:{before}"
                if key not in self._sent_keys:
                    self._sent_keys.add(key)
                    mins_left = max(1, int(round(diff_min)))
                    alerts.append(
                        AlertItem(
                            title=f"DDL 提醒 · {mins_left} 分钟后截止",
                            body=f"{task.title}（{task.due}）",
                            kind="ddl_soon",
                            task_id=task.id,
                        )
                    )
            elif -2.0 <= diff_min <= 0.0:
                key = f"task:due:{task.id}:{task.due}"
                if key not in self._sent_keys:
                    self._sent_keys.add(key)
                    alerts.append(
                        AlertItem(
                            title="DDL 已到截止时间",
                            body=f"{task.title}（{task.due}）",
                            kind="ddl_due",
                            task_id=task.id,
                        )
                    )

        # 2. Course reminders (today)
        today = ref.date()
        weekday = today.isoweekday()
        week_num: Optional[int] = None
        if semester_start:
            try:
                sem_d = datetime.strptime(semester_start, "%Y-%m-%d").date()
                delta = (today - sem_d).days
                if delta >= 0:
                    week_num = delta // 7 + 1
            except ValueError:
                week_num = None

        for course in courses:
            if course.weekday != weekday or not course.matches_week(week_num):
                continue
            try:
                h, m = map(int, course.start_time.split(":"))
            except ValueError:
                continue
            start_dt = datetime.combine(today, time(h, m))
            diff_min = (start_dt - ref).total_seconds() / 60.0
            if 0 < diff_min <= course_before_min:
                key = f"course:{course.id}:{today.isoformat()}:{course.start_time}"
                if key not in self._sent_keys:
                    self._sent_keys.add(key)
                    mins_left = max(1, int(round(diff_min)))
                    loc = f" · {course.location}" if course.location else ""
                    alerts.append(
                        AlertItem(
                            title=f"上课提醒 · {mins_left} 分钟后开始",
                            body=f"{course.name}（{course.start_time}{loc}）",
                            kind="course",
                        )
                    )

        return alerts
