"""Re-clinching someone who can't act: the clean-up lets go of their clinches once (a clinch made while they are out
has them in its `while_out`), so an opponent can grab them again and pin, choke, drag or finish them; and a fighter clinched only with people who can't act is free
to walk away (move_block() with the scene).

Synthetic fighters (every stat 5) and ScriptedDice: attack 10 against defense 1 is a sure hit.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import ai as AI
from fights.engine import resolve as R
from conftest import ScriptedDice, action, common, saved_grapples, saved_status, rec, clinch, put

HIT = {"attack": 10, "defense": 1}


def conds(c):
    return R.st(c)["conditions"]


def down(c):
    """`c` goes down (0 HP, on the ground)."""
    R.st(c)["hp"] = 0
    conds(c)["down"] = None


def out_cold(c, turns=3):
    conds(c)["unconscious"] = turns


def back_up(c):
    """`c` comes round and is on their feet again."""
    R.st(c)["hp"] = 10
    for k in ("down", "unconscious", "prone", "pinned"):
        conds(c).pop(k, None)


@pytest.fixture
def duo(make_char):
    """A and B clinched next to each other on the map, B pinned by A."""
    a, b = make_char("A"), make_char("B")
    R.place_scene(a, (3, 5), [])
    R.place_scene(b, (4, 5), [a])
    clinch(a, b)
    put(b, pinned_by="A")
    conds(b).update(prone=None)
    return a, b


@pytest.fixture
def let_go(duo):
    """B went down and the clean-up let go: A and B at striking distance, B down."""
    a, b = duo
    down(b)
    a.session.cleanup()
    assert R.band_between(a, b) == "striking"
    return a, b


def reclinch(a, b):
    """A lands `grab` on B, and the scene is cleaned up."""
    ev = rec(a.session.resolve(R.Command(actor=a, action=common("grab"), target=b, others=[a, b]), ScriptedDice(HIT)))
    assert ev["result"] != "miss", ev
    a.session.cleanup()


# =========================================================================== the clean-up lets go once


class TestLetGoOnce:
    def test_the_cleanup_lets_go_once(self, duo):
        a, b = duo
        down(b)
        notes = a.session.cleanup()
        assert ("A", "B can't keep hold: A is out of the clinch") in notes
        assert R.band_between(a, b) == "striking" and not a.session.state.grapples
        clinch(a, b, while_out=["B"])  # A grabs B again, down as they are
        assert a.session.cleanup() == []
        assert a.session.cleanup() == []
        assert R.band_between(a, b) == "clinch"
        assert a.session.state.grapples[0]["while_out"] == ["B"]

    def test_while_out_clears_when_they_can_act(self, let_go):
        a, b = let_go
        clinch(a, b, while_out=["B"])
        back_up(b)
        assert a.session.cleanup() == []
        assert a.session.state.grapples[0]["while_out"] == [] and R.band_between(a, b) == "clinch"

    def test_a_holder_who_cant_act_releases_every_time(self, let_go, make_char):
        """`while_out` stops the clinch rule only: someone who can't act never holds anyone down."""
        a, b = let_go
        clinch(a, b, while_out=["B"])
        put(a, pinned_by="B")
        conds(a).update(prone=None)
        notes = a.session.cleanup()
        assert notes == [("A", "B can't hold A any more")]
        assert R.pinned_by(a) is None and R.band_between(a, b) == "clinch"

    def test_going_down_a_second_time(self, let_go):
        a, b = let_go
        back_up(b)
        a.session.cleanup()
        clinch(a, b)
        down(b)
        a.session.cleanup()
        assert R.band_between(a, b) == "striking"


# =========================================================================== what re-clinching unlocks


