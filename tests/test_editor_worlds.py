"""editor.py (world-and-chronicle, world-map-canvas): the Worlds section and its form, from the editor spec's scenarios
(a new place in the town, a second way into the town refused), a world opened and saved, and New. Driven headless on
copies in tmp_path (test_editor's `data` fixture: the fixtures' worlds, maps and scenarios).

The helpers the world form's tests share live here: opening a world, typing, showing a map on the placer, Enter on a
map cell, a drag on the placer, picking in a list picker."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, OptionList, Select

from fights.ui.editor.campaigns import StepScenarioPickScreen
from test_editor import data, drive, fewer_sims, make_app, notes  # noqa: F401  (fixtures)
from tui import drag, press, settled, until

pytestmark = pytest.mark.tui_editor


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


async def show_map(app, pilot, index: int):
    """Show the world's map `index` and focus its placer (scrolled into view); returns the placer."""
    form = app.world_form
    form.query_one("#wd-map").value = str(index)
    await until(pilot, lambda: form.at_map == index)
    placer = form.placer
    placer.focus()
    form.scroll_to_widget(placer, animate=False, top=True)
    await settled(pilot)
    return placer


async def enter_at(pilot, view, cell) -> None:
    """The cursor on `cell` of a map view (the placer, a picker's map), then Enter."""
    view.cursor = cell
    view.draw()
    await press(pilot, "enter")


async def drag_on(app, pilot, a, b) -> None:
    """A mouse drag on the world placer from cell `a` to cell `b`."""
    placer = app.world_form.placer
    app.world_form.scroll_to_widget(placer, animate=False, top=True)
    await settled(pilot)
    await drag(pilot, placer, a, b)


async def pick_option(app, pilot, screen_cls, oid: str) -> None:
    """In the list picker `screen_cls` (once it is up), pick the option `oid`."""
    await until(pilot, lambda: isinstance(app.screen, screen_cls), what=screen_cls.__name__)
    ol = app.screen.query_one("#picklist", OptionList)
    ol.highlighted = ol.get_option_index(oid)
    await press(pilot, "enter")
    await until(pilot, lambda: not isinstance(app.screen, screen_cls))


async def select_at(app, pilot, index: int, cell) -> None:
    """Show map `index` and select what lies on `cell` (Enter there)."""
    placer = await show_map(app, pilot, index)
    await enter_at(pilot, placer, cell)


def test_the_worlds_section(data):
    async def test(app, pilot):
        node = app.groups["world"]
        assert str(node.label) == "Worlds" and [str(n.label) for n in node.children] == ["Ashford"]
        doc = await open_world(app, pilot)
        form = app.world_form
        assert app.mode == "world" and app.main.query_one("#forms").current == "form-world"
        assert form.query_one("#wd-name", Input).value == "Ashford"
        assert form.query_one("#wd-start", Select).value == "region"
        assert form.query_one("#wd-at", Input).value == "4,6"
        assert form.query_one("#wd-mid", Input).value == "region"
        assert form.query_one("#wd-turn", Input).value == "14"
        assert str(form.query_one("#wd-mapfile").label) == "Ashford Region"
        assert form.placer.grid["name"] == "Ashford Region" and len(form.placer.marks) == 1
        assert form.selection is None and form.query_one("#wd-keys").display
        assert not form.query("#wd-place") and not form.query("#wd-road") and not form.query("#wd-entries")
        assert json.loads(app.main.query_one("#json").text) == doc.data
        assert form.world_problems(doc)[0] == []

    drive(make_app(data), test)


def test_a_new_place_in_the_town(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        form = app.world_form
        placer = await show_map(app, pilot, 1)
        await press(pilot, "p")
        await enter_at(pilot, placer, (3, 3))
        await enter_at(pilot, placer, (3, 3))
        await pick_option(app, pilot, StepScenarioPickScreen, "dogs_in_the_alley")
        await type_in(pilot, form.query_one("#wd-pid", Input), "cellar")
        await type_in(pilot, form.query_one("#wd-eid", Input), "cellar_door")
        assert form.selection == ("entry", "cellar_door")
        assert form.world_problems(doc)[0] == []
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["places"][-1] == {"id": "cellar", "name": "Dogs in the Alley", "scenario": "dogs_in_the_alley"}
    assert saved["maps"][1]["entries"][-1] == {
        "id": "cellar_door",
        "name": "Dogs in the Alley",
        "zone": [3, 3, 3, 3],
        "to": {"place": "cellar"},
    }


def test_a_second_way_into_the_town_refused(data):
    path = data / "worlds" / "ashford.json"
    before = path.read_text(encoding="utf-8")

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        form = app.world_form
        data_now = json.loads(app.main.query_one("#json").text)
        data_now["maps"][0]["entries"].append(
            {"id": "east_road", "name": "East road", "zone": [13, 7, 13, 7], "to": {"map": "town"}}
        )
        app.main.query_one("#json").text = json.dumps(data_now)
        form.apply_world_json()
        await settled(pilot)
        assert "maps: town: reached by two entries (to_town, east_road)" in form.world_problems(doc)[0]
        assert any("reached by two entries (to_town, east_road)" in e for e in app.blocking_errors())
        app.action_save()
        await settled(pilot)
        assert doc.source.dirty

    drive(make_app(data), test)
    assert path.read_text(encoding="utf-8") == before


def test_a_new_world(data):
    async def test(app, pilot):
        app.world_form.add_world(
            {"name": "Elsewhere", "party": {"size": 1}, "start": {"map": "", "at": [1, 1]}, "maps": [], "places": []},
            data / "worlds" / "elsewhere.json",
        )
        await settled(pilot)
        assert app.mode == "world" and app.world.name == "Elsewhere" and app.world.new
        app.world_form.add_map()
        await settled(pilot)
        assert app.world.data["start"]["map"] == "map" and app.world.data["maps"][0]["id"] == "map"

    drive(make_app(data), test)
