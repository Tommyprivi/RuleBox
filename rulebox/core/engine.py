"""Runs rules on files, previews them without touching anything (dry-run), and sorts dropped files."""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import app_data_dir, read_json, write_json_atomic
from .fileops import extract_zip, fingerprint, safe_copy, safe_move
from .history import Batch, History
from .platform import path_key
from .rules import ACTIONS, Rule, render_folder, render_name, rule_applies_to_folder, rule_matches
from .trash import send_to_trash

log = logging.getLogger(__name__)

# Temporary / system files that must never be touched.
TEMP_SUFFIXES = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload", ".temp", ".!ut"}
DOWNLOAD_SUFFIXES = {".crdownload", ".part", ".partial", ".download", ".opdownload"}
IGNORED_NAMES = {"desktop.ini", "thumbs.db", ".ds_store", ".localized"}


def is_ignorable(path: Path) -> bool:
    name = path.name.lower()
    if name in IGNORED_NAMES or path.suffix.lower() in TEMP_SUFFIXES or name.startswith(("~$", "~", ".")):
        return True
    # A download is still in progress next to it (Firefox creates the final name first).
    return any(path.with_name(path.name + s).exists() for s in DOWNLOAD_SUFFIXES)


# --------------------------------------------------------------------------- #
# Dry-run
# --------------------------------------------------------------------------- #
@dataclass
class PlannedStep:
    action: str  # label, e.g. "Move to folder"
    result: str  # where the file would end up / what happens


@dataclass
class Preview:
    path: Path
    steps: list[PlannedStep]
    already_done: bool = False


def plan(rule: Rule, path: Path, base: Path, now: datetime | None = None) -> list[PlannedStep]:
    """What the rule would do to this file. Only reads metadata — never changes anything."""
    now = now or datetime.now()
    current = path
    extracted: Path | None = None
    steps: list[PlannedStep] = []
    for action in rule.actions:
        label = ACTIONS.get(action.type, action.type)
        if action.type == "move":
            current = render_folder(action.folder, path, path, base, now) / current.name
            steps.append(PlannedStep(label, str(current)))
        elif action.type == "copy":
            steps.append(PlannedStep(label, str(render_folder(action.folder, path, path, base, now) / current.name)))
        elif action.type == "rename":
            current = current.with_name(render_name(action.pattern, path, path, now))
            steps.append(PlannedStep(label, current.name))
        elif action.type == "extract":
            if current.suffix.lower() != ".zip":
                steps.append(PlannedStep(label, "Skipped (not a .zip file)"))
            else:
                dest = render_folder(action.folder, path, path, base, now) if action.folder.strip() else current.parent
                extracted = dest / current.stem
                steps.append(PlannedStep(label, str(extracted) + os.sep))
        elif action.type == "move_extracted":
            if extracted is None:
                steps.append(PlannedStep(label, "Skipped (nothing extracted)"))
            else:
                steps.append(PlannedStep(label, str(render_folder(action.folder, path, path, base, now)) + os.sep))
        elif action.type == "trash":
            steps.append(PlannedStep(label, "Trash"))
            break
    return steps


# --------------------------------------------------------------------------- #
# Remembers which rule already ran on which file version, so rescans don't repeat work.
# --------------------------------------------------------------------------- #
class ProcessedState:
    MAX_ENTRIES = 20_000

    def __init__(self, path: Path | None = None):
        self.path = path or app_data_dir() / "state.json"
        self._lock = threading.Lock()
        raw = read_json(self.path, {})
        self._data: dict[str, dict] = raw if isinstance(raw, dict) else {}

    def was_processed(self, path: Path, rule_id: str) -> bool:
        with self._lock:
            entry = self._data.get(path_key(path))
        if not entry or rule_id not in entry.get("rules", []):
            return False
        try:
            return list(fingerprint(path)) == entry.get("fp")
        except OSError:
            return False

    def mark(self, path: Path, rule_id: str) -> None:
        try:
            fp = list(fingerprint(path))
        except OSError:
            return
        with self._lock:
            key = path_key(path)
            entry = self._data.get(key)
            if not entry or entry.get("fp") != fp:
                entry = {"fp": fp, "rules": []}
            if rule_id not in entry["rules"]:
                entry["rules"].append(rule_id)
            self._data[key] = entry
            if len(self._data) > self.MAX_ENTRIES:
                self._data = {k: v for k, v in self._data.items() if Path(k).exists()}
            try:
                write_json_atomic(self.path, self._data)
            except OSError:
                log.exception("Could not save processed state")


