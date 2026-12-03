"""Creature splits (creature-split): where the pieces of a fighter who split stand, for every host that plays turns.

The rules only emit a `Split` (resolve.fire_splits()); a host (the fight presenter, the playout, `fights-resolve act`)
takes the parent out and brings the pieces in, each where `child_cells()` puts it. Engine only: no Textual.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.state import Fighter

if TYPE_CHECKING:
    from collections.abc import Sequence


def footprint(c: dict) -> tuple:
    """The cells `c` took when it split: its footprint, else (dead, off the map) its size's square at `died_at`."""
    if cells := R.cells_of(c):
        return cells
    at = R.st(c).get("died_at")
    return R.square((at[0], at[1]), R.foot(c)) if at else ()


def child_cells(parent: Sequence[tuple], sheets: Sequence[dict], others: Sequence[dict], grid: dict) -> list:
    """The cell (its footprint's top-left) of each piece in `sheets`, in order; None for one with no room.

    `parent`: the footprint the parent left (footprint()); `others`: everyone else on the map (the parent no longer
    counts). A piece stands with its top-left on the parent's top-left when its footprint fits there, else on the free
    square nearest the parent's footprint (Chebyshev distance between the footprints; on a tie the one covering more
    of the parent's cells, then reading order); each piece placed is in the way of the next.
    """
    placed = [o for o in others if R.on_grid(o)]
    corner = parent[0] if parent else None
    own = set(parent)
    out: list = []
    for sheet in sheets:
        probe = Fighter.stub(sheet, R.fresh_status(sheet))
        n = R.foot(probe)

        def near(x: tuple[int, int], n: int = n) -> tuple:
            cells = R.square(x, n)
            far = R.foot_dist(cells, parent, stairs=False) if parent else 0
            return far, -len(own & set(cells)), x[1], x[0]

        if corner is not None and not R.place_problem(probe, corner, placed, grid):
            cell = corner
        else:
            cell = next(
                (x for x in sorted(grid["cells"], key=near) if not R.place_problem(probe, x, placed, grid)), None
            )
        out.append(cell)
        if cell is not None:
            placed.append(Fighter.stub(sheet, {**R.fresh_status(sheet), "position": list(cell)}))
    return out


def no_room(name: str) -> str:
    """The log's line for a piece that has nowhere to stand."""
    return f"no room for {name}: it doesn't come"
