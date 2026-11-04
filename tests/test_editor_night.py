"""Night in the editor (night-that-matters): a world map's `night_sight`, an NPC's `night` and its shop's `hours` in
the world form, a preset's `night` in the scenario editor. Driven headless on test_editor's copies in tmp_path
(`data`): the fixtures' Ashford and its scenarios.
"""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select

from editor_harness import editor_app
from test_editor import data, drive, fewer_sims, make_app, open_scenario, select_entry
from test_editor_npcs import with_vince
from test_editor_worlds import open_world, type_in, wdoc
from fight_harness import press, until

__all__ = ["data", "fewer_sims"]


def test_a_lit_town(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        app.main.query_one("#wd-map", Select).value = "1"  # the town
        await until(pilot, lambda: app.main.query_one("#wd-mid", Input).value == "town")
        await type_in(pilot, app.main.query_one("#wd-nsight", Input), "3")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(editor_app(data), test)
    town = json.loads(path.read_text(encoding="utf-8"))["maps"][1]
    assert town["id"] == "town" and town["night_sight"] == 3


def test_a_sleeping_shopkeeper(data):
    path = with_vince(data)

    async def test(app, pilot):
        await open_world(app, pilot)
        assert app.main.query_one("#wd-nid", Input).value == "vince"
        app.main.query_one("#wd-nnight", Select).value = "asleep"
        app.main.query_one("#wd-shours", Select).value = "always"
        await until(pilot, lambda: (wdoc(app).data["npcs"][0].get("shop") or {}).get("hours") == "always")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(editor_app(data), test)
    vince = json.loads(path.read_text(encoding="utf-8"))["npcs"][0]
    assert vince["night"] == "asleep" and vince["shop"] == {"hours": "always"}


def test_a_preset_gone_home(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        await select_entry(app, pilot, "fighters", 1)
        assert app.main.query_one("#ent-night-line").display
        sel = app.main.query_one("#ent-night", Select)
        sel.value = "absent"
        await until(pilot, lambda: doc.data["fighters"][1].get("night") == "absent")
        sel.clear()
        await until(pilot, lambda: "night" not in doc.data["fighters"][1])
        await press(pilot, "ctrl+s")
        await select_entry(app, pilot, "slots", 0)
        assert not app.main.query_one("#ent-night-line").display  # a slot is the player's

    drive(editor_app(data), test)
