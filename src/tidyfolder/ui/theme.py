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
    danger: str
    danger_soft: str
    warning: str
    warning_soft: str
    success: str
    selection: str
    shadow: str


LIGHT = Colors(
    background="#F4F6F7",
    surface="#FFFFFF",
    raised="#FBFCFC",
    sidebar="#EDF1F1",
    text="#17201F",
    muted="#5B6B69",
    faint="#8A9997",
    border="#DCE4E3",
    accent="#0E746A",
    accent_hover="#0A5F57",
    accent_soft="#DDF1EE",
    accent_text="#084C46",
    danger="#B42318",
    danger_soft="#FDECEA",
    warning="#8A5A00",
    warning_soft="#FFF5DF",
    success="#0B6B45",
    selection="#E3F2EF",
    shadow="rgba(20, 45, 42, 28)",
)

DARK = Colors(
    background="#101619",
    surface="#182024",
    raised="#1D272C",
    sidebar="#141B1F",
    text="#E8F0EE",
    muted="#A0B2AF",
    faint="#768784",
    border="#2A373B",
    accent="#39C4B2",
    accent_hover="#5BD6C6",
    accent_soft="#173B38",
    accent_text="#B8F3EA",
    danger="#FF8A80",
    danger_soft="#3A1D1B",
    warning="#F0C36A",
    warning_soft="#332A18",
    success="#6BD9A6",
    selection="#1E3A37",
    shadow="rgba(0, 0, 0, 90)",
)


def _stylesheet(c: Colors) -> str:
    return f"""
    * {{
        font-family: "Segoe UI", "Noto Sans Bengali", "Nirmala UI", "Noto Sans", sans-serif;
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
        font-size: 21pt;
        font-weight: 700;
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
    QLabel#Badge {{
        background: {c.accent_soft};
        color: {c.accent_text};
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 9pt;
        font-weight: 600;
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
    QFrame#Card, QWidget#Card {{
        background: {c.surface};
        border: 1px solid {c.border};
        border-radius: 12px;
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
    QPushButton#NavButton {{
        text-align: left;
        padding: 10px 14px;
        border: none;
        border-radius: 9px;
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
        color: {c.accent_text};
        font-weight: 650;
    }}
    QPushButton {{
        background: {c.raised};
        color: {c.text};
        border: 1px solid {c.border};
        border-radius: 8px;
        padding: 7px 14px;
        min-height: 18px;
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
        color: #FFFFFF;
        border: 1px solid {c.accent};
        font-weight: 650;
        padding: 8px 18px;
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
        border-radius: 8px;
        padding: 7px 10px;
        selection-background-color: {c.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border: 1px solid {c.accent};
    }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
        background: {c.background};
        color: {c.faint};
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
        alternate-background-color: {c.raised};
        border: 1px solid {c.border};
        border-radius: 10px;
        gridline-color: {c.border};
        selection-background-color: {c.selection};
        selection-color: {c.text};
    }}
    QTableView::item, QTreeView::item {{
        padding: 5px 6px;
        border: none;
    }}
    QTableView::item:selected, QTreeView::item:selected {{
        background: {c.selection};
        color: {c.text};
    }}
    QHeaderView::section {{
        background: {c.surface};
        color: {c.muted};
        border: none;
        border-bottom: 1px solid {c.border};
        padding: 8px 6px;
        font-weight: 600;
        font-size: 9pt;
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
    QStatusBar {{
        background: {c.sidebar};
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
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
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
    app.setStyle("Fusion")
    app.setPalette(_build_palette(colors))
    app.setStyleSheet(_stylesheet(colors))
    font = QFont()
    font.setPointSize(10)
    app.setFont(font)
    return resolved


def current_colors(app: QApplication) -> Colors:
    return DARK if system_is_dark(app) else LIGHT
