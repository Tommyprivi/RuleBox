"""Rules page: IF/THEN rule cards, import/export of Rule Recipes."""
from __future__ import annotations

import copy
import uuid
from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QMenu, QVBoxLayout

from rulebox.core import recipes
from rulebox.core.rules import Rule

from .context import AppContext, toast
from .dry_run import DryRunDialog
from .kit import GREEN, RED, Button, Card, IconButton, Page, Pill, Switch, confirm, icon, label, theme
from .rule_editor import RuleEditor


class RuleCard(Card):
    def __init__(self, page: "RulesPage", rule: Rule, index: int, total: int):
        super().__init__()
        self.page, self.rule = page, rule
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 12, 14)
        outer.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(12)
        switch = Switch(rule.enabled, "Enable or disable this rule")
        switch.toggledByUser.connect(lambda on: page.set_enabled(rule.id, on))
        top.addWidget(switch)
        names = QVBoxLayout()
        names.setSpacing(1)
        title = label(rule.name, "strong")
        names.addWidget(title)
        scope = Path(rule.folder).name if rule.folder else "All watched folders"
        names.addWidget(label(f"Applies to {scope}" + ("" if rule.enabled else "  ·  Off"), "caption"))
        top.addLayout(names, 1)

        test = Button("Test", "eye", tooltip="Dry run: preview which files would be affected")
        test.clicked.connect(lambda: page.test(rule))
        top.addWidget(test)
        edit = IconButton("edit", "Edit rule")
        edit.clicked.connect(lambda: page.edit(rule))
        top.addWidget(edit)
        more = IconButton("more", "More")
        more.clicked.connect(lambda: self._menu(more, index, total))
        top.addWidget(more)
        outer.addLayout(top)

        conds, acts = rule.summary()
        for pill, text in ((Pill("IF", width=52), conds), (Pill("THEN", GREEN, 52), acts)):
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(pill)
            row.addWidget(label(text, "muted" if rule.enabled else "caption", wrap=True), 1)
            outer.addLayout(row)

    def _menu(self, anchor, index: int, total: int) -> None:
        menu = QMenu(self)
        up = menu.addAction(icon("up"), "Move up", lambda: self.page.move(index, -1))
        down = menu.addAction(icon("down"), "Move down", lambda: self.page.move(index, 1))
        up.setEnabled(index > 0)
        down.setEnabled(index < total - 1)
        menu.addAction(icon("copy"), "Duplicate", lambda: self.page.duplicate(self.rule))
        menu.addAction(icon("export"), "Export as recipe…", lambda: self.page.export([self.rule]))
        menu.addSeparator()
        menu.addAction(icon("trash", RED), "Delete", lambda: self.page.delete(self.rule))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))


