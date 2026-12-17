"""The start menu (src/fights/present/start/, drawn by src/fights/ui/fight/start.py): what bare `fight` opens, from
the fight-screen spec's start-menu requirements and the scenarios spec's "Picking and filling" through "New scenario".

`saved_runs()` is tested on logs folders built in tmp_path (no committed fight logs). The menu's tests run
fight.main() as a player would: every App.run() takes the next script of the test's list (`scripted()`); the start
menu runs in the presenter harness (tests/present.py: a plain `script(h)`, no Textual app), anything it starts (a
fight, the scenario screens, a bracket) headless in Textual (`async script(app, pilot)`), so the loop between the
menu and what it starts runs as it does for real. A test whose apps are all the menu carries no `tui_*` marker.
`scripted_tui()` and the `_tui` helpers run the menu in Textual too, for the tests of what it draws."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from textual.app import App
from textual.widgets import OptionList, Select

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.present import keys as KY
from fights.present import scenario as SC
from fights.present.fight import screens as FD
from fights.present.fight.screen import FightPresenter
from fights.present.loop import PlayLoop
from fights.present.presenter import KeysPresenter
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from fights.present import tournament as PT
from fights.ui.fight import tournament as FT
from present import Harness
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


def _textual(self, script, seen):
    """Run app `self` headless in Textual, driven by `async script(app, pilot)`."""

    async def go():
        async with self.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: up(self), what=f"{type(self).__name__} to start")
            await script(self, pilot)
            await until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

    asyncio.run(go())
    return self.return_value


def scripted(monkeypatch, scripts: list) -> list:
    """Every App.run() runs the next script: the start menu in the harness (`script(h)`), any other app headless in
    Textual (`async script(app, pilot)`); returns the apps run."""
    seen = []

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)
        if isinstance(self, FS.StartApp):
            h = Harness(self.program, SIZE)
            self.harness = h
            script(h)
            assert h.exited, "the start menu's script ended without the menu exiting"
            return h.return_value
        return _textual(self, script, seen)

    monkeypatch.setattr(App, "run", run)
    monkeypatch.setattr(PT, "COUNTDOWN", 0)
    return seen


def scripted_tui(monkeypatch, scripts: list) -> list:
    """Every App.run(), the start menu's too, runs headless in Textual, driven by `async script(app, pilot)`."""
    seen = []

    def run(self, **_kw):
        seen.append(self)
        return _textual(self, scripts.pop(0), seen)

    monkeypatch.setattr(App, "run", run)
    monkeypatch.setattr(PT, "COUNTDOWN", 0)
    return seen


def argv(monkeypatch, tmp_path, *extra) -> None:
    """fight.py with the logs in tmp_path, no placement screen, no animation."""
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fight.py",
            "--logs",
            str(tmp_path / "logs"),
            "--auto-place",
            "--motion",
            "off",
            "--callouts",
            "off",
            *map(str, extra),
        ],
    )


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def fighter(name: str) -> str:
    return str((paths.FIGHTERS / f"{name}.json").resolve())


def fight_folder(logs: Path, stamp: str, *names: str, **settings) -> Path:
    """A saved fight of the fixture sheets `names` in logs/stamp (its fight.settings only)."""
    folder = logs / stamp
    write(
        folder / F.SETTINGS, {"sheets": [fighter(n) for n in names], "sides": {}, "lethal": {}, "env": "", **settings}
    )
    return folder


def cup_folder(logs: Path, stamp: str, *, winner: str | None = None) -> T.TournamentState:
    """The Back Alley Cup started in logs/<stamp>_tournament (won by `winner` when given)."""
    state = T.TournamentState.start(logs / f"{stamp}_tournament", T.load_tournament(CUP))
    if winner:
        state.winner = winner
        state.save()
    return state


def open_list(h: Harness, kind: str) -> PS.Menu:
    """The home's New (`kind` FS.NEW_MENU) or Resume (FS.RESUME_MENU) list, opened from wherever the menu is."""
    if isinstance(h.presenter, PS.Menu) and h.presenter.kind == kind:
        return h.presenter
    while not isinstance(h.presenter, PS.Home):
        h.presenter.ctx.pop()
    h.press("n" if kind == FS.NEW_MENU else "r")
    assert isinstance(h.presenter, PS.Menu), h.message
    return h.presenter


def menu_ids(h: Harness) -> list[str]:
    return h.option_ids("menu")


