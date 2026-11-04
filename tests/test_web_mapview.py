"""The map on the web host (web-mapview, web-shell and web-replay specs): a map's cells patched by cell, `play` and
the server's clock, the held callouts, the mouse on a map's text, and the replay viewer's interactive map.

Every test runs the replay of tests/web_fight.py's fight (Dogs in the Alley, four entries) in a host Session whose
timers run on a loop of the test's own (advanced with `wait()`). The browser test carries `web` and is skipped when
no Chromium starts (tests/web_browser.py).
"""

from __future__ import annotations

import asyncio

import pytest

from fights.engine import resolve as R
from fights.present import events as EV
from fights.present.map import draw as MD
from fights.web import host as H
from fights.web import replay as RP
from map_fixture import MapFixture, MapProgram, fixture_map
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


def text_at(s: H.Session, cell: tuple[int, int], mid: str = MAP) -> tuple[int, int]:
    """The place on map `mid`'s text (characters, lines) of map cell `cell`: what the client sends for the mouse."""
    m = s.presenter.maps[mid]
    x, y = m.window.from_cell(cell)
    return m.pad[0] + m.ruler[0] + 2 * x, m.pad[1] + m.ruler[1] + y


def mouse(s: H.Session, action: str, at: tuple[int, int], mid: str = MAP, **kw) -> dict:
    """A `map` message at a place on map `mid`'s text."""
    return s.handle({"type": "map", "id": mid, "action": action, "x": at[0], "y": at[1], **kw})


def by_name(chars, name):
    return next(c for c in chars if c["name"] == name)


def header(s: H.Session) -> str:
    return words(next(n for n in s.view_message()["screens"][-1]["root"]["c"] if n["k"] == "Header"))


# =========================================================================== a map's cells and the protocol


def test_one_cell_moved(data, loop):
    """Scenario "One cell moved": the cursor moves one cell on the focused map: the patch holds the map's two cells
    whose look changed and the pane's subtitle, and nothing else of the map."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    assert s.presenter.focused == MAP and m.cursor is not None
    before = m.cursor
    patch = key(s, "right")
    assert m.cursor != before and m.cursor[1] == before[1]
    cells = ops_of(patch, MAP)
    assert [op["op"] for op in cells] == ["cells"] and len(cells[0]["cells"]) == 2
    assert [list(op["f"]) for op in ops_of(patch, PANE)] == [["sub"]]
    assert ops_of(patch, PANE)[0]["f"]["sub"] == "go to " + R.fmt_cell(m.cursor)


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
    win = s.presenter.maps[MAP].window
    path = {win.from_cell((zoie_from[0] + i, zoie_from[1])) for i in range(3)}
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


def test_callouts_held_then_gone(data, loop):
    """Scenario "Callouts held, then gone": a "hit" callout held; past CALLOUT_HOLD a patch clears its cells."""
    s = session(data, loop, 4)
    m = s.presenter.maps[MAP]
    aida = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    m.hold_callouts([("target", aida, "hit", "bold #ff6b6b")])
    shown = s.frame()
    cells = {(x, y) for op in ops_of(shown, MAP) for x, y, *_ in op.get("cells", ())}
    assert cells
    sent: list = []
    s.send = sent.append
    wait(loop, MD.CALLOUT_HOLD + 0.05)
    assert m.held == ()
    assert sent and {(x, y) for op in ops_of(sent[-1], MAP) for x, y, *_ in op.get("cells", ())} == cells


def test_the_wheel_with_shift(data, loop):
    """Scenario "The wheel with shift": the wheel turns down once over the map with shift held: the window moves 3
    columns right and following is off."""
    s = session(data, loop, 4)
    m = s.presenter.maps[MAP]
    m.window.x0 = 0
    before = m.window.x0
    mouse(s, "wheel", text_at(s, R.position(by_name(data.states[4].scene(), "Aida Grassi"))), dy=1, shift=True)
    assert m.window.x0 == min(before + MD.WHEEL, m.window.w - m.window.cols)
    assert MD.WHEEL == 3 and m.follow is False


def test_the_protocol_is_2(data, loop):
    version = session(data, loop, 4).view_message()["version"]
    assert version == H.PROTOCOL and tuple(map(int, version.split("."))) >= (2, 0)


def fixture_session() -> tuple[H.Session, MapFixture]:
    """The map fixture (the alley through a 30x12 window) in a host session."""
    p = MapFixture(fixture_map("alley.json"))
    s = H.Session(MapProgram(p), (80, 20))
    s.view_message()
    return s, p


def test_a_click_two_characters_a_cell():
    """Scenario "A click two characters a cell": the map's offset is (4, 1), its window's corner (10, 0), and a click
    lands at column 9, row 3 of the map's text: the cell clicked is (12, 2)."""
    s, p = fixture_session()
    m = p.state
    m.pad, m.ruler = (4, 1), (0, 0)
    m.window.x0, m.window.y0 = 10, 0
    assert m.cell_at(9, 3) == (12, 2)
    mouse(s, "down", (9, 3), "map")
    mouse(s, "up", (9, 3), "map")
    clicked = [e for e in p.got if isinstance(e, (EV.FighterClicked, EV.MapPicked))]
    assert [e.cell for e in clicked] == [(12, 2)]


