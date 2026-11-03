"""The world form's placer (world-map-canvas): the map shown, with what lies on it, and the keys that make and edit it.

`WorldPlacer` draws one of a world's maps (the editor's record of its map file, unsaved edits included) with the
world's marks on it (`Mark`s of ui/editor/mappick.py: entries, road ends, group homes) shaded and numbered, the
selected one highlighted and the start cell as `@@`. It knows nothing of the world file: its owner (the world form,
ui/editor/worlds.py) fills `grid`, `rows`, `marks`, `start` and `selected`, and answers its keys through the owner's
`placer_*` methods. Marking a zone (for `p`, `m`, `r`, `g`, `z`) happens here: Enter on two corners or a mouse drag,
Esc cancels; the owner gets the zone (corners sorted).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Protocol

from rich.text import Text
from textual.binding import Binding, BindingType

from fights.ui import mapview as MV
from fights.ui.editor.mappick import mark_cells, mark_numbers, sorted_zone, zone_cells
from fights.ui.editor.maps import FittedMap, rect_cells

if TYPE_CHECKING:
    from fights.ui.editor.mappick import Mark

SELECT_BG = "on #2e6b3a"  # the selected thing's zone (as the scenario placer's selection)
START_MARK = ("@@", "bold white on #8a2be2")  # the start cell


class PlacerOwner(Protocol):
    """What the placer asks of its owner (the world form)."""

    def placer_key(self, what: str) -> None:
        """A key: make (place, map, road, group), start, zone, remove, up or down."""

    def placer_select(self, cell: tuple[int, int]) -> None:
        """Enter or a click on a cell while nothing is being marked."""

    def placer_zone(self, zone: list[int]) -> None:
        """A zone marked (corners sorted)."""

    def placer_cancel(self) -> None:
        """Esc while marking: nothing made."""

    def placer_moved(self) -> None:
        """The cursor or the marking changed: the hint line is redrawn."""


class WorldPlacer(FittedMap):
    """The map shown of a world, its entries, road ends and group homes numbered, and the keys that edit them.

    Keys: `p` a place, `m` a map below, `r` a road, `g` a group (each marks a zone first), `s` the start on the
    cursor, `z` re-marks the selected thing's zone (or places an unplaced one), Delete removes the selected thing,
    `<` / `>` up and down the tree of maps, `v` the overview; Enter or a click select (or take a corner while
    marking), Esc cancels a marking.
    """

    HELP_GROUP = "World map"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("p", "key('place')", "Place"),
        Binding("m", "key('map')", "Map below"),
        Binding("r", "key('road')", "Road"),
        Binding("g", "key('group')", "Group"),
        Binding("s", "key('start')", "Start here"),
        Binding("z", "key('zone')", "Re-mark zone"),
        Binding("delete", "key('remove')", "Remove"),
        Binding("less_than_sign", "key('up')", "Map above"),
        Binding("greater_than_sign", "key('down')", "Map below the entry"),
        Binding("enter", "pick", "Select"),
        Binding("escape", "clear", "Cancel marking", show=False),
        Binding("v", "overview", "Overview", show=False),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the placer: nothing to draw until the owner fills it."""
        super().__init__(*args, **kw)
        self.rows: list = []
        self.marks: list[Mark] = []
        self.start: tuple[int, int] | None = None  # the start cell, when this map is the start map
        self.selected: int | None = None  # the index of the selected mark
        self.marking: str | None = None  # what a zone is being marked for (the hint says it), or None
        self.empty = "Pick the map's file first"
        self.owner: PlacerOwner | None = None
        self.pick = self.picked
        self.clear = self.cancel

    # ------------------------------------------------------------------ filling
    def show(self, grid: dict | None, rows: list, marks: list[Mark], start: tuple[int, int] | None) -> None:
        """Draw `grid` (None: the `empty` line) with `marks` and the `start` cell; a new map is refitted."""
        new = grid is not self.grid and (grid is None or self.grid is None or grid["name"] != self.grid["name"])
        self.grid, self.rows, self.marks, self.start = grid, rows, marks, start
        self.shade = set(grid["cells"]) if grid is not None else set()
        if grid is None:
            self.marking, self.anchor = None, None
        elif self.cursor is None or self.cursor not in self.shade:
            self.cursor = start if start in self.shade else (0, 0)
        if new and grid is not None:
            self.fit()
        self.draw()

    # ------------------------------------------------------------------ marking
    def mark(self, what: str) -> None:
        """Start marking a zone for `what` (the hint says it): Enter on two corners, or a drag."""
        self.marking, self.anchor = what, None
        self.draw()

    def drags(self) -> bool:
        """A mouse drag marks the zone while one is being marked."""
        return self.marking is not None

    def picked(self, cell: tuple[int, int]) -> None:
        """Enter or a click: a corner while marking (the second gives the zone), else a selection on the cell."""
        if self.owner is None:
            return
        if self.marking is None:
            self.owner.placer_select(cell)
            return
        if self.anchor is None:
            self.anchor = cell
            self.draw()
            return
        a = self.anchor
        self.marking, self.anchor = None, None
        self.draw()
        self.owner.placer_zone(sorted_zone(a, cell))

    def cancel(self) -> None:
        """Esc: a marking cancelled (nothing made)."""
        if self.marking is None:
            return
        self.marking, self.anchor = None, None
        self.draw()
        if self.owner is not None:
            self.owner.placer_cancel()

    def hint(self) -> str:
        """The hint line: what is being marked and what Enter does next, else the cursor and the keys."""
        here = f"cursor {self.cursor[0]},{self.cursor[1]}" if self.cursor is not None else ""
        if self.marking is not None:
            if self.anchor is None:
                step = "Enter on a corner, then on the opposite one (or drag from one to the other)"
            else:
                step = f"from {self.anchor[0]},{self.anchor[1]}: Enter on the opposite corner"
            return f"Marking {self.marking}: {step}; Esc cancels.  {here}"
        return f"{here}  p place, m map below, r road, g group, s start, Enter select, z re-mark, Delete remove"

    # ------------------------------------------------------------------ drawing
    def selected_cells(self) -> set[tuple[int, int]]:
        """The cells of the selected mark's zone."""
        if self.selected is None or not 0 <= self.selected < len(self.marks):
            return set()
        return set(zone_cells(self.marks[self.selected].zone))

    def draw(self) -> None:
        """The map, the numbered zones, the selection, the start, the zone being marked (or the overview)."""
        if self.grid is None:
            self.update(Text(self.empty, "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(
                self.grid,
                (),
                window=self.window,
                cursor=self.ov_cursor,
                cols=size.width or None,
                rows=size.height or None,
                glyph_rows=self.rows,
                tileset=self.app.tileset,
            )
            self.update(t)
        else:
            sel = self.selected_cells()
            preview = (
                rect_cells(self.anchor, self.cursor)
                if self.marking is not None and self.anchor is not None and self.cursor is not None
                else []
            )
            numbers = mark_numbers(self.marks)
            if self.start is not None:
                numbers = {self.start: START_MARK, **numbers}
            self.update(
                MV.map_text(
                    self.grid,
                    (),
                    shade=set(preview),
                    cursor=self.cursor,
                    anchor=self.anchor if self.marking is not None else None,
                    zone=mark_cells(self.marks) - sel,
                    window=self.window,
                    rows=self.rows,
                    tileset=self.app.tileset,
                    overlay=lambda c: SELECT_BG if c in sel else None,
                    marks=numbers,
                )
            )
        if self.owner is not None:
            self.owner.placer_moved()

    # ------------------------------------------------------------------ keys
    def action_key(self, what: str) -> None:
        """A key the owner answers (nothing while marking, in the overview or without a map)."""
        if self.owner is None or self.grid is None or self.overview or self.marking is not None:
            return
        self.owner.placer_key(what)

    def action_overview(self) -> None:
        """`v`: MapView's overview."""
        if self.grid is not None:
            super().action_z()
