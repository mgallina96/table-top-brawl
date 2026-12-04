"""What a move would do, asked of the rules: the outcome classes of a command and the facts its steps expect.

`expect()` answers for a command on a state, `expect_scene()` for the scene-level arguments the AI works with. The
answer is an `Expectation`: a list of `Case`s with weights that sum to 1. The cases are the ways the move can go (the
actor stopped on the way by a cell effect; a miss; each band of the attack margin between the thresholds `opposed()`
names: any hit, every `min_margin` its steps ask, a crit), each with the `Expect`s its effect steps report for that
margin (`steps.expect()`), damage as an exact distribution. Nothing is rolled and nothing is changed.

The cells a push, a drag or a throw puts the defender on add their `shoved` effects to the cases where they happen,
and the soft ground they land on takes its share of the damage, as `resolve()` does. `expect_cells()` is the same
question for a fighter and some cells (the AI's placement: a cell's enter and stay effects, what a shove would put
someone into). Only what a fighter can know counts: unrevealed hidden traps and spent effects are left out.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine import steps as S
from fights.engine.steps import query as Q
from fights.engine.steps.base import Dist, Expect, dice_dist, shifted
from fights.engine.steps.conditions import condition_facts
from fights.engine.steps.harm import defended_dist

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

    from fights.engine.state import Command, FightState

STOPS = ("prone", "pinned", "unconscious")  # conditions that end a move (and the turn, before the action)
STEP_IN_DIST = 2  # a closing action from this far (cells) steps in before the roll
_ABSENT = object()
STOPPED = "stopped on the way"
BLOW = "blow"  # an Expect's data key: which later hit of an action of several hits it is about (2 and up)
HP_THEN = "hp_then"  # ... and the target's HP that hit was judged at (the earlier hits' expected damage off)
MISS = "miss"
HIT = "hit"
CRIT = "crit"


class Case(NamedTuple):
    """One way the move goes: its chance, the facts its steps expect, and how it is named.

    `hit` and `crit` say whether the attack landed (an automatic action hits); `margin` is the lowest margin of the
    band (None: nothing was rolled).
    """

    weight: float
    events: tuple[Expect, ...]
    label: str
    hit: bool = True
    crit: bool = False
    margin: int | None = None


class Expectation(NamedTuple):
    """The cases of a move (weights sum to 1) and whether a charge's run-up counted."""

    cases: tuple[Case, ...]
    charged: bool = False

    def chance(self, *, hit: bool | None = None, crit: bool | None = None) -> float:
        """The weight of the cases that landed (`hit`) or crit, as asked (stopped cases never land)."""
        return sum(
            c.weight
            for c in self.cases
            if (hit is None or c.hit == hit) and (crit is None or c.crit == crit) and c.label != STOPPED
        )

    def stopped(self) -> float:
        """The weight of the case where the way stops the actor before the action."""
        return sum(c.weight for c in self.cases if c.label == STOPPED)

    def facts(self) -> list[Expect]:
        """What the move is expected to do, over its cases that go on to the action (their weights scaled to sum to 1).

        One `Expect` per (event, on, what, terrain): `p` the chance the fact happens, `dist` the mixture of its
        distributions when it has one, `data` of the first (a condition a miss brings is told apart: `miss` True).
        """
        scale = 1 - self.stopped()
        groups: dict[tuple, list[tuple[float, Expect]]] = {}
        for c in self.cases:
            if c.label == STOPPED or not scale:
                continue
            for e in c.events:
                if e.p:
                    miss = not c.hit and e.event is EV.ConditionApplied  # only a condition is told apart by its list
                    data = e.data or {}
                    key = (e.event, e.on, e.what, data.get("terrain"), miss, data.get(BLOW))
                    groups.setdefault(key, []).append((c.weight / scale * e.p, e))
        out = []
        for (event, on, what, _, miss, _), items in groups.items():
            p = sum(w for w, _ in items)
            mix: dict[int, float] = {}
            for w, e in items:
                for v, q in e.dist:
                    mix[v] = mix.get(v, 0.0) + w * q / p
            data = {**(items[0][1].data or {}), **({"miss": True} if miss else {})}
            out.append(Expect(event, p, tuple(sorted(mix.items())), on, what, data or None))
        return out

    def mean(self, event: type[EV.Event] | str, *, on: str = "target") -> float:
        """The expected number an event of this type stands for (a distribution's mean, else its chance)."""
        total = 0.0
        for c in self.cases:
            for e in c.events:
                if e.event == event and e.on == on:
                    total += c.weight * e.p * (sum(v * q for v, q in e.dist) if e.dist else 1.0)
        return total


