"""The world form's placer (the `world-map-canvas` change), from the world-placer spec's scenarios: what it draws, marking
a zone, places, maps, roads and groups made on the map, the start, selecting and the details, renames, re-marking and
removing, the unplaced, going down and up the tree.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford (region with `to_town`, town with
`bar_door` into the place `anchor`), its maps Ashford Region and Ashford Town; Wolves in the Park given a party zone
(test_editor_roam's `woods`).
"""

from __future__ import annotations

import json

from widget_kinds import Button, Input, OptionList

from fights.present.editor.cpform import StepScenarioPickPresenter as StepScenarioPickScreen
from fights.present.editor.mappick import MapPickPresenter as MapPickScreen
from fights.present.editor.mappick import mark_cells
from fights.present.editor.mappick import mark_numbers
from fights.present.editor.worlds import NO_FILE
from fights.present.editor.wdform import FarMapPickPresenter as FarMapPickScreen
from fights.present.editor.wdform import MapFilePickPresenter as MapFilePickScreen
from editor_harness import editor_app as make_app
from test_editor import data, drive, notes  # noqa: F401  (fixtures)
from test_editor_roam import woods  # noqa: F401  (fixture)
from test_editor_worlds import drag_on, enter_at, open_world, pick_option, show_map, type_in, wdoc
from fight_harness import press, settled, until

REGION, TOWN = 0, 1


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


def list_rows(app, lid: str = "#wd-things") -> list[str]:
    ol = app.world_form.query_one(lid, OptionList)
    return [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]


def town_entries(app):
    return app.world.data["maps"][TOWN]["entries"]


async def make_dogs(app, pilot, cell) -> None:
    """P on the town at `cell` (one-cell zone), Dogs in the Alley picked."""
    await press(pilot, "p")
    await enter_at(pilot, app.world_form.placer, cell)
    await enter_at(pilot, app.world_form.placer, cell)
    await pick_option(app, pilot, StepScenarioPickScreen, "dogs_in_the_alley")


# =========================================================================== the placer draws the map shown


def test_the_town_on_the_placer(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, TOWN)
        assert placer.grid["name"] == "Ashford Town"
        assert placer.marks[0].zone == [3, 2, 3, 2] and (3, 2) in mark_cells(placer.marks)
        assert mark_numbers(placer.marks)[3, 2][0] == "1 "
        assert list_rows(app) == ["1 The Anchor → place anchor"]

    drive(make_app(data), test)


def test_the_start_on_the_region(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, REGION)
        assert placer.start == (4, 6)
        assert "@@" in str(placer.render())
        assert placer.marks[0].zone == [10, 3, 12, 5]
        assert list_rows(app)[0] == "1 To town → map town"

    drive(make_app(data), test)


