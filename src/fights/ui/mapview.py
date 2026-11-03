"""The map pane of the fight screen: the map as text, its window, the overview and the widget.

The map pane of the fight screen: the map drawn as text (map_text(), legend_text()), the window on it (Viewport), the
overview (overview_text()), the off-screen counts (offscreen()) and the widget (MapView). No engine code here and
nothing of the fight screen: fight.py re-exports all of it (F.map_text, F.MapView ...).
"""

from __future__ import annotations

import json
import math
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, NamedTuple

from rich.style import Style
from rich.text import Text
from textual.binding import Binding, BindingType
from textual.widgets import Static

from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.tilesets import TILES_PATH, TILESETS, load_tileset, tile_name  # re-exported

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Sequence

    from textual import events


def standing(c: dict) -> bool:
    """Can act: HP above 0 and awake.

    Down (HP <= 0) and unconscious characters are skipped; dead ones are out for good.
    """
    return R.can_act(c)


# ---------------------------------------------------------------------------- the map pane

# Okabe-Ito based (told apart with the common colour-vision deficiencies), brightened for a dark terminal: sky blue,
# vermilion, bluish green, orange, reddish purple, yellow, blue, then the old extras. A tileset may override it.
SIDE_COLORS = (
    "#56b4e9",
    "#e8743b",
    "#1fbf8f",
    "#e69f00",
    "#cc79a7",
    "#f0e442",
    "#4a90d9",
    "#4db6ac",
    "#f06292",
    "#dce775",
)
NO_SIDE_COLOR = "#9e9e9e"  # fighters on their own
SHADE_BG = "on #1d3a4f"  # a cell the cursor can go to (reachable, free, a way out)
CURSOR_BG = "on #3d84b8"
DEST_BG = "on #2e6b3a"  # the turn's destination
AWAY_BG = "on #6b2e6b"  # where a slipping-away action ends
ZONE_BG = "on #4a4a2a"  # a deploy zone, while placing
NARROW = 100  # under this many columns the map starts hidden (m shows it)
_LAYOUTS: dict = {}  # map path -> (rows, {glyph: name})
LABEL_DIGITS = 10  # a label's number: 1-9 as a digit, then a-z ...
LABEL_MAX = 36  # ... up to 35, then "+"


def label_of(name: str, names: Iterable[str]) -> str:
    """A fighter's 2-character label on the map ("Ma"; "W1", "W2" when two would be the same).

    A fighter's 2-character label on the map: the first two letters of the name ("Ma"), or, when another fighter's would
    be the same, the initial and their number among those (Wolf 1, Wolf 2 -> "W1", "W2").
    """

    def two(n: str) -> str:
        return n[:2].ljust(2)

    same = [n for n in names if two(n).lower() == two(name).lower()]
    if len(same) <= 1 or name not in same:
        return two(name)
    i = same.index(name) + 1
    return name[0] + (str(i) if i < LABEL_DIGITS else chr(ord("a") + i - LABEL_DIGITS) if i < LABEL_MAX else "+")


SEPARATOR = " "  # the glyph of the row between two levels (no cell: drawn as the space outside the map)


def map_layout(grid: dict) -> tuple[list, dict]:
    """The rows (glyphs) and the legend's names of a loaded map, read from its file.

    The rows (glyphs) and the legend's names of a loaded map, read from its file (the engine keeps only what each cell
    is).
    """
    path = grid["path"]
    if path not in _LAYOUTS:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        rows = list(data["rows"])
        for lv in data.get("levels") or []:  # the levels drawn one under the other (the engine's stacked bands)
            rows += [SEPARATOR * len(rows[0]), *lv["rows"]]
        _LAYOUTS[path] = (rows, {g: e["name"] for g, e in data["legend"].items()})
    return _LAYOUTS[path]


def forget_layouts(path: Path) -> None:
    """Drop the cached rows and legend names of a map file (it changed or went): the next drawing reads it again."""
    key = str(path.resolve())
    for k in [k for k in _LAYOUTS if str(Path(k).resolve()) == key]:
        del _LAYOUTS[k]


def shown_rows(grid: dict) -> list:
    """The file's rows as the fight sees them: an unrevealed hidden cell (R.unrevealed()) is floor `.`.

    What the pane, the overview, the legend and the placement screen draw, so an unseen trap leaves no trace.
    """
    rows = map_layout(grid)[0]
    hidden = [c for c in grid.get("hidden_cells", ()) if R.unrevealed(grid, c)]
    if not hidden:
        return rows
    out = [list(r) for r in rows]
    for x, y in hidden:
        out[y][x] = "."
    return ["".join(r) for r in out]


HIDDEN_STYLE = "dim italic #d7b46a"  # a hidden cell in the map editor (the author sees it; the fight doesn't)


def side_color(c: dict, sides: dict | None, colors: dict, palette: Sequence[str] | None = None) -> str:
    """The color of c's side, given out in order of appearance from `palette`; grey on their own.

    The color of c's side (colors: side -> color, given out in order of appearance from `palette`, default SIDE_COLORS;
    a tileset's `sides` through palette_of()), grey on their own.
    """
    s = AI.side_of(c, sides)
    if s is None:
        return NO_SIDE_COLOR
    if s not in colors:
        palette = palette or SIDE_COLORS
        colors[s] = palette[len(colors) % len(palette)]
    return colors[s]


OBJECT_GLYPH = "∘ "  # an object lying on a cell (no fighter there): the ascii tileset's object rule
OBJECT_COLOR = "#c9a14a"
DEAD_STYLE = "dim strike #9e9e9e"  # a body where it fell (grey whatever the side) and its legend sample


# ---------------------------------------------------------------------------- tiles


def palette_of(tileset: str | dict | None) -> tuple:
    """The side colours a tileset gives out (its `sides`, else SIDE_COLORS)."""
    return tuple(load_tileset(tileset).get("sides") or SIDE_COLORS)


def tile_of(
    grid: dict, cell: Sequence[int], tileset: str | dict | None = None, glyph: str | None = None, *, shown: bool = True
) -> tuple[str, dict]:
    """(name, tile) for a cell: what it looks like, through tile_name().

    (name, tile) for a cell: what it looks like (R.shown_entry(): an unrevealed hidden cell is the floor, so it draws
    exactly as one) through tile_name(). `glyph` is the cell's glyph as drawn (default: shown_rows()); `.` is the floor.
    `shown=False` (the map editor) takes the cell's own entry.
    """
    ts = load_tileset(tileset)
    cell = tuple(cell)
    e = R.shown_entry(grid, cell) if shown else grid["cells"][cell]
    if glyph is None:
        glyph = (shown_rows(grid) if shown else map_layout(grid)[0])[cell[1]][cell[0]]
    floor = glyph == "." or (shown and R.unrevealed(grid, cell))
    name = tile_name(ts, e, floor=floor)
    return name, ts["tiles"][name]


def _colour(v: str | None) -> str | None:
    return None if v in (None, "default") else v


# a joined tile's characters by line style: the 4-neighbour mask (N, E, S, W) -> its first character (the
# second continues east, join_glyph()); the order of the strings: none, E W, N S, E S, S W, N E, N W, N E S, N S W,
# E S W, N E W, all, N alone, S alone, E alone, W alone
JOIN_MASKS = (
    (0, 0, 0, 0),
    (0, 1, 0, 1),
    (1, 0, 1, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 1),
    (1, 1, 0, 0),
    (1, 0, 0, 1),
    (1, 1, 1, 0),
    (1, 0, 1, 1),
    (0, 1, 1, 1),
    (1, 1, 0, 1),
    (1, 1, 1, 1),
    (1, 0, 0, 0),
    (0, 0, 1, 0),
    (0, 1, 0, 0),
    (0, 0, 0, 1),
)
LINES = {"double": "■═║╔╗╚╝╠╣╦╩╬║║══", "single": "▪─│┌┐└┘├┤┬┴┼││──", "heavy": "■━┃┏┓┗┛┣┫┳┻╋┃┃━━"}
JOIN_CHARS = {style: dict(zip(JOIN_MASKS, chars, strict=False)) for style, chars in LINES.items()}


def join_glyph(mask: tuple, lines: str = "double") -> str:
    """The 2 characters of a joined tile with neighbours `mask` (N, E, S, W joined) in a line style.

    The 2 characters of a joined tile with neighbours `mask` (N, E, S, W joined) in a line style (`double` walls,
    `single`, `heavy`): the horizontal line second when E joins, else a space.
    """
    chars = JOIN_CHARS[lines]
    return chars[mask] + (chars[(0, 1, 0, 1)] if mask[1] else " ")


def variant_of(tile: dict, grid: dict, cell: tuple[int, int]) -> str | None:
    """A tile's variant for the cell: stable across draws and runs.

    A tile's variant for the cell: stable across draws and runs (a hash of the map's name and the cell, not Python's
    hash(), which changes per run).
    """
    v = tile.get("variants")
    if not v:
        return None
    h = zlib.crc32(f"{grid['name']}:{cell[0]},{cell[1]}".encode())
    h = ((h ^ (h >> 16)) * 0x45D9F3B) & 0xFFFFFFFF  # crc32 is linear: mixed, so neighbours don't make stripes
    return v[(h ^ (h >> 16)) % len(v)]


def tile_look(
    grid: dict, cell: tuple[int, int], tile: dict, glyph: str, tile_at: Callable[[tuple[int, int]], dict | None]
) -> tuple[str, str | None, str | None]:
    """(text, fg, bg) of a tile on a cell, texture included.

    (text, fg, bg) of a tile on a cell, texture included: the joined lines (`tile_at(cell)`: the neighbour's tile, None
    off the map), else a variant, else the tile's glyph, else the map's glyph doubled; the checker background on odd
    cells.
    """
    if g := tile.get("join"):
        x, y = cell
        mask = tuple(
            int((t := tile_at(n)) is not None and t.get("join") == g)
            for n in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y))
        )
        text = join_glyph(mask, tile.get("lines") or "double")
    else:
        text = variant_of(tile, grid, cell) or tile.get("glyph") or glyph * 2
    bg = _colour(tile.get("bg"))
    if tile.get("checker") and (cell[0] + cell[1]) % 2:
        bg = _colour(tile["checker"])
    return text, _colour(tile.get("fg")), bg


def object_rule(tileset: str | dict | None, obj: dict) -> dict:
    """The first of the tileset's object rules whose tags the object all has."""
    tags = set(obj.get("tags") or ())
    return next(r for r in load_tileset(tileset)["objects"] if set(r.get("tags") or ()) <= tags)


def tile_sample(tile: dict, glyph: str) -> Text:
    """A tile as the legend shows it: a joined one as a straight line, else its glyph (or the map's doubled)."""
    if tile.get("join"):
        text = join_glyph((0, 1, 0, 1), tile.get("lines") or "double")
    else:
        text = tile.get("glyph") or glyph * 2
    fg, bg = _colour(tile.get("fg")), _colour(tile.get("bg"))
    return Text(text, style=" ".join(x for x in (fg, f"on {bg}" if bg else None) if x))


def bodies(grid: dict, chars: Iterable[dict]) -> dict:
    """{cell: c} for the dead with a `died_at` on a cell of the map that doesn't block.

    {cell: c} for the dead with a `died_at` on a cell of the map that doesn't block (a reshaped map or a hand-edited
    sheet may put it elsewhere: not drawn); when two died on one cell the later one in `chars` wins.
    """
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


HEAT = ("", "#3a3320", "#4a3a1c", "#5a4118", "#6a4614", "#7a4810", "#8a460c", "#9a4008", "#aa3604", "#ba2800")
RISK_STEP = 10  # a risk digit's chance, in percent (rest.RISK_STEP)


def heat_overlay(grid: dict, rows: list[str] | None = None) -> Callable[[tuple[int, int]], str | None] | None:
    """An overworld map's risk as a map_text() overlay: a cell with risk tinted, warmer for a higher digit (none: 0).

    `rows`: the risk rows to draw (the editor's, being painted), else the grid's `risk`; None without any.
    """
    risk = rows if rows is not None else grid.get("risk")
    if not risk:
        return None

    def tint(cell: tuple[int, int]) -> str | None:
        x, y = cell
        if not (0 <= y < len(risk) and 0 <= x < len(risk[y])) or not risk[y][x].isdigit() or risk[y][x] == "0":
            return None
        return f"on {HEAT[int(risk[y][x])]}"

    return tint


