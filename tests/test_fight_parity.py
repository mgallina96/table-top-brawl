"""The fight screen drawn as Textual draws it (web-fight, "The fight drawn as Textual draws it").

FightApp (Textual, its own widgets) and FightPresenter (the same FightLogic, drawn by the layout engine and the
renderer) on two fixture fights built alike (the same sheets, map, seed and keys): every cell of the screen equal, at
three sizes, after a jab, with the map focused, with the big map, with the details focused.
"""

from __future__ import annotations

import asyncio

import pytest

from fights import fight as F
from fights.engine import resolve as R
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightProgram
from fights.present.map import state as MS
from fights.ui.mapview import MapView
from fights.web import host as WH
from parity import differences, report, textual_cells
from tui import press, settled, start

SIZES = [(160, 45), (120, 40), (100, 30)]
ALLEY = str(R.MAPS_PATH / "alley.json")
PLACES = ("--place", "Zoie Ross=2,5", "--place", "Aida Grassi=3,5")  # side by side: the jab lands


def setup_of(tmp_path, n: int, *extra: str, alley: bool = True) -> FS.FightSetup:
    """The fixture duo on the Night Alley, seed 3, in its own fight folder (`n`); `extra`: more options."""
    p = F.parser()
    given = list(extra) if not alley else ["--map", ALLEY, *extra]
    args = p.parse_args(["Aida Grassi", "Zoie Ross", "--logs", str(tmp_path / f"logs{n}"), "--seed", "3", *given])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    return FS.fight_setup(p, args)


def jab(fight) -> None:
    """The actor's action set to the jab (as a highlight in the list would)."""
    fight.action_id = "jab"
    fight.actions.rebuild_actions()


def textual_fight(tmp_path, size, keys, *, jabbed: bool, extra=PLACES, alley=True) -> list:
    """FightApp's screen as cells after `keys` (and a jab played first when `jabbed`)."""
    app = F.FightApp(**setup_of(tmp_path, 1, *extra, alley=alley))
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot, screen=F.PresenterModal)  # a fight on its map picker or placement starts there
            hold_callouts(app)
            if jabbed:
                jab(app.fight)
                app.redrawn()
                await press(pilot, "x")
            for k in keys:
                await press(pilot, k)
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    return out["cells"]


def hold_callouts(app) -> None:
    """The map's callout hold never falls due (as `settle` never fires it): a loaded machine took over its second."""
    for view in app.query(MapView):
        timer = view.state_timer

        def held(seconds: float, kind: str, timer=timer) -> object | None:
            return None if kind == MS.HOLD else timer(seconds, kind)

        view.state.set_timer = held


def presenter_fight(tmp_path, size, keys, *, jabbed: bool, extra=PLACES, alley=True) -> list:
    """FightPresenter's screen on the web host (its layout and renderer) after the same."""
    session = WH.Session(FightProgram(setup_of(tmp_path, 2, *extra, alley=alley)), size)
    if jabbed:
        jab(session.presenter)
        session.handle({"type": "key", "key": "x"})
        settle(session.presenter)
    for k in keys:
        session.handle({"type": "key", "key": k})
        settle(session.presenter)
    return session.draw()[0].cells


def settle(fight) -> None:
    """A turn's motion played to its end (its timer due), as Textual's settled() waits for it."""
    state = getattr(fight, "maps", {}).get("map")  # a dialog on top has none
    if state is not None and state.playing:
        state.on_timer("motion")
        fight.drain_maps()


@pytest.mark.tui_fight
@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def test_the_fight_screen_at_three_sizes(tmp_path, size):
    """web-fight, "The fight screen at three sizes": after one jab, every cell equals Textual's."""
    want = textual_fight(tmp_path, size, (), jabbed=True)
    got = presenter_fight(tmp_path, size, (), jabbed=True)
    assert not differences(want, got), report(want, got, limit=20)


@pytest.mark.tui_fight
@pytest.mark.parametrize("keys", [("m",), ("M",), ("down", "D"), ("t",), ("m", "right", "enter")], ids="-".join)
def test_the_fight_screen_after_keys(tmp_path, keys):
    """The map focused, the big map, the details focused, the next target, a destination: Textual's cells.

    (A dry run's long line is left out: a headless Textual measures a log line against its console's 80 columns, so
    RichLog wraps it there at 80 where a terminal of the screen's width doesn't; the kit wraps at the log's width.)
    """
    want = textual_fight(tmp_path, (160, 45), keys, jabbed=False)
    got = presenter_fight(tmp_path, (160, 45), keys, jabbed=False)
    assert not differences(want, got), report(want, got, limit=20)


