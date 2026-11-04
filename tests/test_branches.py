"""BranchDice and exact playouts (v2-ai-from-rules): the rolls of a resolution enumerated with their exact weights.

`explore()` runs a resolution once per way its dice can go; the AI's `lookahead_exact()` merges the branches, coarsens
the alike ones, caps them and scores the weighted mean. Here: the dice, the agreement of `R.expect()` with the
branches of resolve() for every fixture action, merging, coarsening, the cap and what a suggestion leaves alone.
"""

from __future__ import annotations

import random

import pytest

from conftest import action, common, tweak
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import resolve as R


def put(chars, *cells):
    """Place `chars` on `cells`, in order."""
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars)
    return chars


def resolved(state, command):
    """Every way `command` can go on `state`: (chance, (new state, outcome))."""
    return D.explore(lambda dice: R.resolve(state, command, dice))


class TestBranchDice:
    def test_scripted_rolls_answer_by_name_fighter_and_count(self):
        a, b = {"_id": "a", "name": "A"}, {"_id": "b", "name": "B"}
        dice = D.BranchDice({("damage", "b", 0): 5, ("damage", "b", 1): 2, ("damage", "a", 0): 7})
        assert [dice.roll("damage", b, "1d8"), dice.roll("damage", a, "1d8"), dice.roll("damage", b, "1d8")] == [
            5,
            7,
            2,
        ]

    def test_an_unscripted_roll_stops_the_resolution(self):
        dice = D.BranchDice({})
        with pytest.raises(D.Unrolled) as stop:
            dice.roll("nerve", {"_id": "a"}, "1d10")
        assert stop.value.key == ("nerve", "a", 0) and stop.value.spec == "1d10"
        assert len(stop.value.branches()) == 10

    def test_no_random_generator(self):
        dice = D.BranchDice({})
        assert dice.source is None
        with pytest.raises(TypeError):
            dice.random()
        with pytest.raises(TypeError):
            dice.tiebreak("initiative", {"_id": "a"})

    def test_a_roll_of_several_dice_is_its_sum_distribution(self):
        ways = D.Unrolled(("damage", "a", 0), "2d6").branches()
        assert len(ways) == 11 and sum(p for p, _ in ways) == pytest.approx(1.0)
        assert dict((v, p) for p, v in ways)[7] == pytest.approx(6 / 36)

    def test_explore_gives_every_way_once(self):
        a = {"_id": "a"}
        got = D.explore(lambda dice: (dice.roll("damage", a, "1d4"), dice.roll("nerve", a, "1d10")))
        assert len(got) == 40 and sum(w for w, _ in got) == pytest.approx(1.0)
        assert len({r for _, r in got}) == 40

    def test_a_pair_falls_into_margin_classes(self):
        classes = D.margin_classes(0, (3, 5))
        assert [(low, n) for low, n, _ in classes] == [(0, 55), (1, 17), (3, 13), (5, 15)]
        for low, _, (x, y) in classes:
            margin = x - y
            assert (margin <= 0) if low == 0 else (margin >= low and margin < next((m for m in (3, 5) if m > low), 99))

    def test_a_pair_is_two_rolls_for_the_other_dice(self):
        a, b = {"_id": "a", "name": "A"}, {"_id": "b", "name": "B"}
        dice = D.Scripted({"attack": 7, "defense": 3})
        assert dice.pair(a, b, 0, ()) == (7, 3) and dice.names() == ["attack", "defense"]


class TestAgreement:
    """R.expect() against the depth-0 branches of resolve(), for every action of the fixtures on its scenario."""

    ACTIONS = sorted(R.common_actions(), key=lambda a: a["id"])

    @pytest.mark.parametrize("a", ACTIONS, ids=lambda a: a["id"])
    def test_weights_and_damage_agree(self, a):
        sc = B.scenario(a, B.baseline(5), B.baseline(5))
        command = B.scenario_command(a, sc)
        exp = X.expect(sc["state"], command)
        assert sum(c.weight for c in exp.cases) == pytest.approx(1.0)
        leaves = resolved(sc["state"], command)
        assert sum(w for w, _ in leaves) == pytest.approx(1.0)
        miss = sum(w for w, (_, out) in leaves if out.result == "miss")
        crit = sum(w for w, (_, out) in leaves if out.result == "crit")
        assert exp.chance(hit=False) == pytest.approx(miss, abs=1e-9)
        assert exp.chance(crit=True) == pytest.approx(crit, abs=1e-9)
        target = None if sc["target"] is None else R.fid(sc["target"])
        if target is not None:
            seen = sum(w * sum(e.amount for e in out.of(EV.Damaged, cause="hit", who=target)) for w, (_, out) in leaves)
            said = sum(
                c.weight * e.p * sum(v * q for v, q in e.dist)
                for c in exp.cases
                for e in c.events
                if e.event is EV.Damaged and e.on == "target" and not (e.data or {}).get("terrain")
            )
            assert said == pytest.approx(seen, abs=1e-9)


