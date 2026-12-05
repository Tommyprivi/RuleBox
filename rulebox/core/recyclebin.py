"""Restore a file from the Windows Recycle Bin (used to undo 'Move to Trash').

Each deleted item lives in <drive>\\$Recycle.Bin\\<SID>\\ as a pair of files:
  $Ixxxxxx.ext  metadata (original path, deletion time)
  $Rxxxxxx.ext  the actual content
Restoring = moving $R back to the original path and deleting $I. This works in
every Windows language, unlike invoking localized shell verbs.
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from pathlib import Path

from .fileops import FileOpError, unique_path

_FILETIME_EPOCH_OFFSET = 11_644_473_600  # seconds between 1601-01-01 and 1970-01-01


@dataclass
class RecycledItem:
    info_file: Path
    data_file: Path
    original_path: str
    deleted_at: float  # unix timestamp


def parse_info_file(data: bytes) -> tuple[str, float]:
    """Parse a $I file. Returns (original path, deletion time as unix timestamp)."""
    if len(data) < 24:
        raise ValueError("info file too short")
    version, _size, filetime = struct.unpack_from("<qqq", data, 0)
    if version == 2:  # Windows 10 / 11
        (length,) = struct.unpack_from("<i", data, 24)
        raw = data[28:28 + length * 2]
    elif version == 1:  # Windows Vista - 8.1
        raw = data[24:24 + 520]
    else:
        raise ValueError(f"unknown info file version {version}")
    path = raw.decode("utf-16-le", errors="replace").split("\x00", 1)[0]
    return path, filetime / 10_000_000 - _FILETIME_EPOCH_OFFSET


def _bin_folders(drive: str) -> list[Path]:
    root = Path(drive) / "$Recycle.Bin"
    folders = []
    try:
        for sub in os.scandir(root):
            if sub.is_dir():
                folders.append(Path(sub.path))
    except OSError:
        pass
    return folders


def find_recycled(original: Path, deleted_after: float) -> RecycledItem | None:
    """Newest Recycle Bin item for this original path, deleted after the given time."""
    wanted = str(original).lower()
    best: RecycledItem | None = None
    for folder in _bin_folders(original.anchor):
        try:
            entries = list(os.scandir(folder))
        except OSError:  # other users' bins are not accessible
            continue
        for entry in entries:
            if not entry.name.startswith("$I"):
                continue
            try:
                path, deleted = parse_info_file(Path(entry.path).read_bytes())
            except (OSError, ValueError, struct.error):
                continue
            if path.lower() != wanted or deleted < deleted_after - 120:
                continue
            data_file = folder / ("$R" + entry.name[2:])
            if data_file.exists() and (best is None or deleted > best.deleted_at):
                best = RecycledItem(Path(entry.path), data_file, path, deleted)
    return best


def restore(original: Path, deleted_after: float) -> Path:
    item = find_recycled(original, deleted_after)
    if item is None:
        raise FileOpError(f"{original.name} is no longer in the Recycle Bin")
    original.parent.mkdir(parents=True, exist_ok=True)
    target = unique_path(original)
    os.rename(item.data_file, target)
    item.info_file.unlink(missing_ok=True)
    return target
