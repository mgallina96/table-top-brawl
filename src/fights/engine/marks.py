"""Ground marks: the blood and scorch a fight leaves on the floor, display only (map-effects).

`stain(before, after, outcome, command)` turns one turn's events into the marks it leaves, added to `after.marks`.
The session calls it after every `act` and `upkeep`, on the play path and in its replay table alike, so a replayed,
undone or forked fight has the same marks. The rules never read them.

A mark is a record `{"at": cell, "kind": k, "seed": n, "round": r}` (`r` the state's round, `round_of()`), plus
`"dir": (dx, dy)` for the DIRECTED kinds and `"origin": cell` for an area's `scorch`, and `"blood": "#rrggbb"` for a
blood mark of a fighter whose sheet names their blood's colour (`blood_of()`; none: the tileset's). The gore kinds
(gore-effects: GORE_KINDS) are made the same way, whatever the gore flag, and carry their gore fields (`cut`, `over`,
`gore`, `left`, `tone`); only the web client draws them, and only with the flag on. A `stain` (STAINING) lies on a
partial cover a spray or lumps reached, even a blocking one, and is drawn only as that cover glyph's stain, never on
the floor. A `scuff` lies on the cell before a wall a push or a slide stopped a fighter at (`dir` toward the wall),
whatever the gore flag: neither flat map draws it, only the 3D view, on the wall (web-map-3d). `bursts()` gives a
turn's brief effects (a crack, dust), which leave no mark. In a state the cells are the engine's (tuples,
`R.to_cell()`); in `fight.state` they are as files write them (`record()`, `from_record()`). The list is in the order
the marks were made, the newest last. Marks only stack: a new one is appended whatever its cell holds and none is
ever dropped, so the list only grows (the web sends it by appending, web-mapview).
"""

from __future__ import annotations

import zlib
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import events as EV
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from fights.engine.state import Command, FightState

GORE_KINDS = ("lumps", "smear", "track", "splash", "splat", "debris", "charred", "smudge", "stain")  # gore-effects
STAINING = ("spray", "lumps")  # the kinds that stain a partial cover they land on or point at (a `stain` mark)
KINDS = ("drip", "blood", "spray", "pool", "scorch", "singe", "etch", "scuff", *GORE_KINDS)
ETCHES = {"acid": "etch"}  # the mark a dried spill leaves on each of its cells, by its kind (spills)
HEAVY_SHARE = 4  # a hit that takes a quarter of the target's HP or more sprays: amount * HEAVY_SHARE >= max_hp
MAX_SHARE = 4.0  # a spray's `share` (the hit's damage over the target's max HP) is capped here: past it, all alike
FIRE = "burning"
DIRECTED = ("drip", "spray", "lumps", "smear", "track", "splash", "smudge", "scuff")  # the kinds that carry a `dir`
LUMP_SHARE = 0.25  # a kill this share of max HP past the death line (and LUMP_MIN HP) throws lumps
LUMP_MIN = 2
TRACK_CELLS = 4  # the cells a walker tracks blood over after stepping in a pool
STEPS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))  # a smudge's dir, by its seed
BLOOD = "blood"  # the default material (vocab.GORE_MATERIALS)
CUTS = {"slashing": "slash", "piercing": "stab"}  # a spray's `cut` by the hit's largest physical part
PHYSICAL = ("blunt", "slashing", "piercing")
_STEP_KEYS = ("cond", "condition", "conditions", "inflicts")  # where an action's steps name a condition they give


def seed_of(no: int, cell: Sequence[int], kind: str, copy: int = 0) -> int:
    """A mark's seed: zlib.crc32 of "{no}:{x}:{y}:{kind}" (stable for a log, different from one turn to the next).

    `copy` k >= 1 is the k-th further mark of the kind on the cell in one stain() call: it hashes
    "{no}:{x}:{y}:{kind}:{k}", so stacked copies draw differently.
    """
    key = f"{no}:{cell[0]}:{cell[1]}:{kind}"
    return zlib.crc32((f"{key}:{copy}" if copy else key).encode())


