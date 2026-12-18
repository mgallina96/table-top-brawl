"""Typed events: what a turn did, one frozen value per fact, and the `Outcome` that carries them.

The rules (resolve.py) emit an event at the line that makes a fact happen; narration.py says them (the summary, the
beat, the legacy flags and the record the command line prints) and the other readers (the fight screen's log and
animation, the AI, the rating, the balance figures, the tests) read them by type. Fighters are referenced by id (the
sheet's id, `v2-fighter-ids`); `Outcome.names` says who each id was at resolve time.

A module of the engine: no rules, no prose. A new kind of fact is a new `Event` subclass here plus its
`Tell` in narration.py (`tests/test_events.py` fails for one without).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, TypeVar

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

FighterId = str  # the sheet's id (v2-fighter-ids)
Cell = tuple[int, ...]  # (x, y), or (x, y, z) on a map with levels

E = TypeVar("E", bound="Event")

_FROM = "frm"  # a field named for a keyword: written as "from" in the JSON, as the record always did


@dataclass(frozen=True, slots=True, kw_only=True)
class RollTotal:
    """A d10 total and its parts: `(label, value)` pairs, the die first, whose values sum to `total`."""

    total: int
    parts: tuple[tuple[str, int], ...]

    @classmethod
    def of(cls, roll: object) -> RollTotal:
        """The value of a `Roll` (its `total` and `parts`)."""
        return cls(total=roll.total, parts=tuple((label, value) for label, value in roll.parts))

    def to_json(self) -> dict:
        """`{"total": 12, "parts": [["d10", 7], ["STR", 5]]}`."""
        return {"total": self.total, "parts": [list(p) for p in self.parts]}

    @classmethod
    def from_json(cls, d: dict) -> RollTotal:
        """The value `to_json()` wrote."""
        return cls(total=d["total"], parts=tuple((label, value) for label, value in d["parts"]))


def _json(value: object) -> object:
    """A field's value as JSON data: tuples as lists, roll totals and nested values as dicts."""
    if isinstance(value, RollTotal):
        return value.to_json()
    if isinstance(value, (tuple, list)):
        return [_json(v) for v in value]
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    return value


