"""The map on the web host (web-mapview, web-shell and web-replay specs): a map's cells patched by cell, `play` and
the server's clock, the held callouts, the mouse on a map's text, and the replay viewer's interactive map.

Every test runs the replay of tests/web_fight.py's fight (Dogs in the Alley, four entries) in a host Session whose
timers run on a loop of the test's own (advanced with `wait()`). The browser test carries `web` and is skipped when
no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import asyncio
import dataclasses
import json

import pytest

from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present.map import draw as MD
from fights.present.map import state as MS
from fights.web import host as H
from fights.web import replay as RP
from map_fixture import MapFixture, MapProgram, fixture_map
from present import Harness
from web_browser import cell_box, cell_on, frames, key_window, serving, settled, window_of
from web_fight import ENTRIES, dogs_fight
from web_tree import node, ops_of, words

SIZE = (160, 45)
MAP = RP.MAP_ID
PANE = "map"  # the map's pane


@pytest.fixture
def data(tmp_path) -> RP.ReplayData:
    return RP.ReplayData.load(dogs_fight(tmp_path / "dogs"))


@pytest.fixture
def loop():
    lp = asyncio.new_event_loop()
    yield lp
    lp.close()


def session(data, loop, entry: int) -> H.Session:
    s = H.Session(RP.ReplayProgram(data), SIZE, loop=loop)
    s.presenter.show(entry)
    s.view_message()
    return s


def wait(loop, seconds: float) -> None:
    loop.run_until_complete(asyncio.sleep(seconds))


def key(s: H.Session, name: str) -> dict:
    return s.handle({"type": "key", "key": name})


def spy(s: H.Session) -> list:
    """The map events the presenter gets from now on."""
    got: list = []
    real = s.presenter.on_map

    def on_map(event):
        got.append(event)
        real(event)

    s.presenter.on_map = on_map
    return got


def mouse(s: H.Session, action: str, cell: tuple[int, int] | None, mid: str = MAP, **kw) -> dict:
    """A `map` message about a cell of map `mid` (None: no cell under the mouse)."""
    at = {} if cell is None else {"x": cell[0], "y": cell[1]}
    return s.handle({"type": "map", "id": mid, "action": action, **at, **kw})


def by_name(chars, name):
    return next(c for c in chars if c["name"] == name)


def header(s: H.Session) -> str:
    return words(next(n for n in s.view_message()["screens"][-1]["root"]["c"] if n["k"] == "Header"))


# =========================================================================== a map's cells and the protocol


def test_one_cell_moved(data, loop):
    """Scenario "One cell moved" (the host's side): the client says the cursor is one cell further on: no cell of the
    map in the patch, only the pane's subtitle."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    before = m.cursor
    assert s.presenter.focused == MAP and before is not None
    patch = mouse(s, "cursor", Harness.next_shaded(m, 1, 0))
    assert m.cursor != before and m.cursor[1] == before[1]
    assert not any(op["op"] == "cells" for op in ops_of(patch, MAP))
    assert [list(op["f"]) for op in ops_of(patch, PANE)] == [["sub"]]
    assert ops_of(patch, PANE)[0]["f"]["sub"] == "go to " + R.fmt_cell(m.cursor)


def test_a_cursor_that_cant_be_there(data, loop):
    """Scenario "The cursor told": a cell that isn't shaded is dropped, and the host's own sent back with a new number."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    before, placed = m.cursor, node(s.resend(), MAP)["cursor"][0]
    patch = mouse(s, "cursor", (0, 0))
    assert m.cursor == before
    (sent,) = [op["f"]["cursor"] for op in ops_of(patch, MAP) if "cursor" in op.get("f", {})]
    assert sent[1:] == list(before) and sent[0] > placed


def test_a_key_before_the_focus(data, loop):
    """Scenario "A key before the focus" (the host's side): `right` sent before the client knew the map had the focus
    goes back to it as a `map_key`; the cursor waits for the client's word. A zoom key too, whatever has the focus."""
    s = session(data, loop, 3)
    key(s, "m")
    before = s.presenter.maps[MAP].cursor
    key(s, "right")
    assert s.take_plays() == [{"type": "map_key", "id": MAP, "key": "right"}]
    assert s.presenter.maps[MAP].cursor == before
    key(s, "escape")
    key(s, "ctrl+plus")
    assert s.take_plays() == [{"type": "map_key", "id": MAP, "key": "ctrl+plus"}]


def test_a_step_east(data, loop):
    """Scenario "A step east": Zoie's two cells east as one `play` whose frames change only the cells she leaves and
    enters, MOVE_STEP each; MotionDone once the session's clock passes the total."""
    s = session(data, loop, 1)
    got = spy(s)
    zoie_from = R.position(by_name(data.states[1].scene(), "Zoie Ross"))
    zoie_to = R.position(by_name(data.states[2].scene(), "Zoie Ross"))
    assert zoie_to == (zoie_from[0] + 2, zoie_from[1])
    key(s, "right")
    plays = s.take_plays()
    assert [p["type"] for p in plays] == ["play"] and plays[0]["id"] == MAP
    path = {(zoie_from[0] + i, zoie_from[1]) for i in range(3)}
    for f in plays[0]["frames"]:
        assert f["ms"] == round(MD.MOVE_STEP * 1000)
        assert {(x, y) for x, y, *_ in f["cells"]} <= path
    assert len(plays[0]["frames"]) == 2
    assert not any(isinstance(e, EV.MotionDone) for e in got)
    wait(loop, 2 * MD.MOVE_STEP + 0.05)
    assert any(isinstance(e, EV.MotionDone) for e in got)
    assert not s.presenter.maps[MAP].playing


def test_the_last_frame_stays_until_the_next_patch(data, loop):
    """A `play` has no after-cells: the client keeps the last frame (the cells drawn when it started held the turn
    just played's selection, a frame of it again before the next turn's); the patch the motion's end brings holds
    every cell that differs from the last frame, so the client's map ends as the server's."""
    s = session(data, loop, 1)
    held = [list(row) for row in node(s.view_message()["screens"][-1]["root"], MAP)["cells"]]
    key(s, "right")
    [play] = s.take_plays()
    assert play["after"] == []
    for f in play["frames"]:  # the client paints the frames
        for x, y, *cell in f["cells"]:
            held[y][x] = cell
    wait(loop, 2 * MD.MOVE_STEP + 0.05)  # MotionDone on the session's clock
    patch = s.frame()
    for op in ops_of(patch, MAP):
        for x, y, *cell in op.get("cells", ()):
            held[y][x] = cell
    assert held == node(s.view_message()["screens"][-1]["root"], MAP)["cells"]


def test_a_key_cuts_it_short(data, loop):
    """Scenario "A key cuts it short": a key during the frames: MotionDone first, and the next patch holds the
    after-cells (every cell the frames touched)."""
    s = session(data, loop, 1)
    got = spy(s)
    key(s, "right")
    touched = {(x, y) for f in s.take_plays()[0]["frames"] for x, y, *_ in f["cells"]}
    seen_before_key: list = []
    real_key = s.key

    def keyed(name):
        seen_before_key.extend(got)
        real_key(name)

    s.key = keyed
    patch = key(s, "x")
    assert any(isinstance(e, EV.MotionDone) for e in seen_before_key)
    assert touched <= {(x, y) for op in ops_of(patch, MAP) for x, y, *_ in op.get("cells", ())}


def client_session(data, loop, monkeypatch) -> tuple[H.Session, list, list]:
    """A session with a client to send to, entry 1's walk made a 780 ms motion: (session, sent, map events)."""
    monkeypatch.setattr(MD, "MOVE_STEP", 0.39)  # two steps: 780 ms
    s = session(data, loop, 1)
    sent: list = []
    s.send = sent.append
    return s, sent, spy(s)


def test_the_client_ends_the_motion(data, loop, monkeypatch):
    """Scenario "The client ends the motion": past the frames' 780 ms with no `played` the motion still plays; the
    client's `played` with its number ends it (MotionDone), and the patch after holds the real cells."""
    s, _, got = client_session(data, loop, monkeypatch)
    key(s, "right")
    [play] = s.take_plays()
    m = s.presenter.maps[MAP]
    assert play["motion"] == m.motion and sum(f["ms"] for f in play["frames"]) == 780
    assert m.host_paced
    wait(loop, 0.85)
    assert m.playing and not any(isinstance(e, EV.MotionDone) for e in got)
    held = [list(row) for row in node(s.view_message()["screens"][-1]["root"], MAP)["cells"]]
    patch = s.handle({"type": "played", "id": MAP, "motion": play["motion"]})
    assert [e for e in got if isinstance(e, EV.MotionDone)] and not m.playing
    for op in ops_of(patch, MAP):
        for x, y, *cell in op.get("cells", ()):
            held[y][x] = cell
    assert held == node(s.view_message()["screens"][-1]["root"], MAP)["cells"]


def test_a_stale_report(data, loop, monkeypatch):
    """Scenario "A stale report": `played` for a motion a key already ended does nothing; the one playing goes on."""
    s, _, got = client_session(data, loop, monkeypatch)
    key(s, "right")
    [first] = s.take_plays()
    key(s, "x")  # a key ends the first motion (MotionDone)
    key(s, "right")  # entry 3: no motion
    key(s, "right")  # entry 4: the next motion plays
    m = s.presenter.maps[MAP]
    done = sum(isinstance(e, EV.MotionDone) for e in got)
    assert done >= 1 and m.playing and m.motion != first["motion"]
    s.handle({"type": "played", "id": MAP, "motion": first["motion"]})
    assert sum(isinstance(e, EV.MotionDone) for e in got) == done and m.playing
    s.handle({"type": "played", "id": MAP, "motion": m.motion})
    assert sum(isinstance(e, EV.MotionDone) for e in got) == done + 1 and not m.playing


def test_the_fallback_for_a_silent_tab(data, loop, monkeypatch):
    """Scenario "The fallback for a silent tab": a motion never reported ends at the frames' total plus
    MOTION_SLACK, counted from when the frames were drawn."""
    s, _, got = client_session(data, loop, monkeypatch)
    times: list[float] = []
    real = s.presenter.maps[MAP].set_timer

    def timer(seconds, kind):
        times.append(seconds)
        return real(seconds, kind)

    s.presenter.maps[MAP].set_timer = timer
    key(s, "right")
    assert times[-1] == pytest.approx(0.78 + MS.MOTION_SLACK)  # the fallback, started again as the frames go out
    wait(loop, 0.78)  # the frames' end: the whole slack is left for a loaded machine
    assert s.presenter.maps[MAP].playing
    wait(loop, MS.MOTION_SLACK + 0.1)
    assert any(isinstance(e, EV.MotionDone) for e in got) and not s.presenter.maps[MAP].playing


def test_callouts_held_then_gone(data, loop):
    """Scenario "Callouts held, then gone": a "hit" callout held; past CALLOUT_HOLD a patch takes it off the node."""
    s = H.Session(RP.ReplayProgram(data), SIZE, loop=loop)
    s.set_layers(on=True)
    s.presenter.show(4)
    s.view_message()
    m = s.presenter.maps[MAP]
    aida = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    m.hold_callouts([("target", aida, "hit", "bold #ff6b6b")])
    (calls,) = [op["f"]["calls"] for op in ops_of(s.frame(), MAP) if "calls" in op.get("f", {})]
    assert [c[:3] for c in calls] == [[*aida, "hit"]]
    sent: list = []
    s.send = sent.append
    wait(loop, MD.CALLOUT_HOLD + 0.05)
    assert m.held == ()
    assert sent and not node(s.resend(), MAP)["calls"]


def test_the_protocol_is_2(data, loop):
    version = session(data, loop, 4).view_message()["version"]
    assert version == H.PROTOCOL and tuple(map(int, version.split("."))) >= (2, 0)


def fixture_session() -> tuple[H.Session, MapFixture]:
    """The map fixture (the alley through a 30x12 window) in a host session."""
    p = MapFixture(fixture_map("alley.json"))
    s = H.Session(MapProgram(p), (80, 20))
    s.view_message()
    return s, p


def test_a_click_on_a_cell():
    """Scenario "A click through the window" (the host's side): the press and the release on the cell the client found
    under the mouse reach the presenter as that cell; one off the map's cells names none."""
    s, p = fixture_session()
    mouse(s, "down", (12, 2), "map")
    mouse(s, "up", (12, 2), "map")
    clicked = lambda: [e.cell for e in p.got if isinstance(e, (EV.FighterClicked, EV.MapPicked))]  # noqa: E731  read after each click
    assert clicked() == [(12, 2)]
    mouse(s, "down", None, "map")
    mouse(s, "up", None, "map")
    assert clicked() == [(12, 2)]


def test_hovering_a_cell():
    """Scenario "Hovering a cell": the mouse moves twice within the cell (7, 3), then onto (8, 3): the presenter gets
    CellHovered for (7, 3) once and then for (8, 3)."""
    s, p = fixture_session()
    for cell in ((7, 3), (7, 3), (8, 3)):
        mouse(s, "move", cell, "map")
    assert [e.cell for e in p.got if isinstance(e, EV.CellHovered)] == [(7, 3), (8, 3)]
    mouse(s, "leave", None, "map")
    assert [e.cell for e in p.got if isinstance(e, EV.CellHovered)][-1] is None


# =========================================================================== the replay viewer's map


def test_into_the_map_and_out(data, loop):
    """Scenario "Into the map and out": `m`, the cursor one shaded cell east (still entry 3), Esc, `left`: entry 2."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    start = m.cursor
    east = min((c for c in m.shade if c[1] == start[1] and c[0] > start[0]), default=start)
    n = node(s.resend(), MAP)
    assert n["view_keys"]["right"] == "step(1,0)" and n["cursor"][1:] == list(start) and list(east) in n["shade"]
    mouse(s, "cursor", east)
    assert m.cursor == east != start
    assert f"entry 3 of {ENTRIES}" in header(s)
    key(s, "escape")
    assert s.presenter.focused is None and m.cursor is None
    key(s, "left")
    assert f"entry 2 of {ENTRIES}" in header(s)


def test_home_and_end_step_with_the_map_focused(data, loop):
    s = session(data, loop, 3)
    key(s, "m")
    key(s, "home")
    assert s.presenter.entry == 0
    key(s, "end")
    assert s.presenter.entry == ENTRIES


def test_hovering_a_fighter(data, loop):
    """Scenario "Hovering a fighter": the mouse onto Aida's cell: the map's tooltip holds describe_cell()'s words."""
    s = session(data, loop, 4)
    chars = data.states[4].scene()
    aida = R.position(by_name(chars, "Aida Grassi"))
    patch = mouse(s, "move", aida)
    said = s.presenter.describe(chars, aida)
    assert "Aida Grassi" in said
    tip = next(op["f"]["tip"] for op in ops_of(patch, MAP) if op["op"] == "set" and "tip" in op["f"])
    assert tip[:2] == list(aida)  # the cell the words are about: the client shows them only while the mouse is on it
    assert all(part in tip[2] for part in said.split("\n"))
    patch = mouse(s, "leave", None)
    assert [op["f"]["tip"] for op in ops_of(patch, MAP) if "tip" in op.get("f", {})] == [None]


def test_aidas_step(data, loop):
    """Scenario "Aida's step": at entry 3, `right`: a `play` whose frames walk Aida one cell east; entry 4 of 4."""
    s = session(data, loop, 3)
    key(s, "right")
    plays = s.take_plays()
    assert len(plays) == 1 and plays[0]["id"] == MAP
    a = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    b = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    assert b == (a[0] + 1, a[1])
    assert {(x, y) for f in plays[0]["frames"] for x, y, *_ in f["cells"]} <= {a, b}
    assert f"entry {ENTRIES} of {ENTRIES}" in header(s)


def test_back_is_not_animated(data, loop):
    """Scenario "Back is not animated": at entry 4, `left`: no `play`, the patch moves Aida back one cell."""
    s = session(data, loop, 4)
    patch = key(s, "left")
    assert s.take_plays() == []
    a = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    b = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    assert {a, b} <= {(x, y) for op in ops_of(patch, MAP) for x, y, *_ in op.get("cells", ())}


# =========================================================================== the browser


@pytest.mark.web
def test_the_same_characters_as_the_canvas(chromium, data):
    """gpu-mosaic: the same `fire` at 350 ms and the same settled `pool`, through the WebGL2 mosaic and the canvas's, at
    zoom 1 and 3, are the same kind of character in 98% of the places either drew (`window.__fights.compareMosaics`).
    Skipped where this Chromium has no GPU path to compare (no WebGL2, or a software renderer)."""
    from fights.web import server as SV

    with serving(SV.Server(lambda: RP.ReplayProgram(data)).app()) as url:
        page = chromium.new_page(viewport={"width": 800, "height": 600})
        page.goto(url + "?perf")
        page.wait_for_function("window.__fights && window.__fights.compareMosaics", timeout=15000)
        compared = page.evaluate("window.__fights.compareMosaics()")
    if compared is None:
        pytest.skip("no WebGL2 path in this Chromium")
    assert len(compared) == 6  # noqa: PLR2004  fire, a pool and settled gore marks (gore-effects), at two zooms
    for c in compared:
        assert c["chars"] > 0, c["what"]
        assert c["sameKind"] >= 0.98, c["what"]


@pytest.mark.web
def test_the_map_in_the_browser(chromium, data, loop):
    """In Chromium: `m` focuses the map, `right` moves its cursor, a hover shows the tooltip, Esc gives the keys
    back, `right` onto Aida's step paints its animation's frames, and the header reads entry 4 of 4."""
    from fights.web import server as SV

    aida = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    with serving(SV.Server(lambda: RP.ReplayProgram(data)).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.keyboard.press("ArrowLeft")  # entry 3: Aida's turn
        page.wait_for_function("document.querySelector('.k-header').textContent.includes('entry 3 of')")
        page.keyboard.press("m")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('[data-id=map]').textContent.includes('go to')")
        page.mouse.move(*cell_on(page, aida, MAP))
        page.wait_for_selector(".tooltip", timeout=15000)
        assert "Aida Grassi" in page.inner_text(".tooltip")
        page.keyboard.press("Escape")
        page.mouse.move(1, 1)
        page.wait_for_selector(".tooltip", state="detached", timeout=15000)
        page.keyboard.press("ArrowRight")
        page.wait_for_function("window.__fights.frames.length >= 1", timeout=15000)
        page.wait_for_function("document.querySelector('.k-header').textContent.includes('entry 4 of 4')")


# =========================================================================== ground layers (web-ground-layers)


def layered_fight(tmp_path, *extra: str, layers: bool = True, fog: float | None = None) -> H.Session:
    """The web fight of tests/test_web_fight.py on the alley (with `fog` of that density), its hello's `layers`."""
    import json

    import test_web_fight as WF
    from fights.present.fight.screen import FightProgram

    args: tuple[str, ...] = extra
    if fog is not None:
        grid = json.loads((R.MAPS_PATH / "alley.json").read_text(encoding="utf-8"))
        grid["fog"] = {"density": fog}
        path = tmp_path / "foggy.json"
        path.write_text(json.dumps(grid), encoding="utf-8")
        args = ("--map", str(path), *extra)
    s = H.Session(FightProgram(WF.setup_of(tmp_path, *args)), SIZE)
    s.set_layers(on=layers)
    return s


def with_marks(s: H.Session, *marks: dict) -> None:
    """The fight's state given `marks` (engine cells), none of them fresh, the map drawn again."""
    fp = s.presenter
    fp.session.state = fp.session.state.replace(marks=tuple(marks))
    fp.session.history.clear()  # as a resumed fight's: the marks were there before any change shown (fresh 0)
    fp.board.refresh_map()


def heads(lying: list) -> list:
    """Lying entries without their soil and material (fighter-soil, gore-effects): cell, key, side."""
    return [list(e[:4]) for e in lying]


def map_node(s: H.Session) -> dict:
    """The fight map's node in a whole view."""
    return node(s.resend(), "map")


def looks(cells: list) -> list:
    """Map cells without the FLOOR, LABEL, SOLID, CONTROL and ACTOR flags (which Textual has no use for)."""
    from fights.web import spans as SP

    return [
        [[g, fg, bg, flags & ~(SP.FLOOR | SP.LABEL | SP.SOLID | SP.CONTROL | SP.ACTOR)] for g, fg, bg, flags in row]
        for row in cells
    ]


def test_layers_leave_the_marks_out_of_the_cells(tmp_path, monkeypatch):
    """Scenario "Layers leave the marks out of the cells": a fight on the alley with fog of density 0.5 and a pool
    at 7,7, for a `layers` session: its map cells equal Textual's drawing of the map with no marks, no fog and no light
    (web-dynamic-lighting: the alley's lamps are the client's to draw), and the fog's clock doesn't run."""
    s = layered_fight(tmp_path, fog=0.5)
    with_marks(s, {"at": (7, 7), "kind": "pool", "seed": 5})
    fp = s.presenter
    layered = map_node(s)
    assert fp.maps["map"].fog_timer is None
    assert layered["fog"] == {"density": 0.5, "color": MD.FOG_COLOR}
    monkeypatch.setattr(type(fp.board), "map_fog", lambda _self: None)
    monkeypatch.setattr(MD, "light_map", lambda *_a, **_k: {})
    s.set_layers(on=False)  # Textual's drawing of the map, with no marks, no fog and no light
    with_marks(s)
    plain = map_node(s)
    assert "ground" not in plain
    # wet-surfaces: a layers client gets the alley's puddle drawn as the floor under it, the film its own
    wet = {tuple(c) for k in ("water", "oil") for c in layered["wet"][k]}
    assert wet
    dry = lambda cells: [[c for x, c in enumerate(row) if (x, y) not in wet] for y, row in enumerate(cells)]  # noqa: E731
    assert looks(dry(layered["cells"])) == looks(dry(plain["cells"]))


def test_the_fields(tmp_path):
    """Scenario "The fields": a `layers` session showing a drip at 4,3 with dir [1, 0]: `ground` holds
    [4, 3, "drip", seed, 1, 0, -1, -1, 0, "", {}] (not fresh: no turn made it) and the cell holds no tint; bare floor cells carry FLOOR, the fighters' don't; the living fighters' cells, and only theirs, carry SOLID (their
    figures are drawn over the floor's marks)."""
    from fights.web import spans as SP

    s = layered_fight(tmp_path)
    fp = s.presenter
    with_marks(s)
    bare = map_node(s)["cells"]
    with_marks(s, {"at": (4, 3), "kind": "drip", "seed": 77, "dir": (1, 0)})
    n = map_node(s)
    assert n["ground"] == [[4, 3, "drip", 77, 1, 0, -1, -1, 0, "", {}]]  # gore-effects: no gore fields
    assert n["round"] == MK.round_of(fp.session.state) and n["fresh_from"] == 1  # stacking-marks: no change made it
    with_marks(s, {"at": (4, 3), "kind": "drip", "seed": 77, "dir": (1, 0), "blood": "#0d5a0d"})
    assert map_node(s)["ground"] == [[4, 3, "drip", 77, 1, 0, -1, -1, 0, "#0d5a0d", {}]]  # "Their own colour on the wire"
    with_marks(s, {"at": (4, 3), "kind": "drip", "seed": 77, "dir": (1, 0)})
    assert n["cells"][3][4] == bare[3][4]
    assert n["mark_style"] == {"opacity": 0.65, "blood": "#6a0d0d", "scorch": "#060403", "paths": MD.PATH_COLORS}
    assert n["fog"] is None
    assert n["raised"] and all(R.blocking(fp.grid, (x, y)) for x, y in n["raised"])
    living = {tuple(R.position(c)) for c in fp.chars if R.on_grid(c)}
    assert {tuple(c[:2]) for c in n["living"]} == living
    flags = {(x, y): cell[3] for y, row in enumerate(n["cells"]) for x, cell in enumerate(row)}
    assert any(f & SP.FLOOR for f in flags.values())
    assert all(not flags[c] & SP.FLOOR for c in living if c in flags)
    assert all(flags[c] & SP.LABEL for c in living if c in flags)  # a label: the one a lying fighter turns
    assert not any(f & SP.LABEL and f & SP.FLOOR for f in flags.values())
    assert {c for c, f in flags.items() if f & SP.SOLID} == {c for c in living if c in flags}


def test_an_old_client(tmp_path):
    """Scenario "An old client": a session whose hello has no `layers`: the map node has no `ground` and its cells
    hold the drip's tint."""
    s = layered_fight(tmp_path, layers=False)
    with_marks(s)
    bare = map_node(s)
    with_marks(s, {"at": (4, 3), "kind": "drip", "seed": 77, "dir": (1, 0)})
    n = map_node(s)
    assert not {"ground", "raised", "living", "lying", "fog", "mark_style", "paths"} & set(n)
    x, y = node_cell(s, (4, 3))
    assert n["cells"][y][x] != bare["cells"][y][x]
    assert not any(cell[3] & 16 for row in n["cells"] for cell in row)  # noqa: PLR2004  FLOOR


def test_the_walk_plays_first(tmp_path):
    """Scenario "The walk plays first": a bleeding fighter's move in a `layers` session: the patch with the `play`
    holds no `ground` change or `ground` op; the patch the motion's end brings appends the new drips (a `ground` op:
    the ground before is a prefix of the new one)."""
    s = layered_fight(tmp_path, "--callouts", "off")
    s.view_message()
    fp = s.presenter
    actor = R.fid(fp.actor)
    fp.session.state = fp.session.state.with_status(
        actor, {**fp.session.state.fighters[actor], "conditions": {"bleeding": [3]}}
    )
    fp.board.refresh_map()
    fp.action_id = "back_off"
    fp.actions.rebuild_actions()
    patch = key(s, "x")
    assert [p["id"] for p in s.take_plays() if p["type"] == "play"] == ["map"]
    assert not any("ground" in op.get("f", {}) or op["op"] == "ground" for op in ops_of(patch, "map"))
    assert any(m["kind"] == "drip" for m in fp.session.state.marks)  # the state has them already
    fp.maps["map"].on_timer("motion")  # the motion's end
    fp.drain_maps()
    end = s.frame()
    assert not any("ground" in op.get("f", {}) for op in ops_of(end, "map"))
    added = [op["add"] for op in ops_of(end, "map") if op["op"] == "ground"]
    assert added and any(g[2] == "drip" for g in added[0])


def bleeding_back_off(s: H.Session, *, bleeding: bool = True) -> dict:
    """The actor (bleeding, unless not) backs off: the map node the client holds after the motion's end."""
    fp = s.presenter
    actor = R.fid(fp.actor)
    if bleeding:
        fp.session.state = fp.session.state.with_status(
            actor, {**fp.session.state.fighters[actor], "conditions": {"bleeding": [3]}}
        )
    fp.board.refresh_map()
    fp.action_id = "back_off"
    fp.actions.rebuild_actions()
    key(s, "x")
    s.take_plays()
    fp.maps["map"].on_timer("motion")  # the motion's end
    fp.drain_maps()
    s.frame()  # the motion's end: its marks sent
    return node(s.resend(), "map")  # what the client holds now


def test_fresh_marks(tmp_path):
    """Scenario "Fresh marks": a fight with a pool on the ground plays a bleeding fighter's move whose drips land in
    the window: the pool first, the new marks last, `fresh_from` the index of the first new one."""
    s = layered_fight(tmp_path, "--callouts", "off")
    s.view_message()
    with_marks(s, {"at": (12, 8), "kind": "pool", "seed": 5})
    n = bleeding_back_off(s)
    ground, start = n["ground"], n["fresh_from"]
    assert [g[2] for g in ground[:start]] == ["pool"]
    assert len(ground) > start and "drip" in {g[2] for g in ground[start:]}  # the walk's (and the bleed's blood)


def test_the_round_on_the_wire(tmp_path):
    """Scenario "The round on the wire": a fight in round 4 whose pool was made in round 2: the node's `round` is 4
    and the pool's entry carries 2 as its 9th element."""
    s = layered_fight(tmp_path)
    fp = s.presenter
    fp.session.state = fp.session.state.replace(scenario={"round": 4})
    with_marks(s, {"at": (7, 7), "kind": "pool", "seed": 5, "round": 2})
    n = map_node(s)
    assert n["round"] == 4  # noqa: PLR2004  the scenario's round
    assert [g[8] for g in n["ground"]] == [2]


def with_drips(tmp_path, count: int) -> H.Session:
    """A `layers` session whose level holds `count` drips, the view sent."""
    s = layered_fight(tmp_path)
    grid = s.presenter.grid
    floor = [c for c in grid["cells"] if not R.blocking(grid, c)]
    with_marks(s, *({"at": floor[i % len(floor)], "kind": "drip", "seed": i, "dir": (1, 0)} for i in range(count)))
    s.view_message()
    return s


def test_a_turn_appends(tmp_path):
    """Scenario "A turn appends": a level holding 300 marks gets a `spray`: the patch holds a `ground` op
    adding one entry, and no `set` of `ground`."""
    s = with_drips(tmp_path, 300)
    fp = s.presenter
    assert len(map_node(s)["ground"]) >= 300  # noqa: PLR2004  the scenario's marks (and the spill round them)
    s.view_message()
    spray = {"at": (5, 4), "kind": "spray", "seed": 999, "dir": (1, 0), "round": 0}
    fp.session.state = fp.session.state.replace(marks=(*fp.session.state.marks, spray))
    fp.board.refresh_map()
    ops = ops_of(s.frame(), "map")
    assert not any("ground" in op.get("f", {}) for op in ops)
    (op,) = [op for op in ops if op["op"] == "ground"]
    assert len(op["add"]) == 1 and op["add"][0][2] == "spray"


def test_an_undo_sends_it_whole(tmp_path):
    """Scenario "An undo sends it whole": a turn that made marks is undone: the patch sets the node's `ground` whole,
    without them."""
    s = layered_fight(tmp_path, "--callouts", "off")
    s.view_message()
    with_marks(s, {"at": (12, 8), "kind": "pool", "seed": 5})
    n = bleeding_back_off(s)
    assert any(g[2] == "drip" for g in n["ground"])
    s.view_message()
    s.presenter.action_undo()
    s.presenter.drain_maps()
    ops = ops_of(s.frame(), "map")
    assert not any(op["op"] == "ground" for op in ops)
    sets = [op["f"]["ground"] for op in ops if "ground" in op.get("f", {})]
    assert sets and [g[2] for g in sets[-1]] == ["pool"]


def test_the_replay_map_carries_its_ground(data, loop):
    """The replay viewer's map in a `layers` session carries the entry's marks as `ground`; without, it has none."""
    s = H.Session(RP.ReplayProgram(data), SIZE, loop=loop)
    s.set_layers(on=True)
    s.presenter.show(3)
    n = node(s.resend(), MAP)
    assert isinstance(n["ground"], list) and "raised" in n and "mark_style" in n
    s.set_layers(on=False)
    assert "ground" not in node(s.resend(), MAP)


PIXELS_JS = """([x0, y0, x1, y1]) => {
  const c = document.querySelector('canvas[data-map=map]');
  const k = c.width / c.getBoundingClientRect().width;  // device pixels a CSS pixel
  const [l, t] = [Math.round(x0 * k), Math.round(y0 * k)];
  return Array.from(c.getContext('2d').getImageData(l, t, Math.round(x1 * k) - l, Math.round(y1 * k) - t).data);
}"""
# PIXELS_JS's pixels as a digest (their count and a 32-bit FNV-1a hash), read in the page: one small answer a frame
DIGEST_JS = f"""(box) => {{
  const d = ({PIXELS_JS})(box);
  let h = 0x811c9dc5;
  for (const v of d) h = Math.imul(h ^ v, 0x01000193);
  return [d.length, h >>> 0];
}}"""


@pytest.mark.web
def test_a_walk_on_pools_in_chromium(chromium, tmp_path):
    """Scenarios "Marks at the first draw" and "Drawn again after a motion", in Chromium: a fight whose state has pools
    round the actor is drawn at once (a canvas not sized yet doesn't throw on the marks), and after a walk the map
    drawn again from its node's cells (the box resized) shows what the frames left, not the cells before the walk."""
    import test_web_fight as WF
    from fights.web import server as SV

    made = layered_fight(tmp_path, "--callouts", "off", "--place", "Zoie Ross=6,6", "--place", "Aida Grassi=9,6")
    fp = made.presenter
    pools = [
        {"at": (6 + dx, 6 + dy), "kind": "pool", "seed": 5 + 7 * dx + dy} for dx in (-1, 0, 1) for dy in (-1, 0, 1)
    ]
    fp.session.state = fp.session.state.replace(marks=tuple(pools))
    server = SV.Server(lambda: made.program)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        errors: list = []
        page.on("pageerror", lambda e: errors.append(e))
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        s = next(iter(server.sessions.by_id.values()))
        fp = s.presenter
        m = fp.maps["map"]

        page.wait_for_function("document.querySelector('canvas[data-map=map]').width > 0", timeout=15000)
        frames(page)
        assert not errors
        fp.dest = (6, 9)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        WF.poll(page, lambda: R.position(fp.chars[0]) == (6, 9) or R.position(fp.chars[1]) == (6, 9))
        page.wait_for_function("window.__fights.frames.length >= 3", timeout=15000)
        WF.poll(page, lambda: not m.playing)
        _, _, w, h = cell_box(page, (0, 0))
        cols, rows = window_of(page)[0][2:]
        whole = [0, 0, min(cols, 13) * w, rows * h]
        drawn = settled(page, lambda: page.evaluate(DIGEST_JS, whole))  # the motion's last frame and its marks
        width = "document.querySelector('canvas[data-map=map]').parentElement.getBoundingClientRect().width"
        before = page.evaluate(width)
        page.evaluate("document.querySelector('canvas[data-map=map]').parentElement.style.width = 'calc(100% - 30px)'")
        page.wait_for_function(f"{width} !== {before}", timeout=15000)  # the box resized: the map drawn again
        assert settled(page, lambda: page.evaluate(DIGEST_JS, whole)) == drawn
        assert not errors


@pytest.mark.web
def test_the_fog_in_chromium(chromium, tmp_path):
    """Scenarios "It drifts" and "Clicks go through": a foggy map in Chromium (the client's hello has `layers`): its
    fog canvas changes with no message to or from the server, and a press on a fogged cell south of the actor reaches
    the map (the destination)."""
    import test_web_fight as WF
    from fights.web import server as SV

    made = layered_fight(tmp_path, "--motion", "off", "--callouts", "off", fog=0.6, layers=False)
    server = SV.Server(lambda: made.program)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        s = next(iter(server.sessions.by_id.values()))
        assert s.layers
        frames(page, 10)  # the fog layer drawing on its own clock
        shot = "document.querySelector('canvas.fog').toDataURL()"
        count = "window.__fights.patches + window.__fights.views"
        used, seen = s.used, page.evaluate(count)
        page.evaluate(f"window.fogBefore = {shot}")
        page.wait_for_function(f"{shot} !== window.fogBefore", timeout=15000)  # it drifted, on the client's clock
        assert s.used == used
        assert page.evaluate(count) == seen
        fp = s.presenter
        ax, ay = R.position(fp.actor)
        page.mouse.click(*cell_on(page, (ax, ay + 1)))
        WF.poll(page, lambda: fp.dest is not None)
        assert fp.dest == (ax, ay + 1)


# =========================================================================== fiery areas (web-fire-areas)

OPEN_ROOM = ["." * 16] * 10
FIRST = "5"  # the seed whose initiative gives the first turn to the first fighter named (checked by each test)


def fire_fight(
    tmp_path, *fighters: tuple[str, tuple[int, int]], layers: bool = True, rows: list[str] = OPEN_ROOM
) -> H.Session:
    """A web fight in an open room (`rows`: 16 x 10) with `fighters` (a name, or name@sheet path, and a cell), seed
    FIRST."""
    import json

    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    room = tmp_path / "room.json"
    room.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {}}), encoding="utf-8")
    places = [a for name, (x, y) in fighters for a in ("--place", f"{name.split('@')[0]}={x},{y}")]
    names = [name.split("@")[-1] for name, _ in fighters]
    p = F.parser()
    args = p.parse_args(
        [*names, "--map", str(room), *places, "--logs", str(tmp_path / "logs"), "--seed", FIRST, "--callouts", "off"]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=layers)
    s.view_message()
    return s