def _whole(n: object) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def round_of(state: FightState) -> int:
    """The state's round, as its marks are stamped: `scenario["round"]` when an int >= 1, else 0."""
    sc = state.scenario
    r = sc.get("round") if sc is not None and hasattr(sc, "get") else None
    return r if _whole(r) and r >= 1 else 0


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


def gore_of(state: FightState, fid: str | None) -> dict:
    """The `gore` a blood mark of `fid`'s carries: {"gore": material} when their sheet's isn't blood, else {}."""
    sheet = state.defs.sheets.get(fid) if fid is not None else None
    material = sheet.get("gore") if isinstance(sheet, dict) else None
    return {"gore": material} if isinstance(material, str) and material and material != BLOOD else {}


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


def _prone(status: Mapping) -> bool:
    conds = status.get("conditions") or {}
    return "prone" in conds or "down" in conds or "unconscious" in conds


def _cut(parts: Sequence[tuple[str, int]], *, crit: bool) -> dict:
    """A spray's `cut`: slash when the hit's largest physical part is slashing, stab when piercing and a crit."""
    physical = [(n, kind) for kind, n in parts if kind in PHYSICAL]
    if not physical:
        return {}
    cut = CUTS.get(max(physical, key=lambda p: p[0])[1])
    if cut == "slash" or (cut == "stab" and crit):
        return {"cut": cut}
    return {}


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


def struck_areas(
    before: FightState, outcome: EV.Outcome, command: Command | None
) -> list[tuple[EV.AreaStruck, dict, tuple | None, bool]]:
    """Each `AreaStruck` of a turn with the action that struck it, its aim and whether a death action did (in order).

    The turn's own areas are its command's action (an area of several hits: one per shell, each at its HitBegins'
    aim); after a `LastAct` the area is that death action's (death-actions: found by id on the dead fighter, no aim).
    An area whose action can't be found is left out; an upkeep (`command` None) strikes only death actions.
    """
    out = []
    action = command.action if command is not None else None
    shell_aim = command.aim if command is not None else None
    dying = False
    for e in outcome.events:
        if isinstance(e, EV.HitBegins) and command is not None:
            shell_aim = e.aim if e.aim is not None else command.aim
        if isinstance(e, EV.LastAct):
            action, shell_aim, dying = e.action, None, True
        if isinstance(e, EV.AreaStruck) and action is not None:
            a = action_of(before, e.actor, action)
            if a is not None:
                aim = tuple(shell_aim) if e.shape in AIMED_SHAPES and shell_aim is not None else None
                out.append((e, a, aim, dying))
    return out


def fire_areas(before: FightState, outcome: EV.Outcome, command: Command | None) -> tuple[FireArea, ...]:
    """The fiery areas of a turn (web-fire-areas): each `AreaStruck` whose action is fiery (fiery(), on `before`).

    An area of several hits strikes once per shell, each at its own aim (multi-hit-actions): one area each, in order.
    A death action's area (death-actions) is fiery by its own steps only (struck_areas()).

    Each carries the action's `light` (lighting-config). `before` is the state the turn was played from (a lobbed
    bottle is held only there); `command` the turn's (None: an upkeep, which strikes only death actions).
    """
    out = []
    for e, a, aim, dying in struck_areas(before, outcome, command):
        if names_fire(a) if dying else fiery(before, e.actor, a):
            light = a.get("light") if isinstance(a.get("light"), dict) else None
            out.append(FireArea(e.shape, tuple(e.origin), tuple(tuple(c) for c in e.cells), aim, light))
    return tuple(out)


class SprayArea(NamedTuple):
    """An area a turn coated with a spill (spill_areas(), spills): what it spat, from where, over which cells.

    `kind` the spill's (acid); `origin` and `cells` the area's (engine cells), `aim` the cell a cone or a line was aimed
    at (None for a burst or an `around`).
    """

    kind: str
    shape: str
    origin: tuple
    cells: tuple
    aim: tuple | None


