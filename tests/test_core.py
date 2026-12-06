"""Core tests: rules, safe file ops, dry-run, undo. Run with:  python -m pytest"""
import os
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from rulebox.core import recyclebin
from rulebox.core.config import ConfigStore
from rulebox.core.engine import Engine, ProcessedState, is_ignorable, plan
from rulebox.core.fileops import FileOpError, extract_zip, safe_copy, safe_move, sanitize_filename
from rulebox.core.history import History, UndoError
from rulebox.core.rules import Action, Condition, Rule, render_name, rule_matches
from rulebox.core.watcher import is_ready

NOW = datetime(2026, 12, 5, 9, 30)
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def make(folder: Path, name: str, content: bytes = b"hello") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_bytes(content)
    return p


@pytest.fixture
def engine(tmp_path):
    return Engine(History(tmp_path / "_data" / "h.json"), ProcessedState(tmp_path / "_data" / "s.json"))


@pytest.fixture(autouse=True)
def data_dir(tmp_path):
    (tmp_path / "_data").mkdir()


# --- fileops ---------------------------------------------------------------- #
def test_sanitize_filename():
    assert sanitize_filename('a<b>:c"d/e\\f|g?h*') == "a_b__c_d_e_f_g_h_"
    assert sanitize_filename("  ...  ") == "file"
    assert sanitize_filename("con") == "_con"


def test_safe_move_never_overwrites(tmp_path):
    make(tmp_path / "dest", "a.txt", b"old")
    target = safe_move(make(tmp_path, "a.txt", b"new"), tmp_path / "dest")
    assert target.name == "a (1).txt"
    assert (tmp_path / "dest" / "a.txt").read_bytes() == b"old"


def test_safe_move_same_place_and_case_rename(tmp_path):
    src = make(tmp_path, "invoice.pdf")
    assert safe_move(src, tmp_path) == src
    renamed = safe_move(src, tmp_path, "Invoice.pdf")
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["Invoice.pdf"]
    assert renamed.name == "Invoice.pdf"


def test_safe_copy_keeps_original(tmp_path):
    src = make(tmp_path, "a.txt")
    make(tmp_path / "d", "a.txt", b"other")
    copy = safe_copy(src, tmp_path / "d")
    assert src.exists() and copy.name == "a (1).txt" and copy.read_bytes() == b"hello"


