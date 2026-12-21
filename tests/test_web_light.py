"""The map's light in the browser (web-dynamic-lighting, web-mapview spec): what the server sends, and the client's
light pass drawn in Chromium.

The server tests run a web fight in a host Session on a small dark room (`light_room()`). The browser tests carry
`web` (skipped when no Chromium starts, tests/web_browser.py) and read the light's two canvases at cell centres
through the light layer's test hook (`window.__fights.light`). The fixture data's fighters are Aida Grassi and Zoie
Ross.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import light as LT
from fights.engine import resolve as R
from fights.web import host as H
from fights.web import spans as SP
from test_editor import data  # noqa: F401  the fixture
from web_tree import node, ops_of

SIZE = (160, 45)
SEED = "5"  # the seed whose initiative gives the first turn to the first fighter named
LAMP = (5, 4)
WALLS = {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}}
LEGEND = {
    **WALLS,
    ".": {"name": "the floor", "tags": []},
    "L": {"name": "a lamp", "tags": [], "light": 3, "light_color": "#ff8800"},
    "c": {"name": "a crate", "tags": [], "blocks": True, "opaque": False, "cover": 1},
}
ROWS = [
    "################",
    "#..............#",
    "#..............#",
    "#..............#",
    "#....L.........#",
    "#.......c......#",
    "#..............#",
    "#..............#",
    "#..............#",
    "################",
]


def light_room(
    tmp_path,
    *fighters: tuple[str, tuple[int, int]],
    rows: list[str] = ROWS,
    legend: dict | None = None,
    dark: bool = True,
    layers: bool = True,
    name: str = "room",
    motion: bool = False,
    extra: dict | None = None,
) -> H.Session:
    """A web fight in a room (`rows`, `legend`, `extra` map fields; dark or not) with `fighters` (a name and a cell),
    with no motion unless `motion`."""
    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightProgram

    room = tmp_path / f"{name}.json"
    data = {"name": "Room", "rows": rows, "legend": LEGEND if legend is None else legend} | (extra or {})
    if dark:
        data["dark"] = True
    room.write_text(json.dumps(data), encoding="utf-8")
    fighters = fighters or (("Aida Grassi", (2, 7)), ("Zoie Ross", (12, 7)))
    places = [a for nm, (x, y) in fighters for a in ("--place", f"{nm}={x},{y}")]
    p = F.parser()
    args = p.parse_args(
        [
            *(nm for nm, _ in fighters),
            "--map",
            str(room),
            *places,
            "--logs",
            str(tmp_path / f"logs_{name}"),
            "--seed",
            SEED,
            "--callouts",
            "off",
            *(() if motion else ("--motion", "off")),
        ]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=layers)
    s.view_message()
    return s


def map_node(s: H.Session) -> dict:
    """The fight map's node in a whole view."""
    return node(s.resend(), "map")


def node_cell(s: H.Session, cell: tuple[int, int]) -> tuple[int, int]:
    """Map cell `cell` in the map node's own cells (through the window drawn: the 3D view's whole level)."""
    m = s.presenter.maps["map"]
    win, ruler = m.drawn, m.drawn_ruler
    return ruler[0] // 2 + cell[0] - win.x0, ruler[1] + cell[1] - win.y0


def looks(cells: list) -> list:
    """Map cells without the flags Textual has no use for."""
    return [
        [[g, fg, bg, flags & ~(SP.FLOOR | SP.LABEL | SP.SOLID | SP.CONTROL | SP.ACTOR)] for g, fg, bg, flags in row]
        for row in cells
    ]


# =========================================================================== what the server sends