def spill_kind(state: FightState, actor: str, action: object) -> str | None:
    """The kind of the spill `actor`'s action lays (its first `spill` step's, in `always`), None without one."""
    a = action_of(state, actor, action) or {}
    return next((p["kind"] for p in a.get("always") or () if isinstance(p, dict) and p.get("step") == "spill"), None)


def spill_areas(before: FightState, outcome: EV.Outcome, command: Command | None) -> tuple[SprayArea, ...]:
    """The areas of a turn whose action lays a spill (spills: the spray a host draws), one per `AreaStruck` in order.

    As fire_areas(): `before` is the state the turn was played from, `command` the turn's (None: an upkeep: only
    death actions). Each shell of an area of several hits is one, at its own aim.
    """
    out = []
    for e, a, aim, _ in struck_areas(before, outcome, command):
        if (kind := spill_kind(before, e.actor, a)) is not None:
            out.append(SprayArea(kind, e.shape, tuple(e.origin), tuple(tuple(c) for c in e.cells), aim))
    return tuple(out)


class Overkill(NamedTuple):
    """How far past death a hit's kill went (overkills()): HP past the death line over max HP, and the killing hit's
    largest damage type (None: it had none).
    """  # noqa: D205  the summary is one sentence over two lines

    share: float
    harm: str | None = None


def share_of(n: float, max_hp: int) -> float:
    """`n` HP over `max_hp`, two decimals, as a mark's `over` carries it (0 without a max HP)."""
    return round(n / max_hp, 2) if max_hp > 0 else 0.0


class _Body(NamedTuple):
    """One a hit of the turn took past the death line: the HP past it so far, their max HP, that hit's main harm."""

    over: float
    max_hp: int
    harm: str | None


class _Tally:
    """The overkill of one turn's kills, its events given in order: the marks' lumps and `over`, and overkills().

    The hit that takes someone past the death line (R.dead(): -max_hp / 2) waits in `kills` for their `Died`; from then
    on (`bodies`) the action's later blows on the body add to it.
    """

    def __init__(self, before: FightState) -> None:
        self.before = before
        self.hp: dict[str, int] = {}  # each fighter's HP as the turn's hits take it (from `before`)
        self.kills: dict[str, _Body] = {}
        self.bodies: dict[str, _Body] = {}

    def hp_before(self, fid: str) -> int | None:
        """`fid`'s HP before this hit: from `before`, less the turn's earlier damage (None: not known)."""
        if fid not in self.hp:
            hp = _status(self.before, fid).get("hp")
            if not _whole(hp):
                return None
            self.hp[fid] = hp
        return self.hp[fid]

    def damaged(self, e: EV.Damaged) -> bool:
        """Take the damage in: whether it is the hit that kills."""
        hp, kills = self.hp_before(e.who), False
        if e.cause == "hit" and e.amount > 0:
            if (body := self.bodies.get(e.who)) is not None:
                self.bodies[e.who] = body._replace(over=body.over + e.amount)
            line = -e.max_hp / 2  # R.dead(): dead below it
            kills = hp is not None and hp >= line > hp - e.amount
            if kills:  # the HP past the line is the overkill
                harm = max(e.parts, key=lambda p: p[1])[0] if e.parts else None
                self.kills[e.who] = _Body(line - (hp - e.amount), e.max_hp, harm)
        if e.amount > 0 and hp is not None:
            self.hp[e.who] = hp - e.amount
        return kills

    def died(self, who: str) -> _Body | None:
        """`who` died: the hit that killed them, None when no hit did."""
        if (kill := self.kills.pop(who, None)) is not None:
            self.bodies[who] = kill
        return kill


def overkills(before: FightState, outcome: EV.Outcome) -> dict[str, Overkill]:
    """The overkill of everyone a hit killed in the turn played from `before`, by id (the lumps' `over`).

    The action's later blows on the body count. A death no hit caused (bleeding, burning, a hold, a fall) has none.
    """
    tally = _Tally(before)
    for e in outcome.events:
        if isinstance(e, EV.Damaged):
            tally.damaged(e)
        elif isinstance(e, EV.Died):
            tally.died(e.who)
    return {who: Overkill(share_of(b.over, b.max_hp), b.harm) for who, b in tally.bodies.items()}


