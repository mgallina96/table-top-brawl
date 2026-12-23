"""The fight program's panel keys (ui-keyboard-polish, test-suite): the fight screen (a m l f d s, z q, Esc), and the pickers,
menus, the bracket and the roster dialog, on the presenter harness (tests/fight_harness.py, tests/present.py);
`panel_check.problems()` reads the presenter's view."""

from __future__ import annotations

import pytest

from conftest import ScriptedDice, always
from fight_harness import click, press, settled
from fights import fight as F
from fights.engine import tournament as T
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import scenario as SC
from fights.present import tournament as PT
from fights.present.fight import screens as FDS
from fights.present.start import runs as PS_RUNS
from fights.present.start import screens as PS
from panel_check import lettered, problems, shown_rows_of
from present import Harness
from test_fight import (  # noqa: F401
    WAREHOUSE,
    RecordingApp,
    big_app,
    drive,
    duo,
    on_map,
    on_map_in,
    run_app,
)
from test_start_menu import CUP, SIZE, argv, highlight, open_list, scripted


def focus_id(app) -> str | None:
    """The focused component's id (the presenter's own)."""
    return app.focused if isinstance(app.focused, str) or app.focused is None else getattr(app.focused, "id", None)


# ---------------------------------------------------------------------------- the fight screen


def test_the_fight_screen_has_no_problem(duo):
    async def t(app, pilot):
        assert problems(app, app.harness.program.BINDINGS) == [] == lettered(app)
        assert {p.id for p in shown_rows_of(app)} == {"actions", "map", "side", "detailbox", "log"}

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_a_letter_bound_by_the_map(duo, monkeypatch):
    """Scenario "A letter bound by the map": a letter among the fight's map keys fails the check, naming it."""

    async def t(app, pilot):
        app.maps["map"].keys = (*app.maps["map"].keys, KY.Binding("h", "step(-1,0)", "Move the cursor"))
        assert lettered(app) == ["Map#map binds 'h' to step(-1,0)"]

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_a_pane_without_a_row_is_a_problem(duo, monkeypatch):
    """test-suite, "A new pane without a key": a focusable scroll pane added to the fight screen's view with no
    PANELS row fails the check, naming the component and its id."""

    async def t(app, pilot):
        view = type(app).view

        def with_a_pane(self):
            root = view(self)
            return K.Root(*root.children, K.Pane("Extra", body=(K.Static("x"),), id="extrapane", scroll=True))

        monkeypatch.setattr(type(app), "view", with_a_pane)
        assert "Pane#extrapane has no row in PANELS" in problems(app)

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_a_key_already_taken_is_a_problem(duo, monkeypatch):
    """test-suite, "A key that is already taken": a panel given `v`, which the focused map binds, fails naming `v`
    and the map."""
    from fights.present.fight.screen import FightPresenter

    rows = tuple(p if p.id != "map" else p._replace(key="v") for p in FightPresenter.PANELS)

    async def t(app, pilot):
        monkeypatch.setattr(type(app), "PANELS", rows)
        app.board.map_view()  # the map drawn with its (m) gone: the title check names it too
        found = problems(app)
        assert any("'v'" in f and "Map#map" in f for f in found), found

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


