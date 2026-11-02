"""The start menu (src/fights/ui/fight/start.py): what bare `fight` opens, from the fight-screen spec's start-menu
requirements and the scenarios spec's "Picking and filling" through "New scenario".

`saved_runs()` is tested on logs folders built in tmp_path (no committed fight logs). The TUI tests run fight.main()
as a player would: every App.run() (the menu, a fight, the scenario screens, a bracket) becomes a headless run_test()
driven by the next script of the test's list (`scripted()`), so the loop between the menu and what it starts runs
as it does for real."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from textual.app import App
from textual.widgets import Button, OptionList, Select, SelectionList

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.ui.fight import start as FS
from fights.ui.fight import tournament as FT
from tui import press, settled, until

SIZE = (160, 48)
CUP = paths.TOURNAMENTS / "back_alley_cup.json"
DOGS = paths.SCENARIOS / "dogs_in_the_alley.json"


# =========================================================================== helpers


def exited(app) -> bool:
    return bool(getattr(app, "_exit", False)) or not app.is_running


def up(app) -> bool:
    """The app's start-up is done: its ready signal, or a fight stopped on its map picker."""
    return bool(getattr(app, "ready", False)) or isinstance(app.screen, F.MapPickScreen) or exited(app)


def scripted(monkeypatch, scripts: list) -> list:
    """Every App.run() runs headless, driven by the next script `async (app, pilot)`; returns the apps run."""
    seen = []

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)

        async def go():
            async with self.run_test(size=SIZE) as pilot:
                await until(pilot, lambda: up(self), what=f"{type(self).__name__} to start")
                await script(self, pilot)
                await until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

        asyncio.run(go())
        return self.return_value

    monkeypatch.setattr(App, "run", run)
    monkeypatch.setattr(FT, "COUNTDOWN", 0)
    return seen


def argv(monkeypatch, tmp_path, *extra) -> None:
    """fight.py with the logs in tmp_path, no placement screen, no animation."""
    monkeypatch.setattr(sys, "argv", ["fight.py", "--logs", str(tmp_path / "logs"), "--auto-place",
                                      "--motion", "off", "--callouts", "off", *map(str, extra)])


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def fighter(name: str) -> str:
    return str((paths.FIGHTERS / f"{name}.json").resolve())


def fight_folder(logs: Path, stamp: str, *names: str, **settings) -> Path:
    """A saved fight of the fixture sheets `names` in logs/stamp (its fight.settings only)."""
    folder = logs / stamp
    write(folder / F.SETTINGS, {"sheets": [fighter(n) for n in names], "sides": {}, "lethal": {}, "env": "",
                                **settings})
    return folder


def cup_folder(logs: Path, stamp: str, *, winner: str | None = None) -> T.TournamentState:
    """The Back Alley Cup started in logs/<stamp>_tournament (won by `winner` when given)."""
    state = T.TournamentState.start(logs / f"{stamp}_tournament", T.load_tournament(CUP))
    if winner:
        state.winner = winner
        state.save()
    return state


async def open_list(app, pilot, kind: str) -> FS.MenuScreen:
    """The home's New (`kind` FS.NEW_MENU) or Resume (FS.RESUME_MENU) list, opened from wherever the app is."""
    if isinstance(app.screen, FS.MenuScreen) and app.screen.kind == kind:
        return app.screen
    while not isinstance(app.screen, FS.HomeScreen):
        app.pop_screen()
        await settled(pilot)
    await press(pilot, "n" if kind == FS.NEW_MENU else "r")
    await until(pilot, lambda: isinstance(app.screen, FS.MenuScreen))
    await settled(pilot)
    return app.screen


def menu_ids(app) -> list[str]:
    ol = app.screen.query_one("#menu", OptionList)
    return [ol.get_option_at_index(i).id for i in range(ol.option_count)]


def menu_prompts(app) -> list[str]:
    ol = app.screen.query_one("#menu", OptionList)
    return [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]


async def highlight(app, pilot, option_id: str) -> None:
    """Highlight the entry `option_id` in its list (Resume for a saved run, else New), opening that list first."""
    await open_list(app, pilot, FS.RESUME_MENU if option_id.startswith("run") else FS.NEW_MENU)
    ol = app.screen.query_one("#menu", OptionList)
    ol.highlighted = ol.get_option_index(option_id)
    await settled(pilot)


async def quit_menu(app, pilot):
    await press(pilot, "ctrl+q")  # a plain q does not quit any more


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


# =========================================================================== saved_runs()