def dragon_sheet(tmp_path) -> str:
    """A Dragon: the fixture Drake, its fire breath made `dragonfire`, a cone of size 5 (the shipped Dragon's)."""
    import json

    drake = R.creature_sheet(R.creature_template("drake"), "Dragon")
    sheet = {k: v for k, v in drake.items() if k != "_id"}
    breath = next(a for a in sheet["actions"] if a["id"] == "fire_breath")
    breath.update(id="dragonfire", name="dragonfire", area={"shape": "cone", "size": 5})
    path = tmp_path / "Dragon.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")
    return f"Dragon@{path}"


def node_cell(s: H.Session, cell) -> list[int]:
    """Map cell `cell` in the map node's own cells (the whole level shown)."""
    shown = s.presenter.maps["map"].shown
    return [cell[0] - shown.x0, cell[1] - shown.y0]


def act(s: H.Session, action: str, aim: tuple[int, int] | None = None) -> list[dict]:
    """The actor plays `action` (aimed at `aim`): the `play` messages it sent."""
    fp = s.presenter
    fp.action_id = action
    fp.actions.rebuild_actions()
    fp.aim = aim
    key(s, "x")
    return [p for p in s.take_plays() if p["type"] == "play"]


def breathe(tmp_path, *, layers: bool = True) -> tuple[H.Session, list[dict]]:
    """The Dragon at 2,4 (2 x 2 cells) breathes `dragonfire` east, aimed at 9,4, Zoie at 8,4: its plays."""
    s = fire_fight(tmp_path, (dragon_sheet(tmp_path), (2, 4)), ("Zoie Ross", (8, 4)), layers=layers)
    assert s.presenter.actor["name"] == "Dragon"
    return s, act(s, "dragonfire", (9, 4))


