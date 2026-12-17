"""Render Light (DDL + Focus Island) & Dark (Timetable + Courses) previews into docs/preview.png."""

from __future__ import annotations

import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from glass_ddl.models import DUE_FMT  # noqa: E402
from glass_ddl.storage import ConfigStore, TaskStore  # noqa: E402
from glass_ddl.timetable import CourseItem, TimetableStore  # noqa: E402
from glass_ddl.ui.main_window import FloatingDDLWindow  # noqa: E402


def _seed_tasks(store: TaskStore) -> str:
    now = datetime.now()
    t_overdue = (now - timedelta(hours=2, minutes=15)).strftime(DUE_FMT)
    t_today = (now + timedelta(hours=4, minutes=30)).strftime(DUE_FMT)
    t_soon = (now + timedelta(days=2, hours=3)).strftime(DUE_FMT)
    t_later = (now + timedelta(days=5)).strftime(DUE_FMT)

    t1 = store.add_task(
        "提交算法实验报告",
        due=t_overdue,
        tag="red",
        note="CS204 · PDF 终稿",
        starred=True,
        subtasks=[{"text": "核对实验表格", "done": True}, {"text": "导出 PDF", "done": False}],
    )
    t2 = store.add_task("组会 Slides 终审", due=t_today, tag="orange", note="下午四点前", repeat="weekly")
    store.increment_focus(t2.id)
    store.add_task("数据标注阶段验收", due=t_soon, tag="blue", note="核对 500 条样本")
    t_done = store.add_task("每日英语听力打卡", due=t_later, tag="purple", repeat="daily")
    store.set_completed(t_done.id, True)
    return t2.id


def _seed_timetable(tt_store: TimetableStore) -> None:
    wd = date.today().isoweekday()
    now = datetime.now()
    s1 = (now - timedelta(minutes=25)).strftime("%H:%M")
    e1 = (now + timedelta(minutes=65)).strftime("%H:%M")
    s2 = (now + timedelta(minutes=110)).strftime("%H:%M")
    e2 = (now + timedelta(minutes=210)).strftime("%H:%M")
    s3 = (now + timedelta(hours=5)).strftime("%H:%M")
    e3 = (now + timedelta(hours=6, minutes=40)).strftime("%H:%M")

    tt_store.replace_all(
        [
            CourseItem(name="机器学习与模式识别", weekday=wd, start_time=s1, end_time=e1, location="东上院 102", teacher="张老师", color="blue"),
            CourseItem(name="算法设计与分析", weekday=wd, start_time=s2, end_time=e2, location="电院 3-201", teacher="王老师", color="purple"),
            CourseItem(name="计算机系统结构", weekday=wd, start_time=s3, end_time=e3, location="中院 205", teacher="李老师", color="orange"),
        ]
    )


def _render_card(
    theme: str,
    tmp_dir: Path,
    out_path: Path,
    *,
    show_focus: bool = False,
    timetable_tab: bool = False,
) -> None:
    sub = tmp_dir / theme
    store = TaskStore(sub)
    focus_tid = _seed_tasks(store)
    tt_store = TimetableStore(sub)
    _seed_timetable(tt_store)

    cfg_store = ConfigStore(sub)
    cfg = cfg_store.load()
    cfg["theme"] = theme
    cfg["width"] = 408
    cfg["height"] = 610
    cfg_store.save(cfg)

    win = FloatingDDLWindow(
        store=store,
        config_store=cfg_store,
        timetable_store=tt_store,
        enable_tray=False,
    )
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    if show_focus:
        win.focus_island.start_for_task(focus_tid, "组会 Slides 终审", auto_start=False)
        win._update_control_states()
    if timetable_tab:
        win.filter_buttons["timetable"].setChecked(True)
        win._set_filter("timetable")
    win.show()
    QApplication.processEvents()
    pixmap = win.grab()
    pixmap.save(str(out_path))
    win.close()


def main() -> None:
    app = QApplication(sys.argv)
    docs_dir = ROOT / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        light_png = tmp_path / "light.png"
        dark_png = tmp_path / "dark.png"
        _render_card("light", tmp_path, light_png, show_focus=True, timetable_tab=False)
        _render_card("dark", tmp_path, dark_png, show_focus=False, timetable_tab=True)

        im_light = Image.open(light_png).convert("RGBA")
        im_dark = Image.open(dark_png).convert("RGBA")

        pad = 36
        gap = 28
        w = pad * 2 + im_light.width + gap + im_dark.width
        h = pad * 2 + max(im_light.height, im_dark.height)

        bg = Image.new("RGBA", (w, h), (226, 234, 245, 255))
        draw = ImageDraw.Draw(bg)
        for y in range(h):
            ratio = y / max(1, h - 1)
            r = int(222 - 36 * ratio)
            g = int(232 - 28 * ratio)
            b = int(248 - 18 * ratio)
            draw.line([(0, y), (w, y)], fill=(r, g, b, 255))

        y_light = pad + (max(im_light.height, im_dark.height) - im_light.height) // 2
        y_dark = pad + (max(im_light.height, im_dark.height) - im_dark.height) // 2
        bg.alpha_composite(im_light, (pad, y_light))
        bg.alpha_composite(im_dark, (pad + im_light.width + gap, y_dark))

        out_file = docs_dir / "preview.png"
        bg.convert("RGB").save(out_file, quality=95)
        print(f"Saved preview to {out_file}")

    app.quit()


if __name__ == "__main__":
    main()