@pytest.mark.tui_fight
@pytest.mark.parametrize("keys", [("T",), ("T", "a"), ("e",), ("n",), ("n", "down")], ids="-".join)
def test_the_dialogs(tmp_path, keys):
    """The target list (filtered), the scene tags and the add-object screen over the fight: Textual's cells."""
    want = textual_fight(tmp_path, (160, 45), keys, jabbed=False)
    got = presenter_fight(tmp_path, (160, 45), keys, jabbed=False)
    left = differences(want, got)
    if keys[0] == "n":  # the object list's scrollbar: its thumb's end lands an eighth apart (a renderer gap, noted)
        from present import Harness  # noqa: PLC0415  only this case lays the dialog out

        h = Harness(FightProgram(setup_of(tmp_path, 3, *PLACES)), (160, 45))
        h.press(*keys)
        bar = h.layout().of("spawnlist").scrollbar.x  # the list's scrollbar column
        left = [d for d in left if d[0] != bar]
    assert not left, report(want, got, limit=20)


@pytest.mark.tui_fight
@pytest.mark.parametrize("keys", [("g",), ("g", "tab", "enter"), ("f",), ("f", "down", "d")], ids="-".join)
def test_the_sides_and_the_roster(tmp_path, keys):
    """web-fight, "The sides screen with a select open": the sides screen (a lethality's list open) and the roster
    dialog over the fight: Textual's cells."""
    want = textual_fight(tmp_path, (160, 45), keys, jabbed=False)
    got = presenter_fight(tmp_path, (160, 45), keys, jabbed=False)
    assert not differences(want, got), report(want, got, limit=20)


PICKER = ()  # no --map, no --place: a fresh fight opens on the map picker
PLACING = ("--place", "Zoie Ross=2,5")  # on the alley, Aida Grassi left to place


@pytest.mark.tui_fight
@pytest.mark.parametrize(
    ("extra", "keys"),
    [(PICKER, ()), (PICKER, ("down", "down")), (PLACING, ()), (PLACING, ("left", "up"))],
    ids=["picker", "picker-down", "placement", "placement-moved"],
)
def test_the_map_picker_and_placement(tmp_path, extra, keys):
    """The map picker (its preview) and the placement screen over the fight: Textual's cells."""
    alley = extra is not PICKER
    want = textual_fight(tmp_path, (160, 45), keys, jabbed=False, extra=extra, alley=alley)
    got = presenter_fight(tmp_path, (160, 45), keys, jabbed=False, extra=extra, alley=alley)
    assert not differences(want, got), report(want, got, limit=20)


def scenario_cells_textual(size, keys, **kw) -> list:
    """ScenarioApp's screen as cells after `keys`."""
    app = F.ScenarioApp(**kw)
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            for k in keys:
                await press(pilot, k)
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    return out["cells"]


def scenario_cells_web(size, keys, **kw) -> list:
    """The same program on the web host."""
    from fights.present.map.draw import load_tileset
    from fights.present.scenario import ScenarioProgram

    tiles = kw.pop("tiles", None)
    session = WH.Session(ScenarioProgram(**kw, tileset=load_tileset(tiles or "dark")), size)
    for k in keys:
        session.handle({"type": "key", "key": k})
    return session.draw()[0].cells


@pytest.mark.tui_fight
@pytest.mark.parametrize("keys", [(), ("down", "down"), ("enter",), ("enter", "tab", "tab")], ids="-".join)
def test_the_scenario_picker_and_the_slots(keys):
    """web-fight, "The slot screen": the scenario picker and the slot screen of the shipped scenarios, a slot
    focused: Textual's cells."""
    kw = {
        "entries": F.scenario_entries(R.SCENARIOS_PATH),
        "fighters": F.sheet_options(F.FIGHTERS_PATH),
        "folder": R.SCENARIOS_PATH,
    }
    want = scenario_cells_textual((160, 45), keys, **kw)
    got = scenario_cells_web((160, 45), keys, **kw)
    assert not differences(want, got), report(want, got, limit=20)
