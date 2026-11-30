"""The AI jumps (obstacle-courses, the `fight-ai` spec): jump moves valued by their expected landing, and the goal's
path field that counts a jump across a gap the fighter can make.

Maps with a roof (level 1) split by a gap of open air are written to tmp_path (`roofs()`): the runner's roof on the
left, the goal on the right, fire escapes (stairs) at the ends that go round through the street. Synthetic fighters,
the AI's own dice (it draws none of the fight's).
"""

from __future__ import annotations

import json

from conftest import use_grid
from fights.engine import ai as AI
from fights.engine import resolve as R

ENV: set = set()
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}


def roofs(tmp_path, gap: int, *, left: int = 1, right: int = 18, w: int = 20, h: int = 7, name: str = "roofs") -> dict:
    """A street (ground) under a roof split by `gap` columns of open air from x 5; fire escapes at x `left` and `right`.

    The left roof is x 1..4, the right one from x 5 + gap; the escapes join the street to the roof at row 1.
    """
    ground = ["#" * w] + ["#" + "." * (w - 2) + "#" for _ in range(h - 2)] + ["#" * w]
    ground[1] = ground[1][:left] + "S" + ground[1][left + 1 : right] + "S" + ground[1][right + 1 :]
    roof = ["#" * w] + ["#" + "...." + "o" * gap + "." * (w - 6 - gap) + "#" for _ in range(h - 2)] + ["#" * w]
    legend = {
        "#": WALL,
        ".": {"name": "the roof", "tags": []},
        "S": {"name": "the fire escape", "tags": [], "up": True},
        "o": {"name": "the gap", "tags": [], "open": True},
    }
    data = {"name": name, "rows": ground, "ground_name": "the street", "levels": [{"name": "the roof", "rows": roof}]}
    data["legend"] = legend
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def up(g, x, y):
    return R.to_cell([x, y, 1], g)


def goal_zone(g, x1, x2):
    return [x1, 1, x2, 5, 1]


def put(fight, g, c, cell):
    use_grid(fight, g)
    fight.place(c, cell)


def best(fight, c, goal):
    scene = fight.state.view()
    me = scene.by_id[R.fid(c)]
    return AI.suggest(me, scene.fighters, ENV, grid=fight.state.defs.grid, goals={R.fid(c): goal})[0]


class TestTheAIJumps:
    def test_over_the_gap_to_the_finish(self, make_char, fight, tmp_path):
        g = roofs(tmp_path, 1)
        a = make_char("A", {"AGI": 6})
        put(fight, g, a, up(g, 4, 3))
        assert R.jump_chances(fight.state.view().by_id["A"], 2)[0] == 0.8
        r = best(fight, a, goal_zone(g, 15, 17))
        assert r["action"]["id"] == "jump", AI.explain(r)
        assert r["aim"][0] >= 6 and R.level_of(r["aim"], g) == 1

    def test_not_a_leap_of_faith(self, make_char, fight, tmp_path):
        g = roofs(tmp_path, 2, left=2, right=8, w=12)
        a = make_char("A", {"AGI": 3})
        put(fight, g, a, up(g, 4, 3))
        me = fight.state.view().by_id["A"]
        assert R.jump_chances(me, 3)[0] == 0.1
        r = best(fight, a, goal_zone(g, 9, 10))
        assert r["action"]["id"] != "jump", AI.explain(r)
        end = tuple(r.get("then") or r.get("to") or up(g, 4, 3))
        assert end in (up(g, 2, 1), (2, 1)) or R.cell_dist(end, up(g, 2, 1)) < 2, AI.explain(r)  # at the escape
        assert AI.heads_for_goal(r), AI.explain(r)

    def test_over_the_plate(self, make_char, fight, tmp_path):
        rows = ["##########", "#........#", "#........#", "#...p....#", "#........#", "##########"]
        legend = {
            "#": WALL,
            ".": {"name": "the floor", "tags": []},
            "p": {
                "name": "a pressure plate",
                "tags": [],
                "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "damage": "1d6", "conditions": ["prone"]}],
            },
        }
        path = tmp_path / "plate.json"
        path.write_text(json.dumps({"name": "plate", "rows": rows, "legend": legend}), encoding="utf-8")
        g = R.load_map(str(path))
        a, b = make_char("A", {"AGI": 6}, side="red"), make_char("B", side="blue")
        use_grid(fight, g)
        fight.place(a, (3, 3))
        fight.place(b, (7, 3))
        scene = fight.state.view()
        me = scene.by_id["A"]
        listed = [m for m in AI.moves(me, scene.by_id["B"], R.all_actions(me), ENV, scene.fighters, grid=g)]
        over = [m for m in listed if m.action["id"] == "jump" and m.to is None and m.aim == (5, 3)]
        assert over, [(m.action["id"], m.to, m.aim) for m in listed if m.action["id"] == "jump"]
        assert dict(over[0].extra).get("terrain", 0) == 0  # a met jump never touches the plate; 5,3 is plain floor


