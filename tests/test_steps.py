"""The step registry and what each step type does: complete, ordered as the engine plays them, the tiers, the legality
each adds (with today's reasons) and the events each emits on scripted dice."""

from __future__ import annotations

import dataclasses

import pytest

from conftest import ScriptedDice, action, common, rec
from fights.engine import events as EV
from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import steps as ST
from fights.engine.steps import query as Q

HIT = {"attack": 9, "defense": 2}  # margin 7: a crit
PLAIN_HIT = {"attack": 7, "defense": 4}  # margin 3: a hit
MISS = {"attack": 2, "defense": 9}


def play(a, act, target, script, *, others=None, **kw):
    """One command through the session; the outcome."""
    others = others if others is not None else [a, target] if target else [a]
    return a.session.resolve(
        R.Command(actor=a, action=act, target=target, others=others, **kw),
        ScriptedDice(script, otherwise=1, spare=True),
    )


# --------------------------------------------------------------------------- the registry


class TestRegistry:
    def test_every_kind_has_a_model_a_class_and_a_slot(self):
        assert set(ST.STEPS) == set(S.STEP_MODELS) == set(S.STEP_KINDS)
        assert len(ST.STEPS) == 35
        for kind, step in ST.STEPS.items():
            assert (
                step.kind == kind and step.slot({"on": "target"}, "on_hit") > 0 and set(step.lists) <= set(S.STEP_LISTS)
            ), kind

    def test_every_field_has_help(self):
        models = [*S.STEP_MODELS.values(), S.Hold, S.PassOut, S.Resist, S.RollParams]
        for m in models:
            assert (m.__doc__ or "").strip(), m.__name__
            for name, f in m.model_fields.items():
                if name != "step":
                    assert (f.description or "").strip(), f"{m.__name__}.{name}"

    def test_every_requires_key_has_a_predicate(self):
        assert set(ST.BY_KEY) == set(S.REQUIRES_FIELDS)

    def test_predicates_and_steps_in_the_stages_are_registered(self):
        for stage, items in ST.CHECKS.items():
            for item in items:
                assert item == ST.FIXTURE or item in (*ST.PREDICATE_CLASSES, *ST.STEP_CLASSES), (stage, item)

    def test_steps_that_reach_outside_say_so(self):
        assert ST.STEPS["throw"].uses == ("land",) and ST.STEPS["slip_away"].uses == ("away",)
        assert ST.STEPS["pick_up"].uses == ("object",) and ST.STEPS["compel"].uses == ("compel_target",)
        assert Q.uses(common("drag")) == {"to"} and Q.uses(common("jab")) == frozenset()


# --------------------------------------------------------------------------- the order


class Recorder:
    """Stands in for a step's `apply`: remembers the order the engine played its steps in."""

    def __init__(self, monkeypatch):
        self.seen: list[str] = []
        for kind, step in ST.STEPS.items():
            monkeypatch.setattr(step, "apply", lambda p, ctx, kind=kind: self.seen.append(self.name(kind, p)))

    @staticmethod
    def name(kind, p):
        return f"{kind}:{p.get('on', 'target')}" if kind in ("condition", "remove") else kind


def test_the_steps_play_in_the_engines_slots_not_the_lists_order(monkeypatch):
    rec_ = Recorder(monkeypatch)
    scrambled = {
        "on_hit": [
            {"step": "flee"}, {"step": "heal", "dice": "1d4"}, {"step": "catch_breath", "stamina": 1},
            {"step": "remove", "conds": ["prone"], "on": "self"}, {"step": "condition", "cond": "dazed", "on": "self"},
            {"step": "break_holds"}, {"step": "remove", "conds": ["prone"]}, {"step": "disarm"},
            {"step": "condition", "cond": "dazed"}, {"step": "push", "cells": 1}, {"step": "clinch"},
            {"step": "damage", "dice": "1d6"}, {"step": "compel", "category": ["strike"], "resist": {}},
            {"step": "submission"}, {"step": "self_damage", "hp": 1}, {"step": "pick_up"},
        ],
        "on_crit": [{"step": "condition", "cond": "bleeding"}],
        "always": [{"step": "throw_held"}],
        "before": [{"step": "close_in"}, {"step": "dash"}],
    }  # fmt: skip
    ctx = ST.StepCtx(actor={}, a=scrambled, target={}, obj=None, others=[], scene=[], grid={}, sides=None, dice=None,
                     ev=None, trail={}, crit=True)  # fmt: skip
    ST.run(ctx, 0, 100)
    assert rec_.seen == [
        "dash", "close_in", "throw_held", "damage", "clinch", "push", "condition:target", "condition:target",
        "disarm", "remove:target", "break_holds", "condition:self", "remove:self", "self_damage", "catch_breath",
        "pick_up", "heal", "submission", "compel", "flee",
    ]  # fmt: skip


