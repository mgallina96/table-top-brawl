"""The fight's kit components (`web-fight`): `Selector` and `Log`, the focus style, the clipboard through the context.

The parity tests drive Textual (the adapter's widget, or Textual's own) and the kit with the same input and compare
after each step; they start an app, so they carry `tui_fight`. The rest run on the harness or the web host, no
marker.
"""

from __future__ import annotations

import asyncio

import pytest
from rich.text import Text
from textual.widgets import Select

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import style as ST
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
from fights.web import host as WH
from present import Harness
from web_tree import node, words
import frozen as FZ
from test_presenters import drive_textual
from tui import press, settled, until

SIZE = (100, 30)
TARGETS = tuple((f"t{i}", Text(f"Fighter {i}")) for i in range(4))


class Panel(Presenter):
    """A selector over a log: the turn panel's Target line and the fight's log, in miniature."""

    BINDINGS = (
        KY.Binding("w", "write(3)", "Write three"),
        KY.Binding("x", "write(1)", "Write one"),
        KY.Binding("s", "summary", "Copy the summary"),
        KY.Binding("ctrl+c", "copy_selection", "Copy the selection"),
        KY.Binding("n", "focus_log", "The log"),
    )

    def __init__(self, lines: int = 40) -> None:
        super().__init__()
        self.buffer = K.LogBuffer()
        for i in range(lines):
            self.buffer.write(Text(f"line {i}", style="green" if i % 2 else ""))
        self.values["targets"] = TARGETS[0][0]
        self.focused = "targets"

    def view(self) -> K.Root:
        ids = [i for i, _ in TARGETS]
        return K.Root(
            K.Selector(id="targets", title="Target", key="t", items=TARGETS, index=ids.index(self.values["targets"])),
            K.Log(
                id="log", buffer=self.buffer, wrap=True, follow=K.FOLLOW_BOTTOM, selectable=True, style={"height": "10"}
            ),
            K.Static("below", id="below"),
        )

    def action_write(self, n: int) -> None:
        for _ in range(n):
            self.buffer.write(f"new line {self.buffer.written}")

    def action_summary(self) -> None:
        self.ctx.copy("Aida jabs Zoie.")
        self.ctx.notify("Copied the turn's summary")

    def action_copy_selection(self) -> None:
        text = self.text_selected.get("log", "")
        if text:
            self.ctx.copy(text)
            self.ctx.notify("Copied")

    def action_focus_log(self) -> None:
        self.focused = "log"


class PanelProgram(Program):
    TITLE = "Panel"
    BINDINGS = ()
    PALETTE = False

    def __init__(self, presenter: Panel) -> None:
        self.presenter = presenter

    def first(self) -> Panel:
        return self.presenter


class PanelApp(PH.PresenterApp):
    """The panel under the adapter, with the fight app's scrollbars (`* { scrollbar-size-vertical: 1; }`)."""

    CSS = f"* {{ scrollbar-size-vertical: {ST.SCROLLBAR_SIZE}; }}"


def run_textual(presenter: Panel, steps) -> list:
    """`presenter` under the adapter at SIZE; each step `(pilot, app) -> awaitable` then a read of the app."""
    app = PanelApp(PanelProgram(presenter))
    seen: list = []

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for step, read in steps:
                await step(pilot, app)
                await settled(pilot)
                seen.append(read(app))

    asyncio.run(go())
    return seen


# ---------------------------------------------------------------------- the select (the sides screen's lethality)


@pytest.mark.tui_fight
def test_picking_a_lethality(snapshot):
    options = (("unconscious", "unconscious"), ("down", "down"), ("dead", "dead"))
    keys = ["enter", "down", "enter"]
    select = K.Select(id="lethal", options=options, value="down", allow_blank=False)
    highlighted = None
    kit = []
    for key in keys:
        for event in BH.answer(select, key, highlighted=highlighted) or []:
            if isinstance(event, EV.NodeToggled):
                select.expanded = event.expanded
            elif isinstance(event, EV.Highlighted):
                highlighted = event.index
            elif isinstance(event, EV.Changed):
                select.value = event.value
        kit.append((select.expanded, select.value))
    FZ.check(
        snapshot,
        keys,
        kit,
        lambda: drive_textual(
            Select(options, value="down", allow_blank=False, id="lethal"), keys, lambda w: (w.expanded, w.value)
        ),
    )
    assert kit[-1] == (False, "dead")


