"""The layout engine: a view's components placed in cells, as Textual's layout places their widgets.

`lay_out(view, cols, rows)` gives every component of a view its rectangle on a screen of `cols` x `rows` cells
(`Layout.rects`, by id; the header and footer as `"header"` / `"footer"` when they have none), with each node's
content rectangle (inside its border and padding), its scrollbar and its virtual height (what a scroll pane or a
list holds). It is a port of Textual 8.2's arithmetic for the kit's style subset (`kit.STYLE_KEYS`): the vertical
and horizontal layouts (`textual.layouts`), the box model (`Widget._get_box_model`), `fr` shares
(`textual._resolve`), docks and alignment (`textual._arrange`), and the compositor's placement of a container's
children inside its border, padding and scrollbar. Fractions are kept as Textual keeps them and floored where it
floors them, so the rectangles are the regions Textual gives the widgets (`tests/test_layout_engine.py` holds them
equal on every start-menu screen at three sizes).

A component becomes the node its Textual widget would be (`fights.ui.presenter_host`): a pane holding one list is
that list with the pane's border, any other pane a `Vertical` (a `VerticalScroll` when it scrolls). Each node's
style is the widget's default CSS, then the host's (`HOST_CSS`: the panes' round border, one-cell scrollbars), then
the component's own `style`.
"""

from __future__ import annotations

import functools

import itertools
import threading
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import TYPE_CHECKING, NamedTuple

from rich.console import Console
from rich.text import Text

from fights.present import kit as K

if TYPE_CHECKING:
    from collections.abc import Iterator

# the host's stylesheet, shared by the Textual adapter's apps (StartApp's CSS is made from it) and the engine
PANE_STYLE = {"border": "round $secondary", "padding": "0 1"}
PANE_FOCUS_BORDER = "round $warning"
SCROLLBAR_SIZE = 1  # `* { scrollbar-size-vertical: 1; }`
ONE_LINE_KINDS = frozenset({"header", "footer", "input", "checkbox", "selarrow", "ctitle"})  # a line at any width
WRAP_CONSOLE = Console(width=10_000, color_system=None, legacy_windows=False)

# the default CSS of the widgets the kit's components become (Textual 8.2), only what the layout and drawing read
DEFAULTS: dict[str, dict[str, str]] = {
    "screen": {"layout": "vertical", "overflow-y": "auto", "background": "$background"},
    "modal": {"layout": "vertical", "overflow-y": "auto", "background": "$background 60%"},
    "header": {"dock": "top", "width": "100%", "height": "1", "background": "$panel", "color": "$foreground"},
    "footer": {
        "dock": "bottom",
        "height": "1",
        "layout": "horizontal",
        "background": "$footer-background",
        "color": "$footer-foreground",
    },
    "vertical": {"width": "1fr", "height": "1fr", "layout": "vertical", "overflow": "hidden hidden"},
    "horizontal": {"width": "1fr", "height": "1fr", "layout": "horizontal", "overflow": "hidden hidden"},
    "scroll": {"width": "1fr", "height": "1fr", "layout": "vertical", "overflow-x": "hidden", "overflow-y": "auto"},
    "static": {"height": "auto"},
    "button": {
        "width": "auto",
        "min-width": "16",
        "height": "auto",
        "text-align": "center",
        "border-top": "tall $surface-lighten-1",
        "border-bottom": "tall $surface-darken-1",
    },
    "options": {
        "height": "auto",
        "max-height": "100%",
        "overflow-x": "hidden",
        "overflow-y": "auto",
        "border": "tall $border-blurred",
        "padding": "0 1",
        "background": "$surface",
        "color": "$foreground",
    },
    "input": {
        "width": "100%",
        "height": "3",
        "padding": "0 2",
        "border": "tall $border-blurred",
        "background": "$surface",
        "color": "$foreground",
    },
}
DEFAULTS["selection"] = DEFAULTS["options"] | {"text-wrap": "nowrap"}
COMPACT = {"border-top": "none", "border-bottom": "none"}  # a compact button's edges
COMPACT_FIELD = {"border": "none", "height": "1", "padding": "0"}  # Input.-textual-compact
COMPACT_TICK = {"border": "none", "padding": "0"}  # ToggleButton.-textual-compact
COMPACT_CURRENT = {"border": "none", "padding": "0 1 0 0"}  # Select.-textual-compact > SelectCurrent
COMPACT_CLASS = "-textual-compact"  # a compact choice's overlay carries it (OptionList.-textual-compact)
COMPACT_OVERLAY = {"border": "none", "padding": "0"}  # its options aren't padded either
DEFAULTS["map"] = {}
DEFAULTS["log"] = {"overflow-y": "scroll", "background": "$surface", "color": "$foreground"}  # RichLog's
DEFAULTS["grid"] = {"width": "1fr", "height": "1fr", "layout": "grid"}
# the editor's widgets (`web-editor-records`), each as the widgets Textual composes it of
DEFAULTS["tree"] = {"background": "$surface", "color": "$foreground", "overflow-y": "auto"}  # Tree (a ScrollView)
DEFAULTS["tabbed"] = {"height": "auto", "layout": "vertical"}  # TabbedContent
DEFAULTS["tabbar"] = {"dock": "top", "width": "100%", "height": "2"}  # its ContentTabs (Tabs, and each Tab)
DEFAULTS["switcher"] = {"height": "auto", "layout": "vertical"}  # ContentSwitcher (a TabbedContent's too)
DEFAULTS["tabpane"] = {"height": "auto", "layout": "vertical"}  # TabPane
DEFAULTS["collapsible"] = {
    "width": "1fr",
    "height": "auto",
    "layout": "vertical",
    "background": "$surface",
    "border-top": "hkey $background",
    "padding": "0 0 1 1",
}
DEFAULTS["ctitle"] = {"width": "auto", "height": "auto", "padding": "0 1"}  # CollapsibleTitle
DEFAULTS["contents"] = {"width": "100%", "height": "auto", "layout": "vertical", "padding": "1 0 0 3"}
DEFAULTS["select"] = {"height": "auto", "layout": "vertical", "color": "$foreground"}
DEFAULTS["selcur"] = {  # SelectCurrent (a Horizontal)
    "border": "tall $border-blurred",
    "color": "$foreground",
    "background": "$surface",
    "width": "1fr",
    "height": "auto",
    "layout": "horizontal",
    "padding": "0 2",
}
DEFAULTS["sellabel"] = {"width": "1fr", "height": "auto", "color": "$foreground 50%"}  # SelectCurrent Static#label
DEFAULTS["selarrow"] = {  # SelectCurrent .arrow
    "box-sizing": "content-box",
    "width": "1",
    "height": "1",
    "padding": "0 0 0 1",
    "color": "$foreground 50%",
}
DEFAULTS["overlay"] = DEFAULTS["options"] | {"border": "tall $border-blurred", "max-height": "12"}  # SelectOverlay
DEFAULTS["checkbox"] = {  # ToggleButton (the editor's Tick)
    "width": "auto",
    "height": "auto",
    "border": "tall $border-blurred",
    "padding": "0 1",
    "background": "$surface",
    "text-wrap": "nowrap",
    "text-overflow": "ellipsis",
}
DEFAULTS["code"] = {  # TextArea
    "width": "1fr",
    "height": "1fr",
    "border": "tall $border-blurred",
    "padding": "0 1",
    "color": "$foreground",
    "background": "$surface",
}
DEFAULTS["native"] = {"height": "auto"}  # what a host without Textual shows for a native slot: its text
CONTAINERS = frozenset(
    {
        "screen",
        "modal",
        "vertical",
        "horizontal",
        "scroll",
        "grid",
        "tabbed",
        "switcher",
        "tabpane",
        "collapsible",
        "contents",
        "select",
        "selcur",
    }
)
FOCUS_KINDS = frozenset({"button", "options", "selection", "input", "scroll", "log"})
TREE_GUIDE = 4  # Tree.guide_depth: the cells of each level's guide
TREE_ICON = 2  # "▶ " / "▼ " before an expandable node's label
SELECT_OVERLAY_TOP = 3  # an open choice's overlay starts under its SelectCurrent (a tall border's three rows)
EDGES = ("top", "right", "bottom", "left")
NO_SPACING = (0, 0, 0, 0)
FRACTION_ONE = Fraction(1)
SCALAR = re.compile(r"^(-?\d+(?:\.\d+)?)(fr|%|w|h|vw|vh)?$")


