"""Rule model: IF conditions THEN a chain of actions."""
from __future__ import annotations

import os
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .content import extract_text, photo_info
from .fileops import sanitize_filename
from .platform import creation_time

# --------------------------------------------------------------------------- #
# Vocabulary shown in the UI
# --------------------------------------------------------------------------- #
FIELDS: dict[str, str] = {
    "extension": "Extension",
    "name": "Name",
    "kind": "Kind",
    "content": "Content",
    "size": "Size",
    "modified": "Date modified",
    "created": "Date created",
    "camera": "Camera model",
    "date_taken": "Date taken",
}

_TEXT_OPS = {"contains": "contains", "not_contains": "does not contain", "matches": "matches regex"}
_AGE_OPS = {"older": "is older than", "newer": "is within the last"}
OPERATORS: dict[str, dict[str, str]] = {
    "extension": {"is": "is", "is_not": "is not"},
    "name": {"contains": "contains", "not_contains": "does not contain", "starts_with": "starts with",
             "ends_with": "ends with", "is": "is", "matches": "matches regex"},
    "kind": {"is": "is", "is_not": "is not"},
    "content": _TEXT_OPS,
    "size": {"greater": "is larger than", "less": "is smaller than"},
    "modified": _AGE_OPS,
    "created": _AGE_OPS,
    "camera": {"contains": "contains", "is": "is", "not_contains": "does not contain"},
    "date_taken": _AGE_OPS,
}
FIELD_HINTS = {
    "extension": "pdf, docx", "name": "invoice", "content": "Invoice", "size": "100",
    "modified": "30", "created": "30", "camera": "iPhone", "date_taken": "365",
}
SIZE_UNITS = {"KB": 1024, "MB": 1024**2, "GB": 1024**3}
TIME_UNITS = {"minutes": 60, "hours": 3600, "days": 86400, "weeks": 604800}
DATE_FIELDS = {"modified", "created", "date_taken"}

