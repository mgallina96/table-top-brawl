"""expect.py and R.opposed(): what a move would do, asked of the rules (v2-ai-from-rules).

The outcome classes with their exact weights, the facts the steps expect in each, the modifiers one function gives
both resolve() and the odds, the cells of a shove, and the way a move can be stopped on. Nothing is rolled here; the
agreement with the depth-0 branches of resolve() is in test_branches.py.
"""

from __future__ import annotations

import pytest

from conftest import common, tweak
from fights.engine import balance as B
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import resolve as R
from fights.engine import steps as S
from fights.engine.steps import query as Q
from fights.engine.steps.base import Expect, Step

BAR = "bar.json"


def put(chars: list, *cells: tuple, grid: dict | None = None) -> list:
    """Place `chars` on `cells`, in order (on `grid`)."""
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars, grid)
    return chars


def scene_of(a: dict, attacker: dict | None = None, defender: dict | None = None):
    """balance.scenario() of `a` between baselines at 5 (or the given sheets): the scenario and its command."""
    sc = B.scenario(a, attacker or B.baseline(5), defender or B.baseline(5))
    return sc, B.scenario_command(a, sc)


def weights(exp: X.Expectation) -> list[tuple[str, float]]:
    """(label, weight) of each class, rounded."""
    return [(c.label, round(c.weight, 4)) for c in exp.cases]


class TestOpposed:
    def test_str_vs_agi_is_45_and_15(self):
        sc, command = scene_of(tweak(common("haymaker"), roll={"to_hit": 0}))
        op = R.opposed(sc["state"], command)
        hit, crit = B.odds(op.atk, op.dfn)
        assert (round(hit, 2), round(crit, 2)) == (0.45, 0.15)

    def test_thresholds_are_the_crit_and_every_min_margin(self):
        sc, command = scene_of(common("haymaker"))
        assert R.opposed(sc["state"], command).thresholds == (3, R.CRIT_MARGIN)

    def test_balance_takes_its_modifiers_from_it(self):
        for aid in ("jab", "haymaker", "shove"):
            a = common(aid)
            sc, command = scene_of(a)
            op = R.opposed(sc["state"], command)
            assert B.roll_bonuses(a, sc) == (op.atk, op.dfn)

    def test_the_turn_start_and_the_cost_count(self):
        a = tweak(common("haymaker"), roll={"to_hit": 0})
        sc, command = scene_of(a)
        scene, who, target = R._command_scene(sc["state"], command, copy_it=True)  # noqa: SLF001  a working copy
        args = (who, a, target, scene.fighters)
        R.st(who)["stamina"] = 3  # +1 at the start of the turn, -3 for the haymaker: 1 left
        assert R.opposed_scene(*args, grid=scene.grid).atk == 5
        R.st(who)["stamina"] = 2  # ... 0 left: out of stamina, -2
        assert R.opposed_scene(*args, grid=scene.grid).atk == 5 - 2
        R.st(who)["conditions"]["winded"] = 2  # winded: no +1, and the condition's own -1
        assert R.opposed_scene(*args, grid=scene.grid).atk == 5 - 2 - 1


class TestClasses:
    def test_a_haymaker_between_baselines(self):
        a = tweak(common("haymaker"), roll={"to_hit": 0})
        sc, command = scene_of(a)
        exp = X.expect(sc["state"], command)
        assert weights(exp) == [("miss", 0.55), ("hit", 0.17), ("hit by 3+", 0.13), ("crit", 0.15)]
        assert sum(c.weight for c in exp.cases) == pytest.approx(1.0)
        dazed = sum(c.weight for c in exp.cases for e in c.events if e.what == "dazed")
        assert dazed == pytest.approx(0.28)
        for c in exp.cases[1:3]:
            damage = next(e for e in c.events if e.event is EV.Damaged)
            assert sum(v * q for v, q in damage.dist) == pytest.approx(4.5 + 0 if c.label == "hit" else 4.5)
        crit = next(e for e in exp.cases[3].events if e.event is EV.Damaged)
        assert sum(v * q for v, q in crit.dist) == pytest.approx(6.5)  # +2 on a crit

    def test_the_miss_brings_what_a_miss_brings(self):
        sc, command = scene_of(common("haymaker"))
        miss = X.expect(sc["state"], command).cases[0]
        assert miss.label == "miss" and not miss.hit
        assert any(e.what == "off_balance" and e.on == "self" for e in miss.events)
        assert not any(e.event is EV.Damaged for e in miss.events)

    def test_an_automatic_action_has_one_class(self):
        a = common("wait") if any(x["id"] == "wait" for x in R.common_actions()) else common("catch_breath")
        sc, command = scene_of(a)
        exp = X.expect(sc["state"], command)
        assert len(exp.cases) == 1 and exp.cases[0].weight == 1.0

    def test_the_facts_add_the_classes_up(self):
        a = tweak(common("haymaker"), roll={"to_hit": 0})
        sc, command = scene_of(a)
        facts = X.expect(sc["state"], command).facts()
        hit = next(f for f in facts if f.event is EV.Damaged)
        assert hit.p == pytest.approx(0.45) and sum(q for _, q in hit.dist) == pytest.approx(1.0)
        dazed = next(f for f in facts if f.what == "dazed")
        assert dazed.p == pytest.approx(0.28)
        assert next(f for f in facts if f.what == "off_balance").data == {"miss": True}

    def test_stamina_is_a_fact(self):
        sc, command = scene_of(common("haymaker"))
        facts = X.expect(sc["state"], command).facts()
        cost = next(f for f in facts if f.event == "stamina" and f.data is None)
        assert [v for v, _ in cost.dist] == [3] and cost.dist[0][1] == pytest.approx(1.0)

    def test_a_ranged_miss_is_still_thrown(self):
        a = common("throw_object") if any(x["id"] == "throw_object" for x in R.common_actions()) else None
        if a is None:
            pytest.skip("no throw in the fixtures")
        sc, command = scene_of(a)
        exp = X.expect(sc["state"], command)
        assert all(any(e.event is EV.ObjectThrown for e in c.events) for c in exp.cases)