class TestSavedRuns:
    @pytest.fixture
    def logs(self, tmp_path):
        logs = tmp_path / "logs"
        fight_folder(logs, "2026-10-21_101500", "aida_grassi", "zoie_ross", round=2)
        fight_folder(logs, "2026-10-22_090000", "aida_grassi", "pete_rammer", scenario=str(DOGS),
                     scenario_name="Dogs in the Alley", scenario_state={"round": 4}, round=4)
        write(logs / "2026-10-23_080000" / F.SETTINGS, "{not json")
        cup_folder(logs, "2026-10-27_095200")
        cup_folder(logs, "2026-10-26_200000", winner="Aida Grassi")
        fight_folder(logs, "cli", "aida_grassi", "zoie_ross")  # the CLI's fight: never listed
        write(logs / "2026-10-20_120000.txt", "an old loose log\n")
        (logs / "2026-10-19_120000").mkdir()  # neither a fight nor a tournament
        return logs

    def test_kinds_names_and_order(self, logs):
        runs = FS.saved_runs(logs)
        assert [Path(r["path"]).name for r in runs] == [
            "2026-10-27_095200_tournament", "2026-10-26_200000_tournament", "2026-10-23_080000",
            "2026-10-22_090000", "2026-10-21_101500"]
        assert [r["kind"] for r in runs] == ["tournament", "tournament", "fight", "scenario", "fight"]
        assert [r["name"] for r in runs] == ["Back Alley Cup", "Back Alley Cup", "2026-10-23_080000",
                                             "Dogs in the Alley", "Aida Grassi, Zoie Ross"]
        assert [r["started"] for r in runs] == ["27 Oct 09:52", "26 Oct 20:00", "23 Oct 08:00", "22 Oct 09:00",
                                                "21 Oct 10:15"]

    def test_progress(self, logs):
        runs = {Path(r["path"]).name: r for r in FS.saved_runs(logs)}
        state = T.TournamentState.load(logs / "2026-10-27_095200_tournament")
        a, b = state.match(*state.next_match())["slots"]
        assert runs["2026-10-27_095200_tournament"]["progress"] == f"next: {a} vs {b} (Semifinal)"
        assert runs["2026-10-26_200000_tournament"]["progress"] == "won by Aida Grassi"
        assert runs["2026-10-22_090000"]["progress"] == "round 4"
        assert runs["2026-10-21_101500"]["progress"] == "round 2"
        assert runs["2026-10-21_101500"]["fighters"] == ["Aida Grassi", "Zoie Ross"]
        assert all(r["error"] is None for n, r in runs.items() if n != "2026-10-23_080000")

    def test_a_broken_folder_says_why(self, logs):
        broken = next(r for r in FS.saved_runs(logs) if Path(r["path"]).name == "2026-10-23_080000")
        assert "invalid JSON" in broken["error"]

    def test_no_logs_folder(self, tmp_path):
        assert FS.saved_runs(tmp_path / "nowhere") == []


# =========================================================================== the menu


