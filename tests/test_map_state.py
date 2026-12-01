"""The map's logic free of Textual (web-mapview spec): the drawing in `fights.present.map`, MapState's keys and mouse,
the map's events, a drag marking a zone, a motion on the harness's clock, and the map in the Textual adapter.

Every test but the adapter's runs a `MapFixture` (tests/map_fixture.py) in the harness: no app, no `tui_*` marker.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap

import pytest

from fights import fight as F
from fights.engine import dice as D
from fights.present import events as EV
from fights.present import map as PM
from fights.present.map import draw as MD
from fights.present.map import state as MS
from fights.ui import mapview as MV
from fights.web import replay as RP
from fight_harness import fight_app, run_fight, start
from map_fixture import MapApp, MapFixture, fixture_map
from present import Harness
from web_fight import dogs_fight


@pytest.fixture
def dogs(tmp_path) -> RP.ReplayData:
    return RP.ReplayData.load(dogs_fight(tmp_path / "dogs"))


@pytest.fixture
def alley(dogs) -> tuple[dict, list]:
    """The alley and the fixture fight's fighters on it (the last entry)."""
    state = dogs.states[-1]
    return state.defs.grid, state.scene()


def harness(grid: dict, chars: list | None = None, **kw) -> tuple[Harness, MapFixture]:
    p = MapFixture(grid, chars, **kw)
    return Harness(p, (100, 30)), p


def events_of(p: MapFixture, kind: type) -> list:
    return [e for e in p.got if isinstance(e, kind)]


# =========================================================================== the drawing free of Textual


def test_a_fresh_interpreter_draws_a_map(dogs):
    """Scenario "A fresh interpreter draws a map": fights.present.map draws alley.json with two fighters on it, a
    line per row, and no Textual module is loaded."""
    folder = dogs.folder
    code = textwrap.dedent(f"""
        import json, sys
        from pathlib import Path
        from fights.engine import resolve as R, session as S
        from fights.engine.state import Defs
        import fights.present.map as PM
        head = json.loads(Path({str(folder / "fight.commands")!r}).read_text(encoding="utf-8").splitlines()[0])
        grid = R.load_map(head["map"])
        sheets = {{i: R.load(p) for i, p in head["sheets"].items()}}
        state = S.state_from_record(head["opening"], Defs(sheets, R.library(), grid), S.COMMANDS)
        chars = [c for c in state.scene() if c["name"] in ("Aida Grassi", "Zoie Ross")]
        text = PM.map_text(grid, chars, tileset="dark")
        print(len(text.plain.split("\\n")), R.tall(grid), len(chars))
        print(sorted(m for m in sys.modules if m.startswith("textual")))
    """)
    env = {**os.environ}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True).stdout
    counts, mods = out.strip().splitlines()
    lines, rows, two = map(int, counts.split())
    assert lines == rows and two == 2
    assert mods == "[]"


def test_the_old_names_still_work():
    """Scenario "The old names still work": fights.ui.mapview's and fights.fight's names are fights.present.map's."""
    assert MV.map_text is PM.map_text
    assert MV.Viewport is PM.Viewport
    assert F.build_animation is PM.build_animation
    assert MV._mix is MD._mix  # a private name the tests read, too
    assert [b.key for b in MV.MapView.BINDINGS] == [b.key for b in PM.MAP_BINDINGS]


# =========================================================================== keys


def test_the_cursor_skips_what_isnt_shaded(alley):
    """Scenario "The cursor skips what isn't shaded"."""
    grid, _ = alley
    h, p = harness(grid)
    p.state.shade = {(3, 2), (4, 2), (6, 2)}
    p.state.cursor = (3, 2)
    h.press("right")
    assert p.state.cursor == (4, 2)
    h.press("right")
    assert p.state.cursor == (6, 2)
    h.press("right")
    assert p.state.cursor == (6, 2)  # none further: it stays