def menu_prompts(h: Harness) -> list[str]:
    return h.options("menu")


def highlight(h: Harness, option_id: str) -> None:
    """Highlight the entry `option_id` in its list (Resume for a saved run, else New), opening that list first."""
    open_list(h, FS.RESUME_MENU if option_id.startswith("run") else FS.NEW_MENU)
    h.highlight("menu", option_id)


def quit_menu(h: Harness) -> None:
    h.press("ctrl+q")  # a plain q does not quit any more


async def quit_app(app, pilot):
    await press(pilot, "ctrl+q")


async def open_list_tui(app, pilot, kind: str):
    """open_list() on the start menu running in Textual."""
    if isinstance(app.presenter, PS.Menu) and app.presenter.kind == kind:
        return app.presenter
    while not isinstance(app.presenter, PS.Home):
        app.pop_screen()
        await settled(pilot)
    await press(pilot, "n" if kind == FS.NEW_MENU else "r")
    await until(pilot, lambda: isinstance(app.presenter, PS.Menu))
    await settled(pilot)
    return app.presenter


async def highlight_tui(app, pilot, option_id: str) -> None:
    """highlight() on the start menu running in Textual."""
    await open_list_tui(app, pilot, FS.RESUME_MENU if option_id.startswith("run") else FS.NEW_MENU)
    ol = app.screen.query_one("#menu", OptionList)
    ol.highlighted = ol.get_option_index(option_id)
    await settled(pilot)


# =========================================================================== saved_runs()


class TestSavedRuns:
    @pytest.fixture
    def logs(self, tmp_path):
        logs = tmp_path / "logs"
        fight_folder(logs, "2026-10-21_101500", "aida_grassi", "zoie_ross", round=2)
        fight_folder(
            logs,
            "2026-10-22_090000",
            "aida_grassi",
            "pete_rammer",
            scenario=str(DOGS),
            scenario_name="Dogs in the Alley",
            scenario_state={"round": 4},
            round=4,
        )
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
            "2026-10-27_095200_tournament",
            "2026-10-26_200000_tournament",
            "2026-10-23_080000",
            "2026-10-22_090000",
            "2026-10-21_101500",
        ]
        assert [r["kind"] for r in runs] == ["tournament", "tournament", "fight", "scenario", "fight"]
        assert [r["name"] for r in runs] == [
            "Back Alley Cup",
            "Back Alley Cup",
            "2026-10-23_080000",
            "Dogs in the Alley",
            "Aida Grassi, Zoie Ross",
        ]
        assert [r["started"] for r in runs] == [
            "27 Oct 09:52",
            "26 Oct 20:00",
            "23 Oct 08:00",
            "22 Oct 09:00",
            "21 Oct 10:15",
        ]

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


def test_bare_fight(monkeypatch, tmp_path):
    shown = {}

    def look(h):
        assert isinstance(h.presenter, PS.Home)
        shown["title"] = h.text("hometitle")
        shown["buttons"] = [h.find(b).label for b in ("home-new", "home-resume")]
        shown["focused"] = h.focused
        shown["frame"] = (h.program.TITLE, h.program.SUB_TITLE)
        h.press("question_mark")
        shown["keys"] = [g for g, _ in h.presenter.groups]
        shown["rows"] = h.presenter.groups[1][1]
        h.press("escape")
        h.press("r")  # nothing saved yet
        shown["resume"] = (h.message, isinstance(h.presenter, PS.Home))
        h.press("enter")  # New is focused
        shown["ids"] = menu_ids(h)
        shown["prompts"] = menu_prompts(h)
        shown["list"] = h.title("menu")
        h.press("escape")
        shown["back"] = isinstance(h.presenter, PS.Home)
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown["title"] == FS.TITLE_ART and "|_   _|_   _| __ )" in shown["title"]
    assert shown["buttons"] == ["New", "Resume"] and shown["focused"] == "home-new"
    assert shown["frame"] == ("TTBrawl", "start")
    assert shown["keys"] == ["Home", "Start menu"]
    assert {k for k, _ in shown["rows"]} == {"^q", "?"}
    assert shown["resume"] == ("nothing to resume yet", True)
    assert shown["ids"] == ["new_fight", "new_scenario", "new_tournament", "new_campaign", "new_world"]
    assert shown["list"] == "New (m)"
    assert [p.split("\n")[0] for p in shown["prompts"]] == [
        "New fight",
        "New scenario",
        "New tournament",
        "New campaign",
        "New world",
    ]
    assert shown["back"]


