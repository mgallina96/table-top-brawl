"""The editor's map picker (sibling-exits-and-zone-painting): a cell or a zone of a map, picked on the map.

`MapPickScreen` shows a map (the editor's record of it, unsaved edits included) with a cursor and the zones it is told
about (a world's entries and road ends on that map) shaded and numbered, their labels listed under it. In cell mode
Enter or a click picks the cursor's cell; in zone mode Enter on two opposite corners picks the zone (corners sorted),
and so does a mouse drag from one corner to the other; Esc cancels. The screen is dismissed with `[x, y]`,
`[x1, y1, x2, y2]` or None. The world form opens it beside each of its cells and zones (ui/editor/worlds.py).

A `Mark` is one numbered thing on a map (a world's entry, road end or group home): its label, its zone, and what it
is (`kind` and `key`). `mark_cells()`, `mark_numbers()`, `marks_at()` and `describe_marks()` number and describe a
map's marks alike for the picker and the world placer (ui/editor/world_placer.py).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, NamedTuple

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


class Mark(NamedTuple):
    """One numbered thing on a map: its label, its zone [x1, y1, x2, y2], its kind and its key (ids)."""

    label: str
    zone: list[int]
    kind: str = ""
    key: tuple = ()


def as_marks(marks: Sequence[Mark | tuple[str, list[int]]] | None) -> list[Mark]:
    """Marks given as Marks or as (label, zone) pairs, as Marks."""
    return [m if isinstance(m, Mark) else Mark(*m) for m in marks or []]


def zone_cells(z: Sequence[int]) -> list[tuple[int, int]]:
    """Every cell of the zone [x1, y1, x2, y2]."""
    return rect_cells((z[0], z[1]), (z[2], z[3]))


def mark_cells(marks: Sequence[Mark]) -> set[tuple[int, int]]:
    """The cells of every mark's zone."""
    return {c for m in marks for c in zone_cells(m.zone)}


def mark_numbers(marks: Sequence[Mark]) -> dict[tuple[int, int], tuple[str, str]]:
    """Each mark's number (from 1) on its zone's first cell, as map_text()'s `marks` takes them."""
    out: dict[tuple[int, int], tuple[str, str]] = {}
    for k, m in reversed(list(enumerate(marks, 1))):  # two on one cell: the first one's number shows
        z = m.zone
        out[min(z[0], z[2]), min(z[1], z[3])] = (f"{k:<2}"[:2], MARK_STYLE)
    return out


def marks_at(marks: Sequence[Mark], cell: tuple[int, int]) -> list[int]:
    """The indices of the marks whose zone holds `cell`, in order."""
    return [k for k, m in enumerate(marks) if cell in zone_cells(m.zone)]


def describe_marks(marks: Sequence[Mark], cell: tuple[int, int] | None) -> str | None:
    """The hover tooltip of a map with marks: the cell, and the labels of the marks holding it."""
    if cell is None:
        return None
    return ", ".join([f"{cell[0]},{cell[1]}", *(marks[k].label for k in marks_at(marks, cell))])


def sorted_zone(a: Sequence[int], b: Sequence[int]) -> list[int]:
    """The zone with corners `a` and `b`, corners sorted: [x1, y1, x2, y2] with x1 <= x2 and y1 <= y2."""
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]


class PickMap(FittedMap):
    """The picker's map: every cell a cursor cell, the labelled zones shaded, the zone being marked previewed."""

    HELP_GROUP = "Map picker"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("enter", "pick", "Pick"), Binding("escape", "clear", "Cancel")]

    def __init__(self, data: dict, marks: Sequence[Mark | tuple[str, list[int]]], *, zone: bool, **kw: object) -> None:
        """The map of record `data`; `marks`: shaded and numbered; `zone`: two corners to pick."""
        super().__init__(**kw)
        self.grid = paint_grid(data)
        self.rows = stacked_rows(data) if self.grid is not None else []
        self.shade = set(self.grid["cells"]) if self.grid is not None else set()
        self.marks = as_marks(marks)
        self.zone_mode = zone
        self.moved = lambda: None  # the screen's hint, redrawn with the map

    def drags(self) -> bool:
        """In zone mode a drag picks the zone at once."""
        return self.zone_mode

    def marked(self) -> set[tuple[int, int]]:
        """The cells of every labelled zone."""
        return mark_cells(self.marks)

    def numbers(self) -> dict[tuple[int, int], tuple[str, str]]:
        """Each labelled zone's number on its first cell (map_text()'s `marks`)."""
        return mark_numbers(self.marks)

    def describe_cell(self, cell: tuple[int, int] | None) -> str | None:
        """The hover tooltip: the cell, and the labels of the zones holding it."""
        return describe_marks(self.marks, cell)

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
        marks: Sequence[Mark | tuple[str, list[int]]] | None = None,
        *,
        zone: bool = False,
        at: Sequence[int] | None = None,
    ) -> None:
        """The picker for `title` on the map record `data` (`marks` shaded and labelled); `at`: the cursor's cell."""
        super().__init__()
        self.title_text = title
        self.data = data
        self.marks = as_marks(marks)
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
        for k, (label, z, *_) in enumerate(self.marks, 1):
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
