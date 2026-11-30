"""The fight AI at scale: a crowd on a big map, the FIGHT budget profile, every pick legal as given."""

from __future__ import annotations

import json
import random
from collections import Counter

import pytest

from conftest import Dice, action, clinch, ground_slot, put, rec, spawn_creature, use_grid
from fights.engine import ai as AI
from fights.engine import resolve as R
from invariants import SHEETS, check_chars, fresh

ENV: set = set()


def big_map(tmp_path, size=50, name="big"):
    rows = ["." * size for _ in range(size)]
    for y in (size // 3, 2 * size // 3):  # two ragged walls with gaps, so there is something to walk round
        rows[y] = "#" * (size // 2 - 3) + "." * 6 + "#" * (size - size // 2 - 3)
    p = tmp_path / f"{name}.json"
    p.write_text(
        json.dumps({"name": name, "rows": rows, "legend": {"#": {"name": "wall", "tags": ["wall"], "blocks": True}}})
    )
    return R.load_map(str(p))


def crowd(fight, n_people: int, n_wolves: int, grid: dict, rng: random.Random, tmp_path) -> list[dict]:
    """People (red) in the north-west, wolves (blue) in the south-east, far apart; all joined to `fight`."""
    people = []
    for i in range(n_people):
        c = fresh(rng.choice(SHEETS))
        c["name"], c["side"], c["_id"] = f"P{i}", "red", f"p{i}"  # one sheet may be drawn twice: its own id
        people.append(fight.join(c))
    wolves = (
        spawn_creature(fight, "wolf", tmp_path / "den", [c["name"] for c in people], count=n_wolves) if n_wolves else []
    )
    use_grid(fight, grid)
    for w in wolves:
        w["side"] = "blue"
    chars = people + wolves
    taken: set = set()
    for c in chars:
        red = c["side"] == "red"
        while True:
            lo, hi = (2, grid["w"] * 3 // 10) if red else (grid["w"] * 68 // 100, grid["w"] - 3)
            cell = (rng.randint(lo, hi), rng.randint(lo, hi))
            if cell not in taken and not R.blocking(grid, cell):
                taken.add(cell)
                R.st(c)["position"] = list(cell)
                break
    return chars


def ai_turn(actor, chars, order, grid, rng, deep):
    ranked = AI.suggest(actor, chars, ENV, grid=grid, budget=AI.FIGHT, deep=deep)
    assert ranked, f"{actor['name']} has no legal move"
    best = ranked[0]
    use_grid(actor.session, grid)
    why = R.why_not(
        actor.session.state,
        R.Command(
            actor=actor,
            action=best["action"],
            target=best["target"],
            object=ground_slot(actor.session, best["object"]),
            others=chars,
            compel_target=best["compel_target"],
            to=best.get("to"),
            env=ENV,
        ),
    )
    assert why is None, (actor["name"], best["action"]["id"], best.get("to"), why)  # legal as given
    use_grid(actor.session, grid)
    ev = rec(
        actor.session.resolve(
            R.Command(
                actor=actor,
                action=best["action"],
                target=best["target"],
                object=ground_slot(actor.session, best["object"]),
                others=chars,
                compel_target=best["compel_target"],
                to=best.get("to"),
                away=best.get("away"),
                land=best.get("land"),
            ),
            rng,
        )
    )
    actor.session.cleanup()  # committed: the grapples it ends are the state's
    if ev.get("fled"):
        order.remove(actor)
        chars.remove(actor)
    return best, ev


def rounds(chars, grid, seed, n_rounds, deep=False, check=True):
    """The AI plays every fighter for n_rounds; returns (turns as (name, move) records)."""
    rng = Dice(seed)
    chars[0].session.set_ground([])
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    log = []
    for _ in range(n_rounds):
        for actor in list(order):
            if actor not in order:
                continue
            if len({c["side"] for c in chars if R.can_act(c)}) < 2:
                return log
            if not R.can_act(actor) or R.compel_stuck(actor, ENV, chars):
                if not R.dead(actor):
                    ev = rec(R.upkeep_scene(actor, rng, grid, chars))  # the scene: its neighbours are named
                    actor.session.cleanup()
                    if check:
                        check_chars(chars, ev, grid)
                continue
            before = R.position(actor)
            near = any(
                R.cell_dist(R.position(o), before) <= R.speed(actor) + 1
                for o in chars
                if o is not actor and R.on_grid(o) and not AI.allied(actor, o)
            )
            best, ev = ai_turn(actor, chars, order, grid, rng, deep)
            log.append((actor["name"], best["action"]["id"], bool(best.get("to")), near, bool(ev.get("moved"))))
            if check:
                check_chars(chars, ev, grid)
    return log


@pytest.mark.slow
def test_a_big_brawl_keeps_the_invariants_and_every_pick_is_legal(tmp_path, fight):
    """40 fighters on 50x50 with the FIGHT profile: the usual invariants after every turn (positions included) and every
    move the AI picks is legal exactly as given (destination and all)."""
    rng = random.Random(11)
    grid = big_map(tmp_path)
    chars = crowd(fight, 20, 20, grid, rng, tmp_path)
    assert len(chars) == 40
    log = rounds(chars, grid, 5, 4)
    assert len(log) > 100


@pytest.mark.parametrize("seed", [1, *(pytest.param(s, marks=pytest.mark.slow) for s in range(2, 9))])
def test_twenty_wolves_against_six_people_do_not_stall(tmp_path, seed, fight):
    """Every AI turn moves or acts on someone: nobody waits or stands about while there is an enemy to walk
    to or fight, and the two packs meet and hurt each other. Over several placements, so a standoff can't hide
    behind one lucky seed."""
    rng = random.Random(seed)
    grid = big_map(tmp_path)
    chars = crowd(fight, 6, 20, grid, rng, tmp_path)
    hp = {c["name"]: R.st(c)["hp"] for c in chars}
    log = rounds(chars, grid, 9, 14, check=False)
    idle = [t for t in log if t[1] in ("wait", "catch_breath", "guard", "brace") and not t[2] and not t[3]]
    assert len(idle) <= 0.1 * len(log), Counter(t[1] for t in idle)  # a turn with nobody near is a march
    assert any(R.st(c)["hp"] < hp[c["name"]] for c in chars)  # blows landed
    assert any(t[4] for t in log if not t[3])  # fighters with nobody near moved


def test_a_wolf_walking_towards_a_pack_marches_rather_than_rests(make_char, tmp_path, fight):
    """Six path steps from the nearest of six people, the rest behind them, at full stamina, no blow possible: the
    march nets at least ADVANCE_FLOOR after its exposure and terrain, and beats catching breath, covering up and
    waiting."""
    grid = big_map(tmp_path)
    people = [make_char(f"P{i}", side="red", file=f"p{i}.json") for i in range(6)]
    wolf = spawn_creature(fight, "wolf", tmp_path / "den", [c["name"] for c in people], count=1)[0]
    wolf["side"] = "blue"
    chars = [*people, wolf]
    cells = [(20, 4), (19, 3), (21, 3), (20, 2), (19, 1), (21, 1)]
    for c, cell in zip(people, cells, strict=True):
        R.st(c)["position"] = list(cell)
    R.st(wolf)["position"] = [20, 10]
    assert R.steps_to(grid, (20, 10), (20, 4)) == 6 > R.speed(wolf) + 1  # no blow possible this turn
    assert R.st(wolf)["stamina"] == R.st(wolf)["max_stamina"]
    ranked = AI.suggest(wolf, chars, ENV, grid=grid, budget=AI.FIGHT, deep=False)
    march = next(
        r
        for r in ranked
        if r["action"]["id"] == "wait"
        and r["to"] is not None
        and any(lab.endswith("advancing on P0") for lab, _ in r["parts"])
    )
    risk = [x for lab, x in march["parts"] if lab in (f"{AI.LATER}exposure", "terrain")]
    advancing = next(x for lab, x in march["parts"] if lab.endswith("advancing on P0"))
    assert sum(risk) < 0  # walking towards the pack is exposed ...
    assert advancing + sum(risk) >= AI.ADVANCE_FLOOR - 1e-9  # ... and still nets the floor
    rest = {
        r["action"]["id"]: r["score"]
        for r in reversed(ranked)
        if r["to"] is None and r["action"]["id"] in ("catch_breath", "guard", "wait")
    }
    assert {"catch_breath", "guard", "wait"} <= set(rest)
    assert all(march["score"] > s for s in rest.values()), (march["score"], rest)


@pytest.mark.parametrize("deep", [False, pytest.param(True, marks=pytest.mark.slow)])
def test_the_fight_profile_gives_the_same_picks_as_the_duel_one_in_a_small_scene(tmp_path, deep, fight):
    """Within the horizon, with no more than SMALL fighters there, the budget changes nothing."""
    rng = random.Random(4)
    grid = big_map(tmp_path)
    chars = crowd(fight, 3, 3, grid, rng, tmp_path)
    for c, cell in zip(chars, [(10, 10), (11, 10), (12, 11), (14, 10), (15, 11), (13, 12)], strict=True):
        R.st(c)["position"] = list(cell)
    for actor in chars:
        a = AI.suggest(actor, chars, ENV, grid=grid, deep=deep, budget=AI.DUEL)
        b = AI.suggest(actor, chars, ENV, grid=grid, deep=deep, budget=AI.FIGHT)
        assert [(r["action"]["id"], r["target"] and r["target"]["name"], r["to"], round(r["score"], 9)) for r in a] == [
            (r["action"]["id"], r["target"] and r["target"]["name"], r["to"], round(r["score"], 9)) for r in b
        ]


def melee(fight, tmp_path, n=24, seed=2, size=20):
    """n fighters in two camps on a small open map (all of them within each other's horizon)."""
    rng = random.Random(seed)
    p = tmp_path / f"open{size}.json"
    p.write_text(json.dumps({"name": "open", "rows": ["." * size for _ in range(size)], "legend": {}}))
    grid = R.load_map(str(p))
    chars = crowd(fight, n // 2, n // 2, grid, rng, tmp_path)
    cells = [(x, y) for x in range(5, 15) for y in range(3, 17)]
    rng.shuffle(cells)
    for c, cell in zip(chars, cells, strict=False):
        R.st(c)["position"] = list(cell)
    return grid, chars


class TestNeighbourhood:
    def test_a_crowd_is_cut_to_the_nearest_and_the_ones_that_matter(self, tmp_path, fight):
        grid, chars = melee(fight, tmp_path)
        actor = chars[0]
        members, local, pruned, beyond, wide = AI.neighbourhood(actor, chars, None, grid, AI.FIGHT)
        assert pruned and actor in members and len(members) < len(chars) // 2
        assert set(map(id, members)) <= set(map(id, local))
        ranked = AI.suggest(actor, chars, ENV, grid=grid, budget=AI.FIGHT, deep=False)
        aimed = {r["target"]["name"] for r in ranked if r["target"] is not None}
        assert aimed and aimed <= {c["name"] for c in members}  # only the neighbourhood is a target
        everyone = AI.suggest(actor, chars, ENV, grid=grid, budget=AI.DUEL, deep=False)
        assert len({r["target"]["name"] for r in everyone if r["target"] is not None}) > len(aimed)

    def test_the_nearest_enemies_are_in_and_so_is_everyone_a_dash_and_a_step_away(self, tmp_path, fight):
        grid, chars = melee(fight, tmp_path)
        actor = chars[0]
        members, local, _, _, _ = AI.neighbourhood(actor, chars, None, grid, AI.FIGHT)
        foes = sorted(
            (c for c in chars if not AI.allied(actor, c)),
            key=lambda c: (R.steps_to(grid, R.position(actor), R.position(c)), c["name"]),
        )
        assert all(c in members for c in foes[: AI.K_ENEMIES - 1])
        core = 2 * R.speed(actor) + 1
        assert all(c in local for c in chars if R.cell_dist(R.position(c), R.position(actor)) <= core)

    def test_the_holder_of_an_ally_is_a_target_however_far_down_the_list(self, make_char, tmp_path):
        p = tmp_path / "open20.json"
        p.write_text(json.dumps({"name": "open", "rows": ["." * 20 for _ in range(20)], "legend": {}}))
        grid = R.load_map(str(p))
        actor = make_char("Me", side="red", file="me.json")
        foes = [make_char(f"E{i}", side="blue", file=f"e{i}.json") for i in range(8)]
        ally = make_char("Friend", side="red", file="friend.json")
        chars = [actor, *foes, ally]
        cells = [(2, 2)] + [(3 + i, 2) for i in range(8)] + [(17, 17)]  # the foes in a row, 1 .. 8 cells away
        for c, cell in zip(chars, cells, strict=True):
            R.place_scene(c, cell, chars, grid)
        holder = foes[5]  # the sixth nearest
        R.place_scene(ally, (R.position(holder)[0], R.position(holder)[1] + 1), chars, grid)
        clinch(ally, holder)
        put(ally, pinned_by=R.fid(holder))
        R.st(ally)["conditions"].update(prone=None)
        members, _, pruned, _, _ = AI.neighbourhood(actor, chars, None, grid, AI.FIGHT)
        assert pruned and holder in members and ally in members
        assert foes[7] not in members  # while the eighth is not
        ranked = AI.suggest(actor, chars, ENV, grid=grid, budget=AI.FIGHT, deep=False)
        assert any(r["target"] is holder for r in ranked)

    def test_a_far_fighter_marches_without_a_lookahead(self, make_char, tmp_path):
        p = tmp_path / "wide.json"
        p.write_text(json.dumps({"name": "wide", "rows": ["." * 50 for _ in range(50)], "legend": {}}))
        grid = R.load_map(str(p))
        a, b = make_char("A", side="red"), make_char("B", side="blue")
        R.place_scene(a, (2, 25), [b], grid)
        R.place_scene(b, (47, 25), [a], grid)
        ranked = AI.suggest(a, [a, b], ENV, grid=grid, budget=AI.FIGHT)
        best = ranked[0]
        assert best["action"]["id"] == "wait" and best["to"] is not None and R.cell_dist(best["to"], (47, 25)) < 45
        assert not any(r.get("simulated") for r in ranked)  # nothing was played out
        assert all(r["target"] is None for r in ranked)  # and nobody was a target

    def test_a_big_shooter_sees_from_any_of_its_cells(self, make_char, tmp_path):
        """A 3x3 shooter whose top-left cell is screened still has in sight whom another of its cells sees, as the
        rules' sight_pair() judges a shot."""
        rows = ["." * 50 for _ in range(20)]
        for y in (10, 11):  # a screen across the line from the top-left cell, row 12 left open
            rows[y] = rows[y][:30] + "#" + rows[y][31:]
        p = tmp_path / "screen.json"
        p.write_text(json.dumps({"name": "screen", "rows": rows, "legend": {"#": {"name": "wall", "blocks": True}}}))
        grid = R.load_map(str(p))
        gun = action(id="gun", name="gun", range=["apart", "striking"], roll={"attack": "TEC", "defense": "AGI"},
                     on_hit=[{"step": "damage", "dice": "2d6"}])  # fmt: skip
        big, foe = make_char("Big", side="red", actions=[gun], size="huge"), make_char("Foe", side="blue")
        R.place_scene(big, (40, 10), [foe], grid)
        R.place_scene(foe, (10, 12), [big], grid)
        assert not R.sees(R.position(big), R.position(foe), grid)  # the top-left cell alone doesn't see them
        members, *_ = AI.neighbourhood(big, [big, foe], None, grid, AI.FIGHT)
        assert foe in members

    def test_an_area_counts_everyone_it_catches_in_a_crowd(self, make_char, tmp_path):
        """A blast into a pack scores everyone it catches, not only the few the neighbourhood keeps."""
        p = tmp_path / "wide.json"
        p.write_text(json.dumps({"name": "wide", "rows": ["." * 50 for _ in range(50)], "legend": {}}))
        grid = R.load_map(str(p))
        shell = action(
            id="shell", name="shell", target="area", area={"shape": "burst", "size": 1, "aim_range": 45},
            range=["apart", "striking", "clinch"], roll={"attack": "TEC", "defense": "AGI"},
            on_hit=[{"step": "damage", "dice": "2d6"}],
        )  # fmt: skip
        a = make_char("A", side="red", actions=[shell])
        pack = [make_char(f"E{i}", side="blue", file=f"e{i}.json") for i in range(9)]
        chars = [a, *pack]
        R.place_scene(a, (2, 25), chars, grid)
        for c, cell in zip(pack, [(x, y) for x in (40, 41, 42) for y in (24, 25, 26)], strict=True):
            R.place_scene(c, cell, chars, grid)
        members, *_ = AI.neighbourhood(a, chars, None, grid, AI.FIGHT)
        assert len([c for c in members if c in pack]) < len(pack)  # the neighbourhood keeps only some of the pack
        ranked = AI.suggest(a, chars, ENV, grid=grid, budget=AI.FIGHT, deep=False)
        blast = next(r for r in ranked if r["action"]["id"] == "shell" and r.get("aim") == (41, 25))
        caught = {label.split(":")[0] for label, _ in blast["parts"]}
        assert caught >= {c["name"] for c in pack}  # all nine, members or not

    @pytest.mark.parametrize("wall", [False, True])
    def test_a_far_shooter_shoots_what_it_sees(self, make_char, tmp_path, wall):
        """An own action that hurts from apart reaches anyone in sight: no march then; a wall in between, a march."""
        rows = ["." * 50 for _ in range(50)]
        if wall:
            rows = [r[:25] + "#" + r[26:] for r in rows]
        p = tmp_path / "wide.json"
        p.write_text(json.dumps({"name": "wide", "rows": rows, "legend": {"#": {"name": "wall", "blocks": True}}}))
        grid = R.load_map(str(p))
        gun = action(id="gun", name="gun", range=["apart", "striking"], roll={"attack": "TEC", "defense": "AGI"},
                     on_hit=[{"step": "damage", "dice": "2d6"}])  # fmt: skip
        a, b = make_char("A", side="red", actions=[gun]), make_char("B", side="blue")
        R.place_scene(a, (2, 25), [b], grid)
        R.place_scene(b, (47, 25), [a], grid)
        assert AI.far_reach(a, [a, b], grid) == R.UNREACHABLE
        ranked = AI.suggest(a, [a, b], ENV, grid=grid, budget=AI.FIGHT)
        shot = any(r["action"]["id"] == "gun" and r["target"] is b for r in ranked)
        assert shot is not wall
        assert not any(r.get("simulated") for r in ranked)  # from afar, as on a march: no lookahead


class TestTheLookahead:
    def test_a_clearly_worse_move_stops_early_and_the_best_keeps_all_its_runs(self, tmp_path, monkeypatch, fight):
        grid, chars = melee(fight, tmp_path, n=20)
        actor = chars[0]
        calls = []
        real = AI.lookahead

        def recording(r, *a, **k):
            out = real(r, *a, **k)
            calls.append((r["_i"], len(out)))
            return out

        monkeypatch.setattr(AI, "lookahead", recording)
        ranked = AI.suggest(
            actor, chars, ENV, grid=grid, budget=AI.FIGHT._replace(top=None, runs=None, depth=0, max_units=None)
        )
        runs = {}
        for i, n in calls:
            runs[i] = runs.get(i, 0) + n
        assert AI.SIM_RUNS in runs.values() and AI.RACE_RUNS in runs.values(), (
            runs
        )  # the leader ran 100, a worse one 20
        assert runs[ranked[0]["_i"]] == AI.SIM_RUNS or any(r.get("tied") for r in ranked)

    def test_below_the_threshold_it_races_too(self, tmp_path, monkeypatch, fight):
        """Racing is in every profile (stronger-ai: it costs no measurable strength): an unpruned scene plays
        RACE_RUNS first, then the rest only for the moves still close to the best."""
        grid, chars = melee(fight, tmp_path, n=6, size=10)
        calls = []
        real = AI.lookahead
        monkeypatch.setattr(AI, "lookahead", lambda r, *a, **k: calls.append(k.get("first", 0)) or real(r, *a, **k))
        AI.suggest(
            chars[0], chars, ENV, grid=grid, budget=AI.FIGHT._replace(top=None, runs=None, depth=0, max_units=None)
        )
        assert AI.RACE_RUNS in calls  # a second stage

    def test_the_same_scene_gives_the_same_suggestion_twice(self, tmp_path, fight):
        grid, chars = melee(fight, tmp_path, n=16)
        a = AI.suggest(chars[0], chars, ENV, grid=grid, budget=AI.FIGHT)
        b = AI.suggest(chars[0], chars, ENV, grid=grid, budget=AI.FIGHT)
        assert [(r["action"]["id"], r["to"], r["score"]) for r in a] == [
            (r["action"]["id"], r["to"], r["score"]) for r in b
        ]

    def test_a_suggestion_over_the_work_limit_says_so_and_is_repeatable(self, tmp_path, fight):
        grid, chars = melee(fight, tmp_path, n=24)
        tight = AI.FIGHT._replace(max_units=1)
        a = AI.suggest(chars[0], chars, ENV, grid=grid, budget=tight)
        b = AI.suggest(chars[0], chars, ENV, grid=grid, budget=tight)
        assert all(r.get("cut") for r in a) and "budget cut" in AI.explain(a[0])
        assert [(r["action"]["id"], r["to"], r["score"]) for r in a] == [
            (r["action"]["id"], r["to"], r["score"]) for r in b
        ]
        free = AI.suggest(chars[0], chars, ENV, grid=grid, budget=AI.FIGHT._replace(max_units=None))
        assert not any(r.get("cut") for r in free) and "budget cut" not in AI.explain(free[0])

    def test_a_cut_looks_at_fewer_fighters_before_it_plays_fewer_runs(self, tmp_path, monkeypatch, fight):
        grid, chars = melee(fight, tmp_path, n=24)
        sizes = []
        real_n = AI.neighbourhood

        def hood(*a, **k):
            out = real_n(*a, **k)
            sizes.append(len(out[0]))
            return out

        monkeypatch.setattr(AI, "neighbourhood", hood)
        AI.suggest(chars[0], chars, ENV, grid=grid, budget=AI.FIGHT._replace(max_units=1))
        assert sizes[0] > sizes[-1] and len(sizes) == 3  # the limits were tightened, twice


def test_a_compelled_fighter_can_always_go_after_who_they_are_compelled_to(tmp_path, fight):
    """The one they are forced to go after is a target however far down the list, so there is always a legal move."""
    grid, chars = melee(fight, tmp_path, n=24)
    actor = chars[0]
    foes = sorted(
        (c for c in chars if not AI.allied(actor, c)),
        key=lambda c: (R.steps_to(grid, R.position(actor), R.position(c)), c["name"]),
    )
    far = foes[-1]
    R.st(actor)["conditions"]["compelled"] = 3
    R.st(actor)["compelled"] = {
        "by": R.fid(far),
        "action": "goad",
        "name": "goad",
        "category": [],
        "actions": ["close_in"],
        "target": R.fid(far),
        "fallback": "free",
        "resist": {"stat": "NRV", "dc": 8},
        "broken_by_damage": None,
    }
    members, *_ = AI.neighbourhood(actor, chars, None, grid, AI.FIGHT)
    assert far in members
    ranked = AI.suggest(actor, chars, ENV, grid=grid, budget=AI.FIGHT, deep=False)
    assert ranked and ranked[0]["target"] is far