def test_the_dragon_breathes(tmp_path):
    """Scenario "The dragon breathes": one `fire` effect, the cone's cells, the Dragon's cell nearest the aim as its
    origin, the aimed cell as its aim, and the motion lasting at least FIRE_MS after its `at`."""
    s, plays = breathe(tmp_path)
    fp = s.presenter
    struck = fp.session.state  # the cone as the rules make it, from where the Dragon stood
    dragon = next(c for c in fp.chars if c["name"] == "Dragon")
    a = next(x for x in R.all_actions(dragon) if x["id"] == "dragonfire")
    cells = R.area_cells(dragon, a, (9, 4), struck.defs.grid)
    origin = R.area_origin(dragon, a, (9, 4))
    assert origin == (3, 4)
    effects = [e for p in plays for e in p.get("effects", [])]
    assert len(effects) == 1
    (fx,) = effects
    assert fx["kind"] == "fire"
    assert fx["origin"] == node_cell(s, origin)
    assert fx["aim"] == node_cell(s, (9, 4))
    assert sorted(map(tuple, fx["cells"])) == sorted(tuple(node_cell(s, c)) for c in cells)
    (play,) = [p for p in plays if p.get("effects")]
    assert sum(f["ms"] for f in play["frames"]) - fx["at"] >= MD.FIRE_MS


def test_the_scorch_lands_with_the_flames(tmp_path):
    """web-hit-by-hit: the marks the breath leaves land with its flames, in the frame that starts them (a `ground`
    op there), not with the motion's end.
    """
    s, plays = breathe(tmp_path)
    fp = s.presenter
    assert any(m["kind"] == "scorch" for m in fp.session.state.marks)
    (play,) = [p for p in plays if p.get("effects")]
    fx = next(e for e in play["effects"] if e["kind"] == "fire")
    at, laid = 0, None
    for f in play["frames"]:
        if any(op["op"] == "ground" for op in f.get("ops", [])):
            laid = (at, [g for op in f["ops"] if op["op"] == "ground" for g in op["add"]])
            break
        at += f["ms"]
    assert laid is not None and laid[0] == fx["at"] and any(g[2] == "scorch" for g in laid[1])
    fp.maps["map"].on_timer("motion")
    fp.drain_maps()
    end = s.frame()
    added = [g for op in ops_of(end, "map") if op["op"] == "ground" for g in op["add"]]
    assert not any(g[2] == "scorch" for g in added)  # laid already


def test_a_firebombs_burst(tmp_path):
    """Scenario "A firebomb's burst": A lobs a firebomb that bursts at 10,5: a `fire` effect with origin 10,5, the
    burst's cells and a null aim."""
    import copy

    s = fire_fight(tmp_path, ("Aida Grassi", (5, 5)), ("Zoie Ross", (10, 5)))
    fp = s.presenter
    assert fp.actor["name"] == "Aida Grassi"
    actor = R.fid(fp.actor)
    molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
               "inflicts": ["burning"]}  # fmt: skip
    fp.session.state = fp.session.state.with_status(
        actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
    )
    fp.board.refresh_map()
    s.frame()
    plays = act(s, "lob_firebomb", (10, 5))
    effects = [e for p in plays for e in p.get("effects", []) if e["kind"] == "fire"]  # (and its flight: a `shot`)
    assert len(effects) == 1
    (fx,) = effects
    burst = {(x, y) for x in (9, 10, 11) for y in (4, 5, 6)}
    assert fx["origin"] == node_cell(s, (10, 5))
    assert fx["aim"] is None
    assert {tuple(c) for c in fx["cells"]} == {tuple(node_cell(s, c)) for c in burst}


def dragon_with_light(tmp_path, light: dict) -> str:
    """dragon_sheet()'s Dragon, its breath carrying `light` (lighting-config)."""
    from pathlib import Path

    ref = dragon_sheet(tmp_path)
    path = Path(ref.split("@", 1)[1])
    sheet = json.loads(path.read_text(encoding="utf-8"))
    next(a for a in sheet["actions"] if a["id"] == "dragonfire")["light"] = light
    path.write_text(json.dumps(sheet), encoding="utf-8")
    return ref


def test_a_brighter_breath_sent(tmp_path):
    """Scenario "A brighter breath sent": a creature whose breath has `"light": {"brightness": 2}` breathes: the
    effect's `light` is {brightness 2, the setting's colour and radius}."""
    from fights.engine import settings as SET

    ref = dragon_with_light(tmp_path, {"brightness": 2})
    s = fire_fight(tmp_path, (ref, (2, 4)), ("Zoie Ross", (8, 4)))
    assert s.presenter.actor["name"] == "Dragon"
    (fx,) = [e for p in act(s, "dragonfire", (9, 4)) for e in p.get("effects", [])]
    assert fx["light"] == {"brightness": 2, "color": "#ff8a30", "radius": 2.5}
    assert SET.lighting()["effects"] == {"brightness": 1, "color": "#ff8a30", "radius": 2.5}


def test_a_plain_firebomb_sent(tmp_path, monkeypatch):
    """Scenario "A plain firebomb sent": a firebomb (lob_firebomb, no light) bursts: its effect's `light` is the
    setting's `effects` (here a setting naming a brightness and a colour of its own)."""
    import copy

    from fights.engine import settings as SET

    (tmp_path / "lit").mkdir()
    (tmp_path / "lit" / "lighting.json").write_text(
        '{"effects": {"brightness": 3, "color": "#00ff00"}}', encoding="utf-8"
    )
    s = fire_fight(tmp_path, ("Aida Grassi", (5, 5)), ("Zoie Ross", (10, 5)))
    monkeypatch.setattr(SET, "chain_folders", lambda: [tmp_path / "lit"])
    fp = s.presenter
    actor = R.fid(fp.actor)
    molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
               "inflicts": ["burning"]}  # fmt: skip
    fp.session.state = fp.session.state.with_status(
        actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
    )
    fp.board.refresh_map()
    s.frame()
    (fx,) = [e for p in act(s, "lob_firebomb", (10, 5)) for e in p.get("effects", []) if e["kind"] == "fire"]
    assert fx["light"] == {"brightness": 3, "color": "#00ff00", "radius": 2.5}


def test_not_fiery_no_flames(tmp_path):
    """Scenario "Not fiery, no flames": a sweep (an area that sets nothing burning) in a layers session: its `play`
    holds no effect."""
    s = fire_fight(tmp_path, ("Aida Grassi", (5, 5)), ("Zoie Ross", (6, 5)))
    assert s.presenter.actor["name"] == "Aida Grassi"
    plays = act(s, "sweep")
    # the sweep was played (its motion, a flash on Zoie since multi-hit-actions, may still be showing)
    assert any(e["op"] == "act" and e["command"]["action"] == "sweep" for e in s.presenter.session.entries)
    assert not any(p.get("effects") for p in plays)