@pytest.mark.tui_fight
def test_the_home_draws_as_before(monkeypatch, tmp_path):
    """In Textual: the title over the buttons, centred; New focused; the frame's title; the keys screen's groups."""
    shown = {}

    async def look(app, pilot):
        home = app.screen
        assert isinstance(app.presenter, PS.Home)
        shown["title"] = str(home.query_one("#hometitle").render())
        shown["focused"] = app.focused.id
        title, new, resume = (home.query_one(s).region for s in ("#hometitle", "#home-new", "#home-resume"))
        shown["centres"] = (title.x * 2 + title.width, new.x + resume.x + resume.width)  # twice each centre
        shown["frame"] = (app.title, app.sub_title)
        await press(pilot, "question_mark")
        shown["keys"] = [g for g, _ in app.screen.groups]
        await press(pilot, "escape")
        await press(pilot, "r")
        shown["resume"] = app.message
        await press(pilot, "ctrl+q")

    scripted_tui(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["title"] == FS.TITLE_ART and shown["focused"] == "home-new"
    assert abs(shown["centres"][0] - shown["centres"][1]) <= 1  # the buttons centred under the title
    assert shown["frame"] == ("TTBrawl", "start") and shown["keys"] == ["Home", "Start menu"]
    assert shown["resume"] == "nothing to resume yet"


def test_nothing_to_resume(tmp_path):
    h = Harness(
        PS.StartMenu(
            logs=tmp_path / "logs", fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
        ),
        SIZE,
    )
    h.press("r")
    assert h.message == "nothing to resume yet" and h.text("homemsg") == "nothing to resume yet"
    assert isinstance(h.presenter, PS.Home) and len(h.screens) == 1


@pytest.mark.tui_fight
def test_the_command_line_skips_it(monkeypatch, tmp_path):
    async def look(app, pilot):
        assert isinstance(app.screen, F.SlotScreen)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--scenario", "dogs_in_the_alley")
    assert F.main() == 0
    assert [type(a) for a in seen] == [F.ScenarioApp]


def test_newest_first(monkeypatch, tmp_path):
    logs = tmp_path / "logs"
    fight_folder(logs, "2026-10-21_101500", "aida_grassi", "zoie_ross")
    state = cup_folder(logs, "2026-10-27_095200")
    a, b = state.match(*state.next_match())["slots"]
    shown = {}

    def look(h):
        open_list(h, FS.RESUME_MENU)
        shown["prompts"] = menu_prompts(h)
        highlight(h, "run0")
        shown["detail"] = h.text("detailtext")
        h.press("ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    top, below = shown["prompts"]
    assert top.startswith("Back Alley Cup\n") and "tournament" in top and "27 Oct 09:52" in top
    assert f"next: {a} vs {b} (Semifinal)" in top
    assert below.startswith("Aida Grassi, Zoie Ross\n") and "fight" in below and "21 Oct 10:15" in below
    assert "Back Alley Cup" in shown["detail"] and "Aida Grassi" in shown["detail"]


def play_loop(monkeypatch, tmp_path, *extra) -> Harness:
    """`fight --web`'s play loop (fights.present.loop) on the harness, with argv()'s command line: the menu, what it
    opens, the menu again, all presenters."""
    argv(monkeypatch, tmp_path, *extra)
    p = F.parser()
    args = p.parse_args(sys.argv[1:])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    return Harness(PlayLoop(p, args), SIZE)


def test_going_on_with_a_fight(monkeypatch, tmp_path):
    folder = fight_folder(
        tmp_path / "logs",
        "2026-10-22_090000",
        "aida_grassi",
        "pete_rammer",
        scenario=str(DOGS),
        scenario_name="Dogs in the Alley",
        scenario_state={"round": 4},
        round=4,
    )
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "run0")
    h.press("enter")
    fight = h.presenter
    assert isinstance(fight, FightPresenter) and fight.ready
    assert (fight.creature_dir, fight.round_no, fight.scenario_name, sorted(c["name"] for c in fight.chars)) == (
        folder,
        4,
        "Dogs in the Alley",
        ["Aida Grassi", "Pete Rammer"],
    )
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home) and not h.exited


