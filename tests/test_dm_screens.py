"""The DM on the fight screen (dm-tools): the DM menu, the overlays, editing the world during play, the DM app.

From the dm-tools and world-encounters specs' scenarios. The world screen (WorldApp) and the DM app (DMApp) run on
the presenter harness (their programs: WorldScreen, DMWorld) on a chronicle of the fixtures' Ashford in tmp_path,
the harness's clock in the test's hand (`timers.advance(FW.REFRESH)`: the watched files looked at). Two adapter tests
(`tui_fight`) run the apps in Textual: the DM form's select and tick, and `fight --dm`. The other terminal is never a second app: it is a second Chronicle on the same folder, appending
through the chronicle's lock as the other process would (a fake second writer). The editor is a fake launcher that
rewrites the world file; the danger ratings are a fake rater.
"""

from __future__ import annotations

import asyncio
import json
import os
import time

import pytest
from textual.widgets import Input, OptionList, Select

from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import world as W
from fights.ui.fight import dm as FD
from fights.ui.fight import world as FW
from loop_scripts import text_of
from test_campaign_screens import party_lines
from test_worlds import ASHFORD, start, to_town, walk
import fight_harness as FH
import tui as TUI
from fight_harness import press, settled, until
from fights.present.world.screen import DMWorld
from present import Harness
from fights.present.world.dm import DMMenu
from fights.present.world.dm import DMForm


SIZE = (180, 56)
AIDA_ID = "aida_grassi"


def run(app, monkeypatch, script) -> None:  # noqa: ARG001  the Textual run's signature
    """`app`'s program on the harness, driven by `script(presenter, pilot, timers)` (the harness's clock)."""
    h = Harness(app.program, SIZE)
    presenter = h.presenter
    presenter.harness = h
    FH.CURRENT["harness"] = h
    pilot = FH.HarnessPilot(presenter, h)

    async def go():
        await settled(pilot)
        await script(presenter, pilot, FH.ManualTimers(presenter))

    asyncio.run(go())
    if isinstance(presenter, DMWorld):
        presenter.leave()  # the app's unmount: the heartbeat goes with it


def run_textual(app, monkeypatch, script) -> None:
    """`app` headless in Textual, its timers held (tests/tui.py's ManualTimers), driven by `script(app, pilot, timers)`."""
    timers = TUI.ManualTimers(app, monkeypatch)

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await TUI.until(pilot, lambda: app.ready, what="the world screen")
            await TUI.settled(pilot)
            await script(app, pilot, timers)

    asyncio.run(go())


def map_cell(app, x: int, y: int) -> str:
    return text_of(app, "#worldmap").split("\n")[y][2 * x : 2 * x + 2]


def other_writer(chron: W.Chronicle) -> W.Chronicle:
    """The other terminal: the same chronicle loaded again, appending through the lock."""
    return W.Chronicle.load(chron.folder)


def fake_rater(band: str = "deadly", calls: list | None = None):
    def rate(job, party, statuses, *, stop=None, progress=None):
        if calls is not None:
            calls.append((job["kind"], job["label"], json.dumps(statuses, sort_keys=True)))
        return {"band": band, "range": (band, "hard")}

    return rate


async def dm_view(app, pilot) -> None:
    await press(pilot, "D")
    assert app.dm


# =========================================================================== the DM menu


def test_through_the_menu(tmp_path, monkeypatch):
    chron = start(tmp_path)
    before = NP.count_carried(chron.fresh(AIDA_ID), "painkillers")

    async def script(app, pilot, timers):
        await press(pilot, "M")
        assert len(app.screen_stack) == 1  # nothing outside the DM view
        await dm_view(app, pilot)
        await press(pilot, "M")
        assert isinstance(app.screen, DMMenu)
        menu = app.screen.query_one("#dmmenu", OptionList)
        menu.highlighted = next(i for i in range(menu.option_count) if menu.get_option_at_index(i).id == DM.DM_GIVE)
        await press(pilot, "enter")
        form = app.screen
        assert isinstance(form, DMForm)
        assert form.query_one("#dm-fighter", Select).value == AIDA_ID
        form.query_one("#dm-item", Select).value = "painkillers"
        form.query_one("#dm-count", Input).value = "1"
        await settled(pilot)
        form.query_one("#dm-count", Input).focus()
        await press(pilot, "enter")
        await until(pilot, lambda: len(app.screen_stack) == 1, what="the menu to close")

    run(FW.WorldApp(chron), monkeypatch, script)
    assert NP.count_carried(chron.fresh(AIDA_ID), "painkillers") == before + 1
    assert chron.entries[-1]["op"] == DM.DM_GIVE and chron.entries[-1]["by"] == W.DM


