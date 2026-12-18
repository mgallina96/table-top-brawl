"""Terrain: movement costs and crossable cells, line of sight, and cell effects (enter, stay, shoved).

Maps are small rooms written to tmp_path (`room()`), plus the shipped bar (maps/bar.json). Fighters are placed with
R.place(); the dice are scripted by name (ScriptedDice: `cell_check`, `cell_damage`), and `asked` shows where terrain
rolls: after the action's own dice, before end_turn()'s."""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import pytest

from fights.present.map import draw as PM_DRAW
from fights.engine import events as EV
from fights.engine import paths
from fights.engine import resolve as R
from conftest import use_grid, ScriptedDice, common, trap_dict, spring_trap, rec, tweak

ROOT = paths.ROOT
BAR = paths.DATA / "maps" / "bar.json"

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
TABLE = {"name": "a table", "tags": [], "blocks": True, "cost": 2}
CHAIRS = {
    "name": "the chairs",
    "tags": [],
    "cost": 2,
    "effects": [
        {"when": "enter", "check": {"stat": "AGI", "dc": 6}, "conditions": ["prone"], "text": "trips over a chair"}
    ],
}
GLASS = {
    "name": "broken glass",
    "tags": [],
    "effects": [{"when": "enter", "conditions": [{"cond": "bleeding", "turns": 2}], "text": "steps on broken glass"}],
}
CROWD = {"name": "a crowd", "tags": [], "cost": 2, "opaque": True}
WINDOW = {"name": "a window", "tags": ["wall"], "blocks": True, "opaque": False}
FIRE = {
    "name": "the fireplace",
    "tags": ["wall"],
    "blocks": True,
    "effects": [{"when": "shoved", "damage": "1d6", "text": "is shoved against the fireplace"}],
}
EMBERS = {"name": "the embers", "tags": [], "effects": [{"when": "stay", "damage": "1d4"}]}


@pytest.fixture(autouse=True)
def _no_ground(monkeypatch):
    pass  # nothing on the ground: no "goes for the bottle" moves, no objects to place


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(grid, *placed):
    """place(c, cell) for each (c, cell), everyone placed so far passed along."""
    done = []
    for c, cell in placed:
        R.place_scene(c, cell, done, grid)
        done.append(c)


# =========================================================================== cost