class NewStep(Step):
    """A step type no AI knows: `slowed` for the defender on a hit."""

    kind = "test_slow"
    arranged = False
    SLOT = 12.0

    def apply(self, p: dict, ctx: S.StepCtx) -> None:
        """Nothing is resolved here."""

    def expected(self, p: dict, ctx: S.StepCtx) -> list[Expect]:
        """`slowed`, for the defender."""
        return [Expect(EV.ConditionApplied, 1.0, what="slowed")]


class TestNewStep:
    def test_a_step_is_reported_with_no_other_code(self, monkeypatch):
        monkeypatch.setitem(S.STEPS, "test_slow", NewStep())
        a = tweak(common("jab"), "test_slow")
        Q.forget(a)
        sc, command = scene_of(a)
        facts = X.expect(sc["state"], command).facts()
        slowed = next(f for f in facts if f.what == "slowed")
        assert slowed.p == pytest.approx(B.odds(*B.roll_bonuses(a, sc))[0])


class TestTheWay:
    def test_a_chair_may_stop_the_jab(self, make_char, fight):
        bar = R.load_map(str(R.MAPS_PATH / BAR))
        p = make_char("Pete Rammer", stats={"AGI": 3}, speed=3)
        z = make_char("Zoie Ross")
        put([p, z], (4, 8), (6, 8), grid=bar)
        jab = next(x for x in R.all_actions(p) if x["id"] == "jab")
        near = X.expect_scene(p, jab, z, None, [p, z], grid=bar, to=(5, 9))
        assert near.stopped() == pytest.approx(0.2)  # fail chance (6 - 3 - 1) / 10
        assert near.cases[0].label == X.STOPPED and near.cases[0].events == ()
        assert sum(c.weight for c in near.cases) == pytest.approx(1.0)
        clear = X.expect_scene(p, jab, z, None, [p, z], grid=bar, to=(5, 7))
        assert clear.stopped() == 0 and all(c.label != X.STOPPED for c in clear.cases)

    def test_plain_floor_never_stops(self, make_char, fight):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4), grid=R.default_grid())
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        assert X.expect_scene(a, jab, b, None, [a, b], grid=R.default_grid(), to=(4, 4)).stopped() == 0


class TestCells:
    def test_known_effects_of_a_cell(self, make_char, fight):
        g = R.load_map(str(R.MAPS_PATH / "shove_hazards.json"))
        a = make_char("A")
        put([a], (6, 3), grid=g)
        got = X.cells_events(a, [(4, 3)], "shoved", g)  # the stairwell: 2d6 and prone
        damage = next(e for e in got if e.event is EV.Damaged)
        assert sum(v * q for v, q in damage.dist) == pytest.approx(7.0)
        assert any(e.what == "prone" for e in got) and all(e.data["terrain"] == "the open stairwell" for e in got)

    def test_an_unrevealed_trap_is_plain_floor(self, make_char, fight):
        g = R.load_map(str(R.MAPS_PATH / "shove_hazards.json"))
        a = make_char("A")
        put([a], (6, 3), grid=g)
        with R.ai_view(a):
            assert X.cells_events(a, [(11, 6)], "shoved", g) == []

    def test_a_state_wide_question(self, make_char, fight):
        g = R.load_map(str(R.MAPS_PATH / "shove_hazards.json"))
        a = make_char("A")
        put([a], (6, 3), grid=g)
        state = fight.state.replace(defs=fight.state.defs.with_grid(g))
        assert X.expect_cells(state, R.fid(a), [(4, 3)], "shoved")
        assert R.expect_cells is X.expect_cells
