"""Money and containers on the screens (the money-and-loot change): looting a till on the fight screen, the purse on
the world screen, a container in the editor's object form. The rules are tested in tests/test_money.py."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, Static

from conftest import ScriptedDice
from fights.engine import resolve as R
from test_editor import data, drive as drive_editor, make_app  # noqa: F401  (fixtures)
from test_editor_records import obj_row, objects_file, open_object, problems_text
from test_fight import choose, drive, duo  # noqa: F401  (fixtures)
from test_campaign_screens import argv, scripted
from test_peace_screens import door, quit_app
from fights import fight as F
from tui import press, settled, until

MONEY = {"name": "money", "tags": ["light", "stackable", "money"], "weight": 1, "bundle": 100}


@pytest.mark.tui_fight
def test_looting_a_till_on_the_fight_screen(duo, fight):
    till = {"name": "till", "tags": ["bulky", "container"], "contents": [dict(MONEY, count=80)]}
    fight.set_ground([till])
    shown = {}

    async def t(app, pilot):
        await choose(app, pilot, "loot")
        sel = app.query_one("#pool")
        shown["items"] = [(v, str(label)) for v, label in sel.items]
        app.action_act()
        await settled(pilot)
        shown["pack"] = R.pack_of(app.by_id("A"))
        shown["till"] = fight.state.ground[0]["contents"]

    drive(duo, t, init=(5, 5), rng=ScriptedDice())
    assert shown["items"] == [("c0:0", "till: 80 coins")]
    assert shown["pack"] == [dict(MONEY, count=80)] and shown["till"] == []


@pytest.mark.tui_fight
def test_a_locked_till_is_tried_first(duo, fight):
    till = {"name": "till", "tags": ["bulky", "container"], "contents": [], "lock": {"stat": "TEC", "dc": 2}}
    fight.set_ground([till])
    shown = {}

    async def t(app, pilot):
        await choose(app, pilot, "unlock")
        shown["items"] = [str(label) for _, label in app.query_one("#pool").items]
        app.action_act()
        await settled(pilot)
        shown["till"] = fight.state.ground[0]

    drive(duo, t, init=(5, 5), rng=ScriptedDice({"lock_check": 5}))
    assert shown["items"] == ["till (locked)"] and "lock" not in shown["till"]


@pytest.mark.tui_fight
def test_the_partys_money(monkeypatch, tmp_path):
    chron = door(tmp_path)
    for fid, n in (("aida_grassi", 30), ("zoie_ross", 12)):
        st = chron.fresh(fid)
        chron.state["status"][fid] = dict(st, pack=[dict(MONEY, count=n)])
    shown = {}

    async def look(app, pilot):
        app.chron.state["status"].update(chron.state["status"])
        app.draw()
        await settled(pilot)
        shown["info"] = str(app.query_one("#worldinfo", Static).render())
        shown["party"] = [str(app.query_one("#party").get_option_at_index(i).prompt) for i in range(2)]
        await quit_app(app, pilot)

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "Purse: 42 coins" in shown["info"]
    assert "30 coins" in shown["party"][0] and "12 coins" in shown["party"][1]


@pytest.mark.tui_editor
def test_a_container_in_the_object_form(data):  # noqa: F811  the fixture
    async def test(app, pilot):
        doc = await open_object(app, pilot, "till")
        assert obj_row(app, "lock.dc").query_one(Input).value == "7"
        assert obj_row(app, "lock.stat").query_one(Select).value == "TEC|STR"
        obj_row(app, "contents").query_one(Input).value = "money, bandage"
        await until(pilot, lambda: [o["name"] for o in doc.obj.get("contents") or []] == ["money", "bandage"])
        obj_row(app, "lock.stat").query_one(Select).clear()
        await until(pilot, lambda: "lock" not in doc.obj)
        assert obj_row(app, "lock.dc").query_one(Input).value == ""
        assert "no problems" in problems_text(app)
        obj_row(app, "contents").query_one(Input).value = ""
        await until(pilot, lambda: doc.obj.get("contents") == [])  # a container always holds a list
        assert "no problems" in problems_text(app)
        await press(pilot, "ctrl+s")
        await settled(pilot)

    drive_editor(make_app(data), test)
    saved = next(o for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"] if o["name"] == "till")
    assert saved == {"name": "till", "tags": ["bulky", "container"], "contents": []}
