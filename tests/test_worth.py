"""ai.worth(): the quick score on the evaluation's scale (v2-ai-from-rules).

Each event the rules expect is worth, by default, the change it makes to `trouble()` of whoever it happens to, signed by
side; a short list of strategy parts replaces that. The scores are made from the rules' expectation of a move, and a
step no AI knows is scored with no AI code.
"""

from __future__ import annotations

import copy

import pytest

from conftest import action, clinch, common, pin, tweak
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps.base import Expect, dice_dist

NEUTRAL = {"style": AI.NEUTRAL}


@pytest.fixture
def duo(make_char):
    """A and B, enemies at striking range: the actor and the one a move is aimed at."""
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    return a, b


def look(actor, target, scene=None, **kw):
    """What AI.worth() judges a fact against."""
    return AI.Look(actor, target, scene or [actor, target], None, None, kw.pop("a", action()), **kw)


def total(parts):
    """The actor's gain of some parts."""
    return sum(p.amount for p in parts)


def delta(target, change):
    """trouble() of the target after `change(status)` less before (the status is restored)."""
    before = AI.trouble(target)
    s = R.st(target)
    saved = copy.deepcopy(s)
    change(s)
    after = AI.trouble(target)
    s.clear()
    s.update(saved)
    return after - before


class TestDefaultsAreTheTroubleChange:
    """Every event without an override is worth, to the actor, the change of the defender's trouble() it causes."""

    def test_damage(self, duo):
        a, b = duo
        e = Expect(EV.Damaged, 1.0, ((4, 1.0),))
        assert AI.trouble_of(e, b) == pytest.approx(delta(b, lambda s: s.update(hp=s["hp"] - 4)))
        assert next(p for p in AI.worth(e, look(a, b)) if "damage" in p.label).amount == pytest.approx(4)

    def test_healing(self, duo):
        a, b = duo
        R.st(b)["hp"] = 12
        e = Expect(EV.Healed, 1.0, dice_dist("1d6"))
        mean = sum(min(v, 8) * q for v, q in e.dist)
        assert AI.trouble_of(e, b) == pytest.approx(-mean)
        assert AI.trouble_of(e, b) == pytest.approx(delta(b, lambda s: s.update(hp=s["hp"] + mean)))

    def test_a_condition(self, duo):
        a, b = duo
        for cond in ("dazed", "slowed", "bolstered"):
            e = Expect(EV.ConditionApplied, 1.0, what=cond)
            assert AI.trouble_of(e, b) == pytest.approx(delta(b, lambda s: s["conditions"].update({cond: 2})))
            assert total(AI.worth(e, look(a, b))) == pytest.approx(AI.trouble_of(e, b))

    def test_a_condition_taken_off(self, duo):
        a, b = duo
        R.st(b)["conditions"]["dazed"] = 2
        e = Expect(EV.ConditionRemoved, 1.0, what="dazed")
        assert AI.trouble_of(e, b) == pytest.approx(delta(b, lambda s: s["conditions"].pop("dazed")))

    def test_a_pin(self, duo):
        a, b = duo
        e = Expect(EV.ConditionApplied, 1.0, what="pinned")
        before = AI.trouble(b)
        pin(a, b)
        assert AI.trouble_of(e, b) == pytest.approx(AI.trouble(b) - before)

    def test_a_disarm(self, make_char):
        a = make_char("A")
        b = make_char("B", current={"holding": {"name": "bat", "tags": ["swingable", "light"]}})
        R.set_range_scene(a, b, "striking")
        e = Expect(EV.Disarmed, 1.0, what="bat")
        assert AI.trouble_of(e, b) == pytest.approx(delta(b, lambda s: s.update(holding=None)))
        assert total(AI.worth(e, look(a, b))) == pytest.approx(AI.trouble_of(e, b))

    def test_stamina(self, duo):
        a, b = duo
        R.st(b)["stamina"] = 5
        gain = Expect(EV.CaughtBreath, 1.0, ((3, 1.0),))
        assert AI.trouble_of(gain, b) == pytest.approx(delta(b, lambda s: s.update(stamina=s["stamina"] + 3)))
        spent = Expect("stamina", 1.0, ((3, 1.0),))
        assert AI.trouble_of(spent, b) == pytest.approx(delta(b, lambda s: s.update(stamina=s["stamina"] - 3)))

    def test_a_lock(self, duo):
        a, b = duo
        e = Expect(EV.Locked, 1.0)
        clinch(a, b)
        before = AI.trouble(b)
        R.grapple_scene("hold", a, b, progress=0, lock=None)
        R.st(a)  # the relation without its lock: no hold trouble yet
        assert AI.trouble_of(e, b) == AI.HOLD_TROUBLE
        assert AI.trouble(b) == pytest.approx(before)

    def test_an_ally_is_the_other_sign(self, make_char):
        a, b = make_char("A", side="bar"), make_char("B", side="bar")
        R.set_range_scene(a, b, "striking")
        e = Expect(EV.Damaged, 1.0, ((4, 1.0),))
        assert total(AI.worth(e, look(a, b))) == pytest.approx(-4)