class Rect(NamedTuple):
    """A rectangle in cells: its left column, top row, width and height."""

    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        """The column after its last."""
        return self.x + self.width

    @property
    def bottom(self) -> int:
        """The row after its last."""
        return self.y + self.height

    def contains(self, x: int, y: int) -> bool:
        """Whether cell (x, y) is inside."""
        return self.x <= x < self.right and self.y <= y < self.bottom

    def shrink(self, spacing: tuple[int, int, int, int]) -> Rect:
        """The rectangle less `spacing` (top, right, bottom, left), never negative."""
        top, right, bottom, left = spacing
        return Rect(self.x + left, self.y + top, max(0, self.width - left - right), max(0, self.height - top - bottom))

    def translate(self, dx: int, dy: int) -> Rect:
        """The rectangle moved by (dx, dy)."""
        return Rect(self.x + dx, self.y + dy, self.width, self.height)

    def intersection(self, other: Rect) -> Rect:
        """The part of both (an empty rectangle when they don't meet)."""
        x0, y0 = max(self.x, other.x), max(self.y, other.y)
        x1, y1 = min(self.right, other.right), min(self.bottom, other.bottom)
        return Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))


class Scalar(NamedTuple):
    """A CSS size: a value and its unit ("cells", "fr", "w" a share of the width, "h" of the height, "auto")."""

    value: float
    unit: str

    @property
    def is_fraction(self) -> bool:
        """An `fr` size."""
        return self.unit == "fr"

    @property
    def is_auto(self) -> bool:
        """`auto`."""
        return self.unit == "auto"

    @property
    def is_relative(self) -> bool:
        """Textual's relative size: `fr` only (a `%` parses to a width or height unit, which it doesn't count)."""
        return self.unit == "fr"

    def resolve(self, size: tuple[int, int], fraction_unit: Fraction | None = None) -> Fraction:
        """The size in cells in a container of `size` (`fraction_unit`: what 1fr is)."""
        if self.unit == "cells":
            return Fraction(self.value)
        if self.unit == "fr":
            return Fraction(self.value) * (fraction_unit or FRACTION_ONE)
        if self.unit == "w":
            return Fraction(self.value * size[0] / 100)
        if self.unit == "h":
            return Fraction(self.value * size[1] / 100)
        msg = f"can't resolve {self}"
        raise ValueError(msg)


@functools.cache
def parse_scalar(text: str, percent: str) -> Scalar:
    """A size's text as a Scalar (`percent`: "w" or "h", what a `%` is a share of)."""
    text = text.strip()
    if text == "auto":
        return Scalar(0, "auto")
    m = SCALAR.match(text)
    if m is None:
        msg = f"not a size: {text!r}"
        raise ValueError(msg)
    unit = {None: "cells", "%": percent, "vw": "w", "vh": "h"}.get(m.group(2), m.group(2))
    return Scalar(float(m.group(1)), unit)


@functools.cache
def spacing(text: str) -> tuple[int, int, int, int]:
    """A margin's or padding's text (one, two or four numbers) as (top, right, bottom, left)."""
    nums = [int(v) for v in text.split()]
    if len(nums) == 1:
        return (nums[0],) * 4  # type: ignore[return-value]
    if len(nums) == 2:  # noqa: PLR2004  CSS's two-value form
        return (nums[0], nums[1], nums[0], nums[1])
    return tuple(nums)  # type: ignore[return-value]


class Styles:
    """A node's style: its CSS properties (the defaults, the host's, the component's), read as Textual reads them."""

    def __init__(self, rules: dict[str, str]) -> None:
        """The style of `rules` (later keys override earlier ones, as the cascade does)."""
        self.rules = dict(rules)
        self.borders = self._borders()

    def get(self, key: str, default: str | None = None) -> str | None:
        """A property's text, or `default`."""
        return self.rules.get(key, default)

    def _borders(self) -> dict[str, tuple[str, str] | None]:
        """Each edge's border (its type and colour text), None for no border."""
        out: dict[str, tuple[str, str] | None] = dict.fromkeys(EDGES)
        for key, value in self.rules.items():
            if key == "border" or (key.startswith("border-") and key.removeprefix("border-") in EDGES):
                kind, _, colour = value.strip().partition(" ")
                edge = None if kind in {"none", "hidden", ""} else (kind, colour.strip())
                for e in EDGES if key == "border" else (key.removeprefix("border-"),):
                    out[e] = edge
        return out

    def size(self, key: str) -> Scalar | None:
        """`width`, `height`, `min-width`, ...: the Scalar, or None when not set."""
        text = self.rules.get(key)
        return None if text is None else parse_scalar(text, "h" if "height" in key else "w")

    @property
    def width(self) -> Scalar | None:
        """The width (None: fill the container)."""
        return self.size("width")

    @property
    def height(self) -> Scalar | None:
        """The height (None: fill the container)."""
        return self.size("height")

    @property
    def margin(self) -> tuple[int, int, int, int]:
        """The margin."""
        return spacing(self.rules.get("margin", "0"))

    @property
    def padding(self) -> tuple[int, int, int, int]:
        """The padding."""
        return spacing(self.rules.get("padding", "0"))

    @functools.cached_property
    def border_spacing(self) -> tuple[int, int, int, int]:
        """The cells the border takes on each edge."""
        return tuple(1 if self.borders[e] else 0 for e in EDGES)  # type: ignore[return-value]

    @functools.cached_property
    def gutter(self) -> tuple[int, int, int, int]:
        """Padding plus border."""
        return tuple(p + b for p, b in zip(self.padding, self.border_spacing, strict=True))  # type: ignore[return-value]

    @property
    def dock(self) -> str:
        """The edge it is docked to, or "none"."""
        return self.rules.get("dock", "none")

    @property
    def display(self) -> bool:
        """Whether it is shown."""
        return self.rules.get("display", "block") != "none"

    @property
    def layout(self) -> str:
        """Its children's layout."""
        return self.rules.get("layout", "vertical")

    @property
    def align(self) -> tuple[str, str]:
        """How its children are aligned: (horizontal, vertical)."""
        h, _, v = self.rules.get("align", "left top").partition(" ")
        return h, v or "top"

    @property
    def overflow_y(self) -> str:
        """`auto`, `hidden` or `scroll` for the vertical axis."""
        if "overflow-y" in self.rules:
            return self.rules["overflow-y"]
        parts = self.rules.get("overflow", "hidden hidden").split()
        return parts[-1]

    @property
    def scrollbar_size(self) -> int:
        """The vertical scrollbar's width."""
        return int(self.rules.get("scrollbar-size-vertical", "2"))

    @property
    def wraps(self) -> bool:
        """Whether its text wraps (`text-wrap`)."""
        return self.rules.get("text-wrap", "wrap") != "nowrap"


def plain_lines(text: Text | str) -> list[str]:
    """A text's lines (a str read as markup, as a Static reads it)."""
    return as_text(text).plain.split("\n")


def as_text(text: Text | str) -> Text:
    """Rich Text of a Static's text: Text as it is, a str read as markup (plain when it isn't valid markup)."""
    if isinstance(text, Text):
        return text
    try:
        return Text.from_markup(text)
    except Exception:  # noqa: BLE001  a string that isn't markup is shown as it is
        return Text(text)


WRAP_CACHE: dict[tuple, list[Text]] = {}
WRAP_CACHE_SIZE = 4096  # wrapped texts kept (a view is built again after every event; its texts mostly aren't new)


def wrap(text: Text, width: int, *, wraps: bool = True) -> list[Text]:
    """`text`'s lines at `width` cells: wrapped at word boundaries (long words folded), or cut when not `wraps`.

    The lines are shared between calls with the same text (callers only read them).
    """
    key = (text.plain, tuple(text.spans), str(text.style), width, wraps)
    if (hit := WRAP_CACHE.get(key)) is not None:
        return hit
    if len(WRAP_CACHE) >= WRAP_CACHE_SIZE:
        WRAP_CACHE.clear()
    WRAP_CACHE[key] = out = _wrap(text, width, wraps=wraps)
    return out


