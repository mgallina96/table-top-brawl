"""The editor's map area (editor.py, mode "map"): the map form, the painter, the palette and the legend panel.

A map (<setting>/maps/*.json) is rows of glyphs and a legend (glyph -> what it is). The form edits its name, tags and
size; the painter paints glyphs on it (fill, outline, line, eyedropper); the palette picks the glyph and the legend
panel under it edits that entry (more... opens LegendDetailScreen). New, Copy and Delete of a map, and its JSON, are
here too.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, ContentSwitcher, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.ui import mapview as MV
from fights.ui.editor.dialogs import Ask, AskScreen, Tick
from fights.ui.editor import layers as LY
from fights.ui.editor.docs import ConfirmScreen, MapDoc, Source, slug
from fights.ui.editor.legend import LegendDetailScreen

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual import events
    from textual.app import ComposeResult
    from textual.widget import Widget

    from fights.editor import EditorApp
    from fights.ui.editor.scenarios import NewScenarioScreen


FIGHT_SETTINGS = "fight.settings"  # a saved fight's settings in its folder (fight.SETTINGS; the editor reads it only)

MAX_SIDE = 120  # widest / tallest map the form makes

MIN_WALLED = 3  # narrowest / shortest map with walls around

EXITS_SHOWN = 8  # exits the map summary lists by cell

PAINTER_HELP = (
    "Arrows / hjkl move the cursor, H J K L pan, z overview, c recentre. Space, Enter or a click paint "
    "the selected glyph; r fill, o outline, - line: press at one corner, move, press again (Esc drops "
    "it); e takes the glyph under the cursor; < / > paint the level on the left / right (the level bar too); "
    "ctrl+z / ctrl+y undo and redo. An overworld map's layers (the buttons above the painter): risk, where the digits "
    "0-9 paint a cell's chance of an encounter (ten times the digit, in percent) over a heat overlay; areas, painted "
    "with the area legend (each area's name and encounter table under the palette)."
)
AREA_TINT = "on #2e4a6b"  # an area's cells on the areas layer
TABLE_HELP = (
    "an encounter table: entries separated by ';', each a scenario's name, then xN for its weight and day or night "
    "for when it can come (Dogs in the Alley x2 night; Road Ambush)"
)

NEW_GLYPHS = "#CDTPBW+=*" + "ABEFGHIJKLMNOQRSUVXYZ"  # what Add offers first, in order

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}

FLOOR = {"name": "the floor", "tags": []}

DOOR = {"name": "the door", "tags": ["exit"]}


def new_map_data(name: str, w: int, h: int, *, walls: bool) -> dict:
    """A fresh map: walled (a `#` border, a `D` door in the middle of the bottom row, `.` inside) or all floor."""
    if not walls:
        return {"name": name, "rows": ["." * w for _ in range(h)], "legend": {".": dict(FLOOR)}}
    rows = ["#" * w] + ["#" + "." * (w - 2) + "#" for _ in range(h - 2)] + ["#" * w]
    rows[-1] = rows[-1][: w // 2] + "D" + rows[-1][w // 2 + 1 :]
    return {
        "name": name,
        "rows": rows,
        "legend": {"#": copy.deepcopy(WALL), ".": dict(FLOOR), "D": copy.deepcopy(DOOR)},
    }


def rect_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """Every cell of the rectangle with corners `a` and `b`."""
    return [
        (x, y) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1) for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1)
    ]


def outline_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """The cells of the rectangle's border, corners `a` and `b`."""
    x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
    return [c for c in rect_cells(a, b) if c[0] in (x0, x1) or c[1] in (y0, y1)]


def line_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """The cells from a to b: straight or diagonal when they line up, else Bresenham's line."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x1 > x0 else -1), (1 if y1 > y0 else -1)
    err, out = dx + dy, []
    while True:
        out.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return out
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


SHAPES = {"fill": rect_cells, "outline": outline_cells, "line": line_cells}

TOOL_KEYS = {"fill": "r", "outline": "o", "line": "-"}


def resize_rows(rows: list, w: int, h: int) -> list:
    """Grown with floor on the right and at the bottom, or cropped there."""
    out = [(r + "." * w)[:w] for r in rows[:h]]
    return out + ["." * w] * (h - len(out))


def map_size(data: dict) -> tuple | None:
    """(width, height) of a map whose rows are a non-empty list of strings of one length, else None."""
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(r, str) for r in rows):
        return None
    if len({len(r) for r in rows}) != 1 or not rows[0]:
        return None
    return len(rows[0]), len(rows)


def map_levels(data: dict) -> list | None:
    """The map's levels above the ground ([] without any), or None when one isn't the ground's size in strings."""
    levels = data.get("levels") or []
    size = map_size(data)
    if not isinstance(levels, list) or size is None:
        return None
    for lv in levels:
        rows = lv.get("rows") if isinstance(lv, dict) else None
        if not isinstance(rows, list) or len(rows) != size[1]:
            return None
        if not all(isinstance(r, str) and len(r) == size[0] for r in rows):
            return None
    return levels


def paint_grid(data: dict) -> dict | None:
    """The grid to draw a map being edited with (every level), or None when its rows or legend can't make one.

    (Fix it in the JSON tab.) The levels are stacked as the engine keeps them (R.grid_of()): level z's row y is row
    y + z * (h + 1) of the grid, and stacked_rows() gives the glyphs in the same places.
    """
    if map_size(data) is None or not isinstance(data.get("legend"), dict) or (levels := map_levels(data)) is None:
        return None
    named = [{**lv, "name": str(lv.get("name"))} for lv in levels]
    try:
        return R.grid_of({**data, "name": str(data.get("name")), "levels": named})
    except KeyError, TypeError, AttributeError:
        return None


def stacked_rows(data: dict) -> list:
    """The glyph rows of every level, one under the other, a separator row between two (paint_grid()'s places)."""
    rows = list(data["rows"])
    for lv in data.get("levels") or []:
        rows += [MV.SEPARATOR * len(rows[0]), *lv["rows"]]
    return rows


def each_rows(data: dict, change: Callable[[list], list]) -> None:
    """Replace the rows of the ground and of every level by `change(rows)` (whole-map edits: rename, remove, resize)."""
    if isinstance(data.get("rows"), list):
        data["rows"] = change(data["rows"])
    for lv in data.get("levels") or [] if isinstance(data.get("levels"), list) else []:
        if isinstance(lv, dict) and isinstance(lv.get("rows"), list):
            lv["rows"] = change(lv["rows"])


def level_names(data: dict) -> list[str]:
    """The names of the map's levels, the ground's first (its `ground_name`, else the engine's default)."""
    ground = data.get("ground_name")
    levels = data.get("levels") if isinstance(data.get("levels"), list) else []
    return [
        ground if isinstance(ground, str) and ground else R.DEFAULT_GROUND_NAME,
        *(str(lv.get("name")) if isinstance(lv, dict) else "?" for lv in levels),
    ]


def open_glyphs(legend: dict) -> set:
    """The glyphs of the legend's open-air entries."""
    return {g for g, e in legend.items() if isinstance(e, dict) and e.get("open") is True}


