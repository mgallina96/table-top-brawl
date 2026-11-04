"""Rollouts (deeper-ai-search, part 1): ai.play_turn(), lookahead(..., depth=), the evaluation switches.

Synthetic fighters from conftest on the default arena; the crowd scenes come from test_ai_crowd.melee().
"""

from __future__ import annotations

import copy
import random
from collections import Counter

import pytest

from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from conftest import Dice, Ground, sheet, stub, use_grid, rec
from test_ai_crowd import melee

ENV = {"open"}


@pytest.fixture(autouse=True)
def ground(fight):
    return Ground(fight)


def put(chars, *cells):
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars)
    return chars


def duo(fight, a_hp=20):
    """A (quick) two cells from B (a slow, hard hitter): the counter scene."""
    a = fight.join(sheet("A", {"AGI": 6}))
    b = fight.join(sheet("B", {"STR": 9, "TEC": 8, "AGI": 2}, speed=1))
    R.st(a)["hp"] = a_hp
    return put([a, b], (2, 4), (4, 4))


def entry(action, target=None, to=None) -> dict:
    return {"action": action, "target": target, "object": None, "compel_target": None, "to": to}


def act(c, aid):
    return next(a for a in R.all_actions(c) if a["id"] == aid)


def mean(xs):
    return sum(xs) / len(xs)


# --------------------------------------------------------------------------- the turn step