def _wrap(text: Text, width: int, *, wraps: bool) -> list[Text]:
    """wrap() without the cache."""
    out: list[Text] = []
    for line in text.split("\n", allow_blank=True):
        if not wraps or width <= 0:
            out.append(line)
            continue
        wrapped = line.wrap(WRAP_CONSOLE, width, overflow="fold", no_wrap=False)
        for folded in wrapped[:-1]:  # Textual's Content.wrap() strips a folded line's end (a styled space too)
            folded.rstrip()
        out.extend(wrapped or [Text("")])
    return out


def text_width(text: Text | str) -> int:
    """The widest line's cells."""
    return max((Text(line).cell_len for line in plain_lines(text)), default=0)


@dataclass(eq=False)
class Node:
    """A component as the widget Textual would mount for it: its kind, its style, what it holds."""

    kind: str
    comp: K.Component | None
    styles: Styles
    children: list[Node] = field(default_factory=list)
    name: str | None = None  # the id it is found by (the component's, or "header" / "footer")
    pane: K.Pane | None = None  # the pane it draws as (a list pane's list, a pane's container)
    part: str = ""  # a widget Textual composes the component of (its `comp`'s): "tabbar", "ctitle", "sellabel", ...

    @property
    def is_container(self) -> bool:
        """Whether it lays out children."""
        return self.kind in CONTAINERS

    @property
    def shown(self) -> bool:
        """Whether it is displayed."""
        return self.styles.display

    @property
    def shown_children(self) -> list[Node]:
        """Its displayed children."""
        return [c for c in self.children if c.shown]

    def walk(self) -> Iterator[Node]:
        """Itself and every node under it."""
        yield self
        for c in self.children:
            yield from c.walk()

    # ------------------------------------------------------------------ content sizes

    def content_width(self, container: tuple[int, int]) -> int:  # noqa: PLR0911  one answer per widget kind
        """Its optimal content width in a container of `container` (Widget.get_content_width)."""
        if self.is_container:
            if not self.shown_children:
                return 0
            return arrange(self, (0, 0), optimal=True).total.right
        comp = self.comp
        if isinstance(comp, K.Static):
            return text_width(comp.text)
        if isinstance(comp, K.Button):
            return max((Text(ln).cell_len for ln in comp.label.splitlines()), default=0) + 2
        if isinstance(comp, K.OptionList):
            if not comp.options:
                return 0
            return max(text_width(o.label) for o in comp.options) + 2 + self.left_gutter
        if isinstance(comp, K.Map):  # a MapView is a Static showing its text after the padding
            return comp.offset[0] + text_width(comp.text)
        if (width := self.editor_content_width()) is not None:
            return width
        return container[0]

    def editor_content_width(self) -> int | None:  # noqa: PLR0911  one answer per part
        """The optimal content width of an editor widget's part, or None (not one, or it fills its container)."""
        comp = self.comp
        if self.kind == "ctitle" and isinstance(comp, K.Collapsible):
            return Text(f"▶ {comp.title}").cell_len
        if self.kind == "checkbox" and isinstance(comp, K.Checkbox):
            return 3 + (2 + Text(comp.label).cell_len if comp.label else 0)
        if self.kind == "sellabel" and isinstance(comp, K.Select):
            return Text(comp.label).cell_len
        if self.kind == "selarrow":
            return 1
        if self.kind == "tree" and isinstance(comp, K.Tree):
            return max((tree_line_width(n, depth) for n, depth in tree_depths(comp)), default=0)
        if self.kind == "native" and isinstance(comp, K.Native):
            return text_width(comp.text)
        return None

    @property
    def left_gutter(self) -> int:
        """A selection list's box and its space before each option (OptionList._get_left_gutter_width())."""
        return 4 if self.kind == "selection" else 0

    def content_height(self, container: tuple[int, int], width: int) -> int:
        """Its content height for `width` (Widget.get_content_height)."""
        if not width:  # squeezed to nothing: a one-line widget still takes its line (a tick in a grid's cell)
            return 1 if self.kind in ONE_LINE_KINDS else 0
        if self.is_container and _KEYS is not None and self.kind not in {"screen", "modal"}:
            key = (self.kind, self.part, container, width, _comp_key(self.comp), _comp_key(self.pane))
            if (got := _HEIGHTS.get(key)) is None:
                if len(_HEIGHTS) > HEIGHTS_KEPT:
                    _HEIGHTS.clear()
                got = _HEIGHTS[key] = self.measured_content_height(container, width)
            return got
        return self.measured_content_height(container, width)

    def measured_content_height(self, container: tuple[int, int], width: int) -> int:  # noqa: PLR0911, PLR0912  one per kind
        """content_height() measured (not looked up)."""
        if self.is_container:
            kids = self.shown_children
            if not kids:
                return 0
            if self.styles.dock == "none" and all(_dynamic_height(c) for c in kids):
                placements = arrange(self, (width, container[1]))
            else:
                placements = arrange(self, (width, 0))
            return placements.total.height
        comp = self.comp
        if isinstance(comp, K.Static):
            return len(wrap(as_text(comp.text), width, wraps=self.styles.wraps))
        if isinstance(comp, K.Map):
            return comp.offset[1] + len(as_text(comp.text).plain.split("\n"))
        if isinstance(comp, K.Button):
            return len(comp.label.splitlines()) or 1
        if isinstance(comp, K.OptionList):
            return sum(len(self.option_lines(o, width)) for o in comp.options)  # as the drawing wraps them
        if self.kind in ONE_LINE_KINDS:
            return 1
        if self.kind == "sellabel" and isinstance(comp, K.Select):
            return len(wrap(Text(comp.label), width))
        if self.kind == "tree" and isinstance(comp, K.Tree):
            return len(comp.lines())
        if self.kind == "native" and isinstance(comp, K.Native):
            return len(wrap(as_text(comp.text), width))
        if self.kind == "code" and isinstance(comp, K.CodeEditor):
            return comp.text.count("\n") + 1
        return 0

    def option_lines(self, option: K.Option, width: int) -> list[Text]:
        """An option's label as lines at `width` cells (its box's room taken off for a selection list)."""
        width -= self.left_gutter + 2 * overlay_pad(self)  # SelectOverlay: each option padded 0 1 (compact: 0)
        return wrap(as_text(option.label), width, wraps=self.styles.wraps)

    @property
    def has_relative_children_width(self) -> bool:
        """Whether a shown child is sized by a share of this one (Widget._has_relative_children_width)."""
        if not self.is_container:
            return False
        for c in self.shown_children:
            w = c.styles.width
            if w is None:
                continue
            if w.is_relative or (w.is_auto and c.has_relative_children_width):
                return True
        return False

    @property
    def has_relative_children_height(self) -> bool:
        """Whether a shown child is sized by a share of this one's height."""
        if not self.is_container:
            return False
        for c in self.shown_children:
            h = c.styles.height
            if h is None:
                continue
            if h.is_relative or (h.is_auto and c.has_relative_children_height):
                return True
        return False

    # ------------------------------------------------------------------ the box model

    def extrema(
        self, container: tuple[int, int], width_fraction: Fraction, height_fraction: Fraction
    ) -> tuple[Fraction | None, Fraction | None, Fraction | None, Fraction | None]:
        """Its min and max width and height, less its gutter (Widget._resolve_extrema)."""
        st = self.styles
        m = st.margin
        size = (container[0] - m[1] - m[3], container[1] - m[0] - m[2])
        g = st.gutter
        gw, gh = g[1] + g[3], g[0] + g[2]
        out: list[Fraction | None] = []
        for key, frac, gut in (
            ("min-width", width_fraction, gw),
            ("max-width", width_fraction, gw),
            ("min-height", height_fraction, gh),
            ("max-height", height_fraction, gh),
        ):
            s = st.size(key)
            out.append(None if s is None else s.resolve(size, frac) - gut)
        return out[0], out[1], out[2], out[3]

    def box_model(
        self,
        container: tuple[int, int],
        width_fraction: Fraction,
        height_fraction: Fraction,
        *,
        greedy: bool = True,
        parent: Node | None = None,
        constrain_width: bool = False,
    ) -> tuple[Fraction, Fraction, tuple[int, int, int, int]]:
        """measured_box_model(), once per question while a layout is made (a container asks it again and again)."""
        if _MEMO is None:
            return self.measured_box_model(container, width_fraction, height_fraction, greedy=greedy, parent=parent,
                                           constrain_width=constrain_width)  # fmt: skip
        key = (id(self), container, width_fraction, height_fraction, greedy, id(parent), constrain_width)
        if (got := _MEMO.get(key)) is None:
            got = _MEMO[key] = self.measured_box_model(container, width_fraction, height_fraction, greedy=greedy,
                                                       parent=parent, constrain_width=constrain_width)  # fmt: skip
        return got

    def measured_box_model(  # noqa: PLR0912  Widget._get_box_model, case for case
        self,
        container: tuple[int, int],
        width_fraction: Fraction,
        height_fraction: Fraction,
        *,
        greedy: bool = True,
        parent: Node | None = None,
        constrain_width: bool = False,
    ) -> tuple[Fraction, Fraction, tuple[int, int, int, int]]:
        """(width, height, margin): its size with border and padding (Widget._get_box_model).

        `constrain_width`: the width kept within the container's (a grid's cell).
        """
        st = self.styles
        g = st.gutter
        gw, gh = g[1] + g[3], g[0] + g[2]
        margin = st.margin
        mw, mh = margin[1] + margin[3], margin[0] + margin[2]
        content_box = st.get("box-sizing") == "content-box"  # a size without its border and padding
        width_s = st.width
        if not greedy and width_s is not None and width_s.is_fraction:
            width_s = Scalar(0, "auto")
        content_container = (container[0] - gw, container[1] - gh)
        min_w, max_w, min_h, max_h = self.extrema(container, width_fraction, height_fraction)
        if width_s is None:
            content_w = Fraction(content_container[0] - mw)
        elif width_s.is_auto:
            content_w = Fraction(self.content_width((content_container[0] - mw, content_container[1] - mh)))
            if content_w < content_container[0] and self.has_relative_children_width:
                content_w = Fraction(content_container[0])
        else:
            content_w = width_s.resolve((container[0] - mw, container[1] - mh), width_fraction) - (
                0 if content_box else gw
            )
        if min_w is not None:
            content_w = max(content_w, min_w, Fraction(0))
        if max_w is not None and not (
            container[0] == 0 and st.size("max-width").unit != "cells" and parent is not None and _auto_w(parent)
        ):
            content_w = min(content_w, max_w)
        content_w = max(Fraction(0), content_w)
        if constrain_width:
            content_w = min(Fraction(container[0] - gw), content_w)
        height_s = st.height
        if height_s is None:
            content_h = Fraction(content_container[1] - mh)
        elif height_s.is_auto:
            content_h = Fraction(
                self.content_height((content_container[0] - mw, content_container[1] - mh), int(content_w))
            )
            if content_h < content_container[1] and self.has_relative_children_height:
                content_h = Fraction(content_container[1])
        else:
            content_h = height_s.resolve((container[0] - mw, container[1] - mh), height_fraction) - (
                0 if content_box else gh
            )
        if min_h is not None:
            content_h = max(content_h, min_h, Fraction(0))
        if max_h is not None and not (
            container[1] == 0 and st.size("max-height").unit != "cells" and parent is not None and _auto_h(parent)
        ):
            content_h = min(content_h, max_h)
        content_h = max(Fraction(0), content_h)
        return content_w + gw, content_h + gh, margin


