"""The map and tileset forms' model (`web-editor-maps`): maps, legends, tilesets, the painter.

The pure halves of the map, legend and tileset forms: a new map,
the painter's shapes (`rect_cells()`, `outline_cells()`, `line_cells()`), a map's size and levels, the grid it is drawn
with (`paint_grid()`, `stacked_rows()`), the legend's words and checks (`terrain_words()`, `between_problem()`, the
hidden entry's rules), the palette's lines, the legend dialog's effect canon (`effect_canon()`), the tileset's checks
and preview (`live()`, `colour_ok()`, `preview_text()`), and the painter's picture (`paint_text()`: what
`MapPainter.draw()` draws, over `map_text()`).
"""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps import query as Q
from fights.engine.vocab import STATS
from fights.present import map as PM
from fights.present.editor import layers as LY

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present.editor.docs import MapDoc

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
    "with the area legend (each area's name and encounter table under the palette). Any map's ceiling: lights over "
    "the cells of the level shown, blocking nothing (each light's kind, radius, colour and blink under the palette)."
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
        rows += [PM.SEPARATOR * len(rows[0]), *lv["rows"]]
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


SIGHT_CHOICES = [("opaque", "opaque"), ("see-through", "clear")]  # a legend entry's `opaque` (unset: as blocks)

SIGHT_OF = {True: "opaque", False: "clear"}

COVER_CHOICES = [("low cover", 1), ("high cover", 2)]  # a legend entry's `cover` (unset: none)

SOFT_CHOICES = [("soft 1", 1), ("soft 2", 2)]  # a legend entry's `soft` (unset: hard ground)

BETWEEN_CHOICES = [("open air", "open"), ("stair up", "up")]  # a legend entry's `open` / `up` (unset: neither)


