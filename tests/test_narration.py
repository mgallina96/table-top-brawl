"""The map in the narrator's words: places (`place_of()`, `where()`), the move sentence (`describe_move()`, one row
of the movement table per test), pushes, drags, landings and flanking, the article rule, the summary as a pure
function of the outcome record, and the positions line (`positions_prose()`).

The arena is 10x10 (walls on the border, "the door" at 4,9); the warehouse 50x50 ("the loading door" at 24,0 /
25,0 and 24,49 / 25,49, "a pillar", "a stack of crates", "a doorway")."""

from __future__ import annotations

import copy
import json
import random
import re

import pytest

from fights.present.fight import text as PF_TEXT
from fights.present.map import draw as PM_DRAW
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine import narration as N
from conftest import use_grid, Dice, ScriptedDice, action, common, spring_trap, Ground, made, rec, clinch, arrange

WAREHOUSE = str(paths.MAPS / "warehouse.json")


@pytest.fixture
def wh():
    return R.load_map(WAREHOUSE)


@pytest.fixture
def ground(monkeypatch, tmp_path, fight):
    return Ground(fight)


def put(chars, cells, grid=None):
    """Place each fighter on its cell, in order."""
    for i, (c, cell) in enumerate(zip(chars, cells, strict=True)):
        R.place_scene(c, cell, chars[:i], grid)


def words(cell, grid=None) -> str:
    return N.where(R.place_of(cell, grid))


def write_map(tmp_path, rows, legend, name="Room", file="room.json"):
    path = tmp_path / file  # load_map() caches by path: one file per map
    path.write_text(json.dumps({"name": name, "rows": rows, "legend": legend}), encoding="utf-8")
    return R.load_map(path)


# =========================================================================== places