def test_layers_leave_the_light_out_of_the_cells(tmp_path):
    """Scenario "Layers leave the light out of the cells": a dark map with a legend light in a `layers` session: its
    cells equal Textual's drawing of the same map with no light (no `light`, not dark), in a session without layers;
    the cell next to the lamp has its tile's own background, and an unlit cell isn't shaded darker."""
    layered = map_node(light_room(tmp_path, name="dark"))
    legend = {**LEGEND, "L": {"name": "a lamp", "tags": []}}
    plain = map_node(light_room(tmp_path, legend=legend, dark=False, layers=False, name="plain"))
    assert looks(layered["cells"]) == looks(plain["cells"])
    baked = map_node(light_room(tmp_path, layers=False, name="baked"))  # Textual's, with the light
    s = light_room(tmp_path, name="probe")
    for cell in ((LAMP[0] + 1, LAMP[1]), (14, 1)):  # beside the lamp; far in the dark
        x, y = node_cell(s, cell)
        assert layered["cells"][y][x][2] != baked["cells"][y][x][2]


def test_the_lights_fields(tmp_path):
    """Scenario "The light's fields": the map node of a dark map with a lamp (`light: 3`, `#ff8800`) and a crate
    (cover 1) holds the bounds, the walls, the cover cell, the lamp (steady), `dark`, the lit cells round the window
    and the engine's model, all in the node's cells."""
    s = light_room(tmp_path)
    fp = s.presenter
    m = fp.maps["map"]
    light = map_node(s)["light"]
    ox, oy = node_cell(s, (0, 0))
    assert light["bounds"] == [ox - 1, oy - 1, fp.grid["w"] + 2, fp.grid["h"] + 2]
    walls = {(x + ox, y + oy) for y, row in enumerate(ROWS) for x, ch in enumerate(row) if ch == "#"}
    assert walls <= {tuple(c) for c in light["opaque"]}
    assert [ox - 1, oy - 1] in light["opaque"]  # off the map: opaque
    assert light["cover"] == [[8 + ox, 5 + oy, 1, 1]]  # its object's number last (resolve.cover_groups())
    assert light["lights"] == [[LAMP[0] + ox, LAMP[1] + oy, 3, "#ff8800", "steady"]]
    assert light["dark"] is True
    win = m.window
    expected = sorted(
        [x + ox, y + oy]
        for x, y in R.lit_cells(fp.grid)
        if win.x0 - 1 <= x < win.x0 + win.cols + 1 and win.y0 - 1 <= y < win.y0 + win.rows + 1
    )
    assert light["lit"] == expected and [LAMP[0] + 4 + ox, LAMP[1] + oy] in light["lit"]
    assert light["model"] == {"reach": 3.5, "core": 0.6, "cover_pass": {"1": 0.65, "2": 0.3}, "lit_level": 0.1}
    assert light["model"] == LT.MODEL


def test_unchanged_not_resent(tmp_path):
    """Scenario "Unchanged, not resent": a fighter steps one cell and the window doesn't move: no `light` in the
    patch."""
    s = light_room(tmp_path)
    fp = s.presenter
    m = fp.maps["map"]
    window = (m.window.x0, m.window.y0)
    actor = fp.actor
    x, y = R.position(actor)
    fp.dest = (x + 1, y)
    fp.actions.rebuild_actions()
    patch = s.handle({"type": "key", "key": "x"})
    assert R.position(actor) == (x + 1, y) and (m.window.x0, m.window.y0) == window
    ops = ops_of(patch, "map")
    assert ops and all("light" not in op.get("f", {}) for op in ops)


def test_no_layers_no_light(tmp_path, data):
    """Scenario "No layers, no light": the same fight for a session without `layers` has no `light`; nor has the map
    editor's painter showing a dark map with a light (Dark Room), in a `layers` session."""
    from fights.present.editor import presenter as EP
    from test_editor_presenter import make_model

    s = light_room(tmp_path, layers=False)
    assert "light" not in map_node(s)
    ed = H.Session(EP.EditorProgram(make_model(data)), (200, 50))
    ed.set_layers(on=True)
    ed.frame()
    doc = next(d for d in ed.presenter.model.maps if d.name == "Dark Room")
    ed.presenter.handle(H.EV.NodeHighlighted("tree", f"map:{doc.source.path}"))
    painter = node(ed.resend(), "painter")
    assert painter["k"] == "Map" and "light" not in painter


