"""Randomized whole fights: random legal actions until the fight is over, checking state invariants after
every turn. Runs on in-memory copies of the real sheets (never saved) plus synthetic fighters."""

from __future__ import annotations

import copy
import glob
import json
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from fights.engine import paths
from fights.engine import resolve as R

ROOT = paths.ROOT
SHEETS = sorted(glob.glob(str(paths.DATA / "fighters" / "*.json")))
OBJECTS = [
    {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]},
    {"name": "chair", "tags": ["heavy", "swingable", "throwable"]},
    {"name": "broken glass", "tags": ["light", "swingable", "sharp"]},
    {"name": "ashtray", "tags": ["light", "throwable"]},
]


def fresh(path: str) -> dict:
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    c["current_status"] = copy.deepcopy(c["starting_status"])
    c["current_status"]["range"] = {}
    return c


def place_everyone(chars: list[dict], rng: random.Random, grid: dict | None = None, around=None):
    """Put whoever the test didn't place on a random free cell of the map (within 6 cells of `around` when given),
    out of everyone's reach (their sheets record nobody in reach), so every fight is played on the grid."""
    grid = grid or R.default_grid()
    for c in chars:
        if R.position(c) is None:
            placed = [o for o in chars if R.on_grid(o)]
            free = sorted(x for x in grid["cells"] if not R.place_problem(c, x, chars, grid)
                          and all(R.cell_dist(x, R.position(o)) >= 2 for o in placed)
                          and (around is None or R.cell_dist(x, around) <= 6))
            R.place(c, rng.choice(free), chars, grid)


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
                assert R.get_range(c, o) == R.derived_range(c, o), (c["name"], o["name"], R.get_range(c, o), p,
                                                                    R.position(o))
                if R.get_range(c, o) == "clinch":
                    assert R.dist(c, o) == 1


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
    words = {c["name"] for c in chars} | {ev["actor"], ev.get("target") or ""} | feats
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


def check_invariants(chars: list[dict], ev: dict, grid: dict | None = None):
    by = {c["name"]: c for c in chars}
    check_parts(ev)
    check_grid(chars, grid)
    for c in chars:
        s = R.st(c)
        assert 0 <= s["stamina"] <= s["max_stamina"], (c["name"], s["stamina"])
        assert s["hp"] <= s["max_hp"]
        for k, v in s["conditions"].items():
            assert k in R.CONDITIONS
            if k == "bleeding":
                assert (
                    isinstance(v, list)
                    and v
                    and all(isinstance(t, int) and t >= 1 for t in v)
                ), (k, v)
            else:
                assert v is None or (isinstance(v, int) and v >= 1), (k, v)
        assert ("down" in s["conditions"]) == (s["hp"] <= 0), (
            c["name"],
            s["hp"],
            s["conditions"],
        )
        if "unconscious" in s["conditions"]:  # out cold, not down: HP stays above 0
            assert s["hp"] > 0 and not R.can_act(c)
        assert s.get("submission_progress", 0) >= 0
        if "wounded" in s["conditions"]:
            assert s.get("knockdowns", 0) >= 1 or R.dead(c)
        for other in chars:
            if other is not c:
                assert R.get_range(c, other) == R.get_range(other, c)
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
            assert (
                {"name", "tags"}
                <= set(s["holding"])
                <= {
                    "name",
                    "tags",
                    "requires",
                    "damage",
                    "damage_stat",
                    "bleeds",
                    "range_mod",
                }
            )
    assert "beat" not in ev or ev["beat"].endswith(".")
    assert ev["summary"].endswith(".")  # the narrator's line: plain words, no rolls, stats or HP
    text = narrator_text(ev, chars, grid)
    assert not re.search(r"\d", text), ev["summary"]
    assert not re.search(r"\bturns?\b", text), ev["summary"]  # the narrator doesn't know the game has turns
    json.dumps(ev)


def legal_options(actor: dict, chars: list[dict], env: set, rng: random.Random, to, grid: dict | None = None) -> list:
    """Every (action, target, object, compel target) legal for the actor, after moving to `to` first (judged on
    copies; the targets returned are the real sheets)."""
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
        obj = rng.choice([*OBJECTS, *R.POOL]) if a.get("picks_up") else None  # from the ground, or a new one
        if a.get("target", "opponent") == "self":
            if R.why_not(a, me, None, env, obj, view, grid=grid) is None:
                options.append((a, None, obj, None))
        else:
            choose = (R.compel_spec(a) or {}).get("target") == "choose"
            for t in view:
                ct = None
                if choose and t is not me:
                    ct = rng.choice([c for c in view if c is not t and not R.dead(c)])
                if t is not me and R.why_not(a, me, t, env, obj, view, ct, grid=grid) is None:
                    options.append((a, real[id(t)], obj, ct and real[id(ct)]))
    return options


