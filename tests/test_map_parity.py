"""The map drawn as Textual draws it (web-mapview spec, "The map drawn in the browser as Textual draws it").

A `MapFixture` (tests/map_fixture.py) runs under the Textual adapter (a MapView over the presenter's MapState) and in
the harness through the renderer; every cell of the screen is compared (tests/parity.py). They start an app:
`tui_fight`.
"""

from __future__ import annotations

import asyncio

import pytest

from fights.web import replay as RP
from map_fixture import MapApp, MapFixture, fixture_map
from parity import differences, drawn, report, textual_cells
from present import Harness
from tui import settled, until
from web_fight import dogs_fight

pytestmark = pytest.mark.tui_fight

SIZE = (160, 45)


@pytest.fixture
def alley(tmp_path) -> tuple[dict, list]:
    state = RP.ReplayData.load(dogs_fight(tmp_path / "dogs")).states[-1]
    return state.defs.grid, state.scene()


def both(make, setup=None, *, hover: tuple[int, int] | None = None):
    """The fixture made by `make()` (then `setup(presenter, harness)`), in Textual and in the harness: both grids."""
    p_tx = make()
    p_h = make()
    h = Harness(p_h, SIZE)
    if setup is not None:
        setup(p_h, h)
    if hover is not None:
        h.mouse_move(*hover)
    app = MapApp(p_tx)
    out: dict = {}

    async def go():
        async with app.run_test(size=SIZE, tooltips=hover is not None) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            if setup is not None:
                setup(p_tx, None)
                app.screen.redraw()
                await settled(pilot)
            if hover is not None:
                await pilot.hover(offset=hover)
                await until(pilot, lambda: app.screen.query_one("#textual-tooltip").display, what="the tooltip")
                await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    grid, _ = drawn(h)
    return out["cells"], grid


def assert_same(want, grid) -> None:
    assert not differences(want, grid.cells), report(want, grid.cells)


def keys(*names):
    def setup(p, h):
        for k in names:
            if h is not None:
                h.press(k)
            else:
                from fights.present import keys as KY

                KY.route(p, (), k)

    return setup


def test_shading_and_the_cursor(alley):
    """Scenario "Shading and the cursor": the alley with its fighters, a free move shaded, the cursor on it."""
    grid, chars = alley
    shade = {(x, y) for x in range(4, 10) for y in range(2, 6)}

    def make():
        p = MapFixture(grid, chars, focus=False)
        p.state.shade, p.state.home = set(shade), (6, 4)
        p.focused = "map"  # the cursor goes home (6, 4), as MapView's on_focus puts it
        return p

    want, got = both(make, keys("right"))
    assert_same(want, got)
    assert any("go to" in row for row in got.text())


def test_the_overview(alley):
    """The overview of the alley (one character a cell, its scale's blocks)."""
    grid, chars = alley
    want, got = both(lambda: MapFixture(grid, chars), keys("z"))
    assert_same(want, got)


def test_the_mezzanine():
    """The upper level of a map with two: two_level_loft.json's mezzanine."""
    grid = fixture_map("two_level_loft.json")
    want, got = both(lambda: MapFixture(grid), keys("greater_than_sign"))
    assert_same(want, got)


def test_a_held_callout(alley):
    """A held "hit" callout over a fighter."""
    grid, chars = alley
    aida = next(c for c in chars if c["name"] == "Aida Grassi")
    from fights.engine import resolve as R

    def setup(p, _h):
        p.state.held = (("target", R.position(aida), "hit", "bold #ff6b6b"),)

    want, got = both(lambda: MapFixture(grid, chars), setup)
    assert_same(want, got)
    assert any("hit" in row for row in got.text())


def test_a_tooltip(alley):
    """The tooltip of a hovered fighter's cell (describe_cell()'s words), placed as Textual places it."""
    grid, chars = alley
    from fights.engine import resolve as R

    aida = next(c for c in chars if c["name"] == "Aida Grassi")
    probe = MapFixture(grid, chars)
    h = Harness(probe, SIZE)
    s = probe.state
    x, y = R.position(aida)
    at = h.map_cell("map", 2 * (x - s.window.x0) + s.pad[0], y - s.window.y0 + s.pad[1])
    want, got = both(lambda: MapFixture(grid, chars), hover=at)
    assert_same(want, got)
    assert any("Aida Grassi" in row for row in got.text())
