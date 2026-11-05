"""The ground layers a web client draws itself (web-ground-layers): a `kit.Map`'s marks, fog and what they need.

A host whose client draws the marks as shapes and the fog as a drifting canvas (`Presenter.layers`) gets the map's
text drawn with neither (`map_text(ground_marks=(), fog=None, floor_flag=True)`) and these fields beside it, all in
the text's own cells: the window's first cell is column `ruler[0] // 2`, row `ruler[1]` (0, 0 without rulers), so the
client never needs the map's coordinates.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.tilesets import load_tileset, marks_of
from fights.present.map.draw import FOG_COLOR, MS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from fights.present.map.draw import Frame, Viewport

NO_ORIGIN = -1  # a mark's `ocol`, `orow` when it has no origin (its `dx`, `dy` are 0 without a direction)
MARK_FIELDS = ("kind", "seed", "at", "dir", "origin")  # what tells marks apart (fresh_flags())
SPILL = 1  # the cells round the window whose marks are sent too: their shapes spill over its edge
FIRE = "fire"  # a fiery area's effect kind (web-fire-areas)


def ground_layers(
    grid: dict,
    chars: Iterable[dict],
    marks: Iterable[Mapping],
    window: Viewport | None,
    *,
    fog: Mapping | None,
    tileset: str | dict | None,
    ruler: Sequence[int] = (0, 0),
    anim: Sequence[Frame] = (),
    before: Iterable[Mapping] | None = None,
) -> dict:
    """The `kit.Map` fields of the ground layers: `ground`, `raised`, `living`, `fog`, `mark_style`, `effects`.

    `marks`: a state's marks (engine cells, the newest last); `window`: the cells drawn (None: the whole map, its
    first level's rows when it has levels); `ruler`: the characters and lines the rulers take before the first cell;
    `anim`: the motion playing (its frames' fiery areas become `effects`, fire_effects()); `before`: the marks before
    the change shown (a mark beyond them is `fresh`, 1, and the client animates it; None: none is, fresh_flags()).
    """
    win_x, win_y, cols, rows = (
        (window.x0, window.y0, window.cols, window.rows) if window is not None else (0, 0, grid["w"], grid["h"])
    )
    dx0, dy0 = int(ruler[0]) // 2 - win_x, int(ruler[1]) - win_y

    def near(cell: Sequence[int]) -> bool:
        return win_x - SPILL <= cell[0] < win_x + cols + SPILL and win_y - SPILL <= cell[1] < win_y + rows + SPILL

    marks = tuple(marks)
    ground = []
    for m, fresh in zip(marks, fresh_flags(marks, before), strict=True):
        at = m.get("at")
        if at is None or not near(at):
            continue
        d = m.get("dir") or (0, 0)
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
                fresh,
                m.get("blood") or "",
            )
        )
    raised = tuple(
        (x + dx0, y + dy0)
        for y in range(win_y, win_y + rows)
        for x in range(win_x, win_x + cols)
        if (x, y) in grid["cells"] and R.blocking(grid, (x, y))
    )
    living = tuple(
        (p[0] + dx0, p[1] + dy0)
        for c in chars
        if R.on_grid(c) and (p := R.position(c)) is not None and win_y <= p[1] < win_y + rows
    )
    look = marks_of(load_tileset(tileset))
    return {
        "effects": fire_effects(anim, (dx0, dy0), near),
        "ground": tuple(ground),
        "raised": raised,
        "living": living,
        "fog": {"density": float(fog["density"]), "color": fog.get("color") or FOG_COLOR} if fog else None,
        "mark_style": {"opacity": look["opacity"], "blood": look["blood"], "scorch": look["scorch"]},
    }


def _mark_key(m: Mapping) -> tuple:
    """What tells a mark from another: its kind, seed, cell, direction and origin."""
    return tuple(tuple(v) if isinstance(v, (list, tuple)) else v for v in map(m.get, MARK_FIELDS))


def fresh_flags(marks: Sequence[Mapping], before: Iterable[Mapping] | None) -> list[int]:
    """Per mark, 1 when the change shown made it (it is beyond `before`, copies counted), else 0; None: all 0.

    The marks only grow at the end (the oldest dropped past MARKS_MAX), so a key's first copies are the old ones.
    """
    if before is None:
        return [0] * len(marks)
    old = Counter(_mark_key(m) for m in before)
    out = []
    for m in marks:
        k = _mark_key(m)
        out.append(0 if old[k] > 0 else 1)
        old[k] -= 1
    return out


def fire_effects(
    anim: Sequence[Frame], shift: Sequence[int], near: Callable[[Sequence[int]], bool]
) -> tuple[dict, ...]:
    """The flames of a motion's fiery areas (web-fire-areas), each `{at, kind, origin, cells, aim}` for the client.

    `at` is the milliseconds of the frames before the one that carries the area (as the frames' own ms round them);
    `origin`, `cells` and `aim` are in the node's cells (`shift` added to the engine's), the cells kept only in the
    window and one round it (`near`; an area all off it is left out); `aim` None for a burst.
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
                }
            )
        at += round(frame.duration * MS_PER_S)
    return tuple(out)
