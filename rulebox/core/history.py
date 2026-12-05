"""Activity log with one-click undo."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import trash
from .config import app_data_dir, read_json, write_json_atomic
from .fileops import FileOpError, fingerprint, safe_move, unique_path
from .trash import send_to_trash

log = logging.getLogger(__name__)


@dataclass
class Operation:
    kind: str                 # move | copy | rename | trash | extract | rmdir
    source: str
    destination: str = ""     # empty for trash
    size: int = -1            # fingerprint of destination right after the operation
    mtime_ns: int = -1
    at: float = field(default_factory=time.time)
    undone: bool = False


@dataclass
class Batch:
    """Everything one rule did to one file."""
    id: str
    timestamp: str
    rule_name: str
    file_name: str
    operations: list[Operation]

    @property
    def undone(self) -> bool:
        return bool(self.operations) and all(op.undone for op in self.operations)

    @property
    def can_undo(self) -> bool:
        return any(not op.undone for op in self.operations)


class UndoError(Exception):
    """User-facing reason why an undo could not be completed."""


Notify = Callable[[Path], None]


class History:
    MAX_BATCHES = 3000

    def __init__(self, path: Path | None = None):
        self.path = path or app_data_dir() / "history.json"
        self._lock = threading.RLock()
        self._batches: list[Batch] = []
        raw = read_json(self.path, [])
        for item in raw if isinstance(raw, list) else []:
            try:
                ops = [Operation(**op) for op in item.pop("operations", [])]
                self._batches.append(Batch(operations=ops, **item))
            except TypeError:
                continue

    # ------------------------------------------------------------------ #
    def _save(self) -> None:
        try:
            write_json_atomic(self.path, [asdict(b) for b in self._batches])
        except OSError:
            log.exception("Could not save the activity log")

    def start_batch(self, rule_name: str, file_name: str) -> Batch:
        return Batch(uuid.uuid4().hex, datetime.now().isoformat(timespec="seconds"), rule_name, file_name, [])

    def record(self, batch: Batch, kind: str, source: Path, destination: Path | None = None) -> None:
        """Append an operation to a batch (saved immediately, so partial runs can be undone)."""
        op = Operation(kind=kind, source=str(source), destination=str(destination or ""))
        if destination is not None and destination.is_file():
            op.size, op.mtime_ns = fingerprint(destination)
        with self._lock:
            batch.operations.append(op)
            if batch not in self._batches:
                self._batches.append(batch)
                self._batches = self._batches[-self.MAX_BATCHES:]
            self._save()

    def batches(self) -> list[Batch]:
        """Newest first."""
        with self._lock:
            return list(reversed(self._batches))

    def clear(self) -> None:
        with self._lock:
            self._batches = []
            self._save()

    # ------------------------------------------------------------------ #
    def undo(self, batch_id: str, notify: Notify | None = None) -> list[str]:
        """Undo every operation of a batch, newest first. Returns messages describing what happened."""
        with self._lock:
            batch = next((b for b in self._batches if b.id == batch_id), None)
            if batch is None:
                raise UndoError("This activity is no longer in the log.")
            if not batch.can_undo:
                raise UndoError("This activity was already undone.")
            done: list[str] = []
            try:
                for op in reversed(batch.operations):
                    if not op.undone:
                        done.append(self._undo_op(op, notify or (lambda _p: None)))
                        op.undone = True
            finally:
                self._save()
            return done

    @staticmethod
    def _check_same_file(op: Operation, dest: Path) -> None:
        if not dest.exists():
            raise UndoError(f"{dest.name} is no longer at\n{dest}")
        if op.size >= 0 and fingerprint(dest) != (op.size, op.mtime_ns):
            raise UndoError(f"{dest.name} was modified or replaced after RuleBox handled it, "
                            "so it was left untouched.")

    def _undo_op(self, op: Operation, notify: Notify) -> str:
        source, dest = Path(op.source), Path(op.destination)

        if op.kind in ("move", "rename"):
            self._check_same_file(op, dest)
            notify(unique_path(source))
            restored = safe_move(dest, source.parent, source.name)
            notify(restored)
            return f"Restored {restored.name}"

        if op.kind == "copy":
            self._check_same_file(op, dest)
            if source.exists():
                send_to_trash(dest)  # recoverable, never a hard delete
                return f"Removed copy {dest.name}"
            # The original is gone: bring the copy back instead of deleting the only one left.
            notify(unique_path(source))
            restored = safe_move(dest, source.parent, source.name)
            notify(restored)
            return f"Restored {restored.name}"

        if op.kind == "extract":
            if dest.exists():
                send_to_trash(dest)
                return f"Moved extracted folder {dest.name} to the Trash"
            return f"Extracted folder {dest.name} was already gone"

        if op.kind == "trash":
            notify(source)
            try:
                restored = trash.restore(source, op.at)
            except FileOpError as exc:
                raise UndoError(str(exc)) from exc
            notify(restored)
            return f"Restored {restored.name} from the Trash"

        if op.kind == "rmdir":  # an emptied extraction folder that RuleBox removed
            source.mkdir(parents=True, exist_ok=True)
            return f"Recreated folder {source.name}"

        raise UndoError(f"Unknown operation: {op.kind}")
