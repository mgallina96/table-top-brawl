"""Maps with levels (map-levels-core): floors in the map file, cells with a level, stairs, falls, same-level rules.

The map is tests/fixtures/data/maps/two_level_loft.json: a 10x6 bar floor (the ground level, a door, the bar, the
stairs at 1,4) under "the mezzanine" (level 1: open air over x 4..7, y 1..3, the stairs' top at 1,4,1); the scenario
tests/fixtures/data/scenarios/loft_brawl.json puts a dog, a bottle, a zone and an objective upstairs. In memory a
level is a band of one tall grid (level z's row y is row y + z * 7 here); files and the command line write [x, y, z].
The dice are scripted by name (ScriptedDice).
"""

from __future__ import annotations

import asyncio
import copy
import json
import random
import re
from types import SimpleNamespace

import pytest

from conftest import Dice, Ground, ScriptedDice, common, initiative, state_of, trap_dict, use_grid, working, rec, clinch
from fights.engine import fightfiles as FIGHTFILES
from fights.engine import playout as PLAYOUT
from fights.present.fight import logic as PF_LOGIC
from fights.present.fight import setup as PF_SETUP
from fights.present.map import draw as PM_DRAW
from fights import fight as F
from fights.present.fight import screens as FD
from fights.present import scenario as FSC
from fights.present.presenter import KeysPresenter
from fights.engine import ai as AI
from fights.engine import filenames as FN
from fights.engine import expect as X
from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import light as LT
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine import narration as N
from fights.engine import schema as S
from widget_kinds import MapView
from fight_harness import click, HarnessFight, RecordingFight, fight_app, press, settled, start

MAPS = paths.DATA / "maps"
LOFT = MAPS / "two_level_loft.json"
SCENARIO = paths.DATA / "scenarios" / "loft_brawl.json"
STAIRS = (1, 4)  # on the bar floor; its top is 1,4,1


@pytest.fixture(autouse=True)
def ground(fight):
    return Ground(fight)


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
        R.place_scene(c, cell, chars, g)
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
    data["levels"].append(
        {
            "name": "the gallery",
            "rows": ["##########", "#........#", "#....oo..#", "#........#", "#........#", "##########"],
        }
    )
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

    def test_drawn_one_level_at_a_time(self, g):
        """A window shows one level (map-levels-screen); without a window the levels are drawn one under the other."""
        c = R.Fighter.stub(
            {"_id": "A", "name": "A"},
            {"position": list(up(g, 2, 2)), "hp": 5, "max_hp": 5, "conditions": {}, "range": {}},
        )
        win = PM_DRAW.Viewport.whole(g)
        ground = PM_DRAW.map_text(g, [c], tileset="ascii", window=win).plain.splitlines()
        assert len(ground) == g["h"] and "A " not in "".join(ground)
        win.show_level(1)
        mezz = PM_DRAW.map_text(g, [c], tileset="ascii", window=win).plain.splitlines()
        assert len(mezz) == g["h"] and mezz[2][4:6] == "A "
        lines = PM_DRAW.map_text(g, [c], tileset="ascii").plain.splitlines()
        assert len(lines) == R.tall(g) and lines[6].strip() == "" and "A " in lines[9]

    def test_a_stair_shows_on_its_landing(self, g):
        """The stair (`up`, the ground's 1,4) is drawn on its landing too (the mezzanine's 1,4, a plain floor cell)."""
        win = PM_DRAW.Viewport.whole(g)
        ground = PM_DRAW.map_text(g, [], tileset="ascii", window=win).plain.splitlines()
        win.show_level(1)
        mezz = PM_DRAW.map_text(g, [], tileset="ascii", window=win).plain.splitlines()
        assert ground[4][2] == "S" and mezz[4][2] == "S" and mezz[4][4] == ground[4][4] != "S"  # only the landing
        assert PM_DRAW.stair_below(up(g, 1, 4), g, PM_DRAW.map_layout(g)[0]) == (1, 4)
        assert PM_DRAW.stair_below(up(g, 2, 4), g, PM_DRAW.map_layout(g)[0]) is None

    def test_no_separator_cell_is_ever_offered(self, g, make_char, fight):
        seps = {(x, 6) for x in range(10)}  # the row between the bar floor and the mezzanine
        assert not seps & set(g["cells"])
        assert R.blocking(g, (3, 6)) and R.opaque(g, (3, 6)) and (3, 6) in g["solid"]
        a = make_char("A", speed=30)
        put(g, (a, (2, 2)))
        assert not seps & set(R.reachable(a, [a], g))
        assert not seps & set(R.spots(g, 80))
        assert R.start_cell(g) not in seps and R.level_of(R.start_cell(g), g) == 0
        assert not seps & set(R.path_steps(g, (2, 2)))
        assert not seps & set(PLAYOUT.zone_cells((0, 0, 9, 12), g))
        assert not seps & {c for region in B.map_regions(g) for c in region}
        assert not seps & set(R.features(g)["cell"])
        ground = [{"name": "brick", "tags": []}]
        R.place_pool(ground, g)
        assert tuple(ground[0]["at"]) not in seps


# =========================================================================== positions on a level