@pytest.mark.parametrize(
    ("key", "wid", "title"), [("f", "side", "Fighters (f)"), ("d", "detailbox", "Details (d)"), ("l", "log", "Log (l)")]
)
def test_a_panel_key_focuses_its_pane(duo, key, wid, title):
    """The panel's key focuses it and shows it; pressed twice ("Pressed twice") it changes nothing."""

    async def t(app, pilot):
        assert focus_id(app) == "actions"
        for _ in range(2):
            await press(pilot, key)
            assert app.focused == wid and app.harness.title(wid if wid != "log" else "logpane") == title
            assert not app.whole and not app.unseen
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
        assert app.status_title == "Fighters (f)"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_log_scrolls_once_focused(duo):
    async def t(app, pilot):
        for i in range(60):
            app.log_line(f"line {i}")
        await settled(pilot)
        await press(pilot, "l")
        assert app.focused == "log"
        assert app.harness.scroll_log("pageup")  # the log's own key: its client scrolls it
        await press(pilot, "pageup")
        assert app.focused == "log"

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_log_maximised(duo):
    """Scenarios "The log maximised", "Already maximised", "Another panel maximised" and "Acting": `z` gives the log the
    screen and takes it back; its own key leaves it maximised; what goes elsewhere gives the panes back."""

    async def t(app, pilot):
        def big() -> bool:
            assert app.covered() == (app.whole == "log")
            return app.whole == "log"

        await press(pilot, "l", "z")
        assert app.focused == "log" and big()
        await press(pilot, "l")
        assert app.focused == "log" and big()
        await press(pilot, "z")
        assert app.focused == "log" and not big()
        for key, focus in (("escape", "actions"), ("f", "side"), ("m", "map"), ("a", "actions")):
            await press(pilot, "l", "z")
            assert big()
            await press(pilot, key)
            assert app.focused == focus and not big()
        await press(pilot, "l", "z", "q")  # hidden from the whole screen: the others back in their places
        assert app.focused == "actions" and not big() and "logpane" in app.unseen
        await press(pilot, "l", "z")
        app.begin_turn()
        assert app.focused == "log" and big()  # a turn that starts leaves it
        await press(pilot, "x")
        assert not big()

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


@pytest.mark.parametrize(
    ("key", "wid", "pane"),
    [("f", "side", "side"), ("d", "detailbox", "detailbox"), ("m", "map", "mappane"), ("l", "log", "logpane")],
)
def test_a_panel_hidden_and_back(duo, key, wid, pane):
    """Scenarios "The fighters maximised" and "A hidden panel" (what the page tells): `z`, `q`, and its key again."""

    async def t(app, pilot):
        await press(pilot, key, "z")
        assert app.whole == wid and app.focused == wid
        await press(pilot, "q")
        assert app.focused == "actions" and app.unseen == {pane} and not app.whole
        await press(pilot, key)
        assert app.focused == wid and not app.unseen

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_actions_stay(duo):
    """Scenario "The actions stay": `q` on the actions, and on a one-line choice, hides nothing; `z` makes them big."""

    async def t(app, pilot):
        await press(pilot, "q")
        assert app.focused == "actions" and not app.unseen
        app.focused = "targets"
        await press(pilot, "q")
        assert app.focused == "targets" and not app.unseen
        await press(pilot, "z")
        assert app.whole == "actions" and app.focused == "targets"
        await press(pilot, "z")
        assert not app.whole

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


def test_esc_from_the_details(duo):
    """Scenario "Back from the details": Esc on the details goes to the action list."""

    async def t(app, pilot):
        await press(pilot, "d")
        assert app.focused == "detailbox"
        await press(pilot, "escape")
        assert app.focused == "actions"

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
        tokens = {tok for k, *_ in dict(app.screen.groups)["Panels"] for tok in k.split()}
        assert {"a", "m", "l", "f", "d", "s", "z", "q", "v"} <= tokens and any(tok.lower().startswith("esc") for tok in tokens)

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


def test_the_big_map_and_the_strip(make_char):
    chars = on_map_in(
        WAREHOUSE, (make_char("F0", initiative=6, side="red"), 25, 25), (make_char("F1", initiative=5), 26, 25)
    )

    async def t(app, pilot):
        h = app.harness
        await press(pilot, "m", "z")
        assert problems(app) == [] and app.whole == "map"
        assert h.title("strippane") == "Log"  # the strip's top border is its pane's: no key, it is never focused
        assert not h.find("strip").focusable
        for key, wid in (("l", "log"), ("d", "detailbox"), ("f", "side")):
            await press(pilot, "m", "z", key)
            assert app.focused == wid and not app.whole  # the panes back, the panel focused

    app = RecordingApp(chars, "", None, map_path=WAREHOUSE)
    app.dice = ScriptedDice({"initiative": always(5)})
    run_app(app, t, size=(200, 55))


# ---------------------------------------------------------------------------- the roster dialog


