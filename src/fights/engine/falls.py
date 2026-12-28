"""Who lies, to which side, and how the dead fell (map-3d-ragdoll): `fell`, a status key for the maps alone.

`recorded()` keeps it after each turn; the session calls it where it writes the turn's marks, so a replay writes the
same. Its `side` is there from when a fighter starts lying until they get up: every screen that turns a lying fighter
takes it. A death adds `force`, `stood`, `push` and `room`: the web client works the fall in 3D out of them
(`fights.present.map.layers`' `falls`). No rule and no AI decision reads it.
"""

from __future__ import annotations

import zlib
from typing import TYPE_CHECKING

from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fights.engine.state import FightState

RIGHT, LEFT = 1, -1  # the side a lying fighter fell to
LYING = ("prone", "down", "unconscious")  # the conditions of who lies
LIGHT, NORMAL, HEAVY = "light", "normal", "heavy"  # how hard they were struck down
LIGHT_UNDER, HEAVY_FROM = 0.15, 0.4  # ... by the share of their max HP the turn took
FAR = 3  # the most cells of room a death records on a side: no body and no piece of one reaches further
SIDES = ((-1, 0), (0, -1), (1, 0), (0, 1))  # the sides `room` counts, in its order: west, north, east, south


def side_of(column: int | None, actor_column: int | None) -> int:
    """The side a fighter falls to: away from the actor by column, RIGHT when they share it or one is not known."""
    return LEFT if column is not None and actor_column is not None and column < actor_column else RIGHT


def _cell(status: Mapping) -> Sequence[int] | None:
    """The cell a fighter is on: their position, a body's `died_at`; None: neither."""
    return status.get("position") or status.get("died_at") or None


def column_of(status: Mapping) -> int | None:
    """The column a fighter is on; None: not on the map."""
    at = _cell(status)
    return int(at[0]) if at else None


def is_down(status: Mapping) -> bool:
    """Lying, living or dead: prone (down and unconscious count), asleep or dead."""
    lies = any(c in status["conditions"] for c in LYING) or bool(status.get("asleep"))
    return lies or R.dead_status(status)


def force_of(share: float) -> str:
    """How hard a blow that took this share of the max HP throws a body."""
    return LIGHT if share < LIGHT_UNDER else HEAVY if share >= HEAVY_FROM else NORMAL


def seed_of(fid: str, cell: Sequence[int]) -> int:
    """The seed of the fall of a fighter who died on `cell`: the same wherever and whenever it is seen."""
    return zlib.crc32(f"{fid}:{','.join(str(int(v)) for v in cell)}".encode())


def push_of(status: Mapping, actor: Mapping | None) -> list[int]:
    """The way from the actor to a fighter: the signs of the columns' and the rows' difference; [0, 0]: no actor."""
    here, there = _cell(status), _cell(actor) if actor is not None else None
    if here is None or there is None:
        return [0, 0]
    return [(a > b) - (a < b) for a, b in zip(here[:2], there[:2], strict=True)]


def room_of(cell: Sequence[int] | None, grid: dict | None) -> list[int]:
    """The cells free on each of SIDES of `cell` before the first that is solid (a wall, open air, off the map).

    At most FAR each; FAR on every side with no cell or no map. In straight lines, on the cell's level (the levels are
    bands of one grid, a row that is no cell between them).
    """
    if cell is None or grid is None:
        return [FAR] * len(SIDES)
    x, y = cell[:2]
    return [
        next((n for n in range(FAR) if R.blocking(grid, (x + dx * (n + 1), y + dy * (n + 1)))), FAR) for dx, dy in SIDES
    ]


def recorded(before: FightState, after: FightState, actor: str | None) -> FightState:
    """`after` with `fell` in the status of each fighter who lies after the turn of `actor` (None: nobody's turn)."""
    for i, s in after.fighters.items():
        fell = _fell(before.fighters.get(i), s, after.fighters.get(actor) if actor != i else None, after.defs.grid)
        if fell == s.get("fell"):
            continue
        status = {k: v for k, v in s.items() if k != "fell"}
        after = after.with_status(i, status if fell is None else {**status, "fell": fell})
    return after


def _fell(old: Mapping | None, new: Mapping, actor: Mapping | None, grid: dict | None) -> dict | None:
    """A fighter's `fell` after a turn that took them from `old` to `new`; `actor`: who acted (None: no one else)."""
    if not is_down(new):
        return None
    had, dead = new.get("fell"), R.dead_status(new)
    if dead and (old is None or R.dead_status(old)):
        return had  # dead before it: as it was recorded, or nothing (a fight saved before this key)
    if had:
        side = had["side"]
    else:  # lying from this turn on; one who lay already with no side lies as the screens draw them, to the right
        fresh = old is not None and not is_down(old) and actor is not None
        side = side_of(column_of(new), column_of(actor)) if fresh else RIGHT
    if not dead:
        return {"side": side}
    force = force_of((old["hp"] - new["hp"]) / new["max_hp"])
    room = room_of(_cell(new), grid)
    return {"side": side, "force": force, "stood": not is_down(old), "push": push_of(new, actor), "room": room}
