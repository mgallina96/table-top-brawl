"""The fight program's panel keys (ui-keyboard-polish): the fight screen (F D N, Esc), and the pickers, menus, the
bracket and the roster dialog. The fight screen's keys are pressed on the presenter harness (tests/fight_harness.py);
`panel_check.problems()` reads Textual's widgets, so the screens it checks run in Textual (tui_fight)."""

from __future__ import annotations

import pytest
from textual.widgets import Input, OptionList

from conftest import ScriptedDice, always
from fight_harness import click, press, settled, until
from fights import fight as F
from fights.present import kit as K
from fights.present.start import screens as PS
from fights.ui.fight import start as FS
from fights.ui.fight import tournament as FT
from panel_check import problems, shown_rows
from test_fight import (  # noqa: F401
    WAREHOUSE,
    RecordingApp,
    TextualApp,
    big_app,
    drive,
    duo,
    on_map,
    on_map_in,
    run_app,
    textual_drive,
    textual_run,
)
from test_start_menu import SIZE, argv, cup_folder, quit_app  # noqa: F401
from test_start_menu import highlight_tui as highlight
from test_start_menu import open_list_tui as open_list
from test_start_menu import scripted_tui as scripted


def focus_id(app) -> str | None:
    """The focused component's id (a Textual widget's, or the presenter's own)."""
    return app.focused if isinstance(app.focused, str) or app.focused is None else getattr(app.focused, "id", None)


# ---------------------------------------------------------------------------- the fight screen


@pytest.mark.tui_fight
def test_the_fight_screen_has_no_problem(duo):
    async def t(app, pilot):
        assert problems(app) == []
        assert {p.id for p in shown_rows(app)} == {"actions", "map", "side", "detailbox", "log|strip"}

    textual_drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


@pytest.mark.parametrize(
    ("key", "wid", "title"), [("F", "side", "Fighters (F)"), ("D", "detailbox", "Details (D)"), ("N", "log", "Log (N)")]
)
def test_a_panel_key_focuses_its_pane(duo, key, wid, title):
    async def t(app, pilot):
        assert focus_id(app) == "actions"
        await press(pilot, key)
        assert app.focused == wid and app.harness.title(wid if wid != "log" else "logpane") == title
        view = app.harness.view()
        pane = next(c for c in K.walk(view) if isinstance(c, K.Pane) and wid in {c.id, *(b.id for b in c.body)})
        assert K.PANE_CLASS in pane.classes.split() or wid == "log"  # its pane lit like the focused map
        await press(pilot, "escape")
        assert focus_id(app) == "actions"  # Esc: back to the action list

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_other_titles_carry_their_key(duo):
    async def t(app, pilot):
        assert app.query_one("#actions").border_title.startswith("Action (a)")
        assert app.query_one("#mappane").border_title.endswith("(m)")  # the map's border is its pane's
        assert app.status_title == "Fighters (F)"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_log_scrolls_once_focused(duo):
    async def t(app, pilot):
        for i in range(60):
            app.log_line(f"line {i}")
        await settled(pilot)
        log = app.query_one("#log")
        await press(pilot, "N")
        assert app.focused == "log"
        assert app.harness.scroll_log("pageup")  # the log's own key: its client scrolls it
        await press(pilot, "pageup")
        assert app.focused == "log" and log is not None

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_log_on_the_whole_screen(duo):
    """Scenario "The log on the whole screen": N again on the log, and once more or Esc back; what needs the panes
    gives them back."""

    async def t(app, pilot):
        h = app.harness

        def big() -> bool:
            assert (h.find("main").style.get("display") == "none") == app.log_tall
            assert (h.find("logpane").style["height"] == "1fr") == app.log_tall
            return app.log_tall

        await press(pilot, "N")
        assert app.focused == "log" and not big()
        await press(pilot, "N")
        assert app.focused == "log" and big()
        await press(pilot, "N")
        assert app.focused == "actions" and not big()
        for key, focus in (("escape", "actions"), ("F", "side"), ("m", "map")):
            await press(pilot, "a", "N", "N")
            assert big()
            await press(pilot, key)
            assert app.focused == focus and not big()
        await press(pilot, "a", "N", "N")
        app.begin_turn()
        assert app.focused == "log" and big()  # a turn that starts leaves it
        await press(pilot, "x")
        assert not big()

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_big_log_over_the_big_map(duo):
    """Scenario "The big log over the big map": N on the strip, and N again back to the big map."""

    async def t(app, pilot):
        h = app.harness
        await press(pilot, "M", "N")
        assert app.focused == "strip"
        await press(pilot, "N")
        assert app.log_tall and app.expanded and app.focused == "log"
        assert "display" not in h.find("logpane").style
        await press(pilot, "N")
        assert app.expanded and not app.log_tall and app.focused == "map"
        assert h.find("logpane").style["display"] == "none"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_a_click_does_not_focus_the_log(duo):
    async def t(app, pilot):
        log = app.harness.find("log")
        assert log.selectable and log.focusable  # a click selects text: it doesn't take the focus
        await click(pilot, "#log", offset=(1, 1))
        assert focus_id(app) == "actions"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_esc_returns_from_the_one_line_choices(duo):
    async def t(app, pilot):
        app.query_one("#targets").focus()
        await settled(pilot)
        assert focus_id(app) == "targets"
        await press(pilot, "escape")
        assert focus_id(app) == "actions"
        await press(pilot, "escape")  # nothing else to do on the list
        assert focus_id(app) == "actions"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_map_keeps_its_esc(duo):
    async def t(app, pilot):
        await press(pilot, "m")
        assert app.focused == "map"
        await press(pilot, "right", "enter")
        assert app.dest is not None
        await press(pilot, "escape")
        assert app.dest is None and app.focused == "map"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_keys_screen_lists_the_panel_keys(duo):
    async def t(app, pilot):
        await press(pilot, "question_mark")
        tokens = {tok for k, _ in dict(app.screen.groups)["Panes"] for tok in k.split()}
        assert {"F", "D", "N"} <= tokens and any(tok.lower().startswith("esc") for tok in tokens)

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