class TestCost:
    def test_slow_cells_cost_more(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.%%..#", "#######"], **{"%": CROWD})
        a = make_char("A", speed=3)
        put(g, (a, (1, 1)))
        cells = R.reachable(a, [a], g)
        assert cells[(2, 1)] == 2 and (3, 1) not in cells  # the first crowd cell, not the second (2 + 2 > 3)
        assert R.reach_problem(a, (4, 1), [a], g) == "can't reach 4,1: too far"
        assert R.cost(g, (2, 1)) == 2 and R.cost(g, (1, 1)) == 1 and R.cost(g, (9, 9)) is None

    def test_over_the_table(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.....#", "#..T..#", "#.....#", "#######"], T=TABLE)
        a = make_char("A", speed=3)
        put(g, (a, (2, 2)))
        assert R.crossable(g, (3, 2)) and R.blocking(g, (3, 2))
        cells = R.reachable(a, [a], g)
        assert cells[(4, 2)] == 2  # round it (two diagonal steps) is as cheap as over it (2 + 1 = 3): cheapest wins
        assert (3, 2) not in cells
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("wait"), others=[a], to=(3, 2), env=set()))
            == "can't reach 3,2: blocked"
        )

    def test_over_the_table_in_a_corridor(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a = make_char("A", speed=4)
        put(g, (a, (2, 1)))
        assert R.reachable(a, [a], g)[(4, 1)] == 3  # the table 2, the cell beyond 1
        assert R.move_path(a, (4, 1), [a], g) == [(3, 1), (4, 1)]
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(4, 1)), ScriptedDice()))
        assert R.position(a) == (4, 1) and (ev.out.first(EV.Moved).how, ev.out.first(EV.Moved).feature) == (
            "climb",
            "a table",
        )
        assert ev["summary"].startswith("A climbs over a table.")

    def test_no_corner_cut_between_a_table_and_a_wall(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.T.#", "##..#", "#...#", "#####"], T=TABLE)
        a = make_char("A")
        put(g, (a, (1, 1)))
        assert (2, 2) not in R.reachable(a, [a], g, budget=1)
        g2 = room(tmp_path, ["#####", "#...#", "##..#", "#...#", "#####"])
        b = make_char("B")
        put(g2, (b, (1, 1)))
        assert (2, 2) in R.reachable(b, [b], g2, budget=1)  # with floor instead of the table the step is fine

    def test_zone_of_control_allows_one_cell_whatever_its_cost(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "#h..##", "######"], h=CHAIRS)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (2, 1)), (b, (3, 1)))
        assert R.reachable(a, [a, b], g) == {(2, 1): 0, (1, 1): 2}

    def test_caught_still_one_cell(self, make_char, tmp_path):
        g = room(tmp_path, ["########", "#......#", "#......#", "########"])
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (3, 1)), (b, (4, 1)))
        assert R.reach_problem(a, (1, 1), [a, b], g) == "can't reach 1,1: next to B, one step only"

    def test_weighted_path_distance_goes_round_the_crowd(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.....#", "#.#%#.#", "#.#%#.#", "#.....#", "#######"], **{"%": CROWD})
        field = R.path_steps(g, (3, 4))
        assert field[(3, 1)] == 5  # round by either side (5 steps), not through the crowd (2 + 2 + 1)
        assert field[(3, 2)] == 3 and field[(3, 3)] == 1
        g2 = room(tmp_path, ["#######", "#.....#", "#.#%#.#", "#.#.#.#", "#.....#", "#######"], **{"%": CROWD})
        assert R.path_steps(g2, (3, 4))[(3, 1)] == 4  # one crowd cell (2) + 1 + 1 beats going round (5)

    def test_path_distance_crosses_tables(self, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        field = R.path_steps(g, (5, 1))
        assert field[(1, 1)] == 5 and field[(3, 1)] == 2  # 1 + table 2 + 1 + 1
        assert R.path_steps(g, (3, 1)) == {}  # a table is never a goal

    def test_bar_regions_are_one(self):
        from fights.engine import balance as B

        g = R.load_map(str(BAR))
        assert len(B.map_regions(g)) == 1

    def test_dash_counts_costs(self, make_char, tmp_path):
        g = room(tmp_path, ["##########", "#.%%%%%..#", "##########"], **{"%": CROWD})
        a, b = make_char("A", speed=2), make_char("B")
        put(g, (a, (1, 1)), (b, (8, 1)))
        cells = R.move_cells(common("close_in"), a, [a, b], g)
        assert max(x for x, _ in cells) == 3  # 4 steps of dash buy two crowd cells
        assert R.default_destination(common("close_in"), a, b, [a, b], g) == (3, 1)

    def test_pushes_ignore_cost(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.%%..#", "#######"], **{"%": CROWD})
        a, b = make_char("A"), make_char("B")
        put(g, (a, (1, 1)), (b, (2, 1)))
        shove = tweak(common("shove"), "push", cells=2)
        use_grid(a.session, g)
        a.session.resolve(
            R.Command(actor=a, action=shove, target=b, others=[a, b]), ScriptedDice({"attack": 6, "defense": 5})
        )
        assert R.position(b) == (4, 1)

    def test_push_stops_before_a_table(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a, b = make_char("A"), make_char("B")
        put(g, (a, (1, 1)), (b, (2, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert R.position(b) == (2, 1) and ev["push_blocked"] == 1 and "against" not in ev  # no wall tag


# =========================================================================== sight


def holding(c, *tags):
    R.st(c)["holding"] = {"name": "a bottle", "tags": list(tags)}


class TestSight:
    ROWS = ["###########", "#.........#", "#....X....#", "#.........#", "###########"]

    def scene(self, make_char, tmp_path, glyph):
        g = room(tmp_path, self.ROWS, X=glyph)
        a, b = make_char("A"), make_char("Dario")
        put(g, (a, (3, 2)), (b, (7, 2)))
        return g, a, b

    def test_a_bottle_through_the_wall(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WALL)
        holding(a, "throwable", "light")
        assert not R.sees((3, 2), (7, 2), g)
        use_grid(a.session, g)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b], env=set())
            )
            == "can't see Dario"
        )
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("taunt"), target=b, others=[a, b], env=set()))
            == "can't see Dario"
        )

    def test_through_the_window(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WINDOW)
        holding(a, "throwable", "light")
        assert R.sees((3, 2), (7, 2), g) and R.blocking(g, (5, 2))
        use_grid(a.session, g)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b], env=set())
            )
            is None
        )

    def test_the_crowd_hides(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, CROWD)
        holding(a, "ranged")
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("shoot"), target=b, others=[a, b], env=set()))
            == "can't see Dario"
        )
        c = make_char("C", speed=4)
        put(g, (c, (4, 1)))
        assert (5, 2) in R.reachable(c, [a, b, c], g)  # walking through it is fine

    def test_from_another_cell_it_sees(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WALL)
        holding(a, "ranged")
        use_grid(a.session, g)
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=common("shoot"), target=b, others=[a, b], to=(3, 1), env=set()),
            )
            is None
        )
        assert R.sees((3, 1), (7, 2), g)

    def test_neighbours_always_see(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.#.#", "#####"])
        assert R.sees((1, 1), (2, 1), g) and not R.sees((1, 1), (3, 1), g)

    def test_diagonal_pinch_blocks(self, tmp_path):
        g = room(tmp_path, ["#####", "#.#.#", "##..#", "#...#", "#####"])
        assert not R.sees((1, 1), (3, 3), g)  # the line squeezes between 2,1 and 1,2
        g2 = room(tmp_path, ["#####", "#.#.#", "#...#", "#...#", "#####"])
        assert R.sees((1, 1), (3, 3), g2)  # one opaque corner alone doesn't

    def test_symmetric_on_the_bar(self):
        g = R.load_map(str(BAR))
        floor = [c for c in g["cells"] if not R.blocking(g, c)][::3]
        for p, q in itertools.combinations(floor, 2):
            assert R.sees(p, q, g) == R.sees(q, p, g), (p, q)

    def test_the_arena_sees_everywhere_but_from_the_door_to_the_far_corners(self):
        """The arena's room is a rectangle: nothing blocks sight in it. Only the door, a gap in the wall, misses
        three cells along the wall (both lines run through the wall next to it)."""
        g = R.default_grid()
        floor = [c for c in g["cells"] if not R.blocking(g, c)]
        blind = [(p, q) for p, q in itertools.combinations(floor, 2) if not R.sees(p, q, g)]
        assert blind == [((1, 8), (4, 9)), ((7, 8), (4, 9)), ((8, 8), (4, 9))]

    def test_running_round_the_wall_is_not_checked(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WALL)
        use_grid(a.session, g)
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], env=set())
            )
            is None
        )

    def test_jab_and_closing_actions_are_not_checked(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.....#", "#..#..#", "#.....#", "#######"])
        a, b = make_char("A"), make_char("B")
        put(g, (a, (2, 2)), (b, (4, 2)))
        assert not R.sees((2, 2), (4, 2), g)
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("tackle"), target=b, others=[a, b], env=set()))
            is None
        )  # steps in first
        assert R.sight_problem(common("jab"), a, b, g) == "can't see B"  # what it would say from 2 cells


