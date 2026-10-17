"""The map pane of the fight screen: the map drawn as text (map_text(), legend_text()), the window on it
(Viewport), the overview (overview_text()), the off-screen counts (offscreen()) and the widget (MapView). No
engine code here and nothing of the fight screen: fight.py re-exports all of it (F.map_text, F.MapView ...)."""

from __future__ import annotations

import json
import math
from pathlib import Path

from rich.text import Text
from textual.binding import Binding
from textual.widgets import Static

import ai as AI
import resolve as R


def standing(c: dict) -> bool:
    """Can act: HP above 0 and awake. Down (HP <= 0) and unconscious characters are skipped; dead ones are
    out for good."""
    return R.can_act(c)


# ---------------------------------------------------------------------------- the map pane

SIDE_COLORS = ("#4fc3f7", "#ef5350", "#81c784", "#ffb74d", "#ba68c8", "#4db6ac", "#f06292", "#dce775")
NO_SIDE_COLOR = "#9e9e9e"  # fighters on their own
SHADE_BG = "on #1d3a4f"  # a cell the cursor can go to (reachable, free, a way out)
CURSOR_BG = "on #3d84b8"
DEST_BG = "on #2e6b3a"  # the turn's destination
AWAY_BG = "on #6b2e6b"  # where a slipping-away action ends
ZONE_BG = "on #4a4a2a"  # a deploy zone, while placing
NARROW = 100  # under this many columns the map starts hidden (m shows it)
_LAYOUTS: dict = {}  # map path -> (rows, {glyph: name})


def label_of(name: str, names) -> str:
    """A fighter's 2-character label on the map: the first two letters of the name ("Ma"), or, when another
    fighter's would be the same, the initial and their number among those (Wolf, Wolf 2 -> "W1", "W2")."""
    def two(n):
        return n[:2].ljust(2)

    same = [n for n in names if two(n).lower() == two(name).lower()]
    if len(same) <= 1 or name not in same:
        return two(name)
    i = same.index(name) + 1
    return name[0] + (str(i) if i < 10 else chr(ord("a") + i - 10) if i < 36 else "+")


def map_layout(grid: dict) -> tuple[list, dict]:
    """The rows (glyphs) and the legend's names of a loaded map, read from its file (the engine keeps only what
    each cell is)."""
    path = grid["path"]
    if path not in _LAYOUTS:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        _LAYOUTS[path] = (list(data["rows"]), {g: e["name"] for g, e in data["legend"].items()})
    return _LAYOUTS[path]


def shown_rows(grid: dict) -> list:
    """The file's rows as the fight sees them: an unrevealed hidden cell (R.unrevealed()) is floor `.`. What the
    pane, the overview, the legend and the placement screen draw, so an unseen trap leaves no trace."""
    rows = map_layout(grid)[0]
    hidden = [c for c in grid.get("hidden_cells", ()) if R.unrevealed(grid, c)]
    if not hidden:
        return rows
    out = [list(r) for r in rows]
    for x, y in hidden:
        out[y][x] = "."
    return ["".join(r) for r in out]


HIDDEN_STYLE = "dim italic #d7b46a"  # a hidden cell in the map editor (the author sees it; the fight doesn't)


def side_color(c: dict, sides: dict | None, colors: dict) -> str:
    """The color of c's side (colors: side -> color, given out in order of appearance), grey on their own."""
    s = AI.side_of(c, sides)
    if s is None:
        return NO_SIDE_COLOR
    if s not in colors:
        colors[s] = SIDE_COLORS[len(colors) % len(SIDE_COLORS)]
    return colors[s]


OBJECT_GLYPH = "∘ "  # an object lying on a cell (no fighter there)
OBJECT_COLOR = "#c9a14a"
DEAD_STYLE = "dim strike #9e9e9e"  # a body where it fell (grey whatever the side) and its legend sample


def bodies(grid: dict, chars) -> dict:
    """{cell: c} for the dead with a `died_at` on a cell of the map that doesn't block (a reshaped map or a
    hand-edited sheet may put it elsewhere: not drawn); when two died on one cell the later one in `chars` wins."""
    out = {}
    for c in chars:
        p = R.st(c).get("died_at")
        if not R.dead(c) or not p:
            continue
        cell = tuple(p)
        feat = grid["cells"].get(cell)
        if feat is not None and not feat["blocks"]:
            out[cell] = c
    return out


