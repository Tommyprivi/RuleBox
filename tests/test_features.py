"""Power-user features: content/EXIF matching, dynamic folders, chained actions, recipes, drop zone."""
import os
import time
import zipfile
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from rulebox.core import recipes
from rulebox.core.content import extract_text, photo_info
from rulebox.core.engine import Engine, ProcessedState, plan
from rulebox.core.history import History
from rulebox.core.rules import Action, Condition, Rule, render_folder, rule_matches

NOW = datetime(2026, 12, 5, 9, 30)


@pytest.fixture
def engine(tmp_path):
    data = tmp_path / "_data"
    data.mkdir()
    return Engine(History(data / "h.json"), ProcessedState(data / "s.json"))


def make_pdf(path: Path, text: str) -> Path:
    """A minimal valid one-page PDF containing `text`."""
    stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def make_docx(path: Path, text: str) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml",
                    f'<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    return path


def make_photo(path: Path, model: str = "iPhone 15 Pro", make: str = "Apple", taken: str = "2025:12:24 18:30:00"):
    img = Image.new("RGB", (8, 8), "red")
    exif = Image.Exif()
    exif[0x010F] = make
    exif[0x0110] = model
    exif.get_ifd(0x8769)[0x9003] = taken
    img.save(path, exif=exif)
    return path


# --- content matching ------------------------------------------------------- #
def test_pdf_docx_and_txt_content(tmp_path):
    pdf = make_pdf(tmp_path / "scan001.pdf", "Invoice number 42")
    docx = make_docx(tmp_path / "letter.docx", "Dear landlord, rent receipt")
    txt = tmp_path / "notes.txt"
    txt.write_text("meeting minutes", encoding="utf-8")
    assert "Invoice" in extract_text(pdf)
    assert "rent receipt" in extract_text(docx)
    rule = Rule(conditions=[Condition("content", "contains", "invoice")])
    assert rule_matches(rule, pdf)
    assert not rule_matches(rule, docx)
    assert rule_matches(Rule(conditions=[Condition("content", "matches", r"rent\s+receipt")]), docx)
    assert not rule_matches(rule, txt)


def test_unreadable_content_never_crashes(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"not a pdf at all")
    assert extract_text(bad) == ""
    assert not rule_matches(Rule(conditions=[Condition("content", "contains", "x")]), bad)


def test_exif_camera_and_date(tmp_path):
    photo = make_photo(tmp_path / "IMG_0001.jpg")
    info = photo_info(photo)
    assert info.camera == "Apple iPhone 15 Pro"
    assert info.taken == datetime(2025, 12, 24, 18, 30)
    assert rule_matches(Rule(conditions=[Condition("camera", "contains", "iphone")]), photo)
    assert rule_matches(Rule(conditions=[Condition("date_taken", "older", "30", "days")]), photo,
                        now=datetime(2026, 6, 1).timestamp())
    plain = Image.new("RGB", (4, 4))
    plain.save(tmp_path / "noexif.png")
    assert not rule_matches(Rule(conditions=[Condition("camera", "contains", "iphone")]), tmp_path / "noexif.png")


# --- dynamic folders -------------------------------------------------------- #
def test_dynamic_folder_tokens_use_date_taken(tmp_path):
    photo = make_photo(tmp_path / "IMG_0002.jpg")
    dest = render_folder("Photos/{Year}/{Month}/{Ext}", photo, photo, tmp_path, NOW)
    assert dest == tmp_path / "Photos" / "2025" / "December" / "jpg"
    assert render_folder("{ParentFolder}-sorted", photo, photo, tmp_path, NOW).name == f"{tmp_path.name}-sorted"


def test_tokens_cannot_escape_folder(tmp_path):
    photo = make_photo(tmp_path / "x.jpg", model="../../etc", make="")
    dest = render_folder("Photos/{camera}", photo, photo, tmp_path, NOW)
    assert tmp_path in dest.parents and ".." not in dest.parts


def test_photo_rule_creates_year_month_folders(tmp_path, engine):
    photo = make_photo(tmp_path / "IMG_0003.jpg")
    rule = Rule(conditions=[Condition("kind", "is", "Image")],
                actions=[Action("move", folder="Photos/{Year}/{Month}")])
    _batch, final = engine.run(rule, photo, tmp_path)
    assert final == tmp_path / "Photos" / "2025" / "December" / "IMG_0003.jpg"