def test_hovering_a_cell():
    """Scenario "Hovering a cell": the mouse moves twice within the cell (7, 3), then onto (8, 3): the presenter gets
    CellHovered for (7, 3) once and then for (8, 3)."""
    s, p = fixture_session()
    at = text_at(s, (7, 3), "map")
    mouse(s, "move", at, "map")
    mouse(s, "move", (at[0] + 1, at[1]), "map")  # the cell's second character
    mouse(s, "move", text_at(s, (8, 3), "map"), "map")
    assert [e.cell for e in p.got if isinstance(e, EV.CellHovered)] == [(7, 3), (8, 3)]
    mouse(s, "leave", (0, 0), "map")
    assert [e.cell for e in p.got if isinstance(e, EV.CellHovered)][-1] is None


# =========================================================================== the replay viewer's map


def test_into_the_map_and_out(data, loop):
    """Scenario "Into the map and out": `m`, `right` (the cursor one shaded cell east, still entry 3), Esc, `left`:
    entry 2."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    start = m.cursor
    key(s, "right")
    east = min((c for c in m.shade if c[1] == start[1] and c[0] > start[0]), default=start)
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
    patch = mouse(s, "move", text_at(s, aida))
    said = s.presenter.describe(chars, aida)
    assert "Aida Grassi" in said
    tip = next(op["f"]["tip"] for op in ops_of(patch, MAP) if op["op"] == "set" and "tip" in op["f"])
    assert all(part in tip for part in said.split("\n"))
    patch = mouse(s, "leave", (0, 0))
    assert any("tip" in op.get("del", ()) for op in ops_of(patch, MAP))


def test_aidas_step(data, loop):
    """Scenario "Aida's step": at entry 3, `right`: a `play` whose frames walk Aida one cell east; entry 4 of 4."""
    s = session(data, loop, 3)
    key(s, "right")
    plays = s.take_plays()
    assert len(plays) == 1 and plays[0]["id"] == MAP
    win = s.presenter.maps[MAP].window
    a = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    b = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    assert b == (a[0] + 1, a[1])
    assert {(x, y) for f in plays[0]["frames"] for x, y, *_ in f["cells"]} <= {win.from_cell(a), win.from_cell(b)}
    assert f"entry {ENTRIES} of {ENTRIES}" in header(s)


def test_back_is_not_animated(data, loop):
    """Scenario "Back is not animated": at entry 4, `left`: no `play`, the patch moves Aida back one cell."""
    s = session(data, loop, 4)
    patch = key(s, "left")
    assert s.take_plays() == []
    win = s.presenter.maps[MAP].window
    a = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    b = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    assert {win.from_cell(a), win.from_cell(b)} <= {(x, y) for op in ops_of(patch, MAP) for x, y, *_ in op.get("cells", ())}


# =========================================================================== the browser


@pytest.fixture
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    from web_browser import launch

    with sync_api.sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            pytest.skip(why)
        yield browser
        browser.close()


@pytest.mark.web
def test_the_map_in_the_browser(chromium, data, loop):
    """In Chromium: `m` focuses the map, `right` moves its cursor, a hover shows the tooltip, Esc gives the keys
    back, `right` onto Aida's step paints its animation's frames, and the header reads entry 4 of 4."""
    from fights.web import server as SV
    from web_browser import serving

    probe = session(data, loop, 3)
    aida = text_at(probe, R.position(by_name(data.states[3].scene(), "Aida Grassi")))
    with serving(SV.Server(lambda: RP.ReplayProgram(data)).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.keyboard.press("ArrowLeft")  # entry 3: Aida's turn
        page.wait_for_function("document.querySelector('.k-header').textContent.includes('entry 3 of')")
        page.keyboard.press("m")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('[data-id=map]').textContent.includes('go to')")
        box = page.locator(f"canvas[data-map={MAP}]").bounding_box()
        cw, lh = page.evaluate("[parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--cell')),"
                               " parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--line'))]")
        page.mouse.move(box["x"] + (aida[0] + 1) * cw, box["y"] + (aida[1] + 0.5) * lh)
        page.wait_for_selector(".tooltip", timeout=15000)
        assert "Aida Grassi" in page.inner_text(".tooltip")
        page.keyboard.press("Escape")
        page.mouse.move(1, 1)
        page.wait_for_selector(".tooltip", state="detached", timeout=15000)
        page.keyboard.press("ArrowRight")
        page.wait_for_function("window.__fights.frames.length >= 1", timeout=15000)
        page.wait_for_function("document.querySelector('.k-header').textContent.includes('entry 4 of 4')")