def test_an_old_client_sees_no_flames(tmp_path):
    """Scenario "An old client": the Dragon breathes in a session whose hello has no `layers`: no `play` has
    `effects`, and its motion has no hold for flames it doesn't draw."""
    s, plays = breathe(tmp_path, layers=False)
    assert any(m["kind"] == "scorch" for m in s.presenter.session.state.marks)  # the breath was played
    assert not any("effects" in p for p in plays)
    assert not any(f.fire for f in s.presenter.maps["map"].anim)


@pytest.mark.web
def test_out_and_back_in_chromium(chromium, tmp_path):
    """Scenario "Out and back", in Chromium: a bleeding fighter's move in a long room makes fresh drips, which the map
    animates; the window pans away from them and back: no mark arrives again. Scenario
    "The wheel does nothing" too: turned over the map (with shift as well) it leaves the window where it is."""
    import test_web_fight as WF
    from fights.web import server as SV

    made = fire_fight(tmp_path, ("Zoie Ross", (3, 4)), ("Aida Grassi", (4, 4)), rows=["." * 120] * 10)
    server = SV.Server(lambda: made.program)
    arrivals = "window.__fights.arrivals"
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        s = next(iter(server.sessions.by_id.values()))
        fp = s.presenter
        m = fp.maps["map"]
        assert s.layers and window_of(page)[0][2] < 120 - 10
        actor = R.fid(fp.actor)
        fp.session.state = fp.session.state.with_status(
            actor, {**fp.session.state.fighters[actor], "conditions": {"bleeding": [3]}}
        )
        fp.action_id = "back_off"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        page.wait_for_function(f"{arrivals} > 0", timeout=15000)  # the drips arrived, animated
        WF.poll(page, lambda: not m.playing)
        seen = settled(page, lambda: page.evaluate(arrivals), quiet=1.5)  # every drip in, on a loaded machine too
        assert any(mk["kind"] == "drip" for mk in fp.session.state.marks)
        box = page.locator("canvas[data-map=map]").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        held = window_of(page)[0]
        page.mouse.wheel(0, 100)  # the wheel does nothing
        page.keyboard.down("Shift")
        page.mouse.wheel(0, 100)
        page.keyboard.up("Shift")
        frames(page)
        assert window_of(page)[0] == held
        page.keyboard.press("m")  # the keys on the map
        WF.poll(page, lambda: fp.focused == "map")
        drawn = "window.__fights.patches + window.__fights.views"
        for i in range(3):  # away: 12 columns east, the drips out of the window and the cell round it
            assert key_window(page, "Control+ArrowRight")[0] == (i + 1) * MD.PAN
        settled(page, lambda: page.evaluate(drawn))  # the window drawn there
        for i in range(3):  # and back
            assert key_window(page, "Control+ArrowLeft")[0] == (2 - i) * MD.PAN
        settled(page, lambda: page.evaluate(drawn))
        assert settled(page, lambda: page.evaluate(arrivals)) == seen


# =========================================================================== lying labels (web-lying-labels)

A_ID, B_ID = "aida_grassi", "zoie_ross"


def motion_end(s: H.Session) -> list[dict]:
    """The map's motion ends: the ops of the patch it brings."""
    fp = s.presenter
    fp.maps["map"].on_timer("motion")
    fp.drain_maps()
    return ops_of(s.frame(), "map")


def tripped(tmp_path) -> tuple[H.Session, list[dict]]:
    """A (Aida) at 5,4 trips B (Zoie) at 4,4 in a `layers` session, the trip landing: its plays."""
    from fights.engine import dice as D

    s = fire_fight(tmp_path, ("Aida Grassi", (5, 4)), ("Zoie Ross", (4, 4)))
    fp = s.presenter
    assert fp.actor["name"] == "Aida Grassi"
    fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
    plays = act(s, "trip")
    assert R.has(by_name(fp.chars, "Zoie Ross"), "prone")
    return s, plays


def test_knocked_down_to_the_left(tmp_path):
    """Scenario "Knocked down to the left": A at 5,4 trips B at 4,4: `lying` holds B's label cell with side -1, and A
    is in `living` with key "A"."""
    s, _plays = tripped(tmp_path)
    motion_end(s)
    n = map_node(s)
    assert heads(n["lying"]) == [[*node_cell(s, (4, 4)), B_ID, -1]]
    living = [e[:3] for e in n["living"]]  # gore-effects: each entry ends with the fighter's soil
    assert [*node_cell(s, (5, 4)), A_ID] in living
    assert [*node_cell(s, (4, 4)), B_ID] in living  # lying, still living


def test_dropping_prone(tmp_path):
    """Scenario "Dropping prone": B, standing and burning, drops prone on their own turn (put_out): side 1, though A
    stands to their right."""
    import copy

    from fights.engine import dice as D

    s = fire_fight(tmp_path, ("Zoie Ross", (4, 4)), ("Aida Grassi", (5, 4)))
    fp = s.presenter
    assert fp.actor["name"] == "Zoie Ross"
    st = fp.session.state
    status = copy.deepcopy(dict(st.fighters[B_ID]))
    status["conditions"] = {**status["conditions"], "burning": [2]}
    fp.session.state = st.with_status(B_ID, status)
    fp.dice = D.Scripted({}, otherwise=5, spare=True)
    act(s, "put_out")
    assert R.has(by_name(fp.chars, "Zoie Ross"), "prone")
    motion_end(s)
    assert heads(map_node(s)["lying"]) == [[*node_cell(s, (4, 4)), B_ID, 1]]


def test_still_on_their_side_after_a_crawl(tmp_path):
    """Scenario "Still on their side after a crawl": B, knocked to the left, moves one cell while prone (the rules
    have no crawl: placed there, as a drag would): their entry keeps side -1, at the new cell."""
    s, _plays = tripped(tmp_path)
    motion_end(s)
    fp = s.presenter
    fp.session.place(B_ID, (3, 4))
    fp.board.refresh_map()
    assert heads(map_node(s)["lying"]) == [[*node_cell(s, (3, 4)), B_ID, -1]]


def test_asleep_and_dead(tmp_path):
    """Scenario "Asleep and dead": a sleeper C and a dead D with `died_at` 7,7: `lying` holds C's cell with key C and
    7,7 with key D (no change made them lie: the default side)."""
    import copy

    s = fire_fight(tmp_path, ("Aida Grassi", (5, 4)), ("Zoie Ross", (2, 2)), ("Pete Rammer", (9, 2)))
    fp = s.presenter
    st = fp.session.state
    c_id, d_id = B_ID, "pete_rammer"
    sleeper = copy.deepcopy(dict(st.fighters[c_id]))
    sleeper["asleep"] = True
    sleeper["conditions"] = {**sleeper["conditions"], "prone": None}
    dead = copy.deepcopy(dict(st.fighters[d_id]))
    dead.update(hp=-dead["max_hp"], position=None, died_at=(7, 7))
    fp.session.state = st.with_status(c_id, sleeper).with_status(d_id, dead)
    fp.session.history.clear()  # as a resumed fight's: they lay there before any change shown
    fp.board.refresh_map()
    n = map_node(s)
    assert sorted(heads(n["lying"])) == sorted([[*node_cell(s, (2, 2)), c_id, 1], [*node_cell(s, (7, 7)), d_id, 1]])


def test_lying_held_back_during_a_motion(tmp_path):
    """Scenario "Held back during a motion": the patches while the trip's motion plays hold no `lying` change; the
    one its end brings holds B's entry."""
    s, plays = tripped(tmp_path)
    assert [p["id"] for p in plays] == ["map"]
    assert node(s.sent.screens[-1], "map")["lying"] == []  # the tree held for the client: B still standing
    assert not any("lying" in op.get("f", {}) for op in ops_of(s.frame(), "map"))
    lyings = [op["f"]["lying"] for op in motion_end(s) if "lying" in op.get("f", {})]
    assert [heads(x) for x in lyings] == [[[*node_cell(s, (4, 4)), B_ID, -1]]]


def test_an_old_client_gets_no_lying(tmp_path):
    """Scenario "An old client": a session whose hello has no `layers` shows a prone fighter: no `lying`."""
    s = fire_fight(tmp_path, ("Aida Grassi", (5, 4)), ("Zoie Ross", (4, 4)), layers=False)
    fp = s.presenter
    st = fp.session.state
    fp.session.state = st.with_status(B_ID, {**st.fighters[B_ID], "conditions": {"prone": None}})
    fp.board.refresh_map()
    assert "lying" not in map_node(s)


def test_the_replay_remembers_the_side(tmp_path, loop):
    """The replay viewer: stepping onto the trip lays B to the left; a jump back onto it lays them there too
    (map-3d-ragdoll: the fight's states record the side)."""
    s, _plays = tripped(tmp_path)
    motion_end(s)
    folder = s.presenter.session.folder
    data = RP.ReplayData.load(folder)
    trip = next(i for i, e in enumerate(data.entries, 1) if e["op"] == "act")
    r = H.Session(RP.ReplayProgram(data), SIZE, loop=loop)
    r.set_layers(on=True)
    r.presenter.show(trip - 1)
    r.resend()
    r.presenter.action_step(1)
    sides = {e[2]: e[3] for e in node(r.resend(), MAP)["lying"]}
    assert sides == {B_ID: -1}
    r.presenter.show(0)
    r.resend()
    r.presenter.show(data.count)
    assert {e[2]: e[3] for e in node(r.resend(), MAP)["lying"]} == {B_ID: -1}


def rotated_left(px: list[int], w: int, h: int) -> list[list[float]]:
    """The central square of an RGBA region `w` x `h`, its brightness per pixel, turned a quarter anticlockwise."""
    side = min(w, h)
    ox, oy = (w - side) // 2, (h - side) // 2
    lum = [[sum(px[((oy + y) * w + ox + x) * 4 + k] for k in range(3)) / 3 for x in range(side)] for y in range(side)]
    return [[lum[x][side - 1 - y] for x in range(side)] for y in range(side)]


def square(px: list[int], w: int, h: int) -> list[list[float]]:
    """The central square of an RGBA region `w` x `h`, its brightness per pixel."""
    side = min(w, h)
    ox, oy = (w - side) // 2, (h - side) // 2
    return [[sum(px[((oy + y) * w + ox + x) * 4 + k] for k in range(3)) / 3 for x in range(side)] for y in range(side)]


def apart(a: list[list[float]], b: list[list[float]]) -> float:
    """The mean brightness difference of two squares, their outer pixel left out (the edges' rounding)."""
    n = len(a)
    cells = [(x, y) for y in range(1, n - 1) for x in range(1, n - 1)]
    return sum(abs(a[y][x] - b[y][x]) for x, y in cells) / len(cells)