# =========================================================================== effects


class TestEffects:
    def test_tripping_over_a_chair(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.h...#", "#######"], h=CHAIRS)
        a, b = make_char("Aida", stats={"AGI": 4}, speed=4, current={"stamina": 5}), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        jab = common("jab")
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=jab, target=b, others=[a, b], to=(4, 1), env=set()))
            is None
        )  # judged standing there
        rng = ScriptedDice({"cell_check": 1})  # the chair's check d10, as she steps on it: no jab dice
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=jab, target=b, others=[a, b], to=(4, 1)), rng))
        assert rng.names() == ["cell_check"]
        assert ev["result"] == "interrupted" and ev["attack_roll"] is None and ev["damage"] == 0
        assert R.st(b)["hp"] == 20 and R.has(a, "prone") and R.position(a) == (2, 1)
        assert R.st(a)["stamina"] == 6  # 5 + 1, the jab's cost not paid
        assert ev["interrupted"] == {
            "at": [2, 1],
            "feature": "the chairs",
            "text": "trips over a chair",
            "during": "move",
        }
        assert ev["terrain"] == [
            {
                "name": "Aida",
                "feature": "the chairs",
                "when": "enter",
                "check": {"roll": 5, "need": 6, "ok": False, "parts": [["d10", 1], ["AGI", 4]]},
                "conditions": ["prone"],
                "damage": 0,
                "text": "trips over a chair",
                "at": [2, 1],
                "during": "move",
            }
        ]
        assert "Aida: jab" not in ev["summary"]
        assert "Aida trips over a chair. The jab never comes." in ev["summary"]
        assert "Aida stopped on 2,1 by the chairs; jab not taken" in ev["beat"]

    def test_the_check_avoids_it(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "#.h..#", "######"], h=CHAIRS)
        a, b = make_char("Aida", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (4, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("wait"), others=[a, b], to=(3, 1)), ScriptedDice({"cell_check": 1})
            )
        )
        assert not R.has(a, "prone") and ev["terrain"][0]["check"] == {
            "roll": 6,
            "need": 6,
            "ok": True,
            "parts": [["d10", 1], ["AGI", 5]],
        }
        assert "trips" not in ev["summary"]

    def test_the_dice_order(self, make_char, tmp_path):
        """The same jab with and without the walk over the chairs draws the same first dice."""
        g = room(tmp_path, ["#######", "#.h...#", "#######"], h=CHAIRS)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        rng = ScriptedDice(
            {"cell_check": 10, "attack": 9, "defense": 2, "damage": 3}
        )  # the chair's check d10 as it is entered, then the jab's dice
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 1)), rng))
        assert rng.names() == ["cell_check", "attack", "defense", "damage"]
        assert ev["result"] in ("hit", "crit") and R.position(a) == (4, 1)

    def test_glass_without_a_check_and_once_per_turn(self, make_char, tmp_path):
        g = room(tmp_path, ["########", "#.ggg..#", "########"], g=GLASS)
        a = make_char("A", speed=5)
        put(g, (a, (1, 1)))
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(5, 1)), ScriptedDice()))
        assert R.move_path(make_char("Z"), (1, 1), [], g) is None  # (not placed)
        assert len(ev["terrain"]) == 1 and ev["terrain"][0]["check"] is None
        assert R.bleeds(a) and len(R.bleeds(a)) == 1  # one instance for three cells
        assert "A steps on broken glass." in ev["summary"]

    def test_the_cheapest_way_avoids_glass_when_it_can(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "#.g..#", "#....#", "######"], g=GLASS)
        a = make_char("A")
        put(g, (a, (1, 1)))
        assert R.move_path(a, (3, 1), [a], g) == [(2, 2), (3, 1)]
        use_grid(a.session, g)
        a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(3, 1)), ScriptedDice())
        assert not R.bleeds(a)

    def test_shoved_into_the_fire(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "F...##", "######"], F=FIRE)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (1, 1)), (a, (2, 1)))
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "cell_damage": 4}
        )  # the shove's attack and defense, then the fireplace's 1d6
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=[a, b]), rng))
        assert rng.asked[-1][:3] == ("cell_damage", "Bo", "1d6")
        assert R.st(b)["hp"] == 16 and ev["against"] == "the fireplace"
        assert ev["terrain"][0] | {} == {
            "name": "Bo",
            "feature": "the fireplace",
            "when": "shoved",
            "check": None,
            "conditions": [],
            "damage": 4,
            "text": "is shoved against the fireplace",
            "severity": R.severity(4, 20),
            "at": [0, 1],
        }
        assert "Bo is shoved against the fireplace." in ev["summary"]

    def test_pushed_onto_glass(self, make_char, tmp_path):
        shoved_glass = {"name": "broken glass", "tags": [], "effects": [{"when": "shoved", "conditions": ["bleeding"]}]}
        g = room(tmp_path, ["######", "#g..##", "######"], g=shoved_glass)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (2, 1)), (a, (3, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert R.position(b) == (1, 1) and R.bleeds(b)
        assert "Bo is bleeding" in ev["summary"]

    def test_stay_and_skipped_turns(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.e.#", "#####"], e=EMBERS)
        a = make_char("A")
        put(g, (a, (1, 1)))
        rng = ScriptedDice({"cell_damage": 3})
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(2, 1)), rng))
        assert R.st(a)["hp"] == 17 and ev["terrain"][0]["when"] == "stay"
        assert "A is hurt by the embers" in ev["summary"]
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["down"] = None
        up = rec(R.upkeep_scene(a, ScriptedDice({"cell_damage": 2}), g))
        assert R.st(a)["hp"] == -2 and up["terrain"][0]["damage"] == 2  # downed in the fire, still burning
        assert not R.upkeep_scene(a, ScriptedDice()).of(EV.TerrainEffect)  # no map given: the arena, no embers

    def test_walking_off_a_stay_cell_is_fine(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.e.#", "#####"], e=EMBERS)
        a = make_char("A")
        put(g, (a, (2, 1)))
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(3, 1)), ScriptedDice()))
        assert "terrain" not in ev and R.st(a)["hp"] == 20

    def test_the_dead_are_skipped(self, make_char, tmp_path):
        pit = {
            "name": "the pit",
            "tags": [],
            "effects": [{"when": "enter", "damage": "1d12"}, {"when": "stay", "damage": "1d4"}],
        }
        g = room(tmp_path, ["#####", "#.p.#", "#####"], p=pit)
        a = make_char("A", current={"hp": 1})
        put(g, (a, (1, 1)))
        rng = ScriptedDice({"cell_damage": 12})  # the enter damage kills them: no stay die
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=(2, 1)), rng))
        assert R.dead(a) and rng.exhausted() and len(ev["terrain"]) == 1

    def test_maps_without_effects_draw_nothing(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        rng = ScriptedDice({"attack": 9, "defense": 2, "damage": 3})
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 1)), rng))
        assert "terrain" not in ev

    def test_glass_on_the_way_bleeds_and_walks_on(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.g...#", "#######"], g=GLASS)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 1)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert R.position(a) == (4, 1) and R.bleeds(a) and ev["result"] in ("hit", "crit")
        assert "interrupted" not in ev and ev["terrain"][0]["during"] == "move"
        s = ev["summary"]
        assert s.index("A steps on broken glass.") < s.index("A: jab")

    def test_a_check_met_walks_on(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.h...#", "#######"], h=CHAIRS)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(4, 1)),
                ScriptedDice({"cell_check": 6, "attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert R.position(a) == (4, 1) and not R.has(a, "prone") and ev["result"] in ("hit", "crit")

    def test_a_dash_cut_short(self, make_char, tmp_path):
        g = room(tmp_path, ["#########", "#.h.....#", "#########"], h=CHAIRS)
        a = make_char("A", stats={"AGI": 4}, current={"stamina": 5})
        b = make_char("B")
        put(g, (a, (1, 1)), (b, (7, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("close_in"), target=b, others=[a, b]), ScriptedDice({"cell_check": 1})
            )
        )
        assert R.position(a) == (2, 1) and R.has(a, "prone")
        assert ev["interrupted"]["during"] == "action" and ev["result"] == "auto"
        assert R.st(a)["stamina"] == 5  # the dash was taken: paid (5 + 1 - 1)

    def test_glass_on_the_second_move_counts_this_turn(self, make_char, fight):
        g = R.load_map(BAR)
        a, z = make_char("Aida Grassi"), make_char("Zoie Ross")
        put(g, (a, (2, 6)), (z, (20, 12)))
        bottle = {"name": "beer bottle", "tags": ["throwable"], "at": [2, 6]}
        fight.set_ground([*fight.state.ground, bottle])
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("pick_up"), object=bottle, others=[a, z], then=(3, 5)), ScriptedDice()
            )
        )
        assert R.position(a) == (3, 5) and ev["terrain"][0]["feature"] == "broken glass"
        assert ev["terrain"][0]["during"] == "then"
        assert "Aida Grassi loses 1 HP to bleeding" in ev["flags"]
        s = ev["summary"]
        assert s.index("Then Aida Grassi") < s.index("Aida Grassi steps on broken glass")

    def test_a_chair_after_the_jab(self, make_char):
        g = R.load_map(BAR)
        a, z = make_char("Aida Grassi"), make_char("Zoie Ross")
        put(g, (a, (5, 8)), (z, (6, 8)))
        rng = ScriptedDice(
            {"attack": 9, "defense": 2, "damage": 3, "cell_check": 1}
        )  # the jab's dice, then the chair's check (1 + AGI 5: met)
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=z, others=[a, z], then=(5, 9)), rng))
        assert rng.names() == ["attack", "defense", "damage", "cell_check"]
        assert R.position(a) == (5, 9) and ev["terrain"][0]["check"]["ok"]

    def test_stay_on_the_final_cell(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.e.#", "#...#", "#####"], e=EMBERS)
        a, b = make_char("A"), make_char("B")
        put(g, (a, (1, 2)), (b, (2, 2)))
        rng = ScriptedDice(
            {"attack": 9, "defense": 2, "damage": 3, "cell_damage": 2}
        )  # the jab's dice, then the embers' 1d4 at the end of the turn
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(2, 1)), rng))
        assert rng.asked[-1][:3] == ("cell_damage", "A", "1d4")
        assert R.position(a) == (2, 1) and R.st(a)["hp"] == 18 and ev["terrain"][0]["when"] == "stay"

    def test_once_across_both_moves(self, make_char, tmp_path):
        g = room(tmp_path, ["########", "#.g.g..#", "########"], g=GLASS)
        a = make_char("A", speed=5)
        put(g, (a, (1, 1)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("guard"), others=[a], to=(3, 1), then=(5, 1)), ScriptedDice()
            )
        )
        assert R.position(a) == (5, 1) and len(R.bleeds(a)) == 1 and len(ev["terrain"]) == 1

    def test_the_plate_stops_the_second_move(self, make_char, fight):
        g = R.load_map(BAR)
        p = make_char("Pete Rammer", stats={"AGI": 3}, speed=3)
        z = make_char("Zoie Ross")
        put(g, (p, (20, 2)), (z, (5, 12)))
        bottle = {"name": "beer bottle", "tags": ["throwable"], "at": [20, 2]}
        fight.set_ground([*fight.state.ground, bottle])
        rng = ScriptedDice({"cell_check": 1, "cell_damage": 3})  # the plate's check d10 (failed), then its 1d6
        use_grid(p.session, g)
        ev = rec(
            p.session.resolve(
                R.Command(actor=p, action=common("pick_up"), object=bottle, others=[p, z], then=(20, 0)), rng
            )
        )
        assert "Pete Rammer drops beer bottle" in ev["flags"]  # picked up, dropped in the fall
        assert R.position(p) == (20, 1) and R.has(p, "prone") and R.st(p)["hp"] == 17
        assert ev["interrupted"]["during"] == "then" and ev["moved_after"]["to"] == [20, 1]
        s = ev["summary"]
        assert s.index("grab an object") < s.index("Then Pete Rammer") < s.index("Pete Rammer sets off")
        assert not re.search(r"\d", s)

    def test_pete_never_gets_the_jab_off(self, make_char):
        g = R.load_map(BAR)
        p = make_char("Pete Rammer", stats={"AGI": 3}, speed=3, current={"stamina": 6})
        z = make_char("Zoie Ross")
        put(g, (p, (4, 8)), (z, (6, 8)))
        use_grid(p.session, g)
        ev = rec(
            p.session.resolve(
                R.Command(actor=p, action=common("jab"), target=z, others=[p, z], to=(5, 9)),
                ScriptedDice({"cell_check": 1}),
            )
        )
        assert R.has(p, "prone") and R.position(p) == (5, 9) and R.st(z)["hp"] == 20
        assert ev["result"] == "interrupted" and R.st(p)["stamina"] == 7
        assert ev["interrupted"] == {
            "at": [5, 9],
            "feature": "the chairs",
            "text": "trips over a chair",
            "during": "move",
        }
        assert ev["summary"].startswith(
            "Pete Rammer closes in on Zoie Ross. Pete Rammer trips over a chair. The jab never comes."
        )
        assert "Pete Rammer stopped on 5,9 by the chairs; jab not taken" in ev["beat"]

    def test_a_drag_over_glass(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..g..#", "#######"], g=GLASS)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (1, 1)), (a, (2, 1)))
        R.set_range_scene(a, b, "clinch", [a, b], g)
        drag = common("drag")
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=drag, target=b, others=[a, b], to=(4, 1)),
                ScriptedDice({"attack": 9, "defense": 2}),
            )
        )
        assert R.position(a) == (4, 1) and R.position(b) == (3, 1)
        assert [r["name"] for r in ev["terrain"]] == ["A"]  # the dragger walked onto it; the glass hurts on `enter`


