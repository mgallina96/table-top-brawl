"""What a map cell is, in words: the hover tooltip's text and the cursor's line (the fight screen's, the viewer's)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.map.draw import standing, terrain_mark

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence


def out_label(c: dict) -> str:
    """What the roster adds after the name of a fighter who is out: " (dead)", " (unconscious)", " (down)"."""
    if R.dead(c):
        return " (dead)"
    if standing(c):
        return ""
    return " (unconscious)" if R.st(c)["hp"] > 0 else " (down)"


def risk_text(eff: dict) -> str:
    """A cell effect as the details say it: "AGI 6 or prone", "bleeding", "1d6 damage"."""
    what = ", ".join(
        [c for c, _ in R.cond_entries(eff.get("conditions", []))]
        + ([Q.source_damage(eff)] if eff.get("damage") else [])
    )
    chk = eff.get("check")
    return f"{chk['stat']} {chk['dc']} or {what}" if chk else what


def describe_cell(  # noqa: PLR0917  the fight's fields a cell's words read, in the design's order
    grid: dict,
    cell: Sequence[int],
    chars: Iterable[dict],
    ground: Iterable[dict],
    traps: object,
    side_label: Callable[[dict], str],
    *,
    short: bool = False,
) -> str | None:
    """What a cell of the map is, for the hover tooltip and the cursor's line.

    What a cell of the map is, for the hover tooltip (and, `short`, the cursor's line under the map): the feature as
    the fight sees it (an unrevealed trap is floor, `traps` the fight's spent and revealed traps) with its cost and
    what it does, who stands or lies there (with `side_label(fighter)`), and the objects on the `ground` there.
    """
    e = R.shown_entry(grid, cell, traps)
    if e is None:
        return None
    bits = []
    floor = e["name"] == grid.get("floor")
    if not floor or not short:
        name = e["name"] + terrain_mark(e)
        if e["blocks"] and not e.get("cross"):
            name += " (blocks)"
        effects = [f"{eff['when']}: {risk_text(eff)}" for _, eff in R.live_effects(grid, cell, known=True, state=traps)]
        bits.append(name + (f" — {'; '.join(effects)}" if effects and not short else ""))
    for c in chars:
        if tuple(cell) in R.cells_of(c):
            bits.append(c["name"] + out_label(c) + f" ({side_label(c)})")
        elif R.dead(c) and R.st(c).get("died_at") and tuple(R.st(c)["died_at"]) == tuple(cell):
            bits.append(f"{c['name']}'s body")
    objs = [o["name"] for o in ground if o.get("at") and tuple(o["at"]) == tuple(cell)]
    if objs:
        bits.append("on the ground: " + ", ".join(objs))
    return (" · " if short else "\n").join(bits) or None
