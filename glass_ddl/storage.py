"""Atomic JSON persistence for tasks and window configuration."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from .models import (
    DUE_FMT,
    Task,
    VALID_REPEATS,
    VALID_TAGS,
    next_due_for_repeat,
    now_str,
    parse_due,
    parse_due_datetime,
    sort_tasks,
)


def resolve_data_dir(base_dir: Optional[Path] = None) -> Path:
    """Resolve the storage directory, honoring ``GLASS_DDL_HOME``."""
    if base_dir is not None:
        path = Path(base_dir)
    elif os.environ.get("GLASS_DDL_HOME"):
        path = Path(os.environ["GLASS_DDL_HOME"])
    else:
        path = Path.home() / ".glass_ddl"
    path.mkdir(parents=True, exist_ok=True)
    return path


def atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON atomically using a temporary file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class TaskStore:
    """Manages persistent CRUD operations on ``tasks.json``."""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = resolve_data_dir(base_dir)
        self.file_path = self.base_dir / "tasks.json"

    def load(self) -> list[Task]:
        """Load tasks from disk; returns an empty list if missing or unreadable."""
        if not self.file_path.exists():
            return []
        try:
            raw = self.file_path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        return [Task.from_dict(item) for item in data if isinstance(item, dict)]

    def save(self, tasks: list[Task]) -> None:
        """Atomically persist all tasks to ``tasks.json``."""
        atomic_write_json(self.file_path, [t.to_dict() for t in tasks])

    def list_tasks(self, status: str = "all") -> list[Task]:
        """Return sorted tasks filtered by ``all``, ``pending``, or ``done``."""
        tasks = sort_tasks(self.load())
        if status == "pending":
            return [t for t in tasks if not t.completed]
        if status == "done":
            return [t for t in tasks if t.completed]
        return tasks

    def add_task(
        self,
        title: str,
        due: Optional[str] = None,
        tag: str = "blue",
        note: str = "",
        repeat: str = "none",
        remind_before_min: Optional[int] = None,
        starred: bool = False,
        subtasks: Optional[list[dict[str, Any]]] = None,
    ) -> Task:
        """Create, persist, and return a new Task."""
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("任务标题不能为空")
        normalized_due = parse_due(due) if due else None
        normalized_tag = tag if tag in VALID_TAGS else "blue"
        normalized_repeat = repeat if repeat in VALID_REPEATS else "none"
        task = Task(
            title=clean_title,
            due=normalized_due,
            tag=normalized_tag,
            note=note.strip() if note else "",
            repeat=normalized_repeat,
            remind_before_min=remind_before_min,
            starred=starred,
            subtasks=subtasks or [],
        )
        tasks = self.load()
        tasks.append(task)
        self.save(tasks)
        return task

    def _find_index(self, tasks: list[Task], id_prefix: str) -> int:
        prefix = id_prefix.strip().lower()
        if not prefix:
            raise KeyError("任务 ID 不能为空")
        exact = [i for i, t in enumerate(tasks) if t.id.lower() == prefix]
        if len(exact) == 1:
            return exact[0]
        matches = [i for i, t in enumerate(tasks) if t.id.lower().startswith(prefix)]
        if not matches:
            raise KeyError(f"未找到 ID 为 '{id_prefix}' 的任务")
        if len(matches) > 1:
            raise KeyError(f"ID 前缀 '{id_prefix}' 匹配到多个任务，请提供更多字符")
        return matches[0]

    def get_task(self, id_prefix: str) -> Task:
        """Return a task matching an exact ID or unambiguous ID prefix."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        return tasks[idx]

    def toggle_task(self, id_prefix: str) -> Task:
        """Toggle completion status of the matching task."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        task.completed = not task.completed
        task.completed_at = now_str() if task.completed else None
        self.save(tasks)
        return task

    def set_completed(self, id_prefix: str, completed: bool) -> Task:
        """Explicitly set completion status of the matching task."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        task.completed = bool(completed)
        task.completed_at = now_str() if task.completed else None
        self.save(tasks)
        return task

    def complete_with_repeat(self, id_prefix: str) -> tuple[Task, Optional[Task]]:
        """Complete a task and automatically spawn the next occurrence if recurring."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        task.completed = True
        task.completed_at = now_str()

        next_task: Optional[Task] = None
        if task.repeat in VALID_REPEATS and task.repeat != "none":
            nxt_due = next_due_for_repeat(task.due, task.repeat)
            next_task = Task(
                title=task.title,
                due=nxt_due,
                tag=task.tag,
                note=task.note,
                repeat=task.repeat,
                remind_before_min=task.remind_before_min,
                starred=task.starred,
                subtasks=[{"text": s["text"], "done": False} for s in task.subtasks],
            )
            tasks.append(next_task)

        self.save(tasks)
        return task, next_task

    def increment_focus(self, id_prefix: str) -> Task:
        """Increment Pomodoro focus session count for the matching task."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        task.focus_sessions += 1
        self.save(tasks)
        return task

    def toggle_star(self, id_prefix: str) -> Task:
        """Toggle the starred/pinned status of a task."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        task.starred = not task.starred
        self.save(tasks)
        return task

    def snooze_task(self, id_prefix: str, minutes: int, now: Optional[datetime] = None) -> Task:
        """Push a task's due time forward by ``minutes`` from max(now, current_due)."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        ref = now or datetime.now()
        cur = parse_due_datetime(task.due)
        base = cur if (cur is not None and cur > ref) else ref
        task.due = (base + timedelta(minutes=minutes)).strftime(DUE_FMT)
        self.save(tasks)
        return task

    def toggle_subtask(self, id_prefix: str, index: int) -> Task:
        """Toggle completion status of a subtask at ``index``."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        if 0 <= index < len(task.subtasks):
            task.subtasks[index]["done"] = not bool(task.subtasks[index].get("done", False))
            self.save(tasks)
        return task

    def update_task(
        self,
        id_prefix: str,
        *,
        title: Optional[str] = None,
        due: Optional[str] = "__UNSET__",
        tag: Optional[str] = None,
        note: Optional[str] = None,
        repeat: Optional[str] = None,
        remind_before_min: Any = "__UNSET__",
        starred: Optional[bool] = None,
        subtasks: Optional[list[dict[str, Any]]] = None,
    ) -> Task:
        """Update fields of an existing task and persist."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        task = tasks[idx]
        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ValueError("任务标题不能为空")
            task.title = clean_title
        if due != "__UNSET__":
            task.due = parse_due(due) if due else None
        if tag is not None and tag in VALID_TAGS:
            task.tag = tag
        if note is not None:
            task.note = note.strip()
        if repeat is not None and repeat in VALID_REPEATS:
            task.repeat = repeat
        if remind_before_min != "__UNSET__":
            task.remind_before_min = remind_before_min
        if starred is not None:
            task.starred = bool(starred)
        if subtasks is not None:
            task.subtasks = [
                {"text": str(s.get("text") or "").strip(), "done": bool(s.get("done", False))}
                for s in subtasks
                if isinstance(s, dict) and str(s.get("text") or "").strip()
            ]
        self.save(tasks)
        return task

    def delete_task(self, id_prefix: str) -> Task:
        """Delete a task by ID or prefix and return the deleted task."""
        tasks = self.load()
        idx = self._find_index(tasks, id_prefix)
        removed = tasks.pop(idx)
        self.save(tasks)
        return removed

    def clear_completed(self) -> int:
        """Remove all completed tasks and return the count removed."""
        tasks = self.load()
        remaining = [t for t in tasks if not t.completed]
        removed_count = len(tasks) - len(remaining)
        if removed_count:
            self.save(remaining)
        return removed_count


