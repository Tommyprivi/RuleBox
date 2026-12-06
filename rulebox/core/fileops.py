"""Safe file operations: never overwrite, never lose data."""
from __future__ import annotations

import errno
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Iterator

from .platform import IS_WINDOWS

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_ERROR_NOT_SAME_DEVICE = 17  # Windows error code for cross-drive rename

MAX_NAME_LEN = 180
MAX_ZIP_ENTRIES = 50_000
MAX_ZIP_TOTAL_BYTES = 8 * 1024**3  # 8 GB uncompressed: protects against zip bombs


class FileOpError(Exception):
    """A user-facing error raised by a file operation."""


def sanitize_filename(name: str, max_len: int = MAX_NAME_LEN) -> str:
    """Make a string safe to use as a Windows file or folder name."""
    cleaned = _INVALID_CHARS.sub("_", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip(".").strip()
    if not cleaned:
        cleaned = "file"
    if cleaned.split(".")[0].upper() in _RESERVED:
        cleaned = "_" + cleaned
    return cleaned[:max_len].rstrip(" .") or "file"


def fingerprint(path: Path) -> tuple[int, int]:
    """(size, modification time) — used to verify a file wasn't replaced before undoing."""
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def _candidates(wanted: Path) -> Iterator[Path]:
    yield wanted
    for i in range(1, 10_000):
        yield wanted.with_name(f"{wanted.stem} ({i}){wanted.suffix}")
    raise FileOpError(f"Too many files named {wanted.name} in {wanted.parent}")


def unique_path(path: Path) -> Path:
    """First free name among 'name.ext', 'name (1).ext', ... (only a hint: may race)."""
    return next(c for c in _candidates(path) if not c.exists())


def _is_cross_device(exc: OSError) -> bool:
    return getattr(exc, "winerror", None) == _ERROR_NOT_SAME_DEVICE or exc.errno == errno.EXDEV


def _copy_exclusive(src: Path, wanted: Path) -> Path:
    """Copy src to the first free candidate name, creating it atomically (never overwrites)."""
    for candidate in _candidates(wanted):
        try:
            dst = open(candidate, "xb")
        except FileExistsError:
            continue
        try:
            with dst, open(src, "rb") as fsrc:
                shutil.copyfileobj(fsrc, dst, 1024 * 1024)
            shutil.copystat(src, candidate)
        except BaseException:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    raise AssertionError("unreachable")


def rename_no_replace(src: Path, dst: Path) -> None:
    """Atomic rename that raises FileExistsError instead of replacing an existing target.

    Windows' rename already refuses to overwrite. On Linux/macOS rename silently replaces the target,
    so files are hard-linked (fails if the name is taken) and then unlinked, and folders reserve the
    name with mkdir first (rename may replace only an *empty* folder).
    """
    if IS_WINDOWS:
        os.rename(src, dst)
        return
    if src.is_dir() and not src.is_symlink():
        os.mkdir(dst)  # FileExistsError if taken
        try:
            os.rename(src, dst)
        except OSError:
            try:
                os.rmdir(dst)
            except OSError:
                pass
            raise
        return
    try:
        if src.is_symlink():  # link() would follow it on macOS
            raise OSError(errno.EPERM, "symlink")
        os.link(src, dst)
    except FileExistsError:
        raise
    except OSError as exc:
        if _is_cross_device(exc):
            raise
        # File system without hard links (FAT/exFAT drives, some network shares): best effort.
        if os.path.lexists(dst):
            raise FileExistsError(errno.EEXIST, "File exists", str(dst)) from exc
        os.rename(src, dst)
        return
    os.unlink(src)


def safe_move(src: Path, dest_dir: Path, new_name: str | None = None) -> Path:
    """Move/rename src into dest_dir. Picks 'name (1).ext' if the name is taken. Returns the new path."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    wanted = dest_dir / (new_name or src.name)

    if str(wanted) == str(src):
        return src
    # Case-only rename in the same folder ("invoice.pdf" -> "Invoice.pdf").
    # Only when the target is missing or is this very file (case-insensitive disks); on case-sensitive
    # Linux disks "Invoice.pdf" can be a different file that must not be replaced.
    if str(wanted).lower() == str(src).lower() and (not wanted.exists() or os.path.samefile(src, wanted)):
        os.rename(src, wanted)
        return wanted

    for candidate in _candidates(wanted):
        try:
            rename_no_replace(src, candidate)
            return candidate
        except FileExistsError:
            continue
        except OSError as exc:
            if not _is_cross_device(exc):
                raise
            target = _copy_exclusive(src, candidate)
            try:
                src.unlink()
            except OSError:
                target.unlink(missing_ok=True)  # keep exactly one copy: the original
                raise
            return target
    raise AssertionError("unreachable")


def safe_copy(src: Path, dest_dir: Path, new_name: str | None = None) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    return _copy_exclusive(src, dest_dir / (new_name or src.name))


def _unique_dir(wanted: Path) -> Path:
    for candidate in _candidates(wanted):
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            continue
    raise AssertionError("unreachable")


def extract_zip(archive: Path, dest_parent: Path) -> Path:
    """Extract into a new folder named after the archive. Blocks path traversal and zip bombs."""
    try:
        zf = zipfile.ZipFile(archive)
    except zipfile.BadZipFile as exc:
        raise FileOpError(f"{archive.name} is not a valid ZIP archive") from exc

    with zf:
        members = zf.infolist()
        if len(members) > MAX_ZIP_ENTRIES:
            raise FileOpError(f"{archive.name} contains too many files")
        if sum(m.file_size for m in members) > MAX_ZIP_TOTAL_BYTES:
            raise FileOpError(f"{archive.name} is too large to extract safely")

        dest_parent.mkdir(parents=True, exist_ok=True)
        folder = _unique_dir(dest_parent / sanitize_filename(archive.stem))
        root = folder.resolve()
        try:
            for member in members:
                target = (folder / member.filename).resolve()
                if target != root and root not in target.parents:
                    raise FileOpError(f"{archive.name} contains an unsafe path: {member.filename}")
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as fsrc, open(target, "xb") as fdst:
                    shutil.copyfileobj(fsrc, fdst, 1024 * 1024)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)  # only removes the folder we just created
            raise
    return folder