def old_duel(a, b, seed, pool, picker, max_turns=RT.MAX_TURNS):
    """rating.duel() as it was before play_turn() (the reference the shared step must reproduce), on a working copy
    of a state the old way: every rule changes the copy in place."""
    rng = Dice(seed)
    x, y = RT.fresh(a, "Fighter"), RT.fresh(b, "Opponent")
    acts = {"Fighter": RT.actions_for(x, pool), "Opponent": RT.actions_for(y, pool)}
    grid = R.default_grid()
    state = R.new_state(R.make_defs([x, y], grid), [R.fid(x), R.fid(y)]).replace(sides=RT.DUEL_SIDES)
    sx, sy = R.start_cell(grid)
    west, east = (x, y) if seed % 2 == 0 else (y, x)
    state = R.place(R.place(state, R.fid(west), (sx, sy)), R.fid(east), (sx + RT.DUEL_GAP, sy))
    order = sorted(
        [x, y],
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    work = state.thaw()
    x, y = work.fighters
    order = [work.by_id[R.fid(c)] for c in order]
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    scene = work.fighters
    with AI.situation(), R.seen_traps(work.traps):
        for turn in range(max_turns):
            actor = order[turn % 2]
            foe = y if actor is x else x
            res["turns"] = turn + 1
            if not R.can_act(actor) or R.compel_stuck(actor, set(), scene):
                R.upkeep_scene(actor, rng, grid)
                R.cleanup_scene(scene)
            else:
                m = picker(actor, foe, acts[actor["name"]], scene, grid, rng)
                hp = R.st(foe)["hp"]
                ev = rec(
                    R.resolve_scene(
                        actor,
                        m.action,
                        m.target,
                        m.object,
                        rng,
                        scene,
                        m.compel_target,
                        to=m.to,
                        away=m.away,
                        sides=RT.DUEL_SIDES,
                        grid=grid,
                        land=m.land,
                    )
                )
                R.cleanup_scene(scene)
                if actor is x:
                    res["used"][m.action["id"]] += 1
                    res["own_turns"] += 1
                    res["dealt"] += max(0, hp - R.st(foe)["hp"])
                else:
                    res["taken"] += max(0, hp - R.st(foe)["hp"])
                if ev.get("fled"):
                    res["winner"] = 1 if actor is x else 0
                    res["how"] = "fled"
                    break
            for i, c in enumerate((x, y)):
                if how := RT.out_of_it(c):
                    res["winner"], res["how"] = 1 - i, how
                    break
            if res["winner"] is not None:
                break
    return res


class Recorder:
    """pick_choose(), keeping every pick (who, action, target, cell)."""

    def __init__(self):
        self.log = []

    def __call__(self, actor, foe, acts, scene, grid, rng):
        m = RT.pick_choose(actor, foe, acts, scene, grid, rng)
        self.log.append((actor["name"], m.action["id"], (m.target or {}).get("name"), m.to, m.away, m.land))
        return m


class TestPlayTurn:
    @pytest.mark.parametrize("seed", [0, 1, 7, 12])
    def test_a_fixed_seed_duel_is_the_same_as_the_old_loop(self, seed):
        pool = R.common_actions()
        a, b = B.baseline(5), B.baseline(6)
        old, new = Recorder(), Recorder()
        before = old_duel(a, b, seed, pool, old)
        after = RT.duel(a, b, seed, pool, picker=new)
        assert after == before
        assert new.log == old.log and new.log  # every move

    def test_a_fighter_who_cant_act_gets_upkeep(self, fight):
        a, b = duo(fight)
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["down"] = None
        state, ev = AI.play_turn(fight.state.replace(env=frozenset(ENV)), "A", Dice(1))
        assert ev is None and state.fighters["A"]["hp"] == 0

    def test_the_default_policy_is_choose_over_moves(self, fight):
        a, b = duo(fight)
        scene = [a, b]
        want = AI.choose(AI.moves(a, scene, R.all_actions(a), ENV, scene), a, None, scene)
        _, ev = AI.play_turn(fight.state.replace(env=frozenset(ENV)), "A", Dice(3))
        assert ev.action == want.action["id"]


# --------------------------------------------------------------------------- rollouts


def one_move(r, actor, scene, runs, env):
    """Today's playout, written out: resolve the move on a copy, cleanup(), evaluate() (the reference for depth 0)."""
    before = AI.evaluate(actor, scene, env=env, cache={})
    state = actor.scene.state.ai_view()
    ids = [R.fid(c) for c in scene]
    out = []
    for i in range(runs):
        work = state.thaw(ids)
        me = work.by_id[R.fid(actor)]
        tgt = None if r["target"] is None else work.by_id[R.fid(r["target"])]
        with R.seen_traps(work.traps):
            R.resolve_scene(
                me,
                r["action"],
                tgt,
                r["object"],
                D.Dice(AI.SIM_SEED + i),
                work.fighters,
                to=r.get("to"),
                grid=R.default_grid(),
            )
            R.cleanup_scene(work.fighters)
            out.append(AI.evaluate(me, work.fighters, env=env, cache={}) - before)
    return out


class TestRollouts:
    def test_depth_zero_is_the_one_move_playout(self, fight):
        a, b = duo(fight)
        scene = [a, b]
        best = AI.suggest(a, scene, ENV, deep=False)[0]
        assert AI.lookahead(best, a, scene, runs=30, env=ENV, depth=0) == pytest.approx(
            one_move(best, a, scene, 30, ENV)
        )

    def test_depth_zero_budget_is_the_one_move_playout(self, fight):
        a, b = duo(fight, a_hp=8)
        scene = [a, b]
        one = AI.DUEL._replace(depth=0)
        today = AI.suggest(a, scene, ENV, budget=one)
        zero = AI.suggest(a, scene, ENV, budget=one._replace(later=False, weight=None))
        assert [(r["action"]["id"], r["to"], r["score"]) for r in today] == [
            (r["action"]["id"], r["to"], r["score"]) for r in zero
        ]

    def test_the_counter_is_seen_at_depth_two(self, fight):
        """At 4 HP, hitting B means standing next to them: one move ahead it is the better move; with B's reply
        played (depth 2) walking off to where B can't reach is."""
        a, b = duo(fight, a_hp=4)
        scene = [a, b]
        hit = AI.suggest(a, scene, ENV, deep=False)[0]
        assert hit["target"] is b and R.cell_dist(hit["to"], R.position(b)) == 1
        far = entry(act(a, "wait"), to=(1, 8))  # 4 cells from B, who moves 1
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=far["action"], others=scene, to=far["to"], env=ENV))
            is None
        )

        def score(r, depth):
            return mean(AI.lookahead(r, a, scene, runs=50, env=ENV, depth=depth))

        assert score(hit, 0) > score(far, 0)
        assert score(far, 2) > score(hit, 2)

    def test_the_reply_is_played_in_turn_order(self, monkeypatch, fight):
        a, b = duo(fight)
        scene = [a, b]
        who = []
        real = AI.play_turn_scene
        monkeypatch.setattr(AI, "play_turn_scene", lambda c, *x, **k: who.append(c["name"]) or real(c, *x, **k))
        best = AI.suggest(a, scene, ENV, deep=False)[0]
        AI.lookahead(best, a, scene, runs=1, env=ENV, depth=3)
        assert who[:3] == ["B", "A", "B"][: len(who)] and who

    def test_a_decided_run_plays_no_more_turns(self, monkeypatch, fight):
        a, b = duo(fight)
        scene = [a, b]
        R.st(b)["hp"] = 1
        blow = migrate_action(
            {
                "id": "finish",
                "name": "finish",
                "category": "strike",
                "target": "opponent",
                "range": ["striking", "clinch"],
                "cost": 0,
                "auto": True,
                "damage": "3d6",
                "source": "common",
            }
        )
        put([a], (3, 4))
        calls = []
        monkeypatch.setattr(AI, "play_turn_scene", lambda *x, **k: calls.append(1))
        out = AI.lookahead(entry(blow, b), a, scene, runs=5, env=ENV, depth=4)
        assert len(out) == 5 and not calls
        assert AI.decided(a, scene, None, set()) is False
        R.st(b)["hp"] = 0
        assert AI.decided(a, scene, None, set()) is True

    def test_repeatable(self, fight):
        a, b = duo(fight, a_hp=10)
        scene = [a, b]
        budget = AI.DUEL._replace(depth=4, runs=20, top=3)
        one = AI.suggest(a, scene, ENV, budget=budget)
        two = AI.suggest(a, scene, ENV, budget=budget)
        assert [(r["action"]["id"], r["to"], r["score"]) for r in one] == [
            (r["action"]["id"], r["to"], r["score"]) for r in two
        ]

    def test_scene_and_pool_untouched(self, ground, fight):
        a, b = duo(fight, a_hp=10)
        scene = [a, b]
        fight.spawn_object("beer bottle", at=(3, 5))
        before = fight.state.snapshot()
        AI.suggest(a, scene, ENV, budget=AI.DUEL._replace(depth=4, runs=20, top=3))
        assert fight.state.snapshot() == before  # statuses, ground and traps as they were

    def test_turn_order(self):
        a, b, c = stub("A", initiative=1), stub("B", initiative=5), stub("C", initiative=3)
        scene = [a, b, c]
        assert AI.turn_order(a, scene) == [1, 2, 0]  # initiative: B, C, A: after A comes B
        assert AI.turn_order(b, scene, order=["A", "B", "C"]) == [2, 0, 1]
        assert AI.turn_order(c, scene, order=[b, c]) == [0, 1, 2]  # A, not named, follows