def test_a_broken_folder(monkeypatch, tmp_path):
    write(tmp_path / "logs" / "2026-10-23_080000" / F.SETTINGS, "{not json")
    shown = {}

    def look(h):
        open_list(h, FS.RESUME_MENU)
        shown["prompt"] = menu_prompts(h)[0]
        highlight(h, "run0")
        h.press("enter")
        shown["message"] = h.message
        shown["running"] = not h.exited
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert "unusable" in shown["prompt"]
    assert shown["message"].startswith("can't read 2026-10-23_080000") and shown["running"]


def new_fight(h, sheets, wolves=0) -> PS.FighterPick:
    """The menu: New fight, tick `sheets` (fixture file stems), add `wolves` wolves, Enter."""
    highlight(h, "new_fight")
    h.press("enter")
    picker = h.presenter
    assert isinstance(picker, PS.FighterPick)
    for s in sheets:
        h.click("picksheets", option=fighter(s))
    if wolves:
        h.highlight("pickcreatures", "wolf")
        h.press(*["plus"] * wolves)
    h.press("enter")
    return picker


def test_two_sheets_and_a_wolf(monkeypatch, tmp_path):
    """web-fight, "Two sheets and a wolf, in the browser": New fight, two sheets and a wolf, the map picker, then the
    fight with the three, placement first for them."""
    h = play_loop(monkeypatch, tmp_path)
    new_fight(h, ["aida_grassi", "zoie_ross"], wolves=1)
    assert isinstance(h.presenter, FD.MapPick)
    h.highlight(
        "picklist", next(f"m{i}" for i, m in enumerate(h.presenter.catalog) if m["path"].endswith("alley.json"))
    )
    h.press("enter")
    fight = h.screens[-2] if isinstance(h.presenter, FD.Placement) else h.presenter
    names = [c["name"] for c in fight.chars]
    assert names[:2] == ["Aida Grassi", "Zoie Ross"] and names[2].startswith("Wolf") and len(names) == 3
    assert fight.grid["name"] == "Night Alley"


def test_two_sheets_and_a_wolf_placed(monkeypatch, tmp_path):
    """Without --auto-place the placement screen comes first, for the three."""
    h = play_loop(monkeypatch, tmp_path)
    h.program.args.auto_place = False
    new_fight(h, ["aida_grassi", "zoie_ross"], wolves=1)
    h.press("escape")  # the default arena
    assert isinstance(h.presenter, FD.Placement) and len(h.presenter.names) == 3
    h.press("a")
    assert isinstance(h.presenter, FightPresenter) and all(R.position(c) for c in h.presenter.chars)


def test_not_enough_fighters(monkeypatch, tmp_path):
    shown = {}

    def pick(h):
        picker = new_fight(h, ["aida_grassi"])
        shown["message"] = picker.message
        shown["still"] = h.presenter is picker and not h.exited
        h.press("escape")
        shown["back"] = isinstance(h.presenter, PS.Menu)
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown == {"message": "pick at least two fighters", "still": True, "back": True}


def test_a_name_ticked_once(monkeypatch, tmp_path):
    folder = tmp_path / "fighters"
    for f in ("aida_grassi", "zoie_ross"):
        write(folder / f"{f}.json", (paths.FIGHTERS / f"{f}.json").read_text(encoding="utf-8"))
    write(folder / "aida_copy.json", (paths.FIGHTERS / "aida_grassi.json").read_text(encoding="utf-8"))
    shown = {}

    def pick(h):
        highlight(h, "new_fight")
        h.press("enter")
        h.click("picksheets", option=str((folder / "aida_grassi.json").resolve()))
        h.click("picksheets", option=str((folder / "aida_copy.json").resolve()))
        shown["message"] = h.message
        shown["selected"] = list(h.find("picksheets").selected)
        h.press("ctrl+q")

    scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--fighters", folder)
    assert F.main() == 0
    assert shown["message"] == "Aida Grassi is already picked"
    assert shown["selected"] == [str((folder / "aida_grassi.json").resolve())]