class _Marks:
    """The marks one turn makes (`made`), from the states before and after it, its outcome and its command.

    A mark on a blocking cell or off the map is not made.
    """

    def __init__(self, before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None) -> None:
        self.before, self.after, self.outcome, self.command = before, after, outcome, command
        self.grid = after.defs.grid
        self.no = after.turns.no if after.turns is not None else 0
        self.round = round_of(after)
        self.copies: dict[tuple, int] = {}  # (file cell, kind): how many this turn has made (seed_of()'s `copy`)
        self.areas = [e for e in EV.without_last_acts(outcome.events) if isinstance(e, EV.AreaStruck)]
        self.fiery = {  # the turn's fiery areas (a death action's too): their scorch (_area())
            id(e)
            for e, a, _, dying in struck_areas(before, outcome, command)
            if (names_fire(a) if dying else fiery(before, e.actor, a))
        }
        self.made: list[dict] = []
        self.crits: set[str] = set()  # the targets of this turn's crits (their damage sprays, _damaged())
        self.tally = _Tally(before)
        self.sprays: dict[str, dict | None] = {}  # the spray of each killing hit, for its `over` (_died())
        self.fallen: dict[str, tuple] = {}  # where each one a hit killed this turn lies (lumps() at the end)

    def add(self, kind: str, cell: Sequence[int] | None, **extra: object) -> dict | None:
        """A mark of `kind` on `cell` with `extra` (none on a blocking cell, off the map or without a cell).

        A `smudge` without a `dir` gets one of STEPS, picked by its seed. A further mark of the kind on the cell in
        this turn gets its own seed (seed_of()'s `copy`). Every mark carries the round (round_of()). A spray or lumps
        (STAINING) also stains the partial cover it lands on or points at (cover()). A `stain` may lie on a blocking
        cell (sandbags block and give cover), never off the map.
        """
        if cell is None:
            return None
        cell = (int(cell[0]), int(cell[1]))
        if cell not in self.grid["cells"] or (kind != "stain" and R.blocking(self.grid, cell)):
            return None
        at = tuple(R.from_cell(cell, self.grid))
        copy = self.copies.get((at, kind), 0)
        self.copies[at, kind] = copy + 1
        seed = seed_of(self.no, at, kind, copy)
        if kind == "smudge" and "dir" not in extra:
            extra = {"dir": STEPS[seed % len(STEPS)], **extra}
        mark = {"at": cell, "kind": kind, "seed": seed, "round": self.round, **extra}
        self.made.append(mark)
        if kind in STAINING:
            self.cover(mark)
        return mark

    def cover(self, mark: dict) -> None:
        """A `stain` on the partial cover (map-effects) `mark` lies on, else the one the cell ahead along its `dir` is.

        It carries the mark's `blood` and `gore`; a wall without `cover` gets none.
        """
        covers = self.grid.get("cover_cells") or {}
        at, d = mark["at"], mark.get("dir") or (0, 0)
        for cell in (at, (at[0] + d[0], at[1] + d[1])):
            if covers.get(cell):
                self.add("stain", cell, **{k: mark[k] for k in ("blood", "gore") if k in mark})
                return

    def where(self, fid: str) -> tuple | None:
        return _where(self.before, self.after, fid)

    def attacker_cell(self) -> tuple | None:
        """Where the actor struck from: the end of their move before the action, else their cell before the turn."""
        actor = self.outcome.actor
        moved = next(
            (e for e in self.outcome.events if isinstance(e, EV.Moved) and e.who == actor and e.phase == "before"), None
        )
        return tuple(moved.to) if moved is not None else _cell(_status(self.before, actor))

    def away(self, target: str, at: Sequence[int]) -> tuple[int, int]:
        """The direction away from what struck `target` on `at`: an area's origin, else the attacker's cell."""
        areas = [a for a in self.areas if target in a.caught]
        return _direction(tuple(areas[0].origin) if areas else self.attacker_cell(), at)

    def spray(self, target: str, **extra: object) -> dict | None:
        """A spray behind `target`, away from the attacker (an area's origin): on their own cell when that blocks."""
        at = _cell(_status(self.before, target)) or self.where(target)
        if at is None:
            return None
        d = self.away(target, at)
        behind = (at[0] + d[0], at[1] + d[1])
        return self.add("spray", at if R.blocking(self.grid, behind) else behind, dir=d, **extra, **self.blood(target))

    def blood(self, fid: str) -> dict:
        """What a blood mark of `fid`'s carries: their own colour (`blood`) and their material (`gore`)."""
        colour = blood_of(self.after, fid) or blood_of(self.before, fid)
        return {**colour, **(gore_of(self.after, fid) or gore_of(self.before, fid))}