def _auto_w(node: Node) -> bool:
    w = node.styles.width
    return w is not None and w.is_auto


def _auto_h(node: Node) -> bool:
    h = node.styles.height
    return h is not None and h.is_auto


def _dynamic_height(node: Node) -> bool:
    h = node.styles.height
    return h is not None and h.unit in {"auto", "fr"}  # a `%` isn't (Styles.is_dynamic_height)


class Placement(NamedTuple):
    """A child's place in its container's content area."""

    region: Rect
    node: Node
    margin: tuple[int, int, int, int] = NO_SPACING

    @property
    def outer(self) -> Rect:
        """Its region with its margin (what WidgetPlacement.get_bounds() unites)."""
        t, r, b, left = self.margin
        return Rect(self.region.x - left, self.region.y - t, self.region.width + left + r, self.region.height + t + b)


def bounds(placements: list[Placement], grow: tuple[int, int] = (0, 0)) -> Rect:
    """The rectangle around every placement with its margin (`grow`: more on the right and bottom), empty for none."""
    if not placements:
        return Rect(0, 0, 0, 0)
    outer = [p.outer for p in placements]
    x0 = min(o.x for o in outer)
    y0 = min(o.y for o in outer)
    x1 = max(o.right for o in outer)
    y1 = max(o.bottom for o in outer)
    return Rect(x0, y0, x1 - x0 + grow[0], y1 - y0 + grow[1])


def fraction_unit(nodes: list[Node], size: tuple[int, int], remaining: Fraction, dimension: str) -> Fraction:
    """What 1fr is for `nodes` sharing `remaining` cells (textual._resolve.resolve_fraction_unit)."""
    if not remaining or not nodes:
        return Fraction(1)
    initial = remaining
    keys = ("width", "min-width", "max-width") if dimension == "width" else ("height", "min-height", "max-height")
    resolve = [(n.styles.size(keys[0]), n.styles.size(keys[1]), n.styles.size(keys[2])) for n in nodes]
    mins = [None if s is None else s.resolve(size) for _, s, _ in resolve]
    maxs = [None if s is None else s.resolve(size) for _, _, s in resolve]
    resolved: list[Fraction | None] = [None] * len(resolve)
    remaining_fraction = Fraction(sum(s.value for s, _, _ in resolve))  # type: ignore[union-attr]
    while remaining_fraction > 0:
        changed = False
        unit = Fraction(remaining, remaining_fraction)
        for i, (scalar, _, _) in enumerate(resolve):
            if resolved[i] is None:
                value = scalar.resolve(size, unit)  # type: ignore[union-attr]
                if mins[i] is not None and value < mins[i]:
                    remaining -= mins[i]  # type: ignore[operator]
                    remaining_fraction -= Fraction(scalar.value)  # type: ignore[union-attr]
                    resolved[i] = mins[i]
                    changed = True
                elif maxs[i] is not None and value > maxs[i]:
                    remaining -= maxs[i]  # type: ignore[operator]
                    remaining_fraction -= Fraction(scalar.value)  # type: ignore[union-attr]
                    resolved[i] = maxs[i]
                    changed = True
        if not changed:
            break
    return Fraction(remaining, remaining_fraction) if remaining_fraction > 0 else initial


def box_models(
    nodes: list[Node], size: tuple[int, int], margin: tuple[int, int], dimension: str, *, greedy: bool, parent: Node
) -> list[tuple[Fraction, Fraction, tuple[int, int, int, int]]]:
    """Each node's box model in a container of `size` (textual._resolve.resolve_box_models)."""
    fw, fh = Fraction(size[0]), Fraction(size[1])
    key = "width" if dimension == "width" else "height"
    models: list[tuple[Fraction, Fraction, tuple[int, int, int, int]] | None] = []
    for n in nodes:
        dim = n.styles.size(key)
        m = n.styles.margin
        mw, mh = m[1] + m[3], m[0] + m[2]
        if dim is not None and dim.is_fraction:
            models.append(None)
        else:
            models.append(
                n.box_model(size, max(Fraction(0), fw - mw), max(Fraction(0), fh - mh), greedy=greedy, parent=parent)
            )
    if None not in models:
        return models  # type: ignore[return-value]
    index = 0 if dimension == "width" else 1
    total = int(sum(bm[index] for bm in models if bm is not None))
    remaining = int(max(0, size[index] - total - margin[index]))
    fr_nodes = [n for n in nodes if (s := n.styles.size(key)) is not None and s.is_fraction]
    unit = fraction_unit(fr_nodes, size, Fraction(remaining), dimension)
    if dimension == "width":
        wf, hf = unit, Fraction(size[1] - margin[1])
    else:
        wf, hf = Fraction(size[0] - margin[0]), unit
    return [bm or n.box_model(size, wf, hf, greedy=greedy, parent=parent) for n, bm in zip(nodes, models, strict=True)]


