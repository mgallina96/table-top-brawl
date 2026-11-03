"""The component kit: what a screen shows, as plain data a host draws.

A presenter's `view()` returns a `Root` holding components, each with an id (the host finds its widget by it) and its
layout as a small subset of Textual CSS (`STYLE_KEYS`), which the Textual adapter applies as a stylesheet keyed by id.
Containers: `Row`, `Column` and `Pane` (a border, a title and the panel key shown in it). Leaves: `Static` (Rich text),
`Button`, `OptionList`, `SelectionList`, `Input`, `Header`, `Footer` and `MapCells` (a map the web client draws on a
canvas). A component with the class `exact` is painted by the web client glyph by glyph on the cell grid. The
interactive components' state (the highlighted option, the ticked ones, a field's value) is part of them: the
presenter holds it and the view says it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from rich.text import Text

# the Textual CSS properties a component may carry (the subset `web-shell`'s layout engine will compute)
STYLE_KEYS = frozenset(
    {
        "width",
        "height",
        "min-width",
        "max-width",
        "min-height",
        "max-height",
        "margin",
        "padding",
        "align",
        "text-align",
        "dock",
        "display",
        "color",
        "background",
        "text-style",
        "border",
    }
)
PANE_CLASS = "pane"  # the class a pane's widget carries: the app's stylesheet draws its border and its focus


def check_style(style: dict[str, str], where: str) -> None:
    """Refuse a style property outside STYLE_KEYS (`where`: the component, for the message)."""
    if extra := sorted(set(style) - STYLE_KEYS):
        msg = f"{where}: style properties outside the kit's subset: {extra}"
        raise ValueError(msg)


@dataclass
class Component:
    """What every component has: an id (None: the host never needs to find it), its style and its classes."""

    id: str | None = field(default=None, kw_only=True)
    style: dict[str, str] = field(default_factory=dict, kw_only=True)
    classes: str = field(default="", kw_only=True)

    def __post_init__(self) -> None:
        """Check the style against the subset."""
        check_style(self.style, f"{type(self).__name__} {self.id!r}")

    @property
    def children(self) -> tuple[Component, ...]:
        """The components inside this one (none for a leaf)."""
        return ()

    @property
    def focusable(self) -> bool:
        """Whether the component can take the focus."""
        return False

    @property
    def shown(self) -> bool:
        """Whether its own style shows it (`display: none` hides it and everything inside)."""
        return self.style.get("display", "block") != "none"


class Container(Component):
    """A component holding others, in order."""

    def __init__(
        self,
        *items: Component,
        id: str | None = None,  # noqa: A002  a component is found by its id, as a Textual widget is
        style: dict[str, str] | None = None,
        classes: str = "",
    ) -> None:
        """The container of `items`, with its id, style and classes."""
        self.items = tuple(items)
        self.id = id
        self.style = dict(style or {})
        self.classes = classes
        self.__post_init__()

    def __repr__(self) -> str:
        """Its kind, id and items."""
        return f"{type(self).__name__}(id={self.id!r}, {len(self.items)} items)"

    @property
    def children(self) -> tuple[Component, ...]:
        """The components inside, in order."""
        return self.items


class Root(Container):
    """A screen's view: the components it holds, its own style (`align` of a dialog's screen, say)."""


class Row(Container):
    """Components side by side (Textual's Horizontal)."""


class Column(Container):
    """Components one under the other (Textual's Vertical)."""


@dataclass
class Pane(Component):
    """A bordered pane: `title` and the panel `key` in its border, holding `body`.

    A pane holding one list and no id of its own is drawn as that list with the border (the list is the pane, as the
    screens have always drawn it); otherwise it is a container with `id`, scrolling when `scroll` is set (a scroll
    pane takes the focus, as Textual's VerticalScroll does). `key` "" shows the title alone.
    """

    title: str = ""
    key: str = ""
    body: tuple[Component, ...] = ()
    scroll: bool = False
    classes: str = field(default=PANE_CLASS, kw_only=True)

    @property
    def children(self) -> tuple[Component, ...]:
        """The components inside, in order."""
        return self.body

    @property
    def is_list(self) -> bool:
        """Whether the pane is drawn as its one list."""
        return self.id is None and len(self.body) == 1 and isinstance(self.body[0], OptionList)

    @property
    def focus_id(self) -> str | None:
        """The id of the widget that takes the pane's focus: its list's, or its own when it scrolls."""
        if self.is_list:
            return self.body[0].id
        return self.id if self.scroll else None

    @property
    def focusable(self) -> bool:
        """A scroll pane takes the focus (a list pane's list does)."""
        return self.scroll and not self.is_list

    @property
    def border_title(self) -> str:
        """The title in its border: "Title (k)", or the title alone without a key."""
        return f"{self.title} ({self.key})" if self.key else self.title


@dataclass
class Static(Component):
    """Text: Rich `Text`, or a plain string (read as Textual markup, as a Static reads it)."""

    text: Text | str = ""


@dataclass
class Button(Component):
    """A button: its label and variant ("default", "primary", ...); Enter or a click presses it."""

    label: str = ""
    variant: str = "default"

    @property
    def focusable(self) -> bool:
        """A button takes the focus."""
        return True


@dataclass
class Option:
    """One option of a list: its id, its Rich label (lines and all), whether it can't be picked."""

    id: str
    label: Text | str
    disabled: bool = False

    @property
    def lines(self) -> int:
        """How many lines the option takes (its label's lines; no wrapping)."""
        plain = self.label if isinstance(self.label, str) else self.label.plain
        return plain.count("\n") + 1


@dataclass
class OptionList(Component):
    """A list of options, one highlighted (None: none yet); Enter or a click selects it."""

    options: tuple[Option, ...] = ()
    highlighted: int | None = None

    @property
    def focusable(self) -> bool:
        """A list takes the focus."""
        return True

    def index_of(self, option_id: str) -> int | None:
        """The index of the option `option_id`, or None."""
        return next((i for i, o in enumerate(self.options) if o.id == option_id), None)

    @property
    def highlighted_option(self) -> Option | None:
        """The highlighted option, or None."""
        h = self.highlighted
        return self.options[h] if h is not None and 0 <= h < len(self.options) else None


@dataclass
class SelectionList(OptionList):
    """A list of options each ticked or not (`selected`: their ids, in the order they were ticked)."""

    selected: tuple[str, ...] = ()


@dataclass
class Input(Component):
    """A one-line text field: its value and the placeholder shown while it is empty."""

    value: str = ""
    placeholder: str = ""

    @property
    def focusable(self) -> bool:
        """A field takes the focus."""
        return True


@dataclass
class Header(Component):
    """The screen's header: the app's title and the screen's sub-title (None: the app's)."""

    title: str | None = None
    sub_title: str | None = None


@dataclass
class MapCells(Component):
    """A map the web client draws on a canvas: rows of cells `[glyph, fg, bg, flags]`, two characters a cell.

    The cells start `offset` (characters, lines) into the component's content; the host sends them with its map
    region. A click on it is a Click with the cell (characters, lines inside the content).
    """

    cells: list = field(default_factory=list)
    offset: tuple[int, int] = (0, 0)


@dataclass
class Footer(Component):
    """The footer: the bindings shown (the host reads them from the presenter and the program)."""


def walk(root: Component) -> Iterator[Component]:
    """Every component of the tree under `root` (itself first), in view order."""
    yield root
    for child in root.children:
        yield from walk(child)


def shown_walk(root: Component) -> Iterator[Component]:
    """The components of the tree that are shown (a hidden one hides everything inside), in view order."""
    if not root.shown:
        return
    yield root
    for child in root.children:
        yield from shown_walk(child)


def find(root: Component, cid: str) -> Component | None:
    """The component with id `cid` in the tree, or None."""
    return next((c for c in walk(root) if c.id == cid), None)


def by_id(root: Component) -> dict[str, Component]:
    """Every component of the tree that has an id, by id."""
    return {c.id: c for c in walk(root) if c.id is not None}


def parents(root: Component) -> dict[int, Component]:
    """Each component's container, by the component's `id()` (the root has none)."""
    out: dict[int, Component] = {}
    for c in walk(root):
        for child in c.children:
            out[id(child)] = c
    return out
