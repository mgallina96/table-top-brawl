"""The editor's map picker (`web-editor-scenarios`): a cell or a zone of a map, picked on the map.

`MapPickPresenter` (MapPickScreen) shows a map (the editor's record of it, unsaved edits included) with a cursor and
the zones it is told about (a world's entries and road ends on that map) shaded and numbered, their labels listed
under it. In cell mode Enter or a click picks the cursor's cell; in zone mode Enter on two opposite corners picks the
zone (corners sorted), and so does a mouse drag from one corner to the other; Esc cancels. It is popped with
`[x, y]`, `[x1, y1, x2, y2]` or None. The world form opens it beside each of its cells and zones.

A `Mark` is one numbered thing on a map (a world's entry, road end or group home): its label, its zone, and what it
is (`kind` and `key`). `mark_cells()`, `mark_numbers()`, `marks_at()` and `describe_marks()` number and describe a
map's marks alike for the picker and the world placer; `pick_text()` draws the picker's map.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, NamedTuple

from rich.text import Text

from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import map as PM
from fights.present.editor.maps import paint_grid, rect_cells, stacked_rows
from fights.present.map.view import map_component
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Sequence

MARK_STYLE = "bold black on yellow"  # the number on a labelled zone's first cell
XY = 2  # a cell's length: [x, y]
PICK_MAP = "mp-map"
BROKEN = "The map's rows or legend are broken: fix them in the map's JSON tab."

# MapPickScreen's CSS, as the components' styles
DIALOG = {"align": "center middle"}
MPBOX = {"width": "90%", "height": "90%", "border": "thick $primary", "background": "$surface", "padding": "0 1"}
MPHINT = {"height": "auto"}
MPMAP = {"height": "1fr"}
MPMARKS = {"height": "auto", "max-height": "8"}
PICK_BINDINGS = (
    KY.Binding("enter", "map.pick", "Pick"),
    KY.Binding("escape", "map.clear", "Cancel"),
    KY.Binding("z", "map.overview", "Overview"),
)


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


def pick_text(
    grid: dict,
    marks: Sequence[Mark],
    *,
    cursor: tuple | None,
    anchor: tuple | None,
    window: PM.Viewport | None,
    rows: list | None,
    tileset: dict | str | None,
) -> Text:
    """The picker's map (PickMap.draw()): the labelled zones shaded and numbered, the zone being marked, the cursor."""
    preview = rect_cells(anchor, cursor) if anchor is not None and cursor is not None else []
    return PM.map_text(
        grid,
        (),
        shade=set(preview),
        cursor=cursor,
        anchor=anchor,
        zone=mark_cells(marks),
        window=window,
        rows=rows,
        tileset=tileset,
        marks=mark_numbers(marks),
    )


def marks_text(marks: Sequence[Mark]) -> Text:
    """The labels under the picker's map: each mark's number, label and zone."""
    labels = Text()
    for k, (label, z, *_) in enumerate(marks, 1):
        labels.append(f"{k:<2}", MARK_STYLE).append(f" {label}  {z[0]},{z[1]}-{z[2]},{z[3]}\n")
    return labels