class TestGoalsAcrossGaps:
    def steps(self, fight, c, goal, cell):
        g = fight.state.defs.grid
        me = fight.state.view().by_id[R.fid(c)]
        with AI.goals_in({R.fid(c): goal}):
            return AI.goal_view(me, g, R.position(me)).steps(cell)

    def test_the_far_roof_is_near(self, make_char, fight, tmp_path):
        g = roofs(tmp_path, 3, left=1, right=22, w=24)  # the walk round: about 30 steps
        a = make_char("A", {"AGI": 10})
        put(fight, g, a, up(g, 4, 3))
        assert R.jump_reach(fight.state.view().by_id["A"]) == 4
        goal = goal_zone(g, 16, 17)
        assert self.steps(fight, a, goal, up(g, 4, 3)) == 19 + self.steps(fight, a, goal, up(g, 8, 3))

    def test_too_wide_to_count(self, make_char, fight, tmp_path):
        g = roofs(tmp_path, 5, left=1, right=18, w=20)
        a = make_char("A", {"AGI": 10})
        put(fight, g, a, up(g, 4, 3))
        goal = goal_zone(g, 16, 17)
        assert self.steps(fight, a, goal, up(g, 4, 3)) > 5 + self.steps(fight, a, goal, up(g, 10, 3))


# =========================================================================== hard-course: falls, pushes and drops


def two_levels(tmp_path, ground: list[str], roof: list[str], name: str, **legend) -> dict:
    """A map of `ground` (level 0, "the pit") under `roof` (level 1); `.` floor, `o` open air, `S` a stair up."""
    base = {
        "#": WALL,
        ".": {"name": "the floor", "tags": []},
        "o": {"name": "the drop", "tags": [], "open": True},
        "S": {"name": "the stair", "tags": [], "up": True},
        "^": {
            "name": "the spikes",
            "tags": [],
            "effects": [{"when": "shoved", "damage": "1d6", "damage_type": "piercing"}],
        },
    }
    data = {"name": name, "rows": ground, "ground_name": "the pit", "levels": [{"name": "the course", "rows": roof}]}
    data["legend"] = {**base, **legend}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def pillars(tmp_path) -> dict:
    """A start platform (x 1..4), a gap of 2 (x 5..6), a pillar on 7,3, a gap of 1 (x 8), the end platform (x 9..12).

    Under it a pit room (x 5..12) whose stair on 9,3 comes up on the end platform.
    """
    ground = ["##############", *["#####........#"] * 2, "#####....S...#", *["#####........#"] * 2, "##############"]
    roof = ["##############", *["#....oooo....#"] * 2, "#....oo.o....#", *["#....oooo....#"] * 2, "##############"]
    return two_levels(tmp_path, ground, roof, "pillars")


def suggest(fight, c, goal=None):
    scene = fight.state.view()
    me = scene.by_id[R.fid(c)]
    goals = {R.fid(c): goal} if goal else None
    return AI.suggest(me, scene.fighters, ENV, grid=fight.state.defs.grid, goals=goals)[0]


