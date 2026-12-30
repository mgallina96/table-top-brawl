"""Rest and the risk of the road in a world: waiting, sleeping, encounter tables, placing the party.

Engine only, pure functions over plain dicts: statuses, grids as R.load_map() gives them (with the map's `risk`,
`areas` and `encounters`), scenarios as R.load_scenario() gives them. The chronicle (world.py) calls them for its
`wait`, `sleep` and long-turn commands and keeps the facts they give.

- The clock and the turn: `short_turn()`, `next_day_half()`.
- Healing: `slept()` (a full night, beside tournament.recover()), `short_rest()` (half the max HP back).
- Risk: `cell_risk()` (a cell's chance in percent), `path_risk()` (the average of a long turn's cells).
- Tables: `area_at()`, `table_at()`, `entries_for()` (the time filter), `pick()` (weights in file order).
- Placing the party: `camp_cells()` (the free standable cells of a scenario's `party_zone`, row order).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import rips as RIPS
from fights.engine import soil as SOIL

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from fights.engine import dice as D

HALF_DAYS = 2  # a day is a day and a night
KEPT_WOUND = "wounded"  # the condition a fighter keeps while they carry knockdowns (wounds)
RESET_KEYS = ("compelled", "position", "died_at", "fell")  # what a fighter never carries out of a fight
RECHARGED = ("charges_used", "mended")  # what a rest gives back: action charges, being mended again
RISK_STEP = 10  # a risk digit's chance, in percent
EMPTY = "."  # a risk cell of 0, an area cell with no area
DAY, NIGHT = "day", "night"


# ---------------------------------------------------------------------------- the clock


def short_turn(turn: int) -> bool:
    """A map whose turn is one half-day: sleeping is the player's choice; a longer turn includes the nights' sleep."""
    return turn <= 1


def next_day_half(clock: int) -> int:
    """The next day's day half, from either half of today: `2 * (n // 2 + 1)`."""
    return HALF_DAYS * (clock // HALF_DAYS + 1)


def time_of(clock: int) -> str:
    """The half a clock of half-days falls in: "day", or "night" when it is odd."""
    return NIGHT if clock % HALF_DAYS else DAY


# ---------------------------------------------------------------------------- healing


def slept(status: dict) -> dict:
    """A fighter's status after a full night: HP and stamina in full, no condition but `wounded`, knockdowns kept.

    Action charges come back and the `mended` mark goes (RECHARGED); no position, nothing transient (RESET_KEYS), no
    grapple; clean (no `soil`: HP in full takes all of it off), and in whole clothes (no `rips`).
    """
    s = copy.deepcopy(status)
    s["hp"] = s["max_hp"]
    s.pop(SOIL.SOIL, None)
    RIPS.mend(s)
    s["stamina"] = s.get("max_stamina", s.get("stamina", 0))
    wounded = s.get("conditions", {}).get(KEPT_WOUND, "-")
    s["conditions"] = {} if wounded == "-" else {KEPT_WOUND: wounded}
    s["low_hp_checked"] = False
    for key in (*RESET_KEYS, *RECHARGED):
        s.pop(key, None)
    return R.drop_grapple_keys(s)


def short_rest(status: dict) -> dict:
    """A fighter's status after a short rest: half their max HP (rounded down) on top of their HP, never above it.

    The HP it gives back clean them as a heal does (soil.clean()).
    """
    s = copy.deepcopy(status)
    before = s["hp"]
    s["hp"] = min(s["max_hp"], s["hp"] + s["max_hp"] // 2)
    SOIL.clean(s, s["hp"] - before)
    return s


# ---------------------------------------------------------------------------- risk


def cell_risk(grid: dict, cell: Sequence[int]) -> int:
    """The chance of an encounter on a cell, in percent: ten times its `risk` digit (no layer, `.`: 0)."""
    rows = grid.get("risk")
    x, y = int(cell[0]), int(cell[1])
    if not rows or not (0 <= y < len(rows) and 0 <= x < len(rows[y])):
        return 0
    g = rows[y][x]
    return int(g) * RISK_STEP if g.isdigit() else 0


def path_risk(grid: dict, cells: Iterable[Sequence[int]]) -> int:
    """The chance of a long turn over `cells` (those stood on): the average of their chances, rounded half up."""
    values = [cell_risk(grid, c) for c in cells]
    if not values:
        return 0
    return (2 * sum(values) + len(values)) // (2 * len(values))


# ---------------------------------------------------------------------------- tables


def area_at(grid: dict, cell: Sequence[int]) -> dict | None:
    """The painted area a cell is in ({glyph, name, encounters}), or None."""
    areas = grid.get("areas") or {}
    rows = areas.get("rows") or []
    x, y = int(cell[0]), int(cell[1])
    if not (0 <= y < len(rows) and 0 <= x < len(rows[y])):
        return None
    g = rows[y][x]
    found = (areas.get("legend") or {}).get(g)
    return None if g == EMPTY or found is None else {"glyph": g, **found}


def table_at(grid: dict, cell: Sequence[int]) -> tuple[str | None, list[dict]]:
    """The encounter table of a cell: (its area's name, the area's entries), else (None, the map's default)."""
    area = area_at(grid, cell)
    if area is not None:
        return area["name"], list(area.get("encounters") or [])
    return None, list(grid.get("encounters") or [])


def entries_for(table: Iterable[dict], when: str) -> list[dict]:
    """The entries of a table for the time `when` ("day" or "night"): those with no `when` or that one, in order."""
    return [e for e in table if e.get("when") in (None, when)]


def total_weight(entries: Iterable[dict]) -> int:
    """The sum of the entries' weights (default 1 each)."""
    return sum(int(e.get("weight", 1)) for e in entries)


def pick(entries: Sequence[dict], roll: int) -> dict:
    """The entry a roll of 1d<total weight> lands on, in file order (each entry takes `weight` faces)."""
    left = roll
    for e in entries:
        left -= int(e.get("weight", 1))
        if left <= 0:
            return e
    return entries[-1]


def find_scenario(raw: str, folder: object, base: object = None) -> str | None:
    """An encounter entry's scenario as a path, or None when nothing matches.

    Like --scenario (a file relative to `base`, else by stem or name in `folder`), else a file name of `folder`
    ("2daa...json", as the editor writes a table).
    """
    found = R.find_scenario(raw, folder, base)
    if found is None and raw.lower().endswith(".json"):
        hits = FN.files_named(Path(raw).name, folder)
        found = str(Path(hits[0]).resolve()) if len(hits) == 1 else None
    return found


# ---------------------------------------------------------------------------- placing the party


def camp_cells(sc: dict, grid: dict) -> list[tuple[int, int]]:
    """The free standable cells of a scenario's `party_zone`, row by row (y, then x); [] without a zone.

    Free: no preset stands on it (its `at`). A zone on a level is read as R.zone_to_cells() reads a slot's.
    """
    zone = sc.get("party_zone")
    if not zone:
        return []
    try:
        x1, y1, x2, y2 = R.zone_to_cells(zone, grid)
    except ValueError:
        return []
    taken = {tuple(f["at"][:2]) for f in sc.get("fighters") or [] if f.get("at") is not None}  # engine cells
    cells = grid["cells"]
    return [
        (x, y)
        for y in range(min(y1, y2), max(y1, y2) + 1)
        for x in range(min(x1, x2), max(x1, x2) + 1)
        if (x, y) in cells and not cells[(x, y)]["blocks"] and (x, y) not in taken
    ]


def place_party(free: Sequence[tuple[int, int]], people: Sequence[dict | None], dice: D.Dice | None) -> list[tuple]:
    """A cell each for `people` (in party order) among `free`: the roll `camp_cell` (1d<cells left>) picks one.

    Without dice, the first cells left in order. As many cells as there are people, while cells are left.
    """
    left, out = list(free), []
    for who in people:
        if not left:
            break
        k = dice.roll("camp_cell", who, f"1d{len(left)}") - 1 if dice is not None else 0
        out.append(left.pop(k))
    return out
