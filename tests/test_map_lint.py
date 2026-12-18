"""Maps outside the fight: balance.lint_map() / map_regions(), R.grid_of() and R.forget_map(), and mapview drawing a
map from rows in memory (the editor's map form)."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from fights.engine import tilesets as TILESETS
from fights.present.map import draw as PM_DRAW
from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S

ROOT = paths.ROOT
ARENA = paths.DATA / "maps" / "arena.json"
WAREHOUSE = paths.DATA / "maps" / "warehouse.json"
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}


def arena() -> dict:
    return json.loads(ARENA.read_text(encoding="utf-8"))


def paint(data: dict, cell, glyph: str) -> dict:
    x, y = cell
    row = data["rows"][y]
    data["rows"][y] = row[:x] + glyph + row[x + 1 :]
    return data


def room(rows, legend=None, **kw) -> dict:
    return {
        "name": "Room",
        "rows": rows,
        "legend": legend or {"#": WALL, "D": {"name": "door", "tags": ["exit"]}},
        **kw,
    }


# --------------------------------------------------------------------------- lint


@pytest.mark.parametrize("path", [ARENA, WAREHOUSE], ids=lambda p: p.stem)
def test_shipped_maps_lint_without_errors(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    errors, warnings = B.lint_map(data, asked=R.common_actions())
    assert errors == [], errors
    assert not any("reached" in w or "exit" in w for w in warnings), warnings


def test_schema_errors_come_through():
    data = arena()
    data["rows"][3] = data["rows"][3][:-1]
    data["legend"]["#"]["tags"] = ["Bad"]
    errors, _ = B.lint_map(data)
    assert errors == ["legend '#': tags must be a list of snake_case words"]  # field errors come first
    data["legend"]["#"]["tags"] = ["wall"]
    assert B.lint_map(data)[0] == ["rows must all have the same length"]
    assert B.lint_map(["not", "a", "map"])[0] == ["a map must be a JSON object"]


def test_no_floor_is_an_error():
    errors, _ = B.lint_map(room(["###", "###"]))
    assert errors == ["the map has no cell to stand on"]
    # a `.` that blocks is no floor either; a door you can stand on is
    assert B.lint_map(room(["#.#"], {"#": WALL, ".": WALL}))[0] == ["the map has no cell to stand on"]
    assert B.lint_map(room(["#D#"]))[0] == []


def test_sealed_room_warns():
    rows = ["#" * 10] + ["#" + "." * 8 + "#"] * 8 + ["####D#####"]
    rows[5] = "#" * 10  # a wall across row 5, edge to edge
    errors, warnings = B.lint_map(room(rows))
    assert errors == []
    # rows 1-4 (32 cells) are the larger part; rows 6-8 and the door (25) are cut off
    assert "25 floor cells can't be reached from the rest (first at 1,6)" in warnings
    regions = B.map_regions(R.grid_of(room(rows)))
    assert [len(g) for g in regions] == [32, 25] and (4, 9) in regions[1] and regions[1][0] == (1, 6)


def test_no_exit_warns():
    data = paint(arena(), (4, 9), "#")
    errors, warnings = B.lint_map(data)
    assert errors == [] and "no exit: flee can't be used here" in warnings


def test_unused_glyph_and_blocking_floor_warn():
    data = arena()
    data["legend"]["T"] = {"name": "a tree", "tags": ["tree"]}
    data["legend"]["."] = {"name": "the floor", "tags": [], "blocks": True}
    paint(data, (4, 9), "T")  # something to stand on
    _, warnings = B.lint_map(data)
    assert "legend 'D' (the door) is used by no cell" in warnings
    assert "floor '.' blocks: most of the map is wall" in warnings
    assert not any("'.'" in w and "used" in w for w in warnings)


def test_tags_nobody_asks_for_warn():
    data = arena()
    data["legend"]["T"] = {"name": "a tree", "tags": ["tre"]}
    data["tags"] = ["blinding", "foggy"]
    paint(data, (3, 3), "T")
    _, warnings = B.lint_map(data, asked=R.common_actions())
    assert "no action asks for the feature tag tre (self_near / target_near)" in warnings
    assert "no action asks for the scene tag foggy (env_tag)" in warnings
    assert not any("wall" in w or "exit" in w or "blinding" in w for w in warnings)
    assert not any("asks" in w for w in B.lint_map(data)[1])  # without `asked`: not checked
    feats, scene = B.asked_tags([{"requires": {"self_near": ["tre"], "env_tag": "foggy"}}])
    assert (feats, scene) == ({"tre"}, {"foggy"})
    assert not any(
        "asks" in w
        for w in B.lint_map(
            data,
            asked=[
                {"requires": {"self_near": ["tre", "wall", "exit"], "env_tag": "foggy"}},
                {"requires": {"env_tag": "blinding"}},
            ],
        )[1]
    )


def test_terrain_that_cant_work_warns():
    table = {"name": "a table", "tags": [], "blocks": True, "cost": 2}
    fire = {
        "name": "the fire",
        "tags": ["wall"],
        "blocks": True,
        "effects": [{"when": "stay", "damage": "1d4"}, {"when": "enter", "damage": "1d4"}],
    }
    rows = ["##########", "#T.....TT#", "#...T....#", "####D###F#"]
    _, warnings = B.lint_map(room(rows, {"#": WALL, "D": {"name": "door", "tags": ["exit"]}, "T": table, "F": fire}))
    assert "legend 'T' (a table): 2 crossable cells can't be crossed (first at 1,1)" in warnings  # 1,1 and 8,1
    assert "legend 'F' (the fire): a stay effect on a blocking cell (nobody ends a turn there)" in warnings
    assert "legend 'F' (the fire): an enter effect on a cell nobody can enter" in warnings
    shoved = dict(fire, effects=[{"when": "shoved", "damage": "1d4"}])
    _, warnings = B.lint_map(
        room(
            rows[:2] + ["#........#", "####D###F#"],
            {"#": WALL, "D": {"name": "door", "tags": ["exit"]}, "T": table, "F": shoved},
        )
    )
    assert not any("'F'" in w for w in warnings)


def test_crossable_cells_link_regions():
    bar = {"name": "the bar", "tags": ["wall"], "blocks": True, "cost": 3}
    rows = ["#####", "#...#", "#BBB#", "#...#", "##D##"]
    data = room(rows, {"#": WALL, "D": {"name": "door", "tags": ["exit"]}, "B": bar})
    assert B.lint_map(data) == ([], [])
    assert len(B.map_regions(R.grid_of(data))) == 1
    walled = room(rows, {"#": WALL, "D": {"name": "door", "tags": ["exit"]}, "B": dict(bar, cost=None) | {}})
    del walled["legend"]["B"]["cost"]
    assert len(B.map_regions(R.grid_of(walled))) == 2


def test_duplicate_name_warns():
    _, warnings = B.lint_map(arena(), others=["Warehouse", "Arena"])
    assert "another map is also named 'Arena'" in warnings
    assert not any("named" in w for w in B.lint_map(arena(), others=[{"name": "Warehouse"}])[1])


# --------------------------------------------------------------------------- grid_of, forget_map


@pytest.mark.parametrize("path", [ARENA, WAREHOUSE, paths.DATA / "maps" / "bar.json"], ids=lambda p: p.stem)
def test_grid_of_equals_load_map(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    assert R.grid_of(data, str(path)) == R.load_map(str(path))
    assert R.grid_of(data)["path"] is None


def test_forget_map_rereads_a_changed_file(tmp_path):
    path = tmp_path / "arena.json"
    shutil.copy(ARENA, path)
    assert not R.blocking(R.load_map(str(path)), (4, 4))
    assert not R.blocking(R.load_map(path), (4, 4))  # cached under both spellings
    path.write_text(json.dumps(paint(arena(), (4, 4), "#")), encoding="utf-8")
    assert not R.blocking(R.load_map(str(path)), (4, 4))  # still the cached one
    R.forget_map(path)
    assert R.blocking(R.load_map(str(path)), (4, 4)) and R.blocking(R.load_map(path), (4, 4))
    assert R.load_map(path) is R.load_map(str(path))


# --------------------------------------------------------------------------- drawing from memory


def test_map_text_from_rows_in_memory():
    data = arena()
    grid = R.load_map(str(ARENA))
    assert PM_DRAW.map_text(R.grid_of(data), (), rows=data["rows"]).plain == PM_DRAW.map_text(grid, ()).plain
    edited = paint(copy.deepcopy(data), (4, 4), "#")
    text = PM_DRAW.map_text(R.grid_of(edited), (), rows=edited["rows"]).plain
    assert text.splitlines()[4] == "##· · · ##· · · · ##"
    names = {g: e["name"] for g, e in edited["legend"].items()}
    legend = PM_DRAW.legend_text(R.grid_of(edited), (), None, {}, 80, rows=edited["rows"], names=names).plain
    assert "the wall" in legend and "the door" in legend
    ov, _ = PM_DRAW.overview_text(R.grid_of(edited), (), glyph_rows=edited["rows"])
    assert ov.plain == PM_DRAW.overview_text(grid, ())[0].plain  # 4,4 and the walls are both grey


# --------------------------------------------------------------------------- feature names without digits


def test_a_numbered_table_is_an_error():
    data = json.loads(ARENA.read_text(encoding="utf-8"))
    data["name"] = "Room 101"  # the map's own name never reaches a summary
    data["legend"]["T"] = {"name": "table 2", "tags": [], "blocks": True}
    data["rows"][2] = "#T" + data["rows"][2][2:]
    msg = "legend 'T': name 'table 2' has a digit (the narrator gets no numbers)"
    assert B.map_name_errors(data) == [msg]
    assert msg in B.lint_map(data)[0]
    assert S.map_error(data) is None  # still a valid map: it loads and plays, only the narration would break


def test_a_tile_the_tileset_lacks_warns():
    data = arena()
    data["legend"]["D"]["tile"] = "portcullis"
    errors, warnings = B.lint_map(data, tileset="dark")
    assert errors == []
    assert "legend 'D': tile 'portcullis' isn't in the dark tileset: drawn as its default" in warnings
    assert not any("tile" in w for w in B.lint_map(data)[1])  # no tileset given: nothing to check against
    data["legend"]["D"]["tile"] = "door"
    assert not any("tile" in w for w in B.lint_map(data, tileset="dark")[1])
    assert any("isn't in the ascii tileset" in w for w in B.lint_map(data, tileset="ascii")[1])
    assert B.lint_map(data, tileset=TILESETS.load_tileset("light")) == B.lint_map(data, tileset="light")


def puddled(entry: dict) -> dict:
    """The arena with a `~` entry (`entry`) on cell 2,2 (wet-surfaces)."""
    data = arena()
    data["legend"]["~"] = {"name": "a puddle", "tags": [], **entry}
    return paint(data, (2, 2), "~")


def test_a_floor_that_isnt_there():
    """Scenario "A floor that isn't there": a puddle under "marble", which the tileset lacks: a warning naming
    `under` and `marble`, and the map loads."""
    data = puddled({"tile": "puddle", "under": "marble"})
    errors, warnings = B.lint_map(data, tileset="dark")
    assert errors == []
    assert any("under 'marble'" in w and "isn't in the dark tileset" in w for w in warnings), warnings
    assert R.grid_of(data)["cells"][(2, 2)]["under"] == "marble"
    data["legend"]["~"]["under"] = "asphalt"
    assert not any("under" in w for w in B.lint_map(data, tileset="dark")[1])
    data["legend"]["~"]["under"] = "puddle"  # wet itself
    assert any("under 'puddle'" in w for w in B.lint_map(data, tileset="dark")[1])
    data["legend"]["~"]["under"] = "water"  # a liquid
    assert any("under 'water'" in w for w in B.lint_map(data, tileset="dark")[1])


def test_a_floor_under_a_dry_entry():
    """Scenario "A floor under a dry entry": an entry whose tile is `floor` naming `"under": "asphalt"` warns that
    `under` is only for a wet tile."""
    data = puddled({"tile": "floor", "under": "asphalt"})
    errors, warnings = B.lint_map(data, tileset="dark")
    assert errors == []
    assert "legend '~': under 'asphalt' is only for a wet tile (wet water or oil): ignored" in warnings


def test_map_text_from_rows_in_memory_with_tiles():
    data = arena()
    paint(data, (2, 2), "#")  # a lone wall in the room: a cap
    grid = R.grid_of(data)
    text = PM_DRAW.map_text(grid, [], rows=data["rows"], tileset="dark")
    assert text.plain.split("\n")[2][4:6] == "■ "
    data["legend"]["#"]["tile"] = "crate"  # what the painter shows once the picker names a tile
    grid = R.grid_of(data)
    assert PM_DRAW.map_text(grid, [], rows=data["rows"], tileset="dark").plain.split("\n")[2][4:6] == "▣ "


def test_cover_on_an_opaque_cell_never_applies():
    data = {
        "name": "R",
        "rows": ["#####", "#.P.#", "#.D.#"],
        "legend": {
            "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
            "P": {"name": "a pillar", "tags": [], "blocks": True, "cover": 2},
            "D": {"name": "the door", "tags": ["exit"]},
        },
    }
    assert "legend 'P' (a pillar): cover on an opaque cell never applies" in B.lint_map(data)[1]
    data["legend"]["P"]["opaque"] = False
    assert not any("cover" in w for w in B.lint_map(data)[1])


def test_slide_soft_and_dark_warnings():
    """terrain-slide-dark-soft: slide on a blocking cell, soft where nothing lands, a dark map with no light."""
    data = {
        "name": "R",
        "rows": ["#####", "#.P.#", "#mDs#", "#####"],
        "legend": {
            "#": {"name": "the wall", "tags": ["wall"], "blocks": True, "slide": True},
            "P": {"name": "a padded pillar", "tags": [], "blocks": True, "soft": 1},
            "m": {"name": "the mat", "tags": [], "soft": 2},
            "s": {"name": "the polished floor", "tags": [], "slide": True},
            "D": {"name": "the door", "tags": ["exit"]},
        },
        "dark": True,
    }
    warnings = B.lint_map(data)[1]
    assert "legend '#' (the wall): slide on a blocking cell (nobody is ever pushed onto it)" in warnings
    assert (
        "legend 'P' (a padded pillar): soft on a blocking cell with no shoved effect (nothing lands on it)" in warnings
    )
    assert "a dark map with no light: nothing is lit (give a legend entry a light)" in warnings
    assert not any("'m'" in w or "'s'" in w for w in warnings)
    data["legend"]["P"]["effects"] = [{"when": "shoved", "damage": "1d4"}]
    data["legend"]["m"]["light"] = 2
    del data["legend"]["#"]["slide"]
    warnings = B.lint_map(data)[1]
    assert not any("slide" in w or "soft" in w or "dark" in w for w in warnings)
