"""The 3D view of the fight map in Chromium (web-map-3d): the scene the client builds from the map node, its fallback,
its mouse, its motions (map-3d-motion) and the flat map idle under it.

Every test carries `web`. A test that needs the scene drawn skips where Chromium makes no WebGL2 renderer (headless
Chromium on some machines refuses one: `scene()` says so); the fallback's test (`?gpu=0`) runs everywhere. The scene's
test hooks are on its canvas (`canvas.map3d`'s dataset: mode, renders, window, solids, cards, fog, view; and since
map-3d-cards soil, chest, actor, tags and rings). The fights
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
        page.keyboard.press("S")  # the tags are the side overlay's (map-3d-cards)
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
def test_a_knockdown_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A knockdown": Aida at 4,4 trips Zoie at 5,4, who falls to the right: after the motion's last frame
    Zoie's card turns down to the right on the lying clock (a share between 0 and 1 seen) and lies flat (1).

    map-3d-cards: "Down with the card" (the overlay off: no tag, her chest label unchanged) and "A fighter down in the
    overlay" (`S`: her tag over the lying card)."""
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
        zoie = MD.label_of("Zoie Ross", [c["name"] for c in fp.chars])
        assert hook(page, "tags") == []  # the overlay off: no tag
        assert f"zoie_ross={zoie}" in hook(page, "chest")  # her label on the lying card
        assert not page.query_selector_all(".map3d-labels .map3d-tag")
        page.keyboard.press("S")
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
    """Scenario "Sides shown": `S` in 3D: every card drawn flat in its side's colour with its ring and its name tag;
    `S` again: lit as before, the rings and the tags gone."""
    s = three_d(light_room(tmp_path, dark=False), tmp_path, monkeypatch)
    with opened(chromium, s) as (page, _srv, errors):
        scene(page)
        assert page.evaluate(f"{CANVAS}.dataset.sides") == "0"
        assert hook(page, "tags") == hook(page, "rings") == []
        page.keyboard.press("S")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '1'", timeout=15000)
        both = ["aida_grassi", "zoie_ross"]
        assert sorted(hook(page, "tags")) == sorted(hook(page, "rings")) == both
        page.wait_for_function("document.querySelectorAll('.map3d-labels .map3d-tag').length === 2", timeout=15000)
        page.keyboard.press("S")
        page.wait_for_function(f"{CANVAS}.dataset.sides === '0'", timeout=15000)
        assert hook(page, "tags") == hook(page, "rings") == []
        assert not page.query_selector_all(".map3d-labels .map3d-tag")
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
        page.keyboard.press("S")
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
def test_marked_and_clean_while_acting_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Marked", "The next turn" and "Clean while acting": gore on, both fighters bloodied, Aida's turn:
    the `actor` hook is Aida's key and only Zoie's card is soiled; Aida jabs (a miss) and Zoie's turn begins: the
    marker is Zoie's, and Aida's card is soiled again while Zoie's is drawn clean."""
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
        assert soil_keys(page) == ["zoie_ross=blood8"]
        fp = srv.presenter
        fp.dice = D.Scripted({"attack": 1, "defense": 10}, otherwise=5, spare=True)
        fp.action_id = "jab"
        fp.actions.rebuild_actions()
        page.keyboard.press("x")
        poll(page, lambda: fp.actor["name"] == "Zoie Ross")
        page.wait_for_function(f"{CANVAS}.dataset.actor === 'zoie_ross'", timeout=15000)
        assert soil_keys(page) == ["aida_grassi=blood8"]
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