def test_light_kinds():
    """A light's kind: from its tile's flames, its name, its liquid; steady otherwise."""
    from fights.present.map.layers import light_kind

    assert light_kind("brazier", {}) == light_kind("x", {"flames": True}) == "fire"
    assert light_kind("pool", {"liquid": "lava"}) == "lava"
    assert light_kind("pool", {"liquid": "water"}) == "water"
    assert light_kind("neon_sign", {}) == "neon_sign" and light_kind("strobe", {}) == "strobe"
    assert light_kind("lamp", {}) == "steady"


# =========================================================================== the light drawn in Chromium

CAVE = [  # L (light 2) at 8,6; walls at 11,6 (12,6 behind it) and 8,7 (next to L); a shelf (cover 2) at 8,4
    "####################",
    "#..................#",
    "#..................#",
    "#..................#",
    "#.......s..........#",
    "#..................#",
    "#.......L..#.......#",
    "#.......#..........#",
    "#..................#",
    "#..................#",
    "#..................#",
    "####################",
]
CAVE_LEGEND = {
    **WALLS,
    ".": {"name": "the floor", "tags": []},
    "L": {"name": "a lantern", "tags": [], "light": 2},
    "s": {"name": "a shelf", "tags": [], "blocks": True, "opaque": False, "cover": 2},
}
FAR = (("Aida Grassi", (16, 10)), ("Zoie Ross", (18, 10)))  # out of the way of every ray the tests read

# the darkness (or glow) canvas's pixel at the centre of node cell [col, row]: [r, g, b, a]
PIXEL_JS = """([cls, col, row]) => {
  const box = document.querySelector('canvas[data-map=map]').parentElement;
  const c = box.querySelector('canvas.' + cls);
  const [w, h, ox, oy] = box.querySelector('canvas.light-dark').dataset.place.split(',').map(Number);
  return Array.from(c.getContext('2d').getImageData(Math.floor(ox + (col + 0.5) * w), Math.floor(oy + (row + 0.5) * h), 1, 1).data);
}"""
LIGHT_EL = "document.querySelector('canvas[data-map=map]')?.parentElement.querySelector('canvas.light-dark')"
AMBIENT = round(255 * 0.12)


def lit_page(chromium, s: H.Session, query: str = ""):
    """The fight of `s` served and opened in Chromium (its hello has `layers`): (page, server's session, errors)."""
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
            page.wait_for_function(f"['gl', 'flat'].includes({LIGHT_EL}?.dataset.mode)", timeout=15000)
            return page, next(iter(server.sessions.by_id.values())), errors

        def __exit__(self, *exc):
            return self.ctx.__exit__(*exc)

    return Opened()


def pixel(page, s: H.Session, cell: tuple[int, int], cls: str = "light-dark") -> list[int]:
    """The light canvas `cls`'s pixel at map cell `cell`'s centre."""
    return page.evaluate(PIXEL_JS, [cls, *node_cell(s, cell)])


def hook(page, k: str) -> str:
    """The light layer's test hook `k` (mode, renders, exposure, place)."""
    return page.evaluate(f"{LIGHT_EL}.dataset.{k}")


def settled_eye(page) -> float:
    """The exposure once it has stopped moving."""
    from web_browser import settled

    return float(settled(page, lambda: hook(page, "exposure"), quiet=0.6, timeout=20))