def arrange_vertical(parent: Node, kids: list[Node], size: tuple[int, int], *, greedy: bool) -> list[Placement]:
    """textual.layouts.vertical.VerticalLayout.arrange."""
    margins = [k.styles.margin for k in kids]
    if margins:
        resolve_margin = (
            max(m[1] + m[3] for m in margins),
            sum(max(a[2], b[0]) for a, b in itertools.pairwise(margins)) + margins[0][0] + margins[-1][2],
        )
    else:
        resolve_margin = (0, 0)
    models = box_models(kids, size, resolve_margin, "height", greedy=greedy, parent=parent)
    gaps = [max(a[2][2], b[2][0]) for a, b in itertools.pairwise(models)]
    if models:
        gaps.append(models[-1][2][2])
    y = Fraction(models[0][2][0]) if models else Fraction(0)
    out = []
    for node, (w, h, m), gap in zip(kids, models, gaps, strict=True):
        next_y = y + h
        out.append(Placement(Rect(m[3], y.__floor__(), w.__floor__(), next_y.__floor__() - y.__floor__()), node, m))
        y = next_y + gap
    return out


def arrange_horizontal(parent: Node, kids: list[Node], size: tuple[int, int], *, greedy: bool) -> list[Placement]:
    """textual.layouts.horizontal.HorizontalLayout.arrange."""
    margins = [k.styles.margin for k in kids]
    if margins:
        resolve_margin = (
            sum(max(a[1], b[3]) for a, b in itertools.pairwise(margins)) + margins[0][3] + margins[-1][1],
            max(m[0] + m[2] for m in margins),
        )
    else:
        resolve_margin = (0, 0)
    models = box_models(kids, size, resolve_margin, "width", greedy=greedy, parent=parent)
    gaps = [max(a[2][1], b[2][3]) for a, b in itertools.pairwise(models)]
    if models:
        gaps.append(models[-1][2][1])
    x = Fraction(models[0][2][3]) if models else Fraction(0)
    out = []
    for node, (w, h, m), gap in zip(kids, models, gaps, strict=True):
        next_x = x + w
        out.append(Placement(Rect(x.__floor__(), m[0], (next_x - x.__floor__()).__floor__(), h.__floor__()), node, m))
        x = next_x + gap
    return out


def resolve_track(scalars: list[Scalar], total: int, gutter: int, size: tuple[int, int]) -> list[tuple[int, int]]:
    """A grid's columns or rows as (offset, length) (textual._resolve.resolve, without expand or shrink)."""
    fixed = [None if s.is_fraction else s.resolve(size) for s in scalars]
    total_fraction = sum((Fraction(s.value) for s, f in zip(scalars, fixed, strict=True) if f is None), Fraction(0))
    total_gutter = gutter * (len(scalars) - 1)
    if total_fraction:
        consumed = sum((f for f in fixed if f is not None), Fraction(0))
        remaining = max(Fraction(0), Fraction(total - total_gutter) - consumed)
        unit = remaining / total_fraction
        values = [Fraction(s.value) * unit if f is None else f for s, f in zip(scalars, fixed, strict=True)]
    else:
        values = [f for f in fixed if f is not None]
    offsets = [0]
    acc = Fraction(0)
    for v in values:
        for step in (v, Fraction(gutter)):
            acc += step
            offsets.append(acc.__floor__())
    return [(a, b - a) for a, b in zip(offsets[::2], offsets[1::2], strict=False)]


def grid_scalars(text: str | None, count: int, default: str) -> list[Scalar]:
    """A grid's column (or row) sizes repeated to `count` (`grid-columns: 1fr 3` over five columns)."""
    parts = [parse_scalar(t, "w") for t in (text or default).split()]
    out: list[Scalar] = []
    while len(out) < count:
        out.extend(parts)
    return out[:count]