def map_text(grid: dict, chars, *, sides=None, colors=None, actor=None, auto=(), shade=(), cursor=None,
             dest=None, away=None, ghost=None, objects=(), window=None, zone=(), rows=None,
             anchor=None) -> Text:
    """The map, 2 characters per cell: floor `· `, other features their glyph doubled (`##`), fighters their
    label (label_of()) in their side's color, the actor reversed, AI-played ones underlined, down and unconscious
    ones dimmed. Backgrounds: `shade` cells, the `cursor`, `dest` and `away`; an empty destination shows `[]`, an
    empty away cell `<>`, and `ghost` (the label of whoever is being placed) is drawn at the cursor. `objects`
    (the ground pool) are drawn as `∘` on their cells, under fighters; the dead on their `died_at` cell
    (bodies()) in DEAD_STYLE, under fighters and the ghost/`[]`/`<>` markers, over objects. `window` (a Viewport): only its cells are
    drawn (None: the whole map); `zone` cells (a deploy zone being placed) get a lighter background. `rows` (the
    glyph rows of a map being edited) are drawn instead of the file's (map_layout()); `anchor` (where the map
    editor's shape starts) gets DEST_BG without hiding what is on the cell. The fight's map (no `rows`) shows
    unrevealed hidden cells as floor (shown_rows()); the editor's (`rows`) draws them dimmed (HIDDEN_STYLE)."""
    colors = {} if colors is None else colors
    author = rows is not None
    if rows is None:
        rows = shown_rows(grid)
    names = [c["name"] for c in chars]
    at = {R.position(c): c for c in chars if R.on_grid(c)}
    lying = {tuple(o["at"]) for o in objects if o.get("at")}
    dead_at = bodies(grid, chars)
    out = Text(no_wrap=True, end="")
    xs, ys = (range(grid["w"]), range(grid["h"])) if window is None else window.spans()
    for y in ys:
        if y != ys.start:
            out.append("\n")
        for x in xs:
            cell = (x, y)
            bg = (CURSOR_BG if cell == cursor else DEST_BG if cell == dest or cell == anchor else AWAY_BG if cell == away
                  else ZONE_BG if cell in zone else SHADE_BG if cell in shade else "")
            c = at.get(cell)
            if c is not None:
                col = side_color(c, sides, colors)
                style = f"dim {col}" if not standing(c) else f"bold {col}"
                if c is actor:
                    style += " reverse"
                if c["name"] in auto:
                    style += " underline"
                text = label_of(c["name"], names)
            elif cell == cursor and ghost:
                text, style = ghost, "bold italic"
            elif cell == dest:
                text, style = "[]", "bold"
            elif cell == away:
                text, style = "<>", "bold"
            elif cell in dead_at:
                text, style = label_of(dead_at[cell]["name"], names), DEAD_STYLE
            elif cell in lying:
                text, style = OBJECT_GLYPH, OBJECT_COLOR
            else:
                g = rows[y][x]
                feat = grid["cells"][cell]
                if g == ".":
                    text, style = "· ", "#5f6b73"
                elif author and feat.get("hidden"):
                    text, style = g * 2, HIDDEN_STYLE
                else:
                    text, style = g * 2, "#8a8a8a" if feat["blocks"] else "#d7b46a"
            out.append(text, style=f"{style} {bg}".strip())
    return out


def terrain_mark(kind: dict) -> str:
    """What a legend item says of a feature's cost: " (climb 3)" for a crossable one, " (slow 2)" for a slow one."""
    if kind.get("cross"):
        return f" (climb {kind['cost']})"
    return f" (slow {kind['cost']})" if kind.get("cost", 1) > 1 else ""


