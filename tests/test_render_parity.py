"""The renderer draws as Textual draws (the web-shell spec, "The renderer draws as Textual draws").

Each test runs a start-menu screen in Textual under the adapter and in the harness, and compares the renderer's
cells with Textual's screen cell for cell (tests/parity.py: the compositor's strips read as cells; a blank compares
by its background). Written for Textual 8.2.8; a Textual upgrade reruns them. They start an app: `tui_fight`.
"""

from __future__ import annotations

import pytest

from fights.present import render as RD
from parity import SCREENS, differences, drawn, harness_screen, prepare, report, textual_screen

pytestmark = pytest.mark.tui_fight

NOTHING = "nothing to resume yet"


def same_cells(tmp_path, keys, size, *, toast: str | None = None):
    """The renderer's grid and layout after `keys` at `size`, once its cells are Textual's (a warning toast on both)."""
    want, _ = textual_screen(tmp_path, keys, size, toast=toast)
    h = harness_screen(tmp_path, keys, size)
    grid, layout = drawn(h, [RD.Toast(toast, "warning")] if toast else None)
    assert not differences(want, grid.cells), report(want, grid.cells)
    return grid, layout


def test_the_resume_list_focused_and_overflowing(tmp_path):
    """Scenario "The Resume list, focused and overflowing": 30 runs, the third highlighted, at 120x40: every cell
    equals Textual's (the list's border and title in the focus colour, the highlight, the scrollbar, the details
    pane, header and footer)."""
    keys, logs = SCREENS["resume"]
    prepare(tmp_path, logs)
    grid, layout = same_cells(tmp_path, keys, (120, 40))
    assert grid.text()[1].startswith("╭─ Resume (m) ")
    assert grid.cells[1][0].fg == RD.Colour.parse("$warning").hex  # the focused pane's border
    bar = layout.of("menu").scrollbar
    assert bar is not None
    assert any(grid.cells[y][bar.x].bg == RD.Colour.parse("$scrollbar").hex for y in range(bar.y, bar.bottom))


def test_a_modal_over_the_list(tmp_path):
    """Scenario "A modal over the list": the Load box over the Resume list at 160x45, the backdrop's blended colours
    included."""
    keys, logs = SCREENS["load"]
    prepare(tmp_path, logs)
    grid, _ = same_cells(tmp_path, keys, (160, 45))
    assert any("Load" in row for row in grid.text())


def test_a_toast(tmp_path):
    """Scenario "A toast": a warning "nothing to resume yet" on the home at 160x45."""
    grid, _ = same_cells(tmp_path, (), (160, 45), toast=NOTHING)
    assert any(NOTHING in row for row in grid.text())


@pytest.mark.parametrize("screen", ["home", "new", "setting", "fighters", "tournament", "question", "keys"])
def test_every_screen_the_requirement_lists(tmp_path, screen):
    """The home, New, the setting picker, the fighter picker, the tournament picker, the question box and the keys
    screen at 160x45 (Resume, the Load box and a toast have their scenarios above)."""
    keys, logs = SCREENS[screen]
    prepare(tmp_path, logs)
    same_cells(tmp_path, keys, (160, 45))


@pytest.mark.parametrize("size", [(120, 40), (100, 30)], ids=["120x40", "100x30"])
@pytest.mark.parametrize("screen", ["home", "new", "fighters", "campaign", "world", "keys"])
def test_other_sizes(tmp_path, screen, size):
    """A few screens at the two smaller sizes (wrapping, narrower panes, the keys box's wrapped hint)."""
    keys, logs = SCREENS[screen]
    prepare(tmp_path, logs)
    same_cells(tmp_path, keys, size)


@pytest.mark.parametrize(
    ("keys", "target", "offset", "hover"),
    [
        (("n",), "#menu", (5, 7), ("menu", 3)),  # New campaign's option, under the mouse
        ((), "#home-resume", (3, 1), ("home-resume", None)),  # a button
    ],
    ids=["option", "button"],
)
def test_the_hover_style(tmp_path, keys, target, offset, hover):
    """A hovered option and a hovered button: the renderer's hover style is Textual's (pilot.hover())."""
    import asyncio

    from fights.ui.fight import start as FS
    from parity import start_menu_kw, textual_cells
    from tui import press, settled, until

    app = FS.StartApp(**start_menu_kw(tmp_path))
    seen = {}

    async def go():
        async with app.run_test(size=(160, 45)) as pilot:
            await until(pilot, lambda: app.ready)
            for key in keys:
                await press(pilot, key)
            await pilot.hover(target, offset=offset)
            await settled(pilot)
            seen["cells"] = textual_cells(app)

    asyncio.run(go())
    h = harness_screen(tmp_path, keys, (160, 45))
    h.draw_states[id(h.presenter)] = RD.ScreenState(hover=hover)
    grid, _ = drawn(h)
    assert not differences(seen["cells"], grid.cells), report(seen["cells"], grid.cells)
