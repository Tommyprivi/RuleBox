"""Send files to the system trash and bring them back (undo) on Windows, Linux and macOS."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote

from .fileops import FileOpError, safe_move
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
    # safe_move never replaces a file that took the old name, and handles other drives.
    return safe_move(item, original.parent, original.name)


def _mount_point(path: Path) -> Path:
    path = path.resolve()
    dev = path.stat().st_dev
    while path.parent != path and path.parent.stat().st_dev == dev:
        path = path.parent
    return path


def _freedesktop_trash_dirs(original: Path) -> list[tuple[Path, Path | None]]:
    """Home trash, plus the per-drive trash used for files on other disks: (trash dir, drive top or None)."""
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Trash"
    dirs: list[tuple[Path, Path | None]] = [(home, None)]
    try:
        existing = original.parent
        while not existing.exists() and existing != existing.parent:  # folder may have been removed
            existing = existing.parent
        top = _mount_point(existing)
        uid = os.getuid()  # type: ignore[attr-defined]  (Linux only)
        dirs += [(top / ".Trash" / str(uid), top), (top / f".Trash-{uid}", top)]
    except (OSError, AttributeError):
        pass
    return dirs


def _restore_freedesktop(original: Path, deleted_after: float,
                         trash_dirs: list[tuple[Path, Path | None]] | None = None) -> Path:
    """Linux (GNOME, KDE, …): {trash}/files + {trash}/info/*.trashinfo (freedesktop.org Trash spec)."""
    best: tuple[float, Path, Path] | None = None
    for trash, top in trash_dirs if trash_dirs is not None else _freedesktop_trash_dirs(original):
        try:
            infos = list((trash / "info").glob("*.trashinfo"))
        except OSError:
            continue
        for info in infos:
            try:
                text = info.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
            recorded = Path(unquote(fields.get("Path", "")))
            if top is not None and not recorded.is_absolute():
                recorded = top / recorded  # per-drive trash stores paths relative to the drive
            if recorded != original and recorded.resolve() != original.resolve():  # e.g. /home -> /var/home
                continue
            stamp = info.stat().st_mtime
            data = trash / "files" / info.name[: -len(".trashinfo")]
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