def test_a_map_with_no_file_yet(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        app.world_form.query_one("#wd-madd", Button).press()
        await until(pilot, lambda: app.world_form.at_map == 2)
        placer = app.world_form.placer
        assert placer.grid is None
        assert NO_FILE in str(placer.render())

    drive(make_app(data), test)


# =========================================================================== marking a zone


def test_changed_their_mind_marking(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        before = json.dumps(app.world.data)
        placer = await show_map(app, pilot, TOWN)
        await press(pilot, "p")
        assert placer.marking is not None
        await enter_at(pilot, placer, (6, 6))
        assert placer.anchor == (6, 6)
        await press(pilot, "escape")
        assert placer.marking is None and app.world_form.making is None
        assert json.dumps(app.world.data) == before

    drive(make_app(data), test)


# =========================================================================== making places, maps, roads, groups


def test_dogs_in_the_back_street(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await show_map(app, pilot, TOWN)
        await make_dogs(app, pilot, (6, 6))
        assert app.world_form.selection == ("entry", "dogs_in_the_alley_door")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    saved = on_disk(path)
    assert saved["places"][-1] == {
        "id": "dogs_in_the_alley",
        "name": "Dogs in the Alley",
        "scenario": "dogs_in_the_alley",
    }
    assert saved["maps"][TOWN]["entries"][-1] == {
        "id": "dogs_in_the_alley_door",
        "name": "Dogs in the Alley",
        "zone": [6, 6, 6, 6],
        "to": {"place": "dogs_in_the_alley"},
    }


def test_the_same_scenario_twice(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        await show_map(app, pilot, TOWN)
        await make_dogs(app, pilot, (6, 6))
        await make_dogs(app, pilot, (8, 6))
        assert [p["id"] for p in app.world.data["places"]][-1] == "dogs_in_the_alley_2"
        assert town_entries(app)[-1]["id"] == "dogs_in_the_alley_2_door"
        assert town_entries(app)[-1]["to"] == {"place": "dogs_in_the_alley_2"}

    drive(make_app(data), test)


def test_no_scenario_picked(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        before = json.dumps(app.world.data)
        placer = await show_map(app, pilot, TOWN)
        await press(pilot, "p")
        await enter_at(pilot, placer, (6, 6))
        await enter_at(pilot, placer, (6, 6))
        await until(pilot, lambda: isinstance(app.screen, StepScenarioPickScreen))
        await press(pilot, "escape")
        await until(pilot, lambda: not isinstance(app.screen, StepScenarioPickScreen))
        assert json.dumps(app.world.data) == before and app.world_form.making is None

    drive(make_app(data), test)


def test_an_alley_off_the_region(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await show_map(app, pilot, REGION)
        await press(pilot, "m")
        await drag_on(app, pilot, (2, 2), (3, 3))
        await pick_option(app, pilot, MapFilePickScreen, "alley.json")
        assert app.world_form.selection == ("entry", "to_night_alley")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    saved = on_disk(path)
    assert saved["maps"][-1] == {"id": "night_alley", "map": "alley.json", "turn": 1, "entries": []}
    assert saved["maps"][REGION]["entries"][-1] == {
        "id": "to_night_alley",
        "name": "Night Alley",
        "zone": [2, 2, 3, 3],
        "to": {"map": "night_alley"},
    }


def test_out_of_town_by_the_west_gate(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, TOWN)
        await press(pilot, "r")
        await enter_at(pilot, placer, (0, 8))
        await enter_at(pilot, placer, (0, 8))
        await pick_option(app, pilot, FarMapPickScreen, "region")
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
        assert app.screen.data["name"] == "Ashford Region" and app.screen.zone
        await enter_at(pilot, app.screen.view, (14, 1))
        await enter_at(pilot, app.screen.view, (14, 2))
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen) and not app.screen.zone)
        await enter_at(pilot, app.screen.view, (13, 1))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert app.world_form.selection == ("road", "road", 0)
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    assert on_disk(path)["roads"] == [
        {
            "id": "road",
            "name": "Ashford Town to Ashford Region",
            "ends": [
                {"map": "town", "zone": [0, 8, 0, 8], "arrive": [0, 8]},
                {"map": "region", "zone": [14, 1, 14, 2], "arrive": [13, 1]},
            ],
        }
    ]


def test_no_far_map(data):
    app = make_app(data)
    seen = notes(app)

    async def test(app, pilot):
        await open_world(app, pilot)
        app.world_form.edit(lambda d: d["maps"].pop(TOWN))
        await settled(pilot)
        placer = await show_map(app, pilot, REGION)
        await press(pilot, "r")
        assert placer.marking is None
        assert "A road needs another map with a file" in seen

    drive(app, test)


def test_wolves_in_the_hills(woods):
    path = woods / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await show_map(app, pilot, REGION)
        await press(pilot, "g")
        await drag_on(app, pilot, (5, 2), (8, 4))
        await pick_option(app, pilot, StepScenarioPickScreen, "wolves_in_the_park")
        assert app.world_form.selection == ("group", "wolves_in_the_park")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(woods), test)
    assert on_disk(path)["maps"][REGION]["groups"][-1] == {
        "id": "wolves_in_the_park",
        "name": "Wolves in the Park",
        "scenario": "wolves_in_the_park",
        "home": [5, 2, 8, 4],
    }


def test_starting_further_west(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, REGION)
        placer.cursor = (2, 7)
        await press(pilot, "s")
        assert app.world.data["start"] == {"map": "region", "at": [2, 7]}
        assert placer.start == (2, 7)
        assert app.world_form.query_one("#wd-at", Input).value == "2,7"

    drive(make_app(data), test)


# =========================================================================== selecting and the details


def test_the_anchor_selected(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, TOWN)
        await enter_at(pilot, placer, (3, 2))
        form = app.world_form
        assert form.selection == ("entry", "bar_door")
        assert form.query_one("#wd-eid", Input).value == "bar_door"
        assert form.query_one("#wd-ezone", Input).value == "3,2,3,2"
        assert form.query_one("#wd-pid", Input).value == "anchor"
        assert str(form.query_one("#wd-scenario", Button).label) == "Bar Brawl"
        assert form.query_one("#wd-win", Input).value == "The rat is gone and the landlord pours a round."
        assert form.query_one("#wd-placebox").display and not form.query_one("#wd-keys").display

    drive(make_app(data), test)


def test_renaming_the_bar(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, TOWN)
        await enter_at(pilot, placer, (3, 2))
        await type_in(pilot, app.world_form.query_one("#wd-pid", Input), "rusty_anchor")
        assert app.world_form.selection == ("entry", "bar_door")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    saved = on_disk(path)
    assert saved["places"][0]["id"] == "rusty_anchor"
    assert saved["maps"][TOWN]["entries"][0]["to"] == {"place": "rusty_anchor"}


def test_renaming_the_town(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await show_map(app, pilot, TOWN)
        await type_in(pilot, app.world_form.query_one("#wd-mid", Input), "ashford")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    assert on_disk(path)["maps"][REGION]["entries"][0]["to"] == {"map": "ashford"}


def test_a_door_and_a_pack_on_one_cell(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        form = app.world_form
        placer = await show_map(app, pilot, TOWN)
        pack = {"id": "rats", "name": "the rats", "scenario": "bar_brawl", "home": [2, 1, 5, 3]}
        form.on_map(lambda m: m.setdefault("groups", []).append(pack), rows=True)
        await settled(pilot)
        await enter_at(pilot, placer, (3, 2))
        assert form.selection == ("entry", "bar_door")
        await enter_at(pilot, placer, (3, 2))
        assert form.selection == ("group", "rats")
        assert form.query_one("#wd-groupbox").display and form.query_one("#wd-gid", Input).value == "rats"

    drive(make_app(data), test)


# =========================================================================== re-marking and removing


def test_the_door_moved(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        placer = await show_map(app, pilot, TOWN)
        await enter_at(pilot, placer, (3, 2))
        await press(pilot, "z")
        await drag_on(app, pilot, (3, 1), (4, 1))
        assert town_entries(app)[0]["zone"] == [3, 1, 4, 1]
        assert app.world_form.selection == ("entry", "bar_door")

    drive(make_app(data), test)


async def take_the_door_off(app, pilot):
    placer = await show_map(app, pilot, TOWN)
    await enter_at(pilot, placer, (3, 2))
    await press(pilot, "delete")
    return placer


def test_the_door_taken_off_the_map(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        await take_the_door_off(app, pilot)
        assert town_entries(app) == []
        assert [p["id"] for p in app.world.data["places"]] == ["anchor"]
        assert any(row.startswith("place anchor") for row in list_rows(app, "#wd-unplaced"))

    drive(make_app(data), test)


def test_the_anchor_placed_again(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        form = app.world_form
        placer = await take_the_door_off(app, pilot)
        form.select(None)
        await settled(pilot)
        ol = form.query_one("#wd-unplaced", OptionList)
        ol.highlighted = [o.id for o in ol.options].index("place:anchor")
        await until(pilot, lambda: form.selection == ("place", "anchor"))
        placer.focus()
        await settled(pilot)
        await press(pilot, "z")
        await enter_at(pilot, placer, (6, 6))
        await enter_at(pilot, placer, (6, 6))
        assert town_entries(app) == [
            {"id": "anchor_door", "name": "The Anchor", "zone": [6, 6, 6, 6], "to": {"place": "anchor"}}
        ]
        assert list_rows(app, "#wd-unplaced") == []
        assert form.selection == ("entry", "anchor_door")

    drive(make_app(data), test)


def test_gone_for_good(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        form = app.world_form
        await take_the_door_off(app, pilot)
        assert form.selection == ("place", "anchor")  # the place it led to, now unplaced
        form.query_one("#wd-premove", Button).press()
        await until(pilot, lambda: not app.world.data["places"])
        assert form.selection is None

    drive(make_app(data), test)


# =========================================================================== down and up the tree


def test_into_town_and_back(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        form = app.world_form
        placer = await show_map(app, pilot, REGION)
        await enter_at(pilot, placer, (10, 3))
        assert form.selection == ("entry", "to_town")
        await press(pilot, ">")
        assert form.wmap()["id"] == "town"
        await press(pilot, "<")
        assert form.wmap()["id"] == "region" and form.selection == ("entry", "to_town")

    drive(make_app(data), test)
