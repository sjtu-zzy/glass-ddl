"""Apple-inspired frosted-glass color palettes and Qt stylesheets."""

from __future__ import annotations

from dataclasses import dataclass

TAG_COLORS: dict[str, str] = {
    "blue": "#007AFF",
    "red": "#FF3B30",
    "orange": "#FF9500",
    "purple": "#AF52DE",
    "green": "#34C759",
}

TAG_LABELS: dict[str, str] = {
    "blue": "默认蓝",
    "red": "重要红",
    "orange": "提醒橙",
    "purple": "灵感紫",
    "green": "轻松绿",
}


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens for Light and Dark frosted-glass modes."""

    name: str
    card_bg: str
    card_border: str
    surface_alt: str
    row_bg: str
    row_hover: str
    row_border: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    pill_track_bg: str
    pill_active_bg: str
    pill_active_text: str
    input_bg: str
    input_border: str
    scrollbar_handle: str
    divider: str
    dialog_bg: str


LIGHT_PALETTE = ThemePalette(
    name="light",
    card_bg="rgba(250, 250, 252, 236)",
    card_border="rgba(255, 255, 255, 225)",
    surface_alt="rgba(242, 242, 247, 218)",
    row_bg="rgba(255, 255, 255, 185)",
    row_hover="rgba(255, 255, 255, 242)",
    row_border="rgba(0, 0, 0, 14)",
    text_primary="#1D1D1F",
    text_secondary="#6E6E73",
    text_muted="#AEAEB2",
    accent="#007AFF",
    accent_hover="#0062CC",
    pill_track_bg="rgba(118, 118, 128, 30)",
    pill_active_bg="rgba(255, 255, 255, 245)",
    pill_active_text="#1D1D1F",
    input_bg="rgba(255, 255, 255, 235)",
    input_border="rgba(60, 60, 67, 36)",
    scrollbar_handle="rgba(60, 60, 67, 55)",
    divider="rgba(60, 60, 67, 24)",
    dialog_bg="#F5F5F7",
)

DARK_PALETTE = ThemePalette(
    name="dark",
    card_bg="rgba(30, 30, 34, 240)",
    card_border="rgba(255, 255, 255, 34)",
    surface_alt="rgba(44, 44, 48, 215)",
    row_bg="rgba(48, 48, 54, 180)",
    row_hover="rgba(58, 58, 66, 228)",
    row_border="rgba(255, 255, 255, 18)",
    text_primary="#F5F5F7",
    text_secondary="#98989D",
    text_muted="#636366",
    accent="#0A84FF",
    accent_hover="#409CFF",
    pill_track_bg="rgba(118, 118, 128, 56)",
    pill_active_bg="rgba(99, 99, 102, 235)",
    pill_active_text="#FFFFFF",
    input_bg="rgba(28, 28, 32, 235)",
    input_border="rgba(255, 255, 255, 34)",
    scrollbar_handle="rgba(255, 255, 255, 58)",
    divider="rgba(255, 255, 255, 22)",
    dialog_bg="#1C1C1E",
)


def get_palette(theme_name: str) -> ThemePalette:
    """Return the palette for ``light`` or ``dark``."""
    return DARK_PALETTE if theme_name == "dark" else LIGHT_PALETTE


def badge_colors(urgency: str, theme_name: str) -> tuple[str, str]:
    """Return ``(background, foreground)`` QSS color pair for countdown pills."""
    dark = theme_name == "dark"
    if urgency == "overdue":
        return ("rgba(255, 59, 48, 42)", "#FF6961" if dark else "#D70015")
    if urgency == "urgent":
        return ("rgba(255, 149, 0, 42)", "#FFB340" if dark else "#C93400")
    if urgency == "soon":
        return ("rgba(0, 122, 255, 36)", "#64D2FF" if dark else "#0066CC")
    if urgency == "done":
        return ("rgba(52, 199, 89, 36)", "#30D158" if dark else "#248A3D")
    if urgency == "normal":
        return ("rgba(142, 142, 147, 32)", "#AEAEB2" if dark else "#515154")
    return ("rgba(142, 142, 147, 22)", "#8E8E93" if dark else "#86868B")


def course_badge_colors(state: str, theme_name: str) -> tuple[str, str]:
    """Return ``(background, foreground)`` for course status pills."""
    dark = theme_name == "dark"
    if state == "active":
        return ("rgba(52, 199, 89, 44)", "#30D158" if dark else "#1F7A34")
    if state == "soon":
        return ("rgba(255, 149, 0, 42)", "#FFB340" if dark else "#C93400")
    if state == "upcoming":
        return ("rgba(0, 122, 255, 34)", "#64D2FF" if dark else "#0066CC")
    return ("rgba(142, 142, 147, 26)", "#8E8E93" if dark else "#6E6E73")


def build_stylesheet(theme_name: str) -> str:
    """Generate the complete QSS stylesheet for the floating card widget and dialogs."""
    p = get_palette(theme_name)
    btn_hover = "rgba(255, 255, 255, 28)" if theme_name == "dark" else "rgba(0, 0, 0, 15)"
    btn_active_bg = "rgba(10, 132, 255, 45)" if theme_name == "dark" else "rgba(0, 122, 255, 30)"
    add_btn_bg = "rgba(10, 132, 255, 38)" if theme_name == "dark" else "rgba(0, 122, 255, 22)"
    add_btn_hover = "rgba(10, 132, 255, 58)" if theme_name == "dark" else "rgba(0, 122, 255, 38)"
    island_bg = "rgba(22, 22, 26, 244)" if theme_name == "dark" else "rgba(28, 28, 32, 238)"
    toast_bg = "rgba(50, 50, 56, 235)" if theme_name == "dark" else "rgba(28, 28, 30, 226)"

    return f"""
    * {{
        font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif;
    }}

    QFrame#card, QFrame#notifCard {{
        background-color: {p.card_bg};
        border: 1px solid {p.card_border};
        border-radius: 22px;
    }}
    QFrame#notifCard {{
        border-radius: 18px;
    }}
    QLabel#notifTitle {{
        color: {p.text_primary};
        font-size: 13px;
        font-weight: 700;
        background: transparent;
    }}
    QLabel#notifBody {{
        color: {p.text_secondary};
        font-size: 12px;
        background: transparent;
    }}

    QFrame#activityStrip {{
        background-color: {p.row_bg};
        border: 1px solid {p.row_border};
        border-radius: 13px;
    }}
    QLabel#activityTitle {{
        color: {p.text_primary};
        font-size: 12px;
        font-weight: 700;
        background: transparent;
    }}
    QLabel#activitySub {{
        color: {p.text_secondary};
        font-size: 10.5px;
        background: transparent;
    }}
    QLabel#statChip {{
        background-color: {p.pill_track_bg};
        color: {p.text_secondary};
        border-radius: 8px;
        padding: 2px 7px;
        font-size: 10.5px;
        font-weight: 600;
    }}
    QLabel#statChipUrgent {{
        background-color: rgba(255, 59, 48, 36);
        color: {"#FF6961" if theme_name == "dark" else "#D70015"};
        border-radius: 8px;
        padding: 2px 7px;
        font-size: 10.5px;
        font-weight: 600;
    }}
    QPushButton#starBtn {{
        background: transparent;
        color: {p.text_muted};
        border: none;
        border-radius: 9px;
        font-size: 12px;
        min-width: 18px;
        max-width: 18px;
        min-height: 18px;
        max-height: 18px;
        padding: 0px;
    }}
    QPushButton#starBtn[starred="true"] {{
        color: #FF9500;
    }}
    QPushButton#starBtn:hover {{
        color: #FF9500;
    }}
    QCheckBox#subtaskCheck {{
        color: {p.text_secondary};
        font-size: 11px;
        spacing: 5px;
        background: transparent;
    }}
    QLabel#subtaskBadge {{
        background-color: rgba(0, 122, 255, 24);
        color: {p.accent};
        border-radius: 6px;
        padding: 1px 5px;
        font-size: 10px;
        font-weight: 600;
    }}

    QDialog#glassDialog {{
        background-color: {p.dialog_bg};
        color: {p.text_primary};
    }}
    QDialog#glassDialog QLabel {{
        color: {p.text_primary};
    }}
    QDialog#glassDialog QGroupBox {{
        color: {p.text_secondary};
        font-weight: 600;
        border: 1px solid {p.row_border};
        border-radius: 12px;
        margin-top: 10px;
        padding-top: 12px;
        background-color: {p.row_bg};
    }}
    QDialog#glassDialog QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 4px;
    }}

    QLabel#dateSubtitle {{
        color: {p.text_secondary};
        font-size: 11px;
        font-weight: 600;
        background: transparent;
    }}

    QLabel#headerTitle {{
        color: {p.text_primary};
        font-size: 18px;
        font-weight: 700;
        background: transparent;
    }}

    QLabel#countPill {{
        background-color: {p.pill_track_bg};
        color: {p.text_secondary};
        border-radius: 9px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 600;
    }}

    QLabel#collapsedSummary {{
        color: {p.text_secondary};
        font-size: 12px;
        background-color: {p.row_bg};
        border: 1px solid {p.row_border};
        border-radius: 12px;
        padding: 8px 12px;
    }}

    QFrame#focusIsland {{
        background-color: {island_bg};
        border: 1px solid rgba(255, 255, 255, 26);
        border-radius: 16px;
    }}
    QLabel#focusTaskLabel {{
        color: #F5F5F7;
        font-size: 12px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#focusTimerLabel {{
        color: #FFFFFF;
        font-size: 20px;
        font-weight: 700;
        font-family: "Consolas", "Segoe UI", monospace;
        background: transparent;
    }}
    QProgressBar#focusProgress {{
        background-color: rgba(255, 255, 255, 28);
        border: none;
        border-radius: 2px;
        max-height: 4px;
        min-height: 4px;
    }}
    QProgressBar#focusProgress::chunk {{
        background-color: #30D158;
        border-radius: 2px;
    }}
    QPushButton#focusCtrlBtn {{
        background-color: rgba(255, 255, 255, 24);
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        padding: 4px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#focusCtrlBtn:hover {{
        background-color: rgba(255, 255, 255, 42);
    }}

    QLabel#toastBanner {{
        background-color: {toast_bg};
        color: #FFFFFF;
        border-radius: 11px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#iconBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 12px;
        font-size: 13px;
        font-weight: 600;
        min-width: 24px;
        max-width: 24px;
        min-height: 24px;
        max-height: 24px;
        padding: 0px;
    }}
    QPushButton#iconBtn:hover {{
        background-color: {btn_hover};
        color: {p.text_primary};
    }}
    QPushButton#iconBtn[active="true"] {{
        background-color: {btn_active_bg};
        color: {p.accent};
    }}

    QPushButton#opacityBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 10px;
        font-size: 10px;
        font-weight: 600;
        padding: 4px 5px;
    }}
    QPushButton#opacityBtn:hover {{
        background-color: {btn_hover};
        color: {p.text_primary};
    }}

    QFrame#segmentedTrack {{
        background-color: {p.pill_track_bg};
        border-radius: 11px;
        padding: 2px;
    }}

    QPushButton#segBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 9px;
        font-size: 11.5px;
        font-weight: 600;
        padding: 5px 6px;
    }}
    QPushButton#segBtn:hover {{
        color: {p.text_primary};
    }}
    QPushButton#segBtn:checked {{
        background-color: {p.pill_active_bg};
        color: {p.pill_active_text};
    }}

    QLineEdit#searchInput {{
        background-color: {p.input_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 10px;
        padding: 5px 10px;
        font-size: 12px;
    }}
    QLineEdit#searchInput:focus {{
        border: 1px solid {p.accent};
    }}

    QFrame#dayNavBar {{
        background-color: {p.row_bg};
        border: 1px solid {p.row_border};
        border-radius: 11px;
    }}
    QLabel#dayNavLabel {{
        color: {p.text_primary};
        font-size: 12px;
        font-weight: 600;
        background: transparent;
    }}

    QScrollArea#taskScroll {{
        background: transparent;
        border: none;
    }}
    QWidget#taskContainer {{
        background: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 5px;
        margin: 4px 0px 4px 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar_handle};
        border-radius: 2px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}

    QFrame#taskRow, QFrame#courseRow {{
        background-color: {p.row_bg};
        border: 1px solid {p.row_border};
        border-radius: 14px;
    }}
    QFrame#taskRow:hover, QFrame#courseRow:hover {{
        background-color: {p.row_hover};
    }}

    QLabel#taskTitle, QLabel#courseName {{
        color: {p.text_primary};
        font-size: 13px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#taskTitle[completed="true"] {{
        color: {p.text_muted};
        text-decoration: line-through;
        font-weight: 500;
    }}

    QLabel#taskMeta, QLabel#courseMeta {{
        color: {p.text_secondary};
        font-size: 11px;
        background: transparent;
    }}

    QLabel#repeatBadge {{
        background-color: rgba(175, 82, 222, 28);
        color: {"#DA8FFF" if theme_name == "dark" else "#8944AB"};
        border-radius: 6px;
        padding: 1px 5px;
        font-size: 10px;
        font-weight: 600;
    }}

    QLabel#focusBadge {{
        background-color: rgba(255, 149, 0, 28);
        color: {"#FFB340" if theme_name == "dark" else "#B25000"};
        border-radius: 6px;
        padding: 1px 5px;
        font-size: 10px;
        font-weight: 600;
    }}

    QPushButton#rowFocusBtn {{
        background: transparent;
        color: {p.text_muted};
        border: none;
        border-radius: 10px;
        font-size: 11px;
        font-weight: 700;
        min-width: 20px;
        max-width: 20px;
        min-height: 20px;
        max-height: 20px;
        padding: 0px;
    }}
    QPushButton#rowFocusBtn:hover {{
        background-color: rgba(0, 122, 255, 30);
        color: {p.accent};
    }}

    QPushButton#deleteBtn {{
        background: transparent;
        color: {p.text_muted};
        border: none;
        border-radius: 10px;
        font-size: 14px;
        font-weight: 600;
        min-width: 22px;
        max-width: 22px;
        min-height: 22px;
        max-height: 22px;
        padding: 0px;
    }}
    QPushButton#deleteBtn:hover {{
        background-color: rgba(255, 59, 48, 34);
        color: #FF3B30;
    }}

    QLabel#emptyStateTitle {{
        color: {p.text_secondary};
        font-size: 14px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#emptyStateSub {{
        color: {p.text_muted};
        font-size: 12px;
        background: transparent;
    }}

    QFrame#composer {{
        background-color: {p.surface_alt};
        border: 1px solid {p.row_border};
        border-radius: 16px;
    }}

    QLineEdit#composerInput {{
        background-color: {p.input_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 10px;
        padding: 7px 10px;
        font-size: 13px;
    }}
    QLineEdit#composerInput:focus {{
        border: 1px solid {p.accent};
    }}

    QDateTimeEdit#composerDate, QComboBox#composerCombo, QSpinBox#composerCombo, QDateEdit#composerDate {{
        background-color: {p.input_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 9px;
        padding: 4px 8px;
        font-size: 11.5px;
        min-height: 22px;
    }}
    QDateEdit#composerDate::drop-down, QComboBox#composerCombo::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 16px;
        border: none;
        background: transparent;
    }}
    QComboBox#composerCombo QLineEdit {{
        background: transparent;
        color: {p.text_primary};
        border: none;
        padding: 0px;
        margin: 0px;
    }}
    QComboBox#composerCombo QAbstractItemView {{
        background-color: {p.dialog_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 8px;
        padding: 2px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
        outline: none;
    }}

    QCalendarWidget {{
        background-color: {"#2C2C2E" if theme_name == "dark" else "#FFFFFF"};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 10px;
    }}
    QCalendarWidget QWidget {{
        alternate-background-color: {"#242426" if theme_name == "dark" else "#F5F5F7"};
        color: {p.text_primary};
    }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{
        background-color: {"#1C1C1E" if theme_name == "dark" else "#F2F2F7"};
        border-bottom: 1px solid {p.divider};
        padding: 4px;
    }}
    QCalendarWidget QToolButton {{
        color: {p.text_primary};
        background-color: transparent;
        border: none;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QCalendarWidget QToolButton:hover {{
        background-color: {btn_hover};
    }}
    QCalendarWidget QToolButton::menu-indicator {{
        image: none;
        width: 0px;
    }}
    QCalendarWidget QMenu {{
        background-color: {p.dialog_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
    }}
    QCalendarWidget QSpinBox {{
        background-color: {p.input_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 6px;
        padding: 2px 6px;
        selection-background-color: {p.accent};
    }}
    QCalendarWidget QAbstractItemView:enabled {{
        background-color: {"#2C2C2E" if theme_name == "dark" else "#FFFFFF"};
        color: {p.text_primary};
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
        outline: none;
    }}
    QCalendarWidget QAbstractItemView:disabled {{
        color: {p.text_muted};
    }}

    QPushButton#presetBtn {{
        background-color: {p.row_bg};
        color: {p.text_secondary};
        border: 1px solid {p.row_border};
        border-radius: 9px;
        padding: 4px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#presetBtn:hover {{
        color: {p.accent};
        border: 1px solid {p.accent};
    }}

    QCheckBox#ddlEnableCheck {{
        color: {p.text_secondary};
        font-size: 11px;
        font-weight: 600;
        spacing: 5px;
    }}

    QPushButton#primaryBtn {{
        background-color: {p.accent};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 6px 14px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#primaryBtn:hover {{
        background-color: {p.accent_hover};
    }}

    QPushButton#secondaryBtn {{
        background-color: {p.row_bg};
        color: {p.text_secondary};
        border: 1px solid {p.row_border};
        border-radius: 10px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#secondaryBtn:hover {{
        color: {p.text_primary};
    }}

    QPushButton#addBarBtn {{
        background-color: {add_btn_bg};
        color: {p.accent};
        border: none;
        border-radius: 12px;
        padding: 9px 14px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#addBarBtn:hover {{
        background-color: {add_btn_hover};
    }}

    QPushButton#clearDoneBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 10px;
        padding: 6px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#clearDoneBtn:hover {{
        background-color: rgba(255, 59, 48, 26);
        color: #FF3B30;
    }}

    QSizeGrip {{
        background: transparent;
        width: 12px;
        height: 12px;
    }}
    """
