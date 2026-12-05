"""'Run on startup' for Windows (Run key), macOS (LaunchAgent) and Linux (XDG autostart)."""
from __future__ import annotations

import os
import plistlib
import shlex
import subprocess
import sys
from pathlib import Path

from rulebox import APP_NAME

from .platform import IS_MAC, IS_WINDOWS

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_MAC_LABEL = "io.github.rulebox"


def startup_args() -> list[str]:
    if getattr(sys, "frozen", False):  # packaged app
        exe = os.environ.get("APPIMAGE") or sys.executable  # AppImage: launch the image, not the temp mount
        return [exe, "--minimized"]
    python = Path(sys.executable)
    if IS_WINDOWS and python.with_name("pythonw.exe").exists():
        python = python.with_name("pythonw.exe")
    return [str(python), str(Path(__file__).resolve().parents[2] / "main.py"), "--minimized"]


def _mac_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{_MAC_LABEL}.plist"


def _linux_desktop() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "rulebox.desktop"


def is_enabled() -> bool:
    if IS_WINDOWS:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
                winreg.QueryValueEx(key, APP_NAME)
            return True
        except OSError:
            return False
    return (_mac_plist() if IS_MAC else _linux_desktop()).exists()


def set_enabled(enabled: bool) -> None:
    args = startup_args()
    if IS_WINDOWS:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(args))
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return

    target = _mac_plist() if IS_MAC else _linux_desktop()
    if not enabled:
        target.unlink(missing_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if IS_MAC:
        with open(target, "wb") as f:
            plistlib.dump({"Label": _MAC_LABEL, "ProgramArguments": args, "RunAtLoad": True}, f)
    else:
        target.write_text(
            "[Desktop Entry]\nType=Application\n"
            f"Name={APP_NAME}\nExec={' '.join(shlex.quote(a) for a in args)}\n"
            "X-GNOME-Autostart-enabled=true\nTerminal=false\n",
            encoding="utf-8",
        )
