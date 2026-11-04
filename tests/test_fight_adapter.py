"""The fight's screens under the Textual adapter (web-fight): what only Textual draws, a smoke test each.

The fight's tests run on the presenter harness (tests/fight_harness.py); these few start FightApp and ScenarioApp and
prove the adapter draws the presenters' screens and hands Textual's widgets' events back: a placement by the cursor
and its undo, the map picker's preview fitting its pane, the sides screen's selects and box, a click on the roster
line, the keys screen, a resize, the slot screen's open list. (The others the design names live beside the tests of
their screens: the log's selection in test_summary.py, the footer and ctrl+c in test_fight.py, the panel keys in
test_panel_keys_fight.py, the menu's loop in test_start_menu.py.)
"""

from __future__ import annotations

import asyncio

import pytest
from textual.widgets import Input, Select

from fights import fight as F
from fights.engine import resolve as R
from conftest import ScriptedDice, always
from test_fight import TextualApp, duo, on_map  # noqa: F401  duo: a fixture
from tui import click, press, settled, start, until

pytestmark = pytest.mark.tui_fight


def run(app, test, size=(180, 60)):
    """`await test(app, pilot)` once `app` is up (a fight stopped on a dialog counts)."""

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot, screen=F.PresenterModal)
            await test(app, pilot)

    asyncio.run(go())
    return app


def test_placement_by_cursor_and_undo(make_char):
    chars = [make_char("A", initiative=5), make_char("B", initiative=1)]
    app = TextualApp(chars, "", None, placement=True)
    app.fight.dice = ScriptedDice({"initiative": always(5)})

    async def t(app, pilot):
        screen = app.screen
        assert isinstance(screen, F.PlacementScreen) and screen.current is chars[0]
        view = screen.query_one("#placemap", F.MapView)
        first = view.cursor
        assert app.focused is view and first == app.fight.suggest_cell(chars[0])
        await press(pilot, "enter")
        assert R.position(chars[0]) == first and screen.current is chars[1]
        assert "A" in str(app.query_one("#map", F.MapView).render())  # the fight below shows them at once
        await press(pilot, "u")
        assert R.position(chars[0]) is None and screen.current is chars[0]
        await press(pilot, "right", "enter", "a")
        assert not isinstance(app.screen, F.PlacementScreen)
        assert R.position(chars[0]) == (first[0] + 1, first[1]) and R.position(chars[1]) is not None

    run(app, t)


def test_the_map_pickers_preview_fits_its_pane(duo):
    app = TextualApp(duo, "", None, maps=R.map_catalog(R.MAPS_PATH), maps_folder=R.MAPS_PATH)
    app.fight.dice = ScriptedDice({"initiative": always(1)})

    async def t(app, pilot):
        screen = app.screen
        assert isinstance(screen, F.MapPickScreen)
        pane = screen.query_one("#pickpreview")
        cols, rows = screen.preview_size()
        assert (cols, rows) == (pane.content_region.width, pane.content_region.height)
        assert F.text_lines(screen.shown.plain, cols) <= rows
        await press(pilot, "escape")
        assert app.fight.grid["name"] == "Arena" and not isinstance(app.screen, F.MapPickScreen)

    run(app, t, size=(100, 30))


def test_the_sides_screens_selects_and_box(duo):
    app = TextualApp(duo, "", None)
    app.fight.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

    async def t(app, pilot):
        await press(pilot, "g")
        screen = app.screen
        assert isinstance(screen, F.SidesScreen)
        next(i for i in screen.query(Input) if i.name == "B").value = "cops"
        next(s for s in screen.query(Select) if s.name == "A").value = "dead"
        box = next(b for b in screen.query(F.Tick) if b.name == "B")
        assert str(box.render()).startswith("[ ]") and box.compact  # drawn as Tick draws it
        await until(pilot, lambda: app.fight.sides.get("B") == "cops" and app.fight.lethal.get("A") == "dead")
        await press(pilot, "escape")
        assert app.fight.sides["B"] == "cops" and app.fight.lethal["A"] == "dead"
        assert any(line.startswith("Sides:") and "B cops" in line for line in app.logged)

    run(app, t)


