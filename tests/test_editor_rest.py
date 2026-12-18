"""Rest and risk in the editor (the `rest-and-risk` change): the map form's risk and area layers, the encounter
table as text, and the scenario placer's party zone. On test_editor's copies (`data`).
"""

from __future__ import annotations

import json

from widget_kinds import Input

from fights.present.editor import layers as PE_LAYERS
from loop_scripts import text_of
from test_editor import data, drive, make_app, open_map, open_scenario  # noqa: F401  (fixtures)
from fight_harness import click, press, settled
from editor_harness import editor_app


# =========================================================================== the editor


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_painting_risk(data):
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        assert "risk" not in doc.data
        await click(pilot, "#layer-risk")
        p = app.map_form.painter()
        p.focus()
        p.cursor = (3, 2)
        await settled(pilot)
        await press(pilot, "4")
        assert "risk 40%" in text_of(app, "#map-status")
        await press(pilot, "ctrl+z")
        assert "risk" not in doc.data
        await press(pilot, "4")
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    saved = on_disk(path)
    assert saved["risk"][2] == "...4......" and all(set(r) == {"."} for k, r in enumerate(saved["risk"]) if k != 2)
    assert "areas" not in saved


def test_an_area_table(data):
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        await open_map(app, pilot, "Arena")
        await click(pilot, "#layer-areas")
        app.main.query_one("#area-name", Input).value = "the docks"
        await settled(pilot)
        await click(pilot, "#area-add")
        table = app.main.query_one("#area-table", Input)
        table.value = "Dogs in the Alley x2"
        await settled(pilot)
        table.focus()
        await press(pilot, "enter")
        p = app.map_form.painter()
        p.focus()
        p.cursor = (5, 5)
        await settled(pilot)
        await press(pilot, "space")
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    saved = on_disk(path)
    assert saved["areas"]["legend"]["d"] == {
        "name": "the docks",
        "encounters": [{"scenario": "dogs_in_the_alley.json", "weight": 2}],
    }
    assert saved["areas"]["rows"][5][5] == "d" and "risk" not in saved


def test_a_table_as_text():
    entries, why = PE_LAYERS.parse_table(
        "Dogs in the Alley x2 night; Road Ambush", lambda n: n.lower().replace(" ", "_")
    )
    assert why is None and entries == [
        {"scenario": "dogs_in_the_alley", "weight": 2, "when": "night"},
        {"scenario": "road_ambush"},
    ]
    assert PE_LAYERS.table_text(entries, lambda s: s) == "dogs_in_the_alley x2 night; road_ambush"
    assert PE_LAYERS.parse_table("Nowhere", lambda _n: None) == ([], "no scenario 'Nowhere'")
    assert PE_LAYERS.new_area_glyph("the docks", "a") == "d" and PE_LAYERS.new_area_glyph("the docks", "d") == "a"


def test_marking_the_camp(data):
    path = data / "scenarios" / "dogs_in_the_alley.json"

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "y")
        p.cursor = (2, 2)
        await press(pilot, "enter")
        p.cursor = (4, 3)
        await press(pilot, "enter")
        assert doc.data["party_zone"] == [2, 2, 4, 3]
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert on_disk(path)["party_zone"] == [2, 2, 4, 3]

    async def clear(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "Y")
        assert "party_zone" not in doc.data
        await press(pilot, "ctrl+s")

    drive(editor_app(data), clear)
    assert "party_zone" not in on_disk(path)
