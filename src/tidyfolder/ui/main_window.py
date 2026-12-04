"""Main window: navigation rail, pages, tray and shutdown."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from tidyfolder import __version__
from tidyfolder.constants import APP_NAME
from tidyfolder.core.journal import recover_interrupted
from tidyfolder.core.settings import Settings, save_settings
from tidyfolder.services import autostart
from tidyfolder.ui.components import FadeStackedWidget
from tidyfolder.ui.i18n import tr
from tidyfolder.ui.icons import nav_icon
from tidyfolder.ui.pages.duplicates_page import DuplicatesPage
from tidyfolder.ui.pages.history_page import HistoryPage
from tidyfolder.ui.pages.organize_page import OrganizePage
from tidyfolder.ui.pages.settings_page import SettingsPage
from tidyfolder.ui.pages.watch_page import WatchPage
from tidyfolder.ui.theme import DARK, LIGHT, apply_theme
from tidyfolder.ui.watch_controller import WatchController

LOGGER = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, settings_path: Path, data_dir: Path) -> None:
        super().__init__()
        self.settings = settings
        self.settings_path = settings_path
        self.data_dir = data_dir
        self._quitting = False
        self._shut_down = False
        self._tray_notice_shown = False
        self._watch_signature: tuple | None = None
        self._autostart_setting = settings.start_with_system
        self._icon = QIcon(str(Path(__file__).resolve().parents[1] / "assets" / "icon.png"))
        self.setWindowIcon(self._icon)
        self.setMinimumSize(1080, 680)
        self._build()
        self._create_menus()
        self._create_tray()
        self._restore_geometry()
        self._connect_watch()
        self._recover_history()
        self.retranslate()
        self._apply_theme()
        self._start_watcher_if_needed()

    # -- construction -----------------------------------------------------
    def _build(self) -> None:
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        self.stack = FadeStackedWidget()
        self.organize_page = OrganizePage(self.settings, self.data_dir, self.settings_path)
        self.watch_page = WatchPage(self.settings, self.settings_path)
        self.duplicates_page = DuplicatesPage(self.settings, self.data_dir, self.settings_path)
        self.history_page = HistoryPage(self.settings, self.data_dir / "journals")
        self.settings_page = SettingsPage(self.settings, self.settings_path, self.data_dir)
        for page in (
            self.organize_page,
            self.watch_page,
            self.duplicates_page,
            self.history_page,
            self.settings_page,
        ):
            self.stack.addWidget(page)
            if hasattr(page, "activity"):
                page.activity.connect(self._set_status)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.status_label = QLabel()
        self.statusBar().addWidget(self.status_label, 1)
        self.statusBar().setSizeGripEnabled(False)

        self.organize_page.history_changed.connect(self._history_refresh)
        self.organize_page.recents_changed.connect(self.duplicates_page._populate_history)
        self.history_page.activity.connect(self._set_status)
        self.duplicates_page.activity.connect(self._set_status)
        self.watch_page.activity.connect(self._set_status)
        self.settings_page.activity.connect(self._set_status)
        self.settings_page.defaults_changed.connect(self._defaults_changed)
        self.settings_page.rules_changed.connect(self._rules_changed)
        self.settings_page.theme_changed.connect(self._theme_changed)
        self.watch_page.folders_changed.connect(self._watch_folders_changed)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(280)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 22, 18, 18)
        layout.setSpacing(5)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        self.brand_icon = QLabel()
        self.brand_icon.setPixmap(self._icon.pixmap(38, 38))
        self.brand_icon.setFixedSize(40, 40)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        self.brand_name = QLabel(APP_NAME)
        self.brand_name.setObjectName("BrandName")
        self.brand_tag = QLabel()
        self.brand_tag.setObjectName("BrandTag")
        self.brand_tag.setWordWrap(True)
        brand_text.addWidget(self.brand_name)
        brand_text.addWidget(self.brand_tag)
        brand.addWidget(self.brand_icon)
        brand.addLayout(brand_text, 1)
        layout.addLayout(brand)
        layout.addSpacing(24)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for index in range(5):
            button = QPushButton()
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(lambda _checked=False, page=index: self._switch_page(page))
            button.setShortcut(QKeySequence(f"Ctrl+{index + 1}"))
            self.nav_group.addButton(button, index)
            self.nav_buttons.append(button)
            layout.addWidget(button)
        self.nav_buttons[0].setChecked(True)
        layout.addStretch(1)
        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        status_row.setContentsMargins(2, 0, 0, 0)
        self.offline_dot = QLabel()
        self.offline_dot.setObjectName("StatusDot")
        self.offline_dot.setFixedSize(8, 8)
        self.offline_label = QLabel()
        self.offline_label.setObjectName("SidebarStatus")
        self.offline_label.setWordWrap(True)
        status_row.addWidget(self.offline_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        status_row.addWidget(self.offline_label, 1)
        self.version_label = QLabel()
        self.version_label.setObjectName("SidebarMeta")
        layout.addLayout(status_row)
        layout.addWidget(self.version_label)
        return sidebar

    def _create_menus(self) -> None:
        self.file_menu = self.menuBar().addMenu("")
        self.open_action = QAction(self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self.organize_page.browse)
        self.quit_action = QAction(self)
        self.quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.quit_action.triggered.connect(self.quit_application)
        self.file_menu.addAction(self.open_action)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.quit_action)

        self.view_menu = self.menuBar().addMenu("")
        self.page_actions: list[QAction] = []
        for index in range(5):
            action = QAction(self)
            action.setShortcut(QKeySequence(f"Ctrl+Shift+{index + 1}"))
            action.triggered.connect(lambda _checked=False, page=index: self._switch_page(page))
            self.page_actions.append(action)
            self.view_menu.addAction(action)

        self.help_menu = self.menuBar().addMenu("")
        self.about_action = QAction(self)
        self.about_action.triggered.connect(self._about)
        self.help_menu.addAction(self.about_action)

    def _create_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self._icon, self)
        menu = QMenu(self)
        self.tray_show_action = QAction(self)
        self.tray_show_action.triggered.connect(self.show_from_tray)
        self.tray_organize_action = QAction(self)
        self.tray_organize_action.triggered.connect(self._organize_from_tray)
        self.tray_quit_action = QAction(self)
        self.tray_quit_action.triggered.connect(self.quit_application)
        menu.addAction(self.tray_show_action)
        menu.addAction(self.tray_organize_action)
        menu.addSeparator()
        menu.addAction(self.tray_quit_action)
        tray.setContextMenu(menu)
        tray.setToolTip(APP_NAME)
        tray.activated.connect(self._tray_activated)
        tray.show()
        self.tray = tray

    def _restore_geometry(self) -> None:
        restored = False
        if self.settings.window_geometry:
            try:
                restored = self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode("ascii")))
            except (ValueError, UnicodeEncodeError):
                restored = False
        if not restored:
            self.resize(1180, 780)
            screen = QApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

    def _connect_watch(self) -> None:
        self.watch_controller = WatchController(self.settings, self.data_dir)
        self.watch_controller.organized.connect(self._watch_organized)
        self.watch_controller.failed.connect(self._watch_failed)
        self.watch_controller.activity.connect(self._set_status)

    def _recover_history(self) -> None:
        try:
            recovered = recover_interrupted(self.data_dir / "journals")
        except Exception:  # noqa: BLE001 - a bad journal must never block startup
            LOGGER.exception("Crash recovery failed")
            recovered = []
        self.history_page.refresh()
        self.history_page.set_recovered(len(recovered))
        if recovered:
            self.history_page.banner.show()

    def _start_watcher_if_needed(self) -> None:
        if any(folder.enabled and folder.path.is_dir() for folder in self.settings.watch_folders):
            self.watch_controller.start()
            count = len([folder for folder in self.settings.watch_folders if folder.enabled])
            self._set_status(tr("status.watching", count=count))
        self._watch_signature = self._current_watch_signature()

    def _current_watch_signature(self) -> tuple:
        return (
            self.settings.watch_settle_seconds,
            tuple((str(folder.path), folder.mode.value, folder.enabled, folder.recursive) for folder in self.settings.watch_folders),
        )

    # -- translation / theme ---------------------------------------------
    def retranslate(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.brand_tag.setText(tr("app.tagline"))
        labels = (
            tr("nav.organize"),
            tr("nav.watch"),
            tr("nav.duplicates"),
            tr("nav.history"),
            tr("nav.settings"),
        )
        for button, label in zip(self.nav_buttons, labels, strict=True):
            button.setText(label)
        self.offline_label.setText(tr("sidebar.offline"))
        self.version_label.setText(tr("sidebar.version", version=__version__))
        self.organize_page.retranslate()
        self.watch_page.retranslate()
        self.duplicates_page.retranslate()
        self.history_page.retranslate()
        self.settings_page.retranslate()
        if hasattr(self, "open_action"):
            self.file_menu.setTitle(tr("menu.file"))
            self.open_action.setText(tr("menu.open_folder"))
            self.quit_action.setText(tr("menu.quit"))
            self.view_menu.setTitle(tr("menu.view"))
            self.help_menu.setTitle(tr("menu.help"))
            self.about_action.setText(tr("menu.about"))
            for action, label in zip(self.page_actions, labels, strict=True):
                action.setText(label)
        if self.tray is not None:
            self.tray_show_action.setText(tr("tray.show"))
            self.tray_organize_action.setText(tr("nav.organize"))
            self.tray_quit_action.setText(tr("tray.quit"))
            self.tray.setToolTip(tr("tray.tooltip"))
        if not self.status_label.text():
            self.status_label.setText(tr("status.ready"))

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            resolved = apply_theme(app, self.settings.theme)
            self._nav_colors = DARK if resolved == "dark" else LIGHT
            self._update_nav_icons()
            self.organize_page.apply_colors(self._nav_colors)
            self.watch_page.apply_colors(self._nav_colors)
            self.history_page.apply_colors(self._nav_colors)
        self.duplicates_page.apply_colors(self._nav_colors)

    def _update_nav_icons(self) -> None:
        colors = getattr(self, "_nav_colors", LIGHT)
        kinds = ("organize", "watch", "duplicates", "history", "settings")
        for button, kind in zip(self.nav_buttons, kinds, strict=True):
            color = colors.accent_text if button.isChecked() else colors.muted
            button.setIcon(nav_icon(kind, color))

    def _theme_changed(self, mode: str) -> None:
        self.settings.theme = mode
        self._apply_theme()

    # -- settings/watcher events -----------------------------------------
    def _defaults_changed(self) -> None:
        self.organize_page.apply_settings()
        if self.settings.start_with_system != self._autostart_setting:
            self._autostart_setting = self.settings.start_with_system
            if not autostart.set_enabled(self.settings.start_with_system):
                QMessageBox.warning(
                    self,
                    tr("common.warning"),
                    tr("settings.autostart_failed"),
                )
        if self._current_watch_signature() != self._watch_signature:
            self._watch_signature = self._current_watch_signature()
            self._watch_folders_changed()

    def _rules_changed(self) -> None:
        self._set_status(tr("settings.saved"))

    def _watch_folders_changed(self) -> None:
        self.watch_controller.restart()
        self._watch_signature = self._current_watch_signature()
        count = len([folder for folder in self.settings.watch_folders if folder.enabled])
        if count:
            self._set_status(tr("status.watching", count=count))
        else:
            self._set_status(tr("status.ready"))

    def _watch_organized(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        root = Path(str(payload.get("root", "")))
        result = payload.get("result")
        moved = int(getattr(result, "moved", 0))
        self._history_refresh()
        self._set_status(tr("status.ready"))
        if self.tray is not None:
            self.tray.showMessage(
                tr("tray.notify_title", folder=root.name or str(root)),
                tr("tray.notify_body", moved=moved),
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )

    def _watch_failed(self, root: str, message: str) -> None:
        LOGGER.warning("Watch organize failed for %s: %s", root, message)
        self._set_status(message)

    def _history_refresh(self) -> None:
        if self.stack.currentWidget() is self.history_page:
            self.history_page.refresh()

    # -- navigation ------------------------------------------------------
    def _switch_page(self, index: int) -> None:
        if not (0 <= index < self.stack.count()):
            return
        self.stack.setCurrentIndex(index)
        self.nav_buttons[index].setChecked(True)
        self._update_nav_icons()
        if index == 3:
            self.history_page.refresh()
        elif index == 1:
            self.watch_page._refresh()  # noqa: SLF001 - keep table in sync after edits
        elif index == 4:
            self.settings_page.apply_settings()

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    # -- tray ------------------------------------------------------------
    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_from_tray()

    def show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _organize_from_tray(self) -> None:
        self.show_from_tray()
        self._switch_page(0)
        self.organize_page.browse()

    def _about(self) -> None:
        QMessageBox.about(
            self,
            tr("menu.about"),
            tr("settings.about_text", version=__version__, data=self.data_dir),
        )

    # -- shutdown --------------------------------------------------------
    def _save_window_state(self) -> None:
        try:
            self.settings.window_geometry = bytes(self.saveGeometry().toBase64().data()).decode("ascii")
            save_settings(self.settings_path, self.settings)
        except (OSError, ValueError):
            LOGGER.exception("Could not save window settings")

    def shutdown(self) -> None:
        if self._shut_down:
            return
        self._shut_down = True
        self._save_window_state()
        self.watch_controller.shutdown()
        if self.tray is not None:
            self.tray.hide()

    def quit_application(self) -> None:
        self._quitting = True
        self.shutdown()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._quitting and self.settings.close_to_tray and self.tray is not None:
            self._save_window_state()
            self.hide()
            event.ignore()
            if not self._tray_notice_shown:
                self._tray_notice_shown = True
                self.tray.showMessage(
                    tr("tray.tooltip"),
                    tr("dialog.close_to_tray"),
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            return
        self._quitting = True
        self.shutdown()
        event.accept()