DEFAULT_CONFIG: dict[str, Any] = {
    "theme": "light",
    "opacity": 0.95,
    "pinned": False,
    "collapsed": False,
    "x": None,
    "y": None,
    "width": 392,
    "height": 540,
    "reminders_enabled": True,
    "remind_before_min": 30,
    "course_remind_min": 15,
    "sound_enabled": True,
    "semester_start": None,
    "focus_minutes": 25,
}


class ConfigStore:
    """Manages persistent UI settings in ``config.json``."""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = resolve_data_dir(base_dir)
        self.file_path = self.base_dir / "config.json"

    def load(self) -> dict[str, Any]:
        """Load UI configuration merged with defaults."""
        cfg = dict(DEFAULT_CONFIG)
        if not self.file_path.exists():
            return cfg
        try:
            data = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cfg
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    cfg[key] = data[key]
        if cfg.get("theme") not in ("light", "dark"):
            cfg["theme"] = "light"
        try:
            cfg["opacity"] = max(0.55, min(1.0, float(cfg.get("opacity", 0.95))))
        except (TypeError, ValueError):
            cfg["opacity"] = 0.95
        try:
            cfg["remind_before_min"] = max(1, int(cfg.get("remind_before_min", 30)))
        except (TypeError, ValueError):
            cfg["remind_before_min"] = 30
        try:
            cfg["course_remind_min"] = max(1, int(cfg.get("course_remind_min", 15)))
        except (TypeError, ValueError):
            cfg["course_remind_min"] = 15
        try:
            cfg["focus_minutes"] = max(1, min(120, int(cfg.get("focus_minutes", 25))))
        except (TypeError, ValueError):
            cfg["focus_minutes"] = 25
        return cfg

    def save(self, cfg: dict[str, Any]) -> None:
        """Atomically persist UI configuration."""
        merged = dict(DEFAULT_CONFIG)
        merged.update(cfg)
        atomic_write_json(self.file_path, merged)