KINDS: dict[str, set[str]] = {
    "Image": {"jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "heif", "tif", "tiff", "svg", "ico", "avif"},
    "RAW photo": {"raw", "cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf"},
    "Video": {"mp4", "mkv", "mov", "avi", "wmv", "webm", "m4v", "flv", "mpg", "mpeg"},
    "Audio": {"mp3", "wav", "flac", "aac", "ogg", "m4a", "wma", "opus"},
    "Document": {"pdf", "doc", "docx", "odt", "rtf", "txt", "md", "pages", "epub"},
    "Spreadsheet": {"xls", "xlsx", "ods", "csv", "numbers"},
    "Presentation": {"ppt", "pptx", "odp", "key"},
    "Archive": {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "tgz"},
    "Installer": {"exe", "msi", "msix", "appx", "dmg", "pkg", "deb", "rpm", "appimage", "iso"},
    "Code": {"py", "js", "ts", "jsx", "tsx", "html", "css", "json", "xml", "yml", "yaml", "java", "c", "h", "cpp",
             "cs", "go", "rs", "rb", "php", "sh", "ps1", "bat", "sql", "ipynb"},
    "Font": {"ttf", "otf", "woff", "woff2"},
}

ACTIONS: dict[str, str] = {
    "move": "Move to folder",
    "copy": "Copy to folder",
    "rename": "Rename",
    "extract": "Extract ZIP",
    "move_extracted": "Move extracted files to",
    "trash": "Move to Trash",
}
ACTIONS_WITH_FOLDER = {"move", "copy", "extract", "move_extracted"}

TOKENS_HELP = ("{original_name} {ext} {date} {time} · file date: {Year} {month} {Month} {day} · "
               "{ParentFolder} {camera} {kind} {created} {modified}")


@dataclass
class Condition:
    field: str = "extension"
    operator: str = "is"
    value: str = ""
    unit: str = ""  # KB/MB/GB for size, minutes/hours/days/weeks for dates


@dataclass
class Action:
    type: str = "move"
    folder: str = ""   # supports tokens, e.g. "Photos/{Year}/{Month}"
    pattern: str = ""  # rename pattern, e.g. "{original_name}_{date}"


@dataclass
class Rule:
    name: str = "New rule"
    conditions: list[Condition] = field(default_factory=lambda: [Condition()])
    actions: list[Action] = field(default_factory=lambda: [Action()])
    match: str = "all"  # "all" | "any"
    folder: str = ""    # "" = every watched folder, otherwise one folder path
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Rule":
        def build(kind, items):
            names = kind.__dataclass_fields__.keys()
            return [kind(**{k: str(v) for k, v in item.items() if k in names}) for item in items or []
                    if isinstance(item, dict)]

        return cls(
            name=str(data.get("name") or "Untitled rule"),
            conditions=build(Condition, data.get("conditions")),
            actions=build(Action, data.get("actions")),
            match="any" if data.get("match") == "any" else "all",
            folder=str(data.get("folder") or ""),
            enabled=bool(data.get("enabled", True)),
            id=str(data.get("id") or uuid.uuid4().hex),
        )

    def validate(self) -> list[str]:
        """Human-readable problems; empty list = valid."""
        problems = []
        if not self.name.strip():
            problems.append("Give the rule a name.")
        if not self.conditions:
            problems.append("Add at least one condition.")
        for c in self.conditions:
            label = FIELDS.get(c.field)
            if label is None or c.operator not in OPERATORS.get(c.field, {}):
                problems.append(f"Unknown condition: {c.field} {c.operator}")
            elif not str(c.value).strip():
                problems.append(f"Fill in a value for the “{label}” condition.")
            elif (c.field == "size" or c.field in DATE_FIELDS) and _to_float(c.value) is None:
                problems.append(f"“{c.value}” is not a number.")
            elif c.operator == "matches" and not is_safe_regex(c.value):
                problems.append(f"“{c.value[:60]}” is not a valid regular expression (or is too complex).")
        if not self.actions:
            problems.append("Add at least one action.")
        seen_extract = False
        for i, a in enumerate(self.actions):
            if a.type not in ACTIONS:
                problems.append(f"Unknown action: {a.type}")
                continue
            if a.type in ("move", "copy", "move_extracted") and not a.folder.strip():
                problems.append(f"Choose a destination folder for “{ACTIONS[a.type]}”.")
            if a.type == "rename" and not a.pattern.strip():
                problems.append("Enter a name pattern for “Rename”.")
            if a.type == "move_extracted" and not seen_extract:
                problems.append("“Move extracted files” needs an “Extract ZIP” action before it.")
            if a.type == "trash" and i != len(self.actions) - 1:
                problems.append("“Move to Trash” must be the last action.")
            seen_extract = seen_extract or a.type == "extract"
        return problems

    def summary(self) -> tuple[str, str]:
        joiner = " and " if self.match == "all" else " or "
        conds = joiner.join(describe_condition(c) for c in self.conditions) or "—"
        acts = " → ".join(describe_action(a) for a in self.actions) or "—"
        return conds, acts


def describe_condition(c: Condition) -> str:
    op = OPERATORS.get(c.field, {}).get(c.operator, c.operator)
    value = f"{c.value} {c.unit}".strip() if c.unit else f"“{c.value}”"
    return f"{FIELDS.get(c.field, c.field)} {op} {value}"


def describe_action(a: Action) -> str:
    verbs = {"move": "Move to", "copy": "Copy to", "extract": "Extract to", "move_extracted": "Move extracted files to"}
    if a.type in verbs and a.folder:
        return f"{verbs[a.type]} {a.folder}"
    if a.type == "rename":
        return f"Rename to {a.pattern}"
    return ACTIONS.get(a.type, a.type)


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #
def _to_float(value) -> float | None:
    try:
        return float(str(value).replace(",", ".").strip())
    except ValueError:
        return None


MAX_REGEX_LEN = 200
# A group that contains a quantifier and is itself repeated — (a+)+, (\w*)*, (x+){2,} — can take
# exponential time on some inputs (ReDoS). Python's re has no timeout, so such patterns are refused.
_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)\s*[+*{]")


def is_safe_regex(pattern: str) -> bool:
    if not pattern or len(pattern) > MAX_REGEX_LEN or _NESTED_QUANTIFIER.search(pattern):
        return False
    try:
        re.compile(pattern)
    except re.error:
        return False
    return True


def _ext_set(value: str) -> set[str]:
    return {v.strip().lower().lstrip(".") for v in re.split(r"[,;\s]+", value) if v.strip()}


def _text_match(op: str, haystack: str, needle: str) -> bool:
    if op == "matches":
        if not is_safe_regex(needle):
            return False
        try:
            return re.search(needle, haystack, re.IGNORECASE | re.MULTILINE) is not None
        except re.error:
            return False
    found = needle.lower() in haystack.lower()
    return found if op == "contains" else not found if op == "not_contains" else False


CLOCK_TOLERANCE = 120  # seconds


def _age_match(op: str, stamp: float | None, c: Condition, now: float) -> bool:
    number = _to_float(c.value)
    if number is None or stamp is None:
        return False
    limit = number * TIME_UNITS.get(c.unit or "days", 86400)
    age = now - stamp
    # Allow a little clock jitter: a file stamped a moment "in the future" is still brand new.
    return age > limit if op == "older" else -CLOCK_TOLERANCE <= age <= limit


def condition_matches(c: Condition, path: Path, now: float | None = None) -> bool:
    now = now or time.time()
    ext = path.suffix.lower().lstrip(".")

    if c.field == "extension":
        hit = ext in _ext_set(c.value)
        return hit if c.operator == "is" else not hit
    if c.field == "kind":
        hit = ext in KINDS.get(c.value, set())
        return hit if c.operator == "is" else not hit
    if c.field == "name":
        name, needle = path.stem.lower(), c.value.lower()
        if c.operator in ("contains", "not_contains", "matches"):
            return _text_match(c.operator, path.stem, c.value)
        return {"starts_with": name.startswith(needle), "ends_with": name.endswith(needle),
                "is": name == needle}.get(c.operator, False)
    if c.field == "content":
        return _text_match(c.operator, extract_text(path), c.value)
    if c.field == "camera":
        camera = photo_info(path).camera
        if not camera:
            return c.operator == "not_contains"
        if c.operator == "is":
            return camera.lower() == c.value.lower()
        return _text_match(c.operator, camera, c.value)
    if c.field == "date_taken":
        taken = photo_info(path).taken
        return _age_match(c.operator, taken.timestamp() if taken else None, c, now)

    try:
        st = path.stat()
    except OSError:
        return False
    if c.field == "size":
        number = _to_float(c.value)
        if number is None:
            return False
        limit = number * SIZE_UNITS.get(c.unit or "KB", 1024)
        return st.st_size > limit if c.operator == "greater" else st.st_size < limit
    if c.field == "modified":
        return _age_match(c.operator, st.st_mtime, c, now)
    if c.field == "created":
        return _age_match(c.operator, creation_time(st), c, now)
    return False


# Cheap conditions first, so expensive content/EXIF checks are skipped when possible.
_COST = {"extension": 0, "kind": 0, "name": 0, "size": 1, "modified": 1, "created": 1,
         "camera": 2, "date_taken": 2, "content": 3}


def rule_matches(rule: Rule, path: Path, now: float | None = None) -> bool:
    if not rule.enabled or not rule.conditions:
        return False
    ordered = sorted(rule.conditions, key=lambda c: _COST.get(c.field, 1))
    results = (condition_matches(c, path, now) for c in ordered)
    return all(results) if rule.match == "all" else any(results)


def rule_applies_to_folder(rule: Rule, folder: Path) -> bool:
    from .platform import same_path

    return not rule.folder or same_path(rule.folder, folder)


# --------------------------------------------------------------------------- #
# Tokens: used in rename patterns AND destination folders ("Photos/{Year}/{Month}")
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"\{(\w+)\}")


