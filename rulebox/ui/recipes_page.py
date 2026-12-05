"""Recipes page: built-in starter packs + import/export of shareable rule packs."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from rulebox.core import recipes

from .context import AppContext
from .kit import ACCENT, Button, Card, Dialog, IconLabel, Page, Pill, label, theme


class RecipeCard(Card):
    def __init__(self, page: "RecipesPage", recipe: recipes.Recipe):
        super().__init__()
        self.setMinimumHeight(210)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(IconLabel(recipe.icon if recipe.icon in ("school", "code", "camera") else "box", 26, ACCENT))
        head.addStretch(1)
        head.addWidget(Pill(f"{len(recipe.rules)} rules", theme.c["muted"]))
        lay.addLayout(head)
        lay.addSpacing(4)
        lay.addWidget(label(recipe.name, "h2"))
        desc = label(recipe.description, "muted", wrap=True)
        desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(desc, 1)
        buttons = QHBoxLayout()
        preview = Button("Preview")
        preview.clicked.connect(lambda: page.preview(recipe))
        add = Button("Add to my rules", "plus", "primary")
        add.clicked.connect(lambda: page.rules_page.install_recipe(recipe))
        buttons.addWidget(preview)
        buttons.addWidget(add)
        buttons.addStretch(1)
        lay.addLayout(buttons)


class RecipesPage(Page):
    def __init__(self, ctx: AppContext, rules_page):
        super().__init__("Recipes", "Ready-made rule packs. Add one, test it, switch it on. Share your own as JSON.")
        self.ctx, self.rules_page = ctx, rules_page
        imp = Button("Import recipe…", "import")
        imp.clicked.connect(rules_page.import_recipe)
        self.toolbar.addWidget(imp)
        exp = Button("Export my rules…", "export")
        exp.clicked.connect(lambda: rules_page.export(rules_page._rules()))
        self.toolbar.addWidget(exp)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.clear_body()
        self.body.addWidget(label("STARTER PACKS", "section"))
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setSpacing(12)
        try:
            packs = recipes.builtin_recipes()
        except recipes.RecipeError as exc:
            self.body.addWidget(label(f"Built-in recipes couldn't be loaded: {exc}", "muted"))
            return
        for i, recipe in enumerate(packs):
            grid.addWidget(RecipeCard(self, recipe), i // 3, i % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        self.body.addWidget(grid_host)
        self.body.addSpacing(18)
        self.body.addWidget(label("SHARE YOUR OWN", "section"))
        tip = Card(flat=True)
        tl = QVBoxLayout(tip)
        tl.setContentsMargins(20, 16, 20, 16)
        tl.addWidget(label("Recipes are plain .rulebox.json files", "strong"))
        tl.addWidget(label("Export your rules and post them anywhere — a gist, a forum, a GitHub repo. Imported rules "
                           "arrive switched off, so you can review and test them before they touch any file. "
                           "Folder-specific settings are never included in an export.", "muted", wrap=True))
        self.body.addWidget(tip)

    def preview(self, recipe: recipes.Recipe) -> None:
        dlg = Dialog(self.window(), recipe.name, 640)
        dlg.body.addWidget(label(recipe.description, "muted", wrap=True))
        for rule in recipe.rules:
            card = Card(flat=True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(4)
            cl.addWidget(label(rule.name, "strong"))
            conds, acts = rule.summary()
            cl.addWidget(label(f"If {conds}", "caption", wrap=True))
            cl.addWidget(label(f"Then {acts}", "caption", wrap=True))
            dlg.body.addWidget(card)
        notes = recipe.warnings()
        if notes:
            dlg.body.addWidget(label("Heads-up: " + " ".join(notes), "caption", wrap=True))
        dlg.add_button("Close", role="reject")
        add = dlg.add_button("Add to my rules", "primary", "plus", role="accept")
        add.clicked.connect(lambda: self.rules_page.install_recipe(recipe))
        dlg.exec()
