"""The 3D view of the fight map in Chromium (web-map-3d): the scene the client builds from the map node, its fallback,
its mouse, its motions (map-3d-motion) and the flat map idle under it.

Every test carries `web`. A test that needs the scene drawn skips where Chromium makes no WebGL2 renderer (headless
Chromium on some machines refuses one: `scene()` says so); the fallback's test (`?gpu=0`) runs everywhere. The scene's
test hooks are on its canvas (`canvas.map3d`'s dataset: mode, renders, window, solids, cards, fog, view; and since
map-3d-cards soil, chest, actor, tags and rings; since map-3d-levels levels, floorDraws, ghosts, silhouettes, turning). The fights
are `test_web_light.light_room()`'s, their data root pointed at `tmp_path` before `v` is pressed (it writes
`settings.json` there).
"""

from __future__ import annotations

import itertools
import math

import pytest

from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.map import draw as MD
from fights.web import host as H
from test_map_3d import GAP, loft_fight
from test_web_light import OPEN, light_room, node_cell, with_light
from test_web_mapview import bottle_sheet
from web_browser import frames, key_window, on_server, poll, settled, silent, window_of

CARD_LEAN = 20  # degrees (web/client/src/map3d/cards.ts: LEAN)
PERSON_CELLS = 1.45  # a person's card's height in cells (cards.ts: PERSON_CELLS)
TILT = 38  # the camera's tilt from straight down (scene.ts: TILT)
FOOT_AHEAD = 0.3  # a card's foot south of its cell's centre (scene.ts: FOOT_AHEAD)
CANVAS = "document.querySelector('canvas.map3d')"
MODE = f"{CANVAS}?.dataset.mode"
CLOSEST = 2  # the rows the closest zoom shows (web/client/src/view.ts: CLOSEST)
# a point of the scene (x, y, z in cells) on the page: the canvas's projection x view matrix (its `view` hook)
PROJECT_JS = """([x, y, z]) => {
  const c = document.querySelector('canvas.map3d');
  const m = c.dataset.view.split(',').map(Number);
  const v = [0, 1, 2, 3].map((i) => m[i] * x + m[4 + i] * y + m[8 + i] * z + m[12 + i]);
  const r = c.getBoundingClientRect();
  return [r.left + ((v[0] / v[3] + 1) / 2) * r.width, r.top + ((1 - v[1] / v[3]) / 2) * r.height];
}"""
# PROJECT_JS for many points in one call (a round trip to a page busy drawing every frame is slow)
PROJECT_MANY_JS = f"(points) => points.map({PROJECT_JS})"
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
    """`s` in the 3D view (as `v` has the settings.json in `tmp_path` say)."""
    monkeypatch.setattr(paths, "DATA", tmp_path)
    s.handle({"type": "setting", "key": "map_3d", "value": True})
    assert SET.map_3d(tmp_path)
    return s


def opened(chromium, s: H.Session, query: str = "", *, flat: bool = False):
    """The fight of `s` served and opened in Chromium: (page, the server's session, errors), the 3D canvas made (none
    waited for when `flat`)."""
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
            if not flat:
                page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE})", timeout=15000)
            return page, next(iter(server.sessions.by_id.values())), errors

        def __exit__(self, *exc):
            return self.ctx.__exit__(*exc)

    return Opened()


def switch_view(page) -> None:
    """The map's view switched: `v` with the map focused (`m` leaves it focused when it is)."""
    page.keyboard.press("m")
    page.keyboard.press("v")


def scene(page) -> None:
    """Skip unless the scene draws (a WebGL2 renderer was made), then wait for its first render."""
    if page.evaluate(MODE) != "gl":
        pytest.skip("this Chromium makes no WebGL2 renderer: the 3D view falls back to the flat map")
    page.wait_for_function(f"Number({CANVAS}.dataset.renders) > 0", timeout=15000)


def hook(page, name: str) -> list[str]:
    """The 3D canvas's dataset hook `name`, split on `;` (none: [])."""
    return [v for v in (page.evaluate(f"{CANVAS}.dataset.{name} || ''") or "").split(";") if v]


def renders(page) -> int:
    return int(page.evaluate(f"{CANVAS}.dataset.renders"))


def project(page, point: tuple[float, float, float]) -> list[float]:
    return page.evaluate(PROJECT_JS, list(point))


def project_many(page, points: list[tuple[float, float, float]]) -> list[list[float]]:
    """`project` for every point of `points`, in one round trip."""
    return page.evaluate(PROJECT_MANY_JS, [list(p) for p in points])


def brightness(page, at: list[float]) -> int:
    r, g, b, _ = page.evaluate(PIXEL_JS, at)
    return r + g + b


def resting(page) -> None:
    """Wait until the 3D camera has glided to the browser's window."""
    page.wait_for_function(
        f"{CANVAS}.dataset.gliding === '0' && {CANVAS}.dataset.cam === "
        "document.querySelector('canvas[data-map=map]').dataset.window",
        timeout=30000,
    )


def inside(box: dict, at: list[float]) -> bool:
    """Whether a place on the page is in `box`."""
    return box["x"] < at[0] < box["x"] + box["width"] and box["y"] < at[1] < box["y"] + box["height"]


# =========================================================================== the fallback


@pytest.mark.web
def test_no_gpu_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "No GPU": `?gpu=0` in the 3D view: the flat map's canvas shows, no 3D canvas is drawn, the label
    "3D needs WebGL2" is over the map."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s, "&gpu=0") as (page, srv, errors):
        assert page.evaluate(MODE) == "off"
        assert page.evaluate(f"getComputedStyle({CANVAS}).display") == "none"
        assert page.evaluate("getComputedStyle(document.querySelector('canvas[data-map=map]')).display") != "none"
        assert "3D needs WebGL2" in page.inner_text(".map3d-off")
        x0, y0, *_ = window_of(page)[0]
        assert x0 >= 0 and y0 >= 0 and SET.map_3d(tmp_path)  # the flat map's window; the setting as the player left it
        assert not errors


# =========================================================================== the scene


