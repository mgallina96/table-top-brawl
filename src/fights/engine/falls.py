"""Who lies, to which side, and how they fell (map-3d-ragdoll): `fell`, a status key for the maps alone.

`recorded()` keeps it after each turn; the session calls it where it writes the turn's marks, so a replay writes the
same. Its `side` is there from when a fighter starts lying until they get up: every screen that turns a lying fighter
takes it. A death adds `force`, `stood`, `push` and `room`: the web client works the fall in 3D out of them
(`fights.present.map.layers`' `falls`); and `share`, how much of their max HP the turn took: the body twitches the more
for it (`twitches`, there). So does being downed alive, with `at`, the cell it was on: those go, all but
the side, once they are elsewhere, and the fighter lies on their cell as if never thrown. The `share` too stays for who
is down for good: how they look (their face on the bar: fighter-faces) doesn't change as they are dragged off. One who
lay awake and then goes down for good gets that turn's `share`, the rest as it was. Killed while they still lie as
thrown, their death has that fall too (`after`): the body goes on from the pose it lay in. A kill
far past death (dismemberment) adds `lost`, what came off the body (lost_to()), whatever the gore flags. Who fell
through open air in the turn (a `Fell` event) and lies where that fall landed them gets the whole of it, whoever's turn
it was, and `drop`: how far the cell they went over is from the landing one, and the levels. No rule and no AI decision
reads any of it.
"""

from __future__ import annotations

import random
import zlib
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import events as EV
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from fights.engine.marks import Overkill
    from fights.engine.state import FightState

RIGHT, LEFT = 1, -1  # the side a lying fighter fell to
LYING = ("prone", "down", "unconscious")  # the conditions of who lies
LIMP = ("down", "unconscious")  # ... and of who went down for good, whoever's turn it was
LIGHT, NORMAL, HEAVY = "light", "normal", "heavy"  # how hard they were struck down
LIGHT_UNDER, HEAVY_FROM = 0.15, 0.4  # ... by the share of their max HP the turn took
FAR = 3  # the most cells of room a death records on a side: no body and no piece of one reaches further
FIRST = ("side", "force", "stood", "push", "room", "share", "drop", "after")  # what a fall keeps of the one before it
SIDES = ((-1, 0), (0, -1), (1, 0), (0, 1))  # the sides `room` counts, in its order: west, north, east, south

SLASHING, BLUNT = "slashing", "blunt"  # the harms that take a part off
OFF_FROM, MANY_FROM = 1.0, 2.5  # from this overkill a part comes off, and from this several
HALF = "half"  # a body cut in two at the waist, among the parts
HALVED = 0.45  # how many of the slashing kills from MANY_FROM on cut one in half
SEVERAL = {SLASHING: (2, 3), BLUNT: (3, 4)}  # how many parts come off from MANY_FROM on, with no HALF
LIMBS = (  # each part by its weight, the names the portrait's (portraits.py): an upper one is the whole limb
    ("left_upper_arm", 1.5),
    ("right_upper_arm", 1.5),
    ("left_lower_arm", 2),
    ("right_lower_arm", 2),
    ("left_upper_leg", 1),
    ("right_upper_leg", 1),
    ("left_lower_leg", 1.5),
    ("right_lower_leg", 1.5),
)
BLADE = (("head", 2), *LIMBS)  # what a blade takes besides HALF


def side_of(column: int | None, actor_column: int | None) -> int:
    """The side a fighter falls to: away from the actor by column, RIGHT when they share it or one is not known."""
    return LEFT if column is not None and actor_column is not None and column < actor_column else RIGHT


def _cell(status: Mapping) -> Sequence[int] | None:
    """The cell a fighter is on: their position, a body's `died_at`; None: neither."""
    return status.get("position") or status.get("died_at") or None


def _level_cell(cell: Sequence[int], grid: dict | None) -> list[int]:
    """A cell as if on one level: its row within its level's band of the grid."""
    row = int(cell[1])
    return [int(cell[0]), row % (grid["h"] + 1) if R.leveled(grid) else row]


class Drop(NamedTuple):
    """A fall between levels, its cells as if on one level."""

    edge: list[int]  # the open-air cell they went over
    actor: list[int] | None  # where who threw them is (None: nobody else)
    drop: list[int]  # the edge from the landing cell, in columns and rows, and the levels


def _drop(event: EV.Fell | None, status: Mapping, actor: Mapping | None, grid: dict | None) -> Drop | None:
    """The turn's fall of a fighter who ended it on the cell that fall landed them on; None: none, or moved since."""
    cell = _cell(status)
    if event is None or cell is None or tuple(cell) != tuple(event.to):
        return None
    edge, landing = _level_cell(event.frm, grid), _level_cell(event.to, grid)
    there = _cell(actor) if actor is not None else None
    return Drop(edge, there and _level_cell(there, grid), [edge[0] - landing[0], edge[1] - landing[1], event.levels])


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


def push_of(here: Sequence[int] | None, there: Sequence[int] | None) -> list[int]:
    """The way from the actor's cell `there` to a fighter's: the signs of the columns' and the rows' difference.

    [0, 0]: one of them has none.
    """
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


def _limb(part: str) -> str:
    """The limb a part is of: `left_arm` for both the whole arm and the forearm."""
    return part.replace("_upper", "").replace("_lower", "")


