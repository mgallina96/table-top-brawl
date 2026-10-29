"""The invariants every turn of a fight keeps (openspec/specs/fight-invariants), and the random-fight loop that checks
them after every turn. Shared by the seeded fights of test_simulation.py and the property tests of
test_properties.py: the loop takes the dice (a `Dice`, rolls asked for by name) and a chooser for every other
random decision, so the same loop plays from a seed or from hypothesis draws."""

from __future__ import annotations

import copy
import glob
import json
import random
import re
from collections import Counter
from collections.abc import Sequence
from contextlib import contextmanager
from pathlib import Path

from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R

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
    {
        "id": "goad",
        "name": "goad",
        "category": "dirty",
        "target": "opponent",
        "range": ["apart", "striking", "clinch"],
        "cost": 1,
        "attack": "WIT",
        "defense": "NRV|WIT",
        "compel": {
            "category": "strike",
            "target": "actor",
            "turns": 2,
            "resist": {"stat": "WIT", "dc": 9},
        },
    },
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
    },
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
    },
]
COMPEL_FIRST = ({"goad", "turn_them", "freeze"},)

HELD_FIELDS = {"name", "tags", "requires", "damage", "damage_stat", "bleeds", "range_mod"}


def fresh(path: str) -> dict:
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    c["_id"] = Path(path).stem  # as R.load() gives it: the fixtures' stems are not their names
    c["current_status"] = copy.deepcopy(c["starting_status"])
    c["current_status"]["range"] = {}
    return c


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


@contextmanager
def fresh_room():
    """Nothing on the ground and no trap spent or revealed while the block runs (one fight, one property example),
    whatever was there before; put back afterwards."""
    pool, traps = copy.deepcopy(R.POOL), R.save_traps()
    R.POOL.clear()
    R.clear_traps()
    try:
        yield
    finally:
        R.POOL[:] = pool
        R.restore_traps(traps)


# --------------------------------------------------------------------------- checks


def place_everyone(chars: list[dict], choose, grid: dict | None = None, around=None):
    """Put whoever the test didn't place on a random free cell of the map (within 6 cells of `around` when given),
    out of everyone's reach (their sheets record nobody in reach), so every fight is played on the grid."""
    grid = grid or R.default_grid()
    for c in chars:
        if R.position(c) is None:
            placed = [o for o in chars if R.on_grid(o)]
            free = sorted(x for x in grid["cells"] if not R.place_problem(c, x, chars, grid)
                          and all(R.cell_dist(x, R.position(o)) >= 2 for o in placed)
                          and (around is None or R.cell_dist(x, around) <= 6))
            R.place(c, choose.choice(free, f"{c['name']} starts at"), chars, grid)


def check_grid(chars: list[dict], grid: dict | None = None):
    """Positions are the truth: living fighters stand on distinct floor cells, the range cache is what the cells
    say, clinched pairs are adjacent, the dead have no cell but record where they fell (`died_at`, a floor cell:
    everyone in these fights is placed), the living have no `died_at`; objects on the ground lie on floor cells."""
    grid = grid or R.default_grid()
    for o in R.POOL:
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
        assert p is not None and not R.blocking(grid, p), (c["name"], p)
        assert p not in cells, (c["name"], cells.get(p), p)
        cells[p] = c["name"]
        for o in chars:
            if o is not c and not R.dead(o):
                assert R.get_range(c, o) == R.derived_range(c, o, grid), (c["name"], o["name"], R.get_range(c, o),
                                                                          p, R.position(o))
                if R.get_range(c, o) == "clinch":
                    assert R.dist(c, o, grid) == 1


def narrator_text(ev: dict, chars: list[dict], grid: dict | None = None) -> str:
    """The summary with what may carry digits or "turn" removed: the sheet author's prose ("2 a.m."), the move's
    name ("turn them against"), the fighters' names and the map's feature names ("the turnstile"; "a pillar" also
    as "the pillar" / "another pillar")."""
    grid = grid or R.default_grid()
    text = ev["summary"]
    if desc := ev.get("narration") or ev.get("description"):
        text = text.replace(f" ({desc})", "")
    if ev.get("action_name"):
        text = text.replace(ev["action_name"], "")
    feats = set()
    for name in grid.get("legend_names", []):
        feats.add(name)
        art, _, rest = name.partition(" ")
        if art.lower() in ("a", "an") and rest:
            feats |= {f"the {rest}", f"another {rest}"}
    words = {c["name"] for c in chars} | set((ev.get("names") or {}).values()) | feats
    for name in sorted(words, key=len, reverse=True):
        text = text.replace(name, "") if name else text
    return text


