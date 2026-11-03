"""The editor's roaming groups (the `roaming-encounters` change), from the editor spec's scenario "A pack for the
woods": a map's groups in the world form, their fields, New and Delete, the lint live.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford, whose region map gets the group;
the copy of Wolves in the Park is given a party zone (an encounter's fight needs one)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Button, Input, OptionList, Select

from fights.ui.editor.campaigns import StepScenarioPickScreen
from fights.ui.editor.mappick import MapPickScreen
from fights.ui.ticks import Tick
from test_editor import data, drive, make_app  # noqa: F401  (fixtures)
from test_editor_worlds import open_world, type_in, wdoc
from tui import press, settled, until

pytestmark = pytest.mark.tui_editor


@pytest.fixture
def woods(data):
    """The editor's copies, Wolves in the Park with the party zone of its slots."""
    path = data / "scenarios" / "wolves_in_the_park.json"
    sc = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(sc | {"party_zone": [16, 1, 21, 3]}), encoding="utf-8")
    return data


def test_a_pack_for_the_woods(woods):
    path = woods / "worlds" / "ashford.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        assert app.main.query_one("#wd-mid", Input).value == "region"
        assert not app.main.query_one("#wd-groupbox").display
        app.main.query_one("#wd-gadd", Button).press()
        await until(pilot, lambda: app.main.query_one("#wd-groupbox").display)
        await type_in(pilot, app.main.query_one("#wd-gid", Input), "wolves")
        await type_in(pilot, app.main.query_one("#wd-gname", Input), "the wolves")
        await type_in(pilot, app.main.query_one("#wd-ghome", Input), "10,2,14,5")
        await type_in(pilot, app.main.query_one("#wd-gcount", Input), "2")
        await type_in(pilot, app.main.query_one("#wd-grespawn", Input), "7")
        app.main.query_one("#wd-gwhen", Select).value = "night"
        await settled(pilot)
        app.main.query_one("#wd-gscenario", Button).press()
        await until(pilot, lambda: isinstance(app.screen, StepScenarioPickScreen))
        ol = app.screen.query_one("#picklist", OptionList)
        ol.highlighted = ol.get_option_index("wolves_in_the_park")
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, StepScenarioPickScreen))
        assert str(app.main.query_one("#wd-gscenario").label) == "Wolves in the Park"
        assert not [e for e in app.world_form.world_problems(doc)[0] if "wolves" in e]
        assert "maps: region: group wolves: home overlaps entry to_town" in app.world_form.world_problems(doc)[1]
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(woods), test)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["maps"][0]["groups"] == [
        {
            "id": "wolves",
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
        doc = await open_world(app, pilot)
        form = app.world_form
        form.add_group()
        await settled(pilot)
        assert form.group()["id"] == "group"
        await type_in(pilot, app.main.query_one("#wd-gat", Input), "1,1")
        app.main.query_one("#wd-gchase", Tick).value = False
        await settled(pilot)
        assert form.group()["at"] == [1, 1] and form.group()["chase"] is False
        await type_in(pilot, app.main.query_one("#wd-gat", Input), "")
        app.main.query_one("#wd-gchase", Tick).value = True
        await settled(pilot)
        assert "at" not in form.group() and "chase" not in form.group()
        assert any("groups.scenario" in e for e in form.world_problems(doc)[0])  # no scenario yet: the lint says so
        app.main.query_one("#wd-pickhome", Button).press()
        await until(pilot, lambda: isinstance(app.screen, MapPickScreen))
        await press(pilot, "escape")
        await until(pilot, lambda: not isinstance(app.screen, MapPickScreen))
        app.main.query_one("#wd-gremove", Button).press()
        await until(pilot, lambda: not app.main.query_one("#wd-groupbox").display)
        assert "groups" not in doc.data["maps"][0]
        app.action_save()
        await settled(pilot)

    drive(make_app(woods), test)
    assert json.loads(path.read_text(encoding="utf-8")) == before