class TestPlaces:
    def test_the_arena(self):
        assert [words(c) for c in ((1, 1), (2, 2), (4, 8), (4, 4))] == [
            "by the wall",
            "near the wall",
            "by the door",
            "in the middle of the room",
        ]

    def test_the_warehouse(self, wh):
        assert [words(c, wh) for c in ((24, 1), (17, 12), (8, 10), (24, 24), (40, 24))] == [
            "by the loading door",
            "near a pillar",
            "by a stack of crates",
            "near a pillar",
            "across the room from a doorway",
        ]

    def test_records(self, wh):
        assert R.place_of((17, 12), wh) == {"rel": "near", "name": "a pillar", "at": [15, 15]}  # reading order
        assert R.place_of((4, 4)) == {"rel": "middle", "name": None, "at": None}
        assert R.place_of((40, 24), wh) == {"rel": "across", "name": "a doorway", "at": [43, 13]}

    def test_no_middle_on_the_warehouse(self, wh):
        rels = {R.place_of(c, wh)["rel"] for c in wh["cells"] if not R.blocking(wh, c)}
        assert "middle" not in rels and {"by", "near", "across"} <= rels

    def test_a_map_with_no_features(self, tmp_path):
        g = write_map(tmp_path, ["......"] * 6, {})
        assert g["floor"] == "the floor" and R.features(g)["instances"] == []
        assert {words(c, g) for c in g["cells"]} == {"in the open"}

    def test_the_floor_by_its_own_name(self, tmp_path):
        g = write_map(
            tmp_path,
            ["....", "...#"],
            {".": {"name": "the boards", "tags": []}, "#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
        )
        assert g["floor"] == "the boards" and words((0, 0), g) == "near the wall"

    def test_ties_go_to_what_is_not_a_wall_then_legend_order(self, tmp_path):
        legend = {
            "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
            "B": {"name": "the bar", "tags": []},
            "S": {"name": "the stage", "tags": []},
        }
        g = write_map(tmp_path, ["#.......", "........", "S.B....."], legend)
        assert words((1, 1), g) == "by the bar"  # wall, stage and bar all 1 away: not a wall, then legend order
        g2 = write_map(
            tmp_path, ["#.......", "........", "S.B....."], dict(reversed(list(legend.items()))), file="room2.json"
        )
        assert words((1, 1), g2) == "by the stage"  # the stage listed first

    def test_instances(self, wh):
        f = R.features(wh)
        pillars = [i for i in f["instances"] if i["name"] == "a pillar"]
        walls = [i for i in f["instances"] if i["name"] == "the wall"]
        doors = [i for i in f["instances"] if i["name"] == "the loading door"]
        assert len(pillars) == 20 and all(len(p["cells"]) == 1 for p in pillars)
        assert len(walls) == 6  # the doors and the doorways cut the walls into pieces
        assert [d["at"] for d in doors] == [(24, 0), (24, 49)] and all(len(d["cells"]) == 2 for d in doors)
        assert R.features(wh) is f  # cached


class TestNamer:
    def test_a_pillar_then_the_pillar(self):
        say = N.Namer()
        assert [
            say("a pillar"),
            say("a pillar"),
            say("the wall"),
            say("the wall"),
            say("an alcove"),
            say("an alcove"),
        ] == ["a pillar", "the pillar", "the wall", "the wall", "an alcove", "the alcove"]

    def test_another_instance(self):
        say = N.Namer(instances=True)
        assert [say("a pillar", (1, 1)), say("a pillar", (1, 1)), say("a pillar", (5, 5)), say("the wall", (0, 0))] == [
            "a pillar",
            "the pillar",
            "another pillar",
            "the wall",
        ]


# =========================================================================== the move sentence


def jab_rng():
    return ScriptedDice({"attack": 9, "defense": 2, "damage": 3})  # a hit, its damage


class TestMoveRows:
    def test_closing_in(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(1, 1), (4, 4)])
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(3, 3)), jab_rng())
        )
        assert ev["moved"]["how"] == "close" and ev["moved"]["toward"] == "Dario"
        assert ev["summary"].startswith("Marco closes in on Dario. Marco: jab")

    def test_making_for_the_loading_door(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (30, 10)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(24, 1)), ScriptedDice())
        )
        assert ev["moved"]["how"] == "exit" and ev["moved"]["feature"] == "the loading door"
        assert ev["summary"].startswith("Marco makes for the loading door.")

    def test_not_for_the_door_with_someone_there(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (25, 2)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(24, 1)), ScriptedDice())
        )
        assert ev["moved"]["how"] == "over"
        assert ev["summary"].startswith("Marco moves over by the loading door.")

    def test_charging(self, make_char, ground):
        a, b = make_char("Marco", stats={"STR": 7}), make_char("Dario")
        put([a, b], [(1, 4), (5, 4)])
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], to=(3, 4)), Dice(3))
        )
        assert ev["charged"] and R.position(a) == (4, 4)
        assert ev["moved"]["how"] == "charge"
        assert ev["summary"].startswith("Marco charges at Dario.")

    def test_coming_round_to_flank(self, make_char, ground):
        a, b, c = make_char("Marco", side="red"), make_char("Dario"), make_char("Lucia", side="red")
        put([a, b, c], [(1, 4), (4, 4), (5, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b, c], to=(3, 4)), jab_rng()
            )
        )
        assert ev["moved"]["how"] == "flank" and ev["moved"]["ally"] == "Lucia"
        assert ev["summary"].startswith(
            "Marco comes at Dario from the other side, opposite Lucia. "
            "Marco: jab against Dario, with Lucia at Dario's back: "
        )

    def test_cutting_someone_off_from_the_door(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(28, 2), (24, 4)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(25, 3)), jab_rng())
        )
        assert ev["moved"]["how"] == "cut_off" and ev["moved"]["feature"] == "the loading door"
        assert ev["summary"].startswith("Marco cuts Dario off from the loading door.")

    def test_circling_a_fallen_fighter(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario", current={"hp": 0, "conditions": {"down": None}})
        put([a, b], [(3, 4), (4, 4)])
        look = action(id="look", name="look", auto=True)
        ev = rec(a.session.resolve(R.Command(actor=a, action=look, target=b, others=[a, b], to=(5, 5)), ScriptedDice()))
        assert ev["moved"]["how"] == "circle"  # not cut off from the door: Dario isn't going anywhere
        assert ev["summary"].startswith("Marco circles around Dario.")

    def test_going_for_an_object(self, make_char, ground):
        ground.append({"name": "beer bottle", "tags": ["light", "throwable"], "at": [7, 2]})
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(3, 2), (3, 7)])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(6, 2)), ScriptedDice()))
        assert ev["moved"]["how"] == "object" and ev["moved"]["object"] == "beer bottle"
        assert ev["summary"].startswith("Marco goes for the beer bottle.")

    def test_going_for_what_is_picked_up(self, make_char, ground):
        bottle = {"name": "beer bottle", "tags": ["light", "throwable"], "at": [7, 2]}
        ground.append(bottle)
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(3, 2), (3, 7)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("pick_up"), object=bottle, others=[a, b], to=(6, 2)), ScriptedDice()
            )
        )
        assert ev["moved"]["how"] == "object" and not ground
        assert ev["summary"].startswith("Marco goes for the beer bottle.")

    def test_backing_off_toward_a_pillar(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(16, 18), (16, 19)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("back_off"), target=b, others=[a, b], to=(16, 16)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert ev["moved"]["how"] == "back_off" and ev["moved"]["feature"] == "a pillar"
        assert ev["summary"].startswith("Marco backs off toward a pillar.")

    def test_backing_away_in_the_open(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(40, 24), (40, 23)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("back_off"), target=b, others=[a, b], to=(40, 26)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert ev["moved"]["how"] == "back_off" and "feature" not in ev["moved"]
        assert ev["summary"].startswith("Marco backs away from Dario.")

    def test_moving_over_by_a_pillar(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(13, 15), (40, 40)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(16, 14)), ScriptedDice())
        )
        assert ev["moved"]["how"] == "over" and ev["moved"]["place"]["rel"] == "by"
        assert ev["summary"].startswith("Marco moves over by a pillar.")

    def test_moving_over_near(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(13, 15), (40, 40)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(17, 12)), ScriptedDice())
        )
        assert ev["summary"].startswith("Marco moves over near a pillar.")

    def test_into_the_middle_of_the_arena(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(2, 4), (8, 8)])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(4, 4)), ScriptedDice()))
        assert ev["moved"]["how"] == "over" and ev["moved"]["place"]["rel"] == "middle"
        assert ev["summary"].startswith("Marco moves into the middle of the room.")

    def test_just_moving_across_the_room(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(40, 22), (10, 40)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(40, 24)), ScriptedDice())
        )
        assert ev["moved"]["how"] == "over" and ev["moved"]["place"]["rel"] == "across"
        assert ev["summary"].startswith("Marco moves.")

    def test_hauled_toward_the_loading_door(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (24, 5)], wh)
        clinch(a, b)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(24, 2)),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert R.position(a) == (24, 2) and R.position(b) == (24, 3)
        assert ev["moved"]["how"] == "drag" and ev["moved"]["feature"] == "the loading door"
        assert ev["dragged"]["place"] == {"rel": "near", "name": "the loading door", "at": [24, 0]}
        assert ev["summary"].startswith("Marco hauls Dario toward the loading door.")

    def test_dragged_along_in_the_open(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(40, 24), (40, 23)], wh)
        clinch(a, b)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(40, 26)),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["moved"]["how"] == "drag" and "feature" not in ev["moved"]
        assert ev["summary"].startswith("Marco drags Dario along.")

    def test_standing_still(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(3, 4), (4, 4)])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b]), jab_rng()))
        assert "moved" not in ev and ev["summary"].startswith("Marco: jab")

    def test_rows_with_a_target_are_skipped_without_one(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(1, 1), (4, 4)])
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(3, 3)), ScriptedDice())
        )  # next to Dario: no close
        assert ev["moved"]["how"] == "over" and "toward" not in ev["moved"]
        assert ev["summary"].startswith("Marco moves over near the wall.")

    def test_no_digits_in_any_move(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (30, 10)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(24, 1)), ScriptedDice())
        )
        assert not re.search(r"\d", ev["summary"])