def default_tile(tileset: dict, glyph: str, e: dict) -> str:
    """The tile a legend entry gets from the tileset's defaults (its tags and blocks; `.` the floor's)."""
    tags = e.get("tags") if isinstance(e.get("tags"), list) else []
    return PM.tile_name(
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


def under_options(tileset: dict, own: object) -> list:
    """The `under` picker's options (wet-surfaces): the tileset's dry tiles (a named one it lacks too, marked)."""
    opts = [(t, t) for t, v in tileset["tiles"].items() if not (v.get("wet") or v.get("liquid"))]
    if isinstance(own, str) and own not in {x for _, x in opts}:
        opts.append((f"{own} (not a dry tile of {tileset['name']})", own))
    return opts


FLOOR_NOTE = "plain floor: walkable, no tags (add a `.` entry in the JSON tab to name or tag it)"

PALETTE_TEXT = 38  # a palette line's width: the 44-column box less its border, the list's padding and scrollbar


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
        what += [Q.source_damage(x)] if x.get("damage") else []
        if isinstance(p := x.get("push"), dict):
            what.append(f"pushed {p.get('cells')} {p.get('dir')}")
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


def _new_map_size_problem(w: int, h: int, *, walls: bool) -> str | None:
    """A new map's size: why it won't do, or None."""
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


STAT_SPECS = list(STATS) + [f"{a}|{b}" for i, a in enumerate(STATS) for b in STATS[i + 1 :]]
DETAIL_KEYS = ("effects", "spent_name", "light", "light_color")  # what the dialog edits
EFFECT_ORDER = (
    "when",
    "check",
    "conditions",
    "damage",
    "damage_type",
    "damage_also",
    "text",
    "once",
    "avoid_text",
    "push",
)


def effect_canon(x: object) -> dict | object:
    """An effect as the dialog reads it back (keys in EFFECT_ORDER, defaults left out): equal means untouched."""
    if not isinstance(x, dict):
        return x
    out = {}
    for k in EFFECT_ORDER:
        v = x.get(k)
        if k == "conditions":
            v = [c["cond"] if isinstance(c, dict) and set(c) == {"cond"} else c for c in v or []] or None
        if k == "once":
            v = True if v else None
        if v is not None and v != "":
            out[k] = v
    out.update({k: v for k, v in x.items() if k not in EFFECT_ORDER})  # unknown keys ride along (the schema says)
    return out


ASCII = "ascii"  # the tileset whose own few tiles the lint leaves aside (by name)
GLYPH_LEN = 2  # a tile's glyph: the two characters of one cell
TILE_KEYS = (
    "glyph",
    "fg",
    "bg",
    "variants",
    "checker",
    "join",
    "lines",
    "light",
    "light_color",
    "liquid",
    "wet",
    "flames",
    "height",
    "inset",
    "face",
)  # its fields
LINES_CHOICES = [("double", "double"), ("single", "single"), ("heavy", "heavy")]  # a joined tile's lines
LIQUID_CHOICES = [("water", "water"), ("lava", "lava")]  # a liquid tile's look in the browser (liquid-surfaces)
WET_CHOICES = [("water", "water"), ("oil", "oil")]  # a shallow wet floor's film in the browser (wet-surfaces)
FLAMES_CHOICES = [("fire", "fire")]  # flames over a tile in the browser (standing-flames)
FACE_CHOICES = [(f, f) for f in S.FACES]  # the pattern on a tile's sides in the 3D view (web-map-3d)
TILE_HELP = {
    "glyph": "2 characters, each single-width in a terminal (empty: the map's glyph doubled, the ascii look)",
    "fg": "the glyph's colour: #rrggbb, or default (empty: the terminal's)",
    "bg": "the cell's background: #rrggbb, or default (empty: none)",
    "variants": 'floor variants: 2-character glyphs in quotes, comma separated ("· ", "  ", " ."), picked per cell '
    "by a stable hash; empty: none",
    "checker": "a background on cells where x + y is odd (#rrggbb); empty: none",
    "join": "a group (snake_case): box-drawing lines towards the neighbours of the same group (walls, counters)",
    "lines": "a joined tile's line style (unset: double)",
    "light": f"a cell drawn with it lights what it sees within this many cells (1-{S.LIGHT_MAX}); empty: none",
    "light_color": "the light's colour (#rrggbb; empty: the default warm light)",
    "liquid": "the browser draws its cells as moving water or lava, and no mark settles on them (unset: solid ground)",
    "wet": "a shallow puddle or spill: the browser draws a still film of water or oil over the floor its legend entry "
    "names in `under` (unset: dry; not with liquid)",
    "flames": "the browser draws flames licking over its cells (unset: none)",
    "height": f"how tall it stands in the 3D view, in cells (0-{S.TILE_HEIGHT_MAX}, 0 flat; a wall 1.15); empty: as "
    "the rules say (blocking and opaque a wall, blocking a low block, else flat)",
    "inset": f"how far its sides stand in from the cell's edges in 3D (0-{S.TILE_INSET_MAX}); empty: 0; needs a height",
    "face": "the pattern on its sides in the 3D view, in its colours (unset: plain; needs a height)",
}


def live(data: dict) -> dict | None:
    """The tileset as the drawing code takes it (notes aside, a fresh memo), or None while the schema refuses it."""
    if S.tileset_error(data):
        return None
    ts = json.loads(json.dumps({k: v for k, v in data.items() if not k.startswith("_")}))
    ts["_memo"] = {}
    return ts


def colour_ok(v: object) -> bool:
    """`v` is a colour a tile may name: #rrggbb or default."""
    return isinstance(v, str) and (v == "default" or bool(S.COLOUR.fullmatch(v)))


def tile_prompt(tiles: dict, name: str) -> Text:
    """A tile list entry: the tile drawn in its own glyph and colours, then its name.

    A tile list entry: the tile drawn in its own glyph and colours (a colour that isn't one left out), then its name.
    """
    t = tiles.get(name) if isinstance(tiles.get(name), dict) else {}
    t = {k: v for k, v in t.items() if k not in ("fg", "bg", "checker") or colour_ok(v)}
    if not (isinstance(t.get("glyph"), str) and len(t["glyph"]) == GLYPH_LEN):
        t.pop("glyph", None)
    try:
        sample = PM.tile_sample(t, "·")  # a tile with no glyph: the map's glyph doubled
    except TypeError, ValueError, AttributeError:
        sample = Text("??")
    return Text.assemble(sample, f"  {name}")


def preview_text(data: dict) -> Text:
    """The preview strip: the floor, every tile, every object rule's glyph, each in its own look.

    The preview strip: the floor, every tile, every object rule's glyph, each in its own look (a broken entry as ??).
    """
    t = Text()
    tiles = data.get("tiles") if isinstance(data.get("tiles"), dict) else {}
    floor = data.get("floor")
    if floor in tiles:
        t.append_text(tile_prompt(tiles, floor)).append(" (floor)   ", "dim")
    for name in tiles:
        if name != floor:
            t.append_text(tile_prompt(tiles, name)).append("   ")
    t.append("\nobjects ", "dim")
    for r in data.get("objects") if isinstance(data.get("objects"), list) else []:
        if isinstance(r, dict):
            fg = r.get("fg") if colour_ok(r.get("fg")) and r["fg"] != "default" else None
            t.append(str(r.get("glyph") or "??"), fg or "").append(
                f" {', '.join(r.get('tags') or []) or 'any'}   ", "dim"
            )
    sides = data.get("sides") if isinstance(data.get("sides"), list) else []
    if sides:
        t.append("\nsides ", "dim")
        for c in sides:
            t.append("  ", f"on {c}" if isinstance(c, str) and S.COLOUR.fullmatch(c) else "").append(" ")
    return t


# ---------------------------------------------------------------------- the painter's picture


def layer_rows(data: dict | None, grid: dict | None, layer: str) -> list[str]:
    """The rows of the layer painted (risk or areas, the ceiling's of every level stacked), fitted; [] for cells."""
    if layer == LY.CELLS or data is None or grid is None:
        return []
    if layer == LY.CEILING:
        return LY.ceiling_stack(data, grid["w"], grid["h"])
    raw = data.get("risk") if layer == LY.RISK else (data.get("areas") or {}).get("rows")
    return LY.fitted(raw, grid["w"], grid["h"])


def layer_overlay(grid: dict, rows: list[str], layer: str) -> object:
    """The heat of the risk layer, or the areas' cells tinted (None on the cells layer)."""
    if layer == LY.RISK:
        return PM.heat_overlay(grid, rows)
    if layer == LY.AREAS:
        return lambda c: AREA_TINT if 0 <= c[1] < len(rows) and rows[c[1]][c[0]] != LY.EMPTY else None
    return None


def ceiling_marks(data: dict | None, rows: list[str]) -> dict:
    """{cell: (text, style)}: each ceiling light's glyph over its cell in its colour (the ceiling layer's marks)."""
    legend = LY.ceiling_legend(data)
    out = {}
    for y, row in enumerate(rows):
        for x, g in enumerate(row):
            light = legend.get(g)
            if isinstance(light, dict):
                colour = light.get("color") if colour_ok(light.get("color")) else PM.LIGHT_COLOR
                out[(x, y)] = (f"{g} ", f"bold {colour}")
    return out


def shape_preview(tool: str | None, anchor: tuple | None, cursor: tuple | None) -> list:
    """The cells the pending shape would paint (from the anchor to the cursor; none without both and a tool)."""
    if anchor is None or tool is None or cursor is None:
        return []
    return SHAPES[tool](anchor, cursor)


BROKEN = "The rows or the legend are broken: fix them in the JSON tab to paint."


def paint_text(
    grid: dict | None,
    data: dict | None,
    rows: list,
    *,
    cursor: tuple | None,
    anchor: tuple | None,
    tool: str | None,
    window: PM.Viewport | None,
    tileset: dict | str | None,
    layer: str = LY.CELLS,
) -> Text:
    """The painter's detail view (MapPainter.draw()): the map, the pending shape shaded, the anchor and the cursor.

    Every cell is a cursor cell; on the risk or areas layer its heat or tint over the cells; on the ceiling layer
    (only there) each ceiling light's glyph over its cell, in its colour. A grid that can't be made says so.
    """
    if grid is None:
        return Text(BROKEN, "yellow")
    return PM.map_text(
        grid,
        (),
        shade=set(shape_preview(tool, anchor, cursor)),
        cursor=cursor,
        anchor=anchor,
        window=window,
        rows=rows,
        tileset=tileset,
        overlay=layer_overlay(grid, layer_rows(data, grid, layer), layer),
        marks=ceiling_marks(data, layer_rows(data, grid, layer)) if layer == LY.CEILING else None,
    )