@pytest.mark.tui_fight
def test_starting_a_cup(monkeypatch, tmp_path):
    shown = {}

    def pick(h):
        highlight(h, "new_tournament")
        h.press("enter")
        picker = h.presenter
        assert isinstance(picker, PS.TournamentPick)
        cup = next(i for i, t in enumerate(h.options("tourlist")) if t.startswith("Back Alley Cup"))
        h.highlight("tourlist", h.option_ids("tourlist")[cup])
        shown["summary"] = h.text("toursumtext")
        h.press("enter")

    async def bracket(app, pilot):
        shown["bracket"] = (app.state.record["name"], app.paused, app.countdown)
        await press(pilot, "ctrl+q")

    def menu_again(h):
        open_list(h, FS.RESUME_MENU)
        shown["top"] = menu_prompts(h)[0]
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [pick, bracket, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FT.TournamentApp, FS.StartApp]
    assert shown["bracket"] == ("Back Alley Cup", True, 0)
    for words in (
        "knockout",
        "Aida Grassi",
        "Zoie Ross",
        "Wolf",
        "Pete Rammer",
        "AI at the start: Zoie Ross, Wolf",
        "Tournament Duel",
        "Recovery",
    ):
        assert words in shown["summary"], words
    assert shown["top"].startswith("Back Alley Cup\n")


def test_an_unusable_tournament(monkeypatch, tmp_path):
    folder = tmp_path / "tournaments"
    write(
        folder / "a_cup.json",
        CUP.read_text(encoding="utf-8").replace("fighters/", paths.FIGHTERS.resolve().as_posix() + "/"),
    )
    write(folder / "b_broken.json", {"name": "Broken Cup", "participants": [], "rounds": []})
    shown = {}

    def pick(h):
        highlight(h, "new_tournament")
        h.press("enter")
        picker = h.presenter
        shown["prompts"] = h.options("tourlist")
        h.press("down")
        h.press("enter")
        shown["message"] = h.message
        shown["still"] = h.presenter is picker
        h.press("ctrl+q")

    scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--tournaments", folder)
    assert F.main() == 0
    assert shown["prompts"][0].startswith("Back Alley Cup")
    assert shown["prompts"][1].startswith("b_broken.json\nunusable")
    assert shown["message"].startswith("can't use b_broken.json") and shown["still"]


@pytest.mark.tui_fight
def test_a_fight_then_the_menu(monkeypatch, tmp_path):
    """The terminal's menu() loop: a fight from the menu in Textual (FightApp), then the menu again (the adapter's)."""
    shown = {}

    def pick(h):
        new_fight(h, ["aida_grassi", "zoie_ross"])

    async def fight(app, pilot):
        await press(pilot, "escape")
        await until(pilot, lambda: app.ready)
        await until(pilot, lambda: (app.fight.creature_dir / F.SETTINGS).exists())
        shown["folder"] = app.fight.creature_dir
        await press(pilot, "ctrl+q")

    def menu_again(h):
        open_list(h, FS.RESUME_MENU)
        shown["top"] = menu_prompts(h)[0]
        highlight(h, "run0")
        shown["path"] = h.presenter.current_run()["path"]
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, menu_again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp]
    assert shown["top"].startswith("Aida Grassi, Zoie Ross\n")
    assert Path(shown["path"]) == shown["folder"]


def test_a_fight_then_the_menu_in_the_loop(monkeypatch, tmp_path):
    """web-fight, "A fight then the menu, in the browser": ctrl+q on the fight brings the home back, the fight at the
    top of its Resume list."""
    h = play_loop(monkeypatch, tmp_path)
    new_fight(h, ["aida_grassi", "zoie_ross"])
    h.press("escape")  # the default map
    fight = h.presenter
    assert isinstance(fight, FightPresenter) and (fight.creature_dir / F.SETTINGS).exists()
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home) and not h.exited and fight.log_file is None
    open_list(h, FS.RESUME_MENU)
    assert menu_prompts(h)[0].startswith("Aida Grassi, Zoie Ross\n")
    highlight(h, "run0")
    assert Path(h.presenter.current_run()["path"]) == fight.creature_dir
    h.press("ctrl+q")
    assert h.exited


def test_two_fights_in_a_row(monkeypatch, tmp_path):
    """Two new fights from the menu, one after the other: the second is its own fight, nothing of the first."""
    shown = []
    h = play_loop(monkeypatch, tmp_path)
    for sheets in (["aida_grassi", "zoie_ross"], ["pete_rammer", "lola_corredor"]):
        new_fight(h, sheets)
        h.press("escape")
        app = h.presenter
        session = app.session
        if not shown:  # something on the first fight's ground
            session.set_ground([*session.state.ground, {"name": "beer bottle", "tags": ["light"], "at": [1, 1]}])
        shown.append(
            {
                "folder": app.creature_dir,
                "open": session.folder,
                "names": [c["name"] for c in app.chars],
                "statuses": set(session.state.fighters),
                "pool": list(session.state.ground),
            }
        )
        h.press("ctrl+q")
    one, two = shown
    assert one["folder"] != two["folder"] and two["open"] == two["folder"]
    assert two["names"] == ["Pete Rammer", "Lola Corredor"]
    assert two["statuses"] <= {"pete_rammer", "lola_corredor"} and two["pool"] == []  # by id


