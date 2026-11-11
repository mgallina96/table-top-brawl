"""Ground marks: the blood and scorch a fight leaves on the floor, display only (map-effects).

`stain(before, after, outcome, command)` turns one turn's events into the marks it leaves, added to `after.marks`.
The session calls it after every `act` and `upkeep`, on the play path and in its replay table alike, so a replayed,
undone or forked fight has the same marks. The rules never read them.

A mark is a record `{"at": cell, "kind": k, "seed": n}`, plus `"dir": (dx, dy)` for a `drip` or a `spray` and
`"origin": cell` for an area's `scorch`, and `"blood": "#rrggbb"` for a blood mark of a fighter whose sheet names their
blood's colour (`blood_of()`; none: the tileset's). In a state the cells are the engine's (tuples, `R.to_cell()`); in
`fight.state` they are as files write them (`record()`, `from_record()`). The list is in the order the marks were made,
the newest last.
"""

from __future__ import annotations

import zlib
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import events as EV
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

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


def blood_of(state: FightState, fid: str | None) -> dict:
    """The `blood` a mark of `fid`'s blood carries: {"blood": colour} when their sheet names one, else {}."""
    sheet = state.defs.sheets.get(fid) if fid is not None else None
    colour = sheet.get("blood") if isinstance(sheet, dict) else None
    return {"blood": colour} if isinstance(colour, str) and colour else {}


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


def names_fire(action: dict) -> bool:
    """Whether action `action`'s own steps give `burning` (its `requires` aside): fiery whatever its actor holds."""
    return _names_fire({k: v for k, v in action.items() if k != "requires"})


def action_of(state: FightState, actor: str, action: object) -> dict | None:
    """The action `actor` plays in `state`: `action` itself when a dict, else found by id (None: no such action)."""
    if not isinstance(action, str):
        return action if isinstance(action, dict) else None
    sheet = state.defs.sheets.get(actor)
    if sheet is None or actor not in state.fighters:
        return None
    scene = state.view([actor])
    try:
        found = R.find_action(scene.by_id[actor], action)
    except SystemExit:
        return None
    return found if isinstance(found, dict) else None


def fiery(state: FightState, actor: str, action: object) -> bool:
    """An action is fiery: its steps give `burning`, or the object `actor` holds in `state` inflicts it."""
    held = _status(state, actor).get("holding")
    if isinstance(held, dict) and FIRE in (held.get("inflicts") or ()):
        return True
    a = action_of(state, actor, action)
    return a is not None and names_fire(a)


class FireArea(NamedTuple):
    """A fiery area a turn struck (fire_areas()): its shape, origin and cells (engine cells), and its aim.

    `aim` is the cell a cone or a line was aimed at (the direction its flames run), None for a burst or an `around`;
    `light` the action's own `light` (lighting-config: how its flames light the web map), None without one.
    """

    shape: str
    origin: tuple
    cells: tuple
    aim: tuple | None
    light: dict | None = None


AIMED_SHAPES = ("cone", "line")  # the shapes whose flames run along the aim (the others burn outward)


def fire_areas(before: FightState, outcome: EV.Outcome, command: Command | None) -> tuple[FireArea, ...]:
    """The fiery areas of a turn (web-fire-areas): each `AreaStruck` whose action is fiery (fiery(), on `before`).

    Each carries the action's `light` (lighting-config). `before` is the state the turn was played from (a lobbed
    bottle is held only there); `command` the turn's (None: an upkeep, which strikes no area).
    """
    if command is None:
        return ()
    out = []
    for e in outcome.events:
        if isinstance(e, EV.AreaStruck) and fiery(before, e.actor, command.action):
            aim = tuple(command.aim) if e.shape in AIMED_SHAPES and command.aim is not None else None
            a = action_of(before, e.actor, command.action) or {}
            light = a.get("light") if isinstance(a.get("light"), dict) else None
            out.append(FireArea(e.shape, tuple(e.origin), tuple(tuple(c) for c in e.cells), aim, light))
    return tuple(out)