@pytest.mark.web
def test_the_camera_after_a_pan_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The camera after a pan": a map wider than its pane panned right with shift+right: the scene holds
    the whole map all along, and the camera glides to the new window."""
    wide = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]
    s = three_d(light_room(tmp_path, rows=wide, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        first = window_of(page)[0]
        assert first[2] < 120  # noqa: PLR2004  the map is wider than its pane
        whole = page.evaluate(f"{CANVAS}.dataset.window")
        assert whole.split(",")[2:] == ["120", "12"]  # the whole map is in the scene
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 2)
        panned = key_window(page, "Control+ArrowRight")
        assert panned == [first[0] + MD.PAN, *first[1:]]
        want = ",".join(map(str, panned))
        page.wait_for_function(f"{CANVAS}.dataset.cam === '{want}'", timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.gliding === '0'", timeout=15000)
        assert page.evaluate(f"{CANVAS}.dataset.window") == whole  # nothing built again: the camera moved
        assert not errors


UNDER = (
    """([mx, my]) => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => {
    const canvas = """
    + CANVAS
    + """, box = canvas.getBoundingClientRect(), m = canvas.dataset.view.split(",").map(Number);
    const nx = (mx - box.left) / box.width * 2 - 1, ny = 1 - (my - box.top) / box.height * 2;
    // the floor's point (x, 0, z) that projects there: two equations of the view's matrix
    const [a, b, e] = [m[0] - nx * m[3], m[8] - nx * m[11], nx * m[15] - m[12]];
    const [c, d, f] = [m[1] - ny * m[3], m[9] - ny * m[11], ny * m[15] - m[13]];
    const det = a * d - b * c;
    done([(e * d - b * f) / det, (a * f - e * c) / det]);
})))"""
)  # the floor's point under the mouse, by the camera as drawn


@pytest.mark.web
def test_a_drag_holds_the_floor_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A drag holds the floor": the middle button held near the top of the 3D view and dragged down, across
    and back: the point pressed is under the mouse all along; released, the camera settles on the window. All of it
    with a server that doesn't answer (web-mapview, "A pan with a server that doesn't answer", in 3D), and no message
    of it when it does."""
    wide = ["#" * 60] + ["#" + "." * 58 + "#"] * 38 + ["#" * 60]
    s = three_d(light_room(tmp_path, rows=wide, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 2)
        for key in (*["Control+ArrowRight"] * 4, *["Control+ArrowDown"] * 4):
            key_window(page, key)  # away from the edges
        resting(page)
        box = page.locator("canvas.map3d").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 4
        page.mouse.move(x, y)
        with silent(page, srv, monkeypatch) as asked:
            page.mouse.down(button="middle")
            held = page.evaluate(UNDER, [x, y])
            first = window_of(page)[0]
            for dx, dy in [(0, 30), (0, 75), (20, 130), (90, 200), (170, 200), (120, 90), (30, 20), (-60, 5)]:
                page.mouse.move(x + dx, y + dy, steps=3)
                assert page.evaluate(UNDER, [x + dx, y + dy]) == pytest.approx(held, abs=0.05), (dx, dy)
            page.mouse.move(x, y + 150, steps=3)
            page.mouse.up(button="middle")
            frames(page, 2)
            left = window_of(page)[0]
            assert left[1] < first[1] - 2 and abs(left[0] - first[0]) <= 1  # straight down: no drift
            resting(page)
            view = page.evaluate(f"{CANVAS}.dataset.view")
        frames(page, 10)
        assert page.evaluate(f"{CANVAS}.dataset.view") == view and window_of(page)[0] == left
        assert not [a for a in asked if a not in {"move", "leave"}]
        assert not errors


@pytest.mark.web
def test_every_zoom_step_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Every zoom step", "Past the map's edge" and web-mapview's "The same room at every zoom", in 3D: a
    fight opens on a small room fitted, and no step goes farther; panned, then all the way in, the window shrinks and
    its middle stays, the map's box as tall all along, and a person at the end is over half of it. Then far up and
    left: the window's middle on the map's first cell, the window starting off the map; `v`: the tactical view's
    window inside it."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        (_x, _y, cols, rows), zoom = window_of(page)
        assert zoom > 1 and cols >= 16 and rows >= 10  # noqa: PLR2004  fitted: the whole room and as big as it goes
        tall = lambda: page.evaluate("document.querySelector('.map-stage').getBoundingClientRect().height")  # noqa: E731  read again at each zoom
        height, middle = tall(), lambda w: (w[0] + w[2] // 2, w[1] + w[3] // 2)
        assert (key_window(page, "Control+Minus"), window_of(page)[1]) == ([_x, _y, cols, rows], zoom)
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 2)
        seen = [key_window(page, "Control+ArrowRight")]
        while True:
            seen.append(key_window(page, "Control+Equal"))
            if window_of(page)[1] == zoom:
                seen.pop()
                break
            zoom = window_of(page)[1]
            assert tall() == height
        assert all(a[2] >= b[2] and a[3] >= b[3] for a, b in itertools.pairwise(seen)) and seen[-1][3] == CLOSEST, seen
        resting(page)
        x, y = (v + 0.5 for v in middle(seen[-1]))
        up, back = PERSON_CELLS * math.cos(math.radians(CARD_LEAN)), PERSON_CELLS * math.sin(math.radians(CARD_LEAN))
        head, foot = project_many(page, [(x, up, y + FOOT_AHEAD - back), (x, 0, y + FOOT_AHEAD)])
        assert foot[1] - head[1] > page.locator("canvas.map3d").bounding_box()["height"] / 2
        assert all(max(abs(p - q) for p, q in zip(middle(w), middle(seen[0]), strict=True)) <= 1 for w in seen), seen
        for _ in range(6):
            page.keyboard.press("Control+ArrowLeft")
            page.keyboard.press("Control+ArrowUp")
        frames(page, 2)
        edge = window_of(page)[0]
        assert middle(edge) == (0, 0) and edge[0] < 0 and edge[1] < 0
        switch_view(page)
        page.wait_for_function(f"!{CANVAS} && {FLAT}.dataset.paused === '0'", timeout=15000)
        assert window_of(page)[0][:2] == [0, 0]
        assert not errors


@pytest.mark.web
def test_a_click_off_the_window_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "A click on a cell" and "A click off the window": a floor cell of the level outside the window but in
    the 3D view's sight: the host takes the press and the release on that very cell; so for one in the window."""
    wide = ["#" * 60] + ["#" + "." * 58 + "#"] * 38 + ["#" * 60]
    s = three_d(light_room(tmp_path, rows=wide, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 2)
        for key in ("Control+ArrowRight", "Control+ArrowRight", "Control+ArrowDown", "Control+ArrowDown"):
            key_window(page, key)
        resting(page)
        x0, y0, cols, rows = window_of(page)[0]
        box = page.locator("canvas.map3d").bounding_box()
        off = next(  # just past an edge, where the canvas still shows it
            c
            for c in [(x0 - 1, y0 + 2), (x0 + cols, y0 + 2), (x0 + cols // 2, y0 - 1)]
            if 0 < c[0] < 59 and 0 < c[1] < 39 and inside(box, project(page, (c[0] + 0.5, 0, c[1] + 0.5)))
        )
        sent: list = []
        real = srv.map_mouse
        monkeypatch.setattr(srv, "map_mouse", lambda msg: sent.append(msg) or real(msg))
        for cell in ((x0 + cols // 2, y0 + rows // 2), off):
            sent.clear()
            page.mouse.click(*project(page, (cell[0] + 0.5, 0, cell[1] + 0.5)))
            poll(page, lambda: any(m["action"] == "up" for m in sent))
            assert [(m["x"], m["y"]) for m in sent if m["action"] in {"down", "up"}] == [cell, cell]
        assert not errors


@pytest.mark.web
def test_a_lamps_light_on_a_wall_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A lamp's light on a wall": a dark room with a lamp three cells south of the north wall: that wall's
    south side is lit in front of the lamp, darker far from it (its north side faces away: the client's test)."""
    lamp = (5, 3)
    rows = with_light(OPEN, lamp)
    s = three_d(
        light_room(tmp_path, ("Aida Grassi", (16, 9)), ("Zoie Ross", (18, 9)), rows=rows), tmp_path, monkeypatch
    )
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        near_x, row = node_cell(srv, (lamp[0], 0))
        far_x, _ = node_cell(srv, (15, 0))
        near = brightness(page, project(page, (near_x + 0.5, 0.5, row + 1)))
        far = brightness(page, project(page, (far_x + 0.5, 0.5, row + 1)))
        assert near > far + 30, (near, far)  # noqa: PLR2004  lit, against the dark
        assert not errors


@pytest.mark.web
def test_sharp_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Sharp": the canvas's drawing buffer is its box in device pixels (no resampling), and with the side
    overlay on each fighter's name tag is the page's text over it, on whole pixels."""
    s = three_d(
        light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 3)), dark=False), tmp_path, monkeypatch
    )
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.keyboard.press("Control+i")  # the tags are the side overlay's (map-3d-cards)
        shown = "[...document.querySelectorAll('.map3d-labels .map3d-tag')].filter((e) => e.style.display !== 'none')"
        page.wait_for_function(f"{shown}.length === 2", timeout=15000)  # a tag is hidden until a frame places it
        box = page.evaluate(
            f"""(() => {{ const c = {CANVAS}, r = c.getBoundingClientRect(), d = devicePixelRatio;
            return [c.width, c.height, r.width * d, r.height * d]; }})()"""
        )
        assert box[0] == box[2] and box[1] == box[3], box
        tags = page.evaluate(
            """Array.from(document.querySelectorAll('.map3d-labels .map3d-tag')).map((e) => {
              const r = e.getBoundingClientRect(); return [e.textContent, r.left % 1, r.top % 1, e.style.display]; })"""
        )
        labels = sorted(t[0] for t in tags)
        assert labels == sorted(MD.label_of(n, ["Aida Grassi", "Zoie Ross"]) for n in ("Aida Grassi", "Zoie Ross"))
        assert all(t[3] != "none" for t in tags)
        box_left = page.evaluate(f"{CANVAS}.getBoundingClientRect().left % 1")
        assert all(abs(t[1] - box_left) < 0.01 for t in tags)  # noqa: PLR2004  whole pixels from the canvas's corner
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
        x, z = node_cell(srv, aida)
        lean = math.radians(CARD_LEAN)
        up = 0.62 * PERSON_CELLS  # the torso: about two thirds up the card
        point = (x + 0.5, up * math.cos(lean), z + 0.5 + FOOT_AHEAD - up * math.sin(lean))
        assert point[2] - point[1] * math.tan(math.radians(TILT)) < z  # seen over the floor north of her
        page.mouse.click(*project(page, point))
        poll(page, lambda: any(msg["action"] == "up" for msg in sent))
        down = next(msg for msg in sent if msg["action"] == "down")
        assert (down["x"], down["y"]) == aida
        assert not errors


# =========================================================================== motions in 3D (map-3d-motion)

# every display frame, a hook of the 3D canvas (or the flat map's) recorded while it changes: window.__rec
RECORD_JS = """(read) => { window.__rec = []; const f = new Function('c', 'm', 'return ' + read);
  const look = () => { const c = document.querySelector('canvas.map3d'), m = document.querySelector('canvas[data-map=map]');
    const v = c && m ? f(c, m) : undefined;
    if (v !== undefined && v !== window.__rec[window.__rec.length - 1]) window.__rec.push(v);
    requestAnimationFrame(look); }; look(); }"""


# the page's clock moved by its display frames, STEADY_MS at most each: on a busy machine a motion then takes longer
# instead of losing the frames between its steps (Player.settle() waits at a step's start when the display is behind)
STEADY_MS = 25
STEADY_JS = """(most) => { const real = performance.now.bind(performance), raf = window.requestAnimationFrame.bind(window);
  let at = real(), seen = at, frame = null;
  performance.now = () => at;
  window.requestAnimationFrame = (fn) => raf((stamp) => {
    if (stamp !== frame) { frame = stamp; const now = real(); at += Math.min(now - seen, most); seen = now; }
    fn(at); }); }"""


def steady(page) -> None:
    """Make the page's clock steady (STEADY_JS), for a test of what shows between a motion's steps."""
    page.evaluate(STEADY_JS, STEADY_MS)


def record(page, read: str) -> None:
    """Record `read` (a JS expression of `c`, the 3D canvas, and `m`, the flat map's) on every display frame."""
    page.evaluate(RECORD_JS, read)


def recorded(page) -> list:
    return page.evaluate("window.__rec")


def place_of(places: str, fid: str) -> list[float]:
    """A card's entry in the `places` hook: x, y, z (its centre and its height), its turn, then its flash."""
    entry = next(e for e in places.split(";") if e.startswith(fid + ":"))
    x, y, z, turn, _flash = entry.split(":", 1)[1].split(",")
    return [float(x), float(y), float(z), float(turn)]


def room(tmp_path, *fighters: tuple[str, tuple[int, int]], callouts: bool = False) -> H.Session:
    """A web fight with motion in an open room 16 x 10 (callouts only when asked), seed 5 (the first named first; `name@path`:
    a sheet of the test's own)."""
    import json

    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    path = tmp_path / "open.json"
    path.write_text(json.dumps({"name": "Room", "rows": ["." * 16] * 10, "legend": {}}), encoding="utf-8")
    places = [a for nm, (x, y) in fighters for a in ("--place", f"{nm.split('@')[0]}={x},{y}")]
    p = F.parser()
    args = p.parse_args(
        [
            *(nm.split("@")[-1] for nm, _ in fighters),
            "--map",
            str(path),
            *places,
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "5",
        ]
        + ([] if callouts else ["--callouts", "off"])
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), (160, 45))
    s.set_layers(on=True)
    s.view_message()
    return s


def holding_molotov(fp) -> None:
    """The actor holds a molotov (lob_firebomb)."""
    import copy

    actor = R.fid(fp.actor)
    molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
               "inflicts": ["burning"]}  # fmt: skip
    fp.session.state = fp.session.state.with_status(
        actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
    )
    fp.board.refresh_map()


@pytest.mark.web
def test_a_walk_in_3d_in_chromium(chromium, tmp_path, monkeypatch):
    """A walk with motion on in 3D: the 3D view stays shown, Aida's card passes between the cells she walks, rising
    off the floor on the way, and stands on her new cell at the motion's end."""
    s = three_d(room(tmp_path, ("Aida Grassi", (3, 5)), ("Zoie Ross", (12, 5))), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        steady(page)
        record(page, "c.style.display + '|' + (c.dataset.places || '')")
        fp = srv.presenter
        m = fp.maps["map"]
        fp.dest = (3, 8)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: (3, 8) in {R.position(c) for c in fp.chars})
        poll(page, lambda: not m.playing)
        x, z = node_cell(srv, (3, 8))
        page.wait_for_function(
            f"({CANVAS}.dataset.places || '').includes('aida_grassi:{x + 0.5:.3f},0.000,{z + 0.5:.3f}')"
        )
        seen = recorded(page)
        assert all(not v.startswith("none") for v in seen)  # never hidden
        aida = [place_of(v.split("|", 1)[1], "aida_grassi") for v in seen if "aida_grassi:" in v]
        z0, z1 = node_cell(srv, (3, 5))[1] + 0.5, z + 0.5
        assert any(z0 < zz < z1 and zz % 1 != 0.5 for _x, _y, zz, _t in aida)  # between two cells: a slide
        assert any(0 < y < 0.15 for _x, y, _z, _t in aida)  # a hop on the way  # noqa: PLR2004
        # her light is read where she stands now, not where her card was made
        assert f"aida_grassi:{x + 0.5:.3f},{z + 0.5:.3f}" in page.evaluate(f"{CANVAS}.dataset.lit").split(";")
        assert not errors


@pytest.mark.web
def test_a_card_knocked_down_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A knockdown": Aida at 4,4 trips Zoie at 5,4, who falls to the right: after the motion's last frame
    Zoie's card turns down to the right on the lying clock (a share between 0 and 1 seen) and lies flat (1).

    map-3d-cards: "Down with the card" (the overlay off: no tag, her chest label unchanged) and "A fighter down in the
    overlay" (ctrl+i: her tag over the lying card)."""
    from fights.engine import dice as D

    s = three_d(room(tmp_path, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4))), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        record(page, "c.dataset.places || ''")
        fp = srv.presenter
        assert fp.actor["name"] == "Aida Grassi"

        def ready() -> None:
            fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
            fp.action_id = "trip"
            fp.actions.rebuild_actions()

        on_server(srv, ready)  # after what the server is answering, which may choose an action itself
        page.keyboard.press("x")
        poll(page, lambda: R.has(next(c for c in fp.chars if R.fid(c) == "zoie_ross"), "prone"))
        page.wait_for_function("window.__rec.some((v) => v.includes(',1.00,'))", timeout=15000)
        turns = [place_of(v, "zoie_ross")[3] for v in recorded(page) if "zoie_ross:" in v]
        assert 1.0 in turns
        assert any(0 < t < 1 for t in turns)  # turning, not jumping
        assert all(t >= 0 for t in turns)  # to the right
        zoie = MD.label_of("Zoie Ross", [c["name"] for c in fp.chars])
        assert hook(page, "tags") == []  # the overlay off: no tag
        assert f"zoie_ross={zoie}" in hook(page, "chest")  # her label on the lying card
        assert not page.query_selector_all(".map3d-labels .map3d-tag")
        page.keyboard.press("Control+i")
        page.wait_for_function(f"{CANVAS}.dataset.tags.split(';').includes('zoie_ross')", timeout=15000)
        assert not errors


def firebomb_room(tmp_path, monkeypatch) -> H.Session:
    """Aida at 4,5 holding a molotov, Zoie at 10,5, in 3D."""
    s = room(tmp_path, ("Aida Grassi", (4, 5)), ("Zoie Ross", (10, 5)))
    holding_molotov(s.presenter)
    return three_d(s, tmp_path, monkeypatch)


def lob(srv) -> None:
    """Aida lobs her firebomb onto 10,5."""
    fp = srv.presenter
    assert fp.actor["name"] == "Aida Grassi"
    fp.action_id = "lob_firebomb"
    fp.aim = (10, 5)
    fp.actions.rebuild_actions()


def vfx_of(entry: str) -> list[int]:
    """The `vfx` hook's counts: tongues, glows, cubes, specks, trail."""
    return [int(v) for v in entry.split(",")]


@pytest.mark.web
def test_a_firebomb_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "A firebomb" and "A thrown knife": Aida lobs a firebomb onto 10,5 in 3D: the flight flies 0.7 over
    the floor along its line, its trail's specks behind it on the line; tongues and glows stand on the burning cells
    (the scene's own pieces: no effect plane, no texture sent), embers rise, and the fire lights the map (the light
    layer told of it)."""
    with opened(chromium, firebomb_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        record(page, "(c.dataset.shots || '') + '#' + (c.dataset.vfx || '')")
        lob(srv)
        page.keyboard.press("x")
        page.wait_for_function(f"Number({CANVAS}.dataset.embersMax || 0) > 0", timeout=15000)
        page.wait_for_function(f"Number({CANVAS}.dataset.fireLit || 0) > 0", timeout=15000)
        poll(page, lambda: not srv.presenter.maps["map"].playing)
        seen = recorded(page)
        counts = [vfx_of(v.split("#")[1]) for v in seen if v.split("#")[1]]
        assert any(c[0] > 0 for c in counts)  # tongues
        assert any(c[1] > 0 for c in counts)  # glows
        assert page.evaluate(f"{CANVAS}.dataset.planes") == "0"
        assert page.evaluate(f"{CANVAS}.dataset.uploads") is None
        shots = [shot for v in seen for shot in v.split("#")[0].split(";") if shot]
        assert shots, "no shot seen"
        (ax, az), (bx, _bz) = node_cell(srv, (4, 5)), node_cell(srv, (10, 5))
        trailed = 0
        for shot in shots:
            head, *trail = ([float(v) for v in p.split(",")] for p in shot.split("|"))
            for x, y, z in [head, *trail]:
                assert y == pytest.approx(0.7)
                assert ax + 0.5 - 1e-3 <= x <= bx + 0.5 + 1e-3 and z == pytest.approx(az + 0.5)
            assert all(x <= head[0] + 1e-3 for x, _y, _z in trail)  # behind its head
            trailed += bool(trail)
        assert trailed
        assert not errors


@pytest.mark.web
def test_ended_by_a_key_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Ended by a key": a key while the firebomb burns in 3D: no tongue, glow or ember of it is drawn from
    the next display frame on."""
    with opened(chromium, firebomb_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        record(page, "(c.dataset.vfx || '') + '|' + (c.dataset.embers || '0')")
        lob(srv)
        page.keyboard.press("x")
        page.wait_for_function("window.__rec.some((v) => Number(v.split(',')[0]) > 0)", timeout=15000)
        page.evaluate("document.addEventListener('keydown', () => { window.__cutAt ??= window.__rec.length; }, true)")
        page.keyboard.press("ArrowRight")  # any key ends the motion
        frames(page, 20)
        after = recorded(page)[page.evaluate("window.__cutAt") :]
        assert after, "nothing recorded after the key"
        for v in after:
            counts, embers = v.split("|")
            assert vfx_of(counts)[:2] == [0, 0] and embers == "0", after
        assert not errors


@pytest.mark.web
def test_a_stabs_spurts_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A stab's spurts": gore on, a fresh stab's spray arrives in 3D: its pieces fly (`airborne` above 0),
    then none does, and the scene is drawn again after they land (the floor shows them)."""
    gore_on(monkeypatch)
    s = three_d(light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (9, 6)), dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        record(page, "(c.dataset.airborne || '0') + '|' + c.dataset.renders")
        fp = srv.presenter
        before = tuple(fp.session.state.marks)
        monkeypatch.setattr(fp.session, "marks_before", lambda: before)  # the mark made by "the change shown"
        with_marks(fp, {"at": (8, 6), "kind": "spray", "seed": 777, "round": 1, "dir": (1, 0), "cut": "stab"})
        page.keyboard.press("ArrowRight")  # the client gets the patch with the mark
        page.wait_for_function("window.__rec.some((v) => Number(v.split('|')[0]) > 0)", timeout=15000)
        page.wait_for_function(
            "(() => { const r = window.__rec, i = r.findIndex((v) => Number(v.split('|')[0]) > 0);"
            " return r.slice(i).some((v) => v.split('|')[0] === '0'); })()",
            timeout=15000,
        )
        frames(page, 10)
        seen = recorded(page)
        flying = next(i for i, v in enumerate(seen) if int(v.split("|")[0]) > 0)
        landed = next(i for i, v in enumerate(seen) if i > flying and v.split("|")[0] == "0")
        assert int(page.evaluate(f"{CANVAS}.dataset.renders")) > int(seen[landed].split("|")[1])  # drawn again since
        assert not errors


@pytest.mark.web
def test_the_flat_map_keeps_its_look_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The flat map keeps its look": the map flat, a firebomb: the flat fire layer draws its flames and no
    3D canvas is made."""
    s = room(tmp_path, ("Aida Grassi", (4, 5)), ("Zoie Ross", (10, 5)))
    holding_molotov(s.presenter)
    with opened(chromium, s, flat=True) as (page, srv, errors):
        page.evaluate(FLAT_FIRE_JS)
        lob(srv)
        page.keyboard.press("x")
        page.wait_for_function("window.__fire === true", timeout=15000)
        assert page.evaluate(f"!{CANVAS}")
        assert not errors


# whether the flat map's fire layer draws a flame on some display frame: its GL canvas shown, or its 2D canvas inked
FLAT_FIRE_JS = """() => { window.__fire = false;
  const look = () => {
    const gl = document.querySelector('canvas.effects-gl'), flat = document.querySelector('canvas.effects');
    if (gl && gl.style.display !== 'none') window.__fire = true;
    else if (flat && flat.width > 1) {
      const d = flat.getContext('2d').getImageData(0, 0, flat.width, flat.height).data;
      for (let i = 3; i < d.length; i += 4) if (d[i]) { window.__fire = true; break; }
    }
    if (!window.__fire) requestAnimationFrame(look);
  };
  look(); }"""


CALLS = (
    "() => { const canvas = "
    + CANVAS
    + """, box = canvas.getBoundingClientRect(), m = canvas.dataset.view.split(",").map(Number);
    const at = (x, z) => { const w = m[3] * x + m[11] * z + m[15];
        return [((m[0] * x + m[8] * z + m[12]) / w + 1) / 2 * box.width, (1 - (m[1] * x + m[9] * z + m[13]) / w) / 2 * box.height]; };
    const out = {};
    for (const [c, r, text] of window.__calls) {
        const el = [...document.querySelectorAll(".map3d-callout")].find((e) => e.textContent === text).getBoundingClientRect();
        const cell = at(c + 1, r + 0.5)[0] - at(c, r + 0.5)[0];
        out[`${text}@${c},${r}`] = [el.left - box.left, el.top - box.top, el.right - box.left, el.bottom - box.top, at(c + 0.5, r + 0.5), cell];
    }
    return out; }"""
)  # each callout's box and its cell's middle on the canvas (CSS pixels), and that cell's width


@pytest.mark.web
def test_a_miss_called_out_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A miss called out": a jab that misses, callouts on: the 3D view shows the tag "miss"."""
    from fights.engine import dice as D

    s = three_d(room(tmp_path, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)), callouts=True), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        record(page, "c.dataset.callouts || ''")
        fp = srv.presenter
        assert fp.actor["name"] == "Aida Grassi"
        fp.dice = D.Scripted({"attack": 1, "defense": 10}, otherwise=5, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: len(fp.session.entries) > 1)
        page.wait_for_function("window.__rec.some((v) => v.split(';').includes('miss'))", timeout=15000)
        page.wait_for_function(
            "Array.from(document.querySelectorAll('.map3d-labels .map3d-callout')).some((e) => e.textContent === 'miss')",
            timeout=15000,
        )  # the page's text, over the canvas
        m = fp.maps["map"]
        poll(page, lambda: not m.playing)
        m.held = (
            ("actor", (4, 4), "heavy hook", "bold"),
            ("target", (5, 4), "miss", "bold"),
            ("trap", (9, 7), "trap!", "bold"),
        )
        monkeypatch.setattr(m, "clear_callouts", lambda: False)  # the key that sends them would end them
        page.keyboard.press("m")
        page.evaluate("document.fonts.ready")
        page.wait_for_function(
            f"{CANVAS}.dataset.callouts === 'heavy hook;miss;trap!' && {CANVAS}.dataset.gliding === '0'"
        )
        frames(page, 2)
        calls = [[*node_cell(srv, c), t] for c, t in (((4, 4), "heavy hook"), ((5, 4), "miss"), ((9, 7), "trap!"))]
        page.evaluate("(c) => { window.__calls = c; }", calls)
        got = page.evaluate(CALLS)
        for text, (x, y) in {"heavy hook": (4, 4), "miss": (5, 4), "trap!": (9, 7)}.items():
            left, top, right, bottom, feet, cell = got[f"{text}@{','.join(map(str, node_cell(srv, (x, y))))}"]
            assert abs((left + right) / 2 - feet[0]) < cell / 3, text  # centred over its fighter (or its cell)
            assert 0 < feet[1] - bottom < 3.2 * cell, (
                text
            )  # above the feet: over the head, or raised past a neighbour's
        (al, at, ar, ab), (bl, bt, br, bb) = (v[:4] for k, v in got.items() if not k.startswith("trap"))
        assert ar <= bl or br <= al or ab <= bt or bb <= at  # neither covers the other
        assert not errors


@pytest.mark.web
def test_sides_shown_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Sides shown": ctrl+i in 3D: every card drawn flat in its side's colour with its ring and its name tag;
    ctrl+i again: lit as before, the rings and the tags gone."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        assert page.evaluate(f"{CANVAS}.dataset.sides") == "0"
        assert hook(page, "tags") == hook(page, "rings") == []
        page.keyboard.press("Control+i")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '1'", timeout=15000)
        both = ["aida_grassi", "zoie_ross"]
        assert sorted(hook(page, "tags")) == sorted(hook(page, "rings")) == both
        page.wait_for_function("document.querySelectorAll('.map3d-labels .map3d-tag').length === 2", timeout=15000)
        page.keyboard.press("Control+i")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '0'", timeout=15000)
        assert hook(page, "tags") == hook(page, "rings") == []
        assert not page.query_selector_all(".map3d-labels .map3d-tag")
        assert not errors


@pytest.mark.web
def test_back_to_flat_after_a_turn_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Back to flat after a turn": a walk played in 3D, the flat map idle meanwhile (paused, not painted);
    `v`: the flat map is painted from the transition's start, under the 3D canvas (map-3d-tactical-transition), with
    Aida on her new cell, and shows once the transition ends."""
    s = three_d(room(tmp_path, ("Aida Grassi", (3, 5)), ("Zoie Ross", (12, 5))), tmp_path, monkeypatch)
    flat = "document.querySelector('canvas[data-map=map]')"
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{flat}.dataset.paused === '1'", timeout=15000)
        draws = page.evaluate(f"{flat}.dataset.draws || '0'")
        fp = srv.presenter
        m = fp.maps["map"]
        fp.dest = (3, 8)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: (3, 8) in {R.position(c) for c in fp.chars})
        poll(page, lambda: not m.playing)
        assert page.evaluate(f"{flat}.dataset.draws || '0'") == draws  # nothing painted while 3D showed
        record(page, "(c.dataset.morph || '') + '|' + m.dataset.paused + '|' + m.dataset.draws")
        switch_view(page)
        page.wait_for_function(f"!{CANVAS} && {flat}.dataset.paused === '0'", timeout=15000)
        assert int(page.evaluate(f"{flat}.dataset.draws")) > int(draws)
        # painted while the 3D canvas still covered it, from the transition's first frame on
        under = [e.split("|") for e in recorded(page) if e.split("|")[0].startswith("tactical")]
        assert under and all(paused == "0" and int(n) > int(draws) for _, paused, n in under), under
        assert not errors


# =========================================================================== the cards (map-3d-cards)

SIDE_RADIUS = 0.46  # the side ring's outer radius, of the footprint (scene.ts: SIDE_RADIUS)
ACTOR_RING = (1.04, 1.14)  # the actor's marker, of that radius (scene.ts: ACTOR_RING)


def gore_on(monkeypatch) -> None:
    """The gore flag on (settings.gore())."""
    monkeypatch.setattr(SET, "gore", lambda _data=None: True)


def soiled(fp, name: str, soil: dict) -> str:
    """Fighter `name` of 20 max HP with `soil` (HP by look), the map drawn again: their id."""
    fid = next(R.fid(c) for c in fp.chars if c["name"] == name)
    fp.session.set_status(fid, {**fp.session.state.fighters[fid], "max_hp": 20, "soil": soil})
    fp.board.refresh_map()
    return fid


def soil_keys(page) -> list[str]:
    """The `soil` hook's entries as `key=coats` (the look and the floor's tone left out)."""
    return [e.split("|")[0] for e in hook(page, "soil")]


@pytest.mark.web
def test_a_bloodied_card_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A bloodied card": gore on, the fighter not acting of plain blood with soil {"blood": 0.5}: the
    canvas's `soil` hook names their key with a full blood coat (the picture's pixels: the client's tests)."""
    gore_on(monkeypatch)
    s = light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 3)), dark=False)
    fp = s.presenter
    other = next(c["name"] for c in fp.chars if c is not fp.actor)
    fid = soiled(fp, other, {"blood": 10})
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.soil || '') !== ''", timeout=15000)
        assert soil_keys(page) == [f"{fid}=blood8"]
        assert not errors