class RulesPage(Page):
    def __init__(self, ctx: AppContext):
        super().__init__("Rules", "Rules run top to bottom — the first one that matches a file wins.")
        self.ctx = ctx
        share = Button("Share", "export")
        share.clicked.connect(lambda: self._share_menu(share))
        self.toolbar.addWidget(share)
        new = Button("New rule", "plus", "primary")
        new.clicked.connect(lambda: self.edit(None))
        self.toolbar.addWidget(new)
        ctx.signals.rules_changed.connect(self.refresh)
        ctx.signals.folders_changed.connect(self.refresh)
        theme.changed.connect(self.refresh)
        self.refresh()

    def _rules(self) -> list[Rule]:
        return [Rule.from_dict(r) for r in self.ctx.store.snapshot()["rules"]]

    def _share_menu(self, anchor) -> None:
        menu = QMenu(self)
        menu.addAction(icon("import"), "Import recipe…", self.import_recipe)
        export = menu.addAction(icon("export"), "Export all rules…", lambda: self.export(self._rules()))
        export.setEnabled(bool(self._rules()))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def save(self, rule: Rule) -> None:
        with self.ctx.store.edit() as cfg:
            for i, r in enumerate(cfg["rules"]):
                if r.get("id") == rule.id:
                    cfg["rules"][i] = rule.to_dict()
                    break
            else:
                cfg["rules"].append(rule.to_dict())
        self.ctx.signals.rules_changed.emit()

    def add_rules(self, rules: list[Rule]) -> None:
        with self.ctx.store.edit() as cfg:
            cfg["rules"].extend(r.to_dict() for r in rules)
        self.ctx.signals.rules_changed.emit()

    def edit(self, rule: Rule | None) -> None:
        editor = RuleEditor(self.ctx, rule, self.window())
        if editor.exec() == QDialog.DialogCode.Accepted and editor.result_rule:
            self.save(editor.result_rule)
            toast(self, "success", "Rule saved", editor.result_rule.name)

    def test(self, rule: Rule) -> None:
        dialog = DryRunDialog(self.ctx, rule, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            count = dialog.run_now()
            if count:
                toast(self, "info", "Running", f"Applying “{rule.name}” to {count} file(s)")

    def set_enabled(self, rule_id: str, enabled: bool) -> None:
        with self.ctx.store.edit() as cfg:
            for r in cfg["rules"]:
                if r.get("id") == rule_id:
                    r["enabled"] = enabled
        self.ctx.signals.rules_changed.emit()

    def move(self, index: int, delta: int) -> None:
        with self.ctx.store.edit() as cfg:
            j = index + delta
            if 0 <= j < len(cfg["rules"]):
                cfg["rules"][index], cfg["rules"][j] = cfg["rules"][j], cfg["rules"][index]
        self.ctx.signals.rules_changed.emit()

    def duplicate(self, rule: Rule) -> None:
        clone = copy.deepcopy(rule)
        clone.id, clone.name, clone.enabled = uuid.uuid4().hex, f"{rule.name} (copy)", False
        self.save(clone)

    def delete(self, rule: Rule) -> None:
        if confirm(self, "Delete this rule?", f"“{rule.name}” will be removed. Your files are not affected.",
                   "Delete", danger=True):
            with self.ctx.store.edit() as cfg:
                cfg["rules"] = [r for r in cfg["rules"] if r.get("id") != rule.id]
            self.ctx.signals.rules_changed.emit()

    # -- recipes --------------------------------------------------------- #
    def export(self, rules: list[Rule]) -> None:
        if not rules:
            return
        default = (rules[0].name if len(rules) == 1 else "My RuleBox rules").replace("/", "-")
        path, _ = QFileDialog.getSaveFileName(self, "Export rule recipe", str(Path.home() / f"{default}.rulebox.json"),
                                              "RuleBox recipe (*.rulebox.json *.json)")
        if not path:
            return
        recipe = recipes.Recipe(name=default, description=f"{len(rules)} rule(s) exported from RuleBox", rules=rules)
        try:
            recipes.save_file(recipe, Path(path))
        except OSError as exc:
            toast(self, "error", "Export failed", str(exc))
            return
        toast(self, "success", "Recipe exported", Path(path).name)

    def import_recipe(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import rule recipe", str(Path.home()),
                                              "RuleBox recipe (*.rulebox.json *.json);;All files (*)")
        if not path:
            return
        try:
            recipe = recipes.load_file(Path(path))
        except recipes.RecipeError as exc:
            toast(self, "error", "Can't import this file", str(exc), 5000)
            return
        self.install_recipe(recipe)

    def install_recipe(self, recipe: recipes.Recipe) -> None:
        notes = recipe.warnings()
        text = (f"{len(recipe.rules)} rule(s) will be added, switched off so you can test them first."
                + ("\n\nPlease review:\n• " + "\n• ".join(notes) if notes else ""))
        if confirm(self, f"Add “{recipe.name}”?", text, "Add rules"):
            self.add_rules(recipes.fresh_copies(recipe))
            toast(self, "success", f"Added {len(recipe.rules)} rules", "Use Test, then switch them on.", 4500)

    def refresh(self) -> None:
        self.clear_body()
        rules = self._rules()
        if not rules:
            browse = Button("Browse starter recipes", "recipes", "primary")
            browse.clicked.connect(lambda: self.window().show_page("recipes"))
            self.body.addWidget(self.empty_state(
                "rules", "No rules yet",
                "Create a rule — for example: if a PDF contains “Invoice”, move it to Documents/Invoices/{Year} "
                "and add today's date to its name. Or start from a ready-made recipe.", browse))
            return
        for i, rule in enumerate(rules):
            self.body.addWidget(RuleCard(self, rule, i, len(rules)))
