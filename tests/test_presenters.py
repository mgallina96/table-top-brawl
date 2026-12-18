"""The presenter framework (the ui-presenters spec): the kit, the behaviours' parity with Textual's widgets, key
routing and focus, timers and workers, the harness (tests/present.py).

The parity tests compare the kit's behaviours with Textual's widgets' states, frozen as syrupy snapshots
(tests/frozen.py) before Textual was removed."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.text import Text

import frozen as FZ
from fights import fight as F
from fights.engine import resolve as R
from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter
from fights.present.start import runs as RN
from fights.present.start import screens as PS
from present import Harness

SIZE = (160, 45)


def start_menu(tmp_path, **kw) -> PS.StartMenu:
    """The start menu's program over the fixtures, its logs in tmp_path."""
    return PS.StartMenu(
        logs=tmp_path / "logs",
        fighters=F.FIGHTERS_PATH,
        scenarios=R.SCENARIOS_PATH,
        tournaments=R.TOURNAMENTS_PATH,
        **kw,
    )


# =========================================================================== the kit


def test_a_panes_title(tmp_path):
    """The New menu's view: its list is a Pane titled "New (m)" holding an OptionList of the five New entries."""
    h = Harness(start_menu(tmp_path), SIZE)
    h.press("n")
    pane = next(c for c in K.walk(h.view()) if isinstance(c, K.Pane) and c.is_list)
    assert pane.border_title == "New (m)"
    (ol,) = pane.body
    assert isinstance(ol, K.OptionList) and ol.id == "menu"
    assert [o.label.plain.split("\n")[0] for o in ol.options] == [
        "New fight",
        "New scenario",
        "New tournament",
        "New campaign",
        "New world",
    ]


def test_a_style_outside_the_subset_is_refused():
    with pytest.raises(ValueError, match="overflow"):
        K.Static("x", id="s", style={"overflow": "hidden"})
    assert K.Static("x", id="s", style={"width": "1fr", "color": "$warning"}).style["width"] == "1fr"


# =========================================================================== the behaviours, against Textual's


def drive_kit(component, keys, read, page=10) -> list:
    """Press `keys` on the kit's `component` through fights.present.behave, applying its events; `read` after each."""
    seen = []
    for key in keys:
        for event in BH.answer(component, key, page) or []:
            if isinstance(event, EV.Highlighted):
                component.highlighted = event.index
            elif isinstance(event, EV.Toggled):
                ticked = [o for o in component.selected if o != event.option]
                component.selected = (*ticked, event.option) if event.on else tuple(ticked)
        seen.append(read(component))
    return seen


def test_thirty_options_one_disabled(snapshot):
    keys = ["down", "down", "pagedown", "end", "up", "home", "up"]  # the last: up from the first wraps
    labels = [f"option {i}" for i in range(30)]
    options = tuple(K.Option(f"o{i}", t, disabled=i == 2) for i, t in enumerate(labels))
    kit = drive_kit(
        K.OptionList(id="probe", options=options, highlighted=BH.first_enabled(options)), keys, lambda c: c.highlighted
    )

    FZ.check(snapshot, keys, kit)
    assert 2 not in kit
    assert kit == [1, 3, 13, 29, 28, 0, 29]


def test_ticking_a_fighter(snapshot):
    keys = ["down", "space", "space", "down", "space"]
    names = ["Aida Grassi", "Zoie Ross", "Pete Rammer"]
    kit = drive_kit(
        K.SelectionList(id="probe", options=tuple(K.Option(f"f{i}", n) for i, n in enumerate(names)), highlighted=0),
        keys,
        lambda c: sorted(c.selected),
    )

    FZ.check(snapshot, keys, kit)
    assert kit[-1] == ["f2"]


def test_multi_line_options_page_alike(snapshot):
    """A page counts lines, not options: two-line options (the start menu's) page as Textual's do."""
    keys = ["down", "pagedown", "pagedown", "pageup", "end", "pageup"]
    options = tuple(K.Option(f"r{i}", f"run {i}\nline") for i in range(20))
    kit = drive_kit(K.OptionList(id="probe", options=options, highlighted=0), keys, lambda c: c.highlighted)

    FZ.check(snapshot, keys, kit)


def test_the_keys_are_shown_as_textual_shows_them(snapshot):
    keys = [
        "ctrl+q",
        "question_mark",
        "escape",
        "enter",
        "plus",
        "minus",
        "space",
        "left",
        "f5",
        "ctrl+l",
        "n",
        "pagedown",
        "slash",
        "underscore",
        "full_stop",
        "less_than_sign",
        "shift+tab",
        "ctrl+shift+z",
    ]
    kit = [KY.key_display(KY.Binding(key, "x")) for key in keys]

    FZ.check(snapshot, keys, kit)


def test_a_button_and_a_field():
    assert BH.answer(K.Button(id="b", label="Go"), "enter") == [EV.Pressed("b")]
    assert BH.answer(K.Button(id="b", label="Go"), "space") is None
    field = K.Input(id="f", value="ab")
    assert BH.answer(field, "c") == [EV.Changed("f", "abc")]
    assert BH.answer(field, "question_mark") == [EV.Changed("f", "ab?")]
    assert BH.answer(field, "backspace") == [EV.Changed("f", "a")]
    assert BH.answer(field, "ctrl+s") is None


