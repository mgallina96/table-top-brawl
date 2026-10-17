"""Terrain: movement costs and crossable cells, line of sight, and cell effects (enter, stay, shoved).

Maps are small rooms written to tmp_path (`room()`), plus the shipped bar (maps/bar.json). Fighters are placed with
R.place(); the dice are scripted (ScriptedRNG), so every test also pins where terrain draws: after the action's own
dice, before end_turn()'s."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

import resolve as R
from conftest import ScriptedRNG, common

ROOT = Path(R.__file__).resolve().parent
BAR = ROOT / "maps" / "bar.json"

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
TABLE = {"name": "a table", "tags": [], "blocks": True, "cost": 2}
CHAIRS = {"name": "the chairs", "tags": [], "cost": 2, "effects": [
    {"when": "enter", "check": {"stat": "AGI", "dc": 6}, "conditions": ["prone"], "text": "trips over a chair"}]}
GLASS = {"name": "broken glass", "tags": [], "effects": [
    {"when": "enter", "conditions": [{"cond": "bleeding", "turns": 2}], "text": "steps on broken glass"}]}
CROWD = {"name": "a crowd", "tags": [], "cost": 2, "opaque": True}
WINDOW = {"name": "a window", "tags": ["wall"], "blocks": True, "opaque": False}
FIRE = {"name": "the fireplace", "tags": ["wall"], "blocks": True, "effects": [
    {"when": "shoved", "damage": "1d6", "text": "is shoved against the fireplace"}]}
EMBERS = {"name": "the embers", "tags": [], "effects": [{"when": "stay", "damage": "1d4"}]}


@pytest.fixture(autouse=True)
def _no_ground(monkeypatch):
    monkeypatch.setattr(R, "POOL", [])  # nothing on the ground: no "goes for the bottle" moves, no objects to place


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(grid, *placed):
    """place(c, cell) for each (c, cell), everyone placed so far passed along."""
    done = []
    for c, cell in placed:
        R.place(c, cell, done, grid)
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
        assert R.why_not(common("wait"), a, None, set(), None, [a], to=(3, 2), grid=g) == "can't reach 3,2: blocked"

    def test_over_the_table_in_a_corridor(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a = make_char("A", speed=4)
        put(g, (a, (2, 1)))
        assert R.reachable(a, [a], g)[(4, 1)] == 3  # the table 2, the cell beyond 1
        assert R.move_path(a, (4, 1), [a], g) == [(3, 1), (4, 1)]
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=(4, 1), grid=g)
        assert R.position(a) == (4, 1) and ev["crossed"] == "a table"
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
        import balance as B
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
        shove = dict(common("shove"), push=2)
        R.resolve(a, shove, b, None, ScriptedRNG(6, 5), [a, b], grid=g)
        assert R.position(b) == (4, 1)

    def test_push_stops_before_a_table(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a, b = make_char("A"), make_char("B")
        put(g, (a, (1, 1)), (b, (2, 1)))
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(6, 5), [a, b], grid=g)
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
        assert R.why_not(common("throw_object"), a, b, set(), None, [a, b], grid=g) == "can't see Dario"
        assert R.why_not(common("taunt"), a, b, set(), None, [a, b], grid=g) == "can't see Dario"

    def test_through_the_window(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WINDOW)
        holding(a, "throwable", "light")
        assert R.sees((3, 2), (7, 2), g) and R.blocking(g, (5, 2))
        assert R.why_not(common("throw_object"), a, b, set(), None, [a, b], grid=g) is None

    def test_the_crowd_hides(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, CROWD)
        holding(a, "ranged")
        assert R.why_not(common("shoot"), a, b, set(), None, [a, b], grid=g) == "can't see Dario"
        c = make_char("C", speed=4)
        put(g, (c, (4, 1)))
        assert (5, 2) in R.reachable(c, [a, b, c], g)  # walking through it is fine

    def test_from_another_cell_it_sees(self, make_char, tmp_path):
        g, a, b = self.scene(make_char, tmp_path, WALL)
        holding(a, "ranged")
        assert R.why_not(common("shoot"), a, b, set(), None, [a, b], to=(3, 1), grid=g) is None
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
        assert R.why_not(common("close_in"), a, b, set(), None, [a, b], grid=g) is None

    def test_jab_and_closing_actions_are_not_checked(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.....#", "#..#..#", "#.....#", "#######"])
        a, b = make_char("A"), make_char("B")
        put(g, (a, (2, 2)), (b, (4, 2)))
        assert not R.sees((2, 2), (4, 2), g)
        assert R.why_not(common("tackle"), a, b, set(), None, [a, b], grid=g) is None  # steps in first
        assert R.sight_problem(common("jab"), a, b, g) == "can't see B"  # what it would say from 2 cells


# =========================================================================== effects


class TestEffects:
    def test_tripping_over_a_chair(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#.h...#", "#######"], h=CHAIRS)
        a, b = make_char("Aida", stats={"AGI": 4}, speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        jab = common("jab")
        assert R.why_not(jab, a, b, set(), None, [a, b], to=(4, 1), grid=g) is None  # judged standing there
        rng = ScriptedRNG(9, 2, 3, 1)  # jab: attack, defense, damage; then the chair's check d10
        ev = R.resolve(a, jab, b, None, rng, [a, b], to=(4, 1), grid=g)
        assert rng.exhausted() and rng.calls[-1] == (1, 10)
        assert ev["result"] in ("hit", "crit") and R.st(b)["hp"] < 20  # the jab happened as planned
        assert R.has(a, "prone")
        assert ev["terrain"] == [{"name": "Aida", "feature": "the chairs", "when": "enter",
                                  "check": {"roll": 5, "need": 6, "ok": False}, "conditions": ["prone"],
                                  "damage": 0, "text": "trips over a chair"}]
        jab_at = ev["summary"].index("Aida: jab")
        assert ev["summary"].index("Aida trips over a chair.") > jab_at

    def test_the_check_avoids_it(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "#.h..#", "######"], h=CHAIRS)
        a, b = make_char("Aida", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (4, 1)))
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(1), [a, b], to=(3, 1), grid=g)
        assert not R.has(a, "prone") and ev["terrain"][0]["check"] == {"roll": 6, "need": 6, "ok": True}
        assert "trips" not in ev["summary"]

    def test_the_dice_order(self, make_char, tmp_path):
        """The same jab with and without the walk over the chairs draws the same first dice."""
        g = room(tmp_path, ["#######", "#.h...#", "#######"], h=CHAIRS)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        rng = ScriptedRNG(9, 2, 3, 10)
        R.resolve(a, common("jab"), b, None, rng, [a, b], to=(4, 1), grid=g)
        assert rng.calls == [(1, 10), (1, 10), (1, 4), (1, 10)]

    def test_glass_without_a_check_and_once_per_turn(self, make_char, tmp_path):
        g = room(tmp_path, ["########", "#.ggg..#", "########"], g=GLASS)
        a = make_char("A", speed=5)
        put(g, (a, (1, 1)))
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=(5, 1), grid=g)
        assert R.move_path(make_char("Z"), (1, 1), [], g) is None  # (not placed)
        assert len(ev["terrain"]) == 1 and ev["terrain"][0]["check"] is None
        assert R.bleeds(a) and len(R.bleeds(a)) == 1  # one instance for three cells
        assert "A steps on broken glass." in ev["summary"]

    def test_the_cheapest_way_avoids_glass_when_it_can(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "#.g..#", "#....#", "######"], g=GLASS)
        a = make_char("A")
        put(g, (a, (1, 1)))
        assert R.move_path(a, (3, 1), [a], g) == [(2, 2), (3, 1)]
        R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=(3, 1), grid=g)
        assert not R.bleeds(a)

    def test_shoved_into_the_fire(self, make_char, tmp_path):
        g = room(tmp_path, ["######", "F...##", "######"], F=FIRE)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (1, 1)), (a, (2, 1)))
        rng = ScriptedRNG(6, 5, 4)  # the shove's attack and defense, then the fireplace's 1d6
        ev = R.resolve(a, common("shove"), b, None, rng, [a, b], grid=g)
        assert rng.exhausted() and rng.calls[-1] == (1, 6)
        assert R.st(b)["hp"] == 16 and ev["against"] == "the fireplace"
        assert ev["terrain"][0] | {} == {"name": "Bo", "feature": "the fireplace", "when": "shoved", "check": None,
                                         "conditions": [], "damage": 4, "text": "is shoved against the fireplace",
                                         "severity": R.severity(4, 20)}
        assert "Bo is shoved against the fireplace." in ev["summary"]

    def test_pushed_onto_glass(self, make_char, tmp_path):
        shoved_glass = {"name": "broken glass", "tags": [], "effects": [{"when": "shoved", "conditions": ["bleeding"]}]}
        g = room(tmp_path, ["######", "#g..##", "######"], g=shoved_glass)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (2, 1)), (a, (3, 1)))
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(6, 5), [a, b], grid=g)
        assert R.position(b) == (1, 1) and R.bleeds(b)
        assert "Bo is bleeding" in ev["summary"]

    def test_stay_and_skipped_turns(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.e.#", "#####"], e=EMBERS)
        a = make_char("A")
        put(g, (a, (1, 1)))
        rng = ScriptedRNG(3)
        ev = R.resolve(a, common("wait"), None, None, rng, [a], to=(2, 1), grid=g)
        assert R.st(a)["hp"] == 17 and ev["terrain"][0]["when"] == "stay"
        assert "A is hurt by the embers" in ev["summary"]
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["down"] = None
        up = R.upkeep(a, ScriptedRNG(2), g)
        assert R.st(a)["hp"] == -2 and up["terrain"][0]["damage"] == 2  # downed in the fire, still burning
        assert R.upkeep(a, ScriptedRNG()) .get("terrain") is None  # no map given: the arena, no embers

    def test_walking_off_a_stay_cell_is_fine(self, make_char, tmp_path):
        g = room(tmp_path, ["#####", "#.e.#", "#####"], e=EMBERS)
        a = make_char("A")
        put(g, (a, (2, 1)))
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=(3, 1), grid=g)
        assert "terrain" not in ev and R.st(a)["hp"] == 20

    def test_the_dead_are_skipped(self, make_char, tmp_path):
        pit = {"name": "the pit", "tags": [], "effects": [{"when": "enter", "damage": "1d12"},
                                                          {"when": "stay", "damage": "1d4"}]}
        g = room(tmp_path, ["#####", "#.p.#", "#####"], p=pit)
        a = make_char("A", current={"hp": 1})
        put(g, (a, (1, 1)))
        rng = ScriptedRNG(12)  # the enter damage kills them: no stay die
        ev = R.resolve(a, common("wait"), None, None, rng, [a], to=(2, 1), grid=g)
        assert R.dead(a) and rng.exhausted() and len(ev["terrain"]) == 1

    def test_maps_without_effects_draw_nothing(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..T..#", "#######"], T=TABLE)
        a, b = make_char("A", speed=4), make_char("B")
        put(g, (a, (1, 1)), (b, (5, 1)))
        rng = ScriptedRNG(9, 2, 3)
        ev = R.resolve(a, common("jab"), b, None, rng, [a, b], to=(4, 1), grid=g)
        assert rng.exhausted() and "terrain" not in ev

    def test_a_drag_over_glass(self, make_char, tmp_path):
        g = room(tmp_path, ["#######", "#..g..#", "#######"], g=GLASS)
        a, b = make_char("A"), make_char("Bo")
        put(g, (b, (1, 1)), (a, (2, 1)))
        R.set_range(a, b, "clinch", [a, b], g)
        drag = common("drag")
        ev = R.resolve(a, drag, b, None, ScriptedRNG(9, 2), [a, b], to=(4, 1), grid=g)
        assert R.position(a) == (4, 1) and R.position(b) == (3, 1)
        assert [r["name"] for r in ev["terrain"]] == ["A"]  # the dragger walked onto it; the glass hurts on `enter`