def test_a_click_on_the_roster_targets(make_char):
    chars = on_map(
        (make_char("A", initiative=9), 2, 2), (make_char("B", initiative=5), 7, 7), (make_char("C", initiative=1), 4, 2)
    )
    app = TextualApp(chars, "", None)
    app.fight.dice = ScriptedDice({"initiative": always(1)})

    async def t(app, pilot):
        await click(pilot, "#status", offset=(6, app.fight.roster_lines.index("B")))
        assert app.fight.target_id == "B"

    run(app, t)


def test_the_keys_screen_and_a_resize(duo):
    chars = on_map((duo[0], 2, 4), (duo[1], 5, 4))
    app = TextualApp(chars, "", None)
    app.fight.dice = ScriptedDice({"initiative": always(1)})

    async def t(app, pilot):
        await press(pilot, "question_mark")
        assert isinstance(app.screen, F.KeysScreen)
        text = " ".join(str(s.render()) for s in app.screen.query(".keygroup") or app.screen.query("Static"))
        assert "Slip away to" in text and "Command palette" in text  # Textual's palette row
        await press(pilot, "q")
        assert not isinstance(app.screen, F.KeysScreen)
        await pilot.resize_terminal(100, 28)
        await until(pilot, lambda: not app.fight.part("map").display, what="the map hidden at 100x28")

    run(app, t, size=(160, 45))


def test_the_slot_screens_open_list():
    app = F.ScenarioApp(F.scenario_entries(R.SCENARIOS_PATH), F.sheet_options(F.FIGHTERS_PATH), folder=R.SCENARIOS_PATH)

    async def t(app, pilot):
        assert isinstance(app.screen, F.ScenarioPickScreen)
        await press(pilot, "enter")
        slots = app.screen
        assert isinstance(slots, F.SlotScreen)
        first = slots.query_one("#slot0", Select)
        first.focus()
        await press(pilot, "space")
        assert first.expanded
        await press(pilot, "down", "enter")  # the list's first sheet; the screen's Enter waits
        await until(pilot, lambda: first.value is not Select.NULL)
        assert not first.expanded and isinstance(app.screen, F.SlotScreen)

    async def go():
        async with app.run_test(size=(160, 45)) as pilot:
            await start(app, pilot)
            await t(app, pilot)

    asyncio.run(go())


def test_a_long_roster_scrolls_to_the_actor(make_char):
    """In Textual: forty fighters don't fit the roster; scrolled to its end, the next turn's actor (near its top) is
    brought back into view by the new turn (scroll_lines(), the least move)."""
    from test_fight import WAREHOUSE, choose

    chars = [make_char(f"Red {i}", initiative=5, side="red") for i in range(20)]
    chars += [make_char(f"Blue {i}", initiative=1, side="blue") for i in range(20)]
    zones = {"red": (2, 20, 11, 29), "blue": (38, 20, 47, 29)}
    app = TextualApp(chars, "", None, map_path=WAREHOUSE, zones=zones)
    app.fight.dice = ScriptedDice({"initiative": always(5)})

    def actor_shown(app) -> bool:
        side, status, fight = app.query_one("#side"), app.query_one("#status"), app.fight
        y = status.virtual_region.y + fight.roster_lines.index(R.fid(fight.actor))
        return side.scroll_y <= y < side.scroll_y + side.scrollable_content_region.height

    async def t(app, pilot):
        side = app.query_one("#side")
        assert side.max_scroll_y > 0
        side.scroll_end(animate=False, immediate=True)
        await settled(pilot)
        await choose(app, pilot, "wait")
        app.fight.action_act()
        app.redrawn()  # a call from outside the screen's events: drawn now
        await until(pilot, lambda: actor_shown(app) and side.scroll_y < side.max_scroll_y)

    run(app, t, size=(200, 55))
