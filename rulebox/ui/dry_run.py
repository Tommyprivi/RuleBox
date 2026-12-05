"""Dry-run window: which files a rule would affect, without changing anything."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from rulebox.core.engine import Preview
from rulebox.core.rules import Rule

from .context import AppContext, shorten_path
from .kit import Dialog, label


def _short(result: str) -> str:
    return shorten_path(result) if ("\\" in result or "/" in result) else result


class DryRunDialog(Dialog):
    def __init__(self, ctx: AppContext, rule: Rule, parent=None, allow_run: bool = True):
        super().__init__(parent, f"Test: {rule.name or 'Untitled rule'}", 880)
        self.ctx, self.rule = ctx, rule
        self.resize(920, 560)

        folders = [Path(rule.folder)] if rule.folder else ctx.watcher.active_folders()
        self.previews: list[Preview] = []
        for folder in folders:
            self.previews.extend(ctx.engine.preview(rule, folder))
        self._todo = [p for p in self.previews if not p.already_done]
        done = len(self.previews) - len(self._todo)

        if not folders:
            summary = "Add a watched folder first — there's nothing to test against yet."
        elif not self.previews:
            summary = "No files currently match this rule, so nothing would change."
        else:
            n = len(self._todo)
            summary = (f"{n} file{'s' if n != 1 else ''} would be affected"
                       f"{f' · {done} already processed' if done else ''}. Nothing has been changed yet.")
        self.body.addWidget(label(summary, "muted", wrap=True))

        if self.previews:
            table = QTableWidget(len(self.previews), 3)
            table.setHorizontalHeaderLabels(["File", "What would happen", "Status"])
            table.verticalHeader().hide()
            table.setShowGrid(False)
            table.setAlternatingRowColors(True)
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            table.setFocusPolicy(table.focusPolicy().NoFocus)
            table.setWordWrap(False)
            header = table.horizontalHeader()
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
            table.setColumnWidth(0, 230)
            for row, p in enumerate(self.previews):
                name = QTableWidgetItem(p.path.name)
                name.setToolTip(str(p.path))
                what = QTableWidgetItem("  →  ".join(f"{s.action}: {_short(s.result)}" for s in p.steps))
                what.setToolTip("\n".join(f"{s.action}: {s.result}" for s in p.steps))
                status = QTableWidgetItem("Already done" if p.already_done else "Will run")
                for col, item in enumerate((name, what, status)):
                    table.setItem(row, col, item)
            self.body.addWidget(table, 1)

        if allow_run and self._todo:
            self.add_button("Close", role="reject")
            n = len(self._todo)
            self.add_button(f"Run on {n} file{'s' if n != 1 else ''}", "primary", "play", role="accept")
        else:
            if not allow_run and self.previews:
                self.footer.insertWidget(0, label("Save the rule to run it.", "caption"))
            self.add_button("Close", "primary", role="reject")

    def run_now(self) -> int:
        self.ctx.watcher.run_rule_on(self.rule.id, [p.path for p in self._todo])
        return len(self._todo)