def map_text(
    grid: dict,
    chars: Sequence[dict],
    *,
    sides: dict | None = None,
    colors: dict | None = None,
    actor: dict | None = None,
    auto: Collection[str] = (),
    shade: Collection[tuple[int, int]] = (),
    cursor: tuple[int, int] | None = None,
    dest: tuple[int, int] | None = None,
    away: tuple[int, int] | None = None,
    ghost: str | None = None,
    objects: Iterable[dict] = (),
    window: Viewport | None = None,
    zone: Collection[tuple[int, int]] = (),
    rows: list[str] | None = None,
    anchor: tuple[int, int] | None = None,
    tileset: str | dict | None = None,
    overlay: Callable[[tuple[int, int]], Look | Style | str | None] | None = None,
    marks: dict | None = None,
    frame: Frame | None = None,
    callouts: list[Callout] | None = None,
) -> Text:
    """The map, 2 characters per cell, each composed by draw_cell().

    The map, 2 characters per cell, each composed by draw_cell(): the cell's tile (tile_of(); `tileset`, None = ascii:
    floor `· `, features their glyph doubled), its texture, `overlay` (a function cell -> style or None: a background
    tint, `dim`), the selection backgrounds (`shade` cells, the `cursor`, `dest`, `away`, `zone` cells of a deploy zone
    being placed, `anchor` where the map editor's shape starts), then the content: fighters their label (label_of()) in
    their side's color (the tileset's palette), the actor reversed, AI-played ones underlined, down and unconscious ones
    dimmed; an empty destination `[]`, an empty away cell `<>`, `ghost` (the label of whoever is being placed) at the
    cursor; the dead on their `died_at` cell (bodies()) in DEAD_STYLE, under fighters and markers, over `objects` (the
    ground pool, drawn by the tileset's object rules). `window` (a Viewport): only its cells are drawn (None: the whole
    map). `rows` (the glyph rows of a map being edited) are drawn instead of the file's (map_layout()). The fight's map
    (no `rows`) shows unrevealed hidden cells as floor (shown_rows(), R.shown_entry()); the editor's (`rows`) draws them
    dimmed (HIDDEN_STYLE). The fight's map also draws: the map's lights (light_map(), over the tile, under the overlay)
    and, on a dark map, the cells no light reaches (R.lit_cells()) darker by UNLIT_SHARE;
    a living fighter's label faded toward grey as their HP falls (fade()) and, on a cell no selection is on, a marker
    background for one bleeding or held (marker()); `marks` ({cell: (text, style)}: a path, a line, a push's arrow,
    preview_marks()) on cells with no content. `frame` (a Frame of an Animation, while it plays): the fighters it names
    drawn on its cells instead of their own (living, even one the turn killed: their body waits for the end), their own
    cells showing what lies under them, its flying glyphs over everything and its flashes as the cell's background, over
    the selection. `callouts` (placed Callouts, place_callouts()): the top layer, their characters replacing whatever
    the cells they cover show, on CALLOUT_BG. On a map with levels (and only there): an open-air cell with nothing of
    its own shows the level below through it, dimmed (seen_below(), BELOW_SHARE); a cell with solid floor above it
    has a faint ceiling shade where no overlay says otherwise (with_ceiling()); with a `window` (one level shown) a
    fighter on a level above marks the cell under them with ↑ (overhead()). `window` None on such a map draws every
    level, one under the other.
    """
    ts = load_tileset(tileset)
    palette = palette_of(ts)
    colors = {} if colors is None else colors
    author = rows is not None
    if rows is None:
        rows = shown_rows(grid)
    names = [c["name"] for c in chars]
    at = {x: c for c in chars if R.on_grid(c) for x in R.cells_of(c)}  # a big fighter on every cell of theirs
    moved = _frame_moves(chars, frame, at)
    parts = {x for x, c in at.items() if R.foot(c) > 1 and x != _top_of(c, frame)}  # drawn as a block, no label
    lying = _lying(objects)
    dead_at = bodies(grid, [c for c in chars if R.fid(c) not in moved])
    flying = frame.glyphs if frame is not None else {}
    flash = frame.flash if frame is not None else {}
    lights = {} if author else light_map(grid, ts)
    lit = R.lit_cells(grid) if grid.get("dark") and not author else grid["cells"]  # a dark map: the rest is dimmer
    marks = marks or {}
    over = callout_cells(callouts) if callouts else {}
    tiles: dict = {}  # cell -> its tile (None off the map), as the joins look them up

    def tile_at(cell: tuple[int, int]) -> dict | None:
        if cell not in tiles:
            tiles[cell] = (
                tile_of(grid, cell, ts, rows[cell[1]][cell[0]], shown=not author)[1] if cell in grid["cells"] else None
            )
        return tiles[cell]

    out = Text(no_wrap=True, end="")
    xs, ys = (range(grid["w"]), range(R.tall(grid))) if window is None else window.spans()
    look = (sides, colors, palette, moved, actor, auto, names)
    leveled = R.leveled(grid)
    if leveled:  # the levels round the one shown: the ↑ marks under the marks, the ceiling under the overlay
        if window is not None:
            marks = {**overhead(grid, chars, window.level, look=look), **marks}
        overlay = with_ceiling(overlay, grid)
    ctx = _Cells(
        grid=grid,
        rows=rows,
        tile_at=tile_at,
        at=at,
        picks=(cursor, dest, anchor, away, zone, shade),
        spots=(cursor, ghost, dest, away, dead_at, lying, marks, ts, names),
        look=look,
        flash=flash,
        flying=flying,
        overlay=overlay,
        author=author,
        lights=lights,
        lit=lit,
        leveled=leveled,
        parts=parts,
    )
    for y in ys:
        if y != ys.start:
            out.append("\n")
        for x in xs:
            cell = (x, y)
            if cell not in grid["cells"]:  # the row between two levels: nothing there
                out.append(SEPARATOR * 2)
                continue
            text, style = over[cell] if cell in over else _cell_look(ctx, cell)
            out.append(text, style=style)
    return out


class _Cells(NamedTuple):
    """What map_text() draws each cell from (_cell_look())."""

    grid: dict
    rows: list
    tile_at: Callable
    at: dict
    picks: tuple
    spots: tuple
    look: tuple
    flash: dict
    flying: dict
    overlay: Callable | None
    author: bool
    lights: dict
    lit: Collection
    leveled: bool
    parts: Collection = ()  # the cells of a big fighter's footprint but its top-left (their label is there)


FOOT_GLYPH = "▒"  # a big fighter's cells other than the top-left: a block in their colours
SLEEP_GLYPH = "z"  # the second character of a sleeper's label (night-that-matters)


def _top_of(c: dict, frame: object) -> tuple | None:
    """Where map_text() draws `c`'s label: the frame's cell when an animation frame moves them, else their position."""
    if frame is not None and getattr(frame, "fighters", None) and R.fid(c) in frame.fighters:
        return tuple(frame.fighters[R.fid(c)])
    return R.position(c)


def _cell_look(ctx: _Cells, cell: tuple[int, int]) -> tuple[str, str]:
    """map_text()'s (text, style) of one cell: its selection, its content, then draw_cell().

    An open-air cell with nothing of its own on it shows the level below through it, dimmed (_through()).
    """
    sel = _selection(cell, ctx.picks)
    if cell in ctx.flash:
        sel = f"on {ctx.flash[cell]}"
    c = ctx.at.get(cell)
    mark_bg = None
    if c is not None:
        content = _fighter_content(c, ctx.look)
        if cell in ctx.parts:
            content = (FOOT_GLYPH * len(content[0]), content[1])
        if not sel:
            mark_bg = marker(c)
    else:
        content = _ground_content(cell, ctx.spots)
    if cell in ctx.flying:
        content = ctx.flying[cell]
    if ctx.leveled and content is None and (below := seen_below(cell, ctx.grid)) is not None:
        return _through(ctx, below, sel)
    stair = stair_below(cell, ctx.grid, ctx.rows) if ctx.leveled else None
    shown = stair or cell
    return draw_cell(
        ctx.grid,
        cell,
        ctx.rows[shown[1]][shown[0]],
        ctx.tile_at,
        tile_cell=stair,
        sel=sel,
        content=content,
        overlay=ctx.overlay,
        hidden=ctx.author and ctx.grid["cells"][cell].get("hidden"),
        light=ctx.lights.get(cell),
        mark_bg=mark_bg,
        unlit=cell not in ctx.lit,
    )


def _through(ctx: _Cells, below: tuple[int, int], sel: str) -> tuple[str, str]:
    """map_text()'s open-air cell: the cell `below` it (seen_below()) drawn dimmed by BELOW_SHARE, with its content.

    Its tile, the fighter, the body or the object on it, its light and a flash on it (a landing); the open cell's own
    selection `sel` on top.
    """
    c = ctx.at.get(below)
    content = _fighter_content(c, ctx.look) if c is not None else _ground_content(below, ctx.spots)
    if not sel and below in ctx.flash:
        sel = f"on {ctx.flash[below]}"
    return draw_cell(
        ctx.grid,
        below,
        ctx.rows[below[1]][below[0]],
        ctx.tile_at,
        sel=sel,
        content=content,
        overlay=_below_look,
        light=ctx.lights.get(below),
        unlit=below not in ctx.lit,
    )


def _frame_moves(chars: Iterable[dict], frame: Frame | None, at: dict) -> set:
    """map_text()'s fighters a `frame` names: moved from their own cell in `at` to the frame's; returns their ids."""
    moved: set = set()
    if frame is not None and frame.fighters:
        by = {R.fid(c): c for c in chars}
        moved = {n for n in frame.fighters if n in by}
        for n in moved:
            for p in R.cells_of(by[n]):
                if at.get(p) is by[n]:
                    del at[p]
        for n in moved:
            for p in R.square(tuple(frame.fighters[n]), R.foot(by[n])):
                at[p] = by[n]
    return moved


def _lying(objects: Iterable[dict]) -> dict:
    """{cell: the first object lying there}."""
    lying: dict = {}
    for o in objects:
        if o.get("at"):
            lying.setdefault(tuple(o["at"]), o)
    return lying


def _selection(cell: tuple[int, int], picks: tuple) -> str:
    """map_text()'s selection background of `cell`; `picks` = (cursor, dest, anchor, away, zone, shade)."""
    cursor, dest, anchor, away, zone, shade = picks
    return (
        CURSOR_BG
        if cell == cursor
        else DEST_BG
        if cell in (dest, anchor)
        else AWAY_BG
        if cell == away
        else ZONE_BG
        if cell in zone
        else SHADE_BG
        if cell in shade
        else ""
    )


def _fighter_content(c: dict, look: tuple) -> tuple:
    """map_text()'s (label, style) of fighter `c`; `look` = (sides, colors, palette, moved, actor, auto, names)."""
    sides, colors, palette, moved, actor, auto, names = look
    col = side_color(c, sides, colors, palette)
    style = (
        f"bold {col}"
        if R.dead(c) and R.fid(c) in moved
        else f"dim {col}"
        if not standing(c)
        else f"bold {fade(c, col)}"
    )
    if c is actor:
        style += " reverse"
    if R.fid(c) in auto:
        style += " underline"
    label = label_of(c["name"], names)
    if R.st(c).get("asleep"):  # a sleeper of a peaceful place at night: their initial and a "z", dim as the prone
        label = label[0] + SLEEP_GLYPH
    return (label, style)


def _ground_content(cell: tuple[int, int], spots: tuple) -> tuple | None:
    """map_text()'s content of a cell with no fighter (None: none).

    map_text()'s content of a cell with no fighter (None: none); `spots` = (cursor, ghost, dest, away, dead_at, lying,
    marks, ts, names).
    """
    cursor, ghost, dest, away, dead_at, lying, marks, ts, names = spots
    content = None
    if cell == cursor and ghost:
        content = (ghost, "bold italic")
    elif cell == dest:
        content = ("[]", "bold")
    elif cell == away:
        content = ("<>", "bold")
    elif cell in dead_at:
        content = (label_of(dead_at[cell]["name"], names), DEAD_STYLE)
    elif cell in lying:
        r = object_rule(ts, lying[cell])
        content = (r["glyph"], _colour(r.get("fg")) or "")
    elif cell in marks:
        content = marks[cell]
    return content


class Look(NamedTuple):
    """What an overlay does to a cell (the overlay hook may also return a plain style).

    What an overlay does to a cell (the overlay hook may also return a plain style): `tint` mixed into the composed
    background by `share` (_mix(); a tile with no background mixes with BASE_BG), then the foreground, the background
    and the content darkened by `dim` (DIM_SHARE: a cell the actor can't see).
    """

    tint: str | None = None
    share: float = 0.0
    dim: float = 0.0


def draw_cell(
    grid: dict,
    cell: tuple[int, int],
    glyph: str,
    tile_at: Callable[[tuple[int, int]], dict | None],
    *,
    sel: str = "",
    content: tuple[str, str] | None = None,
    overlay: Callable[[tuple[int, int]], Look | Style | str | None] | None = None,
    hidden: bool = False,
    light: tuple[str, float] | None = None,
    mark_bg: str | None = None,
    unlit: bool = False,
    tile_cell: tuple[int, int] | None = None,
) -> tuple[str, str]:
    """(text, style) of one cell, composed in order from the tile to the content.

    (text, style) of one cell, composed in order: the tile (tile_at(cell)) and its texture (tile_look()), the `light` on
    it ((colour, share): light_map(); only a tile with a background), the overlay (overlay(cell): a Look, or a style
    whose background replaces the cell's and whose `dim` dims it), a fighter's condition marker (`mark_bg`), the
    selection background `sel` ("on #..."), then `content` ((text, style): an object, a body, a fighter, a marker, a
    path mark), whose glyph and foreground win while the background stays the composed one (a dimming Look dims the
    content too). `hidden`: the editor's look of a hidden cell (HIDDEN_STYLE). `unlit`: a cell of a dark map no light
    reaches, its tile darker by UNLIT_SHARE (unlit_look()). `tile_cell`: the cell whose tile is drawn (default `cell`;
    a stair's landing draws the stair below it: stair_below()).
    """
    tc = tile_cell or cell
    text, fg, bg = tile_look(grid, tc, tile_at(tc), glyph, tile_at)
    if light is not None and bg is not None:
        bg = _mix(bg, light[0], light[1])
    if unlit:
        fg, bg = unlit_look(fg, bg)
    style = HIDDEN_STYLE if hidden else fg or ""
    dim = 0.0
    if overlay is not None and (o := overlay(cell)):
        if isinstance(o, Look):
            if o.tint:
                bg = _mix(bg or BASE_BG, o.tint, o.share)
            if o.dim:
                dim = o.dim
                bg = _mix(bg, DARK, dim) if bg else bg
                style = _mix(fg, DARK, dim) if fg and not hidden else f"dim {style}".strip()
        else:
            o = Style.parse(o) if isinstance(o, str) else o
            if o.bgcolor is not None:
                bg = o.bgcolor.name
            if o.dim:
                style = f"dim {style}".strip()
    if mark_bg:
        bg = mark_bg
    if content is not None:
        text, style = content
        if dim:
            style = f"dim {style}".strip()
    back = sel or (f"on {bg}" if bg else "")
    return text, f"{style} {back}".strip()


