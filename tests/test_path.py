"""Path distance (path_steps) and the default destinations of a dash and a disengage, which use it."""

from __future__ import annotations

import json

import pytest

from fights.engine import resolve as R
from conftest import use_grid

N = 50


def make_map(tmp_path, rows, name="m"):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"name": name, "rows": rows, "legend": {
        "#": {"name": "wall", "tags": ["wall"], "blocks": True},
        "D": {"name": "door", "tags": ["exit"]}}}))
    return R.load_map(str(p))


def walled(tmp_path, gap=3, size=N, name="wall"):
    rows = []
    for y in range(size):
        rows.append("." * 25 + ("." if y == gap else "#") + "." * (size - 26))
    return make_map(tmp_path, rows, name)


def open_map(tmp_path, size=N):
    return make_map(tmp_path, ["." * size for _ in range(size)], "open")


class TestPathSteps:
    def test_around_a_wall(self, tmp_path):
        grid = walled(tmp_path)
        a, b = (24, 40), (26, 40)  # two cells apart, a wall between them
        assert R.cell_dist(a, b) == 2
        steps = R.steps_to(grid, a, b)
        assert steps >= 2 * (40 - 3)  # up to the gap and back down
        assert R.path_steps(grid, b)[a] == steps  # the same either way round

    def test_open_ground_is_the_straight_distance(self, tmp_path):
        grid = open_map(tmp_path)
        field = R.path_steps(grid, (10, 10))
        for cell in [(10, 10), (11, 11), (20, 12), (0, 49), (49, 49)]:
            assert field[cell] == R.cell_dist(cell, (10, 10))

    def test_no_cutting_a_corner(self, tmp_path):
        rows = ["....", ".#..", "#...", "...."]  # (1,1) and (0,2) are walls: (0,1) to (1,2) would cut between them
        grid = make_map(tmp_path, rows, "corner")
        assert R.steps_to(grid, (0, 1), (1, 2)) > 1

    def test_unreachable(self, tmp_path):
        rows = ["###.", "#.#.", "###.", "...."]  # (1,1) is walled in
        grid = make_map(tmp_path, rows, "pocket")
        assert R.path_steps(grid, (1, 1)) == {(1, 1): 0}
        assert R.steps_to(grid, (3, 3), (1, 1)) == R.UNREACHABLE

    def test_one_search_per_goal(self, tmp_path):
        grid = walled(tmp_path)
        before = R.path_searches
        R.path_steps(grid, (3, 3))
        R.path_steps(grid, (3, 3))
        R.steps_to(grid, (9, 9), (3, 3))
        assert R.path_searches == before + 1
        R.path_steps(grid, (4, 3))
        assert R.path_searches == before + 2

    def test_the_cache_is_bounded(self, tmp_path):
        grid = open_map(tmp_path, 20)
        for i in range(R.PATH_FIELDS + 20):
            R.path_steps(grid, (i % 20, i // 20))
        assert len(R._PATHS) <= R.PATH_FIELDS


class TestDefaultDestination:
    def test_a_dash_runs_along_the_line(self, tmp_path, make_char):
        grid = open_map(tmp_path)
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (2, 25), [b], grid)
        R.place_scene(b, (47, 25), [a], grid)
        dash = next(x for x in R.all_actions(a) if x["id"] == "close_in")
        dest = R.default_destination(dash, a, b, [a, b], grid)
        assert dest is not None and dest[1] == 25 and dest[0] > 2

    def test_a_dash_goes_round_the_wall_not_to_it(self, tmp_path, make_char):
        grid = walled(tmp_path, gap=3)
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (24, 40), [b], grid)
        R.place_scene(b, (26, 40), [a], grid)
        dash = next(x for x in R.all_actions(a) if x["id"] == "close_in")
        dest = R.default_destination(dash, a, b, [a, b], grid)
        assert dest is not None
        assert R.steps_to(grid, dest, R.position(b)) < R.steps_to(grid, R.position(a), R.position(b))
        assert dest[1] < 40  # up the wall, towards the gap

    def test_a_goal_walled_in_refuses_the_dash(self, tmp_path, make_char):
        rows = ["." * 10 for _ in range(10)]
        rows[4] = ".." + "###" + "." * 5
        rows[5] = ".." + "#" + "." + "#" + "." * 5
        rows[6] = ".." + "###" + "." * 5
        grid = make_map(tmp_path, rows, "cell")
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (0, 5), [b], grid)
        R.place_scene(b, (3, 5), [a], grid)  # in a closed pocket
        dash = next(x for x in R.all_actions(a) if x["id"] == "close_in")
        assert R.default_destination(dash, a, b, [a, b], grid) is None
        use_grid(a.session, grid)
        why = R.why_not(a.session.state, R.Command(actor=a, action=dash, target=b, others=[a, b], env=set()))
        assert why == "nowhere to go closer to B"