# --- chained actions -------------------------------------------------------- #
def test_extract_move_contents_trash_zip_and_undo_all(tmp_path, engine):
    archive = tmp_path / "lecture-week1.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("slides.pdf", "S")
        zf.writestr("code/main.py", "print()")
    rule = Rule(conditions=[Condition("extension", "is", "zip")], actions=[
        Action("extract"), Action("move_extracted", folder="School/{original_name}"), Action("trash")])
    assert rule.validate() == []
    steps = plan(rule, archive, tmp_path, NOW)
    assert [s.action for s in steps] == ["Extract ZIP", "Move extracted files to", "Move to Trash"]

    batch, final = engine.run(rule, archive, tmp_path)
    dest = tmp_path / "School" / "lecture-week1"
    assert final is None and not archive.exists()
    assert (dest / "slides.pdf").exists() and (dest / "code" / "main.py").exists()
    assert not (tmp_path / "lecture-week1").exists()  # emptied extraction folder removed

    engine.history.undo(batch.id)
    assert archive.exists()  # zip restored from the Trash
    assert not (dest / "slides.pdf").exists()


def test_move_extracted_requires_extract():
    rule = Rule(conditions=[Condition("extension", "is", "zip")], actions=[Action("move_extracted", folder="x")])
    assert any("Extract ZIP" in p for p in rule.validate())


# --- recipes ---------------------------------------------------------------- #
def test_builtin_recipes_are_valid():
    packs = {r.name: r for r in recipes.builtin_recipes()}
    assert {"Student Pack", "Developer Pack", "Photo Organizer"} <= set(packs)
    for pack in packs.values():
        assert pack.rules and all(r.validate() == [] for r in pack.rules)


def test_recipe_export_import_roundtrip(tmp_path):
    rule = Rule(name="Invoices", folder="C:/private/path", conditions=[Condition("content", "contains", "Invoice")],
                actions=[Action("move", folder="Documents/Invoices")])
    recipe = recipes.Recipe("My pack", "desc", "me", [rule])
    file = tmp_path / "pack.rulebox.json"
    recipes.save_file(recipe, file)
    assert "C:/private/path" not in file.read_text(encoding="utf-8")  # machine-specific scope not shared
    loaded = recipes.load_file(file)
    assert loaded.name == "My pack" and loaded.rules[0].conditions == rule.conditions
    copies = recipes.fresh_copies(loaded)
    assert copies[0].id != loaded.rules[0].id and copies[0].enabled is False


@pytest.mark.parametrize("text, message", [
    ("not json", "valid recipe"),
    ('{"format": "other"}', "isn't a RuleBox"),
    ('{"format": "rulebox-recipe", "version": 1, "rules": []}', "no rules"),
    ('{"format": "rulebox-recipe", "version": 99, "rules": [{}]}', "newer version"),
    ('{"format": "rulebox-recipe", "version": 1, "rules": [{"name": "x", "conditions": [], "actions": []}]}',
     "Rule “x”"),
])
def test_bad_recipes_are_rejected(text, message):
    with pytest.raises(recipes.RecipeError, match=message):
        recipes.parse(text)


def test_recipe_warnings_flag_risky_rules():
    rule = Rule(name="Wipe", conditions=[Condition("extension", "is", "tmp")], actions=[Action("trash")])
    rule2 = Rule(name="Out", conditions=[Condition("extension", "is", "x")], actions=[Action("move", folder="../..")])
    notes = recipes.Recipe("r", rules=[rule, rule2]).warnings()
    assert any("Trash" in n for n in notes) and any("outside" in n for n in notes)


# --- drop zone -------------------------------------------------------------- #
def test_drop_zone_ignores_folder_scope(tmp_path, engine):
    home, elsewhere = tmp_path / "home", tmp_path / "Desktop"
    home.mkdir()
    elsewhere.mkdir()
    dropped = elsewhere / "Invoice 7.pdf"
    make_pdf(dropped, "Invoice")
    rules = [Rule(name="Invoices", folder="C:/some/other/folder",
                  conditions=[Condition("content", "contains", "invoice")],
                  actions=[Action("move", folder="Invoices")])]
    rule, batch, final = engine.sort_dropped(rules, dropped, home)
    assert rule.name == "Invoices" and final == home / "Invoices" / "Invoice 7.pdf"
    none = engine.sort_dropped(rules, make_docx(elsewhere / "a.docx", "hello"), home)
    assert none == (None, None, None)


