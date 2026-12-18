"""editor.py (world-and-chronicle, world-map-canvas): the Worlds section and its form, from the editor spec's scenarios
(a new place in the town, a second way into the town refused), a world opened and saved, and New. Driven headless on
copies in tmp_path (test_editor's `data` fixture: the fixtures' worlds, maps and scenarios).

The helpers the world form's tests share live here: opening a world, typing, showing a map on the placer, Enter on a
map cell, a drag on the placer, picking in a list picker.
"""

from __future__ import annotations

import json

from widget_kinds import Input, OptionList, Select

from fights.present.editor.cpform import StepScenarioPickPresenter as StepScenarioPickScreen
from editor_harness import drag, editor_app as make_app
from fight_harness import press, settled, until
from test_editor import data, drive, fewer_sims, notes  # noqa: F401  (fixtures)
from editor_harness import tree_label, tree_labels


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
    ol.highlighted = [o.id for o in ol.options].index(oid)
    await press(pilot, "enter")
    await until(pilot, lambda: not isinstance(app.screen, screen_cls))


async def select_at(app, pilot, index: int, cell) -> None:
    """Show map `index` and select what lies on `cell` (Enter there)."""
    placer = await show_map(app, pilot, index)
    await enter_at(pilot, placer, cell)


def test_the_worlds_section(data):
    async def test(app, pilot):
        assert tree_label(app, "group:world") == "Worlds" and tree_labels(app, "group:world") == ["Ashford"]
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


# =========================================================================== web-editor (wave 7b): the world form on the presenter


def test_the_start_put_on_the_map(data):
    """web-editor, "The start put on the map": Ashford on its region, the placer's cursor on (7, 7), `s`: the start
    is the region's (7, 7) and the start field reads "7,7".
    """

    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, 0)
        placer.cursor = (7, 7)
        await press(pilot, "s")
        assert app.world.data["start"] == {"map": "region", "at": [7, 7]}
        assert app.world_form.query_one("#wd-at", Input).value == "7,7"

    drive(make_app(data), test)


def test_a_person_added(data):
    """web-editor, "A person added": `+ NPC` on Ashford: one NPC npc1, "Npc 1", at home in the place anchor, shown."""

    async def test(app, pilot):
        await open_world(app, pilot)
        app.main.query_one("#wd-nadd").press()
        await settled(pilot)
        (npc,) = app.world.data["npcs"]
        assert npc["id"] == "npc1" and npc["name"] == "Npc 1" and npc["home"]["place"] == "anchor"
        assert app.main.query_one("#wd-npcbox").display and app.main.query_one("#wd-nid", Input).value == "npc1"

    drive(make_app(data), test)


def test_a_story_added(data):
    """web-editor, "A story added": `+ arc` on Ashford: the arc arc1 on fixture_night with no places, a row per
    step of Fixture Night, alley and park first.
    """

    async def test(app, pilot):
        await open_world(app, pilot)
        app.main.query_one("#wd-aadd").press()
        await settled(pilot)
        assert app.world.data["arcs"] == [{"id": "arc1", "campaign": "fixture_night", "places": {}}]
        rows = [w.id.removeprefix("wd-arcrow-") for w in app.main.query("#wd-aplaces .wdarcplace")]
        assert rows[:2] == ["alley", "park"]

    drive(make_app(data), test)


def test_to_town_re_zoned_by_a_drag(data):
    """web-editor, "To town re-zoned by a drag": To town selected, its zone's `pick`, a drag in the picker from
    (4, 3) to (2, 2): the picker showed Ashford Region with To town numbered 1, it closed, the zone is [2, 2, 4, 3].
    """
    from fights.present.editor.mappick import MapPickPresenter as MapPickScreen  # noqa: PLC0415
    from fights.present.editor.mappick import mark_numbers  # noqa: PLC0415

    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, 0, (10, 3))
        assert app.world_form.selection == ("entry", "to_town")
        app.world_form.query_one("#wd-pickezone").press()
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
        screen = app.screen
        assert screen.data["name"] == "Ashford Region" and screen.marks[0].label.startswith("To town")
        assert mark_numbers(screen.marks)[10, 3][0] == "1 "
        await drag(pilot, screen.view, (4, 3), (2, 2))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert app.world.data["maps"][0]["entries"][0]["zone"] == [2, 2, 4, 3]

    drive(make_app(data), test)