# =========================================================================== traps (once, hidden)

PLATE = {
    "name": "a pressure plate",
    "tags": [],
    "hidden": True,
    "spent_name": "a sprung trap",
    "effects": [
        {
            "when": "enter",
            "once": True,
            "check": {"stat": "AGI", "dc": 7},
            "damage": "1d6",
            "conditions": ["prone"],
            "text": "is thrown off balance by a hidden plate",
            "avoid_text": "jumps clear",
        }
    ],
}
SNARE = {
    "name": "a snare",
    "tags": [],
    "effects": [  # a trap anyone can see: once, not hidden
        {"when": "enter", "once": True, "conditions": ["prone"], "text": "is caught in a snare"}
    ],
}


def walk_to(c, cell, scene, g, *dice):
    """`c` waits after a free move to `cell`; the dice are the cell effects'."""
    rng = ScriptedDice(dict(zip(("cell_check", "cell_damage"), dice)))
    use_grid(c.session, g)
    ev = rec(c.session.resolve(R.Command(actor=c, action=common("wait"), others=scene, to=cell), rng))
    return ev


class TestTraps:
    def test_one_plate_one_shot(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["########", "#..p...#", "#......#", "########"], p=PLATE)
        a, b = make_char("A", speed=3), make_char("B", speed=3)
        put(g, (a, (1, 1)), (b, (1, 2)))
        ev = walk_to(a, (3, 1), [a, b], g, 1, 3)  # AGI 5 + 1 misses the dc 7; 3 damage
        rec = ev["terrain"][0]
        assert rec["sprung"] and rec["check"]["ok"] is False and rec["damage"] == 3 and R.has(a, "prone")
        assert trap_dict(fight) == {"spent": {(3, 1, 0)}, "revealed": {(3, 1)}}
        R.st(a)["conditions"].pop("prone")
        walk_to(a, (6, 1), [a, b], g)
        ev = walk_to(b, (3, 1), [a, b], g)  # spent: nothing fires, no die drawn
        assert "terrain" not in ev and R.st(b)["hp"] == 20

    def test_spent_on_a_met_check_too(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["######", "#.p..#", "######"], p=PLATE)
        a = make_char("A")
        put(g, (a, (1, 1)))
        ev = walk_to(a, (2, 1), [a], g, 5)  # 5 + 5 meets 7: no damage die
        assert ev["terrain"][0]["check"]["ok"] and ev["terrain"][0]["sprung"]
        assert (2, 1, 0) in trap_dict(fight)["spent"] and (2, 1) in trap_dict(fight)["revealed"] and R.st(a)["hp"] == 20

    def test_another_plate_still_live(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["########", "#.p.p..#", "########"], p=PLATE)
        a, b = make_char("A", speed=5), make_char("B", speed=5)
        put(g, (a, (1, 1)))
        walk_to(a, (2, 1), [a], g, 1, 2)
        R.st(a)["conditions"].pop("prone")
        walk_to(a, (6, 1), [a], g, 1, 2)  # over the second plate on the way: its own trap
        assert trap_dict(fight)["spent"] == {(2, 1, 0), (4, 1, 0)}
        put(g, (b, (1, 1)))
        ev = walk_to(b, (3, 1), [a, b], g)  # over the spent one
        assert "terrain" not in ev

    def test_a_visible_snare_is_once_too(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["######", "#.s..#", "######"], s=SNARE)
        a = make_char("A")
        put(g, (a, (1, 1)))
        ev = walk_to(a, (2, 1), [a], g)
        assert ev["terrain"][0]["sprung"] and trap_dict(fight) == {"spent": {(2, 1, 0)}, "revealed": set()}
        assert "A sets off the snare. A is caught in a snare." in ev["summary"]  # "the": said already

    def test_hidden_cells_are_floor_until_revealed(self, make_char, tmp_path):

        g = room(tmp_path, ["######", "#.p..#", "######"], p=PLATE)
        assert R.shown_entry(g, (2, 1))["name"] == "the floor" and R.unrevealed(g, (2, 1))
        assert R.place_of((3, 1), g)["name"] == "the wall"
        assert "pp" not in PM_DRAW.map_text(g, []).plain and "plate" not in PM_DRAW.legend_text(g, [], None, {}, 80).plain
        a = make_char("A")
        put(g, (a, (1, 1)))
        walk_to(a, (2, 1), [a], g, 5)
        assert not R.unrevealed(g, (2, 1))
        assert "pp" in PM_DRAW.map_text(g, []).plain
        assert R.place_of((3, 1), g) == {"rel": "by", "name": "a sprung trap", "at": [2, 1]}  # spent: its spent name
        assert "pp a sprung trap" in PM_DRAW.legend_text(g, [], None, {}, 80).plain

    def test_revealed_but_live_is_named_as_its_entry(self, tmp_path, fight):
        g = room(tmp_path, ["######", "#.p..#", "######"], p=PLATE)
        spring_trap(fight, revealed=(2, 1))
        assert R.place_of((3, 1), g)["name"] == "a pressure plate"

    def test_the_way_taken_gives_no_unseen_trap_away(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["######", "#.p..#", "#....#", "######"], p=PLATE)
        g2 = room(tmp_path, ["######", "#....#", "#....#", "######"])
        glass = room(tmp_path, ["######", "#.g..#", "#....#", "######"], g=dict(GLASS))
        a = make_char("A")
        put(g, (a, (1, 1)))
        assert R.move_path(a, (3, 1), [a], g) == R.move_path(a, (3, 1), [a], g2) == [(2, 1), (3, 1)]
        assert R.move_path(a, (3, 1), [a], glass) == [(2, 2), (3, 1)]  # a known hazard is walked round
        spring_trap(fight, revealed=(2, 1))
        assert R.move_path(a, (3, 1), [a], g) == [(2, 2), (3, 1)]  # seen now: walked round like the glass

    def test_hazards_come_before_the_straight_line(self, make_char, tmp_path, fight):
        """straight-paths: the straight way crosses the glass, an equally cheap one doesn't: the glass is avoided;
        an unseen plate on the line changes nothing (the way is the plain room's), a seen one is walked round."""
        rows = ["#######", "#..x..#", "#.....#", "#######"]
        plain = room(tmp_path, [r.replace("x", ".") for r in rows])
        glass = room(tmp_path, [r.replace("x", "g") for r in rows], g=dict(GLASS))
        plate = room(tmp_path, [r.replace("x", "p") for r in rows], p=PLATE)
        a = make_char("A", speed=4)
        put(plain, (a, (1, 1)))
        straight = [(2, 1), (3, 1), (4, 1), (5, 1)]
        assert R.move_path(a, (5, 1), [a], plain) == straight
        way = R.move_path(a, (5, 1), [a], glass)
        assert (3, 1) not in way and len(way) == 4 and way == [(2, 1), (3, 2), (4, 1), (5, 1)]
        assert R.move_path(a, (5, 1), [a], plate) == straight  # unseen: nothing to walk round
        spring_trap(fight, revealed=(3, 1))
        assert R.move_path(a, (5, 1), [a], plate) == way
        assert R.reachable(a, [a], plate) == R.reachable(a, [a], plain)  # the same cells and costs throughout

    def test_the_ai_view_never_fires_an_unseen_trap(self, make_char, tmp_path, fight):
        g = room(tmp_path, ["#######", "#.p.p.#", "#######"], p=PLATE)
        a = make_char("A", speed=5)
        put(g, (a, (1, 1)))
        spring_trap(fight, revealed=(4, 1))
        work = fight.state.ai_view().thaw()  # the AI's playout: unrevealed hidden cells don't fire, on a copy
        me = work.by_id["A"]
        assert work.hide_unrevealed
        with R.seen_traps(work.traps):
            ev = rec(
                R.resolve_scene(
                    me,
                    common("wait"),
                    None,
                    None,
                    ScriptedDice({"cell_check": 1, "cell_damage": 2}),
                    [me],
                    to=(5, 1),
                    grid=g,
                )
            )  # only the revealed plate fires, in the private copy
        assert [r["feature"] for r in ev["terrain"]] == ["a pressure plate"]
        assert work.traps["spent"] == {(4, 1, 0)}
        assert trap_dict(fight) == {"spent": set(), "revealed": {(4, 1)}}  # nothing stuck

    def test_upkeep_stay_traps(self, make_char, tmp_path, fight):
        coals = {
            "name": "hot coals",
            "tags": [],
            "hidden": True,
            "effects": [{"when": "stay", "once": True, "damage": "1d4"}],
        }
        g = room(tmp_path, ["#####", "#.c.#", "#####"], c=coals)
        a = make_char("A")
        put(g, (a, (2, 1)))
        use_grid(fight, g)
        fight.upkeep(a, ScriptedDice({"cell_damage": 2}))
        assert R.st(a)["hp"] == 18 and trap_dict(fight) == {"spent": {(2, 1, 0)}, "revealed": {(2, 1)}}
        fight.upkeep(a, ScriptedDice())  # spent: no die
        assert R.st(a)["hp"] == 18


