"""Reusable Apple-style Qt widgets: Activity Ring, checkbox, task/course rows, Focus Island, composer."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import QDate, QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QContextMenuEvent, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import win_desktop
from ..models import (
    DUE_FMT,
    REPEAT_LABELS,
    Task,
    VALID_REPEATS,
    VALID_TAGS,
    countdown_info,
    parse_due_datetime,
)
from ..timetable import CourseItem, course_status
from .theme import TAG_COLORS, TAG_LABELS, badge_colors, course_badge_colors


class _TopPopupFilter(QObject):
    """Ensure popup widgets (calendar, combo dropdown) open topmost above desktop layer."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Show and isinstance(watched, QWidget):
            win_desktop.bring_popup_to_top(int(watched.winId()))
        return super().eventFilter(watched, event)


class ActivityRingWidget(QWidget):
    """Apple Watch-style circular progress ring."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._ratio = 0.0
        self._theme = "light"
        self.setFixedSize(28, 28)

    def set_progress(self, ratio: float, theme_name: str = "light") -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self._theme = theme_name
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(3.5, 3.5, 21.0, 21.0)

        track_color = (
            QColor(255, 255, 255, 34) if self._theme == "dark" else QColor(60, 60, 67, 32)
        )
        painter.setPen(QPen(track_color, 3.4, Qt.SolidLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(rect, 0, 360 * 16)

        if self._ratio > 0.0:
            ring_color = QColor("#30D158" if self._ratio >= 1.0 else "#007AFF")
            painter.setPen(QPen(ring_color, 3.4, Qt.SolidLine, Qt.RoundCap))
            span = int(round(-self._ratio * 360 * 16))
            painter.drawArc(rect, 90 * 16, span)


class ActivityRingStrip(QFrame):
    """Compact summary strip showing completion ring, overdue alert chip, classes, and focus count."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("activityStrip")

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)

        self.ring = ActivityRingWidget(self)
        row.addWidget(self.ring)

        col = QVBoxLayout()
        col.setSpacing(0)
        self.title_lbl = QLabel("完成进度 0/0", self)
        self.title_lbl.setObjectName("activityTitle")
        col.addWidget(self.title_lbl)

        self.sub_lbl = QLabel("保持节奏", self)
        self.sub_lbl.setObjectName("activitySub")
        col.addWidget(self.sub_lbl)
        row.addLayout(col, 1)

        self.overdue_chip = QLabel(self)
        self.overdue_chip.setObjectName("statChipUrgent")
        self.overdue_chip.hide()
        row.addWidget(self.overdue_chip)

        self.course_chip = QLabel(self)
        self.course_chip.setObjectName("statChip")
        self.course_chip.hide()
        row.addWidget(self.course_chip)

        self.focus_chip = QLabel(self)
        self.focus_chip.setObjectName("statChip")
        self.focus_chip.hide()
        row.addWidget(self.focus_chip)

    def update_stats(
        self,
        *,
        done_count: int,
        total_count: int,
        overdue_count: int,
        today_courses: int,
        focus_total: int,
        theme_name: str,
    ) -> None:
        ratio = (done_count / total_count) if total_count > 0 else 1.0
        self.ring.set_progress(ratio if total_count > 0 else 0.0, theme_name)
        pct = int(round((done_count / total_count) * 100)) if total_count > 0 else 0
        self.title_lbl.setText(f"完成进度 {done_count}/{total_count}")
        if total_count == 0:
            self.sub_lbl.setText("添加第一条日程吧")
        elif done_count == total_count:
            self.sub_lbl.setText("今日圆环已闭合 ✓")
        else:
            self.sub_lbl.setText(f"已完成 {pct}% · 待办 {total_count - done_count} 项")

        if overdue_count > 0:
            self.overdue_chip.setText(f"逾期 {overdue_count}")
            self.overdue_chip.show()
        else:
            self.overdue_chip.hide()

        if today_courses > 0:
            self.course_chip.setText(f"日程 {today_courses}")
            self.course_chip.show()
        else:
            self.course_chip.hide()

        if focus_total > 0:
            self.focus_chip.setText(f"🍅 {focus_total}")
            self.focus_chip.show()
        else:
            self.focus_chip.hide()


