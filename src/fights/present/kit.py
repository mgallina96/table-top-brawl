"""The component kit: what a screen shows, as plain data a host draws.

A presenter's `view()` returns a `Root` holding components, each with an id (the host finds its widget by it) and its
layout as a small subset of Textual CSS (`STYLE_KEYS`), which the web client lays out.
Containers: `Row`, `Column` and `Pane` (a border, a title and the panel key shown in it). Leaves: `Static` (Rich text),
`Button`, `OptionList`, `SelectionList`, `Input`, `Header`, `Footer` and `Map` (a map as drawn, with its MapState on
the presenter). The editor's (`web-editor-records`):
`Grid`, `Select`, `Checkbox`, `Tree`, `Tabs`, `Switcher`, `Collapsible` and `CodeEditor` (`soft_wrap`: its lines
wrap at its width); any component may carry a tooltip.
A component with the class `exact` is painted by the web client glyph by glyph on the cell grid. The
interactive components' state (the highlighted option, the ticked ones, a field's value) is part of them: the
presenter holds it and the view says it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rich.text import Text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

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
        "content-align",
        "text-align",
        "dock",
        "display",
        "color",
        "background",
        "background-tint",
        "text-style",
        "border",
        "border-top",
        "text-wrap",
        "text-overflow",
        "scrollbar-size-vertical",
        "scrollbar-gutter",
        "layout",
        "grid-size",
        "grid-columns",
        "grid-gutter",
    }
)
# the parts of a widget a component may style (its Textual component classes and children): the parts by kind
PART_KEYS = {
    "Input": frozenset({"placeholder"}),  # Input > .input--placeholder
    "Select": frozenset(
        {"label", "label-value", "arrow", "overlay", "current"}
    ),  # SelectCurrent (#label, .arrow); list
    "Checkbox": frozenset({"button", "label", "button-on", "label-on"}),  # > .toggle--button / --label, and on
    "Collapsible": frozenset({"contents"}),  # Collapsible > Contents
}
PANE_CLASS = "pane"  # the class a pane's widget carries: the app's stylesheet draws its border and its focus


def check_style(style: dict[str, str], where: str) -> None:
    """Refuse a style property outside STYLE_KEYS (`where`: the component, for the message)."""
    if extra := sorted(set(style) - STYLE_KEYS):
        msg = f"{where}: style properties outside the kit's subset: {extra}"
        raise ValueError(msg)


@dataclass
class Component:
    """What every component has: an id (None: the host never needs to find it), its style, classes and tooltip."""

    id: str | None = field(default=None, kw_only=True)
    style: dict[str, str] = field(default_factory=dict, kw_only=True)
    classes: str = field(default="", kw_only=True)
    tooltip: str | None = field(default=None, kw_only=True)
    focus_style: dict[str, str] = field(default_factory=dict, kw_only=True)  # the style while focused (`#id:focus`)
    parts: dict[str, dict[str, str]] = field(default_factory=dict, kw_only=True)  # its parts' styles (PART_KEYS)
    report_size: bool = field(default=False, kw_only=True)  # its content size reported after a layout (`Sized`)

    def __post_init__(self) -> None:
        """Check the style, the focus style and the parts' styles against the subset."""
        where = f"{type(self).__name__} {self.id!r}"
        check_style(self.style, where)
        check_style(self.focus_style, f"{where} (focused)")
        if extra := sorted(set(self.parts) - PART_KEYS.get(type(self).__name__, frozenset())):
            msg = f"{where}: no such parts: {extra}"
            raise ValueError(msg)
        for name, style in self.parts.items():
            check_style(style, f"{where} ({name})")

    @property
    def children(self) -> tuple[Component, ...]:
        """The components inside this one (none for a leaf)."""
        return ()

    @property
    def shown_children(self) -> tuple[Component, ...]:
        """The components inside that are drawn now (a switcher's current one, an open section's body)."""
        return self.children

    @property
    def focusable(self) -> bool:
        """Whether the component can take the focus."""
        return False

    @property
    def shown(self) -> bool:
        """Whether its own style shows it (`display: none` hides it and everything inside)."""
        return self.style.get("display", "block") != "none"


LEVEL_MARK = "\ue000"  # in the title of a pane holding a map with levels: where the browser names the level shown


class Container(Component):
    """A component holding others, in order."""

    def __init__(
        self,
        *items: Component,
        id: str | None = None,  # noqa: A002  a component is found by its id, as a Textual widget is
        style: dict[str, str] | None = None,
        classes: str = "",
        tooltip: str | None = None,
        focus_style: dict[str, str] | None = None,
        report_size: bool = False,
    ) -> None:
        """The container of `items`, with its id, style, classes, tooltip, focus style and its size reported."""
        self.items = tuple(items)
        self.id = id
        self.style = dict(style or {})
        self.classes = classes
        self.tooltip = tooltip
        self.focus_style = dict(focus_style or {})
        self.parts = {}
        self.report_size = report_size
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