class TestPositions:
    def test_conversion(self, g):
        assert R.to_cell([3, 2, 1], g) == (3, 9) and R.from_cell((3, 9), g) == [3, 2, 1]
        assert R.to_cell([3, 2, 0], g) == (3, 2) and R.from_cell((3, 2), g) == [3, 2]
        assert R.zone_to_cells([1, 1, 3, 3, 1], g) == (1, 8, 3, 10) and R.zone_from_cells((1, 8, 3, 10), g) == [
            1,
            1,
            3,
            3,
            1,
        ]
        with pytest.raises(ValueError, match="no level 2"):
            R.to_cell([3, 2, 2], g)
        assert R.fmt_cell((3, 9), g) == "3,2,1" and R.fmt_cell((3, 2), g) == "3,2"

    def test_placed_upstairs(self, capsys, make_char, tmp_path):
        make_char("A")
        assert R.main(["--map", str(LOFT), "place", str(tmp_path / "A.json"), "3,2,1"]) == 0
        assert json.loads(capsys.readouterr().out)["position"] == [3, 2, 1]
        assert R.main(["status", str(tmp_path / "A.json")]) == 0  # the fight's state names its map
        assert json.loads(capsys.readouterr().out)["A"]["position"] == [3, 2, 1]
        assert state_of(R.CLI_FIGHT, "A")["position"] == [3, 2, 1]

    def test_a_level_the_map_lacks(self, capsys, make_char, tmp_path):
        make_char("A")
        with pytest.raises(SystemExit, match="no level 3"):
            R.main(["--map", str(LOFT), "place", str(tmp_path / "A.json"), "3,2,3"])
        with pytest.raises(SystemExit, match="no level 1"):
            R.main(["place", str(tmp_path / "A.json"), "3,2,1"])  # the arena has one level

    def test_open_air_is_no_place_to_stand(self, g, make_char):
        a = make_char("A")
        assert R.place_problem(a, up(g, 5, 2), [a], g) == "cell 5,2,1 blocks (the open edge)"

    def test_the_outcome_gives_the_level(self, capsys, make_char, tmp_path):
        make_char("A", speed=6)
        a = str(tmp_path / "A.json")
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
        path = make_char("A")["_path"]
        arena = R.default_grid()
        session = R.open_fight(tmp_path / "plain", arena)
        a = session.join(R.load(path))
        session.place(a, (4, 6))
        session.set_ground([{"name": "brick", "tags": [], "at": [3, 3]}])
        session.state = session.state.replace(traps=R.Traps(frozenset({(2, 2, 0)}), frozenset({(2, 2)})))
        session.save()
        data = state_of(tmp_path / "plain")
        assert data["fighters"]["A"]["position"] == [4, 6] and data["ground"][0]["at"] == [3, 3]
        assert data["terrain"] == {"spent": [[2, 2, 0]], "revealed": [[2, 2]]} and "map" not in data
        before = (tmp_path / "plain" / R.STATE).read_bytes()
        R.open_fight(tmp_path / "plain", arena).save()
        assert (tmp_path / "plain" / R.STATE).read_bytes() == before

    def test_a_ground_level_scenario(self):
        sc = R.load_scenario(paths.DATA / "scenarios" / "dogs_in_the_alley.json")
        assert sc["fighters"][0]["at"] == [29, 4] and sc["slots"][0]["zone"] == [1, 3, 3, 5]

    def test_resumed_on_the_mezzanine(self, g, tmp_path, make_char):
        path = make_char("A")["_path"]
        folder = tmp_path / "loft"
        session = R.open_fight(folder, g)
        a = session.join(R.load(path))
        session.place(a, up(g, 2, 2))
        session.spawn_object("brick", at=up(g, 8, 4))
        session.state = session.state.replace(traps=R.Traps(frozenset({(*up(g, 3, 3), 0)}), frozenset({up(g, 3, 3)})))
        session.save()
        data = state_of(folder)
        assert data["fighters"]["A"]["position"] == [2, 2, 1] and data["ground"][-1]["at"] == [8, 4, 1]
        assert data["terrain"] == {"spent": [[3, 3, 1, 0]], "revealed": [[3, 3, 1]]}
        assert data["map"] == "$DATA/maps/two_level_loft.json"  # portable (save-repo), located on read
        assert FN.located(data["map"], folder) == str(LOFT)
        back = R.open_fight(folder)  # the file names its map: the cells are read on it
        assert R.position(back.join(R.load(path))) == up(g, 2, 2)
        assert tuple(back.state.ground[-1]["at"]) == up(g, 8, 4)
        assert back.state.traps == R.Traps(frozenset({(*up(g, 3, 3), 0)}), frozenset({up(g, 3, 3)}))

    def test_the_dead_keep_their_level(self, g, tmp_path, make_char):
        paths_ = [make_char("A")["_path"], make_char("B")["_path"]]
        folder = tmp_path / "loft"
        session = R.open_fight(folder, g)
        a, b = (session.join(R.load(p)) for p in paths_)
        session.place(a, up(g, 2, 2))
        session.place(b, (2, 2))
        session.edit(a)["hp"] = -R.st(a)["max_hp"]
        with working(session) as scene:
            R.bury(scene.by_id["A"], [scene.by_id["B"]])
        session.save()
        assert state_of(folder, "A")["died_at"] == [2, 2, 1]
        back = R.open_fight(folder, g)
        assert R.st(back.join(R.load(paths_[0])))["died_at"] == list(up(g, 2, 2))


# =========================================================================== stairs


class TestStairs:
    def test_up_the_stairs(self, g, make_char):
        a = make_char("A", speed=6)
        put(g, (a, (2, 3)))
        dest = up(g, 4, 4)  # 3 steps from the stair top
        assert dest in R.reachable(a, [a], g)
        way = R.move_path(a, dest, [a], g)
        assert way[:2] == [STAIRS, up(g, *STAIRS)] and way[-1] == dest
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=dest), ScriptedDice()))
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
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("wait"), others=[a], to=dest), ScriptedDice()))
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
        assert R.band_between(a, b) == "apart" and R.dist(a, b) > 1
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=scene, env=set()))
            is not None
        )
        # sight across levels goes through open air only: the mezzanine's solid floor hides what is right below it
        assert not R.sees((3, 4), up(g, 3, 4), g) and not R.sees((3, 5), up(g, 3, 0), g)
        assert R.sees(up(g, 3, 2), (6, 2), g)  # down through the open edge

    def test_a_lamp_by_the_floors_edge(self, tmp_path):
        data = loft_data()
        data["dark"] = True
        data["rows"][4] = "#S....L..#"  # a lamp on the bar floor, under the open air's far side
        data["legend"]["L"] = {"name": "a lamp", "tags": [], "blocks": True, "opaque": False, "light": 4}
        lit = write_map(tmp_path, data, "lamp_loft")
        lamp = (6, 4)
        assert any(R.sees(lamp, c, lit) for c in lit["cells"] if R.level_of(c, lit) == 1)  # it could see up there
        assert R.lit_cells(lit) and all(R.level_of(c, lit) == 0 for c in R.lit_cells(lit))
        assert all(R.level_of(c, lit) == 0 for c in PM_DRAW.light_map(lit))
        # "Another level" (web-dynamic-lighting): B right above the lamp gets nothing from it, and is in the dark
        above = up(lit, *lamp)
        assert above in lit["cells"] and above not in LT.light_levels(lit)
        assert R.dark_at(above, lit) == R.DARK_DEFENSE

    def test_the_map_in_words_keeps_to_a_level(self, g):
        edge = next(i for i in R.features(g)["instances"] if i["name"] == "the open edge")
        assert any(R.sees((6, 2), c, g) for c in edge["cells"])  # seen from the bar floor ...
        assert not R.inst_seen(edge, (6, 2), g)  # ... but not a place down there
        assert R.place_of((6, 2), g)["name"] != "the open edge"

    def test_no_flanking_from_upstairs(self, g, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        scene = put(g, (a, (3, 3)), (b, (4, 3)), (c, up(g, 5, 4)))  # c above, opposite A in x
        sides = {"A": "red", "C": "red", "B": "blue"}
        assert R.flank_ally(a, b, scene, sides) is None
        assert R.flanker_at((3, 3), (4, 3), a, b, scene, sides=sides) is None

    def test_a_push_along_the_mezzanine_stays_on_it(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, up(g, 1, 4)), (b, up(g, 2, 4)))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert R.position(b) == up(g, 3, 4) and "fell" not in ev


# =========================================================================== fights on the stairs


def on_the_stairs(g, make_char, **kw):
    """A on the landing of the loft's one-wide stair, B on the stair below it."""
    a, b = make_char("A", **kw), make_char("B")
    return a, b, put(g, (a, up(g, *STAIRS)), (b, STAIRS))


