"""Americas-Launcher-inspired calm dark Qt6 QSS themes for Veloce Launcher."""

from __future__ import annotations

PALETTES: dict[str, dict[str, str]] = {
    "cachyos": {
        "bg": "#0c0d11",
        "sidebar": "#101218",
        "sidebar_glow": "#1b1426",
        "sidebar_border": "#1d212e",
        "card": "#141720",
        "card_alt": "#171b26",
        "chip": "#1e222e",
        "hover": "#212636",
        "hero_a": "#161d2e",
        "hero_b": "#11131a",
        "border": "#222736",
        "text": "#eef2f7",
        "secondary": "#94a0b8",
        "muted": "#647087",
        "accent": "#1d9bf0",
        "accent_hover": "#38a9f5",
        "accent_soft": "#162d42",
        "accent_text": "#ffffff",
        "ok": "#22c55e",
        "ok_bg": "#11281c",
        "warn": "#eab308",
        "warn_bg": "#241e10",
        "warn_border": "#4a3b14",
        "err": "#ef4444",
        "err_bg": "#2a1418",
        "input_bg": "#0e1017",
    },
    "midnight": {
        "bg": "#090b12",
        "sidebar": "#0d101a",
        "sidebar_glow": "#1c1633",
        "sidebar_border": "#1b2033",
        "card": "#121624",
        "card_alt": "#171c2e",
        "chip": "#1e243b",
        "hover": "#232a44",
        "hero_a": "#1d1f40",
        "hero_b": "#101320",
        "border": "#232a42",
        "text": "#edf0fa",
        "secondary": "#939ec0",
        "muted": "#646f91",
        "accent": "#6366f1",
        "accent_hover": "#7c7ff5",
        "accent_soft": "#1b1e42",
        "accent_text": "#ffffff",
        "ok": "#22c55e",
        "ok_bg": "#10271b",
        "warn": "#eab308",
        "warn_bg": "#241d11",
        "warn_border": "#4c3c16",
        "err": "#ef4444",
        "err_bg": "#29141a",
        "input_bg": "#0b0e17",
    },
    "light": {
        "bg": "#f4f6fa",
        "sidebar": "#ebeef5",
        "sidebar_glow": "#e2e8f5",
        "sidebar_border": "#d8dee9",
        "card": "#ffffff",
        "card_alt": "#f7f9fc",
        "chip": "#eef2f8",
        "hover": "#e5ebf5",
        "hero_a": "#e4f0fd",
        "hero_b": "#ffffff",
        "border": "#d8dfe9",
        "text": "#151a24",
        "secondary": "#4f5b70",
        "muted": "#758299",
        "accent": "#1d8ae0",
        "accent_hover": "#1574c2",
        "accent_soft": "#dbeafe",
        "accent_text": "#ffffff",
        "ok": "#16a34a",
        "ok_bg": "#dcfce7",
        "warn": "#ca8a04",
        "warn_bg": "#fef9c3",
        "warn_border": "#e5d07a",
        "err": "#dc2626",
        "err_bg": "#fee2e2",
        "input_bg": "#ffffff",
    },
}


def get_palette(theme_name: str) -> dict[str, str]:
    return PALETTES.get(theme_name, PALETTES["cachyos"])