class TestTrapRules:
    def test_a_hidden_wall(self):
        from fights.engine import schema

        bad = {"name": "R", "rows": [".p"], "legend": {"p": dict(PLATE, blocks=True)}}
        assert schema.map_error(bad) == "legend 'p': a hidden entry must look like floor (no blocks, cost or opaque)"
        for extra in ({"cost": 2}, {"opaque": True}):
            assert "must look like floor" in schema.map_error(dict(bad, legend={"p": dict(PLATE, **extra)}))
        assert schema.map_error(dict(bad, legend={"p": dict(PLATE, cost=1)})) is None

    def test_a_hidden_nothing(self):
        from fights.engine import schema

        bad = {"name": "R", "rows": [".p"], "legend": {"p": {"name": "a plate", "hidden": True}}}
        assert schema.map_error(bad) == "legend 'p': a hidden entry needs an effect (else it is only floor)"

    def test_a_hidden_entry_has_the_floors_tags(self):
        """near() reads a cell's tags: a hidden cell tagged otherwise than the floor would show through a
        positional requirement (an action open or refused next to it)."""
        from fights.engine import schema

        bad = {"name": "R", "rows": [".p"], "legend": {"p": dict(PLATE, tags=["exit"])}}
        assert schema.map_error(bad) == "legend 'p': a hidden entry must have the floor's tags (others give it away)"
        floor = {".": {"name": "the floor", "tags": ["dusty"]}}
        assert "the floor's tags" in schema.map_error(dict(bad, legend={**floor, "p": dict(PLATE)}))
        assert schema.map_error(dict(bad, legend={**floor, "p": dict(PLATE, tags=["dusty"])})) is None

    def test_avoid_text_has_no_digits(self):
        from fights.engine import schema

        eff = dict(PLATE["effects"][0], avoid_text="jumps 2 cells")
        bad = {"name": "R", "rows": [".p"], "legend": {"p": dict(PLATE, effects=[eff])}}
        assert "no digits" in schema.map_error(bad)

    def test_once_on_stay_is_a_warning(self):
        from fights.engine import balance as B

        data = {
            "name": "R",
            "rows": ["#####", "#.cD#", "#####"],
            "legend": {
                "#": WALL,
                "D": {"name": "the door", "tags": ["exit"]},
                "c": {"name": "hot coals", "tags": [], "effects": [{"when": "stay", "once": True, "damage": "1d4"}]},
            },
        }
        errors, warnings = B.lint_map(data, [], R.common_actions())
        assert not errors and any("once effect on stay" in w for w in warnings)

    def test_the_bar_plate_lints_clean(self):
        from fights.engine import balance as B

        data = json.loads(BAR.read_text(encoding="utf-8"))
        assert data["legend"]["p"]["hidden"] and data["rows"][1][20] == "p"
        assert B.lint_map(data, [], R.common_actions()) == ([], [])


