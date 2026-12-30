"""A scenario played out with no screen and no files: the AI on every side, from setup to outcome.

Engine only (no fight folder). `setup()` puts a scenario in place on a state value for a party (the
presets made from their templates in memory, the party in its side's slots, statuses given or fresh); `play()` plays
it to its outcome with the same rules of placement, turn order, rounds, waves and objectives as the fight screen
(which calls the placement and turn-order functions here, so the two can't drift); `skirmish()` is a group fight on
the arena for the ratings, beside `rating.duel()`, never instead of it.

- Placement: `zone_rect()`, `nearest_zone_cell()`, `place_in_zones()` (a scenario's zone entries), `auto_cell()`
  (an unplaced fighter), `entry_cell()` (a joiner, by an exit), `wave_cell()` (a wave's fighter).
- Turn order: `roll_initiative()` (the sort key: total, bonus, tiebreak) and `slot_in_order()` (a joiner).
- A run's result: {result: win|lose|draw for the party, outcome, rounds, fighters: {id: record}}; a record is
  {name, side, party, down (went down at least once), dead, out_cold, fled, hp, max_hp, knockdowns, dealt (HP the
  fighter's turns took off others), taken (HP it lost), used (a Counter of its actions)}; with each fighter's
  initiative sort key and the round each wave fighter arrived in.
"""

from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import rips as RIPS
from fights.engine import session as SS
from fights.engine import split as SP
from fights.engine import state as ST

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from fights.engine.state import FightState

MAX_ROUNDS = 40  # a scenario with no outcome by the end of this round is a draw
APART_CELLS = 2  # cells: fighters this far from each other (or farther) are apart, out of each other's reach
SKIRMISH_GAP = 4  # cells between a skirmish's two columns (the duel's DUEL_GAP)
SKIRMISH_TURNS = 120  # a skirmish's turn limit is this times the fighters over two (the duel's MAX_TURNS)
NO_PARTY_SIDE = "no party side"
WIN, LOSE, DRAW = "win", "lose", "draw"


# ---------------------------------------------------------------------------- placement (the fight screen's rules)


def zone_rect(a: Sequence[int], b: Sequence[int]) -> tuple:
    """The rectangle (x1, y1, x2, y2) with corners `a` and `b`, any order, x1 <= x2 and y1 <= y2."""
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def pairs(rect: Sequence[int]) -> tuple:
    """A zone's two corners: (x1, y1), (x2, y2)."""
    return tuple(rect[:2]), tuple(rect[2:4])


def in_zone(cell: tuple[int, int], rect: tuple) -> bool:
    """The cell lies inside the rectangle (x1, y1, x2, y2), edges included."""
    return rect[0] <= cell[0] <= rect[2] and rect[1] <= cell[1] <= rect[3]


def zone_cells(rect: tuple, grid: dict) -> list:
    """The cells of the zone a fighter can stand on (not blocking), row by row."""
    return [
        (x, y)
        for y in range(rect[1], rect[3] + 1)
        for x in range(rect[0], rect[2] + 1)
        if (x, y) in grid["cells"] and not grid["cells"][(x, y)]["blocks"]
    ]


def level_first(cells: Iterable[tuple[int, int]], grid: dict, z: int = 0) -> list:
    """The cells of level `z` among `cells` (auto-placement starts there: start_level()), else all of them."""
    cells = list(cells)
    return [x for x in cells if R.level_of(x, grid) == z] or cells


def nearest_zone_cell(rect: tuple, free: Iterable[tuple[int, int]], n: int = 1) -> tuple | None:
    """The cell of `free` inside the zone nearest its centre, or None.

    The cell of `free` inside the zone nearest its centre (a side fills its zone outward from the middle,
    compactly), or None. `n`: the cells are the top-left of an n x n footprint, all of which must be in the zone.
    """
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    inside = [x for x in free if all(in_zone(y, rect) for y in R.square(tuple(x), n))]
    return min(
        inside,
        key=lambda x: (max(abs(x[0] - cx), abs(x[1] - cy)), abs(x[0] - cx) + abs(x[1] - cy), x[1], x[0]),
        default=None,
    )


def place_in_zones(
    placed: Sequence[tuple[dict, dict]],
    chars: Sequence[dict],
    grid: dict,
    zones: dict,
    place: Callable[[dict, tuple], None],
) -> None:
    """A scenario's entries with a zone placed in it, nearest its centre first, once every cell given is taken.

    `placed` is each fighter with its scenario entry, `chars` everyone (live: a placement shows in the next free
    cells), `place(c, cell)` puts one on the map, a big fighter on a top-left cell whose whole footprint is in the zone
    and free. A slot's zone (a slot has a `label`) is kept as its side's in `zones`: a preset's is only where it
    starts, and it may have no side. A big slot in a zone too narrow for its footprint still takes the free cell
    nearest the centre. ValueError when a zone is full.
    """
    for c, e in placed:
        if e.get("zone") is None:
            continue
        rect = zone_rect(e["zone"][:2], e["zone"][2:])
        slot = "label" in e
        if slot:
            zones[e["side"]] = rect
        free = [x for x in zone_cells(rect, grid) if not R.place_problem(c, x, chars, grid)]
        cell = nearest_zone_cell(rect, free, R.foot(c))
        if cell is None and slot:
            cell = nearest_zone_cell(rect, free)
        if cell is None:
            msg = f"the zone {R.fmt_cell(rect[:2], grid)} to {R.fmt_cell(rect[2:], grid)} is full"
            raise ValueError(msg)
        place(c, cell)


