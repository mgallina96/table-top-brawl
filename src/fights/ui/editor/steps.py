"""The action form's step lists: a block per effect step, its fields generated from the step's params model.

`StepList` is one of the five lists of an action (`before`, `always`, `on_hit`, `on_crit`, `on_miss`): a `StepBlock`
for each step (its words from `describe()` as the title, a remove button, a `FieldRow` per params field) and a picker
to add a step of a type the list and the action allow. A list is written back to the action as a whole when one of its
steps changes; an emptied list is removed. A step removed and added again in the same session comes back with the values
it had.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Select, Static

from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import steps as ST
from fights.engine.steps import query as Q
from fights.ui.editor.fields import STAT_SPECS, Field, FieldRow
from fights.ui.editor.docs import get_path

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.widget import Widget

LIST_TITLES = {
    "before": "Before the roll",
    "always": "Always (hit or miss)",
    "on_hit": "On success (a hit)",
    "on_crit": "On a crit",
    "on_miss": "On a miss",
}
NESTED = {
    "hold": S.Hold,
    "pass_out": S.PassOut,
    "resist": S.Resist,
    "check": S.MendCheck,
}  # objects inside a step: dotted paths
# what each params field is edited with: (row kind, choices)
PATH_KINDS: dict[str, tuple[str, tuple]] = {
    "min_margin": ("int", ()),
    "dice": ("dice", ()),
    "stat": ("stat", R.STATS),
    "held": ("bool", ()),
    "hp": ("int", ()),
    "stamina": ("int", ()),
    "cond": ("enum", tuple(R.CONDITIONS)),
    "on": ("enum", S.ON_WHOM),
    "turns": ("int", ()),
    "conds": ("multi", tuple(R.CONDITIONS)),
    "cells": ("int", ()),
    "lock_at": ("int", ()),
    "escape_penalty": ("int", ()),
    "yield_check": ("bool", ()),
    "hold.stamina": ("int", ()),
    "hold.damage": ("dice", ()),
    "hold.conditions": ("conds", tuple(R.CONDITIONS)),
    "pass_out.at": ("int", ()),
    "pass_out.turns": ("int", ()),
    "pass_out.check": ("stat", R.STATS),
    "pass_out.dc": ("int", ()),
    "range": ("enum", R.RANGES),
    "category": ("multi", tuple(R.CATEGORIES)),
    "actions": ("csv", ()),
    "target": ("enum", R.COMPEL_TARGETS),
    "fallback": ("enum", R.COMPEL_FALLBACKS),
    "resist.stat": ("stat", tuple(STAT_SPECS)),
    "resist.dc": ("int", ()),
    "broken_by_damage": ("int", ()),
    "into": ("enum", ("hand", "pack")),
    "from": ("enum", ("hand", "pack")),
    "wounds": ("int", ()),
    "check.stat": ("stat", R.STATS),
    "check.dc": ("int", ()),
}
# what a step starts with when it is added
NEW_STEP = {
    "damage": {"dice": "1d6", "stat": "STR"},
    "heal": {"dice": "1d4"},
    "mend": {"wounds": 1},
    "self_damage": {"hp": 1},
    "catch_breath": {"stamina": 4},
    "condition": {"cond": "dazed"},
    "remove": {"conds": ["prone"]},
    "push": {"cells": 1},
    "drag": {"cells": 2},
    "compel": {"category": ["strike"], "target": "actor", "turns": 1, "resist": {"stat": "NRV", "dc": 8}},
}


def model_paths(model: type) -> list[str]:
    """Every field of a step's params model as a dotted path, nested objects flattened (`step` left out)."""
    out = []
    for name in model.model_fields:
        if name == "step":
            continue
        if name in NESTED:
            out += [f"{name}.{sub}" for sub in NESTED[name].model_fields]
        else:
            out.append(name)
    return out


