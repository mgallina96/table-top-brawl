"""The kit's pieces for the editor's map side (`web-editor-maps`): `Input`'s options, an option's tooltip, a map's
owner bindings and `fit`, `Sized` and `scroll_to()`.

The parity tests drive Textual's widget and `fights.present.behave` with the same keys and compare after each one;
they and the adapter's tests start an app, so they carry `tui_fight`. The rest run on the harness, no marker.
"""

from __future__ import annotations

import asyncio

import pytest
from textual.suggester import SuggestFromList
from textual.validation import Integer
from textual.widgets import Input, OptionList

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.map import MapState, Viewport, map_text
from fights.present.map.view import map_component
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
from map_fixture import fixture_map
from present import Harness
from web_tree import node
import frozen as FZ
from test_presenters import drive_textual
from tui import settled, until

# ---------------------------------------------------------------------- Input's options


def drive_field(field: K.Input, keys: list[str]) -> list[K.Input]:
    """Press `keys` on the kit's `field` (its Changed applied); the field's state after each one."""
    seen = []
    changes: list[EV.Changed] = []
    for key in keys:
        for event in BH.answer(field, key) or []:
            if isinstance(event, EV.Changed):
                field.value = event.value
                changes.append(event)
        seen.append((field.value, field.suggestion[len(field.value) :], field.valid))
    drive_field.changes = changes  # type: ignore[attr-defined]
    return seen


def textual_state(w: Input) -> tuple[str, str, bool]:
    """A Textual Input's value, the suggestion shown after it, and whether it isn't marked invalid."""
    rest = w._suggestion[len(w.value) :] if len(w._suggestion) > len(w.value) else ""  # noqa: SLF001
    return w.value, rest, not w.has_class("-invalid")


@pytest.mark.tui_fight
def test_a_suggestion_taken(snapshot):
    keys = ["d", "backspace", "p", "l", "right"]
    words = ["players", "dogs"]
    kit = drive_field(K.Input(id="sides", suggestions=tuple(words)), keys)

    def textual():
        field = Input(id="probe", suggester=SuggestFromList(words, case_sensitive=False))
        return [t[:2] for t in drive_textual(field, keys, textual_state)]

    FZ.check(snapshot, keys, [k[:2] for k in kit], textual)
    assert [k[1] for k in kit[:4]] == ["ogs", "", "layers", "ayers"]
    assert kit[-1][0] == "players"


@pytest.mark.tui_fight
def test_two_characters_at_most(snapshot):
    keys = ["number_sign"] * 3
    kit = [v for v, _, _ in drive_field(K.Input(id="glyph", max_length=2), keys)]
    FZ.check(snapshot, keys, kit, lambda: drive_textual(Input(id="probe", max_length=2), keys, lambda w: w.value))
    assert kit == ["#", "##", "##"]


@pytest.mark.tui_fight
def test_out_of_range(snapshot):
    keys = ["1", "1"]
    kit = [ok for _, _, ok in drive_field(K.Input(id="turns", type=K.INTEGER, valid_range=(0, 10)), keys)]

    def textual():
        field = Input(id="probe", type="integer", validators=[Integer(0, 10)])
        return drive_textual(field, keys, lambda w: not w.has_class("-invalid"))

    FZ.check(snapshot, keys, kit, textual)
    assert kit == [True, False]
    assert drive_field.changes[-1] == EV.Changed("turns", "11", valid=False)  # type: ignore[attr-defined]


