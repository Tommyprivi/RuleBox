"""Rule Recipes: shareable JSON rule packs (export, import, built-in starter packs)."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

from rulebox import APP_NAME, APP_VERSION

from .rules import Rule

FORMAT = "rulebox-recipe"
FORMAT_VERSION = 1
MAX_RECIPE_BYTES = 2 * 1024 * 1024
MAX_RULES = 200


class RecipeError(Exception):
    """User-facing reason why a recipe file can't be used."""


@dataclass
class Recipe:
    name: str
    description: str = ""
    author: str = ""
    rules: list[Rule] = field(default_factory=list)
    icon: str = "box"
    builtin: bool = False

    def to_json(self) -> str:
        return json.dumps({
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "app": f"{APP_NAME} {APP_VERSION}",
            "name": self.name,
            "description": self.description,
            "author": self.author,
            "icon": self.icon,
            # Folder scopes are machine-specific: never exported.
            "rules": [{k: v for k, v in r.to_dict().items() if k not in ("id", "folder")} for r in self.rules],
        }, ensure_ascii=False, indent=2)

    def warnings(self) -> list[str]:
        """Things worth reviewing before using rules from someone else."""
        notes = []
        for r in self.rules:
            for a in r.actions:
                if a.type == "trash":
                    notes.append(f"“{r.name}” moves files to the Trash.")
                if a.folder and (Path(a.folder).is_absolute() or a.folder.startswith(("~", "%", "$"))):
                    notes.append(f"“{r.name}” uses a fixed path: {a.folder}")
                if ".." in Path(a.folder).parts:
                    notes.append(f"“{r.name}” moves files outside the watched folder: {a.folder}")
        return notes


def parse(text: str, builtin: bool = False) -> Recipe:
    if len(text.encode("utf-8", errors="ignore")) > MAX_RECIPE_BYTES:
        raise RecipeError("This file is too large to be a rule recipe.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RecipeError(f"This isn't a valid recipe file (line {exc.lineno}).") from exc
    except RecursionError as exc:
        raise RecipeError("This isn't a valid recipe file.") from exc
    try:
        return _build(data, builtin)
    except RecipeError:
        raise
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        raise RecipeError("This recipe file is damaged or has invalid values.") from exc


def _escapes_base(folder: str) -> bool:
    """True if a shared destination could point outside the watched folder."""
    f = folder.strip()
    if not f:
        return False
    if any(ch in f for ch in "~%$"):
        return True
    for flavour in (PureWindowsPath(f), PurePosixPath(f)):
        if flavour.anchor or flavour.drive or flavour.root or ".." in flavour.parts:
            return True
    return False


def _build(data, builtin: bool) -> Recipe:
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise RecipeError(f"This isn't a {APP_NAME} rule recipe.")
    if int(data.get("version", 0)) > FORMAT_VERSION:
        raise RecipeError(f"This recipe needs a newer version of {APP_NAME}.")
    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise RecipeError("This recipe contains no rules.")
    if len(raw_rules) > MAX_RULES:
        raise RecipeError(f"This recipe has too many rules (max {MAX_RULES}).")

    rules = []
    for item in raw_rules:
        if not isinstance(item, dict):
            raise RecipeError("This recipe contains an invalid rule.")
        rule = Rule.from_dict({**item, "id": uuid.uuid4().hex, "folder": ""})
        problems = rule.validate()
        if problems:
            raise RecipeError(f"Rule “{rule.name}”: {problems[0]}")
        for action in rule.actions:
            if action.folder and _escapes_base(action.folder):
                raise RecipeError(f"Rule “{rule.name}” would put files outside the watched folder "
                                  f"({action.folder}). Shared recipes may only use relative folders.")
        rules.append(rule)
    return Recipe(
        name=str(data.get("name") or "Imported recipe")[:80],
        description=str(data.get("description") or "")[:500],
        author=str(data.get("author") or "")[:80],
        icon=str(data.get("icon") or "box")[:20],
        rules=rules,
        builtin=builtin,
    )


def load_file(path: Path) -> Recipe:
    try:
        if path.stat().st_size > MAX_RECIPE_BYTES:
            raise RecipeError("This file is too large to be a rule recipe.")
        return parse(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RecipeError(f"Couldn't read {path.name}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RecipeError("This isn't a text file.") from exc


def save_file(recipe: Recipe, path: Path) -> None:
    path.write_text(recipe.to_json(), encoding="utf-8")


def builtin_recipes() -> list[Recipe]:
    folder = Path(__file__).resolve().parents[1] / "recipes"
    recipes = []
    for file in sorted(folder.glob("*.json")):
        recipes.append(parse(file.read_text(encoding="utf-8"), builtin=True))
    return recipes


def fresh_copies(recipe: Recipe, enabled: bool = False) -> list[Rule]:
    """New rules (new ids) ready to add to the user's list. Disabled by default so they can be tested first."""
    return [Rule.from_dict({**r.to_dict(), "id": uuid.uuid4().hex, "enabled": enabled}) for r in recipe.rules]
