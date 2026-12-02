"""Actions of several hits (multi-hit-actions): the fields, each hit's target, each hit a contest of its own, the
shells of an area, lost hits, the words, the map's animation, the command line, the AI's view of them.

Fighters are synthetic sheets (`make_char`) on small rooms written to tmp_path (`room()`); the dice are scripted by
name, in the order each name is drawn: per hit `attack`, `defense`, then `damage` when it lands (`"defense:B"` is
B's defense die only).
"""

from __future__ import annotations

import copy
import itertools
import json

import pytest

from conftest import ScriptedDice, action, always, status, use_grid
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.present.map import draw as MD

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
OPEN = ["." * 20] * 10

# the common flurry as base ships it (a sheet's own copy: the fixtures' pool has none)
FLURRY = {
    "id": "flurry",
    "name": "flurry of blows",
    "category": "strike",
    "target": "opponent",
    "range": ["striking", "clinch"],
    "cost": 2,
    "hits": 2,
    "spread": True,
    "roll": {"attack": "TEC", "defense": "AGI", "to_hit": -1},
    "requires": {"self_type": ["humanoid"]},
    "on_hit": [{"step": "damage", "dice": "1d4", "stat": "STR"}],
}


def barrage(**kw) -> dict:
    """The Mortar's barrage without the held mortar: three shells, a burst of one, TEC against AGI at -1."""
    a = {
        "id": "barrage",
        "name": "barrage",
        "category": "improvised",
        "target": "area",
        "area": {"shape": "burst", "size": 1, "aim_range": 40},
        "cost": 4,
        "hits": 3,
        "spread": True,
        "roll": {"attack": "TEC", "defense": "AGI", "to_hit": -1},
        "on_hit": [
            {"step": "damage", "dice": "2d8", "type": "piercing"},
            {"step": "condition", "cond": "burning", "min_margin": 3},
            {"step": "condition", "cond": "prone", "min_margin": 3},
        ],
        "source": "common",
    }
    a.update(kw)
    return a


def blows(hits=2, **kw) -> dict:
    """A strike of `hits` hits: TEC against AGI, 1d4 on each hit (no stat), as given."""
    return {
        **action(
            id="blows", name="blows", roll={"attack": "TEC", "defense": "AGI"},
            on_hit=kw.pop("on_hit", [{"step": "damage", "dice": "1d4"}]),
        ),
        "hits": hits,
        **kw,
    }  # fmt: skip


def room(tmp_path, rows=OPEN) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL}}), encoding="utf-8")
    return R.load_map(str(path))


@pytest.fixture
def grid(tmp_path, fight):
    g = room(tmp_path)
    use_grid(fight, g)
    return g


def put(fight, *placed):
    for c, cell in placed:
        fight.place(c, cell)


def act(fight, actor, a, dice, **kw):
    if isinstance(a, dict) and R.aimed_area(a):
        dice = {"area_precision": always(10)} | dice  # every shell on its mark, unless the test says
    return fight.act(R.Command(actor=actor, action=a, **kw), ScriptedDice(dice))


def hp(c) -> int:
    return c.status["hp"]


def begins(out) -> list:
    return [(e.target, e.hit, e.of) for e in out.of(EV.HitBegins)]


# =========================================================================== the fields


class TestFields:
    def test_three_hits_are_valid(self):
        assert S.action_errors(blows(3)) == []

    def test_a_barrage_is_valid(self):
        assert S.action_errors(barrage()) == []

    def test_too_many_hits(self):
        assert S.action_errors(blows(7))

    def test_spread_needs_hits(self):
        a = blows(2, spread=True)
        del a["hits"]
        assert any("spread needs hits" in e for e in S.action_errors(a))

    def test_no_clinching_twice(self):
        a = blows(2, on_hit=[{"step": "clinch"}])
        errors = S.action_errors(a)
        assert errors and "clinch" in errors[0]

    def test_not_on_oneself(self):
        a = {"id": "x", "name": "x", "category": "defense", "target": "self", "hits": 2,
             "on_hit": [{"step": "condition", "cond": "guarding", "on": "self"}]}  # fmt: skip
        assert S.action_errors(a)


