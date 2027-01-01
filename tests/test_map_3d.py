"""The 3D view of the fight map (web-map-3d), its remembered flag (settings) and the tile shapes in the editor (editor):
what the server sends and the fight screen's key, on the host's Session and the presenter harness.

Every test that writes the data root's `settings.json` points `paths.DATA` at its own `tmp_path` once the fight's
names are found (the fixture data stays as it is). The client's side (the quads, the cards, the picking) is tested in
`web/client/test/map3d.test.ts`; the browser's in `tests/test_web_map_3d.py`.
"""

from __future__ import annotations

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
from fights.web import host as H
from fights.web import spans as SP
from present import Harness
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter_maps import editor, open_tileset
from test_web_mapview import bottle_sheet
from web_tree import node, ops_of, page_key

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
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "settings.json").write_text(json.dumps({"map_3d": on}), encoding="utf-8")
    s = H.Session(FightProgram(setup), SIZE)
    s.set_layers(on=True)
    s.view_message()
    return s


def map_node(s: H.Session) -> dict:
    """The fight map's node in a whole view."""
    return node(s.resend(), "map")


def node_cell(s: H.Session, cell: tuple[int, int]) -> tuple[int, int]:
    """Map cell `cell` in the map node's own cells (the whole level shown)."""
    shown = s.presenter.maps["map"].shown
    return cell[0] - shown.x0, cell[1] - shown.y0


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


def test_both_views_on_the_node(tmp_path, monkeypatch):
    """The map node holds what both views draw, the 3D view on or not: the browser switches with nothing to ask for."""
    for on in (True, False):
        s = web_fight(tmp_path / str(on), monkeypatch, on=on)
        n = map_node(s)
        assert {"floor", "solids", "calls", "cells"} <= set(n) and not {"view3d", "view_key"} & set(n)
        assert s.resend()["settings"]["map_3d"] is on
        monkeypatch.undo()


def test_not_without_layers(tmp_path, monkeypatch):
    """A client that doesn't draw the layers has no 3D view: no floor and no standing cells."""
    s = web_fight(tmp_path, monkeypatch)
    s.set_layers(on=False)
    assert not {"floor", "solids"} & set(map_node(s))


# =========================================================================== the floor


def test_the_floor_under_a_fighter(tmp_path, monkeypatch):
    """Scenario "The floor under a fighter": Aida on a bare floor cell of the arena: her label in `cells`, the floor
    tile's glyph in `floor`."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    fp = s.presenter
    x, y = node_cell(s, AIDA)
    assert n["cells"][y][x][0] == MD.label_of("Aida Grassi", [c["name"] for c in fp.chars])
    fx, fy = node_cell(s, AIDA)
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


def test_a_cursor_move_patches_nothing(tmp_path, monkeypatch):
    """The cursor told one cell further on the focused map: no op of the 3D view's floor nor of the cells (the client
    draws the cursor on both itself)."""
    s = web_fight(tmp_path, monkeypatch)
    page_key(s, "m")
    m = s.presenter.maps["map"]
    to = Harness.next_shaded(m, 1, 0)
    patch = s.handle({"type": "map", "id": "map", "action": "cursor", "x": to[0], "y": to[1]})
    assert m.cursor == to
    assert not {op["op"] for op in ops_of(patch, "map")} & {"floor", "cells"}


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


def test_the_whole_levels_shapes(tmp_path, monkeypatch):
    """`solids` and `floor` cover the level shown, as the node's cells do (its first cell theirs)."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
    assert n["solids"]["at"] == [0, 0]
    assert len(n["solids"]["cells"]) == len(n["floor"]) == len(n["cells"]) == 10  # noqa: PLR2004  the arena's rows
    assert len(n["solids"]["cells"][0]) == len(n["floor"][0]) == len(n["cells"][0]) == 10  # noqa: PLR2004  its columns


WALLS = {"#": {"name": "the wall", "blocks": True, "opaque": True}}
WIDE = ["#" * 120] + ["#" + "." * 118 + "#"] * 10 + ["#" * 120]


