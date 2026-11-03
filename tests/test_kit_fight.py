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
from fights.present import layout as L
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
from fights.web import host as WH
from parity import differences, drawn, report, textual_cells
from present import Harness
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
                id="log",
                buffer=self.buffer,
                wrap=True,
                follow=K.FOLLOW_BOTTOM,
                selectable=True,
                style={"height": "10"},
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

    CSS = f"* {{ scrollbar-size-vertical: {L.SCROLLBAR_SIZE}; }}"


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
def test_picking_a_lethality():
    options = (("unconscious", "unconscious"), ("down", "down"), ("dead", "dead"))
    keys = ["enter", "down", "enter"]
    textual = drive_textual(
        Select(options, value="down", allow_blank=False, id="lethal"),
        keys,
        lambda w: (w.expanded, w.value),
    )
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
    assert kit == textual
    assert kit[-1] == (False, "dead")


# ---------------------------------------------------------------------- the selector


def halves(rect: L.Rect) -> tuple[tuple[int, int], tuple[int, int]]:
    """A cell on the left half and one on the right half of a selector's content (padding 0 1)."""
    y = rect.y
    return (rect.x + 3, y), (rect.right - 3, y)


@pytest.mark.tui_fight
def test_the_selectors_halves():
    h = Harness(PanelProgram(Panel()), SIZE)
    left, right = halves(h.rect("targets"))
    kit = []
    h.click_at(*right)
    kit.append(h.find("targets").index)
    h.press("right")
    kit.append(h.find("targets").index)
    h.click_at(*left)
    kit.append(h.find("targets").index)

    def read(app):
        return app.presenter.view().children[0].index

    async def right_key(pilot, _app):
        await press(pilot, "right")

    async def at_right(pilot, _app):
        await pilot.click(offset=right)

    async def at_left(pilot, _app):
        await pilot.click(offset=left)

    textual = run_textual(Panel(), [(at_right, read), (right_key, read), (at_left, read)])
    assert kit == textual == [1, 2, 1]


def test_a_selector_steps_round_and_reports_its_id():
    sel = K.Selector(id="pool", title="Pool", key="o", items=TARGETS, index=3)
    assert BH.answer(sel, "right") == [EV.Changed("pool", "t0")]
    assert BH.answer(sel, "left") == [EV.Changed("pool", "t2")]
    assert BH.answer(sel, "up") is None
    assert BH.answer(K.Selector(id="none", title="Pool", key="o"), "right") == []
    assert sel.text.plain == "Pool ◂ Fighter 3 ▸  4/4 (o)"
    assert K.Selector(id="none", title="Pool", key="o").text.plain == "Pool none"


# ---------------------------------------------------------------------- the log


@pytest.mark.tui_fight
def test_a_log_scrolled_up_holds_its_place():
    h = Harness(PanelProgram(Panel()), SIZE)
    h.press("n")
    bottom = h.log_scroll("log")
    h.press(*["up"] * 5)
    h.press("w")
    kit = [h.log_scroll("log")]
    h.press("end", "x")
    kit.append(h.log_scroll("log"))
    assert kit == [bottom - 5, bottom + 4]

    def read(app):
        return int(app.screen.query_one("#log").scroll_y)

    async def scroll_up(pilot, _app):
        await press(pilot, "n", *["up"] * 5, "w")

    async def back_down(pilot, _app):
        await press(pilot, "end", "x")

    assert run_textual(Panel(), [(scroll_up, read), (back_down, read)]) == kit


def test_the_log_follows_only_at_the_bottom_and_scrolls_on_its_keys():
    h = Harness(PanelProgram(Panel()), SIZE)
    assert h.log_scroll("log") == 30  # 40 lines, 10 rows: it starts at its end
    h.press("x")
    assert h.log_scroll("log") == 31
    h.press("n", "home")
    assert h.log_scroll("log") == 0
    h.press("pagedown")
    assert h.log_scroll("log") == 10
    h.press("w")
    assert h.log_scroll("log") == 10
    h.wheel(*h.layout().of("log").content[:2], direction=1)
    assert h.log_scroll("log") == 13
    assert h.log_lines("log")[-1] == "new line 43"


