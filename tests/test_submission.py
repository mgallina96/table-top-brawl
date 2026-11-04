"""Submissions (holds with a lock, hold effects, pass-out), the unconscious state and its wake-ups, interrupting a
hold (a third character), and the clean-up when a holder can no longer act.

Synthetic fighters again: every stat 5, so with ScriptedDice an `attack` X against a `defense` Y has
margin X - Y (+ to_hit + mods). HIT (attack 6, defense 5) is a plain hit. A submission hit rolls `pass_out` before
`yield`; a hold's effects (`hold_damage`) come at the end of the victim's own turn.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine.steps import query as Q
from conftest import ScriptedDice, action, common, saved_grapples, saved_status, rec, Events, put

HIT = {"attack": 6, "defense": 5}


def conds(c):
    return R.st(c)["conditions"]


def lock_action(**sub):
    """A pin-dependent submission move; `sub` is the submission spec."""
    return action(
        id="lock",
        name="test lock",
        category="grapple",
        range=["clinch"],
        defense="STR",
        requires={"target_pinned_by_self": True},
        submission=sub or True,
    )


@pytest.fixture
def held(pair):
    """A has B pinned in a clinch."""
    a, b = pair
    a.session.set_range(a, b, "clinch")
    put(b, pinned_by="A")
    conds(b).update(prone=None)
    return a, b


@pytest.fixture
def trio(make_char):
    """A pins B; C stands at striking range of A (and not of B)."""
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    a.session.set_range(a, b, "clinch")
    R.set_range_scene(c, a, "striking")
    put(b, pinned_by="A", submission_progress=1)
    conds(b).update(prone=None)
    return a, b, c


# =========================================================================== the submission object


class TestSubmission:
    def test_true_is_a_plain_lock_after_two_hits(self, held):
        a, b = held
        act = lock_action()
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT)))
        assert ev["submission_progress"] == 1 and "B:submission_locked" not in ev["flags"]
        assert R.hold_lock(b) is None
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT)))
        assert "B:submission_locked" in ev["flags"]
        hold = R.hold_lock(b)
        assert R.hold_on(b)["holder"] == "A" and hold["escape_penalty"] == 0 and hold["hold"] == {}

    def test_lock_at_is_configurable(self, held):
        a, b = held
        act = lock_action(lock_at=3)
        for n in (1, 2):
            ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT)))
            assert ev["submission_progress"] == n and R.hold_lock(b) is None
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT)))
        assert "B:submission_locked" in ev["flags"]

    def test_lock_records_the_move(self, held):
        a, b = held
        act = lock_action(lock_at=1, escape_penalty=4, hold={"stamina": 2})
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        assert R.hold_on(b)["holder"] == "A"
        assert R.hold_lock(b) == {"action": "lock", "name": "test lock", "escape_penalty": 4, "hold": {"stamina": 2}}

    def test_miss_does_not_progress(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1), target=b, others=()),
            ScriptedDice({"attack": 1, "defense": 10}),
        )
        assert R.hold_progress(b) == 0 and R.hold_lock(b) is None

    def test_progress_on_a_pinned_target_already_out(self, held):
        """Someone already out cold and pinned is locked like anyone; nothing is rolled for them (no pass-out, no
        yield check): reclinch-downed."""
        a, b = held
        conds(b)["unconscious"] = 2
        rng = ScriptedDice(HIT)
        ev = rec(
            a.session.resolve(
                R.Command(
                    actor=a, action=lock_action(lock_at=1, pass_out={"at": 1}, yield_check=True), target=b, others=()
                ),
                rng,
            )
        )
        assert ev["submission_progress"] == 1 and R.hold_on(b)["holder"] == "A"
        assert "pass_out_check" not in ev and "yield_check" not in ev

    def test_two_different_moves_share_the_counter(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=2, escape_penalty=1), target=b, others=()), ScriptedDice(HIT)
        )
        other = dict(lock_action(lock_at=2, escape_penalty=5), id="other", name="other lock")
        a.session.resolve(R.Command(actor=a, action=other, target=b, others=()), ScriptedDice(HIT))
        assert R.hold_lock(b)["name"] == "other lock"  # the latest move defines the hold
        assert R.hold_lock(b)["escape_penalty"] == 5


class TestYieldCheck:
    def test_rolled_once_when_the_lock_closes(self, held):
        a, b = held
        act = lock_action(lock_at=2, yield_check=True)
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"yield": 2}))
        )  # 2 + NRV 5 = 7 < 8
        assert ev["yield_check"] == {"roll": 7, "needed": 8, "passed": False, "parts": [["d10", 2], ["NRV", 5]]}
        assert "B:wants_to_yield" in ev["flags"]
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        )  # a third hit: no more checks
        assert "yield_check" not in ev

    def test_passed(self, held):
        a, b = held
        act = lock_action(lock_at=1, yield_check=True)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"yield": 3}))
        )
        assert ev["yield_check"]["passed"] and "B:wants_to_yield" not in ev["flags"]

    def test_unwilling_never_yields(self, held):
        a, b = held
        b["willing_to_yield"] = False
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=lock_action(lock_at=1, yield_check=True), target=b, others=()),
                ScriptedDice(HIT | {"yield": 1}),
            )
        )
        assert not ev["yield_check"]["passed"] and "B:wants_to_yield" not in ev["flags"]

    def test_rattled_is_worse(self, held):
        a, b = held
        conds(b)["rattled"] = 2
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=lock_action(lock_at=1, yield_check=True), target=b, others=()),
                ScriptedDice(HIT | {"yield": 5}),
            )
        )
        assert ev["yield_check"]["roll"] == 8 and ev["yield_check"]["passed"]  # 5 + 5 - 2 = 8


# =========================================================================== hold effects


class TestHold:
    def lock(self, held, **hold):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, hold=hold), target=b, others=()), ScriptedDice(HIT)
        )
        return a, b

    def test_nothing_happens_before_the_lock(self, held):
        a, b = held
        ev = rec(R.upkeep_scene(b, ScriptedDice()))
        assert R.st(b)["hp"] == 20 and ev["flags"] == []

    def test_stamina_conditions_and_damage_each_turn(self, held):
        a, b = self.lock(held, stamina=2, damage="1d4", conditions=["rattled"])
        ev = rec(R.upkeep_scene(b, ScriptedDice({"hold_damage": 3})))
        assert R.st(b)["hp"] == 17 and R.st(b)["stamina"] == 8
        assert "rattled" in conds(b)
        assert "B is held in a test lock" in ev["flags"]
        ev = rec(R.upkeep_scene(b, ScriptedDice({"hold_damage": 2})))
        assert R.st(b)["hp"] == 15 and R.st(b)["stamina"] == 6

    def test_stamina_floor_is_zero(self, held):
        a, b = self.lock(held, stamina=99)
        R.upkeep_scene(b, ScriptedDice())
        assert R.st(b)["stamina"] == 0

    def test_victim_who_acts_still_pays_at_end_of_turn(self, held):
        a, b = self.lock(held, damage="1d4")
        wait = common("wait")
        ev = rec(b.session.resolve(R.Command(actor=b, action=wait, others=()), ScriptedDice({"hold_damage": 2})))
        assert R.st(b)["hp"] == 18

    def test_hold_damage_can_down_and_ends_the_hold(self, held):
        a, b = self.lock(held, damage="1d4")
        put(b, hp=2)
        ev = rec(R.upkeep_scene(b, ScriptedDice({"hold_damage": 4})))
        assert "B:down" in ev["flags"] and R.hold_lock(b) is None
        assert R.hold_progress(b) == 0

    def test_hold_effects_stop_once_released(self, held):
        a, b = self.lock(held, damage="1d4")
        R.release_pin(b)
        R.upkeep_scene(b, ScriptedDice())  # no draw: nothing to roll
        assert R.st(b)["hp"] == 20

    def test_leaving_the_clinch_clears_the_hold(self, held):
        a, b = self.lock(held, damage="1d4")
        R.set_range_scene(a, b, "striking")
        assert R.hold_lock(b) is None and R.hold_progress(b) == 0

    def test_staying_in_the_clinch_keeps_it(self, held):
        a, b = self.lock(held, damage="1d4")
        a.session.set_range(a, b, "clinch")
        assert R.hold_on(b)["holder"] == "A"


class TestEscapePenalty:
    def test_penalises_a_move_that_breaks_the_pin(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, escape_penalty=3), target=b, others=()), ScriptedDice(HIT)
        )
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("break_free"), target=a, others=()),
                ScriptedDice({"attack": 8, "defense": 5}),
            )
        )  # margin 3 - 3 = 0
        assert ev["escape_penalty"] == 3 and ev["result"] == "miss"
        assert R.pinned_by(b) == "A"

    def test_only_while_locked(self, held):
        a, b = held
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("break_free"), target=a, others=()),
                ScriptedDice({"attack": 8, "defense": 5}),
            )
        )
        assert "escape_penalty" not in ev and ev["result"] == "hit"
        assert R.pinned_by(b) is None

    def test_applies_to_any_move_that_removes_pinned(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, escape_penalty=3), target=b, others=()), ScriptedDice(HIT)
        )
        wriggle = action(
            id="wriggle",
            category="grapple",
            range=["clinch"],
            attack="AGI",
            defense="STR",
            allow_pinned=True,
            allow_prone=True,
            remove_self_conditions=["pinned"],
        )
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=wriggle, target=a, others=()), ScriptedDice({"attack": 8, "defense": 5})
            )
        )
        assert ev["escape_penalty"] == 3

    def test_not_for_other_moves(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, escape_penalty=3), target=b, others=()), ScriptedDice(HIT)
        )
        bite = action(id="bite", range=["clinch"], allow_pinned=True, allow_prone=True)
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=bite, target=a, others=()), ScriptedDice({"attack": 6, "defense": 5})
            )
        )
        assert "escape_penalty" not in ev

    def test_escaping_ends_the_lock(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, escape_penalty=0), target=b, others=()), ScriptedDice(HIT)
        )
        b.session.resolve(
            R.Command(actor=b, action=common("break_free"), target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 5}),
        )
        assert R.hold_lock(b) is None and R.hold_progress(b) == 0
        assert R.band_between(a, b) == "striking"

    def test_failed_escape_keeps_it(self, held):
        a, b = held
        a.session.resolve(R.Command(actor=a, action=lock_action(lock_at=1), target=b, others=()), ScriptedDice(HIT))
        b.session.resolve(
            R.Command(actor=b, action=common("break_free"), target=a, others=()),
            ScriptedDice({"attack": 1, "defense": 10}),
        )
        assert R.hold_lock(b) is not None


# =========================================================================== pass out / unconscious


PASS_OUT = {"at": 2, "turns": 2, "check": "END", "dc": 10}


class TestPassOut:
    def test_failed_check_knocks_them_out(self, held):
        a, b = held
        act = lock_action(lock_at=2, pass_out=PASS_OUT)
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 4}))
        )  # 4 + END 5 = 9 < 10
        assert ev["pass_out_check"] == {"roll": 9, "needed": 10, "passed": False, "parts": [["d10", 4], ["END", 5]]}
        assert "B:unconscious" in ev["flags"] and "B passes out" in ev["beat"]
        assert conds(b)["unconscious"] == 2
        assert R.st(b)["hp"] == 20 and "down" not in conds(b)
        assert R.st(b)["knockdowns"] == 0 and "wounded" not in conds(b)
        assert R.hold_lock(b) is None and R.hold_progress(b) == 0
        assert R.pinned_by(b) == "A"  # the pin outlasts the choke
        assert not R.can_act(b)

    def test_passed_check_keeps_the_lock(self, held):
        a, b = held
        act = lock_action(lock_at=2, pass_out=PASS_OUT)
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 5}))
        )  # 10 >= 10
        assert ev["pass_out_check"]["passed"] and "unconscious" not in conds(b)
        assert R.hold_lock(b) is not None

    def test_each_step_past_the_threshold_is_harder(self, held):
        a, b = held
        act = lock_action(lock_at=1, pass_out={**PASS_OUT, "at": 2})
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT))
        a.session.resolve(
            R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 5})
        )  # needed 10, rolled 10
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 5}))
        )
        assert ev["pass_out_check"]["needed"] == 11 and "unconscious" in conds(b)

    def test_check_stat_and_dc_are_configurable(self, held):
        a, b = held
        put(b, hp=20)
        b["stats"]["WIT"] = 9
        act = lock_action(lock_at=1, pass_out={"at": 1, "check": "WIT", "dc": 14})
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 5}))
        )  # 5 + 9 = 14
        assert ev["pass_out_check"] == {"roll": 14, "needed": 14, "passed": True, "parts": [["d10", 5], ["WIT", 9]]}

    def test_default_turns_and_check(self, held):
        a, b = held
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, pass_out={"at": 1}), target=b, others=()),
            ScriptedDice(HIT | {"pass_out": 1}),
        )
        assert conds(b)["unconscious"] == 3

    def test_no_yield_roll_when_already_out(self, held):
        a, b = held
        act = lock_action(lock_at=1, pass_out={"at": 1}, yield_check=True)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice(HIT | {"pass_out": 1}))
        )  # only the pass-out roll is drawn
        assert "unconscious" in conds(b) and "yield_check" not in ev

    def test_drops_what_they_hold(self, held, fight):
        a, b = held
        put(b, holding={"name": "bottle", "tags": []})
        a.session.resolve(
            R.Command(actor=a, action=lock_action(lock_at=1, pass_out={"at": 1}), target=b, others=()),
            ScriptedDice(HIT | {"pass_out": 1}),
        )
        assert R.st(b)["holding"] is None and fight.state.ground[-1]["name"] == "bottle"
        fight.set_ground([])

    def test_the_real_choke_can_put_someone_out(self, held):
        a, b = held
        choke = common("choke")
        a.session.resolve(R.Command(actor=a, action=choke, target=b, others=()), ScriptedDice(HIT))
        a.session.resolve(
            R.Command(actor=a, action=choke, target=b, others=()), ScriptedDice(HIT | {"yield": 9})
        )  # yield check passes
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=choke, target=b, others=()), ScriptedDice(HIT | {"pass_out": 2})
            )
        )  # 2 + 5 = 7 < 10
        assert "unconscious" in conds(b) and "B:unconscious" in ev["flags"]


class TestUnconscious:
    def test_cannot_act(self, make_char):
        a = make_char("A", current={"conditions": {"unconscious": 2}})
        b = make_char("B")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("wait"), others=(), env=set()))
            == "actor is unconscious"
        )
        assert not R.can_act(a) and R.can_act(b)

    def test_is_prone_and_defenseless(self, make_char):
        a = make_char("A", current={"conditions": {"unconscious": 2}})
        assert R.has(a, "prone")
        assert R.mods(a) == (0, -10)

    def test_down_beats_unconscious(self, held):
        a, b = held
        conds(b)["unconscious"] = 3
        put(b, hp=3)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d6", range=["clinch"]), target=b, others=()),
                ScriptedDice({"attack": 6, "defense": 5, "damage": 6}),
            )
        )
        assert "B:down" in ev["flags"] and "unconscious" not in conds(b)

    def test_dead_is_not_unconscious(self, held):
        a, b = held
        conds(b)["unconscious"] = 3
        put(b, hp=-30)
        R.settle(b, Events(), was_down=True, was_dead=False)
        assert "unconscious" not in conds(b)

    def test_still_a_valid_target(self, held):
        a, b = held
        conds(b)["unconscious"] = 3
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("ground_pound"), target=b, others=(), env=set())
            )
            is None
        )

    def test_timer_ticks_on_their_skipped_turns_and_they_wake_dazed(self, make_char):
        b = make_char("B", current={"conditions": {"unconscious": 2}})
        ev = rec(R.upkeep_scene(b))
        assert conds(b) == {"unconscious": 1} and ev["flags"] == []
        ev = rec(R.upkeep_scene(b))
        assert "unconscious" not in conds(b) and "dazed" in conds(b)
        assert ev["flags"] == ["B:woke_up"]
        assert R.can_act(b)

    def test_bleeding_still_ticks(self, make_char):
        b = make_char("B", current={"conditions": {"unconscious": 3, "bleeding": [2]}})
        R.upkeep_scene(b)
        assert R.st(b)["hp"] == 19

    def test_bleeding_out_downs_them(self, make_char):
        b = make_char("B", current={"hp": 1, "conditions": {"unconscious": 3, "bleeding": [2]}})
        ev = rec(R.upkeep_scene(b))
        assert "B:down" in ev["flags"] and "unconscious" not in conds(b)

    def test_banded(self, make_char):
        b = make_char("B", current={"conditions": {"unconscious": 3}})
        assert "unconscious" in R.band(b)["conditions"]


class TestWakeUp:
    def hit(self, held, dmg):
        """Unconscious defenders are hit so easily that every hit is a crit (+2 damage)."""
        a, b = held
        conds(b)["unconscious"] = 3
        act = action(damage="1d6", range=["clinch"])
        return rec(
            a.session.resolve(
                R.Command(actor=a, action=act, target=b, others=()),
                ScriptedDice({"attack": 6, "defense": 5, "damage": dmg}),
            )
        ), b

    def test_a_hard_hit_wakes_them_dazed(self, held):
        ev, b = self.hit(held, 2)  # 2 + 2 = 4
        assert "B:woke_up" in ev["flags"] and "unconscious" not in conds(b)
        assert "dazed" in conds(b) and "B comes to, groggy" in ev["beat"]

    def test_a_light_hit_does_not(self, held):
        ev, b = self.hit(held, 1)  # 1 + 2 = 3
        assert "B:woke_up" not in ev["flags"] and "unconscious" in conds(b)

    def test_shake_awake(self, held):
        a, b = held
        conds(b)["unconscious"] = 3
        shake = common("shake_awake")
        assert R.why_not(a.session.state, R.Command(actor=a, action=shake, target=b, others=(), env=set())) is None
        ev = rec(a.session.resolve(R.Command(actor=a, action=shake, target=b, others=()), ScriptedDice()))
        assert "B:woke_up" in ev["flags"] and "unconscious" not in conds(b)
        assert "dazed" in conds(b)

    def test_shake_awake_needs_an_unconscious_target(self, held):
        a, b = held
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("shake_awake"), target=b, others=(), env=set()))
            == "defender is not unconscious"
        )

    def test_remove_target_conditions_is_generic(self, held):
        a, b = held
        conds(b)["rattled"] = 2
        act = action(auto=True, range=["clinch"], remove_target_conditions=["rattled", "blinded"])
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice()))
        assert "rattled" not in conds(b) and ev["removed_target_conditions"] == ["rattled"]

    def test_remove_target_conditions_only_on_a_hit(self, held):
        a, b = held
        conds(b)["rattled"] = 2
        act = action(range=["clinch"], remove_target_conditions=["rattled"])
        a.session.resolve(
            R.Command(actor=a, action=act, target=b, others=()), ScriptedDice({"attack": 1, "defense": 10})
        )
        assert "rattled" in conds(b)

    def test_help_still_only_heals_down(self, held):
        a, b = held
        conds(b)["unconscious"] = 3
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("help"), target=b, others=(), env=set()))
            == "defender is not down"
        )


# =========================================================================== interrupting a hold


class TestInterrupt:
    def pull(self, end="striking", **kw):
        return action(
            id="pull",
            name="pull",
            category="grapple",
            range=["striking", "clinch"],
            defense="STR",
            requires={"target_pins_someone": True},
            interrupt={"range": end, **kw},
        )

    @pytest.mark.parametrize("end", ["apart", "striking", "clinch"])
    def test_the_final_range_is_configurable(self, trio, end):
        a, b, c = trio
        ev = rec(
            c.session.resolve(R.Command(actor=c, action=self.pull(end), target=a, others=[a, b, c]), ScriptedDice(HIT))
        )
        assert R.band_between(a, b) == end and R.band_between(b, a) == end
        assert R.pinned_by(b) is None and not R.has(b, "pinned")
        assert R.hold_progress(b) == 0
        assert ev["released"] == ["B"] and "B:released" in ev["flags"]
        assert "B is pulled free of the hold" in ev["beat"]

    def test_clinch_is_kept_but_the_pin_is_gone(self, trio):
        a, b, c = trio
        c.session.resolve(R.Command(actor=c, action=self.pull("clinch"), target=a, others=[a, b, c]), ScriptedDice(HIT))
        assert R.clinched(b) and R.pinned_by(b) is None

    def test_default_range_is_striking(self, trio):
        a, b, c = trio
        act = self.pull()
        next(s for s in act["on_hit"] if s["step"] == "break_holds").pop("range")
        c.session.resolve(R.Command(actor=c, action=act, target=a, others=[a, b, c]), ScriptedDice(HIT))
        assert R.band_between(a, b) == "striking"

    def test_the_lock_is_cleared_too(self, trio):
        a, b, c = trio
        put(b, submission_hold={"by": "A", "escape_penalty": 3, "hold": {}})
        c.session.resolve(R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c]), ScriptedDice(HIT))
        assert R.hold_lock(b) is None

    def test_actor_target_range_is_the_actions_set_range(self, trio):
        a, b, c = trio
        act = self.pull("apart")
        act["on_hit"].insert(0, {"step": "clinch"})
        c.session.resolve(R.Command(actor=c, action=act, target=a, others=[a, b, c]), ScriptedDice(HIT))
        assert R.band_between(c, a) == "clinch" and R.band_between(a, b) == "apart"

    def test_a_miss_changes_nothing(self, trio):
        a, b, c = trio
        ev = rec(
            c.session.resolve(
                R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "released" not in ev
        assert R.pinned_by(b) == "A" and R.band_between(a, b) == "clinch"
        assert R.hold_progress(b) == 1

    def test_min_margin(self, trio):
        a, b, c = trio
        act = self.pull(min_margin=3)
        c.session.resolve(R.Command(actor=c, action=act, target=a, others=[a, b, c]), ScriptedDice(HIT))  # margin 1
        assert R.pinned_by(b) == "A"
        c.session.resolve(
            R.Command(actor=c, action=act, target=a, others=[a, b, c]), ScriptedDice({"attack": 9, "defense": 5})
        )  # margin 4
        assert R.pinned_by(b) is None

    def test_other_effects_still_apply_to_the_holder(self, trio):
        a, b, c = trio
        act = self.pull()
        act["on_hit"].append({"step": "condition", "cond": "off_balance"})
        c.session.resolve(R.Command(actor=c, action=act, target=a, others=[a, b, c]), ScriptedDice(HIT))
        assert "off_balance" in conds(a)

    def test_releases_everyone_the_holder_holds(self, make_char, trio):
        a, b, c = trio
        d = make_char("D")
        a.session.set_range(a, d, "clinch")
        put(d, pinned_by="A")
        conds(d).update(prone=None)
        ev = rec(
            c.session.resolve(R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c, d]), ScriptedDice(HIT))
        )
        assert sorted(ev["released"]) == ["B", "D"]

    def test_leaves_those_held_by_someone_else(self, make_char, trio):
        a, b, c = trio
        d = make_char("D")
        c.session.set_range(d, c, "striking")
        put(d, pinned_by="C")
        c.session.resolve(R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c, d]), ScriptedDice(HIT))
        assert R.pinned_by(d) == "C"

    def test_requires_a_hold_and_the_sheets(self, trio):
        a, b, c = trio
        assert "not holding anyone" in R.why_not(
            c.session.state, R.Command(actor=c, action=self.pull(), target=a, others=(), env=set())
        )  # B's sheet not given
        assert (
            R.why_not(c.session.state, R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c], env=set()))
            is None
        )
        assert "not holding anyone" in R.why_not(
            a.session.state, R.Command(actor=a, action=self.pull(), target=c, others=[a, b, c], env=set())
        )

    def test_requirement_without_the_interrupt(self, trio):
        a, b, c = trio
        act = action(requires={"target_pins_someone": True})
        assert R.why_not(c.session.state, R.Command(actor=c, action=act, target=a, others=[a, b, c], env=set())) is None
        assert (
            R.why_not(c.session.state, R.Command(actor=c, action=act, target=a, others=[a, c], env=set()))
            == "defender is not holding anyone down"
        )

    def test_the_common_pull_off(self, trio):
        a, b, c = trio
        pull = common("pull_off")
        assert (
            R.why_not(c.session.state, R.Command(actor=c, action=pull, target=a, others=[a, b, c], env=set())) is None
        )
        ev = rec(c.session.resolve(R.Command(actor=c, action=pull, target=a, others=[a, b, c]), ScriptedDice(HIT)))
        assert ev["released"] == ["B"]
        assert R.band_between(c, a) == "clinch" and R.band_between(a, b) == "striking"
        assert "off_balance" in conds(a)

    def test_works_on_a_holder_who_is_pinning_without_a_lock(self, trio):
        a, b, c = trio
        put(b, submission_progress=0)
        ev = rec(
            c.session.resolve(R.Command(actor=c, action=self.pull(), target=a, others=[a, b, c]), ScriptedDice(HIT))
        )
        assert ev["released"] == ["B"]

    def test_held_by(self, trio):
        a, b, c = trio
        assert [o["name"] for o in R.held_by(a, [a, b, c])] == ["B"]
        assert R.held_by(b, [a, b, c]) == [] and R.held_by(c, [a, b, c]) == []
        put(c, submission_hold={"by": "A"})
        assert [o["name"] for o in R.held_by(a, [a, b, c])] == ["B", "C"]


# =========================================================================== a holder who can't act


class TestCleanup:
    def test_down_holder_lets_go_and_the_clinch_ends(self, trio):
        a, b, c = trio
        put(a, hp=0)
        conds(a)["down"] = None
        notes = R.cleanup_scene([a, b, c])
        assert notes == [("B", "A can't hold B any more"), ("B", "A can't keep hold: B is out of the clinch")]
        assert R.pinned_by(b) is None and not R.has(b, "pinned")
        assert R.hold_progress(b) == 0
        assert R.band_between(a, b) == "striking"  # still next to each other, free to move away
        assert R.cleanup_scene([a, b, c]) == []  # idempotent

    def test_a_clinch_with_a_downed_partner_ends(self, trio):
        """No pin at all: a plain clinch ends when one of the pair goes down or out cold, so the other can move."""
        a, b, c = trio
        R.release_pin(b)
        conds(b).pop("prone", None)
        assert R.band_between(a, b) == "clinch"
        assert R.move_block(b)
        conds(a)["unconscious"] = 2
        R.cleanup_scene([a, b, c])
        assert R.band_between(a, b) == "striking" and not R.move_block(b)

    def test_a_downed_victim_is_let_go_too(self, trio):
        """The holder standing, the one pinned going down: the clinch ends and so does the pin."""
        a, b, c = trio
        put(b, hp=0)
        conds(b)["down"] = None
        R.cleanup_scene([a, b, c])
        assert R.band_between(a, b) == "striking" and R.pinned_by(b) is None

    def test_unconscious_holder_lets_go(self, trio):
        a, b, c = trio
        conds(a)["unconscious"] = 2
        R.cleanup_scene([a, b, c])
        assert R.pinned_by(b) is None

    def test_dead_holder_buries(self, trio):
        a, b, c = trio
        put(a, hp=-30)
        conds(a)["down"] = None
        notes = R.cleanup_scene([a, b, c])
        assert ("B", "A is dead: B is no longer in reach of them") in notes
        assert R.band_between(a, b) == "apart" and R.pinned_by(b) is None

    def test_a_holder_who_can_act_keeps_the_pin(self, trio):
        a, b, c = trio
        assert R.cleanup_scene([a, b, c]) == []
        assert R.pinned_by(b) == "A"

    def test_idempotent(self, trio):
        a, b, c = trio
        conds(a)["unconscious"] = 2
        R.cleanup_scene([a, b, c])
        assert R.cleanup_scene([a, b, c]) == []

    def test_lock_ends_with_the_holder(self, trio):
        a, b, c = trio
        put(b, submission_hold={"by": "A", "escape_penalty": 0, "hold": {}})
        conds(a)["unconscious"] = 2
        R.cleanup_scene([a, b, c])
        assert R.hold_lock(b) is None

    def test_knocking_out_the_holder_frees_the_victim(self, trio):
        """A third character knocks the holder out: after the usual clean-up the victim is free."""
        a, b, c = trio
        put(a, hp=2)
        ev = rec(
            c.session.resolve(
                R.Command(actor=c, action=action(damage="1d6", range=["striking"]), target=a, others=()),
                ScriptedDice(HIT | {"damage": 6}),
            )
        )
        assert "A:down" in ev["flags"]
        R.cleanup_scene([a, b, c])
        assert R.pinned_by(b) is None

    def test_pinned_victim_can_act_again_after(self, trio):
        a, b, c = trio
        conds(a)["unconscious"] = 2
        R.cleanup_scene([a, b, c])
        assert R.why_not(b.session.state, R.Command(actor=b, action=common("wait"), others=(), env=set())) is None
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=common("jab"), target=a, others=(), env=set()))
            is not None
        )  # still prone: needs get_up


# =========================================================================== command line


def run(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def scene(make_char, tmp_path):
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    a.session.set_range(a, b, "clinch")
    R.set_range_scene(c, a, "striking")
    put(b, pinned_by="A", submission_progress=1)
    conds(b).update(prone=None)
    for x in (a, b, c):
        x.session.save()
    return tmp_path / "A.json", tmp_path / "B.json", tmp_path / "C.json"


class TestCli:
    def test_interrupt_needs_the_victim_sheet(self, capsys, scene):
        a, b, c = scene
        before = [p.read_bytes() for p in scene]
        code, out = run(capsys, "act", c, "pull_off", a, "--seed", 1)
        assert code == 1 and out["error"] == "more sheets needed" and "B" in out["reason"]
        assert [p.read_bytes() for p in scene] == before

    def test_interrupt_with_the_victim_sheet(self, capsys, scene):
        a, b, c = scene
        code, ev = run(capsys, "act", c, "pull_off", a, "--with", b, "--seed", 1)
        assert code == 0
        if ev["result"] != "miss":
            assert not saved_grapples()  # the pin and the clinch are gone from the saved state

    def test_with_is_saved_and_dry_run_leaves_it(self, capsys, scene, fight):
        a, b, c = scene
        state = fight.folder / R.STATE
        before = b.read_bytes(), state.read_bytes()
        run(capsys, "act", c, "pull_off", a, "--with", b, "--seed", 1, "--dry-run")
        assert (b.read_bytes(), state.read_bytes()) == before

    def test_a_downed_holder_frees_an_unloaded_victim_without_a_warning(self, capsys, scene, fight):
        a, b, c = scene
        holder = fight.join(R.load(str(a)))
        R.st(holder)["hp"] = 0
        R.st(holder)["conditions"]["down"] = None
        fight.save()
        _, ev = run(capsys, "act", a, "wait", "--force")
        assert not any("pass their sheet" in f for f in ev["flags"])
        assert not any(g["kind"] == "pin" for g in saved_grapples())

    def test_duplicate_sheet_is_refused(self, capsys, scene):
        a, b, c = scene
        with pytest.raises(SystemExit):
            R.main(["act", str(c), "pull_off", str(a), "--with", str(a)])

    def test_options_lists_pull_off_only_with_the_sheet(self, capsys, scene):
        a, b, c = scene
        _, without = run(capsys, "options", c, a)
        assert without["blocked"]["pull_off"] == "defender is not holding anyone down"
        _, with_b = run(capsys, "options", c, a, "--with", b)
        assert "pull_off" in {u["id"] for u in with_b["usable"]}

    def test_a_holder_going_down_frees_the_victim_in_the_files(self, capsys, scene, fight):
        a, b, c = scene
        holder = fight.join(R.load(str(a)))
        R.st(holder)["hp"] = 1
        fight.save()
        stab = migrate_action(
            {
                "id": "smash",
                "name": "smash",
                "category": "strike",
                "target": "opponent",
                "range": ["striking"],
                "cost": 0,
                "attack": "STR",
                "defense": "AGI",
                "to_hit": 20,
                "damage": "1d6",
            }
        )
        cdata = json.loads(c.read_text())
        cdata["actions"].append(stab)
        c.write_text(json.dumps(cdata))
        code, ev = run(capsys, "act", c, "smash", a, "--with", b, "--seed", 1)
        assert code == 0 and "A:down" in ev["flags"]
        assert not any(g["kind"] == "pin" for g in saved_grapples())
