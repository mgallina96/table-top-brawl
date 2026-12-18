"""Worlds on the fight screen: the world screen (WorldScreen), a place's fight (PlaceFight), the loop between them and the
start menu's worlds and chronicles, from the chronicles and fight-screen specs.

What fight.main() serves runs on the presenter harness through loop_scripts' `world_scripted()`: each screen of the
flow (the world screen, the place's StepFight, the party picker: the scripts' `app`) is driven by the next script.
The world is the fixtures' Ashford; a chronicle is started by the engine in tmp_path's logs
folder and walked there with its commands, then resumed through fight.main()."""

from __future__ import annotations

import pytest

from fights.present.campaign import Party
from fights.present.world.place import PlaceFight
from fights.present.world.screen import WorldScreen
from fights.present.start import runs as PS_RUNS
from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from fights.present.start import screens as PS
from fights.present.scenario import Slots
from fight_harness import settled
from loop_scripts import argv, pick, press, text_of, until, win_step, world_scripted
from test_start_menu import highlight, menu_ids

ASHFORD = paths.DATA / "worlds" / "ashford.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
PETE = {"sheet": "fighters/pete_rammer.json"}


def new_chronicle(tmp_path, picks=(AIDA, PETE)) -> W.Chronicle:
    world = W.load_world(ASHFORD)
    folder = tmp_path / "logs" / "2026-11-02_201500_chronicle"
    return W.Chronicle.start(folder, world, [C.entry(p, paths.DATA) for p in picks], seed=1)


def walk(chron: W.Chronicle, *commands: dict) -> None:
    for c in commands:
        assert chron.do(c) is None, c


def at_the_bar(tmp_path) -> W.Chronicle:
    chron = new_chronicle(tmp_path)
    moves = [(7, 6), (10, 4)]
    walk(chron, *({"op": W.MOVE, "to": list(c)} for c in moves), {"op": W.ENTER, "entry": "to_town"})
    walk(chron, {"op": W.MOVE, "to": [2, 5]}, {"op": W.MOVE, "to": [3, 2]})
    return chron


def map_lines(app) -> list[str]:
    return text_of(app, "#worldmap").split("\n")


def cell_text(app, x: int, y: int) -> str:
    return map_lines(app)[y][2 * x : 2 * x + 2]


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


# =========================================================================== the world screen


def test_the_first_look(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        await settled(pilot)
        shown["info"] = text_of(app, "#worldinfotext")
        shown["party"] = cell_text(app, 4, 6)
        shown["near"] = cell_text(app, 6, 6)
        shown["far"] = cell_text(app, 7, 6)
        shown["title"] = app.harness.program.TITLE
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [lambda app, pilot: pick(app, pilot, "Aida Grassi", "Pete Rammer"), look])
    argv(monkeypatch, tmp_path, "--world", "Ashford")
    assert F.main() == 0
    assert [type(a) for a in seen] == [Party, WorldScreen]
    assert "Ashford Region" in shown["info"] and "Day 1, day" in shown["info"] and "pace 3" in shown["info"]
    assert shown["party"] == "@@" and shown["near"].strip() and shown["far"] == "  "
    assert shown["title"] == "Brawl"
    folder = next((tmp_path / "logs").iterdir())
    assert W.Chronicle.load(folder).state["at"] == {"map": "region", "cell": [4, 6]}