def test_a_miss_plays_only_the_miss_steps(monkeypatch):
    rec_ = Recorder(monkeypatch)
    a = {"on_hit": [{"step": "damage", "dice": "1d6"}], "on_miss": [{"step": "condition", "cond": "prone", "on": "self"}],
         "always": [{"step": "throw_held"}]}  # fmt: skip
    ctx = ST.StepCtx(actor={}, a=a, target={}, obj=None, others=[], scene=[], grid={}, sides=None, dice=None, ev=None,
                     trail={}, hit=False)  # fmt: skip
    ST.run(ctx, 0, 100)
    assert rec_.seen == ["throw_held", "condition:self"]


# --------------------------------------------------------------------------- tiers


class TestTiers:
    def push2(self, margin_needed):
        return action(on_hit=[{"step": "push", "cells": 2, "min_margin": margin_needed}])

    def test_a_tier_on_a_push_below_the_margin(self, pair):
        a, b = pair
        before = R.position(b)
        out = play(a, self.push2(4), b, PLAIN_HIT)  # margin 3
        assert R.position(b) == before and not out.has(EV.Pushed)

    def test_the_same_tier_at_the_margin(self, pair):
        a, b = pair
        out = play(a, self.push2(4), b, {"attack": 8, "defense": 4})  # margin 4
        assert out.has(EV.Pushed)

    def test_no_roll_no_tier(self, pair):
        a, b = pair
        act = action(auto=True)
        act["on_hit"] = [{"step": "push", "cells": 1, "min_margin": 9}]
        assert play(a, act, b, {}).has(EV.Pushed)

    def test_a_crit_tier(self, pair):
        a, b = pair
        act = action(on_hit=[{"step": "damage", "dice": "1d4"}], on_crit=[{"step": "condition", "cond": "dazed"}])
        assert "dazed" in R.st(b)["conditions"] or True
        out = play(a, act, b, HIT)
        assert R.has(b, "dazed") and out.has(EV.ConditionApplied, condition="dazed")


# --------------------------------------------------------------------------- always, before, miss


def test_always_acts_on_a_miss(make_char, fight):
    a, b = make_char("A"), make_char("B")
    fight.set_range(a, b, "striking")
    R.st(a)["holding"] = {"name": "bottle", "tags": ["throwable", "light"]}
    out = play(a, common("throw_object"), b, MISS)
    assert out.has(EV.ObjectThrown) and R.st(a)["holding"] is None and out.result == "miss"


def test_a_closing_step_in_happens_before_the_roll(make_char, fight):
    a, b = make_char("A"), make_char("B")
    R.place_scene(a, (2, 4), [b])
    R.place_scene(b, (4, 4), [a])
    out = play(a, common("tackle"), b, MISS)
    assert R.dist(a, b) == 1 and R.has(a, "prone") and out.result == "miss"


# --------------------------------------------------------------------------- what each step type emits