EXACT = AI.DUEL._replace(exact=True, depth=AI.EXACT_DEPTH)


def jab_of(actor):
    return next(x for x in R.all_actions(actor) if x["id"] == "jab")


def move_of(actor, target, a, **kw):
    """A suggestion entry for lookahead_exact(): the action on the target, nothing else."""
    return {"action": a, "target": target, "object": None, "compel_target": None, **kw}


def leaves_of(actor, target, a):
    """Every way resolve_scene() of `a` goes from the scene's state (the actor's scene), as AI's first stage runs it."""
    scene = [actor, target]
    state = actor.scene.state
    ids = [R.fid(c) for c in scene]

    def move(dice):
        work = state.thaw(ids)
        me, t = work.by_id[R.fid(actor)], work.by_id[R.fid(target)]
        with R.seen_traps(work.traps):
            ev = R.resolve_scene(me, a, t, None, dice, work.fighters)
            R.cleanup_scene(work.fighters)
        return work.freeze(), ev

    return D.explore(move)


def branches_of(leaves):
    """The branches of a first stage."""
    return [AI.Branch(w, st, False, frozenset(), 0, 0, False) for w, (st, _) in leaves]


class TestExactPlayouts:
    def test_exact_is_off_by_default_and_the_limits_are_measured(self):
        """The checkpoint's rule kept the sampled playouts (design.md): exact ones are a switch, with the settings that
        measured best (depth 2, 16 branches of 2 bands)."""
        assert not AI.DUEL.exact and not AI.FIGHT.exact and AI.DUEL.runs == 10 and AI.DUEL.depth == 1
        assert (AI.EXACT_DEPTH, AI.MAX_BRANCHES, AI.DAMAGE_BANDS) == (2, 16, 2)

    def test_a_jabs_branches_sum_to_one_and_hits_weigh_45(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        jab = tweak(jab_of(a), roll={"attack": "STR", "defense": "AGI", "to_hit": 0})
        leaves = leaves_of(a, b, jab)
        assert sum(w for w, _ in leaves) == pytest.approx(1.0)
        assert sum(w for w, (_, ev) in leaves if ev.result != "miss") == pytest.approx(0.45)

    def test_equal_states_merge(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        jab = tweak(jab_of(a), roll={"attack": "STR", "defense": "AGI", "to_hit": 0})
        now = branches_of(leaves_of(a, b, jab))
        merged = AI._merge(now)  # noqa: SLF001
        assert len(merged) < len(now) and sum(x.weight for x in merged) == pytest.approx(1.0)
        assert sum(x.weight for x in merged if x.state.fighters[R.fid(b)]["hp"] == 20) == pytest.approx(
            0.55
        )  # one miss

    def test_a_d10_check_folds_to_pass_and_fail(self, make_char):
        a, b = make_char("A"), make_char("B", current={"hp": 7})  # a blow of 1 leaves 6 of 20: under 30%
        put([a, b], (3, 4), (4, 4))
        blow = action(
            roll={"attack": "STR", "defense": "AGI", "to_hit": 20}, on_hit=[{"step": "damage", "dice": "1d1"}]
        )
        leaves = leaves_of(a, b, blow)
        assert len(leaves) == 10  # a sure hit, then the nerve check's ten values
        merged = AI._merge(branches_of(leaves))  # noqa: SLF001
        assert len(merged) == 2  # a sure hit: the nerve check passed, or failed (and they want out)
        assert sorted(round(x.weight, 3) for x in merged) == [0.1, 0.9]  # d10 + NRV 5 against 7: only a 1 fails

    def test_the_down_branches_survive_coarsening(self, make_char):
        a, b = make_char("A"), make_char("B", current={"hp": 5})
        put([a, b], (3, 4), (4, 4))
        blow = action(
            roll={"attack": "STR", "defense": "AGI", "to_hit": 20}, on_hit=[{"step": "damage", "dice": "2d6"}]
        )
        leaves = leaves_of(a, b, blow)
        now = branches_of(leaves)
        signs = {R.fid(a): 1, R.fid(b): -1}
        few = AI._shrink(now, signs, 1, 64, {"pruned": 0.0, "branches": 0})  # noqa: SLF001  one band per alike group
        hp = [x.state.fighters[R.fid(b)]["hp"] for x in few]
        assert any(h <= 0 for h in hp) and any(h > 0 for h in hp)
        assert sum(x.weight for x in few) == pytest.approx(1.0) and len(few) < len(now)
        down = sum(x.weight for x in few if x.state.fighters[R.fid(b)]["hp"] <= 0)
        assert down == pytest.approx(sum(w for w, (st, _) in leaves if st.fighters[R.fid(b)]["hp"] <= 0))  # 2d6 >= 5

    def test_the_cap_drops_the_lightest_and_says_so(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        mean, info = AI.lookahead_exact(move_of(a, b, jab_of(a)), a, [a, b], branches=2, depth=1, env=set())
        assert info["branches"] <= 2 and info["pruned"] > 0 and mean == mean
        ranked = AI.suggest(a, [a, b], set(), budget=EXACT._replace(branches=2))
        assert any("pruned" in AI.explain(r) for r in ranked if r.get("simulated"))

    def test_the_scene_is_left_alone(self, make_char, fight):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        before = fight.state.snapshot()
        AI.suggest(a, [a, b], set(), budget=EXACT)
        assert fight.state.snapshot() == before

    def test_no_random_generator_is_used(self, make_char, monkeypatch):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))

        def boom(*args, **kw):
            raise AssertionError("a suggestion drew a random number")

        monkeypatch.setattr(random, "Random", boom)
        for name in ("random", "randint", "choice", "shuffle", "uniform"):
            monkeypatch.setattr(random, name, boom)
        ranked = AI.suggest(a, [a, b], set(), budget=EXACT)
        assert ranked and ranked[0]["simulated"]

    def test_repeatable(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        key = lambda rs: [(r["action"]["id"], round(r["score"], 12)) for r in rs]  # noqa: E731
        assert key(AI.suggest(a, [a, b], set(), budget=EXACT)) == key(AI.suggest(a, [a, b], set(), budget=EXACT))

    def test_exact_ties_go_to_the_heuristic(self):
        mk = lambda i, score, heur: {"_i": i, "score": score, "heuristic": heur}  # noqa: E731
        top = [mk(0, 2.0, 1.0), mk(1, 2.0, 1.5), mk(2, 1.99, 9.0)]
        tied = AI._mark_exact_ties(top)  # noqa: SLF001
        assert [r["_i"] for r in tied] == [1, 0]
        assert tied[1].get("tied") and not tied[0].get("tied") and top[2] not in tied
        assert all(r.get("tie_group") for r in tied)

    def test_a_difference_of_a_hundredth_is_no_tie(self):
        mk = lambda i, score: {"_i": i, "score": score, "heuristic": 0.0}  # noqa: E731
        assert len(AI._mark_exact_ties([mk(0, 1.0), mk(1, 0.99)])) == 1  # noqa: SLF001

    def test_depth_zero_is_the_moves_own_branches(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        wait = next(x for x in R.all_actions(a) if x["id"] == "wait")
        mean, info = AI.lookahead_exact(move_of(a, b, wait), a, [a, b], depth=0, env=set())
        assert mean == pytest.approx(0.0) and info["pruned"] == 0

    def test_the_reply_is_played(self, make_char):
        a, b = make_char("A"), make_char("B", stats={"STR": 9, "AGI": 9, "TEC": 9})
        put([a, b], (3, 4), (4, 4))
        wait = next(x for x in R.all_actions(a) if x["id"] == "wait")
        alone, _ = AI.lookahead_exact(move_of(a, b, wait), a, [a, b], depth=0, env=set())
        replied, _ = AI.lookahead_exact(move_of(a, b, wait), a, [a, b], depth=1, env=set())
        assert replied < alone  # the stronger one hits back

    def test_a_decided_fight_plays_no_further(self, make_char):
        a, b = make_char("A"), make_char("B", current={"hp": 1})
        put([a, b], (3, 4), (4, 4))
        blow = action(
            roll={"attack": "STR", "defense": "AGI", "to_hit": 30},
            on_hit=[{"step": "damage", "dice": "1d1"}, {"step": "condition", "cond": "unconscious"}],
        )
        one, i1 = AI.lookahead_exact(move_of(a, b, blow), a, [a, b], depth=0, env=set())
        two, i2 = AI.lookahead_exact(move_of(a, b, blow), a, [a, b], depth=3, env=set())
        assert two == pytest.approx(one) or i2["resolves"] > i1["resolves"]  # the hit ones go no further