def zone_cell(c: dict, free: Iterable[tuple[int, int]], zones: dict, sides: dict | None) -> tuple | None:
    """The free cell of c's side's deploy zone nearest its centre.

    The free cell of c's side's deploy zone nearest its centre (so the side fills it outward from the middle,
    compactly); None without a zone or with the zone full.
    """
    side = AI.side_of(c, sides)
    rect = zones.get(side) if side is not None else None
    if rect is None:
        return None
    return nearest_zone_cell(rect, free, R.foot(c))


def start_level(c: dict, grid: dict, zones: dict, sides: dict | None) -> int:
    """The level auto-placement puts `c` on: their side's deploy zone's (a scenario slot's), else the ground (0)."""
    side = AI.side_of(c, sides)
    rect = zones.get(side) if side is not None else None
    return R.level_of(rect[:2], grid) if rect else 0


def entry_cell(  # noqa: PLR0917  the fight screen's arguments, in its order
    c: dict, free: Iterable[tuple[int, int]] | None, chars: Sequence[dict], grid: dict, zones: dict, sides: dict | None
) -> tuple | None:
    """Where a joiner arrives (the placement cursor starts there).

    The free cell of their side's deploy zone, else the free cell nearest an `exit` feature (else the edge of the
    map), out of everyone's reach when there's such a cell.
    """
    if cell := zone_cell(c, free or (), zones, sides):
        return cell
    z = start_level(c, grid, zones, sides)
    free = level_first(free or (), grid, z)
    exits = [x for x, cell in grid["cells"].items() if "exit" in cell["tags"]]
    others = [R.position(o) for o in chars if o is not c and R.on_grid(o)]
    w, h = grid["w"], grid["h"]
    top = z * (h + 1)  # the level's first row

    def key(x: tuple[int, int]) -> tuple:
        near = min((R.cell_dist(x, e) for e in exits), default=None)
        edge = min(x[0], x[1] - top, w - 1 - x[0], h - 1 - (x[1] - top))
        return (any(R.cell_dist(x, o) < APART_CELLS for o in others), edge if near is None else near, x[1], x[0])

    return min(free, key=key) if free else None


def auto_cell(c: dict, chars: Sequence[dict], grid: dict, zones: dict, sides: dict | None) -> tuple:
    """The cell auto-placement puts an unplaced fighter on.

    They go to the half (west or east) where their side already stands, else the emptier one (west first), near
    its home column and the middle row, out of everyone's reach when there is room; on their side's zone's level
    (start_level()), else the ground level. A deploy zone with room left comes first (zone_cell()).
    """
    others = [o for o in chars if o is not c and R.on_grid(o)]
    w, h = grid["w"], grid["h"]
    free = [x for x in grid["cells"] if not R.place_problem(c, x, others, grid)]
    if cell := zone_cell(c, free, zones, sides):
        return cell
    z = start_level(c, grid, zones, sides)
    free = level_first(free, grid, z)
    mid = z * (h + 1) + (h - 1) / 2  # the level's middle row

    def miss(x: tuple[int, int]) -> int:  # the others the cell would put in reach (they start apart)
        return sum(R.cell_dist(x, R.position(o)) < APART_CELLS for o in others)

    west = [o for o in others if R.position(o)[0] < w / 2]
    east = [o for o in others if R.position(o)[0] >= w / 2]
    side = AI.side_of(c, sides)
    if side is not None and any(AI.side_of(o, sides) == side for o in west):
        half = "west"
    elif side is not None and any(AI.side_of(o, sides) == side for o in east):
        half = "east"
    else:
        half = "west" if len(west) <= len(east) else "east"
    col = 2 if half == "west" else w - 3
    return min(
        free, key=lambda x: (miss(x), (x[0] < w / 2) != (half == "west"), abs(x[0] - col), abs(x[1] - mid), x[1], x[0])
    )