# =========================================================================== the targets of the hits


class TestTargets:
    def test_unassigned_hits_go_to_the_first(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        three = blows(3, spread=True)
        out = act(fight, a, three, {"attack": [1, 1, 1], "defense": [9, 9, 9]}, targets=("B", "C"))
        assert begins(out) == [("B", 1, 3), ("C", 2, 3), ("B", 3, 3)]

    def test_one_target_only(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        why = R.why_not(fight.state, R.Command(actor=a, action=blows(2), targets=("B", "C")))
        assert why == R.ONE_TARGET == "this action strikes one target"

    def test_a_second_target_out_of_reach(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (9, 5)))
        why = R.why_not(fight.state, R.Command(actor=a, action=FLURRY, targets=("B", "C")))
        assert why is not None and "wrong range" in why and "C" in why

    def test_more_targets_than_hits(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        why = R.why_not(fight.state, R.Command(actor=a, action=FLURRY, targets=("B", "C", "B")))
        assert why == "more targets than hits (3/2)"

    def test_the_log_keeps_them_only_when_they_spread(self):
        both = R.Command(actor="A", action="flurry", targets=("B", "C"))
        assert both.target == "B" and both.record()["targets"] == ["B", "C"]
        assert "targets" not in R.Command(actor="A", action="flurry", targets=("B", "B")).record()
        assert R.Command.from_record(both.record()) == both


# =========================================================================== each hit a contest of its own


class TestContests:
    def test_one_lands_one_misses(self, make_char, fight, grid):
        # TEC 6 + 5 = 11 against AGI 4 + 3 = 7 (a hit by 4; the spec's 7 would be a crit), then 8 against 10
        two = blows(2, on_hit=[{"step": "damage", "dice": "1d4", "stat": "STR"}])
        a, b = make_char("A", {"TEC": 6}), make_char("B", {"AGI": 4})
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, two, {"attack": [5, 2], "defense": [3, 6], "damage": [3]}, target=b)
        assert len(out.of(EV.HitBegins)) == 2
        assert [e.result for e in out.of(EV.Attacked)] == ["hit", "miss"]
        assert [e.amount for e in out.of(EV.Damaged, who="B")] == [3]
        assert hp(b) == 17 and out.result == "hit"

    def test_each_hit_rolls_its_own_damage(self, make_char, fight, grid):
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, blows(2), {"attack": [5, 5], "defense": [1, 1], "damage": [2, 4]}, target=b)
        assert [e.amount for e in out.of(EV.Damaged, who="B")] == [2, 4]
        assert hp(b) == 14

    def test_a_crit_on_the_second_hit_only(self, make_char, fight, grid):
        two = blows(2, on_crit=[{"step": "condition", "cond": "prone"}])
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, two, {"attack": [4, 8], "defense": [2, 2], "damage": [1, 1]}, target=b)
        assert [e.margin for e in out.of(EV.Attacked)] == [2, 6]
        prone = [i for i, e in enumerate(out.events) if isinstance(e, EV.ConditionApplied) and e.condition == "prone"]
        second = [i for i, e in enumerate(out.events) if isinstance(e, EV.HitBegins)][1]
        assert prone and prone[0] > second  # given by the second hit
        assert R.has(b, "prone") and out.result == "crit"

    def test_spread_over_two(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        out = act(fight, a, FLURRY, {"attack": [5, 5], "defense": [1, 1], "damage": [2, 3]}, targets=("B", "C"))
        assert [(e.who, e.amount) for e in out.of(EV.Damaged, cause="hit")] == [("B", 2), ("C", 3)]

    def test_the_cost_once(self, make_char, fight, grid):
        # 5 stamina, +1 at the start of the turn, then the cost once: 4 (the spec's 3 left out the turn's +1)
        three = blows(3, cost=2)
        a, b = make_char("A", current={"stamina": 5}), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        act(fight, a, three, {"attack": [1, 1, 1], "defense": [9, 9, 9]}, target=b)
        assert a.status["stamina"] == 5 + 1 - 2

    def test_the_actors_own_step_once(self, make_char, fight, grid):
        two = blows(
            2, on_hit=[{"step": "damage", "dice": "1d4"}, {"step": "condition", "cond": "off_balance", "on": "self"}]
        )
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, two, {"attack": [5, 5], "defense": [1, 1], "damage": [1, 1]}, target=b)
        assert len(out.of(EV.ConditionApplied, who="A")) == 1 and R.has(a, "off_balance")

    def test_the_same_as_one_hit(self, make_char, fight, grid, tmp_path):
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        start = fight.state
        _, two = R.step(start, R.Command(actor="A", action=blows(2), target="B"),
                        ScriptedDice({"attack": [5, 1], "defense": [2, 9], "damage": [3]}))  # fmt: skip
        after_two, _ = R.step(start, R.Command(actor="A", action=blows(2), target="B"),
                              ScriptedDice({"attack": [5, 1], "defense": [2, 9], "damage": [3]}))  # fmt: skip
        one = {k: v for k, v in blows(2).items() if k != "hits"}
        after_one, _ = R.step(start, R.Command(actor="A", action=one, target="B"),
                              ScriptedDice({"attack": 5, "defense": 2, "damage": 3}))  # fmt: skip
        assert two.result == "hit"
        assert after_two.fighters["B"] == after_one.fighters["B"]