def check_parts(ev) -> None:
    """Every roll in the record carries its parts, and they add up: an action's or a contest's attack_parts /
    defense_parts to attack_roll / defense_roll, a check's parts to its roll. The die comes first, and no term
    is 0 (the record leaves zeros out)."""
    def adds_up(parts, total):
        assert parts and parts[0][0] == "d10" and 1 <= parts[0][1] <= 10, parts
        assert all(len(p) == 2 and isinstance(p[0], str) and p[1] for p in parts[1:]), parts
        assert sum(v for _, v in parts) == total, (parts, total)

    if isinstance(ev, list):
        for x in ev:
            check_parts(x)
        return
    if not isinstance(ev, dict):
        return
    for side in ("attack", "defense"):
        if ev.get(f"{side}_roll") is not None:
            adds_up(ev[f"{side}_parts"], ev[f"{side}_roll"])
    if isinstance(ev.get("roll"), int) and ("passed" in ev or "ok" in ev):  # a check
        adds_up(ev["parts"], ev["roll"])
    for v in ev.values():
        check_parts(v)


def check_status(c: dict, by: dict) -> None:
    """One fighter's status: stamina and HP in bounds, down exactly at 0 HP, conditions well-formed, pins and holds
    inside a clinch with a holder who can act, compulsions carrying their spec, held objects in the object shape."""
    s = R.st(c)
    assert 0 <= s["stamina"] <= s["max_stamina"], (c["name"], s["stamina"])
    assert s["hp"] <= s["max_hp"]
    for k, v in s["conditions"].items():
        assert k in R.CONDITIONS
        if k == "bleeding":
            assert isinstance(v, list) and v and all(isinstance(t, int) and t >= 1 for t in v), (k, v)
        else:
            assert v is None or (isinstance(v, int) and v >= 1), (k, v)
    assert ("down" in s["conditions"]) == (s["hp"] <= 0), (c["name"], s["hp"], s["conditions"])
    if "unconscious" in s["conditions"]:  # out cold, not down: HP stays above 0
        assert s["hp"] > 0 and not R.can_act(c)
    assert s.get("submission_progress", 0) >= 0
    if "wounded" in s["conditions"]:
        assert s.get("knockdowns", 0) >= 1 or R.dead(c)
    if s.get("pinned_by"):
        assert "pinned" in s["conditions"]
        assert R.get_range(c, by[s["pinned_by"]]) == "clinch"
        assert R.can_act(by[s["pinned_by"]])  # a holder who can't act has let go
    hold = s.get("submission_hold")
    if hold:  # a lock only exists inside the clinch, held by someone who can act
        assert R.get_range(c, by[hold["by"]]) == "clinch"
        assert R.can_act(by[hold["by"]]) and R.can_act(c)
        assert s["submission_progress"] >= 1
    comp = R.compulsion(c)
    if "compelled" in s["conditions"]:  # the condition always carries its spec
        assert comp and (comp["category"] or comp["actions"])
        assert comp["by"] is None or isinstance(comp["by"], str)  # None: wants to yield
        assert comp["target"] is None or comp["target"] in by
    if s["holding"] is not None:
        assert {"name", "tags"} <= set(s["holding"]) <= HELD_FIELDS, s["holding"]


def status_refs(c: dict) -> list:
    """Every reference to a fighter in `c`'s status: the range keys, the pin, the hold, the compulsion's compeller
    and forced target (None where there is none)."""
    s = R.st(c)
    comp = s.get("compelled") or {}
    return [*s.get("range", {}), s.get("pinned_by"), s.get("submission_by"),
            (s.get("submission_hold") or {}).get("by"), comp.get("by"), comp.get("target")]


def check_refs(chars: list[dict], known: set | None = None) -> None:
    """References are ids (fight-invariants): each one in a status is None or the id of a fighter in the scene, or
    one `known` (everyone who was ever in it, a fled fighter's id included). Without `known`, a range entry for
    someone gone (fled: apart from everyone) is the only reference allowed to a fighter outside the scene."""
    ids = {R.fid(c) for c in chars}
    for c in chars:
        gone = {k for k, r in R.st(c).get("range", {}).items() if r == "apart"} if known is None else set(known)
        for ref in status_refs(c):
            assert ref is None or ref in ids or ref in gone, (R.fid(c), ref, sorted(ids))