# =========================================================================== the narration log's line


class TestNarrationLine:
    """N.narration_line(): the narrator line for narration.txt, without the turns that do nothing."""

    def test_waiting_without_moving_is_left_out(self, make_char, ground):
        a, b = make_char("Aida"), make_char("Julia")
        put([a, b], [(2, 2), (6, 6)])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b]), ScriptedDice()))
        assert "do nothing" in ev["summary"] and N.narration_line(ev.out) is None

    def test_moving_then_waiting_keeps_the_move(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (25, 2)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(24, 1)), ScriptedDice())
        )
        assert "do nothing" in ev["summary"]
        assert N.narration_line(ev.out) == "Marco moves over by the loading door."

    def test_a_played_turn_is_its_summary(self, make_char, ground):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(1, 1), (4, 4)])
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(3, 3)), jab_rng())
        )
        assert N.narration_line(ev.out) == ev["summary"]

    def test_a_plain_skip_is_left_out(self, make_char):
        a = make_char("Blade trap")
        ev = rec(R.upkeep_scene(a, ScriptedDice()))
        assert ev["summary"] == "Blade trap does nothing." and N.narration_line(ev.out) is None

    def test_a_skip_with_news_keeps_the_news(self, make_char):
        b = make_char("B")
        R.st(b)["conditions"]["bleeding"] = [3, 3]
        ev = rec(R.upkeep_scene(b, ScriptedDice()))
        assert N.narration_line(ev.out) == "B keeps bleeding."

    def test_down_and_out_cold_are_kept(self, make_char):
        a = make_char("A", current={"conditions": {"unconscious": 2}})
        ev = rec(R.upkeep_scene(a, ScriptedDice()))
        assert N.narration_line(ev.out) == ev["summary"] == "A is out cold."