@pytest.mark.web
def test_a_label_on_its_side_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A label on its side in a real browser": A trips B in Chromium; after the motion B's label cell, read
    back from the canvas, differs from its upright drawing (the same cell with no `lying`, B got up on the client) and
    matches it turned a quarter to the left."""
    import test_web_fight as WF
    from fights.engine import dice as D
    from fights.present.map import layers as LY
    from fights.web import server as SV

    made = fire_fight(tmp_path, ("Aida Grassi", (5, 4)), ("Zoie Ross", (4, 4)))
    server = SV.Server(lambda: made.program)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        s = next(iter(server.sessions.by_id.values()))
        fp = s.presenter
        m = fp.maps["map"]
        assert s.layers
        page.wait_for_function("document.querySelector('canvas[data-map=map]').width > 0", timeout=15000)
        frames(page)

        def cell_pixels() -> tuple[list[int], int, int]:
            x, y, w, h = cell_box(page, (4, 4))
            k = page.evaluate("(() => { const c = document.querySelector('canvas[data-map=map]'); "
                              "return c.width / c.getBoundingClientRect().width; })()")  # fmt: skip
            box = [x, y, x + w, y + h]
            l, t, r, b = (round(v * k) for v in box)
            return page.evaluate(PIXELS_JS, box), r - l, b - t

        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
        fp.action_id = "trip"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        WF.poll(page, lambda: R.has(by_name(fp.chars, "Zoie Ross"), "prone"))
        WF.poll(page, lambda: not m.playing)
        lying, w, h = settled(page, cell_pixels)  # the label tipped over
        monkeypatch.setattr(LY, "lying_cells", lambda _grid, _chars, _figured=(): {})  # B up on the client, the cell the same
        patches = page.evaluate("window.__fights.patches")

        def redrawn() -> None:
            fp.board.drawn = {}  # the key doesn't know of the patch
            fp.board.laid.clear()
            s.changed()

        s.running_loop().call_soon_threadsafe(redrawn)  # a frame from the server: it brings `lying` empty
        WF.poll(page, lambda: node(s.sent.screens[-1], "map")["lying"] == [])
        page.wait_for_function(f"window.__fights.patches > {patches}", timeout=15000)
        upright, w2, h2 = settled(page, cell_pixels)  # B got up
        assert (w, h) == (w2, h2)
        now, flat = square(lying, w, h), square(upright, w, h)
        assert apart(now, flat) > 0
        assert apart(now, rotated_left(upright, w, h)) < apart(now, flat) / 2


# =========================================================================== move previews as lines (web-path-lines)


def previewing(
    tmp_path, *fighters: tuple[str, tuple[int, int]], layers: bool = True, **pick: object
) -> tuple[H.Session, dict]:
    """A web fight in the open room with `fighters` (the first acts), `pick` set on the screen (dest, action_id,
    target_id, then): its map node."""
    s = fire_fight(tmp_path, *fighters, layers=layers)
    fp = s.presenter
    assert fp.actor["name"] == fighters[0][0].split("@")[0]
    for k, v in pick.items():
        setattr(fp, k, v)
    fp.actions.rebuild_actions()
    fp.board.refresh_map()
    return s, map_node(s)


def cell_text(s: H.Session, n: dict, cell: tuple[int, int]) -> str:
    """The glyph of map cell `cell` in the map node `n`."""
    x, y = node_cell(s, cell)
    return n["cells"][y][x][0]


def bottle_sheet(tmp_path) -> str:
    """Aida Grassi holding a beer bottle (a throwable), as a name@path."""
    import json

    sheet = json.loads((R.FIGHTERS_PATH / "aida_grassi.json").read_text(encoding="utf-8"))
    sheet.setdefault("current", {})["holding"] = {"name": "beer bottle", "tags": ["light", "throwable", "breakable"]}
    path = tmp_path / "Aida.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")
    return f"Aida Grassi@{path}"


def test_a_move_previewed(tmp_path):
    """Scenario "A move previewed": the actor at 2,2, the destination 5,3 (the path 3,2, 4,3, 5,3): `paths` holds the
    move from 2,2 in the node's cells, and none of those cells' text is `∙ `."""
    s, n = previewing(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (12, 8)), dest=(5, 3))
    cells = [(2, 2), (3, 2), (4, 3), (5, 3)]
    assert n["paths"] == [{"kind": "move", "cells": [node_cell(s, c) for c in cells]}]
    assert n["mark_style"]["paths"] == {"move": "#d0dce8", "then": "#9fd8a8", "line": "#e0b050"}
    assert all(cell_text(s, n, c) != MD.PATH_MARK[0] for c in cells[1:])


def test_the_move_after_the_action(tmp_path):
    """Scenario "The move after the action": a guard from the action cell 4,3, then a move to 6,3: a `then` path
    from 4,3 to 6,3."""
    s, n = previewing(
        tmp_path, ("Aida Grassi", (3, 3)), ("Zoie Ross", (12, 8)), dest=(4, 3), action_id="guard", then=(6, 3)
    )
    then = next(p["cells"] for p in n["paths"] if p["kind"] == "then")
    assert then[0] == node_cell(s, (4, 3)) and then[-1] == node_cell(s, (6, 3))
    assert all(cell_text(s, n, c) != MD.THEN_MARK[0] for c in then[1:])


def test_a_throws_line(tmp_path):
    """Scenario "A throw's line": the actor at 2,2 aims a throw at a target at 7,2 with a clear line: `paths` holds
    the line [2,2] to [7,2] and no step of it is a `∙ ` mark in the cells."""
    s, n = previewing(
        tmp_path, (bottle_sheet(tmp_path), (2, 2)), ("Zoie Ross", (7, 2)), action_id="throw_object", target_id=B_ID
    )
    assert n["paths"] == [{"kind": "line", "cells": [node_cell(s, (2, 2)), node_cell(s, (7, 2))]}]
    assert all(cell_text(s, n, (x, 2)) != MD.LINE_MARK[0] for x in range(3, 7))


def frame_paths(play: dict, start: list) -> list[set[str]]:
    """The kinds of path the client shows at each frame of `play`, from `start` (the node's paths before it)."""
    now, out = start, []
    for frame in play["frames"]:
        for op in frame.get("ops", []):
            if op["op"] == "set" and "paths" in op["f"]:
                now = op["f"]["paths"]
        out.append({p["kind"] for p in now})
    return out


def test_the_moves_stay_until_the_turn_ends(tmp_path):
    """Scenario "The moves stay until the turn ends": from 3,3 a move to 4,3, a guard, then a move to 6,3: the `move`
    and `then` lines show on every frame of the motion, the move after the action's included, and the patch its end
    brings clears them."""
    s, n = previewing(
        tmp_path, ("Aida Grassi", (3, 3)), ("Zoie Ross", (12, 8)), dest=(4, 3), action_id="guard", then=(6, 3)
    )
    assert {p["kind"] for p in n["paths"]} == {"move", "then"}
    fp = s.presenter
    fp.action_id = "guard"
    fp.actions.rebuild_actions()
    patch = key(s, "x")  # the patch going out with the play: applied at its start, it must leave the paths alone
    assert not any(op["op"] == "set" and "paths" in op["f"] for op in patch.get("ops", []))
    (play,) = [p for p in s.take_plays() if p["type"] == "play"]
    shown = frame_paths(play, n["paths"])
    assert len(shown) > 3 and all(kinds == {"move", "then"} for kinds in shown)
    s.presenter.board.map_view().finish_motion()
    assert map_node(s)["paths"] == []


def test_the_aim_only_during_the_action(tmp_path):
    """Scenario "The aim only during the action": a step to 3,2, then a throw at Zoie at 7,2: the `line` shows only
    on the action's frames (the flight), the `move` on every one."""
    s, n = previewing(
        tmp_path, (bottle_sheet(tmp_path), (2, 2)), ("Zoie Ross", (7, 2)), dest=(3, 2), action_id="throw_object",
        target_id=B_ID,
    )  # fmt: skip
    assert {p["kind"] for p in n["paths"]} == {"move", "line"}
    (play,) = act(s, "throw_object")
    shown = frame_paths(play, n["paths"])
    assert shown[0] == {"move"}  # stepping to 3,2: no aim yet
    assert {"move", "line"} in shown and all("move" in kinds for kinds in shown)
    first_line = shown.index({"move", "line"})
    assert all(kinds == {"move", "line"} for kinds in shown[first_line : first_line + 3])


def test_a_closing_step_shows_its_path(tmp_path):
    """Scenario "A walk with no destination shows its path": a "close the distance" on Zoie with no destination set
    (as the AI plays it: the action walks on its own) previews no `move`, yet the motion shows the walk as `move`."""
    s, n = previewing(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (8, 2)), action_id="close_in", target_id=B_ID)
    assert "move" not in {p["kind"] for p in n["paths"]}  # no destination: nothing previewed
    (play,) = act(s, "close_in")
    shown = frame_paths(play, n["paths"])
    assert shown and all("move" in kinds for kinds in shown)
    fp = s.presenter
    walked = next(p["cells"] for f in play["frames"] for op in f.get("ops", []) if "paths" in op.get("f", {}) for p in op["f"]["paths"] if p["kind"] == "move")
    assert walked[0] == node_cell(s, (2, 2)) and walked[-1] == node_cell(s, R.position(fp.chars[0]))


def test_a_push_keeps_its_arrow(tmp_path):
    """Scenario "A push keeps its arrow": a shove from 5,4 at a target at 6,4: the arrow's glyph is in the cell it
    drives them over."""
    s, n = previewing(
        tmp_path, ("Aida Grassi", (5, 4)), ("Zoie Ross", (6, 4)), action_id="shove", target_id=B_ID
    )
    assert cell_text(s, n, (7, 4)) == "→ "


def test_an_old_client_keeps_the_marks(tmp_path):
    """Scenario "An old client": a session whose hello has no `layers` previews a move: no `paths`, and the path's
    cells hold `∙ `."""
    s, n = previewing(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (12, 8)), layers=False, dest=(5, 3))
    assert "paths" not in n
    assert all(cell_text(s, n, c) == MD.PATH_MARK[0] for c in [(3, 2), (4, 3)])  # 5,3: the destination's mark


# =========================================================================== creature icons (creature-icons)


def icon_sheet(tmp_path, name: str = "Wyrm", size: str = "huge", icon: str = "dragon") -> str:
    """The fixture Drake as `name`, of `size`, with `icon` (the fixture data's dragon.svg by default): name@path."""
    import json

    drake = R.creature_sheet(R.creature_template("drake"), name)
    sheet = {k: v for k, v in drake.items() if k != "_id"} | {"size": size, "icon": icon}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")
    return f"{name}@{path}"


def icon_fight(tmp_path, *, size: str = "huge", layers: bool = True, at=(4, 3)) -> tuple[H.Session, dict]:
    """A web fight with the Wyrm (an icon) at `at` and Zoie at 12,8: the session, the Wyrm."""
    s = fire_fight(tmp_path, (icon_sheet(tmp_path, size=size), at), ("Zoie Ross", (12, 8)), layers=layers)
    fp = s.presenter
    fp.board.refresh_map()
    return s, by_name(fp.chars, "Wyrm")


def figure_look(s: H.Session) -> tuple:
    """The fight's (sides, colors, palette): what a figure's colour is worked out from."""
    fp = s.presenter
    return (fp.sides, fp.side_colors, MD.palette_of(fp.tileset))


def footprint(s: H.Session, top: tuple[int, int], size: int) -> list[tuple[int, int]]:
    """A footprint's cells in the map node's own cells."""
    x, y = node_cell(s, top)
    return [(x + i, y + j) for j in range(size) for i in range(size)]


def test_a_dragon_on_the_wire(tmp_path):
    """Scenario "A dragon on the wire": a huge fighter with "icon": "dragon" at map cell 4,3:
    `figures` holds [4, 3, 3, id, "dragon", colour], `icons` holds dragon's shapes, and the nine cells of the
    footprint hold blank text, no ▒ and no LABEL flag, each in the label's style (glyph-icons: bold, in the label's
    colour, reversed as the Wyrm acts, with the FIGURE flag)."""
    from fights.engine import icons as I
    from fights.web import spans as SP

    s, wyrm = icon_fight(tmp_path)
    n = map_node(s)
    colour = MD.figure_colour(wyrm, figure_look(s))
    assert n["figures"] == [[4, 3, 3, R.fid(wyrm), "dragon", colour]]
    assert n["icons"] == {"dragon": [[c, t, a, d] for c, t, a, d in I.load("dragon")]}
    assert n["baselines"] == {"dragon": I.DEFAULT_BASELINE}  # the fixture icon names none
    looks = set()
    for x, y in footprint(s, (4, 3), 3):
        glyph, fg, bg, flags = n["cells"][y][x]
        assert not glyph.strip() and MD.FOOT_GLYPH not in glyph
        assert not flags & SP.LABEL and flags & SP.FIGURE and flags & SP.FLAG_BITS["b"]
        assert colour in (fg, bg)
        looks.add((colour == bg, flags))
    assert len(looks) == 1  # the same look on all nine


def test_an_icon_on_a_medium_fighter(tmp_path):
    """Scenario "An icon on a medium fighter": `figures` holds them with size 1 and their cell holds no label, in the
    label's style."""
    from fights.web import spans as SP

    s, wyrm = icon_fight(tmp_path, size="medium")
    n = map_node(s)
    assert [f[:5] for f in n["figures"]] == [[4, 3, 1, R.fid(wyrm), "dragon"]]
    (x, y) = footprint(s, (4, 3), 1)[0]
    glyph, fg, bg, flags = n["cells"][y][x]
    assert not glyph.strip() and flags & SP.FIGURE and flags & SP.FLAG_BITS["b"]
    assert MD.figure_colour(wyrm, figure_look(s)) in (fg, bg)


def footprint_styles(s: H.Session, *, actor: dict | None = None, frame: MD.Frame | None = None, **kw) -> dict:
    """{map cell: Style} of the window's cells as map_text(floor_flag=True) draws them for the fight `s` (`kw`: more of
    map_text()'s arguments, the cursor, a destination)."""
    from rich.style import Style

    fp = s.presenter
    win = fp.maps["map"].shown
    text = MD.map_text(
        fp.grid, fp.chars, sides=fp.sides, colors=fp.side_colors, actor=actor, window=win,
        tileset=fp.tileset, floor_flag=True, frame=frame, **kw,
    )  # fmt: skip
    out = {}
    for y, line in enumerate(text.split("\n")):
        for x in range(win.cols):
            style = _style_at(line, 2 * x)
            out[(win.x0 + x, win.y0 + y)] = style if isinstance(style, Style) else Style.parse(str(style))
    return out


def test_the_active_fighter_reversed(tmp_path):
    """Scenario "The active fighter reversed": the huge fighter with an icon is the actor: all nine footprint cells
    carry the label's style with `reverse` (and no 25% tint), all with the label cell's background: one ink."""
    s, wyrm = icon_fight(tmp_path)
    assert s.presenter.actor is not None and R.fid(s.presenter.actor) == R.fid(wyrm)
    own, acting = footprint_styles(s), footprint_styles(s, actor=wyrm)
    colour = MD.figure_colour(wyrm, figure_look(s))
    for cell in R.cells_of(wyrm):
        assert acting[cell].reverse and acting[cell].bold and not own[cell].reverse
        assert acting[cell].color.get_truecolor().hex == colour
        assert acting[cell].bgcolor == own[(4, 3)].bgcolor  # the label cell's: the figure's one ink
        assert acting[cell].meta.get(MD.FIGURE_META) and not acting[cell].meta.get(MD.LABEL_META)
    assert not acting[(12, 8)].reverse


def test_the_cursor_behind_the_actor(tmp_path):
    """The move's cursor and destination on the reversed Wyrm's footprint don't light their figure up: every footprint
    cell keeps the label cell's own background (the figure's ink), not CURSOR_BG or DEST_BG."""
    s, wyrm = icon_fight(tmp_path)
    own = footprint_styles(s)
    for picked in ({"cursor": (5, 4)}, {"dest": (4, 3)}, {"cursor": (6, 5), "dest": (5, 4)}):
        acting = footprint_styles(s, actor=wyrm, **picked)
        for cell in R.cells_of(wyrm):
            assert acting[cell].reverse and acting[cell].bgcolor == own[(4, 3)].bgcolor, (picked, cell)


def test_the_landing_footprint_lit(tmp_path):
    """The cursor and the destination light the big mover's whole footprint where they land: the Wyrm (3 x 3 at 4,3)
    one cell to the right lights 7,3 to 7,5 past their own footprint, nothing beyond; a medium mover lights one cell."""
    from rich.color import Color

    s, wyrm = icon_fight(tmp_path)
    cursor, dest = Color.parse(MD.CURSOR_BG[3:]), Color.parse(MD.DEST_BG[3:])
    for picked, colour in (({"cursor": (5, 3)}, cursor), ({"dest": (5, 3)}, dest)):
        lit = footprint_styles(s, actor=wyrm, foot=3, **picked)
        assert all(lit[(7, y)].bgcolor == colour for y in (3, 4, 5)), picked
        assert lit[(8, 4)].bgcolor != colour and lit[(7, 6)].bgcolor != colour
    one = footprint_styles(s, cursor=(9, 6))
    assert one[(9, 6)].bgcolor == cursor and one[(10, 6)].bgcolor != cursor


def test_the_board_lights_the_movers_footprint(tmp_path, monkeypatch):
    """The fight's map is drawn, and its node made, with the actor's footprint for the destination and the cursor
    (`foot`: the Wyrm's 3)."""
    from fights.present.fight import board as BD

    s, wyrm = icon_fight(tmp_path)
    seen = []
    real = BD.map_text
    monkeypatch.setattr(BD, "map_text", lambda *a, **kw: seen.append(kw.get("foot")) or real(*a, **kw))
    s.presenter.dest = (5, 3)  # something new to draw
    s.presenter.board.refresh_map()
    assert map_node(s)["cursor_look"]["foot"] == 3
    assert seen and seen[-1] == 3


def test_a_hit_flashes_the_whole_footprint(tmp_path):
    """Scenario "A hit flashes the whole footprint": a hit's flash on the Wyrm's cell (their top-left, where the
    motion puts it): all nine footprint cells have the flash's background; a cell beside them doesn't."""
    s, wyrm = icon_fight(tmp_path)
    styles = footprint_styles(s, frame=MD.Frame(MD.HIT_FLASH, flash={(4, 3): MD.CRIT_BG}))
    for cell in R.cells_of(wyrm):
        assert styles[cell].bgcolor.get_truecolor().hex == MD.CRIT_BG
    assert styles[(7, 3)].bgcolor.get_truecolor().hex != MD.CRIT_BG


def test_a_bleeding_figure(tmp_path):
    """Scenario "A bleeding figure": the huge fighter with an icon bleeds: all nine footprint cells have BLEED_BG."""
    s, wyrm = icon_fight(tmp_path)
    R.st(wyrm)["conditions"]["bleeding"] = [3]
    styles = footprint_styles(s)
    for cell in R.cells_of(wyrm):
        assert styles[cell].bgcolor.get_truecolor().hex == MD.BLEED_BG


