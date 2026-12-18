"""Roaming groups on the world screen (WorldApp), from the roaming-encounters spec: what each view shows, a group met
from the world screen and its fight from the loop.

The world is test_roam's county in tmp_path; the chronicle is started by the engine in tmp_path's logs folder, the DM
puts the party and the wolves where a test needs them, and the world screen is resumed through fight.main()."""

from __future__ import annotations

import copy

import pytest

from fights.present.world.place import PlaceFight
from fights.present.world.screen import WorldScreen
from fights.present.world import text as PW_TEXT
from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from loop_scripts import argv, text_of, win_step, world_scripted
from test_roam import ZOIE, county, fix, one, world_file
from fight_harness import press, settled


def chronicle(tmp_path, data: dict, cell, **tokens) -> W.Chronicle:
    world = W.load_world(world_file(tmp_path, data))
    folder = tmp_path / "logs" / "2026-11-03_201500_chronicle"
    chron = W.Chronicle.start(folder, world, [C.entry(ZOIE, paths.DATA)], seed=1)
    groups = copy.deepcopy(chron.state["groups"])
    for tid, at in tokens.items():
        groups["county"][tid]["cell"] = list(at)
    fix(chron, at={"map": "county", "cell": list(cell)}, groups=groups)
    return chron


def test_out_there_in_the_dark(monkeypatch, tmp_path):
    chron = chronicle(tmp_path, county(one()), (6, 2), wolves=(10, 2))  # the county's sight is 2: four cells away
    shown = {}

    async def look(app, pilot):
        shown["player"] = PW_TEXT.world_map_text(app.chron, tileset=app.tileset).plain, text_of(app, "#entries")
        await press(pilot, "D")
        app.cursor = (10, 2)
        app.draw()
        await settled(pilot)
        shown["dm"] = PW_TEXT.world_map_text(app.chron, dm=True, tileset=app.tileset).plain, text_of(app, "#entries")
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    player_map, player_ways = shown["player"]
    dm_map, dm_ways = shown["dm"]
    assert "WW" not in player_map and "wolves" not in player_ways
    assert dm_map.split("\n")[2][20:22] == "WW"
    assert "wolves  10,2  active" in dm_ways
    assert "the wolves (wolves, active)" in shown["info"]


def test_a_group_seen_and_named_under_the_cursor(monkeypatch, tmp_path):
    chron = chronicle(tmp_path, county(one()), (8, 2), wolves=(10, 2))
    shown = {}

    async def look(app, pilot):
        app.cursor = (10, 2)
        app.draw()
        await settled(pilot)
        shown["map"] = PW_TEXT.world_map_text(app.chron, tileset=app.tileset).plain
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["map"].split("\n")[2][20:22] == "WW"
    assert "the wolves" in shown["info"]


def test_the_wolves_catch_up(monkeypatch, tmp_path):
    """w next to the wolves: their fight opens from the loop with the words of it, a win beats the token."""
    chron = chronicle(tmp_path, county(one()), (9, 2), wolves=(10, 2))
    shown = {}

    def dice(self):
        from conftest import ScriptedDice  # noqa: PLC0415

        return ScriptedDice({"camp_cell": 1})

    monkeypatch.setattr(W.Chronicle, "next_dice", dice)

    async def wait(app, pilot):
        await press(pilot, "w")

    async def fight(app, pilot):
        shown["fight"] = type(app), text_of(app, "#log") if app.query("#log") else ""
        await win_step(app, pilot)

    async def back(app, pilot):
        shown["log"] = text_of(app, "#logtext")
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [wait, fight, back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [WorldScreen, PlaceFight, WorldScreen]
    assert "The wolves catch up with the party." in shown["log"]
    assert "The wolves won't trouble the road for a while." in shown["log"]
    again = W.Chronicle.load(chron.folder)
    assert W.tokens_of(again.state, "county")["wolves"]["state"] == "beaten"