def legend_text(grid: dict, chars, sides, colors: dict, width: int, objects=(), rows=None, names=None,
                max_lines: int | None = None) -> Text:
    """Under the map: the features it has (glyph and name, a slow or crossable one with its cost: terrain_mark()),
    objects on the ground, the sides' colors and, last,
    `dead` when a body is drawn somewhere on the map (bodies()), wrapped to `width`. `rows` and `names` ({glyph:
    name}, a map being edited) replace the file's (map_layout()). `max_lines`: at most that many lines, the last
    one ending with `…` when items were left out (the items keep their order, so the last ones are the ones cut).
    The fight's legend (no `rows`) has no item for a glyph whose cells are all unrevealed hidden ones (shown_rows()),
    and names a spent trap by its spent name (R.shown_entry())."""
    fight = rows is None
    if rows is None or names is None:
        file_rows, file_names = map_layout(grid)
        rows = shown_rows(grid) if rows is None else rows
        names = file_names if names is None else names
    legend = names
    seen = {g for row in rows for g in row}
    items = []
    for g, name in legend.items():
        if g != "." and g in seen:
            cell = next((x, y) for y, row in enumerate(rows) for x, h in enumerate(row) if h == g)
            kind = grid["cells"][cell]
            if fight and grid.get("traps"):
                name = R.shown_entry(grid, cell)["name"]
            items.append(Text.assemble((g * 2, "#8a8a8a" if kind["blocks"] else "#d7b46a"),
                                       " " + name + terrain_mark(kind)))
    if any(o.get("at") for o in objects):
        items.append(Text.assemble((OBJECT_GLYPH, OBJECT_COLOR), "object"))
    groups: dict = {}
    for c in chars:
        if not R.dead(c):
            s = AI.side_of(c, sides)
            groups.setdefault(s, side_color(c, sides, colors))
    for s, col in groups.items():
        label = "on their own" if s is None else s.removeprefix("pack:") + (" pack" if s.startswith("pack:") else "")
        items.append(Text.assemble(("■ ", col), label))
    if bodies(grid, chars):
        items.append(Text.assemble(("Xx", DEAD_STYLE), " dead"))
    lines: list[list[Text]] = []
    line = 0
    for it in items:
        n = len(it.plain)
        if not lines or (line and line + 2 + n > width):
            lines.append([])
            line = 0
        elif line:
            line += 2
        lines[-1].append(it)
        line += n
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max(0, max_lines)]
        if lines:
            last = lines[-1]
            while last and sum(len(i.plain) for i in last) + 2 * len(last) + 1 > width:
                last.pop()  # room for the "…" (after a two-space gap)
    else:
        max_lines = None  # nothing left out
    out = Text(end="")
    for i, items_ in enumerate(lines):
        if i:
            out.append("\n")
        for j, it in enumerate(items_):
            if j:
                out.append("  ")
            out.append_text(it)
        if max_lines is not None and i == len(lines) - 1:
            out.append("  …" if items_ else "…", style="dim")
    return out


# ---------------------------------------------------------------------------- the window

MARGIN = 2  # the cursor keeps this many cells between itself and the window's edges (while the map allows)
PAN = 4  # cells a pan key moves the window
WHEEL = 3  # rows (shift: columns) a mouse wheel notch moves it


