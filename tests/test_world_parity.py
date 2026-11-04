"""The world drawn as Textual draws it (web-world, "The world drawn as Textual draws it").

Each screen is built twice alike (the same chronicle, the same keys): once in Textual under the adapter (WorldApp,
DMApp, PeaceApp), once on the web host (the layout engine and the renderer). Every named widget's region equals the
layout engine's rectangle for its id, and every cell of the screen equals Textual's.
"""

from __future__ import annotations

import asyncio

import pytest

from fights import fight as F
from fights.engine import saves as SV
from fights.engine import world as W
from fights.present.presenter import Presenter, Program
from fights.present.world import loop as WL
from fights.present.world.screen import DMProgram, WorldProgram, WorldScreen
from fights.ui.fight import peace as FP
from fights.ui.fight import world as FW
from fights.web import host as WH
from parity import differences, report, textual_cells, widget_name
from tavern import at_the_tavern
from test_campaign_tournament_parity import One, same_screen
from test_worlds import start, to_town
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight

SIZES = [(160, 45), (120, 40), (100, 30)]


def textual(app, size, keys=(), *, after=None) -> tuple[list, dict]:
    """The app's screen as cells after `keys` (then `after(app)`), and each named widget's region."""
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for k in keys:
                await press(pilot, k)
            if after is not None:
                after(app)
                await settled(pilot)
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["regions"] = {
                widget_name(w): tuple(w.region) for w in app.screen.walk_children() if widget_name(w) is not None
            }
        if "fight" in app.__dict__:
            app.fight.close()

    asyncio.run(go())
    return out["cells"], out["regions"]


def web(program: Program, size, keys=(), *, after=None) -> tuple[list, object]:
    """The program's screen on the web host after `keys` (then `after(session)`): its cells and its layout."""
    session = WH.Session(program, size)
    for k in keys:
        session.handle({"type": "key", "key": k})
    if after is not None:
        after(session)
    grid, layout = session.draw()
    return grid.cells, layout


def moved(tmp_path) -> W.Chronicle:
    """A chronicle of Ashford after three moves."""
    chron = start(tmp_path)
    for cell in ((5, 6), (6, 7), (7, 6)):
        assert chron.do({"op": W.MOVE, "to": list(cell)}) is None
    return chron


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def test_the_world_screen_at_three_sizes(tmp_path, size):
    """"The world screen at three sizes": Ashford after three moves."""
    want = textual(FW.WorldApp(moved(tmp_path / "a")), size)
    got = web(WorldProgram(WorldScreen(moved(tmp_path / "b"))), size)
    same_screen(want, got)


@pytest.mark.parametrize(
    "keys",
    [("D",), ("j",), ("D", "M"), ("D", "M", "enter"), ("D", "M", "enter", "enter"), ("ctrl+s",), ("ctrl+l",),
     ("ctrl+l", "enter"), ("D", "R", "R")],
    ids=["dm-view", "journal", "dm-menu", "dm-form", "dm-form-select-open", "save-as", "load", "load-question",
         "overlay-none"],
)
def test_the_world_screens_dialogs(tmp_path, keys):
    """The DM view with the risk heat, the journal, the DM menu, the save-as name, the Load screen, at 160x45."""
    a, b = moved(tmp_path / "a"), moved(tmp_path / "b")
    for chron in (a, b):
        SV.save(chron.folder, SV.QUICK)
    want = textual(FW.WorldApp(a), (160, 45), keys)
    got = web(WorldProgram(WorldScreen(b)), (160, 45), keys)
    same_screen(want, got, regions=False)


def test_the_dm_app_with_the_party_in_a_place(tmp_path):
    """The DM app with "the party is in" a place."""
    def chron_in(folder):
        chron = start(folder)
        from fights.engine import dm as DM  # noqa: PLC0415

        assert chron.do({"op": DM.DM_SPAWN, "scenario": "Dogs in the Alley"}, by=W.DM) is None
        return chron

    a, b = chron_in(tmp_path / "a"), chron_in(tmp_path / "b")
    want = textual(FW.DMApp(a), (160, 45))
    got = web(DMProgram(b.folder), (160, 45))
    same_screen(want, got)


def test_the_tend_screen(tmp_path):
    """The tend screen over the world screen."""
    def chron(folder):
        c = start(folder)
        to_town(c)
        return c

    want = textual(FW.WorldApp(chron(tmp_path / "a")), (160, 45), ("p", "t"))
    got = web(WorldProgram(WorldScreen(chron(tmp_path / "b"))), (160, 45), ("p", "t"))
    same_screen(want, got, regions=False)


def peaceful(tmp_path, folder_name: str):
    """The tavern's chronicle entered in peace, as its fight presenter (and the args)."""
    chron = at_the_tavern(tmp_path / folder_name, folder=tmp_path / folder_name / "logs" / "2026-11-02_201500_chronicle")
    p = F.parser()
    args = p.parse_args(["--logs", str(tmp_path / folder_name / "logs"), "--auto-place", "--delay", "0",
                         "--motion", "off", "--callouts", "off", "--tiles", "dark"])
    here = W.entry_at(chron.state, chron.world)
    assert chron.do(WL.enter_command(chron, here["id"], ("peace",))) is None
    return chron, args


def test_a_peaceful_place_in_peace(tmp_path):
    """A peaceful place in peace: the fight screen with PEACE_HINT."""
    chron_a, args_a = peaceful(tmp_path, "a")
    chron_b, args_b = peaceful(tmp_path, "b")
    want = textual(FP.PeaceApp(presenter=WL.place_fight(chron_a, args_a)), (160, 45))
    got = web(One(WL.place_fight(chron_b, args_b)), (160, 45))
    same_screen(want, got, regions=False)
