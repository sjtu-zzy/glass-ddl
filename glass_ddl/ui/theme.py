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


LIGHT_PALETTE = ThemePalette(
    name="light",
    card_bg="rgba(250, 250, 252, 234)",
    card_border="rgba(255, 255, 255, 220)",
    surface_alt="rgba(242, 242, 247, 210)",
    row_bg="rgba(255, 255, 255, 178)",
    row_hover="rgba(255, 255, 255, 238)",
    row_border="rgba(0, 0, 0, 14)",
    text_primary="#1D1D1F",
    text_secondary="#6E6E73",
    text_muted="#AEAEB2",
    accent="#007AFF",
    accent_hover="#0062CC",
    pill_track_bg="rgba(118, 118, 128, 30)",
    pill_active_bg="rgba(255, 255, 255, 245)",
    pill_active_text="#1D1D1F",
    input_bg="rgba(255, 255, 255, 230)",
    input_border="rgba(60, 60, 67, 36)",
    scrollbar_handle="rgba(60, 60, 67, 55)",
    divider="rgba(60, 60, 67, 24)",
)

DARK_PALETTE = ThemePalette(
    name="dark",
    card_bg="rgba(30, 30, 34, 238)",
    card_border="rgba(255, 255, 255, 34)",
    surface_alt="rgba(44, 44, 48, 210)",
    row_bg="rgba(48, 48, 54, 175)",
    row_hover="rgba(58, 58, 66, 225)",
    row_border="rgba(255, 255, 255, 18)",
    text_primary="#F5F5F7",
    text_secondary="#98989D",
    text_muted="#636366",
    accent="#0A84FF",
    accent_hover="#409CFF",
    pill_track_bg="rgba(118, 118, 128, 56)",
    pill_active_bg="rgba(99, 99, 102, 235)",
    pill_active_text="#FFFFFF",
    input_bg="rgba(28, 28, 32, 230)",
    input_border="rgba(255, 255, 255, 34)",
    scrollbar_handle="rgba(255, 255, 255, 58)",
    divider="rgba(255, 255, 255, 22)",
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


def build_stylesheet(theme_name: str) -> str:
    """Generate the complete QSS stylesheet for the floating card widget."""
    p = get_palette(theme_name)
    btn_hover = "rgba(255, 255, 255, 28)" if theme_name == "dark" else "rgba(0, 0, 0, 15)"
    btn_active_bg = "rgba(10, 132, 255, 45)" if theme_name == "dark" else "rgba(0, 122, 255, 30)"
    add_btn_bg = "rgba(10, 132, 255, 38)" if theme_name == "dark" else "rgba(0, 122, 255, 22)"
    add_btn_hover = "rgba(10, 132, 255, 58)" if theme_name == "dark" else "rgba(0, 122, 255, 38)"

    return f"""
    * {{
        font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif;
    }}

    QFrame#card {{
        background-color: {p.card_bg};
        border: 1px solid {p.card_border};
        border-radius: 22px;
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

    QPushButton#iconBtn {{
        background-color: transparent;
        color: {p.text_secondary};
        border: none;
        border-radius: 13px;
        font-size: 13px;
        font-weight: 600;
        min-width: 26px;
        max-width: 26px;
        min-height: 26px;
        max-height: 26px;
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
        padding: 4px 6px;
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
        font-size: 12px;
        font-weight: 600;
        padding: 5px 8px;
    }}
    QPushButton#segBtn:hover {{
        color: {p.text_primary};
    }}
    QPushButton#segBtn:checked {{
        background-color: {p.pill_active_bg};
        color: {p.pill_active_text};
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

    QFrame#taskRow {{
        background-color: {p.row_bg};
        border: 1px solid {p.row_border};
        border-radius: 14px;
    }}
    QFrame#taskRow:hover {{
        background-color: {p.row_hover};
    }}

    QLabel#taskTitle {{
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

    QLabel#taskMeta {{
        color: {p.text_secondary};
        font-size: 11px;
        background: transparent;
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

    QDateTimeEdit#composerDate {{
        background-color: {p.input_bg};
        color: {p.text_primary};
        border: 1px solid {p.input_border};
        border-radius: 9px;
        padding: 4px 8px;
        font-size: 12px;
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
    """