GRAPPLE = (  # preference tiers: finish what a pin started, rescue, then set up the next pin
    {"choke", "arm_bar"},
    {"pull_off", "shake_awake"},
    {"pin"},
    {"tackle", "trip", "close_in"},
    {"break_free", "get_up", "scramble_up", "catch_breath", "wait"},  # nobody is out to kill anybody
)


def check_traps(before: dict, ev: dict, grid: dict):
    """Traps only ever get spent and revealed (never live or unseen again), and each trap record of the turn
    (`sprung`) spends a new effect or reveals a new cell: a spent effect never fires again."""
    now = R.TRAPS
    assert before["spent"] <= now["spent"] and before["revealed"] <= now["revealed"]
    assert all(c in grid.get("hidden_cells", ()) for c in now["revealed"])
    sprung = sum(1 for r in ev.get("terrain", []) if r.get("sprung"))
    assert sprung <= len(now["spent"] - before["spent"]) + len(now["revealed"] - before["revealed"])
    assert sprung >= len(now["spent"] - before["spent"])  # nothing is spent without a record


def fight(
    chars: list[dict],
    seed: int,
    max_turns=300,
    prefer=None,
    seen: Counter | None = None,
    grid: dict | None = None,
    around=None,
) -> int:
    rng = random.Random(seed)
    grid = grid or R.default_grid()
    env = {"wall", "blinding", "open"} if seed % 2 else set()
    R.POOL.clear()  # what earlier tests left on the ground has no business in this room; two objects lie about
    floor = sorted(c for c in grid["cells"] if not R.blocking(grid, c)
                   and (around is None or R.cell_dist(c, around) <= 6))
    R.POOL.extend(dict(copy.deepcopy(o), at=list(rng.choice(floor))) for o in rng.sample(OBJECTS, 2))
    place_everyone(chars, rng, grid, around)
    check_grid(chars, grid)
    order = sorted(
        chars,
        key=lambda c: (rng.randint(1, 10) + R.initiative_of(c), rng.random()),
        reverse=True,
    )
    turns, i = 0, 0
    # R.fork() (simulations, the AI's lookahead) copies only current_status: nothing else may ever change
    sheets = {id(c): json.dumps({k: v for k, v in c.items() if k != "current_status"}, sort_keys=True) for c in chars}
    fixtures = {id(c): R.position(c) for c in chars if R.fixed(c)}  # a trap's cell, for good
    while turns < max_turns:
        for c in chars:
            assert json.dumps({k: v for k, v in c.items() if k != "current_status"}, sort_keys=True) == sheets[id(c)]
            if id(c) in fixtures:  # never moved, never pinned, never in a clinch
                assert R.dead(c) or R.position(c) == fixtures[id(c)], (c["name"], R.position(c))
                assert "pinned" not in R.st(c)["conditions"] and "clinch" not in R.st(c)["range"].values()
        alive = [c for c in chars if not R.dead(c) and not R.fixed(c)]  # a trap doesn't keep a fight going
        if len(alive) <= 1 or not any(R.st(c)["hp"] > 0 for c in chars if not R.fixed(c)):
            break
        actor = order[i % len(order)]
        i += 1
        if not R.can_act(actor) or R.compel_stuck(
            actor, env, chars
        ) or R.fixed_idle(actor, env, chars, grid):  # down, out cold, compelled with no way to comply or a trap
            # with nobody in reach: the turn is skipped, timers still tick
            if not R.dead(actor):
                traps = R.save_traps()
                ev = R.upkeep(actor, rng, grid)
                R.cleanup(chars)
                check_invariants(chars, ev, grid)
                check_traps(traps, ev, grid)
                if seen is not None:
                    seen.update(f.split(":")[1] for f in ev["flags"] if ":" in f)
                    seen.update("terrain " + r["when"] for r in ev.get("terrain", []))
            turns += 1
            continue
        # half the time the turn starts with a move to a random reachable cell: the options are then listed on
        # copies with the actor already there (movement actions, which carry their own move, are left out). When
        # nothing is legal from there (compelled to dash after someone), the turn is played from where they stand.
        cells = sorted(x for x in R.reachable(actor, chars, grid) if x != R.position(actor))
        to = rng.choice(cells) if cells and rng.random() < 0.5 else None
        options = legal_options(actor, chars, env, rng, to, grid)
        if not options and to is not None:
            to, options = None, legal_options(actor, chars, env, rng, None, grid)
        assert options, (
            f"{actor['name']} has no legal action (wait should always be legal)"
        )
        # prefer doing something to an opponent, so fights finish
        hostile = [o for o in options if o[1] is not None and o[0]["id"] != "help"]
        pool = hostile if hostile and rng.random() < 0.8 else options
        for tier in prefer or ():  # first tier with something legal, most of the time
            wanted = [o for o in options if o[0]["id"] in tier]
            if wanted and rng.random() < 0.9:
                pool = wanted
                break
        a, t, obj, ct = rng.choice(pool)
        req = a.get("requires", {})
        assert R.creature_type(actor) in req.get("self_type", R.CREATURE_TYPES), (actor["name"], a["id"])
        assert t is None or R.creature_type(t) in req.get("target_type", R.CREATURE_TYPES)
        if a.get("move") and rng.random() < 0.5:  # a dash or disengage to a cell of its own, not the default one
            dests = sorted(x for x in R.move_cells(a, actor, chars, grid) if x != R.position(actor))
            to = rng.choice(dests) if dests else None
        assert R.why_not(a, actor, t, env, obj, chars, ct, to=to, grid=grid) is None, (a["id"], to)  # the engine agrees
        then = None
        if R.splits(a) and rng.random() < 0.3:  # a move after the action, to a cell the engine accepts before the roll
            after = sorted(R.then_reach(a, actor, t, to, chars, sides=None, grid=grid))
            then = rng.choice(after) if after else None
            assert R.why_not(a, actor, t, env, obj, chars, ct, to=to, then=then, grid=grid) is None, (a["id"], then)
        start = R.position(actor)
        traps = R.save_traps()
        ev = R.resolve(actor, a, t, obj, rng, chars, ct, to=to, then=then, grid=grid)
        check_traps(traps, ev, grid)
        if seen is not None and ev.get("moved"):
            seen.update(["moved " + ev["moved"].get("how", "?")])
        if seen is not None and ev.get("moved_after"):
            seen.update(["moved after " + ev["moved_after"].get("how", "?")])
        if ev.get("moved_after"):
            assert ev["moved_after"]["to"] == list(R.position(actor)) and "then_blocked" not in ev
            assert ev["moved_after"]["from"] == (ev["moved"]["to"] if ev.get("moved") else list(start))
        if ev.get("moved"):
            assert ev["moved"]["from"] == list(start)
            if not ev.get("moved_after"):
                assert ev["moved"]["to"] == list(R.position(actor))
        elif not ev.get("fled") and not ev.get("moved_after"):  # there and back (a move, then a closing step): stays
            assert R.position(actor) == start
        R.cleanup(chars)
        if ev.get("fled"):  # gone: out of the scene and the turn order (the caller's list too)
            assert all(R.get_range(actor, o) == "apart" for o in chars if o is not actor)
            assert R.position(actor) is None and "died_at" not in R.st(actor)
            idx = order.index(actor)
            order.pop(idx)
            chars.remove(actor)
            i = idx
        check_invariants(chars, ev, grid)
        if seen is not None:
            seen.update(f.split(":")[1] for f in ev["flags"] if ":" in f)
            seen.update(["used " + a["id"]])
            seen.update("terrain " + r["when"] for r in ev.get("terrain", []))
            seen.update("trap sprung" for r in ev.get("terrain", []) if r.get("sprung"))
        turns += 1
    return turns