def check_invariants(chars: list[dict], ev: dict, grid: dict | None = None, known: set | None = None):
    by = {R.fid(c): c for c in chars}
    check_parts(ev)
    check_grid(chars, grid)
    check_refs(chars, known)
    for c in chars:
        check_status(c, by)
        for other in chars:
            if other is not c:
                assert R.get_range(c, other) == R.get_range(other, c), (c["name"], other["name"])
    assert "beat" not in ev or ev["beat"].endswith(".")
    assert ev["summary"].endswith(".")  # the narrator's line: plain words, no rolls, stats or HP
    text = narrator_text(ev, chars, grid)
    assert not re.search(r"\d", text), ev["summary"]
    assert not re.search(r"\bturns?\b", text), ev["summary"]  # the narrator doesn't know the game has turns
    json.dumps(ev)


def check_traps(before: dict, ev: dict, grid: dict):
    """Traps only ever get spent and revealed (never live or unseen again), and each trap record of the turn
    (`sprung`) spends a new effect or reveals a new cell: a spent effect never fires again."""
    now = R.TRAPS
    assert before["spent"] <= now["spent"] and before["revealed"] <= now["revealed"]
    assert all(c in grid.get("hidden_cells", ()) for c in now["revealed"])
    sprung = sum(1 for r in ev.get("terrain", []) if r.get("sprung"))
    assert sprung <= len(now["spent"] - before["spent"]) + len(now["revealed"] - before["revealed"])
    assert sprung >= len(now["spent"] - before["spent"])  # nothing is spent without a record


def sheets_outside_status(chars: list[dict]) -> dict:
    """Each sheet without its current_status, serialized: R.fork() (simulations, the AI's lookahead) copies only
    current_status, so nothing else may ever change."""
    return {id(c): json.dumps({k: v for k, v in c.items() if k != "current_status"}, sort_keys=True) for c in chars}


def check_sheets_unchanged(chars: list[dict], before: dict) -> None:
    """Nothing outside current_status changed since `before` (sheets_outside_status())."""
    now = sheets_outside_status(chars)
    for c in chars:
        assert now[id(c)] == before[id(c)], c["name"]


def check_fixtures(chars: list[dict], fixtures: dict) -> None:
    """A fixed creature (a trap) is never moved, never pinned, never in a clinch; `fixtures` maps id(c) to its cell."""
    for c in chars:
        if id(c) in fixtures:
            assert R.dead(c) or R.position(c) == fixtures[id(c)], (c["name"], R.position(c))
            assert "pinned" not in R.st(c)["conditions"] and "clinch" not in R.st(c)["range"].values()


def check_move_records(ev: dict, actor: dict, start) -> None:
    """The move records match where the actor ends: a move before the action starts on the actor's cell, a move
    after it starts where that move ended (or the actor's cell) and ends where the actor stands, a move before the
    action alone ends there, and an actor who didn't move (and didn't flee) is where they started."""
    if ev.get("moved_after"):
        assert ev["moved_after"]["to"] == list(R.position(actor)) and "then_blocked" not in ev
        assert ev["moved_after"]["from"] == (ev["moved"]["to"] if ev.get("moved") else list(start))
    if ev.get("moved"):
        assert ev["moved"]["from"] == list(start)
        if not ev.get("moved_after"):
            assert ev["moved"]["to"] == list(R.position(actor))
    elif not ev.get("fled") and not ev.get("moved_after"):  # there and back (a move, then a closing step): stays
        assert R.position(actor) == start


def check_fled(actor: dict, chars: list[dict]) -> None:
    """A fled fighter is out of the scene: no cell, no `died_at`, apart from everyone."""
    assert all(R.get_range(actor, o) == "apart" for o in chars if o is not actor)
    assert R.position(actor) is None and "died_at" not in R.st(actor)


# --------------------------------------------------------------------------- the loop


