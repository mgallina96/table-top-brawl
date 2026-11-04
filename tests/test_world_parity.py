"""The world drawn as Textual draws it (web-world, "The world drawn as Textual draws it").

Each screen is built twice alike (the same chronicle, the same keys): once in Textual under the adapter (WorldApp,
DMApp, PeaceApp), once on the web host (the layout engine and the renderer). Every named widget's region equals the
layout engine's rectangle for its id, and every cell of the screen equals Textual's.
"""

from __future__ import annotations

import asyncio
import copy

import pytest

from fights import fight as F
from fights.engine import dice as D
from fights.engine import dm as DM
from fights.engine import saves as SV
from fights.engine import world as W
from fights.present.presenter import Presenter, Program
from fights.present.world import loop as WL
from fights.present.world.screen import DMProgram, WorldProgram, WorldScreen
from fights.ui.fight import peace as FP
from fights.ui.fight import world as FW
from fights.web import host as WH
from parity import differences, report, textual_cells, widget_name
from tavern import BEHIND_THE_COUNTER, DEZ, PARTY, VINCE, at_the_npc_tavern, at_the_tavern, chronicle
from test_dm_screens import fake_rater
from test_peace_screens import BY_THE_BAR
from test_trade import bandages, money
from test_trade_screens import set_packs
from test_campaign_tournament_parity import One, same_screen
from test_worlds import start, to_town
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight

SIZES = [(160, 45), (120, 40), (100, 30)]


class Wait:
    """A step that waits (in Textual) until `fn()` holds; on the web host it must hold already."""

    def __init__(self, fn, what: str = "") -> None:
        self.fn, self.what = fn, what


def screen_text(cells) -> str:
    """The screen's characters, row by row."""
    return "\n".join("".join(c.char for c in row) for row in cells)


def drawn_again(app) -> None:
    """What a step did to a presenter from outside an event, drawn by the app."""
    if isinstance(app, F.FightApp):
        app.redrawn()
    elif isinstance(app, FW.WorldApp):
        app.draw()


def textual(app, size, keys=(), *, after=None) -> tuple[list, dict]:
    """The app's screen as cells after `keys` (then `after(app)`), and each named widget's region.

    A step of `keys` is a key, a callable (called, then the app draws again) or a `Wait`.
    """
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for k in keys:
                if isinstance(k, Wait):
                    await until(pilot, k.fn, what=k.what or "the wait")
                elif callable(k):
                    k()
                    drawn_again(app)
                else:
                    await press(pilot, k)
                await settled(pilot)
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
        if isinstance(k, Wait):
            assert k.fn(), k.what
        elif callable(k):
            k()
        else:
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
    """ "The world screen at three sizes": Ashford after three moves."""
    want = textual(FW.WorldApp(moved(tmp_path / "a")), size)
    got = web(WorldProgram(WorldScreen(moved(tmp_path / "b"))), size)
    same_screen(want, got)