class Viewport:
    """A window of whole cells on a map: the top-left cell `x0, y0`, `cols` x `rows` cells, always inside the
    `w` x `h` map. No Textual here: the map pane (MapView) keeps one and draws only its cells."""

    def __init__(self, x0: int = 0, y0: int = 0, cols: int = 1, rows: int = 1, w: int | None = None,
                 h: int | None = None):
        self.x0, self.y0, self.cols, self.rows = x0, y0, cols, rows
        self.w = cols if w is None else w
        self.h = rows if h is None else h
        self.clamp()

    def __repr__(self) -> str:
        return f"Viewport({self.x0}, {self.y0}, {self.cols}, {self.rows}, w={self.w}, h={self.h})"

    def __eq__(self, other) -> bool:
        return isinstance(other, Viewport) and self.key() == other.key()

    def key(self) -> tuple:
        return (self.x0, self.y0, self.cols, self.rows, self.w, self.h)

    @classmethod
    def whole(cls, grid: dict) -> "Viewport":
        return cls(0, 0, grid["w"], grid["h"], grid["w"], grid["h"])

    def fit(self, grid: dict, cols: int, rows: int) -> "Viewport":
        """At most `cols` x `rows` cells of the map (a map that fits is shown whole, from 0,0), keeping the top-left
        corner where it can."""
        self.w, self.h = grid["w"], grid["h"]
        self.cols, self.rows = max(1, min(cols, self.w)), max(1, min(rows, self.h))
        return self.clamp()

    @property
    def is_whole(self) -> bool:
        return self.cols >= self.w and self.rows >= self.h

    def clamp(self) -> "Viewport":
        self.x0 = max(0, min(self.x0, self.w - self.cols))
        self.y0 = max(0, min(self.y0, self.h - self.rows))
        return self

    def centre(self) -> tuple:
        return (self.x0 + self.cols // 2, self.y0 + self.rows // 2)

    def centre_on(self, cell) -> "Viewport":
        self.x0, self.y0 = cell[0] - self.cols // 2, cell[1] - self.rows // 2
        return self.clamp()

    def reveal(self, cell, margin: int = MARGIN) -> bool:
        """The smallest scroll that leaves at least `margin` cells between `cell` and every edge (less when the window
        is too small for it; the map's edges stop it). True when the window moved."""
        before = (self.x0, self.y0)
        for axis, size in ((0, self.cols), (1, self.rows)):
            m = max(0, min(margin, (size - 1) // 2))
            v, o = cell[axis], self.x0 if axis == 0 else self.y0
            if v < o + m:
                o = v - m
            elif v > o + size - 1 - m:
                o = v - (size - 1 - m)
            if axis == 0:
                self.x0 = o
            else:
                self.y0 = o
        self.clamp()
        return (self.x0, self.y0) != before

    def pan(self, dx: int, dy: int) -> bool:
        """Move the window (clamped to the map). True when it moved."""
        before = (self.x0, self.y0)
        self.x0 += dx
        self.y0 += dy
        self.clamp()
        return (self.x0, self.y0) != before

    def contains(self, cell) -> bool:
        return cell is not None and self.x0 <= cell[0] < self.x0 + self.cols and self.y0 <= cell[1] < self.y0 + self.rows

    def spans(self) -> tuple[range, range]:
        return range(self.x0, self.x0 + self.cols), range(self.y0, self.y0 + self.rows)

    def cells(self):
        xs, ys = self.spans()
        return [(x, y) for y in ys for x in xs]

    def to_cell(self, col: int, row: int) -> tuple:
        """The map cell at the window's `col`-th cell column and `row`-th row."""
        return (self.x0 + col, self.y0 + row)

    def from_cell(self, cell) -> tuple:
        return (cell[0] - self.x0, cell[1] - self.y0)


# ---------------------------------------------------------------------------- off screen

ARROWS = {(-1, 0): "←", (-1, -1): "↖", (0, -1): "↑", (1, -1): "↗", (1, 0): "→", (1, 1): "↘", (0, 1): "↓",
          (-1, 1): "↙"}


def offscreen(window: Viewport | None, chars, sides=None, actor=None) -> dict:
    """The living fighters outside the window (the actor left out: the pane's subtitle names them), by direction:
    {arrow: {side: count}}, the arrows in compass order from west, the sides in order of appearance. Empty when
    everyone is inside."""
    out: dict = {}
    if window is None:
        return out
    x1, y1 = window.x0 + window.cols, window.y0 + window.rows
    for c in chars:
        if c is actor or R.dead(c) or not R.on_grid(c):
            continue
        x, y = R.position(c)
        d = (-1 if x < window.x0 else 1 if x >= x1 else 0, -1 if y < window.y0 else 1 if y >= y1 else 0)
        if d == (0, 0):
            continue
        side = AI.side_of(c, sides)
        out.setdefault(ARROWS[d], {}).setdefault(side, 0)
        out[ARROWS[d]][side] += 1
    order = list(ARROWS.values())
    return {a: out[a] for a in sorted(out, key=order.index)}


def offscreen_text(counts: dict, colors: dict, width: int | None = None) -> Text:
    """`off screen: ← 3 ■ 1 ■  ↗ 2 ■`: per direction, a count and a square in the side's color (colors: side ->
    color, as side_color() gives them out; None = on their own). `width`: cut to it, ending with `…`."""
    out = Text(end="")
    if not counts:
        return out
    out.append("off screen:", style="dim")
    for arrow, by_side in counts.items():
        out.append(f"  {arrow}", style="bold")
        for side, n in by_side.items():
            out.append(f" {n} ")
            out.append("■", style=NO_SIDE_COLOR if side is None else colors.get(side, NO_SIDE_COLOR))
    if width is not None and len(out.plain) > width:
        out.truncate(max(1, width), overflow="ellipsis")
    return out


def framed(text: Text, px: int, py: int, rows: int) -> Text:
    """`text` (the map's lines) moved `px` characters right and `py` lines down, padded with blank lines to exactly
    `rows` lines (a map smaller than the pane's window, centred in its frame)."""
    lines = list(text.split("\n", allow_blank=True)) if text.plain else []
    body = [Text("") for _ in range(py)] + [Text(" " * px) + line if px else line for line in lines]
    body += [Text("") for _ in range(rows - len(body))]
    return Text("\n", end="").join(body[:max(rows, 0)])


# ---------------------------------------------------------------------------- the overview

OV_FLOOR = "#262b30"
OV_BLOCK = "#7a7a7a"  # walls and other blocking features
OV_FEATURE = "#c08a2e"  # exits and other features you can stand on
OV_ACTOR = "#ffffff"
OV_CURSOR = "#ffd54f"
OV_TOP = "▀"


def overview_scale(grid: dict, cols: int, rows: int) -> int:
    """The smallest s with the whole map in `cols` x `rows` characters, one character standing for s cells across
    and 2s down (s = 1: one cell per column, two per row)."""
    s = 1
    while (math.ceil(grid["w"] / s) > cols or math.ceil(grid["h"] / (2 * s)) > rows) and s < max(grid["w"],
                                                                                              grid["h"]):
        s += 1
    return s


def _mix(col: str, other: str, share: float) -> str:
    a = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * share):02x}" for x, y in zip(a, b))


def overview_text(grid: dict, chars, *, sides=None, colors=None, actor=None, window: Viewport | None = None,
                  cursor=None, cols: int | None = None, rows: int | None = None,
                  glyph_rows=None) -> tuple[Text, int]:
    """The whole map in half blocks: each character is two map rows (`▀`, its color the upper cell's, its background
    the lower one's), one cell per column; when that doesn't fit `cols` x `rows` characters, one character stands
    for a block of s x 2s cells (overview_scale()), colored by what matters most in it: the actor (white), a fighter
    (their side's color, dimmed when down), a feature (blocking grey, others amber), the floor. The window's border
    cells are drawn lighter, the character holding `cursor` as a yellow ◆. `glyph_rows`: the rows of a map being
    edited instead of the file's. Returns (text, s)."""
    colors = {} if colors is None else colors
    w, h = grid["w"], grid["h"]
    s = overview_scale(grid, cols or w, rows or math.ceil(h / 2))
    paint: dict = {}  # cell -> (priority, color)
    glyphs = shown_rows(grid) if glyph_rows is None else glyph_rows
    for cell, feat in grid["cells"].items():  # a hidden cell never blocks: its glyph (shown_rows()) decides
        if feat["blocks"]:
            paint[cell] = (1, OV_BLOCK)
        elif glyphs[cell[1]][cell[0]] != ".":
            paint[cell] = (1, OV_FEATURE)
    for c in chars:
        if R.dead(c) or not R.on_grid(c):
            continue
        col = side_color(c, sides, colors)
        if c is actor:
            paint[R.position(c)] = (3, OV_ACTOR)
        else:
            paint[R.position(c)] = (2, col if standing(c) else _mix(col, OV_FLOOR, 0.55))
    border: set = set()
    if window is not None and not window.is_whole:
        xs, ys = window.spans()
        border = {(x, y) for x in xs for y in (ys.start, ys.stop - 1)} | {(x, y) for y in ys for x in
                                                                         (xs.start, xs.stop - 1)}

    def block(bx: int, by: int):
        """The color of the s x s block whose top-left cell is (bx, by); None when it is off the map."""
        if bx >= w or by >= h:
            return None
        best, edge = (0, OV_FLOOR), False
        for y in range(by, min(by + s, h)):
            for x in range(bx, min(bx + s, w)):
                p = paint.get((x, y))
                if p is not None and p[0] > best[0]:
                    best = p
                edge = edge or (x, y) in border
        return _mix(best[1], "#ffffff", 0.4) if edge else best[1]

    cur = None if cursor is None else (cursor[0] // s, cursor[1] // (2 * s))
    out = Text(no_wrap=True, end="")
    for r in range(math.ceil(h / (2 * s))):
        if r:
            out.append("\n")
        for i in range(math.ceil(w / s)):
            top, bottom = block(i * s, 2 * r * s), block(i * s, (2 * r + 1) * s)
            if (i, r) == cur:
                out.append("◆", style=f"bold {OV_CURSOR}" + (f" on {bottom or top}"))
            else:
                out.append(OV_TOP, style=top + (f" on {bottom}" if bottom else ""))
    return out, s


def overview_cell(s: int, col: int, row: int) -> tuple:
    """The map cell in the middle of the overview's character at (col, row) (scale s)."""
    return (col * s + s // 2, row * 2 * s + s)


# ---------------------------------------------------------------------------- the widget

class MapView(Static, can_focus=True):
    """The map with a cursor, seen through a window (`window`, a Viewport; None = the whole map). Its owner (the
    fight screen, the placement screen) draws it and sets `grid`, `shade` (the cells the cursor may go to) and the
    callbacks: `redraw()`, `pick(cell)` (Enter or a click on a shaded cell), `clear()` (Esc), `blurred()`,
    `actor_cell()` (where `c` recentres; None: the cursor), `fighter_cells()` (the cells `[` and `]` go through, in
    initiative order) and `on_z` (None: `z` toggles the overview). The widget moves the window itself: the cursor
    keeps it around it (Viewport.reveal()), H J K L / shift+arrows pan, PgUp/PgDn page, the wheel scrolls, and any
    of those (and the jumps) turn `follow` off; `c` turns it on. In the overview (`overview`) the arrows move
    `ov_cursor`, Enter or a click centre the detail view there, `z` or Esc come back."""

    HELP_GROUP = "Map"  # the fight screen's keys screen lists these under Map, "on the focused map"
    BINDINGS = [
        # the arrows first, then the letters (the keys screen shows one row in this order)
        *(Binding(keys[i], f"step({dx},{dy})", "Move the cursor (overview: move the window)", show=False)
          for i in (0, 1)
          for keys, dx, dy in ((("left", "h"), -1, 0), (("right", "l"), 1, 0), (("up", "k"), 0, -1),
                               (("down", "j"), 0, 1))),
        *(Binding(keys[i], f"pan({dx},{dy})", "Pan the window", show=False)
          for i in (0, 1)
          for keys, dx, dy in ((("shift+left", "H"), -PAN, 0), (("shift+right", "L"), PAN, 0),
                               (("shift+up", "K"), 0, -PAN), (("shift+down", "J"), 0, PAN))),
        Binding("pageup", "page(-1)", "Page up", show=False),
        Binding("pagedown", "page(1)", "Page down", show=False),
        Binding("enter", "pick", "Go there"),
        Binding("escape", "clear", "Stay"),
        Binding("c", "recentre", "Recentre"),
        Binding("left_square_bracket", "jump(-1)", "Previous fighter", show=False),
        Binding("right_square_bracket", "jump(1)", "Next fighter", show=False),
        Binding("z", "z", "Overview"),
    ]

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.grid: dict | None = None
        self.window: Viewport | None = None
        self.budget: tuple | None = None  # (columns, rows) of text the overview may take
        self.frame: tuple | None = None  # (cols, rows) cells of a fixed pane (the fight screen); None: as big as needed
        self.pad: tuple = (0, 0)  # characters and lines before the map's first cell (a small map centred in the frame)
        self.shade: set = set()
        self.cursor: tuple | None = None
        self.home: tuple | None = None  # where the cursor goes when the map gets the focus
        self.follow = True  # the window centres on the actor at the start of AI turns too
        self.overview = False
        self.ov_cursor: tuple | None = None
        self.ov_saved: tuple | None = None  # the window's corner when the overview opened
        self.ov_scale = 1
        self.jumped: int | None = None  # the fighter `[` / `]` last went to (index in fighter_cells())
        self.redraw = lambda: None
        self.pick = lambda cell: None
        self.clear = lambda: None
        self.blurred = lambda: None
        self.actor_cell = lambda: None
        self.fighter_cells = lambda: []
        self.on_z = None

    def reveal(self, cell) -> None:
        if self.window is not None and cell is not None:
            self.window.reveal(cell)

    def on_focus(self) -> None:
        if self.cursor not in self.shade:
            self.cursor = self.home if self.home in self.shade else next(iter(sorted(self.shade)), None)
        self.reveal(self.cursor)
        self.redraw()

    def on_blur(self) -> None:
        self.cursor = None
        self.overview = False
        self.blurred()
        self.redraw()

    def action_step(self, dx: int, dy: int) -> None:
        """Move the cursor to the next shaded cell that way (along the row or column); none: it stays. The window
        follows the cursor. In the overview: move the overview's cursor by one character."""
        if self.grid is None:
            return
        if self.overview:
            x, y = self.ov_cursor or (0, 0)
            s = self.ov_scale
            self.ov_cursor = (max(0, min(self.grid["w"] - 1, x + dx * s)),
                              max(0, min(self.grid["h"] - 1, y + dy * 2 * s)))
            if self.window is not None:  # the window moves with it (Esc or z puts it back)
                self.window.centre_on(self.ov_cursor)
            return self.redraw()
        if self.cursor is None:
            return
        x, y = self.cursor
        for i in range(1, max(self.grid["w"], self.grid["h"])):
            n = (x + dx * i, y + dy * i)
            if n not in self.grid["cells"]:
                break
            if n in self.shade:
                self.cursor = n
                break
        self.reveal(self.cursor)
        self.redraw()

    def action_pan(self, dx: int, dy: int) -> None:
        if self.window is None:
            return
        self.window.pan(dx, dy)
        self.follow = False
        self.redraw()

    def action_page(self, direction: int) -> None:
        if self.window is not None:
            self.action_pan(0, direction * self.window.rows)

    def action_recentre(self) -> None:
        """c: the window back on the actor (the cursor when there is none), following them again."""
        cell = self.actor_cell() or self.cursor
        if self.window is not None and cell is not None:
            self.window.centre_on(cell)
        self.follow, self.overview = True, False
        self.redraw()

    def action_jump(self, step: int) -> None:
        """[ / ]: centre the previous / next fighter (initiative order, starting from the actor)."""
        cells = self.fighter_cells()
        if not cells or self.window is None:
            return
        if self.jumped is None or self.jumped >= len(cells):
            here = self.actor_cell()
            self.jumped = cells.index(here) if here in cells else (-1 if step > 0 else 0)
        self.jumped = (self.jumped + step) % len(cells)
        self.window.centre_on(cells[self.jumped])
        self.follow, self.overview = False, False
        self.redraw()

    def action_z(self) -> None:
        if self.on_z is not None:
            return self.on_z()
        if self.overview:
            return self.leave_overview()
        self.overview = True
        self.ov_saved = None if self.window is None else (self.window.x0, self.window.y0)
        self.ov_cursor = self.window.centre() if self.window is not None else (0, 0)
        self.redraw()

    def leave_overview(self) -> None:
        """z or Esc in the overview: back to the detail view, the window where it was before."""
        self.overview = False
        if self.window is not None and self.ov_saved is not None:
            self.window.x0, self.window.y0 = self.ov_saved
            self.window.clamp()
        self.redraw()

    def jump_to(self, cell) -> None:
        """Leave the overview with the detail view centred on `cell` (following off)."""
        if self.window is not None:
            self.window.centre_on(cell)
        self.overview, self.follow = False, False
        self.redraw()

    def action_pick(self) -> None:
        if self.overview:
            return self.jump_to(self.ov_cursor or (0, 0))
        if self.cursor in self.shade:
            self.pick(self.cursor)

    def action_clear(self) -> None:
        if self.overview:
            return self.leave_overview()
        self.clear()

    def cell_at(self, ev) -> tuple | None:
        """The map cell under a mouse event (from the content region, borders and padding left out), through the
        window's offset; in the overview, the cell in the middle of the character's block."""
        off = ev.get_content_offset(self)
        if off is None or self.grid is None:
            return None
        if self.overview:
            cell = overview_cell(self.ov_scale, off.x, off.y)
        elif self.window is not None:
            x, y = off.x - self.pad[0], off.y - self.pad[1]
            if x < 0 or y < 0 or x // 2 >= self.window.cols or y >= self.window.rows:
                return None  # the padding round a centred map, or under it
            cell = self.window.to_cell(x // 2, y)
        else:
            cell = (off.x // 2, off.y)
        return cell if cell in self.grid["cells"] else None

    def on_click(self, ev) -> None:
        cell = self.cell_at(ev)
        if cell is None:
            return
        if self.overview:
            return self.jump_to(cell)
        if cell in self.shade:
            self.cursor = cell
            self.pick(cell)

    def scroll_by(self, ev, step: int) -> None:
        ev.stop()
        if self.window is None:
            return
        self.window.pan(step, 0) if ev.shift else self.window.pan(0, step)
        self.follow = False
        self.redraw()

    def on_mouse_scroll_down(self, ev) -> None:
        self.scroll_by(ev, WHEEL)

    def on_mouse_scroll_up(self, ev) -> None:
        self.scroll_by(ev, -WHEEL)