@pytest.mark.web
def test_the_light_in_the_cave_in_chromium(chromium, tmp_path):
    """Scenarios "Light across the cave", "A wall's shadow", "Walls stay dark", "Cover dims", "Lit fog" and "A
    steady light rests": a dark, foggy cave lit by one lantern (`light: 2`)."""
    made = light_room(tmp_path, *FAR, rows=CAVE, legend=CAVE_LEGEND, extra={"fog": {"density": 0.3}}, name="cave")
    with lit_page(chromium, made) as (page, s, errors):
        assert hook(page, "mode") == "gl"
        settled_eye(page)
        near, far = pixel(page, s, (6, 6))[0], pixel(page, s, (2, 6))[0]
        assert AMBIENT < far < near  # "Light across the cave": 6 cells out lit, less than 2 out
        assert abs(pixel(page, s, (12, 6))[0] - AMBIENT) <= 1  # "A wall's shadow"
        assert abs(pixel(page, s, (8, 7))[0] - AMBIENT) <= 1  # "Walls stay dark"
        assert pixel(page, s, (8, 3))[0] < pixel(page, s, (5, 6))[0]  # "Cover dims": 3 out, behind the shelf
        order = page.evaluate(
            "[...document.querySelector('canvas[data-map=map]').parentElement.querySelectorAll('canvas')]"
            ".map(c => c.className)"
        )
        assert order.index("fog") < order.index("light-dark") < order.index("guides")  # "Lit fog"
        assert order.index("fog") < order.index("light-glow") < order.index("guides")
        renders = hook(page, "renders")  # "A steady light rests"
        page.wait_for_timeout(1000)
        assert hook(page, "renders") == renders
        assert not errors


@pytest.mark.web
def test_an_object_doesnt_shade_itself_in_chromium(chromium, tmp_path):
    """Scenario "An object doesn't shade itself": a row of shelves (cover 2) from 4,4 to 11,4 and a lantern on 12,5:
    the far shelf is drawn as bright as the floor cell mirrored across the lantern's row (4,6, nothing between), not
    in the bands its neighbours' shadows cut."""
    rows = with_light(["#" * 20] + ["#" + "." * 18 + "#"] * 10 + ["#" * 20], (12, 5))
    rows[4] = rows[4][:4] + "s" * 8 + rows[4][12:]
    legend = {**CAVE_LEGEND, "L": {"name": "a lantern", "tags": [], "light": 3}}
    made = light_room(tmp_path, *FAR, rows=rows, legend=legend, name="shelves")
    with lit_page(chromium, made) as (page, s, errors):
        assert hook(page, "mode") == "gl"
        settled_eye(page)
        shelf, floor = pixel(page, s, (4, 4))[0], pixel(page, s, (4, 6))[0]
        assert floor > AMBIENT + 10 and abs(shelf - floor) <= 3  # noqa: PLR2004  lit, and within a few levels
        assert not errors