def test_the_world_doesnt_wait(monkeypatch, tmp_path):
    """web-world, "The world doesn't wait": in the loop, New world's Ashford opens its party picker, no warning."""
    from fights.present.campaign import Party  # noqa: PLC0415

    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "new_world")
    h.press("enter")
    assert isinstance(h.presenter, PS.WorldPick)
    h.press("enter")
    assert isinstance(h.presenter, Party) and not h.exited
    assert not any("isn't in the web version" in n for n, _ in h.notifications)


def test_picking_and_filling_a_scenario(monkeypatch, tmp_path):
    """The scenarios spec: no arguments, "New scenario", Wolves in the Park, its three slots filled (the loop)."""
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "new_scenario")
    h.press("enter")
    assert isinstance(h.presenter, SC.ScenarioPick)
    h.highlight(
        "scnlist",
        next(
            f"e{i}"
            for i, e in enumerate(h.presenter.entries)
            if (e.get("scenario") or {}).get("name") == "Wolves in the Park"
        ),
    )
    h.press("enter")
    assert isinstance(h.presenter, SC.Slots)
    for i, name in enumerate(("aida_grassi", "zoie_ross", "pete_rammer")):
        h.pick(f"slot{i}", fighter(name))
    h.press("enter")
    fight = h.presenter
    assert isinstance(fight, FightPresenter)
    names = [c["name"] for c in fight.chars]
    assert fight.grid["name"] == "City Park" and fight.scenario_name == "Wolves in the Park"
    assert {"Aida Grassi", "Zoie Ross", "Pete Rammer"} <= set(names)
    assert sum(n.startswith("Wolf") for n in names) == 4
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home)


def test_no_usable_scenario(monkeypatch, tmp_path):
    (tmp_path / "empty").mkdir()
    shown = {}

    def pick(h):
        highlight(h, "new_scenario")
        h.press("enter")
        shown["message"] = h.message
        shown["running"] = not h.exited
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [pick])
    argv(monkeypatch, tmp_path, "--scenarios", tmp_path / "empty")
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert shown["message"].startswith("no usable scenario") and shown["running"]


def test_an_error_comes_back_to_the_menu(monkeypatch, tmp_path):
    """A saved fight nobody is left in: the menu comes back saying so, the program goes on."""
    fight_folder(tmp_path / "logs", "2026-10-22_090000")
    shown = {}

    def pick(h):
        highlight(h, "run0")
        h.press("enter")

    def again(h):
        shown["message"] = h.message
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [pick, again])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, FS.StartApp]
    assert "nobody is left in that fight" in shown["message"]


def test_resuming_a_fight_that_is_over(monkeypatch, tmp_path):
    """web-shell / fight-screen, "A finished fight is resumed": it opens from the menu at its end."""
    folder = fight_folder(tmp_path / "logs", "2026-10-22_090000", "aida_grassi", "zoie_ross")
    session = R.open_fight(folder)
    for n, hp in (("aida_grassi", 5), ("zoie_ross", -90)):
        session.edit(session.join(R.load(fighter(n))))["hp"] = hp
    session.save()
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "run0")
    h.press("enter")
    assert isinstance(h.presenter, FightPresenter) and h.presenter.over


def test_the_keys_reference_has_the_start_group():
    assert (FS.StartApp.HELP_GROUP, PS.Home.HELP_GROUP, PS.Menu.HELP_GROUP) == ("Start menu", "Home", "New and Resume")
    assert {b.key for b in FS.StartApp.BINDINGS} == {"ctrl+q", "question_mark"}
    assert {"n", "r"} <= {b.key for b in PS.Home.BINDINGS}
    assert {"enter", "escape"} <= {b.key for b in PS.Menu.BINDINGS}
    assert all(isinstance(b, KY.Binding) for b in PS.Menu.BINDINGS) and KeysPresenter.MODAL
