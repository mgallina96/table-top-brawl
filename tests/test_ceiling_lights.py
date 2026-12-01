"""Ceiling lights (the `ceiling-lights` change): the map's ceiling layer, its lights in the rules' light levels, in the
terminal's and the browser's light, and its layer in the map editor. Each test is a scenario of the change's spec; the
maps are the tests' own (built here, or the editor fixture's copies), never data/.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from fights.engine import light as LT
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.present import map as PM
from fights.present.editor import layers as LY
from present import Harness
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter_maps import editor, open_map, painter_at
from test_web_light import light_room, looks, map_node, node_cell

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
LAMP = {"kind": "lamp", "light": 3}


def room(w: int = 12, h: int = 10, **extra: object) -> dict:
    """A walled room `w` x `h` (a map record), with `extra` map fields."""
    rows = ["#" * w, *("#" + "." * (w - 2) + "#" for _ in range(h - 2)), "#" * w]
    return {"name": "Room", "rows": rows, "legend": {"#": WALL}} | extra


def one_light(w: int, h: int, cell: tuple[int, int], g: str = "a") -> list[str]:
    """Ceiling rows of `w` x `h` with glyph `g` on `cell` only."""
    return ["".join(g if (x, y) == cell else "." for x in range(w)) for y in range(h)]


def ceiling(cell: tuple[int, int], light: dict = LAMP, w: int = 12, h: int = 10) -> dict:
    """A `ceiling` with one light on `cell`."""
    return {"rows": one_light(w, h, cell), "legend": {"a": light}}


def loaded(tmp_path, record: dict, name: str) -> dict:
    """`record` written to a file of `tmp_path` and loaded (the terminal's drawing reads the map's file)."""
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return R.load_map(path)


def rejected(record: dict) -> str:
    """The first reason the map record is refused (fails the test when it loads)."""
    with pytest.raises(ValidationError) as err:
        S.Map.model_validate(record)
    return " ".join(S.messages(err.value))


# =========================================================================== the map file


def test_a_lamp_on_the_ceiling():
    """Scenario "A lamp on the ceiling": a 4 x 3 map with a lamp at 1,1 loads."""
    record = {
        "name": "Tiny",
        "rows": ["....", "....", "...."],
        "legend": {},
        "ceiling": {"rows": ["....", ".a..", "...."], "legend": {"a": {"kind": "lamp", "light": 4, "color": "#f4f8ff"}}},
    }
    S.Map.model_validate(record)


def test_a_blinking_fire():
    """Scenario "A blinking fire": `blink` on a fire is refused, naming `blink`."""
    why = rejected(room(ceiling=ceiling((3, 3), {"kind": "fire", "light": 3, "blink": True})))
    assert "blink" in why and "lamp" in why


def test_a_glyph_the_ceiling_doesnt_know():
    """Scenario "A glyph the ceiling doesn't know": a `b` with only `a` in the ceiling legend is refused, naming it."""
    c = ceiling((3, 3))
    c["rows"] = one_light(12, 10, (4, 4), "b")
    assert "'b'" in rejected(room(ceiling=c))


def test_the_wrong_size():
    """Scenario "The wrong size": a ceiling one row short is refused, naming `ceiling`."""
    c = ceiling((3, 3))
    c["rows"] = c["rows"][:-1]
    assert rejected(room(ceiling=c)).startswith("ceiling")


def test_unknown_keys_and_a_level_without_the_legend():
    """Unknown keys are refused; so is a level's `ceiling` on a map with no ceiling legend."""
    assert "kind" not in rejected(room(ceiling=ceiling((3, 3), {"kind": "lamp", "light": 3, "glow": 1})))
    upstairs = {"name": "the mezzanine", "rows": room()["rows"], "ceiling": one_light(12, 10, (3, 3))}
    assert "ceiling" in rejected(room(levels=[upstairs]))


def mezzanine(cell: tuple[int, int] = (4, 4)) -> dict:
    """A dark room with a mezzanine level whose ceiling has a lamp on `cell`, none on the ground's."""
    up = {"name": "the mezzanine", "rows": room()["rows"], "ceiling": one_light(12, 10, cell)}
    return room(dark=True, levels=[up], ceiling={"rows": ["." * 12] * 10, "legend": {"a": LAMP}})


def test_a_light_upstairs():
    """Scenario "A light upstairs": the level's ceiling rows load, and the light is on the mezzanine."""
    record = mezzanine()
    S.Map.model_validate(record)
    grid = R.grid_of(record)
    [(cell, n, colour, kind)] = grid["ceiling_lights"]
    assert R.level_of(cell, grid) == 1 and R.from_cell(cell, grid) == [4, 4, 1]
    assert (n, colour, kind) == (3, None, "steady")


# =========================================================================== only a light