class Grid(Container):
    """Components in a grid (Textual's Grid): `grid-size`, `grid-columns` and `grid-gutter` in its style."""


class Panes(Container):
    """The fight screen's panes, laid out by the browser (display-switches-client): every one, whatever is shown.

    `layout` "fight": the client gives each its place from the window's size and what it shows
    (web/client/src/layout.ts, screen.ts), by its role in `roles` ({a child's id: "bar", "turn", "details", "map",
    "strip", "note" or "log"}).
    `switches`: the keys that change what shows, {key: action}, answered in the page; `acts`: the keys that act, which
    give the panes back first; `opens`: the keys that open a dialog: what is typed after one waits for it on the host;
    `home`: the ids Esc leaves for the actions; `names`: {role: the panel's title}, for the notice as it is hidden;
    `beside`: the columns the narration takes beside them; `strip`: the rows of the log's
    strip under the big map (0: none). `fight`: which fight it is (another one starts from the settings); `back`: how
    often the host gave the panes back from a maximised one (a pick made on the big map).
    """

    def __init__(
        self,
        *items: Component,
        roles: dict[str, str],
        switches: dict[str, str] | None = None,
        acts: Iterable[str] = (),
        opens: Iterable[str] = (),
        home: Iterable[str] = (),
        names: dict[str, str] | None = None,
        beside: int = 0,
        strip: int = 0,
        fight: str = "",
        back: int = 0,
        **kw: object,
    ) -> None:
        """The panes `items`, with their roles, the page's keys and what of the layout is the host's."""
        super().__init__(*items, **kw)  # type: ignore[arg-type]
        self.layout = "fight"
        self.roles = dict(roles)
        self.switches = dict(switches or {})
        self.acts, self.opens, self.home = tuple(acts), tuple(opens), tuple(home)
        self.names = dict(names or {})
        self.beside, self.strip, self.fight, self.back = beside, strip, fight, back


@dataclass
class Pane(Component):
    """A bordered pane: `title` and the panel `key` in its border, holding `body`.

    A pane holding one list and no id of its own is drawn as that list with the border (the list is the pane, as the
    screens have always drawn it); otherwise it is a container with `id`, scrolling when `scroll` is set (a scroll
    pane takes the focus, as Textual's VerticalScroll does). `key` "" shows the title alone. `keys`: what stands in
    the title in place of its key while the panel has the focus ("l · z q"), put there by the browser.
    """

    title: str = ""
    key: str = ""
    body: tuple[Component, ...] = ()
    keys: str = ""
    subtitle: str = ""  # in the bottom edge, on the right (Textual's border_subtitle)
    scroll: bool = False
    bindings: tuple = ()  # keys.Binding rows that act while the focus is inside the pane (a widget's BINDINGS)
    classes: str = field(default=PANE_CLASS, kw_only=True)

    @property
    def children(self) -> tuple[Component, ...]:
        """The components inside, in order."""
        return self.body

    @property
    def is_list(self) -> bool:
        """Whether the pane is drawn as its one list (or its one tree or map, with a border of its own: the editor's
        `#tree`, `#palette` and `#painter` carry their panel's title in it).
        """  # noqa: D205  the summary runs over two lines
        return self.id is None and len(self.body) == 1 and isinstance(self.body[0], (OptionList, Tree, Map, CodeEditor))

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
    """Text: Rich `Text`, or a plain string (read as Textual markup, as a Static reads it).

    `can_focus`: it takes the focus (a Static subclass with `can_focus=True`, the world map); `bindings`: keys.Binding
    rows that act while it has the focus (the widget's own BINDINGS: the world map's arrows); `clickable`: a click on
    it is a `Click` for the presenter in every host (an editor step's title, which folds the step).
    """

    text: Text | str = ""
    can_focus: bool = False
    bindings: tuple = ()
    clickable: bool = False

    @property
    def focusable(self) -> bool:
        """A static takes the focus only when it says so."""
        return self.can_focus


SELECTOR_STYLE = {  # the fight screen's `Selector { ... }`
    "height": "1",
    "padding": "0 1",
    "background": "$boost",
    "text-wrap": "nowrap",
    "text-overflow": "ellipsis",
}
SELECTOR_FOCUS = {"background": "$primary 40%"}  # `Selector:focus`
LEFT_HALF, RIGHT_HALF = "<", ">"  # a click on a selector's left or right half (the `option` of behave.click())


