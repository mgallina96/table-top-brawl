"""The step lists' specs, free of Textual: titles, nested params, new steps, fields and allowed types.

The lists' titles, the nested params, a new step's defaults, each step type's fields (`step_fields()`) and the
types a list may hold (`allowed_kinds()`); a list's state as data: a step added at the slot the engine plays it
(`add_step()`, a step removed this session coming back with its values from the stash), removed, the list written
back, a block's title (`step_title()`, and `step_heading()`: the title as the fold switch draws it) and whether its
margin shows, and a step read back from its rows (`collect_step()`); a list's folded blocks follow its steps when one
is added or removed (`shift_folds()`).

Moved out of `fights.ui.editor.steps` (which keeps the widgets, `StepBlock` and `StepList`, and re-exports every name).
"""

from __future__ import annotations

import copy

from rich.text import Text

from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import steps as ST
from fights.engine.steps import query as Q
from fights.present.editor.fields import STAT_SPECS, Field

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
    "type": ("enum", R.DAMAGE_TYPES),
    "also": ("parts", ()),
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
    "hold.damage_type": ("enum", R.DAMAGE_TYPES),
    "hold.damage_also": ("parts", ()),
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
    "kind": ("enum", R.SPILL_KINDS),  # a spill's (acid-splash)
    "damage": ("dice", ()),
    "damage_type": ("enum", R.DAMAGE_TYPES),
    "damage_also": ("parts", ()),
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
    "spill": {"kind": "acid", "turns": 3, "damage": "1d4"},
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


def rolled(a: dict | None) -> bool:
    """Whether a roll decides the outcome of action `a` (a margin means something)."""
    a = a or {}
    return Q.rolls(a) and not Q.vs_clinchers(a)


def margin_shown(step: dict, where: str, *, rolled: bool) -> bool:
    """Whether a step's margin box shows: where a roll decides (on a hit or a crit), or while it holds one."""
    return (rolled and where in Q.HIT_LISTS) or bool(step.get("min_margin"))


def step_title(step: dict, where: str, a: dict | None) -> str:
    """A step block's title: its type, then what it does in words (`describe()`)."""
    kind = step.get("step", "?")
    lines = ST.STEPS[kind].describe(step, ST.View(None, None, a or {}, where)) if kind in ST.STEPS else []
    return f"{kind}: " + "; ".join(lines) if lines else kind


FOLDED, OPEN = "▶", "▼"  # a step title's mark, as a section title's (Collapsible's `▶` and `▼`)


def step_heading(step: dict, where: str, a: dict | None, *, folded: bool) -> Text:
    """A step block's title as its fold switch: `▼` (open) or `▶` (folded), the type in bold, what it does muted."""
    title = step_title(step, where, a)
    kind, sep, rest = title.partition(": ")
    out = Text(f"{FOLDED if folded else OPEN} ")
    out.append(kind, style="bold")
    if sep:
        out.append(f": {rest}", style="dim")
    return out


def shift_folds(folded: set[int], at: int, by: int) -> set[int]:
    """A list's folded block indices after a block was added at `at` (`by` 1) or removed from it (`by` -1)."""
    return {i + by if i >= at else i for i in folded if not (by < 0 and i == at)}


def new_step(kind: str, stash: dict[str, dict]) -> dict:
    """A step of type `kind` to add: the one removed from the list this session (its values back), else a new one."""
    return stash.pop(kind, None) or {"step": kind, **copy.deepcopy(NEW_STEP.get(kind, {}))}


def slot_index(items: list[dict], step: dict, where: str) -> int:
    """Where `step` goes in list `where`'s `items`: before the first step the engine plays after it."""
    slot = ST.STEPS[step["step"]].slot(step, where)
    return next((i for i, s in enumerate(items) if ST.STEPS[s["step"]].slot(s, where) > slot), len(items))


def add_step(items: list[dict], stash: dict[str, dict], kind: str, where: str) -> tuple[dict, int]:
    """Add a step of type `kind` to `items` (list `where`) at the place the engine plays it: (the step, its index)."""
    step = new_step(kind, stash)
    at = slot_index(items, step, where)
    items.insert(at, step)
    return step, at


def remove_step(items: list[dict], stash: dict[str, dict], step: dict) -> None:
    """Remove `step` (the very dict) from `items`, its values kept in `stash` for adding it back."""
    stash[step.get("step", "?")] = copy.deepcopy(step)
    items[:] = [s for s in items if s is not step]


def write_list(a: dict, where: str, items: list[dict]) -> None:
    """Write list `where` back into action `a` as a whole (an emptied one is removed)."""
    if items:
        a[where] = items
    else:
        a.pop(where, None)


def collect_step(step: dict, read: dict[str, object]) -> dict:
    """A step as its rows say it (`read`: each field's value by path, None absent); keys the form doesn't know kept."""
    kind = step.get("step", "?")
    known = set(model_paths(S.STEP_MODELS[kind])) | {"step"} if kind in S.STEP_MODELS else set()
    out: dict = {"step": kind}
    for path, v in read.items():
        if v is None:
            continue
        *heads, last = path.split(".")
        cur = out
        for h in heads:
            cur = cur.setdefault(h, {})
        cur[last] = v
    out |= {k: v for k, v in step.items() if k not in known and k not in NESTED}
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