# =========================================================================== area hits


class TestShells:
    @pytest.fixture
    def field(self, make_char, fight, grid):
        a = make_char("A", {"TEC": 4})  # 8 + 4 - 1 = 11 against B's 2 + 5: a hit by 4 (burning, prone), no crit
        b, c = make_char("B"), make_char("C")
        put(fight, (a, (2, 4)), (b, (10, 4)), (c, (14, 4)))
        return a, b, c

    def test_three_shells_two_places(self, fight, field):
        a, b, c = field
        dice = {"attack": [8, 3, 7], "defense:B": [2, 4], "defense:C": [5], "damage": [9, 6], "nerve": [10]}
        out = act(fight, a, barrage(), dice, aims=((10, 4), (14, 4)))
        assert [(e.aim, e.hit) for e in out.of(EV.HitBegins)] == [((10, 4), 1), ((14, 4), 2), ((10, 4), 3)]
        assert [(e.target, e.result) for e in out.of(EV.Attacked)] == [("B", "hit"), ("C", "miss"), ("B", "hit")]
        assert [e.amount for e in out.of(EV.Damaged, who="B", cause="hit")] == [9, 6]
        assert not out.has(EV.Damaged, who="C")

    def test_nothing_left_to_hit(self, make_char, fight, field):
        a, b, _ = field
        b.session.state = b.session.state.with_status("B", {**b.status, "hp": 1})
        out = act(fight, a, barrage(), {"attack": [8], "defense:B": [2], "damage": [12]}, aim=(10, 4))
        assert R.dead(b)
        assert [(e.hit, e.reason) for e in out.of(EV.HitLost)] == [(2, "nobody"), (3, "nobody")]
        assert len(out.of(EV.AreaStruck)) == 1  # and no more dice: the script has none

    def test_one_place_only(self, fight, field):
        a, _, _ = field
        a2 = barrage(spread=False)
        why = R.why_not(fight.state, R.Command(actor=a, action=a2, aims=((10, 4), (14, 4))))
        assert why == R.ONE_PLACE == "this action strikes one place"

    def test_a_shell_aimed_too_far(self, fight, field):
        a, _, _ = field
        far = barrage(area={"shape": "burst", "size": 1, "aim_range": 9})
        why = R.why_not(fight.state, R.Command(actor=a, action=far, aims=((10, 4), (14, 4))))
        assert why == "the shell on 14,4: too far to aim"

    def test_one_shell_is_an_area_as_ever(self, fight, field):
        a, b, _ = field
        one = {k: v for k, v in barrage().items() if k not in ("hits", "spread")}
        out = act(fight, a, one, {"attack": [8], "defense:B": [2], "damage": [9]}, aim=(10, 4))
        assert not out.has(EV.HitBegins) and [e.amount for e in out.of(EV.Damaged, who="B", cause="hit")] == [9]