def legal_options(actor: dict, chars: list[dict], env: set, choose, to, grid: dict | None = None) -> list:
    """Every (action, target, object, compel target) legal for the actor, after moving to `to` first (judged on
    copies; the targets returned are the real sheets). `choose` picks the object a pick-up takes and the target a
    "choose" compulsion forces (a RandomChooser, or a hypothesis draw)."""
    view = chars
    if to is not None:
        view = R.fork(chars)
        R.move_to(view[chars.index(actor)], to, view)
    me = view[chars.index(actor)]
    real = {id(v): c for v, c in zip(view, chars, strict=True)}
    options = []
    for a in R.all_actions(actor):
        if to is not None and a.get("move"):
            continue
        obj = choose.choice([*OBJECTS, *R.POOL], f"{a['id']} picks up") if a.get("picks_up") else None
        if a.get("target", "opponent") == "self":
            if R.why_not(a, me, None, env, obj, view, grid=grid) is None:
                options.append((a, None, obj, None))
        else:
            compels_choice = (R.compel_spec(a) or {}).get("target") == "choose"
            for t in view:
                ct = None
                if compels_choice and t is not me:
                    ct = choose.choice([c for c in view if c is not t and not R.dead(c)], f"{a['id']} forces onto")
                if t is not me and R.why_not(a, me, t, env, obj, view, ct, grid=grid) is None:
                    options.append((a, real[id(t)], obj, ct and real[id(ct)]))
    return options


def drop_objects(choose, grid: dict, around=None) -> None:
    """Two of OBJECTS lie about on floor cells (within 6 cells of `around` when given)."""
    floor = sorted(c for c in grid["cells"] if not R.blocking(grid, c)
                   and (around is None or R.cell_dist(c, around) <= 6))
    R.POOL.extend(dict(copy.deepcopy(o), at=list(choose.choice(floor, f"{o['name']} lies at")))
                  for o in choose.sample(OBJECTS, 2, "objects"))


def record(seen: Counter | None, ev: dict, a: dict | None = None) -> None:
    """What a turn reached, for the coverage tests: flags, terrain records, the moves and the action used."""
    if seen is None:
        return
    seen.update(f.split(":")[1] for f in ev["flags"] if ":" in f)
    seen.update("terrain " + r["when"] for r in ev.get("terrain", []))
    if a is not None:
        seen.update(["used " + a["id"]])
        seen.update("trap sprung" for r in ev.get("terrain", []) if r.get("sprung"))


def skipped_turn(actor: dict, chars: list[dict], env: set, dice, grid: dict, seen: Counter | None,
                 known: set | None = None) -> bool:
    """Play the actor's turn as skipped when it is (down, out cold, compelled with no way to comply, or a trap with
    nobody in reach): timers still tick (upkeep), then the checks. False when the actor has a real turn."""
    if R.can_act(actor) and not R.compel_stuck(actor, env, chars) and not R.fixed_idle(actor, env, chars, grid):
        return False
    if not R.dead(actor):
        traps = R.save_traps()
        ev = R.upkeep(actor, dice, grid)
        R.cleanup(chars)
        check_invariants(chars, ev, grid, known)
        check_traps(traps, ev, grid)
        record(seen, ev)
    return True


def pick_option(actor: dict, chars: list[dict], env: set, choose, grid: dict, prefer) -> tuple:
    """The move first (or None) and the option the turn plays: half the time the turn starts with a move to a
    reachable cell, the options then listed on copies with the actor already there (movement actions, which carry
    their own move, are left out); when nothing is legal from there (compelled to dash after someone), the turn is
    played from where they stand. Something hostile most of the time, so fights finish, and the first `prefer` tier
    with something legal most of the time."""
    name = actor["name"]
    cells = sorted(x for x in R.reachable(actor, chars, grid) if x != R.position(actor))
    to = choose.choice(cells, f"{name} moves to") if cells and choose.chance(0.5, f"{name} moves first") else None
    options = legal_options(actor, chars, env, choose, to, grid)
    if not options and to is not None:
        to, options = None, legal_options(actor, chars, env, choose, None, grid)
    assert options, f"{name} has no legal action (wait should always be legal)"
    hostile = [o for o in options if o[1] is not None and o[0]["id"] != "help"]
    pool = hostile if hostile and choose.chance(0.8, f"{name} goes for someone") else options
    for tier in prefer or ():
        wanted = [o for o in options if o[0]["id"] in tier]
        if wanted and choose.chance(0.9, f"{name} keeps to {sorted(tier)}"):
            pool = wanted
            break
    return to, choose.choice(pool, f"{name} plays")


