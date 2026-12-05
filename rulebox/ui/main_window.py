"""Main window: sidebar navigation, pages, system tray, Drop Zone and global hotkey."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QStackedWidget,
    QSystemTrayIcon, QVBoxLayout, QWidget,
)

from rulebox import APP_NAME
from rulebox.core.hotkey import GlobalHotkey
from rulebox.core.platform import IS_MAC

from .activity_page import ActivityPage
from .context import AppContext, toast
from .drop_zone import DropZone
from .folders_page import FoldersPage
from .kit import GREEN, Button, app_icon, icon, label, theme
from .recipes_page import RecipesPage
from .rules_page import RulesPage
from .settings_page import SettingsPage


class StatusBadge(QAbstractButton):
    """'● Watching active' / '● Paused' — click to toggle."""

    def __init__(self):
        super().__init__()
        self.active = True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        theme.changed.connect(self.update)

    def set_active(self, active: bool) -> None:
        self.active = active
        self.setToolTip("Click to pause watching" if active else "Click to resume watching")
        self.update()

    def sizeHint(self):
        return QSize(180, 34)

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def paintEvent(self, _e):
        c = theme.c
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["hover"]))
            p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        color = QColor(GREEN if self.active else c["faint"])
        p.setPen(Qt.PenStyle.NoPen)
        if self.active:
            halo = QColor(color)
            halo.setAlpha(55)
            p.setBrush(halo)
            p.drawEllipse(QRectF(10, 11, 12, 12))
        p.setBrush(color)
        p.drawEllipse(QRectF(12.5, 13.5, 7, 7))
        p.setPen(QColor(c["text"] if self.active else c["muted"]))
        p.drawText(QRectF(32, 0, self.width() - 34, self.height()), Qt.AlignmentFlag.AlignVCenter,
                   "Watching active" if self.active else "Paused")


class Sidebar(QFrame):
    page_selected = Signal(str)

    PAGES = [("folders", "Folders", "folder"), ("rules", "Rules", "rules"), ("recipes", "Recipes", "recipes"),
             ("activity", "Activity Log", "history")]

    def __init__(self):
        super().__init__()
        self.setObjectName("Sidebar")
        self.setFixedWidth(228)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 18, 12, 14)
        lay.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 14)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(26, 26))
        brand.addWidget(logo)
        brand.addSpacing(6)
        brand.addWidget(label(APP_NAME, "brand"))
        brand.addStretch(1)
        lay.addLayout(brand)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, Button] = {}
        for key, text, icon_name in self.PAGES:
            lay.addWidget(self._nav(key, text, icon_name))
        lay.addStretch(1)

        self.status = StatusBadge()
        lay.addWidget(self.status)
        self.drop_button = Button("Drop Zone", "drop", "nav", tooltip="Show the floating Magic Drop Zone")
        lay.addWidget(self.drop_button)
        self.theme_button = Button("Light mode", "sun", "nav")
        lay.addWidget(self.theme_button)
        lay.addWidget(self._nav("settings", "Settings", "settings"))
        theme.changed.connect(self._sync_theme_button)
        self._sync_theme_button()

    def _nav(self, key: str, text: str, icon_name: str) -> Button:
        btn = Button(text, icon_name, "nav")
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self.page_selected.emit(key))
        self.group.addButton(btn)
        self.buttons[key] = btn
        return btn

    def select(self, key: str) -> None:
        self.buttons[key].setChecked(True)
        for b in self.buttons.values():
            b._recolor()

    def _sync_theme_button(self) -> None:
        dark = theme.is_dark()
        self.theme_button.setText("Light mode" if dark else "Dark mode")
        self.theme_button.setIconName("sun" if dark else "moon")


class MainWindow(QMainWindow):
    hotkey_pressed = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._quitting = False
        self._tray_hint_shown = False
        self._last_toast, self._pending_toasts = 0.0, 0

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1140, 760)
        self.setMinimumSize(900, 600)

        root = QWidget()
        root.setObjectName("Root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = Sidebar()
        h.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        self.stack.setObjectName("Content")
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.folders = FoldersPage(ctx)
        self.rules = RulesPage(ctx)
        self.recipes = RecipesPage(ctx, self.rules)
        self.activity = ActivityPage(ctx)
        self.settings = SettingsPage(ctx)
        self.pages = {"folders": self.folders, "rules": self.rules, "recipes": self.recipes,
                      "activity": self.activity, "settings": self.settings}
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.sidebar.page_selected.connect(self.show_page)
        self.show_page("folders" if ctx.folder_paths() or not ctx.store.snapshot()["rules"] else "rules")

        self.drop_zone = DropZone(ctx)
        self.sidebar.drop_button.clicked.connect(self.drop_zone.toggle)
        self.sidebar.theme_button.clicked.connect(self.toggle_theme)
        self.sidebar.status.clicked.connect(self.toggle_watching)
        self.sidebar.status.set_active(ctx.watcher.watching)
        self.settings.theme_changed.connect(theme.apply)
        self.settings.hotkey_changed.connect(self._start_hotkey)

        ctx.signals.event.connect(self.on_event)
        ctx.signals.watching_changed.connect(self._on_watching_changed)
        ctx.signals.toggle_drop_zone.connect(self.drop_zone.toggle)
        self.hotkey_pressed.connect(self.drop_zone.toggle)

        self._build_tray()
        self.hotkey: GlobalHotkey | None = None
        self._start_hotkey(ctx.store.setting("hotkey") or "")

    # ------------------------------------------------------------------ #
    def show_page(self, key: str) -> None:
        self.stack.setCurrentWidget(self.pages[key])
        self.sidebar.select(key)

    def toggle_theme(self) -> None:
        mode = "light" if theme.is_dark() else "dark"
        self.ctx.set_setting("theme", mode)
        theme.apply(mode)
        self.settings.sync_theme(mode)

    def toggle_watching(self) -> None:
        on = not self.ctx.watcher.watching
        self.ctx.watcher.set_watching(on)
        self.ctx.signals.watching_changed.emit(on)

    def _on_watching_changed(self, on: bool) -> None:
        self.sidebar.status.set_active(on)
        self.pause_action.setText("Pause watching" if on else "Resume watching")
        self.tray.setToolTip(f"{APP_NAME} — {'watching' if on else 'paused'}")

    def _start_hotkey(self, combo: str) -> None:
        if self.hotkey:
            self.hotkey.stop()
        self.hotkey = GlobalHotkey(combo, self.hotkey_pressed.emit)  # emit is thread-safe
        if combo and not self.hotkey.start():
            toast(self, "warning", "Global shortcut unavailable", self.hotkey.error or combo, 5000)

    def on_event(self, level: str, message: str) -> None:
        if level in ("undo", "undo_error"):
            self.activity.notify_undo(level == "undo", message)
            return
        self.ctx.signals.activity_changed.emit()
        visible = self.isVisible() and not self.isMinimized()
        if level == "error":
            if visible:
                toast(self, "error", "Something went wrong", message, 6000)
            else:
                self._notify(message, error=True)
        elif level == "success":
            if visible:
                toast(self, "success", "Organized", message)
            else:
                self._notify(message)
        elif level == "info" and (visible or self.drop_zone.isVisible()):
            toast(self, "info", message)

    def _notify(self, message: str, error: bool = False) -> None:
        """System notification, grouped so bulk operations don't flood the screen."""
        if not self.ctx.store.setting("notifications"):
            return
        now = time.monotonic()
        self._pending_toasts += 1
        if now - self._last_toast < 4 and not error:
            return
        text = message if self._pending_toasts == 1 else f"{self._pending_toasts} files organized"
        kind = QSystemTrayIcon.MessageIcon.Warning if error else QSystemTrayIcon.MessageIcon.Information
        self.tray.showMessage(APP_NAME, text, kind, 3500)
        self._last_toast, self._pending_toasts = now, 0

    # ------------------------------------------------------------------ #
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(f"{APP_NAME} — {'watching' if self.ctx.watcher.watching else 'paused'}")
        menu = QMenu()
        menu.addAction(QAction(f"Open {APP_NAME}", self, triggered=self.show_window))
        menu.addAction(QAction(icon("drop"), "Show Drop Zone", self, triggered=self.drop_zone.toggle))
        self.pause_action = QAction("Pause watching" if self.ctx.watcher.watching else "Resume watching", self,
                                    triggered=self.toggle_watching)
        menu.addAction(self.pause_action)
        menu.addSeparator()
        menu.addAction(QAction(f"Quit {APP_NAME}", self, triggered=self.quit_app))
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) \
                and not IS_MAC:
            self.show_window()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        tray_ok = QSystemTrayIcon.isSystemTrayAvailable()
        if not self._quitting and tray_ok and self.ctx.store.setting("close_to_tray"):
            e.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(APP_NAME, f"{APP_NAME} keeps working in the background. "
                                      "Use the tray icon to open it or quit.",
                                      QSystemTrayIcon.MessageIcon.Information, 3000)
            return
        self.quit_app()
        e.accept()

    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        if self.hotkey:
            self.hotkey.stop()
        self.drop_zone.close()
        self.tray.hide()
        self.ctx.watcher.stop()
        QApplication.quit()
