"""The world placer's drawing without Textual (`web-editor-scenarios`): the map shown with what lies on it.

`world_placer_text()` draws one of a world's maps (the editor's record of its map file, unsaved edits included) with
the world's marks on it (`fights.present.editor.mappick.Mark`s: entries, road ends, group homes) shaded and numbered,
the selected one highlighted, the start cell as `@@` and the zone being marked; `placer_hint()` is the line above
it. The placer itself is a `kit.Map` of `fights.present.editor.wdform.WorldArea`, its keys `PLACER_BINDINGS`.
Re-exported by `fights.ui.editor.world_placer`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import keys as KY
from fights.present import map as PM
from fights.present.editor.mappick import mark_cells, mark_numbers, zone_cells
from fights.present.editor.maps import rect_cells

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rich.text import Text

    from fights.present.editor.mappick import Mark

SELECT_BG = "on #2e6b3a"  # the selected thing's zone (as the scenario placer's selection)
START_MARK = ("@@", "bold white on #8a2be2")  # the start cell
PLACER = "wd-placer"
HELP_GROUP = "World map"

# WorldPlacer.BINDINGS: the owner's keys, tried before MapView's while the placer has the focus
PLACER_BINDINGS = (
    KY.Binding("p", "wd_key('place')", "Place"),
    KY.Binding("m", "wd_key('map')", "Map below"),
    KY.Binding("r", "wd_key('road')", "Road"),
    KY.Binding("g", "wd_key('group')", "Group"),
    KY.Binding("s", "wd_key('start')", "Start here"),
    KY.Binding("z", "wd_key('zone')", "Re-mark zone"),
    KY.Binding("delete", "wd_key('remove')", "Remove"),
    KY.Binding("less_than_sign", "wd_key('up')", "Map above"),
    KY.Binding("greater_than_sign", "wd_key('down')", "Map below the entry"),
    KY.Binding("enter", "map.pick", "Select"),
    KY.Binding("escape", "map.clear", "Cancel marking", show=False),
    KY.Binding("v", "map.overview", "Overview", show=False),
)


def selected_cells(marks: Sequence[Mark], selected: int | None) -> set[tuple[int, int]]:
    """The cells of the selected mark's zone."""
    if selected is None or not 0 <= selected < len(marks):
        return set()
    return set(zone_cells(marks[selected].zone))


def world_placer_text(
    grid: dict,
    marks: Sequence[Mark],
    *,
    selected: int | None,
    start: tuple[int, int] | None,
    cursor: tuple | None,
    anchor: tuple | None,
    marking: str | None,
    window: PM.Viewport | None,
    rows: list | None,
    tileset: dict | str | None,
) -> Text:
    """The placer's detail view (WorldPlacer.draw()): the numbered zones, the selection, the start, the marking."""
    sel = selected_cells(marks, selected)
    preview = rect_cells(anchor, cursor) if marking is not None and anchor is not None and cursor is not None else []
    numbers = mark_numbers(marks)
    if start is not None:
        numbers = {start: START_MARK, **numbers}
    return PM.map_text(
        grid,
        (),
        shade=set(preview),
        cursor=cursor,
        anchor=anchor if marking is not None else None,
        zone=mark_cells(marks) - sel,
        window=window,
        rows=rows,
        tileset=tileset,
        overlay=lambda c: SELECT_BG if c in sel else None,
        marks=numbers,
    )


def placer_hint(cursor: tuple | None, anchor: tuple | None, marking: str | None) -> str:
    """The hint line: what is being marked and what Enter does next, else the cursor and the keys."""
    here = f"cursor {cursor[0]},{cursor[1]}" if cursor is not None else ""
    if marking is not None:
        if anchor is None:
            step = "Enter on a corner, then on the opposite one (or drag from one to the other)"
        else:
            step = f"from {anchor[0]},{anchor[1]}: Enter on the opposite corner"
        return f"Marking {marking}: {step}; Esc cancels.  {here}"
    return f"{here}  p place, m map below, r road, g group, s start, Enter select, z re-mark, Delete remove"
