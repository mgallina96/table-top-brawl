"""The editor presenter's map side (`web-editor-maps`) on the harness: maps in the browser, the painter, the palette and
the legend, layers and levels, New, Copy and Delete of a map, the legend dialog.

Each test is a scenario of the `web-editor` delta (the change's specs); no app starts here: no marker.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import balance as B
from fights.engine import rating as RT
from fights.engine import schema as S
from fights.present import events as EV
from fights.present import kit as K
from fights.present.editor import maps as MP
from fights.present.editor import presenter as EP
from fights.present.editor import records as PR
from fights.present.editor import tree as TR
from fights.present.editor.legend import LegendDetail
from fights.present.editor.mapform import NewMapPresenter
from present import Harness
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter import make_model

SIZE = (200, 50)


@pytest.fixture(autouse=True)
def fewer_sims(monkeypatch):
    monkeypatch.setattr(B, "SIMS", 300)
    monkeypatch.setattr(B, "PEER_SIMS", 60)
    monkeypatch.setattr(RT, "DUELS", 6)
    monkeypatch.setattr(PR, "RATING_JOBS", 1)


def editor(d) -> Harness:
    return Harness(EP.EditorProgram(make_model(d)), SIZE)


def map_doc(h: Harness, name: str):
    return next(d for d in h.presenter.model.maps if d.name == name)


def open_map(h: Harness, name: str):
    """The map `name` opened from the tree (its node highlighted)."""
    doc = map_doc(h, name)
    h.tree_to("tree", TR.doc_id("map", doc))
    assert h.presenter.model.mode == "map" and h.presenter.model.map is doc
    return doc


def painter_at(h: Harness, x: int, y: int) -> None:
    """The painter focused, its cursor on (x, y)."""
    h.presenter.focused = "painter"
    h.presenter.maps["painter"].cursor = (x, y)


def pick_glyph(h: Harness, g: str) -> None:
    h.highlight("palette", g)


def marked(h: Harness, doc) -> bool:
    """Whether the map's node shows the unsaved `*` and the title counts it."""
    return doc.source.rel in h.presenter.model.unsaved()


# ---------------------------------------------------------------------- maps in the browser