def test_a_figure_over_a_body(tmp_path):
    """A living figure standing on a body: every footprint cell is the figure's (FIGURE, in its ink, no LABEL), the
    body's cell included (with LABEL the client painted the figure there in its own colour: a solid block on the
    actor's reversed footprint)."""
    import copy

    from fights.web import spans as SP

    s, wyrm = icon_fight(tmp_path)
    fp = s.presenter
    st = fp.session.state
    zoie = next(c for c in fp.chars if c["name"] == "Zoie Ross")
    dead = copy.deepcopy(dict(st.fighters[R.fid(zoie)]))
    dead.update(hp=-dead["max_hp"], position=None, died_at=(5, 4))  # under the Wyrm's middle cell
    fp.session.state = st.with_status(R.fid(zoie), dead)
    fp.board.refresh_map()
    n = map_node(s)
    looks = {tuple(n["cells"][y][x][1:]) for x, y in footprint(s, (4, 3), 3)}
    assert len(looks) == 1  # one ink, one background, one set of flags on all nine
    flags = looks.pop()[2]
    assert flags & SP.FIGURE and not flags & SP.LABEL


def test_a_body_with_an_icon_greyed(tmp_path):
    """A body with an icon: its footprint's cells are blank in FIGURE_BODY_STYLE with the FIGURE flag."""
    s, wyrm = icon_fight(tmp_path)
    R.st(wyrm)["hp"] = -R.st(wyrm)["max_hp"]
    R.st(wyrm)["died_at"] = [4, 3]
    assert R.dead(wyrm)
    styles = footprint_styles(s)
    for cell in R.square((4, 3), 3):
        assert styles[cell].dim and styles[cell].meta.get(MD.FIGURE_META)
        assert styles[cell].color.get_truecolor().hex == MD.DEAD_COLOR


def _style_at(line, offset: int):
    """The style of the character at `offset` of a Rich Text line (its spans laid over its own style)."""
    style = line.style
    for span in line.spans:
        if span.start <= offset < span.end:
            style = span.style
    return style


def test_an_old_client_sees_labels(tmp_path):
    """Scenario "An old client": a session without `layers` showing a fighter with an icon: the node has no
    `figures` and their cells hold their label and ▒."""
    s, _wyrm = icon_fight(tmp_path, layers=False)
    n = map_node(s)
    assert "figures" not in n and "icons" not in n
    cells = [n["cells"][y][x][0] for x, y in footprint(s, (4, 3), 3)]
    assert cells[0] == MD.label_of("Wyrm", [c["name"] for c in s.presenter.chars])
    assert all(MD.FOOT_GLYPH in g for g in cells[1:])


def test_a_figure_walks_with_the_frames(tmp_path):
    """A motion's frames carry the figures where the frames draw the fighter (a walking figure walks); the patch
    holds none of them."""
    from fights.present.map import layers as L

    s, wyrm = icon_fight(tmp_path)
    fp = s.presenter
    frames = [MD.Frame(0.1, fighters={R.fid(wyrm): (5, 3)}), MD.Frame(0.1, fighters={R.fid(wyrm): (6, 3)})]
    got = L.ground_layers(
        fp.grid, fp.chars, (), fp.maps["map"].shown, fog=None, tileset=fp.tileset, anim=frames, look=figure_look(s)
    )
    assert [[f[:3] for f in fr] for fr in got["figure_frames"]] == [[(5, 3, 3)], [(6, 3, 3)]]
    assert [f[:3] for f in got["figures"]] == [(4, 3, 3)]


def test_a_one_cell_humanoids_icon_stands_as_tall_as_a_person(make_char):
    """web-map-3d, scenario "A ghoul": a humanoid of one cell is in `upright`; a beast or a bigger one isn't."""
    ghoul = make_char("Ghoul", creature_type="humanoid")
    assert LY.upright(ghoul)
    assert not LY.upright(make_char("Wolf", creature_type="beast"))
    assert not LY.upright({**ghoul, "size": "large"})


def test_a_figure_walks_in_the_play(tmp_path):
    """The Wyrm walks two cells east: the `play`'s frames set the map's `figures` as it goes (the last at 6,3), the
    patch with the `play` holds no `figures`, and the motion's end leaves them at the cell it stopped on."""
    s, wyrm = icon_fight(tmp_path)
    fp = s.presenter
    s.view_message()
    fp.dest = (6, 3)
    fp.actions.rebuild_actions()
    patch = key(s, "x")
    (play,) = [p for p in s.take_plays() if p["type"] == "play" and p["id"] == "map"]
    sets = [op["f"]["figures"] for f in play["frames"] for op in f.get("ops", []) if "figures" in op.get("f", {})]
    assert sets and sets[-1][0][:2] == node_cell(s, (6, 3))
    assert not any("figures" in op.get("f", {}) for op in ops_of(patch, "map"))
    motion_end(s)
    assert map_node(s)["figures"][0][:2] == node_cell(s, R.position(by_name(fp.chars, "Wyrm")))


# =========================================================================== guides and a fixed zoom (icon-preview)


def test_guides_not_sent_when_off(data, loop):
    """Scenario "Not sent when off": a map whose `guides` (and `fixed_zoom`) is false sends neither field; on, both
    go as true."""
    from fights.present import kit as K
    from fights.web import tree as T

    s = session(data, loop, 3)
    n = node(s.resend(), MAP)
    assert "guides" not in n and "fixed_zoom" not in n
    ser = T.Serializer(s.program, {}, {})
    on = T.find(ser.screen(s.presenter, K.Root(K.Map(text="", id="m", guides=True, fixed_zoom=True))), "m")
    assert on["guides"] is True and on["fixed_zoom"] is True


# =========================================================================== liquids (liquid-surfaces)

POND_ROWS = ["." * 16] * 2 + ["...~~..........."] + ["." * 16] * 2 + ["......L.F......."] + ["." * 16] * 4
POND_LEGEND = {
    "~": {"name": "the pond", "tags": [], "tile": "water"},
    "L": {"name": "a lava fissure", "tags": [], "tile": "lava"},
    "F": {"name": "burning oil", "tags": [], "tile": "fire"},
}


def pond_fight(tmp_path, *, layers: bool = True) -> H.Session:
    """A web fight in a 16 x 10 room with a pond at 3,2 and 4,2, a lava fissure at 6,5, burning oil at 8,5 and a
    chair on 4,2 (the fixture's dark tileset: its water and lava are liquid); its fighters far from them."""
    import json

    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    room = tmp_path / "pond.json"
    room.write_text(json.dumps({"name": "Pond", "rows": POND_ROWS, "legend": POND_LEGEND}), encoding="utf-8")
    p = F.parser()
    places = ["--place", "Aida Grassi=12,8", "--place", "Zoie Ross=14,8"]
    args = p.parse_args(
        ["Aida Grassi", "Zoie Ross", "--map", str(room), *places, "--logs", str(tmp_path / "logs"), "--seed", FIRST]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=layers)
    fp = s.presenter
    chair = {"name": "chair", "tags": ["furniture"], "at": [4, 2]}
    fp.session.state = fp.session.state.replace(ground=(chair,))
    fp.board.refresh_map()
    s.view_message()
    return s


def cell_flags(s: H.Session, cell: tuple[int, int]) -> int:
    """The flags of map cell `cell` in the map node."""
    x, y = node_cell(s, cell)
    return map_node(s)["cells"][y][x][3]


def test_water_on_the_wire(tmp_path):
    """Scenario "Water on the wire": the pond's bare cell carries WATER, the one with a chair on it doesn't; the
    node's `liquid` lists both."""
    from fights.web import spans as SP

    s = pond_fight(tmp_path)
    assert cell_flags(s, (3, 2)) & SP.WATER
    assert not cell_flags(s, (4, 2)) & (SP.WATER | SP.LAVA)
    assert not cell_flags(s, (3, 2)) & (SP.LAVA | SP.FLOOR)
    n = map_node(s)
    assert n["liquid"] == {"water": [node_cell(s, (3, 2)), node_cell(s, (4, 2))], "lava": [node_cell(s, (6, 5))]}


def test_lava_on_the_wire(tmp_path):
    """Scenario "Lava on the wire": the lava fissure's cell carries LAVA and is in `liquid.lava`."""
    from fights.web import spans as SP

    s = pond_fight(tmp_path)
    assert cell_flags(s, (6, 5)) & SP.LAVA
    assert not cell_flags(s, (6, 5)) & SP.WATER
    assert node_cell(s, (6, 5)) in map_node(s)["liquid"]["lava"]


def test_burning_oil_isnt_liquid(tmp_path):
    """Scenario "Burning oil isn't liquid": a `fire` cell carries neither flag and isn't in `liquid`."""
    from fights.web import spans as SP

    s = pond_fight(tmp_path)
    assert not cell_flags(s, (8, 5)) & (SP.WATER | SP.LAVA)
    assert all(node_cell(s, (8, 5)) not in cells for cells in map_node(s)["liquid"].values())


def test_no_liquids_for_an_old_client(tmp_path):
    """Scenario "No liquids for an old client": no `liquid` field and no cell with WATER or LAVA."""
    from fights.web import spans as SP

    s = pond_fight(tmp_path, layers=False)
    n = map_node(s)
    assert "liquid" not in n
    assert not any(cell[3] & (SP.WATER | SP.LAVA) for row in n["cells"] for cell in row)


def test_a_body_in_the_water(tmp_path):
    """Scenario "A body in the water": a body on a water cell: no WATER flag there, the body's label drawn as today,
    and the cell still in `liquid` (the marks are cut there)."""
    import copy

    from fights.web import spans as SP

    s = pond_fight(tmp_path)
    fp = s.presenter
    st = fp.session.state
    dead = copy.deepcopy(dict(st.fighters[B_ID]))
    dead.update(hp=-dead["max_hp"], position=None, died_at=(3, 2))
    fp.session.state = st.with_status(B_ID, dead)
    fp.board.refresh_map()
    flags = cell_flags(s, (3, 2))
    assert not flags & SP.WATER and flags & SP.LABEL
    assert node_cell(s, (3, 2)) in map_node(s)["liquid"]["water"]


# =========================================================================== shallow wet floors (wet-surfaces)

# the Grocery Store's layout, test-owned (the fixture's dark tileset: sand stands in for the freezer's frozen floor)
GROCERY_ROWS = [
    "##########################",
    "#.......WFFFFFFFFW.......#",
    "#.......WiiiiiiiiW.......#",
    "#.......WiiimmiiiW.......#",
    "#.L..L..WWWW..WWWW..L..L.#",
    "#..H..H....s~~s....H..H..#",
    "#..H..H..H.ssss.H..H..H..#",
    "#..H..H..H.ssss.H..H..H..#",
    "#..H.....H.ssss.H.....H..#",
    "#..H.....HlsssslH.....H..#",
    "#..H..H..H.ssss.H..H..H..#",
    "#..H..H..H.ssss.H..H..H..#",
    "#L.....L..KK..KK..L.....L#",
    "############DD############",
]
_MELT = {"name": "a puddle of meltwater", "tags": [], "tile": "puddle"}
GROCERY_LEGEND = {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": True, "tile": "brick_wall"},
    ".": {"name": "the tiled floor", "tags": [], "tile": "floor"},
    "W": {"name": "the freezer wall", "tags": ["wall"], "blocks": True, "tile": "stone_wall"},
    "F": {"name": "a freezer cabinet", "tags": ["wall"], "blocks": True, "tile": "bar_counter"},
    "i": {"name": "the frozen floor", "tags": [], "tile": "sand"},
    "H": {"name": "a shelf unit", "tags": ["wall"], "blocks": True, "tile": "crate"},
    "s": {"name": "a spill of cooking oil", "tags": [], "tile": "oil_spill", "under": "floor"},
    "~": {**_MELT, "under": "floor"},
    "m": {**_MELT, "under": "sand"},
    "K": {"name": "a checkout counter", "tags": [], "blocks": True, "tile": "bar_counter"},
    "L": {"name": "a hanging light", "tags": [], "blocks": True, "tile": "lamp_post"},
    "l": {"name": "an end-cap light", "tags": [], "blocks": True, "tile": "lamp_post"},
    "D": {"name": "the entrance", "tags": ["exit"], "tile": "door"},
}


def wet_fight(tmp_path, rows: list[str], legend: dict, places: tuple[str, str], *, layers: bool = True) -> H.Session:
    """A web fight on a test-owned map (`rows`, `legend`), Aida and Zoie on `places`, the fixture's dark tileset."""
    import json

    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    room = tmp_path / "wet.json"
    room.write_text(json.dumps({"name": "Wet", "rows": rows, "legend": legend}), encoding="utf-8")
    p = F.parser()
    at = ["--place", f"Aida Grassi={places[0]}", "--place", f"Zoie Ross={places[1]}"]
    args = p.parse_args(
        ["Aida Grassi", "Zoie Ross", "--map", str(room), *at, "--logs", str(tmp_path / "logs"), "--seed", FIRST]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=layers)
    s.presenter.board.refresh_map()
    s.view_message()
    return s


def grocery(tmp_path, *, layers: bool = True) -> H.Session:
    """A web fight on the test-owned grocery store."""
    s = wet_fight(tmp_path, GROCERY_ROWS, GROCERY_LEGEND, ("1,1", "3,1"), layers=layers)
    return s


def glyph_cells(glyph: str) -> list[tuple[int, int]]:
    """The test grocery store's cells drawn with `glyph`."""
    return [(x, y) for y, row in enumerate(GROCERY_ROWS) for x, g in enumerate(row) if g == glyph]


def test_the_grocery_stores_puddles_on_the_wire(tmp_path):
    """Scenario "The grocery store's puddles on the wire": `wet.water` holds the meltwater's cells (12,3), (13,3),
    (12,5), (13,5) in the node's cells and `wet.oil` the cooking oil's, no cell in both."""
    s = grocery(tmp_path)
    wet = map_node(s)["wet"]
    assert sorted(wet["water"]) == sorted(node_cell(s, c) for c in [(12, 3), (13, 3), (12, 5), (13, 5)])
    assert sorted(wet["oil"]) == sorted(node_cell(s, c) for c in glyph_cells("s"))
    assert not {tuple(c) for c in wet["water"]} & {tuple(c) for c in wet["oil"]}
    assert wet["fg"] == {"water": "#5a8ab0", "oil": "#c09040"}  # the fixture's puddle and oil_spill
    assert wet["shift"] == [0, 0]
    assert wet["light"] is False  # the dark tileset's floor: the stains on the film take its inks
    from fights.engine.tilesets import load_tileset

    assert LY.light_floor(load_tileset("light")) is True


def test_not_for_an_old_client_wet(tmp_path):
    """Scenario "Not for an old client": a session without ground layers gets no `wet` and the meltwater's `~ `."""
    s = grocery(tmp_path, layers=False)
    n = map_node(s)
    assert "wet" not in n
    for c in [(12, 3), (13, 3), (12, 5), (13, 5)]:
        x, y = node_cell(s, c)
        assert n["cells"][y][x][0] == "~ "


def floor_look(s: H.Session, tile: str, cell: tuple[int, int]) -> tuple[str, str]:
    """(glyph, background) the fixture's dark `tile` has on `cell`, as map_text() draws it."""
    from fights.engine.tilesets import load_tileset

    t = load_tileset("dark")["tiles"][tile]
    text, _, bg = MD.tile_look(s.presenter.grid, cell, t, ".", lambda _c: t)
    return text, bg