class TestReclinch:
    def test_grab_on_a_downed_opponent_stays_clinched(self, let_go):
        a, b = let_go
        reclinch(a, b)
        assert R.band_between(a, b) == "clinch"

    def test_pin_then_choke(self, let_go):
        a, b = let_go
        reclinch(a, b)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("pin"), target=b, others=[a, b]), ScriptedDice(HIT))
        )
        assert ev["result"] != "miss", ev
        a.session.cleanup()
        assert R.pinned_by(b) == "A"
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("choke"), target=b, others=[a, b]), ScriptedDice(HIT))
        )
        assert ev["result"] != "miss", ev
        a.session.cleanup()
        assert R.pinned_by(b) == "A" and R.hold_progress(b) == 1
        assert R.hold_on(b)["holder"] == "A"

    def test_the_lock_closes_without_rolls(self, let_go):
        """Someone already down is locked like anyone, but has no pass-out check or yield check to roll."""
        a, b = let_go
        reclinch(a, b)
        a.session.resolve(R.Command(actor=a, action=common("pin"), target=b, others=[a, b]), ScriptedDice(HIT))
        for _ in range(3):
            rng = ScriptedDice(HIT)
            ev = rec(a.session.resolve(R.Command(actor=a, action=common("choke"), target=b, others=[a, b]), rng))
            assert "pass_out_check" not in ev and "yield_check" not in ev
            a.session.cleanup()
        assert R.hold_on(b)["holder"] == "A" and R.hold_progress(b) == 3

    def test_no_progress_from_the_blow_that_puts_them_down(self, make_char):
        a, b = make_char("A"), make_char("B")
        a.session.set_range(a, b, "clinch")
        R.st(b)["hp"] = 2
        hit = action(id="crank", damage="1d6", submission=True, range=["clinch"])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=hit, target=b, others=[a, b]), ScriptedDice(HIT | {"damage": 6})
            )
        )
        assert "B:down" in ev["flags"] and R.hold_progress(b) == 0

    def test_a_bear_hug_on_a_downed_opponent_holds_only_while_the_holder_can_act(self, make_char):
        """Found by the property tests (tests/test_properties.py, the maps): A bear-hugs a B who is down and already
        let go. The lock closes (their clinch has B in its `while_out`), and nothing outlives a holder who can't
        act: when A goes down the clean-up ends the pin, the hold and the clinch."""
        a, b = make_char("A", stats={"STR": 9}), make_char("B")
        a.session.set_range(a, b, "clinch")
        down(b)
        a.session.cleanup()
        assert R.band_between(a, b) == "striking"
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("bear_hug"), target=b, others=[a, b]), ScriptedDice(HIT))
        )
        assert ev["result"] != "miss", ev
        a.session.cleanup()
        assert R.hold_lock(b)["name"] == "bear hug" and R.pinned_by(b) == "A"
        assert R.clinch_between(a, b)["while_out"] == ["B"]
        down(a)
        a.session.cleanup()
        assert R.hold_on(b) is None and R.pinned_by(b) is None and not a.session.state.grapples

    def test_the_neck_snap_is_reachable(self, make_char):
        a, b = make_char("A", stats={"TEC": 7}), make_char("B")
        R.place_scene(a, (3, 5), [])
        R.place_scene(b, (4, 5), [a])
        clinch(a, b)
        out_cold(b)
        a.session.cleanup()
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("neck_snap"), target=b, others=[a, b], env=set())
            )
            is not None
        )  # not clinched any more
        reclinch(a, b)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("neck_snap"), target=b, others=[a, b], env=set())
            )
            is None
        )

    def test_drag_a_downed_opponent(self, let_go):
        a, b = let_go
        reclinch(a, b)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("drag"), target=b, others=[a, b], env=set()))
            is None
        )

    def test_knee_still_refuses_a_prone_target(self, let_go):
        a, b = let_go
        reclinch(a, b)
        why = R.why_not(a.session.state, R.Command(actor=a, action=common("knee"), target=b, others=[a, b], env=set()))
        assert why is not None and "prone" in why


# =========================================================================== walking away


class TestWalkAway:
    def test_free_to_leave_someone_who_cant_act(self, let_go):
        a, b = let_go
        clinch(a, b)
        put(b, pinned_by="A")
        assert R.move_block(a) is None  # the fight knows B can't act
        assert R.move_block(a, [a, b]) is None
        assert R.reach_problem(a, (1, 5), [a, b]) is None
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[b], to=(1, 5)), ScriptedDice()))
        assert ev["moved"]["to"] == [1, 5]
        assert R.band_between(a, b) == "apart" and R.pinned_by(b) is None

    def test_held_by_someone_who_came_round(self, let_go):
        a, b = let_go
        clinch(a, b)
        back_up(b)
        a.session.cleanup()
        assert R.move_block(a, [a, b]) == "clinched with B"
        assert R.reach_problem(a, (2, 5), [a, b]) == "can't move: clinched with B"

    def test_the_cli_walks_away(self, capsys, let_go, fight):
        a, b = let_go
        clinch(a, b)
        put(b, pinned_by="A")
        fight.save()
        code = R.main(["act", a["_path"], "wait", "--with", b["_path"], "--to", "1,5"])
        out = json.loads(capsys.readouterr().out)
        assert code == 0, out
        assert saved_status(a["_path"])["position"] == [1, 5]
        assert saved_grapples() == []  # the clinch and the pin ended with the walk

    def test_the_cli_refuses_with_the_opponent_back_up(self, capsys, let_go, fight):
        a, b = let_go
        clinch(a, b)
        back_up(b)
        a.session.cleanup()
        fight.save()
        code = R.main(["act", a["_path"], "wait", "--with", b["_path"], "--to", "1,5"])
        out = json.loads(capsys.readouterr().out)
        assert code == 1 and "can't move: clinched with B" in out["reason"]

    def test_the_ai_offers_the_step_away(self, let_go, make_char):
        """A re-clinched a downed B; C stands farther off: A's moves include walking away towards C."""
        a, b = let_go
        c = make_char("C")
        R.place_scene(c, (8, 5), [a, b])
        clinch(a, b)
        moves = AI.moves(a, [b, c], R.all_actions(a), set(), [a, b, c])
        assert any(m.to is not None and R.cell_dist(m.to, (4, 5)) > 1 for m in moves)
        back_up(b)
        a.session.cleanup()
        moves = AI.moves(a, [b, c], R.all_actions(a), set(), [a, b, c])
        assert all(m.to is None for m in moves)  # held by B again