def kind_of(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    return next((k for k, exts in KINDS.items() if ext in exts), "Other")


def tokens_for(current: Path, original: Path, now: datetime | None = None) -> dict[str, str]:
    now = now or datetime.now()
    try:
        st = current.stat()
        created = datetime.fromtimestamp(creation_time(st))
        modified = datetime.fromtimestamp(st.st_mtime)
    except OSError:
        created = modified = now
    photo = photo_info(current)
    file_date = photo.taken or modified  # photos: when taken · other files: last modified
    ext = current.suffix.lstrip(".").lower()
    return {
        "original_name": original.stem, "name": current.stem,
        "ext": ext, "Ext": ext, "EXT": ext.upper(),
        "date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H-%M"),
        "year": file_date.strftime("%Y"), "Year": file_date.strftime("%Y"),
        "month": file_date.strftime("%m"), "Month": file_date.strftime("%B"),
        "day": file_date.strftime("%d"), "Day": file_date.strftime("%d"),
        "created": created.strftime("%Y-%m-%d"), "modified": modified.strftime("%Y-%m-%d"),
        "parent": current.parent.name, "ParentFolder": current.parent.name,
        "camera": photo.camera or "Unknown camera", "kind": kind_of(current),
    }


def _substitute(text: str, tokens: dict[str, str]) -> str:
    def repl(m: re.Match) -> str:
        key = m.group(1)
        value = tokens.get(key)
        if value is None:
            value = next((v for k, v in tokens.items() if k.lower() == key.lower()), None)
        return m.group(0) if value is None else sanitize_filename(value)

    return _TOKEN.sub(repl, text)


def render_name(pattern: str, current: Path, original: Path, now: datetime | None = None) -> str:
    """'{original_name}_{date}' -> 'invoice_2026-12-05.pdf'. The extension is always kept."""
    result = _substitute(pattern.strip(), tokens_for(current, original, now))
    suffix = current.suffix
    if suffix and result.lower().endswith(suffix.lower()):
        result = result[: -len(suffix)]
    return sanitize_filename(result) + suffix


def render_folder(folder: str, current: Path, original: Path, base: Path, now: datetime | None = None) -> Path:
    """Expand tokens, %VARS% and ~ in a destination; relative paths live inside `base`."""
    expanded = os.path.expandvars(os.path.expanduser(folder.strip()))
    rendered = _substitute(expanded, tokens_for(current, original, now))
    p = Path(rendered)
    return p if p.is_absolute() else base / p