@pytest.mark.slow
class TestCrowds:
    def test_rollouts_play_only_the_neighbourhood(self, tmp_path, monkeypatch, fight):
        grid, chars = melee(fight, tmp_path, n=24)
        actor = chars[0]
        members, _, pruned, _, wide = AI.neighbourhood(actor, chars, None, grid, AI.FIGHT)
        assert pruned
        who = set()
        real = AI.play_turn_scene
        monkeypatch.setattr(AI, "play_turn_scene", lambda c, *x, **k: who.add(c["name"]) or real(c, *x, **k))
        AI.suggest(actor, chars, set(), grid=grid, budget=AI.FIGHT._replace(depth=2, runs=4, top=2))
        assert who and who <= {c["name"] for c in wide}
        assert len(who) < len(chars)

    def test_a_cut_rolls_out_fewer_turns_before_it_plays_fewer_runs(self, tmp_path, monkeypatch, fight):
        grid, chars = melee(fight, tmp_path, n=24)
        seen = []
        real = AI.play_out
        monkeypatch.setattr(AI, "play_out", lambda *x, **k: seen.append((k["runs_n"], k.get("depth"))) or real(*x, **k))
        budget = AI.FIGHT._replace(depth=8, runs=AI.RACE_RUNS, top=2)
        free = AI.suggest(chars[0], chars, set(), grid=grid, budget=budget._replace(max_units=None))
        assert seen[-1] == (AI.RACE_RUNS, 8) and not any(r.get("cut") for r in free)
        cut = AI.suggest(chars[0], chars, set(), grid=grid, budget=budget._replace(max_units=1))
        assert seen[-1][1] == 0 and all(r.get("cut") for r in cut)


# --------------------------------------------------------------------------- the evaluation switches


class TestEvaluation:
    def test_hp_control_counts_hp_shares_only(self, fight):
        a, b = duo(fight)
        R.st(b)["hp"] = 10
        R.st(a)["conditions"]["prone"] = 1
        assert AI.evaluate(a, [a, b], env=ENV, score="hp") == pytest.approx(AI.HP_SCALE * (1 - 0.5))

    def test_position_weight(self, fight):
        a, b = duo(fight)
        scene = [a, b]
        none = AI.evaluate(a, scene, env=None)
        assert AI.evaluate(a, scene, env=ENV, weight=0) == none
        full, half = AI.evaluate(a, scene, env=ENV), AI.evaluate(a, scene, env=ENV, weight=0.5)
        assert half - none == pytest.approx((full - none) / 2)

    def test_later_parts_dropped_at_depth_two(self, monkeypatch, fight):
        a, b = duo(fight)
        scene = [a, b]
        ranked = AI.suggest(a, scene, ENV, deep=False)
        r = ranked[0]
        r["parts"] = [*r["parts"], (AI.LATER + "test", 100.0)]
        got = {}
        for later, depth in ((True, 2), (False, 1), (False, 2)):
            rk = [dict(x, parts=list(x["parts"])) for x in ranked]
            AI.play_out(
                rk,
                a,
                scene,
                ENV,
                None,
                lethal=None,
                grid=None,
                top_n=1,
                runs_n=4,
                race=False,
                budget=AI.DUEL._replace(later=later),
                depth=depth,
            )
            got[(later, depth)] = rk[0]["score"]
        assert got[(True, 2)] > 50 and got[(False, 1)] > 50 and got[(False, 2)] < 50