def assert_drawn_as(s: H.Session, cells: list[tuple[int, int]], tile: str, *, floor: bool = True) -> None:
    """Every cell of `cells` has `tile`'s glyph and background in the node, and (`floor`) the FLOOR flag."""
    from fights.engine.tilesets import load_tileset
    from fights.web import spans as SP

    t = load_tileset("dark")["tiles"][tile]
    n = map_node(s)
    for c in cells:
        x, y = node_cell(s, c)
        glyph, _fg, bg, flags = n["cells"][y][x]
        want_glyph, want_bg = floor_look(s, tile, c)
        assert glyph == want_glyph and glyph in (t.get("variants") or [t["glyph"]]), (c, glyph)
        assert bg == want_bg, (c, bg)
        assert not floor or flags & SP.FLOOR, c


PUDDLE_ROWS = ["." * 12] + ["aaaa~~~~gggg"] * 3 + ["." * 12] * 3
PUDDLE_LEGEND = {
    "a": {"name": "the asphalt", "tags": [], "tile": "asphalt"},
    "g": {"name": "the gravel", "tags": [], "tile": "gravel"},
    "~": {"name": "a puddle", "tags": [], "tile": "puddle", "under": "asphalt"},
}


def test_a_puddle_on_asphalt(tmp_path):
    """Scenario "A puddle on asphalt": every `~` cell of `{"tile": "puddle", "under": "asphalt"}` has the asphalt's
    background and one of its variant glyphs, and FLOOR."""
    s = wet_fight(tmp_path, PUDDLE_ROWS, PUDDLE_LEGEND, ("0,6", "11,6"))
    puddle = [(x, y) for y, row in enumerate(PUDDLE_ROWS) for x, g in enumerate(row) if g == "~"]
    assert_drawn_as(s, puddle, "asphalt")


def test_across_two_floors_one_surface(tmp_path):
    """Scenario "Across two floors, one surface": the puddle between asphalt and gravel is asphalt on every cell,
    the ones next to the gravel too."""
    s = wet_fight(tmp_path, PUDDLE_ROWS, PUDDLE_LEGEND, ("0,6", "11,6"))
    by_gravel = [(7, y) for y in (1, 2, 3)]
    assert_drawn_as(s, by_gravel, "asphalt")
    assert_drawn_as(s, [(8, 1)], "gravel", floor=False)  # the gravel itself stays gravel (not a `.`: no FLOOR)


def test_no_floor_named(tmp_path):
    """Scenario "No floor named": a wet entry with no `under` is drawn as the tileset's `floor` tile, the asphalt
    round it notwithstanding."""
    legend = {**PUDDLE_LEGEND, "~": {"name": "a puddle", "tags": [], "tile": "puddle"}}
    s = wet_fight(tmp_path, PUDDLE_ROWS, legend, ("0,6", "11,6"))
    puddle = [(x, y) for y, row in enumerate(PUDDLE_ROWS) for x, g in enumerate(row) if g == "~"]
    assert_drawn_as(s, puddle, "floor")


# =========================================================================== standing flames (standing-flames)

from fights.present.map import layers as LY  # noqa: E402  this section's


def flame_grid(tmp_path):
    legend = {".": {"name": "floor", "tags": []}, "f": {"name": "burning oil", "tags": [], "tile": "fire"}}
    data = {"name": "t", "rows": ["....", ".ff.", "...."], "legend": legend}
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def flame_set(*, flames: bool):
    fire = {"glyph": "^^", "fg": "#ff7a2a", "bg": "#3d1d10"} | ({"flames": "fire"} if flames else {})
    return {"name": "t", "floor": "floor", "tiles": {"floor": {"glyph": ".."}, "fire": fire}, "defaults": [], "objects": []}


def test_the_cells_that_burn_are_sent(tmp_path):
    """web-mapview, "The burning cells are sent": those whose tile has `flames`, shifted, in the window."""
    assert LY.flame_cells(flame_grid(tmp_path), flame_set(flames=True), (0, 0, 4, 3), (2, 5)) == ((3, 6), (4, 6))
    assert LY.flame_cells(flame_grid(tmp_path), flame_set(flames=True), (0, 0, 1, 1), (0, 0)) == ((1, 1),)  # one cell round


def test_a_tile_without_flames_sends_none(tmp_path):
    """web-mapview, "A tile without flames": nothing burns."""
    assert LY.flame_cells(flame_grid(tmp_path), flame_set(flames=False), (0, 0, 4, 3), (0, 0)) == ()



# =========================================================================== gore effects (gore-effects)


def test_the_gore_flag_sent_with_the_map(tmp_path, monkeypatch):
    """Scenario "Sent with the map": settings.gore() true: the map's fields hold "gore": true (false when off)."""
    from fights.engine import settings as SET

    s = layered_fight(tmp_path)
    with_marks(s)
    assert map_node(s)["gore"] is False
    monkeypatch.setattr(SET, "gore", lambda _data=None: True)
    with_marks(s)
    assert map_node(s)["gore"] is True


def test_the_overkill_flag_sent_beside_gore(tmp_path, monkeypatch):
    """Scenario "Sent beside gore" (overkill-unbound): both true in settings.json: both true in the map's fields."""
    from fights.engine import settings as SET

    s = layered_fight(tmp_path)
    with_marks(s)
    assert map_node(s)["gore_overkill"] is False
    (tmp_path / "settings.json").write_text('{"gore": true, "gore_overkill": true}', encoding="utf-8")
    on = {f.__name__: f(tmp_path) for f in (SET.gore, SET.gore_overkill)}
    for name, value in on.items():
        monkeypatch.setattr(SET, name, lambda _data=None, value=value: value)
    with_marks(s)
    assert (map_node(s)["gore"], map_node(s)["gore_overkill"]) == (True, True)


def test_the_stains_numbers_sent_beside_gore(tmp_path, monkeypatch):
    """Scenario "Set in settings.json" (web-map-3d): the two numbers in the map's fields, sent again when changed."""
    from fights.engine import settings as SET

    s = layered_fight(tmp_path)
    with_marks(s)
    assert (map_node(s)["gore_most_covered"], map_node(s)["gore_spare_face"]) == (0.35, 0.6)
    monkeypatch.setattr(SET, "gore_most_covered", lambda _data=None: 0.2)
    monkeypatch.setattr(SET, "gore_spare_face", lambda _data=None: 0.9)
    s.presenter.board.refresh_map()
    assert (map_node(s)["gore_most_covered"], map_node(s)["gore_spare_face"]) == (0.2, 0.9)


def test_a_slash_on_the_wire(tmp_path):
    """Scenario "A slash on the wire": a spray at 5,5 with dir [1, 0], cut slash and over 0.3: dx 1, dy 0, and
    {"cut": "slash", "over": 0.3} last; Scenario "A plain mark": a pool's entry ends with {}."""
    s = layered_fight(tmp_path)
    spray = {"at": (5, 5), "kind": "spray", "seed": 3, "dir": (1, 0), "cut": "slash", "over": 0.3}
    pool = {"at": (6, 5), "kind": "pool", "seed": 4}
    with_marks(s, spray, pool)
    ground = map_node(s)["ground"]
    entry = next(g for g in ground if g[2] == "spray")
    assert len(entry) == 11
    assert entry[4:6] == [1, 0] and entry[-1] == {"cut": "slash", "over": 0.3}
    assert next(g for g in ground if g[2] == "pool")[-1] == {}


def test_cut_and_burnt_and_clean(tmp_path):
    """Scenarios "Cut and burnt" and "Clean": soil {blood 6, burnt 4} of 20 max HP carries {blood 0.3, burnt 0.2} in
    `living`; a fighter at 3 HP with no soil carries {}."""
    s = layered_fight(tmp_path)
    fp = s.presenter
    a, b = [c for c in fp.chars if R.on_grid(c)][:2]
    soiled = {**fp.session.state.fighters[R.fid(a)], "max_hp": 20, "soil": {"blood": 6, "burnt": 4}}
    fp.session.set_status(R.fid(a), soiled)
    fp.session.set_status(R.fid(b), {**fp.session.state.fighters[R.fid(b)], "hp": 3, "max_hp": 20})
    with_marks(s)
    shares = {e[2]: e[3] for e in map_node(s)["living"]}
    assert shares[R.fid(a)] == {"blood": 0.3, "burnt": 0.2}
    assert shares[R.fid(b)] == {}


def test_the_dead_keep_their_soil_on_the_wire(tmp_path, make_char, fight):
    """Scenario "Dead": a fighter dead with soil {burnt 12} of 20 max HP: their lying entry carries {burnt 0.6}."""
    from conftest import use_grid

    grid = flame_grid(tmp_path)
    corpse = make_char("Corpse", current={"hp": -20, "max_hp": 20, "soil": {"burnt": 12}})
    use_grid(fight, grid)
    fight.set_status(corpse, {**corpse.status, "position": None, "died_at": [1, 0]})
    fields = LY.ground_layers(grid, [corpse], (), None, fog=None, tileset=None)
    (entry,) = fields["lying"]
    assert entry[2] == "Corpse" and entry[4] == {"burnt": 0.6}


def test_a_machine_leaking_oil_on_the_wire(tmp_path, make_char, fight):
    """Scenario "A machine leaking oil": the war colossus (`gore: oil`, `blood: #1a4fd0`) with blood soil: its
    `living` entry carries "oil:#1a4fd0" after the soil; a fighter of plain blood carries "" there (side-overlay: the
    side colour and the label follow; as a lying entry: the dead keep their material)."""
    from conftest import use_grid

    grid = flame_grid(tmp_path)
    colossus = make_char("Colossus", gore="oil", blood="#1a4fd0", current={"hp": 9, "max_hp": 20, "soil": {"blood": 9}})
    plain = make_char("Plain")
    use_grid(fight, grid)
    fight.place(colossus, (0, 0))
    fight.place(plain, (3, 0))
    fields = LY.ground_layers(grid, [colossus, plain], (), None, fog=None, tileset=None)
    entries = {e[2]: e for e in fields["living"]}
    assert entries["Colossus"][3:5] == ({"blood": 0.45}, "oil:#1a4fd0")
    assert entries["Plain"][3:5] == ({}, "")
    assert LY.stain_look({"gore": "bone"}) == ("bone:",)
    assert LY.stain_look({"blood": "#22aa22"}) == ("blood:#22aa22",)
    fight.set_status(plain, {**plain.status, "conditions": {"prone": True}})
    fields = LY.ground_layers(grid, [colossus, plain], (), None, fog=None, tileset=None)
    assert [len(e) for e in fields["lying"]] == [5]  # plain blood: soil, no material
    fight.set_status(colossus, {**colossus.status, "conditions": {"prone": True}})
    fields = LY.ground_layers(grid, [colossus, plain], (), None, fog=None, tileset=None)
    assert {e[2]: e[4:] for e in fields["lying"]} == {"Colossus": ({"blood": 0.45}, "oil:#1a4fd0"), "Plain": ({},)}


def test_the_textual_map_draws_no_gore(tmp_path):
    """Scenario "The Textual map": a floor cell holding a pool and then a charred draws the pool's colour and glyph."""
    s = layered_fight(tmp_path, layers=False)
    pool = {"at": (7, 7), "kind": "pool", "seed": 5}
    with_marks(s)
    at = node_cell(s, (7, 7))
    bare = map_node(s)["cells"][at[1]][at[0]]
    with_marks(s, pool)
    pooled = map_node(s)["cells"][at[1]][at[0]]
    assert pooled != bare  # the pool shows on the cell
    with_marks(s, pool, {"at": (7, 7), "kind": "charred", "seed": 6})
    assert map_node(s)["cells"][at[1]][at[0]] == pooled


def test_knocked_down_with_gore(tmp_path, monkeypatch):
    """A knockdown with the flag on: the motion carries a `dust` burst on B's cell, at the first action frame."""
    from fights.engine import settings as SET

    monkeypatch.setattr(SET, "gore", lambda _data=None: True)
    s, plays = tripped(tmp_path)
    bursts = [e for p in plays for e in p.get("effects", []) if e["kind"] in {"dust", "crack"}]
    assert [(e["kind"], e["cell"], e["dir"]) for e in bursts] == [("dust", node_cell(s, (4, 4)), None)]
    anim = s.presenter.maps["map"].anim
    first_act = next(i for i, f in enumerate(anim) if f.phase == MD.ACT)
    assert bursts[0]["at"] == sum(round(f.duration * 1000) for f in anim[:first_act])


def test_not_sent_when_off(tmp_path):
    """Scenario "Not sent when off": the flag off and a turn that knocks B down: the motion carries no bursts."""
    _s, plays = tripped(tmp_path)
    assert not [e for p in plays for e in p.get("effects", []) if e["kind"] in {"dust", "crack"}]


def ranged_knockdown(action: str, cells: int, **header: object) -> tuple:
    """A at 0,1 lets fly at B (`cells` cells between them, on row 1) and the hit knocks B down, with its `act` dust."""
    from conftest import made
    from fights.engine import events as EE

    out = made(actor="A", target="B", action=action, result="hit", **header)
    line = tuple((x, 1) for x in range(1, cells + 1))
    out = dataclasses.replace(out, events=(*out.events, EE.Flew(by="A", cells=line), EE.Knockdown(who="B")))
    dust = MK.Burst("dust", (cells + 1, 1), None, "act")
    return out, {"A": (0, 1), "B": (cells + 1, 1)}, dust


def test_a_shots_knockdown_lands_with_the_shot():
    """Scenario "A shot's knockdown lands with the shot": with `fly` on, the dust rides the hit's flash frame, the one
    after the shot's flight frame, and its `at` is the shot effect's `at` plus its `ms`."""
    out, cells, dust = ranged_knockdown("shoot", 3, range_mod=0)
    anim = MD.build_animation(out, cells, [], R.default_grid(), gore=(dust,), fly=True)
    assert anim[0].shot and not anim[0].gore  # the flight: the dust doesn't leave with the shot
    assert anim[1].flash.get((4, 1)) == MD.HIT_BG and anim[1].gore == (dust,)
    (shot,) = LY.shot_effects(anim, (0, 0))
    (burst,) = LY.gore_effects(anim, (0, 0), lambda _c: True)
    assert burst["at"] == shot["at"] + shot["ms"]


def test_a_thrown_objects_knockdown_cell_by_cell():
    """Scenario "A thrown object's knockdown, cell by cell": no `fly`, three FLY_STEP frames of flight, then the hit's
    flash carrying the dust."""
    out, cells, dust = ranged_knockdown("throw", 3, object="bottle")
    anim = MD.build_animation(out, cells, [], R.default_grid(), gore=(dust,))
    flying = [i for i, f in enumerate(anim) if f.glyphs]
    assert flying == [0, 1, 2] and all(anim[i].duration == pytest.approx(MD.FLY_STEP) for i in flying)
    carried = [i for i, f in enumerate(anim) if f.gore]
    assert carried == [3] and anim[3].flash.get((4, 1)) == MD.HIT_BG


