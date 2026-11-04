"""The loop helpers of the runs' tests: a flow on the presenter harness, and the Textual loop the world's tests drive.

`flow_scripted(monkeypatch, scripts)` runs every flow `presenter_host.run_flow()` is given (a tournament's, a
campaign's) on the harness, one Harness per screen, each driven by the next script `async (presenter, pilot)` of the
list: the pilot is `fight_harness.HarnessPilot`, so `press()`, `until()` and `settled()` of `fight_harness` take it.
After the script the screen runs by itself (workers, then the clock, a timer at a time) until it exits; its value
goes to the flow. Returns the presenters shown, in order.

`scripted(monkeypatch, scripts)` is the Textual loop (App.run() a headless run_test() driven by the next script),
which the world's tests still use (until `web-world` moves them); `argv()`, `pick()`, `win_step()`,
`survive_step()`, `text_of()` and `new_state()` work on either (a Textual app, or a presenter on the harness).
"""

from __future__ import annotations

import asyncio
import sys

from textual.app import App
from textual.widgets import OptionList

from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
import fight_harness as FH
import tui as TUI
from present import Harness

SIZE = (160, 48)  # the runs' tests' terminal
NIGHT = paths.DATA / "campaigns" / "fixture_night.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
WOLF = {"creature": "wolf"}


def harnessed(pilot) -> bool:
    """The pilot is the harness's (a flow on the harness), not Textual's."""
    return isinstance(pilot, (FH.HarnessPilot, Harness))


# ---------------------------------------------------------------------------- a flow on the harness


class _Screen(Program):
    """A Harness's program of one presenter of a flow, with the flow's keys and group at that point."""

    def __init__(self, presenter: Presenter, flow: Program) -> None:
        self.presenter = presenter
        self.TITLE = flow.TITLE
        self.BINDINGS = tuple(flow.BINDINGS)
        self.HELP_GROUP = flow.HELP_GROUP

    def first(self) -> Presenter:
        return self.presenter


def exited(app) -> bool:
    """The screen (a presenter on the harness, or a Textual app) has ended."""
    h = getattr(app, "__dict__", {}).get("harness")
    if isinstance(h, Harness):
        return h.exited
    return bool(getattr(app, "_exit", False)) or not app.is_running


def flow_scripted(monkeypatch, scripts: list, size=SIZE) -> list:
    """Every flow run_flow() runs goes on the harness, one screen per script (see the module's docstring)."""
    seen = []

    def run_flow(flow, _app_for=None):
        presenter = flow.first()
        value = None
        while presenter is not None:
            seen.append(presenter)
            script = scripts.pop(0)
            h = Harness(_Screen(presenter, flow), size)
            presenter.harness = h
            FH.CURRENT["harness"] = h
            pilot = FH.HarnessPilot(presenter, h)

            async def go(presenter=presenter, pilot=pilot, script=script):
                await FH.settled(pilot)
                if not exited(presenter):
                    await script(presenter, pilot)
                await FH.until(pilot, lambda: exited(presenter), what=f"{type(presenter).__name__} to exit", tries=5000)

            asyncio.run(go())
            value = h.return_value
            presenter = flow.next(value)
        return value

    monkeypatch.setattr(PH, "run_flow", run_flow)
    return seen


# ---------------------------------------------------------------------------- the world's loop on the harness


def _top(self):
    """The presenter on top of the harness a presenter runs in (a dialog's, or itself): `app.screen`'s place."""
    h = self.__dict__.get("harness")
    return h.presenter if isinstance(h, Harness) else self


def _stack(self):
    h = self.__dict__.get("harness")
    return h.screens if isinstance(h, Harness) else [self]


for _cls in (Presenter,):
    if "screen" not in vars(_cls):
        _cls.screen = property(_top)
        _cls.screen_stack = property(_stack)