# =========================================================================== keys and focus


class FieldPresenter(Presenter):
    """A text field in a scroll pane beside a list; `q` bound to quitting the field's screen."""

    BINDINGS = (KY.Binding("q", "quit_screen", "Quit"),)

    def __init__(self) -> None:
        super().__init__()
        self.focused = "name"
        self.quits = 0

    def view(self) -> K.Root:
        field = K.Input(id="name", value=self.values.get("name", ""))
        pane = K.Pane(title="Form", key="f", body=(field,), id="form", scroll=True)
        ol = K.OptionList(id="list", options=(K.Option("a", "A"), K.Option("b", "B")))
        return K.Root(K.Header(), pane, K.Pane(title="List", key="l", body=(ol,)), K.Footer())

    def action_quit_screen(self) -> None:
        self.quits += 1


def test_a_letter_in_a_text_field():
    h = Harness(FieldPresenter())
    h.press("q")
    assert h.find("name").value.endswith("q") and h.presenter.quits == 0
    h.press("escape")  # out of the field, to its pane: now q is the binding's
    assert h.focused == "form"
    h.press("q")
    assert h.presenter.quits == 1 and h.find("name").value == "q"


def test_tab_goes_through_the_focusable_components_in_view_order():
    h = Harness(FieldPresenter())
    assert h.focused == "name"
    h.press("tab")
    assert h.focused == "list"
    h.press("tab")
    assert h.focused == "form"  # wraps; the scroll pane takes the focus too, before what it holds
    h.press("tab")
    assert h.focused == "name"
    h.press("shift+tab")
    assert h.focused == "form"


def test_focusing_the_details(tmp_path):
    h = Harness(start_menu(tmp_path), SIZE)
    h.press("n")
    assert h.focused == "menu"
    h.press("d")
    assert h.focused == "detail" and h.title("detail") == "Details (d)"
    h.press("m")
    assert h.focused == "menu"


class HiddenPresenter(Presenter):
    PANELS = (KY.Panel("shown", "Shown", "s"), KY.Panel("gone", "Gone", "g"))
    BINDINGS = tuple(KY.panel_bindings(PANELS))

    def view(self) -> K.Root:
        return K.Root(
            K.Pane(title="Shown", key="s", body=(K.OptionList(id="shown"),)),
            K.Pane(title="Gone", key="g", body=(K.OptionList(id="gone", style={"display": "none"}),)),
        )


def test_a_panel_that_isnt_shown():
    h = Harness(HiddenPresenter())
    h.press("g")
    assert h.notifications == [("The gone pane isn't shown now", "warning")] and h.focused is None
    h.press("s")
    assert h.focused == "shown"


# =========================================================================== timers and workers


class Clocked(Presenter):
    def __init__(self) -> None:
        super().__init__()
        self.fired: list[str] = []
        self.done: list = []

    def mounted(self) -> None:
        self.ctx.set_timer(2, "tick")
        self.ctx.run_worker(lambda: 6 * 7, "answer")

    def view(self) -> K.Root:
        return K.Root(K.Static(", ".join(self.fired) or str(self.done), id="out"))

    def on_timer(self, event: EV.Timer) -> None:
        self.fired.append(event.name)

    def on_worker_done(self, event: EV.WorkerDone) -> None:
        self.done.append((event.name, event.result))


def test_a_timer_that_falls_due():
    h = Harness(Clocked())
    h.advance(1.9)
    assert h.presenter.fired == []
    h.advance(0.1)
    assert h.presenter.fired == ["tick"]


def test_a_worker_runs_when_the_test_lets_it():
    h = Harness(Clocked())
    assert h.presenter.done == []
    assert h.run_workers() == 1
    assert h.presenter.done == [("answer", 42)]


# =========================================================================== the harness and the start menu


def test_the_new_menu_in_the_harness(tmp_path):
    h = Harness(start_menu(tmp_path), SIZE)
    h.press("n", "down", "enter")
    assert h.exited and h.return_value == RN.Choice(RN.SCENARIO)


def test_a_click_presses_a_button(tmp_path):
    h = Harness(start_menu(tmp_path), SIZE)
    h.click("home-new")
    assert isinstance(h.presenter, PS.Menu) and h.presenter.kind == RN.NEW_MENU
    h.click("menu", option="new_fight")
    assert isinstance(h.presenter, PS.FighterPick)


def test_only_the_focused_home_button_is_lit(tmp_path):
    """fight-screen, "One button lit": the focused button alone is primary (a fixed primary New read as a second
    focus once Resume had it)."""
    h = Harness(start_menu(tmp_path), SIZE)
    assert (h.find("home-new").variant, h.find("home-resume").variant) == ("primary", "default")
    h.press("right")
    assert h.presenter.focused == "home-resume"
    assert (h.find("home-new").variant, h.find("home-resume").variant) == ("default", "primary")


def test_text_kinds():
    """A Static holds Rich text or a markup string; the harness reads both."""
    h = Harness(Clocked())
    assert h.text("out") == "[]"
    assert isinstance(K.Static(Text("a"), id="x").text, Text)
    assert Path(__file__).name == "test_presenters.py"