# --------------------------------------------------------------------------- #
# Execution
# --------------------------------------------------------------------------- #
def _move_tree_contents(src_dir: Path, dest_dir: Path, history: History, batch: Batch, notify) -> None:
    """Move every file from an extracted folder into dest_dir (keeping sub-folders), then drop empty folders."""
    for root, dirs, files in os.walk(src_dir, topdown=True):
        rel = Path(root).relative_to(src_dir)
        for name in files:
            src = Path(root) / name
            new = safe_move(src, dest_dir / rel)
            notify(new)
            history.record(batch, "move", src, new)
    for root, dirs, _files in os.walk(src_dir, topdown=False):
        folder = Path(root)
        try:
            folder.rmdir()  # only succeeds when empty
            history.record(batch, "rmdir", folder, None)
        except OSError:
            pass


class Engine:
    def __init__(self, history: History, state: ProcessedState):
        self.history = history
        self.state = state

    def matching_rule(self, rules: list[Rule], path: Path, base: Path | None) -> Rule | None:
        """First enabled rule (top to bottom) whose conditions match. base=None ignores folder scopes."""
        for rule in rules:
            if (base is None or rule_applies_to_folder(rule, base)) and rule_matches(rule, path):
                return rule
        return None

    def preview(self, rule: Rule, folder: Path) -> list[Preview]:
        """Dry-run: which files currently in the folder this rule would affect, and how."""
        try:
            files = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.name.lower())
        except OSError:
            return []
        probe = Rule.from_dict({**rule.to_dict(), "enabled": True})  # preview even if switched off
        return [Preview(p, plan(probe, p, folder), self.state.was_processed(p, rule.id))
                for p in files if not is_ignorable(p) and rule_matches(probe, p)]

    def run(self, rule: Rule, path: Path, base: Path, notify=lambda _p: None) -> tuple[Batch, Path | None]:
        """Apply the rule's actions in order. Returns the batch and the file's final path (None if trashed)."""
        batch = self.history.start_batch(rule.name, path.name)
        original = current = path
        extracted: Path | None = None
        now = datetime.now()
        for action in rule.actions:
            if action.type == "move":
                new = safe_move(current, render_folder(action.folder, current, original, base, now))
                notify(new)
                self.history.record(batch, "move", current, new)
                current = new
            elif action.type == "copy":
                copy = safe_copy(current, render_folder(action.folder, current, original, base, now))
                notify(copy)
                self.history.record(batch, "copy", current, copy)
                self.state.mark(copy, rule.id)
            elif action.type == "rename":
                new = safe_move(current, current.parent, render_name(action.pattern, current, original, now))
                notify(new)
                if new != current:
                    self.history.record(batch, "rename", current, new)
                current = new
            elif action.type == "extract" and current.suffix.lower() == ".zip":
                dest = (render_folder(action.folder, current, original, base, now)
                        if action.folder.strip() else current.parent)
                extracted = extract_zip(current, dest)
                notify(extracted)
                self.history.record(batch, "extract", current, extracted)
            elif action.type == "move_extracted" and extracted is not None:
                dest = render_folder(action.folder, current, original, base, now)
                _move_tree_contents(extracted, dest, self.history, batch, notify)
            elif action.type == "trash":
                send_to_trash(current)
                self.history.record(batch, "trash", current, None)
                return batch, None
        self.state.mark(current, rule.id)
        return batch, current

    def sort_dropped(self, rules: list[Rule], path: Path, home: Path, notify=lambda _p: None):
        """Magic Drop Zone: apply the first matching rule (any folder scope). Relative paths go under `home`."""
        rule = self.matching_rule(rules, path, None)
        if rule is None:
            return None, None, None
        batch, final = self.run(rule, path, home, notify)
        return rule, batch, final