def wave_cell(
    entry: dict, c: dict, chars: Sequence[dict], grid: dict, *, fallback: Callable[[dict, list], tuple | None]
) -> tuple | None:
    """Where a wave's fighter arrives.

    Its `at` (taken: the nearest free cell, nearest the map's centre on a tie), else the free cell of its `zone`
    nearest the zone's centre, else `fallback(c, free)` (by an exit: entry_cell()).
    """
    others = [o for o in chars if o is not c and R.on_grid(o)]
    free = [x for x in grid["cells"] if not R.place_problem(c, x, others, grid)]
    if not free:
        return None
    if entry.get("at") is not None:
        at = R.to_cell(entry["at"], grid)  # a wave is kept as the scenario writes it
        cx, cy = (grid["w"] - 1) / 2, (grid["h"] - 1) / 2  # R.spots()' order on a tie
        z = R.level_of(at, grid)  # its own level first
        return min(
            free,
            key=lambda x: (
                R.level_of(x, grid) != z,
                R.cell_dist(x, at),
                (x[0] - cx) ** 2 + (x[1] - cy) ** 2,
                x[1],
                x[0],
            ),
        )
    if entry.get("zone") is not None and (
        cell := nearest_zone_cell(zone_rect(*pairs(R.zone_to_cells(entry["zone"], grid))), free, R.foot(c))
    ):
        return cell
    return fallback(c, free)


# ---------------------------------------------------------------------------- turn order (the fight screen's rules)


def roll_initiative(c: dict, dice: D.Dice) -> tuple[int, tuple]:
    """d10 + initiative for `c`: (the die, the sort key (total, bonus, tiebreak); highest first)."""
    die = dice.roll("initiative", c)
    bonus = R.initiative_of(c)
    return die, (die + bonus, bonus, dice.tiebreak("initiative", c))


def slot_in_order(order: list[str], keys: dict, fid: str, turn: int) -> tuple[list[str], int]:
    """`fid` (its sort key in `keys`) put in `order` after those with a higher key: (the order, the turn index).

    The turn index moves on when the joiner lands at or before it, so the current actor keeps the move.
    """
    key = keys[fid]
    pos = next((i for i, n in enumerate(order) if keys[n] < key), len(order))
    order = [*order[:pos], fid, *order[pos:]]
    if pos <= turn and len(order) > 1:
        turn += 1
    return order, turn


# ---------------------------------------------------------------------------- setup


@dataclass
class Playout:
    """A scenario set up for a party, ready to play (play() never changes it).

    `state` (map, presets, party, objects, sides, scene tags; the fighters not given a cell are placed at the
    start of play, in turn order, as the screen does), the scenario's objectives and waves, `sc` (the presets' refs),
    the party's `side` and ids in party order, the fighters' `lethal` and `attitudes` overrides and `goals` (zones by
    fighter id: OB.goal_for()), the deploy `zones`,
    `notes` (what was left empty or out, in words), `empty` ({side: slots left empty}), `left_out` (party names).
    """

    state: FightState
    objectives: list
    waves: list
    sc: OB.ScenarioState
    side: str
    party: list
    lethal: dict
    attitudes: dict
    zones: dict
    names: list
    name: str = ""
    goals: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    empty: dict = field(default_factory=dict)
    left_out: list = field(default_factory=list)


def creature_name(tpl: dict, taken: Iterable[str]) -> str:
    """The name the fight screen gives a spawned creature: "Wolf 1", "Wolf 2", ... (from 2 when "Wolf" is taken)."""
    names = set(taken)
    n = 2 if tpl["name"] in names else 1
    while f"{tpl['name']} {n}" in names:
        n += 1
    return f"{tpl['name']} {n}"


def spawn(cid: str, taken: list[str]) -> dict:
    """A creature made from its template in memory, named as the fight screen numbers spawns (added to `taken`)."""
    tpl = R.creature_template(cid)
    sheet = R.creature_sheet(tpl, creature_name(tpl, taken))
    taken.append(sheet["name"])
    return sheet


def entry_sheet(e: dict, taken: list[str]) -> dict:
    """A preset's or wave fighter's sheet: its file loaded, or its creature spawned in memory."""
    if e.get("sheet"):
        c = R.load(e["sheet"])
        taken.append(c["name"])
        return c
    return spawn(e["creature"], taken)


def _own_copy(c: dict, taken: list[str], ids: set) -> dict:
    """A party member's sheet, renamed ("Baseline 2", its id the name's slug) when the name or the id is taken."""
    c = dict(c)
    if c["name"] in taken or R.fid(c) in ids:
        name = B.numbered([*taken, c["name"]])[-1]
        c["name"], c["_id"] = name, R.file_slug(name)
    taken.append(c["name"])
    ids.add(R.fid(c))
    return c


def _start_status(sheet: dict, given: dict | None) -> dict:
    """A party member's status going in: the one given (a copy, off the map, in no grapple), else a fresh one."""
    if given is None:
        return R.fresh_status(sheet)
    s = ST.copy_status(given)
    s.pop("position", None)
    R.forget_body(s)
    RIPS.lift(s)
    return R.drop_grapple_keys(s)


def party_side(sc: dict, side: str | None = None) -> str | None:
    """The party's side: `side`, else the side of the scenario's first slot (the campaign's rule)."""
    if side:
        return side
    return next((s.get("side") for s in sc["slots"]), None)