@pytest.mark.tui_fight
def test_through_the_menu_in_textual(tmp_path, monkeypatch):
    chron = start(tmp_path)
    before = NP.count_carried(chron.fresh(AIDA_ID), "painkillers")

    async def script(app, pilot, timers):
        await TUI.press(pilot, "M")
        assert len(app.screen_stack) == 2  # nothing outside the DM view
        await TUI.press(pilot, "D")
        await TUI.press(pilot, "M")
        assert isinstance(app.screen, FD.DMMenuScreen)
        menu = app.screen.query_one("#dmmenu", OptionList)
        menu.highlighted = next(i for i in range(menu.option_count) if menu.get_option_at_index(i).id == DM.DM_GIVE)
        await TUI.press(pilot, "enter")
        form = app.screen
        assert isinstance(form, FD.DMFormScreen)
        assert form.query_one("#dm-fighter", Select).value == AIDA_ID
        form.query_one("#dm-item", Select).value = "painkillers"
        form.query_one("#dm-count", Input).value = "1"
        await TUI.settled(pilot)
        form.query_one("#dm-count", Input).focus()
        await TUI.press(pilot, "enter")
        await TUI.until(pilot, lambda: len(app.screen_stack) == 2, what="the menu to close")

    run_textual(FW.WorldApp(chron), monkeypatch, script)
    assert NP.count_carried(chron.fresh(AIDA_ID), "painkillers") == before + 1
    assert chron.entries[-1]["op"] == DM.DM_GIVE and chron.entries[-1]["by"] == W.DM


def test_a_refusal_stays_on_the_form(tmp_path, monkeypatch):
    chron = start(tmp_path)

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "M")
        menu = app.screen.query_one("#dmmenu", OptionList)
        menu.highlighted = next(i for i in range(menu.option_count) if menu.get_option_at_index(i).id == DM.DM_PUT)
        await press(pilot, "enter")
        form = app.screen
        form.query_one("#dm-map", Select).value = "town"
        form.query_one("#dm-cell", Input).value = "0,0"
        form.confirm()
        await settled(pilot)
        assert "0,0 on town is not a cell to stand on" in text_of(form, "#dmmsg")
        assert app.screen is form
        await press(pilot, "escape")
        assert isinstance(app.screen, DMMenu)

    run(FW.WorldApp(chron), monkeypatch, script)
    assert chron.entries == []


def test_the_menus_undo(tmp_path, monkeypatch):
    chron = start(tmp_path)
    chron.do({"op": DM.DM_SAY, "text": "The rain stops."}, by=W.DM)

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "M")
        menu = app.screen.query_one("#dmmenu", OptionList)
        menu.highlighted = menu.option_count - 1
        await press(pilot, "enter")
        assert len(app.screen_stack) == 1 and app.message == "DM entry undone"

    run(FW.WorldApp(chron), monkeypatch, script)
    assert chron.entries == []


def test_not_yours_on_the_screen(tmp_path, monkeypatch):
    chron = start(tmp_path)
    chron.do({"op": DM.DM_GIVE, "fighter": AIDA_ID, "item": "painkillers"}, by=W.DM)

    async def script(app, pilot, timers):
        await press(pilot, "u")
        assert app.message == "the DM did that"

    run(FW.WorldApp(chron), monkeypatch, script)
    assert len(chron.entries) == 1


# =========================================================================== the overlays


def test_cycling(tmp_path, monkeypatch):
    chron = start(tmp_path)

    async def script(app, pilot, timers):
        await press(pilot, "R")
        assert app.overlay == "risk" and not app.dm  # the player view has no overlay to cycle
        await dm_view(app, pilot)
        assert app.overlay == "risk"
        await press(pilot, "R")
        assert app.overlay == "danger"
        await press(pilot, "R")
        assert app.overlay == "none"

    run(FW.WorldApp(chron, rater=fake_rater()), monkeypatch, script)


