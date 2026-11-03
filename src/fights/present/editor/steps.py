"""The step lists' specs, free of Textual: titles, nested params, new steps, fields and allowed types.

The lists' titles, the nested params, a new step's defaults, each step type's fields (`step_fields()`) and the
types a list may hold (`allowed_kinds()`).

Moved out of `fights.ui.editor.steps` (which keeps the widgets, `StepBlock` and `StepList`, and re-exports every name).
"""

from __future__ import annotations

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