class TestStairFights:
    def test_a_fight_on_the_stairs(self, g, make_char):
        a, b, scene = on_the_stairs(g, make_char)
        assert R.link_adjacent(up(g, *STAIRS), STAIRS, g) and R.link_adjacent(STAIRS, up(g, *STAIRS), g)
        assert not R.link_adjacent(up(g, 2, 4), (2, 4), g)  # right above, but no stair
        use_grid(a.session, g)
        assert R.band_between(a, b) == "striking" and R.dist(a, b, g) == 1
        assert R.sees(up(g, *STAIRS), STAIRS, g) and R.sees(STAIRS, up(g, *STAIRS), g)
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=scene, env=set()))
            is None
        )
        use_grid(b.session, g)
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=common("jab"), target=a, others=scene, env=set()))
            is None
        )
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5}, otherwise=1),
            )
        )
        assert "high_ground" not in ev and not [p for p in ev["attack_parts"] if p[0].startswith("from ")]
        assert "against B on the stairs" in ev["summary"] and not re.search(r"\d", ev["summary"])

    def test_the_range_follows_a_move_onto_the_stair(self, g, make_char):
        a, b = make_char("A", speed=4), make_char("B")
        scene = put(g, (a, up(g, *STAIRS)), (b, (2, 3)))
        assert R.band_between(a, b) == "apart"
        use_grid(b.session, g)
        b.session.resolve(R.Command(actor=b, action=common("wait"), others=scene, to=STAIRS), ScriptedDice())
        assert R.band_between(a, b) == "striking"

    def test_a_clinch_on_the_stairs(self, g, make_char):
        a, b, scene = on_the_stairs(g, make_char)
        use_grid(a.session, g)
        a.session.resolve(
            R.Command(actor=a, action=common("grab"), target=b, others=scene),
            ScriptedDice({"attack": 10, "defense": 1}, otherwise=1),
        )
        assert R.band_between(a, b) == "clinch"
        a.session.cleanup()
        assert R.band_between(a, b) == "clinch"  # still on the two ends of the stair: the clinch holds

    def test_no_flanking_or_zone_of_control_across(self, g, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        scene = put(g, (a, up(g, *STAIRS)), (b, STAIRS), (c, (1, 3)))  # C beside B, on the bar floor
        sides = {"A": "red", "C": "red", "B": "blue"}
        assert R.flank_ally(a, b, scene, sides) is None
        assert R.enemies_adjacent(a, scene, sides) == [] and R.enemies_adjacent(b, scene, sides) == [c]

    def test_braced_on_the_stair(self, g, make_char):
        a, b, scene = on_the_stairs(g, make_char)
        assert R.push_way(up(g, *STAIRS), b, 1, scene, g).cells == []
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["result"] in ("hit", "crit") and R.position(b) == STAIRS and "fell" not in ev
        assert R.has(b, "off_balance") and "pushed_to" not in ev

    def test_no_drag_or_throw_across(self, g, make_char):
        a, b, scene = on_the_stairs(g, make_char)
        use_grid(a.session, g)
        clinch(a, b)
        assert R.drag_paths(a, b, scene, g, 2) == {} and R.land_cells(a, b, scene, g) == []
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("drag"), target=b, others=scene, env=set()))
            is None
        )
        use_grid(a.session, g)
        a.session.resolve(
            R.Command(actor=a, action=common("drag"), target=b, others=scene),
            ScriptedDice({"attack": 10, "defense": 1}, otherwise=1),
        )
        assert (R.position(a), R.position(b)) == (up(g, *STAIRS), STAIRS)
        throw = next(x for x in R.common_actions() if Q.landing(x))
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=throw, target=b, others=scene),
                ScriptedDice({"attack": 10, "defense": 1}, otherwise=1),
            )
        )
        assert R.position(b) == STAIRS and R.has(b, "prone") and "landed" not in ev

    def test_no_deadlock(self, g, make_char):
        a = make_char("A", stats={"STR": 7, "AGI": 6})
        b = make_char("B", stats={"STR": 7, "AGI": 6})
        scene = put(g, (a, up(g, *STAIRS)), (b, STAIRS))
        rng = Dice(3)
        hits = 0
        for _ in range(40):
            for actor in (a, b):
                if not R.can_act(actor):
                    continue
                best = AI.suggest(actor, scene, set(), deep=False, grid=g)[0]
                use_grid(actor.session, g)
                ev = rec(
                    actor.session.resolve(
                        R.Command(
                            actor=actor,
                            action=best["action"],
                            target=best["target"],
                            object=best["object"],
                            others=scene,
                            compel_target=best["compel_target"],
                            to=best.get("to"),
                            then=best.get("then"),
                            away=best.get("away"),
                            land=best.get("land"),
                        ),
                        rng,
                    )
                )
                R.cleanup_scene(scene)
                hits += ev.get("result") in ("hit", "crit") and best["target"] is not None
            if not (R.can_act(a) and R.can_act(b)):
                break
        assert hits and not (R.can_act(a) and R.can_act(b))  # they fought it out


# =========================================================================== falls


def shoved_off(g, make_char, rng, *, b_stats=None, under=None):
    a, b = make_char("A"), make_char("Bo", stats=b_stats)
    placements = [(a, up(g, 2, 2)), (b, up(g, 3, 2))]
    if under is not None:
        placements.append((under, (4, 2)))
    scene = put(g, *placements)
    use_grid(a.session, g)
    ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
    return a, b, ev


class TestFalls:
    def test_shoved_off_the_mezzanine(self, g, make_char):
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "fall_check": 2, "fall_damage": 4}
        )  # the shove's attack and defense, the fall's AGI d10 (2 + 5 < 8), its 1d6
        _, b, ev = shoved_off(g, make_char, rng)
        assert R.position(b) == (4, 2)  # the bar floor, at the same x, y as the open air
        f = ev["fell"]
        assert (f["from"], f["to"], f["levels"], f["damage"], f["prone"]) == ([4, 9], [4, 2], 1, 4, True)
        assert f["check"]["need"] == R.FALL_DC == 8 and not f["check"]["ok"]
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - 4 and R.has(b, "prone") and "prone" in ev["target_conditions"]
        assert "Bo goes over the open edge and crashes down to the bar floor, landing in a heap" in ev["summary"]
        assert not re.search(r"\d", ev["summary"])
        assert "Bo falls 1 level to 4,2 (4 damage" in ev["beat"]

    def test_on_their_feet(self, g, make_char):
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "fall_check": 3, "fall_damage": 1}
        )  # 3 + AGI 5 = 8: kept their feet; 1 damage
        _, b, ev = shoved_off(g, make_char, rng)
        assert not R.has(b, "prone") and ev["fell"]["damage"] == 1
        assert "landing on their feet" in ev["summary"]

    def test_two_levels_down(self, tmp_path, make_char):
        g3 = three_levels(tmp_path)
        a, b = make_char("A"), make_char("Bo")
        scene = put(g3, (a, R.to_cell([3, 2, 2], g3)), (b, R.to_cell([4, 2, 2], g3)))
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "fall_check": 5, "fall_damage": 7}
        )  # 5 + 5 = 10 meets 8 + 2; then 2d6
        use_grid(a.session, g3)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
        assert R.position(b) == (5, 2)  # through the mezzanine's open air to the bar floor
        f = ev["fell"]
        assert (f["levels"], f["damage"], f["check"]["need"], f["prone"]) == (2, 7, 10, False)
        assert rng.asked[-1][:3] == ("fall_damage", "Bo", "2d6")  # one roll of 2d6

    def test_someone_below(self, g, make_char):
        under = make_char("Cy")
        rng = ScriptedDice({"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 2})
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
        use_grid(a.session, soft)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 5}),
            )
        )
        assert ev["fell"]["damage"] == 3 and ev["fell"]["cushioned"] == "a pile of sacks"

    def test_a_fall_can_kill(self, g, make_char):
        a, b = make_char("A"), make_char("Bo", current={"hp": -9})
        scene = put(g, (a, up(g, 2, 2)), (b, up(g, 3, 2)))
        R.st(b)["conditions"]["down"] = None
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5, "fall_check": 1, "fall_damage": 6}),
            )
        )
        assert ev["fell"]["damage"] == 6 and R.dead(b)

    def test_thrown_over_the_edge(self, g, make_char):
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, up(g, 3, 2)), (b, up(g, 2, 2)))
        clinch(a, b)
        throw = next(x for x in R.common_actions() if Q.landing(x))
        assert up(g, 4, 2) in R.land_cells(a, b, scene, g)
        rng = ScriptedDice({"attack": 10, "defense": 1}, otherwise=1)  # the throw hits; every other die the lowest
        use_grid(a.session, g)
        ev = rec(a.session.resolve(R.Command(actor=a, action=throw, target=b, others=scene, land=up(g, 4, 2)), rng))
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
        assert PM_DRAW.push_cells(up(g, 2, 2), b, edge, g, 1) == [up(g, 4, 2)]


