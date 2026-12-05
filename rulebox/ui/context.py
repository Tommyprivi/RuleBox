"""Objects shared by every page, plus thread-safe Qt signals."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from rulebox.core.config import ConfigStore
from rulebox.core.engine import Engine
from rulebox.core.history import History
from rulebox.core.watcher import FolderWatcher

from .kit import Toast


class Signals(QObject):
    # Emitted from worker threads; Qt delivers them safely on the UI thread.
    event = Signal(str, str)          # level, message
    folders_changed = Signal()
    rules_changed = Signal()
    activity_changed = Signal()
    watching_changed = Signal(bool)
    toggle_drop_zone = Signal()


@dataclass
class AppContext:
    store: ConfigStore
    history: History
    engine: Engine
    watcher: FolderWatcher
    signals: Signals

    def folder_paths(self) -> list[str]:
        return [f["path"] for f in self.store.snapshot()["folders"]]

    def set_setting(self, key: str, value) -> None:
        with self.store.edit() as cfg:
            cfg["settings"][key] = value


def toast(widget: QWidget, kind: str, title: str, text: str = "", duration: int = 3200) -> None:
    Toast.show_in(widget.window(), kind, title, text, duration)


def shorten_path(path: str | Path, keep: int = 2) -> str:
    r"""'C:\Users\me\Documents\Invoices\file.pdf' -> '…\Invoices\file.pdf'."""
    p = Path(path)
    parts = [x for x in p.parts if x not in ("/", "\\")]
    if len(parts) <= keep + 1:
        return str(p)
    sep = "\\" if "\\" in str(p) else "/"
    return "…" + sep + sep.join(parts[-keep:])
