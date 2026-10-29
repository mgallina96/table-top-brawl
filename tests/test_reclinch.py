"""Re-clinching someone who can't act: the clean-up lets go of their clinches once (the `let_go` mark), so an opponent
can grab them again and pin, choke, drag or finish them; and a fighter clinched only with people who can't act is free
to walk away (move_block() with the scene).

Synthetic fighters (every stat 5) and ScriptedDice: attack 10 against defense 1 is a sure hit.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import ai as AI
from fights.engine import resolve as R
from conftest import ScriptedDice, action, common, saved_status, rec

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
    R.relate_scene(a, b, "clinch")
    R.st(b)["pinned_by"] = "A"
    conds(b).update(pinned=None, prone=None)
    return a, b


@pytest.fixture
def let_go(duo):
    """B went down and the clean-up let go: A and B at striking distance, B down."""
    a, b = duo
    down(b)
    R.cleanup_scene([a, b])
    assert R.get_range(a, b) == "striking"
    return a, b


def reclinch(a, b):
    """A lands `grab` on B, and the scene is cleaned up."""
    ev = rec(a.session.resolve(R.Command(actor=a, action=common("grab"), target=b, others=[a, b]), ScriptedDice(HIT)))
    assert ev["result"] != "miss", ev
    R.cleanup_scene([a, b])


# =========================================================================== the clean-up lets go once


class TestLetGoOnce:
    def test_the_cleanup_lets_go_once(self, duo):
        a, b = duo
        down(b)
        notes = R.cleanup_scene([a, b])
        assert ("A", "B can't keep hold: A is out of the clinch") in notes
        assert R.st(b).get("let_go") is True
        R.relate_scene(a, b, "clinch")  # A grabs B again
        assert R.cleanup_scene([a, b]) == []
        assert R.cleanup_scene([a, b]) == []
        assert R.get_range(a, b) == "clinch"

    def test_the_mark_clears_when_they_can_act(self, let_go):
        a, b = let_go
        back_up(b)
        assert R.cleanup_scene([a, b]) == []
        assert "let_go" not in R.st(b)

    def test_a_holder_who_cant_act_releases_every_time(self, let_go, make_char):
        """The mark stops the clinch rule only: someone who can't act never holds anyone down."""
        a, b = let_go
        R.relate_scene(a, b, "clinch")
        R.st(a)["pinned_by"] = "B"
        conds(a).update(pinned=None, prone=None)
        notes = R.cleanup_scene([a, b])
        assert notes == [("A", "B can't hold A any more")]
        assert R.st(a)["pinned_by"] is None and R.get_range(a, b) == "clinch"

    def test_going_down_a_second_time(self, let_go):
        a, b = let_go
        back_up(b)
        R.cleanup_scene([a, b])
        R.relate_scene(a, b, "clinch")
        down(b)
        R.cleanup_scene([a, b])
        assert R.get_range(a, b) == "striking"


# =========================================================================== what re-clinching unlocks


