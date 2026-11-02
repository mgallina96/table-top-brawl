"""editor.py (world-and-chronicle): the Worlds section and its form, from the editor spec's scenarios (a new place in
the town, a second way into the town refused), a world opened and saved, and New. Driven headless on copies in
tmp_path (test_editor's `data` fixture: the fixtures' worlds, maps and scenarios, plus a Cellar Rats scenario)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select

from fights.engine import paths
from test_editor import data, drive, fewer_sims, make_app, notes  # noqa: F401  (fixtures)
from tui import settled, until

pytestmark = pytest.mark.tui_editor


@pytest.fixture
def town(data):
    """The fixtures' Ashford, and a Cellar Rats scenario beside the fixtures' scenarios."""
    sc = json.loads((paths.DATA / "scenarios" / "bar_brawl.json").read_text(encoding="utf-8"))
    (data / "scenarios" / "cellar_rats.json").write_text(json.dumps(sc | {"name": "Cellar Rats"}), encoding="utf-8")
    return data


def wdoc(app, name="Ashford"):
    return next(d for d in app.worlds if d.name == name)


async def open_world(app, pilot, name="Ashford"):
    doc = wdoc(app, name)
    app.world_form.select_world(doc)
    await settled(pilot)
    return doc


async def type_in(pilot, box: Input, text: str) -> None:
    box.value = text
    await settled(pilot)


def entry_row(app, i: int):
    return app.main.query("#wd-entries .wdentry")[i]


def test_the_worlds_section(town):
    async def test(app, pilot):
        node = app.groups["world"]
        assert str(node.label) == "Worlds" and [str(n.label) for n in node.children] == ["Ashford"]
        doc = await open_world(app, pilot)
        assert app.mode == "world" and app.main.query_one("#forms").current == "form-world"
        assert app.main.query_one("#wd-name", Input).value == "Ashford"
        assert app.main.query_one("#wd-start", Select).value == "region"
        assert app.main.query_one("#wd-at", Input).value == "4,6"
        assert app.main.query_one("#wd-mid", Input).value == "region"
        assert app.main.query_one("#wd-turn", Input).value == "14"
        assert str(app.main.query_one("#wd-mapfile").label) == "Ashford Region"
        assert len(app.main.query("#wd-entries .wdentry")) == 1
        assert app.main.query_one("#wd-pid", Input).value == "anchor"
        assert str(app.main.query_one("#wd-scenario").label) == "Bar Brawl"
        assert json.loads(app.main.query_one("#json").text) == doc.data
        assert app.world_form.world_problems(doc)[0] == []

    drive(make_app(town), test)


def test_a_new_place_in_the_town(town):
    path = town / "worlds" / "ashford.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        form = app.world_form
        form.add_place()
        await settled(pilot)
        await type_in(pilot, app.main.query_one("#wd-pid", Input), "cellar")
        await type_in(pilot, app.main.query_one("#wd-pname", Input), "The cellar")
        form.on_place(lambda p: p.__setitem__("scenario", "cellar_rats"), rows=True)
        await settled(pilot)
        app.main.query_one("#wd-map", Select).value = "1"
        await settled(pilot)
        assert app.main.query_one("#wd-mid", Input).value == "town"
        form.add_entry()
        await settled(pilot)
        await until(pilot, lambda: len(app.main.query("#wd-entries .wdentry")) == 2)
        eid, name, zone, arrive = entry_row(app, 1).query(Input)
        await type_in(pilot, eid, "cellar_door")
        await type_in(pilot, name, "The cellar door")
        await type_in(pilot, zone, "3,3,3,3")
        entry_row(app, 1).query_one(Select).value = "place:cellar"
        await settled(pilot)
        assert form.world_problems(doc)[0] == []
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(town), test)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["places"][-1] == {"id": "cellar", "name": "The cellar", "scenario": "cellar_rats"}
    assert saved["maps"][1]["entries"][-1] == {"id": "cellar_door", "name": "The cellar door", "zone": [3, 3, 3, 3],
                                               "to": {"place": "cellar"}}


def test_a_second_way_into_the_town_refused(town):
    path = town / "worlds" / "ashford.json"
    before = path.read_text(encoding="utf-8")

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        form = app.world_form
        form.on_map(lambda m: m["entries"].append({"id": "east_road", "name": "East road", "zone": [13, 7, 13, 7],
                                                   "to": {"map": "town"}}), rows=True)
        await settled(pilot)
        assert "maps: town: reached by two entries (to_town, east_road)" in form.world_problems(doc)[0]
        assert any("reached by two entries (to_town, east_road)" in e for e in app.blocking_errors())
        app.action_save()
        await settled(pilot)
        assert doc.source.dirty

    drive(make_app(town), test)
    assert path.read_text(encoding="utf-8") == before


def test_a_new_world(town):
    async def test(app, pilot):
        app.world_form.add_world({"name": "Elsewhere", "party": {"size": 1}, "start": {"map": "", "at": [1, 1]},
                                  "maps": [], "places": []}, town / "worlds" / "elsewhere.json")
        await settled(pilot)
        assert app.mode == "world" and app.world.name == "Elsewhere" and app.world.new
        app.world_form.add_map()
        await settled(pilot)
        assert app.world.data["start"]["map"] == "map" and app.world.data["maps"][0]["id"] == "map"

    drive(make_app(town), test)
