"""Worlds on the fight screen: the world screen (WorldApp), a place's fight (PlaceApp), the loop between them and the
start menu's worlds and chronicles, from the chronicles and fight-screen specs.

Every app the loop opens runs on the presenter harness through loop_scripts' `world_scripted()`: App.run() of a
PresenterApp runs its program in a Harness driven by the next script (the world screen, the place's StepFight, the
party picker are the scripts' `app`). The adapter's tests (`tui_fight`: the first look, the start menu's New world)
run the apps in Textual. The world is the fixtures' Ashford; a chronicle is started by the engine in tmp_path's logs
folder and walked there with its commands, then resumed through fight.main()."""

from __future__ import annotations

import pytest
from textual.widgets import OptionList

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from fights.ui.fight import campaign as FC
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from fights.ui.fight import world as FW
from fights.present.scenario import Slots
from fight_harness import settled
from loop_scripts import argv, pick, press, scripted, text_of, until, win_step, world_scripted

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


@pytest.mark.tui_fight
def test_the_first_look(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        await settled(pilot)
        shown["info"] = text_of(app, "#worldinfotext")
        shown["party"] = cell_text(app, 4, 6)
        shown["near"] = cell_text(app, 6, 6)
        shown["far"] = cell_text(app, 7, 6)
        shown["title"] = app.title
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [lambda app, pilot: pick(app, pilot, "Aida Grassi", "Pete Rammer"), look])
    argv(monkeypatch, tmp_path, "--world", "Ashford")
    assert F.main() == 0
    assert [type(a) for a in seen] == [FC.PartyApp, FW.WorldApp]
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
    assert [type(a) for a in seen] == [FW.WorldApp, FW.PlaceApp, FW.WorldApp]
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
    assert type(seen[0]) is FW.PlaceApp and shown["round"] == 3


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


@pytest.mark.tui_fight
def test_starting_a_world(monkeypatch, tmp_path):
    shown = {}

    async def menu(app, pilot):
        await press(pilot, "n")
        await until(pilot, lambda: isinstance(app.presenter, PS.Menu))
        ol = app.screen.query_one("#menu", OptionList)
        shown["ids"] = [ol.get_option_at_index(i).id for i in range(ol.option_count)]
        ol.highlighted = ol.get_option_index("new_world")
        await settled(pilot)
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.presenter, PS.WorldPick))
        await settled(pilot)
        shown["summary"] = app.presenter.summary.plain
        await press(pilot, "enter")

    async def party(app, pilot):
        shown["party"] = (type(app.screen), app.record["name"])
        await press(pilot, "escape")

    async def menu_again(app, pilot):
        shown["home"] = type(app.presenter)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [menu, party, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FC.PartyApp, FS.StartApp]
    assert shown["ids"][-2:] == ["new_campaign", "new_world"]
    assert shown["party"] == (FC.PartyScreen, "Ashford")
    for words in ("Ashford", "Party: 2 fighters", "Maps: 2, with 1 place", "Start: Ashford Region"):
        assert words in shown["summary"], words
    assert shown["home"] is PS.Home


def test_a_chronicle_to_resume(tmp_path):
    chron = at_the_bar(tmp_path)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"clock": 5}})  # the DM sets the clock
    assert chron.state["clock"] == 5
    run = next(r for r in FS.saved_runs(tmp_path / "logs") if r["path"] == str(chron.folder))
    assert (run["kind"], run["name"], run["progress"]) == ("chronicle", "Ashford", "Ashford Town, day 3, night")
    assert "chronicle · Default · 2 Nov 20:15 · Ashford Town, day 3, night" in FS.run_label(run).plain
    assert "Party: Aida Grassi, Pete Rammer" in FS.run_detail(run).plain
