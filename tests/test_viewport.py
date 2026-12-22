"""The map's window and its helpers: Viewport, the windowed drawing, the off-screen counts, the
overview, the status order of a big fight and deploy zones (parsing, checks, auto-placement)."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from fight_harness import fight_app

from fights.engine import playout as PLAYOUT
from fights.engine import tilesets as TILESETS
from fights.present.fight import roster as PF_ROSTER
from fights.present.fight import setup as PF_SETUP
from fights.present.map import draw as PM_DRAW
from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.fight.roster import roster_text
from fights.present.map.draw import palette_of
from conftest import spring_trap
from conftest import stub as sheet
from syrupy.extensions.json import JSONSnapshotExtension

ROOT = paths.ROOT
WAREHOUSE = str(paths.DATA / "maps" / "warehouse.json")


def at(c: dict, x: int, y: int) -> dict:
    R.st(c)["position"] = [x, y]
    return c


def fighters(n: int, side_of=lambda i: None, **kw) -> list[dict]:
    out = []
    for i in range(n):
        side = side_of(i)
        out.append(sheet(f"F{i}", **({"side": side} if side else {}), **kw))
    return out


def big_grid(w: int = 50, h: int = 50) -> dict:
    return {"w": w, "h": h}


# --------------------------------------------------------------------------- Viewport


class TestViewport:
    def test_a_map_that_fits_is_shown_whole(self):
        grid = R.default_grid()
        v = PM_DRAW.Viewport(5, 5).fit(grid, 48, 19)
        assert (v.x0, v.y0, v.cols, v.rows) == (0, 0, 10, 10) and v.is_whole
        assert v.cells() == [(x, y) for y in range(10) for x in range(10)]
        assert PM_DRAW.Viewport.whole(grid) == v

    def test_clamped_to_the_map(self):
        v = PM_DRAW.Viewport(0, 0).fit(big_grid(), 48, 19)
        assert (v.cols, v.rows) == (48, 19)
        v.centre_on((49, 49))
        assert (v.x0, v.y0) == (2, 31)  # the window stays inside: right and bottom edges
        v.centre_on((0, 0))
        assert (v.x0, v.y0) == (0, 0)
        v.centre_on((25, 25))
        assert (v.x0, v.y0) == (1, 16) and v.centre() == (25, 25)

    def test_pan_stops_at_the_edges(self):
        v = PM_DRAW.Viewport(0, 0).fit(big_grid(), 20, 10)
        assert not v.pan(-4, 0) and (v.x0, v.y0) == (0, 0)
        assert v.pan(4, 4) and (v.x0, v.y0) == (4, 4)
        v.pan(100, 100)
        assert (v.x0, v.y0) == (30, 40)
        assert not v.pan(4, 0)  # at the right edge: panning right does nothing

    def test_reveal_keeps_a_margin(self):
        v = PM_DRAW.Viewport(0, 0).fit(big_grid(), 20, 10)
        assert not v.reveal((17, 5))  # 2 cells from the right edge: no scroll
        assert v.reveal((18, 5))  # 1 cell from it: the window scrolls one cell
        assert v.x0 == 1 and v.from_cell((18, 5)) == (17, 5)  # 2 cells between the cursor and the edge again
        v.reveal((40, 30))
        assert v.contains((40, 30)) and v.from_cell((40, 30)) == (17, 7)
        v.reveal((0, 0))
        assert (v.x0, v.y0) == (0, 0)  # the map's edge: less than the margin is fine

    def test_cell_mapping(self):
        v = PM_DRAW.Viewport(20, 10, 10, 10, w=50, h=50)
        assert v.to_cell(1, 5) == (21, 15) and v.from_cell((21, 15)) == (1, 5)
        assert v.contains((29, 19)) and not v.contains((30, 19)) and not v.contains((19, 10))

    def test_fit_keeps_the_corner(self):
        v = PM_DRAW.Viewport(0, 0).fit(big_grid(), 20, 10)
        v.pan(10, 10)
        v.fit(big_grid(), 30, 20)
        assert (v.x0, v.y0, v.cols, v.rows) == (10, 10, 30, 20)

    def test_a_loose_window_leaves_the_map(self):
        v = PM_DRAW.Viewport(0, 0).fit(big_grid(), 20, 10).loosen(on=True)
        assert v.centre_on((0, 49)).centre() == (0, 49)
        v.pan(-9, 9)
        assert v.centre() == (0, 49)  # its middle cell stays on the map
        flat = v.strict()
        assert (flat.x0, flat.y0, flat.cols, flat.rows) == (0, 40, 20, 10)
        assert not v.reveal((1, 49))  # shown already, at the map's edge: it stays
        v.fit(big_grid(), 80, 60)
        assert (v.cols, v.rows) == (80, 60) and v.centre() == (0, 49)  # not cut to the map, its middle kept
        assert v.centre_on((3, 3)).centre() == (25, 25)  # room for the whole map: the map centred
        assert v.loosen(on=False) == PM_DRAW.Viewport.whole(big_grid())


# --------------------------------------------------------------------------- drawing


def scene():
    a, b, c, d = sheet("Marco", side="bar"), sheet("Dario", side="street"), sheet("Wolf"), sheet("Wolf 2")
    R.st(d)["hp"] = 0
    return [at(a, 2, 3), at(b, 5, 3), at(c, 7, 7), at(d, 1, 8)]


def draw_arena(window=None, tileset=None):
    """The frozen arena scene (its snapshot is in tests/__snapshots__/), drawn now (with `tileset`: None is ascii)."""
    grid = R.default_grid()
    chars = scene()
    colors: dict = {}
    objs = [{"name": "bottle", "tags": [], "at": [6, 2]}]
    t = PM_DRAW.map_text(
        grid,
        chars,
        sides=None,
        colors=colors,
        actor=chars[0],
        auto={"Dario"},
        shade={(3, 3), (3, 4), (2, 4)},
        cursor=(3, 4),
        dest=(3, 3),
        away=(4, 4),
        objects=objs,
        window=window,
        tileset=tileset,
    )
    t.append("\n")
    t.append_text(PM_DRAW.legend_text(grid, chars, None, colors, max(2 * grid["w"], 24), objects=objs, tileset=tileset))
    return {"plain": t.plain, "spans": [[s.start, s.end, str(s.style)] for s in t.spans]}


def test_the_arena_is_drawn_as_before_windows(snapshot):
    """A map that fits looks exactly as it did before windows (frozen before the change), with or without one."""
    assert draw_arena() == snapshot.use_extension(JSONSnapshotExtension)
    assert draw_arena(PM_DRAW.Viewport(3, 3).fit(R.default_grid(), 48, 19)) == draw_arena()


def test_the_ascii_tileset_is_the_drawing_before_tiles():
    """The ascii tileset, named or by default, reproduces the frozen drawing exactly (the default is the snapshot)."""
    frozen = draw_arena()
    assert draw_arena(tileset="ascii") == frozen
    assert draw_arena(tileset=TILESETS.load_tileset("ascii")) == frozen
    assert draw_arena(PM_DRAW.Viewport(3, 3).fit(R.default_grid(), 48, 19), tileset="ascii") == frozen


def test_only_the_window_is_drawn():
    grid = R.load_map(WAREHOUSE)
    win = PM_DRAW.Viewport(0, 0).fit(grid, 48, 19)
    win.centre_on((25, 25))
    chars = [at(sheet("Inside"), 25, 25), at(sheet("Outside"), 2, 2)]
    text = PM_DRAW.map_text(grid, chars, window=win)
    rows = text.plain.split("\n")
    assert len(rows) == 19 and {len(r) for r in rows} == {96}
    col, row = win.from_cell((25, 25))
    assert rows[row][2 * col : 2 * col + 2] == "In"
    assert "Ou" not in text.plain
    legend = PM_DRAW.legend_text(grid, chars, None, {}, 2 * win.cols)
    assert max(len(line) for line in legend.plain.split("\n")) <= 96


# --------------------------------------------------------------------------- tiles

BAR = paths.DATA / "maps" / "bar.json"
PLATE = (20, 1)  # the bar's hidden pressure plate


def cell_of(text, grid, x, y, x0=0, y0=0):
    """(the 2 characters, the style) drawn at x,y (a drawing of the whole map, or of a window from x0,y0)."""
    width = 2 * grid["w"] + 1 if not x0 and not y0 else None
    lines = text.plain.split("\n")
    width = len(lines[0]) + 1
    i = (y - y0) * width + 2 * (x - x0)
    styles = [str(sp.style) for sp in text.spans if sp.start <= i < sp.end]
    return text.plain[i : i + 2], " ".join(styles)


class TestTiles:
    def test_tags_pick_the_tiles(self):
        grid = R.default_grid()  # the arena's legend names no tile
        assert PM_DRAW.tile_of(grid, (0, 0), "dark")[0] == "stone_wall"
        assert PM_DRAW.tile_of(grid, (4, 9), "dark")[0] == "door"
        assert PM_DRAW.tile_of(grid, (3, 3), "dark")[0] == "floor"
        assert PM_DRAW.tile_of(grid, (0, 0), "ascii")[0] == "block" and PM_DRAW.tile_of(grid, (4, 9), "ascii")[0] == "feature"
        text = PM_DRAW.map_text(grid, [], tileset="dark")
        assert cell_of(text, grid, 4, 9)[0] == "▯ "

    def test_a_named_tile_wins(self, tmp_path):
        data = json.loads((paths.DATA / "maps" / "arena.json").read_text(encoding="utf-8"))
        data["legend"]["D"]["tile"] = "crate"
        data["legend"]["#"]["tile"] = "nothing_like_it"  # not in the tileset: its default
        grid = R.grid_of(data, None)
        assert PM_DRAW.tile_of(grid, (4, 9), "dark", "D")[0] == "crate"
        assert PM_DRAW.tile_of(grid, (0, 0), "dark", "#")[0] == "stone_wall"
        assert PM_DRAW.tile_of(R.load_map(WAREHOUSE), (1, 1), "dark")[0] in ("floor",)
        crates = R.load_map(WAREHOUSE)
        cell = next(c for c, e in crates["cells"].items() if e["name"] == "a stack of crates")
        assert PM_DRAW.tile_of(crates, cell, "dark")[0] == "crate"  # the warehouse names it
        assert PM_DRAW.tile_of(crates, cell, "ascii")[0] == "block"  # ascii has no crate: the default, as before

    def test_the_arena_frame_joins_up(self):
        grid = R.default_grid()
        rows = PM_DRAW.map_text(grid, [], tileset="dark").plain.split("\n")
        assert rows[0][0:2] == "╔═" and rows[0][2:4] == "══" and rows[0][18:20] == "╗ "
        assert rows[1][0:2] == "║ " and rows[1][18:20] == "║ "
        assert rows[9][0:2] == "╚═" and rows[9][18:20] == "╝ "
        assert rows[9][6:8] == "═ " and rows[9][8:10] == "▯ " and rows[9][10:12] == "══"  # round the door
        assert PM_DRAW.join_glyph((0, 0, 0, 0)) == "■ " and PM_DRAW.join_glyph((1, 1, 1, 1)) == "╬═"
        assert PM_DRAW.join_glyph((0, 1, 1, 0), "heavy") == "┏━" and PM_DRAW.join_glyph((0, 0, 0, 1), "single") == "─ "

    def test_variants_are_stable(self):
        grid = R.load_map(WAREHOUSE)
        one, two = PM_DRAW.map_text(grid, [], tileset="dark"), PM_DRAW.map_text(grid, [], tileset="dark")
        assert one == two
        floor = TILESETS.load_tileset("dark")["tiles"]["floor"]
        seen = {PM_DRAW.variant_of(floor, grid, c) for c, e in grid["cells"].items() if not e["blocks"]}
        assert seen == set(floor["variants"])  # every variant is used somewhere
        # the same in another run (another hash seed): the hash is the map's name and the cell, not hash()
        code = (
            "import json; from fights.present.map import draw as PM_DRAW; from fights.engine import resolve as R; "
            "g = R.load_map(%r); "
            "print(json.dumps(PM_DRAW.map_text(g, [], tileset='dark').plain))" % WAREHOUSE
        )
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": "12345"},
            check=True,
        ).stdout
        assert json.loads(out) == one.plain

    def test_the_checker(self):
        grid = R.default_grid()
        text = PM_DRAW.map_text(grid, [], tileset="dark")
        floor = TILESETS.load_tileset("dark")["tiles"]["floor"]
        assert cell_of(text, grid, 3, 4)[1].endswith(f"on {floor['checker']}")  # x + y odd
        assert cell_of(text, grid, 3, 3)[1].endswith(f"on {floor['bg']}")  # even: the tile's own background
        assert floor["checker"] != floor["bg"]

    def test_selection_wins_over_the_tile(self):
        grid = R.default_grid()
        text = PM_DRAW.map_text(grid, [], tileset="dark", cursor=(4, 9))
        glyph, style = cell_of(text, grid, 4, 9)
        assert glyph == "▯ " and style.endswith(PM_DRAW.CURSOR_BG) and TILESETS.load_tileset("dark")["tiles"]["door"]["fg"] in style
        text = PM_DRAW.map_text(grid, [], tileset="dark", shade={(0, 0)})
        assert cell_of(text, grid, 0, 0) == (
            "╔═",
            f"{TILESETS.load_tileset('dark')['tiles']['stone_wall']['fg']} {PM_DRAW.SHADE_BG}",
        )

    def test_a_fighter_keeps_the_composed_background(self):
        grid = R.default_grid()
        a = at(sheet("Marco", side="bar"), 3, 4)  # an odd cell: the checker
        colors: dict = {}
        text = PM_DRAW.map_text(grid, [a], colors=colors, tileset="dark")
        checker = TILESETS.load_tileset("dark")["tiles"]["floor"]["checker"]
        assert cell_of(text, grid, 3, 4) == ("Ma", f"bold {colors['bar']} on {checker}")

    def test_the_overlay_hook(self):
        grid = R.default_grid()
        tint = lambda cell: "on #400000" if cell == (2, 2) else "dim" if cell == (2, 3) else None
        text = PM_DRAW.map_text(grid, [], tileset="dark", overlay=tint, cursor=(5, 5))
        assert cell_of(text, grid, 2, 2)[1].endswith("on #400000")
        assert cell_of(text, grid, 2, 3)[1].startswith("dim")
        assert PM_DRAW.map_text(grid, [], tileset="dark", overlay=lambda c: None) == PM_DRAW.map_text(grid, [], tileset="dark")
        sel = PM_DRAW.map_text(grid, [], tileset="dark", overlay=lambda c: "on #400000", cursor=(2, 2))
        assert cell_of(sel, grid, 2, 2)[1].endswith(PM_DRAW.CURSOR_BG)  # the selection over the overlay

    def test_objects_by_their_tags(self):
        grid = R.default_grid()
        objs = [
            {"name": "kitchen knife", "tags": ["sharp", "light"], "at": [2, 2]},
            {"name": "beer bottle", "tags": ["light", "throwable", "breakable"], "at": [3, 2]},
            {"name": "sling", "tags": ["ranged"], "at": [4, 2]},
            {"name": "chair leg", "tags": ["swingable"], "at": [5, 2]},
        ]
        text = PM_DRAW.map_text(grid, [], objects=objs, tileset="dark")
        assert [cell_of(text, grid, x, 2)[0] for x in (2, 3, 4, 5)] == ["/ ", "¡ ", "} ", "∘ "]
        legend = PM_DRAW.legend_text(grid, [], None, {}, 80, objects=objs, tileset="dark").plain
        assert "/ sharp" in legend and "∘ object" in legend and "} ranged" in legend
        ascii_ = PM_DRAW.map_text(grid, [], objects=objs)
        assert {cell_of(ascii_, grid, x, 2)[0] for x in (2, 3, 4, 5)} == {PM_DRAW.OBJECT_GLYPH}
        assert PM_DRAW.legend_text(grid, [], None, {}, 80, objects=objs).plain.count("object") == 1

    def test_two_sides(self):
        grid = R.default_grid()
        red, blue = at(sheet("Rosa", side="red"), 2, 2), at(sheet("Bruno", side="blue"), 5, 5)
        colors: dict = {}
        PM_DRAW.map_text(grid, [red, blue], colors=colors, tileset="dark")
        assert [colors["red"], colors["blue"]] == list(PM_DRAW.SIDE_COLORS[:2])
        legend = PM_DRAW.legend_text(grid, [red, blue], None, colors, 80, tileset="dark")
        assert "Ro red" in legend.plain and "Br blue" in legend.plain
        assert any(
            legend.plain[sp.start : sp.end] == "Ro" and str(sp.style) == f"bold {colors['red']}" for sp in legend.spans
        )
        light: dict = {}
        PM_DRAW.map_text(grid, [red, blue], colors=light, tileset="light")
        assert [light["red"], light["blue"]] == TILESETS.load_tileset("light")["sides"][:2]  # the tileset's palette

    def test_the_legend_samples_tiles(self):
        grid = R.default_grid()
        legend = PM_DRAW.legend_text(grid, [], None, {}, 80, tileset="dark")
        assert legend.plain.startswith("══ the wall  ▯  the door")
        assert legend.plain == "══ the wall  ▯  the door"
        bar = PM_DRAW.legend_text(R.load_map(str(BAR)), [], None, {}, 200, tileset="dark").plain
        assert "━━ the bar (climb 3, high cover)" in bar and "π  the chairs (slow 2)" in bar  # terrain marks kept
        assert "░░ a window" in bar  # not joined: the wall stops round it, as round a door

    def test_an_unrevealed_plate_draws_exactly_as_floor(self, tmp_path, fight):
        data = json.loads(BAR.read_text(encoding="utf-8"))
        data["rows"] = [r.replace("p", ".") for r in data["rows"]]
        del data["legend"]["p"]
        plain_path = tmp_path / "plain_bar.json"  # the same bar (same name: the same variants) with no plate
        plain_path.write_text(json.dumps(data), encoding="utf-8")
        bar, plain = R.load_map(str(BAR)), R.load_map(str(plain_path))
        chars = [at(sheet("Aida"), 21, 2)]
        for ts in ("dark", "light", "ascii"):
            assert PM_DRAW.map_text(bar, chars, tileset=ts) == PM_DRAW.map_text(plain, chars, tileset=ts), ts
            assert PM_DRAW.legend_text(bar, chars, None, {}, 90, tileset=ts) == PM_DRAW.legend_text(
                plain, chars, None, {}, 90, tileset=ts
            )
            for kw in ({}, {"cols": 12, "rows": 4}):
                assert PM_DRAW.overview_text(bar, chars, tileset=ts, **kw) == PM_DRAW.overview_text(plain, chars, tileset=ts, **kw)
        assert PM_DRAW.tile_of(bar, PLATE, "dark") == PM_DRAW.tile_of(plain, PLATE, "dark")
        drawn = PM_DRAW.map_text(bar, chars, tileset="dark")
        floor = TILESETS.load_tileset("dark")["tiles"]["floor"]
        assert cell_of(drawn, bar, *PLATE)[0] == PM_DRAW.variant_of(floor, bar, PLATE)  # the floor's variant there
        spring_trap(fight, revealed=PLATE)  # set off: its own tile
        assert cell_of(PM_DRAW.map_text(bar, chars, tileset="dark"), bar, *PLATE)[0] == "× "
        assert "a pressure plate" in PM_DRAW.legend_text(bar, chars, None, {}, 90, tileset="dark").plain


# --------------------------------------------------------------------------- off screen


class TestOffscreen:
    def test_counts_by_direction_and_side(self):
        win = PM_DRAW.Viewport(20, 20, 10, 10, w=50, h=50)
        chars = [
            at(sheet("R1", side="red"), 5, 22),
            at(sheet("R2", side="red"), 3, 27),
            at(sheet("B1", side="blue"), 40, 5),
            at(sheet("In", side="blue"), 25, 25),
            at(sheet("Solo"), 25, 45),
        ]
        dead = at(sheet("Dead", side="red"), 1, 25)
        R.st(dead)["hp"] = -50
        actor = at(sheet("Me", side="blue"), 1, 1)
        counts = PM_DRAW.offscreen(win, chars + [dead, actor], None, actor)
        assert counts == {"←": {"red": 2}, "↗": {"blue": 1}, "↓": {None: 1}}
        text = PM_DRAW.offscreen_text(counts, {"red": "#ef5350", "blue": "#4fc3f7"})
        assert text.plain == "off screen:  ← 2 ■  ↗ 1 ■  ↓ 1 ■"
        red = text.plain.index("■")
        assert any(s.start == red and "#ef5350" in str(s.style) for s in text.spans)

    def test_nothing_when_everyone_is_inside(self):
        win = PM_DRAW.Viewport.whole(R.default_grid())
        chars = scene()
        assert PM_DRAW.offscreen(win, chars) == {} and PM_DRAW.offscreen_text({}, {}).plain == ""
        assert PM_DRAW.offscreen(None, chars) == {}


# --------------------------------------------------------------------------- overview


class TestOverview:
    def test_one_cell_per_column_two_per_row(self):
        grid = R.load_map(WAREHOUSE)
        text, s = PM_DRAW.overview_text(grid, [], cols=100, rows=25)
        rows = text.plain.split("\n")
        assert s == 1 and len(rows) == 25 and {len(r) for r in rows} == {50}

    @pytest.mark.parametrize("cols, rows, scale", [(50, 25, 1), (56, 21, 2), (56, 7, 4), (13, 7, 4), (10, 10, 5)])
    def test_the_scale_when_it_does_not_fit(self, cols, rows, scale):
        grid = R.load_map(WAREHOUSE)
        assert PM_DRAW.overview_scale(grid, cols, rows) == scale
        text, s = PM_DRAW.overview_text(grid, [], cols=cols, rows=rows)
        lines = text.plain.split("\n")
        assert s == scale and len(lines) <= rows and max(map(len, lines)) <= cols

    def test_colours_by_priority(self):
        grid = R.load_map(WAREHOUSE)
        me, foe = at(sheet("Me", side="red"), 20, 20), at(sheet("Foe", side="blue"), 30, 31)
        down = at(sheet("Down", side="blue"), 21, 20)
        R.st(down)["hp"] = 0
        colors: dict = {}
        text, _ = PM_DRAW.overview_text(grid, [me, foe, down], colors=colors, actor=me, cols=50, rows=25)

        def style(col, row):
            i = row * 51 + col
            return " ".join(str(sp.style) for sp in text.spans if sp.start <= i < sp.end)

        assert style(20, 10).startswith(PM_DRAW.OV_ACTOR)  # the actor: the upper half of the character at 20,10
        assert style(30, 15).endswith(f"on {colors['blue']}")  # 30,31: the lower half of row 15
        assert colors["blue"] not in style(21, 10)  # down: dimmed
        assert style(0, 5).startswith(PM_DRAW.OV_BLOCK)  # the west wall
        assert style(24, 0) == f"{PM_DRAW.OV_FEATURE} on {PM_DRAW.OV_FLOOR}"  # the loading door over the floor
        coarse, s = PM_DRAW.overview_text(grid, [me, foe], actor=me, cols=10, rows=5)
        assert s == 5 and PM_DRAW.OV_ACTOR in str([sp.style for sp in coarse.spans])  # the actor wins its block

    def test_the_window_is_outlined_and_the_cursor_shown(self):
        grid = R.load_map(WAREHOUSE)
        win = PM_DRAW.Viewport(10, 10, 20, 10, w=50, h=50)
        text, _ = PM_DRAW.overview_text(grid, [], window=win, cursor=(40, 40), cols=50, rows=25)
        plain = text.plain.split("\n")
        assert plain[20][40] == "◆"
        styles = {str(sp.style) for sp in text.spans}
        light = PM_DRAW._mix(PM_DRAW.OV_FLOOR, "#ffffff", 0.4)
        assert any(st.startswith(light) for st in styles)  # the window's border cells
        assert PM_DRAW.overview_cell(1, 40, 20) == (40, 41) and PM_DRAW.overview_cell(2, 3, 4) == (7, 18)


class TestOverviewTiles:
    def test_braille_for_the_warehouse_in_the_pane(self):
        grid = R.load_map(WAREHOUSE)
        cols, rows = 48, 16  # the large pane's budget (2 x 24 characters, 16 lines)
        assert PM_DRAW.overview_scale(grid, cols, rows) == 2  # half blocks would need 2 cells per half block
        text, s = PM_DRAW.overview_text(grid, [], cols=cols, rows=rows, tileset="dark")
        lines = text.plain.split("\n")
        assert s.mode == "braille" and s == 1 and (s.cw, s.ch) == (2, 4)
        assert len(lines) == 13 and {len(r) for r in lines} == {25}  # 50 / 2 x 50 / 4, inside 48 x 16
        assert all(0x2800 <= ord(ch) <= 0x28FF for r in lines for ch in r)
        assert lines[0][0] != chr(0x2800)  # the corner wall: dots on
        assert PM_DRAW.overview_cell(s, 10, 5) == (21, 22)

    def test_braille_colours_and_the_cursor(self):
        grid = R.load_map(WAREHOUSE)
        me = at(sheet("Me", side="red"), 21, 21)
        win = PM_DRAW.Viewport(10, 10, 20, 10, w=50, h=50)
        text, s = PM_DRAW.overview_text(grid, [me], actor=me, window=win, cursor=(40, 40), cols=48, rows=16, tileset="dark")
        lines = text.plain.split("\n")
        assert lines[10][20] == "◆"  # 40 // 2, 40 // 4
        i = 5 * 26 + 10  # the character holding 21,21: 21 // 2, 21 // 4
        assert [str(sp.style) for sp in text.spans if sp.start <= i < sp.end][0].startswith(PM_DRAW.OV_ACTOR)
        wall = TILESETS.load_tileset("dark")["tiles"]["stone_wall"]["fg"]
        assert str(text.spans[0].style).startswith(wall)  # a blocking tile's dots: its ink (half blocks: its bg)

    def test_half_blocks_where_they_fit(self):
        grid = R.default_grid()
        text, s = PM_DRAW.overview_text(grid, [], cols=20, rows=10, tileset="dark")
        ascii_, _ = PM_DRAW.overview_text(grid, [], cols=20, rows=10)
        assert s.mode == "half" and s == 1
        assert text.plain == ascii_.plain == "\n".join(["▀" * 10] * 5)  # the same shape as before tiles
        assert PM_DRAW.overview_text(R.load_map(WAREHOUSE), [], cols=48, rows=16)[1].mode == "half"  # ascii: no braille

    def test_tile_colours(self):
        grid = R.default_grid()
        text, _ = PM_DRAW.overview_text(grid, [], cols=20, rows=10, tileset="dark")
        ts = TILESETS.load_tileset("dark")
        floor_col = ts["tiles"]["floor"]["checker"]
        door = 4 * 11 + 4  # 4,9: the lower half of row 4 (4,8 the floor above it)
        style = [str(sp.style) for sp in text.spans if sp.start <= door < sp.end][0]
        assert style == f"{floor_col} on {ts['tiles']['door']['fg']}"  # a standable feature: its foreground
        wall = [str(sp.style) for sp in text.spans if sp.start <= 0 < sp.end][0]
        assert wall == f"{ts['tiles']['stone_wall']['bg']} on {ts['tiles']['stone_wall']['bg']}"
        floor = [str(sp.style) for sp in text.spans if sp.start <= 11 + 3 < sp.end][0]  # 3,2 over 3,3
        assert floor == f"{floor_col} on {floor_col}"


# --------------------------------------------------------------------------- the dead on the map


def corpse(name: str, cell, **kw) -> dict:
    """A dead fighter who fell on `cell` (no position, `died_at` recorded, as bury() leaves them)."""
    c = sheet(name, **kw)
    R.st(c)["hp"] = -30
    R.st(c)["died_at"] = list(cell)
    return c


class TestBodies:
    def draw(self, chars, **kw):
        grid = R.default_grid()
        colors: dict = {}
        text = PM_DRAW.map_text(grid, chars, colors=colors, **kw)
        legend = PM_DRAW.legend_text(grid, chars, None, colors, 48, objects=kw.get("objects", ()))
        return text, legend, colors

    @staticmethod
    def cell(text, x, y):
        """(the 2 characters, the style) drawn at x,y of the whole arena (21 characters a row with the newline)."""
        i = y * 21 + 2 * x
        styles = [str(sp.style) for sp in text.spans if sp.start <= i < sp.end]
        return text.plain[i : i + 2], " ".join(styles)

    def test_a_body_where_it_fell(self):
        dario = corpse("Dario", (5, 3), side="street")
        lucia = at(sheet("Lucia", side="street"), 6, 3)
        R.st(lucia)["hp"] = 0  # down
        marco = at(sheet("Marco", side="bar"), 2, 3)
        text, legend, colors = self.draw([marco, dario, lucia])
        assert self.cell(text, 5, 3) == ("Da", PM_DRAW.DEAD_STYLE)
        assert PM_DRAW.DEAD_STYLE == "dim strike #9e9e9e"
        assert self.cell(text, 6, 3) == ("Lu", f"dim {colors['street']}")  # down: the side's color, not struck
        assert "strike" not in self.cell(text, 6, 3)[1]
        assert legend.plain.endswith("Xx dead")
        assert legend.plain.count("street") == 1  # the sides list leaves the dead out (Lucia keeps street in)
        dead_spans = [str(sp.style) for sp in legend.spans if legend.plain[sp.start : sp.end] == "Xx"]
        assert dead_spans == [PM_DRAW.DEAD_STYLE]

    def test_the_side_colors_are_unchanged_by_bodies(self):
        """A body never gets a side color: the first living side still gets the first color."""
        _, _, colors = self.draw([corpse("Dario", (5, 3), side="street"), at(sheet("Marco", side="bar"), 2, 3)])
        assert colors == {"bar": PM_DRAW.palette_of(None)[0]}  # the default (ascii) tileset's palette

    def test_the_living_win_the_cell(self):
        marco = at(sheet("Marco", side="bar"), 5, 3)
        text, _, colors = self.draw([corpse("Dario", (5, 3)), marco])
        label, style = self.cell(text, 5, 3)
        assert label == "Ma" and style == f"bold {colors['bar']}"
        assert "strike" not in str([str(sp.style) for sp in text.spans])

    def test_a_body_over_an_object(self):
        objs = [{"name": "beer bottle", "tags": [], "at": [5, 3]}]
        text, _, _ = self.draw([corpse("Dario", (5, 3))], objects=objs)
        assert self.cell(text, 5, 3) == ("Da", PM_DRAW.DEAD_STYLE)

    @pytest.mark.parametrize(
        "kw, shown", [({"cursor": (5, 3), "ghost": "Ma"}, "Ma"), ({"dest": (5, 3)}, "[]"), ({"away": (5, 3)}, "<>")]
    )
    def test_the_markers_win_over_a_body(self, kw, shown):
        text, _, _ = self.draw([corpse("Dario", (5, 3))], **kw)
        assert self.cell(text, 5, 3)[0] == shown

    @pytest.mark.parametrize("cell", [(0, 3), (40, 40)])  # the west wall, off the map
    def test_a_body_that_does_not_fit_is_not_drawn(self, cell):
        dario = corpse("Dario", cell)
        text, legend, _ = self.draw([dario, at(sheet("Marco"), 2, 3)])
        assert "Da" not in text.plain and "dead" not in legend.plain
        assert PM_DRAW.bodies(R.default_grid(), [dario]) == {}

    def test_two_bodies_on_one_cell_draw_the_later(self):
        text, _, _ = self.draw([corpse("Dario", (5, 3)), corpse("Lucia", (5, 3))])
        assert self.cell(text, 5, 3) == ("Lu", PM_DRAW.DEAD_STYLE)

    def test_no_dead_no_legend_entry(self):
        _, legend, _ = self.draw([at(sheet("Marco"), 2, 3), at(sheet("Dario"), 5, 3)])
        assert "dead" not in legend.plain

    def test_labels_count_the_dead(self):
        wolf = corpse("Wolf", (5, 3))
        wolf2 = at(sheet("Wolf 2"), 6, 3)
        text, _, _ = self.draw([wolf, wolf2])
        assert self.cell(text, 5, 3)[0] == "W1" and self.cell(text, 6, 3)[0] == "W2"

    def test_not_in_the_overview_nor_counted_off_screen(self):
        grid = R.default_grid()
        dario, marco = corpse("Dario", (5, 3), side="street"), at(sheet("Marco", side="bar"), 2, 3)
        with_body, _ = PM_DRAW.overview_text(grid, [marco, dario], cols=20, rows=5)
        without, _ = PM_DRAW.overview_text(grid, [marco], cols=20, rows=5)
        assert [(sp.start, sp.end, str(sp.style)) for sp in with_body.spans] == [
            (sp.start, sp.end, str(sp.style)) for sp in without.spans
        ]
        assert PM_DRAW.offscreen(PM_DRAW.Viewport(0, 0, 3, 3, w=10, h=10), [marco, dario]) == {"↓": {"bar": 1}}  # not ↘

    def test_the_fled_are_not_drawn(self):
        fled = sheet("Dario")  # fled: no position, no died_at, alive
        text, legend, _ = self.draw([fled, at(sheet("Marco"), 2, 3)])
        assert "Da" not in text.plain and "dead" not in legend.plain


# --------------------------------------------------------------------------- the status order


class TestStatusOrder:
    def chars(self):
        cs = []
        for i in range(40):
            c = at(sheet(f"F{i}", side="red" if i % 2 else "blue"), 5 + (i * 7) % 40, 5 + (i * 11) % 40)
            cs.append(c)
        return cs

    def test_actor_first_then_nearest(self):
        cs = self.chars()
        actor = cs[7]
        rows = PF_ROSTER.status_order(cs, actor, "distance")
        assert rows[0] is actor and len(rows) == 40
        d = [R.cell_dist(R.position(actor), R.position(c)) for c in rows[1:]]
        assert d == sorted(d)
        nearest = min(
            (c for c in cs if c is not actor),
            key=lambda c: (R.cell_dist(R.position(actor), R.position(c)), cs.index(c)),
        )
        assert rows[1] is nearest

    def test_initiative_and_side(self):
        cs = self.chars()
        actor = cs[3]
        assert PF_ROSTER.status_order(cs, actor, "initiative") == cs  # the turn order as it is: the actor where they stand
        by_side = PF_ROSTER.status_order(cs, actor, "side")
        sides = [c["side"] for c in by_side[1:]]
        assert sides == sorted(sides)  # blue, then red, each by distance
        blues = [R.cell_dist(R.position(actor), R.position(c)) for c in by_side[1:] if c["side"] == "blue"]
        assert blues == sorted(blues)

    def test_the_dead_last(self):
        cs = self.chars()
        for c in cs[:3]:
            R.st(c)["hp"] = -50
            R.st(c).pop("position")
        rows = PF_ROSTER.status_order(cs, cs[10], "distance")
        assert rows[-3:] == cs[:3] and rows[0] is cs[10]
        assert PF_ROSTER.status_order(cs, cs[10], "initiative") == cs[3:] + cs[:3]  # by initiative too, in the turn order

    def test_the_dead_at_the_bottom_of_a_small_roster(self):
        cs = self.chars()[:6]
        R.st(cs[1])["hp"] = -50
        lines: list = []
        roster_text(
            cs, [R.fid(c) for c in cs], cs[0], sides=None, colors={}, palette=palette_of(None), width=60,
            grid=R.default_grid(), lines=lines,
        )  # fmt: skip
        shown = list(dict.fromkeys(x for x in lines if x))
        assert shown == [R.fid(c) for c in [cs[0], *cs[2:], cs[1]]]

    def test_no_actor_yet(self):
        cs = self.chars()
        assert PF_ROSTER.status_order(cs, None, "distance") == cs  # nobody's turn: initiative order (no distance)


# --------------------------------------------------------------------------- deploy zones


class TestZones:
    def test_parse(self):
        assert PF_SETUP.parse_zone("red=11,29,2,20") == ("red", (2, 20, 11, 29))  # any corner order
        assert PF_SETUP.parse_zone("red=11,29,2,20,1") == ("red", (2, 20, 11, 29, 1))  # map-levels-core: on level 1
        for bad in ("red", "=1,2,3,4", "red=1,2,3", "red=a,b,c,d", "red=1,2,3,4,5,6"):
            with pytest.raises(ValueError):
                PF_SETUP.parse_zone(bad)

    def test_checks(self):
        grid = R.default_grid()
        reds = fighters(6, lambda i: "red")
        assert PF_SETUP.zone_problem("red", (2, 2, 3, 3), grid, reds) == "the zone holds 4 cells for 6 fighters"
        assert "outside the map" in PF_SETUP.zone_problem("red", (2, 2, 10, 3), grid, reds)
        assert PF_SETUP.zone_problem("red", (1, 1, 3, 3), grid, reds) is None
        assert PF_SETUP.zone_problem("red", (0, 0, 2, 2), grid, reds[:4]) is None  # the wall cells don't count: 4 left
        assert PF_SETUP.zone_problem("red", (0, 0, 2, 2), grid, reds[:5]) == "the zone holds 4 cells for 5 fighters"

    def test_twenty_fighters_fill_a_zone_from_its_centre(self, make_char):
        chars = [make_char(f"Red {i}", side="red") for i in range(20)] + [make_char("Blue", side="blue")]
        app = fight_app(chars, "", 1, map_path=WAREHOUSE, zones={"red": (2, 20, 11, 29)})
        for c in chars:
            app.place_fighter(c)
        cells = [R.position(c) for c in chars[:20]]
        assert len(set(cells)) == 20 and all(PLAYOUT.in_zone(x, (2, 20, 11, 29)) for x in cells)
        assert all(not app.grid["cells"][x]["blocks"] for x in cells)
        ring = [max(abs(x - 6.5), abs(y - 24.5)) for x, y in cells]
        assert ring == sorted(ring) and max(ring) <= 2.5  # compact, outward from the middle
        assert not PLAYOUT.in_zone(R.position(chars[20]), (2, 20, 11, 29))  # blue has no zone: the old rule

    def test_a_full_zone_falls_back(self, make_char):
        chars = [make_char(f"Red {i}", side="red") for i in range(6)]
        app = fight_app(chars, "", 1, zones={"red": (1, 1, 2, 2)})
        for c in chars:
            app.place_fighter(c)
        inside = [c for c in chars if PLAYOUT.in_zone(R.position(c), (1, 1, 2, 2))]
        assert len(inside) == 4 and len({R.position(c) for c in chars}) == 6


# --------------------------------------------------------------------------- overlays (map-overlays)


def bg_of(style: str) -> str | None:
    """The background colour in a drawn cell's style ("... on #rrggbb")."""
    return style.rsplit(" on ", 1)[1] if " on " in style else None


