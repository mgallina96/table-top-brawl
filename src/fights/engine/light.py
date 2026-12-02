"""The light model (web-dynamic-lighting): how far a map's legend lights reach, what stops them, which cells are lit.

One model for the rules and the picture: `resolve.lit_cells()` (the darkness defense, the AI's liking for unlit
cells, the terminal's unlit shade) is built on light_levels(), and the web client's light pass takes MODEL's numbers
from the server (`layers.light_field()`), so tuning a number here moves both. The traversal from a cell to a light is
the shader's (`web/client/src/light.ts`, `trace()`): the two end cells skipped, ties stepping x first.

The module reads only the grid's own fields (`cells`, `opaque`, `cover_cells`, `cover_groups`, `light_cells`,
`levels`, `h`), so
resolve.py imports it without a cycle.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

LIGHT_REACH = 3.5  # a light of radius N reaches this many times N cells (Euclidean, between cell centres)
LIGHT_CORE = 0.6  # ... bright in a core of this many times N (at least MIN_CORE)
MIN_CORE = 0.5  # the smallest core, in cells
COVER_PASS = {1: 0.65, 2: 0.3}  # how much of the light a cover cell lets through, by its cover
LIT_LEVEL = 0.1  # a dark map's cell is lit when its light level is at least this
VIS_CUTOFF = 0.01  # a traced light dimmer than this is none (the shader's cut-off too)
FALLOFF_FLOOR = LIT_LEVEL / 50  # light_levels() doesn't trace a cell a light's falloff alone gives less than this
LEVEL_MAPS = 32  # _LEVELS is emptied when it holds more maps than this
_LEVELS: dict = {}  # id(grid) -> (grid, light_levels())

MODEL = {  # what the web client's light pass is told (layers.light_field()'s `model`)
    "reach": LIGHT_REACH,
    "core": LIGHT_CORE,
    "cover_pass": {str(k): v for k, v in COVER_PASS.items()},
    "lit_level": LIT_LEVEL,
}


def falloff(d: float, n: float) -> float:
    """A light of radius `n`'s share at distance `d` (cells): an inverse square in its core, windowed to 0 at its reach.

    `(1 - (d/R)^2)^2 / (1 + (d/c)^2)` with `R = LIGHT_REACH * n` and `c = max(LIGHT_CORE * n, MIN_CORE)`; 0 at
    `d >= R`.
    """
    reach = LIGHT_REACH * n
    if d >= reach:
        return 0.0
    q = d / reach
    core = max(LIGHT_CORE * n, MIN_CORE)
    return (1 - q * q) ** 2 / (1 + (d / core) ** 2)


def between(a: tuple[int, int], b: tuple[int, int]) -> Iterator[tuple[tuple[int, int], ...]]:
    """What a ray from `a`'s centre to `b`'s crosses, in order, the two ends left out: one group a step.

    A grid traversal (Amanatides-Woo) in exact integers: the next x crossing is at `(2i + 1) / (2|dx|)` of the way,
    the next y crossing at `(2j + 1) / (2|dy|)`. A group is one cell, or, where the ray passes exactly through a
    corner, the two cells beside it (the light gets through as well as the clearer of the two lets it), followed by
    the diagonal cell it enters. The shader does the same.
    """
    (x, y), (bx, by) = a, b
    adx, ady = abs(bx - x), abs(by - y)
    sx, sy = (1 if bx > x else -1), (1 if by > y else -1)
    i = j = 0  # the x and y steps taken
    while (x, y) != (bx, by):
        tx = (2 * i + 1) * ady if i < adx else None  # the next crossings, both scaled by 2 |dx| |dy|
        ty = (2 * j + 1) * adx if j < ady else None
        if ty is None or (tx is not None and tx < ty):
            x, i = x + sx, i + 1
        elif tx is None or ty < tx:
            y, j = y + sy, j + 1
        else:  # through a corner
            sides = tuple(c for c in ((x + sx, y), (x, y + sy)) if c != b)
            if len(sides) == 2:  # noqa: PLR2004  both sides of the corner (one is the light's own cell: nothing)
                yield sides
            x, y, i, j = x + sx, y + sy, i + 1, j + 1
        if (x, y) != (bx, by):
            yield ((x, y),)


def _pass(grid: dict, c: tuple[int, int], cover: dict, own: int | None = None) -> float:
    """How much of a light `c` lets through: 0 opaque or off the map, COVER_PASS for a cover cell, else 1.

    A cover cell of object `own` (the lit cell's own, `cover_groups`) lets it all through: an object doesn't shade
    itself.
    """
    if c in grid["opaque"] or c not in grid["cells"]:
        return 0.0
    k = cover.get(c)
    if k and own is not None and (grid.get("cover_groups") or {}).get(c) == own:
        return 1.0
    return COVER_PASS.get(k, COVER_PASS[max(COVER_PASS)]) if k else 1.0


def visibility(grid: dict, cell: tuple[int, int], light: tuple[int, int]) -> float:
    """How much of `light`'s light reaches `cell` through the cells between: 0 past an opaque cell, cover dims it.

    An opaque cell, or one off the map, stops it; a cover cell lets COVER_PASS of it through; through a corner, the
    clearer of its two sides counts (two walls meeting at a corner stop it). Fighters and objects never block it.
    The cover cells of `cell`'s own object (a row of freezers, `cover_groups`) don't dim it: an object doesn't shade
    itself. Under VIS_CUTOFF it is 0.
    """
    cover = grid.get("cover_cells") or {}
    own = (grid.get("cover_groups") or {}).get(cell)
    vis = 1.0
    for group in between(cell, light):
        vis *= max(_pass(grid, c, cover, own) for c in group)
        if vis < VIS_CUTOFF:
            return 0.0
    return vis


def _level(cell: tuple[int, int], grid: dict) -> int:
    """The level `cell` is on (resolve.level_of()'s, read from the grid's own fields)."""
    if grid.get("levels", 1) <= 1:
        return 0
    return max(0, cell[1]) // (grid["h"] + 1)


def light_levels(grid: dict) -> dict[tuple[int, int], float]:
    """{cell: its light level} of the map's cells some legend light reaches (the rest have none). Cached per map.

    Each cell whose entry has `light: N` (`light_cells`) is a light at its centre: a cell of its own level within its
    reach gets falloff() of the distance between their centres times the visibility() from the cell to the light;
    the shares of every light add up. A share whose falloff alone is under FALLOFF_FLOOR is left out untraced: it
    bounds a big light's cost (a light of N 20 reaches 70 cells: about a third less tracing) and seldom moves a cell
    across LIT_LEVEL (only where several faint shares add up). Tilesets' lights never count.
    """
    hit = _LEVELS.get(id(grid))
    if hit is not None and hit[0] is grid:
        return hit[1]
    cells = grid["cells"]
    out: dict[tuple[int, int], float] = {}
    for light, n in (grid.get("light_cells") or {}).items():
        lx, ly = light
        z = _level(light, grid)
        reach = LIGHT_REACH * n
        k = math.ceil(reach)
        for y in range(ly - k, ly + k + 1):
            for x in range(lx - k, lx + k + 1):
                cell = (x, y)
                if cell not in cells or _level(cell, grid) != z:
                    continue
                a = falloff(math.hypot(x - lx, y - ly), n)
                if a < FALLOFF_FLOOR:  # too faint to matter (the outer ring of a big light: most of the tracing)
                    continue
                v = visibility(grid, cell, light)
                if v > 0:
                    out[cell] = out.get(cell, 0.0) + a * v
    if len(_LEVELS) >= LEVEL_MAPS:
        _LEVELS.clear()
    _LEVELS[id(grid)] = (grid, out)
    return out