def test_the_roster_dialog_while_typing(duo):
    async def t(app, pilot):
        h = app.harness
        await press(pilot, "F")
        dialog = h.presenter
        assert isinstance(dialog, FDS.RosterDialog) and problems(dialog) == []
        assert h.title("rosterlist") == "Roster (l)"
        await click(pilot, "#rosterpath")
        await press(pilot, *"data/fi")
        assert dialog.values["rosterpath"] == "data/fi" and h.focused == "rosterpath"  # l and d typed into the field
        await press(pilot, "escape")
        assert h.presenter is dialog and h.focused == "rosterlist" and dialog.values["rosterpath"] == "data/fi"
        await press(pilot, "d")
        assert h.focused == "rostersummary"
        await press(pilot, "l")
        assert h.focused == "rosterlist"
        await press(pilot, "escape")  # no field: closes
        assert not isinstance(h.presenter, FDS.RosterDialog)

    drive(on_map((duo[0], 2, 4), (duo[1], 5, 4)), t, init=(5, 1))


# ---------------------------------------------------------------------------- the start menu and its pickers


def test_the_start_menu_screens(monkeypatch, tmp_path):
    seen = {}

    def look(h):
        assert isinstance(h.presenter, PS.Home) and problems(h.presenter) == []  # two buttons: no panel, no key
        open_list(h, PS_RUNS.NEW_MENU)
        assert problems(h.presenter) == [] and h.title("menu") == "New (m)"
        h.press("d")
        assert h.focused == "detail" and h.title("detail") == "Details (d)"
        h.press("m")
        assert h.focused == "menu"
        h.press("enter")  # New fight
        assert isinstance(h.presenter, PS.FighterPick)
        seen["fighters"] = problems(h.presenter)
        for key, wid in (("c", "pickcreatures"), ("s", "pickcard"), ("f", "picksheets")):
            h.press(key)
            assert h.focused == wid
        h.press("escape")
        highlight(h, "new_tournament")
        h.press("enter")
        assert isinstance(h.presenter, PS.TournamentPick)
        seen["tournaments"] = problems(h.presenter)
        h.press("s")
        assert h.focused == "toursum"
        h.press("t")
        assert h.focused == "tourlist" and h.title("tourlist") == "Tournaments (t)"
        h.press("ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert seen == {"fighters": [], "tournaments": []}


def test_q_does_not_quit_the_start_menu_and_ctrl_q_does(monkeypatch, tmp_path):
    def look(h):
        h.press("q")
        assert not h.exited
        h.press("ctrl+q")
        assert h.exited

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0


def test_the_scenario_picker(monkeypatch, tmp_path):
    def pick(h):
        highlight(h, "new_scenario")
        h.press("enter")
        assert isinstance(h.presenter, SC.ScenarioPick) and problems(h.presenter) == []
        assert h.title("scnlist") == "Scenarios (s)"
        h.press("b")
        assert h.focused == "scnbrief" and h.title("scnbrief") == "Briefing (b)"
        h.press("s")
        assert h.focused == "scnlist"
        h.press("enter")  # the slot screen: one panel, no key
        assert isinstance(h.presenter, SC.Slots) and problems(h.presenter) == []
        h.press("ctrl+q")  # the scenario left: the menu again

    scripted(monkeypatch, [pick, lambda h: h.press("ctrl+q")])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0


# ---------------------------------------------------------------------------- the bracket


def test_the_bracket(tmp_path):
    state = T.TournamentState.start(tmp_path / "logs" / "cup_tournament", T.load_tournament(CUP))
    h = Harness(PT.Bracket(state, countdown=5), SIZE)
    assert problems(h.presenter, h.program.BINDINGS) == [] and h.focused == "people"
    assert h.title("stages") == f"{state.record['name']} (b)"
    h.press("b")
    assert h.focused == "stages"
    h.press("s")
    assert h.focused == "people" and h.title("people") == "Still in (s)"
    h.press("q")  # a plain q does not quit
    assert not h.exited
    h.press("ctrl+q")
    assert h.exited
