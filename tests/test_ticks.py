"""fights.ui.ticks: Tick and TickList draw [x] when on and [ ] when off (Textual's own always show an X)."""

from __future__ import annotations

import asyncio

import pytest
from textual.app import App

from fights.ui.ticks import Tick, TickList
from tui import settled

pytestmark = pytest.mark.tui_fight


class Ticks(App):
    def compose(self):
        yield TickList(("Aida", "a"), ("Zoie", "z", True), id="list")
        yield Tick("AI", False, id="off")
        yield Tick("AI", True, id="on")


def lines(app) -> list[str]:
    ticks = app.query_one("#list", TickList)
    return [ticks.render_line(i).text.rstrip() for i in range(ticks.option_count)]


def test_brackets_follow_the_value():
    seen = {}

    async def go():
        app = Ticks()
        async with app.run_test(size=(30, 8)) as pilot:
            await settled(pilot)
            seen["list"] = lines(app)
            seen["boxes"] = (str(app.query_one("#off", Tick)._button), str(app.query_one("#on", Tick)._button))
            ticks = app.query_one("#list", TickList)
            ticks.toggle("a")
            ticks.toggle("z")
            await settled(pilot)
            seen["toggled"] = lines(app)
            app.query_one("#off", Tick).value = True
            await settled(pilot)
            seen["ticked"] = str(app.query_one("#off", Tick)._button)

    asyncio.run(go())
    assert seen["list"] == ["[ ] Aida", "[x] Zoie"]
    assert seen["boxes"] == ("[ ]", "[x]")
    assert seen["toggled"] == ["[x] Aida", "[ ] Zoie"]
    assert seen["ticked"] == "[x]"


def test_a_click_on_a_line_still_toggles_it():
    seen = {}

    async def go():
        app = Ticks()
        async with app.run_test(size=(30, 8)) as pilot:
            await settled(pilot)
            ticks = app.query_one("#list", TickList)
            top = ticks.content_region.y - ticks.region.y  # the first line, under the border
            await pilot.click(ticks, offset=(ticks.content_region.x - ticks.region.x + 1, top))
            await settled(pilot)
            seen["after"] = sorted(ticks.selected)

    asyncio.run(go())
    assert seen["after"] == ["a", "z"]  # the box's meta still says which line it is: Aida ticked