def test_a_log_wraps_as_richlog_and_keeps_its_wrapping():
    buffer = K.LogBuffer()
    buffer.write("word " * 40)
    lines = L.log_lines(K.Log(buffer=buffer, wrap=True), 97)
    assert [line.plain.rstrip() for line in lines] == [("word " * 19).rstrip(), ("word " * 19).rstrip(), "word word"]
    assert L.log_lines(K.Log(buffer=buffer, wrap=True), 50)[0].cell_len <= 78  # never narrower than min_width
    again = L.log_lines(K.Log(buffer=buffer, wrap=True), 97)
    buffer.write("one more")
    assert L.log_lines(K.Log(buffer=buffer, wrap=True), 97)[: len(again)] == again


def test_the_logs_selection_copied():
    h = Harness(PanelProgram(Panel(lines=5)), SIZE)
    content = h.layout().of("log").content
    h.mouse_down(content.x, content.y + 1)  # the first character of the second line
    h.mouse_move(content.x + len("line 2") - 1, content.y + 2)  # the end of the third
    h.mouse_up(content.x + len("line 2") - 1, content.y + 2)
    assert h.selection("log") == "line 1\nline 2"
    assert h.focused == "targets"  # selecting doesn't take the focus
    h.press("ctrl+c")
    assert h.clipboard == ["line 1\nline 2"]
    assert h.notifications[-1] == ("Copied", "information")
    h.mouse_down(content.x, content.y)
    h.mouse_up(content.x, content.y)  # a click clears it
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
    assert tuple(map(int, session.view_message()["version"].split("."))) >= (1, 2)  # `copy` since 1.2


def test_the_log_on_the_web_host():
    session = WH.Session(PanelProgram(Panel(lines=5)), SIZE)
    regions = {r["id"]: r for r in session.view_message()["regions"]}
    assert "log" in regions
    assert "".join(s[0] for s in regions["log"]["lines"][0]).startswith("line 0")
    lay = session.layout().of("log")
    x, y = lay.content.x, lay.content.y
    for action, cell in (("down", (x, y + 1)), ("move", (x + 5, y + 2)), ("up", (x + 5, y + 2))):
        session.handle({"type": "mouse", "action": action, "cell": list(cell), "button": 1})
    assert session.presenter.text_selected["log"] == "line 1\nline 2"
    session.handle({"type": "key", "key": "ctrl+c"})
    assert session.take_plays() == [{"type": "copy", "text": "line 1\nline 2"}]
    targets = session.layout().of("targets").region
    session.handle({"type": "mouse", "action": "down", "cell": [targets.right - 3, targets.y], "button": 1})
    session.handle({"type": "mouse", "action": "up", "cell": [targets.right - 3, targets.y], "button": 1})
    assert session.presenter.values["targets"] == "t1"


# ---------------------------------------------------------------------- drawn as Textual draws them


@pytest.mark.tui_fight
@pytest.mark.parametrize("focus", ["targets", "log"])
def test_the_selector_and_the_log_drawn_as_textual_draws_them(focus):
    def make() -> Panel:
        p = Panel()
        p.focused = focus
        return p

    h = Harness(PanelProgram(make()), SIZE)
    h.layout()
    grid, _ = drawn(h)
    app = PanelApp(PanelProgram(make()))
    out: dict = {}

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    assert not differences(out["cells"], grid.cells), report(out["cells"], grid.cells)


def test_a_focus_style_outside_the_subset_is_refused():
    with pytest.raises(ValueError, match="focused"):
        K.Static("x", id="x", focus_style={"opacity": "50%"})
    css = PH.stylesheet(K.Root(K.Static("x", id="x", focus_style={"background": "$boost"})), "S")
    assert "#x:focus { background: $boost; }" in css


@pytest.mark.tui_fight
def test_a_selection_drawn_as_textual_draws_it():
    h = Harness(PanelProgram(Panel(lines=5)), SIZE)
    content = h.layout().of("log").content
    start, end = (content.x + 2, content.y + 1), (content.x + 4, content.y + 3)
    h.mouse_down(*start)
    h.mouse_move(*end)
    h.mouse_up(*end)
    grid, _ = drawn(h)
    app = PanelApp(PanelProgram(Panel(lines=5)))
    out: dict = {}

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            await pilot.mouse_down(offset=start)
            await pilot.hover(offset=end)
            await pilot.mouse_up(offset=end)
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["selected"] = app.presenter.text_selected.get("log")

    asyncio.run(go())
    assert not differences(out["cells"], grid.cells), report(out["cells"], grid.cells)
    assert out["selected"] == h.selection("log")
