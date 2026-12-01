"""The map side's Textual pieces left (web-editor-maps): `FittedMap`, the native forms' map widget, and two helpers.

The map form (the painter, the palette, the legend panel, the layer and level bars, New map) is the editor
presenter's (`fights.present.editor.mapform`), drawn by the Textual adapter; the pure helpers moved to
`fights.present.editor.maps` and are re-exported here, where the native forms of wave 7b (the scenario placer, the
world placer, the map picker) import them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Horizontal
from textual.widgets import Input, Label

from fights.ui import mapview as MV
from fights.present.editor.maps import (  # re-exported: moved to the model (web-editor-maps)
    BROKEN,
    layer_overlay,
    layer_rows,
    ceiling_marks,
    paint_text,
    shape_preview,
    FIGHT_SETTINGS,
    MAX_SIDE,
    MIN_WALLED,
    EXITS_SHOWN,
    PAINTER_HELP,
    AREA_TINT,
    TABLE_HELP,
    NEW_GLYPHS,
    WALL,
    FLOOR,
    DOOR,
    new_map_data,
    rect_cells,
    outline_cells,
    line_cells,
    SHAPES,
    TOOL_KEYS,
    resize_rows,
    map_size,
    map_levels,
    paint_grid,
    stacked_rows,
    each_rows,
    level_names,
    open_glyphs,
    SIGHT_CHOICES,
    SIGHT_OF,
    COVER_CHOICES,
    SOFT_CHOICES,
    BETWEEN_CHOICES,
    default_tile,
    resolved_tile,
    tile_options,
    under_options,
    FLOOR_NOTE,
    PALETTE_TEXT,
    more_label,
    more_tooltip,
    HIDDEN_RULE,
    HIDDEN_COVER,
    HIDDEN_GROUND,
    _not_floor_like,
    BETWEEN_WORDS,
    between_of,
    OPEN_REFUSALS,
    STAIR_RULE,
    between_problem,
    level_rows_of,
    terrain_words,
    palette_hint,
    palette_label,
    _new_map_size_problem,
    _set_legend_key,
    OPEN_AIR,
    OPEN_GLYPHS,
    OPEN_TILES,
    LEVEL_LABEL,
    LEVEL_MOVES,
    open_air_entry,
    lost_cells,
)

if TYPE_CHECKING:
    from textual import events
    from textual.app import ComposeResult
    from textual.widget import Widget

    from fights.ui.editor.scenarios import NewScenarioScreen


class FittedMap(MV.MapView):
    """A MapView whose window fits its content size: the map painter, the scenario placer and the map pickers.

    A MapView whose window fits its own content size (refitted on resize): the map painter, the scenario placer and
    the world form's map picker. Subclasses set `grid` and draw in draw(). While drags() says so, a mouse drag from
    one cell to another picks both corners of a zone, as Enter on each would (pick()); a release on the cell pressed
    is a click (MapState.press() / release(); a shape or zone begun is dropped on a level change, MapState's
    `anchor`).
    """

    ALLOW_SELECT = False  # a drag marks a zone: the map's characters are never selected as text

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the map with its own viewport, redrawn by draw()."""
        super().__init__(*args, **kw)
        self.window = MV.Viewport()
        self.redraw = self.draw
        self.anchor = None  # where a shape or a zone being drawn starts (the state's)

    def drags(self) -> bool:
        """Whether a mouse drag marks a zone now (by default never: the painter's strokes are keys only)."""
        return False

    def draw(self) -> None:
        """Draw the map (each subclass draws its own)."""

    def fit(self) -> None:
        """Fit the window to the content size and keep the cursor in view (once laid out)."""
        if self.grid is None:
            return None
        size = self.content_size
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.call_after_refresh(self.refit)
        self.window.fit(self.grid, max(1, size.width // 2), max(1, size.height))
        self.reveal(self.cursor)
        return None

    def refit(self) -> None:
        """Fit and redraw, once the map has a size and a grid."""
        if self.grid is not None and self.content_size.width and self.content_size.height:
            self.fit()
            self.draw()

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: fit the window again and redraw."""
        self.fit()
        self.draw()


def _stop_and_create(screen: NewScenarioScreen, ev: Input.Submitted) -> None:
    """Enter in a New dialog's field: create (NewScenarioScreen)."""
    ev.stop()
    screen.create()


def _mapline(first: str, first_input: dict, second: str, second_input: dict, *extra: Widget) -> ComposeResult:
    """A form line of two labelled inputs (EditorApp.compose: the map's and the scenario's), then `extra` widgets."""
    with Horizontal(classes="mapline"):
        yield Label(first)
        yield Input(**first_input)
        yield Label(second)
        yield Input(**second_input)
        yield from extra
