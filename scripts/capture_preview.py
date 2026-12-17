"""Render Light & Dark frosted-glass widget previews into docs/preview.png."""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from glass_ddl.models import DUE_FMT  # noqa: E402
from glass_ddl.storage import ConfigStore, TaskStore  # noqa: E402
from glass_ddl.ui.main_window import FloatingDDLWindow  # noqa: E402


def _seed_tasks(store: TaskStore) -> None:
    now = datetime.now()
    t_overdue = (now - timedelta(hours=2, minutes=15)).strftime(DUE_FMT)
    t_today = (now + timedelta(hours=5, minutes=40)).strftime(DUE_FMT)
    t_soon = (now + timedelta(days=2, hours=3)).strftime(DUE_FMT)
    t_later = (now + timedelta(days=6)).strftime(DUE_FMT)

    store.add_task("提交算法实验报告", due=t_overdue, tag="red", note="CS204 · PDF 终稿")
    store.add_task("组会 Slides 终审", due=t_today, tag="orange", note="下午四点前发群里")
    store.add_task("数据标注阶段验收", due=t_soon, tag="blue", note="核对 500 条样本")
    store.add_task("整理 GitHub README 文档", due=t_later, tag="purple")
    t_done = store.add_task("配置 Python 桌面悬浮环境", due=t_today, tag="green")
    store.set_completed(t_done.id, True)


def _render_theme(theme: str, tmp_dir: Path, out_path: Path, show_composer: bool = False) -> None:
    store = TaskStore(tmp_dir / theme)
    _seed_tasks(store)
    cfg_store = ConfigStore(tmp_dir / theme)
    cfg = cfg_store.load()
    cfg["theme"] = theme
    cfg["width"] = 392
    cfg["height"] = 580 if show_composer else 510
    cfg_store.save(cfg)

    win = FloatingDDLWindow(store=store, config_store=cfg_store, enable_tray=False)
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    if show_composer:
        win.open_add_composer()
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
        _render_theme("light", tmp_path, light_png, show_composer=False)
        _render_theme("dark", tmp_path, dark_png, show_composer=True)

        im_light = Image.open(light_png).convert("RGBA")
        im_dark = Image.open(dark_png).convert("RGBA")

        pad = 36
        gap = 28
        w = pad * 2 + im_light.width + gap + im_dark.width
        h = pad * 2 + max(im_light.height, im_dark.height)

        # Subtle macOS-style soft gradient backdrop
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
