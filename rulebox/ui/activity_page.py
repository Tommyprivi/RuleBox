"""Activity Log: everything RuleBox did, with one-click Undo."""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout

from rulebox.core.history import Batch, UndoError
from rulebox.core.platform import show_in_file_manager

from .context import AppContext, shorten_path, toast
from .kit import Button, Card, ElidedLabel, IconButton, IconLabel, Page, Pill, confirm, label, theme

ICONS = {"move": "move", "copy": "copy", "rename": "rename", "trash": "trash", "extract": "zip", "rmdir": "folder"}
VERBS = {"move": "Moved to", "copy": "Copied to", "rename": "Renamed to", "trash": "Moved to Trash",
         "extract": "Extracted to", "rmdir": "Removed empty folder"}
MAX_ROWS = 150


def describe(batch: Batch) -> tuple[str, str]:
    """(short one-liner, full multi-line text for the tooltip)."""
    short, full = [], []
    moves = [op for op in batch.operations if op.kind == "move"]
    for op in batch.operations:
        verb = VERBS.get(op.kind, op.kind)
        if op.kind == "rmdir":
            continue
        if op.kind == "move" and len(moves) > 1 and op is not moves[0]:
            full.append(f"{verb} {op.destination}")
            continue
        if op.kind == "trash":
            short.append(verb)
            full.append(f"{verb} (from {op.source})")
        elif op.kind == "rename":
            short.append(f"{verb} {Path(op.destination).name}")
            full.append(f"{verb} {op.destination}")
        else:
            extra = f" (+{len(moves) - 1} files)" if op.kind == "move" and len(moves) > 1 else ""
            short.append(f"{verb} {shorten_path(op.destination)}{extra}")
            full.append(f"{verb} {op.destination}\n    from {op.source}")
    return "  ·  ".join(short), "\n".join(full)


def final_location(batch: Batch) -> str:
    for op in reversed(batch.operations):
        if op.kind in ("move", "rename", "copy", "extract") and op.destination:
            return op.source if op.undone else op.destination
    return batch.operations[0].source if batch.operations else ""


def day_label(iso: str) -> str:
    when = datetime.fromisoformat(iso).date()
    delta = (datetime.now().date() - when).days
    return "Today" if delta == 0 else "Yesterday" if delta == 1 else when.strftime("%A, %B %d, %Y")


class ActivityRow(Card):
    def __init__(self, page: "ActivityPage", batch: Batch):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 11, 10, 11)
        lay.setSpacing(14)
        kinds = [op.kind for op in batch.operations if op.kind != "rmdir"]
        lay.addWidget(IconLabel(ICONS.get(kinds[-1] if kinds else "move", "move"), 18,
                                theme.c["faint"] if batch.undone else theme.c["accent"]))

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(ElidedLabel(batch.file_name, "muted" if batch.undone else "strong"))
        short, full = describe(batch)
        text.addWidget(ElidedLabel(short, "caption", tooltip=full))
        lay.addLayout(text, 1)

        lay.addWidget(Pill(batch.rule_name[:28], theme.c["muted"]))
        lay.addWidget(label(datetime.fromisoformat(batch.timestamp).strftime("%H:%M"), "caption"))
        show = IconButton("folder", "Show in folder")
        show.clicked.connect(lambda: show_in_file_manager(final_location(batch)))
        lay.addWidget(show)
        if batch.can_undo:
            undo = Button("Undo", "undo")
            undo.clicked.connect(lambda: page.undo(batch, undo))
        else:
            undo = Button("Undone", "check")
            undo.setEnabled(False)
        undo.setFixedWidth(100)
        lay.addWidget(undo)


class ActivityPage(Page):
    def __init__(self, ctx: AppContext):
        super().__init__("Activity Log", "Everything RuleBox did. Made a mistake? Undo it in one click.")
        self.ctx = ctx
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search files or rules")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.search.textChanged.connect(lambda _t: self.schedule_refresh())
        self.toolbar.addWidget(self.search)
        clear = Button("Clear log", "trash")
        clear.clicked.connect(self._clear)
        self.toolbar.addWidget(clear)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.refresh)
        self._dirty = True
        ctx.signals.activity_changed.connect(self.schedule_refresh)
        theme.changed.connect(self.schedule_refresh)

    def schedule_refresh(self) -> None:
        """Debounced, and only while visible — bulk operations stay smooth."""
        self._dirty = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, e):
        super().showEvent(e)
        if self._dirty:
            self.refresh()

    def _clear(self) -> None:
        if confirm(self, "Clear the activity log?",
                   "Your files stay where they are, but past operations can no longer be undone.", "Clear log",
                   danger=True):
            self.ctx.history.clear()
            self.refresh()

    def undo(self, batch: Batch, button: Button) -> None:
        button.setEnabled(False)
        button.setText("…")
        signals = self.ctx.signals

        def work() -> None:
            try:
                messages = self.ctx.history.undo(batch.id, notify=self.ctx.watcher.ignore)
                signals.event.emit("undo", messages[-1] if messages else "Undone")
            except UndoError as exc:
                signals.event.emit("undo_error", str(exc))
            except OSError as exc:
                signals.event.emit("undo_error", f"Couldn't undo: {exc}")
            signals.activity_changed.emit()

        threading.Thread(target=work, daemon=True).start()

    def notify_undo(self, ok: bool, message: str) -> None:
        if ok:
            toast(self, "success", "Undone", message)
        else:
            toast(self, "error", "Couldn't undo", message, 6000)

    def refresh(self) -> None:
        self._dirty = False
        self.clear_body()
        query = self.search.text().strip().lower()
        batches = [b for b in self.ctx.history.batches() if b.operations]
        if query:
            batches = [b for b in batches if query in b.file_name.lower() or query in b.rule_name.lower()]
        if not batches:
            self.body.addWidget(self.empty_state(
                "history", "Nothing here yet" if not query else "No matches",
                "When a rule organizes a file, it shows up here — with an Undo button."
                if not query else "Try a different search."))
            return
        current = None
        for batch in batches[:MAX_ROWS]:
            day = day_label(batch.timestamp)
            if day != current:
                if current is not None:
                    self.body.addSpacing(10)
                current = day
                self.body.addWidget(label(day.upper(), "section"))
            self.body.addWidget(ActivityRow(self, batch))
        if len(batches) > MAX_ROWS:
            self.body.addWidget(label(f"Showing the latest {MAX_ROWS} of {len(batches)} activities.", "caption"))
