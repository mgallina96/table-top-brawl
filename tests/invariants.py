"""The invariants every turn of a fight keeps (openspec/specs/fight-invariants), and the random-fight loop that checks
them after every turn. Shared by the seeded fights of test_simulation.py and the property tests of
test_properties.py: the loop takes the dice (a `Dice`, rolls asked for by name) and a chooser for every other
random decision, so the same loop plays from a seed or from hypothesis draws."""

from __future__ import annotations

import contextlib
import copy
import glob
import json
import random
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine.steps import query as Q

SHEETS = sorted(glob.glob(str(paths.DATA / "fighters" / "*.json")))
OBJECTS = [
    {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]},
    {"name": "chair", "tags": ["heavy", "swingable", "throwable"]},
    {"name": "broken glass", "tags": ["light", "swingable", "sharp"]},
    {"name": "ashtray", "tags": ["light", "throwable"]},
]
GRAPPLE = (  # preference tiers: finish what a pin started, rescue, then set up the next pin
    {"choke", "arm_bar"},
    {"pull_off", "shake_awake"},
    {"pin"},
    {"tackle", "trip", "close_in"},
    {"break_free", "get_up", "scramble_up", "catch_breath", "wait"},  # nobody is out to kill anybody
)


COMPELS = [  # one of each target mode and fallback; shaken off by resist checks or by damage
    migrate_action(
        {
            "id": "goad",
            "name": "goad",
            "category": "dirty",
            "target": "opponent",
            "range": ["apart", "striking", "clinch"],
            "cost": 1,
            "attack": "WIT",
            "defense": "NRV|WIT",
            "compel": {"category": "strike", "target": "actor", "turns": 2, "resist": {"stat": "WIT", "dc": 9}},
        }
    ),
    migrate_action(
        {
            "id": "turn_them",
            "name": "turn them",
            "category": "dirty",
            "target": "opponent",
            "range": ["apart", "striking"],
            "cost": 2,
            "attack": "WIT",
            "defense": "WIT",
            "compel": {
                "category": ["strike", "grapple"],
                "target": "choose",
                "turns": 3,
                "fallback": "skip",
                "resist": {"stat": "NRV", "dc": 8},
            },
        }
    ),
    migrate_action(
        {
            "id": "freeze",
            "name": "freeze",
            "category": "dirty",
            "target": "opponent",
            "range": ["striking"],
            "cost": 1,
            "attack": "WIT",
            "defense": "NRV",
            "compel": {
                "actions": ["guard", "wait"],
                "turns": 2,
                "fallback": "skip",
                "resist": {"stat": "NRV|END", "dc": 10},
                "broken_by_damage": 3,
            },
        }
    ),
]
COMPEL_FIRST = ({"goad", "turn_them", "freeze"},)

HELD_FIELDS = {"name", "tags", "requires", "damage", "damage_stat", "bleeds", "inflicts", "range_mod"}


def fresh(path: str) -> dict:
    """A sheet (a definition) read from `path`, with the id R.load() gives it (the fixtures' stems are not their names)."""
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    c["_id"] = Path(path).stem
    return c


def start(sheets: Sequence[dict], grid: dict | None = None) -> R.FightState:
    """A state of these sheets (each with its `_id`) on `grid`: all present, fresh, on an empty ground, nobody placed."""
    return R.new_state(R.make_defs(sheets, grid or R.default_grid()), [R.fid(c) for c in sheets])


# --------------------------------------------------------------------------- choosers


class RandomChooser:
    """Every random decision of the loop from a random.Random (the seeded fights): the same calls, in the same
    order, as the loop made on its own rng before the chooser existed, so the seeds play the same fights."""

    def __init__(self, rng: random.Random):
        self.rng = rng

    def choice(self, seq: Sequence, label: str = ""):
        return self.rng.choice(seq)

    def chance(self, p: float, label: str = "") -> bool:
        return self.rng.random() < p

    def sample(self, seq: Sequence, k: int, label: str = "") -> list:
        return self.rng.sample(seq, k)