def test_one_level(alley):
    """Scenario "One level": `>` on the alley says so in a warning; the window doesn't move."""
    grid, _ = alley
    h, p = harness(grid)
    before = p.state.window.key()
    h.press("greater_than_sign")
    assert h.notifications == [("This map has one level", "warning")]
    assert p.state.window.key() == before


def test_up_a_level():
    """Scenario "Up a level": the loft's mezzanine shown, following off, the cursor on its nearest shaded cell."""
    grid = fixture_map("two_level_loft.json")
    h, p = harness(grid)
    s = p.state
    band = MD.level_rows(grid, 1)
    s.shade = {(2, 2), (8, 3), (4, band[0] + 2), (7, band[0] + 3)}
    s.cursor = (2, 2)
    assert s.level == 0
    h.press("greater_than_sign")
    assert s.level == 1 and s.follow is False
    assert s.cursor == (4, band[0] + 2)
    h.press("greater_than_sign")
    assert h.notifications == [("No level above the mezzanine", "information")]


def test_the_overview_and_back(alley):
    """Scenario "The overview and back": `z`, `right` twice, `z`: the overview's cursor two characters on, the
    window's corner back where it was."""
    grid, chars = alley
    h, p = harness(grid, chars)
    s = p.state
    corner = (s.window.x0, s.window.y0)
    h.press("z")
    assert s.overview and h.find("map").cell_width == 1
    start = s.ov_cursor
    cw = getattr(s.ov_scale, "cw", s.ov_scale)
    h.press("right", "right")
    assert s.ov_cursor == (min(MD.ov_size(grid)[0] - 1, start[0] + 2 * cw), start[1])
    h.press("z")
    assert not s.overview and (s.window.x0, s.window.y0) == corner
    assert h.find("map").cell_width == 2


def test_picking_a_cell(alley):
    """Scenario "Picking a cell": Enter on the shaded cell (5, 4) gives MapPicked with it."""
    grid, _ = alley
    h, p = harness(grid)
    p.state.shade, p.state.cursor = {(5, 4)}, (5, 4)
    h.press("enter")
    assert events_of(p, EV.MapPicked) == [EV.MapPicked("map", (5, 4))]


def test_esc_out_of_the_detail_view(alley):
    """Scenario "Esc out of the detail view": MapCleared."""
    grid, _ = alley
    h, p = harness(grid)
    h.press("escape")
    assert events_of(p, EV.MapCleared) == [EV.MapCleared("map")]


def test_esc_out_of_the_overview(alley):
    """Scenario "Esc out of the overview": the detail view back, no MapCleared."""
    grid, _ = alley
    h, p = harness(grid)
    h.press("z", "escape")
    assert not p.state.overview
    assert events_of(p, EV.MapCleared) == []


def test_a_key_the_map_doesnt_bind_goes_on(alley):
    """A key the map doesn't bind goes on to the presenter (here: nothing takes it, nothing happens)."""
    grid, _ = alley
    h, p = harness(grid)
    h.press("x")
    assert p.got == []


# =========================================================================== the mouse


def test_a_click_two_characters_a_cell(alley):
    """Scenario "A click two characters a cell": offset (4, 1), the window's corner (10, 0), a click at column 9,
    row 3 of the content is the cell (12, 2)."""
    grid, _ = alley
    h, p = harness(grid, window=(14, 12))
    s = p.state
    s.pad = (4, 1)
    s.window.x0, s.window.y0 = 10, 0
    assert s.cell_at(9, 3) == (12, 2)
    for action in ("down", "up"):  # a click at that place on the map's text
        h.map_mouse("map", action, 9, 3)
    assert events_of(p, EV.FighterClicked) == [EV.FighterClicked("map", (12, 2))]
    s.shade = {(12, 2)}
    for action in ("down", "up"):
        h.map_mouse("map", action, 9, 3)
    assert events_of(p, EV.MapPicked) == [EV.MapPicked("map", (12, 2))] and s.cursor == (12, 2)