class Fields(Presenter):
    """A field with every option of Input, and a list whose rows carry tooltips."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "f"
        self.valid: list[bool] = []

    def view(self) -> K.Root:
        f = K.Input(
            id="f",
            value=self.values.get("f", ""),
            max_length=2,
            suggestions=("players", "dogs"),
            valid_range=(0, 10),
            type=K.INTEGER,
            style={"height": "3"},
        )
        opts = tuple(K.Option(f"o{i}", f"row {i}", tooltip=f"{'abc'[i]}.json") for i in range(3))
        return K.Root(f, K.OptionList(id="rows", options=opts, style={"height": "8"}))

    def on_changed(self, event: EV.Changed) -> None:
        self.valid.append(event.valid)


class FieldsApp(PH.PresenterApp):
    def __init__(self) -> None:
        class One(Program):
            def first(self) -> Presenter:
                return Fields()

        super().__init__(One())


@pytest.mark.tui_fight
def test_an_inputs_options_in_textual():
    app = FieldsApp()

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            w = app.screen.query_one("#f", Input)
            assert w.max_length == 2
            assert isinstance(w.suggester, SuggestFromList)
            assert not w.suggester.case_sensitive
            assert w.suggester._suggestions == ["players", "dogs"]  # noqa: SLF001
            (v,) = w.validators
            assert isinstance(v, Integer)
            assert (v.minimum, v.maximum) == (0, 10)
            await pilot.press("1", "1")
            await settled(pilot)
            assert app.presenter.valid[-1] is False

    asyncio.run(go())


def test_a_rows_tooltip():
    """A row's tooltip goes with its option (the web client shows it under the mouse on that row)."""
    from fights.web import host as WH  # noqa: PLC0415

    class One(Program):
        def first(self) -> Presenter:
            return Fields()

    options = {o[0]: o[3] for o in node(WH.Session(One(), (60, 20)).view_message(), "rows")["options"]}
    assert options and "c.json" in options.values()


@pytest.mark.tui_fight
def test_a_rows_tooltip_in_textual():
    app = FieldsApp()

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            w = app.screen.query_one("#rows", OptionList)
            await pilot.hover("#rows", offset=(2, 3))
            await settled(pilot)
            assert w.tooltip == "c.json"
            await pilot.hover("#rows", offset=(2, 5))
            await settled(pilot)
            assert w.tooltip is None

    asyncio.run(go())


# ---------------------------------------------------------------------- a map's own keys, a fitted window


class Placer(Presenter):
    """A map of Night Alley whose owner binds `z` (its zone) and `v` (the map's overview), fitted to its pane."""

    SIZED = True

    def __init__(self, *, fit: bool = False) -> None:
        super().__init__()
        self.grid = fixture_map("alley.json")
        state = self.add_map("placer", MapState())
        state.grid = self.grid
        state.shade = set(self.grid["cells"])
        state.window = Viewport.whole(self.grid)
        state.keep_cursor = True
        self.fit = fit
        self.zones = 0
        self.focused = "placer"

    def detail(self, _frame: object) -> object:
        s = self.maps["placer"]
        return map_text(self.grid, (), shade=s.shade, cursor=s.cursor, window=s.window, tileset="dark")

    def view(self) -> K.Root:
        s = self.maps["placer"]
        binds = (KY.Binding("z", "zone", "Zone"), KY.Binding("v", "map.overview", "Overview"))
        comp = map_component(
            s, self.detail, lambda: (self.detail(None), 1), focused=self.focused == "placer", bindings=binds,
            fit=self.fit, style={"width": "40", "height": "10"},
        )  # fmt: skip
        return K.Root(comp)

    def action_zone(self) -> None:
        self.zones += 1


def test_the_placers_z_and_v():
    h = Harness(Placer(), size=(80, 20))
    state = h.presenter.maps["placer"]
    h.press("z")
    assert h.presenter.zones == 1
    assert not state.overview
    h.press("v")
    assert state.overview


def test_a_fitted_window():
    h = Harness(Placer(fit=True), size=(80, 20))
    state = h.presenter.maps["placer"]
    h.report("placer", 40, 10)  # the map's size as a browser reports it
    assert h.presenter.laid_sizes["placer"] == (40, 10)
    assert (state.window.cols, state.window.rows) == (20, 10)
    assert state.cursor is not None
    x, y = state.cursor
    assert state.window.x0 <= x < state.window.x0 + 20 and state.window.y0 <= y < state.window.y0 + 10