# =========================================================================== cover (add-cover)

BOTTLE = {"name": "beer bottle", "tags": ["light", "throwable", "breakable"]}


def thrower(make_char, g, at, target_at):
    a = make_char("Aida", current={"holding": dict(BOTTLE)})
    b = make_char("Bo")
    put(g, (a, at), (b, target_at))
    return a, b


class TestCover:
    def test_a_bottle_across_a_table(self, make_char):
        g = R.load_map(BAR)
        a, b = thrower(make_char, g, (14, 11), (14, 14))  # the table on 14,13 is next to Bo
        throw = common("throw_object")
        use_grid(a.session, g)
        assert (
            R.sees((14, 11), (14, 14), g)
            and R.why_not(a.session.state, R.Command(actor=a, action=throw, target=b, others=[a, b], env=set())) is None
        )
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=throw, target=b, others=[a, b]), ScriptedDice({"attack": 5, "defense": 5})
            )
        )
        assert ["behind a table", 1] in ev["defense_parts"]
        assert sum(x for _, x in ev["defense_parts"]) == ev["defense_roll"]
        assert ev["cover"] == {"cell": [14, 13], "name": "a table", "value": 1}
        assert "Bo ducks behind a table" in ev["summary"] and not re.search(r"\d", ev["summary"])

    def test_behind_the_bar(self, make_char):
        g = R.load_map(BAR)
        a, b = thrower(make_char, g, (5, 7), (5, 3))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ["behind the bar", 2] in ev["defense_parts"] and ev["cover"]["value"] == 2

    def test_cover_next_to_the_shooter(self, make_char):
        g = R.load_map(BAR)
        a, b = thrower(make_char, g, (11, 9), (11, 12))  # the table on 11,10 is next to Aida, not to Bo
        assert R.cover_at((11, 9), (11, 12), g) == (0, None)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert "cover" not in ev and not any(lab.startswith("behind") for lab, _ in ev["defense_parts"])

    def test_not_in_melee(self, make_char):
        g = R.load_map(BAR)
        a, b = make_char("Aida"), make_char("Bo")
        put(g, (a, (14, 12)), (b, (15, 12)))  # Bo next to the table on 14,13
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "cover" not in ev and R.cover_of((14, 12), (15, 12), g) == 0

    def test_open_ground(self, make_char):
        g = R.default_grid()
        a, b = thrower(make_char, g, (2, 4), (6, 4))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert "cover" not in ev and [lab for lab, _ in ev["defense_parts"]] == ["d10", "AGI"]

    def test_the_highest_counts(self, tmp_path):
        g = room(
            tmp_path,
            ["#######", "#.....#", "#..lh.#", "#.....#", "#######"],
            l={"name": "a bench", "tags": [], "blocks": True, "cost": 2, "opaque": False, "cover": 1},
            h={"name": "a dumpster", "tags": [], "blocks": True, "opaque": False, "cover": 2},
        )
        assert g["cells"][(3, 2)]["cover"] == 1 and g["cells"][(1, 1)]["cover"] == 0
        assert R.cover_at((1, 2), (5, 2), g) == (2, (4, 2))  # the dumpster next to the defender, not the bench
        assert R.cover_at((1, 1), (5, 3), g) == (0, None)  # the bench on that line is 2 from the defender
        assert R.cover_at((5, 3), (5, 1), g) == (0, None)  # nothing between them

    def test_the_shipped_maps_cover(self):
        bar, park, alley = (R.load_map(str(paths.MAPS / f"{m}.json")) for m in ("bar", "park", "alley"))
        assert {e["name"]: e["cover"] for e in bar["cells"].values() if e["cover"]} == {"the bar": 2, "a table": 1}
        assert not any(e["opaque"] for e in bar["cells"].values() if e["cover"])
        assert {e["name"] for e in park["cells"].values() if e["cover"] == 1} == {
            "a bench",
            "the fountain",
            "the railings",
        }
        assert {e["name"]: e["cover"] for e in alley["cells"].values() if e["cover"]} == {"a dumpster": 2}

    def test_cover_fields(self):
        from fights.engine import schema

        assert "cover" in schema.map_error(
            {
                "name": "R",
                "rows": ["#."],
                "legend": {"#": {"name": "a crate", "blocks": True, "opaque": False, "cover": 3}},
            }
        )
        bad = {
            "name": "R",
            "rows": ["p."],
            "legend": {
                "p": {
                    "name": "a plate",
                    "tags": [],
                    "hidden": True,
                    "cover": 1,
                    "effects": [{"when": "enter", "conditions": ["prone"]}],
                }
            },
        }
        assert "a hidden entry must look like floor" in schema.map_error(bad)