def play_turn(actor: dict, chars: list[dict], env: set, dice, choose, grid: dict, prefer, seen) -> tuple[dict, dict]:
    """One real turn: pick a legal option (the engine agrees), maybe a dash to a cell of its own and a move after
    the action, resolve it, and check the trap and move records. Returns the action and its outcome (before
    cleanup)."""
    to, (a, t, obj, ct) = pick_option(actor, chars, env, choose, grid, prefer)
    req = a.get("requires", {})
    assert R.creature_type(actor) in req.get("self_type", R.CREATURE_TYPES), (actor["name"], a["id"])
    assert t is None or R.creature_type(t) in req.get("target_type", R.CREATURE_TYPES)
    if a.get("move") and choose.chance(0.5, f"{a['id']} to a cell of its own"):
        dests = sorted(x for x in R.move_cells(a, actor, chars, grid) if x != R.position(actor))
        to = choose.choice(dests, f"{a['id']} goes to") if dests else None
    assert R.why_not(a, actor, t, env, obj, chars, ct, to=to, grid=grid) is None, (a["id"], to)  # the engine agrees
    then = None
    if R.splits(a) and choose.chance(0.3, "a move after the action"):  # to a cell the engine accepts before the roll
        after = sorted(R.then_reach(a, actor, t, to, chars, sides=None, grid=grid))
        then = choose.choice(after, "then to") if after else None
        assert R.why_not(a, actor, t, env, obj, chars, ct, to=to, then=then, grid=grid) is None, (a["id"], then)
    start = R.position(actor)
    traps = R.save_traps()
    ev = R.resolve(actor, a, t, obj, dice, chars, ct, to=to, then=then, grid=grid)
    check_traps(traps, ev, grid)
    if seen is not None and ev.get("moved"):
        seen.update(["moved " + ev["moved"].get("how", "?")])
    if seen is not None and ev.get("moved_after"):
        seen.update(["moved after " + ev["moved_after"].get("how", "?")])
    check_move_records(ev, actor, start)
    return a, ev


def over(chars: list[dict]) -> bool:
    """One fighter (traps aside) left standing, or nobody above 0 HP."""
    alive = [c for c in chars if not R.dead(c) and not R.fixed(c)]  # a trap doesn't keep a fight going
    return len(alive) <= 1 or not any(R.st(c)["hp"] > 0 for c in chars if not R.fixed(c))


def play(
    chars: list[dict],
    dice,
    choose,
    *,
    env: set,
    max_turns: int = 300,
    prefer=None,
    seen: Counter | None = None,
    grid: dict | None = None,
    around=None,
) -> int:
    """A random legal fight among `chars` until it is over or `max_turns` turns were played, every invariant checked
    after every turn. `dice` (a `Dice`) rolls, `choose` makes every other random decision. Two objects are
    dropped on the floor, whoever isn't placed is placed out of reach, initiative is rolled; a fled fighter leaves
    `chars`. Returns the turns played."""
    grid = grid or R.default_grid()
    drop_objects(choose, grid, around)
    place_everyone(chars, choose, grid, around)
    check_grid(chars, grid)
    order = sorted(chars, key=lambda c: (dice.roll("initiative", c) + R.initiative_of(c), dice.tiebreak("initiative", c)), reverse=True)
    turns, i = 0, 0
    sheets = sheets_outside_status(chars)
    fixtures = {id(c): R.position(c) for c in chars if R.fixed(c)}  # a trap's cell, for good
    known = {R.fid(c) for c in chars}  # a fled fighter's id stays in the others' range maps
    while turns < max_turns:
        check_sheets_unchanged(chars, sheets)
        check_fixtures(chars, fixtures)
        if over(chars):
            break
        actor = order[i % len(order)]
        i += 1
        turns += 1
        if skipped_turn(actor, chars, env, dice, grid, seen, known):
            continue
        a, ev = play_turn(actor, chars, env, dice, choose, grid, prefer, seen)
        R.cleanup(chars)
        if ev.get("fled"):  # gone: out of the scene and the turn order (the caller's list too)
            check_fled(actor, chars)
            i = order.index(actor)
            order.pop(i)
            chars.remove(actor)
        check_invariants(chars, ev, grid, known)
        record(seen, ev, a)
    return turns


def fight(
    chars: list[dict],
    seed: int,
    max_turns=300,
    prefer=None,
    seen: Counter | None = None,
    grid: dict | None = None,
    around=None,
) -> int:
    """A seeded random fight: odd seeds play by a wall, blinding and in the open; one random.Random rolls (wrapped in
    a Dice) and chooses, interleaved as before rolls had names."""
    rng = random.Random(seed)
    env = {"wall", "blinding", "open"} if seed % 2 else set()
    R.POOL.clear()  # what earlier tests left on the ground has no business in this room
    return play(chars, D.Dice(rng), RandomChooser(rng), env=env, max_turns=max_turns, prefer=prefer, seen=seen, grid=grid,
                around=around)
