"""Visual rule builder: IF conditions THEN a chain of actions."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from rulebox.core.engine import plan
from rulebox.core.rules import (
    ACTIONS, ACTIONS_WITH_FOLDER, DATE_FIELDS, FIELD_HINTS, FIELDS, KINDS, OPERATORS, SIZE_UNITS, TIME_UNITS,
    TOKENS_HELP, Action, Condition, Rule,
)

from .context import AppContext, shorten_path, toast
from .kit import GREEN, Button, ComboBox, Dialog, ElidedLabel, IconButton, Pill, label

ALL_FOLDERS = "All watched folders"


def _short(result: str) -> str:
    return shorten_path(result) if ("\\" in result or "/" in result) else result


class ConditionRow(QWidget):
    changed = Signal()
    removed = Signal(object)

    def __init__(self, cond: Condition):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.field = ComboBox(FIELDS, cond.field, 150)
        self.operator = ComboBox(width=170)
        self.value = QLineEdit(cond.value)
        self.kind = ComboBox({k: k for k in KINDS}, cond.value if cond.field == "kind" else None)
        self.unit = ComboBox(width=104)
        remove = IconButton("x", "Remove condition", 16)

        lay.addWidget(self.field)
        lay.addWidget(self.operator)
        lay.addWidget(self.value, 1)
        lay.addWidget(self.kind, 1)
        lay.addWidget(self.unit)
        lay.addWidget(remove)

        self._load_field(cond.field, cond.operator, cond.unit)
        self.field.currentIndexChanged.connect(lambda _i: self._load_field(self.field.currentData()))
        for sig in (self.operator.currentIndexChanged, self.kind.currentIndexChanged,
                    self.unit.currentIndexChanged, self.value.textChanged):
            sig.connect(lambda *_: self.changed.emit())
        remove.clicked.connect(lambda: self.removed.emit(self))

    def _load_field(self, field: str, operator: str | None = None, unit: str | None = None) -> None:
        self.operator.set_items(OPERATORS[field], operator if operator in OPERATORS[field] else None)
        units = list(SIZE_UNITS) if field == "size" else list(TIME_UNITS) if field in DATE_FIELDS else []
        default = unit if unit in units else ("MB" if field == "size" else "days")
        self.unit.set_items({u: u for u in units}, default if units else None)
        self.unit.setVisible(bool(units))
        self.kind.setVisible(field == "kind")
        self.value.setVisible(field != "kind")
        self.value.setPlaceholderText(FIELD_HINTS.get(field, ""))
        tips = {"content": "Searches the text inside PDF, Word (.docx/.odt) and text files",
                "camera": "From the photo's EXIF metadata, e.g. “iPhone” or “Canon EOS”",
                "date_taken": "From the photo's EXIF metadata"}
        self.value.setToolTip(tips.get(field, ""))
        self.changed.emit()

    def get(self) -> Condition:
        field = self.field.currentData()
        value = self.kind.currentData() if field == "kind" else self.value.text().strip()
        unit = self.unit.currentData() if (field == "size" or field in DATE_FIELDS) else ""
        return Condition(field, self.operator.currentData(), value or "", unit or "")


class ActionRow(QWidget):
    changed = Signal()
    removed = Signal(object)

    def __init__(self, action: Action, index: int):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.step = label(f"{index}.", "caption")
        self.step.setFixedWidth(16)
        self.type = ComboBox(ACTIONS, action.type, 210)
        self.folder = QLineEdit(action.folder)
        self.browse = IconButton("folder", "Browse…", 16)
        self.pattern = QLineEdit(action.pattern)
        self.pattern.setPlaceholderText("{original_name}_{date}")
        self.note = label("Sends the file to the system Trash (can be undone).", "caption")
        remove = IconButton("x", "Remove action", 16)

        lay.addWidget(self.step)
        lay.addWidget(self.type)
        lay.addWidget(self.folder, 1)
        lay.addWidget(self.browse)
        lay.addWidget(self.pattern, 1)
        lay.addWidget(self.note, 1)
        lay.addWidget(remove)

        self._update()
        self.type.currentIndexChanged.connect(lambda _i: self._update())
        self.folder.textChanged.connect(lambda *_: self.changed.emit())
        self.pattern.textChanged.connect(lambda *_: self.changed.emit())
        self.browse.clicked.connect(self._browse)
        remove.clicked.connect(lambda: self.removed.emit(self))

    def set_index(self, index: int) -> None:
        self.step.setText(f"{index}.")

    def _update(self) -> None:
        kind = self.type.currentData()
        has_folder = kind in ACTIONS_WITH_FOLDER
        self.folder.setVisible(has_folder)
        self.browse.setVisible(has_folder)
        self.pattern.setVisible(kind == "rename")
        self.note.setVisible(kind == "trash")
        self.folder.setPlaceholderText({
            "extract": "Next to the archive (optional)",
            "move_extracted": "e.g. School/{original_name}",
        }.get(kind, "e.g. Documents/Invoices/{Year}  or an absolute path"))
        self.changed.emit()

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose destination folder")
        if path:
            self.folder.setText(str(Path(path)))

    def get(self) -> Action:
        kind = self.type.currentData()
        return Action(kind, self.folder.text().strip() if kind in ACTIONS_WITH_FOLDER else "",
                      self.pattern.text().strip() if kind == "rename" else "")


class RuleEditor(Dialog):
    """Create or edit a rule. After exec() returns Accepted, `result_rule` holds the rule."""

    def __init__(self, ctx: AppContext, rule: Rule | None, parent=None):
        super().__init__(parent, "Edit rule" if rule else "New rule", 900)
        self.ctx = ctx
        self.original = rule or Rule(name="", conditions=[Condition("extension", "is", "")], actions=[Action("move")])
        self.result_rule: Rule | None = None
        self.condition_rows: list[ConditionRow] = []
        self.action_rows: list[ActionRow] = []
        self.resize(960, 680)

        top = QHBoxLayout()
        self.name = QLineEdit(self.original.name)
        self.name.setPlaceholderText("Rule name — e.g. Invoices to Documents")
        top.addWidget(self.name, 1)
        self.scope = ComboBox({"": ALL_FOLDERS, **{p: Path(p).name or p for p in ctx.folder_paths()}}, width=230)
        self.scope.select(next((p for p in ctx.folder_paths() if p.lower() == self.original.folder.lower()), ""))
        self.scope.setToolTip("Which watched folder this rule applies to")
        top.addWidget(self.scope)
        self.body.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("PageView")
        self.inner = QVBoxLayout(inner)
        self.inner.setContentsMargins(0, 8, 6, 8)
        self.inner.setSpacing(10)
        scroll.setWidget(inner)
        self.body.addWidget(scroll, 1)

        # IF
        if_row = QHBoxLayout()
        if_row.addWidget(Pill("IF", width=52))
        self.match = ComboBox({"all": "all", "any": "any"}, self.original.match, 80)
        if_row.addWidget(self.match)
        if_row.addWidget(label("of these conditions are met"))
        if_row.addStretch(1)
        self.inner.addLayout(if_row)
        self.conditions_box = QVBoxLayout()
        self.conditions_box.setSpacing(8)
        self.inner.addLayout(self.conditions_box)
        add_cond = Button("Add condition", "plus", "ghost")
        add_cond.clicked.connect(lambda: self._add_condition(Condition("name", "contains", "")))
        self.inner.addWidget(add_cond, 0, Qt.AlignmentFlag.AlignLeft)

        # THEN
        self.inner.addSpacing(6)
        then_row = QHBoxLayout()
        then_row.addWidget(Pill("THEN", GREEN, 52))
        then_row.addWidget(label("do these actions, in order"))
        then_row.addStretch(1)
        self.inner.addLayout(then_row)
        self.actions_box = QVBoxLayout()
        self.actions_box.setSpacing(8)
        self.inner.addLayout(self.actions_box)
        add_act = Button("Add action", "plus", "ghost")
        add_act.clicked.connect(lambda: self._add_action(Action("rename")))
        self.inner.addWidget(add_act, 0, Qt.AlignmentFlag.AlignLeft)

        tokens = label(f"Tokens for names and folders:  {TOKENS_HELP}", "caption", wrap=True)
        tokens.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.inner.addWidget(tokens)
        self.inner.addWidget(label("Folders without a drive letter or leading “/” are created inside the watched "
                                   "folder. Missing folders are created automatically.", "caption", wrap=True))
        self.inner.addStretch(1)

        self.example = ElidedLabel("", "strong", Qt.TextElideMode.ElideMiddle)
        self.body.addWidget(self.example)

        for c in self.original.conditions:
            self._add_condition(c)
        for a in self.original.actions:
            self._add_action(a)

        test = Button("Test rule", "eye", tooltip="Preview which files would be affected — nothing is changed")
        test.clicked.connect(self._test)
        self.footer.insertWidget(0, test)
        self.add_button("Cancel", role="reject")
        save = self.add_button("Save rule", "primary")
        save.clicked.connect(self._save)
        save.setDefault(True)
        self._update_example()

    # ------------------------------------------------------------------ #
    def _add_condition(self, cond: Condition) -> None:
        row = ConditionRow(cond)
        row.changed.connect(self._update_example)
        row.removed.connect(self._remove_condition)
        self.condition_rows.append(row)
        self.conditions_box.addWidget(row)
        self._update_example()

    def _remove_condition(self, row: ConditionRow) -> None:
        if len(self.condition_rows) > 1:
            self.condition_rows.remove(row)
            row.deleteLater()
            self._update_example()

    def _add_action(self, action: Action) -> None:
        row = ActionRow(action, len(self.action_rows) + 1)
        row.changed.connect(self._update_example)
        row.removed.connect(self._remove_action)
        self.action_rows.append(row)
        self.actions_box.addWidget(row)
        self._update_example()

    def _remove_action(self, row: ActionRow) -> None:
        if len(self.action_rows) > 1:
            self.action_rows.remove(row)
            row.deleteLater()
            for i, r in enumerate(self.action_rows, 1):
                r.set_index(i)
            self._update_example()

    def current_rule(self) -> Rule:
        return Rule(
            name=self.name.text().strip(),
            conditions=[r.get() for r in self.condition_rows],
            actions=[r.get() for r in self.action_rows],
            match=self.match.currentData() or "all",
            folder=self.scope.currentData() or "",
            enabled=self.original.enabled,
            id=self.original.id,
        )

    def _update_example(self) -> None:
        if not hasattr(self, "example"):
            return
        rule = self.current_rule()
        base = Path(rule.folder or (self.ctx.folder_paths() or [str(Path.home() / "Downloads")])[0])
        sample = base / ("photo.jpg" if any(c.field in ("camera", "date_taken") for c in rule.conditions)
                         else "lecture-week1.zip" if any(a.type == "extract" for a in rule.actions)
                         else "Invoice ACME.pdf")
        steps = plan(rule, sample, base, datetime.now())
        result = "  →  ".join(_short(s.result) for s in steps) if steps else sample.name
        self.example.setFullText(f"Example:  {sample.name}  →  {result}")
        self.example.setToolTip("\n".join(f"{s.action}: {s.result}" for s in steps))

    def _test(self) -> None:
        from .dry_run import DryRunDialog

        rule = self.current_rule()
        if any(not str(c.value).strip() for c in rule.conditions):
            toast(self, "warning", "Almost there", "Fill in every condition to test the rule.")
            return
        DryRunDialog(self.ctx, rule, self, allow_run=False).exec()

    def _save(self) -> None:
        rule = self.current_rule()
        problems = rule.validate()
        if problems:
            toast(self, "error", "Can't save yet", problems[0], 4500)
            return
        self.result_rule = rule
        self.accept()