@dataclass
class Selector(Static):
    """One choice among several on one line, as the turn panel draws it: "Target ◂ Aida Grassi · 2 ▸  1/4 (t)".

    `items`: (id, Rich label); `index`: the current one (None: none). `left` / `right` (focused) or a click on its
    left or right half step round them (a Changed with the item's id). Its text is drawn from them; the default
    style is the fight screen's.
    """

    title: str = ""
    key: str = ""
    items: tuple[tuple[str, Text], ...] = ()
    index: int | None = None
    style: dict[str, str] = field(default_factory=lambda: dict(SELECTOR_STYLE), kw_only=True)
    focus_style: dict[str, str] = field(default_factory=lambda: dict(SELECTOR_FOCUS), kw_only=True)

    def __post_init__(self) -> None:
        """Its text drawn from its items, then the style checked."""
        self.text = selector_text(self.title, self.key, self.items, self.index)
        super().__post_init__()

    @property
    def focusable(self) -> bool:
        """A selector takes the focus."""
        return True

    @property
    def value(self) -> str | None:
        """The id of the current item, or None."""
        return self.items[self.index][0] if self.index is not None and self.items else None


def selector_text(title: str, key: str, items: Sequence[tuple[str, Text]], index: int | None) -> Text:
    """A selector's line (the fight's Selector.show()): the title, then ◂ the label ▸ and its place, or "none"."""
    t = Text(f"{title} ", style="bold")
    if index is None or not items:
        t.append("none", style="dim")
    else:
        t.append("◂ ", style="bold cyan")
        t.append_text(items[index][1])
        t.append(" ▸", style="bold cyan")
        t.append(f"  {index + 1}/{len(items)}" + (f" ({key})" if key else ""), style="dim")
    t.no_wrap, t.overflow = True, "ellipsis"
    return t


@dataclass(eq=False)
class LogBuffer:
    """A log's lines, owned by its presenter: `write()` appends, hosts read what is new (`written` counts on).

    `max_lines`: the texts kept (None: all). A host wraps the lines at its width and keeps them (`wrapped()`), so a
    redraw never copies or wraps the whole log again.
    """

    max_lines: int | None = None
    lines: list[Text] = field(default_factory=list)
    written: int = 0  # texts written since the start (a host compares it with what it last drew)
    _wrapped: tuple = ()  # (key, texts seen, the lines) of the last wrapped()

    def write(self, text: Text | str) -> None:
        """Append `text` (a str is plain text, not markup)."""
        self.lines.append(text if isinstance(text, Text) else Text(text))
        self.written += 1
        if self.max_lines is not None and len(self.lines) > self.max_lines:
            del self.lines[: len(self.lines) - self.max_lines]

    def clear(self) -> None:
        """No lines (`written` goes on counting)."""
        self.lines.clear()
        self._wrapped = ()

    @property
    def plain(self) -> list[str]:
        """The texts written, as plain strings."""
        return [t.plain for t in self.lines]

    def wrapped(
        self, width: int, min_width: int, *, wraps: bool, wrap: Callable[[Text, int], list[Text]]
    ) -> list[Text]:
        """The lines as drawn at a content `width` (RichLog.write()'s width rule; `wrap` cuts a text into lines).

        Kept between calls: the texts written since are wrapped and appended; a new width wraps them all again.
        """
        key = (width, min_width, wraps, self.max_lines)
        if self._wrapped and self._wrapped[0] == key and self.written - self._wrapped[1] <= len(self.lines):
            seen, out = self._wrapped[1], self._wrapped[2]
            new = self.lines[len(self.lines) - (self.written - seen) :] if self.written > seen else []
        else:
            out, new = [], self.lines
        for text in new:
            longest = max((Text(line).cell_len for line in text.plain.split("\n")), default=0)
            render = max(min(longest, width) if wraps else longest, min_width)
            out.extend(wrap(text, render) if wraps else text.split("\n", allow_blank=True))
        if self.max_lines is not None and len(out) > self.max_lines:
            del out[: len(out) - self.max_lines]
        self._wrapped = (key, self.written, out)
        return out


FOLLOW_END = "end"  # every write scrolls the log to its end (RichLog's auto_scroll)
FOLLOW_BOTTOM = "bottom"  # a write scrolls to the end only when the log was at its bottom
FOLLOW_NONE = "none"  # a write never scrolls it


@dataclass
class Log(Component):
    """A log of Rich lines (Textual's RichLog): `buffer` holds them (the presenter writes to it).

    `wrap`: lines wrap at the width (else they run on); `follow`: FOLLOW_END, FOLLOW_BOTTOM or FOLLOW_NONE;
    `selectable`: the mouse selects its text and a click doesn't take the focus (the selection reaches the presenter
    as a TextSelected event); `min_width`: RichLog's (a line is never rendered narrower). A focused log scrolls on
    the arrow, page, home and end keys; the wheel scrolls it. The buffer's `max_lines` is RichLog's. `can_focus`
    False: only the wheel (the big map's log strip).
    """

    buffer: LogBuffer = field(default_factory=LogBuffer)
    wrap: bool = False
    follow: str = FOLLOW_END
    selectable: bool = False
    can_focus: bool = True
    min_width: int = 78

    @property
    def focusable(self) -> bool:
        """A log takes the focus (from a panel key or Tab; a selectable one not from a click)."""
        return self.can_focus


