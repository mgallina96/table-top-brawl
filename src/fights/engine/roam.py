"""Roaming groups on a world's overworld map: their tokens, how they move, the touch that starts their fight.

Engine only, pure functions over plain dicts and a `Dice` (the `roaming-encounters` change): grids as R.load_map()
gives them, groups as world.load_world() lists them on a map (defaults filled), tokens as the chronicle keeps them:
{token id: {group, cell: [x, y], state: active | beaten | sated, beaten: the clock it was beaten at}}. The chronicle
(world.py) calls `turn()` for every command that moves the clock on a map with groups and writes what came of it.

- Tokens: `token_ids()` (`<id>`, `<id>_2`, ...), `start_tokens()` (at `at`, else the home's first free cells).
- Geometry: `home_cells()`, `free_home()`, `near()` (one step: the eight neighbours), `distance()` (the grid's).
- A token's turn: `chase()` (the cheapest path towards the party, cut at its home's edge), `wander()` (the roll
  `roam` among the home cells it reaches), `respawn()` (the roll `roam_spawn`).
- `turn()`: one command's order (the party's path and its stop, the respawns, the moves, the touch).
"""

from __future__ import annotations

import copy
import heapq
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from fights.engine import dice as D

ACTIVE, BEATEN, SATED = "active", "beaten", "sated"  # a token's states
HALF_DAYS = 2  # a day is a day and a night: a respawn of n days is 2n half-days
MOVED, CAME, CAMP = "move", "came", "camp"  # how a group was met: the party walked into it, it came, at the camp
NEIGHBOURS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)

Cell = tuple[int, int]


def cell_of(raw: Sequence[int]) -> Cell:
    """A cell as a tuple."""
    return (int(raw[0]), int(raw[1]))


def distance(a: Sequence[int], b: Sequence[int]) -> int:
    """The grid's distance between two cells (the eight directions, walls ignored)."""
    return max(abs(int(a[0]) - int(b[0])), abs(int(a[1]) - int(b[1])))


def near(a: Sequence[int], b: Sequence[int]) -> bool:
    """Two cells within one step of each other (the same cell included)."""
    return distance(a, b) <= 1


def who(tid: str) -> dict:
    """A token as a roll is about: {_id, name} (a `name:who` script names the token's id)."""
    return {"_id": tid, "name": tid}


def standable(grid: dict, cell: Cell) -> bool:
    """A cell of the map one can stand on."""
    e = grid["cells"].get(cell)
    return e is not None and not e["blocks"]


def home_cells(grid: dict, home: Sequence[int]) -> list[Cell]:
    """The standable cells of a home zone, row by row (y, then x)."""
    x1, x2 = sorted((int(home[0]), int(home[2])))
    y1, y2 = sorted((int(home[1]), int(home[3])))
    return [(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1) if standable(grid, (x, y))]


def in_home(cell: Sequence[int], home: Sequence[int]) -> bool:
    """Whether a cell lies in a home zone."""
    x, y = cell_of(cell)
    return min(home[0], home[2]) <= x <= max(home[0], home[2]) and min(home[1], home[3]) <= y <= max(home[1], home[3])


def token_ids(group: dict) -> list[str]:
    """A group's token ids: `<id>`, then `<id>_2`, `<id>_3`, ... up to its `count`."""
    gid = group["id"]
    return [gid if k == 1 else f"{gid}_{k}" for k in range(1, int(group.get("count", 1)) + 1)]


def free_home(grid: dict, group: dict, taken: Iterable[Cell]) -> list[Cell]:
    """The home cells of `group` one can stand on and nobody holds (`taken`), row by row."""
    held = set(taken)
    return [c for c in home_cells(grid, group["home"]) if c not in held]


def start_tokens(grid: dict, groups: Sequence[dict], taken: Iterable[Cell] = ()) -> dict[str, dict]:
    """The tokens of `groups` on their start cells, active: at the group's `at`, else its home's first free cells.

    One token per cell; a cell held already (`taken`, or an earlier token) is skipped. A token with no cell left is
    not made (the lint refuses more tokens than cells). No dice: the opening is deterministic.
    """
    held = set(taken)
    out: dict[str, dict] = {}
    for g in groups:
        free = free_home(grid, g, held)
        at = cell_of(g["at"]) if g.get("at") else None
        cells = ([at] if at in free else []) + [c for c in free if c != at]
        for tid, cell in zip(token_ids(g), cells, strict=False):
            out[tid] = {"group": g["id"], "cell": list(cell), "state": ACTIVE}
            held.add(cell)
    return out


