"""Render the real RuleBox UI with sample data and save the README screenshots.

    python scripts/screenshots.py            -> docs/screenshots/*.png (dark theme, 2x for crisp text)

Uses a throw-away data folder, so your own settings and activity log are never touched or shown.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
sys.path.insert(0, str(ROOT))
os.environ["RULEBOX_DATA_DIR"] = tempfile.mkdtemp(prefix="rulebox-shots-")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

HOME = PureWindowsPath(r"C:\Users\alex")
DOWNLOADS, DESKTOP, CAMERA = HOME / "Downloads", HOME / "Desktop", HOME / "Pictures" / "Camera Roll"
DEMO_FOLDERS = {str(DOWNLOADS), str(DESKTOP), str(CAMERA)}


def rule(name, conditions, actions, match="all", folder="", enabled=True):
    return {"name": name, "match": match, "folder": folder, "enabled": enabled,
            "conditions": [dict(zip(("field", "operator", "value", "unit"), c)) for c in conditions],
            "actions": [dict(zip(("type", "folder", "pattern"), a)) for a in actions]}


RULES = [
    rule("Invoices", [("extension", "is", "pdf", ""), ("content", "contains", "invoice", "")],
         [("rename", "", "{date} {original_name}"), ("move", r"Documents\Invoices\{Year}\{Month}", "")],
         folder=str(DOWNLOADS)),
    rule("Photos by date taken", [("kind", "is", "Image", ""), ("camera", "contains", "iPhone", "")],
         [("move", r"Photos\{Year}\{Month}", "")], folder=str(CAMERA)),
    rule("Unzip course material", [("extension", "is", "zip", ""), ("name", "contains", "lecture", "")],
         [("extract", "", ""), ("move_extracted", r"School\{original_name}", ""), ("trash", "", "")]),
    rule("Installers", [("kind", "is", "Installer", "")], [("move", r"Downloads\Installers", "")],
         folder=str(DOWNLOADS)),
    rule("Screenshots", [("name", "starts_with", "Screenshot", "")],
         [("move", r"Pictures\Screenshots\{Year}", "")], folder=str(DESKTOP)),
    rule("Old disk images", [("extension", "is", "iso, dmg", ""), ("modified", "older", "30", "days")],
         [("trash", "", "")], folder=str(DOWNLOADS), enabled=False),
]


def op(kind, source, destination="", undone=False, at=0.0):
    return {"kind": kind, "source": str(source), "destination": str(destination), "size": -1, "mtime_ns": -1,
            "at": at, "undone": undone}


def history() -> list[dict]:
    now = datetime.now().replace(hour=17, minute=42, second=0, microsecond=0)  # a plausible afternoon
    docs = HOME / "Documents" / "Invoices" / str(now.year)
    rows = [
        (timedelta(minutes=3), "Invoices", "Invoice-4821.pdf",
         [op("rename", DOWNLOADS / "Invoice-4821.pdf", DOWNLOADS / f"{now:%Y-%m-%d} Invoice-4821.pdf"),
          op("move", DOWNLOADS / f"{now:%Y-%m-%d} Invoice-4821.pdf",
             docs / now.strftime("%B") / f"{now:%Y-%m-%d} Invoice-4821.pdf")]),
        (timedelta(minutes=18), "Photos by date taken", "IMG_2048.HEIC",
         [op("move", CAMERA / "IMG_2048.HEIC", HOME / "Photos" / str(now.year) / now.strftime("%B") / "IMG_2048.HEIC")]),
        (timedelta(minutes=41), "Unzip course material", "lecture-week7.zip",
         [op("extract", DOWNLOADS / "lecture-week7.zip", DOWNLOADS / "lecture-week7"),
          op("move", DOWNLOADS / "lecture-week7" / "slides.pdf", HOME / "School" / "lecture-week7" / "slides.pdf"),
          op("move", DOWNLOADS / "lecture-week7" / "notes.md", HOME / "School" / "lecture-week7" / "notes.md"),
          op("rmdir", DOWNLOADS / "lecture-week7"), op("trash", DOWNLOADS / "lecture-week7.zip")]),
        (timedelta(hours=2, minutes=5), "Installers", "VSCodeUserSetup-x64.exe",
         [op("move", DOWNLOADS / "VSCodeUserSetup-x64.exe", DOWNLOADS / "Installers" / "VSCodeUserSetup-x64.exe")]),
        (timedelta(hours=3, minutes=12), "Screenshots", "Screenshot 2026-12-06 101532.png",
         [op("move", DESKTOP / "Screenshot 2026-12-06 101532.png",
             HOME / "Pictures" / "Screenshots" / str(now.year) / "Screenshot 2026-12-06 101532.png", undone=True)]),
        (timedelta(days=1, hours=1), "Invoices", "Receipt-Amazon-1192.pdf",
         [op("move", DOWNLOADS / "Receipt-Amazon-1192.pdf", docs / "Receipt-Amazon-1192.pdf")]),
        (timedelta(days=1, hours=4), "Photos by date taken", "IMG_1977.JPG",
         [op("move", CAMERA / "IMG_1977.JPG", HOME / "Photos" / str(now.year) / "November" / "IMG_1977.JPG")]),
    ]
    out = []
    for i, (ago, rule_name, file_name, ops) in enumerate(reversed(rows)):  # stored oldest first
        when = now - ago
        for o in ops:
            o["at"] = when.timestamp()
        out.append({"id": f"demo{i}", "timestamp": when.isoformat(timespec="seconds"), "rule_name": rule_name,
                    "file_name": file_name, "operations": ops})
    return out


def write_sample_data() -> None:
    data = Path(os.environ["RULEBOX_DATA_DIR"])
    import uuid

    config = {
        "folders": [{"path": str(DOWNLOADS), "paused": False}, {"path": str(DESKTOP), "paused": False},
                    {"path": str(CAMERA), "paused": True}],
        "rules": [{**r, "id": uuid.uuid4().hex} for r in RULES],
        "settings": {"theme": "dark", "watching": True, "hotkey": "", "notifications": False},
    }
    (data / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (data / "history.json").write_text(json.dumps(history(), indent=2), encoding="utf-8")


def main() -> int:
    write_sample_data()
    OUT.mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    from rulebox.core.config import ConfigStore
    from rulebox.core.engine import Engine, ProcessedState
    from rulebox.core.history import History
    from rulebox.core.rules import Rule
    from rulebox.core.watcher import FolderWatcher
    from rulebox.ui import folders_page
    from rulebox.ui.context import AppContext, Signals
    from rulebox.ui.kit import app_icon, theme, ui_font

    # The demo folders don't exist on this machine: show them as present instead of "Not found".
    class DemoPath(type(Path())):
        def is_dir(self, *a, **k):
            return str(self) in DEMO_FOLDERS or super().is_dir(*a, **k)

    folders_page.Path = DemoPath

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(ui_font())
    app.setWindowIcon(app_icon())
    store = ConfigStore()
    theme.apply("dark")

    from rulebox.ui.main_window import MainWindow

    history_ = History()
    signals = Signals()
    engine = Engine(history_, ProcessedState())
    watcher = FolderWatcher(store, engine, lambda *_: None)  # never started: nothing on disk is touched
    window = MainWindow(AppContext(store, history_, engine, watcher, signals))
    window.tray.hide()
    window.resize(1140, 740)
    window.move(40, 40)
    window.show()

    def settle(ms: int = 400) -> None:
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def save(widget, name: str) -> None:
        settle()
        path = OUT / name
        widget.grab().save(str(path), "PNG")
        print("saved", path.relative_to(ROOT))

    window.show_page("rules")
    save(window, "hero.png")
    window.show_page("activity")
    save(window, "activity-log.png")

    from rulebox.ui.rule_editor import RuleEditor

    window.show_page("rules")
    editor = RuleEditor(window.ctx, Rule.from_dict(store.snapshot()["rules"][0]), window)
    editor.setModal(False)
    editor.show()
    editor.footer.itemAt(editor.footer.count() - 1).widget().setFocus()  # no blinking caret in the shot
    save(editor, "rule-editor.png")
    editor.close()

    zone = window.drop_zone
    zone.toggle()
    zone._hover = True
    zone.update()
    save(zone, "drop-zone.png")
    zone.hide()

    window.quit_app()
    import shutil
    shutil.rmtree(os.environ["RULEBOX_DATA_DIR"], ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