# --------------------------------------------------------------------------- cache and positions

_CACHE: ContextVar[dict | None] = ContextVar("expect_memo", default=None)  # inside memo(): stop_chance()


@contextmanager
def memo() -> Iterator[None]:
    """One suggestion's scope: what only depends on the cells and where everyone stands is worked out once."""
    token = _CACHE.set({}) if _CACHE.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _CACHE.reset(token)


@contextmanager
def at(actor: dict, cell: Sequence[int], grid: dict | None = None) -> Iterator[None]:
    """The actor standing on `cell` for a while, the scene's grapples updated to match.

    What the actor would see after moving there, on `grid`: a clinch that the move breaks is gone; the position and
    the grapples are put back as they were.
    """
    sa = R.st(actor)
    pos = sa.get("position", _ABSENT)
    held = list(actor.scene.grapples)
    R.move_to(actor, cell, grid)
    try:
        yield
    finally:
        if pos is _ABSENT:
            sa.pop("position", None)
        else:
            sa["position"] = pos
        actor.scene.grapples[:] = held


@contextmanager
def placed(actor: dict, cell: Sequence[int]) -> Iterator[None]:
    """Only the actor's cell changes, for a moment (no distances: for a question about cells, like a flank)."""
    old = R.st(actor).get("position", _ABSENT)
    R.st(actor)["position"] = list(cell)
    try:
        yield
    finally:
        if old is _ABSENT:
            R.st(actor).pop("position", None)
        else:
            R.st(actor)["position"] = old


def engage_cell(a: dict, actor: dict, target: dict, scene: Sequence[dict], grid: dict | None) -> tuple[int, int] | None:
    """The cell the actor makes the roll from (None when there is no room).

    Where they stand, or for a closing action from 2 cells away the cell it steps into.
    """
    d = R.dist(actor, target, grid)
    if d == STEP_IN_DIST and Q.closing(a) and R.band_between(actor, target, grid) == "apart":
        return R.step_in_cell(actor, target, scene, grid)
    return R.position(actor)


# --------------------------------------------------------------------------- cell effects


def fail_chance(c: dict, eff: dict) -> float:
    """The chance `c` fails a cell effect's check (d10 + the stat against its dc): 1 for an effect without one."""
    chk = eff.get("check")
    if not chk:
        return 1.0
    wet = sum(v for _, v in R.wet_term(c, chk["stat"]))  # slippery: a point less on the check
    return min(1.0, max(0.0, (chk["dc"] - R.stat(c, chk["stat"]) - wet - 1) / 10))


def effect_events(c: dict, eff: dict, *, soft: int = 0) -> list[Expect]:
    """The facts one cell effect brings about for `c`: each condition and the damage, by the chance of a failed check.

    `soft` is what the cell takes off a damage (a `shoved` effect's blow is softer on padded ground).
    """
    p = fail_chance(c, eff)
    if not p:
        return []
    out = [f for cond, _ in R.cond_entries(eff.get("conditions", [])) for f in condition_facts(c, cond, p=p)]
    if eff.get("damage") and (dist := source_dist(c, eff, soft=soft)) is not None:
        out.append(Expect(EV.Damaged, p, dist))
    return out


def source_dist(c: dict, src: dict, *, soft: int = 0) -> Dist | None:
    """What a hold's or a cell effect's parts come to on `c` (None: nothing gets through).

    `soft` comes off the first physical part, with no carry to a later one: an estimate only when a source has two.
    """
    kind = src.get("damage_type") or "blunt"
    parts = [
        (kind, dice_dist(src["damage"])),
        *((x["type"], dice_dist(x["dice"])) for x in src.get("damage_also") or ()),
    ]
    if soft:
        i = next((i for i, (k, _) in enumerate(parts) if k in R.PHYSICAL_DAMAGE), None)
        if i is not None:
            parts[i] = (parts[i][0], shifted(parts[i][1], -soft, floor=0))
    return defended_dist(c, parts)