class TestFallLandings:
    def test_onto_the_counter(self, tmp_path, make_char):
        data = loft_data()
        data["rows"][2] = "#...c...b#"  # a counter under the open air at 4,2
        data["legend"]["c"] = {
            "name": "the counter",
            "tags": [],
            "blocks": True,
            "cost": 3,
            "opaque": False,
            "effects": [{"when": "shoved", "damage": "1d4", "text": "crashes across the counter"}],
        }
        bar = write_map(tmp_path, data, "counter_loft")
        a, b = make_char("A"), make_char("Bo")
        scene = put(bar, (a, R.to_cell([2, 2, 1], bar)), (b, R.to_cell([3, 2, 1], bar)))
        rng = ScriptedDice(
            {"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 2, "cell_damage": 3}
        )  # the shove, the fall's AGI (kept their feet) and 1d6, the counter's 1d4
        use_grid(a.session, bar)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
        f = ev["fell"]
        assert (f["onto"], f["levels"], f["damage"], f["to"]) == ("the counter", 1, 2, [3, 1])
        assert R.position(b) == (3, 1)  # beside the counter, on the edge's side
        assert R.st(b)["hp"] == R.st(b)["max_hp"] - 2 - 3
        assert "Bo crashes across the counter" in ev["summary"] and "onto the counter" in ev["summary"]
        assert not re.search(r"\d", ev["summary"])

    def test_the_ai_counts_the_counter(self, tmp_path, make_char):
        data = loft_data()
        plain = write_map(tmp_path, data, "plain_loft")
        data["rows"][2] = "#...c...b#"
        data["legend"]["c"] = {
            "name": "the counter",
            "tags": [],
            "blocks": True,
            "opaque": False,
            "effects": [{"when": "shoved", "damage": "1d4", "text": "crashes across the counter"}],
        }
        bar = write_map(tmp_path, data, "counter_loft")
        b = make_char("Bo")

        def cost(grid):
            return sum(AI.trouble_of(e, b) for e in X.fall_events(b, R.to_cell([4, 2, 1], grid), grid))

        assert cost(bar) > cost(plain)

    def test_not_into_the_next_room(self, tmp_path, make_char):
        data = loft_data()
        data["rows"] = ["##########", "#........#", "##########", "##########", "#S.......D", "##########"]
        rooms = write_map(tmp_path, data, "two_rooms")
        a, b, c, d, e = (make_char(n) for n in ("A", "Bo", "Cy", "Di", "Ed"))
        scene = put(
            rooms,
            (a, R.to_cell([2, 3, 1], rooms)),
            (b, R.to_cell([3, 3, 1], rooms)),
            (c, (3, 4)),
            (d, (4, 4)),
            (e, (5, 4)),
        )  # beside the wall under the edge: taken
        use_grid(a.session, rooms)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 2}),
            )
        )
        assert ev["fell"]["onto"] == "the wall"
        assert R.position(b) == (2, 4)  # the room below, two steps from the wall: never the room beyond it (2,1)
        assert R.cell_dist((2, 1), (4, 3)) == R.cell_dist((2, 4), (4, 3))

    def test_stopped_on_the_middle_level(self, tmp_path, make_char):
        data = loft_data()
        data["levels"][0]["rows"] = ["##########", "#...oo...#", "#...ot...#", "#...oo...#", "#S.......#", "##########"]
        data["legend"]["t"] = {"name": "a table", "tags": [], "blocks": True, "cost": 2, "opaque": False}
        data["levels"].append(
            {
                "name": "the gallery",
                "rows": ["##########", "#........#", "#....oo..#", "#........#", "#........#", "##########"],
            }
        )
        g3 = write_map(tmp_path, data, "table_gallery")
        a, b = make_char("A"), make_char("Bo")
        scene = put(g3, (a, R.to_cell([3, 2, 2], g3)), (b, R.to_cell([4, 2, 2], g3)))
        rng = ScriptedDice({"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 2})
        use_grid(a.session, g3)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("shove"), target=b, others=scene), rng))
        f = ev["fell"]
        assert (f["levels"], f["check"]["need"], f["onto"], f["level"]) == (1, R.FALL_DC, "a table", "the mezzanine")
        assert R.level_of(R.position(b), g3) == 1 and R.cell_dist(R.position(b), R.to_cell([5, 2, 1], g3)) == 1

    def test_lint(self):
        data = loft_data()
        data["rows"][2] = "#...#...b#"  # a wall under the open air at 4,2,1
        assert "cell 4,2,1: open air above the wall, which nobody can stand on" in B.lint_map(data)[1]
        assert B.lint_map(loft_data()) == ([], [])

    def test_no_lint_over_a_table(self):
        data = loft_data()
        data["legend"]["t"] = {"name": "a table", "tags": [], "blocks": True, "cost": 2}
        data["rows"][2] = "#...t...b#"  # a table (crossable) under the open air at 4,2,1: a fall onto it, on purpose
        assert not [w for w in B.lint_map(data)[1] if "open air above" in w]


# =========================================================================== sight, range, high ground, cover


BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}
SLING = {"name": "sling", "tags": ["ranged"], "damage": "1d6"}


def throw_of(c):
    return next(x for x in R.all_actions(c) if x["id"] == "throw_object")


def railing_loft(tmp_path) -> dict:
    data = loft_data()
    mezz = data["levels"][0]["rows"]
    mezz[1] = "#..roooo.#"  # a railing on the mezzanine at 3,1,1, by the open edge
    data["legend"]["r"] = {"name": "the railing", "tags": [], "blocks": True, "opaque": False, "cover": 1}
    return write_map(tmp_path, data, "railing_loft")


class TestSightAcross:
    def test_a_bottle_down_from_the_mezzanine(self, g, make_char):
        a, b = make_char("A", current={"holding": dict(BOTTLE)}), make_char("B")
        scene = put(g, (a, up(g, 3, 2)), (b, (6, 2)))
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=throw_of(a), target=b, others=scene, env=set()))
            is None
        )
        assert R.shot_dist(up(g, 3, 2), (6, 2), g) == 4 and R.cell_dist(up(g, 3, 2), (6, 2)) == 7
        line = R.flight_line(up(g, 3, 2), (6, 2), g)
        assert line and {R.level_of(c, g) for c in line} == {0, 1}  # it flies down through the open air

    def test_under_the_balcony(self, g, make_char):
        a, b = make_char("A", current={"holding": dict(BOTTLE)}), make_char("B")
        scene = put(g, (a, up(g, 3, 2)), (b, (2, 1)))
        assert not R.sees(up(g, 3, 2), (2, 1), g)
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=throw_of(a), target=b, others=scene, env=set()))
            == "can't see B"
        )

    def test_too_far(self, g, make_char):
        a, b = make_char("A", current={"holding": dict(BOTTLE)}), make_char("B")
        scene = put(g, (a, up(g, 1, 1)), (b, (7, 1)))
        assert R.sees(up(g, 1, 1), (7, 1), g) and R.shot_dist(up(g, 1, 1), (7, 1), g) == 7
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=throw_of(a), target=b, others=scene, env=set()))
            == "too far to throw"
        )

    def test_one_level_is_cell_dist(self, g):
        assert R.shot_dist((2, 2), (6, 4), g) == R.cell_dist((2, 2), (6, 4)) == 4
        assert R.shot_dist((2, 2), (6, 4), R.default_grid()) == 4


