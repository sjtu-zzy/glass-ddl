"""Apple-style dialogs for visual weekly timetable grid, import/management, and settings."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QDate, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import win_desktop
from ..models import Task
from ..storage import ConfigStore, TaskStore
from ..timetable import (
    CourseItem,
    TimetableStore,
    WEEKDAY_NAMES_ZH,
    export_sample_csv,
    export_sample_ics,
    import_timetable_file,
    parse_weeks_expr,
)
from .theme import TAG_COLORS, build_stylesheet


class WeeklyGridWidget(QWidget):
    """Apple Calendar-style Mon-Sun visual timetable grid."""

    def __init__(self, theme_name: str = "light", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._courses: list[CourseItem] = []
        self._theme = theme_name
        self.setMinimumSize(500, 340)

    def set_courses(self, courses: list[CourseItem]) -> None:
        self._courses = list(courses)
        self.update()

    @staticmethod
    def _to_hours(hhmm: str) -> float:
        try:
            h, m = map(int, hhmm.split(":"))
            return h + m / 60.0
        except ValueError:
            return 8.0

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        dark = self._theme == "dark"

        left_w = 42
        top_h = 26
        w = self.width() - left_w - 8
        h = self.height() - top_h - 8
        col_w = w / 7.0
        start_h, end_h = 8.0, 22.0
        span_h = end_h - start_h

        grid_pen = QPen(QColor(255, 255, 255, 24) if dark else QColor(60, 60, 67, 24), 1)
        text_color = QColor("#F5F5F7") if dark else QColor("#1D1D1F")
        muted_color = QColor("#98989D") if dark else QColor("#6E6E73")

        # Day headers
        hdr_font = QFont("Segoe UI", 9, QFont.Bold)
        painter.setFont(hdr_font)
        for day in range(1, 8):
            x = left_w + (day - 1) * col_w
            painter.setPen(text_color)
            painter.drawText(QRectF(x, 0, col_w, top_h), Qt.AlignCenter, WEEKDAY_NAMES_ZH[day])
            painter.setPen(grid_pen)
            painter.drawLine(int(x), top_h, int(x), top_h + h)

        # Hour lines
        hr_font = QFont("Segoe UI", 8)
        painter.setFont(hr_font)
        for hr in range(8, 23, 2):
            y = top_h + ((hr - start_h) / span_h) * h
            painter.setPen(muted_color)
            painter.drawText(QRectF(0, y - 8, left_w - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{hr:02d}:00")
            painter.setPen(grid_pen)
            painter.drawLine(left_w, int(y), left_w + int(w), int(y))

        # Course blocks
        block_font = QFont("Segoe UI", 8, QFont.Bold)
        sub_font = QFont("Segoe UI", 7)
        for c in self._courses:
            sh = max(start_h, min(end_h - 0.5, self._to_hours(c.start_time)))
            eh = max(sh + 0.5, min(end_h, self._to_hours(c.end_time)))
            x = left_w + (c.weekday - 1) * col_w + 2
            y = top_h + ((sh - start_h) / span_h) * h + 1
            bh = ((eh - sh) / span_h) * h - 2
            bw = col_w - 4

            base_col = QColor(TAG_COLORS.get(c.color, "#007AFF"))
            fill_col = QColor(base_col.red(), base_col.green(), base_col.blue(), 46 if dark else 34)
            painter.setPen(QPen(base_col, 1.2))
            painter.setBrush(fill_col)
            rect = QRectF(x, y, bw, max(18.0, bh))
            painter.drawRoundedRect(rect, 7, 7)

            painter.setPen(text_color)
            painter.setFont(block_font)
            inner = rect.adjusted(4, 3, -4, -3)
            painter.drawText(inner, Qt.AlignTop | Qt.TextWordWrap, c.name)
            if bh >= 34 and c.location:
                painter.setPen(muted_color)
                painter.setFont(sub_font)
                painter.drawText(inner, Qt.AlignBottom | Qt.TextSingleLine, c.location)


class TimetableDialog(QDialog):
    """Manage weekly courses, view visual grid, and import .ics / .csv / .json timetables."""

    def __init__(
        self,
        timetable_store: TimetableStore,
        semester_start: Optional[str],
        theme_name: str = "light",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint)
        self.timetable_store = timetable_store
        self.semester_start = semester_start
        self.setObjectName("glassDialog")
        self.setWindowTitle("GlassDDL · 课表导入与管理")
        self.resize(620, 590)
        self.setStyleSheet(build_stylesheet(theme_name))

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        import_btn = QPushButton("导入课表 (.ics / .csv / .json)", self)
        import_btn.setObjectName("primaryBtn")
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self._on_import)
        top_bar.addWidget(import_btn)

        tpl_csv_btn = QPushButton("导出 CSV 模板", self)
        tpl_csv_btn.setObjectName("secondaryBtn")
        tpl_csv_btn.setCursor(Qt.PointingHandCursor)
        tpl_csv_btn.clicked.connect(lambda: self._on_export_template("csv"))
        top_bar.addWidget(tpl_csv_btn)

        tpl_ics_btn = QPushButton("导出 ICS 示例", self)
        tpl_ics_btn.setObjectName("secondaryBtn")
        tpl_ics_btn.setCursor(Qt.PointingHandCursor)
        tpl_ics_btn.clicked.connect(lambda: self._on_export_template("ics"))
        top_bar.addWidget(tpl_ics_btn)

        top_bar.addStretch(1)
        root.addLayout(top_bar)

        tabs = QTabWidget(self)
        # Tab 1: Visual Weekly Grid
        grid_tab = QWidget(tabs)
        grid_layout = QVBoxLayout(grid_tab)
        grid_layout.setContentsMargins(6, 8, 6, 6)
        self.weekly_grid = WeeklyGridWidget(theme_name=theme_name, parent=grid_tab)
        grid_layout.addWidget(self.weekly_grid)
        tabs.addTab(grid_tab, "周课表视图")

        # Tab 2: List & Manual add
        manage_tab = QWidget(tabs)
        manage_layout = QVBoxLayout(manage_tab)
        manage_layout.setSpacing(10)

        list_group = QGroupBox("当前已导入课程", manage_tab)
        list_layout = QVBoxLayout(list_group)
        list_layout.setSpacing(8)

        self.course_list = QListWidget(list_group)
        list_layout.addWidget(self.course_list)

        list_actions = QHBoxLayout()
        del_btn = QPushButton("删除选中课程", list_group)
        del_btn.setObjectName("secondaryBtn")
        del_btn.clicked.connect(self._on_delete_selected)
        list_actions.addWidget(del_btn)

        clear_btn = QPushButton("清空全部课程", list_group)
        clear_btn.setObjectName("clearDoneBtn")
        clear_btn.clicked.connect(self._on_clear_all)
        list_actions.addWidget(clear_btn)
        list_actions.addStretch(1)
        list_layout.addLayout(list_actions)
        manage_layout.addWidget(list_group, 1)

        add_group = QGroupBox("手动添加一门课", manage_tab)
        form = QFormLayout(add_group)
        form.setSpacing(8)

        self.name_input = QLineEdit(add_group)
        self.name_input.setObjectName("composerInput")
        self.name_input.setPlaceholderText("例如：机器学习")
        form.addRow("课程名称", self.name_input)

        time_row = QHBoxLayout()
        self.weekday_combo = QComboBox(add_group)
        self.weekday_combo.setObjectName("composerCombo")
        for wd in range(1, 8):
            self.weekday_combo.addItem(WEEKDAY_NAMES_ZH[wd], wd)
        time_row.addWidget(self.weekday_combo)

        self.start_input = QLineEdit("08:00", add_group)
        self.start_input.setObjectName("composerInput")
        self.start_input.setMaximumWidth(86)
        time_row.addWidget(self.start_input)

        time_row.addWidget(QLabel("至", add_group))

        self.end_input = QLineEdit("09:40", add_group)
        self.end_input.setObjectName("composerInput")
        self.end_input.setMaximumWidth(86)
        time_row.addWidget(self.end_input)
        form.addRow("上课时间", time_row)

        meta_row = QHBoxLayout()
        self.loc_input = QLineEdit(add_group)
        self.loc_input.setObjectName("composerInput")
        self.loc_input.setPlaceholderText("教室（如 东上院102）")
        meta_row.addWidget(self.loc_input, 1)

        self.teacher_input = QLineEdit(add_group)
        self.teacher_input.setObjectName("composerInput")
        self.teacher_input.setPlaceholderText("教师（可选）")
        meta_row.addWidget(self.teacher_input, 1)

        self.weeks_input = QLineEdit("1-16", add_group)
        self.weeks_input.setObjectName("composerInput")
        self.weeks_input.setPlaceholderText("周次如 1-16 / 1-16单")
        self.weeks_input.setMaximumWidth(120)
        meta_row.addWidget(self.weeks_input)
        form.addRow("教室与周次", meta_row)

        add_btn_row = QHBoxLayout()
        add_btn_row.addStretch(1)
        add_btn = QPushButton("添加到课表", add_group)
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._on_add_course)
        add_btn_row.addWidget(add_btn)
        form.addRow("", add_btn_row)
        manage_layout.addWidget(add_group)

        tabs.addTab(manage_tab, "列表与手动管理")
        root.addWidget(tabs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        done_btn = QPushButton("完成", self)
        done_btn.setObjectName("primaryBtn")
        done_btn.clicked.connect(self.accept)
        footer.addWidget(done_btn)
        root.addLayout(footer)

        self._reload_list()

    def _reload_list(self) -> None:
        courses = self.timetable_store.load()
        self.weekly_grid.set_courses(courses)
        self.course_list.clear()
        for c in courses:
            wd = WEEKDAY_NAMES_ZH.get(c.weekday, f"周{c.weekday}")
            loc = f" · {c.location}" if c.location else ""
            wk = f" · 周{c.weeks[0]}-{c.weeks[-1]}" if len(c.weeks) > 1 else ""
            item = QListWidgetItem(f"{wd} {c.start_time}-{c.end_time} | {c.name}{loc}{wk}")
            item.setData(Qt.UserRole, c.id)
            self.course_list.addItem(item)

    def _on_import(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择课表文件",
            str(Path.home()),
            "课表文件 (*.ics *.csv *.json);;所有文件 (*.*)",
        )
        if not file_path:
            return
        try:
            courses = import_timetable_file(Path(file_path), semester_start=self.semester_start)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"无法解析课表文件：{exc}")
            return

        if not courses:
            QMessageBox.information(self, "未发现课程", "文件中未解析出有效课程条目。")
            return

        box = QMessageBox(self)
        box.setWindowTitle("选择导入方式")
        box.setText(f"共解析出 {len(courses)} 门课程时间段，如何导入？")
        replace_btn = box.addButton("覆盖现有课表", QMessageBox.AcceptRole)
        merge_btn = box.addButton("合并追加", QMessageBox.ActionRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.exec()

        clicked = box.clickedButton()
        if clicked == replace_btn:
            self.timetable_store.replace_all(courses)
            QMessageBox.information(self, "导入成功", f"已覆盖导入 {len(courses)} 条课程。")
        elif clicked == merge_btn:
            added = self.timetable_store.merge_courses(courses)
            QMessageBox.information(self, "导入成功", f"已新增合并 {added} 条课程。")
        self._reload_list()

    def _on_export_template(self, kind: str) -> None:
        default_name = "timetable_template.csv" if kind == "csv" else "timetable_sample.ics"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存课表模板",
            str(Path.home() / default_name),
            "CSV 文件 (*.csv)" if kind == "csv" else "ICS 文件 (*.ics)",
        )
        if not out_path:
            return
        if kind == "csv":
            export_sample_csv(Path(out_path))
        else:
            export_sample_ics(Path(out_path))
        QMessageBox.information(self, "导出成功", f"已保存示例模板到：\n{out_path}")

    def _on_add_course(self) -> None:
        name = self.name_input.text().strip()
        if not name:
            self.name_input.setFocus()
            return
        try:
            course = CourseItem(
                name=name,
                weekday=self.weekday_combo.currentData(),
                start_time=self.start_input.text(),
                end_time=self.end_input.text(),
                location=self.loc_input.text(),
                teacher=self.teacher_input.text(),
                weeks=parse_weeks_expr(self.weeks_input.text()),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "格式有误", str(exc))
            return
        self.timetable_store.add_course(course)
        self.name_input.clear()
        self.loc_input.clear()
        self.teacher_input.clear()
        self._reload_list()

    def _on_delete_selected(self) -> None:
        item = self.course_list.currentItem()
        if item is None:
            return
        cid = item.data(Qt.UserRole)
        if cid:
            self.timetable_store.delete_course(cid)
            self._reload_list()

    def _on_clear_all(self) -> None:
        if self.course_list.count() == 0:
            return
        ans = QMessageBox.question(self, "确认清空", "确定要清空全部已导入课程吗？")
        if ans == QMessageBox.Yes:
            self.timetable_store.clear_all()
            self._reload_list()


class SettingsDialog(QDialog):
    """Preferences dialog for reminders, semester start, focus duration, autostart, and backup/restore."""

    def __init__(
        self,
        cfg: dict[str, Any],
        task_store: TaskStore,
        timetable_store: TimetableStore,
        config_store: ConfigStore,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint)
        self.cfg = dict(cfg)
        self.task_store = task_store
        self.timetable_store = timetable_store
        self.config_store = config_store

        self.setObjectName("glassDialog")
        self.setWindowTitle("GlassDDL · 偏好设置")
        self.resize(420, 460)
        self.setStyleSheet(build_stylesheet(self.cfg.get("theme", "light")))

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        rem_group = QGroupBox("智能提醒", self)
        rem_form = QFormLayout(rem_group)
        rem_form.setSpacing(8)

        self.rem_enabled_chk = QCheckBox("开启桌面悬浮提醒卡片与托盘气泡", rem_group)
        self.rem_enabled_chk.setChecked(bool(self.cfg.get("reminders_enabled", True)))
        rem_form.addRow(self.rem_enabled_chk)

        self.sound_chk = QCheckBox("提醒与专注结束时播放轻提示音", rem_group)
        self.sound_chk.setChecked(bool(self.cfg.get("sound_enabled", True)))
        rem_form.addRow(self.sound_chk)

        self.ddl_min_spin = QSpinBox(rem_group)
        self.ddl_min_spin.setObjectName("composerCombo")
        self.ddl_min_spin.setRange(1, 1440)
        self.ddl_min_spin.setSuffix(" 分钟")
        self.ddl_min_spin.setValue(int(self.cfg.get("remind_before_min", 30)))
        rem_form.addRow("DDL 默认提前提醒", self.ddl_min_spin)

        self.course_min_spin = QSpinBox(rem_group)
        self.course_min_spin.setObjectName("composerCombo")
        self.course_min_spin.setRange(1, 180)
        self.course_min_spin.setSuffix(" 分钟")
        self.course_min_spin.setValue(int(self.cfg.get("course_remind_min", 15)))
        rem_form.addRow("上课提前提醒", self.course_min_spin)
        root.addWidget(rem_group)

        other_group = QGroupBox("课表周次与专注计时", self)
        other_form = QFormLayout(other_group)
        other_form.setSpacing(8)

        sem_row = QHBoxLayout()
        self.sem_chk = QCheckBox("启用学期第1周日期", other_group)
        sem_val = self.cfg.get("semester_start")
        self.sem_chk.setChecked(bool(sem_val))
        sem_row.addWidget(self.sem_chk)

        self.sem_date = QDateEdit(other_group)
        self.sem_date.setObjectName("composerDate")
        self.sem_date.setCalendarPopup(True)
        self.sem_date.setDisplayFormat("yyyy-MM-dd")
        if sem_val:
            try:
                dt = datetime.strptime(sem_val, "%Y-%m-%d").date()
                self.sem_date.setDate(QDate(dt.year, dt.month, dt.day))
            except ValueError:
                self.sem_date.setDate(QDate.currentDate())
        else:
            self.sem_date.setDate(QDate.currentDate())
        self.sem_date.setEnabled(self.sem_chk.isChecked())
        self.sem_chk.toggled.connect(self.sem_date.setEnabled)
        sem_row.addWidget(self.sem_date, 1)
        other_form.addRow(sem_row)

        self.focus_combo = QComboBox(other_group)
        self.focus_combo.setObjectName("composerCombo")
        for mins in (15, 25, 35, 45, 60):
            self.focus_combo.addItem(f"{mins} 分钟", mins)
        cur_focus = int(self.cfg.get("focus_minutes", 25))
        idx = self.focus_combo.findData(cur_focus)
        self.focus_combo.setCurrentIndex(max(0, idx))
        other_form.addRow("番茄专注时长", self.focus_combo)
        root.addWidget(other_group)

        sys_group = QGroupBox("系统与数据", self)
        sys_layout = QVBoxLayout(sys_group)
        sys_layout.setSpacing(8)

        self.autostart_chk = QCheckBox("Windows 开机自动启动并贴附桌面", sys_group)
        if win_desktop.IS_WINDOWS:
            self.autostart_chk.setChecked(win_desktop.is_autostart_enabled())
        else:
            self.autostart_chk.setEnabled(False)
        sys_layout.addWidget(self.autostart_chk)

        backup_row = QHBoxLayout()
        export_btn = QPushButton("导出备份 (.json)", sys_group)
        export_btn.setObjectName("secondaryBtn")
        export_btn.clicked.connect(self._export_backup)
        backup_row.addWidget(export_btn)

        restore_btn = QPushButton("恢复备份 (.json)", sys_group)
        restore_btn.setObjectName("secondaryBtn")
        restore_btn.clicked.connect(self._restore_backup)
        backup_row.addWidget(restore_btn)
        backup_row.addStretch(1)
        sys_layout.addLayout(backup_row)
        root.addWidget(sys_group)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_btn = QPushButton("取消", self)
        cancel_btn.setObjectName("secondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        save_btn = QPushButton("保存设置", self)
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        footer.addWidget(save_btn)
        root.addLayout(footer)

    def _export_backup(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出 GlassDDL 数据备份",
            str(Path.home() / f"glass_ddl_backup_{datetime.now().strftime('%Y%m%d')}.json"),
            "JSON 文件 (*.json)",
        )
        if not out_path:
            return
        payload = {
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "tasks": [t.to_dict() for t in self.task_store.load()],
            "timetable": [c.to_dict() for c in self.timetable_store.load()],
            "config": self.cfg,
        }
        Path(out_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        QMessageBox.information(self, "备份成功", f"已导出到：\n{out_path}")

    def _restore_backup(self) -> None:
        in_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择要恢复的备份文件",
            str(Path.home()),
            "JSON 文件 (*.json)",
        )
        if not in_path:
            return
        try:
            payload = json.loads(Path(in_path).read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("无效的备份文件格式")
            tasks_raw = payload.get("tasks", [])
            tt_raw = payload.get("timetable", [])
            tasks = [Task.from_dict(item) for item in tasks_raw if isinstance(item, dict)]
            courses = [CourseItem.from_dict(item) for item in tt_raw if isinstance(item, dict)]
        except Exception as exc:
            QMessageBox.warning(self, "恢复失败", f"无法解析备份文件：{exc}")
            return

        ans = QMessageBox.question(
            self,
            "确认恢复",
            f"将从备份恢复 {len(tasks)} 条日程和 {len(courses)} 条课程（覆盖当前数据），是否继续？",
        )
        if ans != QMessageBox.Yes:
            return
        self.task_store.save(tasks)
        self.timetable_store.save(courses)
        QMessageBox.information(self, "恢复成功", "数据已从备份恢复。")

    def _on_save(self) -> None:
        self.cfg["reminders_enabled"] = self.rem_enabled_chk.isChecked()
        self.cfg["sound_enabled"] = self.sound_chk.isChecked()
        self.cfg["remind_before_min"] = self.ddl_min_spin.value()
        self.cfg["course_remind_min"] = self.course_min_spin.value()
        self.cfg["focus_minutes"] = int(self.focus_combo.currentData())
        if self.sem_chk.isChecked():
            self.cfg["semester_start"] = self.sem_date.date().toString("yyyy-MM-dd")
        else:
            self.cfg["semester_start"] = None

        if win_desktop.IS_WINDOWS:
            win_desktop.set_autostart(self.autostart_chk.isChecked())

        self.config_store.save(self.cfg)
        self.accept()