def test_extract_zip_and_block_zip_slip(tmp_path):
    good = tmp_path / "photos.zip"
    with zipfile.ZipFile(good, "w") as zf:
        zf.writestr("a.txt", "A")
        zf.writestr("sub/b.txt", "B")
    folder = extract_zip(good, tmp_path)
    assert (folder / "sub" / "b.txt").read_text() == "B"

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../../escaped.txt", "x")
    with pytest.raises(FileOpError):
        extract_zip(evil, tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()
    assert not (tmp_path / "out" / "evil").exists()  # partial folder cleaned up


def test_ignorable_files(tmp_path):
    assert is_ignorable(tmp_path / "x.crdownload")
    assert is_ignorable(tmp_path / "~$report.docx")
    assert is_ignorable(tmp_path / "desktop.ini")
    make(tmp_path, "movie.mp4.part")
    assert is_ignorable(tmp_path / "movie.mp4")  # download still in progress
    assert not is_ignorable(tmp_path / "report.pdf")


def test_is_ready_skips_empty_and_missing(tmp_path):
    assert is_ready(tmp_path / "missing.txt") is None
    assert is_ready(make(tmp_path, "empty.txt", b"")) is None
    assert is_ready(make(tmp_path, "full.txt")) is True
    assert not (tmp_path / "missing.txt").exists()  # readiness check never creates files


# --- rules ------------------------------------------------------------------ #
def invoices(**kw) -> Rule:
    return Rule(
        name="Invoices",
        conditions=[Condition("extension", "is", "pdf"), Condition("name", "contains", "invoice")],
        actions=[Action("rename", pattern="{original_name}_{date}"), Action("move", folder="Documents/Invoices")],
        **kw,
    )


def test_rule_matching(tmp_path):
    assert rule_matches(invoices(), make(tmp_path, "Invoice ACME.PDF"))
    assert not rule_matches(invoices(), make(tmp_path, "invoice.docx"))
    assert rule_matches(invoices(match="any"), tmp_path / "invoice.docx")
    assert not rule_matches(invoices(enabled=False), tmp_path / "Invoice ACME.PDF")


def test_kind_size_and_regex(tmp_path):
    f = make(tmp_path, "photo.JPG", b"x" * 3000)
    assert rule_matches(Rule(conditions=[Condition("kind", "is", "Image")]), f)
    assert rule_matches(Rule(conditions=[Condition("extension", "is", "png, .jpg")]), f)
    assert rule_matches(Rule(conditions=[Condition("size", "greater", "2", "KB")]), f)
    assert not rule_matches(Rule(conditions=[Condition("size", "greater", "1", "MB")]), f)
    assert not rule_matches(Rule(conditions=[Condition("name", "matches", "([")]), f)


def test_date_conditions(tmp_path):
    f = make(tmp_path, "old.log")
    forty_days_ago = time.time() - 40 * 86400
    os.utime(f, (forty_days_ago, forty_days_ago))
    assert rule_matches(Rule(conditions=[Condition("modified", "older", "30", "days")]), f)
    assert not rule_matches(Rule(conditions=[Condition("modified", "newer", "1", "weeks")]), f)
    # A fresh, untouched file: Linux has no creation date (falls back to modified) and macOS moves the
    # creation date back when the modified date is set earlier, so only test "created" on a new file.
    fresh = make(tmp_path, "new.log")
    assert rule_matches(Rule(conditions=[Condition("created", "newer", "1", "hours")]), fresh)


def test_render_name_tokens_and_safety(tmp_path):
    p = make(tmp_path, "invoice.pdf")
    assert render_name("{original_name}_{date}", p, p, NOW) == "invoice_2026-12-05.pdf"
    assert render_name("{date}/{name}.{ext}", p, p, NOW) == "2026-12-05_invoice.pdf"
    assert render_name("{name.__class__}", p, p, NOW) == "{name.__class__}.pdf"


def test_validation_messages():
    assert Rule(name="", conditions=[], actions=[]).validate()
    bad = Rule(actions=[Action("trash"), Action("move", folder="x")],
               conditions=[Condition("extension", "is", "pdf")])
    assert any("last action" in p for p in bad.validate())
    assert invoices().validate() == []


def test_rule_roundtrip():
    rule = invoices()
    assert Rule.from_dict(rule.to_dict()) == rule


# --- engine / dry-run ------------------------------------------------------- #
def test_preview_touches_nothing(tmp_path, engine):
    make(tmp_path, "invoice 1.pdf")
    make(tmp_path, "notes.txt")
    previews = engine.preview(invoices(), tmp_path)
    assert [p.path.name for p in previews] == ["invoice 1.pdf"]
    steps = previews[0].steps
    assert steps[0].result.startswith("invoice 1_") and steps[1].result.endswith(".pdf")
    assert (tmp_path / "invoice 1.pdf").exists() and not (tmp_path / "Documents").exists()


def test_run_rule_then_undo(tmp_path, engine):
    src = make(tmp_path, "invoice 1.pdf")
    batch, final = engine.run(invoices(), src, tmp_path)
    assert final.parent == tmp_path / "Documents" / "Invoices" and not src.exists()
    assert [op.kind for op in batch.operations] == ["rename", "move"]
    engine.history.undo(batch.id)
    assert src.exists() and not final.exists()
    with pytest.raises(UndoError):
        engine.history.undo(batch.id)


def test_processed_state_prevents_repeats(tmp_path, engine):
    rule = Rule(conditions=[Condition("extension", "is", "txt")], actions=[Action("copy", folder="backup")])
    src = make(tmp_path, "a.txt")
    engine.run(rule, src, tmp_path)
    assert engine.state.was_processed(src, rule.id)
    src.write_bytes(b"changed content")  # a new version of the file should be processed again
    assert not engine.state.was_processed(src, rule.id)


def test_undo_refuses_replaced_file(tmp_path, engine):
    rule = Rule(conditions=[Condition("extension", "is", "txt")], actions=[Action("move", folder="sub")])
    batch, final = engine.run(rule, make(tmp_path, "a.txt"), tmp_path)
    final.write_bytes(b"a different file with the same name")
    with pytest.raises(UndoError):
        engine.history.undo(batch.id)
    assert final.exists()


def test_undo_copy_when_original_gone_restores_instead_of_deleting(tmp_path, engine):
    rule = Rule(conditions=[Condition("extension", "is", "txt")], actions=[Action("copy", folder="backup")])
    src = make(tmp_path, "a.txt")
    batch, _ = engine.run(rule, src, tmp_path)
    src.unlink()
    engine.history.undo(batch.id)
    assert src.exists()


def test_undo_does_not_overwrite_new_file(tmp_path, engine):
    rule = Rule(conditions=[Condition("extension", "is", "txt")], actions=[Action("move", folder="sub")])
    batch, _ = engine.run(rule, make(tmp_path, "a.txt", b"original"), tmp_path)
    make(tmp_path, "a.txt", b"arrived later")
    engine.history.undo(batch.id)
    assert (tmp_path / "a.txt").read_bytes() == b"arrived later"
    assert (tmp_path / "a (1).txt").read_bytes() == b"original"


def test_extract_action_and_undo(tmp_path, engine):  # noqa: D103
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("x.txt", "X")
    rule = Rule(conditions=[Condition("extension", "is", "zip")], actions=[Action("extract")])
    batch, final = engine.run(rule, archive, tmp_path)
    assert (tmp_path / "pack" / "x.txt").exists() and final == archive
    engine.history.undo(batch.id)  # extracted folder goes to the Recycle Bin
    assert not (tmp_path / "pack").exists() and archive.exists()


def test_recycle_bin_info_parser():
    path = "C:\\Users\\me\\file.txt"
    encoded = (path + "\x00").encode("utf-16-le")
    filetime = int((1_700_000_000 + 11_644_473_600) * 10_000_000)
    import struct
    data = struct.pack("<qqqi", 2, 123, filetime, len(path) + 1) + encoded
    parsed_path, when = recyclebin.parse_info_file(data)
    assert parsed_path == path and abs(when - 1_700_000_000) < 1


@windows_only
def test_trash_and_restore_real_recycle_bin(tmp_path, engine):
    rule = Rule(conditions=[Condition("extension", "is", "tmpx")], actions=[Action("trash")])
    src = make(tmp_path, f"rulebox-test-{time.time_ns()}.tmpx")
    batch, final = engine.run(rule, src, tmp_path)
    assert final is None and not src.exists()
    engine.history.undo(batch.id)
    assert src.exists() and src.read_bytes() == b"hello"


# --- config ----------------------------------------------------------------- #
def test_config_roundtrip_and_corruption(tmp_path):
    store = ConfigStore(tmp_path / "c.json")
    with store.edit() as cfg:
        cfg["folders"].append({"path": "C:/x", "paused": False})
    again = ConfigStore(tmp_path / "c.json")
    assert again.snapshot()["folders"][0]["path"] == "C:/x"
    assert again.setting("theme") == "dark"
    (tmp_path / "bad.json").write_text("{broken", encoding="utf-8")
    assert ConfigStore(tmp_path / "bad.json").snapshot()["rules"] == []


def test_just_created_file_counts_as_recent_despite_clock_jitter(tmp_path):
    # File timestamps can be a hair ahead of time.time(); that must still count as "within the last hour".
    f = make(tmp_path, "new.log")
    stamp = os.stat(f).st_mtime
    rule = Rule(conditions=[Condition("modified", "newer", "1", "hours")])
    assert rule_matches(rule, f, stamp - 0.001)


# --- POSIX rename semantics ---------------------------------------------------- #
@pytest.fixture
def posix_rename(monkeypatch):
    """Make os.rename behave like Linux/macOS (silently replaces the target) on any OS."""
    from rulebox.core import fileops
    monkeypatch.setattr(fileops, "IS_WINDOWS", False)
    monkeypatch.setattr(fileops.os, "rename", os.replace)


def test_posix_safe_move_never_overwrites(tmp_path, posix_rename):
    make(tmp_path / "dest", "a.txt", b"old")
    target = safe_move(make(tmp_path, "a.txt", b"new"), tmp_path / "dest")
    assert target.name == "a (1).txt" and target.read_bytes() == b"new"
    assert (tmp_path / "dest" / "a.txt").read_bytes() == b"old"


def test_posix_undo_does_not_overwrite_new_file(tmp_path, engine, posix_rename):
    rule = Rule(conditions=[Condition("extension", "is", "txt")], actions=[Action("move", folder="sub")])
    batch, _ = engine.run(rule, make(tmp_path, "a.txt", b"original"), tmp_path)
    make(tmp_path, "a.txt", b"arrived later")
    engine.history.undo(batch.id)
    assert (tmp_path / "a.txt").read_bytes() == b"arrived later"
    assert (tmp_path / "a (1).txt").read_bytes() == b"original"