def test_how_bad_is_the_alley(tmp_path, monkeypatch):
    chron = start(tmp_path)
    to_town(chron)

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "R")
        app.cursor = (3, 2)
        app.draw()
        await until(pilot, lambda: app.danger.get("results"), what="the first rating")
        await settled(pilot)
        app.draw()
        assert app.danger_tint()((3, 2)) == FW.DANGER_TINT["deadly"]
        assert "The Anchor: deadly (deadly to hard)" in text_of(app, "#worldinfo")
        player_map = FW.world_map_text(chron, dm=False, overlay="danger", tint=app.danger_tint())
        assert player_map.plain  # the player view never draws an overlay
        assert all("on #a01818" not in str(s.style) for s in player_map.spans)

    run(FW.WorldApp(chron, rater=fake_rater("deadly")), monkeypatch, script)


def test_ratings_follow_the_party(tmp_path, monkeypatch):
    chron = start(tmp_path)
    to_town(chron)
    calls: list = []

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "R")
        await until(pilot, lambda: calls and app.danger.get("results"), what="the first rating")
        first_key, first = app.danger["key"], len(calls)
        await press(pilot, "w")
        await until(pilot, lambda: len(calls) > first and app.danger["key"] != first_key, what="a new rating")
        assert app.danger["key"][0] == chron.seq

    run(FW.WorldApp(chron, rater=fake_rater("hard", calls)), monkeypatch, script)


# =========================================================================== editing the world during play


def editor_that(change):
    """A fake editor: `change(world data)` written to the world file, its time moved on; True (it ran)."""

    def launch(app, argv):
        path = app.chron.world_path()
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        later = time.time() + 5
        os.utime(path, (later, later))
        launch.argv = argv
        return True

    return launch


def test_a_place_added_mid_play(tmp_path, monkeypatch):
    world = json.loads(ASHFORD.read_text(encoding="utf-8"))
    chron = start(tmp_path, world=world)
    to_town(chron)

    def add_cellar(data):
        data["maps"][1]["entries"].append(
            {"id": "cellar_door", "name": "The Cellar", "zone": [8, 6, 8, 6], "to": {"place": "cellar"}}
        )
        data["places"].append({"id": "cellar", "name": "The Cellar", "scenario": "Bar Brawl"})

    launch = editor_that(add_cellar)

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        app.cursor = (3, 2)
        await press(pilot, "E")
        assert launch.argv[:2] == ["--open", "world:Ashford/anchor"]
        assert "The Cellar" in text_of(app, "#entries")

    run(FW.WorldApp(chron, launcher=launch), monkeypatch, script)
    assert "cellar_door" in chron.world["entries"]
    walk(chron, (4, 6), (7, 6), (8, 6))
    assert chron.do({"op": W.ENTER, "entry": "cellar_door", "fighters": chron.living()}) is None


def test_a_map_pulled_from_under_the_party(tmp_path, monkeypatch):
    world = json.loads(ASHFORD.read_text(encoding="utf-8"))
    chron = start(tmp_path, world=world)
    to_town(chron)

    def pull_the_town(data):
        data["maps"] = data["maps"][:1]
        data["maps"][0]["entries"] = []
        data["places"] = []

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "E")
        assert "the party's map 'town' is gone" in text_of(app, "#logtext")

    run(FW.WorldApp(chron, launcher=editor_that(pull_the_town)), monkeypatch, script)
    assert chron.state["at"] == {"map": "region", "cell": [4, 6]}
    assert chron.entries[-1]["op"] == W.RECONCILE and chron.entries[-1]["by"] == W.DM


def test_a_world_that_no_longer_loads(tmp_path, monkeypatch):
    world = json.loads(ASHFORD.read_text(encoding="utf-8"))
    chron = start(tmp_path, world=world)

    def break_it(data):
        data["start"] = {"map": "nowhere", "at": [0, 0]}

    async def script(app, pilot, timers):
        await dm_view(app, pilot)
        await press(pilot, "E")
        assert app.message.startswith("the world doesn't load")

    run(FW.WorldApp(chron, launcher=editor_that(break_it)), monkeypatch, script)
    assert chron.world["start"]["map"] == "region"


# =========================================================================== the DM app