def test_the_map_keys_in_the_footer():
    from fights.web import tree as TR  # noqa: PLC0415

    p = Placer()
    p.focused = "placer"
    shown = [b.action for b in TR.footer_bindings(p, ())]
    assert "zone" in shown and "map.overview" in shown
    assert "z" not in shown  # the owner's `z` shadows MapView's Overview


class PlacerApp(PH.PresenterApp):
    def __init__(self, presenter: Presenter) -> None:
        class One(Program):
            def first(self) -> Presenter:
                return presenter

        super().__init__(One())


@pytest.mark.tui_fight
def test_the_placers_z_and_v_in_textual():
    p = Placer(fit=True)
    app = PlacerApp(p)

    async def go():
        async with app.run_test(size=(80, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            await pilot.press("z")
            await settled(pilot)
            assert p.zones == 1
            assert not p.maps["placer"].overview
            await pilot.press("v")
            await settled(pilot)
            assert p.maps["placer"].overview
            assert p.laid_sizes["placer"] == (40, 10)

    asyncio.run(go())


# ---------------------------------------------------------------------- Sized and scroll_to()


class Layouts(Presenter):
    """A form beside its list while it is 120 cells wide or more, above it otherwise."""

    SIZED = True

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[int] = []

    def on_sized(self, event: EV.Sized) -> None:
        if event.target == "form":
            self.seen.append(event.width)

    def beside(self) -> bool:
        return self.laid_sizes.get("form", (0, 0))[0] >= 120

    def view(self) -> K.Root:
        placer = K.Static("placer", id="placer", style={"height": "3"})
        lst = K.Static("list", id="list", style={"height": "3"})
        body = K.Row(placer, lst, id="body", style={"height": "3"}) if self.beside() else K.Column(
            placer, lst, id="body", style={"height": "6"})  # fmt: skip
        form = K.Column(body, id="form", report_size=True, style={"height": "8"})
        return K.Root(form)


def test_beside_then_above():
    """Scenario "Beside, then above" (the harness): the form's size reported 140 wide, then 100: Sized with each, the
    placer beside the list, then above it, each after one event."""
    h = Harness(Layouts(), size=(140, 30))
    h.report("form", 140, 8)
    assert h.presenter.seen == [140]
    assert isinstance(h.find("body"), K.Row)  # beside
    h.report("form", 100, 8)
    assert h.presenter.seen == [140, 100]
    assert isinstance(h.find("body"), K.Column)  # above


class Scrolled(Presenter):
    """A scroll pane holding forty rows above its placer (and twenty below); `t` scrolls the placer to the top."""

    BINDINGS = (KY.Binding("t", "top", "Top"),)

    def view(self) -> K.Root:
        rows = tuple(K.Static(f"row {i}", id=f"r{i}", style={"height": "1"}) for i in range(40))
        placer = K.Static("placer", id="placer", style={"height": "3"})
        after = tuple(K.Static(f"after {i}", id=f"a{i}", style={"height": "1"}) for i in range(20))
        return K.Root(K.Pane(id="body", body=(*rows, placer, *after), scroll=True, classes="", style={"height": "10"}))

    def action_top(self) -> None:
        self.scroll_to("placer", top=True)


def test_the_placer_scrolled_to_the_top():
    """On the harness, ctx.scroll_to() is recorded as the web host sends it (`scroll`, at the top)."""
    h = Harness(Scrolled(), size=(60, 20))
    h.press("t")
    assert h.scrolled == [("placer", True)]


@pytest.mark.tui_fight
def test_the_placer_scrolled_to_the_top_in_textual():
    app = PlacerApp(Scrolled())

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            await pilot.press("t")
            await settled(pilot)
            body = app.screen.query_one("#body")
            placer = app.screen.query_one("#placer")
            assert placer.region.y == body.content_region.y

    asyncio.run(go())