def _members(
    party: Sequence[dict], statuses: dict[int, dict], room: int
) -> tuple[list[tuple[dict, dict]], list[str], list[str]]:
    """The party members who go in (sheet, status), at most `room`; those left out (the dead, the last), in words."""
    members, left_out, notes = [], [], []
    for k, c in enumerate(party):
        st = _start_status(c, statuses.get(k))
        if R.dead_status(st):
            left_out.append(c["name"])
            notes.append(f"{c['name']} is dead: left out")
            continue
        members.append((c, st))
    for c, _ in members[room:]:
        left_out.append(c["name"])
        notes.append(f"{c['name']} left out: no slot")
    return members[:room], left_out, notes


def _empty_slots(sc: dict, side: str, filled: int, room: int) -> dict:
    """The slots left empty, by side: the party side's past the party, every other side's."""
    empty = {side: room - filled} if room > filled else {}
    for s in sc["slots"]:
        if s.get("side") != side:
            empty[s.get("side")] = empty.get(s.get("side"), 0) + 1
    return empty


def _placed_state(state: FightState, placed: list[tuple[dict, dict]], grid: dict, zones: dict) -> FightState:
    """`state` with the entries given a cell on it, then those with a zone in it (the fight screen's order)."""
    scene = state.thaw()
    for c, e in placed:
        if e.get("at") is not None:
            R.place_scene(scene.by_id[R.fid(c)], tuple(e["at"]), scene.fighters, grid)
    live = [(scene.by_id[R.fid(c)], e) for c, e in placed]
    place_in_zones(live, scene.fighters, grid, zones, lambda c, cell: R.place_scene(c, cell, scene.fighters, grid))
    return scene.freeze()


def setup(
    sc: dict,
    party: Sequence[dict],
    *,
    side: str | None = None,
    statuses: dict[int, dict] | None = None,
    env: str = "",
    grid: dict | None = None,
    dice: D.Dice | None = None,
) -> Playout:
    """Scenario `sc` (R.load_scenario()) set up for `party` (sheets, in party order) on a state value.

    The party fills the slots of its side (party_side()) in order: a smaller party leaves the last ones empty, a bigger
    one leaves its last members out, and other sides' slots stay empty (all said in `notes`). A scenario with a
    `party_zone` places the party as a random encounter does instead: every member on a free cell of the zone, picked
    by the roll `camp_cell` with `dice` (rest.place_party(); without dice, in row order), the slots only naming the
    side. `statuses` (by party index) replace a member's starting status; a member whose status is dead is left out.
    `env`: scene tags added (comma separated). `grid`: the scenario's map already loaded. ValueError NO_PARTY_SIDE
    when the party's side has no slot, and for a cell that can't be used.
    """
    side = party_side(sc, side)
    slots = [s for s in sc["slots"] if side is not None and s.get("side") == side]
    if not slots:
        raise ValueError(NO_PARTY_SIDE)
    grid = grid if grid is not None else R.load_map(sc["map_path"])
    taken: list[str] = []
    presets = [(entry_sheet(f, taken), f) for f in sc["fighters"]]
    ids = {R.fid(c) for c, _ in presets}
    camp = RS.camp_cells(sc, grid) if sc.get("party_zone") else None
    room = len(camp) if camp is not None else len(slots)
    members, left_out, notes = _members(party, statuses or {}, room)
    if camp is not None:
        cells = RS.place_party(camp, [c for c, _ in members], dice)
        slots = [
            {"label": c["name"], "side": side, "at": list(cell)} for (c, _), cell in zip(members, cells, strict=False)
        ]
        empty = _empty_slots(sc, side, len(members), len(members))  # the other sides' slots only
    else:
        empty = _empty_slots(sc, side, len(members), len(slots))
    notes += [f"{n} slot{'s' if n != 1 else ''} of the side {sd} left empty" for sd, n in empty.items()]
    placed = list(presets)
    party_status = {}
    stocked = {R.fid(c): st for c, f in presets if (st := R.preset_status(c, f)) is not None}  # a preset's own loadout
    for (c, st), slot in zip(members, slots, strict=False):
        own = _own_copy(c, taken, ids)
        placed.append((own, {**slot, "side": side}))
        party_status[R.fid(own)] = st
    sheets = [c for c, _ in placed]
    state = R.new_state(R.make_defs(sheets, grid), [R.fid(c) for c in sheets], stocked | party_status)
    sides = {R.fid(c): e["side"] for c, e in placed if e.get("side")}
    tags = [*sc["tags"], *(t.strip() for t in env.split(",") if t.strip())]
    zones: dict = {}
    state = _placed_state(state.replace(sides=sides, env=frozenset(tags)), placed, grid, zones)
    objectives = OB.defaults(sc)
    goals = {
        R.fid(c): g
        for c, e in placed
        if (g := OB.goal_for(e, sides.get(R.fid(c)) or e.get("side"), objectives, fixed=R.fixed(c)))
    }
    for o in sc["objects"]:
        state = R.spawn_object(state, o["name"], 1, o["at"], R.object_overrides(o))
    return Playout(
        state=state,
        objectives=objectives,
        waves=copy.deepcopy(sc["waves"]),
        sc=OB.ScenarioState(refs={f["id"]: R.fid(c) for c, f in presets if f.get("id")}),
        side=side,
        party=list(party_status),
        lethal={R.fid(c): e["lethality"] for c, e in placed if e.get("lethality")},
        attitudes={R.fid(c): f["attitude"] for c, f in presets if f.get("attitude")},
        zones=zones,
        names=taken,
        name=sc.get("name", ""),
        notes=notes,
        empty=empty,
        left_out=left_out,
        goals=goals,
    )