@pytest.mark.web
def test_gore_off_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Gore off": the bloodied fighter of "A bloodied card" with the gore flag off: the `soil` hook is
    empty."""
    s = light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 3)), dark=False)
    fp = s.presenter
    soiled(fp, next(c["name"] for c in fp.chars if c is not fp.actor), {"blood": 10})
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        assert hook(page, "soil") == []
        assert not errors


@pytest.mark.web
def test_printed_two_fighters_and_a_dragon_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Printed" and "Two fighters and a dragon": Aida, Zoie and a Wyrm of footprint 3, the side overlay
    off: three cards (the Wyrm's 3 cells wide, the others 1.45 tall), the `chest` hook names each one's label, and no
    name tag or side ring shows (none is an element of the page)."""
    from test_web_mapview import fire_fight, icon_sheet

    s = fire_fight(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (6, 2)), (icon_sheet(tmp_path), (10, 4)))
    s.view_message()
    fp = s.presenter
    names = [c["name"] for c in fp.chars]
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 3", timeout=15000)
        cards = {e.split(":")[0]: e.split(":")[1:] for e in hook(page, "cards")}
        wyrm = next(R.fid(c) for c in fp.chars if c["name"] == "Wyrm")
        assert cards[wyrm][:2] == ["3.00", "3.00"]
        assert all(cards[k][1] == f"{PERSON_CELLS:.2f}" for k in cards if k != wyrm)
        assert sorted(hook(page, "chest")) == sorted(f"{R.fid(c)}={MD.label_of(c['name'], names)}" for c in fp.chars)
        assert hook(page, "tags") == hook(page, "rings") == []
        assert not page.query_selector_all(".map3d-labels .map3d-tag")
        assert not errors