@pytest.mark.tui_fight
def test_bare_fight(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        assert isinstance(app, FS.StartApp) and isinstance(app.screen, FS.HomeScreen)
        home = app.screen
        shown["title"] = str(home.query_one("#hometitle").render())
        shown["buttons"] = [str(b.label) for b in home.query(Button)]
        shown["focused"] = app.focused.id
        title, new, resume = (home.query_one(s).region for s in ("#hometitle", "#home-new", "#home-resume"))
        shown["centres"] = (title.x * 2 + title.width, new.x + resume.x + resume.width)  # twice each centre
        shown["frame"] = (app.title, app.sub_title)
        await press(pilot, "question_mark")
        shown["keys"] = [g for g, _ in app.screen.groups]
        shown["rows"] = app.screen.groups[1][1]
        await press(pilot, "escape")
        await press(pilot, "r")  # nothing saved yet
        shown["resume"] = (app.message, app.screen is home)
        await press(pilot, "enter")  # New is focused
        await until(pilot, lambda: isinstance(app.screen, FS.MenuScreen))
        shown["ids"] = menu_ids(app)
        shown["prompts"] = menu_prompts(app)
        shown["list"] = app.screen.query_one("#menu").border_title
        await press(pilot, "escape")
        shown["back"] = app.screen is home
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown["title"] == FS.TITLE_ART and "|_   _|_   _| __ )" in shown["title"]
    assert shown["buttons"] == ["New", "Resume"] and shown["focused"] == "home-new"
    assert abs(shown["centres"][0] - shown["centres"][1]) <= 1  # the buttons centred under the title
    assert shown["frame"] == ("TTBrawl", "start")
    assert shown["keys"] == ["Home", "Start menu"]
    assert {k for k, _ in shown["rows"]} == {"^q", "?"}
    assert shown["resume"] == ("nothing to resume yet", True)
    assert shown["ids"] == ["new_fight", "new_scenario", "new_tournament", "new_campaign", "new_world"]
    assert shown["list"] == "New (m)"
    assert [p.split("\n")[0] for p in shown["prompts"]] == ["New fight", "New scenario", "New tournament",
                                                              "New campaign", "New world"]
    assert shown["back"]


@pytest.mark.tui_fight
def test_the_command_line_skips_it(monkeypatch, tmp_path):
    async def look(app, pilot):
        assert isinstance(app.screen, F.SlotScreen)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--scenario", "dogs_in_the_alley")
    assert F.main() == 0
    assert [type(a) for a in seen] == [F.ScenarioApp]


@pytest.mark.tui_fight
def test_newest_first(monkeypatch, tmp_path):
    logs = tmp_path / "logs"
    fight_folder(logs, "2026-10-21_101500", "aida_grassi", "zoie_ross")
    state = cup_folder(logs, "2026-10-27_095200")
    a, b = state.match(*state.next_match())["slots"]
    shown = {}

    async def look(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["prompts"] = menu_prompts(app)
        await highlight(app, pilot, "run0")
        shown["detail"] = app.screen.detail.plain
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    top, below = shown["prompts"]
    assert top.startswith("Back Alley Cup\n") and "tournament" in top and "27 Oct 09:52" in top
    assert f"next: {a} vs {b} (Semifinal)" in top
    assert below.startswith("Aida Grassi, Zoie Ross\n") and "fight" in below and "21 Oct 10:15" in below
    assert "Back Alley Cup" in shown["detail"] and "Aida Grassi" in shown["detail"]


@pytest.mark.tui_fight
def test_going_on_with_a_fight(monkeypatch, tmp_path):
    folder = fight_folder(tmp_path / "logs", "2026-10-22_090000", "aida_grassi", "pete_rammer", scenario=str(DOGS),
                          scenario_name="Dogs in the Alley", scenario_state={"round": 4}, round=4)
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "run0")
        await press(pilot, "enter")

    async def fight(app, pilot):
        await until(pilot, lambda: app.ready)
        shown["fight"] = (app.creature_dir, app.round_no, app.scenario_name, sorted(c["name"] for c in app.chars))
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp]
    assert shown["fight"] == (folder, 4, "Dogs in the Alley", ["Aida Grassi", "Pete Rammer"])


@pytest.mark.tui_fight
def test_a_broken_folder(monkeypatch, tmp_path):
    write(tmp_path / "logs" / "2026-10-23_080000" / F.SETTINGS, "{not json")
    shown = {}

    async def look(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["prompt"] = menu_prompts(app)[0]
        await highlight(app, pilot, "run0")
        await press(pilot, "enter")
        shown["message"] = app.message
        shown["running"] = not exited(app)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert "unusable" in shown["prompt"]
    assert shown["message"].startswith("can't read 2026-10-23_080000") and shown["running"]


async def new_fight(app, pilot, sheets, wolves=0):
    """The menu: New fight, tick `sheets` (fixture file stems), add `wolves` wolves, Enter."""
    await highlight(app, pilot, "new_fight")
    await press(pilot, "enter")
    screen = app.screen
    assert isinstance(screen, FS.FighterPickScreen)
    picks = screen.query_one("#picksheets", SelectionList)
    for s in sheets:
        picks.select(fighter(s))
    await settled(pilot)
    if wolves:
        cr = screen.query_one("#pickcreatures", OptionList)
        cr.highlighted = cr.get_option_index("wolf")
        await settled(pilot)
        await press(pilot, *["plus"] * wolves)
    await press(pilot, "enter")
    return screen


@pytest.mark.tui_fight
def test_two_sheets_and_a_wolf(monkeypatch, tmp_path):
    shown = {}

    async def pick(app, pilot):
        await new_fight(app, pilot, ["aida_grassi", "zoie_ross"], wolves=1)

    async def fight(app, pilot):
        shown["map picker"] = isinstance(app.screen, F.MapPickScreen)
        await press(pilot, "escape")  # the default map
        await until(pilot, lambda: app.ready)
        shown["names"] = [c["name"] for c in app.chars]
        await until(pilot, lambda: (app.creature_dir / F.SETTINGS).exists())
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp]
    assert shown["map picker"]
    assert shown["names"][:2] == ["Aida Grassi", "Zoie Ross"] and shown["names"][2].startswith("Wolf")
    assert len(shown["names"]) == 3


