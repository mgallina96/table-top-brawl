"""Area actions (area-actions): the shapes and line of effect, who an area catches, one attack and a defense each, the
steps per one hit, what an area refuses, the common sweep and firebomb lob, the drake, the words, the command line.

Maps are small rooms written to tmp_path (`room()`); fighters are synthetic sheets placed with `put()`; the dice are
scripted by name (`"defense:B"` is B's defense die).
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import ScriptedDice, action, always, common, rec, status, use_grid
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
TABLE = {"name": "a table", "tags": [], "blocks": True, "opaque": False, "cost": 2, "cover": 2}
OPEN = ["." * 14] * 12
MET = always(10)  # an aimed area's precision check met: it lands where it was aimed
MOLOTOV = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
           "inflicts": ["burning"]}  # fmt: skip


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(fight, grid, *placed):
    """Each (fighter, cell) placed on `grid`, in order."""
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def area_action(shape="around", size=1, aim_range=None, **kw) -> dict:
    """A plain area strike: STR against AGI, 1d6 on a hit, the area as given."""
    area = {"shape": shape, "size": size} | ({"aim_range": aim_range} if aim_range else {})
    a = {
        "id": kw.pop("id", "blast"),
        "name": kw.pop("name", "blast"),
        "category": "strike",
        "target": "area",
        "area": area,
        "cost": 0,
        "roll": {"attack": "STR", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "1d6"}],
        "source": "common",
    }
    a.update(kw)
    return a


def cmd(actor, a, aim=None, **kw) -> R.Command:
    return R.Command(actor=actor, action=a, aim=aim, **kw)


def why(fight, actor, a, aim=None, **kw):
    return R.why_not(fight.state, cmd(actor, a, aim, **kw))


def cells_of(fight, actor, a, aim):
    scene = fight.state.view()
    return set(R.area_cells(scene.by_id[R.fid(actor)], a, aim, fight.state.defs.grid))


@pytest.fixture
def open_room(tmp_path, fight):
    g = room(tmp_path, OPEN)
    use_grid(fight, g)
    return g


def square(x0, y0, x1, y1) -> set:
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}


# =========================================================================== the shapes


class TestShapes:
    def test_a_burst_of_one(self, make_char, fight, open_room):
        a = make_char("A")
        put(fight, open_room, (a, (2, 5)))
        assert cells_of(fight, a, area_action("burst", 1, 6), (5, 5)) == square(4, 4, 6, 6)

    def test_out_of_throwing_range(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (1, 5)), (b, (8, 5)))
        assert why(fight, a, area_action("burst", 1, 6), (8, 5)) == "too far to aim"
        assert why(fight, a, area_action("burst", 1, 6), (7, 5)) is None

    def test_the_wall_shields(self, make_char, fight, tmp_path):
        rows = [list(r) for r in OPEN]
        for y in range(3, 8):
            rows[y][7] = "#"
        g = room(tmp_path, ["".join(r) for r in rows])
        a = make_char("A")
        put(fight, g, (a, (1, 5)))
        got = cells_of(fight, a, area_action("burst", 3, 6), (5, 5))
        assert (6, 5) in got
        assert (8, 5) not in got

    def test_down_the_corridor(self, make_char, fight, tmp_path):
        rows = [list(r) for r in OPEN]
        rows[2][5] = "#"
        g = room(tmp_path, ["".join(r) for r in rows])
        a = make_char("A")
        put(fight, g, (a, (2, 2)))
        assert cells_of(fight, a, area_action("line", 4), (9, 2)) == {(3, 2), (4, 2)}

    def test_a_line_carries_on_past_a_near_aim(self, make_char, fight, open_room):
        a = make_char("A")
        put(fight, open_room, (a, (2, 2)))
        assert cells_of(fight, a, area_action("line", 3), (3, 2)) == {(3, 2), (4, 2), (5, 2)}

    def test_the_breaths_wedge(self, make_char, fight, open_room):
        a = make_char("A")
        put(fight, open_room, (a, (5, 5)))
        got = cells_of(fight, a, area_action("cone", 2), (8, 5))
        assert {(6, 5), (7, 5), (6, 4), (6, 6), (7, 4), (7, 6), (7, 3), (7, 7)} <= got
        assert not {(5, 3), (5, 6), (6, 3), (4, 5)} & got

    def test_around_a_big_actor(self, make_char, fight, open_room):
        a = make_char("A", size="large")
        put(fight, open_room, (a, (5, 5)))
        got = cells_of(fight, a, area_action("around", 1), None)
        assert got == square(4, 4, 7, 7) - square(5, 5, 6, 6)
        assert len(got) == 12

    def test_an_around_takes_no_aim(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        assert why(fight, a, area_action("around", 1), (6, 5)) == "blast takes no aim"

    def test_an_aimed_area_needs_its_aim(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        assert why(fight, a, area_action("cone", 2)) == "needs a cell to aim at"


# =========================================================================== who is caught


class TestCaught:
    def test_friends_in_the_blast(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)), (c, (6, 6)))
        fight.set_sides({"A": "red", "C": "red", "B": "blue"})
        assert R.caught(fight.state, cmd(a, area_action("burst", 1, 6), (5, 5))) == ["B", "C"]

    def test_a_big_fighter_caught_once(self, make_char, fight, open_room):
        a, cy = make_char("A"), make_char("Cyclops", size="large")
        put(fight, open_room, (a, (1, 1)), (cy, (4, 4)))
        assert R.caught(fight.state, cmd(a, area_action("burst", 1, 6), (3, 3))) == ["Cyclops"]

    def test_nobody_there(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (9, 9)))
        assert why(fight, a, area_action("around", 1)) == "nobody in the area"

    def test_the_actor_is_never_caught(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        assert R.caught(fight.state, cmd(a, area_action("burst", 1, 6), (5, 5))) == ["B"]

    def test_nearest_the_origin_first_then_reading_order(self, make_char, fight, open_room):
        a, b, c, d = make_char("A"), make_char("B"), make_char("C"), make_char("D")
        put(fight, open_room, (a, (1, 1)), (b, (6, 6)), (c, (4, 5)), (d, (5, 5)))
        assert R.caught(fight.state, cmd(a, area_action("burst", 1, 6), (5, 5))) == ["D", "C", "B"]


# =========================================================================== the roll


class TestRoll:
    def test_some_hit_some_clear(self, make_char, fight, open_room):
        a = make_char("A", stats={"STR": 6})
        b, c = make_char("B", stats={"AGI": 4}), make_char("C", stats={"AGI": 8})
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        dice = ScriptedDice({"attack": 6, "defense:B": 4, "defense:C": 7, "damage": 4})  # B by 4 (3 would crit)
        out = fight.act(cmd(a, area_action()), dice)
        assert R.st(b)["hp"] == 16
        assert R.st(c)["hp"] == 20
        rolls = out.of(EV.Attacked)
        assert [r.target for r in rolls] == ["C", "B"] or [r.target for r in rolls] == ["B", "C"]
        assert len(rolls) == 2 and rolls[0].attack == rolls[1].attack
        assert {r.target: r.result for r in rolls} == {"B": "hit", "C": "miss"}

    def test_the_dice_order_attack_then_defenses_in_catch_order(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (5, 4)))
        dice = ScriptedDice({"attack": 9, "defense": [1, 1], "damage": 2})
        fight.act(cmd(a, area_action()), dice)
        assert [(x.name, x.who) for x in dice.asked] == [
            ("attack", "A"), ("defense", "C"), ("defense", "B"), ("damage", "C")
        ]  # fmt: skip

    def test_a_crit_for_one(self, make_char, fight, open_room):
        a = make_char("A")
        b, c = make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        sweep = area_action(on_crit=[{"step": "condition", "cond": "prone"}])
        dice = ScriptedDice({"attack": 10, "defense:B": 4, "defense:C": 8, "damage": 3})  # B by 6, C by 2
        out = fight.act(cmd(a, sweep), dice)
        assert R.has(b, "prone") and not R.has(c, "prone")
        assert {r.target: r.result for r in out.of(EV.Attacked)} == {"B": "crit", "C": "hit"}
        assert R.st(b)["hp"] == 15 and R.st(c)["hp"] == 17  # the one roll, +2 on B's crit

    def test_cover_from_the_burst(self, make_char, fight, tmp_path):
        # the spec's "low wall between 5,5 and 6,5" can't sit between two neighbours, and cover next to where the
        # area comes from doesn't count (cover_at()): the burst is wider and B stands behind a table two cells out
        rows = [list(r) for r in OPEN]
        rows[5][7] = "t"
        g = room(tmp_path, ["".join(r) for r in rows], t=TABLE)
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, g, (a, (5, 10)), (b, (8, 5)), (c, (3, 5)))
        dice = ScriptedDice({"area_precision": MET, "attack": 5, "defense": [5, 5]})
        out = fight.act(cmd(a, area_action("burst", 3, 6), (5, 5)), dice)
        by = {r.target: r for r in out.of(EV.Attacked)}
        assert by["B"].cover is not None and any(lbl == "behind a table" for lbl, _ in by["B"].defense.parts)
        assert by["C"].cover is None

    def test_one_attack_without_flank_or_charge(self, make_char, fight, open_room):
        a, b, ally = make_char("A"), make_char("B"), make_char("D")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (ally, (7, 5)))
        fight.set_sides({"A": "red", "D": "red", "B": "blue"})
        dice = ScriptedDice({"attack": 5, "defense": 9})
        out = fight.act(cmd(a, area_action()), dice)
        assert all(r.flanked_by is None for r in out.of(EV.Attacked))
        assert not any("flank" in lbl for lbl, _ in out.first(EV.Attacked).attack.parts)

    def test_the_area_is_reported(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        out = fight.act(cmd(a, area_action()), ScriptedDice({"attack": 1, "defense": 9}))
        struck = out.first(EV.AreaStruck)
        assert struck.shape == "around" and struck.caught == ("B",) and len(struck.cells) == 8
        kinds = [type(e) for e in out.events]
        assert kinds.index(EV.AreaStruck) < kinds.index(EV.Attacked)


# =========================================================================== the steps


class TestSteps:
    def test_a_shove_for_everyone(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (5, 4)))
        shove = area_action(on_hit=[{"step": "push", "cells": 1}])
        fight.act(cmd(a, shove), ScriptedDice({"attack": 9, "defense": [1, 1]}))
        assert R.position(b) == (7, 5)
        assert R.position(c) == (5, 3)

    def test_a_burst_pushes_away_from_where_it_lands(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (1, 5)), (b, (6, 5)))
        blast = area_action("burst", 1, 6, on_hit=[{"step": "push", "cells": 1}])
        fight.act(cmd(a, blast, (5, 5)), ScriptedDice({"area_precision": MET, "attack": 9, "defense": 1}))
        assert R.position(b) == (7, 5)

    def test_a_firebomb_lobbed(self, make_char, fight, open_room):
        a = make_char("A", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b, c = make_char("B"), make_char("C")
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)), (c, (6, 5)))
        dice = ScriptedDice({"area_precision": MET, "attack": 6, "defense:B": 1, "defense:C": 9, "damage": 3})
        out = fight.act(cmd(a, common("lob_firebomb"), (5, 5)), dice)
        assert R.st(b)["hp"] < 20 and R.has(b, "burning")
        assert R.st(c)["hp"] == 20 and not R.has(c, "burning")
        assert R.st(a)["holding"] is None
        assert not any(o["name"] == "molotov" for o in fight.state.ground)
        assert out.has(EV.ObjectBroke)

    def test_a_missed_lob_leaves_the_bottle_on_the_aimed_cell(self, make_char, fight, open_room):
        a = make_char("A", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b = make_char("B")
        put(fight, open_room, (a, (1, 5)), (b, (6, 5)))
        fight.act(cmd(a, common("lob_firebomb"), (5, 5)), ScriptedDice({"area_precision": MET, "attack": 1, "defense": 9}))
        assert [tuple(o["at"]) for o in fight.state.ground if o["name"] == "molotov"] == [(5, 5)]

    def test_worn_gear_stops_the_fire(self, make_char, fight, open_room):
        coat = {"name": "fire coat", "tags": ["wearable"], "wear": {"slot": "body", "immune": ["burning"]}}
        a = make_char("A", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b = make_char("B", starting_status=status(worn=[coat]))
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)))
        dice = ScriptedDice({"area_precision": MET, "attack": 9, "defense": 1, "damage": 2})
        out = fight.act(cmd(a, common("lob_firebomb"), (5, 5)), dice)
        assert not R.has(b, "burning")
        assert out.has(EV.Resisted, who="B")

    def test_the_same_as_one_target(self, make_char, fight, open_room, tmp_path):
        steps = {"on_hit": [{"step": "damage", "dice": "1d6"}, {"step": "condition", "cond": "off_balance"}]}
        one = action(id="one", range=["striking"], roll={"attack": "STR", "defense": "AGI"}, **steps)
        many = area_action(**steps)
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        start = fight.state
        s1, o1 = R.step(
            start, R.Command(actor="A", action=one, target="B"), ScriptedDice({"attack": 7, "defense": 3, "damage": 4})
        )  # noqa: E501
        s2, o2 = R.step(start, cmd("A", many), ScriptedDice({"attack": 7, "defense": 3, "damage": 4}))

        def after_attack(out):
            ev = list(out.events)
            return ev[next(i for i, e in enumerate(ev) if isinstance(e, EV.Attacked)) + 1 :]

        assert after_attack(o1) == after_attack(o2)
        assert s1.fighters == s2.fighters

    def test_actor_steps_once(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        blast = area_action(on_hit=[{"step": "damage", "dice": "1d6"}, {"step": "self_damage", "hp": 2}])
        fight.act(cmd(a, blast), ScriptedDice({"attack": 9, "defense": [1, 1], "damage": 1}))
        assert R.st(a)["hp"] == 18

    def test_on_miss_once(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        blast = area_action(on_miss=[{"step": "condition", "cond": "off_balance", "on": "self"}])
        out = fight.act(cmd(a, blast), ScriptedDice({"attack": 1, "defense": [9, 9]}))
        assert R.has(a, "off_balance") and out.result == "miss"
        assert len(out.of(EV.ConditionApplied, who="A")) == 1

    def test_no_clinching_a_crowd(self):
        bad = area_action(on_hit=[{"step": "clinch"}])
        errs = S.action_errors(bad)
        assert errs and "clinch" in errs[0]

    @pytest.mark.parametrize(
        ("change", "words"),
        [
            ({"range": ["striking"]}, "no range"),
            ({"requires": {"target_has": ["prone"]}}, "target_has"),
            ({"requires": {"clinched": True}}, "clinched"),
            ({"roll": None}, "needs a roll"),
            ({"area": {"shape": "burst", "size": 1}}, "aim_range"),
            ({"area": {"shape": "around", "size": 1, "aim_range": 3}}, "aim_range is for a burst"),
        ],
    )
    def test_what_an_area_refuses(self, change, words):
        bad = {**area_action(), **change}
        if bad.get("roll") is None:
            del bad["roll"]
        errs = S.action_errors(bad)
        assert errs and words in errs[0]

    @pytest.mark.parametrize("kind", ["unclinch", "slip_away", "throw", "disarm", "flee", "close_in", "dash"])
    def test_a_one_partner_step_is_refused(self, kind):
        bad = area_action(on_hit=[{"step": kind}])
        assert any(kind in e for e in S.action_errors(bad))

    def test_throw_held_only_in_a_burst(self):
        a = area_action("cone", 2, always=[{"step": "throw_held"}])
        assert any("burst" in e for e in S.action_errors(a))

    def test_an_aim_on_a_one_target_action(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)))
        assert why(fight, a, action(id="jab"), (6, 5), target=b) == "jab takes no aim"

    def test_the_aim_is_logged_and_read_back(self, make_char, fight, open_room):
        c = cmd("A", "lob_firebomb", (5, 5))
        assert R.Command.from_record(c.record(open_room), open_room).aim == (5, 5)
        assert "aim" not in cmd("A", "jab").record(open_room)


# =========================================================================== the common area actions


class TestCommonAreas:
    def test_sweep_needs_company(self, make_char, fight, open_room):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 6)))
        assert why(fight, a, "sweep") is None
        assert sorted(R.caught(fight.state, cmd(a, "sweep"))) == ["B", "C"]

    def test_lobbed_not_thrown(self, make_char, fight, open_room):
        a = make_char("A", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b, c = make_char("B"), make_char("C")
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)), (c, (6, 5)))
        assert why(fight, a, "lob_firebomb", (5, 5)) is None
        assert sorted(R.caught(fight.state, cmd(a, "lob_firebomb", (5, 5)))) == ["B", "C"]
        out = fight.act(
            R.Command(actor=a, action="throw_firebomb", target=b),
            ScriptedDice({"attack": 9, "defense": 1, "damage": 2}),
        )  # noqa: E501
        assert {r.target for r in out.of(EV.Attacked)} == {"B"}
        assert R.st(c)["hp"] == 20

    def test_the_common_sweep(self):
        sweep = common("sweep")
        assert sweep["area"] == {"shape": "around", "size": 1}
        assert sweep["cost"] == 3 and sweep["roll"]["to_hit"] == -1


class TestDrake:
    def test_breath_down_the_line(self, make_char, fight, open_room, tmp_path):
        drake = R.creature_sheet(R.creature_template("drake"), "Drake")
        dpath = tmp_path / "drake.json"
        dpath.write_text(json.dumps({k: v for k, v in drake.items() if k != "_id"}), encoding="utf-8")
        d = fight.join(R.load(str(dpath)))
        foes = [make_char(n) for n in "BCE"]
        put(fight, open_room, (d, (2, 5)), *zip(foes, [(4, 5), (5, 6), (6, 5)], strict=True))
        breath = next(a for a in R.all_actions(d) if a["id"] == "fire_breath")
        assert breath["area"]["shape"] == "cone"
        c = cmd(d, "fire_breath", (8, 5))
        assert sorted(R.caught(fight.state, c)) == ["B", "C", "E"]
        dice = ScriptedDice({"attack": 10, "defense": [1, 1, 1], "damage": 3})
        fight.act(c, dice)
        assert all(R.has(f, "burning") for f in foes)
        assert R.has(d, "winded")

    def test_out_of_breath(self, tmp_path, make_char, fight, open_room):
        drake = R.creature_sheet(R.creature_template("drake"), "Drake")
        dpath = tmp_path / "drake.json"
        dpath.write_text(json.dumps({k: v for k, v in drake.items() if k != "_id"}), encoding="utf-8")
        d = fight.join(R.load(str(dpath)))
        b = make_char("B")
        put(fight, open_room, (d, (2, 5)), (b, (4, 5)))
        R.st(d)["conditions"]["winded"] = 2
        assert why(fight, d, "fire_breath", (5, 5)) is not None


# =========================================================================== words and the command line


class TestWords:
    def _three(self, make_char, fight, open_room):
        a = make_char("Aida")
        b, z, m = make_char("Bruno"), make_char("Zoie"), make_char("Marco")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (z, (5, 6)), (m, (4, 5)))
        return a

    def test_the_sweep_in_words(self, make_char, fight, open_room):
        a = self._three(make_char, fight, open_room)
        sweep = area_action(name="sweep")
        dice = ScriptedDice({"attack": 6, "defense:Bruno": 1, "defense:Zoie": 1, "defense:Marco": 9, "damage": 2})
        out = fight.act(cmd(a, sweep), dice)
        assert "Aida's sweep catches Bruno and Zoie; Marco gets clear" in N.beat(out)
        assert not any(ch.isdigit() for ch in N.summary(out))
        assert "Bruno" in N.summary(out) and "Zoie" in N.summary(out)

    def test_all_clear(self, make_char, fight, open_room):
        a = self._three(make_char, fight, open_room)
        out = fight.act(cmd(a, area_action(name="sweep")), ScriptedDice({"attack": 1, "defense": [9, 9, 9]}))
        assert "Aida's sweep hits nobody" in N.beat(out)
        assert not any(ch.isdigit() for ch in N.summary(out))

    def test_the_molotov_bursts(self, make_char, fight, open_room):
        a = make_char("Aida", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b = make_char("Bruno")
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)))
        dice = ScriptedDice({"area_precision": MET, "attack": 9, "defense": 1, "damage": 2})
        out = fight.act(cmd(a, "lob_firebomb", (5, 5)), dice)
        assert "Aida's lob a firebomb catches Bruno, and the molotov bursts" in N.beat(out)

    def test_the_record_lists_the_caught(self, make_char, fight, open_room):
        a = self._three(make_char, fight, open_room)
        dice = ScriptedDice({"attack": 6, "defense:Bruno": 2, "defense:Zoie": 2, "defense:Marco": 9, "damage": 2})
        r = rec(fight.act(cmd(a, area_action()), dice))
        assert {row["id"]: row["result"] for row in r["area"]["caught"]} == {
            "Bruno": "hit",
            "Zoie": "hit",
            "Marco": "miss",
        }  # noqa: E501


class TestCommandLine:
    @pytest.fixture
    def files(self, make_char, tmp_path, capsys):
        """A, holding a molotov, and B on the default arena: A on 3,4, B on 6,4."""
        a = make_char("A", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b = make_char("B")
        a.session.save()
        pa, pb = tmp_path / "A.json", tmp_path / "B.json"
        assert R.main(["place", str(pa), "3,4"]) == 0
        assert R.main(["place", str(pb), "6,4", "--with", str(pa)]) == 0
        capsys.readouterr()
        return pa, pb

    def test_a_lob_from_the_command_line(self, files, capsys):
        a, b = files  # the CLI's scene is the sheets it is given: B comes in with --with
        code = R.main(["act", str(a), "lob_firebomb", "--aim", "6,4", "--seed", "3", "--with", str(b)])
        out = json.loads(capsys.readouterr().out)
        assert code == 0, out
        assert "B" in [row["id"] for row in out["area"]["caught"]]
        assert all(row["result"] in ("hit", "crit", "miss") for row in out["area"]["caught"])

    def test_aim_without_an_area(self, files):
        a, b = files
        with pytest.raises(SystemExit, match="jab takes no aim"):
            R.main(["act", str(a), "jab", str(b), "--aim", "5,5"])

    def test_an_around_refuses_an_aim(self, files, capsys):
        a, _ = files
        assert R.main(["act", str(a), "sweep", "--aim", "4,4"]) == 1
        assert json.loads(capsys.readouterr().out)["reason"] == "sweep takes no aim"


# =========================================================================== the AI


class TestAI:
    def _scene(self, fight):
        view = fight.state.view()
        return view.fighters

    def test_into_the_crowd(self, make_char, fight, open_room):
        a = make_char("A", side="red", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b, c = make_char("B", side="blue"), make_char("C", side="blue")
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)), (c, (5, 6)))
        scene = self._scene(fight)
        me = next(x for x in scene if R.fid(x) == "A")
        lob = common("lob_firebomb")
        moves = AI.moves(me, scene, [lob, common("wait")], set(), scene, grid=open_room)
        lobs = [m for m in moves if m.action is lob]
        assert lobs
        best = max(lobs, key=lambda m: AI.value(m.action, me, None, None, scene, aim=m.aim, grid=open_room))
        assert sorted(R.caught_in(me, R.area_cells(me, lob, best.aim, open_room), best.aim, scene), key=R.fid) == [
            x for x in scene if R.fid(x) in ("B", "C")
        ]
        top = AI.suggest(me, scene, set(), acts=[lob, common("wait")], grid=open_room)[0]
        assert top["action"]["id"] == "lob_firebomb"
        assert {R.fid(x) for x in R.caught_in(me, R.area_cells(me, lob, top["aim"], open_room), top["aim"], scene)} == {
            "B", "C"
        }  # fmt: skip

    def test_not_on_a_friend(self, make_char, fight, open_room):
        a = make_char("A", side="red", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
        b = make_char("B", side="blue", current={"hp": 20})
        friend = make_char("C", side="red", current={"hp": 3})  # nearly down: the fire would finish them
        put(fight, open_room, (a, (1, 5)), (b, (5, 5)), (friend, (5, 6)))
        scene = self._scene(fight)
        me = next(x for x in scene if R.fid(x) == "A")
        lob = common("lob_firebomb")
        top = AI.suggest(me, scene, set(), acts=[lob, common("wait")], grid=open_room)[0]
        caught = (
            {R.fid(x) for x in R.caught_in(me, R.area_cells(me, lob, top["aim"], open_room), top["aim"], scene)}
            if top["action"]["id"] == "lob_firebomb"
            else set()
        )
        assert "C" not in caught

    def test_two_for_one(self, make_char, fight, open_room):
        a = make_char("A", side="red")
        b, c = make_char("B", side="blue"), make_char("C", side="blue")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        scene = self._scene(fight)
        me, tb, tc = (next(x for x in scene if R.fid(x) == i) for i in "ABC")
        sweep = common("sweep")
        jab_like = dict(R.one_target(sweep), cost=0)  # the sweep's own blow on one defender, for nothing
        whole = AI.value(sweep, me, None, None, scene, grid=open_room)
        each = AI.value(jab_like, me, tb, None, scene, grid=open_room) + AI.value(
            jab_like, me, tc, None, scene, grid=open_room
        )
        cost = AI.stamina_cost(me, sweep["cost"])
        assert whole == pytest.approx(each - cost, abs=0.5)

    def test_an_area_move_is_played(self, make_char, fight, open_room):
        a = make_char("A", side="red")
        b, c = make_char("B", side="blue"), make_char("C", side="blue")
        put(fight, open_room, (a, (5, 5)), (b, (6, 5)), (c, (4, 5)))
        scene = self._scene(fight)
        me = next(x for x in scene if R.fid(x) == "A")
        ms = AI.moves(me, scene, [common("sweep")], set(), scene, grid=open_room)
        assert [m.action["id"] for m in ms] == ["sweep"] and ms[0].aim is None and ms[0].target is None