def thrown(g, make_char, a_at, b_at, rng=None):
    a, b = make_char("A", current={"holding": dict(BOTTLE)}), make_char("B")
    scene = put(g, (a, a_at), (b, b_at))
    use_grid(a.session, g)
    return rec(
        a.session.resolve(
            R.Command(actor=a, action=throw_of(a), target=b, others=scene), rng or ScriptedDice({}, otherwise=5)
        )
    )


class TestHighGround:
    def test_throwing_down(self, g, make_char):
        ev = thrown(g, make_char, up(g, 3, 2), (6, 2))
        assert ["from above", 1] in ev["attack_parts"] and ev["high_ground"] == "above"
        assert "A: throw held object with the beer bottle down from the mezzanine at B" in ev["summary"]
        assert not re.search(r"\d", ev["summary"]) and "A from above" in ev["beat"]

    def test_throwing_up(self, g, make_char):
        ev = thrown(g, make_char, (6, 2), up(g, 3, 2))
        assert ["from below", -1] in ev["attack_parts"] and ev["high_ground"] == "below"
        assert "up at B on the mezzanine" in ev["summary"]

    def test_same_level(self, g, make_char):
        ev = thrown(g, make_char, (2, 2), (6, 2))
        assert not [p for p in ev["attack_parts"] if p[0].startswith("from ")] and "high_ground" not in ev

    def test_balance_mirrors_it(self, g, make_char):
        a, b = make_char("A", current={"holding": dict(BOTTLE)}), make_char("B")
        put(g, (a, up(g, 3, 2)), (b, (6, 2)))
        sc = {"actor": a, "defender": b}
        assert B.roll_bonuses(throw_of(a), {**sc, "grid": g})[0] == B.roll_bonuses(throw_of(a), sc)[0] + 1


class TestCoverAcross:
    def test_behind_the_railing(self, tmp_path, make_char):
        rl = railing_loft(tmp_path)
        ev = thrown(rl, make_char, (7, 1), R.to_cell([2, 1, 1], rl))
        assert ["behind the railing", 1] in ev["defense_parts"] and ["from below", -1] in ev["attack_parts"]
        assert ev["cover"]["cell"] == list(R.to_cell([3, 1, 1], rl))

    def test_not_next_to_the_attacker(self, tmp_path):
        rl = railing_loft(tmp_path)
        assert R.cover_at((7, 1), R.to_cell([2, 1, 1], rl), rl)[0] == 1
        assert R.cover_at(R.to_cell([2, 1, 1], rl), (7, 1), rl) == (0, None)  # the railing is by the thrower


