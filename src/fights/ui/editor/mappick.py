"""The editor's map picker (sibling-exits-and-zone-painting): a cell or a zone of a map, picked on the map.

`MapPickScreen` shows a map (the editor's record of it, unsaved edits included) with a cursor and the zones it is told
about (a world's entries and road ends on that map) shaded and numbered, their labels listed under it. In cell mode
Enter or a click picks the cursor's cell; in zone mode Enter on two opposite corners picks the zone (corners sorted),
and so does a mouse drag from one corner to the other; Esc cancels. The screen is dismissed with `[x, y]`,
`[x1, y1, x2, y2]` or None. The world form opens it beside each of its cells and zones (ui/editor/worlds.py).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

from fights.ui import mapview as MV
from fights.ui.editor.maps import FittedMap, paint_grid, rect_cells, stacked_rows

if TYPE_CHECKING:
    from collections.abc import Sequence

    from textual.app import ComposeResult

MARK_STYLE = "bold black on yellow"  # the number on a labelled zone's first cell
XY = 2  # a cell's length: [x, y]


def sorted_zone(a: Sequence[int], b: Sequence[int]) -> list[int]:
    """The zone with corners `a` and `b`, corners sorted: [x1, y1, x2, y2] with x1 <= x2 and y1 <= y2."""
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]


class PickMap(FittedMap):
    """The picker's map: every cell a cursor cell, the labelled zones shaded, the zone being marked previewed."""

    HELP_GROUP = "Map picker"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("enter", "pick", "Pick"), Binding("escape", "clear", "Cancel")]

    def __init__(self, data: dict, marks: list[tuple[str, list[int]]], *, zone: bool, **kw: object) -> None:
        """The map of record `data`; `marks`: (label, zone) pairs shaded and numbered; `zone`: two corners to pick."""
        super().__init__(**kw)
        self.grid = paint_grid(data)
        self.rows = stacked_rows(data) if self.grid is not None else []
        self.shade = set(self.grid["cells"]) if self.grid is not None else set()
        self.marks = marks
        self.zone_mode = zone
        self.moved = lambda: None  # the screen's hint, redrawn with the map

    def drags(self) -> bool:
        """In zone mode a drag picks the zone at once."""
        return self.zone_mode

    def marked(self) -> set[tuple[int, int]]:
        """The cells of every labelled zone."""
        return {c for _, z in self.marks for c in rect_cells((z[0], z[1]), (z[2], z[3]))}

    def numbers(self) -> dict[tuple[int, int], tuple[str, str]]:
        """Each labelled zone's number on its first cell (map_text()'s `marks`)."""
        return {
            (min(z[0], z[2]), min(z[1], z[3])): (f"{k:<2}"[:2], MARK_STYLE) for k, (_, z) in enumerate(self.marks, 1)
        }

    def describe_cell(self, cell: tuple[int, int] | None) -> str | None:
        """The hover tooltip: the cell, and the labels of the zones holding it."""
        if cell is None:
            return None
        names = [label for label, z in self.marks if cell in rect_cells((z[0], z[1]), (z[2], z[3]))]
        return ", ".join([f"{cell[0]},{cell[1]}", *names])

    def draw(self) -> None:
        """The map, the labelled zones, the zone being marked, the cursor."""
        if self.grid is None:
            self.update(Text("The map's rows or legend are broken: fix them in the map's JSON tab.", "yellow"))
            return
        preview = rect_cells(self.anchor, self.cursor) if self.anchor is not None and self.cursor is not None else []
        self.update(
            MV.map_text(
                self.grid,
                (),
                shade=set(preview),
                cursor=self.cursor,
                anchor=self.anchor,
                zone=self.marked(),
                window=self.window,
                rows=self.rows,
                tileset=self.app.tileset,
                marks=self.numbers(),
            )
        )
        self.moved()


class MapPickScreen(ModalScreen[list | None]):
    """A cell or a zone picked on a map: Enter or a click (a zone: two corners, or a drag), Esc cancels."""

    CSS = """
    MapPickScreen { align: center middle; }
    #mpbox { width: 90%; height: 90%; border: thick $primary; background: $surface; padding: 0 1; }
    #mp-hint { height: auto; }
    #mp-map { height: 1fr; }
    #mp-marks { height: auto; max-height: 8; }
    """

    def __init__(
        self,
        title: str,
        data: dict,
        marks: list[tuple[str, list[int]]] | None = None,
        *,
        zone: bool = False,
        at: Sequence[int] | None = None,
    ) -> None:
        """The picker for `title` on the map record `data` (`marks` shaded and labelled); `at`: the cursor's cell."""
        super().__init__()
        self.title_text = title
        self.data = data
        self.marks = list(marks or [])
        self.zone = zone
        self.at = tuple(at[:2]) if at is not None and len(at) >= XY else None

    def compose(self) -> ComposeResult:
        """The hint, the map, the labels."""
        with Vertical(id="mpbox"):
            yield Static(id="mp-hint")
            yield PickMap(self.data, self.marks, zone=self.zone, id="mp-map")
            yield Static(id="mp-marks")

    @property
    def view(self) -> PickMap:
        """The picker's map."""
        return self.query_one("#mp-map", PickMap)

    def on_mount(self) -> None:
        """The cursor on `at` (else the first cell), the callbacks, the map focused and drawn."""
        view = self.view
        if view.grid is not None:
            cells = view.grid["cells"]
            view.cursor = self.at if self.at in cells else min(cells, key=lambda c: (c[1], c[0]))
        view.pick = self.picked
        view.clear = self.cancel
        view.moved = self.show_hint
        view.describe = view.describe_cell
        labels = Text()
        for k, (label, z) in enumerate(self.marks, 1):
            labels.append(f"{k:<2}", MARK_STYLE).append(f" {label}  {z[0]},{z[1]}-{z[2]},{z[3]}\n")
        self.query_one("#mp-marks", Static).update(labels)
        view.focus()
        view.fit()
        view.draw()
        self.show_hint()

    def show_hint(self) -> None:
        """What the picker picks, and what Enter does now."""
        view = self.view
        if not self.zone:
            what = "Enter or a click picks the cursor's cell"
        elif view.anchor is None:
            what = "Enter on a corner, then on the opposite one (or drag from one to the other)"
        else:
            what = f"zone from {view.anchor[0]},{view.anchor[1]}: Enter on the opposite corner"
        here = f"  cursor {view.cursor[0]},{view.cursor[1]}" if view.cursor is not None else ""
        self.query_one("#mp-hint", Static).update(Text(f"{self.title_text}: {what}; Esc cancels.{here}", "bold"))

    def picked(self, cell: tuple[int, int]) -> None:
        """Enter or a click on a cell: the cell; in zone mode the first corner, or the zone once both are given."""
        view = self.view
        if not self.zone:
            self.dismiss([cell[0], cell[1]])
            return
        if view.anchor is None:
            view.anchor = cell
            view.draw()
            self.show_hint()
            return
        a, view.anchor = view.anchor, None
        self.dismiss(sorted_zone(a, cell))

    def cancel(self) -> None:
        """Esc: nothing picked."""
        self.dismiss(None)