# ---------------------------------------------------------------------------- play


class _Run:
    """One playout's working state: the fight's state value, the turn order and every fighter's record."""

    def __init__(self, pl: Playout, dice: D.Dice) -> None:
        """A run of `pl` with `dice`: nothing rolled yet."""
        self.pl, self.dice = pl, dice
        self.state = pl.state
        self.sc = copy.deepcopy(pl.sc)
        self.waves = copy.deepcopy(pl.waves)
        self.lethal, self.attitudes, self.goals = dict(pl.lethal), dict(pl.attitudes), dict(pl.goals)
        self.taken = list(pl.names)
        self.order: list[str] = []
        self.keys: dict[str, tuple] = {}
        self.turn = 0
        self.records: dict[str, dict] = {}
        self.arrived: dict[str, int] = {}
        self.round_due = False
        self.outcome: dict | None = None

    @property
    def chars(self) -> list:
        """Everyone in the scene now (views of the current state)."""
        return self.state.view().fighters

    def record(self, fid: str) -> dict:
        """Fighter `fid`'s record, made on first sight."""
        if fid not in self.records:
            c = self.state.view([fid]).by_id[fid] if fid in self.state.present else None
            name = c["name"] if c is not None else fid
            self.records[fid] = {
                "name": name,
                "side": self.state.sides.get(fid) or (AI.side_of(c) if c is not None else None),
                "party": fid in self.pl.party,
                "down": False,
                "dead": False,
                "out_cold": False,
                "fled": False,
                "finished": None,  # the round a runner finished in (obstacle-courses)
                "hp": 0,
                "max_hp": 1,
                "knockdowns": 0,
                "dealt": 0,
                "taken": 0,
                "used": Counter(),
            }
        return self.records[fid]

    def note_hp(self, before: dict[str, int], actor: str | None) -> None:
        """After a turn: damage dealt by `actor` and taken by everyone, and who is down now."""
        for fid, s in self.state.fighters.items():
            if fid not in self.state.present:
                continue
            rec = self.record(fid)
            lost = max(0, before.get(fid, s["hp"]) - s["hp"])
            rec["taken"] += lost
            if actor is not None and fid != actor:
                self.record(actor)["dealt"] += lost
            if s["hp"] <= 0:
                rec["down"] = True

    def hp_now(self) -> dict[str, int]:
        """Everyone's HP now, by id."""
        return {i: s["hp"] for i, s in self.state.fighters.items() if i in self.state.present}

    def roll_order(self) -> None:
        """Initiative for everyone present, highest first (as the fight screen rolls the order)."""
        rows = []
        for c in self.chars:
            _, key = roll_initiative(c, self.dice)
            self.keys[R.fid(c)] = key
            rows.append((key, R.fid(c)))
        rows.sort(reverse=True)
        self.order = [i for _, i in rows]

    def place_unplaced(self) -> None:
        """Whoever has no cell yet, auto-placed in turn order (the screen's start with auto-placement)."""
        for fid in self.order:
            c = self.state.view().by_id[fid]
            if R.needs_cell(c):
                self.state = R.place(
                    self.state, fid, auto_cell(c, self.chars, self.state.defs.grid, self.pl.zones, self.state.sides)
                )

    def bring_wave(self, i: int) -> None:
        """Wave `i` arrives: each fighter joins (fresh, or with its entry's loadout), rolls initiative, is placed."""
        w = self.waves[i]
        OB.wave_came(self.waves, i, self.sc)
        grid = self.state.defs.grid
        for entry in w["fighters"]:
            c = entry_sheet(entry, self.taken)
            fid = R.fid(c)
            if fid in self.state.present:
                continue  # a sheet already in the fight doesn't come in twice
            status = R.preset_status(c, entry)  # the entry's loadout, if it has one
            self.state = SS.joined_state(self.state, c, R.fresh_status(c) if status is None else status)
            if entry.get("side"):
                self.state = self.state.replace(sides={**self.state.sides, fid: entry["side"]})
            if entry.get("lethality"):
                self.lethal[fid] = entry["lethality"]
            if entry.get("attitude"):
                self.attitudes[fid] = entry["attitude"]
            if goal := OB.goal_for(entry, self.state.sides.get(fid), self.pl.objectives, fixed=R.fixed(c)):
                self.goals[fid] = goal
            live = self.state.view().by_id[fid]
            _, self.keys[fid] = roll_initiative(live, self.dice)
            self.order, self.turn = slot_in_order(self.order, self.keys, fid, self.turn)
            zones, sides = self.pl.zones, self.state.sides

            def by_exit(c: dict, free: list, zones: dict = zones, sides: dict = sides) -> tuple | None:
                return entry_cell(c, free, self.chars, grid, zones, sides)

            cell = wave_cell(entry, live, self.chars, grid, fallback=by_exit)
            if cell is None:
                cell = auto_cell(live, self.chars, grid, zones, sides)
            self.state = R.place(self.state, fid, cell)
            self.record(fid)
            self.arrived[fid] = self.sc.round

    def tick(self, ended_turn: str | None = None, *, round_started: bool = False) -> bool:
        """The waves due come in, then the objectives are checked; True when an outcome ended the fight."""
        chars = self.chars
        by_id = {R.fid(c): c for c in chars}
        ended = by_id.get(ended_turn) if ended_turn else None
        grid = self.state.defs.grid
        for i in OB.due_waves(
            self.waves, chars, self.state.sides, self.sc, ended_turn=ended, round_started=round_started, grid=grid
        ):
            self.bring_wave(i)
        chars = self.chars
        ended = next((c for c in chars if R.fid(c) == ended_turn), None) if ended_turn else None
        self.outcome = OB.check_outcome(self.pl.objectives, chars, grid, self.state.sides, self.sc, ended_turn=ended)
        return self.outcome is not None

    def leave(self, fid: str, *, how: str = "fled") -> None:
        """`fid` leaves: off the map, out of the scene and the turn order (the screen's remove_fighter()).

        `how`: `fled`; `finished`, a runner who finished (obstacle-courses), not counted as fled; `split`, a fighter who
        split apart (creature-split): beaten, its record marked `split`.
        """
        c = self.state.view().by_id[fid]
        if how == "fled":
            self.sc.flee(c, self.state.sides)
            self.record(fid)["fled"] = True
        elif how == "split":
            self.sc.split_off(c, self.state.sides)
            self.record(fid)["split"] = True
        else:
            self.record(fid)["finished"] = self.sc.round
        scene = self.state.thaw()
        R.leave_grid(scene.by_id[fid])
        for o in scene.fighters:
            if o is not scene.by_id[fid]:
                R.forget_target(o, fid)
        st = scene.freeze()
        self.state = st.replace(
            present=st.present - {fid}, grapples=tuple(g for g in st.grapples if fid not in (g["holder"], g["held"]))
        )
        idx = self.order.index(fid)
        self.order.pop(idx)
        if idx < self.turn:
            self.turn -= 1
        elif idx == self.turn and self.order:
            if idx >= len(self.order):  # the last in the order left: the order wraps
                self.round_due = True
            self.turn %= len(self.order)

    def take_turn(self, picker: Callable[..., AI.Move] | None) -> tuple[bool, bool]:
        """The current fighter's turn (the dead skip it, with no upkeep).

        (an outcome ended the fight, the order already points at the next fighter: a flight).
        """
        fid = self.order[self.turn]
        if R.dead(self.state.view().by_id[fid]):
            return False, False
        before = self.hp_now()
        self.state, ev = AI.play_turn(
            self.state, fid, self.dice, self.lethal, picker=picker, attitudes=self.attitudes, goals=self.goals
        )
        self.note_hp(before, fid)
        if ev is not None and ev.action:
            self.record(fid)["used"][ev.action] += 1
        if ev is not None and ev.has(EV.Fled):
            self.leave(fid)
            return self.tick(), True
        me = self.state.view().by_id.get(fid)
        if me is not None and OB.finishing(self.pl.objectives, me, self.state.sides, self.sc, self.state.defs.grid):
            OB.finish_runner(self.sc, me, self.state.sides)  # over the line: off the map, the next one up
            self.leave(fid, how="finished")
            return self.tick(), True
        if self.split_up(ev, fid):  # the actor split apart: the order already points at the next one
            return self.tick(), True
        return self.tick(ended_turn=fid), False

    def split_up(self, ev: EV.Outcome | None, actor: str) -> bool:
        """The turn's splits (creature-split), before the waves and objectives; True when `actor` was one of them.

        Whoever has a `split` and is down or dead now splits (a skipped turn's outcome is not kept, so the state is
        read), in the order of the turn's `Split` events first: the parent leaves (`split`) and each piece is made in
        memory (spawn()), joins with the parent's side, lethality, attitude and goal, rolls initiative, is slotted in
        and placed where SP.child_cells() puts it (one with no room doesn't come).
        """
        if not any(c.get("split") for c in self.chars):
            return False
        down = [R.fid(c) for c in self.chars if c.get("split") and (R.st(c)["hp"] <= 0 or R.dead(c))]
        said = [e.who for e in ev.of(EV.Split)] if ev is not None else []
        actor_left = False
        for fid in dict.fromkeys([*(i for i in said if i in down), *down]):
            actor_left = fid == actor or actor_left
            self.split_one(fid)
        return actor_left

    def split_one(self, fid: str) -> None:
        """split_up() for one parent: it leaves, its pieces come in."""
        c = self.state.view().by_id[fid]
        grid = self.state.defs.grid
        parent, side = SP.footprint(c), R.side_of(c, self.state.sides)
        lethal, attitude, goal = self.lethal.get(fid), self.attitudes.get(fid), self.goals.get(fid)
        self.leave(fid, how="split")
        try:
            ids = SP.pieces(c["split"], R.creature_template)
            cells = SP.place_pieces(parent, ids, grid, self.chars)
        except SystemExit:
            return  # a piece names no template (the lint says so)
        for cid, cell in zip(ids, cells, strict=True):
            if cell is None:
                continue
            sheet = spawn(cid, self.taken)
            i = R.fid(sheet)
            self.state = SS.joined_state(self.state, sheet, R.fresh_status(sheet))
            if side is not None:
                self.state = self.state.replace(sides={**self.state.sides, i: side})
            for given, table in ((lethal, self.lethal), (attitude, self.attitudes), (goal, self.goals)):
                if given:
                    table[i] = given
            _, self.keys[i] = roll_initiative(self.state.view().by_id[i], self.dice)
            self.order, self.turn = slot_in_order(self.order, self.keys, i, self.turn)
            self.state = R.place(self.state, i, cell)
            self.record(i)
            self.arrived[i] = self.sc.round

    def advance(self) -> None:
        """The next fighter in the order; wrapping to the first one makes a new round due."""
        self.turn = (self.turn + 1) % len(self.order)
        if self.turn == 0:
            self.round_due = True

    def stalled(self) -> bool:
        """The screen's end with no outcome: one fighter or none left alive, or nobody able to act ever again.

        A course (a `finish` objective) goes on with one runner (the screen's too_few()).
        """
        alive = [c for c in self.chars if not R.dead(c) and not R.fixed(c)]
        course = any(o.get("type") == "finish" for o in self.pl.objectives)
        few = not alive or (len(alive) == 1 and not course)
        return few or not any(R.st(c)["hp"] > 0 for c in self.chars if not R.fixed(c))