@pytest.mark.web
def test_a_fighter_with_a_portrait_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A fighter with a portrait": Aida's sheet names the red and white `halves`: her card is it (the
    `portraits` hook), as tall as Zoie's person, and its red and white are on the screen, side by side on her legs.
    Scenario "None on a portrait": only Zoie's card has its label printed. Scenario "A portrait in the overlay": hers
    is the one card bordered (the `borders` hook)."""
    from test_portraits import portrait_sheet
    from test_web_mapview import fire_fight

    s = fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "halves"), (6, 6)), ("Zoie Ross", (10, 6)))
    s.view_message()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        assert hook(page, "portraits") == ["aida_grassi=halves"]
        assert [e.split("=")[0] for e in hook(page, "chest")] == ["zoie_ross"]  # no label on a portrait
        page.keyboard.press("Control+i")  # the side overlay: her border, with both rings and tags
        page.wait_for_function(f"{CANVAS}.dataset.borders === 'aida_grassi'", timeout=15000)
        assert sorted(hook(page, "tags")) == sorted(hook(page, "rings")) == ["aida_grassi", "zoie_ross"]
        page.keyboard.press("Control+i")
        page.wait_for_function(f"{CANVAS}.dataset.borders === ''", timeout=15000)
        cards = {e.split(":")[0]: e.split(":")[1:3] for e in hook(page, "cards")}
        assert cards["aida_grassi"] == cards["zoie_ross"] == ["1.45", f"{PERSON_CELLS:.2f}"]
        lean, up = math.radians(CARD_LEAN), 0.3  # a point of her legs, that far up the card
        x, y = node_cell(s, (6, 6))
        spots = [(x + 0.5 + dx, up * math.cos(lean), y + 0.5 + FOOT_AHEAD - up * math.sin(lean)) for dx in (-0.1, 0.1)]
        red, white = (page.evaluate(PIXEL_JS, at) for at in project_many(page, spots))
        assert red[0] > 2 * red[1] and red[0] > 2 * red[2]
        assert max(white[:3]) - min(white[:3]) < 60 < min(white[:3])  # noqa: PLR2004  near neutral, and light
        assert not errors


@pytest.mark.web
@pytest.mark.parametrize("lying", [False, True], ids=["standing", "lying"])
def test_a_ragdoll_in_chromium(chromium, tmp_path, monkeypatch, lying):
    """Scenarios "A death seen", "Killed while down" and "Opened again": Zoie, whose portrait has parts, is killed by a
    jab. Her fall runs, then rests (the `falls` hook), her card never still alive once it started; one killed lying is
    flat on every frame. After a reload she is at rest at once, with the soil she had. The one killed lying wears a
    skirt (fighter-garments, Requirement "Garments in a fall")."""
    from fights.engine import dice as D
    from test_portraits import portrait_sheet

    gore_on(monkeypatch)
    s = room(
        tmp_path,
        ("Aida Grassi", (4, 4)),
        (portrait_sheet(tmp_path, "zoie_ross", "skirted" if lying else "jointed"), (5, 4)),
    )
    fp = s.presenter
    was = fp.session.state.fighters["zoie_ross"]
    now = {"max_hp": 8, "hp": 1}
    if lying:
        now = {"max_hp": 20, "hp": -10, "conditions": {**was["conditions"], "prone": None, "down": None}}
        now["fell"] = {"side": 1}
    fp.session.set_status("zoie_ross", {**was, **now, "soil": {"blood": 3, "burnt": 3}})
    fp.board.refresh_map()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        record(page, "(c.dataset.falls || '') + '|' + (c.dataset.places || '')")
        fp = srv.presenter
        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        seen = [v.split("|", 1) for v in recorded(page) if "zoie_ross:" in v]
        falls = [f for f, _ in seen]
        start, rest = falls.index("zoie_ross,running"), falls.index("zoie_ross,rest")
        assert set(falls[:start]) == {""}
        assert set(falls[start:rest]) == {"zoie_ross,running"}
        turns = [place_of(places, "zoie_ross")[3] for _, places in seen]
        assert set(turns) == {1.0} if lying else (turns[0] == 0 and turns[-1] == 1)
        fell = fp.session.state.fighters["zoie_ross"]["fell"]
        assert (fell["stood"], fell["push"], fell["room"]) == (not lying, [1, 0], [3, 3, 3, 3])
        soil = next(k for k in soil_keys(page) if k.startswith("zoie_ross="))
        page.reload()
        page.wait_for_function(f"({CANVAS}?.dataset.falls || '') !== ''", timeout=15000)
        assert hook(page, "falls") == ["zoie_ross,rest"]
        assert soil in soil_keys(page)
        assert not errors


@pytest.mark.web
def test_a_knockdown_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "A knockdown" and "Hit while down" (map-3d-ragdoll): Zoie, whose portrait has parts, is downed alive
    by a jab and goes limp; the next jab hurts her and leaves her there; one that kills her throws her on from that pose."""
    from fights.engine import dice as D
    from test_portraits import portrait_sheet

    s = room(tmp_path, ("Aida Grassi", (4, 4)), (portrait_sheet(tmp_path, "zoie_ross", "jointed"), (5, 4)))
    fp = s.presenter
    fp.session.set_status("zoie_ross", {**fp.session.state.fighters["zoie_ross"], "max_hp": 60, "hp": 1})
    fp.board.refresh_map()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        record(page, "(c.dataset.falls || '') + '|' + (c.dataset.places || '')")
        fp = srv.presenter

        def ready() -> None:
            fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
            fp.action_id = "jab"
            fp.actions.rebuild_actions()

        def jab() -> None:
            on_server(srv, ready)  # after what the server is answering, which may choose an action itself
            page.keyboard.press("x")

        jab()
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        assert "zoie_ross,running" in {v.split("|", 1)[0] for v in recorded(page)}
        zoie = lambda: fp.session.state.fighters["zoie_ross"]  # noqa: E731  read again each time
        thrown, hp, seen = zoie()["fell"], zoie()["hp"], len(recorded(page))
        jab()
        poll(page, lambda: zoie()["hp"] < hp and not srv.presenter.maps["map"].playing)
        assert zoie()["fell"] == thrown and hook(page, "falls") == ["zoie_ross,rest"]
        on_server(srv, lambda: fp.session.set_status("zoie_ross", {**zoie(), "hp": 1 - zoie()["max_hp"] // 2}))
        jab()
        poll(page, lambda: "after" in zoie()["fell"])
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,running'", timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        assert {place_of(v.split("|", 1)[1], "zoie_ross")[3] for v in recorded(page)[seen:]} == {1.0}  # flat throughout
        assert not errors


@pytest.mark.web
def test_a_dismemberment_in_chromium(chromium, tmp_path, monkeypatch):
    """dismemberment's "The parts bleed", Scenario "Opened again", with both gore flags on: Zoie, whose portrait has
    parts, is killed by a jab far past death. What came off is drawn from the fall's start (the `lost` hook), and after
    a reload it lies there at once, at rest, with the body."""
    from fights.engine import dice as D
    from fights.engine import marks as MK
    from test_portraits import portrait_sheet

    gore_on(monkeypatch)
    monkeypatch.setattr(SET, "gore_overkill", lambda _data=None: True)
    monkeypatch.setattr(MK, "overkills", lambda *_: {"zoie_ross": MK.Overkill(3.0, "slashing")})
    s = room(tmp_path, ("Aida Grassi", (4, 4)), (portrait_sheet(tmp_path, "zoie_ross", "skirted"), (5, 4)))
    fp = s.presenter
    fp.session.set_status("zoie_ross", {**fp.session.state.fighters["zoie_ross"], "max_hp": 8, "hp": 1})
    fp.board.refresh_map()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 2", timeout=15000)
        assert not hook(page, "lost")
        record(page, "(c.dataset.falls || '') + '|' + (c.dataset.lost || '')")
        fp = srv.presenter
        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        (lost,) = hook(page, "lost")
        assert lost.startswith("zoie_ross=") and "upper_leg" not in lost  # in a skirt a whole leg is the lower one
        # the parts are off from the fall's first frame to its rest
        assert {v for v in recorded(page) if "zoie_ross," in v} == {
            f"zoie_ross,{at}|{lost}" for at in ("running", "rest")
        }
        page.reload()
        page.wait_for_function(f"({CANVAS}?.dataset.falls || '') !== ''", timeout=15000)
        assert (hook(page, "falls"), hook(page, "lost")) == (["zoie_ross,rest"], [lost])
        assert not errors


@pytest.mark.web
def test_a_body_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A body": Zoie lies dead on the map and the side overlay is on: her card lies flat and has no name tag
    and no ring (Aida's has both)."""
    import copy

    s = light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 3)), dark=False)
    fp = s.presenter
    st = fp.session.state
    dead = copy.deepcopy(dict(st.fighters["zoie_ross"]))
    dead.update(hp=-dead["max_hp"], position=None, died_at=(12, 3))
    fp.session.state = st.with_status("zoie_ross", dead)
    fp.board.refresh_map()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.keyboard.press("Control+i")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '1'", timeout=15000)
        cards = {e.split(":")[0]: e.split(":")[1:] for e in hook(page, "cards")}
        assert cards["zoie_ross"][2] == "1"  # lying
        assert hook(page, "tags") == hook(page, "rings") == ["aida_grassi"]
        assert not errors


@pytest.mark.web
def test_while_picking_a_target_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "While picking a target": the player's Spitter highlights acid splash, the overlay off by the key:
    every standing fighter's ring and name tag show; a self action highlighted instead: none does."""
    from test_side_overlay import highlight, self_action
    from test_web_mapview import fire_fight, spitter_sheet

    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    s.view_message()
    fp = s.presenter
    assert fp.actor["name"] == "Spitter" and R.fid(fp.actor) not in fp.auto
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        highlight(srv.presenter, "acid_splash")
        page.keyboard.press("F9")  # an unbound key: the host answers with the view drawn again
        page.wait_for_function(f"({CANVAS}.dataset.rings || '').split(';').length === 2", timeout=15000)
        assert len(hook(page, "tags")) == 2  # noqa: PLR2004  both standing fighters
        highlight(srv.presenter, self_action(srv.presenter))
        page.keyboard.press("F9")
        page.wait_for_function(f"({CANVAS}.dataset.sides) === '0'", timeout=15000)
        assert hook(page, "tags") == hook(page, "rings") == []
        assert not errors


@pytest.mark.web
def test_marked_and_soiled_while_acting_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Marked", "The next turn" and "Soiled while acting": gore on, both fighters bloodied, Aida's turn:
    the `actor` hook is Aida's key and both cards are soiled; Aida jabs (a miss) and Zoie's turn begins: the
    marker is Zoie's, and both cards are still soiled."""
    from fights.engine import dice as D

    gore_on(monkeypatch)
    s = room(tmp_path, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)))
    fp = s.presenter
    assert fp.actor["name"] == "Aida Grassi"
    soiled(fp, "Aida Grassi", {"blood": 10})
    soiled(fp, "Zoie Ross", {"blood": 10})
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{CANVAS}.dataset.actor === 'aida_grassi'", timeout=15000)
        assert sorted(soil_keys(page)) == ["aida_grassi=blood8", "zoie_ross=blood8"]
        fp = srv.presenter
        fp.dice = D.Scripted({"attack": 1, "defense": 10}, otherwise=5, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: fp.actor["name"] == "Zoie Ross")
        page.wait_for_function(f"{CANVAS}.dataset.actor === 'zoie_ross'", timeout=15000)
        assert sorted(soil_keys(page)) == ["aida_grassi=blood8", "zoie_ross=blood8"]
        assert not errors


@pytest.mark.web
def test_in_the_dark_under_fog_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "In the dark under fog": the acting fighter in a dark room under fog of density 0.45: the pixels at
    the marker's place in front of their feet are white (unshaded, unfogged); the other fighter's place is dark."""
    s = light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 6)), extra={"fog": {"density": 0.45}})
    fp = s.presenter
    actor, other = fp.actor, next(c for c in fp.chars if c is not fp.actor)
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{CANVAS}.dataset.fog === '3'", timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.actor === '{R.fid(actor)}'", timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.gliding === '0'", timeout=15000)

        def front(c: dict) -> list[list[int]]:
            """The pixels down a short line through the marker's middle in front of `c`'s feet."""
            x, z = node_cell(srv, R.position(c))
            ahead = SIDE_RADIUS * sum(ACTOR_RING) / 2
            px, py = project(page, (x + 0.5, 0.025, z + 0.5 + ahead))
            return [page.evaluate(PIXEL_JS, [px, py + dy]) for dy in range(-4, 5)]

        marked = max(front(actor), key=lambda p: min(p[:3]))
        assert min(marked[:3]) > 170, marked  # noqa: PLR2004  white over the dark and the fog
        assert max(sum(p[:3]) for p in front(other)) < sum(marked[:3]) - 150, (front(other), marked)  # noqa: PLR2004  far darker
        assert not errors


# =========================================================================== stained sides (map-3d-wall-stains)

FRAMES_JS = """(n) => new Promise((done) => { let k = 0; const step = () => (++k >= n ? done(k) : requestAnimationFrame(step)); requestAnimationFrame(step); })"""


def frames(page, n: int) -> None:
    """Wait for `n` display frames of the page (a second is about 60): the client's paints, not a bare pause."""
    page.evaluate(FRAMES_JS, n)