# --------------------------------------------------------------------------- checks


def views(state: R.FightState, ids: Sequence[str]) -> list:
    """Read-only views of the fighters `ids` of `state` (what the checks read)."""
    return state.view(ids).fighters


def place_everyone(state: R.FightState, ids: Sequence[str], choose, grid: dict, around=None) -> R.FightState:
    """Put whoever the test didn't place on a random free cell of the map (within 6 cells of `around` when given),
    out of everyone's reach (their sheets record nobody in reach), so every fight is played on the grid."""
    scene = state.thaw(ids)  # only the scene's fighters: others in the session are none of this fight's business
    for c in scene.fighters:
        if R.position(c) is None:
            placed = [o for o in scene.fighters if R.on_grid(o)]
            free = sorted(
                x
                for x in grid["cells"]
                if not R.place_problem(c, x, scene.fighters, grid)
                and all(R.foot_dist(R.square(x, R.foot(c)), R.cells_of(o), stairs=False) >= 2 for o in placed)
                and (around is None or R.cell_dist(x, around) <= 6)
            )
            R.place_scene(c, choose.choice(free, f"{c['name']} starts at"), scene.fighters, grid)
    return scene.freeze()


def check_grid(chars: list, ground: Sequence[dict], grid: dict):
    """Positions are the truth: living fighters' footprints (R.cells_of()) are all on floor cells and never share one,
    no status stores a range, every clinch
    joins two living fighters on adjacent cells (one per pair), the dead have no cell but record where they fell
    (`died_at`, a floor cell: everyone in these fights is placed), the living have no `died_at`; objects on the
    ground lie on floor cells."""
    for o in ground:
        assert o.get("at") is not None and not R.blocking(grid, o["at"]), o
    cells = {}
    for c in chars:
        p = R.position(c)
        died_at = R.st(c).get("died_at")
        if R.dead(c):
            assert p is None, (c["name"], p)
            assert died_at is not None and not R.blocking(grid, tuple(died_at)), (c["name"], died_at)
            continue
        assert died_at is None, (c["name"], died_at)
        assert p is not None, c["name"]
        for x in R.cells_of(c):
            assert not R.blocking(grid, x), (c["name"], p, x)
            assert x not in cells, (c["name"], cells.get(x), x)
            cells[x] = c["name"]
        assert not set(R.st(c)) & set(R.LEGACY_GRAPPLE_KEYS), (c["name"], sorted(R.st(c)))
        for o in chars:
            if o is not c and not R.dead(o):
                assert R.band_between(c, o, grid) == R.band_between(o, c, grid)
                if R.clinch_between(c, o):
                    assert R.dist(c, o, grid) == 1 and R.band_between(c, o, grid) == "clinch", (c["name"], o["name"])
    if chars:
        check_grapples(chars, grid)


def check_grapples(chars: list, grid: dict) -> None:
    """The grapple relations of the scene: well-formed, between living placed fighters, at most one clinch per pair,
    every pin and hold inside a clinch, at most one pin and one hold per held fighter."""
    by = {R.fid(c): c for c in chars}
    pairs, pinned, held = set(), set(), set()
    for g in chars[0].scene.grapples:
        assert g["kind"] in R.GRAPPLE_KINDS and g["holder"] != g["held"], g
        if g["holder"] not in by or g["held"] not in by:
            continue  # a grapple with someone outside this look is judged by that look
        pair = frozenset((g["holder"], g["held"]))
        a, b = by[g["holder"]], by[g["held"]]
        assert not R.dead(a) and not R.dead(b) and R.dist(a, b, grid) == 1, g
        if g["kind"] == "clinch":
            assert pair not in pairs, g
            assert set(g["while_out"]) <= pair, g
            pairs.add(pair)
        elif g["kind"] == "pin":
            assert g["held"] not in pinned, g
            pinned.add(g["held"])
        else:
            assert g["held"] not in held and g["progress"] >= 1, g
            assert g["lock"] is None or {"action", "name", "escape_penalty", "hold"} <= set(g["lock"]), g
            held.add(g["held"])
    for g in chars[0].scene.grapples:
        if g["kind"] != "clinch":
            assert frozenset((g["holder"], g["held"])) in pairs or g["holder"] not in by or g["held"] not in by, g


