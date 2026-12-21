"""The 3D view of the fight map in Chromium (web-map-3d): the scene the client builds from the map node, its fallback,
its mouse and its motions.

Every test carries `web`. A test that needs the scene drawn skips where Chromium makes no WebGL2 renderer (headless
Chromium on some machines refuses one: `scene()` says so); the fallback's test (`?gpu=0`) runs everywhere. The scene's
test hooks are on its canvas (`canvas.map3d`'s dataset: mode, renders, window, solids, cards, fog, view). The fights
are `test_web_light.light_room()`'s, their data root pointed at `tmp_path` before `3` is pressed (it writes
`settings.json` there).
"""

from __future__ import annotations

import math

import pytest

from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.web import host as H
from test_web_light import OPEN, light_room, node_cell, with_light
from web_browser import poll

CARD_LEAN = 20  # degrees (web/client/src/map3d/cards.ts: LEAN)
PERSON_CELLS = 1.45  # a person's card's height in cells (cards.ts: PERSON_CELLS)
TILT = 38  # the camera's tilt from straight down (scene.ts: TILT)
FOOT_AHEAD = 0.3  # a card's foot south of its cell's centre (scene.ts: FOOT_AHEAD)
CANVAS = "document.querySelector('canvas.map3d')"
MODE = f"{CANVAS}?.dataset.mode"
# a point of the scene (x, y, z in cells) on the page: the canvas's projection x view matrix (its `view` hook)
PROJECT_JS = """([x, y, z]) => {
  const c = document.querySelector('canvas.map3d');
  const m = c.dataset.view.split(',').map(Number);
  const v = [0, 1, 2, 3].map((i) => m[i] * x + m[4 + i] * y + m[8 + i] * z + m[12 + i]);
  const r = c.getBoundingClientRect();
  return [r.left + ((v[0] / v[3] + 1) / 2) * r.width, r.top + ((1 - v[1] / v[3]) / 2) * r.height];
}"""
# the scene's pixel at a place on the page (the canvas keeps its drawing: preserveDrawingBuffer)
PIXEL_JS = """([px, py]) => {
  const c = document.querySelector('canvas.map3d');
  const r = c.getBoundingClientRect();
  const k = document.createElement('canvas');
  k.width = c.width; k.height = c.height;
  const g = k.getContext('2d');
  g.drawImage(c, 0, 0);
  return Array.from(g.getImageData(Math.floor((px - r.left) * c.width / r.width), Math.floor((py - r.top) * c.height / r.height), 1, 1).data);
}"""


def three_d(s: H.Session, tmp_path, monkeypatch) -> H.Session:
    """`s` with the 3D view on (`3` pressed, settings.json in `tmp_path`)."""
    monkeypatch.setattr(paths, "DATA", tmp_path)
    s.handle({"type": "key", "key": "3"})
    assert SET.map_3d(tmp_path) and s.presenter.view3d
    return s


def opened(chromium, s: H.Session, query: str = ""):
    """The fight of `s` served and opened in Chromium: (page, the server's session, errors), the 3D canvas made."""
    from fights.web import server as SV
    from web_browser import serving

    server = SV.Server(lambda: s.program)
    errors: list[str] = []

    class Opened:
        def __enter__(self):
            self.ctx = serving(server.app())
            url = self.ctx.__enter__()
            page = chromium.new_page(viewport={"width": 1600, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?cols=160&rows=45" + query)
            page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
            page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE})", timeout=15000)
            return page, next(iter(server.sessions.by_id.values())), errors

        def __exit__(self, *exc):
            return self.ctx.__exit__(*exc)

    return Opened()


def scene(page) -> None:
    """Skip unless the scene draws (a WebGL2 renderer was made), then wait for its first render."""
    if page.evaluate(MODE) != "gl":
        pytest.skip("this Chromium makes no WebGL2 renderer: the 3D view falls back to the flat map")
    page.wait_for_function(f"Number({CANVAS}.dataset.renders) > 0", timeout=15000)


def renders(page) -> int:
    return int(page.evaluate(f"{CANVAS}.dataset.renders"))


def project(page, point: tuple[float, float, float]) -> list[float]:
    return page.evaluate(PROJECT_JS, list(point))


def brightness(page, at: list[float]) -> int:
    r, g, b, _ = page.evaluate(PIXEL_JS, at)
    return r + g + b


# =========================================================================== the fallback


@pytest.mark.web
def test_no_gpu_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "No GPU": `?gpu=0` with `view3d` on: the flat map's canvas shows, no 3D canvas is drawn, the label
    "3D needs WebGL2" is over the map."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s, "&gpu=0") as (page, _srv, errors):
        assert page.evaluate(MODE) == "off"
        assert page.evaluate(f"getComputedStyle({CANVAS}).display") == "none"
        assert page.evaluate("getComputedStyle(document.querySelector('canvas[data-map=map]')).display") != "none"
        assert "3D needs WebGL2" in page.inner_text(".map3d-off")
        assert not errors