def help_of(model: type, path: str) -> str:
    """The `description` of the params field at a dotted path."""
    head, _, tail = path.partition(".")
    if tail:
        return NESTED[head].model_fields[tail].description or ""
    return model.model_fields[head].description or ""


def step_fields(kind: str) -> list[Field]:
    """The rows of a step type's block: one per params field, with its help from the model."""
    model = S.STEP_MODELS[kind]
    out = []
    for path in model_paths(model):
        if path == "min_margin" and not set(ST.STEPS[kind].lists) & set(Q.HIT_LISTS):
            continue  # a step that only goes before the roll, or always, has no margin to ask for
        row_kind, choices = PATH_KINDS[path]
        out.append(
            Field(
                path,
                row_kind,
                path.replace(".", ": "),
                help_of(model, path),
                choices,
                blank=not (kind == "condition" and path == "cond"),
                rolled=False,
            )
        )
    return out


def allowed_kinds(name: str, a: dict) -> list[str]:
    """The step types this list of this action may hold: the list, the action's target and `once` decide."""
    present = Q.plan(a)
    out = []
    for kind, step in ST.STEPS.items():
        if name not in step.lists or a.get("target", "opponent") not in step.targets:
            continue
        if step.once and kind in present:
            continue
        out.append(kind)
    return out


class StepBlock(Vertical):
    """One step of a list: its words, a remove button and a row per params field."""

    def __init__(self, step: dict, where: str) -> None:
        """Set up the block of `step` (the very dict of the action's list) in the list `where`."""
        super().__init__(classes="stepblock")
        self.step = step
        self.where = where
        self.kind = step.get("step", "?")
        self.rows: dict[str, FieldRow] = {}
        self.ready = False  # the rows show the step's values: until then their changes are the widgets' own

    def compose(self) -> ComposeResult:
        """The title line and the field rows."""
        with Horizontal(classes="stephead"):
            yield Static("", classes="steptitle")
            yield Button("x", classes="stepremove", compact=True, tooltip="remove this step")
        if self.kind in S.STEP_MODELS:
            for f in step_fields(self.kind):
                row = FieldRow(f, "step")
                row.block = self
                self.rows[f.path] = row
                yield row

    def on_mount(self) -> None:
        """Show the step's values and its words once the rows have their widgets."""
        self.call_after_refresh(self.fill)

    def fill(self) -> None:
        """The rows show the step's values; the title says what it does."""
        if not self.is_attached or self.parent is None:  # removed before its rows were built
            return
        for path, row in self.rows.items():
            row.write(get_path(self.step, path))
        self.retitle()
        self.show_margin(rolled=self.list.rolled())
        self.call_after_refresh(self.set_ready)  # after the events the writes queued

    def set_ready(self) -> None:
        """The rows' own change events are over: their changes are the user's now."""
        self.ready = True

    @property
    def list(self) -> StepList:
        """The list this block is in."""
        return next(a for a in self.ancestors if isinstance(a, StepList))

    def retitle(self) -> None:
        """The title line: what the step does, in words."""
        a = self.list.action or {}
        lines = (
            ST.STEPS[self.kind].describe(self.step, ST.View(None, None, a, self.where)) if self.kind in ST.STEPS else []
        )
        self.query_one(".steptitle", Static).update(f"{self.kind}: " + "; ".join(lines) if lines else self.kind)

    def show_margin(self, *, rolled: bool) -> None:
        """The margin box only where a roll decides (an on_hit or on_crit step of an action that rolls)."""
        row = self.rows.get("min_margin")
        if row is not None:
            row.display = (rolled and self.where in Q.HIT_LISTS) or bool(self.step.get("min_margin"))

    def collect(self) -> dict | None:
        """The step as the rows say it (keys the form doesn't know are kept); None while a number is half typed."""
        known = set(model_paths(S.STEP_MODELS[self.kind])) | {"step"} if self.kind in S.STEP_MODELS else set()
        out: dict = {"step": self.kind}
        for path, row in self.rows.items():
            try:
                v = row.read()
            except ValueError:
                return None
            if v is None:
                continue
            *heads, last = path.split(".")
            cur = out
            for h in heads:
                cur = cur.setdefault(h, {})
            cur[last] = v
        out |= {k: v for k, v in self.step.items() if k not in known and k not in NESTED}
        return out