def fall_events(c: dict, cell: Sequence[int], grid: dict) -> list[Expect]:
    """The facts of a fall from the open air on `cell` (R.fall()): the damage less the soft ground, maybe prone.

    Plus the `shoved` effects of an obstacle that stops the fall and those of the cell it lands on (spikes in a pit),
    as R.fall() records them (R.fall_landing(), the engine's own landing).
    """
    below, n, obstacle, dest = R.fall_landing(cell, c, (), grid)
    dist = defended_dist(c, [("blunt", shifted(dice_dist(f"{n}d{R.FALL_DIE}"), -R.soft_at(dest, grid), floor=0))])
    out = [Expect(EV.Damaged, 1.0, dist)] if dist is not None else []
    out.append(
        Expect(EV.ConditionApplied, fail_chance(c, {"check": {"stat": "AGI", "dc": R.fall_dc(n)}}), what="prone")
    )
    seen: set[int] = set()
    for spot in (below, dest) if obstacle else (dest,):
        for _, eff in R.live_effects(grid, spot, known=True):
            if eff["when"] == "shoved" and id(eff) not in seen:
                seen.add(id(eff))
                out += effect_events(c, eff, soft=R.soft_at(spot, grid))
    return out


def push_events(c: dict, eff: dict, cell: Sequence[int], grid: dict) -> list[Expect]:
    """The facts of a cell effect's `push` on `c` standing on `cell`: the `shoved` effects along the push's way.

    R.push_way() from the cell one step against the direction (as R.effect_push() pushes), with nobody else in the
    way; the cells it puts them on and the wall it ends against, a fall from open air included (cells_events()),
    each at the chance the effect applies (fail_chance()).
    """
    p = fail_chance(c, eff)
    if not p or R.foot(c) > 1:
        return []
    dx, dy = R.PUSH_DIRS[eff["push"]["dir"]]
    cell = tuple(cell)
    with placed(c, cell):
        way = R.push_way((cell[0] - dx, cell[1] - dy), c, eff["push"]["cells"], (c,), grid)
    cells = [*way.cells, way.slam] if way.slam is not None else way.cells
    return [e._replace(p=e.p * p) for e in cells_events(c, cells, "shoved", grid)]


def cells_events(c: dict, cells: Iterable[Sequence[int]], when: str, grid: dict | None) -> list[Expect]:
    """The facts of the known effects of `cells` that apply `when` ("enter", "stay" or "shoved"), each effect once.

    Open air costs the fall from it (`shoved` only). All about `c`, whoever stands there; each carries the name of
    its cell in `data["terrain"]`. A spill on a cell acts at every `when` (entered, shoved onto, or stood in: its check
    as their next turn starts), once a cell.
    """
    if not grid or not R.hazardous(c, grid):
        return []
    out: list[Expect] = []
    seen: set[int] = set()
    air = (grid.get("open_cells") or ()) if when == "shoved" else ()
    for raw in cells:
        cell = tuple(raw)
        here: list[Expect] = []
        if (spill := R.spill_at(c, cell)) is not None:
            here += [
                e._replace(data={**(e.data or {}), "terrain": spill["kind"]}) for e in effect_events(c, spill["effect"])
            ]
        if not grid.get("hazards"):
            out += here
            continue
        for _, eff in R.live_effects(grid, cell, known=True):
            if eff["when"] == when and id(eff) not in seen:
                seen.add(id(eff))
                here += effect_events(c, eff, soft=R.soft_at(cell, grid) if when == "shoved" else 0)
                if eff.get("push"):
                    here += push_events(c, eff, cell, grid)
        if cell in air:
            here += fall_events(c, cell, grid)
        if here:
            name = R.shown_entry(grid, cell)["name"]
            out += [e._replace(data={**(e.data or {}), "terrain": name}) for e in here]
    return out


