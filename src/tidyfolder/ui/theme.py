"""Light and dark palettes plus the application stylesheet."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True, slots=True)
class Colors:
    background: str
    surface: str
    raised: str
    sidebar: str
    text: str
    muted: str
    faint: str
    border: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    on_accent: str
    danger: str
    danger_soft: str
    warning: str
    warning_soft: str
    success: str
    success_soft: str
    selection: str
    shadow: str


LIGHT = Colors(
    background="#F8FAFC",
    surface="#FFFFFF",
    raised="#F1F5F9",
    sidebar="#FFFFFF",
    text="#0F172A",
    muted="#64748B",
    faint="#94A3B8",
    border="#E2E8F0",
    accent="#1E3A8A",
    accent_hover="#152C6D",
    accent_soft="#EDF3FF",
    accent_text="#183273",
    on_accent="#FFFFFF",
    danger="#B42318",
    danger_soft="#FEF3F2",
    warning="#B54708",
    warning_soft="#FFFAEB",
    success="#047857",
    success_soft="#ECFDF5",
    selection="#EDF3FF",
    shadow="rgba(15, 23, 42, 30)",
)

DARK = Colors(
    background="#0B1020",
    surface="#131A2E",
    raised="#1A2340",
    sidebar="#0E1424",
    text="#E5E7EB",
    muted="#94A3B8",
    faint="#64748B",
    border="#263148",
    accent="#9FB7FF",
    accent_hover="#C7D6FF",
    accent_soft="#172447",
    accent_text="#C9D8FF",
    on_accent="#0B1020",
    danger="#FCA5A5",
    danger_soft="#3F1D1D",
    warning="#FCD34D",
    warning_soft="#3B2F14",
    success="#6EE7B7",
    success_soft="#0D2F25",
    selection="#1A2A52",
    shadow="rgba(0, 0, 0, 110)",
)


def _stylesheet(c: Colors) -> str:
    return f"""
    * {{
        font-family: "Segoe UI", "Noto Sans", system-ui, sans-serif;
        font-size: 10pt;
        outline: none;
    }}
    QMainWindow, QDialog {{
        background: {c.background};
        color: {c.text};
    }}
    QWidget {{
        color: {c.text};
    }}
    QLabel#PageTitle {{
        font-size: 22pt;
        font-weight: 700;
        letter-spacing: -0.4px;
        color: {c.text};
    }}
    QLabel#PageSubtitle {{
        color: {c.muted};
        font-size: 10.5pt;
    }}
    QLabel#SectionTitle {{
        font-weight: 650;
        font-size: 11pt;
        color: {c.text};
    }}
    QLabel#Muted, QLabel#Hint {{
        color: {c.muted};
    }}
    QLabel#Faint {{
        color: {c.faint};
    }}
    QLabel#Badge, QPushButton#Badge {{
        background: {c.accent_soft};
        color: {c.accent_text};
        border: 1px solid {c.accent};
        border-radius: 12px;
        padding: 5px 14px;
        font-size: 8pt;
        letter-spacing: 0.6px;
        font-weight: 700;
    }}
    QPushButton#Badge:hover {{
        background: {c.accent};
        color: {c.on_accent};
    }}
    QPushButton#Badge:pressed {{
        background: {c.accent_hover};
        border-color: {c.accent_hover};
        color: {c.on_accent};
    }}
    QPushButton#Badge:focus {{
        border: 1px solid {c.accent};
        padding: 5px 14px;
    }}
    QLabel#WarningBanner {{
        background: {c.warning_soft};
        color: {c.warning};
        border: 1px solid {c.warning};
        border-radius: 8px;
        padding: 9px 12px;
    }}
    QLabel#DangerBanner {{
        background: {c.danger_soft};
        color: {c.danger};
        border: 1px solid {c.danger};
        border-radius: 8px;
        padding: 9px 12px;
    }}
    QLabel#EmptyTitle {{
        font-size: 16pt;
        font-weight: 650;
        color: {c.text};
    }}
    QFrame#NoticeCard {{
        background: {c.accent_soft};
        border: 1px solid {c.accent};
        border-radius: 12px;
    }}
    QFrame#NoticeCard[tone="success"] {{
        background: {c.success_soft};
        border-color: {c.success};
    }}
    QFrame#NoticeCard[tone="warning"] {{
        background: {c.warning_soft};
        border-color: {c.warning};
    }}
    QFrame#NoticeCard[tone="danger"] {{
        background: {c.danger_soft};
        border-color: {c.danger};
    }}
    QLabel#NoticeTitle {{
        font-size: 10.5pt;
        font-weight: 650;
        color: {c.text};
    }}
    QLabel#NoticeBody {{
        color: {c.muted};
    }}
    QPushButton[role="notice"] {{
        background: transparent;
        color: {c.accent_text};
        border: 1px solid {c.accent};
        border-radius: 8px;
        padding: 6px 12px;
        min-height: 18px;
        font-weight: 600;
    }}
    QPushButton[role="notice"]:hover {{
        background: {c.surface};
        border-color: {c.accent};
    }}
    QPushButton#NoticeClose {{
        background: transparent;
        color: {c.muted};
        border: none;
        border-radius: 14px;
        padding: 0;
        min-width: 28px;
        max-width: 28px;
        min-height: 28px;
        max-height: 28px;
        font-size: 13pt;
    }}
    QPushButton#NoticeClose:hover {{
        background: {c.raised};
        color: {c.text};
    }}
    QPushButton#NoticeClose:pressed {{
        background: {c.border};
    }}
    QFrame#Card, QWidget#Card {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 14px;
    }}
    QFrame#Separator {{
        background: {c.border};
        max-height: 1px;
        border: none;
    }}
    #Sidebar {{
        background: {c.sidebar};
        border-right: 1px solid {c.border};
    }}
    QLabel#BrandName {{
        font-size: 15pt;
        font-weight: 700;
        color: {c.text};
    }}
    QLabel#BrandTag {{
        color: {c.muted};
        font-size: 8.5pt;
    }}
        QLabel#SidebarStatus {{
            color: {c.muted};
            font-size: 8.5pt;
        }}
        QLabel#StatusDot {{
            background: {c.success};
            border-radius: 4px;
        }}
        QLabel#SidebarMeta {{
            color: {c.muted};
            font-size: 8.5pt;
        }}
    QPushButton#NavButton {{
        text-align: left;
        padding: 11px 14px;
        min-height: 22px;
        border: 1px solid transparent;
        border-radius: 10px;
        background: transparent;
        color: {c.muted};
        font-weight: 550;
    }}
    QPushButton#NavButton:hover {{
        background: {c.raised};
        color: {c.text};
    }}
    QPushButton#NavButton:checked {{
        background: {c.accent_soft};
        border-color: {c.accent_soft};
        color: {c.accent_text};
        font-weight: 650;
    }}
    QPushButton {{
        background: {c.surface};
        color: {c.text};
        border: 1px solid {c.border};
        border-radius: 9px;
        padding: 8px 12px;
        min-height: 20px;
    }}
    QPushButton:focus {{
        border: 2px solid {c.accent};
        padding: 7px 13px;
    }}
    QPushButton:hover {{
        border-color: {c.accent};
        background: {c.surface};
    }}
    QPushButton:pressed {{
        background: {c.accent_soft};
    }}
    QPushButton:disabled {{
        color: {c.faint};
        background: {c.background};
        border-color: {c.border};
    }}
    QPushButton[role="primary"] {{
        background: {c.accent};
        color: {c.on_accent};
        border: 1px solid {c.accent};
        font-weight: 650;
        padding: 9px 18px;
    }}
    QPushButton[role="primary"]:hover {{
        background: {c.accent_hover};
        border-color: {c.accent_hover};
    }}
    QPushButton[role="primary"]:disabled {{
        background: {c.faint};
        border-color: {c.faint};
        color: {c.background};
    }}
    QPushButton[role="danger"] {{
        color: {c.danger};
        border-color: {c.danger};
        background: transparent;
    }}
    QPushButton[role="danger"]:hover {{
        background: {c.danger_soft};
    }}
    QPushButton[role="ghost"] {{
        background: transparent;
        border-color: transparent;
        color: {c.muted};
    }}
    QPushButton[role="ghost"]:hover {{
        background: {c.raised};
        color: {c.text};
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 9px;
        padding: 8px 11px;
        selection-background-color: {c.accent};
        selection-color: {c.on_accent};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border: 1px solid {c.accent};
    }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
        background: {c.background};
        color: {c.faint};
    }}
    QSpinBox, QDoubleSpinBox {{
        padding-right: 26px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 22px;
        margin: 3px 3px 0 0;
        border: none;
        border-radius: 5px;
        background: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 22px;
        margin: 0 3px 3px 0;
        border: none;
        border-radius: 5px;
        background: transparent;
    }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
        background: {c.accent_soft};
    }}

    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background: {c.surface};
        border: 1px solid {c.border};
        selection-background-color: {c.accent_soft};
        selection-color: {c.text};
        padding: 4px;
    }}
    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {c.text};
    }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 17px;
        height: 17px;
    }}
    QTableView, QTreeView, QListView {{
        background: {c.surface};
        alternate-background-color: {c.background};
        border: 1px solid {c.border};
        border-radius: 12px;
        gridline-color: transparent;
        selection-background-color: {c.selection};
        selection-color: {c.text};
    }}
    QTableView::item, QTreeView::item {{
        padding: 6px 7px;
        border: none;
    }}
    QTableView::item:selected, QTreeView::item:selected {{
        background: {c.selection};
        color: {c.text};
    }}
    QHeaderView::section {{
        background: {c.background};
        color: {c.muted};
        border: none;
        border-bottom: 1px solid {c.border};
        padding: 9px 7px;
        font-weight: 650;
        font-size: 8.5pt;
    }}
    QTableCornerButton::section {{
        background: {c.surface};
        border: none;
    }}
    QProgressBar {{
        background: {c.raised};
        border: none;
        border-radius: 5px;
        max-height: 9px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background: {c.accent};
        border-radius: 5px;
    }}
    QGroupBox {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 10px;
        margin-top: 14px;
        padding: 16px 14px 12px 14px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: {c.muted};
    }}
    QTabWidget::pane {{
        border: 1px solid {c.border};
        border-radius: 10px;
        background: {c.surface};
        top: -1px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {c.muted};
        padding: 8px 16px;
        border: none;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{
        color: {c.text};
        border-bottom: 2px solid {c.accent};
        font-weight: 650;
    }}
    QTabBar::tab:hover {{
        color: {c.text};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 11px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {c.border};
        border-radius: 4px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {c.faint};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 11px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {c.border};
        border-radius: 4px;
        min-width: 32px;
    }}
    QToolTip {{
        background: {c.text};
        color: {c.background};
        border: none;
        border-radius: 6px;
        padding: 6px 8px;
    }}
    QMenuBar {{
        background: {c.background};
        color: {c.muted};
        padding: 3px 8px;
    }}
    QMenuBar::item {{
        padding: 5px 10px;
        border-radius: 6px;
        background: transparent;
    }}
    QMenuBar::item:selected {{
        background: {c.raised};
        color: {c.text};
    }}
    QStatusBar {{
        background: {c.surface};
        color: {c.muted};
        border-top: 1px solid {c.border};
    }}
    QMenu {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 8px;
        padding: 5px;
    }}
    QMenu::item {{
        padding: 7px 22px 7px 14px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background: {c.accent_soft};
        color: {c.text};
    }}
    QSplitter::handle {{
        background: {c.border};
    }}
    QToolButton {{
        border: none;
        border-radius: 7px;
        padding: 6px;
        background: transparent;
    }}
    QToolButton:hover {{
        background: {c.raised};
    }}
    """


def _build_palette(c: Colors) -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(c.background))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(c.text))
    palette.setColor(QPalette.ColorRole.Base, QColor(c.surface))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(c.raised))
    palette.setColor(QPalette.ColorRole.Text, QColor(c.text))
    palette.setColor(QPalette.ColorRole.Button, QColor(c.raised))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(c.text))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(c.accent))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(c.on_accent))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(c.text))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(c.background))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(c.faint))
    palette.setColor(QPalette.ColorRole.Link, QColor(c.accent))
    disabled = QPalette.ColorGroup.Disabled
    palette.setColor(disabled, QPalette.ColorRole.Text, QColor(c.faint))
    palette.setColor(disabled, QPalette.ColorRole.WindowText, QColor(c.faint))
    palette.setColor(disabled, QPalette.ColorRole.ButtonText, QColor(c.faint))
    return palette


def system_is_dark(app: QApplication) -> bool:
    try:
        scheme = app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except AttributeError:
        pass
    return app.palette().color(QPalette.ColorRole.Window).lightness() < 128


def apply_theme(app: QApplication, mode: str = "system") -> str:
    """Apply the stylesheet and native palette. Returns ``light`` or ``dark``."""
    resolved = mode
    if mode not in {"light", "dark"}:
        resolved = "dark" if system_is_dark(app) else "light"
    colors = DARK if resolved == "dark" else LIGHT
    app.tidyfolder_colors = colors  # type: ignore[attr-defined]
    app.setStyle("Fusion")
    app.setPalette(_build_palette(colors))
    app.setStyleSheet(_stylesheet(colors))
    font = QFont()
    font.setPointSize(10)
    app.setFont(font)
    return resolved


def current_colors(app: QApplication) -> Colors:
    return DARK if system_is_dark(app) else LIGHT
