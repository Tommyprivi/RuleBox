"""Optional global hotkey (pynput). If unavailable (e.g. Wayland, missing permission) the app keeps working."""
from __future__ import annotations

import logging
from typing import Callable

log = logging.getLogger(__name__)


class GlobalHotkey:
    def __init__(self, combo: str, callback: Callable[[], None]):
        self.combo = combo
        self.callback = callback
        self._listener = None
        self.error = ""

    def start(self) -> bool:
        self.stop()
        if not self.combo.strip():
            return False
        try:
            from pynput import keyboard

            self._listener = keyboard.GlobalHotKeys({self.combo: self.callback})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception as exc:  # ImportError, bad combo, no display server, no permission…
            self.error = str(exc) or exc.__class__.__name__
            log.warning("Global hotkey %r unavailable: %s", self.combo, self.error)
            self._listener = None
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None


def is_valid_combo(combo: str) -> bool:
    try:
        from pynput import keyboard

        keyboard.HotKey.parse(combo)
        return True
    except Exception:
        return False