def expect_cells(state: FightState, who: str, cells: Iterable[Sequence[int]], when: str) -> list[Expect]:
    """The facts of the known effects of `cells` for fighter `who` of `state`, for `when` (enter, stay or shoved).

    The expected conditions and damage of each effect (at the chance of failing its check), and a fall from open air.
    Only what the fighter can know: no unrevealed hidden trap, no spent effect.
    """
    scene = state.ai_view().view()
    c = scene.by_id[who]
    with R.seen_traps(scene.traps):
        return cells_events(c, cells, when, scene.grid)


# --------------------------------------------------------------------------- the way


def stop_chance(actor: dict, to: Sequence[int], scene: Sequence[dict], sides: dict | None, grid: dict) -> float:
    """The chance the way to `to` stops the actor before the action.

    R.move_path(), the destination included: 1 - the product, over the known `enter` effects on it whose conditions
    stop a move (STOPS), each once, of (1 - the chance of failing its check). Cached per suggestion on the actor's
    cell, the destination and everyone's cells.
    """
    key = None
    memo = _CACHE.get()
    if memo is not None:
        key = (
            R.fid(actor),
            R.position(actor),
            tuple(to),
            tuple((R.fid(c), R.position(c), R.can_act(c)) for c in scene),
        )
        hit = memo.setdefault("stop", {})
        if key in hit:
            return hit[key]
    chars = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    way = R.move_path(actor, to, chars, grid, sides) or []
    keep = 1.0
    seen = set()
    for cell in way:
        for _, eff in R.live_effects(grid, cell, known=True):
            if eff["when"] != "enter" or id(eff) in seen:
                continue
            seen.add(id(eff))
            if eff.get("push") or any(c in STOPS for c, _ in R.cond_entries(eff.get("conditions", []))):
                keep *= 1 - fail_chance(actor, eff)
    chance = 1 - keep
    if key is not None:
        memo["stop"][key] = chance
    return chance


# --------------------------------------------------------------------------- the classes


def bands(diff: int, marks: Sequence[int]) -> list[tuple[int, int]]:
    """The margin classes of d10 + a vs d10 + b where a - b = `diff`: (lowest margin, pairs of 100), the miss first.

    A miss is a margin of 0 or less (its "lowest margin" is 0); the first margin above 0 and each mark of `marks`
    (margins above 1, sorted) start a class: D.margin_classes(), the split the exact playouts use too.
    """
    return [(low, n) for low, n, _ in D.margin_classes(diff, tuple(marks))]


def _context(
    actor: dict,
    a: dict,
    target: dict | None,
    obj: dict | None,
    *,
    chars: Sequence[dict],
    sides: dict | None,
    grid: dict,
    **choices: object,
) -> S.StepCtx:
    """The working state of one expectation (no dice, no events): what the steps' expected() read."""
    return S.StepCtx(
        actor=actor,
        a=a,
        target=target,
        obj=obj,
        others=[c for c in chars if c is not actor and c is not target],
        scene=chars,
        grid=grid,
        sides=sides,
        dice=None,
        ev=EV.Events(),
        trail={},
        sa=R.st(actor),
        held=R.st(actor).get("holding"),
        **choices,
    )


def _class_events(ctx: S.StepCtx, *, cost: int) -> tuple[Expect, ...]:
    """What the steps expect in the class `ctx` describes, with the stamina the action costs."""
    out = list(S.expect(ctx))
    if cost:
        out.append(Expect("stamina", 1.0, ((cost, 1.0),), on="self"))
    return tuple(out)