@pytest.mark.web
def test_callouts_ignore_the_light_in_chromium(chromium, tmp_path):
    """Scenario "Callouts ignore the light": a callout held over a dark corner of the cave: the darkness over its
    cells is white (no shade) and the glow there is black, while the dark floor beside it stays at the ambient."""
    made = light_room(tmp_path, *FAR, rows=CAVE, legend=CAVE_LEGEND, name="callouts")
    with lit_page(chromium, made) as (page, s, errors):
        assert hook(page, "mode") == "gl"
        settled_eye(page)
        fp = s.presenter
        zoie = R.position(fp.by_name("Zoie Ross"))
        m = fp.maps["map"]

        def hold() -> None:
            m.hold_callouts([("target", zoie, "hit", "bold #ff6b6b")], seconds=60)
            s.changed()

        s.running_loop().call_soon_threadsafe(hold)
        page.wait_for_timeout(300)
        rows = map_node(s)["cells"]
        top = [(c, r) for r, row in enumerate(rows) for c, cell in enumerate(row) if cell[3] & SP.TOP]
        assert top
        col, row = top[len(top) // 2]
        page.wait_for_function(f"({PIXEL_JS})(['light-dark', {col}, {row}])[0] === 255", timeout=10000)
        assert page.evaluate(PIXEL_JS, ["light-dark", col, row])[:3] == [255, 255, 255]
        assert page.evaluate(PIXEL_JS, ["light-glow", col, row])[:3] == [0, 0, 0]
        assert abs(pixel(page, s, (14, 10))[0] - AMBIENT) <= 1  # the dark floor beside it: shaded as ever
        assert not errors


OPEN = ["#" * 20] + ["#" + "." * 18 + "#"] * 10 + ["#" * 20]


def with_light(rows: list[str], cell: tuple[int, int], glyph: str = "L") -> list[str]:
    """`rows` with `glyph` on `cell`."""
    out = list(rows)
    x, y = cell
    out[y] = out[y][:x] + glyph + out[y][x + 1 :]
    return out


# a recorder over the next `ms` milliseconds: the darkness's red at node cell [col, row] and the exposure, per frame
RECORD_JS = """([col, row, ms]) => {
  const box = document.querySelector('canvas[data-map=map]').parentElement;
  const c = box.querySelector('canvas.light-dark');
  const t0 = performance.now();
  window.__lightLog = [];
  const step = () => {
    const [w, h, ox, oy] = c.dataset.place.split(',').map(Number);
    const r = c.getContext('2d').getImageData(Math.floor(ox + (col + 0.5) * w), Math.floor(oy + (row + 0.5) * h), 1, 1).data[0];
    window.__lightLog.push([performance.now() - t0, r, Number(c.dataset.exposure)]);
    if (performance.now() - t0 < ms) requestAnimationFrame(step); else window.__lightDone = true;
  };
  window.__lightDone = false;
  requestAnimationFrame(step);
}"""


@pytest.mark.web
def test_a_dim_cave_and_a_fireball_in_chromium(chromium, tmp_path):
    """Scenarios "A dim cave opens up" (one `light: 1`: after 3 seconds the exposure is above 2), "A flash closes it
    down" (a firebomb's burst: the exposure falls below its settled value while it burns) and "A fireball lights the
    room" (the darkness beside the burst rises while it burns and falls back after)."""
    import copy

    legend = {**CAVE_LEGEND, "L": {"name": "a candle", "tags": [], "light": 1}}
    rows = with_light(OPEN, (3, 3))
    made = light_room(
        tmp_path, ("Aida Grassi", (5, 6)), ("Zoie Ross", (10, 6)), rows=rows, legend=legend, motion=True, name="dim"
    )
    with lit_page(chromium, made) as (page, s, errors):
        page.wait_for_function(f"Number({LIGHT_EL}.dataset.exposure) > 2", timeout=3000)  # "A dim cave opens up"
        settled = settled_eye(page)
        beside = (12, 6)  # next to the burst's cells (9..11, 5..7)
        before = pixel(page, s, beside)[0]
        fp = s.presenter
        assert fp.actor["name"] == "Aida Grassi"
        actor = R.fid(fp.actor)
        molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
                   "inflicts": ["burning"]}  # fmt: skip
        fp.session.state = fp.session.state.with_status(
            actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
        )
        fp.action_id = "lob_firebomb"
        fp.aim = (10, 6)
        fp.actions.rebuild_actions()
        page.evaluate(RECORD_JS, [*node_cell(s, beside), 2000])
        page.keyboard.press("x")
        page.wait_for_function("window.__lightDone === true", timeout=10000)
        log = page.evaluate("window.__lightLog")
        assert min(e for _, _, e in log) < 0.9 * settled  # "A flash closes it down"
        assert max(r for _, r, _ in log) > before + 20  # "A fireball lights the room"
        assert abs(log[-1][1] - before) <= 2  # ... and falls back after
        assert not errors


@pytest.mark.web
def test_a_flickering_fire_in_chromium(chromium, tmp_path):
    """Scenario "A flickering fire": a dark map's only light a `fire` tile: the darkness 2 cells from it changes
    between frames 200 ms apart."""
    legend = {**CAVE_LEGEND, "L": {"name": "a campfire", "tags": [], "tile": "fire", "light": 2}}
    made = light_room(tmp_path, *FAR, rows=with_light(OPEN, (8, 5)), legend=legend, name="fire")
    assert [x[4] for x in map_node(made)["light"]["lights"]] == ["fire"]
    with lit_page(chromium, made) as (page, s, errors):
        seen = []
        for _ in range(6):
            seen.append(pixel(page, s, (10, 5)))
            page.wait_for_timeout(200)
        assert len({tuple(p) for p in seen}) > 1
        assert not errors


