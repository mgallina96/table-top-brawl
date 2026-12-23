"""Save games on the fight screen: the save keys of the world screen and a place's fight, the Load screen, the start
menu's `l`, from the save-games and fight-screen specs.

What fight.main() serves runs on the harness through loop_scripts' `world_scripted()`. The world is the fixtures'
Ashford; a chronicle is started by the engine in tmp_path's logs folder (test_world_screens' `new_chronicle()` and
`at_the_bar()`), its saves made by engine/saves.py where a test needs them already there, then resumed through
fight.main(). The DM app is the heartbeat file (dm.beat()) and a load made from outside the players' screen.
"""

from __future__ import annotations

import pytest
from widget_kinds import Input, OptionList

from fights.present.start import runs as PS_RUNS
from fights.present.world.place import PlaceFight
from fights.present.world.screen import DMWorld
from fights.present.world.screen import WorldScreen
from fights.present import saves as P_SAVES
from fights.present.world import place as PW_PLACE
from fights import fight as F
from fights.engine import dm as DM
from fights.engine import saves as SV
from fights.engine import world as W
from fights.present.saves import LoadSaves
from fights.present.start import screens as PS
from loop_scripts import argv, new_state, text_of, win_step, world_scripted
from test_start_menu import fight_folder
from test_start_menu import highlight, menu_ids, open_list
from test_start_menu import scripted as scripted_menu
from test_world_screens import at_the_bar, new_chronicle
from fight_harness import press, settled, until
from fights.present.saves import Sure
from fights.present.scenario import Slots
from fights.present.saves import NameSave
from fights.present.presenter import KeysPresenter


def fix(chron: W.Chronicle, **changes) -> None:
    """The DM sets state keys (a reconcile entry: no autosave)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": changes})


def at_day(chron: W.Chronicle, day: int) -> None:
    fix(chron, clock=(day - 1) * 2)


def load_ids(app) -> list[str]:
    ol = app.screen.query_one("#loadlist", OptionList)
    return [ol.get_option_at_index(i).id for i in range(ol.option_count)]


async def open_load(app, pilot) -> LoadSaves:
    await press(pilot, "ctrl+l")
    await until(pilot, lambda: isinstance(app.screen, LoadSaves))
    await settled(pilot)
    return app.screen


async def pick_save(app, pilot, sid: str) -> None:
    """The Load screen's row `sid` highlighted, Enter, then `y` to the question."""
    ol = app.screen.query_one("#loadlist", OptionList)
    ol.highlighted = load_ids(app).index(sid)
    await settled(pilot)
    await press(pilot, "enter")
    await until(pilot, lambda: isinstance(app.screen, Sure))
    await press(pilot, "y")


async def enter_the_bar(app, pilot):
    await press(pilot, "e")
    await until(pilot, lambda: isinstance(app.screen, Slots))
    await settled(pilot)
    await press(pilot, "enter")


# =========================================================================== the keys


def test_quick_save_and_save_as(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    shown = {}

    async def go(app, pilot):
        await press(pilot, "f5")
        shown["quick"] = app.message
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: isinstance(app.screen, NameSave))
        app.screen.query_one("#savename", Input).value = "docks"
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, NameSave))
        shown["named"] = app.message
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["quick"] == "Quick-saved." and shown["named"] == "Saved: docks."
    assert [m["id"] for m in SV.list_saves(chron.folder)] == [SV.QUICK_ID, "named-docks-1"]
    assert all(e["op"] != "save" for e in W.Chronicle.load(chron.folder).entries)