def _classes(
    actor: dict,
    a: dict,
    target: dict,
    obj: dict | None,
    *,
    chars: Sequence[dict],
    sides: dict | None,
    grid: dict,
    run_from: tuple[int, int] | None,
    ct: dict | None,
) -> Expectation:
    """The outcome classes of an action aimed at `target`, from where the actor makes the roll."""
    cost = a.get("cost", 0)
    both = R.position(actor) is not None and R.position(target) is not None
    end = engage_cell(a, actor, target, chars, grid) if both else None
    charged = bool(Q.charge(a) and both and end is not None and R.charge_run(run_from, end, grid))
    if Q.auto(a):
        ctx = _context(
            actor, a, target, obj, chars=chars, sides=sides, grid=grid, hit=True, charged=charged, compel_target=ct
        )
        return Expectation((Case(1.0, _class_events(ctx, cost=cost), HIT),), charged)
    flat = both and end is not None
    with placed(actor, end) if flat else _nothing():
        op = R.opposed_scene(actor, a, target, chars, sides=sides, grid=grid, charged=charged)
    cases = []
    for low, n in bands(op.atk - op.dfn, op.thresholds):
        hit, crit = low > 0, low >= R.CRIT_MARGIN
        ctx = _context(
            actor, a, target, obj, chars=chars, sides=sides, grid=grid,
            hit=hit, crit=crit, margin=low, charged=charged, compel_target=ct,
        )  # fmt: skip
        label = MISS if not hit else CRIT if crit else HIT if low == 1 else f"{HIT} by {low}+"
        cases.append(Case(n / 100, _class_events(ctx, cost=cost), label, hit, crit, low))
    return Expectation(tuple(cases), charged)


@contextmanager
def _nothing() -> Iterator[None]:
    """A `with` that does nothing."""
    yield


def _self_classes(actor: dict, a: dict, obj: dict | None, chars: Sequence[dict], grid: dict) -> Expectation:
    """The classes of an action on oneself: one, or for a scramble the chance of beating every clincher.

    A scramble (`vs_clinchers`) is a contest against each clincher who can act: it works only if it beats them all;
    kept down, nothing else happens and the cost is paid (see R.contest_clinchers()).
    """
    cost = a.get("cost", 0)
    ctx = _context(actor, a, None, obj, chars=chars, sides=None, grid=grid, hit=True)
    done = _class_events(ctx, cost=cost)
    if not Q.vs_clinchers(a):
        return Expectation((Case(1.0, done, HIT),))
    win = 1.0
    for o in R.clinchers(actor, chars):
        ar, dr = R.contest_terms(actor, a, o)
        win *= D.hit_chance(ar.total - dr.total)
    kept = (Expect("stamina", 1.0, ((cost, 1.0),), on="self"),) if cost else ()
    cases = [Case(1 - win, kept, MISS, hit=False), Case(win, done, HIT)]
    return Expectation(tuple(c for c in cases if c.weight))


SHOVES = (EV.Pushed, EV.Dragged, EV.Landed)


def _shoved(
    exp: Expectation,
    actor: dict,
    target: dict,
    a: dict,
    *,
    chars: Sequence[dict],
    grid: dict,
    land: tuple[int, int] | None,
    drag_to: tuple[int, int] | None,
) -> Expectation:
    """The cells a shove puts the defender on, in every class where it happens: their effects, the soft ground."""
    soft_map = grid.get("soft_cells")
    if not (R.hazardous(target, grid) or soft_map) or R.position(target) is None:
        return exp
    shoves = Q.push(a) or Q.drag(a) or Q.landing(a)
    knocks = any(c == "prone" for slot in Q.HIT_LISTS for c, _ in Q.applying(Q.conditions(a, slot)))
    if not shoves and not knocks:
        return exp
    way = R.shove_cells(actor, target, a, chars, grid, land=land, to=drag_to)
    cells = [c for c, slam in way if not slam]
    soft = R.soft_at(cells[-1] if cells else R.position(target), grid) if soft_map else 0
    after = cells_events(target, [c for c, _ in way], "shoved", grid) if shoves else []
    cases = []
    for c in exp.cases:
        moves = any(e.event in SHOVES and e.p for e in c.events)
        prone = any(e.event is EV.ConditionApplied and e.what == "prone" and e.on == "target" for e in c.events)
        events = c.events
        if moves or prone:
            if soft:
                events = tuple(
                    e._replace(dist=shifted(e.dist, -soft, floor=0))
                    if e.event is EV.Damaged and e.on == "target"
                    else e
                    for e in events
                )
            if moves:
                events = (*events, *after)
        cases.append(c._replace(events=events))
    return exp._replace(cases=tuple(cases))