def test_the_dm_looks(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    shown = {}

    async def look(app, pilot):
        shown["before"] = text_of(app, "#entries")
        await press(pilot, "D")
        shown["title"] = app.title
        shown["far"] = cell_text(app, 13, 8)
        shown["entries"] = text_of(app, "#entries")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "To town" not in shown["before"]  # not seen yet
    assert "DM view" in shown["title"] and shown["far"] != "  "
    assert "to_town" in shown["entries"] and "map town" in shown["entries"]


def test_moving_with_the_cursor_and_undo(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    shown = {}

    async def go(app, pilot):
        for _ in range(2):
            await press(pilot, "right")
        await press(pilot, "enter")
        shown["moved"] = list(app.chron.state["at"]["cell"]), text_of(app, "#worldinfo")
        await press(pilot, "u")
        shown["undone"] = list(app.chron.state["at"]["cell"]), app.message
        for _ in range(5):
            await press(pilot, "right")
        await press(pilot, "enter")
        shown["far"] = app.message
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["moved"][0] == [6, 6] and "Day 8, day" in shown["moved"][1]
    assert shown["undone"] == ([4, 6], "undone")
    assert shown["far"] == "too far: 5 steps, the party covers 3"


def test_resuming_on_the_town(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    shown = {}

    async def look(app, pilot):
        shown["info"] = text_of(app, "#worldinfo")
        shown["party"] = cell_text(app, 3, 2)
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "Ashford Town" in shown["info"] and "at 3,2" in shown["info"] and shown["party"] == "@@"


# =========================================================================== places


def test_winning_the_anchor_and_done_is_done(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    shown = {}

    async def enter(app, pilot):
        await press(pilot, "e")
        await until(pilot, lambda: isinstance(app.screen, Slots))
        await settled(pilot)
        await press(pilot, "enter")

    async def back(app, pilot):
        shown["log"] = text_of(app, "#logtext")
        await press(pilot, "e")
        shown["again"] = app.message
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [enter, win_step, back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [WorldScreen, PlaceFight, WorldScreen]
    assert "The Anchor: won" in shown["log"] and "The rat is gone and the landlord pours a round." in shown["log"]
    assert shown["again"] == "The bar is quiet now."
    again = W.Chronicle.load(chron.folder)
    assert again.state["done"] == ["anchor"] and again.state["at"] == {"map": "town", "cell": [3, 2]}


def test_quit_mid_fight(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    shown = {}

    async def enter(app, pilot):
        await press(pilot, "e")
        await until(pilot, lambda: isinstance(app.screen, Slots))
        await settled(pilot)
        await press(pilot, "enter")

    async def leave(app, pilot):
        app.sc.round = 3
        app.save_settings()
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [enter, leave])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert W.Chronicle.load(chron.folder).state["current"]["place"] == "anchor"

    async def resumed(app, pilot):
        shown["round"] = app.round_no
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [resumed])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert type(seen[0]) is PlaceFight and shown["round"] == 3


def test_nobody_left(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    walk(chron, {"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()})
    chron.open_place()
    end = {n: chron.fresh(n) | {"hp": -40} for n in chron.living()}
    chron.record_place({"side": "bar", "result": "win", "text": "x"}, end, {})
    shown = {}

    async def look(app, pilot):
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "No one is left to go on." in shown["info"]


# =========================================================================== the start menu


def test_starting_a_world(monkeypatch, tmp_path):
    shown = {}

    def menu(h):
        highlight(h, "new_world")
        shown["ids"] = menu_ids(h)
        h.press("enter")
        assert isinstance(h.presenter, PS.WorldPick)
        shown["summary"] = h.presenter.summary.plain
        h.press("enter")

    async def party(app, pilot):
        shown["party"] = (type(app.screen), app.record["name"])
        await press(pilot, "escape")

    def menu_again(h):
        shown["home"] = type(h.presenter)
        h.press("ctrl+q")

    seen = world_scripted(monkeypatch, [menu, party, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [PS.Home, Party, PS.Home]
    assert shown["ids"][-2:] == ["new_campaign", "new_world"]
    assert shown["party"] == (Party, "Ashford")
    for words in ("Ashford", "Party: 2 fighters", "Maps: 2, with 1 place", "Start: Ashford Region"):
        assert words in shown["summary"], words
    assert shown["home"] is PS.Home


def test_a_chronicle_to_resume(tmp_path):
    chron = at_the_bar(tmp_path)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"clock": 5}})  # the DM sets the clock
    assert chron.state["clock"] == 5
    run = next(r for r in PS_RUNS.saved_runs(tmp_path / "logs") if r["path"] == str(chron.folder))
    assert (run["kind"], run["name"], run["progress"]) == ("chronicle", "Ashford", "Ashford Town, day 3, night")
    assert "chronicle · Default · 2 Nov 20:15 · Ashford Town, day 3, night" in PS_RUNS.run_label(run).plain
    assert "Party: Aida Grassi, Pete Rammer" in PS_RUNS.run_detail(run).plain