def test_a_maps_form_in_the_shell(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    assert h.find("forms").current == "form-map"
    assert isinstance(h.find("painter"), K.Map)
    assert h.find("map-name").value == "Night Alley"
    stats = h.presenter.stats.plain
    assert stats.startswith("Night Alley") and "Size 32x12" in stats
    assert h.presenter.cursors["tree"] == TR.doc_id("map", doc)
    assert h.presenter.sub_title == f"map: {doc.source.rel}"


def test_an_outline_on_night_alley(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    pick_glyph(h, "#")
    painter_at(h, 2, 2)
    h.press("o")
    assert h.text("map-status").endswith("outline from 2,2: o again to apply, Esc to drop")
    h.presenter.maps["painter"].cursor = (4, 4)
    h.press("o")
    rows = doc.data["rows"]
    assert [r[2:5] for r in rows[2:5]] == ["###", "#.#", "###"]
    assert marked(h, doc)


def test_undo_and_redo_of_a_fill(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    before = list(doc.data["rows"])
    pick_glyph(h, "#")
    painter_at(h, 5, 6)
    h.press("r")
    h.presenter.maps["painter"].cursor = (7, 7)
    h.press("r")
    assert doc.data["rows"] != before
    h.press("ctrl+z")
    assert doc.data["rows"] == before
    assert not marked(h, doc)
    h.press("ctrl+y")
    assert all(doc.data["rows"][y][x] == "#" for y in (6, 7) for x in (5, 6, 7))


def test_the_eyedropper(data):
    h = editor(data)
    open_map(h, "Night Alley")
    painter_at(h, 1, 1)
    h.press("e")
    assert h.presenter.map_area.glyph == "t"
    palette = h.find("palette")
    assert palette.options[palette.highlighted].id == "t"
    assert h.find("lg-cost").value == "2"


def test_a_click_paints(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    pick_glyph(h, "#")
    h.presenter.focused = "painter"
    h.report("painter", 60, 20)  # the painter's size, as the browser reports it
    state = h.presenter.maps["painter"]
    h.map_click("painter", (6, 4))
    assert doc.data["rows"][4][6] == "#"
    assert state.cursor == (6, 4)


# ---------------------------------------------------------------------- the palette and the legend


def test_a_cost_changed(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    pick_glyph(h, "t")
    h.set_field("lg-cost", "3")
    assert doc.data["legend"]["t"]["cost"] == 3
    h.set_field("lg-cost", "")
    assert "cost" not in doc.data["legend"]["t"]


def test_a_taken_glyph(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    rows = list(doc.data["rows"])
    pick_glyph(h, "t")
    h.set_field("lg-glyph", "#")
    assert h.notifications[-1][0] == '`#` is already "the wall"'
    assert h.find("lg-glyph").value == "t"
    assert doc.data["rows"] == rows


def test_the_pressure_plates_effects(data):
    h = editor(data)
    doc = open_map(h, "The Bar")
    unsaved = len(h.presenter.model.unsaved())
    pick_glyph(h, "p")
    h.click("lg-more")
    dialog = h.presenter
    assert isinstance(dialog, LegendDetail)
    assert len(dialog.rows) == 1
    row = dialog.rows[0]
    assert (row["when"], row["once"], row["stat"], row["dc"], row["damage"]) == ("enter", True, "AGI", "7", "1d6")
    assert [c["cond"] for c in row["conds"]] == ["prone"]
    assert h.find("ld-spent").value == "a sprung trap"
    h.click("ld-cancel")
    assert h.presenter is not dialog
    assert len(h.presenter.model.unsaved()) == unsaved
    assert doc.data["legend"]["p"]["spent_name"] == "a sprung trap"


# ---------------------------------------------------------------------- layers and levels


def test_a_risk_digit(data):
    h = editor(data)
    doc = open_map(h, "Ashford Region")
    assert "risk" not in doc.data
    h.click("layer-risk")
    painter_at(h, 2, 2)
    h.press("3")
    risk = doc.data["risk"]
    assert len(risk) == 10 and all(len(r) == 16 for r in risk)
    assert risk[2][2] == "3"
    assert sum(ch != "." for r in risk for ch in r) == 1
    assert h.text("map-status").split("   ")[1].startswith("risk 30%")


def test_a_level_added(data):
    h = editor(data)
    doc = open_map(h, "Two Level Loft")
    h.click("lv-add")
    lv = doc.data["levels"][-1]
    assert lv["name"] == "Level 2"
    lg = doc.data["legend"]
    assert all(lg[g].get("open") is True for r in lv["rows"] for g in r)
    assert h.presenter.maps["painter"].level == len(doc.data["levels"])


# ---------------------------------------------------------------------- New, Copy, Delete


def test_a_new_map(data):
    h = editor(data)
    before = {p.name for p in (data / "maps").rglob("*.json")}
    h.tree_to("tree", TR.group_id("map"))
    h.press("ctrl+n")
    dialog = h.presenter
    assert isinstance(dialog, NewMapPresenter)
    h.set_field("newmap-name", "Back Lot")
    assert h.find("newmap-w").value == "20" and h.find("newmap-h").value == "15"
    assert h.find("newmap-walls").value is True
    h.click("newmap-create")
    doc = map_doc(h, "Back Lot")
    assert h.presenter.model.map is doc and doc.new
    assert len(doc.data["rows"]) == 15 and len(doc.data["rows"][0]) == 20
    assert doc.data["rows"][0] == "#" * 20
    assert marked(h, doc)
    assert {p.name for p in (data / "maps").rglob("*.json")} == before


def test_a_map_too_small_for_walls(data):
    h = editor(data)
    h.tree_to("tree", TR.group_id("map"))
    h.press("ctrl+n")
    h.set_field("newmap-name", "Closet")
    h.set_field("newmap-w", "2")
    h.click("newmap-create")
    assert isinstance(h.presenter, NewMapPresenter)
    assert h.text("newmap-error") == "Walls around need at least 3x3."


def test_a_map_a_scenario_uses(data):
    h = editor(data)
    doc = open_map(h, "Night Alley")
    h.click("delete")
    q = h.presenter
    assert isinstance(q, EP.ConfirmPresenter)
    assert q.question == (
        f"Delete the map 'Night Alley' ({doc.source.rel})? Dogs in the Alley names it: its lint will show the error. "
        "(Nothing is deleted until ctrl+s.)"
    )
    assert (h.find("yes").label, h.find("no").label) == ("Delete", "Cancel")
    h.click("no")
    assert doc in h.presenter.model.maps


def test_a_fresh_interpreter_paints_a_map(data):
    """Scenario "A fresh interpreter paints a map": no Textual module loaded."""
    import subprocess
    import sys

    code = f"""
import sys, json
from pathlib import Path
sys.path.insert(0, "tests")
from fights.present.editor import presenter as EP, tree as TR
from fights.present.editor.model import EditorModel
from present import Harness
d = Path({str(data)!r})
m = EditorModel(d / "common_actions", d / "common_creatures", d / "fighters", d / "refs" / "common_actions", d / "maps",
                scenarios=d / "scenarios", objects=d / "objects", tilesets=d / "tiles", logs=d / "logs",
                tournaments=d / "tournaments", campaigns=d / "campaigns", worlds=d / "worlds")
h = Harness(EP.EditorProgram(m), (200, 50))
doc = next(x for x in m.maps if x.name == "Night Alley")
h.tree_to("tree", TR.doc_id("map", doc))
h.highlight("palette", "#")
h.presenter.focused = "painter"
h.presenter.maps["painter"].cursor = (2, 2)
h.press("space")
h.press("ctrl+s")
print(json.dumps([doc.source.path.read_text(encoding="utf-8"), [n for n in sys.modules if n.startswith("textual")]]))
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    text, mods = json.loads(out.stdout.strip().splitlines()[-1])
    assert json.loads(text)["rows"][2][2] == "#"
    assert mods == []


# ---------------------------------------------------------------------- tilesets in the browser


def open_tileset(h: Harness, name: str = "dark", tile: str | None = "wood_table"):
    """The tileset `name` opened from the tree, `tile` highlighted in its tile list."""
    doc = next(d for d in h.presenter.model.tilesets if d.name == name)
    h.tree_to("tree", TR.doc_id("tileset", doc))
    assert h.presenter.model.mode == "tileset" and h.find("forms").current == "form-tileset"
    if tile is not None:
        h.highlight("ts-tiles", tile)
        assert h.presenter.model.tile_sel == tile
    return doc


def test_a_tables_colour(data):
    """Scenario "A table's colour": `fg` set on wood_table: written, its swatch, the preview, the tree's mark."""
    h = editor(data)
    doc = open_tileset(h)
    h.set_field("tile-fg", "#aa5500")
    assert doc.data["tiles"]["wood_table"]["fg"] == "#aa5500"
    swatch = h.find("tile-fg-swatch").text
    assert str(swatch.style) == "on #aa5500"
    preview = h.find("ts-preview").text
    glyph = doc.data["tiles"]["wood_table"]["glyph"]
    at = preview.plain.index(f"{glyph}  wood_table")
    assert any(s.start <= at < s.end and "#aa5500" in str(s.style) for s in preview.spans)
    assert doc.source.rel in h.presenter.model.unsaved()
    h.presenter.focused = "ts-tiles"
    h.press("ctrl+z")  # the form's undo: back to the file, so not unsaved
    assert doc.data["tiles"]["wood_table"]["fg"] != "#aa5500" and doc.source.rel not in h.presenter.model.unsaved()


def test_a_tiles_glyph_is_two_characters(data):
    """Scenario "A tile's glyph is two characters": a third character typed is refused, as max_length=2."""
    h = editor(data)
    doc = open_tileset(h)
    assert h.find("tile-glyph").max_length == 2  # noqa: PLR2004  a cell's two characters
    h.set_field("tile-glyph", "##")
    h.presenter.handle(EV.Focused("tile-glyph"))  # a click: the cursor past the text, nothing selected
    h.press("x")
    assert h.find("tile-glyph").value == "##" and doc.data["tiles"]["wood_table"]["glyph"] == "##"


def test_a_new_tile_and_its_rename(data):
    """+ tile asks a name (every tileset by default); rename asks, confirms and follows into the maps' legends."""
    h = editor(data)
    doc = open_tileset(h)
    h.click("ts-newtile")
    h.set_field("ask-name", "pool_table")
    h.click("ask-create")
    assert "pool_table" in doc.tiles and all("pool_table" in d.tiles for d in h.presenter.model.tilesets)
    assert h.presenter.model.tile_sel == "pool_table"
    h.click("ts-renametile")
    h.set_field("ask-name", "billiards")
    h.click("ask-create")
    assert "Rename the tile 'pool_table' to 'billiards'" in h.presenter.question
    h.click("yes")
    assert "billiards" in doc.tiles and "pool_table" not in doc.tiles


def test_a_shipped_tileset_isnt_deleted(data):
    """Delete on `dark` says the shipped tilesets can't be deleted; its tiles' x on the floor tile is refused."""
    h = editor(data)
    doc = open_tileset(h, tile=None)
    h.presenter.action_delete()
    assert any("can't be deleted" in n for n, _ in h.notifications)
    h.highlight("ts-tiles", doc.data["floor"])
    h.click("ts-deltile")
    assert any("floor tile" in n for n, _ in h.notifications) and doc.data["floor"] in doc.tiles


# ---------------------------------------------------------------------- a push in the effects dialog (hard-course)


def push_dialog(when: str) -> Harness:
    """The effects dialog of a new plate entry with one effect `when`, on the harness."""
    return Harness(LegendDetail("P", {"name": "a spring plate", "tags": [], "effects": [{"when": when}]}), SIZE)


def test_a_spring_plate():
    h = push_dialog("enter")
    h.pick("ef-0-stat", "AGI")
    h.set_field("ef-0-dc", "7")
    h.set_field("ef-0-pcells", "2")
    h.pick("ef-0-pdir", "s")
    dialog = h.presenter
    assert dialog.problems() == []
    assert dialog.result()["effects"] == [
        {"when": "enter", "check": {"stat": "AGI", "dc": 7}, "push": {"cells": 2, "dir": "s"}}
    ]
    assert MP.terrain_words(dialog.result()) == "enter: AGI 7 or pushed 2 s"


def test_not_on_shoved():
    h = push_dialog("shoved")
    h.set_field("ef-0-pcells", "1")
    h.pick("ef-0-pdir", "w")
    assert S.NO_CHAINED_PUSH in h.text("ld-errors")
    h.click("ld-apply")
    assert isinstance(h.presenter, LegendDetail)  # refused: still open