def as_outcome(out: object) -> EV.Outcome:
    """The `Outcome` of an outcome or of a `Rec` (conftest.rec(): the record with its outcome in `.out`)."""
    return getattr(out, "out", out)


def narrator_text(out: EV.Outcome, chars: list, grid: dict | None = None) -> str:
    """The summary with what may carry digits or "turn" removed: the sheet author's prose ("2 a.m."), the move's
    name ("turn them against"), the fighters' names and the map's feature names ("the turnstile"; "a pillar" also
    as "the pillar" / "another pillar")."""
    out = as_outcome(out)
    grid = grid or R.default_grid()
    text = N.summary(out)
    if desc := out.narration or out.description:
        text = text.replace(f" ({desc})", "")
    for landed in (out.narration_crit, out.narration_hit):
        text = text.replace(landed, "") if landed else text
    if out.action_name:
        text = text.replace(out.action_name, "")
    feats = set()
    for name in grid.get("legend_names", []):
        feats.add(name)
        art, _, rest = name.partition(" ")
        if art.lower() in ("a", "an") and rest:
            feats |= {f"the {rest}", f"another {rest}"}
    words = {c["name"] for c in chars} | set(out.names.values()) | feats
    for name in sorted(words, key=len, reverse=True):
        text = text.replace(name, "") if name else text
    return text


def check_parts(out: EV.Outcome) -> None:
    """Every roll of the outcome carries its parts, and they add up: an action's or a contest's attack and defense, a
    check's roll, a cell effect's or a fall's check. The die comes first, and no term is 0 (the record leaves zeros
    out)."""
    out = as_outcome(out)

    def adds_up(parts, total):
        assert parts and parts[0][0] == "d10" and 1 <= parts[0][1] <= 10, parts
        assert all(len(p) == 2 and isinstance(p[0], str) and p[1] for p in parts[1:]), parts
        assert sum(v for _, v in parts) == total, (parts, total)

    for e in out.events:
        if isinstance(e, (EV.Attacked, EV.Contested)):
            adds_up(e.attack.parts, e.attack.total)
            adds_up(e.defense.parts, e.defense.total)
        elif isinstance(e, EV.Checked):
            adds_up(e.roll.parts, e.roll.total)
        elif isinstance(e, (EV.TerrainEffect, EV.Fell)) and e.check:
            adds_up(e.check["parts"], e.check["roll"])


def check_status(c, by: dict) -> None:
    """One fighter's status: stamina and HP in bounds, down exactly at 0 HP, conditions well-formed, pins and holds
    inside a clinch with a holder who can act, compulsions carrying their spec, held objects in the object shape."""
    s = R.st(c)
    assert 0 <= s["stamina"] <= s["max_stamina"], (c["name"], s["stamina"])
    assert s["hp"] <= s["max_hp"]
    for k, v in s["conditions"].items():
        assert k in R.CONDITIONS
        if k in R.STACKING:
            assert isinstance(v, list) and v and all(isinstance(t, int) and t >= 1 for t in v), (k, v)
        else:
            assert v is None or (isinstance(v, int) and v >= 1), (k, v)
    assert not (R.has(c, "wet") and R.has(c, "burning")), (c["name"], s["conditions"])  # the cancel rule
    assert ("down" in s["conditions"]) == (s["hp"] <= 0), (c["name"], s["hp"], s["conditions"])
    if "unconscious" in s["conditions"]:  # out cold, not down: HP stays above 0
        assert s["hp"] > 0 and not R.can_act(c)
    assert "pinned" not in s["conditions"]  # derived from the pin relation, never stored
    if "wounded" in s["conditions"]:
        assert s.get("knockdowns", 0) >= 1 or R.dead(c)
    if pin := R.pin_on(c):
        assert R.band_between(c, by[pin["holder"]]) == "clinch"
        assert R.can_act(by[pin["holder"]])  # a holder who can't act has let go
    hold = R.hold_on(c)
    if hold:  # a hold only exists inside the clinch
        assert R.band_between(c, by[hold["holder"]]) == "clinch"
        assert hold["progress"] >= 1
        if hold["lock"]:  # a lock is held by someone who can act; on someone who can, or who was out when clinched
            assert R.can_act(by[hold["holder"]]), hold
            clinch = R.clinch_between(c, by[hold["holder"]])
            assert R.can_act(c) or R.fid(c) in clinch["while_out"], (hold, clinch)
    comp = R.compulsion(c)
    if "compelled" in s["conditions"]:  # the condition always carries its spec
        assert comp and (comp["category"] or comp["actions"])
        assert comp["by"] is None or isinstance(comp["by"], str)  # None: wants to yield
        assert comp["target"] is None or comp["target"] in by
    if s["holding"] is not None:
        assert {"name", "tags"} <= set(s["holding"]) <= HELD_FIELDS, s["holding"]


