"""Creature splits (creature-split): the pieces of a fighter who split, and where each stands.

The rules only emit a `Split` (resolve.fire_splits()) with the pieces in placement order (`pieces()`); a host (the fight
presenter, the playout, `fights-resolve act`) takes the parent out and brings each piece in on the square `packed()`
gives it, inside the parent's footprint. The lint packs the same way on an empty footprint (`fits()`), so what the
lint passes always finds room. Engine only: no Textual.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.vocab import FOOTPRINT

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


pieces = R.split_pieces  # the template id of each piece, in placement order (the rules' own, for the Split event)


def footprint(c: dict) -> tuple:
    """The cells `c` took when it split: its footprint, else (dead, off the map) its size's square at `died_at`."""
    if cells := R.cells_of(c):
        return cells
    at = R.st(c).get("died_at")
    return R.square((at[0], at[1]), R.foot(c)) if at else ()


def packed(parent: Sequence[tuple], sides: Sequence[int], free: Callable[[tuple], bool] | None = None) -> list:
    """The top-left cell of each piece (`sides`: their sides, in placement order); None for one with no room.

    Each piece takes the first square, its top-left in reading order, that lies inside the parent's footprint
    `parent`, whose cells no earlier piece took and (with `free`) whose cells are all free on the map now.
    """
    own = set(parent)
    corners = sorted(own, key=lambda x: (x[1], x[0]))
    taken: set = set()
    out: list = []
    for n in sides:
        cell = next(
            (
                x
                for x in corners
                if (sq := set(R.square(x, n))) <= own and not sq & taken and (free is None or all(map(free, sq)))
            ),
            None,
        )
        out.append(cell)
        if cell is not None:
            taken |= set(R.square(cell, n))
    return out


def free_on(grid: dict, others: Sequence[dict]) -> Callable[[tuple], bool]:
    """packed()'s `free` for a fight now: the cell is on `grid`, doesn't block and nobody of `others` stands on it."""

    def free(x: tuple) -> bool:
        cell = grid["cells"].get(x)
        return cell is not None and not cell["blocks"] and R.occupant(x, others) is None

    return free


def place_pieces(parent: Sequence[tuple], ids: Sequence[str], grid: dict, others: Sequence[dict]) -> list:
    """A host's packing: the top-left of each piece in the parent's footprint as the map stands now (None: no room).

    `ids`: the pieces' template ids, in placement order; `others`: everyone else on the map.
    """
    sides = [FOOTPRINT[R.size(R.creature_template(cid))] for cid in ids]
    return packed(parent, sides, free_on(grid, others))


def fits(size: str, sides: Sequence[int]) -> bool:
    """The lint's check: pieces of these sides, in placement order, all pack into an empty `size` footprint."""
    return None not in packed(R.square((0, 0), FOOTPRINT[size]), sides)


def no_room(name: str) -> str:
    """The log's line for a piece that has nowhere to stand (a sheet the lint would have refused)."""
    return f"no room for {name} where it split: it doesn't come"