@dataclass
class Button(Component):
    """A button: its label and variant ("default", "primary", ...); Enter or a click presses it."""

    label: str = ""
    variant: str = "default"
    compact: bool = False  # no top and bottom edges: one row (Button(compact=True))

    @property
    def focusable(self) -> bool:
        """A button takes the focus."""
        return True


@dataclass
class Option:
    """One option of a list: its id, its Rich label (lines and all), whether it can't be picked, its tooltip.

    `tooltip`: shown while the mouse is over the option's row (the editor's `PeopleList`: a row's file).
    """

    id: str
    label: Text | str
    disabled: bool = False
    tooltip: str | None = None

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


INTEGER = "integer"  # an Input's type that takes only what Textual's integer Input takes


@dataclass
class Input(Component):
    """A one-line text field: its value, the placeholder shown while it is empty, and its `type` (text or integer).

    `max_length`: the most characters it takes (0: no limit; Textual's `max_length`). `suggestions`: the first one
    that starts with the value, ignoring case, shows its rest dim after it, and `right` takes it (Textual's
    `SuggestFromList(..., case_sensitive=False)`). `valid_range`: (least, most) of an integer, the field drawn
    invalid while its value isn't one of them (Textual's `Integer(least, most)` validator).
    """

    value: str = ""
    placeholder: str = ""
    type: str = "text"
    compact: bool = False  # no border, one row (Input(compact=True))
    max_length: int = 0
    suggestions: tuple[str, ...] = ()
    valid_range: tuple[int, int] | None = None
    invalid: bool = False  # the presenter's own check refuses the value (drawn invalid, as a failed validator)
    password: bool = False  # its characters drawn masked (Input(password=True)): a secret, such as an API key

    @property
    def suggestion(self) -> str:
        """The first suggestion that starts with the value, ignoring case, as written ("" when none does)."""
        return suggested(self.value, self.suggestions)

    @property
    def valid(self) -> bool:
        """Whether the value passes the field's range (always, without one) and the presenter's check (`invalid`)."""
        return not self.invalid and range_valid(self.value, self.valid_range)

    @property
    def checks_out(self) -> bool:
        """Whether the value passes the validator Textual gives the field: its range's, or an integer field's own
        Integer() (a number field without a range is checked once it was changed or left: `Presenter.validated`).
        """  # noqa: D205  the summary runs over two lines
        if self.valid_range is not None or self.type != INTEGER:
            return self.valid
        return range_valid(self.value, (-math.inf, math.inf))  # type: ignore[arg-type]

    @property
    def focusable(self) -> bool:
        """A field takes the focus."""
        return True


def suggested(value: str, suggestions: Sequence[str]) -> str:
    """What Textual's SuggestFromList(case_sensitive=False) suggests for `value`: the first match, else "".

    The match as written in the list (`right` makes it the value); its part past `value` is drawn dim.
    """
    if not value:
        return ""
    low = value.casefold()
    return next((s for s in suggestions if s.casefold().startswith(low)), "")


def range_valid(value: str, valid_range: tuple[int, int] | None) -> bool:
    """Whether `value` passes Textual's Integer(least, most) validator (no range: always)."""
    if valid_range is None:
        return True
    try:
        number = float(value)
    except ValueError:
        return False
    least, most = valid_range
    if math.isnan(number) or math.isinf(number) or not least <= number <= most:
        return False
    try:
        int(value)
    except ValueError:
        return False
    return True


BLANK = ""  # a Select's value while nothing is picked (its prompt shows)


@dataclass
class Select(Component):
    """A choice (Textual's Select): `options` as (label, value), the `value` (BLANK: none), its prompt.

    Also whether blank is allowed, and whether its overlay is open (`expanded`; the overlay's highlight is in the
    presenter's state).
    """

    options: tuple[tuple[str, str], ...] = ()
    value: str = BLANK
    prompt: str = "Select"
    allow_blank: bool = True
    expanded: bool = False
    compact: bool = False  # its current value without a border (Select(compact=True))

    @property
    def focusable(self) -> bool:
        """A choice takes the focus."""
        return True

    @property
    def overlay(self) -> tuple[Option, ...]:
        """The options its overlay lists: the prompt first when blank is allowed (Textual's), then each option."""
        head = (Option(BLANK, self.prompt),) if self.allow_blank else ()
        return head + tuple(Option(value, label) for label, value in self.options)

    @property
    def label(self) -> str:
        """What it shows closed: the picked option's label, else the prompt."""
        return next((lab for lab, value in self.options if value == self.value), self.prompt)


@dataclass
class Checkbox(Component):
    """A tick box with a label (drawn as the editor's `Tick`); `enter`, `space` or a click toggles it."""

    label: str = ""
    value: bool = False
    compact: bool = False  # no border, no padding (Checkbox(compact=True))

    @property
    def focusable(self) -> bool:
        """A tick box takes the focus."""
        return True