class TestAIAcross:
    def test_up_to_the_mezzanine(self, g, make_char, monkeypatch):
        a = make_char("A", speed=6, current={"holding": dict(BOTTLE)})
        z = make_char("Z")
        scene = put(g, (a, (2, 4)), (z, (6, 1)))
        assert R.sees(up(g, 3, 1), (6, 1), g)
        ranked = AI.suggest(a, scene, set(), deep=False, grid=g)
        ups = [
            r
            for r in ranked
            if r["action"]["id"] == "throw_object" and r["to"] is not None and R.level_of(r["to"], g) == 1
        ]
        assert ups and all(r["target"] is z for r in ups)
        with AI.placed(a, tuple(ups[0]["to"])):
            above = AI.hit_chance(throw_of(a), a, z, scene, g)
            monkeypatch.setattr(R, "high_ground_mod", lambda *x: 0)
            assert above > AI.hit_chance(throw_of(a), a, z, scene, g)  # "from above": +1 to hit, in the odds
            monkeypatch.undo()
            assert R.high_ground(throw_of(a), a, z, g) == "above"

    def test_exposed_from_above(self, g, make_char):
        s = make_char("S", speed=1, current={"holding": dict(SLING)})
        put(g, (s, up(g, 3, 2)))
        foes, threats = [s], {id(s): AI.threat(s)}
        seen, hidden = (6, 2), (2, 1)  # both on the bar floor; only the first in sight through the open air
        assert R.sees(up(g, 3, 2), seen, g) and not R.sees(up(g, 3, 2), hidden, g)
        assert AI.exposure(seen, foes, threats, grid=g) > AI.exposure(hidden, foes, threats, grid=g)
        cells = AI.threat_cells(make_char("Me"), [s], g)
        assert seen in cells and hidden not in cells

    def test_the_horizon_counts_levels(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        put(g, (a, up(g, 3, 2)), (b, (6, 2)))
        near, beyond, _ = AI._split_by_horizon(a, [a, b], up(g, 3, 2), 4, None, grid=g)
        assert near == [b] and not beyond


def perch_loft(tmp_path) -> dict:
    """A 16x10 hall: the stairs at 5,4 (their top 5,4,1); the mezzanine's open air over x 9..14, y 4..8.

    From 5,8 the stairs are four steps north and the enemy at 13,8 eight steps east, under the open air: the
    mezzanine's edge (x 8, y 3..8) sees them within throw range.
    """
    wall, room = "#" * 16, "#" + "." * 14 + "#"
    ground = [wall, room, room, room, "#....S" + "." * 9 + "#", room, room, room, room, wall]
    mezz = [wall, room, room, room, *["#" + "." * 8 + "o" * 6 + "#"] * 5, wall]
    data = {
        "name": "Perch Loft",
        "rows": ground,
        "levels": [{"name": "the mezzanine", "rows": mezz}],
        "legend": {
            "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
            ".": {"name": "the floor", "tags": []},
            "S": {"name": "the stairs", "tags": [], "up": True},
            "o": {"name": "the open edge", "tags": [], "open": True},
        },
    }
    assert B.lint_map(data)[0] == []
    return write_map(tmp_path, data, "perch_loft")


START, FOE = (5, 8), (13, 8)  # on perch_loft's ground level


def perch_parts(r) -> list:
    return [label for label, _ in r["parts"] if "to throw at" in label]


class TestPerches:
    def scene(self, pg, make_char, *, holding=None, foe=FOE):
        a = make_char("A", speed=1, current={"holding": dict(holding)} if holding else None)
        z = make_char("Z")
        return a, z, put(pg, (a, START), (z, foe))

    def test_perches_see_the_enemy_from_above(self, tmp_path):
        pg = perch_loft(tmp_path)
        perches = AI.perches(pg, FOE)
        assert perches and all(R.level_of(p, pg) == 1 and not R.blocking(pg, p) for p in perches)
        assert all(R.sees(p, FOE, pg) and R.shot_dist(p, FOE, pg) <= R.THROW_RANGE for p in perches)
        assert R.to_cell([8, 8, 1], pg) in perches and R.to_cell([5, 4, 1], pg) not in perches
        assert AI.perches(pg, FOE) is perches  # cached per map and enemy cell
        assert AI.perches(R.default_grid(), (3, 3)) == []  # no levels, no perches

    def test_up_to_throw(self, tmp_path, make_char):
        pg = perch_loft(tmp_path)
        a, z, scene = self.scene(pg, make_char, holding=BOTTLE)
        landing = R.to_cell([5, 4, 1], pg)
        assert R.steps_to(pg, START, (5, 4)) == 4 and R.steps_to(pg, START, FOE) == 8
        best = AI.suggest(a, scene, set(), deep=False, grid=pg)[0]
        assert best["to"] is not None and perch_parts(best) == ["later: up to the mezzanine to throw at Z"]
        assert R.steps_to(pg, best["to"], landing) < R.steps_to(pg, START, landing)  # heads for the stairs
        assert tuple(best["to"]) != (6, 8)  # not straight at the enemy (advance()'s cell)

    def test_a_throwable_on_the_way(self, tmp_path, make_char):
        pg = perch_loft(tmp_path)
        a, z, scene = self.scene(pg, make_char)
        use_grid(a.session, pg)
        a.session.spawn_object("beer bottle", at=R.to_cell([6, 4, 1], pg))
        ranked = AI.suggest(a, scene, set(), deep=False, grid=pg)
        assert any(perch_parts(r) for r in ranked)

    def test_nothing_to_throw(self, tmp_path, make_char):
        pg = perch_loft(tmp_path)
        a, z, scene = self.scene(pg, make_char)
        ranked = AI.suggest(a, scene, set(), deep=False, grid=pg)
        assert not any(perch_parts(r) for r in ranked)
        best = ranked[0]
        assert best["to"] is not None and R.steps_to(pg, best["to"], FOE) < R.steps_to(pg, START, FOE)

    def test_close_enough_to_hit(self, tmp_path, make_char):
        pg = perch_loft(tmp_path)
        a, z, scene = self.scene(pg, make_char, holding=BOTTLE, foe=(7, 8))
        ranked = AI.suggest(a, scene, set(), deep=False, grid=pg)
        assert not any(perch_parts(r) for r in ranked)


def value_parts(a, actor, target, scene, g):
    parts = []
    score = AI.value(a, actor, target, None, scene, why=parts, grid=g)
    return score, parts


# =========================================================================== levels in words


class TestWords:
    def test_where_everyone_is(self, capsys, make_char, tmp_path):
        make_char("A")
        make_char("B")
        a, b = str(tmp_path / "A.json"), str(tmp_path / "B.json")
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
        assert N.where(R.place_of(up(g, 3, 2), g)).endswith(" on the mezzanine")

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

    def test_set_up_upstairs(self, g, make_char, tmp_path, fight):
        red, blue = make_char("Red"), make_char("Blue")
        session = R.open_fight(tmp_path / "loft", g)
        sc = R.load_scenario(SCENARIO)
        chars, sides, *_, zones, _, _, _, _ = PF_SETUP.scenario_setup(
            session, sc, [red["_path"], blue["_path"]], tmp_path / "loft", g
        )
        by = {c["name"]: c for c in chars}
        assert R.position(by["Red"]) == (2, 3) and R.level_of(R.position(by["Blue"]), g) == 1
        assert zones["blue"] == (1, 8, 3, 10) and tuple(session.state.ground[-1]["at"]) == up(g, 2, 1)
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
        cell = PF_LOGIC.FightLogic.wave_cell(fake, {"at": [8, 3, 1]}, dog)
        assert R.level_of(cell, g) == 1 and R.cell_dist(cell, up(g, 8, 3)) == 1
        cell = PF_LOGIC.FightLogic.wave_cell(fake, {"zone": [1, 1, 2, 2, 1]}, dog)
        assert R.from_cell(cell, g)[2:] == [1] and R.from_cell(cell, g)[0] in (1, 2)

    def test_deploy_zones_keep_their_level(self, g, tmp_path):
        (tmp_path / FIGHTFILES.SETTINGS).write_text(
            json.dumps({"zones": {"blue": [3, 3, 1, 1, 1], "red": [1, 1, 2, 2]}}), encoding="utf-8"
        )
        saved = FIGHTFILES.load_settings(tmp_path)
        assert saved["zones"] == {"blue": (1, 1, 3, 3, 1), "red": (1, 1, 2, 2)}
        assert PF_SETUP.zone_on(saved["zones"]["blue"], g) == (1, 8, 3, 10)
        assert R.zone_from_cells((1, 8, 3, 10), g) == [1, 1, 3, 3, 1]
        assert PF_SETUP.zone_problem("blue", (1, 8, 3, 10), g, []) is None
        assert "outside the map" in PF_SETUP.zone_problem("blue", (1, 4, 3, 8), g, [])  # across the separator


# =========================================================================== the fight screen: one level at a time


def char_at(name, cell):
    """A bare fighter on an engine cell, for the drawing (no sheet)."""
    return R.Fighter.stub(
        {"_id": name, "name": name}, {"position": list(cell), "hp": 5, "max_hp": 5, "conditions": {}, "range": {}}
    )


def drawn(g, chars, level, **kw):
    """map_text() of one whole level: (its lines, the Text, the window)."""
    win = PM_DRAW.Viewport.whole(g)
    win.show_level(level)
    text = PM_DRAW.map_text(g, chars, tileset="ascii", window=win, **kw)
    return text.plain.split("\n"), text, win


def style_at(text, w, x, y):
    """The style of cell x, y (within the window) of map_text()'s output."""
    i = y * (2 * w + 1) + 2 * x
    return " ".join(str(sp.style) for sp in text.spans if sp.start <= i < sp.end)


class TestOneLevel:
    def test_the_window_keeps_to_a_level(self, g):
        win = PM_DRAW.Viewport(0, 0, 4, 3, w=10, h=6, levels=2)
        assert (win.level, win.y_min) == (0, 0)
        win.centre_on(up(g, 8, 4))  # a mezzanine cell: the window goes up there
        assert win.level == 1 and win.y0 >= 7 and win.y0 + win.rows <= 13 and win.contains(up(g, 8, 4))
        win.pan(0, -20)  # never into the bar floor's band
        assert win.y0 == 7
        assert win.reveal((2, 2)) and win.level == 0 and win.contains((2, 2))
        assert win.show_level(1) and win.y0 == 8 and not win.show_level(1)  # the same part of the other level
        assert PM_DRAW.Viewport.whole(g).key() == (0, 0, 10, 6, 10, 6)

    def test_the_ruler_counts_rows_within_the_level(self, g):
        win = PM_DRAW.Viewport.whole(g)
        win.show_level(1)
        lines = PM_DRAW.ruled(PM_DRAW.map_text(g, [], window=win), win).plain.split("\n")
        assert [line[:2] for line in lines[1:]] == [" 0", " 1", " 2", " 3", " 4", " 5"]

    def test_the_legend_lists_the_level_shown(self, g):
        ground = PM_DRAW.legend_text(g, [], None, {}, 200, level=0).plain
        mezz = PM_DRAW.legend_text(g, [], None, {}, 200, level=1).plain
        assert "the bar" in ground and "the stairs" in ground and "the open edge" not in ground
        assert "the open edge" in mezz and "the bar" not in mezz

    def test_seen_through_the_gap(self, g):
        """The mezzanine is shown and B stands on the ground under its open air: B drawn dimmed in that cell."""
        b = char_at("Bo", (4, 2))
        assert PM_DRAW.seen_below(up(g, 4, 2), g) == (4, 2) and PM_DRAW.seen_below(up(g, 2, 2), g) is None
        lines, text, _ = drawn(g, [b], 1)
        assert lines[2][8:10] == "Bo" and "dim" in style_at(text, 10, 4, 2)
        lines, text, _ = drawn(g, [b], 0)
        assert lines[2][8:10] == "Bo" and "dim" not in style_at(text, 10, 4, 2)

    def test_a_fading_hit_seen_through_the_gap(self, g):
        """A hit's fading flash, (colour, share), on someone seen from the level above is drawn as its colour now
        (the raw pair in the style broke the browser's motion: the turn jumped to its end).
        """
        from rich.style import Style

        b = char_at("Bo", (4, 2))
        frame = PM_DRAW.Frame(0.1, {}, flash={(4, 2): (PM_DRAW.HIT_BG, 0.5)})
        _, text, _ = drawn(g, [b], 1, frame=frame)
        style = style_at(text, 10, 4, 2)
        assert "(" not in style and Style.parse(style).bgcolor is not None

    def test_a_ceiling_over_the_bar_floor(self, g):
        assert PM_DRAW.under_ceiling((2, 2), g) and not PM_DRAW.under_ceiling((5, 2), g)  # the mezzanine's floor, its gap
        assert not PM_DRAW.under_ceiling(up(g, 2, 2), g)  # nothing above the top level
        _, text, _ = drawn(g, [], 0)
        assert "on #" in style_at(text, 10, 2, 2) and "on #" not in style_at(text, 10, 5, 2)
        assert not PM_DRAW.under_ceiling((2, 2), R.default_grid())

    def test_someone_overhead(self, g):
        """The ground is shown and A stands on the mezzanine above a ground cell: the ↑ mark, 1 above."""
        a, b = char_at("A", up(g, 2, 2)), char_at("Bo", (6, 4))
        lines, _, win = drawn(g, [a, b], 0)
        assert lines[2][4:6] == PM_DRAW.OVERHEAD and "A " not in "".join(lines)
        counts = PM_DRAW.offscreen(win, [a, b])
        assert counts == {"above": {None: 1}}
        assert "1 above" in PM_DRAW.offscreen_text(counts, {}).plain
        win.show_level(1)
        assert PM_DRAW.offscreen(win, [a, b]) == {"below": {None: 1}}

    def test_the_overview_shows_the_levels_side_by_side(self, g):
        a = char_at("A", up(g, 2, 2))
        text, s = PM_DRAW.overview_text(g, [a], cols=40, rows=10)
        lines = text.plain.split("\n")
        assert lines[0].startswith("the bar f") and "the mezza" in lines[0]  # each cut to its level's width
        assert PM_DRAW.ov_size(g) == (22, 6)
        assert PM_DRAW.ov_spot(up(g, 2, 2), g) == (14, 2) and PM_DRAW.ov_unspot((14, 2), g) == up(g, 2, 2)
        assert PM_DRAW.ov_unspot((10, 2), g) is None  # between the two levels
        assert PM_DRAW.ov_unspot(PM_DRAW.overview_cell(s, 14, 1), g) == up(g, 2, 3)
        assert PM_DRAW.ov_spot((3, 4), R.default_grid()) == (3, 4)

    def test_the_level_order_is_the_order_drawn_left_to_right(self, g):
        """`<` / `>` follow PM_DRAW.level_order(): the overview puts each level at its place in it, ground first."""
        assert PM_DRAW.level_order(g) == [0, 1]
        assert PM_DRAW.level_order({"levels": 3}) == [0, 1, 2]
        assert PM_DRAW.level_order(R.default_grid()) == [0]  # a map without levels
        for place, z in enumerate(PM_DRAW.level_order(g)):
            assert PM_DRAW.ov_spot(up(g, 2, 2, z), g)[0] == 2 + place * (g["w"] + PM_DRAW.OV_GAP)


class TestFallOnScreen:
    def test_shoved_off_on_screen(self, g, make_char):
        """B is shoved off the mezzanine while it is shown: onto the open air, "falls" there, then gone from it."""
        a, b = make_char("A"), make_char("Bo")
        scene = put(g, (a, up(g, 2, 2)), (b, up(g, 3, 2)))
        before = R.copy_fighters(scene)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5, "fall_check": 2, "fall_damage": 4}),
            )
        )
        anim = PM_DRAW.build_animation(ev.out, before, scene, g)
        on_air = [i for i, f in enumerate(anim) if f.fighters.get("Bo") == up(g, 4, 2)]
        landed = next(i for i, f in enumerate(anim) if PM_DRAW.FALL_BG in f.flash.values())
        assert on_air and on_air[-1] < landed and anim[landed].fighters["Bo"] == (4, 2)
        assert anim[landed].flash == {(4, 2): PM_DRAW.FALL_BG}
        specs = PM_DRAW.callout_specs(ev.out, R.position(a), R.position(b))
        assert ("fall", up(g, 4, 2), "falls", PM_DRAW.CALLOUT_OUT) in specs
        PM_DRAW.callout_frames(anim, specs)
        assert not any(sp[0] == "fall" for sp in anim[on_air[-1]].calls)
        assert any(sp[0] == "fall" for sp in anim[landed].calls)
        win = PM_DRAW.Viewport.whole(g)
        win.show_level(1)
        frame = PM_DRAW.map_text(g, scene, window=win, frame=anim[on_air[-1]], tileset="ascii")
        assert frame.plain.split("\n")[2][8:10] == "Bo" and "dim" not in style_at(frame, 10, 4, 2)
        placed = PM_DRAW.place_callouts(specs, g, win)
        assert [(c.kind, c.text) for c in placed if c.kind != "actor"] == [("fall", "falls")]  # B's own: downstairs
        after = PM_DRAW.map_text(g, scene, window=win, tileset="ascii")
        assert "dim" in style_at(after, 10, 4, 2)  # seen through the gap now, no longer on the mezzanine

    def test_no_fall_no_fall_frame(self, g, make_char):
        a, b = make_char("A"), make_char("B")
        scene = put(g, (a, up(g, 1, 4)), (b, up(g, 2, 4)))
        before = R.copy_fighters(scene)
        use_grid(a.session, g)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=scene),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        anim = PM_DRAW.build_animation(ev.out, before, scene, g)
        assert not any(PM_DRAW.FALL_BG in f.flash.values() for f in anim)
        assert not any(sp[0] == "fall" for sp in PM_DRAW.callout_specs(ev.out, R.position(a), R.position(b)))