def awake(group: dict, when: str) -> bool:
    """A group active at the time `when` ("day" or "night"): no `when`, or that one."""
    return group.get("when") in (None, when)


def can_touch(token: dict, group: dict | None, when: str) -> bool:
    """A token that moves and touches now: its group still there, awake, the token active (not beaten, not sated)."""
    return group is not None and token.get("state") == ACTIVE and awake(group, when)


def _cheapest(grid: dict, start: Cell, goal: Cell, blocked: set[Cell]) -> list[Cell] | None:
    """The cheapest path from `start` to `goal` (the map's costs, blocking and `blocked` cells refused), or None."""
    best = {start: 0}
    came: dict[Cell, Cell] = {}
    todo = [(0, start)]
    while todo:
        cost, cell = heapq.heappop(todo)
        if cell == goal:
            path = [cell]
            while path[-1] != start:
                path.append(came[path[-1]])
            return path[::-1]
        if cost > best.get(cell, cost):
            continue
        for dx, dy in NEIGHBOURS:
            nxt = (cell[0] + dx, cell[1] + dy)
            e = grid["cells"].get(nxt)
            if e is None or e["blocks"] or (nxt in blocked and nxt != goal):
                continue
            total = cost + max(int(e["cost"]), 1)
            if total < best.get(nxt, total + 1):
                best[nxt], came[nxt] = total, cell
                heapq.heappush(todo, (total, nxt))
    return None


def _step_cost(grid: dict, cell: Cell) -> int:
    """What entering `cell` costs."""
    return max(int(grid["cells"][cell]["cost"]), 1)


def chase(grid: dict, group: dict, cell: Cell, party: Cell, others: set[Cell]) -> Cell | None:
    """Where a chasing token ends: along the cheapest path towards the party, as far as its pace, inside its home.

    The path is the map's (blocking cells and the other tokens' cells refused); the token walks it while the next cell
    is in its home and paid for by its `pace`, and stops once it is within one step of the party (never on the party's
    cell). None: no way towards the party at all.
    """
    path = _cheapest(grid, cell, party, others)
    if path is None:
        return None
    at, spent = cell, 0
    for nxt in path[1:]:
        if near(at, party) or nxt == party or not in_home(nxt, group["home"]):
            break
        spent += _step_cost(grid, nxt)
        if spent > int(group["pace"]):
            break
        at = nxt
    return at


def reach_in_home(grid: dict, group: dict, cell: Cell, blocked: set[Cell]) -> list[Cell]:
    """The home cells a token reaches from `cell` within its pace (its own cell included), row by row.

    Steps stay in its home; blocking cells and `blocked` ones (the party's, the other tokens') are refused.
    """
    budget = int(group["pace"])
    best = {cell: 0}
    todo = [(0, cell)]
    while todo:
        cost, at = heapq.heappop(todo)
        if cost > best.get(at, cost):
            continue
        for dx, dy in NEIGHBOURS:
            nxt = (at[0] + dx, at[1] + dy)
            if nxt in blocked or not standable(grid, nxt) or not in_home(nxt, group["home"]):
                continue
            total = cost + _step_cost(grid, nxt)
            if total <= budget and total < best.get(nxt, total + 1):
                best[nxt] = total
                heapq.heappush(todo, (total, nxt))
    return sorted(best, key=lambda c: (c[1], c[0]))


def wander(grid: dict, group: dict, tid: str, cell: Cell, blocked: set[Cell], *, dice: D.Dice) -> Cell:
    """Where a wandering token ends: the roll `roam` (1d<n>) among the n home cells it reaches (row order).

    No roll when it reaches no cell but its own.
    """
    cells = reach_in_home(grid, group, cell, blocked)
    if len(cells) <= 1:
        return cell
    return cells[dice.roll("roam", who(tid), f"1d{len(cells)}") - 1]


def respawn(grid: dict, group: dict, tid: str, party: Cell, taken: set[Cell], *, dice: D.Dice) -> Cell | None:
    """A beaten token's cell when it comes back: the roll `roam_spawn` among its free home cells not near the party.

    None: no such cell (it stays beaten, and tries again at the next command).
    """
    cells = [c for c in free_home(grid, group, taken) if not near(c, party)]
    if not cells:
        return None
    if len(cells) == 1:
        return cells[0]
    return cells[dice.roll("roam_spawn", who(tid), f"1d{len(cells)}") - 1]


def due(token: dict, group: dict, clock: int) -> bool:
    """A beaten token whose group's `respawn` (days) has passed at `clock`."""
    respawn_days = group.get("respawn")
    return (
        token.get("state") == BEATEN
        and respawn_days is not None
        and clock >= int(token.get("beaten", 0)) + HALF_DAYS * int(respawn_days)
    )