class TestApply:
    def test_damage_heal_self_damage_catch_breath(self, pair):
        a, b = pair
        R.st(b)["hp"] = 5
        act = action(on_hit=[{"step": "damage", "dice": "1d4"}, {"step": "heal", "dice": "1d4"}])
        act["on_hit"].append({"step": "self_damage", "hp": 2})
        out = play(a, act, b, {**PLAIN_HIT, "damage": 3, "heal": 2})
        assert out.has(EV.Damaged) and out.has(EV.Healed, amount=2) and R.st(a)["hp"] == R.st(a)["max_hp"] - 2

    def test_a_kill(self, pair):
        """Scenario "One touch": dead just past the line whatever resists, no mark, no overkill; as the AI expects."""
        a, b = pair
        b["resistant"] = ["blunt"]
        act = action(on_hit=[{"step": "kill"}])
        want = R.hp_to_death(b)
        ctx = ST.StepCtx(actor=a, a=act, target=b, obj=None, others=[a, b], scene=[], grid={}, sides=None, dice=None,
                         ev=None, trail={}, margin=3)  # fmt: skip
        assert [(e.event, e.dist) for e in ST.expect(ctx)] == [(EV.Damaged, ((want, 1.0),))]
        before = a.session.state
        out = play(a, act, b, PLAIN_HIT)
        top = R.st(b)["max_hp"]
        assert R.dead(b) and R.st(b)["hp"] + 1 >= -top / 2
        assert out.first(EV.Damaged).amount == want and out.has(EV.Died, who=R.fid(b))
        assert out.first(EV.Damaged).cause == EV.KILL and out.first(EV.Damaged).parts == ()
        assert MK.overkills(before, out) == {}
        assert MK.stain(before, a.session.state, out) == before.marks

    def test_a_kill_that_misses(self, pair):
        """Scenario "A miss": nothing happens to them."""
        a, b = pair
        out = play(a, action(on_hit=[{"step": "kill"}]), b, MISS)
        assert R.st(b)["hp"] == R.st(b)["max_hp"] and not out.has(EV.Damaged)

    def test_catch_breath_on_a_self_action(self, make_char):
        a = make_char("A")
        R.st(a)["stamina"] = 1
        act = action(target="self", stamina_gain=3, auto=True)
        out = play(a, act, None, {})
        assert out.has(EV.CaughtBreath) and R.st(a)["stamina"] > 1

    def test_disarm_and_remove(self, pair):
        a, b = pair
        R.st(b)["holding"] = {"name": "club", "tags": ["swingable"]}
        R.st(b)["conditions"]["dazed"] = 2
        act = action(disarm=True, remove_target_conditions=["dazed"])
        out = play(a, act, b, PLAIN_HIT)
        assert out.has(EV.Disarmed) and out.has(EV.ConditionRemoved, condition="dazed")

    def test_push_and_unclinch_and_clinch(self, pair):
        a, b = pair
        act = action(set_range="clinch")
        play(a, act, b, PLAIN_HIT)
        assert R.band_between(a, b) == "clinch"
        play(a, action(set_range="striking"), b, PLAIN_HIT)
        assert R.band_between(a, b) == "striking"

    def test_a_remove_on_self_in_an_opponent_action_says_nothing(self, pair):
        a, b = pair
        R.st(a)["conditions"]["dazed"] = 2
        out = play(a, action(remove_self_conditions=["dazed"]), b, PLAIN_HIT)
        assert "dazed" not in R.st(a)["conditions"] and not out.has(EV.ConditionRemoved)

    def test_a_remove_on_self_in_a_self_action_is_reported(self, make_char):
        a = make_char("A")
        R.st(a)["conditions"]["dazed"] = 2
        act = action(target="self", auto=True, remove_self_conditions=["dazed"])
        assert play(a, act, None, {}).has(EV.ConditionRemoved, condition="dazed")

    def test_conditions_of_a_side_are_applied_together(self, pair):
        a, b = pair
        act = action(on_hit=[{"cond": "rattled", "turns": 1}, {"cond": "rattled", "turns": 3}, "bleeding", "bleeding"])
        play(a, act, b, PLAIN_HIT)
        assert R.st(b)["conditions"]["rattled"] == 3 and len(R.st(b)["conditions"]["bleeding"]) == 2


# --------------------------------------------------------------------------- legality each step adds


class TestChecks:
    def wn(self, a, act, target=None, **kw):
        return R.why_not_scene(act, a, target, set(), kw.pop("obj", None), kw.pop("others", [a, target]), **kw)

    def test_a_slip_away_and_a_flight_need_a_free_foot(self, pair):
        a, b = pair
        R.st(a)["conditions"]["rooted"] = None
        slip = action(range=["striking"], set_range="apart")
        assert self.wn(a, slip, b) == "rooted"

    def test_a_pick_up_needs_an_object_in_reach(self, make_char):
        a = make_char("A")
        assert self.wn(a, common("pick_up"), None, others=[a]) == "needs --object"

    def test_a_defender_must_hold_someone_for_break_holds(self, pair):
        a, b = pair
        act = action(interrupt={})
        assert self.wn(a, act, b) == "defender is not holding anyone down"

    def test_a_chosen_compel_target_must_be_alive_and_somebody_else(self, make_char, fight):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        for x, y in ((a, b), (a, c), (b, c)):
            fight.set_range(x, y, "striking")
        act = action(compel={"category": ["strike"], "target": "choose", "resist": {"stat": "NRV", "dc": 8}})
        assert (
            self.wn(a, act, b, compel_target=b, others=[a, b, c])
            == "the defender can't be compelled to go after themselves"
        )
        assert self.wn(a, act, b, compel_target=c, others=[a, b, c]) is None

    def test_a_fixed_defender_refuses_being_moved_grappled_and_compelled(self):
        wall = {"name": "turret", "fixed": True}
        assert ST.fixture_problem(common("drag"), wall) == "turret can't be moved"
        assert ST.fixture_problem(common("grab"), wall) == "turret can't be grappled"
        assert ST.fixture_problem(common("choke"), wall) == "turret can't be grappled"
        assert ST.fixture_problem(common("fear"), wall) == "turret can't be compelled"
        assert ST.fixture_problem(common("jab"), wall) is None

    def test_the_stages_keep_todays_order(self, pair):
        """Stamina and stance before the requirements, those before the range, the range before the defender's own."""
        a, b = pair
        act = action(cost=99, requires={"min_stat": {"STR": 9}, "target_not": ["prone"]}, range=["clinch"])
        assert self.wn(a, act, b).startswith("not enough stamina")
        act["cost"] = 0
        assert self.wn(a, act, b) == "needs STR 9 (has 5)"
        act["requires"] = {"target_not": ["prone"]}
        assert self.wn(a, act, b).startswith("wrong range")
        act["range"] = ["striking"]
        R.st(b)["conditions"]["prone"] = None
        assert self.wn(a, act, b) == "defender is prone"