@pytest.mark.skipif(len(SHEETS) < 2, reason="needs fighter sheets")
@pytest.mark.parametrize("seed", range(40))
def test_random_duel_with_real_sheets(seed):
    rng = random.Random(1000 + seed)
    chars = [fresh(p) for p in rng.sample(SHEETS, 2)]
    fight(chars, seed)


@pytest.mark.skipif(len(SHEETS) < 3, reason="needs fighter sheets")
@pytest.mark.parametrize("seed", range(20))
def test_random_brawl_with_real_sheets(seed):
    rng = random.Random(2000 + seed)
    chars = [fresh(p) for p in rng.sample(SHEETS, min(4, len(SHEETS)))]
    fight(chars, seed)


@pytest.mark.parametrize("seed", range(20))
def test_random_duel_synthetic(make_char, seed):
    chars = [
        make_char("A", stats={"STR": 8, "TEC": 6}),
        make_char("B", stats={"AGI": 8, "WIT": 7}),
    ]
    fight(chars, seed)


WAREHOUSE = R.load_map(str(paths.DATA / "maps" / "warehouse.json"))


@pytest.mark.parametrize("seed", range(12))
def test_random_brawl_on_the_warehouse(make_char, seed):
    """Four fighters by the north loading door, among doorways, crates and the inner walls: the move sentences,
    pushes and landings use the warehouse's names, and still carry no digits once those names are removed."""
    chars = [make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 6}) for n in "ABCD"]
    fight(chars, seed, max_turns=120, grid=WAREHOUSE, around=(24, 5))


