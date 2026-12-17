"""Unit tests for GlassDDL models, recurrence, timetable, reminders, storage, and CLI."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path

from glass_ddl import win_desktop
from glass_ddl.cli import main as cli_main
from glass_ddl.models import (
    Task,
    countdown_info,
    next_due_for_repeat,
    parse_due,
    smart_parse_quick_input,
    sort_tasks,
)
from glass_ddl.reminders import ReminderEngine
from glass_ddl.storage import ConfigStore, DEFAULT_CONFIG, TaskStore
from glass_ddl.timetable import (
    CourseItem,
    TimetableStore,
    export_sample_csv,
    export_sample_ics,
    import_csv,
    import_ics,
    import_json,
    parse_weeks_expr,
)


class TestModels(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 17, 10, 0)

    def test_parse_due_variants(self) -> None:
        self.assertIsNone(parse_due(None, self.now))
        self.assertIsNone(parse_due("", self.now))
        self.assertIsNone(parse_due("无", self.now))
        self.assertEqual(parse_due("2026-12-20 18:30", self.now), "2026-12-20 18:30")
        self.assertEqual(parse_due("2026-12-20", self.now), "2026-12-20 23:59")
        self.assertEqual(parse_due("+2h", self.now), "2026-12-17 12:00")
        self.assertEqual(parse_due("+3d", self.now), "2026-12-20 10:00")
        self.assertEqual(parse_due("今天 20:00", self.now), "2026-12-17 20:00")
        self.assertEqual(parse_due("明天", self.now), "2026-12-18 23:59")
        self.assertEqual(parse_due("12-25", self.now), "2026-12-25 23:59")
        with self.assertRaises(ValueError):
            parse_due("not-a-date", self.now)

    def test_next_due_for_repeat(self) -> None:
        # 2026-12-18 is Friday -> weekdays jumps to Monday 2026-12-21
        fri = datetime(2026, 12, 18, 9, 0)
        self.assertEqual(
            next_due_for_repeat("2026-12-18 18:00", "daily", fri),
            "2026-12-19 18:00",
        )
        self.assertEqual(
            next_due_for_repeat("2026-12-18 18:00", "weekdays", fri),
            "2026-12-21 18:00",
        )
        self.assertEqual(
            next_due_for_repeat("2026-12-18 18:00", "weekly", fri),
            "2026-12-25 18:00",
        )
        # Jan 31 -> Feb 28 (non-leap year 2026)
        jan = datetime(2026, 1, 31, 9, 0)
        self.assertEqual(
            next_due_for_repeat("2026-01-31 12:00", "monthly", jan),
            "2026-02-28 12:00",
        )
        self.assertIsNone(next_due_for_repeat("2026-12-18 18:00", "none", fri))

    def test_countdown_info(self) -> None:
        overdue = Task(title="A", due="2026-12-17 08:00")
        self.assertEqual(countdown_info(overdue, self.now), ("已逾期 2h", "overdue"))

        urgent = Task(title="B", due="2026-12-17 15:30")
        self.assertEqual(countdown_info(urgent, self.now), ("剩 5h 30m", "urgent"))

        soon = Task(title="C", due="2026-12-19 10:00")
        self.assertEqual(countdown_info(soon, self.now), ("剩 2 天", "soon"))

        normal = Task(title="D", due="2026-12-25 10:00")
        self.assertEqual(countdown_info(normal, self.now), ("剩 8 天", "normal"))

        no_ddl = Task(title="E", due=None)
        self.assertEqual(countdown_info(no_ddl, self.now), ("无截止", "none"))

        done = Task(title="F", due="2026-12-17 08:00", completed=True)
        self.assertEqual(countdown_info(done, self.now), ("已完成", "done"))

    def test_sort_tasks(self) -> None:
        t_noddl = Task(title="No DDL", due=None, created_at="2026-12-17 09:00")
        t_late = Task(title="Late", due="2026-12-20 12:00", created_at="2026-12-17 09:00")
        t_early = Task(title="Early", due="2026-12-17 18:00", created_at="2026-12-17 09:00")
        t_done = Task(
            title="Done",
            due="2026-12-17 10:00",
            completed=True,
            completed_at="2026-12-17 09:30",
        )
        t_starred = Task(title="Starred", due="2026-12-28 10:00", starred=True, created_at="2026-12-17 09:00")
        ordered = sort_tasks([t_done, t_noddl, t_late, t_early, t_starred])
        self.assertEqual([t.title for t in ordered], ["Starred", "Early", "Late", "No DDL", "Done"])

    def test_smart_parse_quick_input(self) -> None:
        parsed = smart_parse_quick_input("明天 18:00 交实验报告 #red 每周", now=self.now)
        self.assertEqual(parsed["title"], "交实验报告")
        self.assertEqual(parsed["due"], "2026-12-18 18:00")
        self.assertEqual(parsed["tag"], "red")
        self.assertEqual(parsed["repeat"], "weekly")


class TestTimetableAndReminders(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_weeks_expr(self) -> None:
        self.assertEqual(parse_weeks_expr("1-4"), [1, 2, 3, 4])
        self.assertEqual(parse_weeks_expr("1-6单"), [1, 3, 5])
        self.assertEqual(parse_weeks_expr("2-6双"), [2, 4, 6])
        self.assertEqual(parse_weeks_expr("1, 3-5"), [1, 3, 4, 5])
        self.assertEqual(parse_weeks_expr(""), [])

    def test_import_csv_ics_json_and_store(self) -> None:
        csv_file = self.tmp_path / "sample.csv"
        export_sample_csv(csv_file)
        csv_courses = import_csv(csv_file)
        self.assertEqual(len(csv_courses), 4)
        self.assertEqual(csv_courses[0].name, "机器学习")
        self.assertEqual(csv_courses[0].weekday, 1)

        ics_file = self.tmp_path / "sample.ics"
        export_sample_ics(ics_file)
        ics_courses = import_ics(ics_file)
        self.assertEqual(len(ics_courses), 1)
        self.assertEqual(ics_courses[0].name, "机器学习")
        self.assertEqual(ics_courses[0].teacher, "张老师")

        json_file = self.tmp_path / "sample.json"
        json_file.write_text(
            json.dumps([{"name": "编译原理", "weekday": "周二", "start_time": "14:00", "end_time": "15:40", "weeks": "1-8"}], ensure_ascii=False),
            encoding="utf-8",
        )
        json_courses = import_json(json_file)
        self.assertEqual(len(json_courses), 1)
        self.assertEqual(json_courses[0].weekday, 2)

        store = TimetableStore(self.tmp_path)
        store.replace_all(csv_courses)
        # 2026-12-14 is Monday; week 1 -> Friday 2026-12-18 (week 1 odd -> no 周五双周课)
        mon = date(2026, 12, 14)
        fri_w1 = date(2026, 12, 18)
        fri_w2 = date(2026, 12, 25)
        self.assertEqual(len(store.courses_for_day(mon, "2026-12-14")), 1)
        self.assertEqual(len(store.courses_for_day(fri_w1, "2026-12-14")), 0)
        self.assertEqual(len(store.courses_for_day(fri_w2, "2026-12-14")), 1)

    def test_reminder_engine_deduplication(self) -> None:
        engine = ReminderEngine()
        now = datetime(2026, 12, 17, 13, 45)  # Thursday
        tasks = [
            Task(title="Soon DDL", due="2026-12-17 14:05"),
            Task(title="Muted DDL", due="2026-12-17 14:05", remind_before_min=-1),
            Task(title="Done DDL", due="2026-12-17 14:05", completed=True),
        ]
        courses = [
            CourseItem(name="算法课", weekday=4, start_time="13:55", end_time="15:35", location="电院3-201")
        ]
        alerts1 = engine.check_due_alerts(tasks, courses, now, ddl_before_min=30, course_before_min=15)
        self.assertEqual(len(alerts1), 2)
        self.assertEqual({a.kind for a in alerts1}, {"ddl_soon", "course"})

        # Subsequent tick in the same window must not duplicate
        alerts2 = engine.check_due_alerts(tasks, courses, now, ddl_before_min=30, course_before_min=15)
        self.assertEqual(alerts2, [])


class TestStorageAndCLI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self._old_home = os.environ.get("GLASS_DDL_HOME")
        os.environ["GLASS_DDL_HOME"] = str(self.tmp_path)

    def tearDown(self) -> None:
        if self._old_home is None:
            os.environ.pop("GLASS_DDL_HOME", None)
        else:
            os.environ["GLASS_DDL_HOME"] = self._old_home
        self._tmp.cleanup()

    def test_task_store_crud_and_repeat(self) -> None:
        store = TaskStore(self.tmp_path)
        t1 = store.add_task("每日英语听力", due="2099-01-01 20:00", tag="purple", repeat="daily")
        t2 = store.add_task("买咖啡豆", due=None, tag="green")

        done_task, nxt = store.complete_with_repeat(t1.id[:4])
        self.assertTrue(done_task.completed)
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt.due, "2099-01-02 20:00")
        self.assertEqual(nxt.repeat, "daily")

        focused = store.increment_focus(nxt.id)
        self.assertEqual(focused.focus_sessions, 1)

        starred = store.toggle_star(nxt.id)
        self.assertTrue(starred.starred)
        snoozed = store.snooze_task(nxt.id, 60, now=datetime(2099, 1, 2, 19, 0))
        self.assertEqual(snoozed.due, "2099-01-02 21:00")

        t_sub = store.add_task("论文终稿", subtasks=[{"text": "排版", "done": False}])
        t_sub = store.toggle_subtask(t_sub.id, 0)
        self.assertTrue(t_sub.subtasks[0]["done"])
        store.delete_task(t_sub.id)

        removed = store.clear_completed()
        self.assertEqual(removed, 1)
        deleted = store.delete_task(t2.id)
        self.assertEqual(deleted.id, t2.id)

    def test_config_store(self) -> None:
        self.assertFalse(DEFAULT_CONFIG["pinned"])
        cfg_store = ConfigStore(self.tmp_path)
        cfg = cfg_store.load()
        self.assertEqual(cfg["theme"], "light")
        self.assertFalse(cfg["pinned"])
        cfg["theme"] = "dark"
        cfg["opacity"] = 0.86
        cfg_store.save(cfg)
        reloaded = cfg_store.load()
        self.assertEqual(reloaded["theme"], "dark")
        self.assertAlmostEqual(reloaded["opacity"], 0.86)

    def test_autostart_command_and_cli_status(self) -> None:
        exe_path = self.tmp_path / "GlassDDL.exe"
        cmd = win_desktop.get_autostart_command(exe_path)
        self.assertEqual(cmd, f'"{exe_path.resolve()}"')

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["autostart", "status"])
        self.assertEqual(rc, 0)
        self.assertIn("开机自启状态", buf.getvalue())

    def test_cli_flow_and_timetable(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["add", "准备组会 PPT", "-d", "2099-05-01 18:00", "-t", "orange", "-r", "weekly"])
        self.assertEqual(rc, 0)
        self.assertIn("已添加", buf.getvalue())

        store = TaskStore(self.tmp_path)
        tid = store.list_tasks("pending")[0].id

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli_main(["done", tid[:5]]), 0)
        self.assertIn("已自动生成下一期", buf.getvalue())
        self.assertEqual(len(store.list_tasks("pending")), 1)

        sample_csv = self.tmp_path / "tt.csv"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli_main(["timetable", "sample", str(sample_csv)]), 0)
            self.assertEqual(cli_main(["timetable", "import", str(sample_csv), "--replace"]), 0)
            self.assertEqual(cli_main(["timetable", "today"]), 0)
            self.assertEqual(cli_main(["quick", "明天 19:00 写周报 #purple 每周"]), 0)
            q_id = store.list_tasks("pending")[0].id
            self.assertEqual(cli_main(["star", q_id[:4]]), 0)
            self.assertEqual(cli_main(["snooze", q_id[:4], "30"]), 0)


if __name__ == "__main__":
    unittest.main()
