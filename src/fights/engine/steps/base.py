"""The shapes the steps share: what a step is, the context it works in, what it expects.

A step type is one class (`Step`) with its own params model (in schema.py), the lists it may go in, and the five things
the rest of the program asks of it: `check` (the legality it adds), `apply` (the change it makes, as typed events),
`describe` (its words), `expected` (what it would do) and `arrange` (what balance.scenario() must set up). A
requirement predicate (`Predicate`) is the same for one key of `requires`: `check`, `describe`, `arrange`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NamedTuple

from fights.engine import dice as D

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fights.engine.events import Event, Events


Dist = tuple[tuple[int, float], ...]  # (value, chance) pairs, by value: an exact distribution


def dice_dist(spec: str) -> Dist:
    """The exact distribution of the sum of dice like "2d6" (a bare "d6" is one die)."""
    return D.sum_dist(spec)


def shifted(dist: Dist, add: int = 0, *, floor: int | None = None, after: int = 0) -> Dist:
    """`dist` with `add` on every value, at least `floor` if given, then `after` more (merging equal values)."""
    out: dict[int, float] = {}
    for v, p in dist:
        v2 = v + add
        v2 = max(floor, v2) if floor is not None else v2
        out[v2 + after] = out.get(v2 + after, 0.0) + p
    return tuple(sorted(out.items()))


def halved(dist: Dist) -> Dist:
    """`dist` under a resistance: each value halved, rounded down, at least 1 when it was above 0."""
    out: dict[int, float] = {}
    for v, p in dist:
        v2 = max(1, v // 2) if v > 0 else v
        out[v2] = out.get(v2, 0.0) + p
    return tuple(sorted(out.items()))


def convolved(a: Dist, b: Dist) -> Dist:
    """The distribution of the sum of two independent values."""
    out: dict[int, float] = {}
    for x, p in a:
        for y, q in b:
            out[x + y] = out.get(x + y, 0.0) + p * q
    return tuple(sorted(out.items()))


def mean(dist: Dist) -> float:
    """The mean of an exact distribution."""
    return sum(v * p for v, p in dist)


class Expect(NamedTuple):
    """A fact a step would bring about: its chance, and for a number its exact distribution.

    `event` is the type of the event the step would emit, or the name of a fact the rules report without an event
    (`"range"`: the band the pair ends at, in `what`; `"stamina"`: the cost; `"picked"`: an object taken up). `p` is
    the chance within the outcome class the step plays in. `dist` the (value, chance) pairs of a number (the event
    holds the mean): damage, healing, stamina, the turns of a compulsion, the progress of a submission. `on` says who
    it happens to: `"target"` (the defender) or `"self"` (the actor). `what` names a condition, a band or an object;
    `data` carries what only that fact has (a compulsion's resist chance, a submission's last step).
    """

    event: type[Event] | str
    p: float = 1.0
    dist: Dist = ()
    on: str = "target"
    what: str = ""
    data: dict | None = None


@dataclass
class View:
    """What the words are about (`describe`): the action, and the actor and the defender when they are known."""

    actor: dict | None = None
    target: dict | None = None
    a: dict | None = None
    where: str = ""  # the list the step is in


@dataclass
class Check:
    """What a legality check looks at: the action, the actor, the defender, the scene and the command's choices."""

    a: dict
    actor: dict
    target: dict | None
    others: Sequence[dict]
    grid: dict
    env: set
    obj: dict | None = None
    sides: dict | None = None
    to: tuple[int, int] | None = None
    compel_target: dict | None = None
    aim: tuple[int, int] | None = None  # the cell an area action is aimed at
    content: int | None = None  # what a loot takes: an index into the contents of the container `obj`

    @property
    def req(self) -> dict:
        """The action's `requires`."""
        return self.a.get("requires", {})


