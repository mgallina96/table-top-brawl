"""Actions as requirements plus effect steps (v2-effect-steps): the registry, the order, the one reader (`query`).

`STEPS` maps a step type to its (stateless) class instance, `PREDICATES` lists the requirement predicates. `run()`
plays the steps of a resolution slot by slot (the order is the engine's, not the data's: see the table in
docs/dev/engine.md), `problem()` walks the legality checks of a stage in today's order, `action_problem()` is the
whole-action validation the schema runs (which list may hold a step, who may carry it, how many, what it can't share
an action with).
"""

from __future__ import annotations

import json

from fights.engine.steps import query
from fights.engine.vocab import SIZES
from fights.engine.steps.base import Check, Expect, Predicate, Step, StepCtx, View
from fights.engine.steps.conditions import Condition, Remove
from fights.engine.steps.harm import CatchBreath, Damage, Heal, Kill, Mend, SelfDamage
from fights.engine.steps.holds import BreakHolds, Submission
from fights.engine.steps.mind import Compel
from fights.engine.steps.objects import (
    BreakHeld,
    Disarm,
    Draw,
    Loot,
    PickUp,
    PutIn,
    Stow,
    TakeOff,
    ThrowHeld,
    Unlock,
    UseHeld,
    Wear,
)
from fights.engine.steps.place import (
    Clinch,
    CloseIn,
    Dash,
    Disengage,
    Drag,
    Flee,
    Jump,
    Push,
    SlipAway,
    Throw,
    Unclinch,
)
from fights.engine.steps.spills import Spill
from fights.engine.steps.requires import (
    Clinched,
    EnvTag,
    HoldingTag,
    MinStat,
    NotClinched,
    NotHolding,
    NotInReach,
    PackNotEmpty,
    PackTag,
    SelfHas,
    SelfNear,
    SelfNot,
    SelfSize,
    SelfTags,
    SelfType,
    TargetHas,
    TargetHasAny,
    TargetHolding,
    TargetNear,
    TargetNot,
    TargetPinnedBySelf,
    TargetPinsSomeone,
    TargetSize,
    TargetTags,
    TargetType,
    TargetVsSelf,
)

__all__ = ["PREDICATES", "STEPS", "Check", "Expect", "Predicate", "Step", "StepCtx", "View", "query"]

STEP_CLASSES: tuple[type[Step], ...] = (
    Damage,
    Kill,
    Heal,
    Mend,
    SelfDamage,
    CatchBreath,
    Condition,
    Remove,
    Clinch,
    Unclinch,
    SlipAway,
    Throw,
    CloseIn,
    Dash,
    Disengage,
    Push,
    Drag,
    Flee,
    Jump,
    Disarm,
    PickUp,
    Stow,
    Draw,
    Wear,
    TakeOff,
    Unlock,
    Loot,
    PutIn,
    ThrowHeld,
    BreakHeld,
    UseHeld,
    Submission,
    BreakHolds,
    Compel,
    Spill,
)
STEPS: dict[str, Step] = {c.kind: c() for c in STEP_CLASSES}

PREDICATE_CLASSES: tuple[type[Predicate], ...] = (
    SelfType,
    SelfTags,
    SelfSize,
    MinStat,
    SelfHas,
    SelfNot,
    EnvTag,
    HoldingTag,
    NotHolding,
    PackTag,
    PackNotEmpty,
    NotClinched,
    Clinched,
    NotInReach,
    SelfNear,
    TargetType,
    TargetTags,
    TargetSize,
    TargetVsSelf,
    TargetNear,
    TargetHas,
    TargetNot,
    TargetHasAny,
    TargetPinnedBySelf,
    TargetHolding,
    TargetPinsSomeone,
)
PREDICATES: tuple[Predicate, ...] = tuple(c() for c in PREDICATE_CLASSES)
BY_KEY: dict[str, Predicate] = {k: p for p in PREDICATES for k in p.keys}

LIST_ORDER = query.LISTS  # before, always, on_hit, on_crit, on_miss
FIXTURE = "fixture"  # the place in the "kind" stage where a fixed defender's refusals are checked

# The legality checks of each stage, in the order why_not() asks them (so every reason and its precedence is today's).
# A step or predicate class stands for its checks; "fixture" for a fixed defender's refusals.
CHECKS: dict[str, tuple] = {
    "actor": (
        SelfType,
        SelfTags,
        SelfSize,
        MinStat,
        SelfHas,
        SelfNot,
        EnvTag,
        HoldingTag,
        NotHolding,
        PackTag,
        PackNotEmpty,
    ),
    "own": (
        NotClinched,
        Clinched,
        NotInReach,
        SlipAway,
        Flee,
        SelfNear,
        PickUp,
        Stow,
        Draw,
        Wear,
        TakeOff,
        Unlock,
        Loot,
        PutIn,
        UseHeld,
        Mend,
    ),
    "range_first": (ThrowHeld,),
    "range_apart": (CloseIn,),
    "kind": (TargetType, FIXTURE, TargetTags, TargetSize, TargetVsSelf, TargetNear),
    "conditions": (TargetHas, TargetNot, TargetHasAny),
    "hold": (TargetPinnedBySelf, TargetHolding, TargetPinsSomeone, BreakHolds),
    "late": (Dash, Disengage, Drag, Compel),
}
_ORDER: dict[str, tuple] = {
    stage: tuple(
        FIXTURE
        if x == FIXTURE
        else (STEPS[x.kind] if issubclass(x, Step) else next(p for p in PREDICATES if type(p) is x))
        for x in items
    )
    for stage, items in CHECKS.items()
}