def test_walk_under_the_lamp():
    """Scenario "Walk under the lamp": the cell under a ceiling lamp keeps its entry, blocks nothing, hides nothing."""
    plain = R.grid_of(room())
    lit = R.grid_of(room(ceiling=ceiling((5, 5))))
    assert lit["cells"] == plain["cells"]
    for key in ("solid", "opaque", "cover_cells", "terrain", "hazards"):
        assert lit[key] == plain[key], key
    assert R.sees((2, 5), (8, 5), lit)  # straight through the lamp's cell
    assert (5, 5) not in lit["solid"]


def test_no_shadow_from_a_lamp():
    """Scenario "No shadow from a lamp": past a ceiling lamp's cell a legend light lights as before, plus the lamp's."""
    torch = {"name": "a torch", "tags": [], "light": 4}
    base = room(dark=True)
    base["legend"]["t"] = torch
    base["rows"][5] = "#.t........#"
    both = base | {"ceiling": ceiling((5, 5))}
    only_lamp = room(dark=True, ceiling=ceiling((5, 5)))
    legend_only = LT.light_levels(R.grid_of(base))
    lamp_only = LT.light_levels(R.grid_of(only_lamp))
    together = LT.light_levels(R.grid_of(both))
    for x in range(6, 11):  # the cells beyond the lamp, on the torch's row
        cell = (x, 5)
        assert together[cell] == pytest.approx(legend_only.get(cell, 0) + lamp_only.get(cell, 0))


# =========================================================================== the rules' light


def entry_lamp() -> dict:
    """The same dark room with `light: 3` on the entry of cell (5, 5) instead of a ceiling lamp."""
    record = room(dark=True)
    record["legend"]["o"] = {"name": "the floor", "tags": [], "light": 3}
    record["rows"][5] = "#....o.....#"
    return record


def test_lit_by_the_ceiling():
    """Scenario "Lit by the ceiling": a ceiling lamp of `light: 3` lights the cells an entry's `light: 3` would."""
    by_ceiling = R.grid_of(room(dark=True, ceiling=ceiling((5, 5))))
    by_entry = R.grid_of(entry_lamp())
    assert by_ceiling["light_cells"] == {(5, 5): 3}
    assert R.lit_cells(by_ceiling) == R.lit_cells(by_entry)
    assert (5, 5) in R.lit_cells(by_ceiling) and (1, 1) not in R.lit_cells(by_ceiling)


def test_blinking_still_lights():
    """Scenario "Blinking still lights": `blink: true` changes no lit cell."""
    steady = R.grid_of(room(dark=True, ceiling=ceiling((5, 5))))
    blinking = R.grid_of(room(dark=True, ceiling=ceiling((5, 5), LAMP | {"blink": True})))
    assert R.lit_cells(blinking) == R.lit_cells(steady)
    assert blinking["ceiling_lights"][0][3] == "blink"


def test_the_larger_light_once():
    """A cell with both an entry's light and a ceiling light counts the larger, once."""
    record = entry_lamp() | {"ceiling": ceiling((5, 5), {"kind": "lamp", "light": 2})}
    assert R.grid_of(record)["light_cells"] == {(5, 5): 3}
    record = entry_lamp() | {"ceiling": ceiling((5, 5), {"kind": "lamp", "light": 5})}
    assert R.grid_of(record)["light_cells"] == {(5, 5): 5}


def test_on_its_own_level():
    """Scenario "On its own level": a lamp on the mezzanine lights no ground-level cell."""
    grid = R.grid_of(mezzanine())
    lit = R.lit_cells(grid)
    assert lit and all(R.level_of(c, grid) == 1 for c in lit)
    assert R.to_cell([4, 4, 1], grid) in lit


# =========================================================================== the picture


def test_the_terminals_light_map(tmp_path):
    """The terminal's light map brightens round a ceiling light as round an entry's light, in the light's colour."""
    colour = "#ff9a3c"
    fire = {"kind": "fire", "light": 3, "color": colour}
    by_ceiling = PM.light_map(loaded(tmp_path, room(ceiling=ceiling((5, 5), fire)), "fire"))
    record = entry_lamp()
    record["legend"]["o"]["light_color"] = colour
    assert by_ceiling == PM.light_map(loaded(tmp_path, record, "entry"))
    assert by_ceiling[(5, 5)][0] == colour
    plain = PM.light_map(loaded(tmp_path, room(ceiling=ceiling((5, 5))), "lamp"))
    assert plain[(6, 5)][0] == PM.LIGHT_COLOR


def browser_ceiling() -> dict:
    """A fire of `light: 2`, #ff9a3c over (3, 4) and a blinking lamp over (8, 4), on test_web_light's room."""
    rows = ["." * 16 for _ in range(10)]
    rows[4] = "...a....b......."
    return {
        "rows": rows,
        "legend": {
            "a": {"kind": "fire", "light": 2, "color": "#ff9a3c"},
            "b": {"kind": "lamp", "light": 3, "blink": True},
        },
    }


