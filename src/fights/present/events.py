"""What happens to a presenter: small dataclasses a host hands to `Presenter.handle()`.

Key names are Textual's (`enter`, `ctrl+q`, `question_mark`, a letter as itself), so a screen's binding table carries
over as data. `target` is a component's id. A component's own events (`Highlighted`, `Selected`, `Toggled`,
`Pressed`, `Changed`) come from its widget in Textual, from `fights.present.behave` in the other hosts; a map's
(`MapPicked`, `MapCleared`, `FighterClicked`, `ZoneMarked`, `CellHovered`, `MapZoomed`, `MotionDone`) from its
`MapState`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    """A key the presenter's bindings may answer (the router has already offered it to the focused component)."""

    name: str


@dataclass(frozen=True)
class Click:
    """A click on component `target`: on one of its options, or on a cell of it (x, y inside its content)."""

    target: str
    option: str | None = None
    cell: tuple[int, int] | None = None


@dataclass(frozen=True)
class Highlighted:
    """List `target` highlighted option `option` (its id) at `index`."""

    target: str
    option: str | None
    index: int | None


@dataclass(frozen=True)
class Selected:
    """List `target` selected its highlighted option (Enter or a click)."""

    target: str
    option: str
    index: int


@dataclass(frozen=True)
class Toggled:
    """Selection list `target` ticked (`on`) or unticked option `option`."""

    target: str
    option: str
    on: bool


@dataclass(frozen=True)
class Pressed:
    """Button `target` was pressed."""

    target: str


@dataclass(frozen=True)
class Changed:
    """Field `target` now holds `value` (`valid`: whether it passes the field's range; Textual's Input.Changed)."""

    target: str
    value: str
    valid: bool = True


@dataclass(frozen=True)
class Focused:
    """Component `target` took the focus (a click, Tab, a host's own focus move)."""

    target: str | None


@dataclass(frozen=True)
class Timer:
    """The timer `name` the presenter set fell due."""

    name: str


@dataclass(frozen=True)
class WorkerDone:
    """The worker `name` finished: its `result`, or the `error` it raised."""

    name: str
    result: object = None
    error: BaseException | None = None


@dataclass(frozen=True)
class WorkerProgress:
    """The worker `name` posted `value` while it runs (a worker run with progress; before its WorkerDone)."""

    name: str
    value: object = None


@dataclass(frozen=True)
class NodeHighlighted:
    """Tree `target`'s cursor moved onto node `node` (its id)."""

    target: str
    node: str


@dataclass(frozen=True)
class NodeSelected:
    """Tree `target`'s node `node` was selected (Enter or a click on its label)."""

    target: str
    node: str


@dataclass(frozen=True)
class NodeToggled:
    """Tree `target`'s node `node` opened (`expanded`) or closed; a section or a choice's overlay (`node` "") too."""

    target: str
    node: str
    expanded: bool


@dataclass(frozen=True)
class Resized:
    """The screen is now `cols` x `rows` cells."""

    cols: int
    rows: int


@dataclass(frozen=True)
class Sized:
    """Component `target` (one with `report_size`) was laid out with a content size of `width` x `height` cells."""

    target: str
    width: int
    height: int


@dataclass(frozen=True)
class Result:
    """A pushed screen's answer, for the presenter that pushed it (`token`: what it named the push)."""

    token: str
    value: object = None


@dataclass(frozen=True)
class MapPicked:
    """Map `target`: Enter on its cursor's shaded cell, or a click on a shaded cell."""

    target: str
    cell: tuple[int, int]


@dataclass(frozen=True)
class MapCleared:
    """Map `target`: Esc out of the detail view."""

    target: str


@dataclass(frozen=True)
class FighterClicked:
    """Map `target`: a click on a cell the cursor can't go to (a fighter there, say)."""

    target: str
    cell: tuple[int, int]


@dataclass(frozen=True)
class ZoneMarked:
    """Map `target`: a drag from corner `a` to corner `b` (while the map's drags mark a zone)."""

    target: str
    a: tuple[int, int]
    b: tuple[int, int]


@dataclass(frozen=True)
class MapZoomed:
    """Map `target`: its zoom changed (ctrl+plus / minus on the web); its owner fits the window to it again."""

    target: str
    zoom: float


@dataclass(frozen=True)
class CellHovered:
    """Map `target`: the mouse is now over `cell` (None: it left the map's cells)."""

    target: str
    cell: tuple[int, int] | None


@dataclass(frozen=True)
class MotionDone:
    """Map `target`: its motion ended (the last frame's time is up, or a key or a press finished it)."""

    target: str


@dataclass(frozen=True)
class TextSelected:
    """Log `target`: the text the mouse selected in it ("" when the selection went), lines joined by newlines."""

    target: str
    text: str


@dataclass(frozen=True)
class Submitted:
    """Text field `target`: Enter was pressed in it, holding `value` (Textual's Input.Submitted)."""

    target: str
    value: str


@dataclass(frozen=True)
class FilesChanged:
    """One of the files watched as `name` (`ctx.watch(paths, name)`) changed its size or modification time."""

    name: str


@dataclass(frozen=True)
class Attached:
    """The web host: the session's last tab went (`on` False) or a tab connected to it again (`on` True)."""

    on: bool


MapEvent = MapPicked | MapCleared | FighterClicked | ZoneMarked | CellHovered | MapZoomed | MotionDone

Event = (
    Key
    | Click
    | Highlighted
    | Selected
    | Toggled
    | Pressed
    | Changed
    | Focused
    | Timer
    | WorkerDone
    | WorkerProgress
    | NodeHighlighted
    | NodeSelected
    | NodeToggled
    | Resized
    | Sized
    | Result
    | TextSelected
    | Submitted
    | FilesChanged
    | Attached
    | MapEvent
)
