"""The world's screens under the Textual adapter (web-world): the kit's new pieces held to Textual's widgets, the
terminal's wait for the editor, the save-as name typed in Textual.

Each parity test drives the presenter in Textual (its app, headless) and in the harness with the same keys and
compares the focus, the value and the result after each step (ui-presenters: "The world's components behave as
Textual's"). The world is the fixtures' Ashford.
"""

from __future__ import annotations

import asyncio
import subprocess

import pytest

from fights.engine import saves as SV
from fights.present.saves import NameSave
from fights.present.world.screen import WorldProgram, WorldScreen
from fights.present.world.trade import Count
from fights.ui import presenter_host as PH
from fights.ui.fight import world as FW
import frozen as FZ
from present import Harness
from test_worlds import start
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight
SIZE = (160, 45)


def in_textual(app, script) -> None:
    """`app` headless, driven by `async script(app, pilot)`."""

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready, what="the first screen")
            await settled(pilot)
            await script(app, pilot)

    asyncio.run(go())


class DialogApp(PH.PresenterApp):
    """A presenter app of one dialog (its screen as the world's apps draw it)."""

    def __init__(self, presenter) -> None:
        super().__init__(PH.OneScreen(presenter))
        self.dialog = presenter

    def screen_of(self, presenter):
        from fights import fight as F  # noqa: PLC0415  the registered dialog screens

        return F.drawn_screen(presenter) or super().screen_of(presenter)


def test_the_world_maps_arrows_in_textual(tmp_path, snapshot):
    """ "The world map's arrows": right moves the cursor east; after p and left the party list has the focus."""

    def textual():
        shown = []

        async def script(app, pilot):
            await press(pilot, "right")
            shown.append((app.cursor, app.focused.id))
            await press(pilot, "p", "left")
            shown.append((app.cursor, app.focused.id))

        in_textual(FW.WorldApp(start(tmp_path)), script)
        return shown

    h = Harness(WorldProgram(WorldScreen(start(tmp_path / "again"))), SIZE)
    h.press("right")
    kit = [(h.presenter.cursor, h.focused)]
    h.press("p", "left")
    kit.append((h.presenter.cursor, h.focused))
    FZ.check(snapshot, ["right", "p left"], kit, textual)
    assert kit == [((5, 6), "worldmap"), ((5, 6), "party")]


def test_enter_in_a_field_in_textual(snapshot):
    """ "Enter in a field": "docks" typed in the save-as name and Enter: the answer is "docks"."""

    def textual():
        async def script(app, pilot):
            await press(pilot, *"docks")
            await press(pilot, "enter")
            await until(pilot, lambda: app.return_value is not None or not app.is_running, what="the name")

        app = DialogApp(NameSave())
        popped = []

        def done(value):  # the first screen has nobody to pop to: the answer ends the app
            popped.append(value)
            app.exit(value)

        app.dialog.on_submitted = lambda e: done(e.value.strip() or None)
        in_textual(app, script)
        return [popped]

    h = Harness(NameSave(), SIZE)
    kit = []
    h.stack[-1].on_result = kit.append
    h.press(*"docks", "enter")
    FZ.check(snapshot, ["docks enter"], [kit], textual)
    assert kit == ["docks"]


def test_only_digits_in_textual(snapshot):
    """ "Only digits": the count field holding "3" gets backspace, x, 2: "2"."""

    def textual():
        shown = []

        async def script(app, pilot):
            await press(pilot, "backspace", "x", "2")
            shown.append(app.screen.query_one("#countin").value)

        in_textual(DialogApp(Count("bandage", 3)), script)
        return shown

    h = Harness(Count("bandage", 3), SIZE)
    h.press("backspace", "x", "2")
    FZ.check(snapshot, ["backspace x 2"], [h.presenter.values["countin"]], textual)
    assert h.presenter.values["countin"] == "2"


def test_the_terminal_waits(tmp_path, monkeypatch):
    """ "The terminal waits": `E` under the Textual adapter suspends the app until the editor exits; launch() waited."""
    chron = start(tmp_path)
    ran = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: ran.append(cmd))
    suspended = []

    class Suspend:
        def __enter__(self):
            suspended.append("in")

        def __exit__(self, *exc):
            suspended.append("out")

    async def script(app, pilot):
        monkeypatch.setattr(app, "suspend", lambda: Suspend())
        await press(pilot, "D", "E")
        shown["message"] = app.message

    shown = {}
    in_textual(FW.WorldApp(chron), script)
    assert suspended == ["in", "out"] and ran and ran[0][-4:-2] == ["--open", "world:Ashford"]
    assert shown["message"] != "editing the world... (it is read again once saved)"  # it waited: nothing said


def test_quick_save_and_save_as_in_textual(tmp_path):
    """The save-as name typed in Textual: ctrl+s, "docks", Enter: a named save "docks" and its line."""
    chron = start(tmp_path)
    shown = {}

    async def script(app, pilot):
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: type(app.screen).__name__ == "NameScreen", what="the name")
        await press(pilot, *"docks", "enter")
        await until(pilot, lambda: type(app.screen).__name__ != "NameScreen", what="the name to close")
        shown["message"] = app.message

    in_textual(FW.WorldApp(chron), script)
    assert any(m.get("name") == "docks" for m in SV.list_saves(chron.folder))
    assert "docks" in shown["message"]