class TestFallsPricedWithTheirLanding:
    def test_not_onto_the_spikes(self, make_char, fight, tmp_path):
        ground = ["#########", "#.......#", "#.......#", "#..^....#", "#########"]
        roof = ["#########", "#.......#", "#.......#", "#o.o....#", "#########"]  # 1,3 over floor, 3,3 over spikes
        g = two_levels(tmp_path, ground, roof, "ledges")
        b, c = make_char("B"), make_char("C")
        use_grid(fight, g)
        fight.place(b, up(g, 1, 2))
        fight.place(c, up(g, 3, 2))
        scene = fight.state.view()
        plain = AI.push_harm(up(g, 1, 1), scene.by_id["B"], 1, scene.fighters, g)[0]
        spikes = AI.push_harm(up(g, 3, 1), scene.by_id["C"], 1, scene.fighters, g)[0]
        assert plain > 0
        assert spikes > plain

    def test_a_runner_minds_the_spikes(self, make_char, fight, tmp_path):
        ground = ["#########", "#.......#", "#....^..#", "#.......#", "#.......#", "#.......#", "#########"]
        roof = ["#########", "#.......#", "#....o..#", "#.......#", "#....o..#", "#.......#", "#########"]
        g = two_levels(tmp_path, ground, roof, "two_ways")
        a = make_char("A", {"AGI": 3})
        put(fight, g, a, up(g, 5, 3))
        scene = fight.state.view()
        me = scene.by_id["A"]

        def worth(aim):
            return sum(x for _, x in AI.jump_parts(me, up(g, 5, 3), aim, scene=scene.fighters, grid=g, gv=None))

        assert worth(up(g, 5, 5)) > worth(up(g, 5, 1))  # short over the plain floor beats short onto the spikes


SPRING = {
    "name": "a spring plate",
    "tags": [],
    "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 9}, "push": {"cells": 2, "dir": "s"}}],
}


class TestPushTrapsPriced:
    def test_round_the_plate(self, make_char, fight, tmp_path):
        ground = ["##############", *["#............#"] * 5, "##############"]
        roof = ["##############", *["#oooooooooooo#"] * 2, "#....P.......#", *["#oooooooooooo#"] * 2, "##############"]
        g = two_levels(tmp_path, ground, roof, "walkway", P=SPRING)
        a = make_char("A", {"AGI": 6})
        put(fight, g, a, up(g, 4, 3))
        me = fight.state.view().by_id["A"]
        assert R.jump_chances(me, 2)[0] == 0.8
        r = suggest(fight, a, goal_zone(g, 11, 12))
        assert r["action"]["id"] == "jump" and r["aim"] in (up(g, 6, 3), up(g, 7, 3)), AI.explain(r)

    def test_a_plate_against_a_wall(self, make_char, fight, tmp_path):
        rows = ["#######", "#.....#", "#..P#.#", "#.....#", "#######"]
        legend = {
            "#": WALL,
            ".": {"name": "the floor", "tags": []},
            "P": {"name": "a plate", "tags": [], "effects": [{"when": "enter", "push": {"cells": 2, "dir": "e"}}]},
        }
        path = tmp_path / "wall_plate.json"
        path.write_text(json.dumps({"name": "wall plate", "rows": rows, "legend": legend}), encoding="utf-8")
        g = R.load_map(str(path))
        a = make_char("A", {"AGI": 3})
        put(fight, g, a, (2, 2))
        assert AI.hazard(fight.state.view().by_id["A"], (3, 2), g) == 0


class TestDropping:
    def test_cant_make_the_pillars(self, make_char, fight, tmp_path):
        g = pillars(tmp_path)
        a = make_char("A", {"AGI": 2})
        put(fight, g, a, up(g, 4, 3))
        assert R.jump_reach(fight.state.view().by_id["A"]) == 2
        r = suggest(fight, a, goal_zone(g, 11, 12))
        assert r["action"]["id"] == "jump" and r["aim"] in g["open_cells"], AI.explain(r)
        landing = R.fall_landing(r["aim"], None, (), g)[3]
        assert R.level_of(landing, g) == 0

    def test_can_make_the_pillars(self, make_char, fight, tmp_path):
        g = pillars(tmp_path)
        a = make_char("A", {"AGI": 8})
        put(fight, g, a, up(g, 4, 3))
        r = suggest(fight, a, goal_zone(g, 11, 12))
        assert r["action"]["id"] == "jump" and r["aim"] == up(g, 7, 3), AI.explain(r)

    def test_no_goal_no_drop(self, make_char, fight):
        from fights.engine import paths  # noqa: PLC0415

        g = R.load_map(str(paths.DATA / "maps" / "two_level_loft.json"))
        a, b = make_char("A", side="red"), make_char("B", side="blue")
        use_grid(fight, g)
        fight.place(a, up(g, 3, 2))
        fight.place(b, (6, 2))
        scene = fight.state.view()
        me = scene.by_id["A"]
        listed = AI.moves(me, scene.by_id["B"], R.all_actions(me), ENV, scene.fighters, grid=g)
        assert not [m for m in listed if m.aim is not None and tuple(m.aim) in g["open_cells"]]