def problem(stage: str, c: Check, only: tuple[str, ...] | None = None) -> str | None:
    """The first reason a check of this stage gives, or None (the stages and their order: `CHECKS`).

    `only`: just the checks of these step types.
    """
    for item in _applicable(c.a, stage):
        if only is not None and not (isinstance(item, Step) and item.kind in only):
            continue
        if isinstance(item, Step):
            for p in query.steps(c.a, item.kind):
                if why := item.check(p, c):
                    return why
        elif item == FIXTURE:
            if c.target is not None and _fixed(c.target) and (why := fixture_problem(c.a, c.target)):
                return why
            if c.target is not None and (why := bigger_problem(c.a, c.actor, c.target)):
                return why
        elif why := item.check(c.a.get("requires"), c):
            return why
    return None


def _applicable(a: dict, stage: str) -> tuple:
    """The checks of this stage that can say something about this action.

    Its steps' and its `requires` keys' (kept with the action), and the fixture's refusals.
    """
    mine = query.notes(a)
    got = mine.get(stage)
    if got is None:
        present = query.plan(a)
        req = a.get("requires") or {}
        got = mine[stage] = tuple(
            item
            for item in _ORDER[stage]
            if item == FIXTURE
            or (item.kind in present if isinstance(item, Step) else not req.keys().isdisjoint(item.keys))
        )
    return got


def _fixed(c: dict) -> bool:
    """Whether `c` is a fixture (a trap, a turret)."""
    return bool(c.get("fixed"))


def fixture_problem(a: dict, target: dict) -> str | None:
    """What a fixed defender refuses: being moved (a drag, a throw), grappled (clinched, pinned, held) or compelled."""
    kinds = {STEPS[s["step"]].against_fixed for _, s in query.all_steps(a)}
    if "moved" in kinds:
        return f"{target['name']} can't be moved"
    pins = any(c.cond == "pinned" for slot in query.HIT_LISTS for c in query.conditions(a, slot))
    if "grappled" in kinds or a.get("requires", {}).get("target_pinned_by_self") or pins:
        return f"{target['name']} can't be grappled"
    if "compelled" in kinds:
        return f"{target['name']} can't be compelled"
    return None


BIGGER = ("throw", "move", "pin", "hold")  # what a defender bigger than the actor refuses, in the order said


def bigger_problem(a: dict, actor: dict, target: dict) -> str | None:
    """What a defender bigger than the actor refuses: being thrown, moved (a push, a drag), pinned or held.

    The engine's floor beside fixture_problem(): "cyclops is too big to throw", whatever the action's requirements
    say; nothing against a defender of the actor's size or smaller, and a clinch is always allowed.
    """
    if target is actor or _rank(target) <= _rank(actor):
        return None
    kinds = {STEPS[s["step"]].against_bigger for _, s in query.all_steps(a)}
    if any(c.cond == "pinned" for slot in query.HIT_LISTS for c in query.conditions(a, slot)):
        kinds.add("pin")
    verb = next((v for v in BIGGER if v in kinds), None)
    return f"{target['name']} is too big to {verb}" if verb else None


def _rank(c: dict) -> int:
    """The place of a fighter's size on the scale (resolve.size_rank(); vocab, since the rules import this package)."""
    got = c.get("size")
    return SIZES.index(got) if got in SIZES else SIZES.index("medium")


# What balance.scenario() asks to be arranged, phase by phase, in this order: the sheets (stats, types, tags), where
# the pair stands (range, a step in first), the features beside them, their conditions, what they hold and the scene's
# tags, and the rest of the scene (a bystander, an object, a chosen target).
ARRANGE: dict[str, tuple] = {
    "sheets": (MinStat, SelfType, SelfTags, TargetTags, TargetType, SelfSize, TargetSize, TargetVsSelf),
    "range": (NotInReach, Clinched, TargetPinnedBySelf, CloseIn),
    "near": (SelfNear, TargetNear),
    "conditions": (SelfHas, TargetHas, TargetHasAny, TargetPinnedBySelf, Mend),
    "hands": (EnvTag, HoldingTag, NotHolding, TargetHolding, PackTag, PackNotEmpty, Stow, PutIn),
    "scene": (TargetPinsSomeone, BreakHolds, PickUp, Compel, UseHeld, Draw, Wear, TakeOff, Unlock, Loot),
}


def arrange(a: dict, sc: dict, phase: str) -> None:
    """Let every predicate and step of this action that has something to set up do it, for this phase of `sc`."""
    sc["phase"] = phase
    req = a.get("requires") or {}
    for cls in ARRANGE[phase]:
        if issubclass(cls, Step):
            for p in query.steps(a, cls.kind):
                STEPS[cls.kind].arrange(p, sc)
        elif not req.keys().isdisjoint(cls.keys):
            next(p for p in PREDICATES if type(p) is cls).arrange(req, sc)


