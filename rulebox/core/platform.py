"""Operating-system specific helpers (Windows, macOS, Linux)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from rulebox import APP_NAME

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def app_data_dir() -> Path:
    """Where settings, the activity log and logs live.

    Windows: %APPDATA%\\RuleBox · macOS: ~/Library/Application Support/RuleBox · Linux: ~/.config/rulebox
    """
    override = os.environ.get("RULEBOX_DATA_DIR")
    if override:
        folder = Path(override)
    elif IS_WINDOWS:
        folder = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
    elif IS_MAC:
        folder = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_NAME.lower()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def creation_time(st: os.stat_result) -> float:
    """File creation time where the OS records it, otherwise modification time."""
    birth = getattr(st, "st_birthtime", None)  # macOS, BSD, Linux with Python 3.12+ on supported filesystems
    if birth:
        return birth
    if IS_WINDOWS:
        return st.st_ctime  # on Windows st_ctime *is* the creation time
    return st.st_mtime


def show_in_file_manager(path: str | Path) -> None:
    """Reveal a file (or open a folder) in Explorer / Finder / the Linux file manager."""
    p = Path(path)
    target = p if p.exists() else p.parent
    try:
        if IS_WINDOWS:
            if target.is_file():
                subprocess.Popen(["explorer", "/select,", str(target)])
            else:
                subprocess.Popen(["explorer", str(target)])
        elif IS_MAC:
            subprocess.Popen(["open", "-R", str(target)] if target.is_file() else ["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target if target.is_dir() else target.parent)])
    except OSError:
        pass


def same_path(a: str | Path, b: str | Path) -> bool:
    """Path equality that ignores case on Windows and macOS (case-insensitive filesystems by default)."""
    sa, sb = str(a), str(b)
    return sa.lower() == sb.lower() if (IS_WINDOWS or IS_MAC) else sa == sb


def path_key(path: str | Path) -> str:
    return str(path).lower() if (IS_WINDOWS or IS_MAC) else str(path)