def test_the_wheel_with_shift(alley):
    """Scenario "The wheel with shift": the window 3 columns right, following off."""
    grid, _ = alley
    h, p = harness(grid, window=(10, 6))
    s = p.state
    s.window.x0 = 0
    h.map_mouse("map", "wheel", 2, 2, direction=1, shift=True)
    assert s.window.x0 == MD.WHEEL and s.follow is False
    h.map_mouse("map", "wheel", 2, 2, direction=1)
    assert s.window.y0 == MD.WHEEL


def test_hovering_a_cell(alley):
    """Scenario "Hovering a cell": two moves within (7, 3), then onto (8, 3): CellHovered once for each."""
    grid, _ = alley
    h, p = harness(grid)
    s = p.state
    x0 = 2 * (7 - s.window.x0) + s.pad[0]
    y0 = 3 - s.window.y0 + s.pad[1]
    h.map_mouse("map", "move", x0, y0)
    h.map_mouse("map", "move", x0 + 1, y0)
    h.map_mouse("map", "move", x0 + 2, y0)
    assert events_of(p, EV.CellHovered) == [EV.CellHovered("map", (7, 3)), EV.CellHovered("map", (8, 3))]
    assert h.find("map").tooltip is not None
    h.map_mouse("map", "leave", 0, 0)  # off the map: the hovered cell and its tooltip go
    assert events_of(p, EV.CellHovered)[-1] == EV.CellHovered("map", None) and h.find("map").tooltip is None


def screen_of(h: Harness, p: MapFixture, cell: tuple[int, int]) -> tuple[int, int]:
    """The place on the map's text of map cell `cell`."""
    return h.map_place("map", cell)


def test_from_one_corner_to_the_other(alley):
    """Scenario "From one corner to the other": ZoneMarked with (2, 2) and (5, 4), no MapPicked."""
    grid, _ = alley
    h, p = harness(grid)
    p.state.drags = True
    p.state.shade = {(2, 2), (5, 4)}
    h.map_mouse("map", "down", *screen_of(h, p, (2, 2)))
    h.map_mouse("map", "up", *screen_of(h, p, (5, 4)))
    assert events_of(p, EV.ZoneMarked) == [EV.ZoneMarked("map", (2, 2), (5, 4))]
    assert events_of(p, EV.MapPicked) == []


def test_a_press_and_release_in_place(alley):
    """Scenario "A press and release in place": MapPicked with (3, 3), no ZoneMarked."""
    grid, _ = alley
    h, p = harness(grid)
    p.state.drags = True
    p.state.shade = {(3, 3)}
    at = screen_of(h, p, (3, 3))
    h.map_mouse("map", "down", *at)
    h.map_mouse("map", "up", *at)
    assert events_of(p, EV.MapPicked) == [EV.MapPicked("map", (3, 3))]
    assert events_of(p, EV.ZoneMarked) == []


# =========================================================================== motion and callouts


def test_a_motion_on_the_harnesss_clock(alley):
    """Scenario "A motion on the harness's clock": a motion of 0.15 seconds, the clock advanced by 0.2: MotionDone."""
    grid, chars = alley
    h, p = harness(grid, chars)
    frames = [MD.Frame(duration=0.05) for _ in range(3)]
    p.state.play(frames)
    assert p.state.playing and len(h.find("map").frames) == len(frames)
    assert [ms for _, ms in h.find("map").frames] == [50, 50, 50]
    h.advance(0.1)
    p.drain_maps()
    assert events_of(p, EV.MotionDone) == []
    h.advance(0.1)
    assert events_of(p, EV.MotionDone) == [EV.MotionDone("map")] and not p.state.playing


def test_a_key_during_a_motion_finishes_it_first(alley):
    """A key during a motion: MotionDone before the key is answered; held callouts go with the key."""
    grid, chars = alley
    h, p = harness(grid, chars)
    p.state.play([MD.Frame(duration=5.0)])
    h.press("escape")
    assert [type(e) for e in p.got] == [EV.MotionDone, EV.MapCleared]
    p.state.hold_callouts([("actor", (3, 3), "jab", "bold #ffffff")])
    assert p.state.held
    h.advance(MD.CALLOUT_HOLD + 0.01)
    assert p.state.held == ()