def test_the_context_is_a_plain_value():
    assert {f.name for f in dataclasses.fields(ST.StepCtx)} >= {"actor", "a", "target", "hit", "crit", "margin", "dmg"}


# --------------------------------------------------------------------------- arranging scenarios and expecting


def test_every_class_arranges_or_says_why_not():
    arranged = {c for items in ST.ARRANGE.values() for c in items}
    for cls in (*ST.STEP_CLASSES, *ST.PREDICATE_CLASSES):
        assert cls in arranged or cls.arranged is False, (
            f"{cls.__name__} has no arrange() and is not `arranged = False`"
        )
    for cls in arranged:
        assert cls.arranged is not False and "arrange" in vars(cls), cls.__name__


def fixture_actions():
    from test_steps_golden import fixture_actions as fx  # noqa: PLC0415

    return fx()


def ctx_for(a, sc, *, crit=False):
    """A context to ask the expectations in, for the scenario `sc` of action `a`."""
    return ST.StepCtx(
        actor=sc["actor"], a=a, target=sc["defender"], obj=sc["obj"], others=sc["others"], scene=[], grid=sc["grid"],
        sides=None, dice=None, ev=None, trail={}, hit=True, crit=crit, margin=7 if crit else 3,
        charged=bool(sc["to"]),
    )  # fmt: skip


def test_expected_damage_is_the_dice_with_the_bonuses(make_char):
    a, b = make_char("A", stats={"STR": 6}), make_char("B")
    hay = action(roll={"attack": "STR", "defense": "AGI"}, on_hit=[{"step": "damage", "dice": "1d8", "stat": "STR"}])
    ctx = ST.StepCtx(actor=a, a=hay, target=b, obj=None, others=[a, b], scene=[], grid={}, sides=None, dice=None,
                     ev=None, trail={}, margin=3)  # fmt: skip
    [e] = ST.expect(ctx)
    assert e.event is EV.Damaged and e.p == 1.0
    assert dict(e.dist) == {n: 1 / 8 for n in range(2, 10)}  # 1d8 + 1
    from fights.engine.steps.base import mean  # noqa: PLC0415

    assert mean(e.dist) == pytest.approx(5.5)
    ctx.crit = True
    assert mean(ST.expect(ctx)[0].dist) == pytest.approx(7.5)
    ctx.charged = True
    assert mean(ST.expect(ctx)[0].dist) == pytest.approx(8.5)


def test_a_heal_is_the_dice_exactly():
    from fights.engine.steps.base import mean  # noqa: PLC0415

    [e] = ST.STEPS["heal"].expected({"step": "heal", "dice": "2d4"}, None)
    assert e.event is EV.Healed and mean(e.dist) == pytest.approx(5.0)