class FittedMap(MV.MapView):
    """A MapView whose window fits its content size and whose cursor stays put when it loses the focus.

    A MapView whose window fits its own content size (refitted on resize) and whose cursor stays where it was when
    it loses the focus: the map painter, the scenario placer and the world form's map picker. Subclasses set `grid`
    and draw in draw(). While drags() says so, a mouse drag from one cell to another picks both corners of a zone, as
    Enter on each would (pick()); a release on the cell pressed is a click.
    """

    ALLOW_SELECT = False  # a drag marks a zone: the map's characters are never selected as text

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the map with its own viewport, redrawn by draw()."""
        super().__init__(*args, **kw)
        self.window = MV.Viewport()
        self.redraw = self.draw
        self.anchor: tuple | None = None  # where a shape or a zone being drawn starts
        self.pressed: tuple | None = None  # the cell the mouse went down on, while a drag marks a zone
        self.dragged = False  # a drag was just applied: the click Textual sends after its release is swallowed

    def drags(self) -> bool:
        """Whether a mouse drag marks a zone now (by default never: the painter's strokes are keys only)."""
        return False

    def on_mouse_down(self, ev: events.MouseDown) -> None:
        """The mouse down on a cell while a drag marks a zone: the first corner, kept until the release."""
        self.dragged = False
        self.pressed = self.cell_at(ev) if self.drags() and not self.overview else None

    def on_mouse_up(self, ev: events.MouseUp) -> None:
        """The release on another cell than the one pressed: both corners picked, as Enter on each (pick())."""
        start, self.pressed = self.pressed, None
        cell = self.cell_at(ev)
        if start is None or cell is None or cell == start:
            return
        self.dragged = True
        self.anchor = None  # a corner Enter took before the drag is dropped: the drag gives both
        for corner in (start, cell):
            self.cursor = corner
            self.pick(corner)

    def on_click(self, ev: events.Click) -> None:
        """The click after a drag's release: swallowed (the drag picked already); any other goes on to MapView."""
        if self.dragged:
            self.dragged = False
            ev.prevent_default()
            ev.stop()

    def draw(self) -> None:
        """Draw the map (each subclass draws its own)."""

    def show_level(self, z: int) -> bool:
        """MapView.show_level(), dropping a shape or zone begun on the level left. True when the level changed."""
        changed = super().show_level(z)
        if changed:
            self.anchor = None
        return changed

    def fit(self) -> None:
        """Fit the window to the content size and keep the cursor in view (once laid out)."""
        if self.grid is None:
            return None
        size = self.content_size
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.call_after_refresh(self.refit)
        self.window.fit(self.grid, max(1, size.width // 2), max(1, size.height))
        self.reveal(self.cursor)
        return None

    def refit(self) -> None:
        """Fit and redraw, once the map has a size and a grid."""
        if self.grid is not None and self.content_size.width and self.content_size.height:
            self.fit()
            self.draw()

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: fit the window again and redraw."""
        self.fit()
        self.draw()

    def on_blur(self) -> None:  # the cursor stays where it was (MapView drops it)
        """The focus leaves the map: the overview closes, the cursor stays."""
        self.overview = False
        self.draw()


class MapPainter(FittedMap):
    """The map being edited, through a window that follows the cursor.

    The map being edited, through a window that follows the cursor (MapView's keys: arrows/hjkl, H J K L pan,
    PgUp/PgDn, the wheel, z overview, c recentre). Every cell is a cursor cell. Space, Enter or a click paint the
    selected glyph; r, o and - fill, outline and draw a line from an anchor (first press) to the cursor (second
    press), Esc drops the anchor; e takes the glyph under the cursor. The owner sets `stroke(cells)` (apply a
    paint), `picked(glyph)` (eyedropper) and `moved()` (the cursor or the tool changed).
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("space", "paint", "Paint"),
        Binding("enter", "pick", "Paint", show=False),
        Binding("escape", "clear", "Drop anchor", show=False),
        Binding("r", "tool('fill')", "Fill"),
        Binding("o", "tool('outline')", "Outline"),
        Binding("minus", "tool('line')", "Line"),
        Binding("e", "eyedrop", "Pick glyph"),
        *(Binding(str(d), f"digit({d})", f"Risk {d}", show=False) for d in range(10)),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the painter: the floor glyph, no anchor or tool, and callbacks that do nothing yet."""
        super().__init__(*args, **kw)
        self.data: dict | None = None
        self.rows: list = []  # the glyph rows of every level, stacked as the grid is (stacked_rows())
        self.glyph = "."
        self.paint_layer = LY.CELLS  # what a stroke paints: the cells, the risk digits or the areas
        self.risk = "0"  # the risk digit the risk layer paints
        self.area = LY.EMPTY  # the area glyph the areas layer paints
        self.tool: str | None = None
        self.stroke = lambda _cells: None
        self.picked = lambda _glyph: None
        self.moved = lambda: None
        self.pick = lambda cell: self.stroke([cell])
        self.clear = self.cancel

    def show(self, data: dict | None) -> None:
        """Draw `data` (a new map, or its rows or legend changed): the grid is rebuilt and the window refitted."""
        self.data = data
        self.grid = None if data is None else paint_grid(data)
        if self.grid is None:
            self.shade, self.anchor, self.tool, self.rows = set(), None, None, []
        else:
            self.shade = set(self.grid["cells"])
            self.rows = stacked_rows(data)
            if self.cursor is not None and self.cursor not in self.shade:
                self.cursor = (min(self.cursor[0], self.grid["w"] - 1), min(self.cursor[1], self.grid["h"] - 1))
            if self.anchor not in self.shade:
                self.anchor = self.tool = None
            self.fit()
        self.draw()

    def preview(self) -> list:
        """The cells the pending shape would paint (from the anchor to the cursor)."""
        if self.anchor is None or self.tool is None or self.cursor is None:
            return []
        return SHAPES[self.tool](self.anchor, self.cursor)

    def draw(self) -> None:
        """Draw the map, the pending shape, the anchor and the cursor (or the overview)."""
        if self.grid is None:
            self.update(Text("The rows or the legend are broken: fix them in the JSON tab to paint.", "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(
                self.grid,
                (),
                window=self.window,
                cursor=self.ov_cursor,
                cols=size.width or None,
                rows=size.height or None,
                glyph_rows=self.rows,
                tileset=self.app.tileset,
            )
            self.update(t)
        else:
            self.update(
                MV.map_text(
                    self.grid,
                    (),
                    shade=set(self.preview()),
                    cursor=self.cursor,
                    anchor=self.anchor,
                    window=self.window,
                    rows=self.rows,
                    tileset=self.app.tileset,
                    overlay=self.layer_overlay(),
                )
            )
        self.moved()

    def layer_rows(self) -> list[str]:
        """The rows of the layer being painted (risk or areas), fitted to the map; [] on the cells layer."""
        if self.paint_layer == LY.CELLS or self.data is None or self.grid is None:
            return []
        raw = self.data.get("risk") if self.paint_layer == LY.RISK else (self.data.get("areas") or {}).get("rows")
        return LY.fitted(raw, self.grid["w"], self.grid["h"])

    def layer_overlay(self) -> object:
        """The heat of the risk layer, or the areas' cells tinted (None on the cells layer)."""
        rows = self.layer_rows()
        if self.paint_layer == LY.RISK:
            return MV.heat_overlay(self.grid, rows)
        if self.paint_layer == LY.AREAS:
            return lambda c: AREA_TINT if 0 <= c[1] < len(rows) and rows[c[1]][c[0]] != LY.EMPTY else None
        return None

    def action_digit(self, d: int) -> None:
        """A digit on the risk layer: paint that risk on the cursor's cell (and paint it with the shapes next)."""
        if self.paint_layer != LY.RISK or self.grid is None or self.cursor is None or self.overview:
            return
        self.risk = str(d)
        self.picked(self.risk)
        self.stroke([self.cursor])

    def action_paint(self) -> None:
        """Space: paint the selected glyph on the cursor's cell."""
        if self.grid is not None and self.cursor is not None and not self.overview:
            self.stroke([self.cursor])

    def action_tool(self, kind: str) -> None:
        """First press: the anchor; the second press of the same key applies the shape to the cursor."""
        if self.grid is None or self.cursor is None or self.overview:
            return None
        if self.anchor is None or self.tool != kind:
            self.anchor, self.tool = self.cursor, kind
            return self.draw()
        cells = SHAPES[kind](self.anchor, self.cursor)
        self.anchor = self.tool = None
        self.stroke(cells)
        self.draw()
        return None

    def cancel(self) -> None:
        """Drop the anchor and the tool (Esc)."""
        self.anchor = self.tool = None
        self.draw()

    def action_eyedrop(self) -> None:
        """`e`: take the glyph under the cursor (on a layer, its risk digit or area glyph)."""
        if self.grid is None or self.cursor is None:
            return
        x, y = self.cursor
        if self.paint_layer != LY.CELLS:
            rows = self.layer_rows()
            ch = rows[y][x] if y < len(rows) else LY.EMPTY
            if self.paint_layer == LY.RISK:
                self.risk = "0" if ch == LY.EMPTY else ch
            else:
                self.area = ch
            self.picked(self.risk if self.paint_layer == LY.RISK else self.area)
            self.draw()
            return
        self.glyph = self.rows[y][x]
        self.picked(self.glyph)
        self.draw()


SIGHT_CHOICES = [("opaque", "opaque"), ("see-through", "clear")]  # a legend entry's `opaque` (unset: as blocks)

SIGHT_OF = {True: "opaque", False: "clear"}

COVER_CHOICES = [("low cover", 1), ("high cover", 2)]  # a legend entry's `cover` (unset: none)

SOFT_CHOICES = [("soft 1", 1), ("soft 2", 2)]  # a legend entry's `soft` (unset: hard ground)

BETWEEN_CHOICES = [("open air", "open"), ("stair up", "up")]  # a legend entry's `open` / `up` (unset: neither)


def default_tile(tileset: dict, glyph: str, e: dict) -> str:
    """The tile a legend entry gets from the tileset's defaults (its tags and blocks; `.` the floor's)."""
    tags = e.get("tags") if isinstance(e.get("tags"), list) else []
    return MV.tile_name(
        tileset,
        {"tags": [t for t in tags if isinstance(t, str)], "blocks": e.get("blocks") is True},
        floor=glyph == ".",
    )


def resolved_tile(tileset: dict, glyph: str, e: dict) -> tuple[str, str]:
    """(the tile an entry is drawn with, how: "named", "default", or "named 'x' isn't in the tileset")."""
    own = e.get("tile")
    if isinstance(own, str) and own in tileset["tiles"]:
        return own, "named"
    how = f"'{own}' isn't in the {tileset['name']} tileset, its default" if isinstance(own, str) else "default"
    return default_tile(tileset, glyph, e), how


def tile_options(tileset: dict, own: object) -> list:
    """The tile picker's options: every tile of the tileset (a named tile it lacks too, marked)."""
    opts = [(t, t) for t in tileset["tiles"]]
    if isinstance(own, str) and own not in tileset["tiles"]:
        opts.append((f"{own} (not in {tileset['name']})", own))
    return opts


FLOOR_NOTE = "plain floor: walkable, no tags (add a `.` entry in the JSON tab to name or tag it)"

PALETTE_TEXT = 38  # a palette line's width: the 44-column box less its border, the list's padding and scrollbar


class LegendPanel(Vertical):
    """The legend entry panel (`#legend-entry`): the entry of the glyph the palette has highlighted.

    Glyph and name, tags, cost and sight, cover and soft, blocks, hidden and slide, tile, then more… (effects, spent
    name, light: LegendDetailScreen), remove and between levels (open air, stair up), as labelled lines under the
    palette. One panel, rebound by show() to a
    map and a glyph (the key it edits; None when it shows no entry: the plain floor, or nothing).
    """

    def __init__(self) -> None:
        """Set up the panel's widgets, empty until show() binds it to an entry."""
        super().__init__(id="legend-entry")
        self.doc: MapDoc | None = None
        self.glyph: str | None = None
        self.tileset = MV.load_tileset(None)
        self.g = Input(
            max_length=1,
            compact=True,
            classes="glyph",
            tooltip="the glyph in the rows: one character no other entry uses (its cells follow)",
        )
        self.name_in = Input(
            placeholder="name", compact=True, classes="lname", tooltip="what the narrator calls it (the bar, the door)"
        )
        self.tags_in = Input(
            placeholder="none",
            compact=True,
            classes="ltags",
            tooltip="feature tags, comma separated: wall, exit, tree... (self_near / target_near)",
        )
        self.cost_in = Input(
            placeholder="1",
            type="integer",
            compact=True,
            classes="lcost",
            tooltip="cost: steps it takes to enter (empty = 1: floor); on a "
            "blocking cell it makes it crossable (a table, the bar)",
        )
        self.opaque = Select(
            SIGHT_CHOICES,
            prompt="as blocks",
            compact=True,
            classes="lopaque",
            tooltip="opaque: blocks line of sight (unset: when it blocks); a window blocks but is "
            "see-through, a crowd lets you pass but is opaque",
        )
        self.cover = Select(
            COVER_CHOICES,
            prompt="no cover",
            compact=True,
            classes="lcover",
            tooltip="cover: a defender next to it adds it to their defense against a throw or a "
            "shot over it from 2 or more cells away (low 1: a table, a bench; high 2: the "
            "bar, a dumpster). It never hides anyone; on an opaque cell it never applies",
        )
        self.blocks = Tick(
            "blocks",
            compact=True,
            tooltip="nobody can stand on or pass it (a wall, the bar); with a cost it can be crossed",
        )
        self.hidden = Tick(
            "hidden",
            compact=True,
            tooltip="a trap: drawn and named as floor in a fight until one of its effects goes off "
            "on the cell (it must look like floor: no blocks, cost, opaque, cover, slide or soft)",
        )
        self.slide = Tick(
            "slide",
            compact=True,
            tooltip="sliding ground (a polished floor, ice): a fighter pushed onto it skids on the same way, "
            "up to 3 more cells, until ground that doesn't slide, a wall (slammed into it) or someone. "
            "Walking is unchanged",
        )
        self.soft = Select(
            SOFT_CHOICES,
            prompt="hard",
            compact=True,
            classes="lsoft",
            tooltip="soft ground (a mat 2, padded ropes 1): a hit that throws, drags or pushes someone onto it, or "
            "knocks them down on it, deals this much less damage; its own shoved effects too",
        )
        self.tile_opts: list = tile_options(self.tileset, None)
        self.tile = Select(
            self.tile_opts,
            prompt="(default)",
            compact=True,
            classes="ltile",
            tooltip="how it is drawn (display only): a tile of the tileset, or the default its tags pick",
        )
        self.more = Button("more…", classes="lmore", compact=True)
        self.between = Select(
            BETWEEN_CHOICES,
            prompt="levels: none",
            compact=True,
            classes="lbetween",
            tooltip="between levels: open air (nothing to stand on: whoever is put there falls to the level below; "
            "never on the ground level, and nothing else: no blocks, cost, effects, cover, slide, soft or hidden) or "
            "a stair up (linked to the cell right above it, on the next level; not on the top level)",
        )
        self.note = Static(id="legend-note")

    def compose(self) -> ComposeResult:
        """The panel's labelled lines, then the note shown instead of them (plain floor)."""
        with Vertical(id="legend-fields"):
            with Horizontal(classes="lline"):
                yield Label("glyph")
                yield self.g
                yield Label("name", classes="lgap")
                yield self.name_in
            yield from _lline("tags", self.tags_in)
            with Horizontal(classes="lline"):
                yield Label("cost")
                yield self.cost_in
                yield Label("sight", classes="lgap")
                yield self.opaque
            with Horizontal(classes="lline"):
                yield Label("cover")
                yield self.cover
                yield Label("ground", classes="lgap")
                yield self.soft
            with Horizontal(classes="lline"):
                yield self.blocks
                yield self.hidden
                yield self.slide
            yield from _lline("tile", self.tile)
            with Horizontal(classes="lline"):
                yield self.more
                yield Button(
                    "remove", classes="ldel", compact=True, tooltip="remove this entry (its cells become floor)"
                )
                yield self.between
        yield self.note

    def entry(self) -> dict | None:
        """The entry the panel edits (None when it shows none)."""
        lg = self.doc.data.get("legend") if self.doc is not None else None
        e = lg.get(self.glyph) if isinstance(lg, dict) and self.glyph is not None else None
        return e if isinstance(e, dict) else None

    def default_prompt(self) -> str:
        """The tile picker's prompt: the tile the entry gets by default."""
        return f"(default: {default_tile(self.tileset, self.glyph or '.', self.entry() or {})})"

    def show(self, doc: MapDoc | None, glyph: str, tileset: dict | None = None) -> None:
        """Bind the panel to entry `glyph` of map `doc` and load its values (writing nothing).

        A glyph with no entry (the plain floor `.`, or a broken legend) hides the fields and says what it is.
        """
        self.doc, self.glyph, self.tileset = doc, glyph, MV.load_tileset(tileset)
        e = self.entry()
        self.query_one("#legend-fields").display = e is not None
        self.note.display = e is None
        if e is None:
            self.glyph = None
            self.note.update(FLOOR_NOTE if glyph == "." and doc is not None else "")
            return
        self.load_text(glyph, e)
        self.load_picks(e)

    def load_text(self, glyph: str, e: dict) -> None:
        """The typed fields from entry `e`: glyph, name, tags, cost."""
        tags = e.get("tags")
        cost = e.get("cost")
        self.g.value = glyph
        self.name_in.value = str(e.get("name", ""))
        self.tags_in.value = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        self.cost_in.value = str(cost) if cost is not None else ""

    def load_picks(self, e: dict) -> None:
        """The picks and ticks from entry `e`: sight, cover, soft, blocks, hidden, slide, tile, more…, levels."""
        op, cov, own = e.get("opaque"), e.get("cover"), e.get("tile")
        self.opaque.value = Select.NULL if op is None else SIGHT_OF[bool(op)]
        self.cover.value = cov if cov in (1, 2) else Select.NULL
        self.soft.value = e["soft"] if e.get("soft") in (1, 2) else Select.NULL
        self.blocks.value = bool(e.get("blocks"))
        self.hidden.value = bool(e.get("hidden"))
        self.slide.value = e.get("slide") is True
        self.between.value = between_of(e) or Select.NULL
        self.tile.prompt = self.default_prompt()
        opts = tile_options(self.tileset, own)
        if opts != self.tile_opts:
            self.tile_opts = opts
            self.tile.set_options(opts)
        self.tile.value = own if isinstance(own, str) else Select.NULL
        self.more.label = more_label(e)
        self.more.tooltip = more_tooltip(e)


def _lline(label: str, w: Widget) -> ComposeResult:
    """A legend panel line: a muted label, then the widget."""
    with Horizontal(classes="lline"):
        yield Label(label)
        yield w


def more_label(e: dict) -> str:
    """The legend row's button to its effects and light: "effects (2)", "light", or "more…"."""
    n = len(e.get("effects")) if isinstance(e.get("effects"), list) else 0
    return f"effects ({n})" if n else "light" if e.get("light") else "more…"


def more_tooltip(e: dict) -> str:
    """The more… button's tooltip: the entry's terrain words and light."""
    words = terrain_words(e)
    light = f"light {e['light']}" + (f" {e['light_color']}" if e.get("light_color") else "") if e.get("light") else ""
    return "; ".join(x for x in (words, light) if x) or "effects (a trap, a hazard), the name once spent, a light"


HIDDEN_RULE = "a hidden entry must look like floor (no blocks, cost or opaque)"  # schema.LegendEntry's message

HIDDEN_COVER = "a hidden entry must look like floor (no cover)"  # ... and its cover's

HIDDEN_GROUND = "a hidden entry must look like floor (no slide or soft)"  # ... and its slide's and soft's


def _not_floor_like(e: dict) -> str | None:
    """Why entry `e` can't be hidden (schema.LegendEntry's message), or None when it looks like floor."""
    if e.get("blocks") or (isinstance(e.get("cost"), int) and e["cost"] > 1) or e.get("opaque"):
        return HIDDEN_RULE
    if e.get("cover"):
        return HIDDEN_COVER
    if e.get("slide") or e.get("soft"):
        return HIDDEN_GROUND
    return None


BETWEEN_WORDS = {"open": "open air", "up": "stair up"}


def between_of(e: dict) -> str | None:
    """A legend entry's place between levels: "open" (open air), "up" (a stair up), or None."""
    return "open" if e.get("open") is True else "up" if e.get("up") is True else None


OPEN_REFUSALS = (  # why open air is refused on an entry (schema.LegendEntry: open air is only open air)
    ("blocks", "open air can't block"),
    ("cost", "open air has no cost"),
    ("effects", "open air has no effects"),
    ("hidden", "open air can't be hidden"),
    ("cover", "open air can't give cover"),
    ("slide", "open air can't slide"),
    ("soft", "open air can't be soft"),
)

STAIR_RULE = "a stair (up) must be a cell to stand on (no blocks or hidden)"  # schema.LegendEntry's message


def between_problem(new: str | None, glyph: str, e: dict, data: dict) -> str | None:
    """Why entry `glyph` (`e`) of map `data` can't be `new` between levels (the map file's rules), or None."""
    if new == "open":
        if why := next((w for k, w in OPEN_REFUSALS if e.get(k)), None):
            return why
        if any(glyph in r for r in level_rows_of(data, 0) if isinstance(r, str)):
            return "open air can't be on the ground level (nothing below it): it has cells there"
    if new == "up":
        if e.get("blocks") or e.get("hidden"):
            return STAIR_RULE
        top = level_rows_of(data, len(level_names(data)) - 1)
        if any(glyph in r for r in top if isinstance(r, str)):
            return "a stair up can't be on the top level (nothing above it): it has cells there"
    return None


def level_rows_of(data: dict, z: int) -> list:
    """The rows of level `z` of a map (0: the ground's), [] when it has none."""
    if z == 0:
        rows = data.get("rows")
    else:
        lv = data["levels"][z - 1] if isinstance(data.get("levels"), list) and len(data["levels"]) >= z else None
        rows = lv.get("rows") if isinstance(lv, dict) else None
    return rows if isinstance(rows, list) else []


def terrain_words(e: dict) -> str:
    """A legend entry's terrain in one line for the summary (empty when it has none).

    A legend entry's terrain in one line for the summary: cost (slow, or crossable on a blocking cell), sight,
    and each effect ("enter: AGI 6 or prone"); "" when it has none.
    """
    out = [BETWEEN_WORDS[b]] if (b := between_of(e)) else []
    cost = e.get("cost")
    if isinstance(cost, int) and not isinstance(cost, bool):
        out.append(f"crossable, cost {cost}" if e.get("blocks") else f"slow, cost {cost}")
    if e.get("opaque") is True and not e.get("blocks"):
        out.append("blocks sight")
    elif e.get("opaque") is False and e.get("blocks"):
        out.append("see-through")
    if e.get("cover") in (1, 2):
        out.append({1: "low cover", 2: "high cover"}[e["cover"]])
    if e.get("slide") is True:
        out.append("slides")
    if e.get("soft") in (1, 2):
        out.append(f"soft {e['soft']}")
    for x in e.get("effects", []) if isinstance(e.get("effects"), list) else []:
        if not isinstance(x, dict):
            continue
        what = [
            c if isinstance(c, str) else str(c.get("cond"))
            for c in x.get("conditions", [])
            if isinstance(c, (str, dict))
        ]
        what += [f"{x['damage']} damage"] if x.get("damage") else []
        chk = x.get("check") if isinstance(x.get("check"), dict) else None
        body = (f"{chk.get('stat')} {chk.get('dc')} or " if chk else "") + ", ".join(map(str, what))
        out.append(
            f"{x.get('when')}{' once' if x.get('once') is True else ''}: {body}"
            + (f" ({x['text']})" if isinstance(x.get("text"), str) else "")
        )
    if e.get("hidden") is True:
        out.append("hidden" + (f", then {e['spent_name']}" if isinstance(e.get("spent_name"), str) else ""))
    return "; ".join(out)


def palette_hint(e: dict) -> str:
    """What a legend entry does, for its palette line: "blocks" (unless a cost makes it crossable), then its terrain."""
    blocks = "blocks" if e.get("blocks") and not isinstance(e.get("cost"), int) else ""
    return "; ".join(x for x in (blocks, terrain_words(e)) if x)


def palette_label(g: str, e: object) -> Text:
    """A palette line: the glyph drawn twice, the glyph and its name, then what it does dimmed, cut to the width."""
    e = e if isinstance(e, dict) else FLOOR
    t = Text.assemble(("· " if g == "." else g * 2, "bold"), f"  {g}  {e.get('name', '?')}")
    if hint := palette_hint(e):
        t.append(f"  {hint}", "dim")
    t.truncate(PALETTE_TEXT, overflow="ellipsis")
    return t


def _stop_and_create(screen: NewMapScreen | NewScenarioScreen, ev: Input.Submitted) -> None:
    """Enter in a New dialog's field: create (NewMapScreen, NewScenarioScreen)."""
    ev.stop()
    screen.create()


class NewMapScreen(ModalScreen[dict | None]):
    """New map: a name, a size and whether to put walls around.

    `check(name, w, h, walls)` returns why it is refused (None: fine).
    """

    CSS = """
    NewMapScreen { align: center middle; }
    #newmap { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #newmap Horizontal { height: auto; margin-top: 1; }
    #newmap Input.small { width: 10; margin-right: 2; }
    #newmap Button { margin-right: 2; }
    #newmap-error { color: $error; height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, check: Callable[..., str | None]) -> None:
        """Set up the dialog; `check(name, w, h, walls=)` says why a choice is refused."""
        super().__init__()
        self.check = check

    def compose(self) -> ComposeResult:
        """Name, width, height, walls and the buttons."""
        with Vertical(id="newmap"):
            yield Static("New map (written on ctrl+s)")
            yield Input(placeholder="name", id="newmap-name")
            with Horizontal():
                yield Input("20", placeholder="width", type="integer", id="newmap-w", classes="small")
                yield Input("15", placeholder="height", type="integer", id="newmap-h", classes="small")
                yield Tick("walls around", value=True, id="newmap-walls")
            yield Static("", id="newmap-error")
            with Horizontal():
                yield Button("Create", id="newmap-create", variant="primary")
                yield Button("Cancel", id="newmap-cancel")

    def create(self) -> None:
        """Create: the new map's name, size and walls, unless `check` refuses them."""
        name = self.query_one("#newmap-name", Input).value.strip()
        try:
            w, h = (int(self.query_one(f"#newmap-{k}", Input).value) for k in ("w", "h"))
        except ValueError:
            w = h = 0
        walls = self.query_one("#newmap-walls", Tick).value
        if why := self.check(name, w, h, walls=walls):
            self.query_one("#newmap-error", Static).update(why)
            return
        self.dismiss({"name": name, "w": w, "h": h, "walls": walls})

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Create or Cancel."""
        ev.stop()
        self.create() if ev.button.id == "newmap-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in a field: create."""
        _stop_and_create(self, ev)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """Keep the field's change inside the dialog."""
        ev.stop()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """Keep the tick's change inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


def _mapline(first: str, first_input: dict, second: str, second_input: dict, *extra: Widget) -> ComposeResult:
    """A form line of two labelled inputs (EditorApp.compose: the map's and the scenario's), then `extra` widgets."""
    with Horizontal(classes="mapline"):
        yield Label(first)
        yield Input(**first_input)
        yield Label(second)
        yield Input(**second_input)
        yield from extra


def _new_map_size_problem(w: int, h: int, *, walls: bool) -> str | None:
    """EditorApp.check_new_map(): why the size won't do, or None."""
    if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
        return f"Width and height go from 1 to {MAX_SIDE}."
    if walls and (w < MIN_WALLED or h < MIN_WALLED):
        return "Walls around need at least 3x3."
    return None


def _set_legend_key(doc: MapDoc, e: dict, key: str, new: object) -> bool:
    """A legend entry's `key` set to `new` (None removes it), one undo step; False when it already is."""
    if new == e.get(key) and (new is not None or key not in e):
        return False
    doc.snapshot()
    if new is None:
        e.pop(key, None)
    else:
        e[key] = new
    return True


OPEN_AIR = {"name": "open air", "tags": [], "open": True}  # the legend entry a new level is made of

OPEN_GLYPHS = "o_~" + NEW_GLYPHS + "abcdefghijklmnpqrstuvwxyz"  # the glyphs a new open-air entry may take, in order

OPEN_TILES = ("open_air", "open")  # a tileset's tile for open air, if it has one

LEVEL_LABEL = 18  # a level's button shows at most this many characters of its name

LEVEL_MOVES = [
    ("stays where it is", "stay"),
    ("goes up a level", "up"),
    ("goes down a level", "down"),
    ("is removed (asks first)", "remove"),
]


def open_air_entry(tileset: dict) -> dict:
    """A new open-air legend entry (OPEN_AIR), with the tileset's open-air tile when it has one."""
    tile = next((t for t in OPEN_TILES if t in tileset.get("tiles", {})), None)
    return {**copy.deepcopy(OPEN_AIR), **({"tile": tile} if tile else {})}


def lost_cells(data: dict, w: int, h: int) -> int:
    """The cells a crop to `w` x `h` loses that aren't floor (or open air, above the ground), on every level."""
    keep = {".", *open_glyphs(data.get("legend") if isinstance(data.get("legend"), dict) else {})}
    stack = [(data["rows"], {"."}), *((lv["rows"], keep) for lv in map_levels(data) or [])]
    return sum(
        g not in plain for rows, plain in stack for y, r in enumerate(rows) for x, g in enumerate(r) if x >= w or y >= h
    )


class LevelBar(Horizontal):
    """The map form's level bar (`#level-bar`, above the painter): a button per level, `+` and `level…`.

    One button per level, the ground first (named by the map's `ground_name`): it paints that level (the painter's
    band, MapView.level; `<` / `>` on the painter too: the level on the left / right, MapView's level_order()). `+`
    adds a level on top, all open air (the legend's open-air entry, made as "open air" on a free glyph when there is
    none); `level…` renames the level painted (the ground's
    name is `ground_name`), moves it up or down among the levels above the ground, or removes it once confirmed. Each
    change is one undo step of the map (MapDoc.state() keeps the levels).
    """

    DEFAULT_CSS = """
    LevelBar { height: 1; }
    LevelBar Button { min-width: 3; margin-right: 1; }
    LevelBar Button.-shown { text-style: bold reverse; }
    """

    def __init__(self) -> None:
        """Set up the bar: no level buttons until sync() is given a map."""
        super().__init__(id="level-bar")
        self.names: list[str] = []
        self.level = 0  # the level painted
        self.picks: list[Button] = []

    @property
    def form(self) -> MapForm:
        """The map form (the open map, the painter, after_map_edit())."""
        return self.app.map_form

    def compose(self) -> ComposeResult:
        """`+` and `level…` (the levels' buttons are mounted before them)."""
        yield Button("+", classes="lvadd", compact=True, tooltip="add a level on top: all open air, the map's size")
        yield Button(
            "level…", classes="lvedit", compact=True, tooltip="rename the level painted, move it up or down, remove it"
        )

    def sync(self, data: dict | None, level: int | None) -> None:
        """A button per level of `data` (rebuilt when the names changed), the one painted (`level`; None: 0) marked."""
        names = level_names(data) if data is not None else []
        if names != self.names:
            self.names = names
            for b in self.picks:
                b.remove()
            self.picks = [self.level_button(z, names[z]) for z in MV.level_order({"levels": len(names)})]
            self.mount(*self.picks, before=self.query_one(".lvadd"))
        self.level = level or 0
        for b in self.picks:
            b.set_class(b.name == f"level:{self.level}", "-shown")

    @staticmethod
    def level_button(z: int, n: str) -> Button:
        """The button that paints level `z`, named `n` (cut to LEVEL_LABEL)."""
        return Button(
            n if len(n) <= LEVEL_LABEL else n[: LEVEL_LABEL - 1] + "…",
            name=f"level:{z}",
            classes="lvpick",
            compact=True,
            tooltip=f"paint {n} (< / > on the map: the level on the left / right)",
        )

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A level's button paints it; `+` adds a level; `level…` edits the level painted."""
        ev.stop()
        if ev.button.has_class("lvpick"):
            self.select_level(int(str(ev.button.name).partition(":")[2]))
            self.form.painter().focus()
        elif ev.button.has_class("lvadd"):
            self.add_level()
        elif ev.button.has_class("lvedit"):
            self.edit_level()

    def select_level(self, z: int) -> None:
        """Paint level `z` (the painter shows it)."""
        p = self.form.painter()
        if p.grid is not None and p.show_level(z):
            p.follow, p.overview = False, False
        p.draw()

    def doc(self) -> MapDoc | None:
        """The open map (None when the map form isn't showing one)."""
        return self.app.map if self.app.mode == "map" else None

    def add_level(self) -> None:
        """`+`: a level on top, all open air (the legend's open-air entry, made when missing); the painter on it."""
        doc = self.doc()
        if doc is None:
            return None
        data, size = doc.data, map_size(doc.data)
        levels = map_levels(data)
        if size is None or levels is None or not isinstance(data.get("legend"), dict):
            return self.app.notify("Fix the rows in the JSON tab first", severity="error")
        lg = data["legend"]
        g = next((x for x in lg if x in open_glyphs(lg)), None)
        new = None if g is not None else next((c for c in OPEN_GLYPHS if c not in lg), None)
        if g is None and new is None:
            return self.app.notify("No free glyph left for open air", severity="warning")
        doc.snapshot()
        if g is None:
            g, lg[new] = new, open_air_entry(self.app.tileset)
        names = set(level_names(data))
        n = len(levels) + 1
        while f"Level {n}" in names:
            n += 1
        data["levels"] = [*levels, {"name": f"Level {n}", "rows": [g * size[0]] * size[1]}]
        self.form.after_map_edit(legend=new is not None)
        self.select_level(len(levels) + 1)
        return None

    def edit_level(self) -> None:
        """`level…`: rename the level painted, move it up or down or remove it (AskScreen; the ground stays first)."""
        doc = self.doc()
        if doc is None or self.form.painter().grid is None:
            return
        z, names = self.form.painter().level or 0, level_names(doc.data)
        asks = [Ask("name", label="name", default=names[z])]
        if z:
            asks.append(Ask("move", "select", "this level", default="stay", options=LEVEL_MOVES))

        def check(values: dict) -> str | None:
            move = values.get("move")
            if not values["name"]:
                return "A level needs a name."
            if move == "up" and z == len(names) - 1:
                return "It is the top level already."
            if move == "down" and z == 1:
                return "The ground level stays at the bottom: level 1 can't go below it."
            return None

        def done(values: dict | None) -> None:
            if values is None or self.app.map is not doc:
                return None
            if values.get("move") == "remove":
                return self.remove_level(doc, z)
            return self.change_level(doc, z, values["name"], {"up": 1, "down": -1}.get(values.get("move"), 0))

        heading = f"Level {z}: {names[z]}" if z else f"The ground level: {names[0]}"
        self.app.push_screen(AskScreen(check, asks, heading, "Apply"), done)

    def change_level(self, doc: MapDoc, z: int, name: str, step: int) -> None:
        """Level `z` renamed `name` (the ground: `ground_name`) and moved `step` levels (one undo step)."""
        data = doc.data
        renamed = name != level_names(data)[z]
        if not renamed and not step:
            return
        doc.snapshot()
        if renamed and z == 0:
            data["ground_name"] = name
        elif renamed:
            data["levels"][z - 1]["name"] = name
        if step:
            lv = data["levels"]
            lv[z - 1], lv[z - 1 + step] = lv[z - 1 + step], lv[z - 1]
        self.form.after_map_edit()
        self.select_level(z + step)

    def remove_level(self, doc: MapDoc, z: int) -> None:
        """Level `z` (never the ground) removed, once confirmed (one undo step); the painter on the level below."""
        name = level_names(doc.data)[z]

        def go(yes: bool | None = True) -> None:  # noqa: FBT001, FBT002  Textual passes a screen result positionally
            if not yes or self.app.map is not doc:
                return
            doc.snapshot()
            del doc.data["levels"][z - 1]
            if not doc.data["levels"]:
                doc.data.pop("levels")
            self.form.after_map_edit()
            self.select_level(z - 1)

        self.app.push_screen(
            ConfirmScreen(
                f"Remove the level {name!r} and everything painted on it? (Not saved until ctrl+s)", "Remove"
            ),
            go,
        )


class MapForm(Vertical):
    """The map form (the map area): name, tags, size, the painter, the palette and the legend panel.

    ctrl+z / ctrl+y work from any of its fields. It handles its own fields' events; the open map, the mode and the
    unsaved state are the app's.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "map_undo", "Undo"),
        Binding("ctrl+y", "map_redo", "Redo"),
    ]

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open map, the mode, the unsaved state and the other areas."""
        return self.app

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A typed value: to the legend panel, or the name or tags it belongs to."""
        ev.stop()
        if ev.value != ev.input.value:  # queued before the field was rewritten (another map or entry)
            return
        if (lr := self.legend_panel_of(ev.input)) is not None:
            self.legend_changed(lr, ev.input)
        elif ev.input.id in ("map-name", "map-tags"):
            self.map_field_changed(ev.input)
        elif ev.input.id == "area-name" and self.editor.map is not None:
            self.area_name_changed(ev.value)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the map's width or height: resize; in a table: the table."""
        ev.stop()
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()
        elif ev.input.id in ("map-encounters", "area-table"):
            self.table_entered(ev.input)

    def on_input_blurred(self, ev: Input.Blurred) -> None:
        """Leaving the map's width or height: resize; a table: the table."""
        ev.stop()
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()
        elif ev.input.id in ("map-encounters", "area-table") and self.editor.map is not None:
            self.table_entered(ev.input)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """The palette's highlight moved: paint with that glyph, and edit its entry in the panel."""
        ev.stop()
        if ev.option_list.id != "palette" or ev.option_list.highlighted != ev.option_index:
            return  # an event from before the palette was rebuilt
        painter = self.editor.main.query_one("#painter", MapPainter)
        if painter.paint_layer != LY.CELLS:
            if painter.paint_layer == LY.RISK:
                painter.risk = ev.option.id
            else:
                painter.area = ev.option.id
                self.show_area()
            self.show_map_status()
            return
        painter.glyph = ev.option.id
        panel = self.panel()
        if panel.doc is not self.editor.map or (panel.glyph or ".") != ev.option.id:
            self.show_legend_entry(ev.option.id)
        self.show_map_status()
        if self.editor.map is not None:
            self.show_map_summary()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A legend panel's pick."""
        ev.stop()
        if (lr := self.legend_panel_of(ev.select)) is not None and ev.value == ev.select.value:
            self.legend_changed(lr, ev.select)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A legend panel's tick, or the map's dark."""
        ev.stop()
        if ev.value != ev.checkbox.value:
            return
        if (lr := self.legend_panel_of(ev.checkbox)) is not None:
            self.legend_changed(lr, ev.checkbox)
        elif ev.checkbox.id == "map-dark":
            self.map_dark_changed(dark=ev.value)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ add feature, and the legend panel's remove and more..."""
        ev.stop()
        if ev.button.id and ev.button.id.startswith("layer-"):
            self.set_layer(ev.button.id.removeprefix("layer-"))
        elif ev.button.id == "area-add":
            self.add_area()
        elif ev.button.id == "legend-add":
            self.add_legend()
        elif ev.button.has_class("ldel") and (lr := self.legend_panel_of(ev.button)) is not None:
            self.remove_legend(lr)
        elif ev.button.has_class("lmore") and (lr := self.legend_panel_of(ev.button)) is not None:
            self.open_legend_detail(lr)

    def compose(self) -> ComposeResult:
        """The map form: name, tags, size, the painter and its legend."""
        yield from _mapline(
            "name",
            {
                "placeholder": "map name",
                "id": "map-name",
                "compact": True,
                "tooltip": "the map's name (the map picker lists names)",
            },
            "tags",
            {
                "placeholder": "none (scene tags: blinding, ...)",
                "id": "map-tags",
                "compact": True,
                "tooltip": "scene tags of the whole map (requires.env_tag), comma separated; merged with --env",
            },
        )
        yield from _mapline(
            "width",
            {
                "type": "integer",
                "id": "map-w",
                "compact": True,
                "classes": "small",
                "tooltip": f"1-{MAX_SIDE}, applied on Enter: columns are added (floor) or cropped on the right",
            },
            "height",
            {
                "type": "integer",
                "id": "map-h",
                "compact": True,
                "classes": "small",
                "tooltip": f"1-{MAX_SIDE}, applied on Enter: rows are added (floor) or cropped at the bottom",
            },
            Tick(
                "dark",
                id="map-dark",
                compact=True,
                tooltip="a dark map: only the legend's lights light it (their cells within reach and in sight); a "
                "throw or a shot from 2 or more cells at someone on an unlit cell is harder (+2 to the defense)",
            ),
        )
        yield Static(id="map-status")
        with Horizontal(id="map-body"):
            with Vertical(id="paint-col"):
                yield from self.layer_bar()
                yield LevelBar()
                yield MapPainter(id="painter")
            with Vertical(id="palette-box"):
                yield OptionList(id="palette")
                yield LegendPanel()
                yield Button(
                    "+ add feature", id="legend-add", compact=True, tooltip="a new legend entry with an unused glyph"
                )
                with Vertical(id="area-panel"):
                    yield Input(
                        placeholder="area name", id="area-name", compact=True, tooltip="the selected area's name"
                    )
                    yield Input(placeholder="its encounter table", id="area-table", compact=True, tooltip=TABLE_HELP)
                    yield Button(
                        "+ add area",
                        id="area-add",
                        compact=True,
                        tooltip="a new area named as the name field says (its glyph: the name's last word's letter)",
                    )

    def layer_bar(self) -> ComposeResult:
        """The layer buttons (cells, risk, areas) and the map's default encounter table, above the painter."""
        with Horizontal(id="layer-bar"):
            for layer in LY.LAYERS:
                yield Button(
                    layer,
                    id=f"layer-{layer}",
                    classes="layer",
                    compact=True,
                    tooltip={
                        LY.CELLS: "paint the map's cells (the legend)",
                        LY.RISK: "an overworld map's risk: the digits 0-9 paint a cell's chance of an encounter "
                        "(ten times the digit, in percent)",
                        LY.AREAS: "an overworld map's areas, each with its own encounter table",
                    }[layer],
                )
            yield Label(" encounters ")
            yield Input(
                placeholder="the map's default encounter table", id="map-encounters", compact=True, tooltip=TABLE_HELP
            )

    def painter(self) -> MapPainter:
        """The map painter."""
        return self.editor.main.query_one("#painter", MapPainter)

    def level_bar(self) -> LevelBar:
        """The level bar above the painter."""
        return self.editor.main.query_one("#level-bar", LevelBar)

    def panel(self) -> LegendPanel:
        """The legend entry panel."""
        return self.editor.main.query_one("#legend-entry", LegendPanel)

    def legend_panel_of(self, w: Widget) -> LegendPanel | None:
        """The legend panel holding widget `w`, or None."""
        return next((x for x in [w, *w.ancestors] if isinstance(x, LegendPanel)), None)

    def select_map(self, doc: MapDoc) -> None:
        """Edit a map in the middle panel: name, tags, size, the painter, the palette and the legend."""
        self.editor.owner = self.editor.new_owner = None
        self.editor.action, self.editor.char, self.editor.map = None, None, doc
        self.editor.mode, self.editor.new_kind = "map", "map"
        self.editor.main.query_one("#forms", ContentSwitcher).current = "form-map"
        self.editor.records.show_matchup(on=False)
        self.painter().anchor = self.painter().tool = None
        self.refresh_map_form()
        self.editor.show_json()
        self.editor.sub_title = f"map: {doc.source.rel}"
        self.map_changed(now=True)

    def refresh_map_form(self, *, legend: bool = True) -> None:
        """Every widget of the map form from the map's data (after a load, an undo, a JSON apply...)."""
        doc, main = self.editor.map, self.editor.main
        data = doc.data
        main.query_one("#map-name", Input).value = data.get("name") if isinstance(data.get("name"), str) else ""
        tags = data.get("tags")
        main.query_one("#map-tags", Input).value = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        main.query_one("#map-dark", Checkbox).value = data.get("dark") is True
        main.query_one("#map-encounters", Input).value = LY.table_text(data.get("encounters"))
        self.show_size()
        self.rebuild_palette()
        if legend:
            self.show_legend_entry()
        self.painter().show(data)

    def show_size(self) -> None:
        """The map's width and height in their fields."""
        w, h = map_size(self.editor.map.data) or ("", "")
        self.editor.main.query_one("#map-w", Input).value = str(w)
        self.editor.main.query_one("#map-h", Input).value = str(h)

    def legend(self) -> dict:
        """The open map's legend ({} when it isn't an object)."""
        lg = self.editor.map.data.get("legend")
        return lg if isinstance(lg, dict) else {}

    def rebuild_palette(self) -> None:
        """The palette: `.` floor first, then the legend's glyphs in file order.

        `.` floor first, then the legend's glyphs in file order; the painting glyph stays selected when it still
        exists (else floor).
        """
        painter = self.painter()
        self.show_layer()
        if painter.paint_layer != LY.CELLS:
            self.rebuild_layer_palette()
            return
        lg = self.legend()
        glyphs = ["."] + [g for g in lg if g != "."]
        pal = self.editor.main.query_one("#palette", OptionList)
        if painter.glyph not in glyphs:
            painter.glyph = "."
        pal.clear_options()

        pal.add_options([Option(palette_label(g, lg.get(g)), id=g) for g in glyphs])
        pal.highlighted = glyphs.index(painter.glyph)

    # ------------------------------------------------------------------ the overworld layers
    def area_legend(self) -> dict:
        """The open map's area legend ({} without one)."""
        areas = self.editor.map.data.get("areas") if self.editor.map is not None else None
        legend = areas.get("legend") if isinstance(areas, dict) else None
        return legend if isinstance(legend, dict) else {}

    def rebuild_layer_palette(self) -> None:
        """The palette on a layer: the risk digits (0-9, their chance), or no area and the area legend."""
        painter = self.painter()
        pal = self.editor.main.query_one("#palette", OptionList)
        pal.clear_options()
        if painter.paint_layer == LY.RISK:
            ids = [str(d) for d in range(10)]
            pal.add_options([Option(Text(f"{d}  {int(d) * 10}%"), id=d) for d in ids])
            pal.highlighted = ids.index(painter.risk if painter.risk in ids else "0")
            return
        legend = self.area_legend()
        ids = [LY.EMPTY, *legend]
        if painter.area not in ids:
            painter.area = LY.EMPTY
        names = {g: (a.get("name") if isinstance(a, dict) else "?") for g, a in legend.items()}
        pal.add_options([Option(Text(f"{g}  {names.get(g, 'no area')}"), id=g) for g in ids])
        pal.highlighted = ids.index(painter.area)

    def show_layer(self) -> None:
        """The layer buttons (the one painted marked), and the legend or the area panel under the palette."""
        layer = self.painter().paint_layer
        main = self.editor.main
        for b in main.query(".layer").results(Button):
            b.variant = "primary" if b.id == f"layer-{layer}" else "default"
        main.query_one("#legend-entry").display = layer == LY.CELLS
        main.query_one("#legend-add").display = layer == LY.CELLS
        main.query_one("#area-panel").display = layer == LY.AREAS
        if layer == LY.AREAS:
            self.show_area()

    def show_area(self) -> None:
        """The area panel on the area being painted: its name and table (none selected: the name of a new one)."""
        painter, main = self.painter(), self.editor.main
        area = self.area_legend().get(painter.area)
        name, table = main.query_one("#area-name", Input), main.query_one("#area-table", Input)
        name.value = area.get("name", "") if isinstance(area, dict) else ""
        table.value = LY.table_text(area.get("encounters")) if isinstance(area, dict) else ""
        table.disabled = not isinstance(area, dict)

    def set_layer(self, layer: str) -> None:
        """Paint `layer` from now on: the palette, the panel and the painter follow."""
        painter = self.painter()
        painter.paint_layer = layer
        painter.anchor = painter.tool = None
        self.rebuild_palette()
        if layer == LY.CELLS:
            self.show_legend_entry()
        painter.draw()
        self.show_map_status()

    def layer_stroke(self, cells: list[tuple[int, int]]) -> None:
        """A stroke on the risk or area layer: the digit or area glyph on `cells` (made on the first paint)."""
        p, doc = self.painter(), self.editor.map
        w, h = p.grid["w"], p.grid["h"]
        cells = [(x, y) for x, y in cells if 0 <= y < h]
        ch = p.risk if p.paint_layer == LY.RISK else p.area
        if p.paint_layer == LY.RISK:
            ch = LY.EMPTY if ch == "0" else ch
            old = LY.fitted(doc.data.get("risk"), w, h)
        else:
            old = LY.fitted((doc.data.get("areas") or {}).get("rows"), w, h)
        new = LY.paint(old, cells, ch)
        if new == old and (
            (p.paint_layer == LY.RISK and "risk" in doc.data) or (p.paint_layer == LY.AREAS and "areas" in doc.data)
        ):
            return
        doc.snapshot()
        if p.paint_layer == LY.RISK:
            doc.data["risk"] = new
        else:
            areas = doc.data.get("areas") if isinstance(doc.data.get("areas"), dict) else {}
            doc.data["areas"] = {"rows": new, "legend": areas.get("legend", {})}
        self.after_map_edit()

    def add_area(self) -> None:
        """+ add area: a new area named as the name field says, its glyph picked from the name; painted next."""
        doc, main = self.editor.map, self.editor.main
        name = main.query_one("#area-name", Input).value.strip() or "an area"
        legend = self.area_legend()
        g = LY.new_area_glyph(name, legend)
        if g is None:
            self.editor.notify("No glyph left for another area", severity="error")
            return
        w, h = self.painter().grid["w"], self.painter().grid["h"]
        doc.snapshot()
        areas = doc.data.get("areas") if isinstance(doc.data.get("areas"), dict) else {}
        doc.data["areas"] = {"rows": LY.fitted(areas.get("rows"), w, h), "legend": {**legend, g: {"name": name}}}
        self.painter().area = g
        self.after_map_edit(legend=True)

    def area_name_changed(self, value: str) -> None:
        """The area panel's name: the selected area renamed (nothing selected: the name a new area takes)."""
        area = self.area_legend().get(self.painter().area)
        if not isinstance(area, dict) or not value.strip() or area.get("name") == value.strip():
            return
        self.editor.map.snapshot()
        area["name"] = value.strip()
        self.mark_map_dirty()
        self.editor.show_json()
        self.rebuild_layer_palette()

    def table_entered(self, inp: Input) -> None:
        """A table typed (Enter or leaving the field): the map's default table, or the selected area's."""
        doc = self.editor.map
        if doc is None:
            return
        entries, why = LY.parse_table(inp.value, LY.scenario_file)
        if why is not None:
            self.editor.notify(why, severity="error")
            return
        if inp.id == "map-encounters":
            if entries == (doc.data.get("encounters") or []):
                return
            doc.snapshot()
            if entries:
                doc.data["encounters"] = entries
            else:
                doc.data.pop("encounters", None)
        else:
            area = self.area_legend().get(self.painter().area)
            if not isinstance(area, dict) or entries == (area.get("encounters") or []):
                return
            doc.snapshot()
            if entries:
                area["encounters"] = entries
            else:
                area.pop("encounters", None)
        self.mark_map_dirty()
        self.editor.show_json()
        self.map_changed()

    def show_legend_entry(self, glyph: str | None = None) -> None:
        """The legend panel on entry `glyph` (default the painting glyph) of the open map; writes nothing."""
        self.panel().show(self.editor.map, glyph or self.painter().glyph, self.editor.tileset)

    def mark_map_dirty(self, doc: MapDoc | None = None) -> None:
        """Mark the map (default the open one) unsaved."""
        (doc or self.editor.map).source.dirty = True
        self.editor.show_dirty()

    def after_map_edit(self, *, rows: bool = True, legend: bool = False) -> None:
        """A change to the map's rows, legend or levels (an undo too): redraw, mark unsaved, lint."""
        self.mark_map_dirty()
        if legend:
            self.rebuild_palette()
            self.show_legend_entry()
        if rows or legend:
            self.painter().show(self.editor.map.data)
        self.show_size()
        self.editor.main.query_one("#map-dark", Checkbox).value = self.editor.map.data.get("dark") is True
        self.editor.show_json()
        self.map_changed()

    def map_stroke(self, cells: list[tuple[int, int]]) -> None:
        """A paint stroke on `cells`: one undo step, then redraw and lint."""
        p = self.painter()
        if self.editor.map is None or p.grid is None:
            return
        if p.paint_layer != LY.CELLS:
            self.layer_stroke(cells)
            return
        on_ground = any(y < p.grid["h"] for _x, y in cells)
        if self.editor.map.paint(cells, p.glyph):
            if on_ground and p.glyph in open_glyphs(self.legend()):
                self.editor.notify(
                    f"`{p.glyph}` is open air on the ground level: nothing is below it (the map can't be saved so)",
                    severity="warning",
                )
            self.after_map_edit()

    def map_picked(self, glyph: str) -> None:
        """The eyedropper (or a risk digit typed): the palette follows."""
        pal = self.editor.main.query_one("#palette", OptionList)
        idx = next((i for i in range(pal.option_count) if pal.get_option_at_index(i).id == glyph), None)
        if idx is not None:
            pal.highlighted = idx
        self.show_map_summary()

    def action_map_undo(self) -> None:
        """ctrl+z on a map: undo."""
        if self.editor.mode == "map" and self.editor.map.step_back():
            self.after_map_edit(legend=True)
        elif self.editor.mode == "map":
            self.editor.notify("Nothing to undo")

    def action_map_redo(self) -> None:
        """ctrl+y on a map: redo."""
        if self.editor.mode == "map" and self.editor.map.step_forward():
            self.after_map_edit(legend=True)
        elif self.editor.mode == "map":
            self.editor.notify("Nothing to redo")

    def map_field_changed(self, inp: Input) -> None:
        """Name and scene tags; untouched values write nothing back."""
        data = self.editor.map.data if self.editor.mode == "map" else None
        if data is None:
            return
        if inp.id == "map-name":
            if inp.value == data.get("name"):
                return
            data["name"] = inp.value
            self.editor.map.node.set_label(self.editor.map.label)
        else:
            new = [t.strip() for t in inp.value.split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []) and (new or "tags" not in data):
                return
            if new:
                data["tags"] = new
            else:
                data.pop("tags", None)
        self.mark_map_dirty()
        self.editor.show_json()
        self.map_changed()

    def map_dark_changed(self, *, dark: bool) -> None:
        """The map's dark tick: `"dark": true`, or no key (one undo step; the same value writes nothing)."""
        doc = self.editor.map if self.editor.mode == "map" else None
        if doc is None or dark == (doc.data.get("dark") is True):
            return
        doc.snapshot()
        if dark:
            doc.data["dark"] = True
        else:
            doc.data.pop("dark", None)
        self.mark_map_dirty()
        self.editor.show_json()
        self.painter().show(doc.data)
        self.map_changed()

    def legend_changed(self, row: LegendPanel, w: Input | Select | Checkbox) -> None:
        """A legend panel's field changed: write it into its entry, then redraw and lint."""
        doc = self.editor.map
        lg = self.legend() if doc is not None else {}
        if row.doc is not doc or row.glyph not in lg:
            return None
        e = lg[row.glyph]
        if w is row.g:
            return self.rename_glyph(row, w.value)
        edit = self._legend_edit(row, w)
        if edit is None or not edit(row, w, doc, e):
            return None
        self.rebuild_palette()  # its name and hint
        row.more.tooltip = more_tooltip(e)
        self.mark_map_dirty()
        self.editor.show_json()
        self.map_changed()
        return None

    def _legend_edit(self, row: LegendPanel, w: Input | Select | Checkbox) -> Callable[..., bool] | None:
        """The legend_changed() step for the field `w` is on the legend panel (None for another widget)."""
        for field_w, edit in (
            (row.name_in, self._legend_name),
            (row.tags_in, self._legend_tags),
            (row.blocks, self._legend_blocks),
            (row.hidden, self._legend_hidden),
            (row.cost_in, self._legend_cost),
            (row.tile, self._legend_tile),
            (row.opaque, self._legend_opaque),
            (row.cover, self._legend_cover),
            (row.slide, self._legend_slide),
            (row.soft, self._legend_soft),
            (row.between, self._legend_between),
        ):
            if w is field_w:
                return edit
        return None

    # Each _legend_<field> applies a legend panel's edit to its entry `e`: True when it changed (the map is then dirty).
    def _legend_name(self, _row: LegendPanel, w: Input | Select | Checkbox, _doc: MapDoc, e: dict) -> bool:
        if w.value == e.get("name"):
            return False
        e["name"] = w.value
        return True

    def _legend_tags(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = [t.strip() for t in w.value.split(",") if t.strip()]
        if new == (e.get("tags") if isinstance(e.get("tags"), list) else []):
            return False
        e["tags"] = new  # an empty list is written as [] (the shipped maps' style)
        row.tile.prompt = row.default_prompt()
        self.painter().show(doc.data)  # the tags may pick another tile
        return True

    def _legend_blocks(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        if w.value == bool(e.get("blocks")):
            return False
        doc.snapshot()
        if w.value:
            e["blocks"] = True
        else:
            e.pop("blocks", None)
        row.tile.prompt = row.default_prompt()
        self.painter().show(doc.data)
        return True

    def _legend_hidden(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        if w.value == bool(e.get("hidden")):
            return False
        if w.value and (hidden_rule := _not_floor_like(e)):
            w.value = False
            rule = hidden_rule
            self.editor.notify(f"legend {row.glyph!r}: {rule}", severity="error")
            return False
        doc.snapshot()
        if w.value:
            e["hidden"] = True
        else:
            e.pop("hidden", None)
        self.painter().show(doc.data)
        return True

    def _legend_cost(self, _row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        text = w.value.strip()
        try:
            new = int(text) if text else None
        except ValueError:
            return False  # half typed ("-"): wait for a number
        if not _set_legend_key(doc, e, "cost", new):  # empty: 1, the default
            return False
        self.painter().show(doc.data)
        return True

    def _legend_tile(self, _row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else w.value
        if not _set_legend_key(doc, e, "tile", new):  # None: the default, the tileset's rules
            return False
        self.painter().show(doc.data)
        return True

    def _legend_opaque(self, _row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else w.value == "opaque"
        return _set_legend_key(doc, e, "opaque", new)  # None: unset, as blocks

    def _legend_cover(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else int(w.value)
        if new == e.get("cover") and (new is not None or "cover" not in e):
            return False
        if new and e.get("hidden"):
            w.value = Select.NULL
            self.editor.notify(f"legend {row.glyph!r}: {HIDDEN_COVER}", severity="error")
            return False
        doc.snapshot()
        if new is None:
            e.pop("cover", None)  # unset: no cover
        else:
            e["cover"] = new
        return True

    def _legend_slide(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        if w.value == (e.get("slide") is True):
            return False
        if w.value and e.get("hidden"):
            w.value = False
            self.editor.notify(f"legend {row.glyph!r}: {HIDDEN_GROUND}", severity="error")
            return False
        return _set_legend_key(doc, e, "slide", True if w.value else None)  # unticked: no key (the default)

    def _legend_soft(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else int(w.value)
        if new and e.get("hidden"):
            w.value = Select.NULL
            self.editor.notify(f"legend {row.glyph!r}: {HIDDEN_GROUND}", severity="error")
            return False
        return _set_legend_key(doc, e, "soft", new)  # unset: hard ground

    def _legend_between(self, row: LegendPanel, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else w.value
        cur = between_of(e)
        if new == cur:
            return False
        if why := between_problem(new, row.glyph, e, doc.data):
            w.value = cur or Select.NULL
            self.editor.notify(f"legend {row.glyph!r}: {why}", severity="error")
            return False
        doc.snapshot()
        e.pop("open", None)
        e.pop("up", None)
        if new is not None:
            e[new] = True
        self.painter().show(doc.data)
        return True

    def open_legend_detail(self, row: LegendPanel) -> None:
        """more… on the legend panel: the entry's effects, spent name and light in LegendDetailScreen (one undo)."""
        doc, g = self.editor.map, row.glyph
        if row.doc is not doc or not isinstance(self.legend().get(g), dict):
            return

        def done(new: dict | None) -> None:
            if new is None or self.editor.map is not doc or not isinstance(self.legend().get(g), dict):
                return
            e = self.legend()[g]
            if new == e:
                return
            doc.snapshot()
            e.clear()
            e.update(new)
            self.after_map_edit(legend=True)

        self.editor.push_screen(LegendDetailScreen(g, self.legend()[g]), done)

    def rename_glyph(self, row: LegendPanel, new: str) -> None:
        """A legend entry's glyph changed: its cells follow (one undo step). A taken or blank glyph is refused."""
        old, lg = row.glyph, self.legend()
        if new in (old, ""):
            return None
        if len(new) != 1 or not new.isprintable() or new.isspace():
            row.g.value = old
            return self.editor.notify(f"{new!r} can't be a glyph: one printable character", severity="error")
        if new in lg:
            row.g.value = old
            name = lg[new].get("name", "?") if isinstance(lg[new], dict) else "?"
            return self.editor.notify(f'`{new}` is already "{name}"', severity="error")
        doc = self.editor.map
        doc.snapshot()
        doc.data["legend"] = {(new if g == old else g): e for g, e in lg.items()}
        each_rows(doc.data, lambda rows: [r.replace(old, new) if isinstance(r, str) else r for r in rows])
        row.glyph = new
        self.painter().glyph = new  # the panel stays on the renamed entry
        self.after_map_edit()
        self.rebuild_palette()
        return None

    def add_legend(self) -> None:
        """`+ add feature`: a new legend entry on the first free glyph, highlighted in the palette and the panel."""
        if self.editor.mode != "map" or not isinstance(self.editor.map.data.get("legend"), dict):
            return None
        lg = self.legend()
        g = next((c for c in NEW_GLYPHS if c not in lg), None)
        if g is None:
            return self.editor.notify("No free glyph left", severity="warning")
        self.editor.map.snapshot()
        lg[g] = {"name": "new feature", "tags": []}
        self.painter().glyph = g
        self.after_map_edit(rows=False, legend=True)
        return None

    def remove_legend(self, row: LegendPanel) -> None:
        """Remove the panel's entry; one whose glyph is on the map (any level) asks first, its cells turned to floor."""
        doc, g = self.editor.map, row.glyph
        if row.doc is not doc or g not in self.legend():
            return None

        def go(yes: bool | None = True) -> None:  # noqa: FBT001, FBT002  Textual passes a screen result positionally
            if not yes or g not in self.legend():
                return
            doc.snapshot()
            each_rows(doc.data, lambda rows: [r.replace(g, ".") if isinstance(r, str) else r for r in rows])
            del doc.data["legend"][g]
            self.after_map_edit(legend=True)

        rows = [r for z in range(len(level_names(doc.data))) for r in level_rows_of(doc.data, z)]
        if g != "." and any(isinstance(r, str) and g in r for r in rows):
            name = self.legend()[g].get("name", "?")
            return self.editor.push_screen(
                ConfirmScreen(
                    f"`{g}` ({name}) is on the map: its cells become floor. Remove it? (Not saved until ctrl+s)",
                    "Remove",
                ),
                go,
            )
        go()
        return None

    def apply_size(self) -> None:
        """Width / height (on Enter or leaving the field): grow or crop the map.

        Width / height (on Enter or leaving the field): grow with floor on the right and at the bottom, crop
        there (asking first when a cropped cell isn't floor).
        """
        if self.editor.mode != "map" or self.editor.size_pending:
            return None
        data = self.editor.map.data
        cur = map_size(data)
        try:
            w, h = (int(self.editor.main.query_one(f"#map-{k}", Input).value) for k in ("w", "h"))
        except ValueError:
            return self.show_size() if cur else None
        if cur is None:
            self.editor.notify("Fix the rows in the JSON tab first", severity="error")
            return self.show_size()
        if (w, h) == cur:
            return None
        if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
            self.editor.notify(f"Width and height go from 1 to {MAX_SIDE}", severity="error")
            return self.show_size()
        return self._resize_map(data, w, h)

    def _resize_map(self, data: dict, w: int, h: int) -> object:
        """apply_size() to a valid new size: resized now, or once a crop that loses cells is confirmed."""
        doc = self.editor.map

        def go(yes: bool | None = True) -> None:  # noqa: FBT001, FBT002  Textual passes a screen result positionally
            self.editor.size_pending = False
            if not yes or self.editor.map is not doc:
                return self.show_size() if self.editor.map is doc else None
            doc.snapshot()
            each_rows(doc.data, lambda rows: resize_rows(rows, w, h))
            self.after_map_edit()
            return None

        if lost := lost_cells(data, w, h):
            self.editor.size_pending = True
            return self.editor.push_screen(
                ConfirmScreen(
                    f"Cropping to {w}x{h} loses {lost} cell{'s' if lost != 1 else ''} that aren't floor. Crop? (Not "
                    "saved until ctrl+s)",
                    "Crop",
                ),
                go,
            )
        go()
        return None

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """balance.lint_map() with the other maps' names and every action the editor holds (unsaved ones too)."""
        others = [d.data.get("name") for d in self.editor.maps if d is not doc]
        return B.lint_map(
            doc.data, others, [a for o in self.editor.owners for a in o.actions], tileset=self.editor.tileset
        )

    def map_changed(self, *, now: bool = False) -> None:
        """Lint the open map into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self.editor.debounce("_map_timer", self.show_map_problems, now=now)

    def show_map_problems(self) -> None:
        """Lint the open map into #problems and show its summary."""
        self.editor.show_problems("map", self.editor.map, self.map_problems, self.show_map_summary)

    def show_map_summary(self) -> None:
        """Size, cells to stand on and blocking, exits, connected regions, and the selected glyph's entry."""
        if self.editor.mode != "map" or (box := self.editor.stats_box()) is None:
            return
        doc, grid = self.editor.map, self.painter().grid
        t = Text()
        t.append(f"{doc.name}", "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        if grid is None:
            box.update(t.append("The rows or the legend are broken: no summary.\n", "yellow"))
            return
        cells = grid["cells"].values()
        stand = sum(not c["blocks"] for c in cells)
        exits = [
            R.fmt_cell(c)
            for c, e in sorted(grid["cells"].items(), key=lambda i: (i[0][1], i[0][0]))
            if "exit" in e["tags"]
        ]
        regions = B.map_regions(grid)
        t.append("Size ", "bold").append(f"{grid['w']}x{grid['h']}\n")
        if R.leveled(grid):
            t.append("Levels ", "bold").append(", ".join(level_names(doc.data)) + "\n")
        t.append("Cells ", "bold").append(f"{stand} to stand on, {len(grid['cells']) - stand} blocking")
        if hidden := len(grid.get("hidden_cells", ())):
            t.append(f", {hidden} hidden (traps the fight sees as floor)")
        t.append("\n")
        t.append("Exits ", "bold").append(
            (f"{len(exits)}: " + ", ".join(exits[:EXITS_SHOWN]) + (" ..." if len(exits) > EXITS_SHOWN else ""))
            if exits
            else "none"
        )
        t.append("\n")
        t.append("Regions ", "bold").append(", ".join(str(len(r)) for r in regions[:8]) or "none")
        t.append(" (cells you can walk between)\n" if len(regions) > 1 else "\n", "dim")
        g = self.painter().glyph
        e = self.legend().get(g) if isinstance(self.legend().get(g), dict) else (FLOOR if g == "." else {})
        t.append("\nPainting ", "bold").append(f"{g}  {e.get('name', '?')}")
        extra = [f"tags {', '.join(e['tags'])}"] if e.get("tags") else []
        extra += ["blocks"] if e.get("blocks") else []
        extra += [terrain_words(e)] if terrain_words(e) else []
        t.append(f"  ({'; '.join(extra)})\n" if extra else "\n", "dim")
        t.append("\nTiles ", "bold").append(f"({self.editor.tileset['name']})\n", "dim")
        for g, x in self.legend().items():
            if isinstance(x, dict):
                name, how = resolved_tile(self.editor.tileset, g, x)
                t.append(f"  {g}  {x.get('name', '?')}: ").append(f"{name} ({how})\n", "dim")
        terrain = [(g, x) for g, x in self.legend().items() if isinstance(x, dict) and terrain_words(x)]
        if terrain:
            t.append("\nTerrain\n", "bold")
            for g, x in terrain:
                t.append(f"  {g}  {x.get('name', '?')}: ").append(terrain_words(x) + "\n", "dim")
        t.append(
            "\nSaving a map changes no saved fight (fight.state, fight.settings): a fight resumed on it "
            "loads the new version.\n",
            "dim",
        )
        box.update(t)

    def show_map_status(self) -> None:
        """The line above the painter: the cursor's cell, the glyph and the tool being drawn."""
        if self.editor.mode != "map":
            return
        try:
            line = self.editor.main.query_one("#map-status", Static)
        except NoMatches:
            return
        p = self.painter()
        self.level_bar().sync(self.editor.map.data if self.editor.map is not None else None, p.level)
        t = Text()
        if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
            t.append(f"{R.fmt_cell(p.cursor, p.grid)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
        if p.paint_layer != LY.CELLS and p.grid is not None and p.cursor is not None:
            rows = p.layer_rows()
            x, y = p.cursor
            ch = rows[y][x] if y < len(rows) else LY.EMPTY
            if p.paint_layer == LY.RISK:
                t.append(f"risk {int(ch) * 10 if ch.isdigit() else 0}%   ", "magenta")
                t.append("painting risk ", "dim").append(p.risk, "bold")
                t.append("   0-9 paint, r fill, o outline, - line, e pick", "dim")
            else:
                area = self.area_legend().get(ch)
                t.append(f"{area.get('name') if isinstance(area, dict) else 'no area'}   ", "magenta")
                t.append("painting area ", "dim").append(p.area, "bold")
            line.update(t)
            return
        t.append("painting ", "dim").append(p.glyph, "bold")
        if p.anchor is not None:
            t.append(
                f"   {p.tool} from {R.fmt_cell(p.anchor)}: {TOOL_KEYS[p.tool]} again to apply, Esc to drop", "cyan"
            )
        else:
            t.append("   space paint, r fill, o outline, - line, e pick, ctrl+z undo", "dim")
        line.update(t)

    def map_name_taken(self, name: str, doc: MapDoc | None = None) -> bool:
        """Whether another map than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.maps)

    def check_new_map(self, name: str, w: int, h: int, *, walls: bool) -> str | None:
        """Why a new map's name or size won't do, or None."""
        if not name:
            return "A map needs a name."
        if self.map_name_taken(name):
            return f"Another map is named {name!r}."
        if why := _new_map_size_problem(w, h, walls=walls):
            return why
        if self.editor.maps_root is None:
            return "No maps folder (--maps)."
        return None

    def new_map(self) -> None:
        """New map: ask its name and size, then add it."""

        def done(r: dict | None) -> None:
            if r:
                data = new_map_data(r["name"], r["w"], r["h"], walls=r["walls"])
                self.add_map(data, self.editor.folders.new_path("map"))  # in the folder highlighted

        self.editor.push_screen(NewMapScreen(self.check_new_map), done)

    def copy_map(self) -> None:
        """The open map as "<name> copy", in a new file next to it; written on save."""
        src = self.editor.map
        if self.editor.maps_root is None:
            return self.editor.notify("No maps folder (--maps)", severity="error")
        self.editor.copy_doc(src, self.map_name_taken, self.add_map)
        return None

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self.editor.add_doc(
            "map",
            data,
            path,
            like=like,
            root=self.editor.maps_root,
            make=MapDoc,
            docs=self.editor.maps,
            select=self.select_map,
        )

    def apply_map_json(self) -> None:
        """Apply the JSON tab to the open map (one undo step)."""
        if (new := self.editor.json_object("a map")) is None:
            return
        doc = self.editor.map
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        self.mark_map_dirty()
        doc.node.set_label(("* " if doc.source.dirty else "") + doc.label)
        self.select_map(doc)
        self.editor.notify("JSON applied")

    def fights_on(self, path: Path) -> list[str]:
        """The saved fights whose fight.settings put them on this map file.

        The saved fights (folders of the logs folder) whose fight.settings put them on this map file: read only,
        for the delete's confirmation (a resume of one would fail).
        """
        if self.editor.logs_root is None or not self.editor.logs_root.is_dir():
            return []
        key, out = path.resolve(), []
        for f in sorted(self.editor.logs_root.glob(f"*/{FIGHT_SETTINGS}")):
            try:
                m = json.loads(f.read_text(encoding="utf-8")).get("map")
            except OSError, ValueError, AttributeError:
                continue
            if isinstance(m, str) and m and Path(m).resolve() == key:
                out.append(f.parent.name)
        return out

    def delete_map(self) -> None:
        """Delete the open map, once confirmed (the scenarios and saved fights on it are listed)."""
        doc = self.editor.map if self.editor.mode == "map" else None
        if doc is None:
            return self.editor.notify("Open a map to delete it", severity="warning")
        users = [s.name for s in self.editor.scenarios if self.editor.scenario_form.scenario_map(s) is doc]
        fights = self.fights_on(doc.source.path)
        more = f" Saved fights on it (they won't resume): {', '.join(fights)}." if fights else ""
        self.editor.confirm_delete(
            f"Delete the map {doc.name!r} ({doc.source.rel})?" + self.editor.used_by(users, "it") + more,
            lambda: self.editor.drop_doc(doc, self.editor.maps),
        )
        return None

    def forget_map_file(self, path: Path) -> None:
        """A map file changed or went: the next load_map() reads it again; mapview and the action lint too."""
        R.forget_map(path)
        MV.forget_layouts(path)
        B.forget_feature_tags()