def play(
    pl: Playout, dice: D.Dice, *, picker: Callable[..., AI.Move] | None = None, max_rounds: int = MAX_ROUNDS
) -> dict:
    """Scenario `pl` played to its outcome by the AI on every side, with `dice` (the same seed, the same result).

    Initiative, rounds counted as the fight screen counts them, the waves when due, the objectives after every played
    or skipped turn and at each round's start, every turn by AI.play_turn() (the best-valued move, no lookahead;
    `picker` to replace it) with each fighter's lethality, style and attitude. Returns {result (the party's: win,
    lose, or draw with no outcome by the end of round `max_rounds`), outcome, rounds, fighters: {id: record},
    initiative: {id: sort key}, arrived: {id: round} (the waves' fighters)} (records: the module docstring).
    """
    run = _Run(pl, dice)
    run.roll_order()
    run.place_unplaced()
    run.sc.start(run.chars, run.state.sides)
    for c in run.chars:
        run.record(R.fid(c))
    with AI.situation():
        while True:
            if run.round_due:
                run.round_due = False
                if run.sc.round >= max_rounds:
                    break
                run.sc.round += 1
                if run.tick(round_started=True):
                    break
            if not run.order or run.stalled():
                break
            ended, moved_on = run.take_turn(picker)
            if ended:
                break
            if not moved_on:
                run.advance()
    return finish(run)


