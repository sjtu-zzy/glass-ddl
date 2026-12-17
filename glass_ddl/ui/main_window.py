"""Main floating Apple-style frosted-glass desktop widget window."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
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
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import win_desktop
from ..models import (
    Task,
    VALID_TAGS,
    countdown_info,
    parse_due_datetime,
    smart_parse_quick_input,
)
from ..reminders import ReminderEngine
from ..storage import ConfigStore, TaskStore
from ..timetable import TimetableStore, WEEKDAY_NAMES_ZH, course_status
from .dialogs import SettingsDialog, TimetableDialog
from .notifications import AppleNotificationBanner
from .theme import build_stylesheet
from .widgets import (
    ActivityRingStrip,
    CourseRowWidget,
    FocusIslandWidget,
    TagDotButton,
    TaskComposer,
    TaskRowWidget,
)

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


def _play_gentle_chime() -> None:
    if sys.platform == "win32":
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_OK)
        except Exception:
            pass


class FloatingDDLWindow(QWidget):
    """Frameless, translucent, draggable Apple-style desktop schedule, timetable & DDL widget."""

    def __init__(
        self,
        store: Optional[TaskStore] = None,
        config_store: Optional[ConfigStore] = None,
        timetable_store: Optional[TimetableStore] = None,
        enable_tray: bool = True,
    ) -> None:
        super().__init__()
        self.store = store or TaskStore()
        self.config_store = config_store or ConfigStore(self.store.base_dir)
        self.timetable_store = timetable_store or TimetableStore(self.store.base_dir)
        self.cfg = self.config_store.load()
        self.reminder_engine = ReminderEngine()

        self._current_filter = "pending"
        self._timetable_day_offset = 0
        self._search_query = ""
        self._tag_filter: Optional[str] = None
        self._drag_offset: Optional[QPoint] = None
        self._task_rows: list[TaskRowWidget] = []
        self._course_rows: list[CourseRowWidget] = []
        self._active_banners: list[AppleNotificationBanner] = []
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

        self.reload_all()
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
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(10)

        # Header
        header = QHBoxLayout()
        header.setSpacing(6)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.date_label = QLabel(self._format_today(), self.card)
        self.date_label.setObjectName("dateSubtitle")
        title_col.addWidget(self.date_label)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        self.header_title = QLabel("待办 & 日程", self.card)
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

        self.focus_btn = QPushButton("◎", self.card)
        self.focus_btn.setObjectName("iconBtn")
        self.focus_btn.setToolTip("打开 / 收起番茄专注计时器")
        self.focus_btn.setCursor(Qt.PointingHandCursor)
        self.focus_btn.clicked.connect(self.toggle_focus_island)
        controls.addWidget(self.focus_btn)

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

        self.settings_btn = QPushButton("⋯", self.card)
        self.settings_btn.setObjectName("iconBtn")
        self.settings_btn.setToolTip("提醒、课表周次与开机自启设置")
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.clicked.connect(self.open_settings_dialog)
        controls.addWidget(self.settings_btn)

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

        # Activity Ring Summary Strip
        self.activity_strip = ActivityRingStrip(self.card)
        card_layout.addWidget(self.activity_strip)

        # Dynamic Island Focus Timer
        self.focus_island = FocusIslandWidget(
            focus_minutes=int(self.cfg.get("focus_minutes", 25)),
            parent=self.card,
        )
        self.focus_island.hide()
        self.focus_island.session_completed.connect(self._on_focus_completed)
        self.focus_island.closed.connect(self._on_focus_closed)
        card_layout.addWidget(self.focus_island)

        # Toast feedback banner
        self.toast_label = QLabel(self.card)
        self.toast_label.setObjectName("toastBanner")
        self.toast_label.setWordWrap(True)
        self.toast_label.hide()
        card_layout.addWidget(self.toast_label)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(3200)
        self._toast_timer.timeout.connect(self.toast_label.hide)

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
        body_layout.setSpacing(9)

        # Segmented filter bar
        seg_track = QFrame(self.body_widget)
        seg_track.setObjectName("segmentedTrack")
        seg_layout = QHBoxLayout(seg_track)
        seg_layout.setContentsMargins(2, 2, 2, 2)
        seg_layout.setSpacing(2)

        self.filter_group = QButtonGroup(self)
        self.filter_buttons: dict[str, QPushButton] = {}
        for key, label in (
            ("pending", "待办"),
            ("schedule", "日程"),
            ("done", "已完成"),
            ("all", "全部"),
        ):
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

        # Search + tag filter bar (Ctrl+F)
        self.search_bar = QWidget(self.body_widget)
        search_row = QHBoxLayout(self.search_bar)
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(4)

        self.search_input = QLineEdit(self.search_bar)
        self.search_input.setObjectName("searchInput")
        self.search_input.setPlaceholderText("搜索标题、备注或课程（Esc 关闭）…")
        self.search_input.textChanged.connect(self._on_search_changed)
        search_row.addWidget(self.search_input, 1)

        self._filter_tag_dots: list[TagDotButton] = []
        for tag in VALID_TAGS:
            dot = TagDotButton(tag, self.search_bar)
            dot.clicked.connect(lambda _c=False, t=tag: self._toggle_tag_filter(t))
            self._filter_tag_dots.append(dot)
            search_row.addWidget(dot)

        self.search_bar.hide()
        body_layout.addWidget(self.search_bar)

        # Quick Smart-Add Bar (Ctrl+K)
        self.quick_input = QLineEdit(self.body_widget)
        self.quick_input.setObjectName("searchInput")
        self.quick_input.setPlaceholderText("⚡ 智能速记：如「明天 18:00 交实验报告 #red 每周」（回车添加）")
        self.quick_input.returnPressed.connect(self._on_quick_add_submit)
        self.quick_input.hide()
        body_layout.addWidget(self.quick_input)

        # Day navigation bar (only shown on timetable tab)
        self.day_nav_bar = QFrame(self.body_widget)
        self.day_nav_bar.setObjectName("dayNavBar")
        nav_layout = QHBoxLayout(self.day_nav_bar)
        nav_layout.setContentsMargins(8, 5, 8, 5)
        nav_layout.setSpacing(6)

        prev_day_btn = QPushButton("‹", self.day_nav_bar)
        prev_day_btn.setObjectName("iconBtn")
        prev_day_btn.setCursor(Qt.PointingHandCursor)
        prev_day_btn.clicked.connect(lambda: self._shift_timetable_day(-1))
        nav_layout.addWidget(prev_day_btn)

        self.day_nav_label = QLabel(self.day_nav_bar)
        self.day_nav_label.setObjectName("dayNavLabel")
        self.day_nav_label.setAlignment(Qt.AlignCenter)
        nav_layout.addWidget(self.day_nav_label, 1)

        today_btn = QPushButton("今日", self.day_nav_bar)
        today_btn.setObjectName("presetBtn")
        today_btn.setCursor(Qt.PointingHandCursor)
        today_btn.clicked.connect(self._reset_timetable_day)
        nav_layout.addWidget(today_btn)

        next_day_btn = QPushButton("›", self.day_nav_bar)
        next_day_btn.setObjectName("iconBtn")
        next_day_btn.setCursor(Qt.PointingHandCursor)
        next_day_btn.clicked.connect(lambda: self._shift_timetable_day(1))
        nav_layout.addWidget(next_day_btn)

        self.day_nav_bar.hide()
        body_layout.addWidget(self.day_nav_bar)

        # Scrollable task / timetable area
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
        bottom_bar.setSpacing(6)
        self.add_bar_btn = QPushButton("+ 添加待办", self.body_widget)
        self.add_bar_btn.setObjectName("addBarBtn")
        self.add_bar_btn.setCursor(Qt.PointingHandCursor)
        self.add_bar_btn.clicked.connect(self._on_bottom_primary_action)
        bottom_bar.addWidget(self.add_bar_btn, 1)

        self.manage_tt_btn = QPushButton("管理课表", self.body_widget)
        self.manage_tt_btn.setObjectName("secondaryBtn")
        self.manage_tt_btn.setCursor(Qt.PointingHandCursor)
        self.manage_tt_btn.clicked.connect(self.open_timetable_dialog)
        self.manage_tt_btn.hide()
        bottom_bar.addWidget(self.manage_tt_btn)

        self.clear_done_btn = QPushButton("清理已完成", self.body_widget)
        self.clear_done_btn.setObjectName("clearDoneBtn")
        self.clear_done_btn.setCursor(Qt.PointingHandCursor)
        self.clear_done_btn.clicked.connect(self._on_clear_done)
        self.clear_done_btn.hide()
        bottom_bar.addWidget(self.clear_done_btn)

        self.size_grip = QSizeGrip(self.body_widget)
        bottom_bar.addWidget(self.size_grip, 0, Qt.AlignBottom | Qt.AlignRight)

        body_layout.addLayout(bottom_bar)
        card_layout.addWidget(self.body_widget, 1)

        self._update_control_states()

    def _format_today(self) -> str:
        now = datetime.now()
        return f"{now.month}月{now.day}日 {_WEEKDAYS_ZH[now.weekday()]}"

    def _apply_theme(self, reload: bool = True) -> None:
        theme = self.cfg.get("theme", "light")
        self.setStyleSheet(build_stylesheet(theme))
        self.theme_btn.setText("☾" if theme == "dark" else "☀")
        if reload:
            self.reload_all()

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

        self.focus_btn.setProperty("active", "true" if self.focus_island.isVisible() else "false")
        self.focus_btn.style().unpolish(self.focus_btn)
        self.focus_btn.style().polish(self.focus_btn)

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
        quick_sc = QShortcut(QKeySequence("Ctrl+K"), self)
        quick_sc.activated.connect(self.toggle_quick_add)
        search_sc = QShortcut(QKeySequence("Ctrl+F"), self)
        search_sc.activated.connect(self.toggle_search)
        esc_sc = QShortcut(QKeySequence("Escape"), self)
        esc_sc.activated.connect(self._on_escape)

    def _on_escape(self) -> None:
        if self.composer.isVisible():
            self._close_composer()
        elif self.quick_input.isVisible():
            self.quick_input.clear()
            self.quick_input.hide()
        elif self.search_bar.isVisible():
            self.search_input.clear()
            self._tag_filter = None
            for dot in self._filter_tag_dots:
                dot.setChecked(False)
            self.search_bar.hide()
            self.reload_all()

    def _setup_timers_and_watcher(self) -> None:
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(20_000)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()

        self._reload_debounce = QTimer(self)
        self._reload_debounce.setSingleShot(True)
        self._reload_debounce.setInterval(150)
        self._reload_debounce.timeout.connect(self.reload_all)

        self._watcher = QFileSystemWatcher(self)
        self._watcher.addPath(str(self.store.base_dir))
        for p in (self.store.file_path, self.timetable_store.file_path):
            if p.exists():
                self._watcher.addPath(str(p))
        self._watcher.directoryChanged.connect(lambda _p: self._reload_debounce.start())
        self._watcher.fileChanged.connect(lambda _p: self._reload_debounce.start())

        QTimer.singleShot(3000, self._check_reminders)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = create_app_icon()
        self.setWindowIcon(icon)
        self._tray = QSystemTrayIcon(icon, self)
        self._tray.setToolTip("GlassDDL · 桌面日程、课表与 DDL")

        menu = QMenu()
        show_act = QAction("显示 / 隐藏窗口", menu)
        show_act.triggered.connect(self._toggle_visibility)
        menu.addAction(show_act)

        add_act = QAction("添加日程 / DDL", menu)
        add_act.triggered.connect(self._tray_add_task)
        menu.addAction(add_act)

        tt_act = QAction("导入 / 管理课表", menu)
        tt_act.triggered.connect(self.open_timetable_dialog)
        menu.addAction(tt_act)

        focus_act = QAction("番茄专注模式", menu)
        focus_act.triggered.connect(self.toggle_focus_island)
        menu.addAction(focus_act)

        pin_act = QAction("切换置顶 / 仅贴桌面", menu)
        pin_act.triggered.connect(self.toggle_pinned)
        menu.addAction(pin_act)

        if win_desktop.IS_WINDOWS:
            self.autostart_act = QAction("开机自动启动", menu)
            self.autostart_act.setCheckable(True)
            self.autostart_act.setChecked(win_desktop.is_autostart_enabled())
            self.autostart_act.triggered.connect(self._on_toggle_autostart)
            menu.addAction(self.autostart_act)

        set_act = QAction("偏好设置", menu)
        set_act.triggered.connect(self.open_settings_dialog)
        menu.addAction(set_act)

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
            self._apply_win_desktop_layer()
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

    def show_toast(self, message: str) -> None:
        """Display a transient Apple-style toast pill inside the card."""
        self.toast_label.setText(message)
        self.toast_label.show()
        self._toast_timer.start()

    def _notify_user(self, title: str, body: str, task_id: Optional[str] = None) -> None:
        if self.cfg.get("sound_enabled", True):
            _play_gentle_chime()
        if self._tray is not None and self._tray.isVisible():
            self._tray.showMessage(title, body, QSystemTrayIcon.Information, 6000)
        self.show_toast(f"{title}：{body}")

        banner = AppleNotificationBanner(
            title,
            body,
            task_id=task_id,
            theme_name=self.cfg.get("theme", "light"),
            icon=create_app_icon(),
        )
        banner.snoozed.connect(self._on_snooze_requested)
        banner.dismissed.connect(self._on_banner_dismissed)
        self._active_banners.append(banner)
        banner.show_at_top_right(len(self._active_banners) - 1)

    def _on_banner_dismissed(self, banner: object) -> None:
        if banner in self._active_banners:
            self._active_banners.remove(banner)

    def _check_reminders(self) -> None:
        if not self.cfg.get("reminders_enabled", True):
            return
        alerts = self.reminder_engine.check_due_alerts(
            self.store.load(),
            self.timetable_store.load(),
            ddl_before_min=int(self.cfg.get("remind_before_min", 30)),
            course_before_min=int(self.cfg.get("course_remind_min", 15)),
            semester_start=None,
        )
        for alert in alerts:
            self._notify_user(alert.title, alert.body, task_id=alert.task_id)

    def _on_tick(self) -> None:
        self.date_label.setText(self._format_today())
        for row in self._task_rows:
            row.refresh_countdown()
        for crow in self._course_rows:
            crow.refresh_status()
        self._check_reminders()

    def _set_filter(self, status: str) -> None:
        self._current_filter = status
        self.reload_all()

    def toggle_search(self) -> None:
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        if self.search_bar.isVisible():
            self.search_input.clear()
            self._tag_filter = None
            for dot in self._filter_tag_dots:
                dot.setChecked(False)
            self.search_bar.hide()
            self.reload_all()
        else:
            self.search_bar.show()
            self.search_input.setFocus()

    def _toggle_tag_filter(self, tag: str) -> None:
        self._tag_filter = None if self._tag_filter == tag else tag
        for dot in self._filter_tag_dots:
            dot.setChecked(dot.tag == self._tag_filter)
        self.reload_all()

    def toggle_quick_add(self) -> None:
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        if self.quick_input.isVisible():
            self.quick_input.clear()
            self.quick_input.hide()
        else:
            self.quick_input.show()
            self.quick_input.setFocus()

    def _on_quick_add_submit(self) -> None:
        raw = self.quick_input.text().strip()
        if not raw:
            return
        parsed = smart_parse_quick_input(raw)
        task = self.store.add_task(
            title=parsed["title"],
            due=parsed["due"],
            tag=parsed["tag"],
            repeat=parsed["repeat"],
        )
        self.quick_input.clear()
        self.quick_input.hide()
        cd_label, _ = countdown_info(task)
        self.show_toast(f"⚡ 已速记「{task.title}」({cd_label})")
        self.reload_all()

    def _on_search_changed(self, text: str) -> None:
        self._search_query = text.strip().lower()
        self.reload_all()

    def _shift_timetable_day(self, delta: int) -> None:
        self._timetable_day_offset += delta
        self.reload_all()

    def _reset_timetable_day(self) -> None:
        self._timetable_day_offset = 0
        self.reload_all()

    def reload_tasks(self) -> None:
        """Backward-compatible alias for ``reload_all``."""
        self.reload_all()

    def reload_all(self) -> None:
        """Reload tasks & timetable from disk and refresh all views."""
        if self._watcher is not None:
            for p in (self.store.file_path, self.timetable_store.file_path):
                if p.exists() and str(p) not in self._watcher.files():
                    self._watcher.addPath(str(p))

        self.date_label.setText(self._format_today())

        all_tasks = self.store.list_tasks("all")
        pending_tasks = [t for t in all_tasks if not t.completed]
        done_tasks = [t for t in all_tasks if t.completed]

        today = date.today()
        today_courses = self.timetable_store.courses_for_day(today, None)
        today_tasks = [
            t for t in pending_tasks
            if (dt := parse_due_datetime(t.due)) is not None and dt.date() == today
        ]
        today_schedule_count = len(today_courses) + len(today_tasks)

        overdue_count = sum(
            1 for t in pending_tasks if countdown_info(t)[1] == "overdue"
        )
        focus_total = sum(t.focus_sessions for t in all_tasks)
        self.activity_strip.update_stats(
            done_count=len(done_tasks),
            total_count=len(all_tasks),
            overdue_count=overdue_count,
            today_courses=today_schedule_count,
            focus_total=focus_total,
            theme_name=self.cfg.get("theme", "light"),
        )

        self.count_pill.setText(f"{len(pending_tasks)} 待办")
        self.filter_buttons["pending"].setText(f"待办 {len(pending_tasks)}")
        self.filter_buttons["schedule"].setText(f"日程 {today_schedule_count}")
        self.filter_buttons["done"].setText(f"已完成 {len(done_tasks)}")
        self.filter_buttons["all"].setText(f"全部 {len(all_tasks)}")

        # Collapsed summary: next course + next DDL
        summary_parts: list[str] = []
        nxt_course = self.timetable_store.next_upcoming_course(semester_start=None)
        if nxt_course is not None:
            c_lbl, _ = course_status(nxt_course, today)
            summary_parts.append(f"下节课：{nxt_course.name} ({c_lbl})")
        if pending_tasks:
            nxt = pending_tasks[0]
            label, _ = countdown_info(nxt)
            summary_parts.append(f"DDL：{nxt.title} · {label}")
        self.collapsed_summary.setText(
            "  |  ".join(summary_parts) if summary_parts else "暂无待办 DDL，保持好心情"
        )

        is_sched = self._current_filter == "schedule"
        self.day_nav_bar.setVisible(is_sched)
        self.manage_tt_btn.setVisible(is_sched and not self.composer.isVisible())
        self.clear_done_btn.setVisible(
            (not is_sched) and bool(done_tasks) and self._current_filter in ("done", "all")
        )
        if is_sched:
            self.add_bar_btn.setText("+ 添加日程")
            if not self.composer.isVisible():
                self.add_bar_btn.show()
            self._render_schedule_day(all_tasks)
            return

        self.add_bar_btn.setText("+ 添加待办")
        if not self.composer.isVisible():
            self.add_bar_btn.show()

        if self._current_filter == "pending":
            visible = pending_tasks
        elif self._current_filter == "done":
            visible = done_tasks
        else:
            visible = all_tasks

        if self._search_query:
            q = self._search_query
            visible = [
                t for t in visible
                if q in t.title.lower() or q in t.note.lower()
            ]
        if self._tag_filter:
            visible = [t for t in visible if t.tag == self._tag_filter]

        self._render_task_list(visible)

    def _clear_list_layout(self) -> None:
        while self.task_list_layout.count() > 0:
            item = self.task_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._task_rows.clear()
        self._course_rows.clear()

    def _make_task_row(self, task: Task, theme: str) -> TaskRowWidget:
        row = TaskRowWidget(task, theme_name=theme, parent=self.task_container)
        row.toggled.connect(self._on_task_toggled)
        row.deleted.connect(self._on_task_deleted)
        row.edit_requested.connect(self._on_task_edit_requested)
        row.focus_requested.connect(self._on_row_focus_requested)
        row.star_toggled.connect(self._on_star_toggled)
        row.subtask_toggled.connect(self._on_subtask_toggled)
        row.snooze_requested.connect(self._on_snooze_requested)
        self._task_rows.append(row)
        return row

    def _render_schedule_day(self, all_tasks: list[Task]) -> None:
        self._clear_list_layout()

        target_date = date.today() + timedelta(days=self._timetable_day_offset)
        wd_name = WEEKDAY_NAMES_ZH[target_date.isoweekday()]
        today_tag = " · 今日" if self._timetable_day_offset == 0 else ""
        self.day_nav_label.setText(
            f"{target_date.month}月{target_date.day}日 {wd_name}{today_tag}"
        )

        courses = self.timetable_store.courses_for_day(target_date, None)
        day_tasks: list[tuple[str, Task]] = []
        for t in all_tasks:
            dt = parse_due_datetime(t.due)
            if dt is not None and dt.date() == target_date:
                day_tasks.append((dt.strftime("%H:%M"), t))

        if self._search_query:
            q = self._search_query
            courses = [
                c for c in courses
                if q in c.name.lower() or q in c.location.lower() or q in c.teacher.lower()
            ]
            day_tasks = [
                (tm, t) for tm, t in day_tasks
                if q in t.title.lower() or q in t.note.lower()
            ]
        if self._tag_filter:
            courses = [c for c in courses if c.color == self._tag_filter]
            day_tasks = [(tm, t) for tm, t in day_tasks if t.tag == self._tag_filter]

        merged: list[tuple[str, int, object]] = []
        for c in courses:
            merged.append((c.start_time, 0, c))
        for tm, t in day_tasks:
            merged.append((tm, 1 if not t.completed else 2, t))
        merged.sort(key=lambda item: (item[0], item[1]))

        if not merged:
            empty_box = QWidget(self.task_container)
            empty_layout = QVBoxLayout(empty_box)
            empty_layout.setContentsMargins(12, 42, 12, 42)
            empty_layout.setSpacing(4)
            t_lbl = QLabel("这一天暂无课程或日程", empty_box)
            t_lbl.setObjectName("emptyStateTitle")
            t_lbl.setAlignment(Qt.AlignCenter)
            s_lbl = QLabel("点击下方添加日程，或导入 / 管理课表", empty_box)
            s_lbl.setObjectName("emptyStateSub")
            s_lbl.setAlignment(Qt.AlignCenter)
            empty_layout.addWidget(t_lbl)
            empty_layout.addWidget(s_lbl)
            self.task_list_layout.addWidget(empty_box)
            self.task_list_layout.addStretch(1)
            return

        theme = self.cfg.get("theme", "light")
        for _tm, kind, obj in merged:
            if kind == 0:
                crow = CourseRowWidget(obj, target_date, theme_name=theme, parent=self.task_container)  # type: ignore[arg-type]
                crow.deleted.connect(self._on_course_deleted)
                self._course_rows.append(crow)
                self.task_list_layout.addWidget(crow)
            else:
                self.task_list_layout.addWidget(self._make_task_row(obj, theme))  # type: ignore[arg-type]
        self.task_list_layout.addStretch(1)

    def _render_task_list(self, tasks: list[Task]) -> None:
        self._clear_list_layout()

        theme = self.cfg.get("theme", "light")
        if not tasks:
            empty_box = QWidget(self.task_container)
            empty_layout = QVBoxLayout(empty_box)
            empty_layout.setContentsMargins(12, 42, 12, 42)
            empty_layout.setSpacing(4)
            if self._search_query:
                msg = "没有匹配的日程"
                sub = "试试更换关键词，或按 Esc 清除搜索"
            elif self._current_filter == "done":
                msg = "还没有已完成的日程"
                sub = "完成后会汇总在这里"
            else:
                msg = "一切井然有序"
                sub = "点击下方按钮添加新日程或 DDL"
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
            self.task_list_layout.addWidget(self._make_task_row(task, theme))

        self.task_list_layout.addStretch(1)

    def _on_bottom_primary_action(self) -> None:
        self.open_add_composer()

    def open_add_composer(self) -> None:
        """Show the inline composer in create mode."""
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        default_date: Optional[date] = None
        if self._current_filter == "schedule":
            default_date = date.today() + timedelta(days=self._timetable_day_offset)
        self.add_bar_btn.hide()
        self.manage_tt_btn.hide()
        self.composer.open_for_create(default_date=default_date)

    def _close_composer(self) -> None:
        self.composer.hide()
        self.add_bar_btn.show()
        self.manage_tt_btn.setVisible(self._current_filter == "schedule")

    def _on_task_edit_requested(self, task_id: str) -> None:
        try:
            task = self.store.get_task(task_id)
        except KeyError:
            return
        self.add_bar_btn.hide()
        self.manage_tt_btn.hide()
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
                repeat=payload.get("repeat", "none"),
                remind_before_min=payload.get("remind_before_min"),
                starred=payload.get("starred", False),
                subtasks=payload.get("subtasks", []),
            )
        else:
            self.store.add_task(
                title=payload["title"],
                due=payload["due"],
                tag=payload["tag"],
                note=payload["note"],
                repeat=payload.get("repeat", "none"),
                remind_before_min=payload.get("remind_before_min"),
                starred=payload.get("starred", False),
                subtasks=payload.get("subtasks", []),
            )
        self._close_composer()
        self.reload_all()

    def _on_star_toggled(self, task_id: str) -> None:
        self.store.toggle_star(task_id)
        self.reload_all()

    def _on_subtask_toggled(self, task_id: str, index: int) -> None:
        self.store.toggle_subtask(task_id, index)
        self.reload_all()

    def _on_snooze_requested(self, task_id: str, minutes: int) -> None:
        try:
            task = self.store.snooze_task(task_id, minutes)
            self.show_toast(f"已延后「{task.title}」至 {task.due}")
            self.reload_all()
        except KeyError:
            pass

    def _on_task_toggled(self, task_id: str) -> None:
        try:
            task = self.store.get_task(task_id)
        except KeyError:
            return
        if not task.completed and task.repeat != "none":
            _done, nxt = self.store.complete_with_repeat(task_id)
            if nxt is not None:
                self.show_toast(f"已完成！已自动生成下一期（{nxt.due or '待定'}）")
        else:
            self.store.toggle_task(task_id)
        self.reload_all()

    def _on_task_deleted(self, task_id: str) -> None:
        self.store.delete_task(task_id)
        self.reload_all()

    def _on_course_deleted(self, course_id: str) -> None:
        self.timetable_store.delete_course(course_id)
        self.reload_all()

    def _on_clear_done(self) -> None:
        self.store.clear_completed()
        self.reload_all()

    def toggle_focus_island(self) -> None:
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        if self.focus_island.isVisible():
            self.focus_island._on_close()
        else:
            self.focus_island.set_duration_minutes(int(self.cfg.get("focus_minutes", 25)))
            self.focus_island.start_for_task(None, "自由专注", auto_start=False)
        self._update_control_states()

    def _on_row_focus_requested(self, task_id: str) -> None:
        try:
            task = self.store.get_task(task_id)
        except KeyError:
            return
        if self.cfg.get("collapsed", False):
            self.toggle_collapsed()
        self.focus_island.set_duration_minutes(int(self.cfg.get("focus_minutes", 25)))
        self.focus_island.start_for_task(task.id, task.title, auto_start=True)
        self._update_control_states()

    def _on_focus_completed(self, task_id: Optional[str]) -> None:
        if task_id:
            try:
                task = self.store.increment_focus(task_id)
                self._notify_user("番茄专注完成", f"已完成「{task.title}」第 {task.focus_sessions} 次专注")
                self.reload_all()
                return
            except KeyError:
                pass
        self._notify_user("番茄专注完成", "休息一下，喝口水继续加油！")

    def _on_focus_closed(self) -> None:
        self._update_control_states()

    def open_timetable_dialog(self) -> None:
        dlg = TimetableDialog(
            self.timetable_store,
            semester_start=self.cfg.get("semester_start"),
            theme_name=self.cfg.get("theme", "light"),
            parent=self,
        )
        dlg.exec()
        self.reload_all()

    def open_settings_dialog(self) -> None:
        dlg = SettingsDialog(
            self.cfg,
            self.store,
            self.timetable_store,
            self.config_store,
            parent=self,
        )
        if dlg.exec():
            self.cfg = self.config_store.load()
            self.focus_island.set_duration_minutes(int(self.cfg.get("focus_minutes", 25)))
            if hasattr(self, "autostart_act") and win_desktop.IS_WINDOWS:
                self.autostart_act.setChecked(win_desktop.is_autostart_enabled())
            self.reminder_engine.reset()
            self.reload_all()
            self.show_toast("偏好设置已保存")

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
        self.activity_strip.setVisible(not collapsed)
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
