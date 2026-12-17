"""Reusable Apple-style Qt widgets: checkbox, task row, and inline composer."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import QDateTime, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QDateTimeEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import DUE_FMT, Task, VALID_TAGS, countdown_info, parse_due_datetime
from .theme import TAG_COLORS, TAG_LABELS, badge_colors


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
    """Clickable color dot for selecting task tag inside the composer."""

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
    """Single task card displaying completion circle, title, due metadata, countdown pill, and delete."""

    toggled = Signal(str)
    deleted = Signal(str)
    edit_requested = Signal(str)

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
        root.setContentsMargins(11, 9, 10, 9)
        root.setSpacing(10)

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

        if meta_parts:
            self.meta_label = QLabel(" · ".join(meta_parts), self)
            self.meta_label.setObjectName("taskMeta")
            self.meta_label.setWordWrap(True)
            center.addWidget(self.meta_label)

        root.addLayout(center, 1)

        right = QHBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(4)

        self.badge_label = QLabel(self)
        self.badge_label.setAlignment(Qt.AlignCenter)
        self.refresh_countdown()
        right.addWidget(self.badge_label, 0, Qt.AlignVCenter)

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


class TaskComposer(QFrame):
    """Expandable inline panel for creating or editing a schedule / DDL task."""

    submitted = Signal(dict)
    cancelled = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("composer")
        self._editing_task_id: Optional[str] = None
        self._selected_tag: str = "blue"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 11, 12, 11)
        layout.setSpacing(8)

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

        # Quick DDL presets row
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
        layout.addLayout(preset_row)

        # Datetime picker + enable checkbox
        dt_row = QHBoxLayout()
        dt_row.setSpacing(8)
        self.ddl_check = QCheckBox("设置截止", self)
        self.ddl_check.setObjectName("ddlEnableCheck")
        self.ddl_check.setChecked(True)
        self.ddl_check.toggled.connect(self._on_ddl_toggled)
        dt_row.addWidget(self.ddl_check)

        self.dt_edit = QDateTimeEdit(self)
        self.dt_edit.setObjectName("composerDate")
        self.dt_edit.setCalendarPopup(True)
        self.dt_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.dt_edit.setDateTime(self._default_due_qdatetime())
        dt_row.addWidget(self.dt_edit, 1)
        layout.addLayout(dt_row)

        # Tags + Action buttons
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
    def _default_due_qdatetime() -> QDateTime:
        now = datetime.now()
        default_dt = datetime(now.year, now.month, now.day, 23, 59)
        if default_dt < now:
            default_dt += timedelta(days=1)
        return QDateTime(
            default_dt.year,
            default_dt.month,
            default_dt.day,
            default_dt.hour,
            default_dt.minute,
            0,
        )

    def _on_ddl_toggled(self, enabled: bool) -> None:
        self.dt_edit.setEnabled(enabled)

    def _select_tag(self, tag: str) -> None:
        self._selected_tag = tag
        for btn in self._tag_buttons:
            btn.setChecked(btn.tag == tag)

    def _set_due_datetime(self, dt: datetime) -> None:
        self.ddl_check.setChecked(True)
        self.dt_edit.setDateTime(
            QDateTime(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0)
        )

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

    def open_for_create(self) -> None:
        """Reset fields for creating a new task and focus the title input."""
        self._editing_task_id = None
        self.title_input.clear()
        self.note_input.clear()
        self.ddl_check.setChecked(True)
        self.dt_edit.setDateTime(self._default_due_qdatetime())
        self._select_tag("blue")
        self.submit_btn.setText("添加")
        self.show()
        self.title_input.setFocus()

    def open_for_edit(self, task: Task) -> None:
        """Populate fields from an existing task for inline editing."""
        self._editing_task_id = task.id
        self.title_input.setText(task.title)
        self.note_input.setText(task.note)
        due_dt = parse_due_datetime(task.due)
        if due_dt is not None:
            self._set_due_datetime(due_dt)
        else:
            self.ddl_check.setChecked(False)
        self._select_tag(task.tag)
        self.submit_btn.setText("保存")
        self.show()
        self.title_input.setFocus()
        self.title_input.selectAll()

    def _on_submit(self) -> None:
        title = self.title_input.text().strip()
        if not title:
            self.title_input.setFocus()
            return
        due_str: Optional[str] = None
        if self.ddl_check.isChecked():
            due_str = self.dt_edit.dateTime().toPython().strftime(DUE_FMT)
        self.submitted.emit(
            {
                "task_id": self._editing_task_id,
                "title": title,
                "note": self.note_input.text().strip(),
                "due": due_str,
                "tag": self._selected_tag,
            }
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)