def _pools(state: FightState) -> set[tuple]:
    return {tuple(mark["at"]) for mark in state.marks if mark.get("kind") == "pool"}


def _moved(m: _Marks, e: EV.Moved) -> None:
    """On each cell walked: a bleeding walker's drips, a burning one's singes; a prone one's smear (a crawl).

    A walker on their feet splashes into a cell holding a pool (in `before`) and tracks its blood over the next
    TRACK_CELLS cells (`left` 4 to 1): the blood is the pool's, so those marks carry nothing of the walker's.
    """
    s = _status(m.before, e.who)
    prone = _prone(s)
    pools = _pools(m.before) if not prone else set()
    prev = tuple(e.frm)
    left = 0
    for step in e.path:
        cell = tuple(step)
        d = _direction(prev, cell)
        if _bleeding(s):
            m.add("drip", cell, dir=d, **m.blood(e.who))
        if _burning(s):
            m.add("singe", cell)
        if prone:
            m.add("smear", cell, dir=d, **m.blood(e.who))
        elif cell in pools:
            m.add("splash", cell, dir=d)
            left = TRACK_CELLS
        elif left > 0:
            m.add("track", cell, dir=d, left=left)
            left -= 1
        prev = cell


def _damaged(m: _Marks, e: EV.Damaged) -> None:
    """Bleeding: blood; burning: a singe; a heavy hit, or a crit's hit that does damage: a spray (with its `cut`).

    The spray carries `share`, the hit's damage over the target's max HP (at most MAX_SHARE, two decimals): the
    browser draws a harder blow's blood bigger.

    The hit that takes them past the death line is tallied with its overkill (_Tally), which lumps() and _died() turn
    into the lumps and the spray's `over`.
    """
    kills = m.tally.damaged(e)
    if e.cause == "bleeding":
        m.add("blood", m.where(e.who), **m.blood(e.who))
    elif e.cause == FIRE:
        m.add("singe", m.where(e.who))
    elif e.cause == "hit" and e.amount > 0:
        body = m.tally.bodies.get(e.who)  # a later blow of the action on the body of one it killed
        spray = None
        if e.who in m.crits or e.amount * HEAVY_SHARE >= e.max_hp > 0:
            share = round(min(MAX_SHARE, e.amount / e.max_hp), 2) if e.max_hp > 0 else 0.0
            over = {"over": share_of(body.over, e.max_hp)} if body is not None and e.max_hp > 0 else {}
            spray = m.spray(e.who, share=share, **over, **_cut(e.parts, crit=e.who in m.crits))
        if kills:
            m.sprays[e.who] = spray


def _attacked(m: _Marks, e: EV.Attacked) -> None:
    """A crit sprays only through the damage it does (_damaged()): a perfect back-off or a crit grab draws no blood."""
    if e.result == "crit":
        m.crits.add(e.target)