def status_refs(c) -> list:
    """Every reference to a fighter in `c`'s status: the compulsion's compeller and forced target (None where there
    is none)."""
    comp = R.st(c).get("compelled") or {}
    return [comp.get("by"), comp.get("target")]


def check_refs(chars: list, known: set | None = None) -> None:
    """References are ids (fight-invariants): each one in a status is None or the id of a fighter in the scene, or
    one `known` (everyone who was ever in it, a fled fighter's id included)."""
    ids = {R.fid(c) for c in chars}
    gone = set(known or ())
    for c in chars:
        for ref in status_refs(c):
            assert ref is None or ref in ids or ref in gone, (R.fid(c), ref, sorted(ids))


def check_invariants(state: R.FightState, ids: Sequence[str], out: EV.Outcome, grid: dict, known: set | None = None):
    """The invariants of the scene `ids` of `state` after the turn whose outcome is `out`."""
    check_chars(views(state, ids), out, grid, known, ground=state.ground)


def check_chars(
    chars: list, out: EV.Outcome, grid: dict | None = None, known: set | None = None, *, ground=None
) -> None:
    """The invariants of these fighters (views of one scene) after the turn whose outcome is `out`."""
    out = as_outcome(out)
    grid = grid or R.default_grid()
    ground = R.ground_of(chars[0]) if ground is None else ground
    by = {R.fid(c): c for c in chars}
    check_parts(out)
    check_grid(chars, ground, grid)
    check_refs(chars, known)
    for c in chars:
        check_status(c, by)
    summary = N.summary(out)
    if out.action is not None:
        assert N.beat(out).endswith(".")
    assert summary.endswith(".")  # the narrator's line: plain words, no rolls, stats or HP
    text = narrator_text(out, chars, grid)
    assert not re.search(r"\d", text), summary
    assert not re.search(r"\bturns?\b", text), summary  # the narrator doesn't know the game has turns
    assert set(out.names) >= out.ids() & set(by), out.ids()  # everyone the events name is in `names`
    json.dumps(N.record(out))


def check_traps(before: R.Traps, out: EV.Outcome, now: R.Traps, grid: dict):
    """Traps only ever get spent and revealed (never live or unseen again), and each trap effect of the turn
    (`sprung`) spends a new effect or reveals a new cell: a spent effect never fires again."""
    out = as_outcome(out)
    assert before.spent <= now.spent and before.revealed <= now.revealed
    assert all(c in grid.get("hidden_cells", ()) for c in now.revealed)
    sprung = sum(1 for e in out.of(EV.TerrainEffect) if e.sprung)
    assert sprung <= len(now.spent - before.spent) + len(now.revealed - before.revealed)
    assert sprung >= len(now.spent - before.spent)  # nothing is spent without a record