# =========================================================================== pushes, landings, flanking


class TestEffects:
    def test_against_a_stack_of_crates(self, make_char, ground, wh):
        a, b = make_char("Ana"), make_char("Dario")
        put([a, b], [(20, 18), (19, 18)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["against"] == "a stack of crates" and ev["push_blocked"] == 1
        assert "Ana drives Dario back against a stack of crates" in ev["summary"]
        assert "is driven back" not in ev["summary"] and "backed against" not in ev["summary"]

    def test_a_push_that_moves_them(self, make_char, ground):
        a, b = make_char("Ana"), make_char("Dario")
        put([a, b], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert ev["pushed"] == 1 and "against" not in ev
        assert "Ana drives Dario back." in ev["summary"]

    def test_landing_by_a_pillar(self, make_char, ground, wh):
        a, b = make_char("Marco", stats={"TEC": 6}), make_char("Dario")
        put([a, b], [(16, 15), (16, 16)], wh)
        clinch(a, b)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b], land=(16, 14)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert ev["landed"] == [16, 14]
        assert ev["landed_place"] == {"rel": "by", "name": "a pillar", "at": [15, 15]}
        assert "Dario lands by a pillar" in ev["summary"]

    def test_flanked_clause(self):
        e = record(flanked_by="Lucia", action_name="jab", result="hit", damage=0)
        assert N.summary(e).startswith("Marco: jab against Dario, with Lucia at Dario's back: it works.")


def record(**kw) -> dict:
    """A hand-written outcome record (what summary() reads)."""
    e = migrate_action(
        {
            "actor": "Marco",
            "target": "Dario",
            "action": "shove",
            "action_name": "shove",
            "description": None,
            "narration": None,
            "category": "strike",
            "result": "hit",
            "damage": 0,
            "target_conditions": [],
            "actor_conditions": [],
            "flags": [],
            "actor_state": {"hp_band": "fresh", "stamina_band": "fresh", "range": {"Dario": "striking"}},
            "target_state": {"hp_band": "fresh", "stamina_band": "fresh", "max_hp": 20, "range": {"Marco": "striking"}},
        }
    )
    e.update(kw)
    return made(**e)


class TestArticles:
    def test_a_pillar_then_the_pillar(self):
        e = record(
            moved={
                "from": [1, 1],
                "to": [2, 2],
                "away": "Dario",
                "how": "back_off",
                "feature": "a pillar",
                "place": {"rel": "by", "name": "a pillar", "at": [3, 3]},
            },
            pushed=0,
            push_blocked=1,
            against="a pillar",
            flags=["Dario:driven_back"],
            target_conditions=["cornered"],
        )
        text = N.summary(e)
        assert text.startswith("Marco backs off toward a pillar. ")
        assert "Marco drives Dario back against the pillar" in text
        assert text.count("pillar") == 2 and "driven back" not in text

    def test_the_wall_stays_the_wall(self):
        e = record(
            moved={
                "from": [1, 1],
                "to": [2, 2],
                "away": "Dario",
                "how": "back_off",
                "feature": "the wall",
                "place": {"rel": "by", "name": "the wall", "at": [0, 0]},
            },
            pushed=0,
            push_blocked=1,
            against="the wall",
            flags=["Dario:driven_back"],
        )
        text = N.summary(e)
        assert "backs off toward the wall" in text and "against the wall" in text

    def test_an_old_record_without_how(self):
        assert N.summary(record(moved={"from": [1, 1], "to": [3, 3], "toward": "Dario"})).startswith(
            "Marco closes in on Dario."
        )
        assert N.summary(record(moved={"from": [1, 1], "to": [3, 3], "dragging": "Dario"})).startswith(
            "Marco drags Dario along."
        )


class TestPurity:
    def test_rebuilt_later(self, make_char, ground, wh):
        a, b = make_char("Marco"), make_char("Dario")
        put([a, b], [(24, 4), (30, 10)], wh)
        use_grid(a.session, wh)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a, b], to=(24, 1)), ScriptedDice())
        )
        saved = ev.out
        R.move_to(a, (10, 20))  # everyone moves on
        R.move_to(b, (40, 40))
        assert N.summary(saved) == ev["summary"]
        assert (
            N.summary(EV.outcome_from_json(json.loads(json.dumps(saved.to_json())))) == ev["summary"]
        )  # through JSON too

    def test_upkeep_records_no_movement(self, make_char):
        a = make_char("Marco", current={"conditions": {"unconscious": 2}})
        R.place_scene(a, (3, 3))
        ev = rec(R.upkeep_scene(a, ScriptedDice()))
        assert "moved" not in ev and "landed_place" not in ev and "Marco" in ev["summary"]