def _died(m: _Marks, e: EV.Died) -> None:
    """A pool where they died, `over` on the killing spray, a char when they burned to death; the lumps wait.

    Nothing for a `kill` step's death. The action's later blows on the body add to the overkill, so lumps() throws the
    lumps for the whole of it once the turn's events are done.
    """
    if m.outcome.has(EV.Damaged, who=e.who, cause=EV.KILL):  # a `kill` step's death leaves no wound
        return
    died = _status(m.after, e.who).get("died_at")
    at = died if died else m.where(e.who)
    m.add("pool", at, **m.blood(e.who))
    if (kill := m.tally.died(e.who)) is not None and at is not None:
        spray, share = m.sprays.get(e.who), share_of(kill.over, kill.max_hp)
        if spray is not None and share > 0:
            spray["over"] = share
        m.fallen[e.who] = at
    if _burning(_status(m.before, e.who)):
        m.add("charred", at)


def lumps(m: _Marks) -> None:
    """The lumps of every kill of the turn far enough past the death line (LUMP_MIN HP and LUMP_SHARE of max HP).

    For its whole overkill: the killing hit's and the later blows' on the body.
    """
    for who, at in m.fallen.items():
        over, max_hp, _ = m.tally.bodies[who]
        if over >= LUMP_MIN and over >= LUMP_SHARE * max_hp:
            m.add("lumps", at, dir=m.away(who, at), over=share_of(over, max_hp), **m.blood(who))


def _dragged(m: _Marks, e: EV.Dragged) -> None:
    """A smear on each cell the dragged fighter was pulled onto, `dir` the step.

    The cells are the dragger's start and their path but its last (the defender follows into the cells they left);
    without the dragger's move, the defender's end cell.
    """
    frm = _cell(_status(m.before, e.who))
    to = _cell(_status(m.after, e.who))
    if frm is None or to is None or frm == to:
        return
    drag = next((x for x in m.outcome.events if isinstance(x, EV.Moved) and x.dragging == e.who and x.path), None)
    cells = [tuple(drag.frm), *(tuple(c) for c in drag.path[:-1])] if drag is not None else [to]
    if to not in cells:
        cells = [to]
    prev = frm
    for cell in cells[: cells.index(to) + 1]:
        if cell != prev:
            m.add("smear", cell, dir=_direction(prev, cell), **m.blood(e.who))
        prev = cell


def _fell(m: _Marks, e: EV.Fell) -> None:
    if e.damage > 0:
        m.add("splat", e.to, **m.blood(e.who))


def _broke(m: _Marks, e: EV.ObjectBroke) -> None:
    """A broken object's bits, `tone` its `debris` colour.

    On the aimed cell when it was thrown in an area, the target's when thrown at or hit someone, else the actor's.
    """
    held = _status(m.before, e.by).get("holding")
    tone = held.get("debris") if isinstance(held, dict) and held.get("name") == e.item else None
    extra = {"tone": tone} if isinstance(tone, str) and tone else {}
    aim = m.command.aim if m.command is not None else None
    target = m.outcome.target
    if m.areas and aim is not None:
        cell = tuple(aim)
    elif target is not None and target != e.by and (at := _cell(_status(m.before, target)) or m.where(target)):
        cell = at
    else:
        cell = m.where(e.by)
    m.add("debris", cell, **extra)


def _struggle(m: _Marks, e: EV.SubmissionProgress | EV.HoldSqueezed) -> None:
    """A smudge under a bleeding held fighter: their blood pushed outward."""
    if _bleeding(_status(m.before, e.who)):
        m.add("smudge", m.where(e.who), **m.blood(e.who))


def _area(m: _Marks, e: EV.AreaStruck) -> None:
    """A fiery area's scorch on each of its cells, with its origin."""
    if id(e) in m.fiery:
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


def _dried(m: _Marks, e: EV.SpillDried) -> None:
    """A dried spill's mark (ETCHES: acid etches the floor) on each of its cells."""
    if (kind := ETCHES.get(e.kind)) is not None:
        for cell in e.cells:
            m.add(kind, cell)


def _walled(grid: dict, cell: Sequence[int], d: tuple[int, int]) -> bool:
    """Whether a wall stops a forced move from `cell` along `d`: the cell ahead blocks (a diagonal: or either step)."""
    if d == (0, 0):
        return False
    ahead = [(cell[0] + d[0], cell[1] + d[1])]
    if d[0] and d[1]:
        ahead += [(cell[0] + d[0], cell[1]), (cell[0], cell[1] + d[1])]
    return any(R.blocking(grid, c) for c in ahead)