def defs_outside(state: R.FightState) -> dict:
    """Each sheet of the definitions, serialized: nothing the engine plays may ever change a definition."""
    return {i: json.dumps(c, sort_keys=True, default=str) for i, c in state.defs.sheets.items()}


def check_defs_unchanged(state: R.FightState, before: dict) -> None:
    """No definition changed since `before` (defs_outside())."""
    assert defs_outside(state) == before


def check_input_unchanged(state: R.FightState, snapshot: tuple) -> None:
    """The state a pure call was given is what it was (`snapshot`: state.snapshot() taken before the call)."""
    assert state.snapshot() == snapshot, "the engine changed the state it was given"


def check_fixtures(chars: list, fixtures: dict) -> None:
    """A fixed creature (a trap) is never moved, never pinned, never in a clinch; `fixtures` maps its id to its cell."""
    for c in chars:
        if R.fid(c) in fixtures:
            assert R.dead(c) or R.position(c) == fixtures[R.fid(c)], (c["name"], R.position(c))
            assert not R.has(c, "pinned") and not R.clinched(c)


def check_move_records(out: EV.Outcome, actor, start) -> None:
    """The moves match where the actor ends: a move before the action starts on the actor's cell, a move
    after it starts where that move ended (or the actor's cell) and ends where the actor stands, a move before the
    action alone ends there, and an actor who didn't move (and didn't flee) is where they started."""
    out = as_outcome(out)
    before, after = out.first(EV.Moved, phase="before"), out.first(EV.Moved, phase="after")
    if after:
        assert after.to == tuple(R.position(actor)) and not out.has(EV.ThenBlocked)
        assert after.frm == (before.to if before else tuple(start))
    if before:
        assert before.frm == tuple(start)
        if not after:
            assert before.to == tuple(R.position(actor))
    elif not out.has(EV.Fled) and not after:  # there and back (a move, then a closing step): stays
        assert R.position(actor) == start


def check_fled(actor, chars: list) -> None:
    """A fled fighter is out of the scene: no cell, no `died_at`, apart from everyone, in no grapple."""
    assert all(R.band_between(actor, o) == "apart" for o in chars if o is not actor)
    assert not any(R.fid(actor) in (g["holder"], g["held"]) for g in actor.scene.grapples)
    assert R.position(actor) is None and "died_at" not in R.st(actor)


# --------------------------------------------------------------------------- the loop


def command_object(state: R.FightState, obj):
    """An object for a Command: its index when it lies on the ground, else the new object itself."""
    if obj is None:
        return None
    return next((i for i, o in enumerate(state.ground) if o is obj), obj)


# the common actions inventory added (character-inventory): fights frozen before them leave them out (FROZEN_POOL), as
# a pick-up among them draws a random choice of its own and every later choice of the seed would move
PACK_ACTIONS = frozenset({"stow", "draw", "stash", "use_packed", "use_packed_on"})
# ... and so do the area actions (area-actions): a sweep in the pool moves every later choice of a seed
AREA_ACTIONS = frozenset({"sweep", "lob_firebomb"})
WITHOUT: set[str] = set()  # action ids the random fights don't play (frozen_pool())


@contextlib.contextmanager
def frozen_pool(without=PACK_ACTIONS | AREA_ACTIONS):
    """The random fights inside play from the pool they were frozen with: the actions `without` are left out."""
    WITHOUT.update(without)
    try:
        yield
    finally:
        WITHOUT.difference_update(without)