def test_two_terminals(tmp_path, monkeypatch):
    chron = start(tmp_path)

    async def script(app, pilot, timers):
        assert not any("painkillers" in line for line in party_lines(app))
        dm_side = other_writer(chron)
        assert dm_side.do({"op": DM.DM_GIVE, "fighter": AIDA_ID, "item": "painkillers"}, by=W.DM) is None
        timers.advance(FW.REFRESH)
        await settled(pilot)
        assert any("painkillers" in line for line in party_lines(app))
        assert "A stranger presses painkillers into Aida Grassi's hand." in text_of(app, "#logtext")

    run(FW.WorldApp(chron), monkeypatch, script)


def test_a_spawn_from_the_other_terminal(tmp_path, monkeypatch):
    chron = start(tmp_path)
    app = FW.WorldApp(chron)

    async def script(app, pilot, timers):
        assert other_writer(chron).do({"op": DM.DM_SPAWN, "scenario": "Dogs in the Alley"}, by=W.DM) is None
        timers.advance(FW.REFRESH)
        await until(pilot, lambda: app.encounter, what="the world screen to hand over the encounter")

    run(app, monkeypatch, script)
    assert chron.is_encounter()


def test_no_peeking(tmp_path, monkeypatch):
    chron = start(tmp_path)
    DM.beat(chron.folder)

    async def script(app, pilot, timers):
        assert app.title == FW.PRESENT_TITLE
        await press(pilot, "D")
        assert not app.dm and app.message == "the DM is at the table"

    run(FW.WorldApp(chron), monkeypatch, script)


def test_the_dm_left(tmp_path, monkeypatch):
    chron = start(tmp_path)
    DM.beat(chron.folder)
    old = time.time() - 2 * DM.STALE
    os.utime(DM.heartbeat(chron.folder), (old, old))

    async def script(app, pilot, timers):
        assert app.title == FW.TITLE
        await press(pilot, "D")
        assert app.dm

    run(FW.WorldApp(chron), monkeypatch, script)


def test_a_player_move_under_the_dms_eyes(tmp_path, monkeypatch):
    chron = start(tmp_path)

    async def script(app, pilot, timers):
        assert app.dm and app.title == FW.DM_APP_TITLE
        assert DM.present(chron.folder)
        assert map_cell(app, 4, 6) == "@@"
        await press(pilot, "w", "D", "u")  # no player key is bound; the DM view stays on
        assert app.dm and chron.entries == []
        players = other_writer(chron)
        assert players.do({"op": W.MOVE, "to": [6, 7]}) is None
        timers.advance(FW.REFRESH)
        await settled(pilot)
        assert map_cell(app, 6, 7) == "@@"

    run(FW.DMApp(chron), monkeypatch, script)
    assert not DM.present(chron.folder)  # the heartbeat goes with the app


def test_the_party_is_in_a_fight(tmp_path, monkeypatch):
    chron = start(tmp_path)
    players = other_writer(chron)
    assert players.do({"op": DM.DM_SPAWN, "scenario": "Dogs in the Alley"}, by=W.DM) is None

    async def script(app, pilot, timers):
        assert app.message == "the party is in Dogs in the Alley"
        assert app.dm_command({"op": DM.DM_HP, "fighter": AIDA_ID, "delta": -2}) == "the party is in a fight"
        assert app.dm_command({"op": DM.DM_FLAG, "flag": "dogs_loose"}) is None
        assert not app.encounter  # the DM app stays open: the fight is the players'

    run(FW.DMApp(chron), monkeypatch, script)


@pytest.mark.tui_fight
def test_fight_dm_opens_the_dm_app(tmp_path, monkeypatch):
    from fights import fight as F
    from loop_scripts import argv, world_scripted

    chron = start(tmp_path)

    async def look(app, pilot):
        assert isinstance(app, FW.DMApp)
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [look], textual=(FW.DMApp,))
    argv(monkeypatch, tmp_path, "--dm", str(chron.folder))
    assert F.main() == 0
    assert [type(a) for a in seen] == [FW.DMApp]


def test_the_world_file_unchanged_is_quiet(tmp_path, monkeypatch):
    chron = start(tmp_path, world=json.loads(ASHFORD.read_text(encoding="utf-8")))

    async def script(app, pilot, timers):
        timers.advance(FW.REFRESH)
        await settled(pilot)
        assert app.message == "" and chron.entries == []

    run(FW.WorldApp(chron), monkeypatch, script)