class _Marks:
    """The marks one turn makes (`made`), from the states before and after it, its outcome and its command.

    A mark on a blocking cell or off the map is not made.
    """

    def __init__(self, before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None) -> None:
        self.before, self.after, self.outcome, self.command = before, after, outcome, command
        self.grid = after.defs.grid
        self.no = after.turns.no if after.turns is not None else 0
        self.areas = [e for e in outcome.events if isinstance(e, EV.AreaStruck)]
        self.made: list[dict] = []
        self.crits: set[str] = set()  # the targets of this turn's crits (their damage sprays, _damaged())

    def add(self, kind: str, cell: Sequence[int] | None, **extra: object) -> None:
        if cell is None:
            return
        cell = (int(cell[0]), int(cell[1]))
        if R.blocking(self.grid, cell):
            return
        flat = R.from_cell(cell, self.grid)
        self.made.append({"at": cell, "kind": kind, "seed": seed_of(self.no, flat, kind), **extra})

    def where(self, fid: str) -> tuple | None:
        return _where(self.before, self.after, fid)

    def attacker_cell(self) -> tuple | None:
        """Where the actor struck from: the end of their move before the action, else their cell before the turn."""
        actor = self.outcome.actor
        moved = next(
            (e for e in self.outcome.events if isinstance(e, EV.Moved) and e.who == actor and e.phase == "before"), None
        )
        return tuple(moved.to) if moved is not None else _cell(_status(self.before, actor))

    def spray(self, target: str) -> None:
        """A spray behind `target`, away from the attacker (an area's origin): on their own cell when that blocks."""
        at = _cell(_status(self.before, target)) or self.where(target)
        if at is None:
            return
        areas = [a for a in self.areas if target in a.caught]
        d = _direction(tuple(areas[0].origin) if areas else self.attacker_cell(), at)
        behind = (at[0] + d[0], at[1] + d[1])
        self.add("spray", at if R.blocking(self.grid, behind) else behind, dir=d, **self.blood(target))

    def blood(self, fid: str) -> dict:
        return blood_of(self.after, fid) or blood_of(self.before, fid)


def _moved(m: _Marks, e: EV.Moved) -> None:
    """A bleeding walker's drips, a burning one's singes, on each cell walked."""
    s = _status(m.before, e.who)
    prev = tuple(e.frm)
    for step in e.path:
        cell = tuple(step)
        if _bleeding(s):
            m.add("drip", cell, dir=_direction(prev, cell), **m.blood(e.who))
        if _burning(s):
            m.add("singe", cell)
        prev = cell


def _damaged(m: _Marks, e: EV.Damaged) -> None:
    """Bleeding: blood; burning: a singe; a heavy hit, or a crit's hit that does damage: a spray."""
    if e.cause == "bleeding":
        m.add("blood", m.where(e.who), **m.blood(e.who))
    elif e.cause == FIRE:
        m.add("singe", m.where(e.who))
    elif e.cause == "hit" and e.amount > 0 and (e.who in m.crits or e.amount * HEAVY_SHARE >= e.max_hp > 0):
        m.spray(e.who)


def _attacked(m: _Marks, e: EV.Attacked) -> None:
    """A crit sprays only through the damage it does (_damaged()): a perfect back-off or a crit grab draws no blood."""
    if e.result == "crit":
        m.crits.add(e.target)


def _died(m: _Marks, e: EV.Died) -> None:
    died = _status(m.after, e.who).get("died_at")
    m.add("pool", died if died else m.where(e.who), **m.blood(e.who))


def _area(m: _Marks, e: EV.AreaStruck) -> None:
    """A fiery area's scorch on each of its cells, with its origin."""
    if m.command is not None and fiery(m.before, e.actor, m.command.action):
        for cell in e.cells:
            m.add("scorch", cell, origin=tuple(e.origin))


def _thrown(m: _Marks, e: EV.ObjectThrown) -> None:
    """A burning bottle's scorch where it landed (an area's own burst has its scorch already)."""
    held = _status(m.before, e.by).get("holding")
    if isinstance(held, dict) and FIRE in (held.get("inflicts") or ()) and e.to is not None and not m.areas:
        m.add("scorch", e.to)


def _caught_fire(m: _Marks, e: EV.ConditionApplied) -> None:
    if e.condition == FIRE:
        m.add("singe", m.where(e.who))


def _terrain(m: _Marks, e: EV.TerrainEffect) -> None:
    if FIRE in e.conditions and e.at is not None:
        m.add("singe", e.at)


SOURCES: dict[type, Callable] = {  # the events that may leave a mark, and how
    EV.Moved: _moved,
    EV.Damaged: _damaged,
    EV.Attacked: _attacked,
    EV.Died: _died,
    EV.AreaStruck: _area,
    EV.ObjectThrown: _thrown,
    EV.ConditionApplied: _caught_fire,
    EV.TerrainEffect: _terrain,
}


def merged(marks: Iterable[dict], new: Iterable[dict]) -> tuple[dict, ...]:
    """`marks` with `new` added in order: one of the same kind on a cell replaced (the new one last), then the cap."""
    out = list(marks)
    for mark in new:
        out = [o for o in out if not (o["at"] == mark["at"] and o["kind"] == mark["kind"])]
        out.append(mark)
    return tuple(out[-MARKS_MAX:])


def stain(before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None = None) -> tuple:
    """`after.marks` with the marks the turn `before` -> `after` left, in the order of the outcome's events.

    `command` is the turn's (None for an upkeep): an area action's scorch needs its action.
    """
    m = _Marks(before, after, outcome, command)
    for e in outcome.events:
        if (source := SOURCES.get(type(e))) is not None:
            source(m, e)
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
        if not isinstance(mark.get("blood", ""), str):
            del mark["blood"]
        out.append(mark)
    return tuple(out)
