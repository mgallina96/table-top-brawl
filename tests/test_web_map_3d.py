"""The 3D view of the fight map in Chromium (web-map-3d): the scene the client builds from the map node, its fallback,
its mouse, its motions (map-3d-motion) and the flat map idle under it.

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
from fights.present.map import draw as MD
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
def test_the_camera_after_a_pan_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The camera after a pan": a map wider than its pane panned right with shift+right: the scene holds
    the whole map all along, and the camera glides to the new window."""
    wide = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]
    s = three_d(light_room(tmp_path, rows=wide, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        m = srv.presenter.maps["map"]
        assert m.window.cols < 120  # noqa: PLR2004  the map is wider than its pane
        whole = page.evaluate(f"{CANVAS}.dataset.window")
        assert whole.split(",")[2:] == ["120", "12"]  # the whole map is in the scene
        x0 = m.window.x0
        page.keyboard.press("m")
        page.keyboard.press("Shift+ArrowRight")
        poll(page, lambda: m.window.x0 > x0)
        at = node_cell(srv, (m.window.x0, m.window.y0))
        want = f"{at[0]},{at[1]},{m.window.cols},{m.window.rows}"
        page.wait_for_function(f"{CANVAS}.dataset.cam === '{want}'", timeout=15000)
        page.wait_for_function(f"{CANVAS}.dataset.gliding === '0'", timeout=15000)
        assert page.evaluate(f"{CANVAS}.dataset.window") == whole  # nothing built again: the camera moved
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
def test_sharp_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Sharp": the canvas's drawing buffer is its box in device pixels (no resampling), and each fighter's
    name tag is the page's text over it, on whole pixels."""
    s = three_d(light_room(tmp_path, ("Aida Grassi", (6, 6)), ("Zoie Ross", (12, 3)), dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        page.wait_for_function("document.querySelectorAll('.map3d-labels .map3d-tag').length === 2", timeout=15000)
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


# =========================================================================== motions in 3D (map-3d-motion)

# every display frame, a hook of the 3D canvas (or the flat map's) recorded while it changes: window.__rec
RECORD_JS = """(read) => { window.__rec = []; const f = new Function('c', 'm', 'return ' + read);
  const look = () => { const c = document.querySelector('canvas.map3d'), m = document.querySelector('canvas[data-map=map]');
    const v = c && m ? f(c, m) : undefined;
    if (v !== undefined && v !== window.__rec[window.__rec.length - 1]) window.__rec.push(v);
    requestAnimationFrame(look); }; look(); }"""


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
    """A web fight with motion in an open room 16 x 10 (callouts only when asked), seed 5 (the first named first)."""
    import json

    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    path = tmp_path / "open.json"
    path.write_text(json.dumps({"name": "Room", "rows": ["." * 16] * 10, "legend": {}}), encoding="utf-8")
    places = [a for nm, (x, y) in fighters for a in ("--place", f"{nm}={x},{y}")]
    p = F.parser()
    args = p.parse_args(
        [*(nm for nm, _ in fighters), "--map", str(path), *places, "--logs", str(tmp_path / "logs"), "--seed", "5"]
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
        record(page, "c.style.display + '|' + (c.dataset.places || '')")
        fp = srv.presenter
        m = fp.maps["map"]
        fp.dest = (3, 8)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: (3, 8) in {R.position(c) for c in fp.chars})
        poll(page, lambda: not m.playing)
        x, z = node_cell(srv, (3, 8))
        page.wait_for_function(f"({CANVAS}.dataset.places || '').includes('aida_grassi:{x + 0.5:.3f},0.000,{z + 0.5:.3f}')")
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
def test_a_knockdown_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A knockdown": Aida at 4,4 trips Zoie at 5,4, who falls to the right: after the motion's last frame
    Zoie's card turns down to the right on the lying clock (a share between 0 and 1 seen) and lies flat (1)."""
    from fights.engine import dice as D

    s = three_d(room(tmp_path, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4))), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        record(page, "c.dataset.places || ''")
        fp = srv.presenter
        assert fp.actor["name"] == "Aida Grassi"
        fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
        fp.action_id = "trip"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: R.has(next(c for c in fp.chars if R.fid(c) == "zoie_ross"), "prone"))
        page.wait_for_function("window.__rec.some((v) => v.includes(',1.00,'))", timeout=15000)
        turns = [place_of(v, "zoie_ross")[3] for v in recorded(page) if "zoie_ross:" in v]
        assert 1.0 in turns
        assert any(0 < t < 1 for t in turns)  # turning, not jumping
        assert all(t >= 0 for t in turns)  # to the right
        assert "zoie_ross" in page.evaluate(f"{CANVAS}.dataset.tags").split(";")  # down, her name still shows
        assert not errors


@pytest.mark.web
def test_a_firebomb_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "A firebomb" and "A thrown knife": Aida lobs a firebomb onto 10,5 in 3D: the flight flies 0.7 over
    the floor along its line; the fire's canvas is sent to the scene while it burns, embers rise, and the fire
    lights the map (the light layer told of it)."""
    s = room(tmp_path, ("Aida Grassi", (4, 5)), ("Zoie Ross", (10, 5)))
    holding_molotov(s.presenter)
    s = three_d(s, tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        record(page, "c.dataset.shots || ''")
        fp = srv.presenter
        assert fp.actor["name"] == "Aida Grassi"
        uploads = int(page.evaluate(f"{CANVAS}.dataset.uploads || '0'"))
        fp.action_id = "lob_firebomb"
        fp.aim = (10, 5)
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        page.wait_for_function(f"Number({CANVAS}.dataset.embersMax || 0) > 0", timeout=15000)
        page.wait_for_function(f"Number({CANVAS}.dataset.fireLit || 0) > 0", timeout=15000)
        page.wait_for_function(f"Number({CANVAS}.dataset.uploads || 0) > {uploads}", timeout=15000)
        poll(page, lambda: not fp.maps["map"].playing)
        flights = [[float(v) for v in p.split(",")] for shot in recorded(page) if shot for p in shot.split(";")]
        assert flights, "no shot seen"
        (ax, az), (bx, bz) = node_cell(srv, (4, 5)), node_cell(srv, (10, 5))
        for x, y, z in flights:
            assert y == pytest.approx(0.7)
            assert ax + 0.5 - 1e-6 <= x <= bx + 0.5 + 1e-6 and z == pytest.approx(az + 0.5)
        assert not errors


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
        assert not errors


@pytest.mark.web
def test_sides_shown_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Sides shown": `S` in 3D: every card drawn flat in its side's colour; `S` again: lit as before."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        assert page.evaluate(f"{CANVAS}.dataset.sides") == "0"
        page.keyboard.press("S")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '1'", timeout=15000)
        page.keyboard.press("S")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '0'", timeout=15000)
        assert not errors


@pytest.mark.web
def test_back_to_flat_after_a_turn_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Back to flat after a turn": a walk played in 3D, the flat map idle meanwhile (paused, not painted);
    `3`: the flat map is painted at once with Aida on her new cell."""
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
        page.keyboard.press("3")
        page.wait_for_function(f"!{CANVAS} && {flat}.dataset.paused === '0'", timeout=15000)
        assert int(page.evaluate(f"{flat}.dataset.draws")) > int(draws)
        assert not errors