def redness(page, at: list[float]) -> int:
    r, g, b, _ = page.evaluate(PIXEL_JS, at)
    return r - (g + b) // 2


# the redness (r less the mean of g and b) of every device pixel of the canvas in the box round scene points
REGION_JS = """(points) => {
  const c = document.querySelector('canvas.map3d');
  const m = c.dataset.view.split(',').map(Number);
  const px = points.map(([x, y, z]) => {
    const v = [0, 1, 2, 3].map((i) => m[i] * x + m[4 + i] * y + m[8 + i] * z + m[12 + i]);
    return [((v[0] / v[3] + 1) / 2) * c.width, ((1 - v[1] / v[3]) / 2) * c.height];
  });
  const [x0, y0] = [Math.floor(Math.min(...px.map((p) => p[0]))), Math.floor(Math.min(...px.map((p) => p[1])))];
  const [x1, y1] = [Math.ceil(Math.max(...px.map((p) => p[0]))), Math.ceil(Math.max(...px.map((p) => p[1])))];
  const k = document.createElement('canvas');
  k.width = c.width; k.height = c.height;
  const g = k.getContext('2d');
  g.drawImage(c, 0, 0);
  const d = g.getImageData(x0, y0, Math.max(1, x1 - x0), Math.max(1, y1 - y0)).data;
  const out = [];
  for (let i = 0; i < d.length; i += 4) out.push(d[i] - (d[i + 1] + d[i + 2]) / 2);
  return out;
}"""


def faces_red(page, srv, cells: list[tuple[int, int]]) -> list[float]:
    """The redness of the pixels showing the south faces of the map cells `cells` (0.1 to 1.1 over the floor)."""
    out: list[float] = []
    for cell in cells:
        x, z = node_cell(srv, cell)
        corners = [(x + u, y, z + 1.001) for u in (0.05, 0.95) for y in (0.1, 1.1)]
        out += page.evaluate(REGION_JS, corners)
    return out


def with_marks(fp, *marks: dict) -> None:
    """The fight's state with `marks` (engine cells) on the ground, the map drawn again."""
    import dataclasses

    fp.session.state = dataclasses.replace(fp.session.state, marks=fp.session.state.marks + tuple(marks))
    fp.board.refresh_map()


@pytest.mark.web
def test_a_slow_frame_while_falling_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A slow frame while they fall": the page held up for longer than the turn right after its first frame:
    the fighter who went down still ends flat (they stayed upright until something else drew the scene again)."""
    from fights.engine import dice as D

    s = three_d(light_room(tmp_path, ("Aida Grassi", (6, 2)), ("Zoie Ross", (6, 1)), dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        fp = srv.presenter
        zoie = next(R.fid(c) for c in fp.chars if c["name"] == "Zoie Ross")
        fp.session.set_status(zoie, {**fp.session.state.fighters[zoie], "hp": 1})
        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=6, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.evaluate(
            f"""() => {{ const c = {CANVAS}; window.held = 0; let from = null;
            const at = () => {{ const lies = (c.dataset.cards || "").includes("{zoie}:")
                && c.dataset.cards.split(";").some((e) => e.startsWith("{zoie}:") && e.split(":")[3] === "1");
              if (lies && from === null) from = Number(c.dataset.renders);
              if (from !== null && Number(c.dataset.renders) > from) {{
                const t = performance.now(); while (performance.now() - t < 500); window.held = 1; return; }}
              requestAnimationFrame(at); }}; at(); }}"""
        )
        page.keyboard.press("x")
        page.wait_for_function("window.held === 1", timeout=30000)
        page.wait_for_function(
            f"{CANVAS}.dataset.places.split(';').some((e) => e.startsWith('{zoie}:') && Math.abs(Number(e.split(',')[3])) === 1)",
            timeout=5000,
        )
        assert not errors


@pytest.mark.web
def test_blood_on_the_wall_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Blood on the wall in the browser": gore on, Aida (6,2) crits Zoie (6,1, 1 HP: she goes down, her card
    lies on the floor, off the wall) under the north wall 1.15 tall: after the turn the `stainSides` hook names a south
    side of that wall, and the scene's pixels on those sides are redder somewhere than before the turn."""
    from fights.engine import dice as D

    gore_on(monkeypatch)
    s = three_d(light_room(tmp_path, ("Aida Grassi", (6, 2)), ("Zoie Ross", (6, 1)), dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        fp = srv.presenter
        assert fp.actor["name"] == "Aida Grassi"
        zoie = next(R.fid(c) for c in fp.chars if c["name"] == "Zoie Ross")
        fp.session.set_status(zoie, {**fp.session.state.fighters[zoie], "hp": 1})  # down: her card lies, off the wall
        fp.board.refresh_map()
        walls = [(5, 0), (6, 0), (7, 0)]
        before = faces_red(page, srv, walls)
        assert hook(page, "stainSides") == []
        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=6, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: any(m["kind"] == "spray" for m in fp.session.state.marks))
        faces = {f"{x},{z},s" for x, z in (node_cell(srv, w) for w in walls)}
        page.wait_for_function(
            f"({CANVAS}.dataset.stainSides || '').split(';').some((e) => {sorted(faces)}.includes(e.split(':')[0]))",
            timeout=15000,
        )
        page.wait_for_function(
            f"({CANVAS}.dataset.places || '').includes('{zoie}:') && {CANVAS}.dataset.places.split(';').some((e) => e.startsWith('{zoie}:') && e.split(',')[3] !== '0.00')",
            timeout=15000,
        )
        frames(page, 90)  # the splashes landed, her card down
        after = faces_red(page, srv, walls)
        assert max(a - b for a, b in zip(after, before, strict=True)) > 20  # noqa: PLR2004  a red stain, not noise
        assert not errors


def sprayed_room(tmp_path, monkeypatch, *, gore: bool) -> H.Session:
    """The light room in 3D with a heavy spray of Zoie's under the north wall (marks set, not played), gore `gore`."""
    tmp_path.mkdir(exist_ok=True)
    monkeypatch.setattr(SET, "gore", lambda _data=None: gore)
    s = light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 6)), dark=False)
    spray = {"at": (6, 1), "kind": "spray", "seed": 4242, "round": 1, "dir": (0, -1), "share": 1.5}
    monkeypatch.setattr(s.presenter.session, "marks_before", lambda: None)  # nothing fresh: no change is shown
    with_marks(s.presenter, spray)
    return three_d(s, tmp_path, monkeypatch)


@pytest.mark.web
def test_a_quiet_map_uploads_nothing_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A quiet map uploads nothing": stained sides shown for a second with nothing changing: the stain
    texture is not sent again (`stainUploads` steady) and the scene has as many draw calls as with gore off (no
    stain)."""
    home = paths.DATA
    with opened(chromium, sprayed_room(tmp_path, monkeypatch, gore=True)) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.stainSides || '') !== ''", timeout=15000)
        frames(page, 5)
        uploads = page.evaluate(f"{CANVAS}.dataset.stainUploads")
        calls = page.evaluate(f"{CANVAS}.dataset.calls")
        frames(page, 60)
        assert page.evaluate(f"{CANVAS}.dataset.stainUploads") == uploads
        assert not errors
    monkeypatch.setattr(paths, "DATA", home)  # the fixture data again (three_d() pointed it at tmp_path)
    with opened(chromium, sprayed_room(tmp_path / "off", monkeypatch, gore=False)) as (page, _srv, errors):
        scene(page)
        frames(page, 5)
        assert hook(page, "stainSides") == []
        assert page.evaluate(f"{CANVAS}.dataset.calls") == calls
        assert not errors


def stained_crate(tmp_path, monkeypatch, *, gore: bool) -> H.Session:
    """The light room in 3D, its crate (8,5: cover 1) holding two `stain` marks of plain blood, gore `gore`."""
    tmp_path.mkdir(exist_ok=True)
    monkeypatch.setattr(SET, "gore", lambda _data=None: gore)
    s = light_room(tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (12, 2)), dark=False)
    stains = [{"at": (8, 5), "kind": "stain", "seed": n, "round": 1} for n in (11, 12)]
    with_marks(s.presenter, *stains)
    return three_d(s, tmp_path, monkeypatch)


def crate_top(srv) -> list[tuple[float, float, float]]:
    """Points on the crate's top (8,5), at its height in 3D."""
    from fights.present.map import layers as LY

    fp = srv.presenter
    x, z = node_cell(srv, (8, 5))
    solids = LY.solid_field(fp.grid, fp.tileset, None, (0, 0))
    k = solids["cells"][5][8]
    h = solids["shapes"][k - 1][0]
    return [(x + u, h + 0.001, z + v) for u in (0.3, 0.5, 0.7) for v in (0.3, 0.5, 0.7)]


@pytest.mark.web
def test_bloody_sandbags_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Bloody sandbags" and "Off": the crate's two `stain` marks, gore on: the `covers` hook names its cell
    with the flat map's coat and its top is redder than with gore off, where the hook is empty."""
    reds = {}
    home = paths.DATA
    for gore in (True, False):
        monkeypatch.setattr(paths, "DATA", home)  # the fixture data (three_d() points it at tmp_path)
        with opened(chromium, stained_crate(tmp_path / str(gore), monkeypatch, gore=gore)) as (page, srv, errors):
            scene(page)
            frames(page, 10)
            x, z = node_cell(srv, (8, 5))
            covers = hook(page, "covers")
            if gore:
                assert [c.split("=")[0] for c in covers] == [f"{x},{z}"]
            else:
                assert covers == []
            reds[gore] = sum(redness(page, project(page, p)) for p in crate_top(srv))
            assert not errors
    assert reds[True] > reds[False] + 20  # noqa: PLR2004  the stain's red, not noise


# =========================================================================== the tactical transition
# (map-3d-tactical-transition: the scene's `morph` hook, `toward,p`; the still's `still` hook; window.__fights.holdMorph)

M = 380 / 480  # where the morph ends on the transition's progress (morph.ts: M)
FLAT = "document.querySelector('canvas[data-map=map]')"
STILL = "document.querySelector('canvas.map-still')"
HOLD = "window.__fights.holdMorph = {}"
PLAIN = [
    "################",
    "#..............#",
    "#..............#",
    "#...####.......#",
    "#...####.......#",
    "#..............#",
    "#..............#",
    "#..............#",
    "#..............#",
    "################",
]  # a room with a wall block in it: no lamp, no fog, no crate
# the pixels of a screenshot (a PNG, base64) at places on the page
SHOT_JS = """async ([png, points]) => {
  const img = new Image(); img.src = 'data:image/png;base64,' + png; await img.decode();
  const k = document.createElement('canvas'); k.width = img.width; k.height = img.height;
  const g = k.getContext('2d'); g.drawImage(img, 0, 0);
  return points.map(([x, y]) => Array.from(g.getImageData(Math.floor(x), Math.floor(y), 1, 1).data.slice(0, 3)));
}"""


def pitch_of(view: str) -> float:
    """The camera's pitch from straight down (degrees) in a `view` hook (projection x view: its w row is minus the
    look direction)."""
    m = [float(v) for v in view.split(",")]
    return math.degrees(math.atan2(-m[11], -m[7]))


def morphs(entries: list[str]) -> list[tuple[str, float]]:
    """The `morph` hook's entries (`toward,p`) among recorded `morph|...` values, in order, the empty ones left out."""
    out = []
    for e in entries:
        hook = e.split("|")[0]
        if hook:
            toward, p = hook.split(",")
            out.append((toward, float(p)))
    return out


def plain_room(tmp_path, monkeypatch, *, on: bool = True, motion: bool = False) -> H.Session:
    """PLAIN with Aida at 2,6 and Zoie at 12,6, lit (no darkness), in 3D unless not `on` (its data root in tmp_path)."""
    s = light_room(tmp_path, ("Aida Grassi", (2, 6)), ("Zoie Ross", (12, 6)), rows=PLAIN, dark=False, motion=motion)
    if on:
        return three_d(s, tmp_path, monkeypatch)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    return s


def at_rest(page) -> None:
    """Wait until the 3D camera has glided to its window."""
    page.wait_for_function(f"{CANVAS}.dataset.gliding === '0'", timeout=15000)


def held_at_m(page) -> None:
    """Wait until the transition stands at the end of its morph (holdMorph)."""
    page.wait_for_function(f"({CANVAS}.dataset.morph || '').endsWith(',{M:.3f}')", timeout=15000)


@pytest.mark.web
def test_into_the_tactical_view_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Into the tactical view": `v` in 3D: the `morph` hook reads `tactical`, its progress rising; the pitch
    half way through the morph is between 0 and 38 degrees; after the transition the 3D canvas is gone and the flat
    canvas shows (not paused)."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, _srv, errors):
        scene(page)
        at_rest(page)
        record(page, "(c.dataset.morph || '') + '|' + c.dataset.view + '|' + performance.now()")
        switch_view(page)
        page.wait_for_function(f"!{CANVAS} && {FLAT}.dataset.paused === '0'", timeout=15000)
        rec = recorded(page)
        seen = morphs(rec)
        assert seen and all(t == "tactical" for t, _ in seen)
        ps = [p for _, p in seen]
        assert ps == sorted(ps) and ps[-1] > M  # rising, into the handoff
        half = min((e for e in rec if e.split("|")[0]), key=lambda e: abs(float(e.split("|")[0].split(",")[1]) - M / 2))
        assert 0 < pitch_of(half.split("|")[1]) < TILT
        started = next(float(e.split("|")[2]) for e in rec if e.split("|")[0])
        assert float(rec[-1].split("|")[2]) - started >= 380  # noqa: PLR2004  the morph at least, on display frames
        assert page.evaluate(f"getComputedStyle({FLAT}).display") != "none"
        assert not errors