def test_no_quick_save_yet(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    shown = {}

    async def go(app, pilot):
        await press(pilot, "f9")
        shown["said"] = app.message
        shown["running"] = not app.harness.exited
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["said"] == "no quick-save yet" and shown["running"]
    assert SV.find(chron.folder, SV.BACKUP_ID) is None


def test_the_keys_screen_lists_the_save_keys(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    shown = {}

    async def world(app, pilot):
        await press(pilot, "question_mark")
        await until(pilot, lambda: isinstance(app.screen, KeysPresenter))
        shown["world"] = [d for _, rows in app.screen.groups for _, d, *_ in rows]
        await press(pilot, "escape")
        await enter_the_bar(app, pilot)

    async def place(app, pilot):
        await press(pilot, "question_mark")
        await until(pilot, lambda: isinstance(app.screen, KeysPresenter))
        shown["place"] = [name for name, _ in app.screen.groups]
        shown["rows"] = [d for _, rows in app.screen.groups for _, d, *_ in rows]
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [world, place])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    for words in ("Quick-save", "Quick-load", "Save as (a name)", "Load a save"):
        assert words in shown["world"] and words in shown["rows"], words
    assert shown["place"][:2] == ["General", P_SAVES.SAVES_GROUP]


# =========================================================================== loading


def test_into_a_fight(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    shown = {}

    async def fight(app, pilot):
        app.sc.round = 3
        await press(pilot, "f5")
        shown["saved"] = "Quick-saved." in "\n".join(line.plain for line in app.part("log").buffer.lines)
        await win_step(app, pilot)

    async def world(app, pilot):
        shown["done"] = W.Chronicle.load(chron.folder).state["done"]
        await press(pilot, "f9")

    async def resumed(app, pilot):
        await until(pilot, lambda: app.ready)
        shown["kind"] = type(app)
        shown["round"] = app.round_no
        shown["log"] = "\n".join(line.plain for line in app.part("log").buffer.lines)
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [enter_the_bar, fight, world, resumed])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [WorldScreen, PlaceFight, WorldScreen, PlaceFight]
    assert shown["saved"] and shown["done"] == ["anchor"]
    assert shown["kind"] is PW_PLACE.PlaceFight and shown["round"] == 3
    assert "Loaded: day" in shown["log"]
    assert W.Chronicle.load(chron.folder).state["current"]["place"] == "anchor"
    assert SV.find(chron.folder, SV.BACKUP_ID)["place"] is None  # the backup: back on the map, the bar won


def test_the_list(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 3)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 4)
    SV.save(chron.folder, SV.AUTO)
    SV.save(chron.folder, SV.NAMED, "docks")
    SV.save(chron.folder, SV.BACKUP)
    SV.save(chron.folder, SV.QUICK)
    shown = {}

    async def go(app, pilot):
        await open_load(app, pilot)
        shown["ids"] = load_ids(app)
        shown["first"] = str(app.screen.query_one("#loadlist", OptionList).get_option_at_index(2).prompt)
        await press(pilot, "escape")
        shown["back"] = isinstance(app.screen, LoadSaves)
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["ids"] == [SV.BACKUP_ID, SV.QUICK_ID, "auto-day4", "auto-day3", "named-docks-1"]
    assert "day 4, by day" in shown["first"] and "Ashford Region" in shown["first"]
    assert "Aida Grassi" in shown["first"] and "/" in shown["first"]
    assert not shown["back"]


def test_no_saves_yet(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    shown = {}

    async def go(app, pilot):
        screen = await open_load(app, pilot)
        shown["said"] = screen.message
        await press(pilot, "enter")
        shown["still"] = isinstance(app.screen, LoadSaves)
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["said"] == "no saves yet" and shown["still"]


def test_deleting(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 3)
    SV.save(chron.folder, SV.AUTO)
    SV.save(chron.folder, SV.NAMED, "docks")
    shown = {}

    async def go(app, pilot):
        await open_load(app, pilot)
        ol = app.screen.query_one("#loadlist", OptionList)
        ol.highlighted = load_ids(app).index("auto-day3")
        await press(pilot, "d")
        shown["auto"] = isinstance(app.screen, LoadSaves)
        ol.highlighted = load_ids(app).index("named-docks-1")
        await press(pilot, "d")
        await until(pilot, lambda: isinstance(app.screen, Sure))
        await press(pilot, "y")
        await until(pilot, lambda: isinstance(app.screen, LoadSaves))
        await settled(pilot)
        shown["ids"] = load_ids(app)
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["auto"] and shown["ids"] == ["auto-day3"]
    assert not (chron.folder / "saves" / "named-docks-1").exists()


def test_loading_from_the_load_screen(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 3)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 5)
    shown = {}

    async def go(app, pilot):
        await open_load(app, pilot)
        await pick_save(app, pilot, "auto-day3")

    async def again(app, pilot):
        shown["said"] = app.message
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [go, again])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [WorldScreen, WorldScreen]
    assert shown["said"] == "Loaded: day 3, by day." and "Day 3, day" in shown["info"]
    assert SV.find(chron.folder, SV.BACKUP_ID)["day"] == 5


# =========================================================================== the start menu