# =========================================================================== the positions line


class TestPositions:
    def test_small(self, make_char, wh):
        m, d, lu = make_char("Marco"), make_char("Dario"), make_char("Lucia")
        put([m, d, lu], [(24, 1), (25, 1), (17, 12)], wh)
        assert N.positions_prose([m, d, lu], wh) == (
            "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco; "
            "Lucia is near a pillar."
        )

    def test_the_actors_horizon(self, make_char, wh):
        m, d, lu = make_char("Marco"), make_char("Dario"), make_char("Lucia")
        put([m, d, lu], [(24, 1), (25, 1), (17, 12)], wh)
        line = N.positions_prose([m, d, lu], wh, actor=m)
        assert "Lucia" not in line and line.startswith("Marco is by the loading door")
        assert N.positions_prose([m, d, lu], wh, actor="Marco") == line  # by name too
        R.leave_grid(m)  # an actor with no cell: everyone
        assert "Lucia" in N.positions_prose([m, d, lu], wh, actor=m)

    def test_states_and_holds(self, make_char):
        m, d, lu, ana = make_char("Marco"), make_char("Dario"), make_char("Lucia"), make_char("Ana")
        put([m, d, lu, ana], [(4, 4), (5, 4), (1, 1), (8, 8)])
        clinch(m, d)
        R.st(d)["conditions"].update(prone=None)
        arrange(d, pinned_by="Marco")
        R.st(lu).update(hp=0)
        R.st(lu)["conditions"]["down"] = None
        R.st(ana)["conditions"]["unconscious"] = 2
        assert N.positions_prose([m, d, lu, ana]) == (
            "Marco is in the middle of the room, locked up with Dario; Dario is in the middle of the room, "
            "pinned under Marco; Lucia is by the wall, down; Ana is by the wall, out cold."
        )

    def test_close_to(self, make_char):
        m, d, lu = make_char("Marco"), make_char("Dario"), make_char("Lucia")
        put([m, d, lu], [(4, 4), (5, 4), (3, 3)])
        assert N.positions_prose([m, d, lu]).startswith(
            "Marco is in the middle of the room, close to Dario and Lucia; "
        )

    def test_unplaced_and_dead_left_out(self, make_char):
        m, d, lu, ghost = make_char("Marco"), make_char("Dario"), make_char("Lucia"), make_char("Ghost")
        put([m, d, lu], [(4, 4), (1, 1), (8, 8)])
        R.st(lu).update(hp=-30, max_hp=20)
        R.bury(lu, [m, d])
        assert N.positions_prose([m, d, lu, ghost]) == ("Marco is in the middle of the room; Dario is by the wall.")
        assert N.positions_prose([ghost]) == ""

    def test_a_crowd_grouped_by_place(self, make_char, wh):
        names = ["Marco", "Dario", "Lucia", "Ana", "Bo", "Cy", "Ed"]
        cs = [make_char(n) for n in names]
        put(cs, [(24, 1), (25, 1), (23, 1), (17, 12), (30, 12), (31, 12), (40, 24)], wh)
        clinch(cs[0], cs[1])
        line = N.positions_prose(cs, wh)
        assert line == (
            "By the loading door: Marco (locked up with Dario), Dario (locked up with Marco) and Lucia; "
            "near a pillar: Ana; near another pillar: Bo and Cy; across the room from a doorway: Ed."
        )
        assert not re.search(r"\d", line)


