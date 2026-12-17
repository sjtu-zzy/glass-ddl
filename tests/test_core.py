"""Unit tests for GlassDDL models, storage, and CLI."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path

from glass_ddl import win_desktop
from glass_ddl.cli import main as cli_main
from glass_ddl.models import Task, countdown_info, parse_due, sort_tasks
from glass_ddl.storage import ConfigStore, DEFAULT_CONFIG, TaskStore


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
        ordered = sort_tasks([t_done, t_noddl, t_late, t_early])
        self.assertEqual([t.title for t in ordered], ["Early", "Late", "No DDL", "Done"])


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

    def test_task_store_crud(self) -> None:
        store = TaskStore(self.tmp_path)
        t1 = store.add_task("提交实验报告", due="2026-12-20 20:00", tag="red", note="PDF")
        t2 = store.add_task("买咖啡豆", due=None, tag="green")

        all_tasks = store.list_tasks("all")
        self.assertEqual(len(all_tasks), 2)
        self.assertEqual(all_tasks[0].id, t1.id)

        # Prefix toggle & update
        toggled = store.toggle_task(t1.id[:4])
        self.assertTrue(toggled.completed)
        self.assertIsNotNone(toggled.completed_at)

        updated = store.update_task(t2.id[:4], title="买浅烘咖啡豆", due="2026-12-21")
        self.assertEqual(updated.title, "买浅烘咖啡豆")
        self.assertEqual(updated.due, "2026-12-21 23:59")

        removed = store.clear_completed()
        self.assertEqual(removed, 1)
        self.assertEqual(len(store.list_tasks("all")), 1)

        deleted = store.delete_task(t2.id)
        self.assertEqual(deleted.id, t2.id)
        self.assertEqual(store.list_tasks("all"), [])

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

    def test_cli_flow(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["add", "准备组会 PPT", "-d", "+1d", "-t", "orange", "-n", "周五汇报"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("已添加", out)

        store = TaskStore(self.tmp_path)
        tasks = store.list_tasks("pending")
        self.assertEqual(len(tasks), 1)
        tid = tasks[0].id

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["list"])
        self.assertEqual(rc, 0)
        self.assertIn("准备组会 PPT", buf.getvalue())

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli_main(["done", tid[:5]]), 0)
            self.assertEqual(cli_main(["undone", tid[:5]]), 0)
            self.assertEqual(cli_main(["done", tid[:5]]), 0)
            self.assertEqual(cli_main(["clear-done"]), 0)
        self.assertEqual(store.list_tasks("all"), [])


if __name__ == "__main__":
    unittest.main()