@pytest.mark.web
def test_a_lit_map_isnt_darkened_in_chromium(chromium, tmp_path):
    """Scenario "A lit map isn't darkened": a map that isn't dark, with a lamp: the darkness canvas is white
    everywhere, and the glow above black near the lamp."""
    made = light_room(tmp_path, dark=False, name="lit")
    with lit_page(chromium, made) as (page, s, errors):
        assert hook(page, "mode") == "gl"
        white = page.evaluate(
            f"(() => {{ const c = {LIGHT_EL}; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;"
            " for (let i = 0; i < d.length; i += 4) if (d[i] < 255 || d[i + 1] < 255 || d[i + 2] < 255) return false;"
            " return true; })()"
        )
        assert white
        assert sum(pixel(page, s, (LAMP[0] + 1, LAMP[1]), "light-glow")[:3]) > 0
        assert not errors


@pytest.mark.web
def test_shaded_unlit_cells_in_chromium(chromium, tmp_path):
    """Scenario "Shaded unlit cells": with WebGL2 off (`?gpu=0`), a dark map's cell outside `lit` is shaded at 0.12 of
    white, a cell inside isn't, and the page shows no error."""
    made = light_room(tmp_path, name="flat")
    lit = {tuple(c) for c in map_node(made)["light"]["lit"]}
    inside, outside = (LAMP[0] + 1, LAMP[1]), (14, 1)
    assert node_cell(made, inside) in lit and node_cell(made, outside) not in lit
    with lit_page(chromium, made, "&gpu=0") as (page, s, errors):
        assert hook(page, "mode") == "flat"
        assert pixel(page, s, outside) == [AMBIENT, AMBIENT, AMBIENT, 255]
        assert pixel(page, s, inside)[3] == 0
        assert not errors
        assert not page.locator(".error, .k-error").count()


# =========================================================================== lighting-config


def lit_by(monkeypatch, tmp_path, lighting: dict) -> None:
    """The active chain's lighting read from one folder holding `lighting` (settings.lighting())."""
    from fights.engine import settings as SET

    folder = tmp_path / f"lighting{len(list(tmp_path.glob('lighting*')))}"
    folder.mkdir()
    (folder / "lighting.json").write_text(json.dumps(lighting), encoding="utf-8")
    monkeypatch.setattr(SET, "chain_folders", lambda: [folder])


def test_the_look_sent(tmp_path, monkeypatch):
    """Scenario "The look sent": the setting's lighting has glow 0.5 and eye.key 0.6: the map node's `light.look` has
    them, every other key at its default, and no `effects`."""
    from fights.engine import settings as SET

    s = light_room(tmp_path)
    assert map_node(s)["light"]["look"] == {k: v for k, v in SET.DEFAULT_LIGHTING.items() if k != "effects"}
    lit_by(monkeypatch, tmp_path, {"glow": 0.5, "eye": {"key": 0.6}})
    look = map_node(light_room(tmp_path, name="tuned"))["light"]["look"]
    want = {k: v for k, v in SET.DEFAULT_LIGHTING.items() if k != "effects"}
    assert look == {**want, "glow": 0.5, "eye": {**want["eye"], "key": 0.6}}


