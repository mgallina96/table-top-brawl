"""Maps with levels (map-levels-core): floors in the map file, cells with a level, stairs, falls, same-level rules.

The map is tests/fixtures/data/maps/two_level_loft.json: a 10x6 bar floor (the ground level, a door, the bar, the
stairs at 1,4) under "the mezzanine" (level 1: open air over x 4..7, y 1..3, the stairs' top at 1,4,1); the scenario
tests/fixtures/data/scenarios/loft_brawl.json puts a dog, a bottle, a zone and an objective upstairs. In memory a
level is a band of one tall grid (level z's row y is row y + z * 7 here); files and the command line write [x, y, z].
The dice are scripted (ScriptedRNG).
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
from types import SimpleNamespace

import pytest

from conftest import ScriptedRNG, common, state_of
from fights import fight as F
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.ui import mapview as MV
from tui import settled, start

MAPS = paths.DATA / "maps"
LOFT = MAPS / "two_level_loft.json"
SCENARIO = paths.DATA / "scenarios" / "loft_brawl.json"
STAIRS = (1, 4)  # on the bar floor; its top is 1,4,1


@pytest.fixture(autouse=True)
def ground():
    saved, traps = list(R.POOL), copy.deepcopy(R.TRAPS)
    R.POOL[:] = []
    yield
    R.POOL[:] = saved
    R.TRAPS.clear()
    R.TRAPS.update(traps)


@pytest.fixture
def g():
    return R.load_map(str(LOFT))


def loft_data() -> dict:
    return json.loads(LOFT.read_text(encoding="utf-8"))


def up(g, x, y, z=1):
    """The engine cell of x,y on level z."""
    return R.to_cell([x, y, z], g)


def put(g, *placements):
    chars = [c for c, _ in placements]
    for c, cell in placements:
        R.place(c, cell, chars, g)
    return chars


def write_map(tmp_path, data: dict, name: str = "variant") -> dict:
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def three_levels(tmp_path) -> dict:
    """The loft with a gallery (level 2) over the mezzanine: open air on both above 5..6,2."""
    data = loft_data()
    mezz = data["levels"][0]["rows"]
    data["levels"][0]["rows"] = [*mezz[:4], "#S.......#", mezz[5]]  # a second flight up, at 1,4,1
    data["levels"].append({"name": "the gallery", "rows": [
        "##########",
        "#........#",
        "#....oo..#",
        "#........#",
        "#........#",
        "##########",
    ]})
    return write_map(tmp_path, data, "three_levels")


# =========================================================================== levels in the map file


class TestMapFile:
    def test_a_loft_with_a_mezzanine(self, g):
        assert (g["levels"], g["level_names"], g["w"], g["h"]) == (2, ["the bar floor", "the mezzanine"], 10, 6)
        assert R.tall(g) == 13  # two levels of 6 rows and the separator row
        assert B.lint_map(loft_data()) == ([], [])
        assert g["links"][STAIRS] == (up(g, *STAIRS),) and g["links"][up(g, *STAIRS)] == (STAIRS,)
        assert up(g, 5, 2) in g["open_cells"] and R.blocking(g, up(g, 5, 2)) and not R.opaque(g, up(g, 5, 2))

    def test_a_level_of_the_wrong_size(self):
        data = loft_data()
        data["levels"][0]["rows"] = data["levels"][0]["rows"][:-1]
        assert S.map_error(data) == "levels[0] (the mezzanine): must be 6 rows of 10 cells, like the ground level"
        assert B.lint_map(data)[0] == [S.map_error(data)]

    def test_a_stair_into_a_wall(self):
        data = loft_data()
        rows = data["levels"][0]["rows"]
        data["levels"][0]["rows"] = [*rows[:4], "##.......#", rows[5]]
        assert B.lint_map(data)[0] == ["cell 1,4: a stair (up) under a cell nobody can stand on"]

    def test_open_air_on_the_ground_and_a_stair_on_top(self):
        data = loft_data()
        data["rows"][1] = "#o......b#"
        assert B.lint_map(data)[0] == ["cell 1,1: open air on the ground level (nothing below it)"]
        data = loft_data()
        rows = data["levels"][0]["rows"]
        data["levels"][0]["rows"] = [rows[0], "#S..oooo.#", *rows[2:]]
        assert B.lint_map(data)[0] == ["cell 1,1,1: a stair (up) on the top level"]

    def test_a_level_no_stairs_reach(self):
        data = loft_data()
        data["rows"][4] = "#........#"
        errors, warnings = B.lint_map(data)
        assert errors == [] and "level 1 (the mezzanine): no stairs reach it" in warnings

    def test_a_map_without_levels_is_as_before(self):
        arena = R.default_grid()
        assert (arena["levels"], R.tall(arena), arena["links"], arena["open_cells"]) == (1, 10, {}, frozenset())
        assert not any("open" in e or "up" in e for e in arena["cells"].values())
        assert R.to_cell([4, 6], arena) == (4, 6) and R.from_cell((4, 6), arena) == [4, 6]
        assert R.cells_out({"position": [4, 6]}, arena) == {"position": [4, 6]}

    def test_drawn_one_level_under_the_other(self, g):
        """Until the fight screen shows levels (map-levels-screen): the stacked grid as it is, a blank row between."""
        c = {"name": "A", "current_status": {"position": list(up(g, 2, 2)), "hp": 5, "max_hp": 5, "conditions": {},
                                             "range": {}}}
        lines = MV.map_text(g, [c], tileset="ascii").plain.splitlines()
        assert len(lines) == R.tall(g) and lines[6].strip() == "" and "A " in lines[9]
        assert MV.overview_text(g, [c], cols=10, rows=5)[0].plain

    def test_no_separator_cell_is_ever_offered(self, g, make_char):
        seps = {(x, 6) for x in range(10)}  # the row between the bar floor and the mezzanine
        assert not seps & set(g["cells"])
        assert R.blocking(g, (3, 6)) and R.opaque(g, (3, 6)) and (3, 6) in g["solid"]
        a = make_char("A", speed=30)
        put(g, (a, (2, 2)))
        assert not seps & set(R.reachable(a, [a], g))
        assert not seps & set(R.spots(g, 80))
        assert R.start_cell(g) not in seps and R.level_of(R.start_cell(g), g) == 0
        assert not seps & set(R.path_steps(g, (2, 2)))
        assert not seps & set(F.zone_cells((0, 0, 9, 12), g))
        assert not seps & {c for region in B.map_regions(g) for c in region}
        assert not seps & set(R.features(g)["cell"])
        R.POOL[:] = [{"name": "brick", "tags": []}]
        R.place_pool(g)
        assert tuple(R.POOL[0]["at"]) not in seps


# =========================================================================== positions on a level


class TestPositions:
    def test_conversion(self, g):
        assert R.to_cell([3, 2, 1], g) == (3, 9) and R.from_cell((3, 9), g) == [3, 2, 1]
        assert R.to_cell([3, 2, 0], g) == (3, 2) and R.from_cell((3, 2), g) == [3, 2]
        assert R.zone_to_cells([1, 1, 3, 3, 1], g) == (1, 8, 3, 10) and R.zone_from_cells((1, 8, 3, 10), g) == [
            1, 1, 3, 3, 1]
        with pytest.raises(ValueError, match="no level 2"):
            R.to_cell([3, 2, 2], g)
        assert R.fmt_cell((3, 9), g) == "3,2,1" and R.fmt_cell((3, 2), g) == "3,2"

    def test_placed_upstairs(self, capsys, make_char, tmp_path):
        make_char("A")
        assert R.main(["--map", str(LOFT), "place", str(tmp_path / "a.json"), "3,2,1"]) == 0
        assert json.loads(capsys.readouterr().out)["position"] == [3, 2, 1]
        assert R.main(["status", str(tmp_path / "a.json")]) == 0  # the fight's state names its map
        assert json.loads(capsys.readouterr().out)["A"]["position"] == [3, 2, 1]
        assert state_of(R.CLI_FIGHT, "A")["position"] == [3, 2, 1]

    def test_a_level_the_map_lacks(self, capsys, make_char, tmp_path):
        make_char("A")
        with pytest.raises(SystemExit, match="no level 3"):
            R.main(["--map", str(LOFT), "place", str(tmp_path / "a.json"), "3,2,3"])
        with pytest.raises(SystemExit, match="no level 1"):
            R.main(["place", str(tmp_path / "a.json"), "3,2,1"])  # the arena has one level

    def test_open_air_is_no_place_to_stand(self, g, make_char):
        a = make_char("A")
        assert R.place_problem(a, up(g, 5, 2), [a], g) == "cell 5,2,1 blocks (the open edge)"

    def test_the_outcome_gives_the_level(self, capsys, make_char, tmp_path):
        make_char("A", speed=6)
        a = str(tmp_path / "a.json")
        assert R.main(["--map", str(LOFT), "place", a, "2,2,1"]) == 0
        capsys.readouterr()
        assert R.main(["--map", str(LOFT), "act", a, "wait", "--to", "2,4,1"]) == 0
        ev = json.loads(capsys.readouterr().out)
        mv = ev["moved"]
        assert mv["from"] == [2, 2, 1] and mv["to"] == [2, 4, 1] and all(len(c) == 3 for c in mv["path"])
        assert ev["actor_state"]["position"] == [2, 4, 1]
        assert "moves 2,2,1 -> 2,4,1" in ev["beat"]

    def test_a_ground_level_file(self, tmp_path, make_char):
        """A single-level map writes cells as before: [x, y], no level, the same bytes."""
        a = make_char("A")
        arena = R.default_grid()
        R.open_fight(tmp_path / "plain", arena)
        R.place(a, (4, 6), [a], arena)
        R.POOL[:] = [{"name": "brick", "tags": [], "at": [3, 3]}]
        R.TRAPS["spent"], R.TRAPS["revealed"] = {(2, 2, 0)}, {(2, 2)}
        R.save_all([a], pool=True)
        data = state_of(tmp_path / "plain")
        assert data["status"]["A"]["position"] == [4, 6] and data["ground"][0]["at"] == [3, 3]
        assert data["terrain"] == {"spent": [[2, 2, 0]], "revealed": [[2, 2]]} and "map" not in data
        before = (tmp_path / "plain" / R.STATE).read_bytes()
        R.open_fight(tmp_path / "plain", arena)
        R.save_all([R.load(a["_path"])], pool=True)
        assert (tmp_path / "plain" / R.STATE).read_bytes() == before

    def test_a_ground_level_scenario(self):
        sc = R.load_scenario(paths.DATA / "scenarios" / "dogs_in_the_alley.json")
        assert sc["fighters"][0]["at"] == [29, 4] and sc["slots"][0]["zone"] == [1, 3, 3, 5]

    def test_resumed_on_the_mezzanine(self, g, tmp_path, make_char):
        a = make_char("A")
        folder = tmp_path / "loft"
        R.open_fight(folder, g)
        R.place(a, up(g, 2, 2), [a], g)
        R.spawn_object("brick", at=up(g, 8, 4), grid=g)
        R.TRAPS["revealed"] = {up(g, 3, 3)}
        R.TRAPS["spent"] = {(*up(g, 3, 3), 0)}
        R.save_all([a], pool=True)
        data = state_of(folder)
        assert data["status"]["A"]["position"] == [2, 2, 1] and data["ground"][-1]["at"] == [8, 4, 1]
        assert data["terrain"] == {"spent": [[3, 3, 1, 0]], "revealed": [[3, 3, 1]]}
        assert data["map"] == str(LOFT)
        R.close_fight()
        R.open_fight(folder, g)
        back = R.load(a["_path"])
        assert R.position(back) == up(g, 2, 2) and tuple(R.POOL[-1]["at"]) == up(g, 8, 4)
        assert R.TRAPS["revealed"] == {up(g, 3, 3)} and R.TRAPS["spent"] == {(*up(g, 3, 3), 0)}

    def test_the_dead_keep_their_level(self, g, tmp_path, make_char):
        a, b = make_char("A"), make_char("B")
        folder = tmp_path / "loft"
        R.open_fight(folder, g)
        put(g, (a, up(g, 2, 2)), (b, (2, 2)))
        R.st(a)["hp"] = -R.st(a)["max_hp"]
        R.bury(a, [b])
        R.save_all([a, b])
        assert state_of(folder, "A")["died_at"] == [2, 2, 1]
        R.open_fight(folder, g)
        assert R.st(R.load(a["_path"]))["died_at"] == list(up(g, 2, 2))


# =========================================================================== stairs


class TestStairs:
    def test_up_the_stairs(self, g, make_char):
        a = make_char("A", speed=6)
        put(g, (a, (2, 3)))
        dest = up(g, 4, 4)  # 3 steps from the stair top
        assert dest in R.reachable(a, [a], g)
        way = R.move_path(a, dest, [a], g)
        assert way[:2] == [STAIRS, up(g, *STAIRS)] and way[-1] == dest
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=dest, grid=g)
        assert R.position(a) == dest and ev["moved"]["how"] == "stairs"
        assert ev["moved"]["path"] == [list(c) for c in way]
        assert "A goes up the stairs to the mezzanine" in ev["summary"]

    def test_too_far_for_the_stairs(self, g, make_char):
        a = make_char("A", speed=2)
        put(g, (a, (3, 3)))
        assert up(g, 3, 3) not in R.reachable(a, [a], g)
        assert R.reach_problem(a, up(g, 3, 3), [a], g) == "can't reach 3,3,1: too far"

    def test_no_shortcut_through_the_air(self, g, make_char):
        a = make_char("A", speed=12)
        put(g, (a, up(g, 3, 2)))
        dest = (8, 3)  # under the far side of the open air, on the bar floor
        way = R.move_path(a, dest, [a], g)
        assert up(g, *STAIRS) in way and STAIRS in way and not set(way) & g["open_cells"]
        ev = R.resolve(a, common("wait"), None, None, ScriptedRNG(), [a], to=dest, grid=g)
        assert R.position(a) == dest and "A goes down the stairs to the bar floor" in ev["summary"]
        assert R.steps_to(g, up(g, 3, 2), dest) == len(way)

    def test_walking_never_enters_open_air(self, g, make_char):
        a = make_char("A", speed=10)
        put(g, (a, up(g, 3, 2)))
        assert not set(R.reachable(a, [a], g)) & g["open_cells"]


# =========================================================================== rules stay within a level


class TestSameLevel:
    def test_right_above(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, up(g, 3, 4)), (b, (3, 4)))
        assert R.get_range(a, b) == "apart" and R.dist(a, b) > 1
        assert R.why_not(common("jab"), a, b, set(), None, scene, grid=g) is not None
        assert not R.sees((3, 4), up(g, 3, 4), g) and not R.sees((3, 5), up(g, 3, 0), g)

    def test_no_flanking_from_upstairs(self, g, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        scene = put(g, (a, (3, 3)), (b, (4, 3)), (c, up(g, 5, 4)))  # c above, opposite A in x
        sides = {"A": "red", "C": "red", "B": "blue"}
        assert R.flank_ally(a, b, scene, sides) is None
        assert R.flanker_at((3, 3), (4, 3), a, b, scene, sides=sides) is None

    def test_a_push_along_the_mezzanine_stays_on_it(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, up(g, 1, 4)), (b, up(g, 2, 4)))
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(6, 5), scene, grid=g)
        assert R.position(b) == up(g, 3, 4) and "fell" not in ev


# =========================================================================== falls


def shoved_off(g, make_char, rng, *, b_stats=None, under=None):
    a, b = make_char("A"), make_char("Bo", stats=b_stats)
    placements = [(a, up(g, 2, 2)), (b, up(g, 3, 2))]
    if under is not None:
        placements.append((under, (4, 2)))
    scene = put(g, *placements)
    ev = R.resolve(a, common("shove"), b, None, rng, scene, grid=g)
    return a, b, ev


class TestFalls:
    def test_shoved_off_the_mezzanine(self, g, make_char):
        rng = ScriptedRNG(6, 5, 2, 4)  # the shove's attack and defense, the fall's AGI d10 (2 + 5 < 8), its 1d6
        _, b, ev = shoved_off(g, make_char, rng)
        assert rng.exhausted()
        assert R.position(b) == (4, 2)  # the bar floor, at the same x, y as the open air
        f = ev["fell"]
        assert (f["from"], f["to"], f["levels"], f["damage"], f["prone"]) == ([4, 9], [4, 2], 1, 4, True)
        assert f["check"]["need"] == R.FALL_DC == 8 and not f["check"]["ok"]
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - 4 and R.has(b, "prone") and "prone" in ev["target_conditions"]
        assert "Bo goes over the open edge and crashes down to the bar floor, landing in a heap" in ev["summary"]
        assert not re.search(r"\d", ev["summary"])
        assert "Bo falls 1 level to 4,2 (4 damage" in ev["beat"]

    def test_on_their_feet(self, g, make_char):
        rng = ScriptedRNG(6, 5, 3, 1)  # 3 + AGI 5 = 8: kept their feet; 1 damage
        _, b, ev = shoved_off(g, make_char, rng)
        assert rng.exhausted() and not R.has(b, "prone") and ev["fell"]["damage"] == 1
        assert "landing on their feet" in ev["summary"]

    def test_two_levels_down(self, tmp_path, make_char):
        g3 = three_levels(tmp_path)
        a, b = make_char("A"), make_char("Bo")
        scene = put(g3, (a, R.to_cell([3, 2, 2], g3)), (b, R.to_cell([4, 2, 2], g3)))
        rng = ScriptedRNG(6, 5, 5, 3, 4)  # 5 + 5 = 10 meets 8 + 2; then 2d6
        ev = R.resolve(a, common("shove"), b, None, rng, scene, grid=g3)
        assert rng.exhausted() and R.position(b) == (5, 2)  # through the mezzanine's open air to the bar floor
        f = ev["fell"]
        assert (f["levels"], f["damage"], f["check"]["need"], f["prone"]) == (2, 7, 10, False)
        assert rng.calls[-2:] == [(1, 6), (1, 6)]

    def test_someone_below(self, g, make_char):
        under = make_char("Cy")
        rng = ScriptedRNG(6, 5, 9, 2)
        _, b, ev = shoved_off(g, make_char, rng, under=under)
        assert R.position(under) == (4, 2) and R.cell_dist(R.position(b), (4, 2)) == 1
        assert R.level_of(R.position(b), g) == 0 and ev["fell"]["to"] == list(R.position(b))

    def test_soft_ground_below(self, tmp_path, make_char):
        data = loft_data()
        data["rows"][2] = "#...mm..b#"
        data["legend"]["m"] = {"name": "a pile of sacks", "tags": [], "soft": 2}
        soft = write_map(tmp_path, data, "soft_loft")
        a, b = make_char("A"), make_char("Bo")
        scene = put(soft, (a, R.to_cell([2, 2, 1], soft)), (b, R.to_cell([3, 2, 1], soft)))
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(6, 5, 9, 5), scene, grid=soft)
        assert ev["fell"]["damage"] == 3 and ev["fell"]["cushioned"] == "a pile of sacks"

    def test_a_fall_can_kill(self, g, make_char):
        a, b = make_char("A"), make_char("Bo", current={"hp": -9})
        scene = put(g, (a, up(g, 2, 2)), (b, up(g, 3, 2)))
        R.st(b)["conditions"]["down"] = None
        ev = R.resolve(a, common("shove"), b, None, ScriptedRNG(6, 5, 1, 6, 10), scene, grid=g, sides=None)
        assert ev["fell"]["damage"] == 6 and R.dead(b)

    def test_thrown_over_the_edge(self, g, make_char):
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, up(g, 3, 2)), (b, up(g, 2, 2)))
        R.relate(a, b, "clinch")
        throw = next(x for x in R.common_actions() if R.landing_action(x))
        assert up(g, 4, 2) in R.land_cells(a, b, scene, g)
        rng = ScriptedRNG(10, 1, *([1] * 8))  # the throw hits; every other die the lowest
        ev = R.resolve(a, throw, b, None, rng, scene, grid=g, land=up(g, 4, 2))
        assert ev["landed"] == list(up(g, 4, 2)) and ev["fell"]["to"] == [4, 2] and R.position(b) == (4, 2)

    def test_the_ai_sees_the_ledge(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        edge = put(g, (a, up(g, 2, 2)), (b, up(g, 3, 2)))
        _, parts = value_parts(common("shove"), a, b, edge, g)
        over = [(label, x) for label, x in parts if label.startswith(AI.SHOVED_INTO)]
        assert [label for label, _ in over] == [f"{AI.SHOVED_INTO} the open edge"] and over[0][1] > 0
        along_score, along = value_parts(common("shove"), a, b, put(g, (a, up(g, 1, 4)), (b, up(g, 2, 4))), g)
        assert not [p for p in along if p[0].startswith(AI.SHOVED_INTO)]
        edge_score, _ = value_parts(common("shove"), a, b, put(g, (a, up(g, 2, 2)), (b, up(g, 3, 2))), g)
        assert edge_score > along_score
        assert [c for c, _ in R.shove_cells(a, b, common("shove"), edge, g)] == [up(g, 4, 2)]
        assert MV.push_cells(up(g, 2, 2), b, edge, g, 1) == [up(g, 4, 2)]


def value_parts(a, actor, target, scene, g):
    parts = []
    score = AI.value(a, actor, target, None, scene, why=parts, grid=g)
    return score, parts


# =========================================================================== levels in words


class TestWords:
    def test_where_everyone_is(self, capsys, make_char, tmp_path):
        make_char("A")
        make_char("B")
        a, b = str(tmp_path / "a.json"), str(tmp_path / "b.json")
        assert R.main(["--map", str(LOFT), "place", a, "3,2,1"]) == 0
        assert R.main(["--map", str(LOFT), "place", b, "3,2", "--with", a]) == 0
        capsys.readouterr()
        assert R.main(["--map", str(LOFT), "status", a, b, "--prose"]) == 0
        line = capsys.readouterr().out
        a_says, b_says = line.split("; ")
        assert "on the mezzanine" in a_says and "on the bar floor" in b_says

    def test_places_name_the_level(self, g):
        assert R.place_of(up(g, 8, 4), g)["level"] == "the mezzanine"
        assert R.place_of((2, 3), g)["level"] == "the bar floor"
        assert "level" not in R.place_of((4, 4), R.default_grid())
        assert R.where(R.place_of(up(g, 3, 2), g)).endswith(" on the mezzanine")

    def test_features_per_level(self, g):
        f = R.features(g)
        edge = [i for i in f["instances"] if i["name"] == "the open edge"]
        assert len(edge) == 1 and all(R.level_of(c, g) == 1 for c in edge[0]["cells"])
        walls = [i for i in f["instances"] if i["name"] == "the wall"]
        assert {R.level_of(i["at"], g) for i in walls} == {0, 1}  # each level's walls its own instance


# =========================================================================== scenarios, zones, objectives


class TestScenario:
    def test_loaded_on_its_levels(self, g):
        sc = R.load_scenario(SCENARIO)
        assert sc["fighters"][0]["at"] == list(up(g, 7, 4)) and sc["objects"][0]["at"] == list(up(g, 2, 1))
        assert sc["slots"][1]["zone"] == [1, 8, 3, 10] and sc["slots"][0]["at"] == [2, 3]
        assert sc["objectives"][0]["zone"] == [7, 1, 8, 2, 1]  # read with its level (R.cell_in_zone())
        assert sc["waves"][0]["fighters"][0]["at"] == [8, 3, 1]  # placed when it comes in
        assert B.lint_scenario(json.loads(SCENARIO.read_text(encoding="utf-8")), SCENARIO) == ([], [])

    def test_a_level_beyond_the_map(self, tmp_path):
        data = json.loads(SCENARIO.read_text(encoding="utf-8"))
        data["slots"][0]["at"] = [2, 3, 4]
        data["objectives"][0]["zone"] = [7, 1, 8, 2, 2]
        errors, _ = B.lint_scenario(data, SCENARIO)
        assert "slot 'Red': cell 2,3,4 is off the map (10x6)" in errors
        assert any("zone 7,1,2 to 8,2,2 is outside the map" in e for e in errors)
        path = tmp_path / "bad.json"
        path.write_text(json.dumps({**data, "map": str(LOFT)}), encoding="utf-8")
        with pytest.raises(SystemExit, match="no level 4"):
            R.load_scenario(path)

    def test_set_up_upstairs(self, g, make_char, tmp_path):
        red, blue = make_char("Red"), make_char("Blue")
        R.open_fight(tmp_path / "loft", g)
        sc = R.load_scenario(SCENARIO)
        chars, sides, *_, zones, _, _, _, _ = F.scenario_setup(sc, [red["_path"], blue["_path"]], tmp_path / "loft", g)
        by = {c["name"]: c for c in chars}
        assert R.position(by["Red"]) == (2, 3) and R.level_of(R.position(by["Blue"]), g) == 1
        assert zones["blue"] == (1, 8, 3, 10) and tuple(R.POOL[-1]["at"]) == up(g, 2, 1)
        assert state_of(tmp_path / "loft")["ground"][-1]["at"] == [2, 1, 1]

    def test_objectives_read_the_level(self, g, make_char):
        a = make_char("A")
        put(g, (a, up(g, 8, 2)))
        assert OB.in_rect(R.position(a), [7, 1, 8, 2, 1], g)
        assert not OB.in_rect(R.position(a), [7, 1, 8, 2], g)
        put(g, (a, (7, 2)))  # the same x, y on the bar floor
        assert OB.in_rect(R.position(a), [7, 1, 8, 2], g) and not OB.in_rect(R.position(a), [7, 1, 8, 2, 1], g)

    def test_a_wave_comes_in_on_its_level(self, g, make_char):
        a, dog = make_char("A"), make_char("Dog")
        put(g, (a, up(g, 8, 3)))  # on the wave's cell
        fake = SimpleNamespace(grid=g, chars=[a, dog], entry_cell=lambda c, free: None)
        cell = F.FightApp.wave_cell(fake, {"at": [8, 3, 1]}, dog)
        assert R.level_of(cell, g) == 1 and R.cell_dist(cell, up(g, 8, 3)) == 1
        cell = F.FightApp.wave_cell(fake, {"zone": [1, 1, 2, 2, 1]}, dog)
        assert R.from_cell(cell, g)[2:] == [1] and R.from_cell(cell, g)[0] in (1, 2)

    def test_deploy_zones_keep_their_level(self, g, tmp_path):
        (tmp_path / F.SETTINGS).write_text(json.dumps({"zones": {"blue": [3, 3, 1, 1, 1], "red": [1, 1, 2, 2]}}),
                                           encoding="utf-8")
        saved = F.load_settings(tmp_path)
        assert saved["zones"] == {"blue": (1, 1, 3, 3, 1), "red": (1, 1, 2, 2)}
        assert F.zone_on(saved["zones"]["blue"], g) == (1, 8, 3, 10)
        assert R.zone_from_cells((1, 8, 3, 10), g) == [1, 1, 3, 3, 1]
        assert F.zone_problem("blue", (1, 8, 3, 10), g, []) is None
        assert "outside the map" in F.zone_problem("blue", (1, 4, 3, 8), g, [])  # across the separator


# =========================================================================== the fight screen (drawn as it is)


@pytest.mark.tui_fight
def test_the_fight_screen_plays_on_two_levels(make_char):
    a, b = make_char("A"), make_char("B")
    g = R.load_map(str(LOFT))
    put(g, (a, up(g, 2, 2)), (b, (2, 2)))
    app = F.FightApp([a, b], "", None, map_path=str(LOFT))
    app.rng = ScriptedRNG(5, 1)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await settled(pilot)
            assert R.fight_map() is app.grid and app.grid["levels"] == 2
            assert len(MV.shown_rows(app.grid)) == R.tall(app.grid)
            app.board.refresh_map()
            await settled(pilot)

    asyncio.run(go())