def legal_options(state: R.FightState, actor_id: str, ids: Sequence[str], env: set, choose, to) -> list:
    """Every (action, target id, object, compel target id, aim) legal for the actor, after moving to `to` first (judged
    from there by the engine). `choose` picks the object a pick-up takes and the target a "choose" compulsion forces
    (a RandomChooser, or a hypothesis draw)."""
    moved = to is not None
    if moved:  # judge from there: a copy of the state with the actor already on the cell
        scene = state.thaw(ids)
        R.move_to(scene.by_id[actor_id], to)
        state = scene.freeze()
    look = state.view(ids)  # one read-only look at the state for every legality check below
    chars, grid = look.fighters, state.defs.grid
    actor = look.by_id[actor_id]
    options = []
    with R.seen_traps(look.traps):
        for a in R.all_actions(actor):
            if (moved and Q.move(a)) or a["id"] in WITHOUT:
                continue
            obj = choose.choice([*OBJECTS, *state.ground], f"{a['id']} picks up") if Q.picks_up(a) else None

            def ok(t, ct, a=a, obj=obj, aim=None):
                return (
                    R.why_not_scene(a, actor, t, set(env), obj, chars, ct, sides=state.sides, grid=grid, aim=aim)
                    is None
                )

            if Q.area(a):  # aimed at everyone's cell in turn (an around once)
                aims = (
                    sorted({R.position(c) for c in chars if c is not actor and R.on_grid(c)}) if Q.aims(a) else [None]
                )
                options += [(a, None, obj, None, aim) for aim in aims if ok(None, None, aim=aim)]
            elif a.get("target", "opponent") == "self":
                if ok(None, None):
                    options.append((a, None, obj, None, None))
            else:
                compels_choice = (Q.compel(a) or {}).get("target") == "choose"
                for t in chars:
                    ct = None
                    if compels_choice and t is not actor:
                        ct = choose.choice([c for c in chars if c is not t and not R.dead(c)], f"{a['id']} forces onto")
                    if t is not actor and ok(t, ct):
                        options.append((a, R.fid(t), obj, R.fid(ct) if ct else None, None))
    return options


def drop_objects(choose, grid: dict, around=None) -> tuple:
    """Two of OBJECTS lie about on floor cells (within 6 cells of `around` when given): the ground they make."""
    floor = sorted(
        c for c in grid["cells"] if not R.blocking(grid, c) and (around is None or R.cell_dist(c, around) <= 6)
    )
    return tuple(
        dict(copy.deepcopy(o), at=list(choose.choice(floor, f"{o['name']} lies at")))
        for o in choose.sample(OBJECTS, 2, "objects")
    )


def record(seen: Counter | None, out: EV.Outcome, a: dict | None = None) -> None:
    """What a turn reached, for the coverage tests: the flags' tags, terrain effects, the moves and the action used."""
    if seen is None:
        return
    seen.update(tag for _, tag in N.tags(out))
    seen.update("terrain " + e.when for e in out.of(EV.TerrainEffect))
    if a is not None:
        seen.update(["used " + a["id"]])
        seen.update("trap sprung" for e in out.of(EV.TerrainEffect) if e.sprung)


def skipped_turn(
    state: R.FightState,
    actor_id: str,
    ids: Sequence[str],
    env: set,
    dice,
    grid: dict,
    seen: Counter | None,
    known: set | None = None,
    log: list | None = None,
) -> tuple[bool, R.FightState]:
    """Play the actor's turn as skipped when it is (down, out cold, compelled with no way to comply, or a trap with
    nobody in reach): timers still tick (upkeep), then the checks. False when the actor has a real turn."""
    chars = views(state, ids)
    actor = next(c for c in chars if R.fid(c) == actor_id)
    if R.can_act(actor) and not R.compel_stuck(actor, env, chars) and not R.fixed_idle(actor, env, chars, grid):
        return False, state
    if not R.dead(actor):
        snap = state.snapshot()
        new, ev = R.upkeep(state, actor_id, dice)
        check_input_unchanged(state, snap)
        new, _notes = R.cleanup(new, ids)
        check_invariants(new, ids, ev, grid, known)
        check_traps(state.traps, ev, new.traps, grid)
        record(seen, ev)
        if log is not None:
            log.append(ev)
        state = new
    return True, state