def test_a_missed_shots_knockdown_waits_past_the_flight():
    """No flash (a miss that still knocks down): the `act` dust rides the action's first frame past the flight, else
    the motion's last frame."""
    out, cells, dust = ranged_knockdown("shoot", 3, range_mod=0)
    out = dataclasses.replace(out, result="miss")
    anim = MD.build_animation(out, cells, [], R.default_grid(), gore=(dust,), fly=True)
    assert [i for i, f in enumerate(anim) if f.gore] == [len(anim) - 1]
    assert not anim[0].gore or len(anim) == 1


def cold_set(*, cold: bool):
    ice = {"glyph": "░░", "fg": "#ccddee"} | ({"cold": True} if cold else {})
    return {"name": "t", "floor": "floor", "tiles": {"floor": {"glyph": ".."}, "fire": ice}, "defaults": [], "objects": []}


def test_the_cold_cells_are_sent(tmp_path):
    """gore-effects: the cells whose tile is `cold`, shifted, in the window and one cell round it."""
    assert LY.cold_cells(flame_grid(tmp_path), cold_set(cold=True), (0, 0, 4, 3), (2, 5)) == ((3, 6), (4, 6))
    assert LY.cold_cells(flame_grid(tmp_path), cold_set(cold=False), (0, 0, 4, 3), (0, 0)) == ()


# =========================================================================== web-shot-lines, web-hit-by-hit


def test_a_throw_flies_along_its_line(tmp_path):
    """Scenario "A shot along its line": a bottle thrown from 2,2 at Zoie at 7,4 in a layers session: the `play`
    carries one `shot` effect from 2,2 to 7,4 (the node's cells), at the action's start, as long as the cells' flight
    took (four cells between: five steps), and no frame draws the bottle on a cell.
    """
    s, _n = previewing(
        tmp_path, (bottle_sheet(tmp_path), (2, 2)), ("Zoie Ross", (7, 4)), action_id="throw_object", target_id=B_ID
    )
    key(s, "x")
    plays = [p for p in s.take_plays() if p["type"] == "play"]
    shots = [e for p in plays for e in p.get("effects", []) if e["kind"] == "shot"]
    assert len(shots) == 1
    (fx,) = shots
    assert fx["from"] == node_cell(s, (2, 2)) and fx["to"] == node_cell(s, (7, 4))
    assert fx["ms"] == round(MD.FLY_STEP * 1000 * 5) and fx["at"] == 0
    assert not any(f.glyphs for f in s.presenter.maps["map"].anim)


def test_an_old_client_sees_the_bottle_fly(tmp_path):
    """Without layers the flight is drawn on the cells as before (the terminal's way) and no `shot` is sent."""
    s, _n = previewing(
        tmp_path,
        (bottle_sheet(tmp_path), (2, 2)),
        ("Zoie Ross", (7, 4)),
        layers=False,
        action_id="throw_object",
        target_id=B_ID,
    )
    key(s, "x")
    assert any(f.glyphs for f in s.presenter.maps["map"].anim)
    assert not [e for p in s.take_plays() for e in p.get("effects", []) if e["kind"] == "shot"]


def test_shot_effects_in_the_nodes_cells():
    """layers.shot_effects(): each flight's `at`, ends shifted into the node's cells, `ms`, glyph and colour."""
    anim = [MD.Frame(0.1), MD.Frame(0.21, shot=((1, 1), (6, 3), "• ", "bold #ffe08a")), MD.Frame(0.1)]
    assert LY.shot_effects(anim, (2, 1)) == (
        {"at": 100, "kind": "shot", "from": [3, 2], "to": [8, 4], "ms": 210, "glyph": "•", "colour": "#ffe08a"},
    )


def test_ground_frames_lay_each_hit():
    """layers.ground_frames(): the entries shown at each frame, the earlier marks always, the turn's as released."""
    anim = [MD.Frame(0.1), MD.Frame(0.1, release=2), MD.Frame(0.1), MD.Frame(0.1, release=3)]
    assert LY.ground_frames(anim, [0, 1, 2, 3, 5], 2) == (2, 4, 4, 4)
    assert LY.ground_frames([MD.Frame(0.1)], [0, 1], 1) == ()


def test_each_shells_marks_land_with_it():
    """Scenario "Each shell's marks land with it": the host puts a `ground` op of each hit's entries in the frame
    that releases them (a `set` of `fresh_from` and `round` before the first) and holds the rest for the end.
    """
    from fights.present import kit as K

    entries = tuple((x, 0, "scorch", x, 0, 0, -1, -1, 4, "", {}) for x in range(5))
    comp = K.Map(text=None, id="map", ground=entries, fresh_from=1, round=4, ground_frames=(1, 3, 3, 4))
    node = {"ground": [list(entries[0])], "fresh_from": 1, "round": 3}
    out = [{"ms": 50, "cells": []} for _ in range(4)]
    fake = type("S", (), {"sent": None})()
    H.Session.laying_ground(fake, comp, node, out)
    assert "ops" not in out[0] and "ops" not in out[2]
    assert out[1]["ops"] == [
        {"op": "set", "s": 0, "id": "map", "f": {"fresh_from": 1, "round": 4}},
        {"op": "ground", "s": 0, "id": "map", "add": [list(entries[1]), list(entries[2])]},
    ]
    assert out[3]["ops"] == [{"op": "ground", "s": 0, "id": "map", "add": [list(entries[3])]}]
    assert node["ground"] == [list(e) for e in entries[:4]] and node["round"] == 4



# =========================================================================== spills (acid-splash)

SPLASH = {
    "id": "acid_splash",
    "name": "acid splash",
    "category": "dirty",
    "target": "area",
    "area": {"shape": "cone", "size": 2},
    "cost": 0,
    "roll": {"attack": "AGI", "defense": "AGI"},
    "on_hit": [{"step": "damage", "dice": "1d6", "type": "acid"}],
    "always": [{"step": "spill", "kind": "acid", "turns": 3, "damage": "1d4"}],
}


def spitter_sheet(tmp_path) -> str:
    """A Spitter: a plain fighter immune to acid whose one action is an acid splash (a cone of 2)."""
    from conftest import sheet

    data = sheet("Spitter", actions=[dict(SPLASH)], immune=["acid"])
    data.pop("_id")
    path = tmp_path / "Spitter.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return f"Spitter@{path}"


def spit_at(tmp_path, *, layers: bool = True) -> tuple[H.Session, list[dict]]:
    """The Spitter at 5,5 spits east, aimed at 7,5, Zoie at 6,5: its plays."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)), layers=layers)
    assert s.presenter.actor["name"] == "Spitter"
    return s, act(s, "acid_splash", (7, 5))


def test_a_puddle_on_the_wire(tmp_path):
    """Scenario "A puddle on the wire": an acid spill with `left` 2 of 3 on (6,5): the node's `spills.acid` holds
    (6,5) shifted into the node's cells with 2 and 3."""
    s = fire_fight(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (10, 5)))
    fp = s.presenter
    effect = {"when": "enter", "check": {"stat": "END", "dc": 11}, "damage": "1d4", "damage_type": "acid"}
    spill = {"at": (6, 5), "kind": "acid", "by": R.fid(fp.actor), "left": 2, "turns": 3, "effect": effect}
    fp.session.state = fp.session.state.replace(spills=(spill,))
    fp.board.refresh_map()
    assert map_node(s)["spills"] == {"acid": [[*node_cell(s, (6, 5)), 2, 3]]}


def test_not_for_an_old_client_spills(tmp_path):
    """Scenario "Not for an old client": a session without ground layers gets no `spills`."""
    s = fire_fight(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (10, 5)), layers=False)
    fp = s.presenter
    effect = {"when": "enter", "check": {"stat": "END", "dc": 11}, "damage": "1d4", "damage_type": "acid"}
    spill = {"at": (6, 5), "kind": "acid", "by": R.fid(fp.actor), "left": 2, "turns": 3, "effect": effect}
    fp.session.state = fp.session.state.replace(spills=(spill,))
    fp.board.refresh_map()
    assert "spills" not in map_node(s)


def test_the_spray_plays_with_the_motion(tmp_path):
    """Scenario "The spray plays with the motion": one `acid` effect at the spray's frame, covering the cone's cells
    from the Spitter's cell, and the motion lasting at least SPRAY_MS past its `at`; the puddle lands with the end."""
    s, plays = spit_at(tmp_path)
    fp = s.presenter
    spitter = next(c for c in fp.chars if c["name"] == "Spitter")
    cone = R.area_cells(spitter, SPLASH, (7, 5), fp.session.state.defs.grid)
    (fx,) = [e for p in plays for e in p.get("effects", []) if e["kind"] == "acid"]
    assert fx["origin"] == node_cell(s, (5, 5)) and fx["aim"] == node_cell(s, (7, 5))
    assert sorted(map(tuple, fx["cells"])) == sorted(tuple(node_cell(s, c)) for c in cone)
    assert fx["ms"] == MD.SPRAY_MS
    (play,) = [p for p in plays if p.get("effects")]
    assert sum(f["ms"] for f in play["frames"]) - fx["at"] >= MD.SPRAY_MS
    assert fp.session.state.spills  # laid; the node shows them once the motion ends (held with the marks)
    fp.maps["map"].on_timer("motion")
    fp.drain_maps()
    s.frame()
    assert {tuple(x[:2]) for x in map_node(s)["spills"]["acid"]} == {tuple(node_cell(s, c)) for c in cone}


def test_no_spray_for_the_terminal(tmp_path):
    """Scenario "No spray for the terminal": no acid effect is sent and the motion has no frame for it."""
    s, plays = spit_at(tmp_path, layers=False)
    assert not [e for p in plays for e in p.get("effects", []) if e["kind"] == "acid"]
    assert s.presenter.session.state.spills
    anim = s.presenter.maps["map"].anim
    assert anim and not any(f.spray for f in anim)


def test_a_burn_puffs(tmp_path, make_char, fight):
    """A spill's burn is a puff on the frame that shows the fighter on its cell, sent as `acid_puff` on that cell."""
    from conftest import ScriptedDice, common

    path = tmp_path / "room.json"
    wall = {"name": "the wall", "tags": ["wall"], "blocks": True}
    rows = ["#" * 8, "#" + "." * 6 + "#", "#" * 8]  # a corridor: the way can't go round the puddle
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": wall}}), encoding="utf-8")
    grid = R.load_map(str(path))
    b = make_char("B")
    fight.use_map(grid)
    fight.place(b, (1, 1))
    effect = {"when": "enter", "check": {"stat": "END", "dc": 11}, "damage": "1d4", "damage_type": "acid"}
    spill = {"at": (2, 1), "kind": "acid", "by": "G", "left": 2, "turns": 3, "effect": effect}
    fight.state = fight.state.replace(spills=(spill,))
    before = fight.state.view().fighters
    out = fight.act(
        R.Command(actor=b, action=common("wait"), to=(3, 1)), ScriptedDice({"cell_check": 1, "cell_damage": 2})
    )
    anim = MD.build_animation(out, before, fight.state.view().fighters, grid)
    (i,) = [k for k, f in enumerate(anim) if f.puffs]
    assert anim[i].puffs == ((2, 1),) and anim[i].fighters["B"] == (2, 1)
    fx = LY.spray_effects(anim, (0, 0), lambda _c: True)
    assert [e for e in fx if e["kind"] == "acid_puff"] == [
        {"at": sum(round(f.duration * MD.MS_PER_S) for f in anim[:i]), "kind": "acid_puff", "cell": [2, 1]}
    ]


# =========================================================================== torn clothes (torn-clothes)


def torn_fight(tmp_path) -> H.Session:
    """Aida, whose portrait has layers, and Zoie, whose own has none, both in reach."""
    from test_portraits import portrait_sheet

    s = fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "layered"), (5, 4)), ("Zoie Ross", (4, 4)))
    s.set_layers(on=True)
    return s


def cut(s: H.Session, who: str, by: str, hp: int = 8) -> None:
    """`by` cuts `who` for `hp`, a command of the fight."""
    from conftest import ScriptedDice, action

    fp = s.presenter
    act = action(on_hit=[{"step": "damage", "dice": "1d8", "type": "slashing"}])
    dice = ScriptedDice({"attack": 9, "defense": 1, "damage": hp, "nerve": 10}, spare=True)
    fp.session.act(R.Command(actor=by, action=act, target=who), dice)
    fp.board.refresh_map()


def test_the_rips_on_the_wire(tmp_path, monkeypatch):
    """Scenarios "Off" and "Changed later" (torn-clothes): with `tearing` 0 the rip is in the status and on the wire, and
    the setting says none tears; with 2, the same rip. Only of one whose portrait has layers. The replay sends the same."""
    from fights.engine import settings as SET

    s = torn_fight(tmp_path)
    assert (map_node(s)["rips"], map_node(s)["tearing"], map_node(s)["shoes_slip"]) == ({}, 2.0, 1.0)
    real = SET.tearing
    monkeypatch.setattr(SET, "tearing", lambda _data=None: 0.0)
    cut(s, "aida_grassi", "zoie_ross")
    cut(s, "zoie_ross", "aida_grassi")
    fp = s.presenter
    [rip] = fp.session.state.fighters["aida_grassi"]["rips"]
    assert (rip["kind"], rip["at"]) == ("slashing", [5, 4]) and rip["hp"] >= 8 and fp.session.state.fighters["zoie_ross"]["rips"]
    n = map_node(s)
    sent = [rip[k] for k in ("kind", "hp", "seed", "part", "side")]
    assert n["tearing"] == 0 and n["rips"] == {"aida_grassi": [[*sent, tuple(node_cell(s, (5, 4)))]]}
    monkeypatch.setattr(SET, "tearing", real)
    data = RP.ReplayData.load(fp.session.folder)
    again = H.Session(RP.ReplayProgram(data), SIZE)
    again.set_layers(on=True)
    m = node(again.resend(), MAP)
    assert m["rips"] == {"aida_grassi": [[*sent, tuple(node_cell(s, (5, 4)))]]}  # the whole room in both
    assert (m["tearing"], m["shoes_slip"]) == (2.0, 1.0)
    again.presenter.show(0)
    assert node(again.resend(), MAP)["rips"] == {}


def test_a_rip_with_no_cell_on_the_wire(tmp_path, monkeypatch):
    """Scenario "Another day" (torn-clothes): one made on another map says no cell, nor does one out of the window; a
    portrait that can't be loaded has no rips."""
    from fights.engine import portraits as PT

    s = torn_fight(tmp_path)
    fp = s.presenter
    rip = {"kind": "fire", "hp": 3, "seed": 7, "part": "left_foot", "side": "front"}
    was = fp.session.state.fighters["aida_grassi"]
    fp.session.state = fp.session.state.with_status("aida_grassi", {**was, "rips": [rip, {**rip, "at": [500, 4]}]})
    fp.board.refresh_map()
    assert map_node(s)["rips"] == {"aida_grassi": [["fire", 3, 7, "left_foot", "front", None]] * 2}
    aida = next(c for c in fp.chars if R.fid(c) == "aida_grassi")

    def broken(_name: str) -> PT.Portrait:
        raise PT.PortraitError("broken")

    monkeypatch.setattr(PT, "load", broken)
    assert LY.rips_on(aida, (0, 0, 16, 10)) == ()