def test_in_the_browsers_lights(tmp_path):
    """Scenario "In the browser's lights": the map node's `light.lights` holds the fire (its colour, `fire`) and the
    blinking lamp (`blink`), in the node's cells."""
    s = light_room(tmp_path, extra={"ceiling": browser_ceiling()})
    lights = map_node(s)["light"]["lights"]
    fx, fy = node_cell(s, (3, 4))
    bx, by = node_cell(s, (8, 4))
    assert [fx, fy, 2, "#ff9a3c", "fire"] in lights
    assert [bx, by, 3, PM.LIGHT_COLOR, "blink"] in lights


def test_nothing_marks_the_fixture(tmp_path):
    """Scenario "Nothing marks the fixture": the cells under ceiling lights are drawn as the floor, in the browser's
    cells and in the terminal's map."""
    with_lights = map_node(light_room(tmp_path, extra={"ceiling": browser_ceiling()}, name="lit"))
    without = map_node(light_room(tmp_path, name="plain"))
    assert looks(with_lights["cells"]) == looks(without["cells"])
    terminal = PM.map_text(loaded(tmp_path, room(ceiling=ceiling((5, 5))), "under"), ()).plain
    assert terminal == PM.map_text(loaded(tmp_path, room(), "bare"), ()).plain


# =========================================================================== the map editor


def hang_a_lamp(h: Harness, cell: tuple[int, int] = (4, 2)) -> str:
    """The ceiling layer picked, + add light, its radius 5, `cell` painted with it: its glyph."""
    h.click("layer-ceiling")
    h.click("cl-add")
    g = h.presenter.map_area.light
    h.set_field("cl-light", "5")
    painter_at(h, *cell)
    h.press("space")
    return g


def test_hang_a_lamp(data):
    """Scenario "Hang a lamp": the saved map has the glyph at (4, 2) in `ceiling.rows`, the lamp in its legend, and
    its `rows` unchanged."""
    h = editor(data)
    doc = open_map(h, "Night Alley")
    rows = list(doc.data["rows"])
    g = hang_a_lamp(h)
    assert g == "a"
    h.press("ctrl+s")
    saved = json.loads(doc.source.path.read_text(encoding="utf-8"))
    assert saved["ceiling"]["rows"][2][4] == "a"
    assert sum(ch != "." for r in saved["ceiling"]["rows"] for ch in r) == 1
    assert saved["ceiling"]["legend"] == {"a": {"kind": "lamp", "light": 5}}
    assert saved["rows"] == rows
    S.Map.model_validate(saved)


def test_a_preset_edited(data):
    """The ceiling panel edits the selected light: a fire has no blink tick; a lamp's blink, colour, remove."""
    h = editor(data)
    doc = open_map(h, "Night Alley")
    hang_a_lamp(h)
    h.click("cl-blink")
    h.set_field("cl-color", "#00ff88")
    assert LY.ceiling_legend(doc.data)["a"] == {"kind": "lamp", "light": 5, "blink": True, "color": "#00ff88"}
    h.pick("cl-kind", "fire")
    assert LY.ceiling_legend(doc.data)["a"] == {"kind": "fire", "light": 5, "color": "#00ff88"}
    assert h.find("cl-blink").style.get("display") == "none"
    h.click("cl-remove")
    assert LY.ceiling_legend(doc.data) == {} and "a" not in "".join(doc.data["ceiling"]["rows"])


def test_shown_only_on_its_layer(data):
    """Scenario "Shown only on its layer": on the cells layer no ceiling glyph is drawn over the map; on the ceiling
    layer it is."""
    h = editor(data)
    open_map(h, "Night Alley")
    before = h.find("painter").text.plain
    hang_a_lamp(h)
    assert h.find("painter").text.plain != before  # the ceiling layer draws the lamp's glyph
    assert "a " in h.find("painter").text.plain
    h.click("layer-cells")
    assert h.find("painter").text.plain == before


def test_nothing_left(data):
    """Scenario "Nothing left": every ceiling glyph erased and the map saved: no `ceiling` key in the file."""
    h = editor(data)
    doc = open_map(h, "Night Alley")
    hang_a_lamp(h)
    h.highlight("palette", ".")
    h.press("space")
    assert "ceiling" in doc.data
    h.press("ctrl+s")
    saved = json.loads(doc.source.path.read_text(encoding="utf-8"))
    assert "ceiling" not in saved


def test_a_lamp_upstairs_in_the_editor(data):
    """Painting the ceiling on a level shown writes that level's own `ceiling` rows."""
    h = editor(data)
    doc = open_map(h, "Two Level Loft")
    h.click("layer-ceiling")
    h.click("cl-add")
    h.click("level-1")
    grid = h.presenter.maps["painter"].grid
    painter_at(h, *R.to_cell([2, 2, 1], grid))
    h.press("space")
    level = doc.data["levels"][0]
    assert level["ceiling"][2][2] == "a"
    assert all(set(r) == {"."} for r in doc.data["ceiling"]["rows"])
    S.Map.model_validate(doc.data)