@pytest.mark.slow
def test_warehouse_brawls_tell_the_moves(make_char):
    seen: Counter = Counter()
    for seed in range(12):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 6}) for n in "ABCD"]
        fight(chars, seed, max_turns=120, seen=seen, grid=WAREHOUSE, around=(24, 5))
    for how in ("close", "over", "back_off", "exit"):
        assert seen["moved " + how], f"never saw a '{how}' move: {dict(seen)}"


BAR = R.load_map(str(paths.DATA / "maps" / "bar.json"))


@pytest.mark.parametrize("seed", range(12))
def test_random_brawl_in_the_bar(make_char, seed):
    """Four fighters in the bar: slow chairs and crowds, crossable tables and bar, glass, the fireplace. The
    invariants hold (nobody ends on a table or the bar) and the terrain sentences carry no digits."""
    chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3}) for n in "ABCD"]
    fight(chars, seed, max_turns=120, grid=BAR, around=(6, 8))


@pytest.mark.slow
def test_bar_brawls_reach_the_terrain(make_char):
    seen: Counter = Counter()
    for seed in range(16):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3}) for n in "ABCD"]
        fight(chars, seed, max_turns=120, seen=seen, grid=BAR, around=(6, 8))
    for key in ("terrain enter", "moved climb", "used shove"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


def test_bar_brawls_by_the_back_door_spring_the_plate(make_char):
    """Round the back room, where the hidden pressure plate lies one cell inside the back door: it springs once,
    stays revealed, never fires again (check_traps()), and the narration of it carries no digits."""
    seen: Counter = Counter()
    for seed in range(12):
        R.clear_traps()
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3}) for n in "ABCD"]
        fight(chars, seed, max_turns=80, seen=seen, grid=BAR, around=(20, 2))
    R.clear_traps()
    assert seen["trap sprung"], f"the plate never went off: {dict(seen)}"



NEW_MAPS = {"alley": (12, 4), "park": (19, 8), "pit_arena": (14, 8)}  # each map and a cell to start round


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("name", sorted(NEW_MAPS))
def test_random_brawl_on_the_content_maps(make_char, name, seed):
    """Four fighters on the night alley, the park and the pit: the invariants hold and the terrain and move
    sentences carry no digits once the maps' names are removed."""
    R.clear_traps()
    chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 4}) for n in "ABCD"]
    fight(chars, seed, max_turns=100, grid=R.load_map(str(paths.DATA / "maps" / f"{name}.json")), around=NEW_MAPS[name])
    R.clear_traps()


@pytest.mark.slow
def test_pit_brawls_reach_the_spikes(make_char):
    """In the pit, someone ends up on the spikes: walked into, shoved onto, or caught there at the end of a turn."""
    seen: Counter = Counter()
    grid = R.load_map(str(paths.DATA / "maps" / "pit_arena.json"))
    for seed in range(12):
        R.clear_traps()
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 4}) for n in "ABCD"]
        fight(chars, seed, max_turns=100, seen=seen, grid=grid, around=(14, 8))
    R.clear_traps()
    assert seen["terrain enter"] or seen["terrain shoved"] or seen["terrain stay"], dict(seen)