class StepList(Vertical):
    """One of the action's five step lists: blocks, and a picker that adds a step of an allowed type."""

    def __init__(self, name: str) -> None:
        """Set up the list `name` (before, always, on_hit, on_crit or on_miss)."""
        super().__init__(classes="steplist", id=f"steps-{name}")
        self.list_name = name
        self.action: dict | None = None
        self.items: list[dict] = []
        self.stash: dict[str, dict] = {}  # a step removed this session, for adding it back with its values

    def compose(self) -> ComposeResult:
        """The picker that adds a step."""
        yield Select([], prompt="+ step", allow_blank=True, compact=True, classes="stepadd", tooltip="add a step")

    @property
    def blocks(self) -> list[StepBlock]:
        """The blocks, in order."""
        return list(self.query(StepBlock))

    def load(self, action: dict) -> None:
        """Show the steps of `action`'s list: one block each (the dicts themselves, so an edit is in the action)."""
        self.action = action
        self.stash = {}
        for b in self.blocks:
            b.remove()
        self.items = action.get(self.list_name) or []
        add = self.query_one(".stepadd")
        for step in self.items:
            self.mount(StepBlock(step, self.list_name), before=add)
        self.refresh_options()

    def refresh_options(self) -> None:
        """The picker offers what this list and this action allow."""
        if self.action is None:
            return
        sel = self.query_one(".stepadd", Select)
        sel.set_options([(k, k) for k in allowed_kinds(self.list_name, self.action)])
        sel.clear()

    def rolled(self) -> bool:
        """Whether a roll decides the outcome of the open action (a margin means something)."""
        a = self.action or {}
        return Q.rolls(a) and not Q.vs_clinchers(a)

    def refresh_margins(self) -> None:
        """Every block's margin box follows the action's roll."""
        for b in self.blocks:
            b.show_margin(rolled=self.rolled())

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The picker: add a step of the chosen type, then go back to the prompt."""
        if not ev.select.has_class("stepadd"):
            return
        ev.stop()
        if ev.select.is_blank() or self.action is None:
            return
        self.add(str(ev.value))

    def add(self, kind: str) -> None:
        """Add a step of this type at the place the engine plays it (its old values when it was removed just now)."""
        step = self.stash.pop(kind, None) or {"step": kind, **copy.deepcopy(NEW_STEP.get(kind, {}))}
        slot = ST.STEPS[kind].slot(step, self.list_name)
        at = next(
            (i for i, s in enumerate(self.items) if ST.STEPS[s["step"]].slot(s, self.list_name) > slot), len(self.items)
        )
        self.items.insert(at, step)
        blocks = self.blocks
        before: Widget = blocks[at] if at < len(blocks) else self.query_one(".stepadd")
        self.mount(StepBlock(step, self.list_name), before=before)
        self.written()

    def remove_block(self, block: StepBlock) -> None:
        """Remove a step (its values kept for adding it back)."""
        self.stash[block.kind] = copy.deepcopy(block.step)
        self.items[:] = [s for s in self.items if s is not block.step]
        block.remove()
        self.written()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A block's x: that step is removed."""
        if ev.button.has_class("stepremove"):
            ev.stop()
            self.remove_block(next(a for a in ev.button.ancestors if isinstance(a, StepBlock)))

    def written(self) -> None:
        """The list changed: write it into the action as a whole (an emptied one is removed) and let the editor know."""
        if self.action is None:
            return
        if self.items:
            self.action[self.list_name] = self.items
        else:
            self.action.pop(self.list_name, None)
        self.refresh_options()
        for lst in self.app.step_lists.values():
            lst.refresh_options()  # a `once` step moved from one list to another
        self.app.records.steps_changed()