# =========================================================================== terrain in words

BAR = str(paths.MAPS / "bar.json")


class TestTerrainWords:
    def test_places_only_name_what_the_cell_sees(self):
        """From 3,3 a crate (5,5) and a bit of wall (5,4 / 4,5) are both 2 away, and a crate beats a wall on a tie;
        but the line to the crate squeezes between the two wall cells: out of sight, so it's never named."""
        rows = ["###########"] + ["#.........#"] * 9 + ["###########"]
        rows = [list(r) for r in rows]
        rows[4][5] = rows[5][4] = "#"
        rows[5][5] = "C"
        rows[6][3] = "T"
        grid = R.grid_of(
            {
                "name": "R",
                "rows": ["".join(r) for r in rows],
                "legend": {
                    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                    "C": {"name": "a crate", "tags": [], "blocks": True},
                    "T": {"name": "a table", "tags": [], "blocks": True},
                },
            }
        )
        assert not R.sees((3, 3), (5, 5), grid) and R.cell_dist((3, 3), (5, 5)) == 2
        assert R.place_of((3, 3), grid) == {"rel": "near", "name": "the wall", "at": [5, 4]}
        assert R.place_of((4, 4), grid)["name"] == "a crate"  # next to it: always seen

    def test_a_cell_that_sees_no_feature_is_in_the_open(self):
        """A crowd (opaque, not a feature: it has the floor's name) all round: the far wall can't be seen."""
        rows = ["#" * 21] + ["#" + "." * 19 + "#"] * 19 + ["#" * 21]
        rows = [list(r) for r in rows]
        for x in range(4, 9):
            for y in range(4, 9):
                if max(abs(x - 6), abs(y - 6)) == 2:
                    rows[y][x] = "%"
        grid = R.grid_of(
            {
                "name": "R",
                "rows": ["".join(r) for r in rows],
                "legend": {
                    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                    "%": {"name": "the floor", "tags": [], "opaque": True},
                },
            }
        )
        assert R.place_of((6, 6), grid)["rel"] == "open"  # 6 from every wall, and boxed in by the crowd
        assert R.place_of((14, 14), grid)["rel"] == "across"

    def test_the_trip_comes_before_the_jab_that_never_comes(self, make_char, ground, tmp_path):
        path = tmp_path / "chairs.json"
        path.write_text(
            json.dumps(
                {
                    "name": "R",
                    "rows": ["#######", "#.h...#", "#######"],
                    "legend": {
                        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                        "h": {
                            "name": "the chairs",
                            "tags": [],
                            "cost": 2,
                            "effects": [
                                {
                                    "when": "enter",
                                    "check": {"stat": "AGI", "dc": 6},
                                    "conditions": ["prone"],
                                    "text": "trips over a chair",
                                }
                            ],
                        },
                    },
                }
            ),
            encoding="utf-8",
        )
        grid = R.load_map(str(path))
        a, b = make_char("Aida", stats={"AGI": 4}, speed=4), make_char("Dario")
        put([a, b], [(1, 1), (5, 1)], grid)
        use_grid(a.session, grid)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 1)),
                ScriptedDice({"cell_check": 1}),
            )
        )
        parts = ev["summary"].rstrip(".").split(". ")
        assert parts[:3] == ["Aida moves over by the chairs", "Aida trips over a chair", "The jab never comes"]
        assert not any(p.startswith("Aida: jab") for p in parts)
        assert "is on the ground" not in ev["summary"]  # the text says it, once
        assert "Aida stopped on 2,1 by the chairs; jab not taken" in ev["beat"]
        assert not re.search(r"\d", ev["summary"]) and "turn" not in ev["summary"]

    def test_effects_are_told_where_they_happened(self, make_char, ground, tmp_path):
        """Glass before the jab (on the way), the jab, then the move after it over more glass: one bleeding,
        told on the way in; the bleeding loss at the end."""
        grid = write_map(
            tmp_path,
            ["#######", "#.g...#", "###...#", "#######"],
            {
                "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                "g": {
                    "name": "broken glass",
                    "tags": [],
                    "effects": [
                        {
                            "when": "enter",
                            "conditions": [{"cond": "bleeding", "turns": 2}],
                            "text": "steps on broken glass",
                        }
                    ],
                },
            },
            file="glass.json",
        )
        a, b = make_char("Aida", speed=4), make_char("Dario")
        put([a, b], [(1, 1), (4, 1)], grid)
        use_grid(a.session, grid)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(3, 1), then=(3, 2)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        s = ev["summary"]
        assert s.index("Aida steps on broken glass") < s.index("Aida: jab") < s.index("Then Aida")
        assert s.index("Then Aida") < s.index("Aida keeps bleeding")

    def test_conditions_and_damage_without_a_text(self, make_char, ground):
        grid = R.grid_of(
            {
                "name": "R",
                "rows": ["#####", "#.e.#", "#####"],
                "legend": {
                    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                    "e": {
                        "name": "the embers",
                        "tags": [],
                        "effects": [{"when": "stay", "damage": "1d4", "conditions": ["dazed"]}],
                    },
                },
            }
        )
        a = make_char("Aida")
        put([a], [(1, 1)], grid)
        use_grid(a.session, grid)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("wait"), others=[a], to=(2, 1)), ScriptedDice({"cell_damage": 4})
            )
        )
        assert f"Aida {R.BEAT_COND['dazed']}" in ev["summary"]
        assert "Aida is hurt by the embers: " + R.severity(4, 20) in ev["summary"]
        assert not re.search(r"\d", ev["summary"])

    def test_over_the_bar(self, make_char, ground):
        grid = R.load_map(BAR)
        a = make_char("Aida", speed=4)
        put([a], [(2, 3)], grid)
        use_grid(a.session, grid)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(2, 5)), ScriptedDice()))
        assert ev["moved"]["how"] == "climb" and ev["summary"].startswith("Aida climbs over the bar.")

    def test_the_bar_map_has_no_digits_in_its_words(self):
        grid = R.load_map(BAR)
        texts = [x.get("text", "") for e in grid["cells"].values() for x in e["effects"]]
        assert texts and not any(re.search(r"\d", t) for t in texts)