class TestParts:
    def test_dazed_is_its_chance_times_its_trouble(self, duo):
        a, b = duo
        hay = tweak(common("haymaker"), roll={"to_hit": 0})
        parts: list = []
        AI.value(hay, a, b, None, [a, b], why=parts, style=AI.NEUTRAL)
        assert dict(parts)["dazed"] == pytest.approx(0.28 * 2.5)
        assert AI.harm_of("dazed") == 2.5

    def test_finishing_is_a_chance(self, duo):
        a, b = duo
        R.st(b)["hp"] = 3
        strike = action(roll={"attack": "STR", "defense": "AGI"}, on_hit=[{"step": "damage", "dice": "1d8"}])
        parts: list = []
        AI.value(strike, a, b, None, [a, b], why=parts, style=AI.NEUTRAL)
        # a hit does 1d8 (rolls of 3 or more, 6/8, are enough), a crit 1d8 + 2 (every roll is)
        assert dict(parts)["can finish them"] == pytest.approx(6 * (0.30 * 6 / 8 + 0.15))

    def test_a_step_no_ai_knows(self, duo, monkeypatch):
        from fights import engine
        from fights.engine import steps as S
        from fights.engine.steps import query as Q

        class Slow(S.Step):
            kind = "test_slow"
            arranged = False
            SLOT = 12.0

            def apply(self, p, ctx):
                """Nothing is resolved here."""

            def expected(self, p, ctx):
                """`slowed` for the defender."""
                return [Expect(EV.ConditionApplied, 1.0, what="slowed")]

        monkeypatch.setitem(S.STEPS, "test_slow", Slow())
        a, b = duo
        slow = tweak(common("jab"), "test_slow")
        Q.forget(slow)
        sc = B.scenario(slow, B.baseline(5), B.baseline(5))
        chance = B.odds(*B.roll_bonuses(slow, sc))[0]
        parts: list = []
        AI.value(slow, a, b, None, [a, b], why=parts, style=AI.NEUTRAL)
        assert dict(parts)["slowed"] == pytest.approx(chance * AI.harm_of("slowed"))
        assert AI.harm_of("slowed") == 1.5
        assert engine is not None

    def test_the_parts_add_up_whatever_the_score(self, duo):
        a, b = duo
        for r in AI.suggest(a, [a, b], set(), deep=False):
            assert r["score"] == pytest.approx(sum(x for _, x in r["parts"]))

    def test_a_scramble_is_the_chance_to_beat_the_clincher(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "clinch")
        clinch(b, a)
        R.st(a)["conditions"]["prone"] = None
        scramble = next(x for x in R.all_actions(a) if x["id"] == "scramble_up")
        parts: list = []
        AI.value(scramble, a, None, None, [a, b], why=parts, style=AI.NEUTRAL)
        up = dict(parts)["getting up"]
        assert 0 < up < AI.GETTING_UP  # worth 8 only when it works

    def test_the_old_model_is_still_there_to_compare(self, duo, monkeypatch):
        a, b = duo
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        scores = {}
        for mode in ("legacy", "rules"):
            monkeypatch.setattr(AI, "SCORE", mode)
            scores[mode] = AI.value(jab, a, b, None, [a, b], style=AI.NEUTRAL)
        assert abs(scores["legacy"] - scores["rules"]) < 0.5
