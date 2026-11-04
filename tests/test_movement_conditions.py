"""Movement conditions (movement-conditions): speed factors on conditions (slowed, rooted, hastened), what being
rooted blocks and what it doesn't, and the three common actions that use them (as synthetic actions: the tests never
read the shipped data).

The default arena is 10x10: walls on the border, a door at 4,9; the floor is x and y 1..8."""

from __future__ import annotations

import re

import pytest

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine import vocab
from conftest import ScriptedDice, action, common, rec, clinch

ROOTED = {"conditions": {"rooted": 1}}

LEG_KICK = action(
    id="leg_kick",
    name="leg kick",
    range=["striking"],
    cost=2,
    attack="AGI",
    defense="AGI",
    to_hit=0,
    damage="1d4",
    damage_stat="STR",
    on_hit=["slowed"],
    requires={"self_type": ["humanoid"]},
)
STAMP_FOOT = action(
    id="stamp_foot",
    name="stamp on the foot",
    category="dirty",
    range=["clinch"],
    cost=1,
    attack="AGI",
    defense="AGI",
    damage="1d1",
    on_hit=[{"cond": "rooted", "min_margin": 2}],
    requires={"self_type": ["humanoid"], "target_not": ["prone"]},
)
SPRINT = migrate_action(
    {
        "id": "sprint",
        "name": "sprint",
        "category": "movement",
        "target": "self",
        "cost": 2,
        "self_conditions": ["hastened"],
        "requires": {"self_not": ["rooted"]},
        "source": "common",
    }
)


def put(c, x, y, *others):
    R.place_scene(c, (x, y), others)


def with_conds(c, *conds):
    for k in conds:
        R.st(c)["conditions"][k] = vocab.CONDITIONS[k][2]
    return c


# =========================================================================== the table


class TestTable:
    def test_the_three_conditions(self):
        assert vocab.CONDITIONS["slowed"] == (0, 0, 2)
        assert vocab.CONDITIONS["rooted"] == (0, 0, 1)
        assert vocab.CONDITIONS["hastened"] == (0, 0, 2)
        assert vocab.SPEED == {"slowed": 0.5, "rooted": 0.0, "hastened": 1.5}

    @pytest.mark.parametrize("cond", ["slowed", "rooted", "hastened"])
    def test_narrator_words_have_no_numbers_and_no_turn(self, cond):
        words = R.BEAT_COND[cond]
        assert not re.search(r"\d", words) and "turn" not in words

    def test_the_words(self):
        assert R.BEAT_COND["slowed"] == "is slowed"
        assert R.BEAT_COND["rooted"] == "is rooted to the spot"
        assert R.BEAT_COND["hastened"] == "is quick on their feet"


# =========================================================================== speed


class TestSpeed:
    def test_default_speed(self, make_char):
        a = make_char("A", stats={"AGI": 6})
        put(a, 1, 1)
        assert R.speed(a) == 4
        cells = R.reachable(a, [a])
        assert (5, 1) in cells and (6, 1) not in cells

    def test_slowed(self, make_char):
        a = with_conds(make_char("A", speed=5), "slowed")
        put(a, 1, 1)
        assert R.speed(a) == 3
        cells = R.reachable(a, [a])
        assert (4, 1) in cells and (5, 1) not in cells

    def test_hastened(self, make_char):
        a = with_conds(make_char("A", speed=3), "hastened")
        put(a, 1, 1)
        assert R.speed(a) == 5
        cells = R.reachable(a, [a])
        assert (6, 1) in cells and (7, 1) not in cells

    def test_both(self, make_char):
        assert R.speed(with_conds(make_char("A", speed=4), "slowed", "hastened")) == 3

    def test_never_below_one(self, make_char):
        a = with_conds(make_char("A", speed=1), "slowed")
        put(a, 1, 1)
        assert R.speed(a) == 1 and (2, 1) in R.reachable(a, [a])

    @pytest.mark.parametrize(
        ("base", "slowed", "hastened"),
        [(1, 1, 2), (2, 1, 3), (3, 2, 5), (4, 2, 6), (5, 3, 8), (6, 3, 9), (7, 4, 11), (8, 4, 12)],
    )
    def test_rounding_half_up(self, make_char, base, slowed, hastened):
        assert R.speed(with_conds(make_char("S", speed=base), "slowed")) == slowed
        assert R.speed(with_conds(make_char("H", speed=base), "hastened")) == hastened
        assert R.speed(with_conds(make_char("R", speed=base), "rooted")) == 0

    def test_a_sheet_without_a_status(self):
        assert R.speed(R.Fighter.stub({"stats": {"AGI": 6}}, {})) == 4
        assert R.speed(R.Fighter.stub({"stats": {"AGI": 6}, "speed": 7}, {})) == 7


# =========================================================================== rooted


def rooted_pair(make_char, a_at, b_at, **kw):
    a, b = make_char("A", current=ROOTED, **kw), make_char("B")
    put(a, *a_at)
    put(b, *b_at, a)
    return a, b