class TestAutoPlacement:
    def fake(self, g, chars, zones):
        app = SimpleNamespace(grid=g, chars=chars, sides={c["name"]: c.get("side") for c in chars}, zones=zones)
        app.zone_cell = lambda c, free: PF_LOGIC.FightLogic.zone_cell(app, c, free)
        app.start_level = lambda c: PF_LOGIC.FightLogic.start_level(app, c)
        return app

    def test_a_slot_upstairs(self, g, make_char):
        """A scenario's slot zone on the mezzanine: the fighter auto-placed there."""
        red, blue = make_char("Red", side="red"), make_char("Blue", side="blue")
        app = self.fake(g, [red, blue], {"blue": R.zone_to_cells([1, 1, 3, 3, 1], g)})
        assert R.level_of(PF_LOGIC.FightLogic.auto_cell(app, blue), g) == 1
        assert R.level_of(PF_LOGIC.FightLogic.auto_cell(app, red), g) == 0  # no zone: the ground level

    def test_a_full_zone_keeps_its_level(self, g, make_char):
        blues = [make_char(f"Blue {i}", side="blue") for i in range(3)]
        app = self.fake(g, blues, {"blue": R.zone_to_cells([8, 4, 8, 4, 1], g)})
        for c in blues:
            R.place_scene(c, PF_LOGIC.FightLogic.auto_cell(app, c), [o for o in blues if R.on_grid(o)], g)
        assert {R.level_of(R.position(c), g) for c in blues} == {1}
        assert PF_LOGIC.FightLogic.entry_cell(app, blues[0], [(2, 2), up(g, 2, 2)]) == up(g, 2, 2)


class LoftApp(HarnessFight):
    """The fight screen, keeping what it notified."""

    def __init__(self, *args, **kw):
        self.notes = []
        super().__init__(*args, **kw)

    def notify(self, message, severity="information", timeout=None):
        self.notes.append(message)
        super().notify(message, severity, timeout)