# =========================================================================== lost hits


class TestLostHits:
    def test_pushed_out_of_reach(self, make_char, fight, grid):
        two = blows(2, on_hit=[{"step": "push", "cells": 2}])
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, two, {"attack": [9], "defense": [1]}, target=b)
        assert [(e.hit, e.reason) for e in out.of(EV.HitLost)] == [(2, "out_of_reach")]
        assert len(out.of(EV.Attacked)) == 1  # no second attack die (the script has one)

    def test_blows_on_the_body(self, make_char, fight, grid):
        """Scenario "Blows on the body": B (max HP 20) down at 0 takes 4 hits of 6: dead at -12 on the second, the
        last two still land on the body (-18, -24), each its damage only; one death; the lumps for 14 past the line."""
        a = make_char("A")
        b = make_char("B", current={"hp": 0, "conditions": {"down": None}})
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(
            fight,
            a,
            blows(4, on_hit=[{"step": "damage", "dice": "1d6"}, {"step": "condition", "cond": "dazed"}]),
            {"attack": [9] * 4, "defense": [1] * 4, "damage": [4] * 4},  # a crit on the down: +2, 6 a hit
            target=b,
        )
        assert not out.has(EV.HitLost) and len(out.of(EV.Died)) == 1
        assert [e.amount for e in out.of(EV.Damaged, who="B", cause="hit")] == [6, 6, 6, 6] and hp(b) == -24  # noqa: PLR2004
        third = next(i for i, e in enumerate(out.events) if isinstance(e, EV.HitBegins) and e.hit == 3)  # noqa: PLR2004
        assert not any(isinstance(e, EV.ConditionApplied) for e in out.events[third:])  # the body: its damage only
        (lumps,) = [m for m in fight.state.marks if m["kind"] == "lumps"]
        assert lumps["over"] == 0.7  # noqa: PLR2004  14 past the death line (-10) of 20 max HP
        sprays = [m for m in fight.state.marks if m["kind"] == "spray"]
        assert [m.get("over") for m in sprays] == [None, 0.1, 0.4, 0.7]

    def test_dead_before_another_blow_lands_elsewhere(self, make_char, fight, grid):
        """A spread action's hit on someone else still goes there after its first target died."""
        a, b, c = make_char("A"), make_char("B", current={"hp": 1}), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        out = act(
            fight,
            a,
            blows(2, spread=True, on_hit=[{"step": "damage", "dice": "2d8"}]),
            {"attack": [9, 9], "defense": [1, 1], "damage": [16, 3]},
            target=b,
            targets=(R.fid(b), R.fid(c)),
        )
        assert R.dead(b) and not out.has(EV.HitLost) and hp(c) == R.st(c)["max_hp"] - 5  # noqa: PLR2004  3, +2 for the crit

    def test_down_but_still_a_target(self, make_char, fight, grid):
        a, b = make_char("A"), make_char("B", current={"hp": 2})
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, blows(2), {"attack": [5, 5], "defense": [1, 1], "damage": [4, 1]}, target=b)
        assert not out.has(EV.HitLost) and len(out.of(EV.Attacked)) == 2
        hurt = [e.amount for e in out.of(EV.Damaged, who="B", cause="hit")]
        assert len(hurt) == 2 and hp(b) == 2 - sum(hurt)


# =========================================================================== the words


class TestNarration:
    def test_two_blows_told(self, make_char, fight, grid):
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        out = act(fight, a, blows(2), {"attack": [5, 1], "defense": [2, 9], "damage": [3]}, target=b)
        beat = N.beat(out)
        assert beat.index("blow 1/2 on B: it works") < beat.index("blow 2/2 on B: it misses")
        words = N.summary(out)
        assert "lands one of two" in words and not any(ch.isdigit() for ch in words)

    def test_a_blow_lost(self, make_char, fight, grid):
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        pushing = blows(2, on_hit=[{"step": "push", "cells": 2}])
        out = act(fight, a, pushing, {"attack": [9], "defense": [1]}, target=b)
        assert "blow 2/2: blow finds nobody" in N.beat(out)
        assert "The next blow finds nobody" in N.summary(out)

    def test_both_landed(self):
        rows = [{"result": "hit", "lost": None}, {"result": "crit", "lost": None}]
        assert N.hits_count_words(rows) == "lands both"
        assert N.hits_count_words([*rows, {"result": "miss", "lost": None}]) == "lands two of three"
        assert N.hits_count_words([{"result": "miss", "lost": None}, {"lost": "dead"}]) == "misses every blow"