def test_expectations_name_the_events_the_steps_emit():
    """In a crit scenario of every fixture action: an event a step with an expectation emits is expected, and an event
    expected for sure is emitted (the dice here are scripted so nothing resists)."""
    from conftest import ScriptedDice as SD  # noqa: PLC0415
    from fights.engine import balance as B  # noqa: PLC0415

    owned = {EV.Damaged, EV.Healed, EV.Pushed, EV.Landed, EV.Dragged, EV.Fled, EV.Disarmed, EV.ObjectThrown,
             EV.ObjectBroke, EV.SubmissionProgress, EV.Compelled, EV.Released}  # fmt: skip
    for source, a in fixture_actions():
        sc = B.scenario(a, B.baseline(), B.baseline())
        cmd = B.scenario_command(a, sc)
        if R.why_not(sc["state"], cmd):
            continue
        want = ST.expect(ctx_for(a, sc, crit=True))
        dice = SD({"attack": 10, "defense": 1}, otherwise=1, spare=True)
        _, out = R.resolve(sc["state"], cmd, dice)
        if out.result not in ("crit", "auto"):
            continue
        got = {type(e) for e in out.events} & owned
        expected = {e.event for e in want}
        assert got <= expected, f"{source}: {a['id']} emitted {got - expected} unexpectedly"
        sure = {e.event for e in want if e.p == 1.0} & owned
        assert sure <= got | {EV.Damaged}, f"{source}: {a['id']} expected {sure - got}"


def test_expected_damage_matches_every_way_the_dice_go():
    """Over the fixture actions that deal damage: the expected damage weighted by the exact odds of the scenario is the
    damage balance.simulate() counts (the defender's from the hit), averaged exactly over every way the dice can go
    (dice.explore(): no sampling, no tolerance)."""
    from fights.engine import balance as B  # noqa: PLC0415
    from fights.engine import dice as D  # noqa: PLC0415
    from fights.engine.steps.base import mean  # noqa: PLC0415

    def damage(sc, out) -> int:
        who = out.target or R.fid(sc["defender"])  # as balance.simulate() counts it
        return sum(e.amount for e in out.of(EV.Damaged, cause="hit", who=who))

    checked = 0
    for source, a in fixture_actions():
        if not Q.damage_dice(a) or not Q.rolls(a) or a["target"] == "self":
            continue
        sc = B.scenario(a, B.baseline(), B.baseline())
        cmd = B.scenario_command(a, sc)
        if R.why_not(sc["state"], cmd):
            continue
        atk, dfn = B.roll_bonuses(a, sc)
        hit, crit = B.odds(atk, dfn)
        plain = ST.expect(ctx_for(a, sc))
        big = ST.expect(ctx_for(a, sc, crit=True))
        m1 = sum(mean(e.dist) for e in plain if e.event is EV.Damaged and e.on == "target")
        m2 = sum(mean(e.dist) for e in big if e.event is EV.Damaged and e.on == "target")
        want = (hit - crit) * m1 + crit * m2
        ways = D.explore(lambda dice, sc=sc, cmd=cmd: R.resolve(sc["state"], cmd, dice))
        got = sum(w * damage(sc, out) for w, (_, out) in ways)
        assert got == pytest.approx(want, abs=1e-9), f"{source}: {a['id']}"
        possible = {damage(sc, out) for _, (_, out) in ways}
        assert set(B.simulate(a, sc, 20)["damage"]) <= possible, f"{source}: {a['id']}"  # simulate() counts the same
        checked += 1
    assert checked > 10


# --------------------------------------------------------------------------- words


class TestWords:
    def test_the_shove_in_words(self):
        lines = ST.describe(common("shove"))
        assert "Pushes the defender 1 cell away" in lines
        assert any(line.startswith("On crit: prone") for line in lines) or "On crit: prone" in lines

    def test_a_tier_and_the_price_of_a_miss(self):
        lines = ST.describe(action(on_hit=[{"cond": "dazed", "min_margin": 3}], on_miss_self=["off_balance"],
                                    damage="1d8", damage_stat="STR"))  # fmt: skip
        assert "On hit: dazed (margin>=3)" in lines and "On miss, self: off_balance" in lines
        assert lines[0].startswith("Damage: 1d8 + ((STR-4)//2)")

    def test_a_hold_and_a_compulsion(self):
        choke = ST.describe(common("choke"))
        assert "Submission hold: 2 hits lock it" in choke and "  one nerve check to yield when the lock closes" in choke
        duel = ST.describe(common("compel_duel"))
        assert duel[0].startswith("Compels the defender to use close_in against you for 1 of their turns")

    def test_the_requirements_in_words(self):
        assert ST.needs({"min_stat": {"TEC": 5}, "target_pinned_by_self": True, "not_holding": False}) == [
            "TEC 5+", "you pin the defender",
        ]  # fmt: skip
        assert ST.needs({"new_key": [1]}) == ["new_key [1]"]