def _scuff(m: _Marks, end: Sequence[int] | None, d: tuple[int, int]) -> None:
    """A `scuff` on `end` with `dir` `d` when a wall stopped the fighter there (a fighter in the way is no wall)."""
    if end is not None and _walled(m.grid, end, d):
        m.add("scuff", end, dir=d)


def _pushed(m: _Marks, e: EV.Pushed) -> None:
    """A push stopped short (`blocked`): a scuff on its end, `dir` from its `frm` (else from the pusher's cell)."""
    if e.blocked <= 0:
        return
    end = tuple(e.to) if e.to is not None else m.where(e.who)
    d = _direction(e.frm, end) if e.frm is not None else (0, 0)
    if d == (0, 0):  # no `frm`, or pushed nowhere at all: away from the pusher
        d = _direction(_cell(_status(m.before, e.by)), end)
    _scuff(m, end, d)


def _slid(m: _Marks, e: EV.Slid) -> None:
    """A slide that ends against a wall: a scuff on its last cell, `dir` its last step."""
    if not e.cells:
        return
    end = tuple(e.cells[-1])
    prev = tuple(e.cells[-2]) if len(e.cells) > 1 else _cell(_status(m.before, e.who))
    _scuff(m, end, _direction(prev, end))


SOURCES: dict[type, Callable] = {  # the events that may leave a mark, and how
    EV.Moved: _moved,
    EV.Damaged: _damaged,
    EV.Attacked: _attacked,
    EV.Died: _died,
    EV.AreaStruck: _area,
    EV.ObjectThrown: _thrown,
    EV.ConditionApplied: _caught_fire,
    EV.TerrainEffect: _terrain,
    EV.Dragged: _dragged,
    EV.Fell: _fell,
    EV.ObjectBroke: _broke,
    EV.SubmissionProgress: _struggle,
    EV.HoldSqueezed: _struggle,
    EV.SpillDried: _dried,
    EV.Pushed: _pushed,
    EV.Slid: _slid,
}


def merged(marks: Iterable[dict], new: Iterable[dict]) -> tuple[dict, ...]:
    """`marks` with `new` appended in order: marks stack, none is replaced or dropped, and there is no cap."""
    return tuple(marks) + tuple(new)


def stain(before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None = None) -> tuple:
    """`after.marks` with the marks the turn `before` -> `after` left, in the order of the outcome's events.

    `command` is the turn's (None for an upkeep): an area action's scorch needs its action.
    """
    made, _ = _made(before, after, outcome, command)
    if not made:
        return after.marks
    return merged(after.marks, made)


def mark_hits(before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None = None) -> tuple:
    """The hit each mark stain() appends for the turn belongs to, in its order (web-hit-by-hit).

    1 for the marks of the outcome's first `HitBegins` on, 2 from its second, ...; 0 for those before the first. An
    action of one hit (no `HitBegins`, no `AreaStruck`) has 0 up to its strike's last mark and 2 from what moves
    after it (_after_strike(): a move, a fall, a drag, a trap, a death where a push or a throw lands them),
    so its flash lays the marks of hit 1 and before (build_animation()) and what lands with a later move waits for
    it. Never decreasing, so
    the marks of hits 1 to k are a prefix of the turn's.
    """
    return _made(before, after, outcome, command)[1]


def _after_strike(outcome: EV.Outcome) -> Callable[[object], bool]:
    """mark_hits()'s test of an action of one hit: whether an event, after its strike, is drawn after its flash."""
    moved = {e.who for e in outcome.events if isinstance(e, EV.Pushed | EV.Landed | EV.Fell)}

    def later(e: object) -> bool:
        if isinstance(e, EV.Moved | EV.Fell | EV.Dragged | EV.TerrainEffect):  # a push is no mark: it may come first
            return True
        return isinstance(e, EV.Died) and e.who in moved  # a pool where they land, not where they were struck

    return later


