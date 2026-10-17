"""The map's window and its helpers, without Textual: Viewport, the windowed drawing, the off-screen counts, the
overview, the status order of a big fight and deploy zones (parsing, checks, auto-placement)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

import fight as F
import mapview as M
import resolve as R
from conftest import sheet

ROOT = Path(R.__file__).resolve().parent
WAREHOUSE = str(ROOT / "maps" / "warehouse.json")
FROZEN = Path(__file__).resolve().parent / "frozen_arena_map.json"


def at(c: dict, x: int, y: int) -> dict:
    c["current_status"]["position"] = [x, y]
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
        v = M.Viewport(5, 5).fit(grid, 48, 19)
        assert (v.x0, v.y0, v.cols, v.rows) == (0, 0, 10, 10) and v.is_whole
        assert v.cells() == [(x, y) for y in range(10) for x in range(10)]
        assert M.Viewport.whole(grid) == v

    def test_clamped_to_the_map(self):
        v = M.Viewport(0, 0).fit(big_grid(), 48, 19)
        assert (v.cols, v.rows) == (48, 19)
        v.centre_on((49, 49))
        assert (v.x0, v.y0) == (2, 31)  # the window stays inside: right and bottom edges
        v.centre_on((0, 0))
        assert (v.x0, v.y0) == (0, 0)
        v.centre_on((25, 25))
        assert (v.x0, v.y0) == (1, 16) and v.centre() == (25, 25)

    def test_pan_stops_at_the_edges(self):
        v = M.Viewport(0, 0).fit(big_grid(), 20, 10)
        assert not v.pan(-4, 0) and (v.x0, v.y0) == (0, 0)
        assert v.pan(4, 4) and (v.x0, v.y0) == (4, 4)
        v.pan(100, 100)
        assert (v.x0, v.y0) == (30, 40)
        assert not v.pan(4, 0)  # at the right edge: panning right does nothing

    def test_reveal_keeps_a_margin(self):
        v = M.Viewport(0, 0).fit(big_grid(), 20, 10)
        assert not v.reveal((17, 5))  # 2 cells from the right edge: no scroll
        assert v.reveal((18, 5))  # 1 cell from it: the window scrolls one cell
        assert v.x0 == 1 and v.from_cell((18, 5)) == (17, 5)  # 2 cells between the cursor and the edge again
        v.reveal((40, 30))
        assert v.contains((40, 30)) and v.from_cell((40, 30)) == (17, 7)
        v.reveal((0, 0))
        assert (v.x0, v.y0) == (0, 0)  # the map's edge: less than the margin is fine

    def test_cell_mapping(self):
        v = M.Viewport(20, 10, 10, 10, w=50, h=50)
        assert v.to_cell(1, 5) == (21, 15) and v.from_cell((21, 15)) == (1, 5)
        assert v.contains((29, 19)) and not v.contains((30, 19)) and not v.contains((19, 10))

    def test_fit_keeps_the_corner(self):
        v = M.Viewport(0, 0).fit(big_grid(), 20, 10)
        v.pan(10, 10)
        v.fit(big_grid(), 30, 20)
        assert (v.x0, v.y0, v.cols, v.rows) == (10, 10, 30, 20)


# --------------------------------------------------------------------------- drawing


def scene():
    a, b, c, d = sheet("Marco", side="bar"), sheet("Dario", side="street"), sheet("Wolf"), sheet("Wolf 2")
    d["current_status"]["hp"] = 0
    return [at(a, 2, 3), at(b, 5, 3), at(c, 7, 7), at(d, 1, 8)]


def draw_arena(window=None):
    """The frozen scene of tests/frozen_arena_map.json, drawn now."""
    grid = R.default_grid()
    chars = scene()
    colors: dict = {}
    objs = [{"name": "bottle", "tags": [], "at": [6, 2]}]
    t = M.map_text(grid, chars, sides=None, colors=colors, actor=chars[0], auto={"Dario"},
                   shade={(3, 3), (3, 4), (2, 4)}, cursor=(3, 4), dest=(3, 3), away=(4, 4), objects=objs,
                   window=window)
    t.append("\n")
    t.append_text(M.legend_text(grid, chars, None, colors, max(2 * grid["w"], 24), objs))
    return {"plain": t.plain, "spans": [[s.start, s.end, str(s.style)] for s in t.spans]}


def test_the_arena_is_drawn_as_before_windows():
    """A map that fits looks exactly as it did before windows (frozen before the change), with or without one."""
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    assert draw_arena() == frozen
    assert draw_arena(M.Viewport(3, 3).fit(R.default_grid(), 48, 19)) == frozen


def test_only_the_window_is_drawn():
    grid = R.load_map(WAREHOUSE)
    win = M.Viewport(0, 0).fit(grid, 48, 19)
    win.centre_on((25, 25))
    chars = [at(sheet("Inside"), 25, 25), at(sheet("Outside"), 2, 2)]
    text = M.map_text(grid, chars, window=win)
    rows = text.plain.split("\n")
    assert len(rows) == 19 and {len(r) for r in rows} == {96}
    col, row = win.from_cell((25, 25))
    assert rows[row][2 * col:2 * col + 2] == "In"
    assert "Ou" not in text.plain
    legend = M.legend_text(grid, chars, None, {}, 2 * win.cols)
    assert max(len(line) for line in legend.plain.split("\n")) <= 96


def test_the_cost_of_a_redraw_is_bounded_by_the_window():
    """Drawing a 20x19 window of the 50x50 map costs about what a 20x19 map costs, not what the whole map does."""
    grid = R.load_map(WAREHOUSE)
    chars = [at(sheet(f"F{i}"), 16 + i % 18, 16 + i // 18) for i in range(40)]
    win = M.Viewport(0, 0).fit(grid, 20, 19)
    win.centre_on((25, 25))

    def timed(**kw):
        best = float("inf")
        for _ in range(15):  # the best of several: a busy machine (parallel tests) only slows some of them
            t0 = time.perf_counter()
            M.map_text(grid, chars, **kw)
            best = min(best, time.perf_counter() - t0)
        return best

    window, whole = timed(window=win), timed()
    assert window < whole / 2  # 380 cells against 2500: about a sixth, with a wide margin for noise


# --------------------------------------------------------------------------- off screen


class TestOffscreen:
    def test_counts_by_direction_and_side(self):
        win = M.Viewport(20, 20, 10, 10, w=50, h=50)
        chars = [at(sheet("R1", side="red"), 5, 22), at(sheet("R2", side="red"), 3, 27),
                 at(sheet("B1", side="blue"), 40, 5), at(sheet("In", side="blue"), 25, 25),
                 at(sheet("Solo"), 25, 45)]
        dead = at(sheet("Dead", side="red"), 1, 25)
        dead["current_status"]["hp"] = -50
        actor = at(sheet("Me", side="blue"), 1, 1)
        counts = M.offscreen(win, chars + [dead, actor], None, actor)
        assert counts == {"←": {"red": 2}, "↗": {"blue": 1}, "↓": {None: 1}}
        text = M.offscreen_text(counts, {"red": "#ef5350", "blue": "#4fc3f7"})
        assert text.plain == "off screen:  ← 2 ■  ↗ 1 ■  ↓ 1 ■"
        red = text.plain.index("■")
        assert any(s.start == red and "#ef5350" in str(s.style) for s in text.spans)

    def test_nothing_when_everyone_is_inside(self):
        win = M.Viewport.whole(R.default_grid())
        chars = scene()
        assert M.offscreen(win, chars) == {} and M.offscreen_text({}, {}).plain == ""
        assert M.offscreen(None, chars) == {}


# --------------------------------------------------------------------------- overview


class TestOverview:
    def test_one_cell_per_column_two_per_row(self):
        grid = R.load_map(WAREHOUSE)
        text, s = M.overview_text(grid, [], cols=100, rows=25)
        rows = text.plain.split("\n")
        assert s == 1 and len(rows) == 25 and {len(r) for r in rows} == {50}

    @pytest.mark.parametrize("cols, rows, scale", [(50, 25, 1), (56, 21, 2), (56, 7, 4), (13, 7, 4), (10, 10, 5)])
    def test_the_scale_when_it_does_not_fit(self, cols, rows, scale):
        grid = R.load_map(WAREHOUSE)
        assert M.overview_scale(grid, cols, rows) == scale
        text, s = M.overview_text(grid, [], cols=cols, rows=rows)
        lines = text.plain.split("\n")
        assert s == scale and len(lines) <= rows and max(map(len, lines)) <= cols

    def test_colours_by_priority(self):
        grid = R.load_map(WAREHOUSE)
        me, foe = at(sheet("Me", side="red"), 20, 20), at(sheet("Foe", side="blue"), 30, 31)
        down = at(sheet("Down", side="blue"), 21, 20)
        down["current_status"]["hp"] = 0
        colors: dict = {}
        text, _ = M.overview_text(grid, [me, foe, down], colors=colors, actor=me, cols=50, rows=25)

        def style(col, row):
            i = row * 51 + col
            return " ".join(str(sp.style) for sp in text.spans if sp.start <= i < sp.end)

        assert style(20, 10).startswith(M.OV_ACTOR)  # the actor: the upper half of the character at 20,10
        assert style(30, 15).endswith(f"on {colors['blue']}")  # 30,31: the lower half of row 15
        assert colors["blue"] not in style(21, 10)  # down: dimmed
        assert style(0, 5).startswith(M.OV_BLOCK)  # the west wall
        assert style(24, 0) == f"{M.OV_FEATURE} on {M.OV_FLOOR}"  # the loading door over the floor
        coarse, s = M.overview_text(grid, [me, foe], actor=me, cols=10, rows=5)
        assert s == 5 and M.OV_ACTOR in str([sp.style for sp in coarse.spans])  # the actor wins its block

    def test_the_window_is_outlined_and_the_cursor_shown(self):
        grid = R.load_map(WAREHOUSE)
        win = M.Viewport(10, 10, 20, 10, w=50, h=50)
        text, _ = M.overview_text(grid, [], window=win, cursor=(40, 40), cols=50, rows=25)
        plain = text.plain.split("\n")
        assert plain[20][40] == "◆"
        styles = {str(sp.style) for sp in text.spans}
        light = M._mix(M.OV_FLOOR, "#ffffff", 0.4)
        assert any(st.startswith(light) for st in styles)  # the window's border cells
        assert M.overview_cell(1, 40, 20) == (40, 41) and M.overview_cell(2, 3, 4) == (7, 18)


# --------------------------------------------------------------------------- the dead on the map


def corpse(name: str, cell, **kw) -> dict:
    """A dead fighter who fell on `cell` (no position, `died_at` recorded, as bury() leaves them)."""
    c = sheet(name, **kw)
    c["current_status"]["hp"] = -30
    c["current_status"]["died_at"] = list(cell)
    return c


class TestBodies:
    def draw(self, chars, **kw):
        grid = R.default_grid()
        colors: dict = {}
        text = M.map_text(grid, chars, colors=colors, **kw)
        legend = M.legend_text(grid, chars, None, colors, 48, kw.get("objects", ()))
        return text, legend, colors

    @staticmethod
    def cell(text, x, y):
        """(the 2 characters, the style) drawn at x,y of the whole arena (21 characters a row with the newline)."""
        i = y * 21 + 2 * x
        styles = [str(sp.style) for sp in text.spans if sp.start <= i < sp.end]
        return text.plain[i:i + 2], " ".join(styles)

    def test_a_body_where_it_fell(self):
        dario = corpse("Dario", (5, 3), side="street")
        lucia = at(sheet("Lucia", side="street"), 6, 3)
        lucia["current_status"]["hp"] = 0  # down
        marco = at(sheet("Marco", side="bar"), 2, 3)
        text, legend, colors = self.draw([marco, dario, lucia])
        assert self.cell(text, 5, 3) == ("Da", M.DEAD_STYLE)
        assert M.DEAD_STYLE == "dim strike #9e9e9e"
        assert self.cell(text, 6, 3) == ("Lu", f"dim {colors['street']}")  # down: the side's color, not struck
        assert "strike" not in self.cell(text, 6, 3)[1]
        assert legend.plain.endswith("Xx dead")
        assert legend.plain.count("street") == 1  # the sides list leaves the dead out (Lucia keeps street in)
        dead_spans = [str(sp.style) for sp in legend.spans if legend.plain[sp.start:sp.end] == "Xx"]
        assert dead_spans == [M.DEAD_STYLE]

    def test_the_side_colors_are_unchanged_by_bodies(self):
        """A body never gets a side color: the first living side still gets the first color."""
        _, _, colors = self.draw([corpse("Dario", (5, 3), side="street"), at(sheet("Marco", side="bar"), 2, 3)])
        assert colors == {"bar": M.SIDE_COLORS[0]}

    def test_the_living_win_the_cell(self):
        marco = at(sheet("Marco", side="bar"), 5, 3)
        text, _, colors = self.draw([corpse("Dario", (5, 3)), marco])
        label, style = self.cell(text, 5, 3)
        assert label == "Ma" and style == f"bold {colors['bar']}"
        assert "strike" not in str([str(sp.style) for sp in text.spans])

    def test_a_body_over_an_object(self):
        objs = [{"name": "beer bottle", "tags": [], "at": [5, 3]}]
        text, _, _ = self.draw([corpse("Dario", (5, 3))], objects=objs)
        assert self.cell(text, 5, 3) == ("Da", M.DEAD_STYLE)

    @pytest.mark.parametrize("kw, shown", [
        ({"cursor": (5, 3), "ghost": "Ma"}, "Ma"),
        ({"dest": (5, 3)}, "[]"),
        ({"away": (5, 3)}, "<>"),
    ])
    def test_the_markers_win_over_a_body(self, kw, shown):
        text, _, _ = self.draw([corpse("Dario", (5, 3))], **kw)
        assert self.cell(text, 5, 3)[0] == shown

    @pytest.mark.parametrize("cell", [(0, 3), (40, 40)])  # the west wall, off the map
    def test_a_body_that_does_not_fit_is_not_drawn(self, cell):
        dario = corpse("Dario", cell)
        text, legend, _ = self.draw([dario, at(sheet("Marco"), 2, 3)])
        assert "Da" not in text.plain and "dead" not in legend.plain
        assert M.bodies(R.default_grid(), [dario]) == {}

    def test_two_bodies_on_one_cell_draw_the_later(self):
        text, _, _ = self.draw([corpse("Dario", (5, 3)), corpse("Lucia", (5, 3))])
        assert self.cell(text, 5, 3) == ("Lu", M.DEAD_STYLE)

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
        with_body, _ = M.overview_text(grid, [marco, dario], cols=20, rows=5)
        without, _ = M.overview_text(grid, [marco], cols=20, rows=5)
        assert [(sp.start, sp.end, str(sp.style)) for sp in with_body.spans] == \
            [(sp.start, sp.end, str(sp.style)) for sp in without.spans]
        assert M.offscreen(M.Viewport(0, 0, 3, 3, w=10, h=10), [marco, dario]) == {"↓": {"bar": 1}}  # not ↘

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
        rows = F.status_order(cs, actor, "distance")
        assert rows[0] is actor and len(rows) == 40
        d = [R.cell_dist(R.position(actor), R.position(c)) for c in rows[1:]]
        assert d == sorted(d)
        nearest = min((c for c in cs if c is not actor), key=lambda c: (R.cell_dist(R.position(actor),
                                                                                    R.position(c)), cs.index(c)))
        assert rows[1] is nearest

    def test_initiative_and_side(self):
        cs = self.chars()
        actor = cs[3]
        assert F.status_order(cs, actor, "initiative") == [actor] + [c for c in cs if c is not actor]
        by_side = F.status_order(cs, actor, "side")
        sides = [c["side"] for c in by_side[1:]]
        assert sides == sorted(sides)  # blue, then red, each by distance
        blues = [R.cell_dist(R.position(actor), R.position(c)) for c in by_side[1:] if c["side"] == "blue"]
        assert blues == sorted(blues)

    def test_the_dead_last(self):
        cs = self.chars()
        for c in cs[:3]:
            c["current_status"]["hp"] = -50
            c["current_status"].pop("position")
        rows = F.status_order(cs, cs[10], "distance")
        assert rows[-3:] == cs[:3] and rows[0] is cs[10]

    def test_no_actor_yet(self):
        cs = self.chars()
        assert F.status_order(cs, None, "distance") == cs  # nobody's turn: initiative order (no distance)


# --------------------------------------------------------------------------- deploy zones


class TestZones:
    def test_parse(self):
        assert F.parse_zone("red=11,29,2,20") == ("red", (2, 20, 11, 29))  # any corner order
        for bad in ("red", "=1,2,3,4", "red=1,2,3", "red=a,b,c,d", "red=1,2,3,4,5"):
            with pytest.raises(ValueError):
                F.parse_zone(bad)

    def test_checks(self):
        grid = R.default_grid()
        reds = fighters(6, lambda i: "red")
        assert F.zone_problem("red", (2, 2, 3, 3), grid, reds) == "the zone holds 4 cells for 6 fighters"
        assert "outside the map" in F.zone_problem("red", (2, 2, 10, 3), grid, reds)
        assert F.zone_problem("red", (1, 1, 3, 3), grid, reds) is None
        assert F.zone_problem("red", (0, 0, 2, 2), grid, reds[:4]) is None  # the wall cells don't count: 4 left
        assert F.zone_problem("red", (0, 0, 2, 2), grid, reds[:5]) == "the zone holds 4 cells for 5 fighters"

    def test_twenty_fighters_fill_a_zone_from_its_centre(self, make_char):
        chars = [make_char(f"Red {i}", side="red") for i in range(20)] + [make_char("Blue", side="blue")]
        app = F.FightApp(chars, "", 1, map_path=WAREHOUSE, zones={"red": (2, 20, 11, 29)})
        for c in chars:
            app.place_fighter(c)
        cells = [R.position(c) for c in chars[:20]]
        assert len(set(cells)) == 20 and all(F.in_zone(x, (2, 20, 11, 29)) for x in cells)
        assert all(not app.grid["cells"][x]["blocks"] for x in cells)
        ring = [max(abs(x - 6.5), abs(y - 24.5)) for x, y in cells]
        assert ring == sorted(ring) and max(ring) <= 2.5  # compact, outward from the middle
        assert not F.in_zone(R.position(chars[20]), (2, 20, 11, 29))  # blue has no zone: the old rule

    def test_a_full_zone_falls_back(self, make_char):
        chars = [make_char(f"Red {i}", side="red") for i in range(6)]
        app = F.FightApp(chars, "", 1, zones={"red": (1, 1, 2, 2)})
        for c in chars:
            app.place_fighter(c)
        inside = [c for c in chars if F.in_zone(R.position(c), (1, 1, 2, 2))]
        assert len(inside) == 4 and len({R.position(c) for c in chars}) == 6