# =========================================================================== the map's animation


def _flashes(anim) -> list:
    """The frames' full flashes in order: (cell, colour) of each frame that flashes at full colour."""
    return [(c, v) for f in anim for c, v in f.flash.items() if isinstance(v, str)]


class TestAnimation:
    def test_two_flashes_in_order(self, make_char, fight, grid):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        before = fight.state.view().fighters
        out = act(fight, a, FLURRY, {"attack": [5, 1], "defense": [1, 9], "damage": [2]}, targets=("B", "C"))
        anim = MD.build_animation(out, before, fight.state.view().fighters, grid)
        assert _flashes(anim) == [((6, 5), MD.HIT_BG), ((5, 6), MD.MISS_BG)]
        assert any(f.duration == MD.HIT_GAP and not f.flash for f in anim)

    def test_shells_one_after_another(self, make_char, fight, grid):
        tube = {"name": "launcher", "tags": ["ranged"], "damage": "1d6"}
        a = make_char("A", {"TEC": 4}, starting_status=status(holding=tube))
        b, c = make_char("B"), make_char("C")
        put(fight, (a, (2, 4)), (b, (10, 4)), (c, (14, 4)))
        shot = barrage(on_hit=[{"step": "damage", "held": True}])
        before = fight.state.view().fighters
        dice = {"attack": [8, 8, 1], "defense:B": [2, 9], "defense:C": [2], "damage": [3, 3]}
        out = act(fight, a, shot, dice, aims=((10, 4), (14, 4), (10, 4)))
        anim = MD.build_animation(out, before, fight.state.view().fighters, grid)
        flew = [i for i, f in enumerate(anim) if f.glyphs]
        lit = [(i, c) for i, f in enumerate(anim) for c, v in f.flash.items() if v == MD.HIT_BG]
        b_flash = next(i for i, cell in lit if cell == (10, 4))
        c_flash = next(i for i, cell in lit if cell == (14, 4))
        second_flight = next(i for i in flew if i > b_flash)
        assert flew[0] < b_flash < second_flight < c_flash

    def test_one_hit_unchanged(self, make_char, fight, grid):
        jab = action(id="jab", name="jab", roll={"attack": "TEC", "defense": "AGI"},
                     on_hit=[{"step": "damage", "dice": "1d4"}])  # fmt: skip
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        before = fight.state.view().fighters
        out = act(fight, a, jab, {"attack": 5, "defense": 1, "damage": 2}, target=b)
        anim = MD.build_animation(out, before, fight.state.view().fighters, grid)
        cur = {"A": (5, 5), "B": (6, 5)}
        want = [MD.Frame(MD.HIT_FLASH, cur, flash={(6, 5): MD.HIT_BG}, phase=MD.ACT)]
        want += [MD.Frame(MD.HIT_FADE_STEP, cur, flash={(6, 5): (MD.HIT_BG, s)}, phase=MD.ACT) for s in MD.HIT_FADE]
        assert list(anim) == want


