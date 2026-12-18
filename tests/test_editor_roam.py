"""The editor's roaming groups (the `roaming-encounters` change, made on the world placer by `world-map-canvas`), from
the editor spec's scenario "A pack for the woods": a map's groups made with `g` on the placer, their fields in the
details, Delete, the lint live.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford, whose region map gets the group;
the copy of Wolves in the Park is given a party zone (an encounter's fight needs one).
"""

from __future__ import annotations

import json

import pytest
from widget_kinds import Button, Input, Select

from fights.present.editor.cpform import StepScenarioPickPresenter as StepScenarioPickScreen
from fights.present.editor.mappick import MapPickPresenter as MapPickScreen
from widget_kinds import Tick
from editor_harness import editor_app as make_app
from test_editor import data, drive  # noqa: F401  (fixtures)
from test_editor_worlds import drag_on, open_world, pick_option, show_map, type_in, wdoc
from fight_harness import press, settled, until


@pytest.fixture
def woods(data):
    """The editor's copies, Wolves in the Park with the party zone of its slots."""
    path = data / "scenarios" / "wolves_in_the_park.json"
    sc = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(sc | {"party_zone": [16, 1, 21, 3]}), encoding="utf-8")
    return data


async def make_wolves(app, pilot, a, b) -> None:
    """G on the region from `a` to `b` (a drag), Wolves in the Park picked."""
    await show_map(app, pilot, 0)
    await press(pilot, "g")
    await drag_on(app, pilot, a, b)
    await pick_option(app, pilot, StepScenarioPickScreen, "wolves_in_the_park")


def test_a_pack_for_the_woods(woods):
    path = woods / "worlds" / "ashford.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        form = app.world_form
        assert not form.query_one("#wd-groupbox").display
        await make_wolves(app, pilot, (10, 2), (14, 5))
        assert form.query_one("#wd-groupbox").display
        await type_in(pilot, form.query_one("#wd-gname", Input), "the wolves")
        await type_in(pilot, form.query_one("#wd-gcount", Input), "2")
        await type_in(pilot, form.query_one("#wd-grespawn", Input), "7")
        form.query_one("#wd-gwhen", Select).value = "night"
        await settled(pilot)
        assert str(form.query_one("#wd-gscenario").label) == "Wolves in the Park"
        assert not [e for e in form.world_problems(doc)[0] if "wolves" in e]
        assert "maps: region: group wolves_in_the_park: home overlaps entry to_town" in form.world_problems(doc)[1]
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(woods), test)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["maps"][0]["groups"] == [
        {
            "id": "wolves_in_the_park",
            "name": "the wolves",
            "scenario": "wolves_in_the_park",
            "home": [10, 2, 14, 5],
            "count": 2,
            "respawn": 7,
            "when": "night",
        }
    ]


def test_a_group_s_fields_and_delete(woods):
    path = woods / "worlds" / "ashford.json"
    before = json.loads(path.read_text(encoding="utf-8"))

    async def test(app, pilot):
        await open_world(app, pilot)
        form = app.world_form
        await make_wolves(app, pilot, (2, 2), (4, 4))
        await type_in(pilot, form.query_one("#wd-gid", Input), "pack")
        assert form.selection == ("group", "pack") and form.group()["id"] == "pack"
        await type_in(pilot, form.query_one("#wd-gat", Input), "1,1")
        form.query_one("#wd-gchase", Tick).value = False
        await settled(pilot)
        assert form.group()["at"] == [1, 1] and form.group()["chase"] is False
        await type_in(pilot, form.query_one("#wd-gat", Input), "")
        form.query_one("#wd-gchase", Tick).value = True
        await settled(pilot)
        assert "at" not in form.group() and "chase" not in form.group()
        form.query_one("#wd-pickhome", Button).press()
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
        await press(pilot, "escape")
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        form.placer.focus()
        await settled(pilot)
        await press(pilot, "delete")
        assert not form.query_one("#wd-groupbox").display and form.selection is None
        assert "groups" not in app.world.data["maps"][0]
        app.action_save()
        await settled(pilot)

    drive(make_app(woods), test)
    assert json.loads(path.read_text(encoding="utf-8")) == before