@dataclass
class TreeNode:
    """One node of a tree: its id (stable across rebuilds), its Rich label, its children, open or not.

    `allow_expand` None: a node with children can open (Textual's `add()`), one without can't (`add_leaf()`).
    """

    id: str
    label: Text | str
    children: tuple[TreeNode, ...] = ()
    expanded: bool = False
    allow_expand: bool | None = None

    @property
    def can_expand(self) -> bool:
        """Whether the node opens and closes."""
        return bool(self.children) if self.allow_expand is None else self.allow_expand


@dataclass
class Tree(Component):
    """A tree (Textual's Tree): its top nodes (the root hidden, as `show_root=False`), the cursor's node id."""

    nodes: tuple[TreeNode, ...] = ()
    cursor: str | None = None

    @property
    def focusable(self) -> bool:
        """A tree takes the focus."""
        return True

    def lines(self) -> list[tuple[TreeNode, TreeNode | None]]:
        """The shown nodes in order, each with its parent (None: a top node)."""
        out: list[tuple[TreeNode, TreeNode | None]] = []

        def visit(nodes: tuple[TreeNode, ...], parent: TreeNode | None) -> None:
            for n in nodes:
                out.append((n, parent))
                if n.expanded and n.can_expand:
                    visit(n.children, n)

        visit(self.nodes, None)
        return out

    def node(self, nid: str) -> TreeNode | None:
        """The node `nid` anywhere in the tree (shown or not), or None."""
        stack = list(self.nodes)
        while stack:
            n = stack.pop()
            if n.id == nid:
                return n
            stack.extend(n.children)
        return None


@dataclass
class TabPane:
    """One tab of a `Tabs`: its id, its label and what it holds."""

    id: str
    label: str
    body: tuple[Component, ...] = ()


@dataclass
class Tabs(Component):
    """Tabbed content (Textual's TabbedContent): the panes and the active one's id; only the active pane is drawn."""

    panes: tuple[TabPane, ...] = ()
    active: str | None = None

    @property
    def children(self) -> tuple[Component, ...]:
        """Every pane's components."""
        return tuple(c for p in self.panes for c in p.body)

    @property
    def shown_children(self) -> tuple[Component, ...]:
        """The active pane's components."""
        return next((p.body for p in self.panes if p.id == self.active_id), ())

    @property
    def active_id(self) -> str | None:
        """The active pane's id (the first when none is named)."""
        return self.active if self.active is not None else (self.panes[0].id if self.panes else None)

    @property
    def focusable(self) -> bool:
        """The tab bar takes the focus."""
        return True


@dataclass
class Switcher(Component):
    """A content switcher (Textual's ContentSwitcher): its children by id, only the `current` one drawn."""

    body: tuple[Component, ...] = ()
    current: str | None = None

    @property
    def children(self) -> tuple[Component, ...]:
        """Every child."""
        return self.body

    @property
    def shown_children(self) -> tuple[Component, ...]:
        """The current child."""
        return tuple(c for c in self.body if c.id == self.current)


@dataclass
class Collapsible(Component):
    """A section (Textual's Collapsible): its title (which takes the focus), collapsed or not, its body."""

    title: str = ""
    collapsed: bool = True
    body: tuple[Component, ...] = ()

    @property
    def children(self) -> tuple[Component, ...]:
        """The body."""
        return self.body

    @property
    def shown_children(self) -> tuple[Component, ...]:
        """The body while open."""
        return () if self.collapsed else self.body

    @property
    def focusable(self) -> bool:
        """Its title takes the focus."""
        return True


@dataclass
class CodeEditor(Component):
    """A code text (Textual's TextArea; the web client's CodeMirror): its text, the text's version, the tab key's use.

    The version goes up whenever the presenter sets a new text, so a host drops an edit made on an older one.
    `soft_wrap`: its lines wrap at its width (Textual's soft-wrapped TextArea: at word boundaries, a cell kept for
    the cursor; `wrap_breaks()`), else a line wider than it scrolls.
    """

    text: str = ""
    version: int = 0
    language: str | None = None
    tab_behavior: str = "indent"
    soft_wrap: bool = False

    @property
    def focusable(self) -> bool:
        """The text takes the focus."""
        return True


@dataclass
class Header(Component):
    """The screen's header: the app's title and the screen's sub-title (None: the app's)."""

    title: str | None = None
    sub_title: str | None = None