class MapPickPresenter(Presenter):
    """A cell or a zone picked on a map (MapPickScreen): Enter or a click (a zone: two corners, or a drag), Esc cancels.

    Popped with `[x, y]`, `[x1, y1, x2, y2]` or None. `tileset`: what the map is drawn with (the editor's).
    """

    MODAL = True
    SIZED = True  # the map's window is fitted to its size
    HELP_GROUP = "Map picker"

    def __init__(
        self,
        title: str,
        data: dict,
        marks: Sequence[Mark | tuple[str, list[int]]] | None = None,
        *,
        zone: bool = False,
        at: Sequence[int] | None = None,
        tileset: dict | str | None = None,
    ) -> None:
        """The picker for `title` on the map record `data` (`marks` shaded and labelled); `at`: the cursor's cell."""
        super().__init__()
        self.title_text = title
        self.data = data
        self.marks = as_marks(marks)
        self.zone = zone
        self.at = tuple(at[:2]) if at is not None and len(at) >= XY else None
        self.tileset = tileset
        self.grid = paint_grid(data)
        self.rows = stacked_rows(data) if self.grid is not None else []
        state = self.add_map(PICK_MAP, PM.MapState())
        state.fitted = True
        state.grid = self.grid
        state.window = PM.Viewport()
        state.keep_cursor = True
        if self.grid is not None:
            cells = self.grid["cells"]
            state.shade = set(cells)
            state.cursor = self.at if self.at in cells else min(cells, key=lambda c: (c[1], c[0]))
            state.window.fit(self.grid, self.grid["w"], self.grid["h"])
        state.drags = zone
        self.focused = PICK_MAP

    @property
    def map_view(self) -> PM.MapState:
        """The picker's map (what the old screen's `view` was: its cursor, its anchor)."""
        return self.maps[PICK_MAP]

    def hint(self) -> Text:
        """What the picker picks, and what Enter does now."""
        s = self.map_view
        if not self.zone:
            what = "Enter or a click picks the cursor's cell"
        elif s.anchor is None:
            what = "Enter on a corner, then on the opposite one (or drag from one to the other)"
        else:
            what = f"zone from {s.anchor[0]},{s.anchor[1]}: Enter on the opposite corner"
        here = f"  cursor {s.cursor[0]},{s.cursor[1]}" if s.cursor is not None else ""
        return Text(f"{self.title_text}: {what}; Esc cancels.{here}", "bold")

    def view(self) -> K.Root:
        """The hint, the map, the labels."""
        s = self.map_view
        if self.grid is None:
            body: K.Component = K.Static(Text(BROKEN, "yellow"), id=PICK_MAP, style=MPMAP)
        else:

            def detail(_frame: object) -> Text:
                return pick_text(
                    self.grid,  # type: ignore[arg-type]
                    self.marks,
                    cursor=s.cursor,
                    anchor=s.anchor,
                    window=s.window,
                    rows=self.rows,
                    tileset=self.tileset,
                )

            def overview() -> tuple[Text, int]:
                cols, rows = s.fit_size or (None, None)
                return PM.overview_text(self.grid, (), window=s.window, cursor=s.ov_cursor, cols=cols, rows=rows,  # type: ignore[arg-type]
                                        glyph_rows=self.rows, tileset=self.tileset)  # fmt: skip

            body = map_component(
                s,
                detail,
                overview,
                focused=self.focused == PICK_MAP,
                tooltip=describe_marks(self.marks, s.hover),
                style=MPMAP,
                bindings=PICK_BINDINGS,
                fit=True,
            )
            body = dataclasses.replace(body, focus_style={})
        box = K.Column(
            K.Static(self.hint(), id="mp-hint", style=MPHINT),
            body,
            K.Static(marks_text(self.marks), id="mp-marks", style=MPMARKS),
            id="mpbox",
            style=MPBOX,
        )
        return K.Root(box, style=DIALOG)

    def on_map(self, event: EV.MapEvent) -> None:
        """Enter or a click: the cell, or a corner of the zone; a drag: the zone; Esc: nothing."""
        s = self.map_view
        if isinstance(event, EV.MapPicked):
            self.picked(event.cell)
        elif isinstance(event, EV.MapCleared):
            self.cancel()
        elif isinstance(event, EV.ZoneMarked) and self.zone:
            s.anchor = None
            self.done(sorted_zone(event.a, event.b))

    def picked(self, cell: tuple[int, int]) -> None:
        """Enter or a click on a cell: the cell; in zone mode the first corner, or the zone once both are given."""
        s = self.map_view
        if not self.zone:
            self.done([cell[0], cell[1]])
            return
        if s.anchor is None:
            s.anchor = cell
            return
        a, s.anchor = s.anchor, None
        self.done(sorted_zone(a, cell))

    def cancel(self) -> None:
        """Esc: nothing picked."""
        self.done(None)

    def done(self, value: list | None) -> None:
        """Popped with `value`."""
        if self.ctx is not None:
            self.ctx.pop(value)