@pytest.mark.tui_fight
def test_not_enough_fighters(monkeypatch, tmp_path):
    shown = {}

    async def pick(app, pilot):
        screen = await new_fight(app, pilot, ["aida_grassi"])
        shown["message"] = screen.message
        shown["still"] = app.screen is screen and not exited(app)
        await press(pilot, "escape")
        shown["back"] = isinstance(app.screen, FS.MenuScreen)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown == {"message": "pick at least two fighters", "still": True, "back": True}


@pytest.mark.tui_fight
def test_a_name_ticked_once(monkeypatch, tmp_path):
    folder = tmp_path / "fighters"
    for f in ("aida_grassi", "zoie_ross"):
        write(folder / f"{f}.json", (paths.FIGHTERS / f"{f}.json").read_text(encoding="utf-8"))
    write(folder / "aida_copy.json", (paths.FIGHTERS / "aida_grassi.json").read_text(encoding="utf-8"))
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "new_fight")
        await press(pilot, "enter")
        screen = app.screen
        picks = screen.query_one("#picksheets", SelectionList)
        picks.select(str((folder / "aida_grassi.json").resolve()))
        await settled(pilot)
        picks.select(str((folder / "aida_copy.json").resolve()))
        await until(pilot, lambda: screen.message == "Aida Grassi is already picked")
        await until(pilot, lambda: len(picks.selected) == 1)
        shown["selected"] = list(picks.selected)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--fighters", folder)
    assert F.main() == 0
    assert shown["selected"] == [str((folder / "aida_grassi.json").resolve())]


@pytest.mark.tui_fight
def test_starting_a_cup(monkeypatch, tmp_path):
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "new_tournament")
        await press(pilot, "enter")
        screen = app.screen
        assert isinstance(screen, FS.TournamentPickScreen)
        ol = screen.query_one("#tourlist", OptionList)
        ol.highlighted = next(i for i in range(ol.option_count)
                              if str(ol.get_option_at_index(i).prompt).startswith("Back Alley Cup"))
        await settled(pilot)
        shown["summary"] = screen.summary.plain
        await press(pilot, "enter")

    async def bracket(app, pilot):
        shown["bracket"] = (app.state.record["name"], app.paused, app.countdown)
        await press(pilot, "ctrl+q")

    async def menu_again(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["top"] = menu_prompts(app)[0]
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, bracket, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FT.TournamentApp, FS.StartApp]
    assert shown["bracket"] == ("Back Alley Cup", True, 0)
    for words in ("knockout", "Aida Grassi", "Zoie Ross", "Wolf", "Pete Rammer", "AI at the start: Zoie Ross, Wolf",
                  "Tournament Duel", "Recovery"):
        assert words in shown["summary"], words
    assert shown["top"].startswith("Back Alley Cup\n")


@pytest.mark.tui_fight
def test_an_unusable_tournament(monkeypatch, tmp_path):
    folder = tmp_path / "tournaments"
    write(folder / "a_cup.json", CUP.read_text(encoding="utf-8").replace("fighters/", paths.FIGHTERS.resolve().as_posix() + "/"))
    write(folder / "b_broken.json", {"name": "Broken Cup", "participants": [], "rounds": []})
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "new_tournament")
        await press(pilot, "enter")
        screen = app.screen
        ol = screen.query_one("#tourlist", OptionList)
        shown["prompts"] = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
        ol.highlighted = 1
        await settled(pilot)
        await press(pilot, "enter")
        shown["message"] = screen.message
        shown["still"] = app.screen is screen
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--tournaments", folder)
    assert F.main() == 0
    assert shown["prompts"][0].startswith("Back Alley Cup")
    assert shown["prompts"][1].startswith("b_broken.json\nunusable")
    assert shown["message"].startswith("can't use b_broken.json") and shown["still"]


@pytest.mark.tui_fight
def test_a_fight_then_the_menu(monkeypatch, tmp_path):
    shown = {}

    async def pick(app, pilot):
        await new_fight(app, pilot, ["aida_grassi", "zoie_ross"])

    async def fight(app, pilot):
        await press(pilot, "escape")
        await until(pilot, lambda: app.ready)
        await until(pilot, lambda: (app.creature_dir / F.SETTINGS).exists())
        shown["folder"] = app.creature_dir
        await press(pilot, "ctrl+q")

    async def menu_again(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["top"] = menu_prompts(app)[0]
        await highlight(app, pilot, "run0")
        shown["path"] = app.screen.current_run()["path"]
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp]
    assert shown["top"].startswith("Aida Grassi, Zoie Ross\n")
    assert Path(shown["path"]) == shown["folder"]