# ---------------------------------------------------------------------- the selector


def halves() -> tuple[tuple[int, int], tuple[int, int]]:
    """A cell on the left half and one on the right half of the selector at the top of the panel (SIZE wide)."""
    return (3, 0), (SIZE[0] - 3, 0)


@pytest.mark.tui_fight
def test_the_selectors_halves(snapshot):
    h = Harness(PanelProgram(Panel()), SIZE)
    left, right = halves()
    kit = []
    h.click("targets", K.RIGHT_HALF)  # the half the web client works out from the click's place
    kit.append(h.find("targets").index)
    h.press("right")
    kit.append(h.find("targets").index)
    h.click("targets", K.LEFT_HALF)
    kit.append(h.find("targets").index)

    def read(app):
        return app.presenter.view().children[0].index

    async def right_key(pilot, _app):
        await press(pilot, "right")

    async def at_right(pilot, _app):
        await pilot.click(offset=right)

    async def at_left(pilot, _app):
        await pilot.click(offset=left)

    inputs = ["click right half", "right", "click left half"]
    FZ.check(
        snapshot, inputs, kit, lambda: run_textual(Panel(), [(at_right, read), (right_key, read), (at_left, read)])
    )
    assert kit == [1, 2, 1]


def test_a_selector_steps_round_and_reports_its_id():
    sel = K.Selector(id="pool", title="Pool", key="o", items=TARGETS, index=3)
    assert BH.answer(sel, "right") == [EV.Changed("pool", "t0")]
    assert BH.answer(sel, "left") == [EV.Changed("pool", "t2")]
    assert BH.answer(sel, "up") is None
    assert BH.answer(K.Selector(id="none", title="Pool", key="o"), "right") == []
    assert sel.text.plain == "Pool ◂ Fighter 3 ▸  4/4 (o)"
    assert K.Selector(id="none", title="Pool", key="o").text.plain == "Pool none"


# ---------------------------------------------------------------------- the log


def test_the_logs_selection_copied():
    """What the browser selected in the log (TextSelected) is what ctrl+c copies; a click clearing it, nothing."""
    h = Harness(PanelProgram(Panel(lines=5)), SIZE)
    h.presenter.handle(EV.TextSelected("log", "line 1\nline 2"))
    assert h.selection("log") == "line 1\nline 2"
    assert h.focused == "targets"  # selecting doesn't take the focus
    h.press("ctrl+c")
    assert h.clipboard == ["line 1\nline 2"]
    assert h.notifications[-1] == ("Copied", "information")
    h.presenter.handle(EV.TextSelected("log", ""))
    assert h.selection("log") == ""


# ---------------------------------------------------------------------- the clipboard and notifications


def test_a_copy_in_the_harness():
    h = Harness(PanelProgram(Panel()), SIZE)
    h.press("s")
    assert h.clipboard == ["Aida jabs Zoie."]
    assert h.notifications[-1] == ("Copied the turn's summary", "information")


def test_a_copy_reaches_the_client():
    session = WH.Session(PanelProgram(Panel()), SIZE)
    session.handle({"type": "key", "key": "s"})
    assert session.take_plays() == [{"type": "copy", "text": "Aida jabs Zoie."}]
    assert session.view_message()["version"] == WH.PROTOCOL


def test_the_log_on_the_web_host():
    session = WH.Session(PanelProgram(Panel(lines=5)), SIZE)
    log = node(session.view_message(), "log")
    assert log["k"] == "Log" and log["selectable"] == 1 and words(log).startswith("line 0")
    session.handle({"type": "select", "id": "log", "text": "line 1\nline 2"})
    assert session.presenter.text_selected["log"] == "line 1\nline 2"
    session.handle({"type": "key", "key": "ctrl+c"})
    assert session.take_plays() == [{"type": "copy", "text": "line 1\nline 2"}]
    session.handle({"type": "click", "id": "targets", "option": K.RIGHT_HALF})
    assert session.presenter.values["targets"] == "t1"


# ---------------------------------------------------------------------- drawn as Textual draws them


def test_a_focus_style_outside_the_subset_is_refused():
    with pytest.raises(ValueError, match="focused"):
        K.Static("x", id="x", focus_style={"opacity": "50%"})
    css = PH.stylesheet(K.Root(K.Static("x", id="x", focus_style={"background": "$boost"})), "S")
    assert "#x:focus { background: $boost; }" in css
