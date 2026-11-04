"""Grapples are relations in the fight state (v2-grid-relations): one clinch per pair, a pin and a hold per held fighter,
what keeps them consistent (`prune_grapples()` after every move, cleanup) and what ends them. grappling and
fight-state specs.

Synthetic fighters (every stat 5) and ScriptedDice: attack 10 against defense 1 is a sure hit.
"""

from __future__ import annotations

import pytest

from conftest import ScriptedDice, action, arrange, clinch, common, end_grapples, rec
from fights.engine import resolve as R

HIT = {"attack": 10, "defense": 1}


def run(a, act, b=None, dice=None, **kw):
    """`a` plays `act` on `b` (a Command on the session's state) and the record comes back."""
    return rec(a.session.resolve(R.Command(actor=a, action=act, target=b, **kw), dice or ScriptedDice(HIT)))


def kinds(session) -> list[str]:
    return sorted(g["kind"] for g in session.state.grapples)


def stand(c, x, y):
    """Put a fighter on a cell without any rule (a test's arrangement), through the session."""
    c.session.update(lambda scene: R.st(scene.by_id[R.fid(c)]).update(position=[x, y]))


# =========================================================================== the relations


class TestRelations:
    def test_a_grab_is_one_clinch_and_no_range_key(self, pair):
        a, b = pair
        run(a, common("grab"), b)
        (g,) = a.session.state.grapples
        assert (g["kind"], g["holder"], g["held"], g["while_out"]) == ("clinch", "A", "B", [])
        assert "range" not in R.st(a) and "range" not in R.st(b)
        assert R.band_between(a, b) == R.band_between(b, a) == "clinch"

    def test_either_side_of_a_clinch(self, make_char):
        """B made the clinch: A can't move and A's scramble_up contests B, as when A made it."""
        a, b = make_char("A"), make_char("B")
        b.session.set_range(b, a, "clinch")
        assert a.session.state.grapples[0]["holder"] == "B"
        assert R.move_block(a) == "clinched with B" and R.move_block(b) == "clinched with A"
        R.st(a)["conditions"]["prone"] = None
        ev = run(a, common("scramble_up"), dice=ScriptedDice({"attack": 6, "defense": 5}))
        assert [c["vs"] for c in ev["contests"]] == ["B"]

    def test_a_pin_is_a_relation_and_a_derived_condition(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        R.st(b)["conditions"]["prone"] = None
        before = R.mods(b)
        run(a, common("pin"), b)
        assert [g["kind"] for g in a.session.state.grapples] == ["clinch", "pin"]
        assert R.has(b, "pinned") and R.pinned_by(b) == "A"
        assert "pinned" not in R.st(b)["conditions"]  # never stored
        assert R.mods(b)[1] == before[1] - 3  # still -3 defense
        assert "pinned" in R.band(b)["conditions"] and R.band(b)["pinned_by"] == "A"

    def test_a_hit_that_pins_an_adjacent_pair_also_clinches_them(self, pair):
        a, b = pair
        pinning = action(id="stamp", category="grapple", on_hit=["pinned"], range=["striking"])
        assert R.band_between(a, b) == "striking"
        run(a, pinning, b)
        assert kinds(a.session) == ["clinch", "pin"] and R.band_between(a, b) == "clinch"

    def test_one_hold_per_held_and_someone_elses_resets(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        b.session.set_range(b, a, "clinch")
        c.session.set_range(c, b, "clinch")
        lock = action(id="lock", category="grapple", range=["clinch"], submission=True)
        run(a, lock, b)
        assert R.hold_on(b)["holder"] == "A" and R.hold_progress(b) == 1
        run(c, lock, b)
        holds = [g for g in a.session.state.grapples if g["kind"] == "hold"]
        assert len(holds) == 1 and holds[0]["holder"] == "C" and holds[0]["progress"] == 1  # A's progress is gone

    def test_the_lock_closes_at_lock_at(self, pair):
        a, b = pair
        lock = action(
            id="lock",
            name="test lock",
            category="grapple",
            range=["clinch"],
            submission={"lock_at": 2, "escape_penalty": 3, "hold": {"stamina": 1}},
        )
        a.session.set_range(a, b, "clinch")
        run(a, lock, b)
        assert R.hold_lock(b) is None and R.hold_progress(b) == 1
        ev = run(a, lock, b)
        assert "B:submission_locked" in ev["flags"]
        assert R.hold_lock(b) == {"action": "lock", "name": "test lock", "escape_penalty": 3, "hold": {"stamina": 1}}
        assert R.hold_progress(b) == 2

    def test_a_submission_outside_a_clinch_makes_the_clinch(self, pair):
        a, b = pair
        lock = action(id="lock", category="grapple", range=["striking", "clinch"], submission=True)
        run(a, lock, b)
        assert kinds(a.session) == ["clinch", "hold"]

    def test_grapple_helpers_refuse_what_cant_be(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        a.session.set_range(a, b, "striking")
        scene = a.session.state.thaw()
        sa, sb = scene.by_id["A"], scene.by_id["B"]
        with pytest.raises(ValueError, match="needs a clinch"):
            R.grapple_scene("pin", sa, sb)
        with pytest.raises(ValueError, match="both need a cell"):
            R.grapple_scene("clinch", sa, scene.by_id["C"])
        with pytest.raises(ValueError, match="unknown grapple"):
            R.grapple_scene("wrestle", sa, sb)
        R.grapple_scene("clinch", sa, sb)
        R.grapple_scene("pin", sa, sb)
        R.grapple_scene("pin", sb, sa)  # a pin replaces the one on the same held fighter only
        assert sorted((g["kind"], g["held"]) for g in scene.grapples) == [("clinch", "B"), ("pin", "A"), ("pin", "B")]


# =========================================================================== what keeps them consistent


class TestPruning:
    @pytest.fixture
    def held(self, make_char):
        """A pins B and holds a locked choke on them; C stands next to A, off B."""
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        for who, cell in ((a, (5, 5)), (b, (6, 5)), (c, (6, 6))):
            stand(who, *cell)
        clinch(a, b)
        arrange(
            b,
            pinned_by="A",
            submission_progress=2,
            submission_hold={"by": "A", "action": "choke", "name": "choke", "escape_penalty": 3, "hold": {}},
        )
        assert kinds(a.session) == ["clinch", "hold", "pin"]
        return a, b, c

    def test_shoved_apart(self, held):
        a, b, c = held
        run(c, common("shove"), a)
        assert R.position(a) == (4, 4)
        assert a.session.state.grapples == ()  # the pin and the lock went with the clinch

    def test_a_move_ends_them(self, held):
        a, b, _ = held
        a.session.update(lambda scene: R.move_to(scene.by_id["A"], (2, 2)))
        assert a.session.state.grapples == ()

    def test_not_back_by_walking_back(self, held):
        a, b, _ = held
        a.session.update(lambda scene: R.move_to(scene.by_id["A"], (2, 2)))
        a.session.update(lambda scene: R.move_to(scene.by_id["A"], (5, 5)))
        assert R.band_between(a, b) == "striking" and a.session.state.grapples == () and not R.has(b, "pinned")

    def test_slipping_away(self, held):
        a, b, _ = held
        slip = action(
            id="slip",
            category="movement",
            range=["striking", "clinch"],
            set_range="apart",
            cost=0,
            attack="AGI",
            defense="STR",
        )
        run(a, slip, b)
        assert R.band_between(a, b) == "apart" and not any(
            R.fid(a) in (g["holder"], g["held"]) and R.fid(b) in (g["holder"], g["held"])
            for g in a.session.state.grapples
        )

    def test_death_ends_them(self, held):
        a, b, _ = held
        R.st(a)["hp"] = -30
        a.session.cleanup()
        assert a.session.state.grapples == () and R.position(a) is None and not R.has(b, "pinned")

    def test_a_victim_who_dies_ends_them(self, held):
        a, b, _ = held
        R.st(b)["hp"] = -30
        a.session.cleanup()
        assert a.session.state.grapples == ()

    def test_fleeing_ends_them(self, held):
        a, b, _ = held
        a.session.update(lambda scene: R.leave_grid(scene.by_id["A"]))
        assert a.session.state.grapples == () and R.position(a) is None

    def test_leaving_the_scene_ends_them(self, held):
        a, b, _ = held
        a.session.leave(a)
        assert a.session.state.grapples == ()

    def test_a_drag_keeps_them(self, held):
        a, b, c = held
        end_grapples(a, b)
        clinch(a, b)
        stand(c, 9, 9)
        run(a, common("drag"), b, others=[a, b])
        assert R.dist(a, b) == 1 and kinds(a.session) == ["clinch"]

    def test_a_pin_without_its_clinch_cannot_stay(self, held):
        a, b, _ = held
        a.session.update(
            lambda scene: scene.grapples.__setitem__(slice(None), [g for g in scene.grapples if g["kind"] != "clinch"])
        )
        a.session.update(lambda scene: R.prune_grapples(scene))
        assert a.session.state.grapples == ()

    def test_unplaced_fighters_are_apart_and_in_no_grapple(self, make_char):
        a, b = make_char("A"), make_char("B")
        a.session.set_range(a, b, "striking")
        newcomer = make_char("N")
        assert R.band_between(a, newcomer) == R.band_between(newcomer, a) == "apart"
        with pytest.raises(ValueError, match="both need a cell"):
            R.grapple_scene("clinch", a.session.state.thaw().by_id["A"], a.session.state.thaw().by_id["N"])


# =========================================================================== what the outcome and the bands say


class TestBands:
    def test_nothing_to_keep_in_step(self, make_char):
        a, b = make_char("A"), make_char("B")
        stand(a, 3, 4)
        stand(b, 4, 4)
        assert R.band_between(a, b) == "striking" and "range" not in R.st(a) and "range" not in R.st(b)
        stand(b, 6, 4)  # shoved away: nothing was written about the distance, nothing to rewrite
        assert R.band_between(a, b) == "apart" and "range" not in R.st(a) and "range" not in R.st(b)

    def test_locked_together_and_only_those_in_reach_are_listed(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        stand(a, 3, 4)
        stand(b, 4, 4)
        stand(c, 8, 4)  # four cells from both
        ev = run(a, common("grab"), b)
        assert ev["target_state"]["range"] == {"A": "clinch"}  # no entry for C: apart
        assert ev["actor_state"]["range"] == {"B": "clinch"}
        assert "They are locked together." in ev["summary"]

    def test_the_dead_and_the_fled_are_apart(self, make_char):
        a, b = make_char("A"), make_char("B")
        a.session.set_range(a, b, "striking")
        R.st(b)["hp"] = -30
        assert R.band_between(a, b) == "apart" and R.reach_of(a) == {}


def test_the_ais_hypothetical_cell_leaves_no_trace(make_char):
    """AI.at(): the actor on another cell for a while (a clinch with someone who can't act ends there), then the
    position and the grapples are exactly as they were: nothing leaks into the real scene."""
    from fights.engine import ai as AI

    a, b = make_char("A"), make_char("B")
    stand(a, 3, 4)
    stand(b, 4, 4)
    clinch(a, b)
    arrange(b, pinned_by="A")
    R.st(b).update(hp=0)
    R.st(b)["conditions"].update(down=None)
    scene = a.session.state.thaw()
    me = scene.by_id["A"]
    before = (R.position(me), [dict(g) for g in scene.grapples])
    with AI.at(me, (9, 9)):
        assert R.band_between(me, scene.by_id["B"]) == "apart" and scene.grapples == []
    assert (R.position(me), scene.grapples) == before