class TestHitByHit:
    """web-hit-by-hit: each shell's flash, flames and marks together, and every one struck called out."""

    @pytest.fixture
    def shelled(self, make_char, fight, grid):
        """A's barrage: B at 10,4 hit by the first and third shells, C at 14,4 by the second, every hit by 4 or more
        (burning, prone). Returns (before state, outcome, before sheets, after sheets, fire areas).
        """
        from fights.engine import marks as MK

        a = make_char("A", {"TEC": 4})
        b, c = make_char("B"), make_char("C")
        put(fight, (a, (2, 4)), (b, (10, 4)), (c, (14, 4)))
        state, before = fight.state, fight.state.view().fighters
        aims = ((10, 4), (14, 4), (10, 4))
        dice = {"attack": [8, 8, 8], "defense": [2, 2, 2], "damage": [3, 3, 3], "nerve": always(10)}
        out = act(fight, a, barrage(), dice, aims=aims)
        command = R.Command(actor="A", action=barrage(), aims=aims)
        fire = MK.fire_areas(state, out, command)
        return state, out, before, fight.state.view().fighters, fire, (command, fight.state)

    def test_flames_start_with_the_flash(self, shelled, grid):
        """Scenario "Each shell burns with its flash": every flash frame starts that shell's flames, and the next
        shell waits for them.
        """
        _, out, before, after, fire, _ = shelled
        anim = MD.build_animation(out, before, after, grid, fire=fire)
        lit = [i for i, f in enumerate(anim) if any(isinstance(v, str) for v in f.flash.values())]
        assert len(lit) == len(fire) == 3
        assert all(anim[i].fire == (area,) for i, area in zip(lit, fire, strict=True))
        assert not any(f.fire for i, f in enumerate(anim) if i not in lit)
        for i, j in itertools.pairwise(lit):
            assert sum(f.duration for f in anim[i:j]) >= MD.FIRE_MS / MD.MS_PER_S

    def test_each_shells_marks(self, shelled):
        """marks.mark_hits(): the hit each new mark belongs to, never decreasing, one per mark the turn made."""
        from fights.engine import marks as MK

        state, out, _, _, _, (command, after) = shelled
        hits = MK.mark_hits(state, after, out, command)
        assert len(hits) == len(after.marks) - len(state.marks)
        assert hits == tuple(sorted(hits)) and set(hits) <= {0, 1, 2, 3}
        assert {1, 2, 3} <= set(hits)  # each shell's scorch

    def test_each_shell_releases_its_marks(self, shelled, grid):
        """Scenario "Each shell's marks land with it": the flash of hit k releases the marks of hits up to k."""
        _, out, before, after, fire, _ = shelled
        hits = (0, 1, 1, 2, 3, 3)
        anim = MD.build_animation(out, before, after, grid, fire=fire, mark_hits=hits)
        released = [f.release for f in anim if f.release]
        assert released == [3, 4, 6]
        lit = [f for f in anim if any(isinstance(v, str) for v in f.flash.values())]
        assert [f.release for f in lit] == [3, 4, 6]

    def test_one_hit_lays_its_blood_with_its_flash(self, make_char, fight, grid):
        """Scenario "The blood lands with the hit": a single heavy hit's spray is released by its flash frame, and
        the pool where the pushed target dies waits for the motion's end.
        """
        from fights.engine import marks as MK

        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        state, before = fight.state, fight.state.view().fighters
        slam = action(on_hit=[{"step": "damage", "dice": "10d10"}, {"step": "push", "cells": 2}])
        out = act(fight, a, slam, {"attack": 10, "defense": 1, "damage": 100, "nerve": always(10)}, target=b)
        command = R.Command(actor="A", action=slam, target="B")
        hits = MK.mark_hits(state, fight.state, out, command)
        made = fight.state.marks[len(state.marks) :]
        kinds = [m["kind"] for m in made]
        assert "spray" in kinds and "pool" in kinds
        assert hits == tuple(sorted(hits)) and hits[kinds.index("spray")] <= 1 and hits[kinds.index("pool")] == 2
        anim = MD.build_animation(out, before, fight.state.view().fighters, grid, mark_hits=hits)
        flash = next(f for f in anim if f.flash and not isinstance(next(iter(f.flash.values())), tuple))
        assert flash.release == sum(1 for h in hits if h <= 1)
        assert [f.release for f in anim if f.release] == [flash.release]

    def test_every_one_struck_called_out(self, shelled, grid):
        """Scenario "Every one struck called out": B and C both get a target callout, C's from its own flash."""
        _, out, before, after, _, _ = shelled
        cells = {"A": (2, 4), "B": (10, 4), "C": (14, 4)}
        specs = MD.callout_specs(out, (2, 4), cells.get(out.target), "#fff", barrage(), cells=cells)
        targets = [s for s in specs if s[0] == "target"]
        assert {tuple(s[1]) for s in targets} == {(10, 4), (14, 4)}
        anim = MD.build_animation(out, before, after, grid)
        MD.callout_frames(anim, specs, out.actor, out.target)
        c_flash = next(i for i, f in enumerate(anim) if isinstance(f.flash.get((14, 4)), str))
        shows = [i for i, f in enumerate(anim) if any(tuple(s[1]) == (14, 4) and s[0] == "target" for s in f.calls)]
        assert shows and shows[0] == c_flash