@pytest.mark.tui_fight
def test_two_fights_in_a_row(monkeypatch, tmp_path):
    """Two new fights from the menu, one after the other: the second is its own fight, nothing of the first."""
    shown = []

    async def first(app, pilot):
        await new_fight(app, pilot, ["aida_grassi", "zoie_ross"])

    async def second(app, pilot):
        await new_fight(app, pilot, ["pete_rammer", "lola_corredor"])

    async def inside(app, pilot):
        await press(pilot, "escape")
        await until(pilot, lambda: app.ready)
        await until(pilot, lambda: (app.creature_dir / F.SETTINGS).exists())
        session = app.session
        if not shown:  # something on the first fight's ground
            session.set_ground([*session.state.ground, {"name": "beer bottle", "tags": ["light"], "at": [1, 1]}])
        shown.append({"folder": app.creature_dir, "open": session.folder, "names": [c["name"] for c in app.chars],
                      "statuses": set(session.state.fighters), "pool": list(session.state.ground)})
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [first, inside, second, inside, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp, F.FightApp, FS.StartApp]
    one, two = shown
    assert one["folder"] != two["folder"] and two["open"] == two["folder"]
    assert two["names"] == ["Pete Rammer", "Lola Corredor"]
    assert two["statuses"] <= {"pete_rammer", "lola_corredor"} and two["pool"] == []  # by id


@pytest.mark.tui_fight
def test_picking_and_filling_a_scenario(monkeypatch, tmp_path):
    """The scenarios spec: no arguments, "New scenario", Wolves in the Park, its three slots filled."""
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "new_scenario")
        await press(pilot, "enter")

    async def scenario(app, pilot):
        screen = app.screen
        assert isinstance(screen, F.ScenarioPickScreen)
        ol = screen.query_one("#scnlist", OptionList)
        ol.highlighted = next(i for i in range(ol.option_count)
                              if str(ol.get_option_at_index(i).prompt).startswith("Wolves in the Park"))
        await settled(pilot)
        await press(pilot, "enter")
        slots = app.screen
        for i, name in enumerate(("aida_grassi", "zoie_ross", "pete_rammer")):
            slots.query_one(f"#slot{i}", Select).value = fighter(name)
            await settled(pilot)
        await press(pilot, "enter")

    async def fight(app, pilot):
        await until(pilot, lambda: app.ready)
        shown["map"] = app.grid["name"]
        shown["names"] = [c["name"] for c in app.chars]
        shown["scenario"] = app.scenario_name
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, scenario, fight, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.ScenarioApp, F.FightApp, FS.StartApp]
    assert shown["map"] == "City Park" and shown["scenario"] == "Wolves in the Park"
    assert {"Aida Grassi", "Zoie Ross", "Pete Rammer"} <= set(shown["names"])
    assert sum(n.startswith("Wolf") for n in shown["names"]) == 4


@pytest.mark.tui_fight
def test_no_usable_scenario(monkeypatch, tmp_path):
    (tmp_path / "empty").mkdir()
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "new_scenario")
        await press(pilot, "enter")
        shown["message"] = app.message
        shown["running"] = not exited(app)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--scenarios", tmp_path / "empty")
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown["message"].startswith("no usable scenario") and shown["running"]


@pytest.mark.tui_fight
def test_an_error_comes_back_to_the_menu(monkeypatch, tmp_path):
    """A saved fight that is already over: the menu comes back saying so, the program goes on."""
    folder = fight_folder(tmp_path / "logs", "2026-10-22_090000", "aida_grassi", "zoie_ross")
    session = R.open_fight(folder)
    for n in ("aida_grassi", "zoie_ross"):
        session.edit(session.join(R.load(fighter(n))))["hp"] = -30
    session.save()
    shown = {}

    async def pick(app, pilot):
        await highlight(app, pilot, "run0")
        await press(pilot, "enter")

    async def again(app, pilot):
        shown["message"] = app.message
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FS.StartApp]
    assert "the fight is already over" in shown["message"]


def test_the_keys_reference_has_the_start_group():
    assert (FS.StartApp.HELP_GROUP, FS.HomeScreen.HELP_GROUP, FS.MenuScreen.HELP_GROUP) == (
        "Start menu", "Home", "New and Resume")
    assert {b.key for b in FS.StartApp.BINDINGS} == {"ctrl+q", "question_mark"}
    assert {"n", "r"} <= {b.key for b in FS.HomeScreen.BINDINGS}
    assert {"enter", "escape"} <= {b.key for b in FS.MenuScreen.BINDINGS}