def arrange_grid(parent: Node, kids: list[Node], size: tuple[int, int], *, greedy: bool) -> list[Placement]:
    """textual.layouts.grid.GridLayout.arrange, for the kit's grids: no spans, no keylines, no column limits."""
    st = parent.styles
    columns_n, _, rows_text = (st.get("grid-size") or "1").partition(" ")
    columns_n = max(1, int(columns_n))
    gutter = [int(v) for v in (st.get("grid-gutter") or "0").split()]
    gutter_h, gutter_v = (gutter[0], gutter[0]) if len(gutter) == 1 else (gutter[0], gutter[1])
    rows_n = int(rows_text) if rows_text.strip() else 0
    cells = [(i % columns_n, i // columns_n) for i in range(len(kids))]
    rows_n = rows_n or (cells[-1][1] + 1 if cells else 1)
    columns = grid_scalars(st.get("grid-columns"), columns_n, "1fr")
    auto_rows = not size[1] or _auto_h(parent)
    rows = grid_scalars(None, rows_n, "auto" if auto_rows else "1fr")
    by_cell = dict(zip(cells, kids, strict=True))
    for c, scalar in enumerate(columns):
        if scalar.is_auto:
            widths = [
                k.content_width(size) + k.styles.gutter[1] + k.styles.gutter[3]
                for (cc, _), k in by_cell.items()
                if cc == c
            ]
            columns[c] = Scalar(max(widths, default=0), "cells")
    col_track = resolve_track(columns, size[0], gutter_v, size)
    for r, scalar in enumerate(rows):
        if scalar.is_auto:
            heights = []
            for (cc, rr), k in by_cell.items():
                if rr != r:
                    continue
                g = k.styles.gutter
                inner = col_track[cc][1] - g[1] - g[3]
                heights.append(k.content_height(size, inner) + g[0] + g[2])
            rows[r] = Scalar(max(heights, default=0), "cells")
    row_track = resolve_track(rows, size[1], gutter_h, size)
    out = []
    for (c, r), k in by_cell.items():
        if r >= len(row_track):
            break
        x, cw = col_track[c]
        y, ch = row_track[r]
        w, h, m = k.box_model((cw, ch), Fraction(cw), Fraction(ch), greedy=greedy, parent=parent, constrain_width=True)
        full = Rect(x, y, min(int(w) + m[1] + m[3], cw), min(int(h) + m[0] + m[2], ch))
        out.append(Placement(full.shrink(m), k, m))
    return out


class Arranged(list):
    """A container's placements, and the cells its docks take on the right and at the bottom."""

    spacing: tuple[int, int] = (0, 0)

    @property
    def total(self) -> Rect:
        """The area the arrangement covers (DockArrangeResult.total_region)."""
        return bounds(self, self.spacing)


def arrange(parent: Node, size: tuple[int, int], *, optimal: bool = False) -> Arranged:
    """The places of a container's shown children in an area of `size`: docks, then the layout, aligned."""
    kids = parent.shown_children
    out = Arranged()
    docked = [k for k in kids if k.styles.dock != "none"]
    flow = [k for k in kids if k.styles.dock == "none"]
    region = Rect(0, 0, size[0], size[1])
    if docked:
        top = right = bottom = left = 0
        for k in docked:
            w, h, m = k.box_model(size, Fraction(size[0]), Fraction(size[1]), greedy=not optimal, parent=parent)
            ww, hh = int(w) + m[1] + m[3], int(h) + m[0] + m[2]
            edge = k.styles.dock
            if edge == "bottom":
                r = Rect(0, size[1] - hh, ww, hh)
                bottom = max(bottom, hh)
            elif edge == "top":
                r = Rect(0, 0, ww, hh)
                top = max(top, hh)
            elif edge == "left":
                r = Rect(0, 0, ww, hh)
                left = max(left, ww)
            else:
                r = Rect(size[0] - ww, 0, ww, hh)
                right = max(right, ww)
            out.append(Placement(r.shrink(m), k))
        region = region.shrink((top, right, bottom, left))
        out.spacing = (right, bottom)
    if flow:
        layouts = {"horizontal": arrange_horizontal, "grid": arrange_grid}
        layout = layouts.get(parent.styles.layout, arrange_vertical)
        placed = layout(parent, flow, (region.width, region.height), greedy=not optimal)
        dx, dy = region.x, region.y
        ah, av = parent.styles.align
        if ah != "left" or av != "top":
            b = bounds(placed)
            cw = 0 if _auto_w(parent) else region.width
            ch = 0 if _auto_h(parent) else region.height
            ox = _align(ah, b.width, cw, "center")
            oy = _align(av, b.height, ch, "middle")
            dx, dy = dx + max(0, ox), dy + max(0, oy)
        out.extend(Placement(p.region.translate(dx, dy), p.node, p.margin) for p in placed)
    return out


def _align(how: str, size: int, parent: int, centre: str) -> int:
    """An alignment's offset (Styles._align_width / _align_height)."""
    if how in {"left", "top"}:
        return 0
    if how == centre:
        return (parent - size) // 2
    return parent - size


# ============================================================================ the tree of a view


def node_kind(c: K.Component) -> str | None:  # noqa: PLR0911, PLR0912  one case per component
    """The widget kind a component becomes (None: nothing is mounted for it)."""
    match c:
        case K.Header():
            return "header"
        case K.Footer():
            return "footer"
        case K.Pane():
            return "options" if c.is_list else ("scroll" if c.scroll else "vertical")
        case K.Row():
            return "horizontal"
        case K.Grid():
            return "grid"
        case K.Column():
            return "vertical"
        case K.Static():
            return "static"
        case K.Button():
            return "button"
        case K.SelectionList():
            return "selection"
        case K.OptionList():
            return "options"
        case K.Input():
            return "input"
        case K.MapCells() | K.Map():
            return "map"
        case K.Log():
            return "log"
    return EDITOR_KINDS.get(type(c))


EDITOR_KINDS: dict[type, str] = {
    K.Tree: "tree",
    K.Tabs: "tabbed",
    K.Switcher: "switcher",
    K.Collapsible: "collapsible",
    K.Select: "select",
    K.Checkbox: "checkbox",
    K.CodeEditor: "code",
    K.Native: "native",
}


def overlay_pad(node: Node) -> int:
    """The cells each side of an overlay's options: 1 (SelectOverlay's `padding: 0 1`), 0 when compact; else 0."""
    if node.kind != "overlay":
        return 0
    return 0 if node.comp is not None and COMPACT_CLASS in node.comp.classes.split() else 1


def tree_depths(tree: K.Tree) -> list[tuple[K.TreeNode, int]]:
    """The shown nodes of `tree` in order, each with its depth (0: a top node)."""
    out: list[tuple[K.TreeNode, int]] = []

    def visit(nodes: tuple[K.TreeNode, ...], depth: int) -> None:
        for n in nodes:
            out.append((n, depth))
            if n.expanded and n.can_expand:
                visit(n.children, depth + 1)

    visit(tree.nodes, 0)
    return out


def tree_line_width(node: K.TreeNode, depth: int) -> int:
    """A tree line's cells: its guides, the open / closed icon, its label (Tree.get_label_width plus the guides)."""
    return depth * TREE_GUIDE + (TREE_ICON if node.can_expand else 0) + as_text(node.label).cell_len


def part(kind: str, comp: K.Component, rules: dict[str, str], children: list[Node] | None = None) -> Node:
    """A widget a component is composed of (its `comp` the component, no name)."""
    return Node(kind, comp, Styles(rules), children or [], part=kind)


def build_editor(c: K.Component, kind: str, star: dict[str, str]) -> Node:
    """The node of an editor component and the widgets Textual composes it of (its parts)."""
    rules = DEFAULTS[kind] | star
    if isinstance(c, K.Checkbox) and c.compact:
        rules |= COMPACT_TICK
    rules |= c.style
    node = Node(kind, c, Styles(rules), name=c.id)
    hidden = {"display": "none"}
    if isinstance(c, K.Tabs):
        panes = []
        for p in c.panes:
            pane = Node("tabpane", c, Styles(DEFAULTS["tabpane"] | ({} if p.id == c.active_id else hidden)), name=p.id)
            pane.part = "tabpane"
            pane.children = [n for n in (build(x, star) for x in p.body) if n is not None]
            panes.append(pane)
        node.children = [part("tabbar", c, DEFAULTS["tabbar"]), part("switcher", c, DEFAULTS["switcher"], panes)]
    elif isinstance(c, K.Switcher):
        for x in c.body:
            if (n := build(x, star)) is not None:
                if x.id != c.current:
                    n.styles = Styles(n.styles.rules | hidden)
                node.children.append(n)
    elif isinstance(c, K.Collapsible):
        contents = DEFAULTS["contents"] | c.parts.get("contents", {}) | (hidden if c.collapsed else {})
        body = [n for n in (build(x, star) for x in c.body) if n is not None]
        node.children = [part("ctitle", c, DEFAULTS["ctitle"]), part("contents", c, contents, body)]
    elif isinstance(c, K.Select):
        label = DEFAULTS["sellabel"] | c.parts.get("label", {})
        if c.value != K.BLANK:  # what moves the label (its looks are the renderer's: a pick lays out nothing)
            label |= {k: v for k, v in c.parts.get("label-value", {}).items() if k not in LOOK_KEYS}
        cur = DEFAULTS["selcur"] | (COMPACT_CURRENT if c.compact else {}) | c.parts.get("current", {})
        arrow = DEFAULTS["selarrow"] | c.parts.get("arrow", {})
        current = part("selcur", c, cur, [part("sellabel", c, label), part("selarrow", c, arrow)])
        node.children = [current]
    return node


def log_lines(comp: K.Log, width: int) -> list[Text]:
    """A log's lines as drawn at a content `width` (wrapped as RichLog wraps them; kept by its buffer)."""
    return comp.buffer.wrapped(width, comp.min_width, wraps=comp.wrap, wrap=_log_wrap)


def _log_wrap(text: Text, width: int) -> list[Text]:
    return _wrap(text, width, wraps=True)


def build(c: K.Component, host: dict[str, str] | None = None) -> Node | None:
    """The node of component `c` and of what it holds (`host`: the host's `*` rule, scrollbars)."""
    star = {"scrollbar-size-vertical": str(SCROLLBAR_SIZE)} if host is None else host
    kind = node_kind(c)
    if kind is None:
        return None
    if isinstance(c, K.Pane) and c.is_list:
        inner = c.body[0]
        kind = node_kind(inner) or "options"
        rules = DEFAULTS[kind] | star | (PANE_STYLE if "pane" in c.classes.split() else {}) | inner.style
        if type(inner) in EDITOR_KINDS:  # a tree: as build_editor() builds it, the pane giving its title
            node = build_editor(inner, kind, star)
            node.pane = c
            return node
        return Node(kind, inner, Styles(rules), name=inner.id, pane=c)
    if type(c) in EDITOR_KINDS:
        return build_editor(c, kind, star)
    rules = DEFAULTS[kind] | star
    if isinstance(c, K.Button) and c.compact:
        rules |= COMPACT  # `border: none !important`
    if isinstance(c, K.Input) and c.compact:
        rules |= COMPACT_FIELD
    if isinstance(c, K.Pane) and "pane" in c.classes.split():
        rules |= PANE_STYLE
    rules |= c.style
    name = c.id or (kind if kind in {"header", "footer"} else None)
    node = Node(kind, c, Styles(rules), name=name, pane=c if isinstance(c, K.Pane) else None)
    node.children = [n for n in (build(x, star) for x in c.children) if n is not None]
    return node


@dataclass
class Laid:
    """One node laid out: its rectangle, its content rectangle, its scrollbar's, and what it holds."""

    node: Node
    region: Rect
    content: Rect  # inside the border and padding, less the scrollbar
    scrollbar: Rect | None = None  # the vertical scrollbar's column, when it shows
    virtual_height: int = 0  # the lines it holds (a list's, a scroll pane's), for its scrollbar
    clip: Rect | None = None  # the part of the screen it may draw on (its scrolling ancestors' content)
    over: Node | None = None  # what it is drawn over (an overlay's choice): its colours compose over that's


@dataclass
class Layout:
    """A view laid out at a size: each node's `Laid` in drawing order, and the rectangles by id."""

    size: tuple[int, int]
    root: Node
    laid: list[Laid]

    @property
    def rects(self) -> dict[str, Rect]:
        """Every named node's rectangle, by its id ("header" and "footer" for theirs without one)."""
        return {lay.node.name: lay.region for lay in self.laid if lay.node.name is not None}

    def of(self, name: str) -> Laid | None:
        """The laid node named `name`, or None."""
        return next((lay for lay in self.laid if lay.node.name == name), None)

    def at(self, x: int, y: int) -> list[Laid]:
        """The nodes under cell (x, y), topmost first."""
        return [
            lay
            for lay in reversed(self.laid)
            if lay.region.contains(x, y) and (lay.clip is None or lay.clip.contains(x, y))
        ]


def scroll_height(node: Node, width: int, height: int) -> int:
    """The lines a scrolling node holds at a content `width` (a list's options, a pane's children)."""
    if node.is_container:
        placed = arrange(node, (width, height))
        return bounds(placed).bottom if placed else 0
    if isinstance(node.comp, K.OptionList):
        return node.content_height((width, height), width)
    if isinstance(node.comp, K.Log):
        return len(log_lines(node.comp, width))
    if isinstance(node.comp, K.Tree):
        return len(node.comp.lines())
    return 0


def place(node: Node, region: Rect, out: list[Laid], clip: Rect | None, scroll: dict[str, int]) -> None:
    """Lay out `node` at `region` and everything under it into `out` (`scroll`: each pane's offset, by id).

    A container placed alike before (the same kind, part and layout_key(), the same size, clip and scrolls) is
    placed as it was then, moved to `region` (PLACED), its Laid made anew for this layout's nodes.
    """
    if _KEYS is None or not node.is_container or node.kind in {"screen", "modal"}:
        place_anew(node, region, out, clip, scroll)
        return
    rel_clip = None if clip is None else (clip.x - region.x, clip.y - region.y, clip.width, clip.height)
    key = (
        node.kind,
        node.part,
        region.width,
        region.height,
        rel_clip,
        tuple(sorted(scroll.items())),
        _comp_key(node.comp),
        _comp_key(node.pane),
    )
    walked = list(node.walk())
    if (got := _PLACED.get(key)) is not None and len(walked) == got[0]:
        for i, (x, y, w, h), content, bar, virtual, lclip in got[1]:
            out.append(
                Laid(
                    walked[i],
                    Rect(region.x + x, region.y + y, w, h),
                    Rect(region.x + content[0], region.y + content[1], content[2], content[3]),
                    None if bar is None else Rect(region.x + bar[0], region.y + bar[1], bar[2], bar[3]),
                    virtual,
                    None if lclip is None else Rect(region.x + lclip[0], region.y + lclip[1], lclip[2], lclip[3]),
                )
            )
        return
    start = len(out)
    place_anew(node, region, out, clip, scroll)
    index = {id(n): i for i, n in enumerate(walked)}

    def rel(r: Rect | None) -> tuple[int, int, int, int] | None:
        return None if r is None else (r.x - region.x, r.y - region.y, r.width, r.height)

    if len(_PLACED) > HEIGHTS_KEPT:
        _PLACED.clear()
    _PLACED[key] = (
        len(walked),
        [
            (
                index[id(lay.node)],
                rel(lay.region),
                rel(lay.content),
                rel(lay.scrollbar),
                lay.virtual_height,
                rel(lay.clip),
            )
            for lay in out[start:]
        ],
    )


def place_anew(node: Node, region: Rect, out: list[Laid], clip: Rect | None, scroll: dict[str, int]) -> None:
    """place() without its cache: `node` laid out at `region`, then what it holds."""
    st = node.styles
    inner = region.shrink(st.gutter)
    lay = Laid(node, region, inner, clip=clip)
    out.append(lay)
    scrolls = st.overflow_y in {"auto", "scroll"} and st.scrollbar_size > 0
    if scrolls and node.kind not in {"screen", "modal"}:
        always = st.overflow_y == "scroll"
        virtual = 0 if always else scroll_height(node, inner.width, inner.height)  # a log wraps at one width only
        if virtual > inner.height or always:
            bar = st.scrollbar_size
            lay.scrollbar = Rect(inner.right - bar, inner.y, bar, inner.height)
            inner = Rect(inner.x, inner.y, max(0, inner.width - bar), inner.height)
            virtual = scroll_height(node, inner.width, inner.height)
        lay.content = inner
        lay.virtual_height = virtual
    if not node.is_container:
        return
    offset = scroll.get(node.name or "", 0) if lay.scrollbar is not None else 0
    sub_clip = inner if clip is None else clip.intersection(inner)
    for p in arrange(node, (inner.width, inner.height)):
        place(
            p.node, p.region.translate(region.x + st.gutter[3], region.y + st.gutter[0] - offset), out, sub_clip, scroll
        )


_MEMO: dict | None = None  # the box models measured while a layout is made (lay_out() sets and drops it)
# A container's content height across layouts, by what it is (its kind, part and its component's layout_key()) and
# the room it has: a view built again after a key holds mostly the same sections, rows and panes, measured once.
_HEIGHTS: dict = {}
_PLACED: dict = {}  # a container's placement across layouts, likewise (relative to its region), see place()
HEIGHTS_KEPT = 20_000  # entries before a cache starts again
_KEYS: dict | None = None  # each component's layout_key() while a layout is made (by id(): the view is held)
_LAYING = threading.RLock()  # one layout at a time: the measures above are the module's (a server's threads share it)


def _comp_key(c: K.Component | None) -> tuple | None:
    """`c`'s layout_key() (None for none), once per layout."""
    return None if c is None else layout_key(c)


def lay_out(
    view: K.Root,
    cols: int,
    rows: int,
    *,
    modal: bool = False,
    scroll: dict[str, int] | None = None,
    keys: dict | None = None,
) -> Layout:
    """`view` laid out on a screen of `cols` x `rows` (`modal`: a dialog's screen; `scroll`: panes' offsets).

    `keys`: the view's components' layout_key()s, by id(), when the caller has them (LayoutCache).
    """
    global _MEMO, _KEYS
    screen = Node("modal" if modal else "screen", view, Styles(DEFAULTS["modal" if modal else "screen"] | view.style))
    screen.children = [n for n in (build(c) for c in view.children) if n is not None]
    out: list[Laid] = []
    with _LAYING:
        outer, _MEMO = _MEMO, {}
        keys, _KEYS = _KEYS, {} if keys is None else keys
        try:
            place(screen, Rect(0, 0, cols, rows), out, None, scroll or {})
            out.extend(overlays(out, (cols, rows), scroll or {}))
        finally:
            _MEMO, _KEYS = outer, keys
    return Layout((cols, rows), screen, out)


# ============================================================================ sizes and scrolling, for the hosts


def content_sizes(layout: Layout) -> list[tuple[str, int, int]]:
    """(id, content width, content height) of each laid component that reports its size (`K.reports_size()`)."""
    return [
        (lay.node.name, lay.content.width, lay.content.height)
        for lay in layout.laid
        if lay.node.name is not None
        and lay.node.comp is not None
        and not lay.node.part
        and K.reports_size(lay.node.comp)
    ]


def scroll_parent(layout: Layout, name: str) -> tuple[Laid, Laid] | None:
    """The laid node `name` and its nearest ancestor that scrolls now (it shows a scrollbar), or None."""
    laid = {id(lay.node): lay for lay in layout.laid}
    up: dict[int, Node] = {}
    for node in layout.root.walk():
        for child in node.children:
            up[id(child)] = node
    target = next((lay for lay in layout.laid if lay.node.name == name and not lay.node.part), None)
    if target is None:
        return None
    node = up.get(id(target.node))
    while node is not None:
        pane = laid.get(id(node))
        if pane is not None and pane.scrollbar is not None and node.name is not None and node.kind != "options":
            return target, pane
        node = up.get(id(node))
    return None


def scroll_into_view(layout: Layout, scroll: dict[str, int], name: str, *, top: bool = False,
                     center: bool = False) -> bool:  # fmt: skip
    """Scroll the pane holding `name` so that it shows (Textual's scroll_to_widget()); whether the offset moved.

    `top`: its first row at the pane's first row; `center`: in the middle, its top kept in view (a focus moved by a
    key: Screen.set_focus()'s scroll_to_center(origin_visible=True), only when it isn't wholly in view); else the
    least move that shows it.
    """
    found = scroll_parent(layout, name)
    if found is None:
        return False
    target, pane = found
    view, region = pane.content, target.region
    cur = scroll.get(pane.node.name or "", 0)
    rel = region.y - view.y  # its top below the pane's first shown row
    if top:
        delta = rel
    elif center:
        if rel >= 0 and rel + region.height <= view.height:
            return False
        delta = round((rel + region.height / 2) - view.height / 2)
        if region.height > view.height:
            delta = rel
    elif rel < 0:
        delta = rel
    elif rel + region.height > view.height:
        delta = min(rel, rel + region.height - view.height)
    else:
        delta = 0
    most = max(0, pane.virtual_height - view.height)
    new = max(0, min(most, cur + delta))
    if new == cur:
        return False
    scroll[pane.node.name or ""] = new
    return True


# ============================================================================ laying out again only when needed

LOOK_KEYS = frozenset({"color", "background", "text-style"})  # a picked choice's label: drawn, never laid out
# what a component holds that never moves anything: the host draws it from the component (`layout_key()` skips it)
VOLATILE: dict[type, frozenset[str]] = {
    K.Input: frozenset({"value"}),
    K.Checkbox: frozenset({"value"}),
    K.Tree: frozenset({"cursor"}),
    K.CodeEditor: frozenset({"text", "version"}),
}


SIMPLE = (str, int, float, bool, type(None))  # values compared as they are


def _key_of(v: object, comps: list[K.Component]) -> object:  # noqa: PLR0911  one return per kind of value
    """A value as layout_key() compares it (components, panes and dicts recursively, the components listed)."""
    t = type(v)
    if t in SIMPLE:
        return v
    if isinstance(v, K.Component):
        return layout_key(v, comps)
    if t is tuple or t is list:
        return tuple(_key_of(x, comps) for x in v)  # type: ignore[union-attr]
    if t is dict:  # (in its order); a style's text values as they are
        return tuple((k, x if type(x) is str else _key_of(x, comps)) for k, x in v.items())  # type: ignore[union-attr]
    if t is K.TabPane:
        return ("TabPane", v.id, v.label, tuple(_key_of(c, comps) for c in v.body))  # type: ignore[union-attr]
    if t is Text:
        return ("Text", v.plain, v.justify, v.overflow, v.no_wrap)  # type: ignore[union-attr]  # styles: drawn only
    if fields := getattr(t, "__dataclass_fields__", None):  # an option, a tree node: by value (hashable)
        return (t.__name__, *(_key_of(getattr(v, f), comps) for f in fields))
    return v


def layout_key(c: K.Component, comps: list[K.Component] | None = None) -> tuple:
    """What `c`'s layout depends on: every field but those the host only draws (VOLATILE), recursively.

    Two views with the same key lay out alike at the same size and scroll (a typed character, a tick, a tree's cursor
    move change nothing laid out); a code editor counts by its lines. `comps`: every component met, in order (two
    views with one key list theirs place for place).
    """
    comps = [] if comps is None else comps
    if _KEYS is not None and (got := _KEYS.get(id(c))) is not None:
        return got  # while a layout is made (no one reads `comps` then)
    comps.append(c)
    skip = VOLATILE.get(type(c), frozenset())
    if isinstance(c, K.Select) and not set(c.parts.get("label-value", {})) - LOOK_KEYS:
        skip = frozenset({"value"})  # a pick only recolours the label
    out: list[object] = [type(c)]
    if isinstance(c, K.Tree):  # a tree lays out by its shown lines' widths and count, not by the nodes it holds
        skip = skip | {"nodes"}
        out.append(tuple(tree_line_width(n, depth) for n, depth in tree_depths(c)))
    for name, v in vars(c).items():
        if name not in skip:
            out.append(_key_of(v, comps))
    if isinstance(c, K.CodeEditor):
        out.append(c.text.count("\n"))
    key = tuple(out)
    if _KEYS is not None:
        _KEYS[id(c)] = key
    return key


class LayoutCache:
    """The last layout, used again while the view lays out alike (layout_key()), the same size and scroll.

    A view equal but for what the host only draws (a field's text, a tick, a tree's cursor) gets the old layout with
    its nodes pointed at the new view's components, so the drawing reads the new values; anything else lays out anew.
    """

    def __init__(self) -> None:
        """Nothing laid out yet."""
        self.key: tuple | None = None
        self.comps: list[K.Component] = []
        self.layout: Layout | None = None

    def lay_out(
        self, view: K.Root, cols: int, rows: int, *, modal: bool = False, scroll: dict[str, int] | None = None
    ) -> Layout:
        """The view laid out as the module's function does it, the last layout reused when nothing laid out differs."""
        global _KEYS  # noqa: PLW0603  the keys met here serve the layout's measures too
        comps: list[K.Component] = []
        with _LAYING:
            outer, _KEYS = _KEYS, {}
            try:
                key = (cols, rows, modal, tuple(sorted((scroll or {}).items())), layout_key(view, comps))
                keys = _KEYS
            finally:
                _KEYS = outer
        if self.layout is not None and key == self.key and len(comps) == len(self.comps):
            mapping = {id(old): new for old, new in zip(self.comps, comps, strict=True)}
            for lay in self.layout.laid:
                node = lay.node
                if node.comp is not None and id(node.comp) in mapping:
                    node.comp = mapping[id(node.comp)]
                if node.pane is not None and id(node.pane) in mapping:
                    node.pane = mapping[id(node.pane)]  # type: ignore[assignment]
            self.layout.root.comp = view
            self.comps = comps
            return self.layout
        self.key, self.comps = key, comps
        self.layout = lay_out(view, cols, rows, modal=modal, scroll=scroll, keys=keys)
        return self.layout


def overlays(laid: list[Laid], size: tuple[int, int], scroll: dict[str, int]) -> list[Laid]:
    """The open choices' overlays, over everything (`overlay: screen`), each kept inside the screen's height.

    A SelectOverlay is placed under its SelectCurrent, as wide as its Select, at most twelve rows (`max-height: 12`),
    moved up when it would run off the bottom (`constrain: none inside`).
    """
    out = []
    for lay in laid:
        comp = lay.node.comp
        if lay.node.kind != "select" or not isinstance(comp, K.Select) or not comp.expanded:
            continue
        if lay.clip is not None and not lay.clip.contains(lay.region.x, lay.region.y):
            continue
        listing = K.OptionList(options=comp.overlay, id=comp.id, classes=COMPACT_CLASS if comp.compact else "")
        rules = DEFAULTS["overlay"] | {"scrollbar-size-vertical": str(SCROLLBAR_SIZE)}
        rules |= (COMPACT_OVERLAY if comp.compact else {}) | comp.parts.get("overlay", {})  # the app's SelectOverlay
        node = Node("overlay", listing, Styles(rules))
        node.part = "overlay"
        width = lay.content.width
        _, h, _ = node.box_model((width, size[1]), Fraction(width), Fraction(size[1]))
        height = int(h)
        top = 1 if comp.compact else SELECT_OVERLAY_TOP  # under its SelectCurrent: one row when compact
        y = min(lay.region.y + top, max(0, size[1] - height))
        region = Rect(lay.content.x, y, width, height)
        before = len(out)
        place(node, region, out, None, scroll)
        out[before].over = lay.node
    return out
