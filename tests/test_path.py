"""Path distance (path_steps) and the default destinations of a dash and a disengage, which use it."""

from __future__ import annotations

import json
import random

import pytest

from fights.engine import resolve as R
from conftest import use_grid

N = 50


def make_map(tmp_path, rows, name="m"):
    p = tmp_path / f"{name}.json"
    p.write_text(
        json.dumps(
            {
                "name": name,
                "rows": rows,
                "legend": {
                    "#": {"name": "wall", "tags": ["wall"], "blocks": True},
                    "D": {"name": "door", "tags": ["exit"]},
                },
            }
        )
    )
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

    def test_lazy_lookups_match_the_finished_field(self, tmp_path):
        """Resumed lookups match the whole search: walls, a crossable table, crowd cells and a walled-in pocket."""
        rows = [
            "............",
            "..####..%%..",
            "..#..#..%%..",
            "..####......",
            "....T.......",
            "....T..###..",
            "..%%...#.#..",
            "..%%...###..",
        ]
        legend = {
            "#": {"name": "wall", "tags": ["wall"], "blocks": True},
            "T": {"name": "a table", "tags": [], "blocks": True, "cost": 2},
            "%": {"name": "a crowd", "tags": [], "cost": 2},
        }
        cells = [(x, y) for y in range(-1, 9) for x in range(-1, 13)]
        rng = random.Random(7)
        for n, goal in ((1, (0, 0)), (1, (11, 7)), (2, (6, 3))):
            maps = []
            for i in range(2):
                p = tmp_path / f"lazy{n}{goal[0]}{i}.json"
                p.write_text(json.dumps({"name": "lazy", "rows": rows, "legend": legend}))
                maps.append(R.load_map(str(p)))
            full = dict(R.path_steps(maps[0], goal, n))
            assert (3, 2) not in full  # inside the walled pocket
            assert any(v != R.cell_dist(c, goal) for c, v in full.items())  # costs and walls count
            lazy = R.path_steps(maps[1], goal, n)
            order = cells[:]
            rng.shuffle(order)
            for cell in order:
                assert lazy.get(cell, -1) == full.get(cell, -1), cell
                assert (cell in lazy) == (cell in full)
                if cell in full:
                    assert lazy[cell] == full[cell]
                else:
                    with pytest.raises(KeyError):
                        lazy[cell]
            assert lazy == full

    def test_only_as_far_as_asked(self, tmp_path):
        """On an open 200x200 map a cell 3 steps away is answered from a search of a few steps only."""
        grid = open_map(tmp_path, 200)
        goal = (100, 100)
        before = R.path_searches
        field = R.path_steps(grid, goal)
        assert field[(103, 98)] == 3
        held = len(field.seen)
        assert held < 200  # well under the map's 40 000 cells
        assert all(R.cell_dist(c, goal) <= 5 for c in field.seen)
        assert R.path_steps(grid, goal)[(0, 0)] == 100  # resumed, not searched again
        assert len(field.seen) > held
        assert R.path_searches == before + 1

    def test_no_distance_answers_without_searching(self, tmp_path):
        grid = walled(tmp_path)
        field = R.path_steps(grid, (3, 3))
        assert field.seen == {(3, 3): 0} and field.k == 0
        assert field.get((-1, 0)) is None
        assert (999, 999) not in field
        assert field.get((25, 10), 7) == 7  # a wall
        with pytest.raises(KeyError):
            field[(25, 20)]
        assert field.seen == {(3, 3): 0} and field.k == 0

    def test_the_cache_is_bounded_by_cells(self, tmp_path, monkeypatch):
        monkeypatch.setattr(R, "PATH_CELLS", 300)
        grid = open_map(tmp_path, 20)

        def held() -> int:
            total = sum(len(f.seen) for _, f in R._PATHS.values())
            assert total == R.path_cells
            return total

        first = R.path_steps(grid, (0, 0))
        asked = [(3, 3), (2, 0), (0, 3)]
        kept = {c: first[c] for c in asked}
        for i in range(1, 40):
            goal = (i % 17 + 1, i // 17 * 5 + 1)
            field = R.path_steps(grid, goal)
            assert field[(goal[0] + 2, goal[1] + 2)] == 2
            assert R._PATHS[(id(grid), goal)][1] is field  # the one being read stays
            assert held() <= R.PATH_CELLS
        assert (id(grid), (0, 0)) not in R._PATHS  # dropped
        before = R.path_searches
        again = R.path_steps(grid, (0, 0))
        assert again is not first and R.path_searches == before + 1
        assert {c: again[c] for c in asked} == kept
        big = R.path_steps(grid, (19, 19))
        assert big[(0, 0)] == 19  # alone bigger than the budget
        assert list(R._PATHS.values()) == [(grid, big)]
        assert held() == len(big.seen) > R.PATH_CELLS
        assert dict(again) == dict(big.__class__(grid, (0, 0)))  # a dropped field still finishes, uncounted
        assert held() == len(big.seen)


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