class TestFlights:
    """web-shot-lines: a host that flies the shots gets one frame per flight, with its two ends."""

    def test_a_shot_flies_whole(self, make_char, fight, grid):
        """Scenario "A shot along its line": one frame carrying the flight's ends and no glyph on the cells."""
        tube = {"name": "launcher", "tags": ["ranged"], "damage": "1d6"}
        a = make_char("A", {"TEC": 4}, starting_status=status(holding=tube))
        b = make_char("B")
        put(fight, (a, (2, 2)), (b, (9, 5)))
        shot = {
            k: v for k, v in barrage(on_hit=[{"step": "damage", "held": True}]).items() if k not in ("hits", "spread")
        }
        before = fight.state.view().fighters
        out = act(fight, a, shot, {"attack": [8], "defense": [2], "damage": [3]}, aim=(9, 5))
        flew = out.first(EV.Flew)
        assert flew is not None
        anim = MD.build_animation(out, before, fight.state.view().fighters, grid, fly=True)
        (frame,) = [f for f in anim if f.shot]
        assert frame.shot[:2] == ((2, 2), (9, 5))
        assert frame.duration == pytest.approx(MD.FLY_STEP * (len(flew.cells) + 1))
        assert not any(f.glyphs for f in anim)
        cells = MD.build_animation(out, before, fight.state.view().fighters, grid)
        assert [f for f in cells if f.glyphs] and not any(f.shot for f in cells)  # the terminal's, as before


# =========================================================================== the command line


class TestCommandLine:
    def test_the_command_line(self, make_char, tmp_path, capsys):
        a = make_char("A", actions=[copy.deepcopy(FLURRY)])
        make_char("B")
        make_char("C")
        a.session.save()
        pa, pb, pc = (tmp_path / f"{n}.json" for n in "ABC")
        assert R.main(["place", str(pa), "3,4"]) == 0
        assert R.main(["place", str(pb), "4,4", "--with", str(pa)]) == 0
        assert R.main(["place", str(pc), "3,5", "--with", str(pa), "--with", str(pb)]) == 0
        capsys.readouterr()
        code = R.main(["act", str(pa), "flurry", str(pb), "--targets", "B,C", "--with", str(pc), "--seed", "3"])
        out = json.loads(capsys.readouterr().out)
        assert code == 0, out
        assert [e["target"] for e in out["events"] if e["type"] == "HitBegins"] == ["B", "C"]

    def test_aims_on_the_command_line(self, make_char, tmp_path, capsys):
        make_char("A")
        a = tmp_path / "A.json"
        assert R.main(["place", str(a), "3,4"]) == 0
        capsys.readouterr()
        with pytest.raises(SystemExit, match="flurry"):
            R.main(["act", str(a), "flurry", "--aims", "5,5;6,6"])


# =========================================================================== the AI