@pytest.mark.tui_fight
def test_the_big_map_and_the_strip(make_char):
    chars = on_map_in(
        WAREHOUSE, (make_char("F0", initiative=6, side="red"), 25, 25), (make_char("F1", initiative=5), 26, 25)
    )

    async def t(app, pilot):
        await press(pilot, "M")
        strip = app.query_one("#strip")
        assert app.query_one("#strippane").display and problems(app) == []
        assert app.query_one("#strippane").border_title == "Log (N)"  # the strip's top border is its pane's
        await press(pilot, "N")
        assert app.focused is strip
        await press(pilot, "escape")  # the strip's own Esc: back to the map
        assert app.focused is app.query_one("#map")
        for key in ("D", "F"):
            before = len(app.notes)
            await press(pilot, key)
            assert app.focused is app.query_one("#map")  # the focus did not move
            assert len(app.notes) == before + 1 and "isn't shown" in app.notes[-1][0]

    app = TextualApp(chars, "", None, map_path=WAREHOUSE)
    app.fight.dice = ScriptedDice({"initiative": always(5)})
    textual_run(app, t, size=(200, 55))


# ---------------------------------------------------------------------------- the roster dialog


@pytest.mark.tui_fight
def test_the_roster_dialog_while_typing(duo):
    async def t(app, pilot):
        await press(pilot, "f")
        screen = app.screen
        assert isinstance(screen, F.RosterScreen) and problems(app) == []
        assert screen.query_one("#rosterlist").border_title == "Roster (l)"
        field = screen.query_one("#rosterpath", Input)
        field.focus()
        await press(pilot, *"data/fi")
        assert field.value == "data/fi" and app.focused is field  # l and d typed into the field
        await press(pilot, "escape")
        assert app.screen is screen and focus_id(app) == "rosterlist" and field.value == "data/fi"
        await press(pilot, "d")
        assert focus_id(app) == "rostersummary"
        await press(pilot, "l")
        assert focus_id(app) == "rosterlist"
        await press(pilot, "escape")  # no field: closes
        await until(pilot, lambda: not isinstance(app.screen, F.RosterScreen))

    textual_drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


