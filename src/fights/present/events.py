"""What happens to a presenter: small dataclasses a host hands to `Presenter.handle()`.

Key names are Textual's (`enter`, `ctrl+q`, `question_mark`, a letter as itself), so a screen's binding table carries
over as data. `target` is a component's id. A component's own events (`Highlighted`, `Selected`, `Toggled`,
`Pressed`, `Changed`) come from its widget in Textual, from `fights.present.behave` in the other hosts.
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
    """Field `target` now holds `value`."""

    target: str
    value: str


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
class Result:
    """A pushed screen's answer, for the presenter that pushed it (`token`: what it named the push)."""

    token: str
    value: object = None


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
    | Result
)