@pytest.mark.web
def test_into_the_3d_view_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Into the 3D view": `v` on the tactical view: the `morph` hook reads `3d`, falling from 1; the still
    shows under the 3D canvas while it fades in; at the end the camera is at its 38-degree pose over the window."""
    with opened(chromium, plain_room(tmp_path, monkeypatch, on=False), flat=True) as (page, _srv, errors):
        record(
            page, f"(c.dataset.morph || '') + '|' + !!{STILL} + '|' + c.style.opacity"
        )  # before the key: a loaded machine misses no frame
        switch_view(page)
        page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE})", timeout=15000)
        if page.evaluate(MODE) != "gl":
            pytest.skip("this Chromium makes no WebGL2 renderer")
        page.wait_for_function(f"Number({CANVAS}.dataset.renders) > 0 && !{CANVAS}.dataset.morph", timeout=15000)
        rec = recorded(page)
        seen = morphs(rec)
        assert seen and all(t == "3d" for t, _ in seen)
        ps = [p for _, p in seen]
        assert ps == sorted(ps, reverse=True) and ps[0] > M
        fading = [e for e in rec if e.split("|")[0] and float(e.split("|")[0].split(",")[1]) > M]
        assert any(e.split("|")[1] == "true" and 0 < float(e.split("|")[2]) < 1 for e in fading)  # the still under
        assert page.evaluate(f"!{STILL}")
        assert pitch_of(page.evaluate(f"{CANVAS}.dataset.view")) == pytest.approx(TILT, abs=0.01)
        resting(page)
        assert not errors


def shot(page) -> str:
    import base64

    return base64.b64encode(page.screenshot()).decode()


def pixels(page, png: str, points: list[list[float]]) -> list[list[int]]:
    return page.evaluate(SHOT_JS, [png, points])


def edge(row: list[list[int]]) -> int:
    """The first index along `row` whose colour differs from the first's by more than 4 levels a channel."""
    return next(i for i, c in enumerate(row) if max(abs(a - b) for a, b in zip(c, row[0], strict=True)) > 4)  # noqa: PLR2004


@pytest.mark.web
def test_pixels_at_the_handoff_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Pixels at the handoff": a transition toward the tactical view held at the end of its morph on a room
    with two fighters: at sample cells of bare floor the page's colours (the 3D canvas over everything) are within 12
    levels a channel of the tactical view's once the transition ends, and the wall block's edges, next to the floor,
    are on the same pixels in both."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        at_rest(page)
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        held_at_m(page)
        frames(page, 3)

        cells = [(x, y) for x in range(1, 15) for y in range(1, 9)]
        corners = project_many(page, [p for c, r in cells for p in ((c, 0, r), (c + 1, 0, r + 1))])
        rects = {cell: (corners[2 * i], corners[2 * i + 1]) for i, cell in enumerate(cells)}  # the view is held
        floor = [c for c in cells if c not in {(2, 6), (12, 6)} and not (4 <= c[0] <= 7 and 3 <= c[1] <= 4)]
        points = []
        for cell in floor:
            (x0, y0), (x1, y1) = rects[cell]
            points += [[x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy] for fx in (0.2, 0.5, 0.8) for fy in (0.2, 0.5, 0.8)]
        # the wall block (4..7, 3..4): a line across its west edge from the floor at 2,3, and one down its south edge
        (wx0, wy0), (wx1, wy1) = rects[(4, 3)]
        (fx0, _), _ = rects[(2, 3)]
        across = [[x + 0.5, wy0 + (wy1 - wy0) * 0.2] for x in range(int(fx0), int(wx1))]  # clear of the glyphs
        (sx0, sy0), (sx1, _) = rects[(5, 4)]
        (_, _), (_, gy1) = rects[(5, 6)]
        down = [[sx0 + (sx1 - sx0) * 0.2, y + 0.5] for y in range(int(gy1), int(sy0) - 1, -1)]
        three = shot(page)
        page.evaluate(HOLD.format("false"))
        page.wait_for_function(f"!{CANVAS}", timeout=15000)
        frames(page, 3)
        flat = shot(page)
        a, b = pixels(page, three, points), pixels(page, flat, points)
        gaps = [max(abs(p - q) for p, q in zip(u, v, strict=True)) for u, v in zip(a, b, strict=True)]
        # each cell's colours (its nine samples' mean) within 12 levels a channel; nearly every sample the same: the
        # page may squeeze a canvas of a fractional width by a column, at a place of its own
        means = [
            max(abs(sum(u[k] for u in a[i : i + 9]) - sum(v[k] for v in b[i : i + 9])) / 9 for k in range(3))
            for i in range(0, len(a), 9)
        ]
        assert max(means) <= 12, max(means)  # noqa: PLR2004
        same = sum(g <= 12 for g in gaps) / len(gaps)  # noqa: PLR2004
        assert same >= 0.98, same  # noqa: PLR2004
        xa, xb = edge(pixels(page, three, across)), edge(pixels(page, flat, across))
        ya, yb = edge(pixels(page, three, down)), edge(pixels(page, flat, down))
        assert abs(xa - xb) <= 1 and abs(ya - yb) <= 1, (xa, xb, ya, yb)
        print(
            f"handoff: {same:.4f} of the samples within 12, {sum(g == 0 for g in gaps) / len(gaps):.4f} equal, worst cell"
            f" {max(means):.1f}; the wall's edges {xa - xb} px across, {ya - yb} px down"
        )
        assert not errors


@pytest.mark.web
def test_3_mid_way_reverses_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "`v` mid-way reverses": `v` about 150 ms into a transition toward the tactical view: the hook reads
    `3d` with the progress it had, falling, and the transition ends in the 3D view about as long after."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        at_rest(page)
        record(page, "(c.dataset.morph || '') + '|' + performance.now()")
        switch_view(page)
        page.wait_for_function(
            "window.__rec.some((v) => Number(v.split('|')[0].split(',')[1] || 0) >= 0.3)", timeout=15000
        )
        switch_view(page)
        page.wait_for_function(f"{CANVAS} && !{CANVAS}.dataset.morph && {MODE} === 'gl'", timeout=15000)
        poll(page, lambda: SET.map_3d(tmp_path))
        rec = recorded(page)
        seen = morphs(rec)
        turn = next(i for i, (t, _) in enumerate(seen) if t == "3d")
        assert all(t == "tactical" for t, _ in seen[:turn]) and all(t == "3d" for t, _ in seen[turn:])
        # from where it was: one display frame's step at most (a frame's gap counts up to the player's STALL_MS, 50 ms
        # of TRANSITION_MS' 480)
        assert abs(seen[turn][1] - seen[turn - 1][1]) <= 50 / 480 + 0.01, seen[turn - 1 : turn + 1]  # noqa: PLR2004
        back = [p for _, p in seen[turn:]]
        assert back == sorted(back, reverse=True)
        assert page.evaluate(f"{FLAT}.dataset.paused") == "1"  # the 3D view at rest: the flat map idle again
        assert not errors


@pytest.mark.web
def test_a_key_mid_way_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A key mid-way": shift+right while a transition toward the tactical view runs (held at M): it ends
    in the tactical view before the pan, and the tactical view pans."""
    rows = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]
    s = three_d(
        light_room(tmp_path, ("Aida Grassi", (3, 3)), ("Zoie Ross", (6, 5)), rows=rows, dark=False),
        tmp_path,
        monkeypatch,
    )
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        held_at_m(page)
        x0 = window_of(page)[0][0]
        page.keyboard.press("Control+ArrowRight")
        page.wait_for_function(f"!{CANVAS}", timeout=15000)  # holdMorph still on: the key ended it
        assert window_of(page)[0][0] > max(x0, 0)
        assert not SET.map_3d(tmp_path)
        assert not errors


@pytest.mark.web
def test_a_tooltip_in_3d_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A tooltip in the 3D view": the mouse on Aida's cell, then on a cell further right: the tooltip shows
    each cell's words, under the mouse both times."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        at_rest(page)
        for c, r in ((2, 6), (9, 2)):
            x, y = project(page, (c + 0.5, 0, r + 0.5))
            page.mouse.move(x, y)
            words = srv.presenter.board.describe_cell((c, r))
            page.wait_for_function("w => document.querySelector('.tooltip')?.innerText === w", arg=words, timeout=15000)
            box = page.locator(".tooltip").bounding_box()
            assert box["x"] <= x <= box["x"] + box["width"]
            assert y < box["y"] < y + 40  # noqa: PLR2004  a line under the mouse
        assert not errors


@pytest.mark.web
def test_a_click_mid_way_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A click mid-way": a click on a floor cell while a transition toward the tactical view runs: it ends
    in the tactical view and the host takes the click on that cell."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        at_rest(page)
        target = c, r = (9, 2)
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        held_at_m(page)
        sent: list = []
        real = srv.map_mouse

        def spy(msg: dict) -> bool:
            sent.append(msg)
            return real(msg)

        srv.map_mouse = spy
        page.mouse.click(*project(page, (c + 0.5, 0, r + 0.5)))
        page.wait_for_function(f"!{CANVAS}", timeout=15000)
        poll(page, lambda: any(msg["action"] == "up" for msg in sent))
        down = next(msg for msg in sent if msg["action"] == "down")
        assert (down["x"], down["y"]) == target
        assert not any(msg["action"] == "move" for msg in sent[: sent.index(down)])  # no hover mid-transition
        assert not errors


@pytest.mark.web
def test_a_turn_arrives_mid_way_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A turn arrives mid-way": a turn's motion reaches the map while a transition toward the 3D view runs
    (held at M): the transition ends in the 3D view and the motion plays there (its cards move)."""
    with opened(chromium, plain_room(tmp_path, monkeypatch, on=False, motion=True), flat=True) as (page, srv, errors):
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE})", timeout=15000)
        if page.evaluate(MODE) != "gl":
            pytest.skip("this Chromium makes no WebGL2 renderer")
        held_at_m(page)
        fp = srv.presenter
        aida = fp.by_name("Aida Grassi")
        record(page, "(c.dataset.morph || '') + '|' + (c.dataset.places || '')")

        def turn() -> None:
            fp.dest = (2, 8)
            fp.actions.rebuild_actions()
            fp.action_act()
            srv.changed()

        srv.running_loop().call_soon_threadsafe(turn)
        page.wait_for_function(f"!{CANVAS}.dataset.morph", timeout=15000)  # holdMorph still on: the turn ended it
        poll(page, lambda: R.position(aida) == (2, 8))
        poll(page, lambda: not fp.maps["map"].playing)
        rec = recorded(page)
        ended = next(i for i, e in enumerate(rec) if not e.split("|")[0])
        zs = {round(place_of(e.split("|")[1], R.fid(aida))[2], 2) for e in rec[ended:] if e.split("|")[1]}
        assert len(zs) > 2, zs  # noqa: PLR2004  Aida's card walked in the 3D view
        assert page.evaluate(f"{FLAT}.dataset.paused") == "1"
        assert not errors


@pytest.mark.web
def test_a_still_toward_3d_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A still toward 3D": `v` on the tactical view: the still is taken before the flat canvas paints the
    3D node (its `still` hook is the flat canvas's `draws` before the key); once the transition ends the still is
    gone and the flat canvas is paused."""
    with opened(chromium, plain_room(tmp_path, monkeypatch, on=False), flat=True) as (page, srv, errors):
        page.wait_for_function(f"Number({FLAT}.dataset.draws || 0) > 0", timeout=15000)
        page.keyboard.press("m")  # the focus draws its cursor
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 5)
        draws = page.evaluate(f"{FLAT}.dataset.draws")
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        page.wait_for_function(f"!!{STILL}", timeout=15000)
        assert page.evaluate(f"{STILL}.dataset.still") == draws
        if page.evaluate(f"['gl', 'off', 'lost'].includes({MODE}) && {MODE}") != "gl":
            page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE})", timeout=15000)
        if page.evaluate(MODE) != "gl":
            pytest.skip("this Chromium makes no WebGL2 renderer")
        page.evaluate(HOLD.format("false"))
        page.wait_for_function(f"!{CANVAS}.dataset.morph && Number({CANVAS}.dataset.renders) > 0", timeout=15000)
        assert page.evaluate(f"!{STILL}")
        page.wait_for_function(f"{FLAT}.dataset.paused === '1'", timeout=15000)
        assert not errors


@pytest.mark.web
def test_no_gpu_no_transition_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "No GPU, no transition": `?gpu=0`, `v` twice: the flat canvas shows throughout, no `morph` hook is
    set and no still is taken."""
    with opened(chromium, plain_room(tmp_path, monkeypatch, on=False), "&gpu=0", flat=True) as (page, srv, errors):
        page.evaluate(
            f"() => {{ window.__seen = []; const look = () => {{ const c = {CANVAS}, f = {FLAT};"
            f" window.__seen.push([c ? c.dataset.morph || '' : '', !!{STILL}, f ? getComputedStyle(f).display : 'gone']);"
            " requestAnimationFrame(look); }; look(); }"
        )
        switch_view(page)
        poll(page, lambda: SET.map_3d(tmp_path))
        page.wait_for_function(f"{MODE} === 'off'", timeout=15000)
        frames(page, 5)
        switch_view(page)
        poll(page, lambda: not SET.map_3d(tmp_path))
        frames(page, 5)
        seen = page.evaluate("window.__seen")
        assert seen and all(m == "" and not still and shown != "none" for m, still, shown in seen), seen
        assert not errors


@pytest.mark.web
def test_remembered_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Remembered" (the page): a fight opened in 3D shows the 3D view with no transition (no `morph` hook,
    the canvas opaque, no still)."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, _srv, errors):
        page.evaluate(
            f"() => {{ window.__morphs = []; const look = () => {{ const c = {CANVAS}; if (c && c.dataset.morph) window.__morphs.push(c.dataset.morph); requestAnimationFrame(look); }}; look(); }}"
        )
        scene(page)
        frames(page, 5)
        assert page.evaluate("window.__morphs") == []
        assert page.evaluate(f"getComputedStyle({CANVAS}).opacity") == "1"
        assert page.evaluate(f"!{STILL}")
        assert not errors