def unlit_look(fg: str | None, bg: str | None) -> tuple[str | None, str | None]:
    """A tile's (fg, bg) on a cell of a dark map no light reaches: each colour UNLIT_SHARE darker ("dim" otherwise)."""
    bg = _mix(bg, DARK, UNLIT_SHARE) if bg else bg
    fg = _mix(fg, DARK, UNLIT_SHARE) if fg and fg.startswith("#") else f"dim {fg or ''}".strip()
    return fg, bg


# ---------------------------------------------------------------------------- levels (the editor's onion skin too)

BELOW_SHARE = 0.6  # the level below seen through open air: its colours and content this much darker
CEILING_SHARE = 0.28  # a cell with solid floor above it: its background this much darker
OVERHEAD = "↑ "  # the mark on a cell a fighter stands above (on a level higher up)


def level_rows(grid: dict, z: int) -> range:
    """The internal rows of level `z` (its band of the stacked grid; the whole map without levels)."""
    start = z * (grid["h"] + 1)
    return range(start, start + grid["h"])


def seen_below(cell: Sequence[int], grid: dict) -> tuple | None:
    """What shows through `cell` when it is open air: the first cell below it, same x and y, that isn't open air.

    None when `cell` isn't open air (or nothing is below it). Pure: the fight's map and the editor's onion skin draw
    that cell, dimmed (BELOW_SHARE), in the open cell's place.
    """
    opened = grid.get("open_cells") or ()
    if tuple(cell) not in opened:
        return None
    step = grid["h"] + 1
    below = (cell[0], cell[1] - step)
    while below in opened:
        below = (below[0], below[1] - step)
    return below if below in grid["cells"] else None


FLOOR_GLYPH = "."  # the floor's glyph in a map's rows


def stair_below(cell: Sequence[int], grid: dict, rows: Sequence[str]) -> tuple | None:
    """The stair (an `up` cell) right below `cell` when `cell` is its landing drawn as plain floor, else None.

    The landing of a stair is the cell above it, on the next level up; drawn with the stair's own tile and glyph, the
    stair shows on both levels (the fight's map, the editor's painter). A landing the author drew as something other
    than the floor (`.`) keeps its own look.
    """
    below = (cell[0], cell[1] - grid["h"] - 1)
    if below[1] < 0 or rows[cell[1]][cell[0]] != FLOOR_GLYPH or not grid["cells"].get(below, {}).get("up"):
        return None
    return below


def under_ceiling(cell: Sequence[int], grid: dict) -> bool:
    """`cell` has solid floor over it: the cell right above it (the next level up) is on the map and not open air."""
    if not R.leveled(grid):
        return False
    above = (cell[0], cell[1] + grid["h"] + 1)
    return above in grid["cells"] and above not in grid["open_cells"]


def _below_look(_cell: tuple[int, int]) -> Look:
    """The overlay of a cell seen through open air: dimmed by BELOW_SHARE."""
    return Look(None, 0.0, BELOW_SHARE)


def with_ceiling(
    overlay: Callable[[tuple[int, int]], Look | Style | str | None] | None, grid: dict
) -> Callable[[tuple[int, int]], Look | Style | str | None]:
    """`overlay` with a faint ceiling shade (DARK by CEILING_SHARE) on the cells under solid floor (under_ceiling()).

    The overlay's own look wins on a cell it says something about (the threat, the sight).
    """

    def look(cell: tuple[int, int]) -> Look | Style | str | None:
        o = overlay(cell) if overlay is not None else None
        if not o and under_ceiling(cell, grid):
            return Look(DARK, CEILING_SHARE)
        return o

    return look


def overhead(grid: dict, chars: Iterable[dict], level: int, *, look: tuple | None = None) -> dict:
    """{cell of `level`: (OVERHEAD, style)}: the cell under each living fighter on a level above it.

    The fighter's side colour (`look` as map_text() has it: (sides, colors, palette, ...); else the no-side grey), the
    nearest level winning a cell. Drawn as a mark: only on a cell with nothing else on it.
    """
    step = grid["h"] + 1
    out: dict = {}
    nearest: dict = {}
    for c in chars:
        if R.dead(c) or not R.on_grid(c):
            continue
        x, y = R.position(c)
        z = y // step
        if z <= level:
            continue
        cell = (x, y - (z - level) * step)
        if cell in grid["cells"] and z < nearest.get(cell, z + 1):
            nearest[cell] = z
            col = side_color(c, look[0], look[1], look[2]) if look else NO_SIDE_COLOR
            out[cell] = (OVERHEAD, f"bold {col}")
    return out


def level_counts(window: Viewport | None, chars: Iterable[dict], sides: dict | None = None) -> dict:
    """{"above": {side: n}, "below": {side: n}}: the living fighters on the levels above and below the one shown.

    Only the non-empty ones, the sides in order of appearance; {} on a map without levels or without a window.
    """
    out: dict = {}
    if window is None or window.levels <= 1:
        return out
    for c in chars:
        if R.dead(c) or not R.on_grid(c):
            continue
        z = window.level_of(R.position(c))
        if z != window.level:
            where = "above" if z > window.level else "below"
            side = AI.side_of(c, sides)
            out.setdefault(where, {}).setdefault(side, 0)
            out[where][side] += 1
    return {k: out[k] for k in ("above", "below") if k in out}


# ---------------------------------------------------------------------------- overlays

BASE_BG = "#141414"  # what a tint or a light mixes with on a tile with no background (the ascii tileset)
DARK = "#000000"
THREAT_BG = "#e03a3a"  # the threat tint: mixed into the cell's background by THREAT_SHARES[0], or [1] for 2+ enemies
THREAT_SHARES = (0.25, 0.45)
THREAT_MANY = 2  # this many enemies threaten a cell: THREAT_SHARES[1]
DIM_SHARE = 0.6  # a cell the actor can't see: its colours this much darker
AREA_BG = "#e07a2a"  # an area action's preview: its cells tinted by AREA_SHARE ...
AREA_SHARE = 0.35
AREA_FOE = "#e03a3a"  # ... a foe it would catch in the threat red ...
AREA_WARN = "#e0c020"  # ... and an ally or a fixture it would catch in the warning yellow
AREA_CAUGHT_SHARE = 0.6
UNLIT_SHARE = 0.35  # a cell of a dark map no light reaches: its colours this much darker
LIGHT_COLOR = "#ffcc66"  # a light's colour when its entry or tile names none
LIGHT_SHARE = 0.35  # the most a light brightens a background (on its own cell), fading to nothing past its reach
FADE_GREY = "#9e9e9e"  # a hurt fighter's label fades toward it
FADE_MAX = 0.7  # ... never more than this (the side stays recognisable)
BLEED_BG = "#4a1414"  # the marker of a bleeding fighter
BURN_BG = "#5a2a08"  # ... of a burning one (wins over bleeding)
POISON_BG = "#1f3a1a"  # ... of a poisoned one (after bleeding)
HELD_BG = "#3a1f4a"  # ... of a pinned one or one in a hold (wins over burning and bleeding)
PATH_MARK = ("∙ ", "bold #d0dce8")  # a cell of the move's path
THEN_MARK = ("∙ ", "bold #9fd8a8")  # a cell of the move after the action's path
LINE_MARK = ("∙ ", "bold #e0b050")  # a cell of a throw's or a shot's line
ARROW_STYLE = "bold #ffd54f"  # a push's arrow
OVERLAYS = ((), ("threat",), ("sight",), ("threat", "sight"))  # what O cycles through
_LIGHTS: dict = {}  # (id(grid), tileset name, trap_key()) -> (grid, {cell: (colour, share)})
LIGHTS_MAX = 32  # _LIGHTS is emptied when it holds more than this many


def hp_share(c: dict) -> float:
    """The fighter's HP as a share of their max HP, 0 to 1 (1 with no max HP)."""
    s = R.st(c)
    return max(0.0, min(1.0, s["hp"] / s["max_hp"])) if s.get("max_hp") else 1.0


def fade(c: dict, col: str) -> str:
    """A living fighter's label colour: their side's `col`, faded toward FADE_GREY as their HP falls.

    A living fighter's label colour: their side's `col`, mixed toward FADE_GREY as their HP share falls (at most
    FADE_MAX of it); unchanged at full HP.
    """
    share = hp_share(c)
    if share >= 1 or not col.startswith("#"):
        return col
    return _mix(col, FADE_GREY, min(FADE_MAX, 1 - share))


def marker(c: dict) -> str | None:
    """The background marker of a fighter's cell, or None.

    The first that applies: HELD_BG pinned or in a submission hold, BURN_BG burning, BLEED_BG bleeding, POISON_BG
    poisoned.
    """
    if R.has(c, "pinned") or R.hold_lock(c):
        return HELD_BG
    if R.instances(c, "burning"):
        return BURN_BG
    if R.bleeds(c):
        return BLEED_BG
    if R.instances(c, "poisoned"):
        return POISON_BG
    return None


def light_map(grid: dict, tileset: str | dict | None = None) -> dict:
    """{cell: (colour, share)}: what the map's lights do to each cell.

    A cell gives light when its entry as the fight sees it (R.shown_entry(): an unrevealed hidden cell never does) or
    else its tile has `light: N`; it brightens the cells it sees (R.sees()) within N by (1 - d / (N + 1)) x LIGHT_SHARE
    in its `light_color` (LIGHT_COLOR), the brightest light winning a cell, on its own level only. Drawn only. Cached
    per map, tileset and trap state.
    """
    ts = load_tileset(tileset)
    key = (id(grid), ts.get("name"), R.trap_key(grid))
    hit = _LIGHTS.get(key)
    if hit is not None and hit[0] is grid:
        return hit[1]
    cells = grid["cells"]
    out: dict = {}
    for cell in cells:
        e = R.shown_entry(grid, cell) or {}
        n, col = e.get("light"), e.get("light_color")
        if not n:
            tile = tile_of(grid, cell, ts)[1]
            n, col = tile.get("light"), tile.get("light_color")
        if not n:
            continue
        col = col or LIGHT_COLOR
        x0, y0 = cell
        z = R.level_of(cell, grid)
        for y in range(y0 - n, y0 + n + 1):
            for x in range(x0 - n, x0 + n + 1):
                if (x, y) not in cells or R.level_of((x, y), grid) != z:  # a light lights its own level only
                    continue
                d = max(abs(x - x0), abs(y - y0))
                share = (1 - d / (n + 1)) * LIGHT_SHARE
                if share > out.get((x, y), (None, 0.0))[1] and R.sees(cell, (x, y), grid):
                    out[(x, y)] = (col, share)
    if len(_LIGHTS) > LIGHTS_MAX:
        _LIGHTS.clear()
    _LIGHTS[key] = (grid, out)
    return out


def seen_cells(cell: Sequence[int], grid: dict, cache: dict | None = None) -> Callable[[tuple[int, int]], bool]:
    """A function cell -> the actor on `cell` sees it, memoised in `cache`.

    A function cell -> the actor on `cell` sees it (R.sees(); the cell and its neighbours always), memoised in `cache`
    (keep one per actor cell: the fight screen does).
    """
    cache = {} if cache is None else cache
    here = tuple(cell)

    def seen(c: tuple[int, int]) -> bool:
        got = cache.get(c)
        if got is None:
            got = cache[c] = R.sees(here, c, grid)
        return got

    return seen


def overlay_for(
    kinds: Collection[str], threat: dict | None = None, seen: Callable[[tuple[int, int]], bool] | None = None
) -> Callable[[tuple[int, int]], Look | None] | None:
    """The overlay hook for the active overlays (`kinds`, a subset of ("threat", "sight")).

    The overlay hook for the active overlays (`kinds`, a subset of ("threat", "sight")): the threat tint from `threat`
    ({cell: enemies}) and the sight dimming from `seen` (cell -> bool; seen_cells()). None when none is on.
    """
    sight = "sight" in kinds and seen is not None
    tint = "threat" in kinds and threat is not None
    if not sight and not tint:
        return None

    def look(cell: tuple[int, int]) -> Look | None:
        dim = 0.0 if not sight or seen(cell) else DIM_SHARE
        n = threat.get(cell, 0) if tint else 0
        if not n and not dim:
            return None
        if not n:
            return Look(None, 0.0, dim)
        return Look(THREAT_BG, THREAT_SHARES[1] if n >= THREAT_MANY else THREAT_SHARES[0], dim)

    return look