# --- review hardening -------------------------------------------------------- #
def _recipe_with(action=None, condition=None) -> str:
    import json
    return json.dumps({"format": "rulebox-recipe", "version": 1, "rules": [{
        "name": "x",
        "conditions": [condition or {"field": "extension", "operator": "is", "value": "pdf"}],
        "actions": [action or {"type": "move", "folder": "Docs"}]}]})


@pytest.mark.parametrize("folder", ["../../etc", r"\Users\Public\Desktop", "C:foo", "C:/Windows", "/tmp/x",
                                    "~/Desktop", "%APPDATA%/x", "Docs/$HOME", "Docs/%TEMP%"])
def test_imported_recipes_cannot_escape_the_watched_folder(folder):
    with pytest.raises(recipes.RecipeError, match="outside"):
        recipes.parse(_recipe_with(action={"type": "move", "folder": folder}))


def test_imported_relative_folders_with_tokens_are_fine():
    rec = recipes.parse(_recipe_with(action={"type": "move", "folder": "Photos/{Year}/{Month}"}))
    assert rec.rules[0].actions[0].folder == "Photos/{Year}/{Month}"


@pytest.mark.parametrize("pattern", ["(a+)+$", "(a*)*b", r"(\w+\s?)+$", "x" * 400])
def test_dangerous_regexes_are_rejected(pattern):
    rule = Rule(name="r", conditions=[Condition("content", "matches", pattern)], actions=[Action("trash")])
    assert any("regular expression" in p for p in rule.validate())


@pytest.mark.parametrize("text", ['{"format": "rulebox-recipe", "version": "x", "rules": [{}]}',
                                  '{"format": "rulebox-recipe", "version": [], "rules": [{}]}',
                                  "[" * 100000 + "]" * 100000])
def test_malformed_recipe_values_give_friendly_errors(text):
    with pytest.raises(recipes.RecipeError):
        recipes.parse(text)


def test_truncated_utf8_text_is_still_searchable(tmp_path, monkeypatch):
    from rulebox.core import content
    monkeypatch.setattr(content, "MAX_READ_BYTES", 11)
    f = tmp_path / "notes.txt"
    f.write_text("Invoice çççç more", encoding="utf-8")  # cut lands inside a 2-byte character
    assert extract_text(f).startswith("Invoice")


# --- freedesktop (Linux) trash ----------------------------------------------- #
def _fake_trash_item(trash_dir: Path, name: str, path_field: str) -> None:
    (trash_dir / "files").mkdir(parents=True, exist_ok=True)
    (trash_dir / "info").mkdir(parents=True, exist_ok=True)
    (trash_dir / "files" / name).write_text("data")
    (trash_dir / "info" / f"{name}.trashinfo").write_text(
        f"[Trash Info]\nPath={path_field}\nDeletionDate=2026-12-05T10:00:00\n", encoding="utf-8")


def test_freedesktop_restore_from_home_trash(tmp_path):
    from rulebox.core import trash
    original = tmp_path / "docs" / "My file.txt"
    home_trash = tmp_path / "home-trash"
    _fake_trash_item(home_trash, "My file.txt", str(original).replace(" ", "%20"))
    restored = trash._restore_freedesktop(original, 0, [(home_trash, None)])
    assert restored == original and original.read_text() == "data"


def test_freedesktop_restore_from_other_drive_uses_relative_path(tmp_path):
    from rulebox.core import trash
    top = tmp_path / "usb"
    original = top / "Downloads" / "a.zip"
    drive_trash = top / ".Trash-1000"
    _fake_trash_item(drive_trash, "a.zip", "Downloads/a.zip")  # spec: relative to the drive's top folder
    restored = trash._restore_freedesktop(original, 0, [(tmp_path / "empty", None), (drive_trash, top)])
    assert restored == original and not (drive_trash / "info" / "a.zip.trashinfo").exists()
