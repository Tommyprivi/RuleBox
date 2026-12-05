"""Settings page."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from rulebox import APP_NAME, APP_VERSION
from rulebox.core import autostart
from rulebox.core.config import app_data_dir
from rulebox.core.hotkey import is_valid_combo
from rulebox.core.platform import show_in_file_manager

from .context import AppContext, toast
from .kit import Button, Card, ComboBox, IconLabel, Page, Switch, label, theme

THEMES = {"dark": "Dark", "light": "Light", "system": "Match system"}
RESCAN = {0: "Off", 5: "Every 5 minutes", 15: "Every 15 minutes", 30: "Every 30 minutes", 60: "Every hour"}


class SettingRow(QWidget):
    def __init__(self, icon_name: str, title: str, text: str, control: QWidget):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 13, 18, 13)
        lay.setSpacing(14)
        lay.addWidget(IconLabel(icon_name, 18))
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addWidget(label(title, "strong"))
        texts.addWidget(label(text, "caption", wrap=True))
        lay.addLayout(texts, 1)
        lay.addWidget(control)


def group(title: str, rows: list[QWidget]) -> QWidget:
    host = QWidget()
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    lay.addWidget(label(title.upper(), "section"))
    card = Card(flat=True)
    cl = QVBoxLayout(card)
    cl.setContentsMargins(0, 4, 0, 4)
    cl.setSpacing(0)
    for row in rows:
        cl.addWidget(row)
    lay.addWidget(card)
    return host


class SettingsPage(Page):
    theme_changed = Signal(str)
    hotkey_changed = Signal(str)

    def __init__(self, ctx: AppContext):
        super().__init__("Settings", f"{APP_NAME} {APP_VERSION} · 100% offline · no telemetry")
        self.ctx = ctx
        s = ctx.store.snapshot()["settings"]

        self.theme = ComboBox(THEMES, s.get("theme", "dark"), 190)
        self.theme.currentIndexChanged.connect(lambda _i: self._set_theme(self.theme.currentData()))

        self.watching = Switch(ctx.watcher.watching)
        self.watching.toggledByUser.connect(self._set_watching)
        startup = Switch(autostart.is_enabled())
        startup.toggledByUser.connect(self._set_startup)
        minimized = Switch(bool(s.get("start_minimized")))
        minimized.toggledByUser.connect(lambda on: ctx.set_setting("start_minimized", on))
        close_tray = Switch(bool(s.get("close_to_tray", True)))
        close_tray.toggledByUser.connect(lambda on: ctx.set_setting("close_to_tray", on))
        notify = Switch(bool(s.get("notifications", True)))
        notify.toggledByUser.connect(lambda on: ctx.set_setting("notifications", on))
        self.rescan = ComboBox(RESCAN, int(s.get("rescan_minutes", 15)), 190)
        self.rescan.currentIndexChanged.connect(lambda _i: ctx.set_setting("rescan_minutes", self.rescan.currentData()))

        self.hotkey = QLineEdit(s.get("hotkey", ""))
        self.hotkey.setPlaceholderText("<ctrl>+<alt>+<space>")
        self.hotkey.setFixedWidth(190)
        self.hotkey.editingFinished.connect(self._set_hotkey)

        drop_home = QWidget()
        dh = QHBoxLayout(drop_home)
        dh.setContentsMargins(0, 0, 0, 0)
        self.drop_home = QLineEdit(s.get("drop_home", ""))
        self.drop_home.setPlaceholderText(str(Path.home() / "Downloads"))
        self.drop_home.setFixedWidth(230)
        self.drop_home.editingFinished.connect(lambda: ctx.set_setting("drop_home", self.drop_home.text().strip()))
        browse = Button("", "folder", tooltip="Browse…")
        browse.clicked.connect(self._browse_drop_home)
        dh.addWidget(self.drop_home)
        dh.addWidget(browse)

        data = Button("Open", "folder")
        data.clicked.connect(lambda: show_in_file_manager(app_data_dir()))

        self.body.addWidget(group("Appearance", [
            SettingRow("palette", "Theme", "Dark, light, or follow your system", self.theme),
        ]))
        self.body.addSpacing(18)
        self.body.addWidget(group("Behavior", [
            SettingRow("eye", "Active watching", "Organize new files the moment they arrive", self.watching),
            SettingRow("power", "Run on startup", "Start quietly in the system tray when you sign in", startup),
            SettingRow("home", "Start minimized", "Open in the tray instead of showing this window", minimized),
            SettingRow("x", "Keep running when closed", "Closing the window keeps RuleBox in the tray", close_tray),
            SettingRow("bell", "Notifications", "Tell me when files are organized in the background", notify),
            SettingRow("refresh", "Rescan folders", "Re-check existing files periodically (for date-based rules)",
                       self.rescan),
        ]))
        self.body.addSpacing(18)
        self.body.addWidget(group("Magic Drop Zone", [
            SettingRow("keyboard", "Global shortcut", "Show or hide the Drop Zone from anywhere. "
                       "macOS: allow RuleBox in Privacy › Accessibility.", self.hotkey),
            SettingRow("drop", "Home for dropped files", "Relative rule destinations (like “Invoices”) are created "
                       "here for files you drop", drop_home),
        ]))
        self.body.addSpacing(18)
        self.body.addWidget(group("About", [
            SettingRow("info", f"{APP_NAME} {APP_VERSION}", "Free & open source (MIT). Settings and the activity "
                       "log are stored locally.", data),
        ]))
        ctx.signals.watching_changed.connect(self.watching.setCheckedSilently)

    def _set_theme(self, mode: str) -> None:
        self.ctx.set_setting("theme", mode)
        self.theme_changed.emit(mode)

    def sync_theme(self, mode: str) -> None:
        self.theme.blockSignals(True)
        self.theme.select(mode)
        self.theme.blockSignals(False)

    def _set_watching(self, on: bool) -> None:
        if on != self.ctx.watcher.watching:
            self.ctx.watcher.set_watching(on)
            self.ctx.signals.watching_changed.emit(on)

    def _set_startup(self, on: bool) -> None:
        try:
            autostart.set_enabled(on)
        except OSError as exc:
            toast(self, "error", "Couldn't change the startup setting", str(exc))

    def _set_hotkey(self) -> None:
        combo = self.hotkey.text().strip()
        if combo == self.ctx.store.setting("hotkey"):
            return
        if combo and not is_valid_combo(combo):
            self.hotkey.setProperty("invalid", True)
            self.hotkey.style().polish(self.hotkey)
            toast(self, "error", "Invalid shortcut", "Use a format like <ctrl>+<alt>+<space> or <cmd>+<shift>+d")
            return
        self.hotkey.setProperty("invalid", False)
        self.hotkey.style().polish(self.hotkey)
        self.ctx.set_setting("hotkey", combo)
        self.hotkey_changed.emit(combo)
        toast(self, "success", "Shortcut saved", combo or "Shortcut disabled")

    def _browse_drop_home(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Home for dropped files")
        if path:
            self.drop_home.setText(path)
            self.ctx.set_setting("drop_home", path)