def _ordered(tokens: dict[str, dict], groups: Sequence[dict]) -> list[str]:
    """The token ids in the world file's order: by group, then by number (tokens of a group gone last)."""
    rank = {tid: k for k, tid in enumerate(t for g in groups for t in token_ids(g))}
    return sorted(tokens, key=lambda t: rank.get(t, len(rank)))


def turn(
    grid: dict,
    groups: Sequence[dict],
    tokens: dict[str, dict],
    path: Sequence[Sequence[int]],
    *,
    when: str,
    clock: int,
    dice: D.Dice,
    sight: int,
    how: str,
    dark: bool = False,
) -> dict:
    """One command of the party on a map with groups: {tokens (after it), stop (a cell, or None), met (or None)}.

    `path`: the cells the party walks, its start first (one cell for a wait or a sleep); `when` the half of the day
    the command happens in; `clock` the clock after it (the respawns); `sight` the map's (a group's default); `how`
    what a token that comes to the party is (CAME on a move or a wait, CAMP on a sleep). In order: the party stops on
    the first cell of its path within one step of a token that can touch (met, MOVED); else the beaten tokens due
    come back (`roam_spawn`), then every token that can touch moves once in file order, chasing the party in its
    sight or wandering (`roam`); the first that ends within one step of the party is met (`how`). Every sated token
    is active again after the command. met: {token, group, how}. `dark`: the night on a half-day map, where a token
    notices the party only within half its sight (rounded down, at least 1).
    """
    by_id = {g["id"]: g for g in groups}
    out = copy.deepcopy(tokens)
    order = _ordered(out, groups)
    live = [t for t in order if can_touch(out[t], by_id.get(out[t]["group"]), when)]
    stop, met = cell_of(path[-1]), None
    for k, raw in enumerate(path):
        c = cell_of(raw)
        hit = next((t for t in live if near(out[t]["cell"], c)), None)
        if hit is not None:
            stop, met = c, {"token": hit, "group": out[hit]["group"], "how": MOVED if k else _still(how)}
            break
    if met is None:
        met = _round(grid, by_id, out, order, stop, when=when, clock=clock, dice=dice, sight=sight, how=how, dark=dark)
    for t in out.values():
        if t.get("state") == SATED:
            t["state"] = ACTIVE
    return {"tokens": out, "stop": list(stop) if stop != cell_of(path[-1]) else None, "met": met}


def notice(sight: int, *, dark: bool) -> int:
    """How far a token notices the party: its sight, or at night on a half-day map half of it (at least 1)."""
    return max(1, sight // 2) if dark else sight


def _still(how: str) -> str:
    """How a group already next to the party at a command's start is met: at the camp on a sleep, else it came."""
    return CAMP if how == CAMP else CAME


def _round(
    grid: dict,
    by_id: dict[str, dict],
    out: dict[str, dict],
    order: list[str],
    party: Cell,
    *,
    when: str,
    clock: int,
    dice: D.Dice,
    sight: int,
    how: str,
    dark: bool = False,
) -> dict | None:
    """turn() once nobody was met on the way: the respawns, the moves, the touch (`out` changed in place)."""
    for tid in order:
        token, group = out[tid], by_id.get(out[tid]["group"])
        if group is not None and due(token, group, clock):
            taken = {cell_of(o["cell"]) for k, o in out.items() if k != tid and o.get("state") != BEATEN}
            cell = respawn(grid, group, tid, party, taken | {party}, dice=dice)
            if cell is not None:
                out[tid] = {"group": group["id"], "cell": list(cell), "state": ACTIVE}
    for tid in order:
        token, group = out[tid], by_id.get(out[tid]["group"])
        if not can_touch(token, group, when):
            continue
        here = cell_of(token["cell"])
        others = {cell_of(o["cell"]) for k, o in out.items() if k != tid and o.get("state") != BEATEN}
        seen = distance(here, party) <= notice(int(group.get("sight") or sight), dark=dark)
        to = chase(grid, group, here, party, others) if group.get("chase", True) and seen else None
        if to is None:
            to = wander(grid, group, tid, here, others | {party}, dice=dice)
        token["cell"] = list(to)
    hit = next(
        (t for t in order if can_touch(out[t], by_id.get(out[t]["group"]), when) and near(out[t]["cell"], party)), None
    )
    return None if hit is None else {"token": hit, "group": out[hit]["group"], "how": how}