class TestOverlays:
    def test_off_by_default_the_frozen_drawing_holds(self):
        """No overlay, no marks: the ascii drawing is the frozen one (also with an empty marks dict)."""
        assert draw_arena() == draw_arena(tileset="ascii")
        grid = R.default_grid()
        assert PM_DRAW.map_text(grid, scene(), marks={}) == PM_DRAW.map_text(grid, scene())
        assert PM_DRAW.overlay_for((), {(1, 1): 1}, lambda c: False) is None

    def test_path_marks_go_under_everything(self):
        grid = R.default_grid()
        a, b = at(sheet("A"), 2, 2), at(sheet("B"), 4, 2)
        objs = [{"name": "bottle", "tags": [], "at": [5, 2]}]
        marks = PM_DRAW.preview_marks(path=[(3, 2), (4, 2), (5, 2), (6, 2), (7, 2)])
        text = PM_DRAW.map_text(grid, [a, b], dest=(7, 2), objects=objs, marks=marks)
        assert cell_of(text, grid, 3, 2) == ("∙ ", PM_DRAW.PATH_MARK[1])  # the path on an empty cell
        assert cell_of(text, grid, 4, 2)[0] == "B "  # a fighter wins
        assert cell_of(text, grid, 5, 2)[0] == PM_DRAW.OBJECT_GLYPH  # an object wins
        assert cell_of(text, grid, 7, 2)[0] == "[]"  # the destination is drawn as before
        sel = PM_DRAW.map_text(grid, [a], marks=marks, cursor=(6, 2))
        assert cell_of(sel, grid, 6, 2) == ("∙ ", f"{PM_DRAW.PATH_MARK[1]} {PM_DRAW.CURSOR_BG}")  # the selection's background

    def test_the_path_is_the_engines_cheapest_round_the_crowd_and_straightest(self):
        bar = R.load_map(str(BAR))
        a = at(sheet("A", speed=12), 2, 9)
        spent, prev = R.reachable(a, [a], bar, paths=True)
        dest = (12, 7)  # past the crowd (%) and the chairs
        path = R.move_path(a, dest, [a], bar)  # among the cheapest (and fewest hazards), the straightest
        found = R.path_to(prev, dest)
        hot = R.known_enter_cells(bar)
        assert path[-1] == dest and sum(c in hot for c in path) == sum(c in hot for c in found)
        dev = lambda w: sum(R.deviation((2, 9), dest, c) for c in w)  # noqa: E731
        assert dev(path) <= dev(found)
        assert sum(bar["cells"][c]["cost"] for c in path) == spent[dest]
        assert not any(bar["cells"][c]["opaque"] for c in path)  # not through the crowd: it costs more

    def test_a_throws_line_stops_at_a_wall(self):
        bar = R.load_map(str(BAR))
        line = PM_DRAW.sight_line((14, 2), (19, 2), bar)  # the wall at 16,2 between them
        assert line == [(15, 2)]
        assert PM_DRAW.sight_line((14, 2), (14, 6), bar) == [(14, 3), (14, 4), (14, 5)]  # a clear line: every cell
        text = PM_DRAW.map_text(bar, [], marks=PM_DRAW.preview_marks(line=line))
        assert cell_of(text, bar, 15, 2) == ("∙ ", PM_DRAW.LINE_MARK[1]) and cell_of(text, bar, 17, 2)[0] == "· "

    def test_a_clear_sight_line_takes_the_clear_way(self):
        """R.sees() is clear when either Bresenham line is: the drawn line is one that crosses nothing opaque."""
        bar = R.load_map(str(BAR))
        for a, b in [((2, 2), (20, 12)), ((1, 14), (22, 1)), ((5, 9), (13, 5))]:
            line = PM_DRAW.sight_line(a, b, bar)
            if R.sees(a, b, bar):
                assert line and not any(c in bar["opaque"] for c in line)
            else:
                assert all(c not in bar["opaque"] for c in line)

    def test_the_shoves_arrow(self):
        grid = R.default_grid()
        a, b = at(sheet("A"), 3, 4), at(sheet("B"), 4, 4)
        cells = PM_DRAW.push_cells((3, 4), b, [a, b], grid, 1)
        assert cells == [(5, 4)]
        text = PM_DRAW.map_text(grid, [a, b], marks=PM_DRAW.preview_marks(arrow=(cells, R.snap(1, 0))))
        assert cell_of(text, grid, 5, 4) == ("→ ", PM_DRAW.ARROW_STYLE)
        assert PM_DRAW.push_cells((7, 7), at(sheet("C"), 8, 8), [], grid, 2) == []  # cornered: nowhere to go
        assert PM_DRAW.preview_marks(arrow=([(1, 1)], (-1, -1)))[(1, 1)][0] == "↖ "

    def test_threat_cells_and_their_strength(self):
        grid = R.default_grid()
        me, foe = at(sheet("Me", side="a"), 1, 4), at(sheet("Foe", side="b", speed=4), 7, 4)
        counts = AI.threat_cells(me, [me, foe], grid)
        assert counts.get((3, 4)) == 1  # 4 cells off: within the enemy's move
        assert counts.get((2, 4)) == 1  # the ring round it
        assert (1, 4) not in counts and (1, 1) not in counts  # 6 cells off: the actor's side is safe
        assert (7, 4) not in counts  # their own cell isn't theirs
        two = at(sheet("Two", side="b", speed=4), 7, 5)
        counts = AI.threat_cells(me, [me, foe, two], grid)
        assert counts[(3, 4)] == 2
        look = PM_DRAW.overlay_for(("threat",), counts)
        drawn = PM_DRAW.map_text(grid, [me, foe, two], overlay=look, tileset="dark")
        floor = TILESETS.load_tileset("dark")["tiles"]["floor"]
        floor_bg = floor["bg"] if (3 + 4) % 2 == 0 else floor["checker"]
        assert bg_of(cell_of(drawn, grid, 3, 4)[1]) == PM_DRAW._mix(floor_bg, PM_DRAW.THREAT_BG, PM_DRAW.THREAT_SHARES[1])
        one = PM_DRAW.map_text(
            grid, [me, foe], overlay=PM_DRAW.overlay_for(("threat",), AI.threat_cells(me, [me, foe], grid)), tileset="dark"
        )
        assert bg_of(cell_of(one, grid, 3, 4)[1]) == PM_DRAW._mix(floor_bg, PM_DRAW.THREAT_BG, PM_DRAW.THREAT_SHARES[0])
        assert bg_of(cell_of(one, grid, 1, 1)[1]) == floor["bg"]  # 1 + 1 even: the tile's own background

    def test_threat_follows_the_ais_reach(self):
        """Allies and those who can't act threaten nothing; one who can't move only their ring; a shooter what
        they see within THROW_RANGE; the reach is ai.enemy_reach(), what exposure() weighs."""
        grid = R.default_grid()
        me = at(sheet("Me", side="a"), 1, 1)
        pal = at(sheet("Pal", side="a"), 5, 5)
        assert AI.threat_cells(me, [me, pal], grid) == {}
        down = at(sheet("Down", side="b"), 5, 5)
        R.st(down)["hp"] = 0
        assert AI.threat_cells(me, [me, down], grid) == {}
        prone = at(sheet("Prone", side="b"), 5, 5)
        R.st(prone)["conditions"]["prone"] = None
        assert AI.enemy_reach(prone) == 0 and AI.enemy_reach(pal) == R.speed(pal) + 1
        assert set(AI.threat_cells(me, [me, prone], grid)) == {(x, y) for x in (4, 5, 6) for y in (4, 5, 6)} - {(5, 5)}
        shooter = at(sheet("Gun", side="b"), 8, 8)
        R.st(shooter)["holding"] = {"name": "sling", "tags": ["ranged"]}
        R.st(shooter)["conditions"]["prone"] = None
        counts = AI.threat_cells(me, [me, shooter], grid)
        assert (2, 2) in counts and (1, 1) not in counts  # 6 cells off it sees; 7 is out of range

    def test_sight_dims_but_keeps_fighters(self):
        grid = R.load_map(WAREHOUSE)
        me, far = at(sheet("Me"), 5, 5), at(sheet("Far"), 25, 25)
        seen = PM_DRAW.seen_cells((5, 5), grid)
        assert seen((8, 8)) and seen((4, 4)) and not seen((25, 24))  # the store room, not the hall past its wall
        win = PM_DRAW.Viewport(0, 0, 50, 50, w=50, h=50)
        drawn = PM_DRAW.map_text(grid, [me, far], overlay=PM_DRAW.overlay_for(("sight",), seen=seen), tileset="dark", window=win)
        plain = PM_DRAW.map_text(grid, [me, far], tileset="dark", window=win)
        hall, room = cell_of(drawn, grid, 25, 24), cell_of(drawn, grid, 8, 8)
        assert room == cell_of(plain, grid, 8, 8)  # seen: as drawn without the overlay
        assert hall[0] == cell_of(plain, grid, 25, 24)[0] and hall[1] != cell_of(plain, grid, 25, 24)[1]
        old_bg = bg_of(cell_of(plain, grid, 25, 24)[1])
        assert bg_of(hall[1]) == PM_DRAW._mix(old_bg, PM_DRAW.DARK, PM_DRAW.DIM_SHARE)
        fighter = cell_of(drawn, grid, 25, 25)
        assert fighter[0] == "Fa" and fighter[1].startswith("dim ")  # drawn, dimmed

    def test_light_falls_off(self):
        bar = R.load_map(str(BAR))
        lights = PM_DRAW.light_map(bar, "dark")
        assert bar["cells"][(0, 10)]["light"] == 4
        shares = [lights[(x, 10)][1] for x in range(1, 5)]
        assert shares == sorted(shares, reverse=True) and shares[0] > shares[-1] > 0
        assert (5, 10) not in lights and (6, 10) not in lights  # beyond 4
        assert lights[(1, 10)] == ("#ffb347", pytest.approx((1 - 1 / 5) * PM_DRAW.LIGHT_SHARE))
        drawn = PM_DRAW.map_text(bar, [], tileset="dark")
        floor = TILESETS.load_tileset("dark")["tiles"]["floor"]
        bg = bg_of(cell_of(drawn, bar, 2, 10)[1])
        assert bg != floor["bg"] and bg != floor["checker"]
        assert bg_of(cell_of(drawn, bar, 10, 10)[1]) in (floor["bg"], floor["checker"])  # out of its reach
        assert PM_DRAW.light_map(bar, "dark") is lights  # cached

    def test_hp_fades_the_label(self):
        grid = R.default_grid()
        colors: dict = {}
        hurt = at(sheet("Hurt", side="red"), 2, 2)
        PM_DRAW.map_text(grid, [hurt], colors=colors, tileset="dark")
        col = colors["red"]
        assert PM_DRAW.fade(hurt, col) == col  # full HP: the side's colour
        R.st(hurt)["hp"] = 5  # a quarter
        style = cell_of(PM_DRAW.map_text(grid, [hurt], colors=colors, tileset="dark"), grid, 2, 2)[1]
        faded = PM_DRAW._mix(col, PM_DRAW.FADE_GREY, 0.7)  # 75% would be too much: capped at FADE_MAX
        assert f"bold {faded}" in style and faded not in (col, PM_DRAW.FADE_GREY)
        R.st(hurt)["hp"] = 10
        assert PM_DRAW.fade(hurt, col) == PM_DRAW._mix(col, PM_DRAW.FADE_GREY, 0.5)
        R.st(hurt)["hp"] = 0  # down: dimmed as before
        assert cell_of(PM_DRAW.map_text(grid, [hurt], colors=colors, tileset="dark"), grid, 2, 2)[1].startswith(f"dim {col}")

    def test_condition_markers(self):
        grid = R.default_grid()
        a, b = at(sheet("A"), 2, 2), at(sheet("B"), 3, 2)
        R.st(b)["conditions"]["bleeding"] = [3]
        text = PM_DRAW.map_text(grid, [a, b], tileset="dark")
        assert bg_of(cell_of(text, grid, 3, 2)[1]) == PM_DRAW.BLEED_BG and bg_of(cell_of(text, grid, 2, 2)[1]) != PM_DRAW.BLEED_BG
        b.scene.grapples.append({"kind": "pin", "holder": "A", "held": "B"})  # pinned wins over bleeding
        assert bg_of(cell_of(PM_DRAW.map_text(grid, [a, b], tileset="dark"), grid, 3, 2)[1]) == PM_DRAW.HELD_BG
        R.st(b)["conditions"] = {}
        b.scene.grapples[:] = [{"kind": "hold", "holder": "A", "held": "B", "progress": 1, "lock": {"action": "x"}}]
        assert PM_DRAW.marker(b) == PM_DRAW.HELD_BG
        sel = PM_DRAW.map_text(grid, [a, b], tileset="dark", cursor=(3, 2))
        assert cell_of(sel, grid, 3, 2)[1].endswith(PM_DRAW.CURSOR_BG)  # the selection wins

    def test_fire_and_poison_markers(self):
        grid = R.default_grid()
        a, b = at(sheet("A"), 2, 2), at(sheet("B"), 3, 2)
        conds = R.st(b)["conditions"]
        conds["poisoned"] = [3]
        assert PM_DRAW.marker(b) == PM_DRAW.POISON_BG
        text = PM_DRAW.map_text(grid, [a, b], tileset="dark")
        assert bg_of(cell_of(text, grid, 3, 2)[1]) == PM_DRAW.POISON_BG
        conds["bleeding"] = [3]  # bleeding wins over poison
        assert PM_DRAW.marker(b) == PM_DRAW.BLEED_BG
        conds["burning"] = [3]  # burning wins over bleeding
        assert PM_DRAW.marker(b) == PM_DRAW.BURN_BG
        assert bg_of(cell_of(PM_DRAW.map_text(grid, [a, b], tileset="dark"), grid, 3, 2)[1]) == PM_DRAW.BURN_BG
        b.scene.grapples.append({"kind": "pin", "holder": "A", "held": "B"})  # pinned wins over all
        assert PM_DRAW.marker(b) == PM_DRAW.HELD_BG
        assert len({PM_DRAW.BURN_BG, PM_DRAW.BLEED_BG, PM_DRAW.POISON_BG, PM_DRAW.HELD_BG}) == 4

    def test_selection_wins_over_the_overlays(self):
        grid = R.default_grid()
        look = PM_DRAW.overlay_for(("threat", "sight"), {(2, 2): 2, (3, 3): 1}, lambda c: c != (3, 3))
        text = PM_DRAW.map_text(grid, [], overlay=look, cursor=(2, 2), dest=(3, 3), shade={(4, 4)}, tileset="dark")
        assert cell_of(text, grid, 2, 2)[1].endswith(PM_DRAW.CURSOR_BG)
        assert cell_of(text, grid, 3, 3)[1].endswith(PM_DRAW.DEST_BG)
        assert PM_DRAW.overlay_for(("threat",), {(2, 2): 2})((2, 2)) == PM_DRAW.Look(PM_DRAW.THREAT_BG, PM_DRAW.THREAT_SHARES[1], 0.0)
        assert look((3, 3)) == PM_DRAW.Look(PM_DRAW.THREAT_BG, PM_DRAW.THREAT_SHARES[0], PM_DRAW.DIM_SHARE)
        assert look((5, 5)) is None

    def test_rulers(self):
        grid = R.load_map(WAREHOUSE)
        win = PM_DRAW.Viewport(10, 20, 6, 3, w=50, h=50)
        text = PM_DRAW.ruled(PM_DRAW.map_text(grid, [], window=win), win)
        lines = text.plain.split("\n")
        assert lines[0] == "  0 1 2 3 4 5 " and [ln[:2] for ln in lines[1:]] == ["20", "21", "22"]
        assert len(lines) == 4 and {len(ln) for ln in lines} == {14}
        bold = [text.plain[sp.start : sp.end] for sp in text.spans if str(sp.style) == "bold"]
        assert "0 " in bold and "5 " in bold and "20" in bold  # every fifth emphasised

    def test_legend_items_for_the_overlays(self):
        grid = R.default_grid()
        assert "threat" not in PM_DRAW.legend_text(grid, [], None, {}, 80, tileset="dark").plain
        both = PM_DRAW.legend_text(grid, [], None, {}, 80, tileset="dark", overlays=("threat", "sight")).plain
        assert both.startswith("   threat  ") and "unseen" in both

    def test_no_trace_of_a_hidden_plate_with_the_overlays_on(self, tmp_path):
        """Threat, sight and light don't see an unrevealed plate either: the bar draws as the bar without one."""
        data = json.loads(BAR.read_text(encoding="utf-8"))
        data["rows"] = [r.replace("p", ".") for r in data["rows"]]
        del data["legend"]["p"]
        plain_path = tmp_path / "plain_bar.json"
        plain_path.write_text(json.dumps(data), encoding="utf-8")
        bar, plain = R.load_map(str(BAR)), R.load_map(str(plain_path))
        me, foe = at(sheet("Me", side="a"), 21, 2), at(sheet("Foe", side="b", speed=6), 18, 1)
        chars = [me, foe]
        for ts in ("dark", "light", "ascii"):
            drawn = []
            for g in (bar, plain):
                look = PM_DRAW.overlay_for(
                    ("threat", "sight"), AI.threat_cells(me, chars, g), PM_DRAW.seen_cells(R.position(me), g)
                )
                assert PM_DRAW.light_map(g, ts) == PM_DRAW.light_map(plain, ts)
                drawn.append(
                    PM_DRAW.map_text(
                        g,
                        chars,
                        actor=me,
                        overlay=look,
                        tileset=ts,
                        marks=PM_DRAW.preview_marks(path=R.path_to(R.reachable(me, chars, g, paths=True)[1], (20, 2))),
                    )
                )
            assert drawn[0] == drawn[1], ts
            assert PM_DRAW.legend_text(bar, chars, None, {}, 90, tileset=ts, overlays=("threat", "sight")) == PM_DRAW.legend_text(
                plain, chars, None, {}, 90, tileset=ts, overlays=("threat", "sight")
            )
