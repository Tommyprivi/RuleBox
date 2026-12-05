"""Folders page: add, pause, scan or remove watched folders."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMenu, QVBoxLayout

from rulebox.core.platform import same_path, show_in_file_manager

from .context import AppContext, shorten_path, toast
from .kit import GREEN, RED, Button, Card, ElidedLabel, IconButton, IconLabel, Page, Pill, confirm, icon, label, theme

QUICK_FOLDERS = [("Downloads", "Downloads"), ("Desktop", "Desktop"), ("Documents", "Documents"),
                 ("Pictures", "Pictures")]


class FolderCard(Card):
    def __init__(self, page: "FoldersPage", folder: dict):
        super().__init__()
        self.page, self.path = page, folder["path"]
        paused, exists = bool(folder.get("paused")), Path(self.path).is_dir()

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 14, 12, 14)
        lay.setSpacing(14)
        lay.addWidget(IconLabel("folder", 20, theme.c["accent"] if exists and not paused else None))

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(Path(self.path).name or self.path, "strong"))
        text.addWidget(ElidedLabel(shorten_path(self.path, 3), "caption", tooltip=self.path))
        lay.addLayout(text, 1)

        if not exists:
            lay.addWidget(Pill("Not found", RED))
        elif paused:
            lay.addWidget(Pill("Paused", theme.c["muted"]))
        else:
            lay.addWidget(Pill("Watching", GREEN))

        toggle = IconButton("play" if paused else "pause", "Resume watching" if paused else "Pause watching")
        toggle.clicked.connect(lambda: page.set_paused(self.path, not paused))
        lay.addWidget(toggle)
        run = IconButton("refresh", "Apply rules to the files already in this folder")
        run.clicked.connect(lambda: page.scan(self.path))
        lay.addWidget(run)
        more = IconButton("more", "More")
        more.clicked.connect(lambda: self._menu(more))
        lay.addWidget(more)

    def _menu(self, anchor) -> None:
        menu = QMenu(self)
        menu.addAction(icon("folder"), "Show in file manager", lambda: show_in_file_manager(self.path))
        menu.addSeparator()
        menu.addAction(icon("trash", RED), "Stop watching", lambda: self.page.remove(self.path))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))


class FoldersPage(Page):
    def __init__(self, ctx: AppContext):
        super().__init__("Folders", "New files in these folders are organized automatically.")
        self.ctx = ctx
        quick = Button("Quick add", "plus")
        quick.clicked.connect(lambda: self._quick_menu(quick))
        self.toolbar.addWidget(quick)
        add = Button("Add folder", "folder_plus", "primary")
        add.clicked.connect(self._choose)
        self.toolbar.addWidget(add)
        ctx.signals.folders_changed.connect(self.refresh)
        theme.changed.connect(self.refresh)
        self.refresh()

    def _quick_menu(self, anchor) -> None:
        menu = QMenu(self)
        for text, sub in QUICK_FOLDERS:
            path = Path.home() / sub
            action = menu.addAction(icon("folder"), text, lambda p=path: self.add(p))
            action.setEnabled(path.is_dir())
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def _choose(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose a folder to watch")
        if path:
            self.add(Path(path))

    def add(self, path: Path) -> None:
        if not path.is_dir():
            toast(self, "error", "Folder not found", str(path))
            return
        path = path.resolve()
        if any(same_path(p, path) for p in self.ctx.folder_paths()):
            toast(self, "info", "Already watched", str(path))
            return
        with self.ctx.store.edit() as cfg:
            cfg["folders"].append({"path": str(path), "paused": False})
        self._changed()
        toast(self, "success", "Folder added", f"Now watching {path.name}")

    def remove(self, path: str) -> None:
        if confirm(self, "Stop watching this folder?", f"{path}\n\nThe files inside it won't be touched.",
                   "Stop watching", danger=True):
            with self.ctx.store.edit() as cfg:
                cfg["folders"] = [f for f in cfg["folders"] if f["path"] != path]
            self._changed()

    def set_paused(self, path: str, paused: bool) -> None:
        with self.ctx.store.edit() as cfg:
            for f in cfg["folders"]:
                if f["path"] == path:
                    f["paused"] = paused
        self._changed()

    def scan(self, path: str) -> None:
        if confirm(self, "Apply rules to existing files?",
                   "RuleBox will run your rules on the files already in this folder. Tip: use “Test” on a rule "
                   "first to preview the changes. Everything can be undone from the Activity Log.", "Apply rules"):
            count = self.ctx.watcher.scan(Path(path))
            toast(self, "info", "Scanning", f"Checking {count} file(s) in {Path(path).name}")

    def _changed(self) -> None:
        self.ctx.watcher.reload()
        self.ctx.signals.folders_changed.emit()

    def refresh(self) -> None:
        self.clear_body()
        folders = self.ctx.store.snapshot()["folders"]
        if not folders:
            add = Button("Add your Downloads folder", "folder_plus", "primary")
            add.clicked.connect(lambda: self.add(Path.home() / "Downloads"))
            self.body.addWidget(self.empty_state(
                "folder", "No folders yet",
                "Pick a messy folder like Downloads or Desktop. RuleBox will keep it tidy in the background.", add))
            return
        for folder in folders:
            self.body.addWidget(FolderCard(self, folder))
        self.body.addSpacing(6)
        self.body.addWidget(label("Only files placed directly in each folder are processed — subfolders are left alone.",
                                  "caption"))