def area_overlay(
    base: Callable[[tuple[int, int]], Look | None] | None,
    cells: Collection[tuple[int, int]],
    foes: Collection[tuple[int, int]] = (),
    warn: Collection[tuple[int, int]] = (),
) -> Callable[[tuple[int, int]], Look | None]:
    """The overlay hook with an area action's preview on top of `base` (the O overlays, or None).

    The area's `cells` tinted AREA_BG, the cells of the foes it would catch AREA_FOE and of the allies and fixtures
    AREA_WARN (by AREA_CAUGHT_SHARE); what `base` dims stays dimmed.
    """
    cells, foes, warn = set(cells), set(foes), set(warn)

    def look(cell: tuple[int, int]) -> Look | None:
        under = base(cell) if base is not None else None
        dim = under.dim if isinstance(under, Look) else 0.0
        if cell in warn:
            return Look(AREA_WARN, AREA_CAUGHT_SHARE, dim)
        if cell in foes:
            return Look(AREA_FOE, AREA_CAUGHT_SHARE, dim)
        if cell in cells:
            return Look(AREA_BG, AREA_SHARE, dim)
        return under

    return look


def sight_line(a: tuple[int, int], b: tuple[int, int], grid: dict) -> list:
    """The cells a throw's or a shot's line is drawn on, between `a` and `b`.

    The cells a throw's or a shot's line is drawn on, between `a` and `b`: a clear line of the two R.sees() tries (a to
    b first), else the one from a, stopping before its first opaque cell (R.flight_line(), the line the outcome
    records).
    """
    return R.flight_line(a, b, grid)


def push_cells(actor_cell: tuple[int, int] | None, target: dict, chars: list[dict], grid: dict, n: int) -> list:
    """Where a push of `n` cells from `actor_cell` moves `target`, without moving them.

    Where a push of `n` cells from `actor_cell` moves `target` (R.push_way(), the engine's own stepping: straight away
    from the actor, stopping before a blocking cell or anyone), without moving them; [] for a fixed target or none
    to cover.
    """
    return R.push_way(actor_cell, target, n, chars, grid).cells


def preview_marks(
    path: Iterable[Sequence[int]] = (),
    line: Iterable[Sequence[int]] = (),
    arrow: tuple | None = None,
    then: Iterable[Sequence[int]] = (),
) -> dict:
    """{cell: (text, style)} for map_text(marks=): the move's paths, a throw's line, a push's arrow.

    {cell: (text, style)} for map_text(marks=): the move's `path` (PATH_MARK), the move after the action's `then` path
    (THEN_MARK), a throw's `line` (LINE_MARK) and a push's `arrow` ((cells, (dx, dy)): ARROWS' arrow on each), later
    ones winning a shared cell.
    """
    out = {tuple(c): PATH_MARK for c in path}
    out.update({tuple(c): THEN_MARK for c in then})
    out.update({tuple(c): LINE_MARK for c in line})
    if arrow:
        cells, d = arrow
        glyph = ARROWS.get(tuple(d))
        if glyph:
            out.update({tuple(c): (glyph + " ", ARROW_STYLE) for c in cells})
    return out


def ruled(text: Text, window: Viewport) -> Text:
    """`text` (the map's lines, a window's worth) with coordinate rulers.

    `text` (the map's lines, a window's worth) with coordinate rulers: a top line with x mod 10 over each cell (every
    fifth bold, the others dim) and y right-aligned in 2 columns before each line (y mod 100; on a map with levels, the
    row within the level shown).
    """
    xs, ys = window.spans()
    top = Text("  ", end="")
    for x in xs:
        top.append(f"{x % 10} ", style="bold" if x % 5 == 0 else "dim")
    lines = list(text.split("\n", allow_blank=True)) if text.plain else []
    out = [top]
    for y, line in zip((y - window.y_min for y in ys), lines, strict=False):
        row = Text(end="")
        row.append(f"{y % 100:>2}", style="bold" if y % 5 == 0 else "dim")
        row.append_text(line)
        out.append(row)
    return Text("\n", end="").join(out)


COVER_WORDS = {1: "low cover", 2: "high cover"}


def terrain_mark(kind: dict) -> str:
    """What a legend item says of a feature's cost, cover and ground (" (climb 3)", " (low cover)", " (slides)").

    What a legend item says of a feature's cost, cover and ground: " (climb 3)" for a crossable one, " (slow 2)" for a
    slow one, " (low cover)" / " (high cover)" with cover, " (slides)" for sliding ground, " (soft 2)" for soft ground,
    all in one bracket ("climb 2, low cover").
    """
    bits = []
    if kind.get("cross"):
        bits.append(f"climb {kind['cost']}")
    elif kind.get("cost", 1) > 1:
        bits.append(f"slow {kind['cost']}")
    if kind.get("cover") in COVER_WORDS:
        bits.append(COVER_WORDS[kind["cover"]])
    if kind.get("slide"):
        bits.append("slides")
    if kind.get("soft"):
        bits.append(f"soft {kind['soft']}")
    return f" ({', '.join(bits)})" if bits else ""


def legend_text(
    grid: dict,
    chars: Sequence[dict],
    sides: dict | None,
    colors: dict,
    width: int,
    *,
    objects: Iterable[dict] = (),
    rows: list[str] | None = None,
    names: dict | None = None,
    max_lines: int | None = None,
    tileset: str | dict | None = None,
    overlays: Collection[str] = (),
    level: int | None = None,
) -> Text:
    """Under the map: the legend of the features, objects, sides and bodies it shows, wrapped to `width`.

    Under the map: the features it has (their tile's sample, tile_sample(), and name; a slow or crossable one with its
    cost: terrain_mark()), the objects on the ground (one item per object rule in use), the sides (a sample label in the
    side's color, or a square with the ascii tileset's `side_sample`) and, last, `dead` when a body is drawn somewhere
    on the map (bodies()), wrapped to `width`. A dark map adds an `unlit` sample after the features, and a floor that
    slides or is soft is listed with them. `rows` and `names` ({glyph: name}, a map being edited) replace the file's
    (map_layout()). `max_lines`: at most that many lines, the last one ending with `…` when items were left out (the
    items keep their order, so the last ones are the ones cut). The fight's legend (no `rows`) has no item for a glyph
    whose cells are all unrevealed hidden ones (shown_rows()), and names a spent trap by its spent name
    (R.shown_entry()). `overlays` (the active ones, OVERLAYS) come first: a `threat` sample (the tint at its stronger
    share) and an `unseen` one (a dimmed floor). `level` (a map with levels): the features of that level only.
    """
    ts = load_tileset(tileset)
    palette = palette_of(ts)
    fight = rows is None
    if rows is None or names is None:
        _file_rows, file_names = map_layout(grid)
        rows = shown_rows(grid) if rows is None else rows
        names = file_names if names is None else names
    legend = names
    band = level_rows(grid, level) if level is not None and R.leveled(grid) else range(len(rows))
    seen = {g for y in band for g in rows[y]}
    items = _overlay_items(ts, overlays)
    _feature_items(items, grid, legend, seen, rows, fight=fight, ts=ts, band=band)
    if grid.get("dark"):
        items.append(_dark_item(ts))
    _object_items(items, objects, ts)
    _side_items(items, chars, sides, colors, palette=palette, ts=ts)
    if bodies(grid, chars):
        items.append(Text.assemble(("Xx", DEAD_STYLE), " dead"))
    lines = _wrap_items(items, width)
    lines, max_lines = _cut_lines(lines, max_lines, width)
    return _join_lines(lines, max_lines)


def _overlay_items(ts: dict, overlays: Collection[str]) -> list:
    """legend_text()'s first items: the samples of the active overlays."""
    items = []
    floor = ts["tiles"][ts["floor"]]
    floor_bg = _colour(floor.get("bg"))
    if "threat" in overlays:
        items.append(Text.assemble(("  ", f"on {_mix(floor_bg or BASE_BG, THREAT_BG, THREAT_SHARES[1])}"), " threat"))
    if "sight" in overlays:
        glyph = floor.get("glyph") or (floor.get("variants") or ["· "])[0]
        fg = _colour(floor.get("fg"))
        style = " ".join(
            x
            for x in (
                _mix(fg, DARK, DIM_SHARE) if fg else "dim",
                f"on {_mix(floor_bg, DARK, DIM_SHARE)}" if floor_bg else None,
            )
            if x
        )
        items.append(Text.assemble((glyph, style), " unseen"))
    return items


def _dark_item(ts: dict) -> Text:
    """legend_text()'s item for a dark map: an unlit floor sample, " unlit"."""
    floor = ts["tiles"][ts["floor"]]
    glyph = floor.get("glyph") or (floor.get("variants") or ["· "])[0]
    fg, bg = unlit_look(_colour(floor.get("fg")), _colour(floor.get("bg")))
    return Text.assemble((glyph, " ".join(x for x in (fg, f"on {bg}" if bg else None) if x)), " unlit (dark map)")


def _feature_items(
    items: list, grid: dict, legend: dict, seen: set, rows: list[str], *, fight: bool, ts: dict, band: range
) -> None:
    """legend_text()'s items of the features the map shows (in the rows of `band`), appended to `items`."""
    for g, name in legend.items():
        if g in seen and (g != "." or _ground_floor(grid)):
            cell = next((x, y) for y in band for x, h in enumerate(rows[y]) if h == g)
            kind = grid["cells"][cell]
            shown = name
            if fight and grid.get("traps"):
                shown = R.shown_entry(grid, cell)["name"]
            tile = tile_of(grid, cell, ts, g, shown=fight)[1]
            items.append(Text.assemble(tile_sample(tile, g), " " + shown + terrain_mark(kind)))


def _ground_floor(grid: dict) -> bool:
    """The map's floor slides or is soft: the legend lists it too (it says so)."""
    floor = grid.get("floor_kind") or {}
    return bool(floor.get("slide") or floor.get("soft"))


def _object_items(items: list, objects: Iterable[dict], ts: dict) -> None:
    """legend_text()'s items of the object rules in use on the ground, appended to `items`."""
    used = []
    for o in objects:
        if o.get("at"):
            r = object_rule(ts, o)
            if r not in used:
                used.append(r)
    for r in sorted(used, key=ts["objects"].index):
        label = r["tags"][0].replace("_", " ") if r.get("tags") else "object"
        items.append(Text.assemble((r["glyph"], _colour(r.get("fg")) or ""), label))


def _side_items(
    items: list, chars: Sequence[dict], sides: dict | None, colors: dict, *, palette: Sequence[str], ts: dict
) -> None:
    """legend_text()'s items of the living fighters' sides, appended to `items`."""
    groups: dict = {}
    for c in chars:
        if not R.dead(c):
            s = AI.side_of(c, sides)
            if s not in groups:
                groups[s] = (side_color(c, sides, colors, palette), c["name"])
    every = [c["name"] for c in chars]
    for s, (col, first) in groups.items():
        label = "on their own" if s is None else s.removeprefix("pack:") + (" pack" if s.startswith("pack:") else "")
        if ts.get("side_sample", "label") == "square":
            items.append(Text.assemble(("■ ", col), label))
        else:
            items.append(Text.assemble((label_of(first, every), f"bold {col}"), " " + label))


def _wrap_items(items: list, width: int) -> list[list[Text]]:
    """legend_text()'s items wrapped into lines of `width` (two spaces between items)."""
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
    return lines


def _cut_lines(lines: list, max_lines: int | None, width: int) -> tuple:
    """legend_text()'s lines cut to `max_lines`, room left for the "…".

    legend_text()'s lines cut to `max_lines`, room left for the "…": (lines, max_lines), max_lines None when nothing was
    left out.
    """
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[: max(0, max_lines)]
        if lines:
            last = lines[-1]
            while last and sum(len(i.plain) for i in last) + 2 * len(last) + 1 > width:
                last.pop()  # room for the "…" (after a two-space gap)
    else:
        max_lines = None  # nothing left out
    return lines, max_lines


def _join_lines(lines: list, max_lines: int | None) -> Text:
    """legend_text()'s lines as one Text, the last one ending with "…" when items were left out."""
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

# ---------------------------------------------------------------------------- motion

MOVE_STEP = 0.05  # seconds per cell of a move, a push or a landing
MOVE_MAX = 0.6  # a whole move takes at most this long (a long path steps faster)
FLY_STEP = 0.03  # seconds per cell of a thrown object's or a shot's flight
FLASH = 0.15  # seconds a hit's or a cell effect's flash lasts
HIT_BG = "#9b2226"  # a hit's flash on the target's cell
CRIT_BG = "#ff7b54"  # ... a crit's, brighter
TRAP_BG = "#d4a017"  # a cell whose effect applied (a trap that sprang, glass stepped on)
FALL_BG = "#c0603a"  # where a faller lands (a level below the open air they went over)
SHOT_GLYPH = ("• ", "bold #ffe08a")  # what flies along a shot's line
FRAME_MIN = 0.001  # Textual timers can't take 0


class Frame(NamedTuple):
    """One picture of an animation, shown for `duration` seconds over the real state.

    One picture of an animation, shown for `duration` seconds over the real state: `fighters` ({id: cell}) are drawn
    there instead of on their own cells (their own cells show the tile, or what lies there), `glyphs` ({cell: (text,
    style)}) fly over everything, `flash` ({cell: colour}) is the cell's background.
    """

    duration: float
    fighters: dict = {}  # noqa: RUF012  a NamedTuple field (ClassVar would drop it from the fields)
    glyphs: dict = {}  # noqa: RUF012  a NamedTuple field (ClassVar would drop it from the fields)
    flash: dict = {}  # noqa: RUF012  a NamedTuple field (ClassVar would drop it from the fields)
    calls: tuple = ()  # the callouts shown in this frame (callout_specs() entries, callout_frames())


