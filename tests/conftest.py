import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import itertools
import os
import shutil

import pytest


@pytest.fixture(autouse=True)
def isolated_trash(tmp_path_factory, monkeypatch):
    """Keep tests away from the user's real Trash on Linux/macOS (and from macOS privacy prompts on CI).

    Windows keeps the real Recycle Bin: its restore logic is what we want to exercise there.
    """
    if sys.platform == "win32" and not os.environ.get("RULEBOX_FAKE_TRASH"):
        yield
        return
    from rulebox.core import engine, history, trash

    bin_dir = tmp_path_factory.mktemp("trash")
    store: dict[str, Path] = {}
    counter = itertools.count()

    def fake_send(path):
        path = Path(path)
        target = bin_dir / f"{next(counter)}-{path.name}"
        shutil.move(str(path), target)
        store[str(path)] = target

    def fake_restore(original, deleted_after):
        item = store.pop(str(original), None)
        if item is None or not item.exists():
            raise trash.FileOpError(f"{original.name} is no longer in the Trash")
        return trash._move_back(item, original)

    for module in (engine, history):
        monkeypatch.setattr(module, "send_to_trash", fake_send)
    monkeypatch.setattr(trash, "send_to_trash", fake_send)
    monkeypatch.setattr(trash, "restore", fake_restore)
    yield