class TestReclinch:
    def test_grab_on_a_downed_opponent_stays_clinched(self, let_go):
        a, b = let_go
        reclinch(a, b)
        assert R.get_range(a, b) == "clinch"

    def test_pin_then_choke(self, let_go):
        a, b = let_go
        reclinch(a, b)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("pin"), target=b, others=[a, b]), ScriptedDice(HIT)))
        assert ev["result"] != "miss", ev
        R.cleanup_scene([a, b])
        assert R.st(b)["pinned_by"] == "A"
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("choke"), target=b, others=[a, b]), ScriptedDice(HIT)))
        assert ev["result"] != "miss", ev
        R.cleanup_scene([a, b])
        assert R.st(b)["pinned_by"] == "A" and R.st(b)["submission_progress"] == 1
        assert R.st(b)["submission_by"] == "A"

    def test_the_lock_closes_without_rolls(self, let_go):
        """Someone already down is locked like anyone, but has no pass-out check or yield check to roll."""
        a, b = let_go
        reclinch(a, b)
        a.session.resolve(R.Command(actor=a, action=common("pin"), target=b, others=[a, b]), ScriptedDice(HIT))
        for _ in range(3):
            rng = ScriptedDice(HIT)
            ev = rec(a.session.resolve(R.Command(actor=a, action=common("choke"), target=b, others=[a, b]), rng))
            assert "pass_out_check" not in ev and "yield_check" not in ev
            R.cleanup_scene([a, b])
        assert R.st(b)["submission_hold"]["by"] == "A" and R.st(b)["submission_progress"] == 3

    def test_no_progress_from_the_blow_that_puts_them_down(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "clinch")
        R.st(b)["hp"] = 2
        hit = action(id="crank", damage="1d6", submission=True, range=["clinch"])
        ev = rec(a.session.resolve(R.Command(actor=a, action=hit, target=b, others=[a, b]), ScriptedDice(HIT | {"damage": 6})))
        assert "B:down" in ev["flags"] and R.st(b)["submission_progress"] == 0

    def test_the_neck_snap_is_reachable(self, make_char):
        a, b = make_char("A", stats={"TEC": 7}), make_char("B")
        R.place_scene(a, (3, 5), [])
        R.place_scene(b, (4, 5), [a])
        R.relate_scene(a, b, "clinch")
        out_cold(b)
        R.cleanup_scene([a, b])
        assert R.why_not(a.session.state, R.Command(actor=a, action=common("neck_snap"), target=b, others=[a, b], env=set())) is not None  # not clinched any more
        reclinch(a, b)
        assert R.why_not(a.session.state, R.Command(actor=a, action=common("neck_snap"), target=b, others=[a, b], env=set())) is None

    def test_drag_a_downed_opponent(self, let_go):
        a, b = let_go
        reclinch(a, b)
        assert R.why_not(a.session.state, R.Command(actor=a, action=common("drag"), target=b, others=[a, b], env=set())) is None

    def test_knee_still_refuses_a_prone_target(self, let_go):
        a, b = let_go
        reclinch(a, b)
        why = R.why_not(a.session.state, R.Command(actor=a, action=common("knee"), target=b, others=[a, b], env=set()))
        assert why is not None and "prone" in why


# =========================================================================== walking away


class TestWalkAway:
    def test_free_to_leave_someone_who_cant_act(self, let_go):
        a, b = let_go
        R.relate_scene(a, b, "clinch")
        R.st(b)["pinned_by"] = "A"
        conds(b)["pinned"] = None
        assert R.move_block(a) == "clinched with B"  # without the scene: the safe answer
        assert R.move_block(a, [a, b]) is None
        assert R.reach_problem(a, (1, 5), [a, b]) is None
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[b], to=(1, 5)), ScriptedDice()))
        assert ev["moved"]["to"] == [1, 5]
        assert R.get_range(a, b) == "apart" and R.st(b)["pinned_by"] is None

    def test_held_by_someone_who_came_round(self, let_go):
        a, b = let_go
        R.relate_scene(a, b, "clinch")
        back_up(b)
        R.cleanup_scene([a, b])
        assert R.move_block(a, [a, b]) == "clinched with B"
        assert R.reach_problem(a, (2, 5), [a, b]) == "can't move: clinched with B"

    def test_the_cli_walks_away(self, capsys, let_go, fight):
        a, b = let_go
        R.relate_scene(a, b, "clinch")
        R.st(b)["pinned_by"] = "A"
        conds(b)["pinned"] = None
        fight.save()
        code = R.main(["act", a["_path"], "wait", "--with", b["_path"], "--to", "1,5"])
        out = json.loads(capsys.readouterr().out)
        assert code == 0, out
        assert saved_status(a["_path"])["position"] == [1, 5]
        assert saved_status(b["_path"])["pinned_by"] is None
        assert saved_status(a["_path"])["range"]["B"] == "apart"

    def test_the_cli_refuses_with_the_opponent_back_up(self, capsys, let_go, fight):
        a, b = let_go
        R.relate_scene(a, b, "clinch")
        back_up(b)
        R.cleanup_scene([a, b])
        fight.save()
        code = R.main(["act", a["_path"], "wait", "--with", b["_path"], "--to", "1,5"])
        out = json.loads(capsys.readouterr().out)
        assert code == 1 and "can't move: clinched with B" in out["reason"]

    def test_the_ai_offers_the_step_away(self, let_go, make_char):
        """A re-clinched a downed B; C stands farther off: A's moves include walking away towards C."""
        a, b = let_go
        c = make_char("C")
        R.place_scene(c, (8, 5), [a, b])
        R.relate_scene(a, b, "clinch")
        moves = AI.moves(a, [b, c], R.all_actions(a), set(), [a, b, c])
        assert any(m.to is not None and R.cell_dist(m.to, (4, 5)) > 1 for m in moves)
        back_up(b)
        R.cleanup_scene([a, b, c])
        moves = AI.moves(a, [b, c], R.all_actions(a), set(), [a, b, c])
        assert all(m.to is None for m in moves)  # held by B again