def wide_fight(tmp_path, monkeypatch, *, on: bool = True) -> H.Session:
    """web_fight() on a room 120 cells wide, wider than the pane."""
    path = tmp_path / "wide.json"
    path.write_text(json.dumps({"name": "Wide", "rows": WIDE, "legend": WALLS}), encoding="utf-8")
    return web_fight(
        tmp_path, monkeypatch, "--place", "Aida Grassi=3,3", "--place", "Zoie Ross=6,5", on=on, map_path=str(path)
    )


def test_the_whole_level(tmp_path, monkeypatch):
    """Scenario "The camera after a pan" (the host's side): a map wider than its pane in 3D: the text, `floor` and
    `solids` cover the whole level, and nothing of the camera is the host's: a pan's key goes back to the client."""
    s = wide_fight(tmp_path, monkeypatch)
    n = map_node(s)
    assert len(n["cells"][0]) == len(n["floor"][0]) == len(n["solids"]["cells"][0]) == 120  # noqa: PLR2004  the wide room's columns
    assert not {"cam", "flat", "tactical", "zoom"} & set(n)
    page_key(s, "m")
    patch = s.handle({"type": "key", "key": "ctrl+right"})  # pressed before the page knew of the focus
    assert not ops_of(patch, "map")
    assert s.take_plays() == [{"type": "map_key", "id": "map", "key": "ctrl+right"}]


def test_a_click_on_any_cell_of_the_level(tmp_path, monkeypatch):
    """Scenarios "A click on a cell" and "A click off the window" (the host's side): the cell sent is the presenter's,
    wherever the client's window is."""
    s = wide_fight(tmp_path, monkeypatch)
    clicked = []
    s.presenter.board.fight.maps["map"].emit = clicked.append
    for action in ("down", "up"):
        s.handle({"type": "map", "id": "map", "action": action, "x": 100, "y": 4})
    assert [e.cell for e in clicked if hasattr(e, "cell")] == [(100, 4)]


def test_callouts_float_not_on_the_floor(tmp_path, monkeypatch):
    """A callout held over the map is in the node's `calls`, and in neither the cells nor the floor."""
    s = web_fight(tmp_path, monkeypatch)
    m = s.presenter.maps["map"]
    text = lambda rows: "".join(c[0] for row in rows for c in row)  # noqa: E731
    m.held = (("target", AIDA, "miss", "bold #ffffff on #aa0000"),)
    s.presenter.board.refresh_map()
    n = map_node(s)
    assert "miss" not in text(n["floor"]) and "miss" not in text(n["cells"])
    assert n["calls"] == [[*node_cell(s, AIDA), "miss", "#ffffff", MD.CALLOUT_BG]]  # on Aida's own cell


# =========================================================================== the editor


def test_a_taller_counter(data, monkeypatch):
    """Scenario "A taller counter": dark's bar_counter given the height 0.6 in the tileset form: `tiles.bar_counter.
    height` is 0.6, and after a save the bar's counter stands 0.6 tall in the 3D view's shapes."""
    h = editor(data)
    doc = open_tileset(h, tile="bar_counter")
    assert all(h.find(cid) is not None for cid in ("tile-height", "tile-inset", "tile-face"))
    h.set_field("tile-height", "0.6")
    assert doc.data["tiles"]["bar_counter"]["height"] == 0.6  # noqa: PLR2004  the height typed
    h.presenter.focused = "ts-tiles"
    h.press("ctrl+s")
    saved = json.loads(doc.source.path.read_text(encoding="utf-8"))
    assert saved["tiles"]["bar_counter"]["height"] == 0.6  # noqa: PLR2004  the height typed
    grid = R.load_map(data / "maps" / "bar.json")
    out = LY.solid_field(grid, saved | {"_memo": {}}, None, (0, 0))
    counter = next((x, y) for (x, y), e in grid["cells"].items() if e["name"] == "the bar")
    assert out["shapes"][out["cells"][counter[1]][counter[0]] - 1][0] == 0.6  # noqa: PLR2004  the height typed