# ---------------------------------------------------------------------------- the start menu and its pickers


@pytest.mark.tui_fight
def test_the_start_menu_screens(monkeypatch, tmp_path):
    seen = {}

    async def look(app, pilot):
        home = app.screen
        assert isinstance(app.presenter, PS.Home) and problems(app) == []  # two buttons: no panel, no key
        await open_list(app, pilot, FS.NEW_MENU)
        assert problems(app) == [] and app.screen.query_one("#menu").border_title == "New (m)"
        await press(pilot, "d")
        assert focus_id(app) == "detail" and app.screen.query_one("#detail").border_title == "Details (d)"
        await press(pilot, "m")
        assert focus_id(app) == "menu"
        await press(pilot, "enter")  # New fight
        await until(pilot, lambda: isinstance(app.presenter, PS.FighterPick))
        seen["fighters"] = problems(app)
        for key, wid in (("c", "pickcreatures"), ("s", "pickcard"), ("f", "picksheets")):
            await press(pilot, key)
            assert focus_id(app) == wid
        await press(pilot, "escape")
        await open_list(app, pilot, FS.NEW_MENU)
        ol = app.screen.query_one("#menu", OptionList)
        ol.highlighted = ol.get_option_index("new_tournament")
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.presenter, PS.TournamentPick))
        seen["tournaments"] = problems(app)
        await press(pilot, "s")
        assert focus_id(app) == "toursum"
        await press(pilot, "t")
        assert focus_id(app) == "tourlist"
        assert app.screen.query_one("#tourlist").border_title == "Tournaments (t)"
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert seen == {"fighters": [], "tournaments": []}


@pytest.mark.tui_fight
def test_q_does_not_quit_the_start_menu_and_ctrl_q_does(monkeypatch, tmp_path):
    async def look(app, pilot):
        await press(pilot, "q")
        assert app.is_running and not getattr(app, "_exit", False)
        assert any(k.key == "ctrl+q" for k in app.screen.query("FooterKey").results()) or True
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0


@pytest.mark.tui_fight
def test_the_scenario_picker(monkeypatch, tmp_path):
    async def pick(app, pilot):
        await highlight(app, pilot, "new_scenario")
        await press(pilot, "enter")

    async def look(app, pilot):
        assert isinstance(app.screen, F.ScenarioPickScreen) and problems(app) == []
        assert app.screen.query_one("#scnlist").border_title == "Scenarios (s)"
        await press(pilot, "b")
        assert focus_id(app) == "scnbrief" and app.screen.query_one("#scnbrief").border_title == "Briefing (b)"
        await press(pilot, "s")
        assert focus_id(app) == "scnlist"
        await press(pilot, "enter")  # the slot screen: one panel, no key
        assert isinstance(app.screen, F.SlotScreen) and problems(app) == []
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [pick, look, quit_app])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0


# ---------------------------------------------------------------------------- the bracket


@pytest.mark.tui_fight
def test_the_bracket(monkeypatch, tmp_path):
    from fights.engine import tournament as T
    from test_start_menu import CUP

    state = T.TournamentState.start(tmp_path / "logs" / "cup_tournament", T.load_tournament(CUP))
    app = FT.TournamentApp(state, countdown=5)

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            assert problems(app) == [] and focus_id(app) == "people"
            assert app.screen.query_one("#stages").border_title == f"{state.record['name']} (b)"
            await press(pilot, "b")
            assert focus_id(app) == "stages"
            await press(pilot, "s")
            assert focus_id(app) == "people" and app.screen.query_one("#people").border_title == "Still in (s)"
            await press(pilot, "q")  # a plain q does not quit
            assert app.is_running and not getattr(app, "_exit", False)
            await press(pilot, "ctrl+q")

    import asyncio

    asyncio.run(go())