@dataclass
class StepCtx:
    """One resolution's working state, shared by the steps it runs.

    The command's choices (`to`, `away`, `land`, `obj`, `compel_target`), the scene (`scene`, `others`), the
    outcome (`hit`, `crit`, `margin`, `charged`: a miss is neither hit nor crit; an automatic action hits with no
    margin) and what the slots pass on to each other (the rolled damage, the held object, the conditions waiting to be
    applied together, who couldn't act before the action).
    """

    actor: dict
    a: dict
    target: dict | None
    obj: dict | None
    others: Sequence[dict]
    scene: Sequence[dict]
    grid: dict
    sides: dict | None
    dice: D.Dice
    ev: Events
    trail: dict
    to: tuple[int, int] | None = None
    away: tuple[int, int] | None = None
    land: tuple[int, int] | None = None
    compel_target: dict | None = None
    aim: tuple[int, int] | None = None  # the cell an area action is aimed at
    content: int | None = None  # what a loot takes: an index into the contents of the container `obj`
    spot: str | None = None  # where the blow is aimed, in words (the command's): no rule reads it, the tears do
    sa: dict = field(default_factory=dict)  # the actor's status
    hit: bool = True
    crit: bool = False
    margin: int | None = None
    charged: bool = False
    stop: dict | None = None  # what stopped the actor's own movement
    paid: bool = False  # the cost was paid already (a dash pays it first)
    held: dict | None = None  # what the actor held when the roll was made
    dmg: list[tuple[str, int]] = field(default_factory=list)  # the damage rolled, as (type, amount): dealt later
    extra: list[tuple[str, int | None]] = field(default_factory=list)  # (condition, turns) the held object brings
    conds: dict[str, list[tuple[str, int | None]]] = field(default_factory=lambda: {"target": [], "self": []})
    while_out: list[str] = field(default_factory=list)  # who couldn't act before the action
    out_before: bool = False  # whether the defender couldn't act before the heal and the damage
    extras: dict[str, Any] = field(default_factory=dict)


class Step:
    """One effect step type: its params model, where it may go, and what it does.

    Subclasses set `kind` (the `step` key) and the class attributes, and override what they need. A step takes its
    params as the raw dict `p` (the pydantic model only validates).
    """

    kind: str = ""
    lists: tuple[str, ...] = ("on_hit", "on_crit")  # where it may go
    targets: tuple[str, ...] = ("opponent",)  # which actions may carry it
    once: bool = True  # at most one per action
    against_fixed: str | None = None  # a fixed defender refuses it: "moved" | "grappled" | "compelled" | None
    against_bigger: str | None = None  # a defender bigger than the actor refuses it: "throw" | "move" | "hold" | None
    uses: tuple[str, ...] = ()  # command fields it reads: "to", "away", "land", "object", "item", "content", ...
    carries_movement: bool = False  # splits(): the turn's movement can't be split around the action
    conflicts: tuple[str, ...] = ()  # kinds it can't share an action with
    stage: str = ""  # the legality stage its `check` runs in ("own", "range", "hold", "late"; "" = none)
    arranged: bool = True  # False: balance.scenario() needs nothing for it (say why in the class docstring)

    def uses_of(self, p: dict) -> tuple[str, ...]:  # noqa: ARG002  the choices may depend on the params
        """The command fields this step reads with these params (`uses` by default)."""
        return self.uses

    def slot(self, p: dict, where: str) -> float:  # noqa: ARG002  the slot may depend on the params and the list
        """Where it runs in a resolution (the order table of docs/dev/engine.md)."""
        return self.SLOT

    SLOT: float = 0.0

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002  the rules that need the whole action
        """Why the action can't carry this step (a message after "<list>[i] <kind>: "), or None."""
        return None

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the legality it adds
        """Why the step makes the action illegal now, with today's reason, or None."""
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Make its change on the working state, emitting events."""
        raise NotImplementedError

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  its words, for the details pane
        """Its lines for the fight screen's details, the editor and the manual."""
        return [self.kind]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  what it would do
        """The events it would emit (without drawing dice or changing the state)."""
        return []

    def arrange(self, p: dict, sc: dict) -> None:
        """Set up the scenario `sc` so the step can work (nothing by default)."""


class Predicate:
    """One requirement predicate: the `requires` keys it owns, its legality check, its words and its setup."""

    keys: tuple[str, ...] = ()
    stage: str = ""  # "actor" (where the actor stands doesn't matter), "own", "kind", "conditions", "hold"
    against_fixed: str | None = None  # a fixed defender refuses an action carrying it
    arranged: bool = True  # False: balance.scenario() needs nothing for it (say why in a comment)

    def check(self, req: dict, c: Check) -> str | None:  # noqa: ARG002  the legality it adds
        """Why the requirement isn't met (today's reason), or None."""
        return None

    def describe(self, req: dict) -> list[str]:
        """Its words for the details pane's "Needs:" ("defender: prone"), for the keys of `req` it owns."""
        from fights.engine.steps.requires import words  # noqa: PLC0415  that module imports this one

        return [bit for k in self.keys if k in req for bit in words(k, req[k])]

    def arrange(self, req: dict, sc: dict) -> None:
        """Set up the scenario `sc` so the requirement holds (nothing by default)."""