@dataclass
class MapLayers(Component):
    """What a map draws of one level: its cells (`text`), its ground layers, its 3D floor, a motion's frames (Map)."""

    text: Text | str = ""
    origin: tuple[int, int] = (0, 0)
    elsewhere: tuple[tuple[str, str, int], ...] = ()
    frames: tuple[tuple[Text, int], ...] = ()
    motion: int = 0
    ground: tuple | None = None  # the ground layers' marks (None: the text holds the marks and the fog)
    round: int = 0  # stacking-marks: the state's round (the marks' age is measured against it)
    fresh_from: int = 0  # stacking-marks: the index in `ground` of the first mark the change shown made
    raised: tuple = ()
    living: tuple = ()
    lying: tuple = ()
    covered: tuple = ()  # web-map-3d: the bodies `lying` leaves out (layers.covered_bodies())
    fog: dict | None = None
    mark_style: dict | None = None
    liquid: dict | None = None  # liquid-surfaces: {"water": cells, "lava": cells} (the level's and one cell round)
    wet: dict | None = None  # wet-surfaces: {"water": cells, "oil": cells, "fg", "shift"} (layers.wet_cells())
    spills: dict | None = None  # spills: {kind: ((col, row, left, turns), ...)} (layers.spill_cells())
    flames: tuple = ()  # standing-flames: the cells whose tile has `flames` (the level's and one cell round)
    cold: tuple = ()  # gore-effects: the cells whose tile is `cold` (the level's and one cell round)
    gore: bool = False  # gore-effects: the client draws the gore effects (settings.gore())
    gore_overkill: bool = False  # overkill-unbound: ... past the overkill's usual caps (settings.gore_overkill())
    gore_most_covered: float = (
        0.35  # web-map-3d: how much of a card a look of soil covers (settings.gore_most_covered())
    )
    gore_spare_face: float = 0.6  # web-map-3d: how much its face is spared (settings.gore_spare_face())
    rips: dict | None = None  # torn-clothes: {fighter id: their rips} (layers.rips_on()), for the 3D view's pictures
    tearing: float = 2.0  # ... how much each tears (settings.tearing())
    shoes_slip: float = 1.0  # ... and how easily shoes come off (settings.shoes_slip())
    paths: tuple = ()
    effects: tuple = ()  # the playing motion's effects (the flames of its fiery areas), sent with its `play`
    figures: tuple = ()  # creature-icons: the fighters drawn as their icon, `(col, row, size, key, icon, colour)`
    figure_frames: tuple = ()  # the figures at each of `frames` (a host paints them with the frame)
    path_frames: tuple = ()  # web-path-lines: the turn's previews at each of `frames` (a host paints them with it)
    ground_frames: tuple = ()  # web-hit-by-hit: how many `ground` entries each of `frames` shows (() : at the end)
    icons: dict | None = None  # {name: ((class, tag, attrs, dots), ...)}: the shapes of the icons `figures` name
    upright: tuple = ()  # the ids of the one-cell humanoids drawn as an icon: a person's height in the 3D view
    baselines: dict | None = None  # {name: its baseline in view box units}: the icons' (glyph-icons)
    portraits: dict | None = None  # fighter-portraits: {name: {width, height, palette, rows}}, the 3D cards' pictures
    portrait_of: dict | None = None  # {fighter id: the name of theirs in `portraits`}, the living's and the dead's
    falls: dict | None = (
        None  # map-3d-ragdoll: {fighter id: (side, force, seed, push, stood, room[, after])}, limp in 3D
    )
    lost: dict | None = None  # dismemberment: {fighter id: (harm, over, parts)}, what came off the bodies in `falls`
    twitches: dict | None = None  # map-3d-ragdoll: {fighter id: (state, share[, share])}, how those in `falls` move
    light: dict | None = (
        None  # web-dynamic-lighting: the map's light for the client's light pass (layers.light_field())
    )
    floor: Text | str | None = None  # web-map-3d: the level drawn bare (map_text(bare=True)), the 3D view's floor
    solids: dict | None = None  # web-map-3d: the level's standing cells (layers.solid_field())
    living_frames: tuple = ()  # map-3d-motion: `living` at each of `frames` (a host paints them with the frame)
    calls: tuple = ()  # the callouts shown: (col, row, text, style) on the cell each is about
    call_frames: tuple = ()  # ... at each of `frames`
    floor_frames: tuple = ()  # map-3d-motion: `floor` at each of `frames` (Text or str each)
    strikes: tuple = ()  # map-3d-motion: each frame's `strike` and `flash` ({} for none), layers.strikes_of()


@dataclass
class Level(MapLayers):
    """One level of a map with levels, a child of its Map: `z` and its `name`, its `size` in cells, what it draws.

    With no `text` the browser is still to be sent it (MapState.whole): it shows when it comes.
    """

    z: int = 0
    name: str = ""
    size: tuple[int, int] = (0, 0)


