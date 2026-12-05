"""Background folder watching (watchdog) + a single worker thread that applies rules."""
from __future__ import annotations

import logging
import os
import queue
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .config import ConfigStore
from .engine import DOWNLOAD_SUFFIXES, Engine, is_ignorable
from .platform import path_key
from .rules import Rule

log = logging.getLogger(__name__)

EventCallback = Callable[[str, str], None]  # (level: info|success|error, message)


def is_ready(path: Path) -> bool | None:
    """True = ready, False = still being written/locked, None = gone or empty placeholder."""
    try:
        st = path.stat()
    except OSError:
        return None
    if st.st_size == 0:
        return None  # e.g. Firefox's placeholder before the real download lands
    if getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_READONLY:
        return True  # read-only files can't be opened for writing, but they're complete
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))  # no O_CREAT: never creates ghost files
        os.close(fd)
        return True
    except FileNotFoundError:
        return None
    except OSError:
        return False


def wait_until_stable(path: Path, timeout: float, interval: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        ready = is_ready(path)
        if ready is None:
            return False
        try:
            size = path.stat().st_size
        except OSError:
            return False
        if ready and size == last:
            return True
        last = size if ready else None
        time.sleep(interval)
    return False


@dataclass
class Job:
    path: Path
    existing: bool = False      # file was already there (scan) vs. just arrived
    rule_id: str | None = None  # force a specific rule (from "Run now" in the dry-run window)
    dropped: bool = False       # dragged onto the Magic Drop Zone


class _Handler(FileSystemEventHandler):
    def __init__(self, watcher: "FolderWatcher"):
        self.watcher = watcher

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.watcher.submit(Job(Path(event.src_path)))

    def on_moved(self, event: FileSystemEvent) -> None:
        # Only the browser hand-off ("file.pdf.crdownload" -> "file.pdf"). Office apps also save via
        # temp-file renames; reacting to those would move documents while they are being edited.
        if not event.is_directory and Path(event.src_path).suffix.lower() in DOWNLOAD_SUFFIXES:
            self.watcher.submit(Job(Path(event.dest_path)))


class FolderWatcher:
    def __init__(self, store: ConfigStore, engine: Engine, on_event: EventCallback):
        self.store = store
        self.engine = engine
        self.on_event = on_event
        self._queue: queue.Queue[Job | None] = queue.Queue()
        self._pending: set[str] = set()
        self._ignored: dict[str, float] = {}
        self._lock = threading.Lock()
        self._observer: Observer | None = None
        self._worker: threading.Thread | None = None
        self._rescan: threading.Thread | None = None
        self._stop = threading.Event()

    # ------------------------------------------------------------------ #
    @property
    def watching(self) -> bool:
        return bool(self.store.setting("watching"))

    def set_watching(self, on: bool) -> None:
        with self.store.edit() as cfg:
            cfg["settings"]["watching"] = on
        if not on:
            self._drain()

    def start(self) -> None:
        self._stop.clear()
        self._worker = threading.Thread(target=self._work_loop, name="rulebox-worker")
        self._worker.start()
        self._rescan = threading.Thread(target=self._rescan_loop, name="rulebox-rescan", daemon=True)
        self._rescan.start()
        self.reload()

    def stop(self) -> None:
        self._stop.set()
        self._stop_observer()
        self._drain()
        self._queue.put(None)
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=30)  # let an in-progress copy finish cleanly

    def reload(self) -> None:
        """Re-read the folder list (call after adding/removing/pausing folders)."""
        self._stop_observer()
        observer = Observer()
        active = 0
        for folder in self.active_folders():
            try:
                observer.schedule(_Handler(self), str(folder), recursive=False)
                active += 1
            except Exception as exc:
                self._emit("error", f"Can't watch {folder}: {exc}")
        try:
            observer.start()
            self._observer = observer
        except Exception as exc:
            self._emit("error", f"Folder watching failed to start: {exc}")
        log.info("Watching %d folder(s)", active)

    def _stop_observer(self) -> None:
        if self._observer:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:
                log.exception("Error stopping observer")
            self._observer = None

    def active_folders(self) -> list[Path]:
        folders = []
        for f in self.store.snapshot()["folders"]:
            path = Path(f["path"])
            if not f.get("paused") and path.is_dir():
                folders.append(path)
        return folders

    # ------------------------------------------------------------------ #
    @staticmethod
    def _key(path: Path) -> str:
        return path_key(path)

    def ignore(self, path: Path, seconds: float = 120) -> None:
        """Don't react to this path for a while (files RuleBox itself just moved or restored)."""
        with self._lock:
            self._ignored[self._key(path)] = time.monotonic() + seconds

    def _is_ignored(self, path: Path) -> bool:
        now = time.monotonic()
        with self._lock:
            self._ignored = {k: v for k, v in self._ignored.items() if v > now}
            return self._key(path) in self._ignored

    def submit(self, job: Job) -> None:
        forced = job.rule_id is not None or job.dropped
        if (not forced and not self.watching) or is_ignorable(job.path) or self._is_ignored(job.path):
            return
        key = self._key(job.path)
        with self._lock:
            if key in self._pending:
                return
            self._pending.add(key)
        self._queue.put(job)

    def scan(self, folder: Path) -> int:
        """Queue every file already in the folder (rules that already ran on a file are skipped)."""
        count = 0
        try:
            for entry in os.scandir(folder):
                if entry.is_file():
                    self.submit(Job(Path(entry.path), existing=True))
                    count += 1
        except OSError as exc:
            self._emit("error", f"Can't read {folder}: {exc}")
        return count

    def run_rule_on(self, rule_id: str, files: list[Path]) -> None:
        for path in files:
            self.submit(Job(path, existing=True, rule_id=rule_id))

    def drop(self, paths: list[Path]) -> int:
        """Files dragged onto the Drop Zone: sort them right away with the active rules."""
        count = 0
        for path in paths:
            if path.is_file():
                self.submit(Job(path, existing=True, dropped=True))
                count += 1
            elif path.is_dir():
                self._emit("info", f"{path.name} is a folder — drop files instead")
        return count

    def drop_home(self) -> Path:
        home = str(self.store.setting("drop_home") or "").strip()
        return Path(home) if home and Path(home).is_dir() else Path.home() / "Downloads"

    def _drain(self) -> None:
        try:
            while True:
                job = self._queue.get_nowait()
                if job is None:
                    self._queue.put(None)
                    break
                with self._lock:
                    self._pending.discard(self._key(job.path))
        except queue.Empty:
            pass

    # ------------------------------------------------------------------ #
    def _rescan_loop(self) -> None:
        last = time.monotonic()
        while not self._stop.wait(30):
            minutes = float(self.store.setting("rescan_minutes") or 0)
            if minutes <= 0 or not self.watching or time.monotonic() - last < minutes * 60:
                continue
            last = time.monotonic()
            for folder in self.active_folders():
                self.scan(folder)

    def _work_loop(self) -> None:
        while True:
            job = self._queue.get()
            if job is None or self._stop.is_set():
                break
            try:
                if job.rule_id is None and not job.dropped and not self.watching:
                    continue
                if not job.existing:
                    time.sleep(1.5)  # let the writing program finish
                ok = wait_until_stable(job.path, timeout=3 if job.existing else 120,
                                       interval=0.3 if job.existing else 1.0)
                if ok and not self._is_ignored(job.path):
                    self._process(job)
                elif job.path.exists() and is_ready(job.path) is False:
                    log.info("Skipped %s: still in use (will retry on next rescan)", job.path.name)
            except Exception as exc:  # one bad file must never stop the worker
                log.exception("Error processing %s", job.path)
                self._emit("error", f"{job.path.name}: {exc}")
            finally:
                with self._lock:
                    self._pending.discard(self._key(job.path))

    def _base_folder(self, path: Path) -> Path | None:
        parent = self._key(path.parent)
        for f in self.store.snapshot()["folders"]:
            if self._key(Path(f["path"])) == parent:
                return Path(f["path"])
        return None

    def _process(self, job: Job) -> None:
        rules = [Rule.from_dict(r) for r in self.store.snapshot()["rules"]]
        if job.dropped:
            rule, batch, final = self.engine.sort_dropped(rules, job.path, self.drop_home(), notify=self.ignore)
            if rule is None:
                self._emit("info", f"No rule matched {job.path.name}")
            elif batch.operations:
                where = f" → {final.parent}" if final else " → Trash"
                self._emit("success", f"{rule.name}: {job.path.name}{where}")
            return

        base = self._base_folder(job.path)
        if base is None:
            return
        if job.rule_id:
            rule = next((r for r in rules if r.id == job.rule_id), None)
        else:
            rule = self.engine.matching_rule(rules, job.path, base)
        if rule is None or self.engine.state.was_processed(job.path, rule.id):
            return
        batch, final = self.engine.run(rule, job.path, base, notify=self.ignore)
        if batch.operations:
            where = f" → {final.parent}" if final and final.parent != job.path.parent else ""
            self._emit("success", f"{rule.name}: {job.path.name}{where}")

    def _emit(self, level: str, message: str) -> None:
        log.info("[%s] %s", level, message)
        try:
            self.on_event(level, message)
        except Exception:
            log.exception("Event callback failed")
