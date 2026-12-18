"""The editor's people (npcs-and-shops): the NPC section of the world form, from the editor spec's scenarios
("Stocking up", "The outline"), plus an NPC added and removed and the stock line's round trip.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford, its place `anchor` (the bar
brawl, whose presets are the scenario's own).
"""

from __future__ import annotations

import copy
import json

from widget_kinds import Input, Select, Static

from fights.present.editor import npcs as PE_NPCS
from tavern import VINCE
from editor_harness import editor_app as make_app
from test_editor import data, drive  # noqa: F401  (fixtures)
from test_editor_worlds import open_world, type_in, wdoc
from fight_harness import settled, until


def with_vince(data):
    path = data / "worlds" / "ashford.json"
    world = json.loads(path.read_text(encoding="utf-8"))
    v = copy.deepcopy(VINCE) | {"home": {"place": "anchor", "at": [6, 7], "side": "locals"}}
    v.pop("shop")
    v.pop("sheet")
    v["creature"] = "wolf"  # the editor's copies have no fighters folder where a world looks
    world["npcs"] = [v]
    path.write_text(json.dumps(world), encoding="utf-8")
    return path


def test_the_stock_line():
    stock = PE_NPCS.parse_stock("painkillers x2; hip flask x3 daily;  ; beer bottle")
    assert stock == [
        {"object": "painkillers", "count": 2},
        {"object": "hip flask", "count": 3, "daily": True},
        {"object": "beer bottle", "count": 1},
    ]
    assert PE_NPCS.stock_text(stock) == "painkillers x2; hip flask x3 daily; beer bottle x1"


def test_stocking_up(data):
    path = with_vince(data)

    async def test(app, pilot):
        await open_world(app, pilot)
        assert app.main.query_one("#wd-nid", Input).value == "vince"
        await type_in(pilot, app.main.query_one("#wd-smoney", Input), "40")
        await type_in(pilot, app.main.query_one("#wd-sstock", Input), "painkillers x2; hip flask x3 daily")
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(make_app(data), test)
    shop = json.loads(path.read_text(encoding="utf-8"))["npcs"][0]["shop"]
    assert shop == {
        "money": 40,
        "stock": [{"object": "painkillers", "count": 2}, {"object": "hip flask", "count": 3, "daily": True}],
    }


def test_the_outline(data):
    with_vince(data)
    shown = {}

    async def test(app, pilot):
        await open_world(app, pilot)
        shown["outline"] = str(app.main.query_one("#wd-outline", Static).render())

    drive(make_app(data), test)
    text = shown["outline"]
    assert "start (start)" in text and "rumor" in text
    assert "Seen anything odd? → rumor" in text and "Nothing. → (end)" in text


def test_an_npc_added_and_removed(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        app.main.query_one("#wd-nadd").press()
        await settled(pilot)
        await until(pilot, lambda: app.main.query_one("#wd-nid", Input).value == "npc1")
        app.main.query_one("#wd-nattitude", Select).value = "passive"
        await settled(pilot)
        assert wdoc(app).data["npcs"][0]["attitude"] == "passive"
        assert wdoc(app).data["npcs"][0]["home"]["place"] == "anchor"
        app.main.query_one("#wd-nremove").press()
        await settled(pilot)
        assert "npcs" not in wdoc(app).data

    drive(make_app(data), test)
    assert "npcs" not in json.loads(path.read_text(encoding="utf-8"))