class TestAI:
    def test_two_hits_are_worth_more(self, make_char, fight, grid):
        a, b = make_char("A"), make_char("B")
        put(fight, (a, (5, 5)), (b, (6, 5)))
        one = {k: v for k, v in blows(2).items() if k != "hits"}
        two = X.expect(fight.state, R.Command(actor="A", action=blows(2), target="B")).mean(EV.Damaged)
        single = X.expect(fight.state, R.Command(actor="A", action=one, target="B")).mean(EV.Damaged)
        assert two > single > 0

    def test_a_split_considered(self, make_char, fight, grid):
        a = make_char("A", actions=[copy.deepcopy(FLURRY)], side="red")
        b, c = make_char("B", side="blue", current={"hp": 1}), make_char("C", side="blue", current={"hp": 1})
        put(fight, (a, (5, 5)), (b, (6, 5)), (c, (5, 6)))
        scene = fight.state.view()
        me = scene.by_id["A"]
        flurry = next(x for x in R.all_actions(me) if x["id"] == "flurry")
        opts = AI.moves(me, scene.fighters, [flurry], set(), scene.fighters, sides=scene.sides, grid=grid)
        split = [m for m in opts if m.targets]
        assert split and {R.fid(t) for t in split[0].targets} == {"B", "C"}

    def guns_on_three(self, make_char, fight, grid, lethal=None):
        """A with six 2d6 blows (spread) next to B, C and D at 2 HP each: the candidates that share the blows."""
        guns = blows(6, spread=True, range=["striking", "clinch"], on_hit=[{"step": "damage", "dice": "2d6"}])
        a = make_char("A", actions=[guns], side="red")
        foes = [make_char(n, side="blue", current={"hp": 2}) for n in "BCD"]
        put(fight, (a, (5, 5)), (foes[0], (6, 5)), (foes[1], (5, 6)), (foes[2], (4, 5)))
        scene = fight.state.view()
        me = scene.by_id["A"]
        g = next(x for x in R.all_actions(me) if x["id"] == "blows")
        opts = AI.moves(me, scene.fighters, [g], set(), scene.fighters, sides=scene.sides, grid=grid, lethal=lethal)
        return scene, me, opts

    def test_six_hits_shared_over_weak_foes(self, make_char, fight, grid):
        scene, me, opts = self.guns_on_three(make_char, fight, grid)
        shared = [m for m in opts if m.targets]
        assert len(shared) == 1
        assert {R.fid(t) for t in shared[0].targets} == {"B", "C", "D"}
        assert len(shared[0].targets) == 6  # noqa: PLR2004  one per hit

        def worth(m) -> float:
            return AI.value(m.action, me, m.target, m.object, scene.fighters, sides=scene.sides, grid=grid,
                            targets=m.targets)  # fmt: skip

        one = next(m for m in opts if m.targets is None and m.target is shared[0].target and m.to == shared[0].to)
        assert worth(shared[0]) > worth(one)  # five blows on a 2-HP foe are mostly wasted

    def test_a_killer_stays_longer_on_each(self, make_char, fight, grid):
        _, _, down = self.guns_on_three(make_char, fight, grid)
        _, _, dead = self.guns_on_three(make_char, fight, grid, lethal={"A": "dead"})
        (down,), (dead,) = [m for m in down if m.targets], [m for m in dead if m.targets]
        assert len({R.fid(t) for t in down.targets[:3]}) == 3  # noqa: PLR2004  down at 0 HP: one blow each
        assert dead.targets[0] is dead.targets[1]  # dead is past -max_hp/2: more than one blow on the first

    def test_a_split_barrage_considered(self, make_char, fight, grid):
        a = make_char("A", side="red")
        b, c = make_char("B", side="blue", current={"hp": 2}), make_char("C", side="blue", current={"hp": 2})
        put(fight, (a, (2, 4)), (b, (10, 4)), (c, (14, 4)))
        scene = fight.state.view()
        me = scene.by_id["A"]
        opts = AI.moves(me, scene.fighters, [barrage()], set(), scene.fighters, sides=scene.sides, grid=grid)
        assert any(m.aims and len(set(m.aims)) == 2 for m in opts)  # noqa: PLR2004

    def test_three_shells_on_three_aims(self, make_char, fight, grid):
        a = make_char("A", side="red")
        foes = [make_char(n, side="blue", current={"hp": 2}) for n in "BCD"]
        put(fight, (a, (2, 4)), (foes[0], (10, 4)), (foes[1], (14, 4)), (foes[2], (18, 4)))
        scene = fight.state.view()
        me = scene.by_id["A"]
        opts = AI.moves(me, scene.fighters, [barrage()], set(), scene.fighters, sides=scene.sides, grid=grid)
        assert any(m.aims and len(set(m.aims)) == 3 for m in opts)  # noqa: PLR2004