def test_feature_names_are_removed_before_the_check(make_char, tmp_path):
    """A map may name a feature with "turn" in it: the check removes the map's names first."""
    path = tmp_path / "gate.json"
    path.write_text(json.dumps({"name": "Gate", "rows": ["#######", "#.....#", "#.....#", "###T###"], "legend": {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
        "T": {"name": "the turn", "tags": ["exit"]}}}), encoding="utf-8")
    grid = R.load_map(path)
    a, b = make_char("Marco"), make_char("Dario")
    R.place(a, (1, 1), [], grid)
    R.place(b, (5, 1), [a], grid)
    wait = next(x for x in R.all_actions(a) if x["id"] == "wait")
    ev = R.resolve(a, wait, None, None, random.Random(1), [a, b], to=(3, 2), grid=grid)
    assert ev["summary"].startswith("Marco makes for the turn.")
    assert not re.search(r"\bturns?\b", narrator_text(ev, [a, b], grid))


def test_fights_tend_to_finish(make_char):
    """Not a hard rule of the engine, but random duels should usually end within 300 turns."""
    finished = 0
    for seed in range(10):
        chars = [make_char(f"A{seed}"), make_char(f"B{seed}")]
        fight(chars, seed)
        if sum(not R.dead(c) for c in chars) <= 1 or not any(
            R.st(c)["hp"] > 0 for c in chars
        ):
            finished += 1
    assert finished >= 5


@pytest.mark.slow
def test_grapple_heavy_brawls_reach_the_submission_rules(make_char):
    """Biased towards pins, holds, rescues and shaking people awake, starting with A already holding B down
    (C next to A), so the invariants above (a holder who can't act has let go, locks live inside the clinch,
    unconscious means HP above 0) see real use."""
    seen: Counter = Counter()
    for seed in range(40):
        a, b, c, d = (
            make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 9, "END": 3})
            for n in "ABCD"
        )
        R.set_range(a, b, "clinch")
        R.set_range(c, a, "striking")
        R.st(b).update(pinned_by=a["name"])
        R.st(b)["conditions"].update(pinned=None, prone=None)
        fight([a, b, c, d], seed, prefer=GRAPPLE, seen=seen)
    for key in (
        "unconscious",
        "woke_up",
        "released",
        "submission_locked",
        "used choke",
        "used scramble_up",
    ):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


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


@pytest.mark.slow
def test_compel_heavy_brawls_reach_the_compulsion_rules(make_char):
    """Everyone has the three compel moves and prefers them, so compelled fighters (forced targets, lost turns,
    resist checks, damage breaking it) are exercised against the invariants."""
    seen: Counter = Counter()
    for seed in range(30):
        chars = [
            make_char(f"{n}{seed}", stats={"WIT": 8, "STR": 6}, actions=COMPELS)
            for n in "ABC"
        ]
        R.set_range(chars[0], chars[1], "striking")
        fight(chars, seed, prefer=COMPEL_FIRST, seen=seen)
    for key in ("compelled", "shook_off", "used goad", "used turn_them", "used freeze"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


@pytest.mark.slow
def test_pack_brawls_with_spawned_creatures(make_char, tmp_path):
    """Two people against three wolves and a guard dog: separate instances of the same template fighting at
    once (names are identities: ranges, pins and compulsions must never mix them up)."""
    seen: Counter = Counter()
    for seed in range(20):
        den = tmp_path / f"fight{seed}"
        chars = [make_char(f"P{seed}"), make_char(f"Q{seed}", stats={"STR": 7})]
        chars += R.spawn_creature("wolf", den, [c["name"] for c in chars], count=3)
        chars += R.spawn_creature("guard_dog", den, [c["name"] for c in chars])
        assert len({c["name"] for c in chars}) == len(chars)
        R.set_range(chars[0], chars[2], "striking")
        fight(chars, seed, seen=seen)
    for key in ("used bite", "used lunge", "used maul", "used latch_on", "down"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


def test_brawls_round_a_blade_trap(make_char, tmp_path):
    """Three fighters, grappling when they can, around a blade trap in the middle of the room: it swings at whoever
    stands next to it, is hit back, and is never moved, pinned or clinched."""
    seen: Counter = Counter()
    for seed in range(12):
        den = tmp_path / f"fight{seed}"
        chars = [make_char(f"{n}{seed}", stats={"STR": 7, "TEC": 6}) for n in "ABC"]
        (trap,) = R.spawn_creature("blade_trap", den, [c["name"] for c in chars])
        R.place(trap, (4, 4), chars + [trap])
        R.place(chars[0], (4, 5), chars + [trap])  # someone starts next to it
        fight(chars + [trap], seed, prefer=GRAPPLE, seen=seen, around=(4, 4))
    assert seen["used swing"], dict(seen)