def run_loft(chars, test, *, init=(10, 1), map_path=str(LOFT), **kw):
    app = LoftApp(chars, "", None, map_path=map_path, **kw)
    app.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


def placed_on_loft(make_char, a_at, b_at, **kw):
    """A and B on the loft (engine cells), saved: the fight screen starts with them there."""
    a, b = make_char("A", **kw), make_char("B")
    g = R.load_map(str(LOFT))
    R.set_fight_map(g)
    put(g, (a, a_at), (b, b_at))
    a.session.save()
    b.session.save()
    return a, b, g


class TestFightScreen:
    def test_following_the_turn(self, g, make_char):
        """A fighter on the mezzanine starts their turn: the map shows the mezzanine and its title names it."""
        a, b, _ = placed_on_loft(make_char, up(g, 2, 2), (2, 2))

        async def t(app, pilot):
            view = app.part("map")
            assert app.actor["name"] == "A" and view.level == 1
            assert str(view.border_title) == "Two Level Loft · the mezzanine (m)"

        run_loft([a, b], t)

    def test_a_third_level_the_keys_land_on_the_neighbours(self, make_char, tmp_path):
        """`<` / `>` from the middle level go to the tab on the left / right, along PM_DRAW.level_order()."""
        data = loft_data()
        roof = copy.deepcopy(data["levels"][0])
        roof["name"] = "the roof"
        data["levels"].append(roof)
        path = tmp_path / "three_levels.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        g3 = R.load_map(str(path))
        R.set_fight_map(g3)
        a, b = make_char("A"), make_char("B")
        put(g3, (a, up(g3, 2, 2, 0)), (b, up(g3, 7, 2, 0)))
        a.session.save()
        b.session.save()
        assert PM_DRAW.level_order(g3) == [0, 1, 2]

        async def t(app, pilot):
            view = app.part("map")
            await press(pilot, "m")
            assert view.level == 0
            await press(pilot, "greater_than_sign", "greater_than_sign")
            assert view.level == 2
            await press(pilot, "less_than_sign")
            assert view.level == 1 and "the mezzanine" in str(view.border_title)
            await press(pilot, "less_than_sign")
            assert view.level == 0
            await press(pilot, "less_than_sign")  # the left end: nothing below
            assert view.level == 0 and "No level below" in app.notes[-1]

        run_loft([a, b], t, map_path=str(path))

    def test_looking_down(self, g, make_char):
        """The mezzanine shown, `<` (the tab on the left): the ground level, and a click picks that ground-level cell."""
        a, b, _ = placed_on_loft(make_char, up(g, 2, 4), (7, 2), speed=6)

        async def t(app, pilot):
            view = app.part("map")
            await press(pilot, "m")  # the map focused
            assert view.level == 1
            await press(pilot, "less_than_sign")
            assert view.level == 0 and not view.follow and "the bar floor" in str(view.border_title)
            assert (2, 3) in view.shade
            col, row = view.window.from_cell((2, 3))
            await click(
                pilot,
                "#mappane",
                offset=(2 + view.pad[0] + view.ruler[0] + 2 * col, 1 + view.pad[1] + view.ruler[1] + row),
            )
            assert app.dest == (2, 3)
            view.focus()
            await press(pilot, "greater_than_sign")
            assert view.level == 1
            await press(pilot, "greater_than_sign")  # no level above the mezzanine
            assert view.level == 1 and "No level above" in app.notes[-1]

        run_loft([a, b], t)

    def test_the_jumps_switch_level(self, g, make_char):
        a, b, _ = placed_on_loft(make_char, up(g, 2, 2), (7, 2))

        async def t(app, pilot):
            view = app.part("map")
            await press(pilot, "m", "right_square_bracket")  # the next fighter: B, downstairs
            assert view.level == 0 and view.window.contains((7, 2))
            await press(pilot, "right_square_bracket")
            assert view.level == 1

        run_loft([a, b], t)

    def test_the_roster_and_the_turn_panel(self, g, make_char):
        """A on the mezzanine, B on the bar floor: their roster rows say so; the panel names B's level."""
        a, b, _ = placed_on_loft(make_char, up(g, 2, 2), (7, 2))

        async def t(app, pilot):
            rows = {}
            for name, line in zip(app.roster_lines, app.roster_text.plain.split("\n"), strict=False):
                if name:
                    rows.setdefault(name, []).append(line)
            assert "the mezzanine" in " ".join(rows["A"]) and "the bar floor" in " ".join(rows["B"])
            assert "on the bar floor" in app.actions.target_label(app.by_name("B")).plain
            assert "on the" not in app.actions.target_label(app.by_name("A")).plain

        run_loft([a, b], t)

    def test_the_overview_picks_a_level(self, g, make_char):
        a, b, _ = placed_on_loft(make_char, (2, 2), (7, 2))

        async def t(app, pilot):
            view = app.part("map")
            await press(pilot, "m", "z")
            assert view.overview and view.level == 0
            view.ov_cursor = PM_DRAW.ov_spot(up(g, 8, 4), g)
            await press(pilot, "enter")
            assert not view.overview and view.level == 1 and view.window.contains(up(g, 8, 4))

        run_loft([a, b], t)

    def test_a_single_level_map(self, make_char):
        """`<` on a map without levels: the map doesn't change and the screen says it has one level."""
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (2, 2), [a])
        R.place_scene(b, (6, 6), [a, b])
        a.session.save()
        b.session.save()

        async def t(app, pilot):
            view = app.part("map")
            await press(pilot, "m")
            before = (view.window.key(), str(view.render()))
            await press(pilot, "less_than_sign")
            assert view.level is None and (view.window.key(), str(view.render())) == before
            assert app.notes[-1] == "This map has one level"
            assert str(view.border_title) == app.grid["name"] + " (m)"

        run_loft([a, b], t, map_path=None)

    def test_the_fight_screen_plays_on_two_levels(self, g, make_char):
        a, b, _ = placed_on_loft(make_char, up(g, 2, 2), (2, 2))

        async def t(app, pilot):
            assert R.fight_map() is app.grid and app.grid["levels"] == 2
            view = app.part("map")
            assert view.window.rows == app.grid["h"]  # one level at a time
            assert "1 below" in str(view.render())  # B downstairs, under the mezzanine's floor
            app.board.refresh_map()
            await settled(pilot)

        run_loft([a, b], t)


class TestPlacementOnLevels:
    def test_a_zone_across_levels(self, g, make_char):
        """A zone corner on the ground level and the other on the mezzanine: refused."""
        chars = [make_char("Red", initiative=5, side="red"), make_char("Blue", initiative=1, side="blue")]

        async def t(app, pilot):
            screen = app.screen
            assert isinstance(screen, FD.Placement)
            view = screen.query_one("#placemap", MapView)
            assert view.level == 0 and "the bar floor" in str(view.border_title)
            await press(pilot, "z")
            view.cursor = (2, 2)
            await press(pilot, "enter")
            await press(pilot, "greater_than_sign")
            assert view.level == 1 and view.cursor is not None and R.level_of(view.cursor, g) == 1
            view.cursor = up(g, 3, 4)
            await press(pilot, "enter")
            msg = str(screen.query_one("#placemsg").content)
            assert "a zone stays on one level" in msg and screen.zone_mode and screen.corner == (2, 2)
            assert app.zones == {} and all(R.position(c) is None for c in chars)

        run_loft(chars, t, init=(5, 5), placement=True)