def _below_tier(p: dict, name: str, margin: int | None) -> bool:
    """Whether the roll's margin is under the step's `min_margin` (a tier of an on_hit or on_crit step)."""
    return name in query.HIT_LISTS and margin is not None and margin < p.get("min_margin", 0)


def run(ctx: StepCtx, lo: float, hi: float) -> None:
    """Play the steps whose slot is in [lo, hi): of the lists that apply to this outcome, slot by slot.

    The lists that apply: `before` and `always`, `on_hit` on a hit (and `on_crit` on a crit), `on_miss` on a miss. A
    step whose `min_margin` the roll's margin didn't reach is skipped. Within a slot the steps keep their list order
    (`on_hit` before `on_crit`).
    """
    for step, p in _plays(ctx, lo, hi):
        step.apply(p, ctx)


def _plays(ctx: StepCtx, lo: float, hi: float) -> list[tuple[Step, dict]]:
    """The (step, params) that play in slots [lo, hi) of this outcome, in the order they play."""
    names = ["before", "always"]
    names += ["on_hit"] if ctx.hit else ["on_miss"]
    names += ["on_crit"] if ctx.crit else []
    items = []
    a = ctx.a
    for name in names:
        for p in a.get(name) or ():
            step = STEPS[p["step"]]
            slot = step.slot(p, name)
            if lo <= slot < hi and not _below_tier(p, name, ctx.margin):
                items.append((slot, len(items), step, p))
    return [(step, p) for _, _, step, p in sorted(items, key=lambda t: t[:2])]


def expect(ctx: StepCtx) -> list[Expect]:
    """What the action would do in the outcome class `ctx` describes (hit, crit, margin, charged).

    Each step's expectation, in the order they play. Draws no dice and changes nothing.
    """
    return [e for step, p in _plays(ctx, 0, 100) for e in step.expected(p, ctx)]


# the steps an action of several hits refuses: they change who holds what or where the actor is, which a second
# blow would contradict (multi-hit-actions)
MULTI_HIT_REFUSED = frozenset(
    {
        "clinch", "unclinch", "slip_away", "throw", "drag", "submission", "break_holds", "compel", "disarm", "flee",
        "close_in", "dash", "disengage", "pick_up", "use_held", "catch_breath", "throw_held", "break_held",
    }
)  # fmt: skip


def action_problem(a: dict) -> str | None:
    """Why the action's steps don't make a valid action, or None (the schema's whole-action rules).

    Each message names the list, the index and the step: "on_hit[2] catch_breath: only on a self action".
    """
    kinds: dict[str, int] = {}
    for name in LIST_ORDER:
        for i, p in enumerate(a.get(name) or ()):
            kind = p["step"]
            step = STEPS[kind]
            kinds[kind] = kinds.get(kind, 0) + 1
            where = f"{name}[{i}] {kind}"
            if why := _place_problem(step, p, a, name):
                return f"{where}: {why}"
            if a.get("hits") and kind in MULTI_HIT_REFUSED:
                return f"{where}: an action of several hits can't {kind.replace('_', ' ')}"
            if why := step.validate(p, a):
                return f"{where}: {why}"
    for kind, n in kinds.items():
        if n > 1 and STEPS[kind].once:
            return f"{kind} appears twice"
        for other in STEPS[kind].conflicts:
            if other in kinds:
                return f"{kind} and {other} can't be combined"
    return None


def _target_problem(step: Step, target: str) -> str:
    """Why this step can't go on an action of `target` (one its `targets` doesn't name)."""
    if step.targets == ("area",):
        return "only in an area action"
    if target == "area":
        return "can't be in an area action (it needs one defender)"
    return "only on a self action" if step.targets == ("self",) else "only on an opponent action"


def _place_problem(step: Step, p: dict, a: dict, name: str) -> str | None:
    """Whether this step may go in this list of this action."""
    if name not in step.lists:
        return f"can't go in {name}"
    if a["target"] not in step.targets:
        return _target_problem(step, a["target"])
    if p.get("min_margin") and name not in query.HIT_LISTS:
        return f"min_margin has no effect in {name} (nothing is rolled there)"
    if name == "on_miss" and p.get("on", "target") != "self":
        return "can only be for the actor (on: self) in on_miss"
    return None


def needs(req: dict) -> list[str]:
    """An action's `requires` in words, key by key in the order written: ['TEC 5+', 'defender: prone']."""
    out: list[str] = []
    for key, v in req.items():
        pred = BY_KEY.get(key)
        out += pred.describe({key: v}) if pred else [f"{key} {json.dumps(v)}"]
    return out


def describe(a: dict, actor: dict | None = None, target: dict | None = None) -> list[str]:
    """What the steps of an action do, in words, in the order they play (the details pane, the manual)."""
    out: list[str] = []
    for name in query.LISTS:
        for p in a.get(name) or ():
            out += STEPS[p["step"]].describe(p, View(actor, target, a, name))
    return out
