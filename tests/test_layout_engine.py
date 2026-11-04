"""The layout engine (the web-shell spec, "The layout engine"; ui-presenters, "The presenter harness").

`fights.present.layout` places a view's components in cells as Textual's layout places their widgets. The parity
tests run the start menu in Textual under the adapter and in the harness, and compare every widget's region with
the engine's rectangle for its id, on every start-menu screen at 160x45, 120x40 and 100x30; they start an app, so
they carry `tui_fight`. The harness's own tests (rectangles, clicks at a cell, a list's page) carry no marker.
"""

from __future__ import annotations

import pytest

from fights.present import kit as K
from fights.present import layout as L
from fights.present.start import screens as PS
from parity import SCREENS, SIZES, harness_screen, prepare, start_menu_kw, textual_screen
from present import Harness

HOME_PARTS = ("header", "footer", "hometitle", "home-new", "home-resume", "homesetting", "homemsg")


def compared(tmp_path, keys, size) -> tuple[dict, dict]:
    """(Textual's regions, the engine's rectangles) for the start menu after `keys` at `size`."""
    _cells, regions = textual_screen(tmp_path, keys, size)
    rects = harness_screen(tmp_path, keys, size).layout().rects
    return regions, {k: tuple(v) for k, v in rects.items()}


@pytest.mark.tui_fight
@pytest.mark.parametrize("size", SIZES, ids=[f"{c}x{r}" for c, r in SIZES])
def test_the_home_at_three_sizes(tmp_path, size):
    """Scenario "The home at three sizes": the title, the two buttons, the setting line and the message line have
    the regions the Textual home gives them."""
    textual, engine = compared(tmp_path, (), size)
    for part in HOME_PARTS:
        assert engine[part] == textual[part], part


@pytest.mark.tui_fight
@pytest.mark.parametrize("size", SIZES, ids=[f"{c}x{r}" for c, r in SIZES])
@pytest.mark.parametrize("screen", [s for s in SCREENS if s != "home"])
def test_every_start_menu_screen(tmp_path, screen, size):
    """Every named widget of the screen has the engine's rectangle for its id (the dialogs' and the keys screen's
    too); the toast rack and the tooltip, Textual's own, aren't components."""
    keys, logs = SCREENS[screen]
    prepare(tmp_path, logs)
    textual, engine = compared(tmp_path, keys, size)
    mine = {k: v for k, v in textual.items() if not k.startswith("textual-")}
    assert mine, "nothing to compare"
    assert {k: engine.get(k) for k in mine} == mine


def test_the_buttons_centred_without_textual(tmp_path):
    """Scenario "The buttons centred, without Textual": laid out in the harness at 160x45, New and Resume sit
    centred under the title (Textual's regions: the title at 60..100, the buttons at 65 and 81, 14 wide)."""
    h = Harness(PS.StartMenu(**start_menu_kw(tmp_path)), (160, 45))
    title, new, resume = h.rect("hometitle"), h.rect("home-new"), h.rect("home-resume")
    assert (new.x, new.width, resume.x, resume.width) == (65, 14, 81, 14)
    assert new.y == resume.y == title.bottom + 2
    assert (new.x - title.x) == (title.right - resume.right)


def test_a_click_at_a_cell(tmp_path):
    """The harness clicks at a cell through the engine's rectangles: on Resume's button (nothing to resume: the
    message line says so), then in the New list on the second line of New tournament's option."""
    h = Harness(PS.StartMenu(**start_menu_kw(tmp_path)), (160, 45))
    resume = h.rect("home-resume")
    h.click_at(resume.x + 2, resume.y + 1)
    assert h.message == "nothing to resume yet"
    h.press("n")
    menu = h.rect("menu")
    h.click_at(menu.x + 3, menu.y + 1 + 2 * 2 + 1)  # the border, two options of two lines, the second line
    assert isinstance(h.presenter, PS.TournamentPick)


def test_a_lists_page_is_its_height(tmp_path):
    """A list's page is its laid-out height: the New list at 100x30 is 25 lines inside its border."""
    h = Harness(PS.StartMenu(**start_menu_kw(tmp_path)), (100, 30))
    h.press("n")
    assert h.page() == h.rect("menu").height - 2 == 25


def test_fr_shares_and_margins():
    """Two panes sharing 2fr and 3fr of 100 columns get 40 and 60; a fixed-height line under them keeps its row."""
    view = K.Root(
        K.Row(
            K.Static("a", id="a", style={"width": "2fr", "height": "1fr"}),
            K.Static("b", id="b", style={"width": "3fr", "height": "1fr"}),
            id="row",
            style={"height": "1fr"},
        ),
        K.Static("line", id="line", style={"height": "1", "margin": "1 0 0 0"}),
    )
    rects = L.lay_out(view, 100, 30).rects
    assert rects["a"] == L.Rect(0, 0, 40, 28) and rects["b"] == L.Rect(40, 0, 60, 28)
    assert rects["line"] == L.Rect(0, 29, 100, 1)


def test_a_hidden_component_takes_no_room():
    view = K.Root(K.Static("x", id="x", style={"display": "none"}), K.Static("y", id="y", style={"height": "1"}))
    rects = L.lay_out(view, 40, 10).rects
    assert "x" not in rects and rects["y"] == L.Rect(0, 0, 40, 1)


# ---------------------------------------------------------------------- grids (web-editor-records)


class GridProbe:
    """The editor's grids: the tree's seven buttons (#tools) and a field's ticks (.ticks), in a column."""

    @staticmethod
    def view() -> K.Root:
        tools = K.Grid(
            *(
                K.Button(label=name, id=f"b-{name.lower()}", style={"width": "100%", "min-width": "6"})
                for name in ("New", "Copy", "Export", "Delete", "Folder", "Rename", "Move")
            ),
            id="tools",
            style={"height": "6", "grid-size": "4", "grid-columns": "1fr", "grid-gutter": "0 1"},
        )
        ticks = K.Grid(
            *(K.Static(f"tick {i}", id=f"t{i}", style={"width": "1fr"}) for i in range(6)),
            id="ticks",
            style={"grid-size": "4", "grid-gutter": "0 1", "height": "auto", "width": "1fr"},
        )
        rows = K.Grid(
            K.Static("a", id="ra"),
            K.Static("b", id="rb"),
            K.Static("c", id="rc"),
            id="cprow",
            style={"height": "1", "grid-size": "3", "grid-columns": "1fr 10 3", "grid-gutter": "0 1"},
        )
        return K.Root(K.Column(tools, ticks, rows, id="col", style={"width": "42", "height": "auto"}))


@pytest.mark.tui_fight
@pytest.mark.parametrize("cols", [42, 100])
def test_grids_are_placed_as_textual_places_them(cols):
    import asyncio

    from fights.present.presenter import Presenter, Program
    from fights.ui import presenter_host as PH
    from tui import settled, until

    class Probe(Presenter):
        def view(self) -> K.Root:
            return GridProbe.view()

    class One(Program):
        def first(self) -> Presenter:
            return Probe()

    app = PH.PresenterApp(One())
    regions = {}

    async def go():
        async with app.run_test(size=(cols, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            regions.update({w.id: tuple(w.region) for w in app.screen.walk_children() if w.id})

    asyncio.run(go())
    engine = {k: tuple(v) for k, v in L.lay_out(GridProbe.view(), cols, 20).rects.items()}
    names = [k for k in engine if k in regions]
    assert len(names) >= 17
    assert {k: engine[k] for k in names} == {k: regions[k] for k in names}