@pytest.mark.parametrize(
    "keys",
    [
        ("D",),
        ("j",),
        ("D", "M"),
        ("D", "M", "enter"),
        ("D", "M", "enter", "enter"),
        ("ctrl+s",),
        ("ctrl+l",),
        ("ctrl+l", "enter"),
        ("D", "R", "R"),
    ],
    ids=[
        "dm-view",
        "journal",
        "dm-menu",
        "dm-form",
        "dm-form-select-open",
        "save-as",
        "load",
        "load-question",
        "overlay-none",
    ],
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


def peaceful(tmp_path, folder_name: str, door=None):
    """The tavern's chronicle entered in peace, as its fight presenter (and the args).

    `door(tmp, folder)`: the chronicle at the tavern's door (default tests/tavern.py's `at_the_tavern`).
    """
    door = door or (lambda tmp, folder: at_the_tavern(tmp, folder=folder))
    chron = door(tmp_path / folder_name, tmp_path / folder_name / "logs" / "2026-11-02_201500_chronicle")
    p = F.parser()
    args = p.parse_args(
        [
            "--logs",
            str(tmp_path / folder_name / "logs"),
            "--auto-place",
            "--delay",
            "0",
            "--motion",
            "off",
            "--callouts",
            "off",
            "--tiles",
            "dark",
        ]
    )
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


# =========================================================================== the second pass: the rest of the list


def test_the_danger_overlay_rated(tmp_path):
    """The DM view with the danger overlay rated: every job of the town map rated "deadly" by the fake rater."""
    rater = fake_rater("deadly")

    def screen(folder):
        chron = start(folder)
        to_town(chron)
        return WorldScreen(chron, rater=rater)

    def at_the_anchor(p):
        def go():
            p.cursor = (3, 2)

        return go

    def rated(p):
        return bool(p.danger.get("jobs")) and len(p.danger.get("results") or {}) == len(p.danger["jobs"])

    def fill(p):
        def go():
            party, statuses = DM.party_of(p.chron)
            for k, job in enumerate(p.danger["jobs"]):
                p.got_danger(p.danger_gen, k, rater(job, party, statuses))

        return go

    a, b = screen(tmp_path / "a"), screen(tmp_path / "b")
    want = textual(FW.WorldApp(presenter=a), (160, 45), ("D", at_the_anchor(a), "R", Wait(lambda: rated(a), "rated")))
    got = web(WorldProgram(b), (160, 45), ("D", at_the_anchor(b), "R", fill(b), Wait(lambda: rated(b), "rated")))
    assert b.overlay == "danger"
    same_screen(want, got, regions=False)


def stocked(folder) -> W.Chronicle:
    """The tavern's chronicle at its door, Aida carrying three bandages (test_trade_screens' "Two bandages")."""
    chron = at_the_tavern(folder, folder=folder / "logs" / "2026-11-03_211500_chronicle")
    set_packs(chron, {"aida_grassi": [bandages(3)]})
    return chron


def test_the_trade_panels_count_screen(tmp_path):
    """The trade panel on the world screen and its count screen (how many bandages go to Zoie)."""
    keys = ("r", "down", "right")
    want = textual(FW.WorldApp(stocked(tmp_path / "a")), (160, 45), keys)
    got = web(WorldProgram(WorldScreen(stocked(tmp_path / "b"))), (160, 45), keys)
    same_screen(want, got, regions=False)


def test_the_partner_list(tmp_path):
    """The partner list on the world screen: a party of three, `r` with whom to trade."""

    def chron(folder):
        return chronicle(folder, picks=(*PARTY, {"sheet": "fighters/pete_rammer.json"}))

    want = textual(FW.WorldApp(chron(tmp_path / "a")), (160, 45), ("r",))
    got = web(WorldProgram(WorldScreen(chron(tmp_path / "b"))), (160, 45), ("r",))
    same_screen(want, got, regions=False)


def walked(fight, fid: str, to: tuple, *, dice=None):
    """A step: `fid` highlighted and walked to `to` in peace (through the board), the dice set first."""

    def go():
        fight.auto = set()
        fight.dice = dice if dice is not None else D.Scripted({})
        fight.select_party(fid)
        fight.board.map_pick(to)

    return go


def test_the_talk_screen_with_a_greyed_choice(tmp_path):
    """ "A greyed choice": Vince's talk screen with a round for the house Aida can't pay for."""
    vince = copy.deepcopy(VINCE)
    vince["dialogue"]["nodes"][0]["choices"].append({"text": "A round for the house.", "needs": {"money": 10}})

    def door(tmp, folder):
        chron = at_the_npc_tavern(tmp, [vince, DEZ], folder=folder)
        set_packs(chron, {"aida_grassi": [money(4)]})
        return chron

    (chron_a, args_a), (chron_b, args_b) = peaceful(tmp_path, "a", door), peaceful(tmp_path, "b", door)
    fa, fb = WL.place_fight(chron_a, args_a), WL.place_fight(chron_b, args_b)
    want = textual(FP.PeaceApp(presenter=fa), (160, 45), (walked(fa, "aida_grassi", BY_THE_BAR), "y"))
    got = web(One(fb), (160, 45), (walked(fb, "aida_grassi", BY_THE_BAR), "y"))
    assert "you don't have the money" in screen_text(got[0])
    same_screen(want, got, regions=False)


def test_a_peaceful_place_in_its_brawl(tmp_path):
    """A peaceful place in its brawl: Aida behind the counter, the fight broken out, nobody on the AI."""
    (chron_a, args_a), (chron_b, args_b) = peaceful(tmp_path, "a"), peaceful(tmp_path, "b")
    fa, fb = WL.place_fight(chron_a, args_a), WL.place_fight(chron_b, args_b)

    def trouble(fight):
        return walked(fight, "aida_grassi", BEHIND_THE_COUNTER, dice=D.Scripted({}, otherwise=D.Dice(3)))

    want = textual(FP.PeaceApp(presenter=fa), (160, 45), (trouble(fa), Wait(lambda: not fa.in_peace, "the brawl")))
    got = web(One(fb), (160, 45), (trouble(fb), Wait(lambda: not fb.in_peace, "the brawl")))
    same_screen(want, got, regions=False)


@pytest.mark.parametrize("dm", [False, True], ids=["player", "dm"])
def test_the_cursor_put_on_the_map_is_the_map_drawn_with_it(tmp_path, dm):
    """The world screen draws its map once per chronicle and puts the cursor on it (with_cursor()): every cell of the
    party's map, fogged ones and the party's included, gives what world_map_text(cursor=) draws."""
    from fights.present.world import text as TX  # noqa: PLC0415

    chron = moved(tmp_path)
    grid = W.grid_of(chron.world, chron.state["at"]["map"])
    tint = WorldScreen(chron).danger_tint()
    base = TX.world_map_text(chron, dm=dm, tint=tint)
    for cell in sorted(grid["cells"]):
        want = TX.world_map_text(chron, dm=dm, cursor=cell, tint=tint)
        got = TX.with_cursor(chron, base, cell, dm=dm)
        assert textual_lines(got) == textual_lines(want), cell


def textual_lines(text) -> list:
    """A Text as Rich renders it: each segment's characters and its final style."""
    from rich.console import Console  # noqa: PLC0415

    console = Console(width=400, color_system="truecolor")
    return [(seg.text, seg.style) for seg in text.render(console) if seg.text]