class TestRootedBlocks:
    def test_move_block(self, make_char):
        a, _ = rooted_pair(make_char, (3, 4), (7, 7))
        assert R.move_block(a) == "rooted"
        assert R.reachable(a, [a]) == {} or set(R.reachable(a, [a])) <= {(3, 4)}

    def test_walking_with_to(self, make_char):
        a, b = rooted_pair(make_char, (3, 4), (7, 7))
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("guard"), others=[a, b], to=(3, 5), env=set()))
            == "can't move: rooted"
        )

    def test_the_cli_refuses_to(self, make_char, capsys):
        a, b = rooted_pair(make_char, (3, 4), (7, 7))
        a.session.save()
        b.session.save()
        assert R.main(["act", a["_path"], "wait", b["_path"], "--to", "3,5"]) != 0
        assert "can't move: rooted" in capsys.readouterr().out

    def test_dash(self, make_char):
        a, b = rooted_pair(make_char, (1, 1), (8, 8))
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], to=(3, 1), env=set()),
            )
            == "can't move: rooted"
        )

    def test_disengage(self, make_char):
        a, b = rooted_pair(make_char, (3, 4), (4, 4))
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("back_off"), target=b, others=[a, b], to=(1, 2), env=set()),
            )
            == "can't move: rooted"
        )

    def test_no_tackle_from_two_cells(self, make_char):
        a, b = rooted_pair(make_char, (5, 4), (3, 4))
        assert "rooted" in R.why_not(
            a.session.state, R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], env=set())
        )

    def test_no_slipping_away(self, make_char):
        a, b = rooted_pair(make_char, (3, 4), (4, 4))
        spin = action(id="spin", range=["striking", "clinch"], set_range="apart", category="movement")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=spin, target=b, others=[a, b], env=set())) == "rooted"
        )

    def test_no_move_after_the_action(self, make_char):
        a, b = rooted_pair(make_char, (3, 4), (4, 4))
        assert "rooted" in R.why_not(
            a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(3, 5), env=set())
        )
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(3, 4), env=set()),
            )
            is None
        )  # staying is no move

    def test_no_fleeing(self, make_char):
        a, b = rooted_pair(make_char, (4, 8), (4, 2))
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("flee"), target=b, others=[a, b], env=set()))
            == "rooted"
        )

    def test_no_sprint(self, make_char):
        a, _ = rooted_pair(make_char, (3, 4), (7, 7))
        assert R.why_not(a.session.state, R.Command(actor=a, action=SPRINT, others=(), env=set())) == "actor is rooted"


class TestRootedForced:
    def test_shoved_anyway(self, make_char):
        a, b = make_char("A"), make_char("B", current=ROOTED)
        put(a, 3, 4)
        put(b, 4, 5, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 5}),
            )
        )
        assert R.position(b) == (5, 6) and ev["pushed"] == 1

    def test_dragged_anyway(self, make_char):
        a, b = make_char("A"), make_char("B", current=ROOTED)
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        a.session.resolve(
            R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(1, 4)),
            ScriptedDice({"attack": 10, "defense": 1}),
        )
        assert R.position(a) == (1, 4) and R.position(b) == (2, 4)

    def test_thrown_anyway(self, make_char):
        a, b = make_char("A"), make_char("B", current=ROOTED)
        put(a, 3, 3)
        put(b, 4, 3, a)
        clinch(a, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 3}),
            )
        )
        assert R.position(b) == (2, 3) and ev["landed"] == [2, 3]

    def test_still_swinging(self, make_char):
        a, b = rooted_pair(make_char, (3, 4), (4, 4))
        jab = common("jab")
        assert R.why_not(a.session.state, R.Command(actor=a, action=jab, target=b, others=[a, b], env=set())) is None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=jab, target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert ev["result"] in ("hit", "crit") and R.position(a) == (3, 4)


# =========================================================================== the actions


class TestActions:
    def test_a_leg_kick_slows(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=LEG_KICK, target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 2}),
            )
        )
        assert ev["result"] in ("hit", "crit")
        assert R.st(b)["conditions"]["slowed"] == 2
        assert "B is slowed" in ev["summary"]

    def test_a_solid_stamp_roots(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=STAMP_FOOT, target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 1}),
            )
        )
        assert ev["result"] == "hit"
        assert R.st(b)["conditions"]["rooted"] == 1
        assert R.rooted(b)
        assert "B is rooted to the spot" in ev["summary"]

    def test_a_glancing_stamp_does_not_root(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        clinch(a, b)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=STAMP_FOOT, target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 4, "damage": 1}),
            )
        )
        assert ev["result"] == "hit" and "rooted" not in R.st(b)["conditions"]

    def test_a_sprint_hastens(self, make_char):
        a, b = make_char("A", speed=3), make_char("B")
        put(a, 1, 1)
        put(b, 8, 8, a)
        ev = rec(a.session.resolve(R.Command(actor=a, action=SPRINT, others=[a, b]), ScriptedDice()))
        assert R.has(a, "hastened")
        assert R.speed(a) == 5
        assert "A is quick on their feet" in ev["summary"]


# =========================================================================== the AI


class TestAI:
    def test_harm_values(self):
        assert AI.harm_of("slowed") == 1.5
        assert AI.harm_of("rooted") == 2.0
        assert AI.harm_of("hastened") == -1.0

    def test_hastened_scores_as_a_gain(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 1, 1)
        put(b, 8, 8, a)
        plain = {**SPRINT, "on_hit": []}
        assert AI.value(SPRINT, a, None, None, [a, b]) > AI.value(plain, a, None, None, [a, b])

    def test_slowing_an_enemy_scores_as_harm(self, make_char):
        a, b = make_char("A"), make_char("B")
        put(a, 3, 4)
        put(b, 4, 4, a)
        plain = {k: v for k, v in LEG_KICK.items() if k != "on_hit"}
        assert AI.value(LEG_KICK, a, b, None, [a, b]) > AI.value(plain, a, b, None, [a, b])