# =========================================================================== map-3d-cards: the actor's cell
def test_the_actors_cell_in_3d(tmp_path, monkeypatch):
    """map-3d-cards, "The actor's marker in 3D": the acting fighter's cell in the map node's
    `cells` carries ACTOR (the client marks that card) and no other cell does."""
    s = web_fight(tmp_path, monkeypatch)
    n = map_node(s)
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


# =========================================================================== the levels (map-3d-levels)

LOFT = str(R.MAPS_PATH / "two_level_loft.json")
GAP = [[x, y] for y in (1, 2, 3) for x in (4, 5, 6, 7)]  # the mezzanine's open air


def loft_fight(
    tmp_path,
    aida: str,
    zoie: str,
    *,
    sheet: str = "Aida Grassi",
    other: str = "Zoie Ross",
    map_path: str = LOFT,
    motion: bool = False,
):
    """A web fight of Aida (first to act) and Zoie (`other`: her sheet) at `x,y,level` on the two-level loft, for a
    layers client.
    """
    p = F.parser()
    args = p.parse_args(
        [
            sheet,
            other,
            "--map",
            map_path,
            "--place",
            f"Aida Grassi={aida}",
            "--place",
            f"Zoie Ross={zoie}",
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "5",
            "--callouts",
            "off",
            *(() if motion else ("--motion", "off")),
        ]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=True)
    s.view_message()
    return s


def test_the_holes_on_the_wire(tmp_path):
    """Scenario "The holes on the wire": the loft's levels: the mezzanine's `solids.open` is its gap and its `up` empty,
    the bar floor's `open` empty and its `up` the stairs; on a map with one level both are empty."""
    s = loft_fight(tmp_path, "3,3", "6,4")
    s.rest()  # the level the first view leaves out
    bar, mezzanine = map_node(s)["c"]
    assert (bar["solids"]["open"], bar["solids"]["up"]) == ([], [[1, 4]])
    assert (mezzanine["solids"]["open"], mezzanine["solids"]["up"]) == (GAP, [])
    assert all(mezzanine["solids"]["cells"][y][x] == 0 for x, y in GAP)  # nothing stands on open air
    flat = LY.solid_field(R.load_map(ARENA), "dark", None, (0, 0))
    assert flat["open"] == flat["up"] == ()


def test_a_bottle_thrown_down(tmp_path):
    """Scenario "A bottle thrown down" (the wire): Aida on the mezzanine throws a bottle at Zoie on the bar floor: every
    level has the flight, and the mezzanine's, which it leaves, ends on Zoie's cell with `to_level` 0."""
    s = loft_fight(tmp_path, "3,2,1", "6,2", sheet=bottle_sheet(tmp_path).split("@", 1)[1], motion=True)
    s.rest()
    fp = s.presenter
    fp.action_id, fp.target_id = "throw_object", R.fid(next(c for c in fp.chars if c["name"] == "Zoie Ross"))
    fp.actions.rebuild_actions()
    fp.board.refresh_map()
    s.resend()
    page_key(s, "x")
    shots = [e for p in s.take_plays() for e in p.get("effects", []) if e["kind"] == "shot"]
    down = [e for e in shots if "to_level" in e]
    assert len(shots) == 2 and len(down) == 1  # noqa: PLR2004  one a level
    assert (down[0]["from"], down[0]["to"], down[0]["to_level"]) == ([3, 2], [6, 2], 0)
    other = next(e for e in shots if e is not down[0])
    assert other["from"][1] >= R.load_map(LOFT)["h"]  # off the bar floor's own rows: not drawn from there


def test_a_shot_on_its_own_level():
    """A flight with both ends on one level has no `to_level`, whichever level the node draws."""
    grid = R.load_map(LOFT)
    anim = [MD.Frame(0.2, shot=((2, 9), (8, 9), "• ", "bold #ffe08a"))]
    (own,) = LY.shot_effects(anim, (0, -7), grid)
    assert (own["from"], own["to"]) == ([2, 2], [8, 2]) and "to_level" not in own
    (other,) = LY.shot_effects(anim, (0, 0), grid)
    assert "to_level" not in other