def _tuples(value: object) -> object:
    """Lists as tuples, at any depth (a tuple field read back from JSON)."""
    if isinstance(value, list):
        return tuple(_tuples(v) for v in value)
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One fact of a turn. Subclasses are frozen dataclasses; a field of type `FighterId` holds a fighter's id."""

    REGISTRY: ClassVar[dict[str, type[Event]]] = {}

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Register the subclass by name (event_from_json())."""
        super().__init_subclass__(**kwargs)
        Event.REGISTRY[cls.__name__] = cls

    def to_json(self) -> dict:
        """`{"type": "Down", "who": "..."}`: every field, tuples as lists, `frm` written as `from`."""
        out: dict = {"type": type(self).__name__}
        for f in dataclasses.fields(self):
            out["from" if f.name == _FROM else f.name] = _json(getattr(self, f.name))
        return out

    def ids(self) -> list[FighterId]:
        """Every fighter id this event names (its `FighterId` fields, and the members of tuples of them)."""
        found: list[str] = []
        for f in dataclasses.fields(self):
            if "FighterId" not in str(f.type):
                continue
            value = getattr(self, f.name)
            if isinstance(value, str):
                found.append(value)
            elif isinstance(value, tuple):
                found.extend(v for v in value if isinstance(v, str))
        return found


def event_from_json(d: dict) -> Event:
    """The event `Event.to_json()` wrote (ValueError for an unknown `type`)."""
    cls = Event.REGISTRY.get(d.get("type", ""))
    if cls is None:
        msg = f"unknown event type {d.get('type')!r}"
        raise ValueError(msg)
    kwargs = {}
    for f in dataclasses.fields(cls):
        key = "from" if f.name == _FROM else f.name
        if key not in d:
            continue
        value = d[key]
        kind = str(f.type)
        if kind.startswith("RollTotal") and value is not None:
            value = RollTotal.from_json(value)
        elif kind.startswith("tuple") or "Cell" in kind:
            value = _tuples(value)
        kwargs[f.name] = value
    return cls(**kwargs)


# --------------------------------------------------------------------------- the events

# The turn's moves and what stopped them


@dataclass(frozen=True, slots=True, kw_only=True)
class Skipped(Event):
    """A turn with no action: `why` (is down, is out cold, can't bring themselves to ..., does nothing)."""

    who: FighterId
    why: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Moved(Event):
    """The actor's move, `phase` "before" or "after" the action: where from and to, and how it reads.

    `how` is exit, charge, flank, cut_off, close, circle, object, climb, back_off, over, stairs or drag; `place` the
    end cell in words (place_of()); `toward` / `away` / `ally` / `dragging` fighters; `feature`, `object`, `up` and
    `level` what the `how` names. `path` is the cells walked, the start left out.
    """

    who: FighterId
    phase: str
    frm: Cell
    to: Cell
    path: tuple[Cell, ...] = ()
    how: str | None = None
    place: dict | None = None
    toward: FighterId | None = None
    away: FighterId | None = None
    feature: str | None = None
    ally: FighterId | None = None
    object: str | None = None
    dragging: FighterId | None = None
    up: bool | None = None
    level: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Interrupted(Event):
    """A cell on the way left `who` unable to go on: where, which feature, what it did, in which part of the turn."""

    who: FighterId
    at: Cell
    feature: str
    text: str
    during: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ThenBlocked(Event):
    """The move after the action could not be made."""

    who: FighterId
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Charged(Event):
    """A straight run of two cells or more ended next to the defender."""

    who: FighterId
    target: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class NowhereToGo(Event):
    """A slip-away with no cell to slip to."""

    who: FighterId


# The roll


@dataclass(frozen=True, slots=True, kw_only=True)
class Attacked(Event):
    """The attack against the defence, with what counted in them (only a rolled action has one)."""

    actor: FighterId
    target: FighterId
    attack: RollTotal
    defense: RollTotal
    margin: int
    result: str
    flanked_by: FighterId | None = None
    high_ground: str | None = None
    high_ground_level: str | None = None
    on_stairs: str | None = None
    dark: bool = False
    range_mod: int | None = None
    escape_penalty: int | None = None
    cover: dict | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AreaStruck(Event):
    """An area action came down: its shape, where it came from, its cells and whom it caught, in catch order.

    Emitted after the attack die and before each one caught's `Attacked`. An area aimed at a cell (a burst): `aim`
    where it was aimed, `landed` where it came down (the aim when its precision check was met) and `precision` the
    check ({roll, need, ok, parts}); any other shape: all three None.
    """

    actor: FighterId
    shape: str
    origin: Cell
    cells: tuple[Cell, ...]
    caught: tuple[FighterId, ...]
    aim: Cell | None = None
    landed: Cell | None = None
    precision: dict | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HitBegins(Event):
    """One hit of an action of several hits begins: the events up to the next one (or the end) are this hit's.

    `hit` counts from 1 to `of`; `target` is whom it goes to (None for an area's shell, which falls on `aim`).
    """

    actor: FighterId
    target: FighterId | None
    aim: Cell | None
    hit: int
    of: int


@dataclass(frozen=True, slots=True, kw_only=True)
class HitLost(Event):
    """A hit after the first found nobody to strike, and rolled nothing.

    `reason`: `dead`, `fled` or `out_of_reach` (its target, pushed away by an earlier hit, say), or `nobody` (a shell
    whose area caught no one; `target` None).
    """

    actor: FighterId
    target: FighterId | None
    hit: int
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class StanceAbsorbed(Event):
    """The defender's stance (guarding, bracing) took part of the blow, and is spent."""

    who: FighterId
    stance: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Contested(Event):
    """One contest of a self action against someone holding the actor down (scramble up)."""

    actor: FighterId
    vs: FighterId
    attack: RollTotal
    defense: RollTotal
    margin: int


@dataclass(frozen=True, slots=True, kw_only=True)
class KeptDown(Event):
    """`who` stays down: every opponent of `by` that beat their contest."""

    who: FighterId
    by: tuple[FighterId, ...]


# Objects


@dataclass(frozen=True, slots=True, kw_only=True)
class Flew(Event):
    """What `by` let fly, over these cells (a throw or a shot)."""

    by: FighterId
    cells: tuple[Cell, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ObjectThrown(Event):
    """`by` threw the object they held, to the cell `to` (hit or miss)."""

    by: FighterId
    item: str
    to: Cell | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ObjectBroke(Event):
    """The object `by` hit with broke."""

    by: FighterId
    item: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Disarmed(Event):
    """`who` was disarmed of `item` by `by`."""

    who: FighterId
    by: FighterId
    item: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemUsed(Event):
    """`by` used the consumable `item` on `on` (themselves or someone else), `left` uses remaining (0: it is gone).

    `stamina` is the stamina it gave (negative: took), as it changed.
    """

    by: FighterId
    on: FighterId
    item: str
    left: int
    stamina: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemDrawn(Event):
    """`who` took `item` out of their pack into the hand, putting `stowed` away in the same step (None: hands empty)."""

    who: FighterId
    item: str
    stowed: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemStowed(Event):
    """`who` put `item` into their pack, from the hand or (a stash) from the ground: `source` "hand" or "ground".

    `count` is how many of a stack went in (the rest of it stayed where it was), `money` whether it is money.
    """

    who: FighterId
    item: str
    source: str = "hand"
    count: int = 1
    money: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PickedUp(Event):
    """`who` picked `item` up from the ground into the hand.

    `count` is how many of a stack (all of it), `money` whether it is money.
    """

    who: FighterId
    item: str
    count: int = 1
    money: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Unlocked(Event):
    """`who` got the lock of `container` open (a lock_check met): it stays open for good."""

    who: FighterId
    container: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LockHeld(Event):
    """The lock of `container` held against `who` (a lock_check missed): they can't open that lock."""

    who: FighterId
    container: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Looted(Event):
    """`who` took `item` from `container` into their pack: `count` of a stack, `money` whether it is money."""

    who: FighterId
    container: str
    item: str
    count: int = 1
    money: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PutIn(Event):
    """`who` put `item`, what they held, into `container`: `count` of a stack, `money` whether it is money."""

    who: FighterId
    container: str
    item: str
    count: int = 1
    money: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PackDropped(Event):
    """`who` died and everything in their pack, then what they wore, `items` by name, fell on their cell."""

    who: FighterId
    items: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemWorn(Event):
    """`who` put on `item`, a piece of equipment from their pack."""

    who: FighterId
    item: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemTakenOff(Event):
    """`who` took off `item`, a worn piece, into their pack."""

    who: FighterId
    item: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DamageResisted(Event):
    """`who` was spared `prevented` of a hit's `damage_type`: an immunity or a halving, a worn `item`'s if not None."""

    who: FighterId
    damage_type: str
    prevented: int
    immune: bool
    item: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Resisted(Event):
    """`condition` was kept off `who`: an immunity (`item` the worn piece, None for their own), or a check passed.

    `check` is "gear_check" when `item`'s resist check was met.
    """

    who: FighterId
    condition: str
    item: str | None = None
    check: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Dropped(Event):
    """`who` dropped `item` (down, out cold, prone, dead)."""

    who: FighterId
    item: str


# Hit points and conditions


KILL = "kill"  # the `cause` of a Damaged that is a `kill` step's: no hit, no type, no wound


@dataclass(frozen=True, slots=True, kw_only=True)
class Damaged(Event):
    """`who` lost `amount` HP, from a `cause` (hit, bleeding, burning, poisoned, hold, terrain, fall, use, kill).

    `max_hp` sets how it reads; `parts` is what each damage type came to, in the order dealt (none: an untyped
    cost, or a `kill` step's death, which leaves no wound).
    """

    who: FighterId
    amount: int
    cause: str
    max_hp: int
    parts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Cushioned(Event):
    """Soft ground (`feature`) took the sting out of the blow for `who`."""

    who: FighterId
    feature: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Healed(Event):
    """`who` recovered `amount` HP."""

    who: FighterId
    amount: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Mended(Event):
    """`by` tended `who`'s wounds: `wounds` knockdowns taken off, `left` still carried (0: no longer wounded)."""

    by: FighterId
    who: FighterId
    wounds: int
    left: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BackUp(Event):
    """`who` was healed over 0 HP: up again, weakened."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class CaughtBreath(Event):
    """`who` gained `stamina`; `exposed` when someone was near enough to drop their guard for it."""

    who: FighterId
    stamina: int
    exposed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ConditionApplied(Event):
    """`who` got `condition` for `turns` (None: until removed) from the action, a cell, a hold or waking up.

    The cause "spread" is a clinch partner catching fire from `by`, the burning fighter.
    """

    who: FighterId
    condition: str
    turns: int | None = None
    cause: str = "action"
    by: FighterId | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ConditionRemoved(Event):
    """`who` lost `condition` (cause "cancel": `wet` and `burning` undo each other)."""

    who: FighterId
    condition: str
    cause: str = "action"


@dataclass(frozen=True, slots=True, kw_only=True)
class Knockdown(Event):
    """The hit put `who` on the ground (prone)."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class Down(Event):
    """`who` went down (0 HP or less)."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class Died(Event):
    """`who` is dead."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class PassedOut(Event):
    """`who` is out cold for `turns` of their turns."""

    who: FighterId
    turns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TraitFired(Event):
    """`who`'s trait `trait` reacted to `subject` (traits): `on` is "died" or "down", `condition` what it gave them.

    `text`: the trait's own words for the narrator (None: the condition's). Its `ConditionApplied` (cause "trait")
    follows it.
    """

    who: FighterId
    trait: str
    subject: FighterId
    on: str
    condition: str
    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Split(Event):
    """`who` went down or died and splits (creature-split): `pieces`, one template id per piece, in placement order.

    `names`: each piece's template display name (the narrator's words for them); `text`: the split's own words (None:
    the plain line). The rules only say it; the host that plays the turn takes `who` out and brings the pieces in.
    """

    who: FighterId
    pieces: tuple[str, ...]
    names: tuple[str, ...] = ()
    text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LastAct(Event):
    """`who` died and its death action `action` fires by itself (death-actions): the area's own events follow.

    `name`: the action's display name (the narrator's words for it). Everything up to the next `LastAct`, `TraitFired`
    or `Split` is that action's doing (last_act_spans()).
    """

    who: FighterId
    action: str
    name: str | None = None


AFTER_DEATHS: tuple[type[Event], ...] = (LastAct, TraitFired, Split)  # what ends a death action's events


def last_act_spans(events: Sequence[Event]) -> list[tuple[int, int]]:
    """The (start, end) index range of each death action's events in `events` ([] for a turn without one).

    Each runs from its `LastAct` up to the next `LastAct`, `TraitFired` or `Split` (the passes that follow), else the
    end.
    """
    out = []
    for i, e in enumerate(events):
        if isinstance(e, LastAct):
            end = next((j for j in range(i + 1, len(events)) if isinstance(events[j], AFTER_DEATHS)), len(events))
            out.append((i, end))
    return out


def without_last_acts(events: Sequence[Event]) -> tuple[Event, ...]:
    """`events` without the death actions' own (last_act_spans()): what the turn's actor did and what followed."""
    spans = last_act_spans(events)
    if not spans:
        return tuple(events)
    return tuple(e for i, e in enumerate(events) if not any(a <= i < b for a, b in spans))


@dataclass(frozen=True, slots=True, kw_only=True)
class WokeUp(Event):
    """`who` came to, groggy."""

    who: FighterId


# Nerve, holds and compulsion


@dataclass(frozen=True, slots=True, kw_only=True)
class Checked(Event):
    """A check of `who`.

    `check` is nerve, pass_out, yield, resist, steady, spread, use_check, gear_check or lock_check.
    """

    who: FighterId
    check: str
    roll: RollTotal
    needed: int
    passed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class WantsToYield(Event):
    """`who` lost their nerve and wants out."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmissionProgress(Event):
    """One more step of a submission by `by` on `who`."""

    who: FighterId
    by: FighterId
    progress: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Locked(Event):
    """`who` is locked in the `hold` of `by`."""

    who: FighterId
    by: FighterId
    hold: str


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldSqueezed(Event):
    """At the end of `who`'s turn the `hold` they are locked in takes its toll."""

    who: FighterId
    by: FighterId | None
    hold: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Released(Event):
    """`who` was held by `by` and is pulled free."""

    who: FighterId
    by: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class Compelled(Event):
    """`who` must use `what` (against `target`) for `turns` of their turns, as `by` made them."""

    who: FighterId
    by: FighterId | None
    what: str
    target: FighterId | None
    turns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ShookOff(Event):
    """`who` shook off a compulsion: a `resist` check passed, or `damage` snapped them out of it."""

    who: FighterId
    cause: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Steadied(Event):
    """`who` calmed down (a passed `resist` check, or the `timer` ran out) and stays in the fight."""

    who: FighterId
    cause: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CompulsionEnded(Event):
    """`who`'s compulsion ran out."""

    who: FighterId


@dataclass(frozen=True, slots=True, kw_only=True)
class Fled(Event):
    """`who` got away and left the fight, by `path` (the cells to the exit)."""

    who: FighterId
    path: tuple[Cell, ...] = ()


# Where people were put


@dataclass(frozen=True, slots=True, kw_only=True)
class Pushed(Event):
    """`who` was pushed `cells` cells by `by` (`blocked` cells of the push short), against the feature `against`."""

    who: FighterId
    by: FighterId
    cells: int
    blocked: int = 0
    frm: Cell | None = None
    to: Cell | None = None
    against: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Slid(Event):
    """`who` skidded on across these cells of sliding ground (`on`)."""

    who: FighterId
    cells: tuple[Cell, ...]
    on: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Landed(Event):
    """`who` was thrown from `frm` and landed on `to` (`place` in words)."""

    who: FighterId
    frm: Cell
    to: Cell
    place: dict


@dataclass(frozen=True, slots=True, kw_only=True)
class Dragged(Event):
    """`by` dragged `who` along; the dragger ended on `to` (`place` in words)."""

    who: FighterId
    by: FighterId
    to: Cell
    place: dict


@dataclass(frozen=True, slots=True, kw_only=True)
class Fell(Event):
    """`who` went over open air from `frm` and landed on `to`, `levels` down, taking `damage` (the AGI `check`)."""

    who: FighterId
    frm: Cell
    to: Cell
    levels: int
    damage: int
    prone: bool
    check: dict
    edge: str
    level: str
    place: dict
    onto: str | None = None
    cushioned: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Jump(Event):
    """`actor` jumped from `origin` at `aim` (`length` cells) and came down on `landed`.

    `short` the cells they came down short of the aim (0: the distance check met), `scattered` whether a missed
    precision check put them beside where they would have landed, `fell` whether they came down in open air (a `Fell`
    follows); `distance` and `precision` the two AGI checks ({roll, need, ok, parts}). `drop`: aimed at open air, a
    jump down with no checks (both None).
    """

    actor: FighterId
    origin: Cell
    aim: Cell
    landed: Cell
    length: int
    short: int
    scattered: bool
    fell: bool
    distance: dict | None
    precision: dict | None
    drop: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class TerrainEffect(Event):
    """A cell effect on `who`: what it did (`conditions`, `damage`), its `check`, when and in which part of the turn.

    A push: `push` its direction, `pushed` the cells covered, `push_blocked` the cells a wall or a fighter kept them
    from, `fell` whether it ended in open air (a `Fell` follows).
    """

    who: FighterId
    feature: str
    at: Cell | None
    when: str
    during: str | None
    check: dict | None
    conditions: tuple[str, ...]
    damage: int
    severity: str | None = None
    text: str | None = None
    sprung: bool = False
    avoid_text: str | None = None
    cushioned: bool = False
    push: str | None = None
    pushed: int = 0
    push_blocked: int = 0
    fell: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class SpillLaid(Event):
    """A `spill` step coated the floor (spills): `kind` on `cells` by `by`, for `turns` of their turns."""

    by: FighterId
    kind: str
    cells: tuple[Cell, ...]
    turns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SpillDried(Event):
    """Spills dried at the end of a turn (spills): the `cells` of `kind` that `by` laid, gone together."""

    by: FighterId
    kind: str
    cells: tuple[Cell, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Note(Event):
    """A line for whoever runs the fight, not the story: a `warning` or the reason a `forced` action was allowed.

    `text` is the whole line (it starts with the kind: "forced: wrong range"); it is also the flag.
    """

    kind: str
    text: str


# --------------------------------------------------------------------------- the turn's log and its outcome


class Events(list):
    """The events of the turn being resolved, in the order they happened (what the rules `emit` into).

    Also the turn's scratch: `result` (the action's result so far) and `scratch`, values the rules pass on inside the
    turn that are not facts (the cells walked, where the move after the action started).
    """

    def __init__(self, iterable: Iterable[Event] = ()) -> None:
        """An empty log (or one of these events)."""
        super().__init__(iterable)
        self.result: str | None = "auto"
        self.scratch: dict = {}

    def emit(self, event: Event) -> None:
        """Add an event."""
        self.append(event)

    def of(self, kind: type[E], **match: Any) -> list[E]:  # noqa: ANN401  any field value
        """The events of this type whose fields equal `match`."""
        return [e for e in self if isinstance(e, kind) and all(getattr(e, k) == v for k, v in match.items())]

    def has(self, kind: type[Event], **match: Any) -> bool:  # noqa: ANN401  any field value
        """Whether an event of this type with these fields happened."""
        return any(isinstance(e, kind) and all(getattr(e, k) == v for k, v in match.items()) for e in self)

    def first(self, kind: type[E], **match: Any) -> E | None:  # noqa: ANN401  any field value
        """The first event of this type with these fields, or None."""
        return next(iter(self.of(kind, **match)), None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """A turn's outcome: the header (the command and its result), the events in order, the states, who is who.

    `action` None is a skipped turn (`result` None). The header is not a fact that happened, so it is fields; the
    two states are the actor's and the defender's at the end (`band()`), which the summary's "looks badly hurt" and
    "they are locked together" read. `names` maps every id the outcome mentions to its display name at resolve time.
    `cleanup` is the notes of the clean-up after the turn (id of who changed, note).
    """

    actor: FighterId
    action: str | None = None
    action_name: str | None = None
    description: str | None = None
    narration: str | None = None
    narration_hit: str | None = None  # the summary's words when it lands
    narration_crit: str | None = None  # ... and on a crit (else narration_hit)
    spot: str | None = None  # where on the body the player aimed it, in words (Command.spot)
    source: str | None = None
    category: str | None = None
    aimed: bool = False
    target: FighterId | None = None
    object: str | None = None
    result: str | None = None
    events: tuple[Event, ...] = ()
    actor_state: dict | None = None
    target_state: dict | None = None
    names: dict = dataclasses.field(default_factory=dict)
    cleanup: tuple[tuple[str, str], ...] = ()

    def of(self, kind: type[E], **match: Any) -> list[E]:  # noqa: ANN401  any field value
        """The events of this type whose fields equal `match`."""
        return Events(self.events).of(kind, **match)

    def has(self, kind: type[Event], **match: Any) -> bool:  # noqa: ANN401  any field value
        """Whether an event of this type with these fields happened."""
        return Events(self.events).has(kind, **match)

    def first(self, kind: type[E], **match: Any) -> E | None:  # noqa: ANN401  any field value
        """The first event of this type with these fields, or None."""
        return Events(self.events).first(kind, **match)

    def __iter__(self) -> Iterator[Event]:
        """The events, in order."""
        return iter(self.events)

    def ids(self) -> set[FighterId]:
        """Every fighter id the outcome mentions: the header's, the events', the states' grips."""
        found = {self.actor, self.target}
        for e in self.events:
            found.update(e.ids())
        for state in (self.actor_state, self.target_state):
            if state:
                found.update(state.get("range") or {})
                found.add(state.get("pinned_by"))
        return {i for i in found if isinstance(i, str) and i}

    def to_json(self) -> dict:
        """The outcome as JSON data: the header, `events` (each `to_json()`), the states, `names`, `cleanup`."""
        out = {f.name: getattr(self, f.name) for f in dataclasses.fields(self)}
        for k in ("narration_hit", "narration_crit", "spot"):  # only when set: an outcome without them reads as before
            if out[k] is None:
                del out[k]
        out["events"] = [e.to_json() for e in self.events]
        out["names"] = dict(self.names)
        out["cleanup"] = [list(n) for n in self.cleanup]
        return out


def outcome_from_json(d: dict) -> Outcome:
    """The outcome `Outcome.to_json()` wrote."""
    fields = {f.name for f in dataclasses.fields(Outcome)}
    kwargs = {k: v for k, v in d.items() if k in fields}
    kwargs["events"] = tuple(event_from_json(e) for e in d.get("events", ()))
    kwargs["cleanup"] = tuple(tuple(n) for n in d.get("cleanup", ()))
    return Outcome(**kwargs)