def pick_option(state: R.FightState, actor_id: str, ids: Sequence[str], env: set, choose, grid: dict, prefer) -> tuple:
    """The move first (or None) and the option the turn plays: half the time the turn starts with a move to a
    reachable cell, the options then listed with the actor already there (movement actions, which carry their own
    move, are left out); when nothing is legal from there (compelled to dash after someone), the turn is played
    from where they stand. Something hostile most of the time, so fights finish, and the first `prefer` tier with
    something legal most of the time."""
    chars = views(state, ids)
    actor = next(c for c in chars if R.fid(c) == actor_id)
    name = actor["name"]
    cells = sorted(x for x in R.reachable(actor, chars, grid) if x != R.position(actor))
    to = choose.choice(cells, f"{name} moves to") if cells and choose.chance(0.5, f"{name} moves first") else None
    options = legal_options(state, actor_id, ids, env, choose, to)
    if not options and to is not None:
        to, options = None, legal_options(state, actor_id, ids, env, choose, None)
    assert options, f"{name} has no legal action (wait should always be legal)"
    hostile = [o for o in options if (o[1] is not None or Q.area(o[0])) and o[0]["id"] != "help"]
    pool = hostile if hostile and choose.chance(0.8, f"{name} goes for someone") else options
    for tier in prefer or ():
        wanted = [o for o in options if o[0]["id"] in tier]
        if wanted and choose.chance(0.9, f"{name} keeps to {sorted(tier)}"):
            pool = wanted
            break
    return to, choose.choice(pool, f"{name} plays")


def play_turn(
    state: R.FightState, actor_id: str, ids: Sequence[str], env: set, dice, choose, grid: dict, prefer, seen
) -> tuple[dict, dict, R.FightState]:
    """One real turn: pick a legal option (the engine agrees), maybe a dash to a cell of its own and a move after
    the action, resolve it, and check the trap and move records. Returns the action, its outcome and the state it
    leaves (before cleanup)."""
    to, (a, tid, obj, ctid, aim) = pick_option(state, actor_id, ids, env, choose, grid, prefer)
    chars = views(state, ids)
    actor = next(c for c in chars if R.fid(c) == actor_id)
    t = next((c for c in chars if R.fid(c) == tid), None)
    req = a.get("requires", {})
    assert R.creature_type(actor) in req.get("self_type", R.CREATURE_TYPES), (actor["name"], a["id"])
    assert t is None or R.creature_type(t) in req.get("target_type", R.CREATURE_TYPES)
    if Q.move(a) and choose.chance(0.5, f"{a['id']} to a cell of its own"):
        dests = sorted(x for x in R.move_cells(a, actor, chars, grid) if x != R.position(actor))
        to = choose.choice(dests, f"{a['id']} goes to") if dests else None
    spec = command_object(state, obj)

    def cmd(**kw):
        return R.Command(
            actor=actor_id, action=a, target=tid, object=spec, others=ids, compel_target=ctid, env=env, aim=aim, **kw
        )

    assert R.why_not(state, cmd(to=to)) is None, (a["id"], to)  # the engine agrees
    then = None
    if (
        Q.splits(a) and not Q.area(a) and choose.chance(0.3, "a move after the action")
    ):  # to a cell the engine accepts before the roll
        after = sorted(R.then_reach(a, actor, t, to, chars, sides=state.sides, grid=grid))
        then = choose.choice(after, "then to") if after else None
        assert R.why_not(state, cmd(to=to, then=then)) is None, (a["id"], then)
    start = R.position(actor)
    snap = state.snapshot()
    new, ev = R.resolve(state, cmd(to=to, then=then), dice)
    check_input_unchanged(state, snap)
    check_traps(state.traps, ev, new.traps, grid)
    if seen is not None and (m := ev.first(EV.Moved, phase="before")):
        seen.update(["moved " + (m.how or "?")])
    if seen is not None and (m := ev.first(EV.Moved, phase="after")):
        seen.update(["moved after " + (m.how or "?")])
    check_move_records(ev, next(c for c in views(new, ids) if R.fid(c) == actor_id), start)
    return a, ev, new


