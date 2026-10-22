"""tests/tui.py: the waiting helpers of the TUI tests, on a tiny Textual app."""

from __future__ import annotations

import asyncio

import pytest
from textual.app import App
from textual.widgets import Input

from tui import pending, settled, start, until

pytestmark = pytest.mark.tui_fight


class Tiny(App):
    """An Input whose Changed handler records the value only after a chain of deferred callbacks, or after a
    timer (`late`: as if the machine were loaded)."""

    def __init__(self, late: float = 0.0, says_ready: bool = True):
        super().__init__()
        self.late, self.says_ready = late, says_ready
        self.value = None
        self.ready = False

    def compose(self):
        yield Input(id="speed")

    def on_mount(self):
        if self.says_ready:
            self.call_after_refresh(setattr, self, "ready", True)

    def on_input_changed(self, ev: Input.Changed):
        def record():
            self.value = ev.value

        if self.late:
            self.set_timer(self.late, record)
        else:  # three rounds of deferral: one pause doesn't cover it
            self.call_later(lambda: self.call_after_refresh(lambda: self.call_later(record)))


def run(app, test):
    async def go():
        async with app.run_test() as pilot:
            await test(app, pilot)

    asyncio.run(go())


def test_until_waits_for_a_slow_handler():
    async def test(app, pilot):
        await start(app, pilot)
        app.query_one(Input).value = "6"
        await until(pilot, lambda: app.value == "6")

    run(Tiny(late=0.3), test)


def test_until_fails_naming_what_it_waited_for():
    async def test(app, pilot):
        await start(app, pilot)
        with pytest.raises(AssertionError, match="timed out after 0.2 s waiting for the speed"):
            await until(pilot, lambda: app.value == "6", timeout=0.2, what="the speed")
        with pytest.raises(AssertionError, match=r"app\.value == \"7\""):  # no `what`: the condition's source
            await until(pilot, lambda: app.value == "7", timeout=0.1)

    run(Tiny(), test)


def test_settled_waits_for_deferred_callbacks():
    async def test(app, pilot):
        await start(app, pilot)
        assert app.ready
        app.query_one(Input).value = "6"
        await settled(pilot)
        assert app.value == "6" and pending(app) == []

    run(Tiny(), test)


def test_settled_waits_for_workers():
    async def test(app, pilot):
        await start(app, pilot)

        def work():
            import time

            time.sleep(0.3)
            app.call_from_thread(setattr, app, "value", "done")

        app.run_worker(work, thread=True)
        await settled(pilot)
        assert app.value == "done"

    run(Tiny(), test)


def test_start_fails_when_the_app_never_says_ready():
    async def test(app, pilot):
        with pytest.raises(AssertionError, match="waiting for Tiny.ready"):
            await start(app, pilot, timeout=0.2)

    run(Tiny(says_ready=False), test)
