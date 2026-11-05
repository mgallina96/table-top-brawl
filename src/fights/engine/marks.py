"""Ground marks: the blood and scorch a fight leaves on the floor, display only (map-effects).

`stain(before, after, outcome, command)` turns one turn's events into the marks it leaves, added to `after.marks`.
The session calls it after every `act` and `upkeep`, on the play path and in its replay table alike, so a replayed,
undone or forked fight has the same marks. The rules never read them.

A mark is a record `{"at": cell, "kind": k, "seed": n}`, plus `"dir": (dx, dy)` for a `drip` or a `spray` and
`"origin": cell` for an area's `scorch`. In a state the cells are the engine's (tuples, `R.to_cell()`); in
`fight.state` they are as files write them (`record()`, `from_record()`). The list is in the order the marks were made,
the newest last.
"""

from __future__ import annotations

import zlib
from typing import TYPE_CHECKING

from fights.engine import events as EV
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from fights.engine.state import Command, FightState

KINDS = ("drip", "blood", "spray", "pool", "scorch", "singe")
MARKS_MAX = 400  # the most records a state keeps: past it, the oldest go
HEAVY_SHARE = 4  # a hit that takes a quarter of the target's HP or more sprays: amount * HEAVY_SHARE >= max_hp
FIRE = "burning"
DIRECTED = ("drip", "spray")  # the kinds that carry a `dir`
_STEP_KEYS = ("cond", "condition", "conditions", "inflicts")  # where an action's steps name a condition they give


def seed_of(no: int, cell: Sequence[int], kind: str) -> int:
    """A mark's seed: zlib.crc32 of "{no}:{x}:{y}:{kind}" (stable for a log, different from one turn to the next)."""
    return zlib.crc32(f"{no}:{cell[0]}:{cell[1]}:{kind}".encode())


def _sign(n: int) -> int:
    return (n > 0) - (n < 0)


def _direction(frm: Sequence[int] | None, to: Sequence[int] | None) -> tuple[int, int]:
    """The 8-way direction from `frm` to `to` ((0, 0) when either is unknown or they are the same cell)."""
    if frm is None or to is None:
        return (0, 0)
    return (_sign(to[0] - frm[0]), _sign(to[1] - frm[1]))


def _status(state: FightState, fid: str | None) -> Mapping:
    return state.fighters.get(fid) or {} if fid is not None else {}


def _cell(status: Mapping) -> tuple | None:
    p = status.get("position")
    return (p[0], p[1]) if p else None


def _where(before: FightState, after: FightState, fid: str) -> tuple | None:
    """`fid`'s cell after the turn, else before it, else where they fell."""
    for s in (_status(after, fid), _status(before, fid)):
        if (c := _cell(s)) is not None:
            return c
    died = _status(after, fid).get("died_at")
    return (died[0], died[1]) if died else None


def _bleeding(status: Mapping) -> bool:
    return bool((status.get("conditions") or {}).get("bleeding"))


def _burning(status: Mapping) -> bool:
    return FIRE in (status.get("conditions") or {})