def world_scripted(monkeypatch, scripts: list, size=SIZE, *, textual: tuple = (), menu: bool = False) -> list:
    """Every PresenterApp's run() (a world screen, a place, the party picker) runs on the harness, one per script.

    `App.run()` of a `PresenterApp` (WorldApp, DMApp, PartyApp, a FightApp: a place's or a peaceful place's fight)
    puts the app's program in a Harness of `size` and runs the next script `async (presenter, pilot)` with its
    first presenter and a `fight_harness.HarnessPilot`; then the screen runs by itself (workers, then the clock)
    until it exits, and run() returns its value. An app of a class in `textual` runs headless in Textual instead
    (scripted()'s way). With `menu`, the start menu's app runs its script `script(h)` on its Harness (as
    test_start_menu's scripted() does). Returns the apps run, in order.
    """
    from fights.ui.fight.start import StartApp  # noqa: PLC0415  the start menu's app, only when a test has one

    seen = []
    if textual:
        scripted(monkeypatch, scripts, seen=seen)  # App.run is now the Textual loop's, for the classes in `textual`
    plain = App.run

    def run(self, **_kw):
        if isinstance(self, textual) or not isinstance(self, PH.PresenterApp):
            return plain(self)
        script = scripts.pop(0)
        seen.append(self)
        h = Harness(self.program, size)
        if menu and isinstance(self, StartApp):
            self.harness = h
            script(h)
            assert h.exited, "the start menu's script ended without the menu exiting"
            return h.return_value
        presenter = h.presenter
        presenter.harness = h
        FH.CURRENT["harness"] = h
        pilot = FH.HarnessPilot(presenter, h)

        async def go():
            await FH.settled(pilot)
            if not h.exited:
                await script(presenter, pilot)
            await FH.until(pilot, lambda: h.exited, what=f"{type(self).__name__} to exit", tries=5000)

        asyncio.run(go())
        if (fight := self.__dict__.get("fight")) is not None:
            fight.close()  # the app's unmount: the round to the narration log, the log file closed
        return h.return_value

    monkeypatch.setattr(App, "run", run)
    return seen


# ---------------------------------------------------------------------------- the Textual loop (the adapter's tests)


def scripted(monkeypatch, scripts: list, *, seen: list | None = None) -> list:
    """Every App.run() runs headless, driven by the next script `async (app, pilot)`; returns the apps run."""
    seen = [] if seen is None else seen

    def run(self, **_kw):
        script = scripts.pop(0)
        seen.append(self)

        async def go():
            async with self.run_test(size=SIZE) as pilot:
                await TUI.until(
                    pilot, lambda: getattr(self, "ready", False) or exited(self), what=f"{type(self).__name__} to start"
                )
                await script(self, pilot)
                await TUI.until(pilot, lambda: exited(self), timeout=30, what=f"{type(self).__name__} to exit")

        asyncio.run(go())
        return self.return_value

    monkeypatch.setattr(App, "run", run)
    return seen


def argv(monkeypatch, tmp_path, *extra) -> None:
    """fight.py with the logs in tmp_path, no placement screen, no animation."""
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fight.py",
            "--logs",
            str(tmp_path / "logs"),
            "--auto-place",
            "--delay",
            "0",
            "--motion",
            "off",
            "--callouts",
            "off",
            *map(str, extra),
        ],
    )


def new_state(tmp_path, picks=(AIDA, WOLF), path=NIGHT) -> C.CampaignState:
    record = C.load_campaign(path)
    folder = tmp_path / "logs" / "2026-10-30_101500_campaign"
    return C.CampaignState.start(folder, record, [C.entry(p, paths.DATA) for p in picks])


def text_of(app, wid: str) -> str:
    return str(app.query_one(wid).render())


async def press(pilot, *keys: str) -> None:
    """The keys pressed and settled, on either pilot."""
    await FH.press(pilot, *keys)


async def until(pilot, cond, what: str | None = None):
    """Wait for `cond()` on either pilot (the harness: workers and the clock run until it holds)."""
    return await FH.until(pilot, cond, what=what)


async def pick(app, pilot, *names: str):
    """The party screen: each candidate named added (space), then Enter."""
    if harnessed(pilot):
        for name in names:
            app.query_one("#cands").highlighted = next(i for i, o in enumerate(app.options) if o["name"] == name)
            await press(pilot, "space")
        await press(pilot, "enter")
        return
    ol = app.screen.query_one("#cands", OptionList)
    for name in names:
        ol.highlighted = next(i for i, o in enumerate(app.screen.options) if o["name"] == name)
        await press(pilot, "space")
    await press(pilot, "enter")


async def win_step(app, pilot):
    """A step's fight: every foe goes down, the objectives are checked, then Enter back to the campaign."""
    for c in app.chars:
        if R.fid(c) not in app.step.names:
            R.st(c)["hp"] = 0
            R.st(c)["conditions"]["down"] = 1
    app.session.save()
    app.scenario_tick()
    await until(pilot, lambda: app.over and app.sc.outcome)
    await press(pilot, "enter")


async def survive_step(app, pilot):
    """The park's fight: the rounds it asks for are over (its `survive` objective), then Enter back."""
    app.sc.round = 9
    app.scenario_tick(round_started=True)
    await until(pilot, lambda: app.over and app.sc.outcome)
    await press(pilot, "enter")
