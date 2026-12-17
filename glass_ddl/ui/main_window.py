"""Main floating Apple-style frosted-glass desktop widget window."""

from __future__ import annotations

import sys
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import win_desktop
from ..models import Task, countdown_info
from ..storage import ConfigStore, TaskStore
from .theme import build_stylesheet
from .widgets import TaskComposer, TaskRowWidget

_WEEKDAYS_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_OPACITY_STEPS = (0.96, 0.86, 0.74)
_SINGLE_INSTANCE_KEY = "GlassDDL_SingleInstance_v1"


def create_app_icon() -> QIcon:
    """Paint a crisp Apple-style rounded-square app icon in memory."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0.0, QColor("#3898FF"))
    grad.setColorAt(1.0, QColor("#0066E6"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(grad)
    painter.drawRoundedRect(4, 4, 56, 56, 15, 15)

    painter.setPen(QPen(QColor("#FFFFFF"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawLine(19, 33, 28, 42)
    painter.drawLine(28, 42, 46, 22)
    painter.end()
    return QIcon(pixmap)


class FloatingDDLWindow(QWidget):
    """Frameless, translucent, draggable Apple-style desktop schedule & DDL widget."""

    def __init__(
        self,
        store: Optional[TaskStore] = None,
        config_store: Optional[ConfigStore] = None,
        enable_tray: bool = True,
    ) -> None:
        super().__init__()
        self.store = store or TaskStore()
        self.config_store = config_store or ConfigStore(self.store.base_dir)
        self.cfg = self.config_store.load()
        self._current_filter = "pending"
        self._drag_offset: Optional[QPoint] = None
        self._task_rows: list[TaskRowWidget] = []
        self._tray: Optional[QSystemTrayIcon] = None
        self._watcher: Optional[QFileSystemWatcher] = None

        self._setup_window_flags()
        self._build_ui()
        self._apply_theme(reload=False)
        self._restore_geometry()
        self._setup_shortcuts()
        self._setup_timers_and_watcher()
        if enable_tray:
            self._setup_tray()

        self.reload_tasks()
        self._apply_collapsed_state()

    def _setup_window_flags(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.cfg.get("pinned", False):
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags |= Qt.WindowStaysOnBottomHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowOpacity(float(self.cfg.get("opacity", 0.96)))
        self.setWindowTitle("GlassDDL")

    def _apply_win_desktop_layer(self) -> None:
        if self.testAttribute(Qt.WA_DontShowOnScreen):
            return
        pinned = bool(self.cfg.get("pinned", False))
        win_desktop.apply_window_layer(int(self.winId()), pinned)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_win_desktop_layer()
        QTimer.singleShot(0, self._apply_win_desktop_layer)

    def nativeEvent(self, eventType, message):  # noqa: N802, N803
        if (
            not self.cfg.get("pinned", False)
            and not self.testAttribute(Qt.WA_DontShowOnScreen)
            and eventType == b"windows_generic_MSG"
        ):
            win_desktop.enforce_bottom_on_pos_changing(int(message))
        return super().nativeEvent(eventType, message)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self.card = QFrame(self)
        self.card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 68))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 15, 16, 15)
        card_layout.setSpacing(11)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.date_label = QLabel(self._format_today(), self.card)
        self.date_label.setObjectName("dateSubtitle")
        title_col.addWidget(self.date_label)

        title_row = QHBoxLayout()
        title_row.setSpacing(7)
        self.header_title = QLabel("日程 & DDL", self.card)
        self.header_title.setObjectName("headerTitle")
        title_row.addWidget(self.header_title)

        self.count_pill = QLabel("0", self.card)
        self.count_pill.setObjectName("countPill")
        title_row.addWidget(self.count_pill)
        title_row.addStretch(1)
        title_col.addLayout(title_row)

        header.addLayout(title_col, 1)

        # Control buttons
        controls = QHBoxLayout()
        controls.setSpacing(2)

        self.pin_btn = QPushButton("桌", self.card)
        self.pin_btn.setObjectName("iconBtn")
        self.pin_btn.setToolTip("当前：仅贴桌面显示（点击切换为顶层置顶）")
        self.pin_btn.setCursor(Qt.PointingHandCursor)
        self.pin_btn.clicked.connect(self.toggle_pinned)
        controls.addWidget(self.pin_btn)

        self.theme_btn = QPushButton("☀", self.card)
        self.theme_btn.setObjectName("iconBtn")
        self.theme_btn.setToolTip("切换浅色 / 深色毛玻璃主题")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self.toggle_theme)
        controls.addWidget(self.theme_btn)

        self.opacity_btn = QPushButton("96%", self.card)
        self.opacity_btn.setObjectName("opacityBtn")
        self.opacity_btn.setToolTip("循环切换窗口透明度")
        self.opacity_btn.setCursor(Qt.PointingHandCursor)
        self.opacity_btn.clicked.connect(self.cycle_opacity)
        controls.addWidget(self.opacity_btn)

        self.collapse_btn = QPushButton("−", self.card)
        self.collapse_btn.setObjectName("iconBtn")
        self.collapse_btn.setToolTip("折叠 / 展开列表")
        self.collapse_btn.setCursor(Qt.PointingHandCursor)
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        controls.addWidget(self.collapse_btn)

        self.hide_btn = QPushButton("×", self.card)
        self.hide_btn.setObjectName("iconBtn")
        self.hide_btn.setToolTip("最小化到托盘（右键托盘可退出）")
        self.hide_btn.setCursor(Qt.PointingHandCursor)
        self.hide_btn.clicked.connect(self._on_close_or_hide)
        controls.addWidget(self.hide_btn)

        header.addLayout(controls)
        card_layout.addLayout(header)

        # Collapsed summary pill (only shown when collapsed)
        self.collapsed_summary = QLabel("暂无待办 DDL", self.card)
        self.collapsed_summary.setObjectName("collapsedSummary")
        self.collapsed_summary.setWordWrap(True)
        self.collapsed_summary.hide()
        card_layout.addWidget(self.collapsed_summary)

        # Body container (hidden when collapsed)
        self.body_widget = QWidget(self.card)
        body_layout = QVBoxLayout(self.body_widget)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(10)

        # Segmented filter bar
        seg_track = QFrame(self.body_widget)
        seg_track.setObjectName("segmentedTrack")
        seg_layout = QHBoxLayout(seg_track)
        seg_layout.setContentsMargins(2, 2, 2, 2)
        seg_layout.setSpacing(2)

        self.filter_group = QButtonGroup(self)
        self.filter_buttons: dict[str, QPushButton] = {}
        for key, label in (("pending", "待办"), ("done", "已完成"), ("all", "全部")):
            btn = QPushButton(label, seg_track)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self._set_filter(k))
            self.filter_group.addButton(btn)
            self.filter_buttons[key] = btn
            seg_layout.addWidget(btn, 1)
        self.filter_buttons["pending"].setChecked(True)
        body_layout.addWidget(seg_track)

        # Scrollable task area
        self.scroll_area = QScrollArea(self.body_widget)
        self.scroll_area.setObjectName("taskScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.task_container = QWidget()
        self.task_container.setObjectName("taskContainer")
        self.task_list_layout = QVBoxLayout(self.task_container)
        self.task_list_layout.setContentsMargins(0, 0, 2, 0)
        self.task_list_layout.setSpacing(7)
        self.task_list_layout.addStretch(1)

        self.scroll_area.setWidget(self.task_container)
        body_layout.addWidget(self.scroll_area, 1)

        # Composer (hidden by default)
        self.composer = TaskComposer(self.body_widget)
        self.composer.hide()
        self.composer.submitted.connect(self._on_composer_submitted)
        self.composer.cancelled.connect(self._close_composer)
        body_layout.addWidget(self.composer)

        # Bottom action bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(8)
        self.add_bar_btn = QPushButton("+ 添加日程 / DDL", self.body_widget)
        self.add_bar_btn.setObjectName("addBarBtn")
        self.add_bar_btn.setCursor(Qt.PointingHandCursor)
        self.add_bar_btn.clicked.connect(self.open_add_composer)
        bottom_bar.addWidget(self.add_bar_btn, 1)

        self.clear_done_btn = QPushButton("清理已完成", self.body_widget)
        self.clear_done_btn.setObjectName("clearDoneBtn")
        self.clear_done_btn.setCursor(Qt.PointingHandCursor)
        self.clear_done_btn.clicked.connect(self._on_clear_done)
        self.clear_done_btn.hide()
        bottom_bar.addWidget(self.clear_done_btn)

        body_layout.addLayout(bottom_bar)
        card_layout.addWidget(self.body_widget, 1)

        self._update_control_states()

    @staticmethod
    def _format_today() -> str:
        now = datetime.now()
        return f"{now.month}月{now.day}日 {_WEEKDAYS_ZH[now.weekday()]}"

    def _apply_theme(self, reload: bool = True) -> None:
        theme = self.cfg.get("theme", "light")
        self.setStyleSheet(build_stylesheet(theme))
        self.theme_btn.setText("☾" if theme == "dark" else "☀")
        if reload:
            self.reload_tasks()

    def _update_control_states(self) -> None:
        pinned = bool(self.cfg.get("pinned", False))
        self.pin_btn.setText("顶" if pinned else "桌")
        self.pin_btn.setToolTip(
            "当前：顶层置顶显示（点击切回仅贴桌面）"
            if pinned
            else "当前：仅贴桌面显示（点击切换为顶层置顶）"
        )
        self.pin_btn.setProperty("active", "true" if pinned else "false")
        self.pin_btn.style().unpolish(self.pin_btn)
        self.pin_btn.style().polish(self.pin_btn)

        opacity_pct = int(round(float(self.cfg.get("opacity", 0.96)) * 100))
        self.opacity_btn.setText(f"{opacity_pct}%")

        collapsed = bool(self.cfg.get("collapsed", False))
        self.collapse_btn.setText("+" if collapsed else "−")

    def _restore_geometry(self) -> None:
        width = int(self.cfg.get("width") or 392)
        height = int(self.cfg.get("height") or 540)
        self.resize(width, height)

        screens = QApplication.screens()
        union = QRect()
        for scr in screens:
            union = union.united(scr.availableGeometry())

        x = self.cfg.get("x")
        y = self.cfg.get("y")
        if isinstance(x, int) and isinstance(y, int):
            if not union.isNull():
                min_x = union.left()
                max_x = max(min_x, union.right() - width + 1)
                min_y = union.top()
                max_y = max(min_y, union.bottom() - min(height, 160) + 1)
                x = max(min_x, min(x, max_x))
                y = max(min_y, min(y, max_y))
            self.move(x, y)
            return

        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.move(avail.right() - width - 24, avail.top() + 36)

    def _save_config(self) -> None:
        self.cfg["x"] = self.x()
        self.cfg["y"] = self.y()
        if not self.cfg.get("collapsed", False):
            self.cfg["width"] = self.width()
            self.cfg["height"] = self.height()
        self.config_store.save(self.cfg)

    def _setup_shortcuts(self) -> None:
        new_sc = QShortcut(QKeySequence("Ctrl+N"), self)
        new_sc.activated.connect(self.open_add_composer)
        esc_sc = QShortcut(QKeySequence("Escape"), self)
        esc_sc.activated.connect(self._close_composer)

    def _setup_timers_and_watcher(self) -> None:
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(30_000)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()

        self._reload_debounce = QTimer(self)
        self._reload_debounce.setSingleShot(True)
        self._reload_debounce.setInterval(150)
        self._reload_debounce.timeout.connect(self.reload_tasks)

        self._watcher = QFileSystemWatcher(self)
        self._watcher.addPath(str(self.store.base_dir))
        if self.store.file_path.exists():
            self._watcher.addPath(str(self.store.file_path))
        self._watcher.directoryChanged.connect(lambda _p: self._reload_debounce.start())
        self._watcher.fileChanged.connect(lambda _p: self._reload_debounce.start())

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = create_app_icon()
        self.setWindowIcon(icon)
        self._tray = QSystemTrayIcon(icon, self)
        self._tray.setToolTip("GlassDDL · 桌面日程与 DDL")

        menu = QMenu()
        show_act = QAction("显示 / 隐藏窗口", menu)
        show_act.triggered.connect(self._toggle_visibility)
        menu.addAction(show_act)

        add_act = QAction("添加日程 / DDL", menu)
        add_act.triggered.connect(self._tray_add_task)
        menu.addAction(add_act)

        pin_act = QAction("切换置顶 / 仅贴桌面", menu)
        pin_act.triggered.connect(self.toggle_pinned)
        menu.addAction(pin_act)

        if win_desktop.IS_WINDOWS:
            self.autostart_act = QAction("开机自动启动", menu)
            self.autostart_act.setCheckable(True)
            self.autostart_act.setChecked(win_desktop.is_autostart_enabled())
            self.autostart_act.triggered.connect(self._on_toggle_autostart)
            menu.addAction(self.autostart_act)

        menu.addSeparator()
        quit_act = QAction("退出 GlassDDL", menu)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(quit_act)

        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _on_toggle_autostart(self, checked: bool) -> None:
        win_desktop.set_autostart(checked)
        if hasattr(self, "autostart_act"):
            self.autostart_act.setChecked(win_desktop.is_autostart_enabled())

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._toggle_visibility()

    def _toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def _tray_add_task(self) -> None:
        if not self.isVisible():
            self.show()
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        self.raise_()
        self.activateWindow()
        self.open_add_composer()

    def _on_close_or_hide(self) -> None:
        self._save_config()
        if self._tray is not None and self._tray.isVisible():
            self.hide()
        else:
            self.close()

    def _quit_app(self) -> None:
        self._save_config()
        if self._tray is not None:
            self._tray.hide()
        QApplication.quit()

    def _on_tick(self) -> None:
        self.date_label.setText(self._format_today())
        for row in self._task_rows:
            row.refresh_countdown()

    def _set_filter(self, status: str) -> None:
        self._current_filter = status
        self.reload_tasks()

    def reload_tasks(self) -> None:
        """Reload tasks from disk and re-render list, counts, and collapsed summary."""
        if self._watcher is not None and self.store.file_path.exists():
            watch_path = str(self.store.file_path)
            if watch_path not in self._watcher.files():
                self._watcher.addPath(watch_path)

        all_tasks = self.store.list_tasks("all")
        pending_tasks = [t for t in all_tasks if not t.completed]
        done_tasks = [t for t in all_tasks if t.completed]

        self.count_pill.setText(f"{len(pending_tasks)} 待办")
        self.filter_buttons["pending"].setText(f"待办 {len(pending_tasks)}")
        self.filter_buttons["done"].setText(f"已完成 {len(done_tasks)}")
        self.filter_buttons["all"].setText(f"全部 {len(all_tasks)}")

        if pending_tasks:
            nxt = pending_tasks[0]
            label, _ = countdown_info(nxt)
            self.collapsed_summary.setText(f"下一项：{nxt.title}  ·  {label}")
        else:
            self.collapsed_summary.setText("暂无待办 DDL，保持好心情")

        self.clear_done_btn.setVisible(
            bool(done_tasks) and self._current_filter in ("done", "all")
        )

        if self._current_filter == "pending":
            visible = pending_tasks
        elif self._current_filter == "done":
            visible = done_tasks
        else:
            visible = all_tasks

        self._render_task_list(visible)

    def _render_task_list(self, tasks: list[Task]) -> None:
        while self.task_list_layout.count() > 0:
            item = self.task_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._task_rows.clear()

        theme = self.cfg.get("theme", "light")
        if not tasks:
            empty_box = QWidget(self.task_container)
            empty_layout = QVBoxLayout(empty_box)
            empty_layout.setContentsMargins(12, 42, 12, 42)
            empty_layout.setSpacing(4)
            msg = "一切井然有序" if self._current_filter != "done" else "还没有已完成的日程"
            sub = "点击下方按钮添加新日程或 DDL" if self._current_filter != "done" else "完成后会汇总在这里"
            t_lbl = QLabel(msg, empty_box)
            t_lbl.setObjectName("emptyStateTitle")
            t_lbl.setAlignment(Qt.AlignCenter)
            s_lbl = QLabel(sub, empty_box)
            s_lbl.setObjectName("emptyStateSub")
            s_lbl.setAlignment(Qt.AlignCenter)
            empty_layout.addWidget(t_lbl)
            empty_layout.addWidget(s_lbl)
            self.task_list_layout.addWidget(empty_box)
            self.task_list_layout.addStretch(1)
            return

        for task in tasks:
            row = TaskRowWidget(task, theme_name=theme, parent=self.task_container)
            row.toggled.connect(self._on_task_toggled)
            row.deleted.connect(self._on_task_deleted)
            row.edit_requested.connect(self._on_task_edit_requested)
            self._task_rows.append(row)
            self.task_list_layout.addWidget(row)

        self.task_list_layout.addStretch(1)

    def open_add_composer(self) -> None:
        """Show the inline composer in create mode."""
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        self.add_bar_btn.hide()
        self.composer.open_for_create()

    def _close_composer(self) -> None:
        self.composer.hide()
        self.add_bar_btn.show()

    def _on_task_edit_requested(self, task_id: str) -> None:
        try:
            task = self.store.get_task(task_id)
        except KeyError:
            return
        self.add_bar_btn.hide()
        self.composer.open_for_edit(task)

    def _on_composer_submitted(self, payload: dict) -> None:
        task_id = payload.get("task_id")
        if task_id:
            self.store.update_task(
                task_id,
                title=payload["title"],
                due=payload["due"],
                tag=payload["tag"],
                note=payload["note"],
            )
        else:
            self.store.add_task(
                title=payload["title"],
                due=payload["due"],
                tag=payload["tag"],
                note=payload["note"],
            )
        self._close_composer()
        self.reload_tasks()

    def _on_task_toggled(self, task_id: str) -> None:
        self.store.toggle_task(task_id)
        self.reload_tasks()

    def _on_task_deleted(self, task_id: str) -> None:
        self.store.delete_task(task_id)
        self.reload_tasks()

    def _on_clear_done(self) -> None:
        self.store.clear_completed()
        self.reload_tasks()

    def toggle_theme(self) -> None:
        """Switch between Light and Dark frosted themes."""
        self.cfg["theme"] = "dark" if self.cfg.get("theme") == "light" else "light"
        self._apply_theme()
        self._save_config()

    def toggle_pinned(self) -> None:
        """Toggle between Windows desktop-only layer and always-on-top."""
        pinned = not bool(self.cfg.get("pinned", False))
        self.cfg["pinned"] = pinned
        self.setWindowFlag(Qt.WindowStaysOnTopHint, pinned)
        self.setWindowFlag(Qt.WindowStaysOnBottomHint, not pinned)
        self.show()
        self._apply_win_desktop_layer()
        self._update_control_states()
        self._save_config()

    def cycle_opacity(self) -> None:
        """Cycle through translucent opacity levels."""
        cur = float(self.cfg.get("opacity", 0.96))
        next_val = _OPACITY_STEPS[0]
        for idx, val in enumerate(_OPACITY_STEPS):
            if abs(cur - val) < 0.04:
                next_val = _OPACITY_STEPS[(idx + 1) % len(_OPACITY_STEPS)]
                break
        self.cfg["opacity"] = next_val
        self.setWindowOpacity(next_val)
        self._update_control_states()
        self._save_config()

    def toggle_collapsed(self) -> None:
        """Collapse or expand the task list body."""
        collapsed = not bool(self.cfg.get("collapsed", False))
        if collapsed:
            self.cfg["width"] = self.width()
            self.cfg["height"] = self.height()
        self.cfg["collapsed"] = collapsed
        self._apply_collapsed_state()
        self._update_control_states()
        self._save_config()

    def _apply_collapsed_state(self) -> None:
        collapsed = bool(self.cfg.get("collapsed", False))
        self.body_widget.setVisible(not collapsed)
        self.collapsed_summary.setVisible(collapsed)
        width = int(self.cfg.get("width") or 392)
        if collapsed:
            self.setMinimumHeight(0)
            self.resize(width, 138)
        else:
            height = int(self.cfg.get("height") or 540)
            self.resize(width, max(320, height))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None:
            self._drag_offset = None
            self._save_config()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def _notify_running_instance() -> bool:
    """If another GlassDDL instance is running, wake it and return True."""
    socket = QLocalSocket()
    socket.connectToServer(_SINGLE_INSTANCE_KEY)
    if socket.waitForConnected(250):
        socket.write(b"SHOW")
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def run_app(
    store: Optional[TaskStore] = None,
    config_store: Optional[ConfigStore] = None,
) -> int:
    """Launch the GlassDDL floating desktop application."""
    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        app.setWindowIcon(create_app_icon())

    if _notify_running_instance():
        return 0

    QLocalServer.removeServer(_SINGLE_INSTANCE_KEY)
    server = QLocalServer(app)
    server.listen(_SINGLE_INSTANCE_KEY)

    window = FloatingDDLWindow(store=store, config_store=config_store)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.readyRead.connect(lambda: None)
        window.show()
        window._apply_win_desktop_layer()
        window.raise_()
        conn.deleteLater()

    server.newConnection.connect(_on_new_connection)
    window.show()
    if owns_app:
        return app.exec()
    return 0