class Animation(list):
    """A resolved turn as Frames, in order (build_animation()); the real state is drawn after the last."""

    @property
    def duration(self) -> float:
        """The whole animation's length in seconds."""
        return sum(f.duration for f in self)


def straight(a: Sequence[int], b: Sequence[int]) -> list:
    """The cells from `a` (left out) to `b` (included) in a straight line: a push's or a landing's slide."""
    return [*R.line_cells(a, b), tuple(b)] if tuple(a) != tuple(b) else []


def build_animation(
    ev: EV.Outcome,
    before: dict | Iterable[dict],
    after: list[dict],  # noqa: ARG001  public signature: fight.py and the tests pass it
    grid: dict,  # noqa: ARG001  public signature: fight.py and the tests pass it
    *,
    tileset: str | dict | None = None,
    objects: Iterable[dict] = (),
) -> Animation:
    """The frames of a resolved turn (`ev`, resolve()'s outcome), from `before` to `after`.

    The frames of a resolved turn (`ev`, resolve()'s outcome) from `before` (the scene's sheets, or {name: cell}, just
    before resolve(): a fork() is enough) to `after` (the real sheets, as the map draws them), in order: the actor
    stepping along the `Moved` path (a dragged defender one cell behind them; MOVE_STEP per cell, faster when the path
    would take more than MOVE_MAX), a throw's or a shot's flight along a `Flew` (FLY_STEP per cell: the object's glyph
    from the tileset's object rules, SHOT_GLYPH for a shot), a flash on the target for a hit or a crit (none for a
    miss), a pushed or thrown defender sliding to their end cell, a fall (`Fell`: the faller on the open-air cell, then
    on the cell they landed on, a level or more below, with a FALL_BG flash there), the actor stepping along the move
    after the action, then a flash on every cell whose effect applied (`TerrainEffect.at`). A move a cell stopped ends
    on that cell (the path ends there). Only the outcome and the two states are read, never the live scene beyond
    `after`; an empty Animation when nothing shows.
    """
    start = _start_cells(before)
    actor, target = ev.actor, ev.target
    cur = {n: start[n] for n in (actor, target) if n in start}
    frames = Animation()

    def add(duration: float, **kw: dict) -> None:
        frames.append(Frame(duration, dict(cur), **kw))

    _walk(ev, cur, actor, add)
    if flew := ev.first(EV.Flew):
        glyph = _flight_glyph(ev, tileset, objects)
        for cell in flew.cells:
            add(FLY_STEP, glyphs={tuple(cell): glyph})
    if target in cur and ev.result in ("hit", "crit"):
        add(FLASH, flash={cur[target]: CRIT_BG if ev.result == "crit" else HIT_BG})
    slides = _slides(ev)
    if target in cur:
        for a, b in slides:
            for cell in straight(a, b):
                cur[target] = cell
                add(MOVE_STEP)
    _fall(ev, cur, add)
    _walk_after(ev, cur, actor, add)
    hits = {tuple(e.at) for e in ev.of(EV.TerrainEffect) if e.at}
    if hits:
        add(FLASH, flash=dict.fromkeys(hits, TRAP_BG))
    return frames


def _start_cells(before: dict | Iterable[dict]) -> dict:
    """build_animation()'s {id: cell} before the turn, from sheets or from {id: cell}."""
    if isinstance(before, dict):
        start = {n: tuple(p) for n, p in before.items() if p is not None}
    else:
        start = {R.fid(c): R.position(c) for c in before if R.position(c) is not None}
    return start


def _walk(ev: EV.Outcome, cur: dict, actor: str | None, add: Callable[[float], None]) -> None:
    """build_animation()'s frames of the actor's move (a dragged defender one cell behind)."""
    mv, fled = ev.first(EV.Moved, phase="before"), ev.first(EV.Fled)
    path = [tuple(c) for c in ((mv and mv.path) or (fled and fled.path) or ())]
    if path and actor in cur:
        step = min(MOVE_STEP, MOVE_MAX / len(path))
        dragging = mv.dragging if mv and mv.dragging in cur else None
        for cell in path:
            if dragging:
                cur[dragging] = cur[actor]  # the defender follows into the cell the actor left
            cur[actor] = cell
            add(step)


def _flight_glyph(ev: EV.Outcome, tileset: str | dict | None, objects: Iterable[dict]) -> tuple:
    """build_animation()'s glyph flying along a throw's or a shot's line."""
    attack = ev.first(EV.Attacked)
    if attack is not None and attack.range_mod is not None:  # a ranged weapon's shot
        glyph = SHOT_GLYPH
    else:
        obj = next((o for o in objects if o.get("name") == ev.object), {"name": ev.object, "tags": []})
        r = object_rule(tileset, obj)
        glyph = (r["glyph"], f"bold {_colour(r.get('fg')) or OBJECT_COLOR}")
    return glyph


def _slides(ev: EV.Outcome) -> list:
    """build_animation()'s slides of the target: a push's, then a landing's ((from, to) each)."""
    slides = []
    for push in ev.of(EV.Pushed):
        if push.frm and push.to:
            slides.append((push.frm, push.to))
    for landed in ev.of(EV.Landed):
        slides.append((landed.frm, landed.to))
    return slides


def _fall(ev: EV.Outcome, cur: dict, add: Callable[..., None]) -> None:
    """build_animation()'s frames of a fall: the faller on the open-air cell, then landed below it (a flash there)."""
    f = ev.first(EV.Fell)
    if f is None or f.who not in cur:
        return
    if cur[f.who] != tuple(f.frm):
        cur[f.who] = tuple(f.frm)
        add(MOVE_STEP)
    cur[f.who] = tuple(f.to)
    add(FLASH, flash={cur[f.who]: FALL_BG})


def _walk_after(ev: EV.Outcome, cur: dict, actor: str | None, add: Callable[[float], None]) -> None:
    """build_animation()'s frames of the actor's move after the action."""
    mv = ev.first(EV.Moved, phase="after")
    if mv and mv.path and actor in cur:  # the move after the action, from where the action left them
        cur[actor] = tuple(mv.frm)
        step = min(MOVE_STEP, MOVE_MAX / len(mv.path))
        for cell in mv.path:
            cur[actor] = tuple(cell)
            add(step)


# ---------------------------------------------------------------------------- callouts

CALLOUT_HOLD = 1.0  # seconds the callouts stay after the last frame (or after the turn, with motion off)
CALLOUT_MAX = 12  # a callout is cut to this many characters (the last one "…")
CALLOUT_BG = "#101010"  # the dark background under a callout: legible on any tile
CALLOUT_ACTOR = "bold #f0f0f0"  # the action's name next to the actor
CALLOUT_MISS = "#9e9e9e"  # "miss", grey
CALLOUT_CRIT = "bold #ffd54f"  # "crit!", bright
CALLOUT_OUT = "bold #ff6b6b"  # "dead", "down!", "out cold"
CALLOUT_COND = "bold #d7a8ff"  # one condition word
CALLOUT_TRAP = "bold #ffb000"  # "trap!"
CALLOUT_FALL = "falls"  # on the open-air cell a fighter went over (in CALLOUT_OUT)
# a condition the hit gave, in a word (the ones not listed are said as their name, underscores as spaces)
COND_WORDS = {"off_balance": "off balance", "blinded": "blinded", "cornered": "cornered"}
OUT_EVENTS = ((EV.Died, "dead"), (EV.Down, "down!"), (EV.PassedOut, "out cold"))  # the first that applies wins


class Callout(NamedTuple):
    """A short label on the map (callouts()): `text` drawn from `cell` eastwards, in `style` on CALLOUT_BG.

    A short label on the map (callouts()): `text` drawn from `cell` eastwards, 2 characters per cell, in `style` on
    CALLOUT_BG; `side` where it went from its anchor ("above", "below", "right", "left"); `kind` "actor", "target" or
    "trap"; `anchor` the cell it labels.
    """

    cell: tuple
    text: str
    style: str
    side: str = "above"
    kind: str = "actor"
    anchor: tuple | None = None


def cut(text: str, n: int = CALLOUT_MAX) -> str:
    """`text` in at most `n` characters, the last one "…" when it was longer."""
    return text if len(text) <= n else text[: n - 1] + "…"


def pure_move(ev: EV.Outcome, action: dict | None = None) -> bool:
    """The turn was only a move (the motion shows it).

    The turn was only a move (the motion shows it): a wait, or an action that moves (`move`, `flee`) and does nothing to
    the target (no damage, `on_hit` or push). Without the action: an automatic movement that did no damage (a dash).
    """
    if ev.action == "wait":
        return True
    if action is not None:
        return bool(Q.move(action) or Q.flee(action)) and not (
            Q.damage_dice(action) or Q.conditions(action, "on_hit") or Q.push(action)
        )
    return ev.category == "movement" and ev.result == "auto" and not ev.has(EV.Damaged, cause="hit")


def callout_specs(
    ev: EV.Outcome,
    actor_cell: Sequence[int] | None,
    target_cell: Sequence[int] | None,
    hit_color: str | None = None,
    action: dict | None = None,
) -> list:
    """What a resolved turn (`ev`, resolve()'s outcome) calls out, not yet placed.

    What a resolved turn (`ev`, resolve()'s outcome) calls out, not yet placed: [(kind, anchor cell, text, style)]. The
    actor's: the action's name (cut to CALLOUT_MAX), none for a wait or a pure move (pure_move(), with the `action` when
    given). The target's: the first of "dead", "down!", "out cold" (what happened to them), the one condition the turn
    gave them, "crit!", "hit" (in `hit_color`, the actor's side), "miss"; none for a self action or an automatic one
    that gave nothing. "trap!" on each cell of a terrain effect that sprang (revealed by then: an unrevealed plate is
    never named), "falls" on the open-air cell a fighter went over (`Fell`). No numbers; a skipped turn (no action)
    calls out nothing but its traps and a fall.
    """
    out = []
    target = ev.target
    conds = [
        e.condition
        for e in ev.of(EV.ConditionApplied, who=target, cause="action")
        if e.condition not in ("down", "wounded", "unconscious")
    ]
    if ev.action and not pure_move(ev, action) and ev.result != "interrupted":  # not one never taken
        if actor_cell is not None:
            out.append(("actor", tuple(actor_cell), cut(ev.action_name or ev.action), CALLOUT_ACTOR))
        if target and target_cell is not None:
            said = next(((w, CALLOUT_OUT) for kind, w in OUT_EVENTS if ev.has(kind, who=target)), None)
            if said is None and len(conds) == 1:
                said = (cut(COND_WORDS.get(conds[0], conds[0].replace("_", " "))), CALLOUT_COND)
            if said is None:
                said = {
                    "crit": ("crit!", CALLOUT_CRIT),
                    "hit": ("hit", f"bold {hit_color or CALLOUT_ACTOR}"),
                    "miss": ("miss", CALLOUT_MISS),
                }.get(ev.result)
            if said is not None:
                out.append(("target", tuple(target_cell), said[0], said[1]))
    if f := ev.first(EV.Fell):
        out.append(("fall", tuple(f.frm), CALLOUT_FALL, CALLOUT_OUT))
    seen = set()
    for r in ev.of(EV.TerrainEffect):
        if r.sprung and r.at and tuple(r.at) not in seen:
            seen.add(tuple(r.at))
            out.append(("trap", tuple(r.at), "trap!", CALLOUT_TRAP))
    return out


def place_callouts(specs: Sequence[tuple], grid: dict, window: Viewport | None = None) -> list[Callout]:
    """The callouts of `specs` (callout_specs()) placed in `window` (None: the whole map).

    The callouts of `specs` (callout_specs()) placed in `window` (None: the whole map): each starts at its anchor's x
    (moved left as far as needed to fit the window) on the row above it; if that row is off the window or would overlap
    a callout already placed, on the row below, else to the right of the anchor on its row, else to the left. A callout
    never covers any anchor (the actor's, the target's own cell); one with nowhere to go is left out, and so is one
    whose anchor is off the window.
    """
    if window is None:
        x0, y0, cols, rows = 0, 0, grid["w"], R.tall(grid)
    else:
        x0, y0, cols, rows = window.x0, window.y0, window.cols, window.rows
    anchors = {tuple(s[1]) for s in specs}
    taken: set = set()
    out = []
    for kind, (ax, ay), text, style in specs:
        if not (x0 <= ax < x0 + cols and y0 <= ay < y0 + rows):
            continue
        n = (len(text) + 1) // 2
        if n > cols:
            continue
        sx = max(x0, min(ax, x0 + cols - n))
        tries = (("above", sx, ay - 1), ("below", sx, ay + 1), ("right", ax + 1, ay), ("left", ax - n, ay))
        for side, x, y in tries:
            cells = [(x + i, y) for i in range(n)]
            if (
                y0 <= y < y0 + rows
                and x0 <= x
                and x + n <= x0 + cols
                and not any(c in anchors or c in taken for c in cells)
            ):
                taken.update(cells)
                out.append(Callout((x, y), text, style, side, kind, (ax, ay)))
                break
    return out