def _names_fire(node: object) -> bool:
    """Whether an action's steps (any nesting) give `burning`: a step's `cond`, `condition`, `conditions`."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _STEP_KEYS and (v == FIRE or (isinstance(v, list) and FIRE in v)):
                return True
            if _names_fire(v):
                return True
    elif isinstance(node, list):
        return any(_names_fire(v) for v in node)
    return False


def fiery(state: FightState, actor: str, action: object) -> bool:
    """An action is fiery: its steps give `burning`, or the object `actor` holds in `state` inflicts it."""
    held = _status(state, actor).get("holding")
    if isinstance(held, dict) and FIRE in (held.get("inflicts") or ()):
        return True
    a = action
    if isinstance(action, str):
        sheet = state.defs.sheets.get(actor)
        if sheet is None or actor not in state.fighters:
            return False
        scene = state.view([actor])
        try:
            a = R.find_action(scene.by_id[actor], action)
        except SystemExit:
            return False
    return isinstance(a, dict) and _names_fire({k: v for k, v in a.items() if k != "requires"})


class _Marks:
    """The marks being made for one turn: each kept unless its cell blocks or is off the map."""

    def __init__(self, grid: dict, no: int) -> None:
        self.grid, self.no = grid, no
        self.made: list[dict] = []

    def add(self, kind: str, cell: Sequence[int] | None, **extra: object) -> None:
        if cell is None:
            return
        cell = (int(cell[0]), int(cell[1]))
        if R.blocking(self.grid, cell):
            return
        flat = R.from_cell(cell, self.grid)
        self.made.append({"at": cell, "kind": kind, "seed": seed_of(self.no, flat, kind), **extra})


def _area_origins(outcome: EV.Outcome) -> list[EV.AreaStruck]:
    return [e for e in outcome.events if isinstance(e, EV.AreaStruck)]


def _attacker_cell(before: FightState, outcome: EV.Outcome, attacker: str | None) -> tuple | None:
    """Where the attacker struck from: the end of their move before the action, else their cell before the turn."""
    moved = next(
        (e for e in outcome.events if isinstance(e, EV.Moved) and e.who == attacker and e.phase == "before"), None
    )
    if moved is not None:
        return tuple(moved.to)
    return _cell(_status(before, attacker))


def _spray(m: _Marks, before: FightState, after: FightState, outcome: EV.Outcome, target: str) -> None:
    """A spray behind `target`, away from the attacker (an area's origin): on their own cell when that one blocks."""
    at = _cell(_status(before, target)) or _where(before, after, target)
    if at is None:
        return
    areas = [a for a in _area_origins(outcome) if target in a.caught]
    frm = tuple(areas[0].origin) if areas else _attacker_cell(before, outcome, outcome.actor)
    d = _direction(frm, at)
    behind = (at[0] + d[0], at[1] + d[1])
    m.add("spray", at if R.blocking(m.grid, behind) else behind, dir=d)


def _walked(m: _Marks, before: FightState, e: EV.Moved) -> None:
    s = _status(before, e.who)
    kinds = [k for k, on in (("drip", _bleeding(s)), ("singe", _burning(s))) if on]
    prev = tuple(e.frm)
    for cell in e.path:
        cell = tuple(cell)
        for k in kinds:
            if k == "drip":
                m.add(k, cell, dir=_direction(prev, cell))
            else:
                m.add(k, cell)
        prev = cell


def _event_marks(
    m: _Marks, before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None, e: EV.Event
) -> None:
    """The marks one event leaves."""
    if isinstance(e, EV.Moved):
        _walked(m, before, e)
    elif isinstance(e, EV.Damaged):
        if e.cause == "bleeding":
            m.add("blood", _where(before, after, e.who))
        elif e.cause == FIRE:
            m.add("singe", _where(before, after, e.who))
        elif e.cause == "hit" and e.amount * HEAVY_SHARE >= e.max_hp > 0:
            _spray(m, before, after, outcome, e.who)
    elif isinstance(e, EV.Attacked) and e.result == "crit":
        _spray(m, before, after, outcome, e.target)
    elif isinstance(e, EV.Died):
        died = _status(after, e.who).get("died_at")
        m.add("pool", died if died else _where(before, after, e.who))
    elif isinstance(e, EV.AreaStruck):
        if command is not None and fiery(before, e.actor, command.action):
            origin = tuple(e.origin)
            for cell in e.cells:
                m.add("scorch", cell, origin=origin)
    elif isinstance(e, EV.ObjectThrown):
        held = _status(before, e.by).get("holding")
        burns = isinstance(held, dict) and FIRE in (held.get("inflicts") or ())
        if burns and e.to is not None and not _area_origins(outcome):  # an area's own burst has its scorch
            m.add("scorch", e.to)
    elif isinstance(e, EV.ConditionApplied) and e.condition == FIRE:
        m.add("singe", _where(before, after, e.who))
    elif isinstance(e, EV.TerrainEffect) and FIRE in e.conditions and e.at is not None:
        m.add("singe", e.at)


def merged(marks: Iterable[dict], new: Iterable[dict]) -> tuple[dict, ...]:
    """`marks` with `new` added in order: one of the same kind on a cell is replaced (the new one last), then the cap."""
    out = list(marks)
    for mark in new:
        out = [o for o in out if not (o["at"] == mark["at"] and o["kind"] == mark["kind"])]
        out.append(mark)
    return tuple(out[-MARKS_MAX:])


def stain(before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None = None) -> tuple:
    """`after.marks` with the marks the turn `before` -> `after` left, in the order of the outcome's events.

    `command` is the turn's (None for an upkeep): an area action's scorch needs its action.
    """
    no = after.turns.no if after.turns is not None else 0
    m = _Marks(after.defs.grid, no)
    for e in outcome.events:
        _event_marks(m, before, after, outcome, command, e)
    if not m.made:
        return after.marks
    return merged(after.marks, m.made)


def record(marks: Iterable[dict], grid: dict) -> list[dict]:
    """The marks as `fight.state` keeps them: cells as files write them (R.from_cell()), lists for the directions."""
    out = []
    for mark in marks:
        rec = dict(mark)
        rec["at"] = R.from_cell(mark["at"], grid)
        if "origin" in mark:
            rec["origin"] = R.from_cell(mark["origin"], grid)
        if "dir" in mark:
            rec["dir"] = list(mark["dir"])
        out.append(rec)
    return out


def from_record(recs: object, grid: dict) -> tuple[dict, ...]:
    """The marks a `fight.state` record keeps (`record()` read back); anything but a list reads as none."""
    if not isinstance(recs, list):
        return ()
    out = []
    for rec in recs:
        if not isinstance(rec, dict) or "at" not in rec or rec.get("kind") not in KINDS:
            continue
        mark = dict(rec)
        mark["at"] = R.to_cell(rec["at"], grid)
        if "origin" in rec:
            mark["origin"] = R.to_cell(rec["origin"], grid)
        if "dir" in rec:
            mark["dir"] = tuple(rec["dir"])
        out.append(mark)
    return tuple(out)