def over(chars: list) -> bool:
    """One fighter (traps aside) left standing, or nobody above 0 HP."""
    alive = [c for c in chars if not R.dead(c) and not R.fixed(c)]  # a trap doesn't keep a fight going
    return len(alive) <= 1 or not any(R.st(c)["hp"] > 0 for c in chars if not R.fixed(c))


def play(
    state: R.FightState,
    ids: Sequence[str],
    dice,
    choose,
    *,
    env: set,
    max_turns: int = 300,
    prefer=None,
    seen: Counter | None = None,
    around=None,
    log: list | None = None,
) -> tuple[int, R.FightState]:
    """A random legal fight among the fighters `ids` of `state` until it is over or `max_turns` turns were played,
    every invariant checked after every turn. `dice` (a `Dice`) rolls, `choose` makes every other random decision.
    Two objects are dropped on the floor of an empty room, whoever isn't placed is placed out of reach, initiative is
    rolled; a fled fighter leaves the turn order. Returns the turns played and the state the fight ended in."""
    grid = state.defs.grid
    ids = list(ids)
    state = state.replace(ground=drop_objects(choose, grid, around), traps=R.Traps(), env=frozenset(env))
    state = place_everyone(state, ids, choose, grid, around)
    check_grid(views(state, ids), state.ground, grid)
    order = sorted(
        views(state, ids),
        key=lambda c: (dice.roll("initiative", c) + R.initiative_of(c), dice.tiebreak("initiative", c)),
        reverse=True,
    )
    order = [R.fid(c) for c in order]
    turns, i = 0, 0
    sheets = defs_outside(state)
    fixtures = {R.fid(c): R.position(c) for c in views(state, ids) if R.fixed(c)}  # a trap's cell, for good
    known = set(ids)  # a fled fighter's id may still be named (a compulsion aimed at them)
    while turns < max_turns:
        check_defs_unchanged(state, sheets)
        check_fixtures(views(state, ids), fixtures)
        if over(views(state, ids)):
            break
        actor_id = order[i % len(order)]
        i += 1
        turns += 1
        skipped, state = skipped_turn(state, actor_id, ids, env, dice, grid, seen, known, log)
        if skipped:
            continue
        a, ev, state = play_turn(state, actor_id, ids, env, dice, choose, grid, prefer, seen)
        state, _notes = R.cleanup(state, ids)
        if ev.has(EV.Fled):  # gone: out of the scene and the turn order
            actor = next(c for c in views(state, ids) if R.fid(c) == actor_id)
            check_fled(actor, views(state, ids))
            i = order.index(actor_id)
            order.pop(i)
            ids.remove(actor_id)
        check_invariants(state, ids, ev, grid, known)
        record(seen, ev, a)
        if log is not None:
            log.append(ev)
    return turns, state


def fight(
    chars: Sequence,
    seed: int,
    max_turns=300,
    prefer=None,
    seen: Counter | None = None,
    grid: dict | None = None,
    around=None,
    log: list | None = None,
) -> int:
    """A seeded random fight among the live fighters `chars` of one session (made with make_char): odd seeds play by
    a wall, blinding and in the open; one random.Random rolls (wrapped in a Dice) and chooses, interleaved as before
    rolls had names. The session ends up in the state the fight left. Returns the turns played."""
    rng = random.Random(seed)
    env = {"wall", "blinding", "open"} if seed % 2 else set()
    session = chars[0].session
    if grid is not None:
        session.state = session.state.replace(defs=session.state.defs.with_grid(grid))
    ids = [R.fid(c) for c in chars]
    everyone = session.state.present
    # the fight is between these fighters: whoever an earlier fight of the session left on the map is not in reach
    turns, state = play(
        session.state.replace(present=frozenset(ids)),
        ids,
        D.Dice(rng),
        RandomChooser(rng),
        env=env,
        max_turns=max_turns,
        prefer=prefer,
        seen=seen,
        around=around,
        log=log,
    )
    session.state = state.replace(present=everyone | set(ids))
    return turns