# =========================================================================== traps

BAR = paths.MAPS / "bar.json"
PLATE_CELL = (20, 1)  # one cell inside the back door (20,0)


@pytest.fixture
def bars(tmp_path):
    """The bar, and the same bar with the pressure plate as plain floor (written to tmp_path)."""
    data = json.loads(BAR.read_text(encoding="utf-8"))
    data["rows"] = [r.replace("p", ".") for r in data["rows"]]
    del data["legend"]["p"]
    plain = tmp_path / "plain_bar.json"
    plain.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(BAR)), R.load_map(str(plain))


class TestTraps:
    def test_the_plate(self, make_char, ground, bars):
        g, _ = bars
        aida = make_char("Aida")
        put([aida], [(22, 1)], g)
        rng = ScriptedDice({"cell_check": 1, "cell_damage": 2})  # AGI 5 + 1 misses the dc 7; 1d6 = 2
        use_grid(aida.session, g)
        ev = rec(aida.session.resolve(R.Command(actor=aida, action=common("wait"), others=[aida], to=PLATE_CELL), rng))
        assert "Aida sets off a pressure plate. Aida is thrown off balance by a hidden plate." in ev["summary"]
        assert "plate" not in ev["summary"].split("Aida sets off")[0]  # the move is told as the room looked before
        assert "sprung" in ev["beat"]

    def test_jumping_clear(self, make_char, ground, bars):
        g, _ = bars
        aida = make_char("Aida")
        put([aida], [(22, 1)], g)
        use_grid(aida.session, g)
        ev = rec(
            aida.session.resolve(
                R.Command(actor=aida, action=common("wait"), others=[aida], to=PLATE_CELL),
                ScriptedDice({"cell_check": 6}),
            )
        )
        assert "Aida sets off a pressure plate but jumps clear." in ev["summary"]
        assert "thrown off balance" not in ev["summary"]

    def test_gets_clear_by_default(self, make_char, ground, tmp_path):
        plate = {
            "name": "a plate",
            "tags": [],
            "hidden": True,
            "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "damage": "1d6"}],
        }
        g = write_map(
            tmp_path,
            ["#####", "#.p.#", "#####"],
            {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}, "p": plate},
        )
        a = make_char("A")
        put([a], [(1, 1)], g)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("wait"), others=[a], to=(2, 1)), ScriptedDice({"cell_check": 9})
            )
        )
        assert "A sets off a plate but gets clear." in ev["summary"]
        use_grid(a.session, g)
        a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(1, 1)), ScriptedDice())
        use_grid(a.session, g)
        a2 = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("wait"), others=[a], to=(2, 1)), ScriptedDice({"cell_check": 9})
            )
        )
        assert "sets off" not in a2["summary"] and "terrain" in a2  # revealed: not sprung again (not once)

    def test_no_trace_before_it_is_revealed(self, make_char, ground, bars, capsys, tmp_path, fight):
        from fights import fight as F

        g, plain = bars
        chars = [make_char("Aida"), make_char("Bo"), make_char("Cy")]
        put(chars, [(21, 2), (19, 1), (2, 2)], g)
        for c in chars:
            c.session.save()
        # the map pane, the overview, the legend: as on the bar without a plate
        assert PM_DRAW.map_text(g, chars) == PM_DRAW.map_text(plain, chars)
        assert PM_DRAW.overview_text(g, chars) == PM_DRAW.overview_text(plain, chars)
        assert PM_DRAW.legend_text(g, chars, None, {}, 60) == PM_DRAW.legend_text(plain, chars, None, {}, 60)
        for ts in ("dark", "light"):  # with tiles too: the plate's cell is the floor's tile, variant and checker
            assert PM_DRAW.map_text(g, chars, tileset=ts) == PM_DRAW.map_text(plain, chars, tileset=ts)
            assert PM_DRAW.overview_text(g, chars, tileset=ts, cols=12, rows=4) == PM_DRAW.overview_text(
                plain, chars, tileset=ts, cols=12, rows=4
            )
            assert PM_DRAW.legend_text(g, chars, None, {}, 60, tileset=ts) == PM_DRAW.legend_text(
                plain, chars, None, {}, 60, tileset=ts
            )
            assert PM_DRAW.tile_of(g, PLATE_CELL, ts) == PM_DRAW.tile_of(plain, PLATE_CELL, ts)
            # with the overlays on (threat, sight, the fireplace's light) and a path across the plate
            drawn = []
            for grid in (g, plain):
                look = PM_DRAW.overlay_for(
                    ("threat", "sight"),
                    AI.threat_cells(chars[0], chars, grid),
                    PM_DRAW.seen_cells(R.position(chars[0]), grid),
                )
                path = R.path_to(R.reachable(chars[0], chars, grid, paths=True)[1], (19, 2))
                drawn.append(
                    PM_DRAW.map_text(
                        grid, chars, actor=chars[0], overlay=look, tileset=ts, marks=PM_DRAW.preview_marks(path=path)
                    )
                )
                drawn.append(PM_DRAW.legend_text(grid, chars, None, {}, 60, tileset=ts, overlays=("threat", "sight")))
            assert drawn[:2] == drawn[2:]
        # places and the positions line
        for cell in g["cells"]:
            assert R.place_of(cell, g) == R.place_of(cell, plain), cell
        assert N.positions_prose(chars, g) == N.positions_prose(chars, plain)
        assert N.positions_prose(chars, g, actor="Aida") == N.positions_prose(chars, plain, actor="Aida")
        assert "a pressure plate" not in [i["name"] for i in R.features(g)["instances"]]
        # the details of a move onto it
        wait = common("wait")
        assert PF_TEXT.terrain_risks(wait, chars[0], chars, g, None, to=PLATE_CELL) == []
        # the CLI
        paths = [str(tmp_path / f"{n}.json") for n in ("Aida", "Bo", "Cy")]
        assert R.main(["--map", str(BAR), "options", paths[0], paths[1], "--with", paths[2]]) == 0
        out = capsys.readouterr().out
        assert R.main(["--map", str(BAR), "status", *paths, "--prose"]) == 0
        out += capsys.readouterr().out
        assert R.main(["--map", str(BAR), "status", *paths]) == 0
        out += capsys.readouterr().out
        assert not re.search(r"plate|sprung|trap", out)
        # and once revealed it shows
        spring_trap(fight, revealed=PLATE_CELL)
        assert PM_DRAW.tile_of(g, PLATE_CELL, "dark")[0] == "pressure_plate"
        assert (
            "pp" in PM_DRAW.map_text(g, chars).plain and "a pressure plate" in PM_DRAW.legend_text(g, chars, None, {}, 60).plain
        )
        assert "a pressure plate" in [i["name"] for i in R.features(g)["instances"]]
        assert PF_TEXT.terrain_risks(wait, chars[0], chars, g, None, to=PLATE_CELL) == [
            "on a pressure plate: AGI 7 or prone, 1d6 damage, ending the turn there"
        ]