def build_stylesheet(theme_name: str) -> str:
    p = get_palette(theme_name)
    return f"""
    QMainWindow, QWidget {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Inter", "Noto Sans", "Cantarell", sans-serif;
        font-size: 13px;
    }}
    QFrame#Sidebar {{
        background: qlineargradient(x1:0, y1:0, x2:0.2, y2:1, stop:0 {p['sidebar']}, stop:0.65 {p['sidebar']}, stop:1 {p['sidebar_glow']});
        border-right: 1px solid {p['sidebar_border']};
    }}
    QFrame#HeroCard {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p['hero_b']}, stop:0.6 {p['hero_b']}, stop:1 {p['hero_a']});
        border: 1px solid {p['border']};
        border-radius: 14px;
    }}
    QFrame.Card {{
        background-color: {p['card']};
        border: 1px solid {p['border']};
        border-radius: 12px;
    }}
    QFrame.RowCard {{
        background-color: {p['card_alt']};
        border: 1px solid {p['border']};
        border-radius: 9px;
    }}
    QFrame.RowCard:hover {{
        background-color: {p['hover']};
    }}
    QFrame.IconBox {{
        background-color: {p['chip']};
        border-radius: 8px;
    }}
    QFrame.WarnCard {{
        background-color: {p['warn_bg']};
        border: 1px solid {p['warn_border']};
        border-radius: 8px;
    }}
    QFrame#ToastFrame {{
        background-color: {p['card_alt']};
        border: 1px solid {p['accent']};
        border-radius: 10px;
    }}
    QLabel.WarnLabel {{
        color: {p['warn']};
        font-size: 12px;
        background: transparent;
    }}
    QLabel.Secondary {{
        color: {p['secondary']};
        font-size: 12px;
        background: transparent;
    }}
    QLabel.Muted {{
        color: {p['muted']};
        font-size: 11.5px;
        background: transparent;
    }}
    QLabel.Mono {{
        font-family: "JetBrains Mono", "Fira Code", monospace;
        font-size: 11.5px;
        color: {p['secondary']};
        background: transparent;
    }}
    QLabel.PageTitle {{
        font-size: 21px;
        font-weight: 700;
        color: {p['text']};
        background: transparent;
    }}
    QLabel.SectionTitle {{
        font-size: 13.5px;
        font-weight: 600;
        color: {p['text']};
        background: transparent;
    }}
    QLabel.SidebarHeader {{
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.7px;
        color: {p['muted']};
        background: transparent;
        padding-left: 6px;
        padding-top: 4px;
    }}
    QLabel#LogoBadge {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p['accent']}, stop:1 {p['accent_hover']});
        color: {p['accent_text']};
        font-size: 12px;
        font-weight: 800;
        border-radius: 7px;
    }}
    QLabel.Pill {{
        background-color: {p['chip']};
        color: {p['secondary']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel.PillOk {{
        background-color: {p['ok_bg']};
        color: {p['ok']};
        border: none;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel.PillWarn {{
        background-color: {p['warn_bg']};
        color: {p['warn']};
        border: none;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel.PillErr {{
        background-color: {p['err_bg']};
        color: {p['err']};
        border: none;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel.PillInfo {{
        background-color: {p['accent_soft']};
        color: {p['accent_hover']};
        border: none;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {p['card_alt']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p['hover']};
        border-color: {p['accent']};
    }}
    QPushButton:disabled {{
        color: {p['muted']};
    }}
    QPushButton#PrimaryBtn {{
        background-color: {p['accent']};
        color: {p['accent_text']};
        border: none;
        font-weight: 700;
        font-size: 13px;
        padding: 10px 22px;
        border-radius: 9px;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {p['accent_hover']};
    }}
    QPushButton.ChipBtn {{
        background-color: {p['chip']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton.ChipBtn:hover {{
        background-color: {p['hover']};
        border-color: {p['accent']};
    }}
    QPushButton.ChipBtn[active="true"] {{
        background-color: {p['accent_soft']};
        border-color: {p['accent']};
        color: {p['text']};
        font-weight: 600;
    }}
    QPushButton.NavBtn {{
        text-align: left;
        background-color: transparent;
        border: none;
        border-left: 3px solid transparent;
        border-radius: 7px;
        padding: 7px 10px;
        color: {p['secondary']};
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton.NavBtn:hover {{
        background-color: {p['card_alt']};
        color: {p['text']};
    }}
    QPushButton.NavBtn[active="true"] {{
        background-color: {p['chip']};
        border-left: 3px solid {p['accent']};
        color: {p['text']};
        font-weight: 600;
    }}
    QPushButton.BuildBtn {{
        text-align: left;
        background-color: transparent;
        border: none;
        border-left: 2px solid transparent;
        border-radius: 6px;
        padding: 6px 10px;
        color: {p['secondary']};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton.BuildBtn:hover {{
        background-color: {p['card_alt']};
        color: {p['text']};
    }}
    QPushButton.BuildBtn[active="true"] {{
        background-color: {p['card_alt']};
        border-left: 2px solid {p['accent']};
        color: {p['text']};
        font-weight: 600;
    }}
    QPushButton.IconBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 5px 7px;
        color: {p['secondary']};
        font-size: 11.5px;
        font-weight: 600;
    }}
    QPushButton.IconBtn:hover {{
        background-color: {p['card_alt']};
        color: {p['text']};
    }}
    QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextBrowser, QListWidget {{
        background-color: {p['input_bg']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 12.5px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border-color: {p['accent']};
    }}
    QListWidget::item {{
        padding: 7px 9px;
        border-radius: 6px;
    }}
    QListWidget::item:selected {{
        background-color: {p['accent_soft']};
        color: {p['text']};
    }}
    QListWidget::item:hover {{
        background-color: {p['hover']};
    }}
    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 10px;
        background-color: {p['card']};
        top: 6px;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {p['secondary']};
        border: 1px solid {p['border']};
        border-radius: 14px;
        padding: 5px 14px;
        margin-right: 6px;
        font-size: 12px;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        background-color: {p['card_alt']};
        color: {p['text']};
    }}
    QTabBar::tab:selected {{
        background-color: {p['accent_soft']};
        border-color: {p['accent']};
        color: {p['text']};
        font-weight: 600;
    }}
    QProgressBar {{
        border: 1px solid {p['border']};
        border-radius: 5px;
        background-color: {p['input_bg']};
        text-align: center;
        height: 16px;
        font-size: 11px;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 4px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p['muted']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QCheckBox {{
        spacing: 7px;
        background: transparent;
        font-size: 12.5px;
    }}
    """