@pytest.mark.web
def test_switching_on_and_off_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Switching on and off" (the page): `v` on the tactical view, then again: the toasts "3D view" and
    "Tactical view", and the setting ends as it was, off."""
    with opened(chromium, plain_room(tmp_path, monkeypatch, on=False), flat=True) as (page, srv, errors):
        switch_view(page)
        page.wait_for_function(
            "[...document.querySelectorAll('.toast')].some((t) => t.textContent.includes('3D view'))", timeout=15000
        )
        poll(page, lambda: SET.map_3d(tmp_path))
        page.wait_for_function(f"!{CANVAS} || !{CANVAS}.dataset.morph", timeout=15000)
        frames(page, 40)
        switch_view(page)
        page.wait_for_function(
            "[...document.querySelectorAll('.toast')].some((t) => t.textContent.includes('Tactical view'))",
            timeout=15000,
        )
        poll(page, lambda: not SET.map_3d(tmp_path))
        assert not errors


# =========================================================================== the levels (map-3d-levels)

STACK = "0:-1.600;1:0.000"  # the loft with the mezzanine shown
STOREY = 1.6  # (levels.ts)
ROWS = 7  # the mezzanine's first row in the map's cells: the loft is 6 tall, and one row lies between two levels
ONE_LEVEL = ["22,114", "8"]  # plain_room()'s `solids` and `calls` as measured before map-3d-levels
AT_LEVEL = f"{CANVAS}.dataset.levels === "


def loft(tmp_path, monkeypatch, aida: str, zoie: str, **more: object) -> H.Session:
    """The two-level loft in 3D, Aida (whose turn it is, so her level is shown) and Zoie at `x,y,level`."""
    return three_d(loft_fight(tmp_path, aida, zoie, **more), tmp_path, monkeypatch)


def sent_presses(srv, monkeypatch) -> list[tuple[str, int, int]]:
    """The presses and releases the host gets from now on: (action, x, y)."""
    sent: list[tuple[str, int, int]] = []
    real = srv.map_mouse

    def seen(msg: dict) -> object:
        if msg["action"] in {"down", "up"}:
            sent.append((msg["action"], msg.get("x"), msg.get("y")))
        return real(msg)

    monkeypatch.setattr(srv, "map_mouse", seen)
    return sent


def on_card(x: float, y: float, z: float, up: float = 0.8) -> tuple[float, float, float]:
    """A point of the card standing at (`x`, `z`), `y` high, `up` cells along it from its foot (its chest)."""
    lean = math.radians(CARD_LEAN)
    return x, y + up * math.cos(lean), z + FOOT_AHEAD - up * math.sin(lean)


@pytest.mark.web
def test_a_fighter_below_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "The bar under the mezzanine" and "A fighter below": the mezzanine shown, the bar floor is drawn a
    storey under it, and a fighter there at 5,2 stands at -1.6; a click on their card, seen through the gap, is a press
    and a release on the bar floor's 5,2, and the mezzanine is still shown."""
    with opened(chromium, loft(tmp_path, monkeypatch, "2,2,1", "5,2")) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        assert place_of(page.evaluate(f"{CANVAS}.dataset.places"), "zoie_ross")[:3] == [5.5, -STOREY, 2.5]
        sent = sent_presses(srv, monkeypatch)
        page.mouse.click(*project(page, on_card(5.5, -STOREY, 2.5)))
        poll(page, lambda: len(sent) == 2)  # noqa: PLR2004
        assert sent == [("down", 5, 2), ("up", 5, 2)]
        frames(page, 3)
        assert page.evaluate(f"{CANVAS}.dataset.levels") == STACK
        assert not errors


@pytest.mark.web
def test_under_the_mezzanine_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Under the mezzanine" and "The floor of the mezzanine": a fighter on the bar floor at 2,2, the
    mezzanine's floor over them: no silhouette, and the picture there is the one with them somewhere else; a click on
    that floor is the mezzanine's 2,2."""

    def look(page) -> bytes:
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        at_rest(page)
        frames(page, 3)
        assert page.evaluate(f"{CANVAS}.dataset.silhouettes") == ""
        (x0, y0), (x1, y1) = project(page, (1.2, 0, 1.2)), project(page, (3.8, 0, 3.8))
        return page.screenshot(clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})

    fights = [
        loft_fight(tmp_path / at, "8,4,1", at) for at in ("8,3", "2,2")
    ]  # both before three_d() moves the data root
    with opened(chromium, three_d(fights[0], tmp_path, monkeypatch)) as (page, _srv, errors):
        scene(page)
        without = look(page)
        assert not errors
    with opened(chromium, three_d(fights[1], tmp_path, monkeypatch)) as (page, srv, errors):
        scene(page)
        assert look(page) == without
        sent = sent_presses(srv, monkeypatch)
        page.mouse.click(*project(page, (2.5, 0, 2.5)))
        poll(page, lambda: len(sent) == 2)  # noqa: PLR2004
        assert sent == [("down", 2, ROWS + 2), ("up", 2, ROWS + 2)]
        assert not errors


@pytest.mark.web
def test_behind_the_edge_of_the_gap_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Behind the edge of the gap": a fighter on the bar floor at 5,3, under the gap's south edge: the
    `silhouettes` hook names them, and the mezzanine's floor over their card takes their side's colour (against the
    same place one cell west, with nobody)."""
    with opened(chromium, loft(tmp_path, monkeypatch, "2,2,1", "5,3")) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}' && {CANVAS}.dataset.silhouettes === 'zoie_ross'", timeout=15000)
        at_rest(page)
        frames(page, 3)
        chest = on_card(5.5, -STOREY, 3.5, up=0.65)
        # where the ray to their chest crosses the mezzanine's floor: past the gap, on row 4
        assert chest[2] + -chest[1] * math.tan(math.radians(TILT)) > 4  # noqa: PLR2004
        ink = page.evaluate(PIXEL_JS, project(page, chest))[:3]
        bare = page.evaluate(PIXEL_JS, project(page, (chest[0] - 1, *chest[1:])))[:3]
        side = 0x9E  # neither has a side: the grey of the unaligned
        for got, floor in zip(ink, bare, strict=True):
            assert got == pytest.approx(floor + 0.35 * (side - floor), abs=4)
        assert not errors


# presses the 3D canvas at a place of the page on the first display frame half way through a turn between levels
PRESS_JS = """([x, y]) => { window.__pressed = null; const look = () => {
    const c = document.querySelector('canvas.map3d');
    const now = c.dataset.levels;
    if (c.dataset.turning !== '1' || !/:-[01]\\.[0-9]/.test(now)) return requestAnimationFrame(look);
    const at = {clientX: x, clientY: y, button: 0, bubbles: true};
    c.dispatchEvent(new MouseEvent('mousedown', at));
    window.__pressed = [now, c.dataset.levels];
    c.dispatchEvent(new MouseEvent('mouseup', at));
  }; look(); }"""


@pytest.mark.web
def test_up_a_level_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "On the ground", "Someone upstairs", "A stair with its top cut away" (the card), "A click through a
    ghost", "Up a level", "A stair to a level drawn" (the card) and "A press on the way", one after the other: Aida
    on the stairs, Zoie over the bar floor's 2,2 on the mezzanine."""
    with opened(chromium, loft(tmp_path, monkeypatch, "1,4", "2,2,1")) as (page, srv, errors):
        scene(page)
        at_rest(page)
        assert page.evaluate(f"{CANVAS}.dataset.levels") == "0:0.000"
        assert hook(page, "ghosts") == ["zoie_ross"] and hook(page, "floorDraws")[0].startswith("0:")
        assert len(hook(page, "floorDraws")) == 1  # the mezzanine's floor isn't drawn
        places = page.evaluate(f"{CANVAS}.dataset.places")
        assert place_of(places, "zoie_ross")[:3] == [2.5, STOREY, 2.5]
        assert place_of(places, "aida_grassi")[1] == 0.3  # noqa: PLR2004  half the steps, 0.6 tall
        sent = sent_presses(srv, monkeypatch)
        at = project(page, on_card(2.6, STOREY, 2.5, up=0.15))  # a leg
        x, z = page.evaluate(UNDER, at)
        page.mouse.click(*at)
        poll(page, lambda: len(sent) == 2)  # noqa: PLR2004
        assert sent[0] == ("down", math.floor(x), math.floor(z)) and sent[0][2] == 1  # not the ghost's 2, 2
        page.keyboard.press("m")
        poll(page, lambda: srv.presenter.focused == "map")
        frames(page, 3)
        record(page, "[c.dataset.levels, c.dataset.window, c.dataset.cam].join('|')")
        page.keyboard.press("Control+.")
        page.wait_for_function(f"{AT_LEVEL}'{STACK}' && {CANVAS}.dataset.turning === ''", timeout=15000)
        seen = [v.split("|") for v in recorded(page)]
        assert seen[0][0] == "0:0.000" and seen[-1][0] == STACK
        heights = [float(v[0].split(";")[0].split(":")[1]) for v in seen]
        assert heights == sorted(heights, reverse=True) and any(-STOREY < h < 0 for h in heights), heights
        assert len({tuple(v[1:]) for v in seen}) == 1  # the window stays where it is
        aida = place_of(page.evaluate(f"{CANVAS}.dataset.places"), "aida_grassi")
        assert aida[1] == -STOREY / 2  # half the steps, a storey tall
        draws = page.evaluate(f"{CANVAS}.dataset.floorDraws")
        page.keyboard.press("Control+,")
        page.wait_for_function(f"{AT_LEVEL}'0:0.000' && {CANVAS}.dataset.turning === ''", timeout=15000)
        frames(page, 3)
        assert page.evaluate(f"{CANVAS}.dataset.floorDraws") == draws  # turning draws no floor again
        sent.clear()
        page.evaluate(PRESS_JS, project(page, (3.5, 0, 4.5)))  # the camera is the same with either level at 0
        page.keyboard.press("Control+.")
        page.wait_for_function("window.__pressed", timeout=15000)
        before, after = page.evaluate("window.__pressed")
        assert before != after == STACK
        poll(page, lambda: len(sent) == 2)  # noqa: PLR2004
        assert sent[0] == ("down", 3, ROWS + 4)
        assert not errors


@pytest.mark.web
def test_a_bottle_thrown_down_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A bottle thrown down" (the flight): from the mezzanine's 3,2 to the bar floor's 6,2: one bottle in the
    air, on a straight line down: half way it is 0.8 lower than where it started."""
    s = loft(tmp_path, monkeypatch, "3,2,1", "6,2", sheet=bottle_sheet(tmp_path).split("@", 1)[1], motion=True)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        fp = srv.presenter
        fp.action_id, fp.target_id = "throw_object", "zoie_ross"
        on_server(srv, lambda: (fp.actions.rebuild_actions(), fp.board.refresh_map()))
        record(page, "c.dataset.shots || ''")
        page.keyboard.press("x")
        page.wait_for_function(
            "window.__rec.some((v) => v) && window.__rec[window.__rec.length - 1] === ''", timeout=15000
        )
        flights = [v for v in recorded(page) if v]
        assert all(";" not in v for v in flights)  # drawn once
        for x, y, _z in (map(float, v.split("|")[0].split(",")) for v in flights):
            gone = (x - 3.5) / 3  # its share of the way
            assert y == pytest.approx(flights_height(flights) - STOREY * gone, abs=0.02), gone
        assert not errors


def flights_height(flights: list[str]) -> float:
    """The height the recorded shot left from: its first place's, taken back to 3.5 along its line."""
    x, y, _z = map(float, flights[0].split("|")[0].split(","))
    return y + STOREY * (x - 3.5) / 3