def callouts(
    ev: dict,
    actor_cell: Sequence[int] | None,
    target_cell: Sequence[int] | None,
    grid: dict,
    *,
    window: Viewport | None = None,
    hit_color: str | None = None,
    action: dict | None = None,
) -> list[Callout]:
    """The turn's callouts, placed (callout_specs() then place_callouts())."""
    return place_callouts(callout_specs(ev, actor_cell, target_cell, hit_color, action), grid, window)


def callout_cells(calls: Iterable[Callout]) -> dict:
    """{cell: (2 characters, style)}: what each placed callout draws over the cells it covers."""
    out = {}
    for c in calls:
        n = (len(c.text) + 1) // 2
        text = c.text.ljust(2 * n)
        for i in range(n):
            out[(c.cell[0] + i, c.cell[1])] = (text[2 * i : 2 * i + 2], f"{c.style} on {CALLOUT_BG}")
    return out


def callout_frames(anim: list[Frame], specs: Sequence[tuple]) -> None:
    """Time the callouts (callout_specs()) with an Animation, in place.

    Time the callouts (callout_specs()) with an Animation, in place: the actor's from the first frame, the target's from
    the hit's flash (a miss: the last frame), a fall's from the landing's flash, the traps' from their flash (the last
    frame); each frame gets the specs it shows as `calls`.
    """
    if not anim:
        return
    last = len(anim) - 1
    hit = next((i for i, f in enumerate(anim) if set(f.flash.values()) & {HIT_BG, CRIT_BG}), last)
    fall = next((i for i, f in enumerate(anim) if FALL_BG in f.flash.values()), last)
    start = {"actor": 0, "target": hit, "fall": fall, "trap": last}
    for i, f in enumerate(anim):
        anim[i] = f._replace(calls=tuple(s for s in specs if start[s[0]] <= i))


MARGIN = 2  # the cursor keeps this many cells between itself and the window's edges (while the map allows)
PAN = 4  # cells a pan key moves the window
WHEEL = 3  # rows (shift: columns) a mouse wheel notch moves it


