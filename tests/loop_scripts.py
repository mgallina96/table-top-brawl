"""The loop helpers of the runs' tests: what `fight` serves, run on the presenter harness and driven by scripts.

`served(monkeypatch, scripts)` replaces the web server's `serve()`: the program `fight.main()` would serve to a tab
(a fight, a tournament's, a campaign's or a world's flow, the start menu's play loop, the DM app) runs in one
`tests/present.py` Harness. Each screen it shows (each presenter at the bottom of the stack: the first, then each
`Program.next()` gives) is driven by the next script of the list: an `async script(presenter, pilot)` with
`fight_harness.HarnessPilot` (so `press()`, `until()` and `settled()` of `fight_harness` take it), or a plain
`script(h)` given the Harness (the start menu's tests). After the script the screen runs by itself (workers, then
the clock, a timer at a time) until the next screen comes or the program ends; the Harness's `ends` lists what each
screen ended with (the value Program.next() was given). A script taking `(presenter, pilot)` may be a lambda
returning a coroutine. Returns the screens shown, in order.
`flow_scripted()` and `world_scripted()` are its older names. `argv()`, `pick()`, `win_step()`, `survive_step()`,
`text_of()` and `new_state()` work on a screen's presenter.
"""

from __future__ import annotations

import asyncio
import inspect
import sys

from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.presenter import Presenter
from fights.web import server as WEB
import fight_harness as FH
from present import Harness

SIZE = (160, 48)  # the runs' tests' terminal
NIGHT = paths.DATA / "campaigns" / "fixture_night.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
WOLF = {"creature": "wolf"}


def harnessed(pilot) -> bool:
    """The pilot is the harness's."""
    return isinstance(pilot, (FH.HarnessPilot, Harness))


def exited(app) -> bool:
    """The screen (a presenter on the harness) has ended: its harness exited or moved on to another screen (a new
    frame at the bottom of the stack, even with the same presenter in it)."""
    h = getattr(app, "__dict__", {}).get("harness")
    if isinstance(h, Harness):
        return h.exited or not h.stack or h.stack[0] is not app.__dict__.get("scripted_frame", h.stack[0])
    return bool(getattr(app, "_exit", False))


def _takes_pilot(script) -> bool:
    """The script is `(presenter, pilot)` (a coroutine function, or a lambda returning a coroutine), not `(h)`."""
    return inspect.iscoroutinefunction(script) or len(inspect.signature(script).parameters) >= 2  # noqa: PLR2004


def run_scripted(program, scripts: list, size=SIZE, seen: list | None = None) -> object:
    """`program` in one Harness at `size`, each screen driven by the next script (see the module's docstring)."""
    seen = [] if seen is None else seen
    h = Harness(program, size)
    h.ends = []  # what each screen ended with (Program.next()'s value), in order
    real_end = h.end

    def end(value: object) -> None:
        h.ends.append(value)
        real_end(value)

    h.end = end
    while not h.exited:
        presenter = h.stack[0].presenter
        seen.append(presenter)
        assert scripts, f"no script left for {type(presenter).__name__}"
        script = scripts.pop(0)
        presenter.harness = h
        presenter.scripted_frame = h.stack[0]
        FH.CURRENT["harness"] = h
        if not _takes_pilot(script):
            script(h)
            assert exited(presenter), f"the script of {type(presenter).__name__} ended without it ending"
            continue
        pilot = FH.HarnessPilot(presenter, h)

        async def go(presenter=presenter, pilot=pilot, script=script):
            await FH.settled(pilot)
            if not exited(presenter):
                result = script(presenter, pilot)
                if inspect.isawaitable(result):
                    await result
            await FH.until(pilot, lambda: exited(presenter), what=f"{type(presenter).__name__} to end", tries=5000)

        asyncio.run(go())
        if getattr(presenter, "is_running", False) and callable(getattr(presenter, "close", None)):
            presenter.close()  # a fight left: the round to the narration log, the log file closed
    return h.return_value


def served(monkeypatch, scripts: list, size=SIZE) -> list:
    """What `fight` serves runs on the harness, one screen per script (see the module's docstring)."""
    seen: list = []

    def serve(make, **_kw) -> int:
        run_scripted(make(), scripts, size, seen)
        return 0

    monkeypatch.setattr(WEB, "serve", serve)
    return seen


def flow_scripted(monkeypatch, scripts: list, size=SIZE) -> list:
    """served(): a tournament's or a campaign's flow."""
    return served(monkeypatch, scripts, size)


def world_scripted(monkeypatch, scripts: list, size=SIZE) -> list:
    """served(): a world's flow, the DM app or the start menu's play loop."""
    return served(monkeypatch, scripts, size)


# the presenter on top of the harness a presenter runs in (a dialog's, or itself): `app.screen`'s place
def _top(self):
    h = self.__dict__.get("harness")
    return h.presenter if isinstance(h, Harness) else self


def _stack(self):
    h = self.__dict__.get("harness")
    return h.screens if isinstance(h, Harness) else [self]


for _cls in (Presenter,):
    if "screen" not in vars(_cls):
        _cls.screen = property(_top)
        _cls.screen_stack = property(_stack)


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
    for name in names:
        app.query_one("#cands").highlighted = next(i for i, o in enumerate(app.options) if o["name"] == name)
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