@dataclass
class Map(MapLayers):
    """A map as its presenter drew it: the Rich `text` of the whole level shown, two characters a cell.

    On a map with levels `levels` holds each (Level, in draw.level_order()) and the map's own drawing fields stay
    empty; a map with one is its own level.

    `origin`: the map cell of the text's first cell (levels lie one under the other in the engine's rows); every other
    cell of a field about the view is a map cell too, the layers' are the text's own. The browser owns the view (the
    window, the zoom, following, the cursor's steps: web/client/src/view.ts), from what the node says (map_view(),
    fights.present.map.view): `map_id` (another one starts the view afresh), `shade` (the cells the cursor may take,
    "all": every one), `home`, `actor` and `name` (whose turn it is, for `c` and the border), `jumps` (`[` / `]`),
    `cursor` (its number and its cell: one with a new number was placed here; None: none is drawn), `cursor_look`
    (its `bg` and its square's side `foot`, a `ghost` label it carries), `look` (MapState.look(): its number, a cell
    and its kind), `view_keys` (the keys the browser answers while the map has the focus, {key: action}) and
    `free_keys` (those it answers without it), `tip` (the hovered cell and its words, a tooltip), `rulers` (drawn when
    the window has room), `offscreen` (the line under the map for the fighters outside the window; `elsewhere` the
    ones on other levels, draw.elsewhere()) and `opens` (the zoom it opens at: "" 100%, "fit" zoomed to fit, "shrink"
    and "grow" only when it doesn't, or does, fit the pane at 100%).
    `frames`: while a motion plays (`motion` counts them), each frame's drawn text
    and its milliseconds; `text` is then the state after the last. `beside`: other components' text at each of
    those frames ((a Static's id, a text per frame), or (a FighterBar's, its cards per frame)), painted with the
    frame (the roster's flash on the map's hit).
    A focused map takes its keys first (`fights.present.behave.map_key()`).

    `ground` (web-ground-layers: a host that draws the marks and the fog as layers of its own, None otherwise): the
    marks on the level and one cell round it, `[col, row, kind, seed, dx, dy, ocol, orow, round, blood, gore]` in the
    text's own cells, the newest last (`round`: the round the mark was made in; `blood`: the bleeder's own colour, "":
    the style's; `gore`: the mark's gore fields, {} without any, gore-effects); `round` (stacking-marks: the state's
    round) and `fresh_from` (the index in `ground` of the first mark the change shown made, its length when none);
    then `raised` (the blocking cells),
    `living` (the living fighters' cells, `[col, row, key, soil, material, colour, label]` with their fighter id as
    the key, their soil, their material ("" plain blood), their side's colour and their label; side-overlay),
    `picking` (the player picks a target: the client shows the side overlay), `lying` (web-lying-labels: the label
    cells of the fighters lying down on the level
    and one cell round it, `[col, row, key, side]`, `side` 1 to the right, -1 to the left), `fog` ({density, color}
    or None), `mark_style` ({opacity, blood, scorch, paths}: `paths` the colour of each kind of path), `liquid`
    (liquid-surfaces: `{"water": cells, "lava": cells}`, the cells whose tile has a `liquid`), `wet` (wet-surfaces:
    `{"water": cells, "oil": cells, "fg": {liquid: colour}, "shift": [dx, dy]}`, the cells whose tile is `wet`, the
    colours their film is inked from and the text's cells' shift from the map's), `spills` (spills: `{kind: ((col,
    row, left, turns), ...)}`, the state's spills on the level and one cell round it, layers.spill_cells()) and `paths`

    (web-path-lines: the turn's previews, `(kind, cells)` with `kind` "move", "then" or "line", each from its start
    cell, a line as its two ends, sent whole; the text then holds none of their marks, only a push's arrow).
    `fights.present.map.layers.ground_layers()` fills them; the text then holds neither the marks nor the fog.
    `effects` (web-fire-areas): while a motion plays, its fiery areas' flames (`{at, kind, origin, cells, aim}`,
    layers.fire_effects()), sent with the motion's `play`. `figures` (creature-icons): the fighters with an icon in
    the level and one cell round it, `(col, row, size, key, icon, colour)` (the footprint's top-left in the text's
    cells, its cells per side, the fighter id, the icon's name, the colour their label would have), the bodies
    first; `figure_frames` the same at each frame of `frames` (and `path_frames` the turn's previews there);
    `icons` the shapes of the icons they name
    (fights.engine.icons.load(): `[class, tag, attrs, dots]`), `baselines` their baselines (icons.baseline()). The
    text then draws those fighters' footprints as blank cells in their label's look (map_text(floor_flag=),
    glyph-icons). `portraits` (fighter-portraits): the portraits of the fighters shown, by name (Portrait.wire()), and
    `portrait_of` whose each is; `falls` (map-3d-ragdoll) how those with parts fell, `(side, force, seed,
    push, stood, room)`, and maybe the fall before it and the `drop` of one between levels, by fighter id
    (layers.falls_of()), and `lost`
    (dismemberment) what came off them, `(harm,
    over, parts)` (layers.lost_of()), and `twitches` how they move as they lie, `(state, share)`
    (layers.twitches_of()); only the 3D view draws them. `rips` (torn-clothes): what tore the clothes of
    the fighters whose portrait has layers, `(kind, hp, seed, part, side, cell)` each, by fighter id
    (layers.rips_on()), with `tearing` and `shoes_slip`, the settings the 3D view tears them by.
    `light` (web-dynamic-lighting): the map's walls, cover, lights, darkness, the rules' lit cells and the light
    model's numbers, for the client's light pass (layers.light_field(); the text then holds no light).
    `guides` (icon-preview): the client draws the cell grid and each figure's baseline over the map; `zoom` with
    `fixed_zoom`: the client keeps that zoom whatever the zoom keys do (a still, the icon preview's zoom strip).
    `calls`: the callouts shown (layers.calls_of()), which the client places. `floor` (web-map-3d: the level drawn with
    no fighters and every standing cell as the floor under it, map_text(bare=True)) and `solids` (`{at, shapes,
    cells, open, up}`, layers.solid_field()) are what the client's 3D view draws besides, whichever view shows (the
    fight's map only).
    Map-3d-motion, while a motion plays: `living_frames` (the `living` entries at each of `frames`), `floor_frames`
    (the `floor` at each, drawn with the frame's flashes, glyphs and callouts; only with `floor`) and `strikes` (each
    frame's `strike` and `flash` for the 3D view's cards, layers.strikes_of()); a host paints them with the frame.
    """

    map_id: str = ""
    shade: Iterable[tuple[int, int]] | str = ()
    home: tuple[int, int] | None = None
    actor: tuple[int, int] | None = None
    name: str = ""
    jumps: tuple[tuple[int, int], ...] = ()
    cursor: tuple[int, int, int] | None = None
    cursor_look: dict | None = None
    look: tuple[int, int, int, str] | None = None
    view_keys: dict | None = None
    free_keys: dict | None = None
    tip: tuple[int, int, str] | None = None
    rulers: bool = False
    offscreen: bool = False
    opens: str = ""
    beside: tuple[tuple[str, tuple[Text | tuple[FighterCard, ...], ...]], ...] = ()
    zoom: float = 1.0  # with `fixed_zoom`: how many times bigger the client draws each character
    can_focus: bool = True
    bindings: tuple = ()  # keys.Binding rows tried before MAP_BINDINGS while it has the focus (a MapView subclass's)
    picking: bool = False  # side-overlay: the player picks a target, so the client shows every fighter's side
    guides: bool = False  # icon-preview: the cell grid and each figure's baseline drawn over it (sent only when on)
    fixed_zoom: bool = False  # icon-preview: `zoom` is the presenter's, not the zoom keys' (sent only when on)
    levels: tuple[Level, ...] = ()  # each level of a map with more than one

    @property
    def children(self) -> tuple[Component, ...]:
        """Its levels, on a map with more than one."""
        return self.levels

    @property
    def focusable(self) -> bool:
        """A map takes the focus (unless `can_focus` is off)."""
        return self.can_focus