class Viewport:
    """A window of whole cells on a map, always inside the `w` x `h` map (on a map with levels: one level's band).

    A window of whole cells on a map: the top-left cell `x0, y0`, `cols` x `rows` cells, always inside the `w` x `h`
    map. On a map with levels (`levels` > 1) the window stays inside one level's band of the stacked grid: rows `y_min`
    to `y_min + h - 1` (`h` one level's height, level z's band starting at z * (h + 1)); centre_on() and reveal() go to
    the cell's level, show_level() to another one. No Textual here: the map pane (MapView) keeps one and draws only its
    cells.
    """

    def __init__(
        self,
        x0: int = 0,
        y0: int = 0,
        cols: int = 1,
        rows: int = 1,
        *,
        w: int | None = None,
        h: int | None = None,
        levels: int = 1,
        y_min: int = 0,
    ) -> None:
        """Set up the window: top-left `x0, y0`, `cols` x `rows` cells, on a `w` x `h` map (default: its size).

        `levels`: the map's levels (one band of `h` rows each, a separator row between two); `y_min`: the first row of
        the band shown.
        """
        self.x0, self.y0, self.cols, self.rows = x0, y0, cols, rows
        self.w = cols if w is None else w
        self.h = rows if h is None else h
        self.levels, self.y_min = levels, y_min
        self.clamp()

    def __repr__(self) -> str:
        """The window as Viewport(x0, y0, cols, rows, w=, h=) (and levels=, y_min= on a map with levels)."""
        band = f", levels={self.levels}, y_min={self.y_min}" if self.levels > 1 else ""
        return f"Viewport({self.x0}, {self.y0}, {self.cols}, {self.rows}, w={self.w}, h={self.h}{band})"

    def __eq__(self, other: object) -> bool:
        """Two windows are equal when they show the same cells of maps of the same size."""
        return isinstance(other, Viewport) and self.key() == other.key()

    __hash__ = None

    def key(self) -> tuple:
        """(x0, y0, cols, rows, w, h): what makes two windows the same (the level is in y0)."""
        return (self.x0, self.y0, self.cols, self.rows, self.w, self.h)

    @classmethod
    def whole(cls, grid: dict) -> Viewport:
        """A window on the whole map (on a map with levels: the whole ground level)."""
        return cls(0, 0, grid["w"], grid["h"], w=grid["w"], h=grid["h"], levels=grid.get("levels", 1))

    def fit(self, grid: dict, cols: int, rows: int) -> Viewport:
        """At most `cols` x `rows` cells of the map, keeping the top-left corner where it can.

        At most `cols` x `rows` cells of the map (a map that fits is shown whole, from 0,0; on a map with levels, the
        level shown whole), keeping the top-left corner where it can.
        """
        self.w, self.h, self.levels = grid["w"], grid["h"], grid.get("levels", 1)
        if self.y_min >= self.levels * (self.h + 1):
            self.y_min = 0
        self.cols, self.rows = max(1, min(cols, self.w)), max(1, min(rows, self.h))
        return self.clamp()

    @property
    def level(self) -> int:
        """The level shown (0: the ground level, and on a map without levels)."""
        return self.y_min // (self.h + 1)

    def level_of(self, cell: Sequence[int]) -> int:
        """The level of an internal cell of this window's map (its band)."""
        return max(0, min(self.levels - 1, cell[1] // (self.h + 1))) if self.levels > 1 else 0

    def show_level(self, z: int) -> bool:
        """Show level `z` (clamped to the map's), the same part of it as on the level shown. True when it changed."""
        z = max(0, min(self.levels - 1, z))
        dy = z * (self.h + 1) - self.y_min
        self.y_min += dy
        self.y0 += dy
        self.clamp()
        return dy != 0

    @property
    def is_whole(self) -> bool:
        """The window shows the whole map (on a map with levels: the whole level)."""
        return self.cols >= self.w and self.rows >= self.h

    def clamp(self) -> Viewport:
        """Keep the window inside the map (the level's band); returns it."""
        self.x0 = max(0, min(self.x0, self.w - self.cols))
        self.y0 = max(self.y_min, min(self.y0, self.y_min + self.h - self.rows))
        return self

    def centre(self) -> tuple:
        """The cell in the middle of the window."""
        return (self.x0 + self.cols // 2, self.y0 + self.rows // 2)

    def centre_on(self, cell: Sequence[int]) -> Viewport:
        """Centre the window on `cell` (on its level; clamped to the map); returns it."""
        self.show_level(self.level_of(cell))
        self.x0, self.y0 = cell[0] - self.cols // 2, cell[1] - self.rows // 2
        return self.clamp()

    def reveal(self, cell: Sequence[int], margin: int = MARGIN) -> bool:
        """The smallest scroll that leaves at least `margin` cells between `cell` and every edge.

        The smallest scroll that leaves at least `margin` cells between `cell` and every edge (less when the window is
        too small for it; the map's edges stop it), on the cell's level. True when the window moved.
        """
        before = (self.x0, self.y0)
        self.show_level(self.level_of(cell))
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

    def contains(self, cell: Sequence[int] | None) -> bool:
        """`cell` is inside the window (None never is)."""
        return (
            cell is not None and self.x0 <= cell[0] < self.x0 + self.cols and self.y0 <= cell[1] < self.y0 + self.rows
        )

    def spans(self) -> tuple[range, range]:
        """The window's columns and rows: (range of x, range of y)."""
        return range(self.x0, self.x0 + self.cols), range(self.y0, self.y0 + self.rows)

    def cells(self) -> list[tuple[int, int]]:
        """The window's cells, row by row."""
        xs, ys = self.spans()
        return [(x, y) for y in ys for x in xs]

    def to_cell(self, col: int, row: int) -> tuple:
        """The map cell at the window's `col`-th cell column and `row`-th row."""
        return (self.x0 + col, self.y0 + row)

    def from_cell(self, cell: Sequence[int]) -> tuple:
        """The window's (column, row) of a map cell."""
        return (cell[0] - self.x0, cell[1] - self.y0)


# ---------------------------------------------------------------------------- off screen

ARROWS = {(-1, 0): "←", (-1, -1): "↖", (0, -1): "↑", (1, -1): "↗", (1, 0): "→", (1, 1): "↘", (0, 1): "↓", (-1, 1): "↙"}
LEVEL_WORDS = ("above", "below")  # offscreen()'s keys for the fighters on other levels


def offscreen(
    window: Viewport | None, chars: Iterable[dict], sides: dict | None = None, actor: dict | None = None
) -> dict:
    """The living fighters outside the window (the actor left out), by direction.

    The living fighters outside the window (the actor left out: the pane's subtitle names them), by direction: {arrow:
    {side: count}}, the arrows in compass order from west, the sides in order of appearance. Empty when everyone is
    inside. On a map with levels the fighters on other levels are counted as "above" and "below" after the arrows
    (level_counts()), the actor too.
    """
    out: dict = {}
    if window is None:
        return out
    x1, y1 = window.x0 + window.cols, window.y0 + window.rows
    for c in chars:
        if c is actor or R.dead(c) or not R.on_grid(c) or window.level_of(R.position(c)) != window.level:
            continue
        x, y = R.position(c)
        d = (-1 if x < window.x0 else 1 if x >= x1 else 0, -1 if y < window.y0 else 1 if y >= y1 else 0)
        if d == (0, 0):
            continue
        side = AI.side_of(c, sides)
        out.setdefault(ARROWS[d], {}).setdefault(side, 0)
        out[ARROWS[d]][side] += 1
    order = list(ARROWS.values())
    return {**{a: out[a] for a in sorted(out, key=order.index)}, **level_counts(window, chars, sides)}


def offscreen_text(counts: dict, colors: dict, width: int | None = None) -> Text:
    """`off screen: ← 3 ■ 1 ■  ↗ 2 ■`: per direction, a count and a square in the side's color.

    `off screen: ← 3 ■ 1 ■  ↗ 2 ■`: per direction, a count and a square in the side's color (colors: side -> color, as
    side_color() gives them out; None = on their own). `width`: cut to it, ending with `…`.
    """
    out = Text(end="")
    if not counts:
        return out
    out.append("off screen:", style="dim")
    for arrow, by_side in counts.items():
        if arrow in LEVEL_WORDS:  # another level: "2 above ■ ■", a square per side
            out.append(f"  {sum(by_side.values())} {arrow}", style="bold")
            for side in by_side:
                out.append(" ■", style=NO_SIDE_COLOR if side is None else colors.get(side, NO_SIDE_COLOR))
            continue
        out.append(f"  {arrow}", style="bold")
        for side, n in by_side.items():
            out.append(f" {n} ")
            out.append("■", style=NO_SIDE_COLOR if side is None else colors.get(side, NO_SIDE_COLOR))
    if width is not None and len(out.plain) > width:
        out.truncate(max(1, width), overflow="ellipsis")
    return out


def framed(text: Text, px: int, py: int, rows: int) -> Text:
    """`text` (the map's lines) moved `px` characters right and `py` lines down, padded to `rows` lines.

    `text` (the map's lines) moved `px` characters right and `py` lines down, padded with blank lines to exactly `rows`
    lines (a map smaller than the pane's window, centred in its frame).
    """
    lines = list(text.split("\n", allow_blank=True)) if text.plain else []
    body = [Text("") for _ in range(py)] + [Text(" " * px) + line if px else line for line in lines]
    body += [Text("") for _ in range(rows - len(body))]
    return Text("\n", end="").join(body[: max(rows, 0)])


# ---------------------------------------------------------------------------- the overview

OV_FLOOR = "#262b30"
OV_BLOCK = "#7a7a7a"  # walls and other blocking features (a tileset without overview colours: the tile's)
OV_FEATURE = "#c08a2e"  # exits and other features you can stand on
OV_ACTOR = "#ffffff"
OV_CURSOR = "#ffd54f"
OV_FIGHTER = 2  # a block's paint priority: 1 terrain, 2 a fighter, 3 the actor
OV_TOP = "▀"
BRAILLE = 0x2800  # the blank braille character; a dot at (col, row) of its 2 x 4 adds BRAILLE_DOTS[row][col]
BRAILLE_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))
OV_GAP = 2  # cells between two levels drawn side by side in the overview


def ov_size(grid: dict) -> tuple[int, int]:
    """(w, h) of the overview's plane in cells: the map, or its levels side by side, OV_GAP cells apart."""
    if not R.leveled(grid):
        return grid["w"], R.tall(grid)
    n = grid["levels"]
    return n * grid["w"] + (n - 1) * OV_GAP, grid["h"]


def level_order(grid: dict) -> list[int]:
    """The levels in the order they are drawn from left to right (the ground first); `[0]` without levels.

    The one place that says it: the editor's level bar, the overview and `<` / `>` all follow it.
    """
    return list(range(grid["levels"])) if R.leveled(grid) else [0]


def ov_spot(cell: Sequence[int], grid: dict) -> tuple:
    """Where an internal cell is in the overview's plane: its level's cells at that level's place."""
    if not R.leveled(grid):
        return tuple(cell)
    z = R.level_of(cell, grid)
    return (cell[0] + level_order(grid).index(z) * (grid["w"] + OV_GAP), cell[1] - z * (grid["h"] + 1))


def ov_unspot(spot: Sequence[int], grid: dict) -> tuple | None:
    """The internal cell at a spot of the overview's plane (ov_spot()'s inverse); None between two levels."""
    if not R.leveled(grid):
        return tuple(spot)
    place, x = divmod(spot[0], grid["w"] + OV_GAP)
    order = level_order(grid)
    if x >= grid["w"] or not 0 <= place < len(order):
        return None
    z = order[place]
    return (x, spot[1] + z * (grid["h"] + 1))


class OvScale(int):
    """The overview's scale s (an int, as before braille) with its `mode` and `cw` x `ch`.

    The overview's scale s (an int, as before braille) with its `mode` ("half": a character is s x 2s cells; "braille":
    2 x 4 dots, each s x s cells) and `cw` x `ch`, the cells one character stands for.
    """

    def __new__(cls, s: int, mode: str = "half") -> OvScale:
        """An OvScale of `s` in `mode` ("half" or "braille"), with its `cw` x `ch`."""
        o = int.__new__(cls, s)
        o.mode = mode
        o.cw, o.ch = (2 * s, 4 * s) if mode == "braille" else (s, 2 * s)
        return o


def overview_scale(grid: dict, cols: int, rows: int) -> int:
    """The smallest s with the whole map in `cols` x `rows` characters (s cells across, 2s down).

    The smallest s with the whole map in `cols` x `rows` characters, one character standing for s cells across and 2s
    down (s = 1: one cell per column, two per row).
    """
    w, h = ov_size(grid)
    s = 1
    while (math.ceil(w / s) > cols or math.ceil(h / (2 * s)) > rows) and s < max(w, h):
        s += 1
    return s


def braille_scale(grid: dict, cols: int, rows: int) -> int:
    """The smallest s with the whole map in `cols` x `rows` braille characters (2 x 4 dots, a dot s x s cells)."""
    w, h = ov_size(grid)
    s = 1
    while (math.ceil(w / (2 * s)) > cols or math.ceil(h / (4 * s)) > rows) and s < max(w, h):
        s += 1
    return s


def _mix(col: str, other: str, share: float) -> str:
    a = [int(col[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * share):02x}" for x, y in zip(a, b, strict=True))


def overview_colours(tileset: str | dict | None) -> dict:
    """The overview's floor colour and the tileset's `overview` overrides (ascii: the old OV_* colours)."""
    ts = load_tileset(tileset)
    over = ts.get("overview") or {}
    floor = ts["tiles"][ts["floor"]]
    return {
        "floor": _colour(over.get("floor")) or _colour(floor.get("checker")) or OV_FLOOR,
        "block": _colour(over.get("block")),
        "feature": _colour(over.get("feature")),
    }


def overview_text(
    grid: dict,
    chars: Iterable[dict],
    *,
    sides: dict | None = None,
    colors: dict | None = None,
    actor: dict | None = None,
    window: Viewport | None = None,
    cursor: Sequence[int] | None = None,
    cols: int | None = None,
    rows: int | None = None,
    glyph_rows: list[str] | None = None,
    tileset: str | dict | None = None,
    mode: str | None = None,
) -> tuple[Text, int]:
    """The whole map in half blocks (or braille), in `cols` x `rows` characters.

    The whole map in half blocks: each character is two map rows (`▀`, its color the upper cell's, its background the
    lower one's), one cell per column; when that doesn't fit `cols` x `rows` characters, one character stands for a
    block of s x 2s cells (overview_scale()), colored by what matters most in it: the actor (white), a fighter (their
    side's color, dimmed when down), a feature (its tile's colour: a blocking one its background, in braille its
    foreground, a standable one its foreground), the floor. When half blocks would need more than one cell per half
    block and the tileset allows it (`braille`), the map is drawn in braille instead (`mode="braille"`, or "half" to
    force half blocks): 2 x 4 dots per character, a dot on for a feature or a fighter, the character colored by the most
    important thing in it. The window's border cells are drawn lighter, the character holding `cursor` as a yellow ◆.
    `glyph_rows`: the rows of a map being edited instead of the file's. A map with levels is drawn with its levels side
    by side (ov_spot(), OV_GAP cells apart) under a line naming them; `cursor` and the cells overview_cell() gives are
    then spots of that plane (ov_unspot() makes them cells). Returns (text, s), s an OvScale.
    """
    ts = load_tileset(tileset)
    colors = {} if colors is None else colors
    w, h = ov_size(grid)
    leveled = R.leveled(grid)
    cols, rows = cols or w, rows or math.ceil(h / 2) + leveled
    rows = max(1, rows - leveled)  # the levels' names take a line
    s, mode = _ov_scale(grid, ts, cols, rows, mode)
    scale = OvScale(s, mode)
    ov = overview_colours(ts)
    floor_col = ov["floor"]
    paint: dict = {}  # cell -> (priority, color)
    shown = glyph_rows is None
    glyphs = shown_rows(grid) if shown else glyph_rows
    _paint_features(paint, grid, ts, glyphs, shown=shown, mode=mode, ov=ov)
    palette = palette_of(ts)
    _paint_fighters(paint, chars, actor, sides, colors=colors, palette=palette, floor_col=floor_col)
    border = _border_cells(window)
    if leveled:
        paint = {ov_spot(c, grid): p for c, p in paint.items()}
        border = {ov_spot(c, grid) for c in border}

    def block(bx: int, by: int, n: int = s) -> tuple[int, str, bool] | None:
        """(priority, color, edge) of the n x n block whose top-left cell is (bx, by); None when it is off the map."""
        if bx >= w or by >= h:
            return None
        best, edge = (0, floor_col), False
        for y in range(by, min(by + n, h)):
            for x in range(bx, min(bx + n, w)):
                p = paint.get((x, y))
                if p is not None and p[0] > best[0]:
                    best = p
                edge = edge or (x, y) in border
        return best[0], best[1], edge

    cur = None if cursor is None else (cursor[0] // scale.cw, cursor[1] // scale.ch)
    out = Text(no_wrap=True, end="")
    if leveled:
        out.append(level_names_line(grid, scale.cw) + "\n", style="bold")
    if mode == "braille":
        _braille_rows(out, block, (w, h), s=s, scale=scale, cur=cur, floor_col=floor_col)
        return out, scale
    _half_rows(out, block, (w, h), s=s, cur=cur)
    return out, scale


def level_names_line(grid: dict, cw: int) -> str:
    """The overview's first line on a map with levels: each level's name over its part (cut to fit).

    `cw`: the cells one character of the overview stands for.
    """
    width = math.ceil(grid["w"] / cw)
    line = ""
    for place, z in enumerate(level_order(grid)):
        at = place * (grid["w"] + OV_GAP) // cw
        line = line[:at].ljust(at) + cut(R.level_name(z, grid), max(1, width))
    return line


def _ov_scale(grid: dict, ts: dict, cols: int, rows: int, mode: str | None) -> tuple:
    """overview_text()'s (s, mode): half blocks or braille.

    overview_text()'s (s, mode): half blocks or braille (None: braille when half blocks would need more than one cell
    per half block and the tileset allows it), s the cells per half block or per braille dot.
    """
    s = overview_scale(grid, cols, rows)
    if mode is None:
        mode = "braille" if s > 1 and ts.get("braille", True) else "half"
    if mode == "braille":
        s = braille_scale(grid, cols, rows)
    return s, mode


def _paint_features(paint: dict, grid: dict, ts: dict, glyphs: list[str], *, shown: bool, mode: str, ov: dict) -> None:
    """overview_text()'s features into `paint` ({cell: (priority, colour)})."""
    for cell, feat in grid["cells"].items():  # a hidden cell never blocks: its glyph (shown_rows()) decides
        g = glyphs[cell[1]][cell[0]]
        if not feat["blocks"] and g == ".":
            continue
        tile = tile_of(grid, cell, ts, g, shown=shown)[1]
        fg, bg = _colour(tile.get("fg")), _colour(tile.get("bg"))
        if feat["blocks"]:  # half blocks paint the area (the tile's background); braille dots are strokes (its ink)
            paint[cell] = (1, ov["block"] or (fg or bg if mode == "braille" else bg or fg) or OV_BLOCK)
        else:
            paint[cell] = (1, ov["feature"] or fg or bg or OV_FEATURE)


def _paint_fighters(
    paint: dict,
    chars: Iterable[dict],
    actor: dict | None,
    sides: dict | None,
    *,
    colors: dict,
    palette: Sequence[str],
    floor_col: str,
) -> None:
    """overview_text()'s living fighters on the map into `paint`.

    overview_text()'s living fighters on the map into `paint`: the actor white, the others their side's colour (dimmed
    when down).
    """
    for c in chars:
        if R.dead(c) or not R.on_grid(c):
            continue
        col = side_color(c, sides, colors, palette)
        for cell in R.cells_of(c):
            if c is actor:
                paint[cell] = (3, OV_ACTOR)
            else:
                paint[cell] = (OV_FIGHTER, col if standing(c) else _mix(col, floor_col, 0.55))


def _border_cells(window: Viewport | None) -> set:
    """overview_text()'s cells of the window's border (none for no window or the whole map)."""
    border: set = set()
    if window is not None and not window.is_whole:
        xs, ys = window.spans()
        border = {(x, y) for x in xs for y in (ys.start, ys.stop - 1)} | {
            (x, y) for y in ys for x in (xs.start, xs.stop - 1)
        }
    return border


def _braille_rows(
    out: Text,
    block: Callable[[int, int], tuple | None],
    size: tuple,
    *,
    s: int,
    scale: OvScale,
    cur: tuple[int, int] | None,
    floor_col: str,
) -> None:
    """overview_text()'s map in braille, appended to `out`: 2 x 4 dots per character (`size` = (w, h))."""
    w, h = size
    for r in range(math.ceil(h / scale.ch)):
        if r:
            out.append("\n")
        for i in range(math.ceil(w / scale.cw)):
            bits, best, edge = 0, (0, floor_col), False
            for dy in range(4):
                for dx in range(2):
                    b = block(i * scale.cw + dx * s, r * scale.ch + dy * s)
                    if b is None:
                        continue
                    if b[0] or b[2]:
                        bits |= BRAILLE_DOTS[dy][dx]
                    if b[0] > best[0]:
                        best = b[:2]
                    edge = edge or b[2]
            col = _mix(best[1], "#ffffff", 0.4) if edge and best[0] < OV_FIGHTER else best[1]
            if (i, r) == cur:
                out.append("◆", style=f"bold {OV_CURSOR} on {floor_col}")
            else:
                out.append(chr(BRAILLE + bits), style=f"{col} on {floor_col}")


def _ov_colour(b: tuple | None) -> str | None:
    """_half_rows()'s colour of a block (lighter on the window's border); None off the map."""
    if b is None:
        return None
    return _mix(b[1], "#ffffff", 0.4) if b[2] else b[1]


def _half_rows(
    out: Text, block: Callable[[int, int], tuple | None], size: tuple, *, s: int, cur: tuple[int, int] | None
) -> None:
    """overview_text()'s map in half blocks, appended to `out`: two blocks of s x s cells per character."""
    w, h = size
    for r in range(math.ceil(h / (2 * s))):
        if r:
            out.append("\n")
        for i in range(math.ceil(w / s)):
            top, bottom = _ov_colour(block(i * s, 2 * r * s)), _ov_colour(block(i * s, (2 * r + 1) * s))
            if (i, r) == cur:
                out.append("◆", style=f"bold {OV_CURSOR}" + (f" on {bottom or top}"))
            else:
                out.append(OV_TOP, style=top + (f" on {bottom}" if bottom else ""))


def overview_cell(s: int, col: int, row: int) -> tuple:
    """The map cell in the middle of the overview's character at (col, row).

    The map cell in the middle of the overview's character at (col, row) (scale s: an OvScale, or an int for half
    blocks).
    """
    cw, ch = getattr(s, "cw", s), getattr(s, "ch", 2 * s)
    return (col * cw + cw // 2, row * ch + ch // 2)


# ---------------------------------------------------------------------------- the widget


class MapView(Static, can_focus=True):
    """The map with a cursor, seen through a window (`window`, a Viewport; None = the whole map).

    Its owner (the fight screen, the placement screen) draws it and sets `grid`, `shade` (the cells the cursor may go
    to) and the callbacks: `redraw()`, `pick(cell)` (Enter or a click on a shaded cell), `clear()` (Esc), `blurred()`,
    `actor_cell()` (where `c` recentres; None: the cursor), `fighter_cells()` (the cells `[` and `]` go through, in
    initiative order) and `on_z` (None: `z` toggles the overview). The widget moves the window itself: the cursor keeps
    it around it (Viewport.reveal()), H J K L / shift+arrows pan, PgUp/PgDn page, the wheel scrolls, and any of those
    (and the jumps) turn `follow` off; `c` turns it on. In the overview (`overview`) the arrows move `ov_cursor`, Enter
    or a click centre the detail view there, `z` or Esc come back. On a map with levels the window shows one level
    (`level`): `<` / `>` go up / down (following off), and centring on a cell (the jumps, the overview, the owner's
    recentring) goes to its level.
    """

    HELP_GROUP = "Map"  # the fight screen's keys screen lists these under Map, "on the focused map"
    BINDINGS: ClassVar[list[BindingType]] = [
        # the arrows first, then the letters (the keys screen shows one row in this order)
        *(
            Binding(keys[i], f"step({dx},{dy})", "Move the cursor (overview: move the window)", show=False)
            for i in (0, 1)
            for keys, dx, dy in (
                (("left", "h"), -1, 0),
                (("right", "l"), 1, 0),
                (("up", "k"), 0, -1),
                (("down", "j"), 0, 1),
            )
        ),
        *(
            Binding(keys[i], f"pan({dx},{dy})", "Pan the window", show=False)
            for i in (0, 1)
            for keys, dx, dy in (
                (("shift+left", "H"), -PAN, 0),
                (("shift+right", "L"), PAN, 0),
                (("shift+up", "K"), 0, -PAN),
                (("shift+down", "J"), 0, PAN),
            )
        ),
        Binding("pageup", "page(-1)", "Page up", show=False),
        Binding("pagedown", "page(1)", "Page down", show=False),
        Binding("enter", "pick", "Go there"),
        Binding("escape", "clear", "Stay"),
        Binding("c", "recentre", "Recentre"),
        Binding("left_square_bracket", "jump(-1)", "Previous fighter", show=False),
        Binding("right_square_bracket", "jump(1)", "Next fighter", show=False),
        Binding("less_than_sign", "level(-1)", "Previous level (the tab on the left)", show=False),
        Binding("greater_than_sign", "level(1)", "Next level (the tab on the right)", show=False),
        Binding("z", "z", "Overview"),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the map pane: no grid, window or cursor yet, the owner's callbacks doing nothing."""
        super().__init__(*args, **kw)
        self.grid: dict | None = None
        self.window: Viewport | None = None
        self.budget: tuple | None = None  # (columns, rows) of text the overview may take
        self.frame: tuple | None = None  # (cols, rows) cells of a fixed pane (the fight screen); None: as big as needed
        self.pad: tuple = (0, 0)  # characters and lines before the map's first cell (a small map centred in the frame)
        self.ruler: tuple = (0, 0)  # characters and lines the rulers take before the first cell (ruled(); 0: none)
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
        self.pick = lambda _cell: None
        self.clear = lambda: None
        self.blurred = lambda: None
        self.actor_cell = lambda: None
        self.fighter_cells = list
        self.on_z = None
        self.describe = None  # cell -> the hover tooltip's text (None: no tooltip)
        self.pick_fighter = None  # cell -> None: a click on a cell the cursor can't go to (a fighter there)
        self.hover: tuple | None = None  # the cell under the mouse
        self.playing = False  # an Animation is running (play()); `frame_now` is the Frame to draw
        self.frame_now: Frame | None = None
        self.anim: list = []
        self.anim_i = 0
        self.anim_timer = None
        self.anim_done = None
        self.held: tuple = ()  # callouts (callout_specs() entries) held over the real state after a turn
        self.hold_timer = None

    @property
    def level(self) -> int | None:
        """The level shown (None on a map without levels)."""
        if self.grid is None or self.window is None or not R.leveled(self.grid):
            return None
        return self.window.level

    def show_level(self, z: int) -> bool:
        """Show level `z`: the cursor to the shaded cell of that level nearest it (None: none). True when it changed."""
        if self.window is None or not self.window.show_level(z):
            return False
        z = self.window.level
        if self.cursor is not None and self.window.level_of(self.cursor) != z:
            x, y = self.cursor[0], self.cursor[1] + (z - self.window.level_of(self.cursor)) * (self.grid["h"] + 1)
            band = level_rows(self.grid, z)
            here = [c for c in self.shade if c[1] in band]
            self.cursor = min(here, key=lambda c: (max(abs(c[0] - x), abs(c[1] - y)), c[1], c[0]), default=None)
        return True

    def action_level(self, step: int) -> None:
        """`<` / `>`: the tab on the left / right along level_order() (following off); one level says so."""
        if self.grid is None or self.window is None:
            return
        if not R.leveled(self.grid):
            self.notify("This map has one level", severity="warning")
            return
        order = level_order(self.grid)
        place = order.index(self.window.level) + step
        if not 0 <= place < len(order):
            self.notify(f"No level {'above' if step > 0 else 'below'} {R.level_name(self.window.level, self.grid)}")
            return
        self.show_level(order[place])
        self.follow, self.overview = False, False
        self.redraw()

    def shown_callouts(self) -> tuple:
        """The callouts to draw now: the playing frame's, else the ones held after the turn."""
        if self.playing and self.frame_now is not None:
            return self.frame_now.calls
        return self.held

    def hold_callouts(self, specs: Iterable[tuple], seconds: float | None = None) -> None:
        """Show `specs` over the real state for `seconds` (CALLOUT_HOLD), then clear them.

        Show `specs` over the real state for `seconds` (CALLOUT_HOLD), then clear them (a newer hold replaces them,
        clear_callouts() ends them at once).
        """
        self.stop_hold()
        self.held = tuple(specs)
        if self.held:
            wait = CALLOUT_HOLD if seconds is None else seconds
            self.hold_timer = self.set_timer(max(wait, FRAME_MIN), self.clear_callouts)
        self.redraw()

    def stop_hold(self) -> None:
        """Stop the timer that clears the held callouts, if one runs."""
        if self.hold_timer is not None:
            self.hold_timer.stop()
            self.hold_timer = None

    def clear_callouts(self) -> bool:
        """Drop the held callouts (the map redrawn). False when none were held."""
        self.stop_hold()
        if not self.held:
            return False
        self.held = ()
        self.redraw()
        return True

    def play(self, anim: list[Frame], done: Callable[[], None] | None = None) -> None:
        """Run `anim`'s frames on a timer, redrawing at each, then the real state and `done()`.

        Run `anim`'s frames on a timer, redrawing (redraw(), which draws `frame_now`) at each, then the real state and
        `done()`. One already running is finished first (its `done()` called); held callouts are dropped.
        """
        self.finish_motion()
        self.stop_hold()
        self.held = ()
        if not anim:
            if done is not None:
                done()
            return
        self.anim, self.anim_i, self.anim_done, self.playing = list(anim), -1, done, True
        self.next_frame()

    def next_frame(self) -> None:
        """The animation's timer: draw the next frame, or finish after the last one."""
        self.anim_timer = None
        if not self.playing:
            return
        self.anim_i += 1
        if self.anim_i >= len(self.anim):
            self.finish_motion()
            return
        self.frame_now = self.anim[self.anim_i]
        self.redraw()
        self.anim_timer = self.set_timer(max(self.frame_now.duration, FRAME_MIN), self.next_frame)

    def finish_motion(self) -> bool:
        """Stop a running animation at once: the real state drawn, then its `done()`. False when none runs."""
        if not self.playing:
            return False
        if self.anim_timer is not None:
            self.anim_timer.stop()
            self.anim_timer = None
        self.playing, self.frame_now, self.anim = False, None, []
        done, self.anim_done = self.anim_done, None
        self.redraw()
        if done is not None:
            done()
        return True

    def reveal(self, cell: Sequence[int] | None) -> None:
        """Scroll the window so `cell` shows with a margin (None: nothing)."""
        if self.window is not None and cell is not None:
            self.window.reveal(cell)

    def on_focus(self) -> None:
        """The map gets the focus: the cursor on a shaded cell (the home one first), the window around it."""
        if self.cursor not in self.shade:
            self.cursor = self.focus_cell()
        self.reveal(self.cursor)
        self.redraw()

    def focus_cell(self) -> tuple | None:
        """Where the cursor goes on focus: the home cell, else the first shaded cell, on the level shown if it has one.

        On a map with levels the level shown wins (a level picked from outside the map, e.g. the editor's level bar,
        must not be left for the ground's home cell).
        """
        cells = self.shade
        if self.window is not None and self.grid is not None and R.leveled(self.grid):
            band = level_rows(self.grid, self.window.level)
            cells = [c for c in self.shade if c[1] in band] or self.shade
        return self.home if self.home in cells else next(iter(sorted(cells)), None)

    def on_blur(self) -> None:
        """The map loses the focus: no cursor, out of the overview, the owner told (blurred())."""
        self.cursor = None
        self.overview = False
        self.blurred()
        self.redraw()

    def action_step(self, dx: int, dy: int) -> None:
        """Move the cursor to the next shaded cell that way (along the row or column); none: it stays.

        The window follows the cursor. In the overview: move the overview's cursor by one character.
        """
        if self.grid is None:
            return None
        if self.overview:
            x, y = self.ov_cursor or (0, 0)
            s = self.ov_scale
            cw, ch = getattr(s, "cw", s), getattr(s, "ch", 2 * s)  # the cells one character stands for
            w, h = ov_size(self.grid)
            self.ov_cursor = (max(0, min(w - 1, x + dx * cw)), max(0, min(h - 1, y + dy * ch)))
            cell = ov_unspot(self.ov_cursor, self.grid)
            if self.window is not None and cell is not None:  # the window moves with it (Esc or z puts it back)
                self.window.centre_on(cell)
            return self.redraw()
        if self.cursor is None:
            return None
        x, y = self.cursor
        for i in range(1, max(self.grid["w"], R.tall(self.grid))):  # a separator row (not a cell) stops it
            n = (x + dx * i, y + dy * i)
            if n not in self.grid["cells"]:
                break
            if n in self.shade:
                self.cursor = n
                break
        self.reveal(self.cursor)
        self.redraw()
        return None

    def action_pan(self, dx: int, dy: int) -> None:
        """H J K L / shift+arrows: pan the window (clamped to the map), following off."""
        if self.window is None:
            return
        self.window.pan(dx, dy)
        self.follow = False
        self.redraw()

    def action_page(self, direction: int) -> None:
        """PgUp / PgDn: pan the window a page up or down."""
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
        """`z`: the owner's `on_z` when there is one, else into or out of the overview."""
        if self.on_z is not None:
            return self.on_z()
        if self.overview:
            return self.leave_overview()
        self.overview = True
        self.ov_saved = None if self.window is None else (self.window.x0, self.window.y0, self.window.y_min)
        self.ov_cursor = ov_spot(self.window.centre(), self.grid) if self.window is not None else (0, 0)
        self.redraw()
        return None

    def leave_overview(self) -> None:
        """`z` or Esc in the overview: back to the detail view, the window where it was before (its level too)."""
        self.overview = False
        if self.window is not None and self.ov_saved is not None:
            self.window.x0, self.window.y0, self.window.y_min = self.ov_saved
            self.window.clamp()
        self.redraw()

    def jump_to(self, cell: Sequence[int]) -> None:
        """Leave the overview with the detail view centred on `cell` (following off)."""
        if self.window is not None:
            self.window.centre_on(cell)
        self.overview, self.follow = False, False
        self.redraw()

    def action_pick(self) -> None:
        """Enter: pick() the cursor's shaded cell; in the overview, centre the detail view there."""
        if self.overview:
            cell = ov_unspot(self.ov_cursor or (0, 0), self.grid)
            return None if cell is None else self.jump_to(cell)
        if self.cursor in self.shade:
            self.pick(self.cursor)
        return None

    def action_clear(self) -> None:
        """Esc: the owner's clear(); in the overview, back to the detail view."""
        if self.overview:
            return self.leave_overview()
        self.clear()
        return None

    def cell_at(self, ev: events.MouseEvent) -> tuple | None:
        """The map cell under a mouse event, through the window's offset.

        The map cell under a mouse event (from the content region, borders, padding and rulers left out), through the
        window's offset; in the overview, the cell in the middle of the character's block.
        """
        off = ev.get_content_offset(self)
        if off is None or self.grid is None:
            return None
        if self.overview:  # a map with levels: their names take the first line
            leveled = R.leveled(self.grid)
            if off.y < leveled:
                return None
            cell = ov_unspot(overview_cell(self.ov_scale, off.x, off.y - leveled), self.grid)
        elif self.window is not None:
            x, y = off.x - self.pad[0] - self.ruler[0], off.y - self.pad[1] - self.ruler[1]
            if x < 0 or y < 0 or x // 2 >= self.window.cols or y >= self.window.rows:
                return None  # the padding round a centred map, or under it
            cell = self.window.to_cell(x // 2, y)
        else:
            cell = (off.x // 2, off.y)
        return cell if cell in self.grid["cells"] else None

    def on_mouse_move(self, ev: events.MouseMove) -> None:
        """Hovering a cell: its tooltip says what it is (`describe(cell)`, the owner's; None: no tooltip)."""
        if self.describe is None:
            return
        cell = self.cell_at(ev)
        if cell != self.hover:
            self.hover = cell
            self.tooltip = self.describe(cell) if cell is not None else None

    def on_leave(self, _ev: events.Leave) -> None:
        """The mouse leaves the map: no hovered cell, no tooltip."""
        self.hover = None
        self.tooltip = None

    def on_click(self, ev: events.Click) -> None:
        """A click: pick a shaded cell, else pick_fighter(); in the overview, centre the detail view there."""
        cell = self.cell_at(ev)
        if cell is None:
            return None
        if self.overview:
            return self.jump_to(cell)
        if cell in self.shade:
            self.cursor = cell
            self.pick(cell)
        elif self.pick_fighter is not None:
            self.pick_fighter(cell)
        return None

    def scroll_by(self, ev: events.MouseEvent, step: int) -> None:
        """The wheel: pan the window `step` rows (shift: columns), following off."""
        ev.stop()
        if self.window is None:
            return
        self.window.pan(step, 0) if ev.shift else self.window.pan(0, step)
        self.follow = False
        self.redraw()

    def on_mouse_scroll_down(self, ev: events.MouseScrollDown) -> None:
        """The wheel down: the window WHEEL rows down (shift: right)."""
        self.scroll_by(ev, WHEEL)

    def on_mouse_scroll_up(self, ev: events.MouseScrollUp) -> None:
        """The wheel up: the window WHEEL rows up (shift: left)."""
        self.scroll_by(ev, -WHEEL)