def lost_to(harm: str | None, over: float, seed: int) -> list[str]:
    """The parts a kill of that overkill by `harm` takes off, by the fall's `seed`: none under OFF_FROM or another harm.

    From MANY_FROM several. A blade goes through a limb once; a blunt blow may take one apart, never the head nor HALF.
    """
    if harm not in SEVERAL or over < OFF_FROM:
        return []
    r = random.Random(f"{seed}:{harm}")
    many, blade = over >= MANY_FROM, harm == SLASHING
    out = [HALF] if many and blade and r.random() < HALVED else []
    count = r.choice((1, 2)) if out else r.choice(SEVERAL[harm]) if many else 1  # with a HALF, at most one part more
    pool = LIMBS if not blade else BLADE if many else ((HALF, 1.5), *BLADE)
    while len(out) < count:
        names, weights = zip(*pool, strict=True)
        part = r.choices(names, weights)[0]
        out.append(part)
        pool = tuple(p for p in pool if p[0] != part and (not blade or _limb(p[0]) != _limb(part)))
    return out


def recorded(
    before: FightState,
    after: FightState,
    actor: str | None,
    kills: Mapping[str, Overkill] | None = None,
    events: Iterable[EV.Event] = (),
) -> FightState:
    """`after` with `fell` in the status of each fighter who lies after the turn of `actor` (None: nobody's turn).

    `kills`: the turn's overkills (marks.overkills()), for what came off (`lost`); `events`: the turn's, for who fell
    between levels (each one's last fall counts).
    """
    grid = after.defs.grid
    falls = {e.who: e for e in events if isinstance(e, EV.Fell)}
    for i, s in after.fighters.items():
        by = after.fighters.get(actor) if actor != i else None
        fell = _fell(before.fighters.get(i), s, by, grid, _drop(falls.get(i), s, by, grid))
        if fell == s.get("fell"):
            continue
        if fell is not None and "force" in fell and (kill := (kills or {}).get(i)) is not None:
            parts = lost_to(kill.harm, kill.share, seed_of(i, s["died_at"])) if s.get("died_at") else []
            if parts:
                fell["lost"] = {"harm": kill.harm, "over": kill.share, "parts": parts}
        status = {k: v for k, v in s.items() if k != "fell"}
        after = after.with_status(i, status if fell is None else {**status, "fell": fell})
    return after


def _share(old: Mapping, new: Mapping) -> float:
    """The share of their max HP a turn took from a fighter (0: none)."""
    return max(0, round((old["hp"] - new["hp"]) / new["max_hp"], 4))


def is_limp(status: Mapping) -> bool:
    """Whether a fighter went down for good: down or unconscious."""
    return any(c in status["conditions"] for c in LIMP)


def _fell(
    old: Mapping | None, new: Mapping, actor: Mapping | None, grid: dict | None, drop: Drop | None = None
) -> dict | None:
    """A fighter's `fell` after a turn that took them from `old` to `new`.

    `actor`: who acted (None: no one else); `drop`: the fall between levels that left them where they are.
    """
    if not is_down(new):
        return None
    had, dead = new.get("fell"), R.dead_status(new)
    if dead and (old is None or R.dead_status(old)):
        return had  # dead before it: as it was recorded, or nothing (a fight saved before this key)
    if drop is not None and old is not None:
        side = side_of(drop.edge[0], drop.actor and drop.actor[0])
        fell = _whole(old, new, side, push_of(drop.edge, drop.actor), grid) | {"drop": drop.drop}
        if lies_thrown(old):  # limp already: they go over the edge as they lay, on a cell that isn't this fall's
            fell["after"] = _first(old["fell"]) | {"at": old["fell"]["at"]}
        return fell
    if had:
        side = had["side"]
    else:  # lying from this turn on; one who lay already with no side lies as the screens draw them, to the right
        fresh = old is not None and not is_down(old) and actor is not None
        side = side_of(column_of(new), column_of(actor)) if fresh else RIGHT
    if not dead and not _thrown(old, new, actor):
        kept = had if had and lies_thrown(new) else {"side": side}
        if is_limp(new) and old is not None and not is_limp(old):  # passed out
            kept = {**kept, "share": _share(old, new)}
        elif is_limp(new) and had and "share" in had:
            kept = {**kept, "share": had["share"]}
        return kept
    fell = _whole(old, new, side, push_of(_cell(new), _cell(actor) if actor is not None else None), grid)
    cell = _cell(new)
    if dead and cell and lies_thrown(old) and list(cell) == list(old["position"]):
        fell["after"] = _first(old["fell"])
    return fell


def _first(fell: Mapping) -> dict:
    """What the `after` of a fall has of the one before it."""
    return {k: fell[k] for k in FIRST if k in fell}


def _whole(old: Mapping, new: Mapping, side: int, push: list[int], grid: dict | None) -> dict:
    """All that says how the turn from `old` to `new` threw a fighter to `side`; a living one's has their cell too."""
    cell = _cell(new)
    fell = {"side": side, "force": force_of((old["hp"] - new["hp"]) / new["max_hp"]), "stood": not is_down(old)}
    fell |= {"push": push, "room": room_of(cell, grid), "share": _share(old, new)}
    return fell if R.dead_status(new) else fell | {"at": [int(v) for v in cell]}


def _thrown(old: Mapping | None, new: Mapping, actor: Mapping | None) -> bool:
    """Whether the turn downed a living fighter who stood: another's turn did, or they went down for good on their own.

    Who only lay down on their own turn (prone) did it with care.
    """
    if old is None or is_down(old) or not new.get("position"):
        return False
    return actor is not None or bool(new.get("asleep")) or is_limp(new)


def lies_thrown(status: Mapping) -> bool:
    """Whether a living fighter still lies as they were thrown when downed: on the cell it was recorded on."""
    at, here = (status.get("fell") or {}).get("at"), status.get("position")
    return bool(at and here) and list(at) == list(here)