@dataclass(frozen=True)
class FighterCard:
    """One fighter of a `FighterBar`: who they are, how they stand, what their tooltip says.

    `label` and `color`: their map label in their side's colour; `mark`: "actor", "target" or ""; `state`: "dead",
    "down" or ""; `icons`: (icon, count) per thing that affects them, a count over 1 written beside it; `details`:
    (icon or "", words) per line of the tooltip; `background`: the card's colour ("": none). `face` (fighter-faces):
    the name of their face in the bar's `faces` ("": none), `wounds` what it shows, {look: its share of the max HP}
    (None: clean), `blood` their blood's material and colour when not plain (layers.stain_look()), `look` how it looks
    (portraits.LOOKS, "": calm) and `flinch` the look it takes for a moment, with the turn that hurt them ("wince:12").
    """

    id: str
    label: str
    name: str
    color: str
    hp: int
    max_hp: int
    hp_color: str
    stamina: int
    max_stamina: int
    mark: str = ""
    state: str = ""
    auto: bool = False
    icons: tuple[tuple[str, int], ...] = ()
    details: tuple[tuple[str, str], ...] = ()
    background: str = ""
    face: str = ""
    wounds: dict[str, float] | None = None
    blood: str = ""
    look: str = ""
    flinch: str = ""


@dataclass
class FighterBar(Component):
    """The fighters side by side, a card each; a click on a card is a Selected with the fighter's id.

    The host keeps the acting fighter's card in view and shows a card's details while the mouse is over it. `faces`:
    the faces the cards name, once each (Portrait.face_wire()).
    """

    cards: tuple[FighterCard, ...] = ()
    faces: dict[str, dict] | None = None


@dataclass
class Footer(Component):
    """The footer: the bindings shown (the host reads them from the presenter and the program)."""


def reports_size(c: Component) -> bool:
    """Whether a host gives the presenter `Sized` for `c` (it asks)."""
    return c.report_size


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
    for child in root.shown_children:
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