@pytest.mark.web
def test_off_the_mezzanine_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Off the mezzanine", played: Aida shoves Zoie from 3,2 over the gap (seed 5: it works): their card
    drops from the mezzanine to the bar floor over the cell 4,2, faster as it goes, in one piece with the turn."""
    with opened(chromium, loft(tmp_path, monkeypatch, "2,2,1", "3,2,1", motion=True)) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        fp = srv.presenter
        fp.action_id, fp.target_id = "shove", "zoie_ross"
        on_server(srv, lambda: (fp.actions.rebuild_actions(), fp.board.refresh_map()))
        record(page, "c.dataset.levels + '|' + c.dataset.places")
        page.keyboard.press("x")
        page.wait_for_function(f"{AT_LEVEL}'0:0.000'", timeout=15000)  # her turn: the view goes to her level
        shown = [v.split("|")[1] for v in recorded(page) if v.startswith(f"{STACK}|")]
        zoie = [place_of(places, "zoie_ross")[:3] for places in shown]
        falling = [y for x, y, z in zoie if (x, z) == (4.5, 2.5) and y < 0]
        assert falling == sorted(falling, reverse=True) and falling[-1] == -STOREY and len(falling) > 2, zoie  # noqa: PLR2004
        assert not errors


def shove_over(srv, page) -> None:
    """Aida shoves Zoie over the edge: the shove lands, she misses the AGI check and ends prone below."""
    from fights.engine import dice as D

    fp = srv.presenter

    def ready() -> None:
        scripted = {"attack": 10, "defense": 1, "fall_check": 1, "fall_damage": 1}
        fp.dice = D.Scripted(scripted, otherwise=5, spare=True)
        fp.action_id, fp.target_id = "shove", "zoie_ross"
        fp.actions.rebuild_actions()

    on_server(srv, ready)
    page.keyboard.press("x")


@pytest.mark.web
@pytest.mark.parametrize("shown", [1, 0])
def test_limp_off_the_mezzanine_in_chromium(chromium, tmp_path, monkeypatch, shown):
    """Scenarios "Off the mezzanine" and "The turn waits for the drop" (map-3d-ragdoll's "A fall between levels") and
    "Limp from a ghost" (web-map-3d; the bar floor shown): Zoie, whose portrait has parts, goes limp at the edge and
    only ever goes down, a storey in all; the next turn begins once she lies still on the bar floor.
    """
    from test_portraits import portrait_sheet

    zoie = portrait_sheet(tmp_path, "zoie_ross", "jointed").split("@", 1)[1]
    s = loft(tmp_path, monkeypatch, "2,2,1", "3,2,1", other=zoie, motion=True)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        if not shown:
            page.keyboard.press("m")
            poll(page, lambda: srv.presenter.focused == "map")
            page.keyboard.press("Control+,")
            page.wait_for_function(f"{AT_LEVEL}'0:0.000' && {CANVAS}.dataset.turning === ''", timeout=15000)
            assert "zoie_ross" in hook(page, "ghosts")
        fp = srv.presenter
        turn = fp.turn_no
        read = "[c.dataset.levels, c.dataset.turning, c.dataset.falls, c.dataset.ghosts, c.dataset.places].join('|')"
        record(page, read)
        shove_over(srv, page)
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,running'", timeout=15000)
        assert fp.turn_no == turn
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        assert fp.turn_no == turn  # it waits for the body
        seen = [v.split("|") for v in recorded(page)]
        poll(page, lambda: fp.turn_no > turn)
        frames(page, 5)
        assert hook(page, "falls") == ["zoie_ross,rest"]  # and it isn't thrown again by the next turn
        top = STOREY * (1 - shown)
        high = [(falls, place_of(places, "zoie_ross"), ghosts) for *_, falls, ghosts, places in seen]
        edge = next(i for i, (falls, *_) in enumerate(high) if falls)  # before it, the slide to the open air
        heights = [at[1] for _, at, _ in high[edge:]]
        assert heights[-1] == top - STOREY and heights == sorted(heights, reverse=True), heights
        limp = [(at, ghosts) for falls, at, ghosts in high if falls]
        assert min(at[1] for _, at, _ in high[:edge]) == top  # never the stiff card on its way down
        assert limp[0][0][1] > top - STOREY / 2 and limp[-1][0] == [4.5, top - STOREY, 2.5, 1.0]
        if not shown:
            assert "zoie_ross" in limp[0][1] and "zoie_ross" not in limp[-1][1]
        assert not errors


@pytest.mark.web
def test_only_the_floor_that_changed_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Only the floor that changed": the mezzanine shown, blood falls on the bar floor: `floorDraws` rises
    for level 0 and not for level 1."""
    with opened(chromium, loft(tmp_path, monkeypatch, "2,2,1", "5,2")) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        frames(page, 5)
        ground, mezzanine = hook(page, "floorDraws")
        on_server(srv, lambda: with_marks(srv.presenter, {"at": (6, 1), "kind": "stain", "seed": 11, "round": 1}))
        page.keyboard.press("F8")  # no command of the fight: the answer brings what changed
        page.wait_for_function(f"{CANVAS}.dataset.floorDraws.split(';')[0] !== '{ground}'", timeout=15000)
        frames(page, 5)
        now = hook(page, "floorDraws")
        assert int(now[0].split(":")[1]) > int(ground.split(":")[1]) and now[1] == mezzanine
        assert not errors


# counts the WebGL2 contexts the page makes
CONTEXTS_JS = """(() => { const real = HTMLCanvasElement.prototype.getContext, made = new Set(); window.__contexts = made;
  HTMLCanvasElement.prototype.getContext = function (kind, ...more) {
    const g = real.call(this, kind, ...more); if (g && kind === 'webgl2') made.add(this); return g; }; })()"""


class Counting:
    """`chromium`, its pages counting the WebGL2 contexts they make (`window.__contexts`)."""

    def __init__(self, chromium: object) -> None:
        self.chromium = chromium

    def new_page(self, **kwargs: object) -> object:
        page = self.chromium.new_page(**kwargs)
        page.add_init_script(CONTEXTS_JS)
        return page


@pytest.mark.web
def test_five_levels_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Five levels": a tower of five levels, dark (each has its light) and shown at its top: all five are
    drawn, on as many WebGL contexts as a map of two."""
    import json

    room = ["#" * 8, *["#" + "." * 6 + "#"] * 4, "#" * 8]
    hole = [*room[:2], "#..oo..#", *room[3:]]
    legend = {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
        ".": {"name": "the floor", "tags": []},
        "o": {"name": "the open edge", "tags": [], "open": True},
    }
    fights = {}
    for levels in (2, 5):  # both before three_d() moves the data root
        path = tmp_path / f"tower{levels}.json"
        above = [{"name": f"floor {z}", "rows": hole} for z in range(1, levels)]
        path.write_text(
            json.dumps({"name": f"Tower {levels}", "rows": room, "levels": above, "legend": legend, "dark": True}),
            encoding="utf-8",
        )
        top = levels - 1
        fights[levels] = loft_fight(tmp_path / str(levels), f"1,1,{top}", f"6,4,{top}", map_path=str(path))
    contexts = {}
    for levels, s in fights.items():
        top = levels - 1
        with opened(Counting(chromium), three_d(s, tmp_path, monkeypatch)) as (page, _srv, errors):
            scene(page)
            want = ";".join(f"{z}:{(z - top) * STOREY:.3f}" for z in range(levels))
            page.wait_for_function(f"{AT_LEVEL}'{want}'", timeout=15000)
            frames(page, 10)
            assert len(hook(page, "floorDraws")) == levels
            contexts[levels] = page.evaluate("window.__contexts.size")
            assert not errors
    assert contexts[2] == contexts[5] > 0


@pytest.mark.web
def test_the_handoff_over_a_gap_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The handoff over a gap": the mezzanine shown, nobody below, the transition toward the tactical view
    held at the end of its morph: the gap's cells are the tactical view's (its dimmed bar floor), each cell's colours
    within 12 levels a channel and nearly every sample too."""
    with opened(chromium, loft(tmp_path, monkeypatch, "2,2,1", "2,4,1")) as (page, _srv, errors):
        scene(page)
        page.wait_for_function(f"{AT_LEVEL}'{STACK}'", timeout=15000)
        at_rest(page)
        page.evaluate(HOLD.format("true"))
        switch_view(page)
        held_at_m(page)
        frames(page, 3)
        corners = project_many(page, [p for x, y in GAP for p in ((x, 0, y), (x + 1, 0, y + 1))])  # the view is held
        points = []
        for (x0, y0), (x1, y1) in itertools.batched(corners, 2):
            points += [[x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy] for fx in (0.2, 0.5, 0.8) for fy in (0.2, 0.5, 0.8)]
        three = shot(page)
        page.evaluate(HOLD.format("false"))
        page.wait_for_function(f"!{CANVAS}", timeout=15000)
        frames(page, 3)
        flat = shot(page)
        a, b = pixels(page, three, points), pixels(page, flat, points)
        gaps = [max(abs(p - q) for p, q in zip(u, v, strict=True)) for u, v in zip(a, b, strict=True)]
        assert sum(g <= 12 for g in gaps) / len(gaps) >= 0.98, gaps  # noqa: PLR2004
        assert not errors


@pytest.mark.web
def test_one_level_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "One level": a map with one level is one level at 0, its standing cells and its draw calls what they
    were before the scene knew of levels, and no ghost, silhouette or turn."""
    with opened(chromium, plain_room(tmp_path, monkeypatch)) as (page, _srv, errors):
        scene(page)
        at_rest(page)
        frames(page, 3)
        assert page.evaluate(f"{CANVAS}.dataset.levels") == "0:0.000"
        assert [page.evaluate(f"{CANVAS}.dataset.{h} || ''") for h in ("ghosts", "silhouettes", "turning")] == [""] * 3
        assert [page.evaluate(f"{CANVAS}.dataset.{h}") for h in ("solids", "calls")] == ONE_LEVEL
        assert not errors


@pytest.mark.web
def test_the_turn_waits_for_the_body(chromium, tmp_path, monkeypatch):
    """Scenario "The turn waits for the body" (map-3d-ragdoll): Zoie, downed by a jab, falls while the turn is still
    Aida's; the next one begins once she has lain still for a moment, and she isn't thrown again by it."""
    from fights.engine import dice as D
    from test_portraits import portrait_sheet

    s = room(
        tmp_path,
        ("Aida Grassi", (4, 4)),
        (portrait_sheet(tmp_path, "zoie_ross", "jointed"), (5, 4)),
        ("Pete Rammer", (12, 8)),
    )
    fp = s.presenter
    fp.session.set_status("zoie_ross", {**fp.session.state.fighters["zoie_ross"], "max_hp": 60, "hp": 1})
    fp.board.refresh_map()
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        page.wait_for_function(f"({CANVAS}.dataset.cards || '').split(';').length === 3", timeout=15000)
        fp = srv.presenter
        turn = fp.turn_no

        def ready() -> None:
            fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
            fp.action_id = "jab"
            fp.actions.rebuild_actions()

        on_server(srv, ready)
        page.keyboard.press("x")
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,running'", timeout=15000)
        assert fp.turn_no == turn and fp.maps["map"].playing
        page.wait_for_function(f"{CANVAS}.dataset.falls === 'zoie_ross,rest'", timeout=15000)
        assert fp.turn_no == turn  # the pause: the body seen at rest
        record(page, "c.dataset.falls")
        poll(page, lambda: fp.turn_no > turn)
        frames(page, 5)
        assert set(recorded(page)) == {"zoie_ross,rest"}
        assert not errors


@pytest.mark.web
def test_the_camera_follows_a_turn(chromium, tmp_path, monkeypatch):
    """Scenarios "A far target" and "Back to the player's zoom" (web-map-3d's camera of a turn): zoomed in on Aida, she
    walks to Zoie and jabs. The camera shows both before she moves and holds her all along; then it is as close as before."""
    from fights.engine import dice as D

    s = three_d(room(tmp_path, ("Aida Grassi", (3, 5)), ("Zoie Ross", (7, 5))), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        for _ in range(20):
            page.keyboard.press("Control+Equal")
        page.keyboard.press("Control+Home")
        settled(page, lambda: hook(page, "cam"))
        fp = srv.presenter
        cam = lambda: [float(v) for v in page.evaluate(f"{CANVAS}.dataset.cam").split(",")]  # noqa: E731  read again each time
        close = cam()
        assert close[2] < 5, close  # the two don't fit

        def ready() -> None:
            fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
            fp.dest = (6, 5)
            fp.action_id = "jab"
            fp.actions.rebuild_actions()

        on_server(srv, ready)
        record(page, "(c.dataset.cam || '') + '|' + (c.dataset.places || '')")
        turn = fp.turn_no
        page.keyboard.press("x")
        poll(page, lambda: fp.turn_no > turn)
        seen = [v.split("|", 1) for v in recorded(page)]
        shots = [([float(v) for v in c.split(",")], place_of(p, "aida_grassi")[0]) for c, p in seen]
        moving = next(i for i, (_, x) in enumerate(shots) if x > 3.6)
        (x0, _, cols, _), _ = shots[moving - 1]
        assert x0 <= 3 and x0 + cols >= 8 and cols > close[2]  # both, before she leaves
        assert all(c[0] <= x <= c[0] + c[2] for c, x in shots[moving:])
        page.wait_for_function(f"{CANVAS}.dataset.cam.split(',')[2] == {close[2]}", timeout=5000)
        assert not errors
