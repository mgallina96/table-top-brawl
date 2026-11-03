"""The map on the web host (web-mapview, web-shell and web-replay specs): map regions patched by cell, `play` and the
server's clock, the held callouts, the mouse's modifiers, and the replay viewer's interactive map.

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
from web_fight import ENTRIES, dogs_fight

SIZE = (160, 45)
MAP = RP.MAP_ID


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


def screen_cell(s: H.Session, cell: tuple[int, int]) -> tuple[int, int]:
    """The screen cell of map cell `cell` in the viewer's map region."""
    m = s.presenter.maps[MAP]
    lay = s.layout().of(MAP)
    x, y = m.window.from_cell(cell)
    return lay.content.x + m.pad[0] + 2 * x, lay.content.y + m.pad[1] + y


def by_name(chars, name):
    return next(c for c in chars if c["name"] == name)


def header(s: H.Session) -> str:
    return "".join(H.region_text({r["id"]: r for r in s.view_message()["regions"]}["header"]))


# =========================================================================== map regions and the protocol


def test_one_cell_moved(data, loop):
    """Scenario "One cell moved": the cursor moves one cell on the focused map: the patch's map part is the two cells
    whose look changed, and its rows the subtitle's."""
    s = session(data, loop, 3)
    key(s, "m")
    m = s.presenter.maps[MAP]
    assert s.presenter.focused == MAP and m.cursor is not None
    before = m.cursor
    patch = key(s, "right")
    assert m.cursor != before and m.cursor[1] == before[1]
    assert len(patch["cells"]["map"]) == 2
    assert patch["regions"] == []
    box = {r["id"]: r for r in s.sent.values()}["map"]["box"]
    assert {(rid, y) for rid, y, _ in patch["rows"]} == {("map", box[3] - 1)}  # the subtitle's row
    assert "go to " + R.fmt_cell(m.cursor) in "".join(t for t, _ in patch["rows"][0][2])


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
    assert [p["type"] for p in plays] == ["play"] and plays[0]["region"] == "map"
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
    assert touched <= {(x, y) for x, y, *_ in patch["cells"]["map"]}


def test_callouts_held_then_gone(data, loop):
    """Scenario "Callouts held, then gone": a "hit" callout held; past CALLOUT_HOLD a patch clears its cells."""
    s = session(data, loop, 4)
    m = s.presenter.maps[MAP]
    aida = R.position(by_name(data.states[4].scene(), "Aida Grassi"))
    m.hold_callouts([("target", aida, "hit", "bold #ff6b6b")])
    shown = s.frame()
    cells = {(x, y) for x, y, *_ in shown["cells"]["map"]}
    assert cells
    sent: list = []
    s.send = sent.append
    wait(loop, MD.CALLOUT_HOLD + 0.05)
    assert m.held == ()
    assert sent and {(x, y) for x, y, *_ in sent[-1]["cells"]["map"]} == cells


def test_the_modifiers_reach_the_server(data, loop):
    """Scenario "The modifiers reach the server": a wheel turn over the map with shift held."""
    s = session(data, loop, 4)
    x, y = screen_cell(s, R.position(by_name(data.states[4].scene(), "Aida Grassi")))
    s.handle({"type": "mouse", "action": "wheel", "cell": [x, y], "dy": 1, "shift": True})
    assert s.mouse_seen == H.Mouse("wheel", (x, y), 1, shift=True)
    assert s.presenter.maps[MAP].follow is False


def test_the_protocol_is_1_2(data, loop):
    version = session(data, loop, 4).view_message()["version"]
    assert tuple(map(int, version.split("."))) >= (1, 2)  # 1.2 since web-fight (`copy`), 1.3 web-editor-records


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
    """Scenario "Hovering a fighter": the mouse onto Aida's cell: a tooltip region with describe_cell()'s words."""
    s = session(data, loop, 4)
    chars = data.states[4].scene()
    aida = R.position(by_name(chars, "Aida Grassi"))
    x, y = screen_cell(s, aida)
    patch = s.handle({"type": "mouse", "action": "move", "cell": [x, y]})
    words = s.presenter.describe(chars, aida)
    assert "Aida Grassi" in words
    tip = next(r for r in patch["regions"] if r["id"] == H.TOOLTIP)
    text = "\n".join(H.region_text(tip))
    assert all(part in text for part in words.split("\n"))
    patch = s.handle({"type": "mouse", "action": "move", "cell": [0, 0]})
    assert H.TOOLTIP in patch["remove"]


def test_aidas_step(data, loop):
    """Scenario "Aida's step": at entry 3, `right`: a `play` whose frames walk Aida one cell east; entry 4 of 4."""
    s = session(data, loop, 3)
    key(s, "right")
    plays = s.take_plays()
    assert len(plays) == 1 and plays[0]["region"] == "map"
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
    assert {win.from_cell(a), win.from_cell(b)} <= {(x, y) for x, y, *_ in patch["cells"]["map"]}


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


def screen_px(page, s: H.Session, cell: tuple[int, int]) -> tuple[float, float]:
    """The middle of map cell `cell` in the page, in CSS pixels (a cell's size measured in the page)."""
    cw, lh = page.evaluate(
        "(() => { const r = document.querySelector('.measure').getBoundingClientRect();"
        " return [r.width / 200, r.height]; })()"
    )
    x, y = screen_cell(s, cell)
    return (x + 1) * cw, (y + 0.5) * lh


@pytest.mark.web
def test_the_map_in_the_browser(chromium, data, loop):
    """In Chromium: `m` focuses the map, `right` moves its cursor, a hover shows the tooltip, Esc gives the keys
    back, `right` onto Aida's step paints its animation's frames, and the header reads entry 4 of 4."""
    from fights.web import server as SV
    from web_browser import serving

    probe = session(data, loop, 3)
    aida = R.position(by_name(data.states[3].scene(), "Aida Grassi"))
    with serving(SV.Server(lambda: RP.ReplayProgram(data)).app()) as url:
        page = chromium.new_page(viewport={"width": 1600, "height": 900})
        page.goto(url + "?cols=160&rows=45")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        page.keyboard.press("ArrowLeft")  # entry 3: Aida's turn
        page.wait_for_function("document.querySelector('[data-region=header]').textContent.includes('entry 3 of')")
        page.keyboard.press("m")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('[data-region=map]').textContent.includes('go to')")
        page.mouse.move(*screen_px(page, probe, aida))
        page.wait_for_selector("[data-region=tooltip]", timeout=15000)
        assert "Aida Grassi" in page.inner_text("[data-region=tooltip]")
        page.keyboard.press("Escape")
        page.mouse.move(1, 1)
        page.wait_for_selector("[data-region=tooltip]", state="detached", timeout=15000)
        page.keyboard.press("ArrowRight")
        page.wait_for_function("window.__fights.frames.length >= 1", timeout=15000)
        page.wait_for_function("document.querySelector('[data-region=header]').textContent.includes('entry 4 of 4')")
