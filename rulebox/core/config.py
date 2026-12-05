"""Settings and app data stored as JSON in %APPDATA%\\RuleBox."""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .platform import app_data_dir  # noqa: F401  (re-exported)

log = logging.getLogger(__name__)


def write_json_atomic(path: Path, data) -> None:
    """Write to a temp file then swap it in; retries if antivirus/backup briefly locks the file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    for attempt in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


def read_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, OSError):
        log.exception("Unreadable %s — keeping a backup and starting fresh", path)
        try:
            shutil.copy2(path, path.with_suffix(path.suffix + ".corrupt"))
        except OSError:
            pass
        return default


DEFAULT_CONFIG: dict = {
    "folders": [],  # [{"path": str, "paused": bool}]
    "rules": [],    # Rule.to_dict()
    "settings": {
        "theme": "dark",          # dark | light | system
        "hotkey": "<ctrl>+<alt>+<space>",  # global shortcut for the Drop Zone
        "drop_home": "",          # base for relative destinations of dropped files ("" = Downloads)
        "watching": True,
        "start_minimized": False,
        "close_to_tray": True,
        "notifications": True,
        "rescan_minutes": 15,     # 0 = off. Needed for date-based rules ("older than 30 days").
    },
}


class ConfigStore:
    """Thread-safe settings store."""

    def __init__(self, path: Path | None = None):
        self.path = path or app_data_dir() / "config.json"
        self._lock = threading.RLock()
        loaded = read_json(self.path, {})
        data = copy.deepcopy(DEFAULT_CONFIG)
        if isinstance(loaded, dict):
            for key, value in loaded.items():
                if key == "settings" and isinstance(value, dict):
                    data["settings"].update(value)
                elif key in data:
                    data[key] = value
        self._data = data

    def snapshot(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def setting(self, key: str):
        with self._lock:
            return self._data["settings"].get(key, DEFAULT_CONFIG["settings"].get(key))

    @contextmanager
    def edit(self) -> Iterator[dict]:
        """`with store.edit() as cfg: ...` — saved automatically when the block ends."""
        with self._lock:
            draft = copy.deepcopy(self._data)
            yield draft
            write_json_atomic(self.path, draft)
            self._data = draft