class AppleCheckBox(QAbstractButton):
    """Circular Apple Reminders-style checkbox with tag color ring and crisp checkmark."""

    def __init__(self, tag: str = "blue", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._tag = tag if tag in TAG_COLORS else "blue"
        self.setCheckable(True)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)

    def set_tag(self, tag: str) -> None:
        self._tag = tag if tag in TAG_COLORS else "blue"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = self.rect().adjusted(2, 2, -2, -2)
        color = QColor(TAG_COLORS.get(self._tag, "#007AFF"))

        if self.isChecked():
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(rect)

            pen = QPen(QColor("#FFFFFF"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            cx = rect.center().x()
            cy = rect.center().y()
            painter.drawLine(QPointF(cx - 4.0, cy + 0.3), QPointF(cx - 1.0, cy + 3.4))
            painter.drawLine(QPointF(cx - 1.0, cy + 3.4), QPointF(cx + 4.4, cy - 3.0))
        else:
            ring_color = QColor(color)
            if self.underMouse():
                ring_color.setAlpha(235)
                painter.setBrush(QColor(color.red(), color.green(), color.blue(), 22))
            else:
                ring_color.setAlpha(195)
                painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ring_color, 1.8))
            painter.drawEllipse(rect)


class TagDotButton(QAbstractButton):
    """Clickable color dot for selecting or filtering by tag color."""

    def __init__(self, tag: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.tag = tag
        self.setCheckable(True)
        self.setFixedSize(20, 20)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(TAG_LABELS.get(tag, tag))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(TAG_COLORS.get(self.tag, "#007AFF"))

        if self.isChecked():
            outer = self.rect().adjusted(1, 1, -1, -1)
            painter.setPen(QPen(color, 1.8))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(outer)
            inner = self.rect().adjusted(4, 4, -4, -4)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(inner)
        else:
            inner = self.rect().adjusted(3, 3, -3, -3)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(inner)


class TaskRowWidget(QFrame):
    """Task card with completion circle, star, subtasks, badges, countdown pill, focus & context menu."""

    toggled = Signal(str)
    deleted = Signal(str)
    edit_requested = Signal(str)
    focus_requested = Signal(str)
    star_toggled = Signal(str)
    subtask_toggled = Signal(str, int)
    snooze_requested = Signal(str, int)

    def __init__(
        self,
        task: Task,
        theme_name: str = "light",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.task = task
        self.theme_name = theme_name
        self.setObjectName("taskRow")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        root = QHBoxLayout(self)
        root.setContentsMargins(11, 9, 9, 9)
        root.setSpacing(9)

        self.checkbox = AppleCheckBox(task.tag, self)
        self.checkbox.setChecked(task.completed)
        self.checkbox.clicked.connect(lambda: self.toggled.emit(self.task.id))
        root.addWidget(self.checkbox, 0, Qt.AlignTop)

        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(3)

        self.title_label = QLabel(task.title, self)
        self.title_label.setObjectName("taskTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setProperty("completed", "true" if task.completed else "false")
        center.addWidget(self.title_label)

        meta_parts: list[str] = []
        if task.due:
            due_dt = parse_due_datetime(task.due)
            if due_dt is not None:
                now = datetime.now()
                if due_dt.year == now.year:
                    meta_parts.append(due_dt.strftime("%m-%d %H:%M"))
                else:
                    meta_parts.append(due_dt.strftime("%Y-%m-%d %H:%M"))
        if task.note:
            meta_parts.append(task.note)

        sub_count = len(task.subtasks)
        sub_done = sum(1 for s in task.subtasks if s.get("done"))

        if meta_parts or task.repeat != "none" or task.focus_sessions > 0 or sub_count > 0:
            sub_row = QHBoxLayout()
            sub_row.setContentsMargins(0, 0, 0, 0)
            sub_row.setSpacing(5)

            if meta_parts:
                self.meta_label = QLabel(" · ".join(meta_parts), self)
                self.meta_label.setObjectName("taskMeta")
                self.meta_label.setWordWrap(True)
                sub_row.addWidget(self.meta_label, 1)

            if sub_count > 0:
                sub_lbl = QLabel(f"☑ {sub_done}/{sub_count}", self)
                sub_lbl.setObjectName("subtaskBadge")
                sub_row.addWidget(sub_lbl, 0)

            if task.repeat != "none":
                rep_lbl = QLabel(f"↻ {REPEAT_LABELS.get(task.repeat, task.repeat)}", self)
                rep_lbl.setObjectName("repeatBadge")
                sub_row.addWidget(rep_lbl, 0)

            if task.focus_sessions > 0:
                foc_lbl = QLabel(f"🍅×{task.focus_sessions}", self)
                foc_lbl.setObjectName("focusBadge")
                sub_row.addWidget(foc_lbl, 0)

            if not meta_parts:
                sub_row.addStretch(1)
            center.addLayout(sub_row)

        if sub_count > 0 and not task.completed:
            for idx, sub in enumerate(task.subtasks):
                chk = QCheckBox(sub.get("text", ""), self)
                chk.setObjectName("subtaskCheck")
                chk.setChecked(bool(sub.get("done", False)))
                chk.setCursor(Qt.PointingHandCursor)
                chk.clicked.connect(lambda _c=False, i=idx: self.subtask_toggled.emit(self.task.id, i))
                center.addWidget(chk)

        root.addLayout(center, 1)

        right = QHBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(2)

        self.badge_label = QLabel(self)
        self.badge_label.setAlignment(Qt.AlignCenter)
        self.refresh_countdown()
        right.addWidget(self.badge_label, 0, Qt.AlignVCenter)

        self.star_btn = QPushButton("★" if task.starred else "☆", self)
        self.star_btn.setObjectName("starBtn")
        self.star_btn.setProperty("starred", "true" if task.starred else "false")
        self.star_btn.setToolTip("标星置顶 / 取消标星")
        self.star_btn.setCursor(Qt.PointingHandCursor)
        self.star_btn.clicked.connect(lambda: self.star_toggled.emit(self.task.id))
        right.addWidget(self.star_btn, 0, Qt.AlignVCenter)

        if not task.completed:
            self.focus_btn = QPushButton("▶", self)
            self.focus_btn.setObjectName("rowFocusBtn")
            self.focus_btn.setToolTip("针对此任务开始番茄专注")
            self.focus_btn.setCursor(Qt.PointingHandCursor)
            self.focus_btn.clicked.connect(lambda: self.focus_requested.emit(self.task.id))
            right.addWidget(self.focus_btn, 0, Qt.AlignVCenter)

        self.delete_btn = QPushButton("×", self)
        self.delete_btn.setObjectName("deleteBtn")
        self.delete_btn.setToolTip("删除此日程")
        self.delete_btn.setCursor(Qt.PointingHandCursor)
        self.delete_btn.clicked.connect(lambda: self.deleted.emit(self.task.id))
        right.addWidget(self.delete_btn, 0, Qt.AlignVCenter)

        root.addLayout(right, 0)

    def refresh_countdown(self) -> None:
        """Update the countdown badge text and urgency color."""
        label, urgency = countdown_info(self.task)
        bg, fg = badge_colors(urgency, self.theme_name)
        self.badge_label.setText(label)
        self.badge_label.setStyleSheet(
            f"background-color: {bg}; color: {fg}; "
            "border-radius: 8px; padding: 3px 7px; font-size: 11px; font-weight: 600;"
        )

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.edit_requested.emit(self.task.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        menu = QMenu(self)
        if not self.task.completed:
            act_focus = QAction("▶ 开始番茄专注", menu)
            act_focus.triggered.connect(lambda: self.focus_requested.emit(self.task.id))
            menu.addAction(act_focus)

            act_sn2 = QAction("⏰ 延后 2 小时", menu)
            act_sn2.triggered.connect(lambda: self.snooze_requested.emit(self.task.id, 120))
            menu.addAction(act_sn2)

            act_sn1d = QAction("📅 延后 1 天", menu)
            act_sn1d.triggered.connect(lambda: self.snooze_requested.emit(self.task.id, 1440))
            menu.addAction(act_sn1d)
            menu.addSeparator()

        act_star = QAction("★ 取消标星" if self.task.starred else "★ 标星置顶", menu)
        act_star.triggered.connect(lambda: self.star_toggled.emit(self.task.id))
        menu.addAction(act_star)

        act_edit = QAction("✎ 编辑日程", menu)
        act_edit.triggered.connect(lambda: self.edit_requested.emit(self.task.id))
        menu.addAction(act_edit)

        act_del = QAction("× 删除日程", menu)
        act_del.triggered.connect(lambda: self.deleted.emit(self.task.id))
        menu.addAction(act_del)

        menu.exec(event.globalPos())


class CourseRowWidget(QFrame):
    """Apple Calendar-style course card with color accent bar and live class status."""

    deleted = Signal(str)

    def __init__(
        self,
        course: CourseItem,
        target_date: date,
        theme_name: str = "light",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.course = course
        self.target_date = target_date
        self.theme_name = theme_name
        self.setObjectName("courseRow")

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 9, 10, 9)
        root.setSpacing(10)

        accent = QFrame(self)
        accent.setFixedWidth(4)
        accent.setMinimumHeight(34)
        accent.setStyleSheet(
            f"background-color: {TAG_COLORS.get(course.color, '#007AFF')}; border-radius: 2px;"
        )
        root.addWidget(accent)

        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(3)

        name_lbl = QLabel(course.name, self)
        name_lbl.setObjectName("courseName")
        name_lbl.setWordWrap(True)
        center.addWidget(name_lbl)

        parts = [f"{course.start_time} - {course.end_time}"]
        if course.location:
            parts.append(course.location)
        if course.teacher:
            parts.append(course.teacher)
        meta_lbl = QLabel(" · ".join(parts), self)
        meta_lbl.setObjectName("courseMeta")
        meta_lbl.setWordWrap(True)
        center.addWidget(meta_lbl)

        root.addLayout(center, 1)

        right = QHBoxLayout()
        right.setSpacing(4)
        self.status_lbl = QLabel(self)
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.refresh_status()
        right.addWidget(self.status_lbl, 0, Qt.AlignVCenter)

        del_btn = QPushButton("×", self)
        del_btn.setObjectName("deleteBtn")
        del_btn.setToolTip("删除此课程")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.deleted.emit(self.course.id))
        right.addWidget(del_btn, 0, Qt.AlignVCenter)

        root.addLayout(right, 0)

    def refresh_status(self) -> None:
        label, state = course_status(self.course, self.target_date)
        bg, fg = course_badge_colors(state, self.theme_name)
        self.status_lbl.setText(label)
        self.status_lbl.setStyleSheet(
            f"background-color: {bg}; color: {fg}; "
            "border-radius: 8px; padding: 3px 7px; font-size: 11px; font-weight: 600;"
        )


class FocusIslandWidget(QFrame):
    """Apple Dynamic Island-style collapsible Pomodoro focus timer capsule."""

    session_completed = Signal(object)
    closed = Signal()

    def __init__(self, focus_minutes: int = 25, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("focusIsland")
        self._duration_sec = max(60, focus_minutes * 60)
        self._remaining_sec = self._duration_sec
        self._running = False
        self._task_id: Optional[str] = None
        self._task_title: str = "自由专注"

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)

        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        self.task_lbl = QLabel("◎ 专注模式 · 自由专注", self)
        self.task_lbl.setObjectName("focusTaskLabel")
        info_col.addWidget(self.task_lbl)

        self.timer_lbl = QLabel(self._fmt(self._remaining_sec), self)
        self.timer_lbl.setObjectName("focusTimerLabel")
        info_col.addWidget(self.timer_lbl)
        top.addLayout(info_col, 1)

        self.toggle_btn = QPushButton("开始", self)
        self.toggle_btn.setObjectName("focusCtrlBtn")
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle_running)
        top.addWidget(self.toggle_btn)

        self.reset_btn = QPushButton("重置", self)
        self.reset_btn.setObjectName("focusCtrlBtn")
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.clicked.connect(self.reset_timer)
        top.addWidget(self.reset_btn)

        close_btn = QPushButton("×", self)
        close_btn.setObjectName("focusCtrlBtn")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self._on_close)
        top.addWidget(close_btn)

        layout.addLayout(top)

        self.progress = QProgressBar(self)
        self.progress.setObjectName("focusProgress")
        self.progress.setTextVisible(False)
        self.progress.setRange(0, self._duration_sec)
        self.progress.setValue(0)
        layout.addWidget(self.progress)

    @staticmethod
    def _fmt(sec: int) -> str:
        m, s = divmod(max(0, sec), 60)
        return f"{m:02d}:{s:02d}"

    def set_duration_minutes(self, minutes: int) -> None:
        self._duration_sec = max(60, minutes * 60)
        if not self._running:
            self._remaining_sec = self._duration_sec
            self.progress.setRange(0, self._duration_sec)
            self.progress.setValue(0)
            self.timer_lbl.setText(self._fmt(self._remaining_sec))

    def start_for_task(self, task_id: Optional[str], title: str, auto_start: bool = True) -> None:
        self._task_id = task_id
        self._task_title = title.strip() or "自由专注"
        display = self._task_title if len(self._task_title) <= 18 else self._task_title[:17] + "…"
        self.task_lbl.setText(f"◎ 专注 · {display}")
        self.reset_timer()
        self.show()
        if auto_start:
            self.toggle_running()

    def toggle_running(self) -> None:
        if self._running:
            self._timer.stop()
            self._running = False
            self.toggle_btn.setText("继续")
        else:
            self._timer.start()
            self._running = True
            self.toggle_btn.setText("暂停")

    def reset_timer(self) -> None:
        self._timer.stop()
        self._running = False
        self._remaining_sec = self._duration_sec
        self.progress.setRange(0, self._duration_sec)
        self.progress.setValue(0)
        self.timer_lbl.setText(self._fmt(self._remaining_sec))
        self.toggle_btn.setText("开始")

    def _on_tick(self) -> None:
        self._remaining_sec -= 1
        elapsed = self._duration_sec - max(0, self._remaining_sec)
        self.timer_lbl.setText(self._fmt(self._remaining_sec))
        self.progress.setValue(elapsed)
        if self._remaining_sec <= 0:
            completed_id = self._task_id
            self.reset_timer()
            self.session_completed.emit(completed_id)

    def _on_close(self) -> None:
        self.reset_timer()
        self.hide()
        self.closed.emit()


class TaskComposer(QFrame):
    """Expandable inline panel for creating or editing a schedule / DDL task."""

    submitted = Signal(dict)
    cancelled = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("composer")
        self._editing_task_id: Optional[str] = None
        self._existing_subtasks: list[dict] = []
        self._selected_tag: str = "blue"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 11, 12, 11)
        layout.setSpacing(7)

        self.title_input = QLineEdit(self)
        self.title_input.setObjectName("composerInput")
        self.title_input.setPlaceholderText("输入日程或 DDL 标题（回车保存）…")
        self.title_input.returnPressed.connect(self._on_submit)
        layout.addWidget(self.title_input)

        self.note_input = QLineEdit(self)
        self.note_input.setObjectName("composerInput")
        self.note_input.setPlaceholderText("备注（可选，例如课程名 / 会议链接）")
        self.note_input.returnPressed.connect(self._on_submit)
        layout.addWidget(self.note_input)

        self.subtasks_input = QLineEdit(self)
        self.subtasks_input.setObjectName("composerInput")
        self.subtasks_input.setPlaceholderText("子任务（可选，用逗号分隔，如：写大纲,跑实验,排版）")
        self.subtasks_input.returnPressed.connect(self._on_submit)
        layout.addWidget(self.subtasks_input)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(5)
        for label, handler in (
            ("今天", self._preset_today),
            ("明天", self._preset_tomorrow),
            ("+3天", self._preset_plus3d),
            ("无截止", self._preset_none),
        ):
            btn = QPushButton(label, self)
            btn.setObjectName("presetBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(handler)
            preset_row.addWidget(btn)
        preset_row.addStretch(1)

        self.star_check = QCheckBox("★ 标星", self)
        self.star_check.setObjectName("ddlEnableCheck")
        preset_row.addWidget(self.star_check)
        layout.addLayout(preset_row)

        dt_row = QHBoxLayout()
        dt_row.setSpacing(6)
        self.ddl_check = QCheckBox("截止", self)
        self.ddl_check.setObjectName("ddlEnableCheck")
        self.ddl_check.setChecked(True)
        self.ddl_check.toggled.connect(self._on_ddl_toggled)
        dt_row.addWidget(self.ddl_check)

        self.date_edit = QDateEdit(self)
        self.date_edit.setObjectName("composerDate")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        dt_row.addWidget(self.date_edit, 1)

        self.hour_combo = QComboBox(self)
        self.hour_combo.setObjectName("composerCombo")
        self.hour_combo.setEditable(True)
        self.hour_combo.setInsertPolicy(QComboBox.NoInsert)
        self.hour_combo.setMaxVisibleItems(12)
        self.hour_combo.setFixedWidth(68)
        if self.hour_combo.lineEdit() is not None:
            self.hour_combo.lineEdit().setAlignment(Qt.AlignCenter)
        for h in range(24):
            self.hour_combo.addItem(f"{h:02d}")
        dt_row.addWidget(self.hour_combo)

        colon_lbl = QLabel(":", self)
        colon_lbl.setObjectName("taskMeta")
        dt_row.addWidget(colon_lbl)

        self.minute_combo = QComboBox(self)
        self.minute_combo.setObjectName("composerCombo")
        self.minute_combo.setEditable(True)
        self.minute_combo.setInsertPolicy(QComboBox.NoInsert)
        self.minute_combo.setMaxVisibleItems(13)
        self.minute_combo.setFixedWidth(68)
        if self.minute_combo.lineEdit() is not None:
            self.minute_combo.lineEdit().setAlignment(Qt.AlignCenter)
        for m in (0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 59):
            self.minute_combo.addItem(f"{m:02d}")
        dt_row.addWidget(self.minute_combo)

        self._set_due_datetime(self._default_due_datetime())
        layout.addLayout(dt_row)

        opt_row = QHBoxLayout()
        opt_row.setSpacing(6)

        self.repeat_combo = QComboBox(self)
        self.repeat_combo.setObjectName("composerCombo")
        for rep in VALID_REPEATS:
            self.repeat_combo.addItem(f"↻ {REPEAT_LABELS[rep]}", rep)
        opt_row.addWidget(self.repeat_combo, 1)

        self.remind_combo = QComboBox(self)
        self.remind_combo.setObjectName("composerCombo")
        self.remind_combo.addItem("🔔 默认提醒", None)
        self.remind_combo.addItem("🔔 提前15分", 15)
        self.remind_combo.addItem("🔔 提前30分", 30)
        self.remind_combo.addItem("🔔 提前1小时", 60)
        self.remind_combo.addItem("🔕 关闭提醒", -1)
        opt_row.addWidget(self.remind_combo, 1)
        layout.addLayout(opt_row)

        self._popup_filter = _TopPopupFilter(self)
        cal = self.date_edit.calendarWidget()
        if cal is not None:
            cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
            cal.setGridVisible(False)
            cal.setMinimumSize(272, 214)
            cal_win = cal.window()
            cal_win.setAutoFillBackground(True)
            cal_win.installEventFilter(self._popup_filter)
        for combo in (self.hour_combo, self.minute_combo, self.repeat_combo, self.remind_combo):
            combo.view().window().installEventFilter(self._popup_filter)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        self._tag_buttons: list[TagDotButton] = []
        for tag in VALID_TAGS:
            dot = TagDotButton(tag, self)
            dot.clicked.connect(lambda checked=False, t=tag: self._select_tag(t))
            self._tag_buttons.append(dot)
            footer.addWidget(dot)
        self._select_tag("blue")

        footer.addStretch(1)

        self.cancel_btn = QPushButton("取消", self)
        self.cancel_btn.setObjectName("secondaryBtn")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancelled.emit)
        footer.addWidget(self.cancel_btn)

        self.submit_btn = QPushButton("添加", self)
        self.submit_btn.setObjectName("primaryBtn")
        self.submit_btn.setCursor(Qt.PointingHandCursor)
        self.submit_btn.clicked.connect(self._on_submit)
        footer.addWidget(self.submit_btn)

        layout.addLayout(footer)

    @staticmethod
    def _default_due_datetime() -> datetime:
        now = datetime.now()
        default_dt = datetime(now.year, now.month, now.day, 23, 59)
        if default_dt < now:
            default_dt += timedelta(days=1)
        return default_dt

    def _on_ddl_toggled(self, enabled: bool) -> None:
        self.date_edit.setEnabled(enabled)
        self.hour_combo.setEnabled(enabled)
        self.minute_combo.setEnabled(enabled)

    def _select_tag(self, tag: str) -> None:
        self._selected_tag = tag
        for btn in self._tag_buttons:
            btn.setChecked(btn.tag == tag)

    def _set_due_datetime(self, dt: datetime) -> None:
        self.ddl_check.setChecked(True)
        self.date_edit.setDate(QDate(dt.year, dt.month, dt.day))
        self.hour_combo.setCurrentText(f"{dt.hour:02d}")
        self.minute_combo.setCurrentText(f"{dt.minute:02d}")

    @staticmethod
    def _parse_int_clamped(text: str, lo: int, hi: int, fallback: int) -> int:
        try:
            val = int(text.strip())
        except ValueError:
            return fallback
        return max(lo, min(hi, val))

    def _preset_today(self) -> None:
        now = datetime.now()
        self._set_due_datetime(datetime(now.year, now.month, now.day, 23, 59))

    def _preset_tomorrow(self) -> None:
        tmr = datetime.now() + timedelta(days=1)
        self._set_due_datetime(datetime(tmr.year, tmr.month, tmr.day, 23, 59))

    def _preset_plus3d(self) -> None:
        target = datetime.now() + timedelta(days=3)
        self._set_due_datetime(datetime(target.year, target.month, target.day, 23, 59))

    def _preset_none(self) -> None:
        self.ddl_check.setChecked(False)

    def open_for_create(self, default_date: Optional[date] = None) -> None:
        """Reset fields for creating a new task and focus the title input."""
        self._editing_task_id = None
        self._existing_subtasks = []
        self.title_input.clear()
        self.note_input.clear()
        self.subtasks_input.clear()
        self.star_check.setChecked(False)
        if default_date is not None:
            self._set_due_datetime(datetime(default_date.year, default_date.month, default_date.day, 23, 59))
        else:
            self._set_due_datetime(self._default_due_datetime())
        self.repeat_combo.setCurrentIndex(0)
        self.remind_combo.setCurrentIndex(0)
        self._select_tag("blue")
        self.submit_btn.setText("添加")
        self.show()
        self.title_input.setFocus()

    def open_for_edit(self, task: Task) -> None:
        """Populate fields from an existing task for inline editing."""
        self._editing_task_id = task.id
        self._existing_subtasks = list(task.subtasks)
        self.title_input.setText(task.title)
        self.note_input.setText(task.note)
        self.subtasks_input.setText(", ".join(s.get("text", "") for s in task.subtasks if s.get("text")))
        self.star_check.setChecked(task.starred)
        due_dt = parse_due_datetime(task.due)
        if due_dt is not None:
            self._set_due_datetime(due_dt)
        else:
            self.ddl_check.setChecked(False)

        rep_idx = self.repeat_combo.findData(task.repeat)
        self.repeat_combo.setCurrentIndex(max(0, rep_idx))

        rem_idx = self.remind_combo.findData(task.remind_before_min)
        self.remind_combo.setCurrentIndex(max(0, rem_idx))

        self._select_tag(task.tag)
        self.submit_btn.setText("保存")
        self.show()
        self.title_input.setFocus()
        self.title_input.selectAll()

    def _parse_subtasks(self) -> list[dict]:
        raw = self.subtasks_input.text().strip()
        if not raw:
            return []
        done_map = {s.get("text"): bool(s.get("done", False)) for s in self._existing_subtasks}
        items: list[dict] = []
        for part in re.split(r"[,，;；]+", raw):
            txt = part.strip()
            if txt:
                items.append({"text": txt, "done": done_map.get(txt, False)})
        return items

    def _on_submit(self) -> None:
        title = self.title_input.text().strip()
        if not title:
            self.title_input.setFocus()
            return
        due_str: Optional[str] = None
        if self.ddl_check.isChecked():
            d = self.date_edit.date()
            hr = self._parse_int_clamped(self.hour_combo.currentText(), 0, 23, 23)
            mn = self._parse_int_clamped(self.minute_combo.currentText(), 0, 59, 59)
            due_str = datetime(d.year(), d.month(), d.day(), hr, mn).strftime(DUE_FMT)
        self.submitted.emit(
            {
                "task_id": self._editing_task_id,
                "title": title,
                "note": self.note_input.text().strip(),
                "due": due_str,
                "tag": self._selected_tag,
                "repeat": self.repeat_combo.currentData(),
                "remind_before_min": self.remind_combo.currentData(),
                "starred": self.star_check.isChecked(),
                "subtasks": self._parse_subtasks(),
            }
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)