def hit_events(actor: dict, a: dict, *, charged: bool = False) -> tuple[Expect, ...]:
    """What one ordinary hit of `a` does, with nobody in particular to hit: the facts of a margin of 1.

    For judging an action on its own (how hard a fighter can hit, what an action holds its target by): the steps
    that need a defender report nothing.
    """
    if a.get("target", "opponent") == "self":
        return ()
    ctx = _context(
        actor, a, None, None, chars=[actor], sides=None, grid=R.default_grid(), hit=True, margin=1, charged=charged
    )
    return tuple(S.expect(ctx))


def hold_turn(c: dict, scene: Sequence[dict]) -> tuple[tuple[Expect, ...], bool]:
    """What the submission hold on `c` does at the end of each of their turns, and whether it can choke them out.

    The hold's stamina, conditions and damage as the facts `apply_hold_effects()` brings about (all on `c`), and
    whether the holder's action has a pass-out. Nothing for a fighter who isn't locked.
    """
    rel = R.hold_on(c)
    hold = rel["lock"] if rel else None
    if not hold:
        return (), False
    h = hold.get("hold") or {}
    out = []
    if h.get("stamina"):
        out.append(Expect("stamina", 1.0, ((h["stamina"], 1.0),), on="target"))
    out += [Expect(EV.ConditionApplied, 1.0, what=cond) for cond, _ in R.cond_entries(h.get("conditions", []))]
    if h.get("damage") and (dist := source_dist(c, h)) is not None:
        out.append(Expect(EV.Damaged, 1.0, dist))
    holder = next((o for o in scene if R.fid(o) == rel["holder"]), None)
    act = next((a for a in R.all_actions(holder) if a["id"] == hold.get("action")), None) if holder else None
    spec = Q.submission(act) if act else None
    return tuple(out), bool(spec and spec.get("pass_out"))


def expect_death(
    bearer: dict, a: dict, target: dict, scene: Sequence[dict], *, sides: dict | None = None, grid: dict | None = None
) -> Expectation:
    """What the death action `a` of `bearer` would do to `target`, one of those it catches (ai-death-actions).

    As the rules fire it (R.death_opposed(): the die, the action's stat and `to_hit` against the defense from the
    area's origin), on that one defender (R.one_target()): a miss and a band for each margin threshold, each with the
    facts its steps expect, its `always` steps (a spill) included. Draws nothing, changes nothing.
    """
    grid = grid or R.default_grid()
    one = R.one_target(a)
    chars = list(scene) if any(c is bearer for c in scene) else [bearer, *scene]
    op = R.death_opposed(bearer, a, target, grid)
    cases = []
    for low, n in bands(op.atk - op.dfn, op.thresholds):
        hit, crit = low > 0, low >= R.CRIT_MARGIN
        ctx = _context(bearer, one, target, None, chars=chars, sides=sides, grid=grid, hit=hit, crit=crit, margin=low)
        label = MISS if not hit else CRIT if crit else HIT if low == 1 else f"{HIT} by {low}+"
        cases.append(Case(n / 100, _class_events(ctx, cost=0), label, hit, crit, low))
    return Expectation(tuple(cases))


