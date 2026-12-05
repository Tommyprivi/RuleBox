"""Send files to the system trash and bring them back (undo) on Windows, Linux and macOS."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote

from .fileops import FileOpError, unique_path
from .platform import IS_MAC, IS_WINDOWS


def send_to_trash(path: Path) -> None:
    from send2trash import send2trash

    send2trash(str(path))


def restore(original: Path, deleted_after: float) -> Path:
    """Put a trashed file back where it was. Raises FileOpError if it can't be found."""
    if IS_WINDOWS:
        from . import recyclebin

        return recyclebin.restore(original, deleted_after)
    if IS_MAC:
        return _restore_mac(original, deleted_after)
    return _restore_freedesktop(original, deleted_after)


def _move_back(item: Path, original: Path) -> Path:
    original.parent.mkdir(parents=True, exist_ok=True)
    target = unique_path(original)
    os.rename(item, target)
    return target


def _restore_freedesktop(original: Path, deleted_after: float) -> Path:
    """Linux (GNOME, KDE, …): ~/.local/share/Trash/{files,info}."""
    trash = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Trash"
    info_dir, files_dir = trash / "info", trash / "files"
    best: tuple[float, Path, Path] | None = None
    try:
        infos = list(info_dir.glob("*.trashinfo"))
    except OSError:
        infos = []
    for info in infos:
        try:
            text = info.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        if unquote(fields.get("Path", "")) != str(original):
            continue
        stamp = info.stat().st_mtime
        data = files_dir / info.name[: -len(".trashinfo")]
        if data.exists() and stamp >= deleted_after - 120 and (best is None or stamp > best[0]):
            best = (stamp, info, data)
    if best is None:
        raise FileOpError(f"{original.name} is no longer in the Trash")
    restored = _move_back(best[2], original)
    best[1].unlink(missing_ok=True)
    return restored


def _restore_mac(original: Path, deleted_after: float) -> Path:
    """macOS keeps no metadata we can read, so match by name (Finder may add a timestamp suffix)."""
    trash = Path.home() / ".Trash"
    stem, suffix = original.stem, original.suffix
    candidates = []
    try:
        for item in trash.iterdir():
            if item.suffix == suffix and item.stem.startswith(stem):
                candidates.append((item.name == original.name, item.stat().st_ctime, item))
    except OSError as exc:
        raise FileOpError("RuleBox needs Full Disk Access to read the Trash (System Settings › Privacy).") from exc
    candidates = [c for c in candidates if c[1] >= deleted_after - 120]
    if not candidates:
        raise FileOpError(f"{original.name} is no longer in the Trash")
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    return _move_back(candidates[0][2], original)