def finish(run: _Run) -> dict:
    """A run's result: the party's result, the outcome, the rounds and every fighter's record at the end."""
    for fid, s in run.state.fighters.items():
        rec = run.record(fid)
        rec["max_hp"] = s.get("max_hp", 1) or 1
        rec["knockdowns"] = s.get("knockdowns", 0)
        rec["dead"] = R.dead_status(s)
        rec["hp"] = 0 if rec["dead"] else max(0, s["hp"])
        rec["out_cold"] = not rec["dead"] and "unconscious" in s["conditions"]
        if rec["dead"]:
            rec["down"] = True
    result = DRAW if run.outcome is None else C.step_result(run.outcome, run.pl.side)
    return {
        "result": result,
        "outcome": run.outcome,
        "rounds": run.sc.round,
        "fighters": run.records,
        "initiative": dict(run.keys),
        "arrived": dict(run.arrived),
    }


# ---------------------------------------------------------------------------- skirmish (the ratings' group fight)


def out_of_it(c: dict) -> bool:
    """Out of a skirmish: down, dead or out cold."""
    s = R.st(c)
    return R.dead(c) or s["hp"] <= 0 or "unconscious" in s["conditions"]


def skirmish(
    sides: Sequence[Sequence[dict]],
    seed: int,
    pool: list[dict],
    *,
    grid: dict | None = None,
    env: Iterable[str] = (),
    max_turns: int | None = None,
) -> dict:
    """A fight between two sides of fresh copies, any size, on the arena (or `grid`), and how it went.

    Each side stands on a column, the two SKIRMISH_GAP cells apart, its members spread from the centre row (one up,
    one down, ...), the columns swapped every other seed; initiative order; each turn by the duel's AI under neutral
    styles and aggressive attitudes; a side is out when every member is down, dead, out cold or fled (a win for the
    other). No end within `max_turns` (default SKIRMISH_TURNS times the fighters over two) is a draw. Returns {winner:
    0|1|None, how, turns, dealt, taken (side 0's), used (a Counter of side 0's actions), own_turns (side 0's)}.
    """
    dice = D.Dice(seed)
    grid = grid if grid is not None else R.default_grid()
    state, team, acts = _skirmish_start(sides, seed, pool, grid, env)
    fighters = [state.defs.sheets[f] for f in team]
    side_of = dict(state.sides)
    order = sorted(
        fighters,
        key=lambda c: (dice.roll("initiative", c) + R.initiative_of(c), dice.tiebreak("initiative", c)),
        reverse=True,
    )
    order_ids = [R.fid(c) for c in order]
    limit = max_turns if max_turns is not None else SKIRMISH_TURNS * max(1, len(fighters) // 2)
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    gone: set[str] = set()
    picker = _skirmish_picker(env, side_of)
    with AI.situation(), AI.neutral_styles(), AI.all_aggressive():
        for turn in range(limit):
            fid = order_ids[turn % len(order_ids)]
            if fid in gone:
                continue
            res["turns"] = turn + 1
            before = {i: s["hp"] for i, s in state.fighters.items()}
            foes = [f for f, t in team.items() if t != team[fid] and f not in gone]
            state, ev = AI.play_turn(state, fid, dice, acts=acts[fid], picker=picker, targets=foes)
            lost = {i: max(0, before[i] - s["hp"]) for i, s in state.fighters.items()}
            if ev is not None and team[fid] == 0:
                res["used"][ev.action] += 1
                res["own_turns"] += 1
                res["dealt"] += sum(v for i, v in lost.items() if team[i] == 1)
            res["taken"] += sum(v for i, v in lost.items() if team[i] == 0 and team[fid] == 1)
            if ev is not None and ev.has(EV.Fled):
                gone.add(fid)
                state = state.replace(present=state.present - {fid})
            view = state.view().by_id
            for t in (0, 1):
                if all(f in gone or out_of_it(view[f]) for f, tt in team.items() if tt == t):
                    res["winner"] = 1 - t
                    res["how"] = "fled" if any(f in gone for f, tt in team.items() if tt == t) else "out"
                    break
            if res["winner"] is not None:
                break
    return res


def _skirmish_start(
    sides: Sequence[Sequence[dict]], seed: int, pool: list[dict], grid: dict, env: Iterable[str]
) -> tuple[FightState, dict[str, int], dict[str, list]]:
    """A skirmish's opening state: fresh copies (their own actions kept) on their columns; (state, team, actions)."""
    team: dict[str, int] = {}
    fighters, acts = [], {}
    names = B.numbered([c["name"] for side in sides for c in side])
    k = 0
    for i, side in enumerate(sides):
        for c in side:
            f = B.fighter(c, names[k], fid=f"s{i}_{R.file_slug(names[k])}")
            f["actions"] = copy.deepcopy(c.get("actions", []))  # its own actions (rating.fresh())
            k += 1
            team[R.fid(f)] = i
            fighters.append(f)
            acts[R.fid(f)] = AI.actions_for(f, pool)
    side_of = {fid: f"side{t}" for fid, t in team.items()}
    state = R.new_state(R.make_defs(fighters, grid), [R.fid(f) for f in fighters])
    state = state.replace(sides=side_of, env=frozenset(env))
    sx, sy = R.start_cell(grid)
    cols = (sx, sx + SKIRMISH_GAP) if seed % 2 == 0 else (sx + SKIRMISH_GAP, sx)
    scene = state.thaw()
    for i in range(len(sides)):
        mine = [scene.by_id[f] for f, t in team.items() if t == i]
        for j, c in enumerate(mine):
            dy = (j + 1) // 2 * (1 if j % 2 else -1)
            R.place_scene(c, free_near(c, (cols[i], sy + dy), scene.fighters, grid), scene.fighters, grid)
    return scene.freeze(), team, acts


def free_near(c: dict, cell: tuple[int, int], chars: Sequence[dict], grid: dict) -> tuple:
    """`cell` when `c` can stand there, else the nearest cell it can (ties by row, then column)."""
    if not R.place_problem(c, cell, chars, grid):
        return cell
    free = [x for x in grid["cells"] if not R.place_problem(c, x, chars, grid)]
    return min(free, key=lambda x: (R.cell_dist(x, cell), x[1], x[0]))


def _skirmish_picker(env: Iterable[str], sides: dict) -> Callable[..., AI.Move]:
    """The duel's picker (moves(), then choose()) with the skirmish's scene tags and sides."""
    tags = set(env)

    def pick(actor: dict, foes: list, acts: list, scene: list, grid: dict, dice: D.Dice) -> AI.Move | None:  # noqa: PLR0917  the picker protocol
        opts = AI.moves(actor, foes, acts, tags, scene, sides=sides, grid=grid)
        return AI.choose(opts, actor, dice, scene, sides, grid=grid) if opts else None

    return pick
