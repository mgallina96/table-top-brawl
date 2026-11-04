"""A presenter holding one map, for the map's tests (no test here): `MapFixture`, its Textual app, the fixture maps.

`MapFixture(grid, chars)` shows a pane (`mappane`, titled with the map's name, its subtitle the cursor's cell) holding
a `kit.Map` (`map`) of `grid` with `chars` on it, through a window of WINDOW cells, the map focused; it records the
map's events in `got` and answers a hovered cell with its words (`describe_cell()`) as the tooltip. `MapApp` runs it
under the Textual adapter (the start app's pane CSS). The fixture fight is tests/web_fight.py's (the alley, Aida
Grassi, Zoie Ross and three dogs).
"""

from __future__ import annotations

from rich.text import Text

from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import kit as K
from fights.present import style as ST
from fights.present.map import MapState, Viewport, describe_cell, map_text, overview_text, place_callouts
from fights.present.map.view import map_component
from fights.present.presenter import Presenter, Program
from fights.ui.presenter_host import PresenterApp

WINDOW = (30, 12)  # the map's window, in cells
TILESET = "dark"


def fixture_map(name: str) -> dict:
    """A map of the fixture data (`alley.json`, `two_level_loft.json`) loaded by the engine."""
    return R.load_map(str(R.MAPS_PATH / name))


class MapFixture(Presenter):
    """See the module's docstring."""

    def __init__(
        self,
        grid: dict,
        chars: list | None = None,
        *,
        sides: dict | None = None,
        focus: bool = True,
        window: tuple[int, int] = WINDOW,
    ) -> None:
        super().__init__()
        self.grid, self.chars, self.sides = grid, list(chars or []), sides
        self.colors: dict = {}
        self.tooltip: str | None = None
        self.got: list = []
        state = self.add_map("map", MapState())
        state.grid = grid
        state.window = Viewport.whole(grid).fit(grid, *window)
        cols, rows = window
        state.pad = (cols - state.window.cols, (rows - state.window.rows) // 2)  # a small map centred (fit_window())
        self.window_size = window
        if focus:
            self.focused = "map"

    @property
    def state(self) -> MapState:
        return self.maps["map"]

    def on_map(self, event) -> None:
        self.got.append(event)
        if isinstance(event, EV.CellHovered):
            self.tooltip = (
                None
                if event.cell is None
                else describe_cell(self.grid, event.cell, self.chars, (), {}, lambda c: "on their own")
            )

    def detail(self, frame) -> Text:
        s = self.state
        return map_text(
            self.grid,
            self.chars,
            sides=self.sides,
            colors=self.colors,
            shade=s.shade,
            cursor=s.cursor if self.focused == "map" else None,
            window=s.window,
            tileset=TILESET,
            frame=frame,
            callouts=place_callouts(s.shown_callouts(), self.grid, s.window),
        )

    def overview(self) -> tuple[Text, int]:
        s = self.state
        cols, rows = self.window_size
        return overview_text(
            self.grid,
            self.chars,
            sides=self.sides,
            colors=self.colors,
            window=s.window,
            cursor=s.ov_cursor,
            cols=2 * cols,
            rows=rows,
            tileset=TILESET,
        )

    def view(self) -> K.Root:
        cols, rows = self.window_size
        s = self.state
        sub = "" if s.cursor is None else f"go to {R.fmt_cell(s.cursor)}"
        comp = map_component(
            s,
            self.detail,
            self.overview,
            focused=self.focused == "map",
            tooltip=self.tooltip,
            style={"width": str(2 * cols), "height": str(rows)},
        )
        pane = K.Pane(
            title=self.grid["name"],
            body=(comp,),
            id="mappane",
            subtitle=sub,
            style={"width": str(2 * cols + 4), "height": str(rows + 2)},
        )
        return K.Root(pane)


class MapProgram(Program):
    """A program around one MapFixture."""

    TITLE = "Map"
    BINDINGS = ()
    PALETTE = False

    def __init__(self, presenter: MapFixture) -> None:
        self.presenter = presenter

    def first(self) -> MapFixture:
        return self.presenter


class MapApp(PresenterApp):
    """The fixture under the Textual adapter, with the start app's pane CSS."""

    CSS = f"""
    .pane {{ border: {ST.PANE_STYLE["border"]}; padding: {ST.PANE_STYLE["padding"]}; }}
    .pane:focus, .pane:focus-within {{ border: {ST.PANE_FOCUS_BORDER}; }}
    """

    def __init__(self, presenter: MapFixture) -> None:
        super().__init__(MapProgram(presenter))