def expect_scene(
    actor: dict,
    a: dict,
    target: dict | None,
    obj: dict | None,
    scene: Sequence[dict],
    *,
    sides: dict | None = None,
    grid: dict | None = None,
    to: Sequence[int] | None = None,
    land: Sequence[int] | None = None,
    ct: dict | None = None,
    run_from: tuple[int, int] | None = None,
) -> Expectation:
    """What `a` would do to `target` (the actor first walking to `to`, if given), as outcome classes.

    The cases: stopped on the way (a known `enter` effect on the way to `to` puts the actor down before the action;
    only when the map has cell effects), then, in what is left, a miss and a band for each margin threshold, with the
    facts the steps expect in each (see the module). `run_from` is the cell the actor started the turn on (a charge's
    run-up), `land` where a throw lands (None: the engine's pick); a drag goes to `to`. Draws nothing, changes nothing.
    """
    grid = grid or R.default_grid()
    if Q.area(a):  # an area, for one of those it catches: the same action on that one defender (R.one_target())
        if target is None:
            return Expectation((Case(1.0, (), MISS, hit=False),))
        a = R.one_target(a)
    chars = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    start = R.position(actor)
    run_from = start if run_from is None else run_from
    own = a.get("target", "opponent") == "self"
    moving = to is not None and start is not None and tuple(to) != start and not Q.move(a) and not Q.drag(a)
    drag_to = tuple(to) if to is not None and Q.drag(a) else None
    land = tuple(land) if land is not None else None
    if own:
        return _self_classes(actor, a, obj, chars, grid)
    first = R.one_hit(a)  # an action of several hits: the first, then the later ones (_later_hits())
    with at(actor, to, grid) if moving else _nothing():
        exp = _classes(actor, first, target, obj, chars=chars, sides=sides, grid=grid, run_from=run_from, ct=ct)
        if target is not None:
            exp = _shoved(exp, actor, target, first, chars=chars, grid=grid, land=land, drag_to=drag_to)
        if target is not None and Q.hits(a) > 1:
            exp = _later_hits(exp, actor, a, target, obj, chars=chars, sides=sides, grid=grid, ct=ct)
    if moving and grid.get("hazards") and (p := stop_chance(actor, to, scene, sides, grid)):
        exp = Expectation(
            (Case(p, (), STOPPED, hit=False), *(c._replace(weight=c.weight * (1 - p)) for c in exp.cases)), exp.charged
        )
    return exp


def _later_hits(
    exp: Expectation,
    actor: dict,
    a: dict,
    target: dict,
    obj: dict | None,
    *,
    chars: Sequence[dict],
    sides: dict | None,
    grid: dict,
    ct: dict | None,
) -> Expectation:
    """`exp` (the first hit's) with what each later hit of `a` adds, on the target as the earlier hits leave them.

    Each later hit (R.later_hit(): no cost, no actor's steps, no charge) is valued on the target with the damage the
    hits before it are expected to deal taken off their HP for a while, and its facts (tagged with their `blow` and
    the HP they were judged at, `hp_then`)
    join every case that goes on to the action: the hits are taken as independent of each other.
    """
    later = R.later_hit(a)
    s = R.st(target)
    hp = s["hp"]
    lost = exp.mean(EV.Damaged)
    extra: list[Expect] = []
    try:
        for k in range(2, Q.hits(a) + 1):
            s["hp"] = hp - round(lost)
            e = _classes(actor, later, target, obj, chars=chars, sides=sides, grid=grid, run_from=None, ct=ct)
            extra += [f._replace(data={**(f.data or {}), BLOW: k, HP_THEN: s["hp"]}) for f in e.facts()]
            lost += e.mean(EV.Damaged)
    finally:
        s["hp"] = hp
    cases = tuple(c if c.label == STOPPED else c._replace(events=(*c.events, *extra)) for c in exp.cases)
    return exp._replace(cases=cases)


def expect(state: FightState, command: Command) -> Expectation:
    """What `command` would do on `state`, as the fighter sees the room (`state` is never changed).

    For an area action, what it would do to the first one it catches (its target, when the command names one).
    """
    scene, actor, target = R._command_scene(state.ai_view(), command, copy_it=False)  # noqa: SLF001  the engine's own
    a = R._command_action(actor, command)  # noqa: SLF001
    obj = R._command_object(state, scene, command)  # noqa: SLF001
    if Q.area(a) and target is None:  # an area: what it does to the first one it catches
        cells = R.area_cells(actor, a, command.aim, scene.grid)
        caught = R.caught_in(actor, cells, R.area_origin(actor, a, command.aim), scene.fighters)
        target = caught[0] if caught else None
    with R.seen_traps(scene.traps):
        return expect_scene(
            actor,
            a,
            target,
            obj,
            scene.fighters,
            sides=scene.sides,
            grid=scene.grid,
            to=command.to,
            land=command.land,
            ct=scene.by_id.get(command.compel_target) if command.compel_target else None,
        )
