"""macOS-style floating frosted-glass notification banner with optional Snooze action."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .theme import build_stylesheet


class AppleNotificationBanner(QWidget):
    """Top-right floating notification toast independent of Windows Focus Assist."""

    snoozed = Signal(str, int)
    dismissed = Signal(object)

    def __init__(
        self,
        title: str,
        body: str,
        *,
        task_id: Optional[str] = None,
        theme_name: str = "light",
        icon: Optional[QIcon] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._task_id = task_id
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setStyleSheet(build_stylesheet(theme_name))
        self.setFixedWidth(346)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        card = QFrame(self)
        card.setObjectName("notifCard")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 80))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        row = QHBoxLayout(card)
        row.setContentsMargins(13, 11, 12, 11)
        row.setSpacing(10)

        if icon is not None and not icon.isNull():
            icon_lbl = QLabel(card)
            icon_lbl.setPixmap(icon.pixmap(30, 30))
            row.addWidget(icon_lbl, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(3)

        title_lbl = QLabel(title, card)
        title_lbl.setObjectName("notifTitle")
        title_lbl.setWordWrap(True)
        col.addWidget(title_lbl)

        body_lbl = QLabel(body, card)
        body_lbl.setObjectName("notifBody")
        body_lbl.setWordWrap(True)
        col.addWidget(body_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        btn_row.addStretch(1)

        if task_id:
            snooze_btn = QPushButton("延后 10 分", card)
            snooze_btn.setObjectName("secondaryBtn")
            snooze_btn.setCursor(Qt.PointingHandCursor)
            snooze_btn.clicked.connect(self._on_snooze)
            btn_row.addWidget(snooze_btn)

        ok_btn = QPushButton("知道了", card)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self._dismiss)
        btn_row.addWidget(ok_btn)

        col.addLayout(btn_row)
        row.addLayout(col, 1)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.setInterval(8500)
        self._auto_timer.timeout.connect(self._dismiss)

    def show_at_top_right(self, stack_index: int = 0) -> None:
        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = avail.right() - self.width() - 16
            y = avail.top() + 18 + stack_index * (self.height() + 4)
            self.move(x, y)
        self.show()
        self._auto_timer.start()

    def _on_snooze(self) -> None:
        if self._task_id:
            self.snoozed.emit(self._task_id, 10)
        self._dismiss()

    def _dismiss(self) -> None:
        self._auto_timer.stop()
        self.close()
        self.dismissed.emit(self)
