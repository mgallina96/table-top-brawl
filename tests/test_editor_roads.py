"""The editor's roads, map picker and mouse drags (the `sibling-exits-and-zone-painting` change, made on the world placer
by `world-map-canvas`), from the editor spec's scenarios: a road along the coast, a road over a door refused, the door
picked on the map, arriving where the cursor is, changed their mind, dragging the party zone, dragging a door.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford, and test_roads' coast written
into the copies (its three maps in the editor's maps folder, found by name).
"""

from __future__ import annotations

import json

import pytest
from widget_kinds import Button, Input

from fights.present.editor.mappick import MapPickPresenter as MapPickScreen
from fights.present.editor.wdform import FarMapPickPresenter as FarMapPickScreen
from editor_harness import drag, editor_app as make_app
from test_editor import data, drive, open_scenario  # noqa: F401  (fixtures)
from test_editor_worlds import enter_at, open_world, pick_option, select_at, show_map, type_in, wdoc
from test_roads import COUNTY, COVE, HARBOR, LEGEND, coast
from fight_harness import press, settled, until

HARBOR_AT, COVE_AT = 1, 2  # the coast's maps
REGION, TOWN = 0, 1  # Ashford's


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def shore(data):
    """The coast world (no road yet) beside the fixtures' Ashford, its maps by name in the editor's maps folder."""
    for name, rows in (("County", COUNTY), ("Harbor", HARBOR), ("Cove", COVE)):
        (data / "maps" / f"{name.lower()}.json").write_text(
            json.dumps({"name": name, "legend": LEGEND, "rows": rows}), encoding="utf-8"
        )
    world = coast()
    world.pop("roads")
    for m in world["maps"]:
        m["map"] = m["id"].title()
    (data / "worlds" / "coast.json").write_text(json.dumps(world), encoding="utf-8")
    return data


def named(app, cls, name):
    """A road end's widget by its old name (`endzone:0`): the presenter's `wd-endzone-0`."""
    del cls
    return app.main.query_one("#wd-" + name.replace(":", "-"))


async def open_pick(app, pilot, bid: str) -> MapPickScreen:
    """Press the details' pick button `bid` (an id, or a road end's widget name) and wait for the picker."""
    form = app.world_form
    button = form.query_one(f"#{bid}", Button) if not bid.startswith("pickend") else named(app, Button, bid)
    button.press()
    await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
    await settled(pilot)
    return app.screen


# =========================================================================== roads in the world form


def test_a_road_along_the_coast(shore):
    path = shore / "worlds" / "coast.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot, "The Coast")
        form = app.world_form
        placer = await show_map(app, pilot, HARBOR_AT)
        await press(pilot, "r")
        await enter_at(pilot, placer, (19, 4))
        await enter_at(pilot, placer, (19, 6))
        await pick_option(app, pilot, FarMapPickScreen, "cove")
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
        await enter_at(pilot, app.screen.view, (0, 2))
        await enter_at(pilot, app.screen.view, (0, 4))
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen) and not app.screen.zone)
        await enter_at(pilot, app.screen.view, (1, 3))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        await type_in(pilot, form.query_one("#wd-rid", Input), "coast_road")
        await type_in(pilot, form.query_one("#wd-rname", Input), "Coast road")
        await type_in(pilot, named(app, Input, "endarrive:0"), "18,5")
        assert form.selection == ("road", "coast_road", 0)
        assert form.world_problems(doc)[0] == []
        app.action_save()
        await until(pilot, lambda: not wdoc(app, "The Coast").source.dirty)

    drive(make_app(shore), test)
    assert on_disk(path)["roads"] == [
        {
            "id": "coast_road",
            "name": "Coast road",
            "ends": [
                {"map": "harbor", "zone": [19, 4, 19, 6], "arrive": [18, 5]},
                {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]},
            ],
        }
    ]


def test_a_road_over_a_door_refused(shore):
    path = shore / "worlds" / "coast.json"
    before = path.read_text(encoding="utf-8")

    async def test(app, pilot):
        doc = await open_world(app, pilot, "The Coast")
        form = app.world_form
        form.edit(lambda d: d.__setitem__("roads", coast()["roads"]))
        await select_at(app, pilot, HARBOR_AT, (19, 4))
        assert form.selection == ("road", "coast_road", 0)
        await type_in(pilot, named(app, Input, "endzone:0"), "2,1,4,3")
        error = "roads: coast_road: end 1 overlaps entry bar_door on harbor"
        assert error in form.world_problems(doc)[0]
        assert any(error in e for e in app.blocking_errors())
        app.action_save()
        await settled(pilot)
        assert doc.source.dirty

    drive(make_app(shore), test)
    assert path.read_text(encoding="utf-8") == before


# =========================================================================== picking on the map


def test_the_door_picked_on_the_map(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, TOWN, (3, 2))
        screen = await open_pick(app, pilot, "wd-pickezone")
        assert screen.data["name"] == "Ashford Town" and screen.marks[0].label == "The Anchor → place anchor"
        await enter_at(pilot, screen.view, (3, 2))
        await enter_at(pilot, screen.view, (4, 3))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert app.world_form.query_one("#wd-ezone", Input).value == "3,2,4,3"
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    assert on_disk(path)["maps"][TOWN]["entries"][0]["zone"] == [3, 2, 4, 3]


def test_arriving_where_the_cursor_is(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, REGION, (10, 3))
        form = app.world_form
        assert form.selection == ("entry", "to_town")
        await type_in(pilot, form.query_one("#wd-earrive", Input), "2,8")
        screen = await open_pick(app, pilot, "wd-pickearrive")
        assert screen.data["name"] == "Ashford Town" and screen.view.cursor == (2, 8)
        await enter_at(pilot, screen.view, (1, 8))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert form.query_one("#wd-earrive", Input).value == "1,8"
        assert app.world.data["maps"][REGION]["entries"][0]["arrive"] == [1, 8]

    drive(make_app(data), test)


def test_changed_their_mind(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, TOWN, (3, 2))
        screen = await open_pick(app, pilot, "wd-pickezone")
        await enter_at(pilot, screen.view, (5, 5))
        assert screen.view.anchor == (5, 5)
        await press(pilot, "escape")
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert app.world_form.query_one("#wd-ezone", Input).value == "3,2,3,2"
        assert app.world.data["maps"][TOWN]["entries"][0]["zone"] == [3, 2, 3, 2]

    drive(make_app(data), test)


# =========================================================================== dragging a zone


def test_dragging_the_party_zone(data):
    path = data / "scenarios" / "dogs_in_the_alley.json"

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "y")
        await drag(pilot, p, (2, 2), (4, 3))
        assert doc.data["party_zone"] == [2, 2, 4, 3] and not p.zoning
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert on_disk(path)["party_zone"] == [2, 2, 4, 3]


def test_dragging_a_door(data):
    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, TOWN, (3, 2))
        screen = await open_pick(app, pilot, "wd-pickezone")
        await drag(pilot, screen.view, (4, 3), (3, 2))
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        assert app.world_form.query_one("#wd-ezone", Input).value == "3,2,4,3"

    drive(make_app(data), test)


def test_a_click_outside_zone_marking_still_moves(data):
    """Releasing on the cell pressed is a click; with no zone being marked the placer takes no drag at all."""

    async def test(app, pilot):
        await open_scenario(app, pilot, "Dogs in the Alley")
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await drag(pilot, p, (2, 2), (4, 3))
        assert p.pressed is None and not p.dragged and not p.zoning

    drive(make_app(data), test)
