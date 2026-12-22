"""The 3D view of the fight map (web-map-3d), its remembered flag (settings) and the tile shapes in the editor (editor):
what the server sends and the fight screen's key, on the host's Session and the presenter harness.

Every test that writes the data root's `settings.json` points `paths.DATA` at its own `tmp_path` once the fight's
names are found (the fixture data stays as it is). The client's side (the quads, the cards, the picking) is tested in
`web/client/test/map3d.test.ts`; the browser's in `tests/test_web_map_3d.py`.
"""

from __future__ import annotations

import itertools
import json

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.tilesets import load_tileset
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightPresenter, FightProgram
from fights.present.map import draw as MD
from fights.present.map import layers as LY
from fights.present.map.state import ZOOMS, MapState
from fights.web import host as H
from fights.web import spans as SP
from present import Harness
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter_maps import editor, open_tileset
from web_tree import node, ops_of

SIZE = (160, 45)
ARENA = str(R.MAPS_PATH / "arena.json")
BAR = str(R.MAPS_PATH / "bar.json")
AIDA = (3, 4)  # where Aida Grassi stands on the arena


def setup_of(tmp_path, *extra: str, map_path: str = ARENA) -> FS.FightSetup:
    """The fixture duo on the arena (Aida at AIDA, Zoie at 6,4), seed 3, no motion, from a command line."""
    p = F.parser()
    args = p.parse_args(
        [
            "Aida Grassi",
            "Zoie Ross",
            "--map",
            map_path,
            "--place",
            f"Aida Grassi={AIDA[0]},{AIDA[1]}",
            "--place",
            "Zoie Ross=6,4",
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "3",
            "--motion",
            "off",
            "--callouts",
            "off",
            *extra,
        ]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    return FS.fight_setup(p, args)


def web_fight(tmp_path, monkeypatch, *extra: str, on: bool = True, map_path: str = ARENA) -> H.Session:
    """A web fight on the arena for a client that draws the layers, its data root in tmp_path, 3D on (`on`)."""
    setup = setup_of(tmp_path, *extra, map_path=map_path)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    if on:
        (tmp_path / "settings.json").write_text('{"map_3d": true}', encoding="utf-8")
    s = H.Session(FightProgram(setup), SIZE)
    s.set_layers(on=True)
    s.view_message()
    return s


def map_node(s: H.Session) -> dict:
    """The fight map's node in a whole view."""
    return node(s.resend(), "map")


def node_cell(s: H.Session, cell: tuple[int, int]) -> tuple[int, int]:
    """Map cell `cell` in the map node's own cells (through the window drawn: the 3D view's whole level)."""
    m = s.presenter.maps["map"]
    return m.drawn_ruler[0] // 2 + cell[0] - m.drawn.x0, m.drawn_ruler[1] + cell[1] - m.drawn.y0


def floor_cell(s: H.Session, cell: tuple[int, int]) -> tuple[int, int]:
    """Map cell `cell` in the node's `floor` (the drawn window's own cells)."""
    m = s.presenter.maps["map"]
    return cell[0] - m.drawn.x0, cell[1] - m.drawn.y0


def floor_glyph(grid: dict, cell: tuple[int, int], tileset: str | dict | None) -> str:
    """The floor tile's two characters as the map draws them on `cell` (its variant there)."""
    ts = load_tileset(tileset)
    return MD.tile_look(grid, cell, ts["tiles"][ts["floor"]], ".", lambda _c: None)[0]


# =========================================================================== settings: the flag


def test_left_out(tmp_path, shipped_3d_default):
    """Scenario "Left out": `{"default": "modern-city"}`: map_3d() is true (no file, another value: true too)."""
    assert SET.map_3d(tmp_path) is True
    (tmp_path / "settings.json").write_text('{"default": "modern-city"}', encoding="utf-8")
    assert SET.map_3d(tmp_path) is True
    (tmp_path / "settings.json").write_text('{"map_3d": "no"}', encoding="utf-8")
    assert SET.map_3d(tmp_path) is True


def test_switched_off(tmp_path, shipped_3d_default):
    """Scenario "Switched off": `"map_3d": false`: map_3d() is false."""
    (tmp_path / "settings.json").write_text('{"default": "modern-city", "map_3d": false}', encoding="utf-8")
    assert SET.map_3d(tmp_path) is False


def test_written_the_rest_kept(tmp_path, shipped_3d_default):
    """Scenario "Written, the rest kept": set_flag("map_3d", False) on a file with `default` and `gore` keeps both,
    and map_3d() reads false."""
    path = tmp_path / "settings.json"
    path.write_text('{"default": "modern-city", "gore": true}', encoding="utf-8")
    SET.set_flag("map_3d", False, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"default": "modern-city", "gore": True, "map_3d": False}
    assert SET.map_3d(tmp_path) is False
    missing = tmp_path / "new"
    SET.set_flag("map_3d", True, missing)  # a missing file is made
    assert json.loads((missing / "settings.json").read_text(encoding="utf-8")) == {"map_3d": True}


# =========================================================================== the switch


def test_switching_on_and_off(tmp_path, monkeypatch):
    """Scenario "Switching on and off": `3` on the arena's tactical view, then `3` again: `view3d` true, then false,
    the notices "3D view" then "Tactical view"; the data root's settings.json ends with `"map_3d": false`."""
    setup = setup_of(tmp_path)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    fp = FightPresenter(setup)
    h = Harness(fp, SIZE)
    assert h.find("map").view3d is False
    h.press("3")
    assert h.find("map").view3d is True and SET.map_3d(tmp_path) is True
    h.press("3")
    assert h.find("map").view3d is False
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {"map_3d": False}
    assert [t for t, _ in h.notifications][-2:] == ["3D view", "Tactical view"]  # map-3d-tactical-transition


def test_remembered(tmp_path, monkeypatch):
    """Scenario "Remembered": settings.json has `"map_3d": true` and a fight is opened: the map node's view3d is true."""
    setup = setup_of(tmp_path)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    (tmp_path / "settings.json").write_text('{"map_3d": true}', encoding="utf-8")
    h = Harness(FightPresenter(setup), SIZE)
    assert h.find("map").view3d is True


def test_the_overview_and_the_wire(tmp_path, monkeypatch):
    """The overview's node has no `view3d` (it stays flat) and comes back with it; flat, no floor or solids are sent."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    assert n["view3d"] is True and "floor" in n and "solids" in n
    s.handle({"type": "key", "key": "m"})
    s.handle({"type": "key", "key": "z"})
    assert s.presenter.maps["map"].overview and "view3d" not in map_node(s)
    s.handle({"type": "key", "key": "z"})
    assert map_node(s)["view3d"] is True
    s.handle({"type": "key", "key": "escape"})
    s.handle({"type": "key", "key": "3"})
    assert not {"view3d", "floor", "solids"} & set(map_node(s))


# =========================================================================== the tactical transition


def test_the_hosts_place(tmp_path, monkeypatch):
    """Scenario "The host's place": the arena in 3D in a pane larger than the map (padded), rulers on: `tactical` is
    the padding plus the rulers; in the tactical view of the same window that place is the window's first cell."""
    s = web_fight(tmp_path, monkeypatch)
    fp, m = s.presenter, s.presenter.maps["map"]
    if not fp.rulers:
        s.handle({"type": "key", "key": "R"})
    n = map_node(s)
    assert m.pad != (0, 0) and m.ruler != (0, 0)  # padded, with rulers
    assert n["tactical"] == [m.pad[0] + m.ruler[0], m.pad[1] + m.ruler[1]]
    window = m.window.strict()
    assert n["flat"] == [*node_cell(s, (window.x0, window.y0)), window.cols, window.rows]
    s.handle({"type": "key", "key": "3"})  # the tactical view of the same window
    flat = map_node(s)
    assert m.window == window and "view3d" not in flat
    assert flat["offset"] == list(m.pad)
    assert m.cell_at(*n["tactical"]) == (m.window.x0, m.window.y0)
    assert m.cell_at(n["tactical"][0] - 1, n["tactical"][1]) is None  # the ruler before it


def test_the_view_key_on_the_node(tmp_path, monkeypatch):
    """`view_key` is the view switch's key (`3`) on the map node in both views, and not on the overview's."""
    s = web_fight(tmp_path, monkeypatch)
    assert map_node(s)["view_key"] == "3"
    s.handle({"type": "key", "key": "3"})
    assert "view3d" not in map_node(s) and map_node(s)["view_key"] == "3"
    s.handle({"type": "key", "key": "m"})
    s.handle({"type": "key", "key": "z"})
    assert s.presenter.maps["map"].overview and "view_key" not in map_node(s)


# =========================================================================== the floor


def test_the_floor_under_a_fighter(tmp_path, monkeypatch):
    """Scenario "The floor under a fighter": Aida on a bare floor cell of the arena: her label in `cells`, the floor
    tile's glyph in `floor`."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    fp = s.presenter
    x, y = node_cell(s, AIDA)
    assert n["cells"][y][x][0] == MD.label_of("Aida Grassi", [c["name"] for c in fp.chars])
    fx, fy = floor_cell(s, AIDA)
    floor = n["floor"][fy][fx]
    assert floor[0] == floor_glyph(fp.grid, AIDA, fp.tileset)
    assert floor[3] & SP.FLOOR and not floor[3] & (SP.LABEL | SP.SOLID)


def test_a_wall_in_the_floor():
    """Scenario "A wall's top": the bar drawn bare with the dark tileset: every `#` wall cell is drawn as the map
    draws it (its top shows it), not as the floor."""
    grid = R.load_map(BAR)
    floor = SP.cells(MD.map_text(grid, [], tileset="dark", bare=True), width=2)
    drawn = SP.cells(MD.map_text(grid, [], tileset="dark", floor_flag=True), width=2)
    walls = [(x, y) for (x, y), e in grid["cells"].items() if e["name"] == "the wall"]
    assert walls
    for x, y in walls:
        assert floor[y][x][:3] == drawn[y][x][:3], (x, y)
        assert floor[y][x][0] != floor_glyph(grid, (x, y), "dark"), (x, y)


def test_a_cursor_move_patches_the_floor(tmp_path, monkeypatch):
    """Scenario "A cursor move patches the floor": the cursor one cell on the focused map: a `floor` op with the two
    cells whose look changed, as the `cells` op has."""
    s = web_fight(tmp_path, monkeypatch)
    s.handle({"type": "key", "key": "m"})
    m = s.presenter.maps["map"]
    before = m.cursor
    patch = s.handle({"type": "key", "key": "right"})
    assert m.cursor != before
    ops = {op["op"]: op for op in ops_of(patch, "map")}
    assert len(ops["floor"]["cells"]) == 2  # noqa: PLR2004  the cell it left and the one it entered
    assert len(ops["cells"]["cells"]) == 2  # noqa: PLR2004
    left, entered = (floor_cell(s, before), floor_cell(s, m.cursor))
    assert {(c[0], c[1]) for c in ops["floor"]["cells"]} == {left, entered}


# =========================================================================== standing cells


def test_a_wall_by_the_rules():
    """Scenario "A wall by the rules": the arena's wall (a tile with no `height`, its entry blocking and opaque) is
    [1.15, 0, "stone", fg, bg] with its tile's colours; its floor is flat (0)."""
    grid = R.load_map(ARENA)
    ts = load_tileset("dark")
    out = LY.solid_field(grid, "dark", None, (0, 0))
    name, tile = MD.tile_of(grid, (0, 0), ts)
    assert "height" not in tile
    k = out["cells"][0][0]
    assert list(out["shapes"][k - 1]) == [1.15, 0.0, "stone", tile["fg"], tile["bg"]], name
    assert out["cells"][1][1] == 0 and out["at"] == (0, 0)
    assert out["cells"][9][4] == 0  # the door: not blocking


def test_a_flat_tile_that_blocks():
    """Scenario "A flat tile that blocks": a blocking cell whose tile has `"height": 0` is 0 in `solids.cells`; a
    height of its own wins over the rules."""
    grid = R.load_map(ARENA)
    ts = json.loads(json.dumps({k: v for k, v in load_tileset("dark").items() if k != "_memo"}))
    wall = MD.tile_of(grid, (0, 0), ts)[0]
    ts["tiles"][wall]["height"] = 0
    ts["_memo"] = {}
    assert LY.solid_field(grid, ts, None, (0, 0))["cells"][0][0] == 0
    ts = json.loads(json.dumps({k: v for k, v in ts.items() if k != "_memo"}))  # another tileset: read again
    ts["tiles"][wall].update(height=2, inset=0.1, face="brick")
    ts["_memo"] = {}
    out = LY.solid_field(grid, ts, None, (0, 0))
    assert list(out["shapes"][out["cells"][0][0] - 1])[:3] == [2.0, 0.1, "brick"]


def test_the_window_and_its_shift(tmp_path, monkeypatch):
    """`solids` covers the drawn window (its first cell `at` in the node's cells), as `floor` does."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    m = s.presenter.maps["map"]
    assert n["solids"]["at"] == list(node_cell(s, (m.drawn.x0, m.drawn.y0)))
    assert len(n["solids"]["cells"]) == len(n["floor"]) == m.drawn.rows
    assert len(n["solids"]["cells"][0]) == len(n["floor"][0]) == m.drawn.cols


WALLS = {"#": {"name": "the wall", "blocks": True, "opaque": True}}
WIDE = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]


def wide_fight(tmp_path, monkeypatch, *, on: bool = True) -> H.Session:
    """web_fight() on a room 120 cells wide, wider than the pane."""
    path = tmp_path / "wide.json"
    path.write_text(json.dumps({"name": "Wide", "rows": WIDE, "legend": WALLS}), encoding="utf-8")
    return web_fight(
        tmp_path, monkeypatch, "--place", "Aida Grassi=3,3", "--place", "Zoie Ross=6,5", on=on, map_path=str(path)
    )


def test_the_whole_level_and_the_camera(tmp_path, monkeypatch):
    """Scenario "The camera after a pan" (the host's side): a map wider than its pane in 3D: the text, `floor` and
    `solids` cover the whole level, `cam` is the window in the node's cells, and a pan moves `cam` alone."""
    s = wide_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    n = map_node(s)
    assert m.window.cols < 120  # noqa: PLR2004  the map is wider than its pane
    assert len(n["floor"][0]) == len(n["solids"]["cells"][0]) == 120  # noqa: PLR2004
    assert len(n["cells"]) >= 12 and len(n["cells"][0]) >= 120  # noqa: PLR2004  the whole level, no rulers
    assert n["cam"] == [*node_cell(s, (m.window.x0, m.window.y0)), m.window.cols, m.window.rows]
    s.handle({"type": "key", "key": "m"})
    patch = s.handle({"type": "key", "key": "shift+right"})
    assert m.window.x0 > 0
    sets = [op["f"] for op in ops_of(patch, "map") if op["op"] == "set"]
    assert any(f.get("cam") == [*node_cell(s, (m.window.x0, m.window.y0)), m.window.cols, m.window.rows] for f in sets)
    assert not any(op["op"] == "floor" for op in ops_of(patch, "map"))  # the scene stays: the camera moves


def test_the_camera_past_the_edges(tmp_path, monkeypatch):
    """Scenario "Past the map's edge": in 3D the window centres on a fighter by the border and pans until its middle
    cell is the map's last; `flat` stays inside the map, and so does the tactical view's window."""
    s = wide_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    m.zoom = 3.0
    s.presenter.board.zoomed()
    m.window.centre_on((3, 3))
    assert m.window.centre() == (3, 3) and m.window.x0 < 0
    m.pan(-50, -50)
    assert m.window.centre() == (0, 0)
    n = map_node(s)
    assert n["cam"][:2] == list(node_cell(s, (m.window.x0, m.window.y0)))
    assert n["flat"][:2] == list(node_cell(s, (0, 0)))
    s.handle({"type": "key", "key": "3"})
    assert (m.window.x0, m.window.y0) == (0, 0) and not m.window.loose


def test_every_zoom_step_moves_the_camera(tmp_path, monkeypatch):
    """Scenario "Every zoom step": on a map smaller than its pane a fight opens with the map fitted; then each step
    out and in gives `cam` another size, bigger out and smaller in, and a view the player panned stays where it is."""
    s = web_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    assert m.fitted and m.window.cols >= m.grid["w"]
    while m.zoom_step(-1):
        pass
    s.presenter.board.zoomed()
    m.pan(3, 2)
    sizes, centre = [], m.window.centre()
    while True:
        sizes.append(tuple(map_node(s)["cam"][2:]))
        if not m.zoom_step(1):
            break
        s.presenter.board.zoomed()
        assert m.window.centre() == centre
    assert len(sizes) == len(ZOOMS)
    assert all(a > b for one, two in itertools.pairwise(sizes) for a, b in zip(one, two, strict=True))


def test_a_click_through_the_whole_level(tmp_path, monkeypatch):
    """In 3D a place on the text is a cell of the whole level drawn (MapState.drawn), whatever the window shows."""
    s = wide_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    far = (100, 4)
    assert far[0] >= m.window.x0 + m.window.cols  # off the window: still in the scene
    x, y = node_cell(s, far)
    assert m.cell_at(2 * x, y) == far


def test_the_flat_map_where_3d_cant_draw(tmp_path, monkeypatch):
    """Scenario "No GPU" (the host's side): the client's `no3d`: the window drawn again (no floor, no camera), the
    flat map as it always was; `view3d` stays as the player set it."""
    s = wide_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    s.handle({"type": "map", "id": "map", "action": "no3d"})
    n = map_node(s)
    assert m.scene is None and m.drawn is m.window
    assert not {"floor", "solids", "cam"} & set(n)
    assert s.presenter.view3d


def test_callouts_float_not_on_the_floor(tmp_path, monkeypatch):
    """A callout held over the map is in `cells` (the client floats it as a tag) and not in `floor`: shown once."""
    s = web_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    m.held = (("target", AIDA, "miss", "bold #ffffff on #aa0000"),)
    s.presenter.board.refresh_map()
    n = map_node(s)
    text = lambda rows: "".join(c[0] for row in rows for c in row)  # noqa: E731
    assert "miss" in text(n["cells"])
    assert "miss" not in text(n["floor"])


def test_a_click_on_a_cell_reaches_the_host():
    """Scenario "A click on a cell" (the host's side): offset (4, 1), the window's corner (10, 0): the place the
    client sends for the cell (12, 2), column 8, row 3, is the cell (12, 2) for MapState.cell_at()."""
    grid = R.load_map(BAR)
    state = MapState()
    state.grid = grid
    state.window = MD.Viewport(10, 0, 10, 10, w=grid["w"], h=grid["h"])
    state.pad = (4, 1)
    assert state.cell_at(8, 3) == (12, 2)


# =========================================================================== the editor


def test_a_taller_counter(data, monkeypatch):
    """Scenario "A taller counter": dark's bar_counter given the height 0.6 in the tileset form: `tiles.bar_counter.
    height` is 0.6, and after a save the bar's counter stands 0.6 tall in the 3D view's shapes."""
    h = editor(data)
    doc = open_tileset(h, tile="bar_counter")
    assert all(h.find(cid) is not None for cid in ("tile-height", "tile-inset", "tile-face"))
    h.set_field("tile-height", "0.6")
    assert doc.data["tiles"]["bar_counter"]["height"] == 0.6  # noqa: PLR2004
    h.presenter.focused = "ts-tiles"
    h.press("ctrl+s")
    saved = json.loads(doc.source.path.read_text(encoding="utf-8"))
    assert saved["tiles"]["bar_counter"]["height"] == 0.6  # noqa: PLR2004
    grid = R.load_map(data / "maps" / "bar.json")
    out = LY.solid_field(grid, saved | {"_memo": {}}, None, (0, 0))
    counter = next((x, y) for (x, y), e in grid["cells"].items() if e["name"] == "the bar")
    assert out["shapes"][out["cells"][counter[1]][counter[0]] - 1][0] == 0.6  # noqa: PLR2004


# =========================================================================== map-3d-cards: the actor's cell
def test_the_actors_cell_in_3d(tmp_path, monkeypatch):
    """map-3d-cards, "The actor's marker in 3D": with `view3d` on, the acting fighter's cell in the map node's
    `cells` carries ACTOR (the client marks that card) and no other cell does."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    assert n["view3d"] is True
    flagged = [(x, y) for y, row in enumerate(n["cells"]) for x, c in enumerate(row) if c[3] & SP.ACTOR]
    fp = s.presenter
    assert fp.actor["name"] in {"Aida Grassi", "Zoie Ross"}
    expected = node_cell(s, tuple(R.position(fp.actor)))
    assert flagged == [expected]
    x, y = flagged[0]
    assert n["cells"][y][x][0] == MD.label_of(fp.actor["name"], [c["name"] for c in fp.chars])


# =========================================================================== stained sides (map-3d-wall-stains)


def test_a_scuff_on_the_wire():
    """Scenario "On the wire": a `scuff` at 6,2 with dir [1, 0] in the state: its ground entry has kind scuff, dx 1,
    dy 0, and ends with {} (no gore field)."""
    grid = R.load_map(ARENA)
    scuff = {"at": (6, 2), "kind": "scuff", "seed": 7, "round": 2, "dir": (1, 0)}
    out = LY.ground_layers(grid, [], [scuff], None, fog=None, tileset="dark")
    (entry,) = out["ground"]
    assert entry[2] == "scuff" and (entry[4], entry[5]) == (1, 0) and entry[-1] == {}
    assert (entry[0], entry[1]) == (6, 2) and entry[8] == 2  # noqa: PLR2004  its round