@pytest.mark.web
def test_brighter_flames_drawn_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "Brighter flames drawn": the same firebomb on the same dark map, once at brightness 1 and once at 2,
    the eye held still (min = max): the darkness beside the burst at its peak is lighter at 2."""
    import copy

    eye = {"min": 0.4, "max": 0.4, "open_s": 0.01, "close_s": 0.01}
    peaks = []
    for brightness in (1, 2):
        lit_by(monkeypatch, tmp_path, {"eye": eye, "effects": {"brightness": brightness}})
        made = light_room(
            tmp_path, ("Aida Grassi", (5, 6)), ("Zoie Ross", (10, 6)), rows=OPEN, legend=CAVE_LEGEND, motion=True,
            name=f"burst{brightness}",
        )  # fmt: skip
        with lit_page(chromium, made) as (page, s, errors):
            page.wait_for_function(f"Number({LIGHT_EL}.dataset.exposure) < 0.41", timeout=5000)
            fp = s.presenter
            actor = R.fid(fp.actor)
            molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
                       "inflicts": ["burning"]}  # fmt: skip
            fp.session.state = fp.session.state.with_status(
                actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
            )
            fp.action_id = "lob_firebomb"
            fp.aim = (10, 6)
            fp.actions.rebuild_actions()
            page.evaluate(RECORD_JS, [*node_cell(s, (12, 6)), 1500])
            page.keyboard.press("x")
            page.wait_for_function("window.__lightDone === true", timeout=10000)
            log = page.evaluate("window.__lightLog")
            assert all(abs(e - 0.4) < 0.01 for _, _, e in log)  # the eye held still
            peaks.append(max(r for _, r, _ in log))
            assert not errors
    assert peaks[1] > peaks[0] + 5


@pytest.mark.web
def test_the_eyes_key_drawn_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "The eye's key drawn": a dark map with one light, shown with eye.key 0.6 and with 0.4,
    each until the eye settles: the settled exposure is higher with 0.6."""
    legend = {**CAVE_LEGEND, "L": {"name": "a lamp", "tags": [], "light": 4}}
    rows = with_light(OPEN, (3, 3))
    settled = {}
    for key in (0.4, 0.6):
        lit_by(monkeypatch, tmp_path, {"eye": {"key": key, "open_s": 0.1, "close_s": 0.1}})
        made = light_room(tmp_path, *FAR, rows=rows, legend=legend, name=f"key{key}")
        with lit_page(chromium, made) as (page, _s, errors):
            settled[key] = settled_eye(page)
            assert not errors
    assert settled[0.6] > settled[0.4] * 1.3


@pytest.mark.web
def test_a_blast_lights_far_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenario "A blast lights far": a dark map 44 cells wide, a firebomb's burst at one end with radius 4 and
    brightness 9 (the setting's effects): the darkness 35 cells away rises above the ambient while it burns; at
    brightness 1 it stays at the ambient. The eye is held still (min = max = 1)."""
    import copy

    hall = ["#" * 44] + ["#" + "." * 42 + "#"] * 7 + ["#" * 44]
    far = (38, 4)  # 35 cells from the burst at 3,4
    rises = {}
    for brightness in (1, 9):
        lit_by(monkeypatch, tmp_path, {"eye": {"min": 1, "max": 1}, "effects": {"brightness": brightness, "radius": 4}})
        made = light_room(
            tmp_path, ("Aida Grassi", (2, 2)), ("Zoie Ross", (3, 4)), rows=hall, legend=CAVE_LEGEND, motion=True,
            name=f"hall{brightness}",
        )  # fmt: skip
        with lit_page(chromium, made) as (page, s, errors):
            fp = s.presenter
            if fp.actor["name"] != "Aida Grassi":
                pytest.skip("the seed gave the first turn to the other fighter")
            actor = R.fid(fp.actor)
            molotov = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
                       "inflicts": ["burning"]}  # fmt: skip
            fp.session.state = fp.session.state.with_status(
                actor, {**fp.session.state.fighters[actor], "holding": copy.deepcopy(molotov)}
            )
            fp.action_id = "lob_firebomb"
            fp.aim = (3, 4)
            fp.actions.rebuild_actions()
            before = pixel(page, s, far)[0]
            page.evaluate(RECORD_JS, [*node_cell(s, far), 1500])
            page.keyboard.press("x")
            page.wait_for_function("window.__lightDone === true", timeout=10000)
            log = page.evaluate("window.__lightLog")
            rises[brightness] = max(r for _, r, _ in log) - before
            assert not errors
    assert abs(rises[1]) <= 1
    assert rises[9] >= 3