def _made(before: FightState, after: FightState, outcome: EV.Outcome, command: Command | None) -> tuple:
    """stain()'s new marks in order, and mark_hits()'s hit of each."""
    m = _Marks(before, after, outcome, command)
    hits: list[int] = []
    hit = 0
    own = EV.without_last_acts(outcome.events)  # a death action's area isn't the turn's own (death-actions)
    single = not any(isinstance(e, (EV.HitBegins, EV.AreaStruck)) for e in own)
    later = _after_strike(outcome) if single else None
    struck = False
    for e in outcome.events:
        if isinstance(e, EV.HitBegins):
            hit += 1
        if later is not None:
            struck = struck or isinstance(e, EV.Attacked) or (isinstance(e, EV.Damaged) and e.cause == "hit")
            if struck and later(e):
                hit = 2
        if (source := SOURCES.get(type(e))) is not None:
            source(m, e)
            hits += [hit] * (len(m.made) - len(hits))
    lumps(m)  # with the turn's last marks: the overkill is the whole action's
    hits += [hits[-1] if hits else hit] * (len(m.made) - len(hits))
    return m.made, tuple(hits)


class Burst(NamedTuple):
    """A brief gore effect of a turn (bursts()), which leaves no mark.

    `kind` crack or dust, its engine `cell`, `dir` toward what stopped them (dust at a wall; None otherwise), and
    `phase`: ACT_PHASE (with the motion's first action frame) or END_PHASE (with its last frame).
    """

    kind: str
    cell: tuple
    dir: tuple | None
    phase: str


ACT_PHASE, END_PHASE = "act", "end"


def bursts(before: FightState, outcome: EV.Outcome) -> tuple[Burst, ...]:
    """The turn's gore bursts (gore-effects): a crack on a squeeze, dust on a knockdown, a landing, a wall.

    `crack` for a `SubmissionProgress` or a `HoldSqueezed` on the held fighter's cell; `dust` for a `Knockdown` on the
    fighter's cell (both ACT_PHASE), for a `Fell` or a `Landed` on its `to`, and for a `Pushed` with `blocked` over 0
    or a `Slid` whose next cell blocks, on the end cell with `dir` toward the blocker (END_PHASE). One a kind a cell.
    """
    grid = before.defs.grid
    out: list[Burst] = []

    def add(kind: str, cell: Sequence[int] | None, d: tuple | None, phase: str) -> None:
        if cell is None:
            return
        b = Burst(kind, (int(cell[0]), int(cell[1])), d, phase)
        if all((o.kind, o.cell) != (b.kind, b.cell) for o in out):
            out.append(b)

    def at(fid: str | None) -> tuple | None:
        return _cell(_status(before, fid))

    for e in outcome.events:
        if isinstance(e, (EV.SubmissionProgress, EV.HoldSqueezed)):
            add("crack", at(e.who), None, ACT_PHASE)
        elif isinstance(e, EV.Knockdown):
            add("dust", at(e.who), None, ACT_PHASE)
        elif isinstance(e, (EV.Fell, EV.Landed)):
            add("dust", e.to, None, END_PHASE)
        elif isinstance(e, EV.Pushed) and e.blocked > 0:
            end = tuple(e.to) if e.to is not None else at(e.who)
            d = _direction(e.frm, e.to) if e.frm is not None else _direction(at(e.by), end)
            add("dust", end, d, END_PHASE)
        elif isinstance(e, EV.Slid) and e.cells:
            end = tuple(e.cells[-1])
            prev = tuple(e.cells[-2]) if len(e.cells) > 1 else at(e.who)
            d = _direction(prev, end)
            if d != (0, 0) and R.blocking(grid, (end[0] + d[0], end[1] + d[1])):
                add("dust", end, d, END_PHASE)
    return tuple(out)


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
    """The marks a `fight.state` record keeps (`record()` read back); anything but a list reads as none.

    A mark without a whole `round` (an older fight's) reads as round 0.
    """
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
        r = mark.get("round")
        mark["round"] = r if _whole(r) and r >= 0 else 0
        out.append(mark)
    return tuple(out)