# =========================================================================== the Textual adapter


@pytest.mark.tui_fight
def test_a_map_in_textual(alley):
    """Scenario "A map in Textual": the adapter's MapView shows the presenter's text; `right` moves the cursor one
    shaded cell east in the presenter's MapState."""
    import asyncio

    from fights.ui.presenter_host import PresenterMap
    from tui import press, settled, until

    grid, chars = alley
    p = MapFixture(grid, chars)
    p.state.shade = {(5, 4), (6, 4), (8, 4)}
    p.state.home = (5, 4)
    app = MapApp(p)

    async def go():
        async with app.run_test(size=(100, 30)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            view = app.screen.query_one("#map", PresenterMap)
            assert view.has_focus and view.state is p.state and p.state.cursor == (5, 4)
            await press(pilot, "right")
            assert p.state.cursor == (6, 4)
            assert view.shown is not None and view.shown.text.plain == p.detail(None).plain

    asyncio.run(go())


# =========================================================================== the fog's drift (map-effects)


def _fight_on(tmp_path, make_char, **map_extra):
    """A fight of A and B on a small room (with `map_extra`: its fog), on the harness, not started yet."""
    room = tmp_path / "foggy.json"
    rows = ["#########", "#.......#", "#.......#", "#.......#", "#########"]
    legend = {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}}
    room.write_text(json.dumps({"name": "Yard", "rows": rows, "legend": legend, **map_extra}), encoding="utf-8")
    app = fight_app([make_char("A"), make_char("B")], "", None, map_path=str(room))
    app.dice = D.Scripted({"initiative:A": 1, "initiative:B": 1})
    return app


def _fog_timers(app) -> list:
    return [t for t in app.harness.timers if t.name.endswith(f":{MS.FOG}")]


def test_one_step_of_the_fog(tmp_path, make_char):
    """Scenario "One step": a fight on a foggy map, its timers stepped by one second: the phase is 0.4, the pane
    redrawn."""
    app = _fight_on(tmp_path, make_char, fog={"density": 0.6})

    async def test(app, pilot):
        await start(app, pilot)
        view = app.part("map")
        before = list(view.text.spans)
        assert view.fog_phase == 0 and len(_fog_timers(app)) == 1
        pilot.harness.advance(MS.FOG_TICK_S)
        assert view.fog_phase == pytest.approx(MS.FOG_STEP) == pytest.approx(0.4)
        assert list(view.text.spans) != before  # drawn again, the fog moved
        assert len(_fog_timers(app)) == 1  # and the clock goes on

    run_fight(app, test)


def test_no_fog_no_timer(tmp_path, make_char):
    """Scenario "No fog, no timer": a fight on a map without fog starts no fog timer."""
    app = _fight_on(tmp_path, make_char)

    async def test(app, pilot):
        await start(app, pilot)
        assert _fog_timers(app) == []
        assert app.part("map").fog_phase == 0

    run_fight(app, test)


def test_a_long_flight_plays_whole(alley):
    """Scenario "A long flight plays whole": the motion's clock started again once its frames are drawn (the web's
    host draws them before sending): the motion ends its whole length after that, not after play().
    """
    grid, chars = alley
    h, p = harness(grid, chars)
    p.state.whole_motion = True
    p.state.play([MD.Frame(duration=0.05) for _ in range(3)])
    h.advance(0.1)  # drawing the frames took this long
    p.state.clock_from_now()
    h.advance(0.1)
    p.drain_maps()
    assert events_of(p, EV.MotionDone) == [] and p.state.playing
    h.advance(0.06)
    assert events_of(p, EV.MotionDone) == [EV.MotionDone("map")]