def test_from_the_start_menu(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 3)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 6)
    shown = {}

    def menu(h):
        highlight(h, "run0")
        h.press("l")
        assert isinstance(h.presenter, LoadSaves)
        h.highlight("loadlist", "auto-day3")
        h.press("enter")
        h.press("y")

    async def world(app, pilot):
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    def menu_again(h):
        h.press("ctrl+q")

    seen = world_scripted(monkeypatch, [menu, world, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [PS.Home, WorldScreen, PS.Home]
    assert "Day 3, day" in shown["info"]
    assert SV.find(chron.folder, SV.BACKUP_ID)["day"] == 6


def test_a_campaign_row(monkeypatch, tmp_path):
    new_state(tmp_path)
    shown = {}

    def menu(h):
        highlight(h, "run0")
        shown["row"] = menu_ids(h)
        h.press("l")
        shown["screen"] = type(h.presenter)
        h.press("ctrl+q")

    scripted_menu(monkeypatch, [menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["row"] == ["run0"] and shown["screen"] is PS.Menu


def test_a_chronicles_saves_from_the_start_menu(monkeypatch, tmp_path):
    """Resume on a chronicle with a quick-save, `l`, then Esc: the Load screen listed the quick-save, and the
    Resume list is back with the chronicle still highlighted."""
    chron = new_chronicle(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    fight_folder(tmp_path / "logs", "2026-11-01_090000", "aida_grassi", "zoie_ross")  # an older run below it
    shown = {}

    def menu(h):
        resume = open_list(h, PS_RUNS.RESUME_MENU)
        h.press("down", "up")  # to the chronicle, the newest run
        shown["before"] = h.find("menu").highlighted
        h.press("l")
        shown["listed"] = h.option_ids("loadlist")
        shown["row"] = h.options("loadlist")[0]
        h.press("escape")
        shown["back"] = (h.presenter is resume, h.find("menu").highlighted, resume.current_run()["kind"])
        h.press("ctrl+q")

    scripted_menu(monkeypatch, [menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["listed"] == [SV.QUICK_ID] and "quick-save" in shown["row"].lower()
    assert shown["back"] == (True, shown["before"], PS_RUNS.CHRONICLE)


# =========================================================================== the DM at the table


def test_players_cant_load(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    DM.beat(chron.folder)
    shown = {}

    async def go(app, pilot):
        await press(pilot, "f9")
        shown["said"] = app.message
        await press(pilot, "f5")
        shown["saved"] = app.message
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["said"] == "the DM is at the table: ask them to load"
    assert shown["saved"] == "Quick-saved." and SV.find(chron.folder, SV.BACKUP_ID) is None


def test_the_dm_loads(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 2)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 4)
    shown = {}

    async def go(app, pilot):
        shown["before"] = text_of(app, "#worldinfo")
        DM.beat(chron.folder)
        SV.load(chron.folder, "auto-day2")  # the DM app's load, from its own process
        app.poll()
        await settled(pilot)
        shown["after"] = text_of(app, "#worldinfo")
        shown["said"] = app.message
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "Day 4, day" in shown["before"] and "Day 2, day" in shown["after"]
    assert shown["said"] == "The DM loaded a save."


def test_the_dm_app_loads_in_place(monkeypatch, tmp_path):
    chron = new_chronicle(tmp_path)
    at_day(chron, 2)
    SV.save(chron.folder, SV.AUTO)
    at_day(chron, 4)
    shown = {}

    async def go(app, pilot):
        await open_load(app, pilot)
        await pick_save(app, pilot, "auto-day2")
        await until(pilot, lambda: not isinstance(app.screen, (LoadSaves, Sure)))
        await settled(pilot)
        shown["said"] = app.message
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    seen = world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--dm", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [DMWorld]
    assert shown["said"] == "Loaded: day 2, by day." and "Day 2, day" in shown["info"]
    assert SV.find(chron.folder, SV.BACKUP_ID)["day"] == 4


def test_the_dm_app_waits_for_the_party_in_a_place(monkeypatch, tmp_path):
    chron = at_the_bar(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    assert chron.do({"op": W.ENTER, "entry": "bar_door", "fighters": chron.living()}) is None
    chron.open_place()["session"].save()
    shown = {}

    async def go(app, pilot):
        await press(pilot, "f9")
        shown["said"] = app.message
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [go])
    argv(monkeypatch, tmp_path, "--dm", chron.folder)
    assert F.main() == 0
    assert shown["said"] == SV.IN_PLACE and SV.find(chron.folder, SV.BACKUP_ID) is None