# =========================================================================== the scene


@pytest.mark.web
def test_the_overview_stays_flat_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The overview stays flat": `z` in 3D: the overview on the flat map (no 3D canvas); `z` again: back."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.keyboard.press("m")
        page.keyboard.press("z")
        page.wait_for_function(f"!{CANVAS}", timeout=15000)
        page.keyboard.press("z")
        page.wait_for_function(f"{MODE} === 'gl'", timeout=15000)
        assert not errors


@pytest.mark.web
def test_the_window_after_a_pan_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The window after a pan": a map wider than its pane panned right with shift+right: the scene shows
    the new window, the columns the flat map shows."""
    wide = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]
    s = three_d(light_room(tmp_path, rows=wide, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        m = srv.presenter.maps["map"]
        assert m.window.cols < 120  # noqa: PLR2004  the map is wider than its pane
        x0, before = m.window.x0, renders(page)
        page.keyboard.press("m")
        page.keyboard.press("Shift+ArrowRight")
        page.wait_for_function(f"Number({CANVAS}.dataset.renders) > {before}", timeout=15000)
        assert m.window.x0 > x0
        at = node_cell(srv, (m.window.x0, m.window.y0))
        want = f"{at[0]},{at[1]},{m.window.cols},{m.window.rows}"
        page.wait_for_function(f"{CANVAS}.dataset.window === '{want}'", timeout=15000)
        assert not errors


@pytest.mark.web
def test_a_lamps_light_on_a_wall_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A lamp's light on a wall": a dark room with a lamp three cells south of the north wall: that wall's
    south side is lit in front of the lamp, darker far from it (its north side faces away: the client's test)."""
    lamp = (5, 3)
    rows = with_light(OPEN, lamp)
    s = three_d(light_room(tmp_path, ("Aida Grassi", (16, 9)), ("Zoie Ross", (18, 9)), rows=rows), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        near_x, row = node_cell(srv, (lamp[0], 0))
        far_x, _ = node_cell(srv, (15, 0))
        near = brightness(page, project(page, (near_x + 0.5, 0.5, row + 1)))
        far = brightness(page, project(page, (far_x + 0.5, 0.5, row + 1)))
        assert near > far + 30, (near, far)  # noqa: PLR2004  lit, against the dark
        assert not errors


@pytest.mark.web
def test_a_foggy_alley_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A foggy alley": fog of density 0.45 in 3D: three fog planes from the fog layer's canvas."""
    s = three_d(light_room(tmp_path, dark=False, extra={"fog": {"density": 0.45}}), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"{CANVAS}.dataset.fog === '3'", timeout=15000)
        assert not errors


# =========================================================================== the mouse and the motions


@pytest.mark.web
def test_a_click_on_a_fighters_card_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A click on a fighter's card": a click on the card's ink, over the floor north of the fighter: the
    cell sent is the fighter's."""
    aida = (6, 6)
    s = three_d(light_room(tmp_path, ("Aida Grassi", aida), ("Zoie Ross", (12, 3)), dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        sent: list = []
        real = srv.map_mouse

        def spy(msg: dict) -> bool:
            sent.append(msg)
            return real(msg)

        srv.map_mouse = spy
        m = srv.presenter.maps["map"]
        x, z = node_cell(srv, aida)
        lean = math.radians(CARD_LEAN)
        up = 0.62 * PERSON_CELLS  # the torso: about two thirds up the card
        point = (x + 0.5, up * math.cos(lean), z + 0.5 + FOOT_AHEAD - up * math.sin(lean))
        assert point[2] - point[1] * math.tan(math.radians(TILT)) < z  # seen over the floor north of her
        page.mouse.click(*project(page, point))
        poll(page, lambda: any(msg["action"] == "up" for msg in sent))
        down = next(msg for msg in sent if msg["action"] == "down")
        assert m.cell_at(down["x"], down["y"]) == aida
        assert not errors


@pytest.mark.web
def test_a_turn_played_in_3d_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A turn played in 3D": a walk with motion on: the 3D view hides while the flat map plays the frames,
    and shows again once the client has sent `played`."""
    made = light_room(tmp_path, ("Aida Grassi", (3, 5)), ("Zoie Ross", (12, 5)), dark=False, motion=True)
    s = three_d(made, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.evaluate(
            """() => { window.__hid3d = false; const look = () => {
              const c = document.querySelector('canvas.map3d');
              if (c && c.style.display === 'none') window.__hid3d = true;
              requestAnimationFrame(look); }; look(); }"""
        )
        fp = srv.presenter
        m = fp.maps["map"]
        fp.dest = (3, 8)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: (3, 8) in {R.position(c) for c in fp.chars})
        page.wait_for_function("window.__hid3d === true", timeout=15000)
        poll(page, lambda: not m.playing)
        page.wait_for_function(f"{CANVAS}.style.display !== 'none'", timeout=15000)
        assert not errors
