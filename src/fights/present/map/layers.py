"""The ground layers a web client draws itself (web-ground-layers): a `kit.Map`'s marks, fog and what they need.

A host whose client draws the marks as shapes and the fog as a drifting canvas (`Presenter.layers`) gets the map's
text drawn with neither (`map_text(ground_marks=(), fog=None, floor_flag=True)`) and these fields beside it, all in
the text's own cells: the window's first cell is column `ruler[0] // 2`, row `ruler[1]` (0, 0 without rulers), so the
client never needs the map's coordinates.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.color import Color

from fights.engine import events as EV
from fights.engine import falls as FL
from fights.engine import icons as IC
from fights.engine import portraits as PT
from fights.engine import light as LT
from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.engine import rips as RP
from fights.engine import settings as SET
from fights.engine import soil as SOIL
from fights.engine.tilesets import load_tileset, marks_of
from fights.present.map.draw import (
    ACT,
    CALLOUT_BG,
    FALL_BG,
    FOG_COLOR,
    LIGHT_COLOR,
    LIQUIDS,
    MS_PER_S,
    PATH_COLORS,
    SLEEP_GLYPH,
    bodies,
    figure_colour,
    has_figure,
    flames_of,
    label_of,
    palette_of,
    side_color,
    WETS,
    liquid_of,
    wet_of,
    shown_rows,
    solid_shape,
    tile_of,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence

    from fights.present.map.draw import Frame, Viewport

NO_ORIGIN = -1  # a mark's `ocol`, `orow` when it has no origin (its `dx`, `dy` are 0 without a direction)
SPILL = 1  # the cells round the window whose marks are sent too: their shapes spill over its edge
FIRE = "fire"  # a fiery area's effect kind (web-fire-areas)
SHOT = "shot"  # a flight's effect kind (web-shot-lines)
PUFF = "_puff"  # a spill's burn's effect kind: the spill's kind and this (spills: "acid_puff")
GORE_FIELDS = ("cut", "over", "share", "gore", "left", "tone")  # a mark's gore fields, its ground entry's 11th element
SOIL_STEP = 0.05  # a look's share of a fighter's soil is rounded to this (fighter-soil: the stained labels)
OLD_SHARES = {FL.LIGHT: 0.1, FL.NORMAL: 0.3, FL.HEAVY: 0.6}  # a fall's `share` by its force, in a save without it
RIGHT = FL.RIGHT  # the side a lying fighter's label falls to with nothing known (web-lying-labels): clockwise
FIRE_TILES = frozenset({"fire", "fireplace", "brazier"})  # tiles whose light flickers like a fire's
NAMED_KINDS = frozenset({"neon_sign", "strobe"})  # tiles whose light is a kind of its own
LIGHT_FIELDS_KEPT = 64  # _LIGHT_FIELDS is emptied when it holds more than this
_LIGHT_FIELDS: dict = {}  # (map, tileset, trap state, window, shift) -> (grid, light_field())
_SOLID_FIELDS: dict = {}  # (map, tileset, trap state, window, shift) -> (grid, solid_field())
SOLID_INK = ("#9e9e9e", "#202326")  # a standing cell's fg and bg when its tile sets none (web-map-3d)


def ground_layers(
    grid: dict,
    chars: Iterable[dict],
    marks: Iterable[Mapping],
    window: Viewport | None,
    *,
    fog: Mapping | None,
    tileset: str | dict | None,
    anim: Sequence[Frame] = (),
    before: Iterable[Mapping] | None = None,
    sides: Mapping[str, int] | None = None,
    paths: Iterable[tuple[str, Sequence[Sequence[int]]]] = (),
    look: tuple | None = None,
    turn_paths: Iterable[tuple[str, Sequence[Sequence[int]]]] = (),
    round_no: int = 0,
    spills: Iterable[Mapping] = (),
    actor: str | None = None,
    calls: Sequence[tuple] = (),
) -> dict:
    """The ground layers' `kit.Map` fields: `ground`, `raised`, `living`, `lying`, `fog`, `mark_style`, `effects`...

    `marks`: a state's marks (engine cells, the newest last; they only grow, stacking-marks); `window`: the cells
    drawn (None: the whole map, its first level's rows when it has levels); `anim`: the motion playing (its frames'
    fiery areas become `effects`, fire_effects()); `before`: the marks before the change shown (the marks past their
    count are the ones it made: `fresh_from` is the index of the first of them in `ground`, its length when none; None:
    none is fresh); `round_no`: the state's round (marks.round_of()), the node's `round`. A ground entry's 9th element
    is its mark's round (mark_round()), so an entry depends only on its mark, the window and the level (the web appends
    it, never changes it); `sides`: the side each lying fighter falls to (remember_sides(); one missing falls RIGHT);
    `paths`: the turn's previews ((kind, engine cells), draw.Previews.paths()), each sent whole even where it leaves the
    window (the client clips it, and a line leaving the window still points the right way; web-path-lines); `look`:
    (sides, colors, palette), map_text()'s, for the `figures` (creature-icons: the fighters with an icon, figures_of(),
    and per frame of `anim` as `figure_frames`; None: none, as map_text() without `floor_flag` draws them) and their
    `icons` and `baselines` (glyph-icons: each icon's baseline in view box units, icons.baseline()), `upright` the ids
    of the figures as tall as a person in 3D (upright()). `portraits` and `portrait_of` (fighter-portraits): those of
    the fighters shown, at any frame (portraits_of()); `falls` (map-3d-ragdoll) how those who collapse in 3D fell
    (falls_of()), `lost` (dismemberment) what came off them (lost_of()), `twitches` how they move once they lie there
    (twitches_of()). `turn_paths`: the previews the turn playing in
    `anim` was chosen with, as `path_frames` (path_frames()). `liquid` (liquid-surfaces): the window's cells and one
    round it whose tile has a `liquid`, by liquid (liquid_cells()). `flames` (standing-flames): likewise those whose
    tile has `flames` (flame_cells()). `light` (web-dynamic-lighting): the map's walls, cover and lights for the
    client's light pass
    (light_field()). Gore-effects: each ground entry's 11th element is the mark's gore fields (GORE_FIELDS, {} without
    any), each living entry's 4th the fighter's soil (soil_shares(), fighter-soil; a lying entry's 5th, after its side)
    and its last, the fighter's material and colour when not plain blood (stain_look()), `cold` the cells whose tile is
    cold (as `flames`), `gore` the data root's flag (settings.gore()) and `gore_overkill` the one that raises its caps
    (settings.gore_overkill()), `gore_most_covered` and `gore_spare_face` how the 3D cards are stained; a motion's
    gore bursts are `effects` too (gore_effects()). `rips` (torn-clothes): {fighter id: rips_on()} of those whose
    portrait has layers, with `tearing` and `shoes_slip` (settings.tearing(), settings.shoes_slip()). `spills`
    (spills): the state's spills, sent as `spills` (spill_cells()); a motion's sprays and burns are `effects`
    (spray_effects()). Side-overlay: each living entry's 5th element is its material and colour ("" for plain blood),
    its 6th the fighter's side colour as a hex (side_hex()) and its 7th their label (overlay_label()). Map-3d-motion:
    `living_frames` the `living` entries at each frame of `anim` (living_of() with the frame's `fighters`), and
    `strikes` each frame's strike and the flashes on the fighters' cells (strikes_of(); `actor`: the id of the turn's
    actor, None: no strike). `calls`: the callouts shown (callout_specs() entries) as the node's `calls`, each on the
    cell it is about, and `call_frames` those of each frame of `anim` (calls_of()).
    """
    win_x, win_y, cols, rows = (
        (window.x0, window.y0, window.cols, window.rows) if window is not None else (0, 0, grid["w"], grid["h"])
    )
    dx0, dy0 = -win_x, -win_y

    def near(cell: Sequence[int]) -> bool:
        return win_x - SPILL <= cell[0] < win_x + cols + SPILL and win_y - SPILL <= cell[1] < win_y + rows + SPILL

    marks = tuple(marks)
    made = len(tuple(before)) if before is not None else len(marks)  # the marks past these, the change shown made
    ground = []
    indices = []  # each entry's mark's index in `marks`
    fresh_from = None
    for i, m in enumerate(marks):
        at = m.get("at")
        if at is None or not near(at):
            continue
        if i >= made and fresh_from is None:
            fresh_from = len(ground)
        indices.append(i)
        d = (m.get("dir") or (0, 0)) if m["kind"] in MK.DIRECTED else (0, 0)
        origin = m.get("origin")
        ox, oy = (origin[0] + dx0, origin[1] + dy0) if origin is not None else (NO_ORIGIN, NO_ORIGIN)
        ground.append(
            (
                at[0] + dx0,
                at[1] + dy0,
                m["kind"],
                int(m.get("seed", 0)),
                int(d[0]),
                int(d[1]),
                ox,
                oy,
                mark_round(m),
                m.get("blood") or "",
                {k: m[k] for k in GORE_FIELDS if m.get(k) is not None},
            )
        )
    raised = tuple(
        (x + dx0, y + dy0)
        for y in range(win_y, win_y + rows)
        for x in range(win_x, win_x + cols)
        if (x, y) in grid["cells"] and R.blocking(grid, (x, y))
    )
    chars = tuple(chars)
    span = (win_y, win_y + rows)
    living = living_of(chars, look, tileset, (dx0, dy0), span)
    living_frames = tuple(living_of(chars, look, tileset, (dx0, dy0), span, moved=f.fighters) for f in anim)
    sides = sides or {}
    figured = {R.fid(c) for c in chars if has_figure(c)} if look is not None else set()
    by_id = {R.fid(c): c for c in chars}
    lain = lying_cells(grid, chars, figured)
    lying = tuple(
        (x + dx0, y + dy0, f, sides.get(f, RIGHT), soil_shares(by_id.get(f)), *stain_look(by_id.get(f) or {}))
        for f, (x, y) in lain.items()
        if near((x, y))
    )
    names = [c["name"] for c in chars]
    covered = tuple(
        (
            x + dx0,
            y + dy0,
            f,
            sides.get(f, RIGHT),
            soil_shares(c),
            *(stain_look(c) or ("",)),
            label_of(c["name"], names),
        )
        for f, c, (x, y) in covered_bodies(grid, chars, {*lain, *figured})
        if near((x, y))
    )
    figures: tuple = ()
    frames: tuple = ()
    if look is not None and figured:
        figures = figures_of(grid, chars, look, (dx0, dy0), near)
        frames = tuple(figures_of(grid, chars, look, (dx0, dy0), near, moved=frame.fighters) for frame in anim)
    icon_names = sorted({f[4] for f in (*figures, *(f for fr in frames for f in fr))})
    shown = {e[2] for es in (living, *living_frames) for e in es} | {e[2] for e in (*lying, *covered)}
    shown |= {f for f, c in by_id.items() if layered(c)}  # one off the map may have left a shoe on it
    portraits, portrait_of = portraits_of(by_id[f] for f in sorted(shown) if f in by_id)
    style = marks_of(load_tileset(tileset))
    return {
        "figures": figures,
        "figure_frames": frames,
        "icons": {n: tuple((cls, tag, dict(attrs), dots) for cls, tag, attrs, dots in IC.load(n)) for n in icon_names},
        "baselines": {n: IC.baseline(n) for n in icon_names},
        "upright": tuple(sorted(f for f in {x[3] for x in figures} if upright(by_id[f]))),
        "portraits": portraits,
        "portrait_of": portrait_of,
        "falls": (falls := falls_of((e[2] for e in (*lying, *covered)), by_id, portraits, portrait_of)),
        "lost": lost_of(falls, by_id),
        "twitches": twitches_of(falls, by_id),
        "effects": (
            *fire_effects(anim, (dx0, dy0), near),
            *gore_effects(anim, (dx0, dy0), near),
            *shot_effects(anim, (dx0, dy0), grid),
            *spray_effects(anim, (dx0, dy0), near),
        ),
        "spills": spill_cells(spills, (dx0, dy0), near),
        "ground_frames": ground_frames(anim, indices, made),
        "ground": tuple(ground),
        "round": int(round_no),
        "fresh_from": fresh_from if fresh_from is not None else len(ground),
        "raised": raised,
        "living": living,
        "living_frames": living_frames,
        "calls": calls_of(calls, (dx0, dy0), span),
        "call_frames": tuple(calls_of(f.calls, (dx0, dy0), span) for f in anim),
        "strikes": strikes_of(anim, chars, actor, (dx0, dy0), span),
        "lying": lying,
        "covered": covered,
        "fog": {"density": float(fog["density"]), "color": fog.get("color") or FOG_COLOR} if fog else None,
        "mark_style": {
            "opacity": style["opacity"],
            "blood": style["blood"],
            "scorch": style["scorch"],
            "paths": dict(PATH_COLORS),
        },
        "liquid": liquid_cells(grid, tileset, (win_x, win_y, cols, rows), (dx0, dy0)),
        "wet": wet_cells(grid, tileset, (win_x, win_y, cols, rows), (dx0, dy0)),
        "flames": flame_cells(grid, tileset, (win_x, win_y, cols, rows), (dx0, dy0)),
        "cold": cold_cells(grid, tileset, (win_x, win_y, cols, rows), (dx0, dy0)),
        "gore": SET.gore(),
        "gore_overkill": SET.gore_overkill(),
        "gore_most_covered": SET.gore_most_covered(),
        "gore_spare_face": SET.gore_spare_face(),
        "rips": {
            f: torn for f in sorted(shown) if f in by_id and (torn := rips_on(by_id[f], (win_x, win_y, cols, rows)))
        },
        "tearing": SET.tearing(),
        "shoes_slip": SET.shoes_slip(),
        "paths": tuple((kind, tuple((c[0] + dx0, c[1] + dy0) for c in cells)) for kind, cells in paths),
        "path_frames": path_frames(anim, turn_paths, (dx0, dy0)),
        "light": light_field(grid, tileset, window, (dx0, dy0)),
    }


def calls_of(specs: Sequence[tuple], shift: tuple[int, int], rows: tuple[int, int]) -> tuple:
    """The callouts `specs` (callout_specs()) as `(col, row, text, style)`, the cell each is about.

    Not placed: the client puts each beside its fighter inside the view, or hangs it over their head in 3D. `shift` and
    `rows` as living_of()'s: the ones on another level are left out.
    """
    return tuple(
        (x + shift[0], y + shift[1], text, f"{style} on {CALLOUT_BG}")
        for _, (x, y), text, style, *_ in specs
        if rows[0] <= y < rows[1]
    )


def living_of(
    chars: Sequence[dict],
    look: tuple | None,
    tileset: str | dict | None,
    shift: Sequence[int],
    rows: tuple[int, int],
    *,
    moved: Mapping[str, Sequence[int]] | None = None,
) -> tuple[tuple, ...]:
    """The `living` entries of `chars` (ground_layers()): `[col, row, key, soil, material, colour, label]` each.

    Every fighter on the grid whose row is in `rows` (the window's, [first, past]), at their position plus `shift`;
    `moved` (an animation frame's `fighters`, {id: top-left cell}) puts the ones it names there instead, living
    (map-3d-motion: the 3D view's cards move with the frames).
    """
    moved = moved or {}
    names = [c["name"] for c in chars]
    out = []
    for c in chars:
        f = R.fid(c)
        if f in moved:
            p = tuple(moved[f])
        elif not R.on_grid(c) or (p := R.position(c)) is None:
            continue
        if not rows[0] <= p[1] < rows[1]:
            continue
        out.append(
            (
                p[0] + shift[0],
                p[1] + shift[1],
                f,
                soil_shares(c),
                (stain_look(c) or ("",))[0],
                side_hex(c, look, tileset),
                overlay_label(c, names),
            )
        )
    return tuple(out)


def strikes_of(
    anim: Sequence[Frame], chars: Sequence[dict], actor: str | None, shift: Sequence[int], rows: tuple[int, int]
) -> tuple:
    """Each frame's strike and the flashes on its fighters' cells (map-3d-motion), {} for a frame with neither.

    `strike`: `[actor, col, row]` in a frame of phase ACT whose `flash` puts a full flash (a colour, not a fade's
    `(colour, share)`) on a cell another fighter stands on in that frame, the first such cell; `flash`: `[col, row,
    colour, share]` of every flashed cell a fighter stands on (share 1 for a full flash), so the 3D view draws their
    card in it. Cells in the node's cells (`shift` added); `rows` as living_of()'s: a flash on another level is that
    level's to show.
    """
    dx, dy = int(shift[0]), int(shift[1])
    out = []
    for frame in anim:
        if not frame.flash:
            out.append({})
            continue
        taken: dict[tuple[int, int], str] = {}
        for c in chars:
            f = R.fid(c)
            top = frame.fighters.get(f) or (R.position(c) if R.on_grid(c) else None)
            if top is not None:
                taken.update(dict.fromkeys(R.square(tuple(top), R.foot(c)), f))
        got: dict = {}
        flashed = []
        for cell, value in frame.flash.items():
            who = taken.get(tuple(cell))
            if who is None or not rows[0] <= cell[1] < rows[1]:
                continue
            colour, share = (value, 1.0) if isinstance(value, str) else (value[0], float(value[1]))
            flashed.append([cell[0] + dx, cell[1] + dy, colour, share])
            if (
                frame.phase == ACT
                and actor is not None
                and who != actor
                and isinstance(value, str)
                and value != FALL_BG  # a landing is no blow
                and "strike" not in got
            ):
                got["strike"] = [actor, cell[0] + dx, cell[1] + dy]
        if flashed:
            got["flash"] = flashed
        out.append(got)
    return tuple(out)


def side_hex(c: dict, look: tuple | None, tileset: str | dict | None) -> str:
    """`c`'s side colour as `#rrggbb` (side-overlay): their label's, unfaded (draw.side_color(), `look`'s sides).

    `look` = (sides, colors, palette, ...), map_text()'s; None: the fighter's own side, colours given out afresh.
    """
    sides, colors, palette = look[:3] if look is not None else (None, {}, palette_of(tileset))
    col = side_color(c, sides, colors, palette)
    return col if col.startswith("#") else Color.parse(col).get_truecolor().hex


def overlay_label(c: dict, names: Sequence[str]) -> str:
    """The label map_text() draws for `c` (label_of(); a sleeper's initial and SLEEP_GLYPH), for the side overlay."""
    label = label_of(c["name"], names)
    return label[0] + SLEEP_GLYPH if R.st(c).get("asleep") else label


def light_kind(tile_name: str, tile: Mapping) -> str:
    """How a light flickers in the browser: `fire`, `lava`, `water`, `neon_sign`, `strobe` or `steady`.

    `fire` for a tile with flames or one named in FIRE_TILES; `lava` or `water` for a tile with that liquid; a tile
    named in NAMED_KINDS is its name; any other light is `steady`.
    """
    if flames_of(tile) or tile_name in FIRE_TILES:
        return "fire"
    liquid = liquid_of(tile)
    if liquid in {"lava", "water"}:
        return liquid
    return tile_name if tile_name in NAMED_KINDS else "steady"


def light_field(grid: dict, tileset: str | dict | None, window: Viewport | None, shift: Sequence[int]) -> dict:
    """The map's light for the client's light pass (web-dynamic-lighting), in the text's cells (`shift` added).

    `bounds` [x, y, w, h]: the level shown (the whole map without levels) and one cell round it; `opaque`: the cells
    there that stop light (R.opaque(), so off the map too); `cover` [x, y, cover, object]
    (resolve.cover_groups()'s number: an object doesn't shade itself); `lights` [x, y, N, colour, kind]
    for each cell of the level giving light, through its entry as the fight shows it, else its tile (light_map()'s
    reading), `colour` its `light_color` else LIGHT_COLOR, `kind` light_kind()'s, then each ceiling light of the level
    (the grid's `ceiling_lights`, ceiling-lights: `kind` fire, blink or steady); `dark`; `lit`: on a dark map the
    rules' lit cells (R.lit_cells()) in the window and one cell round it, else None; `model`: the engine's numbers
    (light.MODEL); `look` (lighting-config): the active setting's lighting (settings.lighting()) without its
    `effects`, every key filled. Cached per map, tileset, trap state, window, shift and look, so an unchanged map
    sends the same value.
    """
    ts = load_tileset(tileset)
    win = (window.x0, window.y0, window.cols, window.rows) if window is not None else (0, 0, grid["w"], grid["h"])
    sx, sy = int(shift[0]), int(shift[1])
    lighting = SET.lighting()
    key = (id(grid), ts.get("name"), R.trap_key(grid), win, (sx, sy), id(lighting))
    hit = _LIGHT_FIELDS.get(key)
    if hit is not None and hit[0] is grid:
        return hit[1]
    x0, y0, cols, rows = win
    cells = grid["cells"]
    band = R.level_of((x0, y0), grid) * (grid["h"] + 1)  # the first row of the level shown
    bx0, by0, bw, bh = -1, band - 1, grid["w"] + 2, grid["h"] + 2
    shown = shown_rows(grid)
    opaque, cover, lights = [], [], []
    covers = grid.get("cover_cells") or {}
    groups = grid.get("cover_groups") or {}
    for y in range(by0, by0 + bh):
        for x in range(bx0, bx0 + bw):
            cell = (x, y)
            if R.opaque(grid, cell):
                opaque.append((x + sx, y + sy))
            if cell not in cells:
                continue
            if cell in covers:
                cover.append((x + sx, y + sy, int(covers[cell]), groups.get(cell, 0)))
            e = R.shown_entry(grid, cell) or {}
            n, colour = e.get("light"), e.get("light_color")
            name, tile = tile_of(grid, cell, ts, shown[y][x])
            if not n:
                n, colour = tile.get("light"), tile.get("light_color")
            if n:
                lights.append((x + sx, y + sy, n, colour or LIGHT_COLOR, light_kind(name, tile)))
    for (x, y), n, colour, kind in grid.get("ceiling_lights") or ():  # the level shown's: no glyph, only light
        if band <= y < band + grid["h"]:
            lights.append((x + sx, y + sy, n, colour or LIGHT_COLOR, kind))
    lit = None
    if grid.get("dark"):
        lit = tuple(
            sorted(
                (x + sx, y + sy)
                for x, y in R.lit_cells(grid)
                if x0 - SPILL <= x < x0 + cols + SPILL and y0 - SPILL <= y < y0 + rows + SPILL
            )
        )
    out = {
        "bounds": (bx0 + sx, by0 + sy, bw, bh),
        "opaque": tuple(opaque),
        "cover": tuple(cover),
        "lights": tuple(lights),
        "dark": bool(grid.get("dark")),
        "lit": lit,
        "model": LT.MODEL,
        "look": look_of(lighting),
    }
    if len(_LIGHT_FIELDS) >= LIGHT_FIELDS_KEPT:
        _LIGHT_FIELDS.clear()
    _LIGHT_FIELDS[key] = (grid, out)
    return out


def solid_field(grid: dict, tileset: str | dict | None, window: Viewport | None, shift: Sequence[int]) -> dict:
    """The window's standing cells for the client's 3D view (web-map-3d), in the text's cells (`shift` added).

    `at` [col, row]: the window's first cell in the text's cells; `shapes`: each shape `[height, inset, face, fg, bg]`
    once (solid_shape() of the cell's tile as map_text() draws it, with the tile's own colours, SOLID_INK where it
    sets none); `cells`: the window's rows, each cell 0 (flat) or k for `shapes[k - 1]`; `open` and `up`
    (map-3d-levels): its open-air cells and its stairs, `[col, row]` each, none on a map with one level. Cached as
    light_field() is (the tileset by its identity too, so a saved one is read again).
    """
    ts = load_tileset(tileset)
    x0, y0, cols, rows = (
        (window.x0, window.y0, window.cols, window.rows) if window is not None else (0, 0, grid["w"], grid["h"])
    )
    sx, sy = int(shift[0]), int(shift[1])
    key = (id(grid), id(ts), ts.get("name"), R.trap_key(grid), (x0, y0, cols, rows), (sx, sy))
    hit = _SOLID_FIELDS.get(key)
    if hit is not None and hit[0] is grid:
        return hit[1]
    shown = shown_rows(grid)
    shapes: dict[tuple, int] = {}
    levels: dict[str, list[tuple[int, int]]] = {"open": [], "up": []}
    out_rows = []
    for y in range(y0, y0 + rows):
        row = []
        for x in range(x0, x0 + cols):
            cell = (x, y)
            if cell not in grid["cells"]:
                row.append(0)
                continue
            for kind, there in levels.items():
                if grid["cells"][cell].get(kind):
                    there.append((x + sx, y + sy))
            tile = tile_of(grid, cell, ts, shown[y][x])[1]
            shape = solid_shape(grid, cell, tile)
            if shape is None or grid["cells"][cell].get("open"):  # over open air stands nothing: the tile is the edge's
                row.append(0)
                continue
            fg, bg = (tile.get(k) for k in ("fg", "bg"))
            look = (
                *shape,
                fg if fg not in {None, "default"} else SOLID_INK[0],
                bg if bg not in {None, "default"} else SOLID_INK[1],
            )
            row.append(shapes.setdefault(look, len(shapes) + 1))
        out_rows.append(tuple(row))
    out = {"at": (x0 + sx, y0 + sy), "shapes": tuple(shapes), "cells": tuple(out_rows)}
    out |= {kind: tuple(there) for kind, there in levels.items()}
    if len(_SOLID_FIELDS) >= LIGHT_FIELDS_KEPT:
        _SOLID_FIELDS.clear()
    _SOLID_FIELDS[key] = (grid, out)
    return out


def liquid_cells(
    grid: dict, tileset: str | dict | None, window: Sequence[int], shift: Sequence[int]
) -> dict[str, tuple[tuple[int, int], ...]]:
    """{liquid: cells} of the `window` (x, y, cols, rows) and SPILL cells round it whose tile has a `liquid`.

    The tile is the one map_text() draws (tile_of() on the shown rows), whatever stands on the cell: the marks are
    cut and treated there even under a body. The cells are shifted by `shift` into the text's own cells.
    """
    out: dict[str, list] = {kind: [] for kind in LIQUIDS}
    ts = load_tileset(tileset)
    if not any(liquid_of(t) for t in ts["tiles"].values()):
        return dict.fromkeys(LIQUIDS, ())
    x0, y0, cols, rows = window
    shown = shown_rows(grid)
    for y in range(y0 - SPILL, y0 + rows + SPILL):
        for x in range(x0 - SPILL, x0 + cols + SPILL):
            if (x, y) not in grid["cells"]:
                continue
            kind = liquid_of(tile_of(grid, (x, y), ts, shown[y][x])[1])
            if kind:
                out[kind].append((x + shift[0], y + shift[1]))
    return {kind: tuple(cells) for kind, cells in out.items()}


def wet_cells(grid: dict, tileset: str | dict | None, window: Sequence[int], shift: Sequence[int]) -> dict:
    """The shallow wet floors (wet-surfaces) of the `window` (x, y, cols, rows) and SPILL cells round it.

    `{"water": cells, "oil": cells, "fg": {liquid: colour}, "shift": [dx, dy], "light": bool}`: the cells whose
    tile (the one map_text() draws, as liquid_cells() finds it) has that `wet`, shifted by `shift` into the text's own
    cells; `fg` the colour the film is inked from (the first wet tile of that liquid with one); `shift` itself, so the
    client seeds the puddle's ragged edge by the map's cells and a pan keeps it; `light` whether the tileset's floor
    is light (light_floor()).
    """
    ts = load_tileset(tileset)
    fg = {}
    for t in ts["tiles"].values():
        if (kind := wet_of(t)) and kind not in fg and t.get("fg") not in {None, "default"}:
            fg[kind] = t["fg"]
    out: dict[str, list] = {kind: [] for kind in WETS}
    if any(wet_of(t) for t in ts["tiles"].values()):
        x0, y0, cols, rows = window
        shown = shown_rows(grid)
        for y in range(y0 - SPILL, y0 + rows + SPILL):
            for x in range(x0 - SPILL, x0 + cols + SPILL):
                if (x, y) in grid["cells"] and (kind := wet_of(tile_of(grid, (x, y), ts, shown[y][x])[1])):
                    out[kind].append((x + shift[0], y + shift[1]))
    return {
        **{kind: tuple(cells) for kind, cells in out.items()},
        "fg": fg,
        "shift": (int(shift[0]), int(shift[1])),
        "light": light_floor(ts),
    }


LIGHT_FLOOR = 0.5  # a floor background brighter than this (luminance 0..1) is a light tileset's


def light_floor(ts: Mapping) -> bool:
    """Whether a tileset's floor is light (its background's luminance over LIGHT_FLOOR): the light tileset's look.

    The client dilutes a stain on a puddle toward that tone's inks (wet-surfaces).
    """
    bg = ts["tiles"][ts["floor"]].get("bg")
    if not isinstance(bg, str) or not bg.startswith("#") or len(bg) != len("#rrggbb"):
        return False
    r, g, b = (int(bg[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > LIGHT_FLOOR


def walked_paths(
    ev: object, previewed: Iterable[tuple[str, Sequence[Sequence[int]]]], start: Sequence[int] | None = None
) -> tuple:
    """The paths a turn plays with (path_frames()): the walks it made, the aim it was chosen with.

    `move` from the outcome's move before the action (or a flight), `then` from its move after it, each from the
    cell it left: what was walked, not what was previewed (an action that walks on its own, a closing step the AI
    picks with no destination, previews none); a flight from `start` (the actor's cell before the turn). `line` from
    the previews (`previewed`, Previews.paths()): the aim.
    """
    previewed = tuple(previewed)
    out = [p for p in previewed if p[0] == "line"]
    after = ev.first(EV.Moved, phase="after")  # type: ignore[attr-defined]
    if after is not None and after.path:
        out.append(("then", (tuple(after.frm), *(tuple(c) for c in after.path))))
    before = ev.first(EV.Moved, phase="before")  # type: ignore[attr-defined]
    fled = ev.first(EV.Fled)  # type: ignore[attr-defined]
    walk = before if before is not None and before.path else None
    if walk is not None:
        out.append(("move", (tuple(walk.frm), *(tuple(c) for c in walk.path))))
    elif fled is not None and fled.path:
        out.append(("move", (*((tuple(start),) if start is not None else ()), *(tuple(c) for c in fled.path))))
    return tuple(out)


def path_frames(
    anim: Sequence[Frame], paths: Iterable[tuple[str, Sequence[Sequence[int]]]], shift: tuple[int, int]
) -> tuple:
    """The turn's previews at each frame of `anim`, in the node's cells (`shift` from the engine's).

    The move's and the move after's (`move`, `then`) on every frame, until the turn ends; a throw's or shot's line
    (`line`) only on the action's frames (ACT). () without frames or previews.
    """
    paths = tuple(paths)
    if not anim or not paths:
        return ()
    dx, dy = shift
    moved = tuple((kind, tuple((c[0] + dx, c[1] + dy) for c in cells)) for kind, cells in paths)
    return tuple(tuple(p for p in moved if p[0] != "line" or f.phase == ACT) for f in anim)


def lying_cells(grid: dict, chars: Iterable[dict], figured: Collection[str] = ()) -> dict[str, tuple[int, int]]:
    """{fighter id: label cell} of the fighters lying down (web-lying-labels), in engine cells.

    The prone (R.has(), which counts the down and the unconscious) and the asleep on the grid, at their position (a
    big fighter's top-left cell); the dead whose body bodies() draws, at their `died_at`, unless a fighter on the
    grid stands on it (their label or footprint is what is drawn there) and they aren't in `figured` (the ids drawn
    as a figure, creature-icons: their figure lies there whoever stands on it; the client turns only the figure).
    """
    chars = tuple(chars)
    out: dict[str, tuple[int, int]] = {}
    taken = set()
    for c in chars:
        if R.on_grid(c) and (p := R.position(c)) is not None:
            taken.update(R.cells_of(c))
            if R.has(c, "prone") or R.st(c).get("asleep"):
                out[R.fid(c)] = p
    for cell, c in bodies(grid, chars).items():
        if cell not in taken or R.fid(c) in figured:
            out[R.fid(c)] = (cell[0], cell[1])
    return out


def covered_bodies(
    grid: dict, chars: Iterable[dict], shown: Collection[str]
) -> Iterator[tuple[str, dict, tuple[int, int]]]:
    """`(id, fighter, cell)` of the bodies on the map that aren't in `shown` (web-map-3d).

    The flat map writes one label a cell, so lying_cells() leaves out a body someone stands on, or another died over.
    The 3D view has room for them all.
    """
    for c in chars:
        if R.fid(c) not in shown:
            yield from ((R.fid(c), c, cell) for cell in bodies(grid, [c]))


def upright(c: dict) -> bool:
    """`c`, drawn as an icon, stands as tall as a person in the 3D view: a humanoid on one cell (a ghoul)."""
    return R.foot(c) == 1 and R.creature_type(c) == "humanoid"


def portraits_of(chars: Iterable[dict]) -> tuple[dict[str, dict], dict[str, str]]:
    """These fighters' portraits by name (Portrait.wire()) and {fighter id: name} (fighter-portraits).

    A fighter whose sheet names none, or one that can't be loaded, is in neither: drawn as without one.
    """
    portraits: dict[str, dict] = {}
    of: dict[str, str] = {}
    for c in chars:
        name = c.get("portrait")
        if not name:
            continue
        try:
            portraits[name] = PT.load(name).wire()
        except PT.PortraitError:
            continue
        of[R.fid(c)] = name
    return portraits, of


def layered(c: dict) -> bool:
    """Whether `c` has rips and a portrait whose garments they tear (its `layers`: fighter-portraits)."""
    if not RP.rips_of(R.st(c)) or not c.get("portrait"):
        return False
    try:
        return "layers" in (PT.load(c["portrait"]).parts or {})
    except PT.PortraitError:
        return False


def rips_on(c: dict, window: tuple[int, int, int, int]) -> tuple[tuple, ...]:
    """`c`'s rips on the wire (torn-clothes): `(kind, hp, seed, part, side, cell)` each; () when nothing shows them.

    `cell` is where they stood as `(col, row)` of the window (`x0, y0, cols, rows`), None when it isn't in it (another
    level's: that one's node has it) or when the rip has none.
    """
    if not layered(c):
        return ()
    x0, y0, cols, rows = window

    def cell(at: Sequence[int] | None) -> tuple[int, int] | None:
        inside = at is not None and x0 <= at[0] < x0 + cols and y0 <= at[1] < y0 + rows
        return (at[0] - x0, at[1] - y0) if inside else None

    return tuple((r["kind"], r["hp"], r["seed"], r["part"], r["side"], cell(r.get("at"))) for r in RP.rips_of(R.st(c)))


def figures_of(
    grid: dict,
    chars: Iterable[dict],
    look: tuple,
    shift: Sequence[int],
    near: Callable[[Sequence[int]], bool],
    *,
    moved: Mapping[str, Sequence[int]] | None = None,
) -> tuple[tuple, ...]:
    """The fighters drawn as their icon (creature-icons): `(col, row, size, key, icon, colour)` each, in node cells.

    Every fighter with an icon (has_figure()) whose footprint touches the window or the cell round it (`near`): at
    their position, a body at its `died_at` (as bodies() finds it) first so the living are drawn over it; `moved`
    (an animation frame's `fighters`, {id: top-left cell}) puts the ones it names there instead, living. `col, row`
    is the footprint's top-left plus `shift`, `size` its cells per side, `colour` figure_colour()'s.
    """
    chars = tuple(chars)
    moved = moved or {}
    dx, dy = int(shift[0]), int(shift[1])
    dead_at = {R.fid(c): cell for cell, c in bodies(grid, [c for c in chars if R.fid(c) not in moved]).items()}
    out: list[tuple[int, tuple]] = []
    for c in chars:
        if not has_figure(c):
            continue
        f = R.fid(c)
        if f in moved:
            top, alive = tuple(moved[f]), True
        elif R.on_grid(c) and (p := R.position(c)) is not None:
            top, alive = p, True
        elif f in dead_at:
            top, alive = dead_at[f], False
        else:
            continue
        n = R.foot(c)
        if not any(near((top[0] + i, top[1] + j)) for i in range(n) for j in range(n)):
            continue
        colour = figure_colour(c, look, moving=f in moved)
        out.append((1 if alive else 0, (top[0] + dx, top[1] + dy, n, f, c["icon"], colour)))
    return tuple(fig for _, fig in sorted(out, key=lambda x: x[0]))


def falls_of(lying: Iterable[str], by_id: Mapping[str, dict], portraits: dict, portrait_of: dict) -> dict[str, tuple]:
    """`(side, force, seed, push, stood, room)` by id of those of `lying` who go limp in 3D (map-3d-ragdoll).

    Those whose `fell` says how they died, or were downed where they still lie (falls.py), and
    whose portrait has parts. One killed as they lay thrown has that fall seventh; one whose fall was between levels
    its `drop` eighth, the seventh then None when there is none. An entry with neither has six.
    """
    out = {}
    for f in lying:
        s = R.st(by_id[f]) if f in by_id else {}
        fell = s.get("fell")
        cell = s.get("died_at") or (s["position"] if FL.lies_thrown(s) else None)
        if fell and "force" in fell and cell and portraits.get(portrait_of.get(f), {}).get("parts"):
            seed = FL.seed_of(f, cell)
            out[f] = _fall_entry(f, fell, seed)
    return out


def _fall_entry(fid: str, fell: Mapping, seed: int) -> tuple:
    """falls_of()'s entry of one fall of fighter `fid`, with the one before it in it.

    The one before has its own seed if it was on another cell (`at`: they were pushed over an edge as they lay). A save
    from before `room` was recorded has all of it on every side; a first fall without `stood` was from standing.
    """
    room = fell.get("room") or [FL.FAR] * len(FL.SIDES)
    entry = (fell["side"], fell["force"], seed, fell["push"], fell.get("stood", True), room)
    was = fell.get("after")
    after = _fall_entry(fid, was, FL.seed_of(fid, was["at"]) if "at" in was else seed) if was else None
    if drop := fell.get("drop"):
        return (*entry, after, drop)
    return entry if after is None else (*entry, after)


def lost_of(falls: Iterable[str], by_id: Mapping[str, dict]) -> dict[str, tuple]:
    """`(harm, over, parts)` by id of the bodies in `falls` that lost some part (dismemberment); none unless both gore
    flags are on.
    """  # noqa: D205  the summary is one sentence over two lines
    if not (SET.gore() and SET.gore_overkill()):
        return {}
    lost = {f: R.st(by_id[f])["fell"].get("lost") for f in falls}
    return {f: (x["harm"], x["over"], x["parts"]) for f, x in lost.items() if x}


def twitches_of(falls: Iterable[str], by_id: Mapping[str, dict]) -> dict[str, tuple]:
    """`(state, share)` by id of those in `falls`: how a body that lies moves by itself in 3D (map-3d-ragdoll).

    `state`: `dead`, `out` (down for good) or `awake`; `share`: of the max HP, what the blow that caused it took (0: one
    asleep). One killed as they lay thrown has the share of that first fall third. They are beside the entry in
    `falls`, not in it: another entry is another fall.
    """
    out = {}
    for f in falls:
        s = R.st(by_id[f])
        fell = s["fell"]
        state = "dead" if R.dead_status(s) else "out" if FL.is_limp(s) else "awake"
        out[f] = (state, 0 if state == "awake" and s.get("asleep") else share_of(fell))
        if was := fell.get("after"):
            out[f] += (share_of(was),)
    return out


def share_of(fell: Mapping) -> float:
    """The share of the max HP a fall's blow took; by its force in a save from before it was recorded."""
    return fell["share"] if "share" in fell else OLD_SHARES[fell["force"]]


def is_lying(c: dict) -> bool:
    """`c` lies down: prone (down and unconscious count), asleep, or dead with a `died_at` cell."""
    if R.dead(c):
        return bool(R.st(c).get("died_at"))
    return R.position(c) is not None and FL.is_down(R.st(c))


def remember_sides(
    sides: Mapping[str, int], chars: Iterable[dict], before: Callable[[], Iterable[dict] | None], actor: str | None
) -> dict[str, int]:
    """The side each fighter lying in `chars` falls to (web-lying-labels): `sides` kept, the new ones worked out.

    `sides`: the sides remembered so far (a fighter no longer lying is dropped); `before`: the fighters before the
    change shown (called only when a fighter lies with no side yet; None: not known, as a resumed fight's); `actor`:
    that change's actor (None: no turn). A fighter lying now who didn't before falls away from the actor: the sign of
    their column minus the actor's; RIGHT when that is 0, with no actor, when they are the actor, or when `before`
    isn't known (they were lying already when the screen opened). The side the fight recorded (their `fell`:
    falls.py) comes before all this: the same on every screen and after a reload.
    """
    chars = tuple(chars)
    now = {R.fid(c): c for c in chars if is_lying(c)}
    out = {f: sides[f] for f in now if f in sides}
    out |= {f: fell["side"] for f, c in now.items() if (fell := R.st(c).get("fell"))}
    new = [f for f in now if f not in out]
    if not new:
        return out
    was = before()
    was_lying = {R.fid(c) for c in was if is_lying(c)} if was is not None else None
    by_id = {R.fid(c): c for c in chars}
    ax = FL.column_of(R.st(by_id[actor])) if actor in by_id else None
    for f in new:
        fresh = was_lying is not None and f not in was_lying and actor != f
        out[f] = FL.side_of(FL.column_of(R.st(now[f])), ax) if fresh else RIGHT
    return out


def mark_round(m: Mapping) -> int:
    """A mark's round (map-effects): its `round` when a whole number >= 0, else 0 (an older fight's)."""
    r = m.get("round")
    return r if isinstance(r, int) and not isinstance(r, bool) and r >= 0 else 0


def flame_cells(
    grid: dict, tileset: str | dict | None, window: Sequence[int], shift: Sequence[int]
) -> tuple[tuple[int, int], ...]:
    """The cells of the `window` (x, y, cols, rows) and SPILL round it whose tile has `flames`, in the text's cells.

    The tile is the one map_text() draws, whatever stands on the cell: a fighter in burning oil stands in the flames.
    """
    ts = load_tileset(tileset)
    if not any(flames_of(t) for t in ts["tiles"].values()):
        return ()
    x0, y0, cols, rows = window
    shown = shown_rows(grid)
    return tuple(
        (x + shift[0], y + shift[1])
        for y in range(y0 - SPILL, y0 + rows + SPILL)
        for x in range(x0 - SPILL, x0 + cols + SPILL)
        if (x, y) in grid["cells"] and flames_of(tile_of(grid, (x, y), ts, shown[y][x])[1])
    )


def stain_look(c: Mapping) -> tuple[str, ...]:
    """A living or lying entry's last element (gore-effects): `("material:colour",)`, `()` for plain blood.

    The material is the sheet's `gore` (blood when none), the colour its `blood` (empty when none): a fighter of plain
    blood in the tileset's colour carries nothing, so the client stains them in the default dark reds.
    """
    gore = c.get("gore") if isinstance(c.get("gore"), str) and c.get("gore") else MK.BLOOD
    blood = c.get("blood") if isinstance(c.get("blood"), str) else ""
    return () if gore == MK.BLOOD and not blood else (f"{gore}:{blood}",)


def soil_shares(c: dict | None) -> dict[str, float]:
    """`c`'s soil on the wire (fighter-soil): {look: its amount over max HP, rounded to SOIL_STEP}, looks above 0.

    {} when clean, without a max HP, or for no fighter.
    """
    if c is None:
        return {}
    s = R.st(c)
    top = s.get("max_hp")
    if not isinstance(top, (int, float)) or top <= 0:
        return {}
    shares = {k: round(round(v / top / SOIL_STEP) * SOIL_STEP, 2) for k, v in sorted(SOIL.soil_of(s).items())}
    return {k: v for k, v in shares.items() if v > 0}


def cold_cells(
    grid: dict, tileset: str | dict | None, window: Sequence[int], shift: Sequence[int]
) -> tuple[tuple[int, int], ...]:
    """The cells of the `window` (x, y, cols, rows) and SPILL round it whose tile is `cold`, in the text's cells."""
    ts = load_tileset(tileset)
    if not any(t.get("cold") is True for t in ts["tiles"].values()):
        return ()
    x0, y0, cols, rows = window
    shown = shown_rows(grid)
    return tuple(
        (x + shift[0], y + shift[1])
        for y in range(y0 - SPILL, y0 + rows + SPILL)
        for x in range(x0 - SPILL, x0 + cols + SPILL)
        if (x, y) in grid["cells"] and tile_of(grid, (x, y), ts, shown[y][x])[1].get("cold") is True
    )


def spill_cells(
    spills: Iterable[Mapping], shift: Sequence[int], near: Callable[[Sequence[int]], bool]
) -> dict[str, tuple]:
    """The spills of the window and SPILL cells round it (`near`), by kind: `(col, row, left, turns)` each.

    In the node's cells (`shift` added); `turns` the lifetime the spill was laid with (the film thins with `left /
    turns`).
    """
    out: dict[str, list] = {}
    for x in spills:
        at = x["at"]
        if near(at):
            out.setdefault(x["kind"], []).append((at[0] + shift[0], at[1] + shift[1], int(x["left"]), int(x["turns"])))
    return {k: tuple(v) for k, v in out.items()}


def spray_effects(
    anim: Sequence[Frame], shift: Sequence[int], near: Callable[[Sequence[int]], bool]
) -> tuple[dict, ...]:
    """A motion's sprays and burns (spills), in the node's cells.

    `{at, kind, origin, cells, aim, ms}` per spray, `{at, kind, cell}` per burn (kind `<spill>_puff`, "acid_puff");
    `at` as fire_effects()'s, `ms` its frame's own; a spray keeps its cells near the window (`near`; none: left out),
    `aim` None for a burst; a burn off the window is left out. The spill's kind is a spray's kind; a burn's is acid's.
    """
    out: list[dict] = []
    at = 0
    dx, dy = int(shift[0]), int(shift[1])
    for frame in anim:
        ms = round(frame.duration * MS_PER_S)
        for area in frame.spray:
            cells = [[c[0] + dx, c[1] + dy] for c in area.cells if near(c)]
            if cells:
                out.append(
                    {
                        "at": at,
                        "kind": area.kind,
                        "origin": [area.origin[0] + dx, area.origin[1] + dy],
                        "cells": cells,
                        "aim": [area.aim[0] + dx, area.aim[1] + dy] if area.aim is not None else None,
                        "ms": ms,
                    }
                )
        out += [
            {"at": at, "kind": R.SPILL_KINDS[0] + PUFF, "cell": [c[0] + dx, c[1] + dy]} for c in frame.puffs if near(c)
        ]
        at += ms
    return tuple(out)


def gore_effects(
    anim: Sequence[Frame], shift: Sequence[int], near: Callable[[Sequence[int]], bool]
) -> tuple[dict, ...]:
    """The gore bursts of a motion (gore-effects), each `{at, kind, cell, dir}`, `cell` in the node's cells.

    `at` is the milliseconds of the frames before the one that carries the burst (as fire_effects()); a burst off
    the window and the cell round it (`near`) is left out.
    """
    out: list[dict] = []
    at = 0
    dx, dy = int(shift[0]), int(shift[1])
    for frame in anim:
        for b in frame.gore:
            if near(b.cell):
                d = list(b.dir) if b.dir is not None else None
                out.append({"at": at, "kind": b.kind, "cell": [b.cell[0] + dx, b.cell[1] + dy], "dir": d})
        at += round(frame.duration * MS_PER_S)
    return tuple(out)


def shot_effects(anim: Sequence[Frame], shift: Sequence[int], grid: dict | None = None) -> tuple[dict, ...]:
    """The flights of a motion a host flies itself (web-shot-lines), each `{at, kind, from, to, ms, glyph, colour}`.

    `at` the milliseconds of the frames before the one that carries it (as fire_effects()), `ms` that frame's own;
    `from` and `to` the cells it flies between (their centres) in the node's cells, never cut to the window (the
    client clips the line); `glyph` the characters that fly and `colour` their colour (the style's), "" for the
    client's own. On a map with levels (`grid`; `shift` says which one the node draws) every level has every flight,
    and the one a flight leaves from has the level it ends on as `to_level` when that is another, `to` then in that
    level's cells (map-3d-levels: the 3D view draws a flight from the level it leaves).
    """
    out: list[dict] = []
    at = 0
    dx, dy = int(shift[0]), int(shift[1])
    own = R.level_of((0, -dy), grid)
    for frame in anim:
        ms = round(frame.duration * MS_PER_S)
        if frame.shot:
            frm, to, text, style = frame.shot
            colour = next((w for w in str(style).split() if w.startswith("#")), "")
            shot = {
                "at": at,
                "kind": SHOT,
                "from": [frm[0] + dx, frm[1] + dy],
                "to": [to[0] + dx, to[1] + dy],
                "ms": ms,
                "glyph": str(text).strip() or "•",
                "colour": colour,
            }
            ends = R.level_of(to, grid)
            if grid is not None and R.level_of(frm, grid) == own != ends:
                shot |= {"to": [to[0] + dx, to[1] - ends * (grid["h"] + 1)], "to_level": ends}
            out.append(shot)
        at += ms
    return tuple(out)


def ground_frames(anim: Sequence[Frame], indices: Sequence[int], made: int) -> tuple[int, ...]:
    """How many of the `ground` entries each frame of a motion shows (web-hit-by-hit); () when it lays none early.

    `indices`: each entry's mark's index in the state's marks, `made` the count of the marks before the turn: an entry
    of an earlier mark always shows, one of the turn's once a frame (or one before it) has `release` past it. The
    entries left over land with the motion's end, as before.
    """
    if not any(f.release for f in anim):
        return ()
    out = []
    laid = 0
    for frame in anim:
        laid = max(laid, frame.release)
        out.append(sum(1 for i in indices if i < made + laid))
    return tuple(out)


def look_of(lighting: Mapping) -> dict:
    """A merged lighting (settings.lighting()) as light_field()'s `look`: all but `effects`, nested keys copied."""
    return {k: dict(v) if isinstance(v, dict) else v for k, v in lighting.items() if k != "effects"}


def effect_light(own: Mapping | None) -> dict:
    """An effect's `light` (lighting-config): the action's own `light`, a missing key the setting's `effects`'."""
    return {**SET.lighting()["effects"], **(own or {})}


def fire_effects(
    anim: Sequence[Frame], shift: Sequence[int], near: Callable[[Sequence[int]], bool]
) -> tuple[dict, ...]:
    """The flames of a motion's fiery areas (web-fire-areas), each `{at, kind, origin, cells, aim, light}`.

    `at` is the milliseconds of the frames before the one that carries the area (as the frames' own ms round them);
    `origin`, `cells` and `aim` are in the node's cells (`shift` added to the engine's), the cells kept only in the
    window and one round it (`near`; an area all off it is left out); `aim` None for a burst; `light` how its flames
    light the map (effect_light()).
    """
    out: list[dict] = []
    at = 0
    dx, dy = int(shift[0]), int(shift[1])
    for frame in anim:
        for area in frame.fire:
            cells = [[c[0] + dx, c[1] + dy] for c in area.cells if near(c)]
            if not cells:  # all of it off the window: nothing to show
                continue
            out.append(
                {
                    "at": at,
                    "kind": FIRE,
                    "origin": [area.origin[0] + dx, area.origin[1] + dy],
                    "cells": cells,
                    "aim": [area.aim[0] + dx, area.aim[1] + dy] if area.aim is not None else None,
                    "light": effect_light(area.light),
                }
            )
        at += round(frame.duration * MS_PER_S)
    return tuple(out)
