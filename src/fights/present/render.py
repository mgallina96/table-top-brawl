"""The renderer: a laid-out view drawn into cells as Textual's widgets draw it under `textual-dark`.

`draw(layout, state)` returns a `Grid` of cells (a character, the foreground and background as `#rrggbb`, and the
flags bold, italic, underline and strike) for a `fights.present.layout.Layout` and the drawing state the view doesn't
hold (`DrawState`: the focus, the hovered option or button, each list's and scroll pane's offset, the toasts, the
screen beneath a dialog). Each component is drawn as its Textual widget draws itself (Textual 8.2's default CSS and
render code, ported for the kit's widgets): a screen's background, a pane's round border with its title (the focus
colour when it or what it holds has the focus), a button's tall top and bottom edges and its label, an option list's
or selection list's lines with the highlight (focused or not), the hovered and the disabled option, the ticks and the
scrollbar, the header with its icon and title, the footer's keys, static text, a text field with its cursor, a toast,
and a dialog's backdrop (the screen beneath blended with the dialog's `$background 60%`).

Colours are worked out as Textual works them out (`Colour`: its blend, tint and contrast arithmetic; a widget's
background composed over its ancestors'; a Rich colour name through `MONOKAI`; `dim` blended toward the cell's
background). The theme's variables come from `fights/web/theme.json` (written by `fights.web.theme` from Textual at
build time), read here as data. `tests/test_render_parity.py` holds every cell equal to Textual's own screen.
"""

from __future__ import annotations

import itertools
import json
import math
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from rich.cells import cell_len
from rich.style import Style
from rich.terminal_theme import MONOKAI
from rich.text import Text

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import layout as L

if TYPE_CHECKING:
    from collections.abc import Iterable

    from fights.present.presenter import Presenter, Program

THEME_JSON = Path(__file__).resolve().parents[1] / "web" / "theme.json"
DIM_FACTOR = 0.66  # Textual's DIM_FACTOR: dim is 66% of the way from the background to the colour
BOLD, ITALIC, UNDERLINE, STRIKE = 1, 2, 4, 8
FLAG_KEYS = (("b", BOLD), ("i", ITALIC), ("u", UNDERLINE), ("s", STRIKE))
BORDER_CHARS = {
    "round": (("╭", "─", "╮"), ("│", " ", "│"), ("╰", "─", "╯")),
    "tall": (("▊", "▔", "▎"), ("▊", " ", "▎"), ("▊", "▁", "▎")),
    "outer": (("▛", "▀", "▜"), ("▌", " ", "▐"), ("▙", "▄", "▟")),
    "vkey": (("▏", " ", "▕"), ("▏", " ", "▕"), ("▏", " ", "▕")),
    "hkey": (("▔", "▔", "▔"), (" ", " ", " "), ("▁", "▁", "▁")),
    "thick": (("█", "▀", "█"), ("█", " ", "█"), ("█", "▄", "█")),
    "blank": ((" ", " ", " "), (" ", " ", " "), (" ", " ", " ")),
}
# where a border character takes its colours (textual._border.BORDER_LOCATIONS): 0 the widget's, 1 the parent's,
# 2 the parent's background as the foreground and the widget's colour behind it (reversed), 3 the other way round
BORDER_LOCATIONS = {
    "round": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
    "tall": ((2, 0, 1), (2, 0, 1), (2, 0, 1)),
    "outer": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
    "vkey": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
    "hkey": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
    "thick": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
    "blank": ((0, 0, 0), (0, 0, 0), (0, 0, 0)),
}
VERTICAL_BARS = ("▁", "▂", "▃", "▄", "▅", "▆", "▇", " ")
HEADER_ICON = "⭘"
HEADER_ICON_WIDTH, HEADER_CLOCK_WIDTH = 8, 10
PALETTE_KEY = ("ctrl+p", "palette")  # the footer's command palette key, docked right (Textual's App)
TOAST_WIDTH, TOAST_TIMEOUT = 60, 5.0  # Toast { width: 60; max-width: 50% }; App.notify()'s default timeout
TOOLTIP_MAX, TOOLTIP_PAD = 40, 2  # Tooltip { max-width: 40; padding: 1 2; margin: 1 0; offset-x: -50% }
TOAST_RACK_BAR = 2  # the toast rack's scrollbar column (overflow-y: scroll; its own size, not the host's)
TICK_BOX = 3  # a selection list's box: [x] / [ ]
# the keys a focused widget binds itself (Textual 8.2's merged BINDINGS, in order): they shadow the screen's in the
# footer (a list's left and right are its ScrollView's: a round robin's matchdays don't show while it is focused)
LIST_KEYS = (
    "up",
    "down",
    "left",
    "right",
    "home",
    "end",
    "pageup",
    "pagedown",
    "ctrl+pageup",
    "ctrl+pagedown",
    "enter",
)
WIDGET_KEYS = {
    "options": LIST_KEYS,
    "selection": (*LIST_KEYS, "space"),
    "button": ("enter",),
    "scroll": (
        "up",
        "down",
        "left",
        "right",
        "home",
        "end",
        "pageup",
        "pagedown",
        "ctrl+home",
        "ctrl+end",
        "ctrl+pageup",
        "ctrl+pagedown",
    ),
    "input": (
        "left",
        "shift+left",
        "ctrl+left",
        "ctrl+shift+left",
        "right",
        "shift+right",
        "ctrl+right",
        "ctrl+shift+right",
        "backspace",
        "home,ctrl+a",
        "end,ctrl+e",
        "shift+home",
        "shift+end",
        "delete,ctrl+d",
        "enter",
        "ctrl+w",
        "ctrl+u",
        "ctrl+f",
        "ctrl+k",
        "ctrl+x",
        "ctrl+c",
        "ctrl+v",
    ),
    "code": (  # TextArea.BINDINGS (8.2): ctrl+e there puts the app's Export first in the footer
        "up",
        "down",
        "left",
        "right",
        "ctrl+left",
        "ctrl+right",
        "home,ctrl+a",
        "end,ctrl+e",
        "pageup",
        "pagedown",
        "ctrl+shift+left",
        "ctrl+shift+right",
        "shift+home",
        "shift+end",
        "shift+up",
        "shift+down",
        "shift+left",
        "shift+right",
        "f6",
        "f7",
        "backspace",
        "ctrl+w,ctrl+backspace,alt+backspace",
        "delete,ctrl+d",
        "alt+delete",
        "ctrl+x,super+x",
        "ctrl+c,super+c",
        "ctrl+v",
        "ctrl+u,super+backspace",
        "ctrl+k",
        "ctrl+shift+k",
        "ctrl+z,super+z",
        "ctrl+y,super+y",
    ),
}
APP_KEYS = (  # Textual's App bindings under every program's (none shown but the palette, which is drawn apart)
    KY.Binding("ctrl+c", "help_quit", show=False),
    KY.Binding("ctrl+p", "command_palette", "palette", show=False, priority=True),
)


# ============================================================================ colours, as Textual works them out


class Colour(NamedTuple):
    """An RGBA colour with Textual's arithmetic (textual.color.Color); `auto`: the contrast colour of what's behind."""

    r: int
    g: int
    b: int
    a: float = 1.0
    auto: bool = False

    @classmethod
    @cache
    def parse(cls, text: str) -> Colour:
        """`#rgb`, `#rrggbb`, `#rrggbbaa`, `transparent`, `auto N%`, or a theme variable `$name` (with ` N%`)."""
        text = text.strip()
        alpha = 1.0
        if " " in text and text.endswith("%"):
            text, _, pct = text.rpartition(" ")
            alpha = float(pct[:-1]) / 100
            base = cls.parse(text)
            return base._replace(a=base.a * alpha) if not base.auto else base._replace(a=alpha)
        if text.startswith("$"):
            return cls.parse(variables()[text[1:]])
        if text == "transparent":
            return cls(0, 0, 0, 0.0)
        if text == "auto":
            return cls(0, 0, 0, 1.0, auto=True)
        if text.startswith("#"):
            h = text[1:]
            if len(h) in {3, 4}:
                h = "".join(c * 2 for c in h)
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0  # noqa: PLR2004  #rrggbbaa
            return cls(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
        msg = f"not a colour: {text!r}"
        raise ValueError(msg)

    def blend(self, other: Colour, factor: float, alpha: float | None = None) -> Colour:
        """Textual's Color.blend: `factor` of the way to `other`."""
        if other.auto:
            other = self.contrast(other.a)
        if factor <= 0:
            return self
        if factor >= 1:
            return other
        new_alpha = self.a + (other.a - self.a) * factor if alpha is None else alpha
        return Colour(
            int(self.r + (other.r - self.r) * factor),
            int(self.g + (other.g - self.g) * factor),
            int(self.b + (other.b - self.b) * factor),
            new_alpha,
        )

    def __add__(self, other: object) -> Colour:
        """`other` composed over this one (Color.__add__)."""
        if isinstance(other, Colour):
            return self.blend(other, other.a, 1.0)
        return NotImplemented

    def tint(self, other: Colour) -> Colour:
        """Color.tint: `other`'s alpha of the way to it, keeping this alpha."""
        return Colour(
            int(self.r + (other.r - self.r) * other.a),
            int(self.g + (other.g - self.g) * other.a),
            int(self.b + (other.b - self.b) * other.a),
            self.a,
        )

    def with_alpha(self, a: float) -> Colour:
        """The same colour with alpha `a`."""
        return self._replace(a=a)

    @property
    def brightness(self) -> float:
        """The perceived brightness, 0 to 1."""
        return (299 * self.r / 255 + 587 * self.g / 255 + 114 * self.b / 255) / 1000

    def contrast(self, alpha: float = 0.95) -> Colour:
        """White or black, whichever reads on this colour, with `alpha` (Color.get_contrast_text)."""
        return (Colour(255, 255, 255) if self.brightness < 0.5 else Colour(0, 0, 0)).with_alpha(alpha)  # noqa: PLR2004  Textual's threshold

    @property
    def hex(self) -> str:
        """`#rrggbb` (the alpha dropped: a drawn cell is opaque)."""
        return f"#{max(0, min(255, self.r)):02x}{max(0, min(255, self.g)):02x}{max(0, min(255, self.b)):02x}"


TRANSPARENT = Colour(0, 0, 0, 0.0)


@cache
def hex_of(colour: Colour) -> str:
    """`colour.hex`, remembered (a screen asks for the same few colours thousands of times)."""
    return colour.hex


@cache
def variables() -> dict[str, str]:
    """The theme's CSS variables (theme.json's `variables`, Textual's get_css_variables() for `textual-dark`)."""
    return json.loads(THEME_JSON.read_text(encoding="utf-8"))["variables"]


def colour_of(text: str | None) -> Colour | None:
    """A CSS colour value as a Colour (None for none)."""
    return None if text is None else Colour.parse(text)


@cache
def rich_colour(color: object, *, foreground: bool) -> Colour | None:
    """A Rich colour as Textual draws it (ANSI colours through MONOKAI), None for the default."""
    if color is None or color.is_default:  # type: ignore[attr-defined]
        return None
    r, g, b = color.get_truecolor(MONOKAI, foreground=foreground)  # type: ignore[attr-defined]
    return Colour(r, g, b)


class Cell(NamedTuple):
    """One cell: its character, foreground and background (`#rrggbb`) and flags (BOLD, ITALIC, UNDERLINE, STRIKE)."""

    char: str
    fg: str
    bg: str
    flags: int = 0


@dataclass(frozen=True)
class Look:
    """A style to draw with: the colours (already composed over what's behind) and the flags."""

    fg: Colour
    bg: Colour
    flags: int = 0

    def cell(self, char: str) -> Cell:
        """A cell of `char` in this look."""
        return Cell(char, hex_of(self.fg), hex_of(self.bg), self.flags)

    def with_rich(self, style: Style | None) -> Look:
        """This look with a Rich style over it (its colours, `dim` toward the background, `reverse`, the flags)."""
        if style is None or not style:
            return self
        fg, bg = self.fg, self.bg
        if (c := rich_colour(style.color, foreground=True)) is not None:
            fg = c
        if (c := rich_colour(style.bgcolor, foreground=False)) is not None:
            bg = c
        if style.dim:
            fg = bg.blend(fg, DIM_FACTOR)
        flags = self.flags
        for attr, bit in (("bold", BOLD), ("italic", ITALIC), ("underline", UNDERLINE), ("strike", STRIKE)):
            on = getattr(style, attr)
            if on is True:
                flags |= bit
            elif on is False:
                flags &= ~bit
        if style.reverse:
            fg, bg = bg, fg
        return Look(fg, bg, flags)


def text_style_flags(text: str | None) -> tuple[int, bool]:
    """A CSS `text-style` as (flags, reverse)."""
    if not text or text == "none":
        return 0, False
    words = text.split()
    flags = 0
    for w in words:
        flags |= {
            "bold": BOLD,
            "b": BOLD,
            "italic": ITALIC,
            "i": ITALIC,
            "underline": UNDERLINE,
            "u": UNDERLINE,
            "strike": STRIKE,
            "s": STRIKE,
        }.get(w, 0)
    return flags, "reverse" in words or "r" in words


def resolve_css(value: str | None) -> str | None:
    """A CSS value with a theme variable resolved (`$button-focus-text-style` gives `b reverse`)."""
    if value is None:
        return None
    if value.startswith("$") and " " not in value:
        return variables()[value[1:]]
    return value


# ============================================================================ the grid


@dataclass
class Grid:
    """A screen of cells, row by row."""

    cols: int
    rows: int
    cells: list[list[Cell]] = field(default_factory=list)

    def __post_init__(self) -> None:
        """A blank screen in the theme's background."""
        if not self.cells:
            bg = Colour.parse("$background").hex
            blank = Cell(" ", Colour.parse("$foreground").hex, bg)
            self.cells = [[blank] * self.cols for _ in range(self.rows)]

    def put(self, x: int, y: int, cell: Cell, clip: L.Rect | None = None) -> None:
        """Set cell (x, y) when it's on the screen (and in `clip`)."""
        if 0 <= x < self.cols and 0 <= y < self.rows and (clip is None or clip.contains(x, y)):
            self.cells[y][x] = cell

    def write(self, x: int, y: int, cells: Iterable[Cell], clip: L.Rect | None = None) -> None:
        """Cells from (x, y) rightwards."""
        for i, c in enumerate(cells):
            self.put(x + i, y, c, clip)

    def fill(self, rect: L.Rect, cell: Cell, clip: L.Rect | None = None) -> None:
        """Every cell of `rect`."""
        area = rect if clip is None else rect.intersection(clip)
        for y in range(max(0, area.y), min(self.rows, area.bottom)):
            row = self.cells[y]
            for x in range(max(0, area.x), min(self.cols, area.right)):
                row[x] = cell

    def text(self) -> list[str]:
        """The characters, a string per row."""
        return ["".join(c.char for c in row) for row in self.cells]

    def copy(self) -> Grid:
        """A copy (rows copied)."""
        return Grid(self.cols, self.rows, [list(r) for r in self.cells])


# a Static's Text's own style (not a span's) is read by Textual as its CSS: a colour name there is the CSS colour
# of that name (a RichLog's keeps the ANSI theme's)
CSS_NAMES = {
    "black": "#000000",
    "red": "#ff0000",
    "green": "#008000",
    "yellow": "#ffff00",
    "blue": "#0000ff",
    "magenta": "#ff00ff",
    "cyan": "#00ffff",
    "white": "#ffffff",
}


def css_named(style: Style) -> Style:
    """A Text's base style with its colour names as Textual reads them there (CSS colours, not the ANSI theme's)."""
    fg = CSS_NAMES.get(style.color.name) if style.color is not None else None
    bg = CSS_NAMES.get(style.bgcolor.name) if style.bgcolor is not None else None
    if fg is None and bg is None:
        return style
    return style + Style(color=fg, bgcolor=bg)


TEXT_CELLS: dict[tuple, list[Cell]] = {}  # text_cells()'s answers (a frame draws the same lines again and again)
TEXT_CELLS_SIZE = 4096


def text_cells(
    text: Text, look: Look, width: int | None = None, align: str = "left", *, css_base: bool = False
) -> list[Cell]:
    """One line of Rich text as cells in `look` (padded with blanks in `look` to `width`, aligned).

    `css_base`: the text's own style is read as a Static reads it (its colour names CSS's, css_named()). The answer
    is kept by the text's plain, spans and style with the look and the width: a new list each time (callers write
    into it).
    """
    try:
        key = (text.plain, tuple(text.spans), text.style, look, width, align, css_base)
        hit = TEXT_CELLS.get(key)
    except TypeError:  # a style that doesn't hash
        return _text_cells(text, look, width, align, css_base=css_base)
    if hit is None:
        if len(TEXT_CELLS) >= TEXT_CELLS_SIZE:
            TEXT_CELLS.clear()
        hit = TEXT_CELLS[key] = _text_cells(text, look, width, align, css_base=css_base)
    return list(hit)


def _text_cells(
    text: Text, look: Look, width: int | None = None, align: str = "left", *, css_base: bool = False
) -> list[Cell]:
    """text_cells() without the cache."""
    out: list[Cell] = []
    plain = text.plain
    styles: list[Style | None] = [None] * len(plain)
    base = text.style if isinstance(text.style, Style) else (Style.parse(text.style) if text.style else None)
    if base is not None and css_base:
        base = css_named(base)
    for span in text.spans:
        st = span.style if isinstance(span.style, Style) else Style.parse(span.style)
        for i in range(max(0, span.start), min(len(plain), span.end)):
            styles[i] = st if styles[i] is None else styles[i] + st  # type: ignore[operator]
    for ch, st in zip(plain, styles, strict=True):
        combined = base + st if base is not None and st is not None else (base or st)
        out.append(look.with_rich(combined).cell(ch))
    if width is not None:
        pad = max(0, width - len(out))
        blank = look.cell(" ")
        if align == "center":
            left = pad // 2
            out = [blank] * left + out + [blank] * (pad - left)
        elif align == "right":
            out = [blank] * pad + out
        else:
            out += [blank] * pad
        out = out[:width]
    return out


# ============================================================================ what the drawing needs beyond the view


@dataclass
class Toast:
    """A notification on screen: its text, severity and when it goes (the host's clock)."""

    text: str
    severity: str = "information"
    until: float = 0.0


@dataclass
class DrawState:
    """The drawing's state the view doesn't hold."""

    focused: str | None = None
    hover: tuple[str, int | None] | None = None  # (component id, option index or None)
    scroll: dict[str, int] = field(default_factory=dict)  # each list's or scroll pane's first line
    toasts: list[Toast] = field(default_factory=list)
    title: str = ""  # the app's title (the header's)
    sub_title: str = ""  # the screen's sub-title (the header's after the dash)
    footer_keys: list[tuple[str, str]] = field(default_factory=list)  # (key shown, description)
    palette: bool = True  # the footer's command palette key
    beneath: Grid | None = None  # the screen under a dialog
    mouse: tuple[int, int] | None = None  # the mouse's cell (a map's tooltip is drawn under it)
    selections: dict[str, tuple[tuple[int, int], tuple[int, int]]] = field(default_factory=dict)  # a log's, by id
    highlights: dict[str, int | None] = field(default_factory=dict)  # each open choice's overlay highlight, by id
    field_selected: str | None = None  # the text field whose whole text is selected
    validated: frozenset[str] = frozenset()  # the fields Textual has validated (Presenter.validated)
    focus_path: set[int] | None = None  # the laid-out nodes holding the focus, by id() (draw() fills it)
    rules: dict[int, dict[str, str]] = field(default_factory=dict)  # each node's effective rules, once a draw


# ============================================================================ the styles of a node


class Styled:
    """A laid-out node's colours: its own background and colour composed over its ancestors' (DOMNode.rich_style)."""

    def __init__(self, chain: list[L.Node], state: DrawState, above: Styled | None = None) -> None:
        """The styles of the last node of `chain` (the app's root first), with the focus and hover of `state`.

        `above`: the Styled of the chain but its last node, when the caller has it (only the last is composed then).
        """
        self.node = chain[-1]
        if above is not None:
            background, colour, flags, reverse = above.background, above.colour, above.flags, above.reverse
            chain = chain[-1:]
        else:
            background = TRANSPARENT
            colour = Colour(255, 255, 255, 0.0)
            flags, reverse = 0, False
            app_bg, app_fg = Colour.parse("$background"), Colour.parse("$foreground")
            background += app_bg
            colour = app_fg
        parent_bg = background
        for node in chain:
            rules = effective_rules(node, state)
            parent_bg = background
            if (bgtext := rules.get("background")) is not None:
                bg = Colour.parse(bgtext)
                if (tint := rules.get("background-tint")) is not None:
                    bg = bg.tint(Colour.parse(tint))
                text_background = background + bg
                background += bg
            else:
                text_background = background
            if (ctext := rules.get("color")) is not None:
                c = Colour.parse(ctext)
                colour = text_background.contrast(c.a) if c.auto else c
            f, r = text_style_flags(resolve_css(rules.get("text-style")))
            flags |= f
            reverse = reverse or r
        self.background = background
        self.parent_background = parent_bg
        self.colour = colour
        self.flags = flags
        self.reverse = reverse
        self.rules = effective_rules(self.node, state)

    @property
    def look(self) -> Look:
        """The node's base look: its colour composed over its background, its text style."""
        fg = self.background + self.colour
        bg = self.background
        if self.reverse:
            fg, bg = bg, fg
        return Look(fg, bg, self.flags)

    @property
    def plain(self) -> Look:
        """Its background with its colour, no text style (padding, blanks)."""
        return Look(self.background + self.colour, self.background)


FOCUS_PARTS = frozenset({"tabbar", "ctitle", "overlay"})  # the parts that take their component's focus


def has_focus(node: L.Node, state: DrawState) -> bool:
    """Whether `node` has the focus (a section's title, a tab bar, an open overlay: their component's)."""
    if state.focused is None:
        return False
    if node.part in FOCUS_PARTS:
        return node.comp is not None and node.comp.id == state.focused
    return node.name == state.focused


def focus_within(node: L.Node, state: DrawState) -> bool:
    """Whether `node` or something inside it has the focus."""
    if state.focus_path is not None:
        return id(node) in state.focus_path
    return any(has_focus(n, state) for n in node.walk())


def focus_path(root: L.Node, state: DrawState) -> set[int]:
    """The nodes that have the focus or hold one that has it, by id() (what focus_within() asks)."""
    out: set[int] = set()

    def visit(node: L.Node) -> bool:
        inside = has_focus(node, state)
        for c in node.children:
            inside = visit(c) or inside
        if inside:
            out.add(id(node))
        return inside

    visit(root)
    return out


def hovered(node: L.Node, state: DrawState) -> bool:
    """Whether the mouse is over `node` (a button, say)."""
    return state.hover is not None and node.name is not None and state.hover[0] == node.name


def effective_rules(node: L.Node, state: DrawState) -> dict[str, str]:  # noqa: PLR0912  one case per widget kind
    """A node's CSS rules with the pseudo-classes that apply now (:focus, :focus-within, :hover, a variant)."""
    if (done := state.rules.get(id(node))) is not None:
        return done
    rules = state.rules[id(node)] = dict(node.styles.rules)
    focus = has_focus(node, state)
    if node.kind == "button":
        variant = node.comp.variant if isinstance(node.comp, K.Button) else "default"
        rules.update({"text-style": "bold", "color": "$button-foreground", "background": "$surface"})
        if variant in BUTTON_VARIANTS:
            top, bottom, _ = BUTTON_VARIANTS[variant]
            rules.update(
                {
                    "color": "$button-color-foreground",
                    "background": f"${variant}",
                    "border-top": f"tall ${variant}-{top}",
                    "border-bottom": f"tall ${variant}-{bottom}",
                }
            )
        if hovered(node, state):
            if variant in BUTTON_VARIANTS:
                rules.update(
                    {"background": f"${variant}-{BUTTON_VARIANTS[variant][2]}", "border-top": f"tall ${variant}"}
                )
            else:
                rules.update({"border-top": "tall $surface", "background": "$surface-darken-1"})
        if focus:
            rules.update({"text-style": "$button-focus-text-style", "background-tint": "$foreground 5%"})
        if isinstance(node.comp, K.Button) and node.comp.compact:
            rules |= L.COMPACT  # `border: none !important`, over the variants' edges
        rules |= node.comp.style if node.comp is not None else {}
    elif node.kind in {"options", "selection", "input"}:
        if focus:
            rules["background-tint"] = "$foreground 5%"
            if not (node.pane is not None and "pane" in node.pane.classes.split()) and "border" not in (
                node.comp.style if node.comp is not None else {}
            ):
                rules["border"] = "tall $border"
            if isinstance(node.comp, K.Input) and node.comp.compact:
                rules["border"] = "none"  # `border: none !important`
        comp = node.comp
        if isinstance(comp, K.Input) and not (
            comp.valid if comp.valid_range is not None or comp.id not in state.validated else comp.checks_out
        ):
            invalid_rules(comp, rules, focus=focus)
    if node.pane is not None and "pane" in node.pane.classes.split() and focus_within(node, state):
        rules["border"] = L.PANE_FOCUS_BORDER
    if node.pane is not None and node.comp is node.pane and node.pane.focus_style and focus_within(node, state):
        rules |= node.pane.focus_style  # a pane's focus style is its `:focus-within` (a pane holds what is focused)
    if node.kind == "log" and focus:
        rules["background-tint"] = "$foreground 5%"  # RichLog:focus
    editor_rules(node, rules, state, focus=focus)
    if focus and node.comp is not None and node.comp.focus_style:
        rules |= node.comp.focus_style  # `#id:focus`, after the widget's own :focus rules
    return rules


def invalid_rules(comp: K.Input, rules: dict[str, str], *, focus: bool) -> None:
    """A field that fails its range, as Input's `-invalid` rules draw it (the component's own style beats them)."""
    if comp.compact:
        if "background-tint" not in comp.style:
            rules["background-tint"] = "$error 20%"  # `.-textual-compact.-invalid`
    elif "border" not in comp.style:
        rules["border"] = "tall $error" if focus else "tall $error 60%"  # `.-invalid:focus`, `.-invalid`


TINT = "$foreground 5%"  # a focused widget's background-tint
# a button variant's top and bottom edges and its hovered background (Button.-style-default.-<variant>)
BUTTON_VARIANTS = {
    "primary": ("lighten-3", "darken-3", "darken-2"),
    "success": ("lighten-2", "darken-3", "darken-2"),
    "warning": ("lighten-2", "darken-3", "darken-2"),
    "error": ("lighten-2", "darken-3", "darken-1"),
}


def editor_rules(node: L.Node, rules: dict[str, str], state: DrawState, *, focus: bool) -> None:
    """The pseudo-class rules of the editor's widgets that apply now (Tree:focus, Select:focus > SelectCurrent...)."""
    kind = node.kind
    if kind in {"tree", "checkbox", "code"} and focus:
        if kind != "code":  # TextArea:focus changes its border only
            rules["background-tint"] = TINT
        compact = isinstance(node.comp, K.Checkbox) and node.comp.compact  # `border: none !important`
        if kind != "tree" and not compact and "border" not in (node.comp.style if node.comp is not None else {}):
            rules["border"] = "tall $border"
    elif kind == "collapsible" and focus_within(node, state):
        rules["background-tint"] = TINT  # Collapsible:focus-within
    elif kind == "ctitle":
        if focus:
            rules.update(
                {
                    "text-style": "$block-cursor-text-style",
                    "background": "$block-cursor-background",
                    "color": "$block-cursor-foreground",
                }
            )
        else:
            rules.update(
                {"text-style": "$block-cursor-blurred-text-style", "color": "$block-cursor-blurred-foreground"}
            )
    elif kind == "selcur" and node.comp is not None and state.focused == node.comp.id:
        comp = node.comp
        if not (isinstance(comp, K.Select) and comp.expanded):  # an open choice's focus is its overlay's
            compact = isinstance(comp, K.Select) and comp.compact  # `border: none !important`
            rules.update({"border": "none" if compact else "tall $border", "background-tint": TINT})
    elif kind == "sellabel" and isinstance(node.comp, K.Select) and node.comp.value != K.BLANK:
        looks = {k: v for k, v in node.comp.parts.get("label-value", {}).items() if k in L.LOOK_KEYS}
        rules.update({"color": "$foreground"} | looks)  # SelectCurrent.-has-value Static#label
    elif kind == "overlay" and focus:
        compact = node.comp is not None and L.COMPACT_CLASS in node.comp.classes.split()
        rules.update({"background-tint": TINT, "border": "none" if compact else "tall $border"})


# ============================================================================ drawing


def draw(layout: L.Layout, state: DrawState, program: Program | None = None) -> Grid:  # noqa: ARG001  for later waves
    """The cells of `layout` drawn with `state` (the dialog's backdrop over `state.beneath` when it's a modal)."""
    cols, rows = layout.size
    grid = Grid(cols, rows)
    state.focus_path = focus_path(layout.root, state)
    state.rules = {}
    parents: dict[int, L.Node] = {}
    for n in layout.root.walk():
        for c in n.children:
            parents[id(c)] = n
    styled: dict[int, Styled] = {}  # each node's colours, composed once over its parent's

    def styled_of(node: L.Node) -> Styled:
        if (got := styled.get(id(node))) is None:
            up = parents.get(id(node))
            got = styled[id(node)] = Styled([node], state, None if up is None else styled_of(up))
        return got

    screen = L.Rect(0, 0, cols, rows)
    for lay in layout.laid:
        seen = lay.region.intersection(screen if lay.clip is None else lay.clip.intersection(screen))
        if not (seen.width and seen.height) and lay.node.kind not in {"screen", "modal"}:
            continue  # scrolled out of its pane or off the screen: nothing of it shows (every draw is clipped)
        # an overlay is composed over the choice it opens from
        st = styled_of(lay.node) if lay.over is None else Styled([lay.node], state, styled_of(lay.over))
        draw_node(grid, lay, st, state)
    draw_toasts(grid, state)
    draw_tooltip(grid, layout, state)
    return grid


def draw_node(grid: Grid, lay: L.Laid, st: Styled, state: DrawState) -> None:  # noqa: PLR0912  one case per widget kind
    """One laid-out node: its background, border and what it shows."""
    node = lay.node
    clip = lay.clip
    if node.kind == "modal":
        draw_backdrop(grid, st, state)
        return
    if node.kind == "screen":
        grid.fill(lay.region, st.plain.cell(" "), clip)
        return
    if node.kind == "header":
        draw_header(grid, lay, st, state)
        return
    if node.kind == "footer":
        draw_footer(grid, lay, st, state)
        return
    if st.rules.get("background") is not None or node.kind in {
        "static",
        "button",
        "options",
        "selection",
        "input",
        "map",
        "log",
        "tree",
        "checkbox",
        "code",
        "overlay",
        "tabbar",
        "ctitle",
        "sellabel",
        "selarrow",
        "native",
    }:
        grid.fill(lay.region, st.plain.cell(" "), clip)
    draw_border(grid, lay, st, state)
    kind = node.kind
    if (drawer := EDITOR_DRAWERS.get(kind)) is not None:
        drawer(grid, lay, st, state, clip)
    elif kind == "static":
        draw_static(grid, lay, st, clip)
    elif kind == "button":
        draw_button(grid, lay, st, clip)
    elif kind in {"options", "selection"}:
        draw_options(grid, lay, st, state, clip)
    elif kind == "input":
        draw_input(grid, lay, st, state, clip)
    elif kind == "map":
        draw_map(grid, lay, st, clip)
    elif kind == "log":
        draw_log(grid, lay, st, state, clip)
    if lay.scrollbar is not None and kind != "overlay":
        draw_scrollbar(grid, lay, state.scroll.get(node.name or "", 0), clip)


def draw_backdrop(grid: Grid, st: Styled, state: DrawState) -> None:
    """A dialog's screen: the screen beneath, each cell's colours blended toward the dialog's background."""
    rules = st.rules
    over = Colour.parse(rules.get("background", "$background 60%"))
    beneath = state.beneath or Grid(grid.cols, grid.rows)
    blended: dict[str, str] = {}  # each colour of the screen beneath, blended (a screen holds a few dozen)

    def blend(colour: str) -> str:
        if (out := blended.get(colour)) is None:
            out = blended[colour] = (Colour.parse(colour) + over).hex
        return out

    for y in range(min(grid.rows, beneath.rows)):
        row, under = grid.cells[y], beneath.cells[y]
        for x in range(min(grid.cols, beneath.cols)):
            c = under[x]
            row[x] = Cell(c.char, blend(c.fg), blend(c.bg), c.flags)


def border_look(edge: tuple[str, str], st: Styled, location: int) -> Look:
    """The look of a border character: its colour over the widget's (0) or the parent's (1) background, or reversed."""
    _kind, colour_text = edge
    colour = Colour.parse(colour_text) if colour_text else st.colour
    inner_fg = st.background + colour
    outer_fg = st.parent_background + colour
    if location == 0:
        return Look(inner_fg, st.background)
    if location == 1:
        return Look(outer_fg, st.parent_background)
    if location == 2:  # noqa: PLR2004  Style(outer.background, inner.foreground, reverse=True), as drawn
        return Look(st.parent_background, inner_fg)
    return Look(st.background, outer_fg)


def draw_border(grid: Grid, lay: L.Laid, st: Styled, state: DrawState) -> None:  # noqa: ARG001, PLR0912
    """A node's border (each edge as its type draws it) and a pane's title in the top edge."""
    borders = L.Styles(st.rules).borders
    if not any(borders.values()):
        return
    r = lay.region
    if r.width <= 0 or r.height <= 0:
        return
    clip = lay.clip
    top, right, bottom, left = (borders[e] for e in L.EDGES)

    made: dict[tuple, Cell] = {}

    def char(edge: tuple[str, str], row: int, col: int) -> Cell:
        if (key := (edge, row, col)) not in made:
            kind = edge[0] if edge[0] in BORDER_CHARS else "round"
            ch = BORDER_CHARS[kind][row][col]
            loc = BORDER_LOCATIONS[kind][row][col]
            made[key] = border_look(edge, st, loc).cell(ch)
        return made[key]

    if top is not None:
        cells: list[Cell] = []
        for x in range(r.width):
            if x == 0 and left is not None:
                cells.append(char(top, 0, 0))  # type: ignore[arg-type]
            elif x == r.width - 1 and right is not None:
                cells.append(char(top, 0, 2))  # type: ignore[arg-type]
            else:
                cells.append(char(top, 0, 1))  # type: ignore[arg-type]
        title = lay.node.pane.border_title if lay.node.pane is not None else ""
        if title:
            cells = with_title(cells, title, border_look(top, st, 0), left is not None, right is not None)
        grid.write(r.x, r.y, cells, clip)
    if (bottom is not None and r.height > 1) or (bottom is not None and top is None):
        cells = []
        for x in range(r.width):
            if x == 0 and left is not None:
                cells.append(char(bottom, 2, 0))  # type: ignore[arg-type]
            elif x == r.width - 1 and right is not None:
                cells.append(char(bottom, 2, 2))  # type: ignore[arg-type]
            else:
                cells.append(char(bottom, 2, 1))  # type: ignore[arg-type]
        subtitle = lay.node.pane.subtitle if lay.node.pane is not None else ""
        if subtitle:  # the border's subtitle, on the right (border-subtitle-align: right)
            look = border_look(bottom, st, 0)
            cells = with_title(cells, subtitle, look, left is not None, right is not None, align="right")
        grid.write(r.x, r.bottom - 1, cells, clip)
    first = r.y + (1 if top is not None else 0)
    last = r.bottom - (1 if bottom is not None else 0)
    for y in range(first, last):
        if left is not None:
            grid.put(r.x, y, char(left, 1, 0), clip)  # type: ignore[arg-type]
        if right is not None:
            grid.put(r.right - 1, y, char(right, 1, 2), clip)  # type: ignore[arg-type]


def with_title(  # noqa: PLR0917  textual._border.render_row()'s arguments
    edge: list[Cell],
    title: str,
    look: Look,
    left: bool,  # noqa: FBT001  render_row()'s corners
    right: bool,  # noqa: FBT001  render_row()'s corners
    align: str = "left",
) -> list[Cell]:
    """An edge with the title after its first line character, or before its last (`align` right; render_row())."""
    width = len(edge)
    corners = int(left) + int(right)
    reserved = 2 * corners
    if not title or width <= reserved:
        return edge
    label = Text(title)
    room = width - reserved
    if label.cell_len > room:
        label.truncate(room, overflow="ellipsis")
    plain = label.plain
    if left:
        plain = " " + plain
    if right:
        plain += " "
    space = max(0, width - corners - len(plain))
    if not space:
        return edge[:1] + [look.cell(c) for c in plain][: width - corners] + edge[-1:]
    start = 1 if left else 0
    if align == "right":
        end = width - (1 if right else 0) - 1
        return edge[: end - len(plain)] + [look.cell(c) for c in plain] + edge[end:]
    return edge[: start + 1] + [look.cell(c) for c in plain] + edge[start + 1 + len(plain) :]


def draw_static(grid: Grid, lay: L.Laid, st: Styled, clip: L.Rect | None) -> None:
    """A Static: its text wrapped to its width, aligned (`text-align`), in its look."""
    comp = lay.node.comp
    if not isinstance(comp, K.Static):
        return
    c = lay.content
    wraps = lay.node.styles.wraps
    lines = L.wrap(L.as_text(comp.text), c.width, wraps=wraps)
    if not wraps and st.rules.get("text-overflow") == "ellipsis":
        lines = [ellipsised(line, c.width) for line in lines]
    horizontal, vertical = content_align(st.rules)
    align = st.rules.get("text-align", horizontal if horizontal in {"center", "right"} else "left")  # content-align
    look = st.look
    inner = c if clip is None else c.intersection(clip)
    room = max(0, c.height - len(lines))
    top = {"middle": room // 2, "bottom": room}.get(vertical, 0)
    for i, line in enumerate(lines[: c.height]):
        grid.write(c.x, c.y + top + i, text_cells(line, look, c.width, align, css_base=True), inner)


def ellipsised(line: Text, width: int) -> Text:
    """A line longer than `width` cut to it with "…" at its end (`text-overflow: ellipsis`)."""
    if line.cell_len <= width:
        return line
    out = line.copy()
    out.truncate(width, overflow="ellipsis")
    return out


def draw_log(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """A Log as RichLog draws it: its lines from the scroll offset, a selection's cells on the selection colour."""
    comp = lay.node.comp
    if not isinstance(comp, K.Log):
        return
    c = lay.content
    lines = L.log_lines(comp, c.width)
    top = state.scroll.get(lay.node.name or "", 0)
    look = st.look
    inner = c if clip is None else c.intersection(clip)
    chosen = state.selections.get(lay.node.name or "")
    pick = Colour.parse("$background") + Colour.parse("$screen-selection-background")
    for i, line in enumerate(lines[top : top + c.height]):
        cells = text_cells(line, look, max(c.width, line.cell_len))
        if chosen is not None and (span := BH.selection_span(*chosen, top + i, line.cell_len)) is not None:
            for x in range(*span):
                cells[x] = cells[x]._replace(bg=pick.hex)
        grid.write(c.x, c.y + i, cells[: c.width], inner)


def follow_logs(layout: L.Layout, screen: ScreenState) -> None:
    """Each log scrolled to its end when lines came that its `follow` follows, its offset kept within its lines.

    RichLog.write()'s scroll_end: a host calls it before drawing (the first draw starts a log at its end).
    """
    for lay in layout.laid:
        comp, name = lay.node.comp, lay.node.name
        if not isinstance(comp, K.Log) or name is None:
            continue
        most = max(0, lay.virtual_height - lay.content.height)
        offset = screen.scroll.get(name, 0)
        seen = screen.logs.get(name)
        if seen is None or comp.buffer.written != seen[0]:
            follow = BH.log_follow(comp.follow, was_at_bottom=seen is not None and seen[1], first_draw=seen is None)
            if follow:
                offset = most
        offset = max(0, min(offset, most))
        screen.scroll[name] = offset
        screen.logs[name] = (comp.buffer.written, offset >= most)


def draw_map(grid: Grid, lay: L.Laid, st: Styled, clip: L.Rect | None) -> None:
    """A Map as MapView (a Static) shows it: its text's lines from its offset (the padding), none wrapped."""
    comp = lay.node.comp
    if not isinstance(comp, K.Map):
        return
    c = lay.content
    inner = c if clip is None else c.intersection(clip)
    ox, oy = comp.offset
    for i, line in enumerate(L.as_text(comp.text).split("\n", allow_blank=True)):
        if oy + i >= c.height:
            break
        grid.write(c.x + ox, c.y + oy + i, text_cells(line, st.look), inner)


def tooltip_box(text: str, mouse: tuple[int, int], size: tuple[int, int]) -> tuple[L.Rect, list[Text]]:
    """Where Textual's Tooltip goes for the mouse at `mouse` on a screen of `size`, and its text's lines.

    Under the mouse (margin 1 0), half its width to the left (offset-x: -50%), kept on the screen (constrain: inside
    inflect: above the mouse when it doesn't fit below).
    """
    lines = L.wrap(L.as_text(text), TOOLTIP_MAX - 2 * TOOLTIP_PAD)
    width = min(TOOLTIP_MAX, max((ln.cell_len for ln in lines), default=0) + 2 * TOOLTIP_PAD)
    height = len(lines) + 2
    cols, rows = size
    x, y = mouse[0] + round(-0.5 * width), mouse[1] + 1
    if y + height + 1 > rows:  # inflect: the margin's room under it is off the screen
        y -= height + 1
    x = max(min(x, cols - width), 0)
    y = max(min(y, rows - 1 - height), 1)  # inside the screen less the margin
    return L.Rect(x, y, width, height), lines


def tooltip_at(
    layout: L.Layout, mouse: tuple[int, int] | None, size: tuple[int, int], scroll: dict[str, int] | None = None
) -> tuple[L.Rect, list[Text]] | None:
    """The tooltip under `mouse` (the topmost component's there that has one, a map's for its cell, a row's).

    A list whose options carry tooltips shows the hovered row's (none off the rows: PeopleList's
    watch__mouse_hovering_over()). `scroll`: the lists' offsets. Its rectangle and lines; None: none shows.
    """
    if mouse is None:
        return None
    for lay in layout.at(*mouse):
        comp = lay.node.comp
        if isinstance(comp, K.OptionList) and any(o.tooltip for o in comp.options):
            tip = option_tooltip(lay, mouse, (scroll or {}).get(lay.node.name or "", 0))
            return None if tip is None else tooltip_box(tip, mouse, size)
        if comp is not None and comp.tooltip:
            return tooltip_box(comp.tooltip, mouse, size)
    return None


def option_tooltip(lay: L.Laid, mouse: tuple[int, int], offset: int) -> str | None:
    """The tooltip of the option of list `lay` under `mouse` (its list scrolled `offset` lines), or None."""
    comp = lay.node.comp
    if not isinstance(comp, K.OptionList) or not lay.content.contains(*mouse):
        return None
    rows = option_rows(lay.node, lay.content.width)
    at = mouse[1] - lay.content.y + offset
    return comp.options[rows[at][0]].tooltip if 0 <= at < len(rows) else None


def draw_tooltip(grid: Grid, layout: L.Layout, state: DrawState) -> L.Rect | None:
    """The tooltip of the map under the mouse (a Map's `tooltip`), over everything; its rectangle (None: none)."""
    tip = tooltip_at(layout, state.mouse, (grid.cols, grid.rows), state.scroll)
    if tip is None:
        return None
    box, lines = tip
    back = Colour.parse("$background") + Colour.parse("$panel")
    look = Look(back + Colour.parse("$foreground"), back)
    for i in range(box.height):
        row = [look.cell(" ")] * box.width
        if 1 <= i <= len(lines):
            pad = [look.cell(" ")] * TOOLTIP_PAD
            row = [*pad, *text_cells(lines[i - 1], look, box.width - 2 * TOOLTIP_PAD), *pad]
        grid.write(box.x, box.y + i, row)
    return box


def content_align(rules: dict[str, str], default: str = "left top") -> tuple[str, str]:
    """A widget's `content-align` as (horizontal, vertical)."""
    h, _, v = rules.get("content-align", default).partition(" ")
    return h, v or "top"


BUTTON_PAD = 2  # a button's label is padded by a cell each side


def draw_button(grid: Grid, lay: L.Laid, st: Styled, clip: L.Rect | None) -> None:
    """A Button: its label, padded by a cell each side, centred in its content (bold; reversed when focused)."""
    comp = lay.node.comp
    if not isinstance(comp, K.Button):
        return
    c = lay.content
    if c.height <= 0:
        return
    label = f" {comp.label} "
    if len(label) > c.width >= BUTTON_PAD:  # too long: the label cut inside its padding (Button's own)
        label = f" {comp.label[: c.width - BUTTON_PAD]} "
    look = st.look
    _, vertical = content_align(st.rules, "center middle")
    y = c.y + {"top": 0, "bottom": c.height - 1}.get(vertical, (c.height - 1) // 2)
    pad = max(0, c.width - len(label))
    left = {"left": 0, "right": pad}.get(st.rules.get("text-align", "center"), pad // 2)
    cells = [st.plain.cell(" ")] * left + [look.cell(ch) for ch in label][: c.width]
    cells += [st.plain.cell(" ")] * (c.width - len(cells))
    grid.write(c.x, y, cells, clip)


def option_look(st: Styled, state: DrawState, node: L.Node, index: int, option: K.Option) -> Look:
    """The look of option `index`: highlighted (focused or not), hovered, disabled, or plain."""
    comp = node.comp
    base = st.plain
    if not isinstance(comp, K.OptionList):
        return base
    if index == comp.highlighted:
        if has_focus(node, state):
            fg = Colour.parse("$block-cursor-foreground")
            bg = st.background + Colour.parse("$block-cursor-background")
            flags, _ = text_style_flags(variables()["block-cursor-text-style"])
            return Look(bg + fg if not fg.auto else bg + bg.contrast(fg.a), bg, flags)
        bg = st.background + Colour.parse("$block-cursor-blurred-background")
        fg = Colour.parse("$foreground")
        return Look(bg + fg, bg, 0)
    if state.hover == (node.name, index):
        bg = st.background + Colour.parse("$block-hover-background")
        return Look(bg + st.colour, bg, 0)
    if option.disabled:
        fg = Colour.parse("$text-disabled")
        return Look(st.background + (st.background.contrast(fg.a) if fg.auto else fg), st.background, 0)
    return base


def option_rows(node: L.Node, width: int) -> list[tuple[int, Text]]:
    """Every line of the list: (option index, the line's text) at a content `width`."""
    comp = node.comp
    out: list[tuple[int, Text]] = []
    if not isinstance(comp, K.OptionList):
        return out
    for i, o in enumerate(comp.options):
        out.extend((i, line) for line in node.option_lines(o, width))
    return out


def draw_options(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """An option or selection list's visible lines, from its scroll offset."""
    node = lay.node
    comp = node.comp
    if not isinstance(comp, K.OptionList):
        return
    c = lay.content
    inner = c if clip is None else c.intersection(clip)
    rows = option_rows(node, c.width)
    offset = state.scroll.get(node.name or "", 0)
    gutter = node.left_gutter
    for y in range(c.height):
        at = offset + y
        if at >= len(rows):
            break
        index, line = rows[at]
        option = comp.options[index]
        room = c.width - gutter
        cut = "ellipsis" in (st.rules.get("text-overflow"), getattr(option.label, "overflow", None))
        if cut and line.cell_len > room:
            line = ellipsised(line, room)  # an option cut short (`text-overflow`, or the label's own overflow)
        look = option_look(st, state, node, index, option)
        cells = text_cells(line, look, c.width - gutter)
        if gutter and isinstance(comp, K.SelectionList):
            first = at == 0 or rows[at - 1][0] != index
            on = option.id in comp.selected
            box = "[x]" if on else "[ ]"
            box_look = Look(look.fg, look.bg, (look.flags | BOLD) if on else (look.flags & ~BOLD))
            lead = [box_look.cell(ch) for ch in box] if first else [look.cell(" ")] * TICK_BOX
            cells = [*lead, look.cell(" "), *cells]
        grid.write(c.x, c.y + y, cells, inner)


def draw_input(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """A text field: its value (or the placeholder, muted), the cursor's cell reversed when it has the focus."""
    comp = lay.node.comp
    if not isinstance(comp, K.Input):
        return
    c = lay.content
    if c.height <= 0:
        return
    y = c.y + (c.height - 1) // 2
    look = st.look
    focus = has_focus(lay.node, state)
    selected = bool(comp.value) and state.field_selected == lay.node.name
    rest = comp.suggestion[len(comp.value) :] if focus and not selected else ""
    if comp.value:
        cells = text_cells(Text(comp.value), look)
        if rest:  # Input's suggestion: its rest after the value, in `input--suggestion`'s colour
            cells += text_cells(Text(rest), composed(st, {"color": "$text-disabled"}, st.look))
        cells = (cells + [look.cell(" ")] * c.width)[: c.width]
    else:
        ph = composed(st, {"color": "$text-disabled"} | comp.parts.get("placeholder", {}), st.look)
        first = L.wrap(Text(comp.placeholder), c.width + 1)[0] if comp.placeholder else Text("")  # Input's width + 1
        cells = text_cells(first, ph, c.width)
    if focus:
        if selected:  # Input's selection, under its cursor
            sel = composed(st, {"background": "$input-selection-background", "color": "$input-selection-foreground"})
            for i in range(min(len(comp.value), c.width)):
                cells[i] = sel.cell(cells[i].char)
        at = min(len(comp.value), c.width - 1)
        flags = 0 if comp.value else cells[at].flags  # on the placeholder, its style stays under the cursor
        cur = Look(Colour.parse("$input-cursor-foreground"), Colour.parse("$input-cursor-background"), flags)
        cells[at] = cur.cell(cells[at].char)
    grid.write(c.x, y, cells, clip)


# ============================================================================ the editor's widgets


def composed(st: Styled, rules: dict[str, str], base: Look | None = None) -> Look:
    """The look of a component part styled by `rules` (its colour, background, text style) over `base` (st's)."""
    base = base or st.plain
    bg = base.bg
    if (text := rules.get("background")) is not None:
        b = Colour.parse(text)
        bg = bg + b
    colour = None
    if (text := rules.get("color")) is not None:
        c = Colour.parse(text)
        colour = bg.contrast(c.a) if c.auto else c
    fg = bg + colour if colour is not None else (bg + st.colour if "background" in rules else base.fg)
    flags = base.flags
    if (text := rules.get("text-style")) is not None:
        flags, reverse = text_style_flags(resolve_css(text))
        if reverse:
            fg, bg = bg, fg
    return Look(fg, bg, flags)


def tree_guides(tree: K.Tree) -> list[tuple[K.TreeNode, list[tuple[str, bool]]]]:
    """Each shown line: its node, and its guides as (text, drawn in the selected style) (Tree._render_line)."""
    out: list[tuple[K.TreeNode, list[tuple[str, bool]]]] = []
    space, vertical, terminator, cross = "    ", "│   ", "└── ", "├── "

    def visit(nodes: tuple[K.TreeNode, ...], path: list[tuple[K.TreeNode, bool]]) -> None:
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            full = [*path, (n, last)]
            selected = full[0][0].id == tree.cursor
            style = False  # the guide style in force: selected once a node above was the cursor's
            guides: list[tuple[str, bool]] = []
            for node, node_last in full[1:]:
                style = style or selected
                if node is not n:
                    guides.append((space if node_last else vertical, style))
                selected = selected or node.id == tree.cursor
            if len(full) > 1:
                guides.append((terminator if last else cross, style))
            out.append((n, guides))
            if n.expanded and n.can_expand:
                visit(n.children, full)

    visit(tree.nodes, [])
    return out


def draw_tree(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """A Tree: each shown line's guides, its open / closed icon and its label, the cursor's line highlighted."""
    comp = lay.node.comp
    if not isinstance(comp, K.Tree):
        return
    c = lay.content
    inner = c if clip is None else c.intersection(clip)
    focus = has_focus(lay.node, state)
    line_look = st.look
    guide = Look(st.background + Colour.parse("$surface-lighten-3" if focus else "$surface-lighten-2"), st.background)
    chosen = Look(st.background + Colour.parse("$block-cursor-background"), st.background) if focus else guide
    if focus:
        cursor_bg = st.background + Colour.parse("$block-cursor-background")
        fg = Colour.parse("$block-cursor-foreground")
        cursor_fg = cursor_bg + (cursor_bg.contrast(fg.a) if fg.auto else fg)
        cursor_style = Style(color=cursor_fg.hex, bgcolor=cursor_bg.hex, bold=True)
    else:
        cursor_bg = st.background + Colour.parse("$block-cursor-blurred-background")
        cursor_style = Style(color=(cursor_bg + st.colour).hex, bgcolor=cursor_bg.hex)
    offset = state.scroll.get(lay.node.name or "", 0)
    lines = tree_guides(comp)
    for y in range(c.height):
        at = offset + y
        if at >= len(lines):
            break
        node, guides = lines[at]
        cells: list[Cell] = []
        for text, selected in guides:
            cells += [(chosen if selected else guide).cell(ch) for ch in text]
        if node.can_expand:
            cells += [line_look.cell(ch) for ch in ("▼ " if node.expanded else "▶ ")]
        label = L.as_text(node.label).copy()
        if node.id == comp.cursor:
            label.stylize(cursor_style)
        cells += text_cells(label, line_look)
        cells += [line_look.cell(" ")] * max(0, c.width - len(cells))
        grid.write(c.x, c.y + y, cells[: c.width], inner)


def draw_tabbar(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """A tab bar (ContentTabs): each tab's label padded a cell each side, the underline under the active one."""
    comp = lay.node.comp
    if not isinstance(comp, K.Tabs):
        return
    r = lay.region
    focus = has_focus(lay.node, state)
    back = st.background
    cells: list[Cell] = []
    span = (0, 0)
    for p in comp.panes:
        active = p.id == comp.active_id
        if active and focus:
            bg = back + Colour.parse("$block-cursor-background")
            fg = Colour.parse("$block-cursor-foreground")
            flags, _ = text_style_flags(variables()["block-cursor-text-style"])
            look = Look(bg + (bg.contrast(fg.a) if fg.auto else fg), bg, flags)
        else:
            look = Look(back + Colour.parse("$foreground" if active else "$foreground 50%"), back)
        if active:
            span = (len(cells) + 1, len(cells) + 1 + Text(p.label).cell_len)
        cells += [look.cell(ch) for ch in f" {p.label} "]
    plain = st.plain
    cells += [plain.cell(" ")] * max(0, r.width - len(cells))
    grid.write(r.x, r.y, cells[: r.width], clip)
    if r.height > 1:
        bar = Colour.parse("$foreground 30%" if focus else "$foreground 10%")
        dim = Look(back + bar, back)
        lit = Look(back + Colour.parse("$block-cursor-background"), back)
        grid.write(r.x, r.y + 1, [c.cell(ch) for c, ch in underline(span, r.width, dim, lit)], clip)


def underline(span: tuple[int, int], width: int, dim: Look, lit: Look) -> list[tuple[Look, str]]:
    """The Underline's bar of `width` with `span` lit (textual.renderables.bar.Bar for whole-cell ends)."""
    start, end = max(0, span[0]), min(span[1], width)
    if start == end == 0 or end < 0 or start > end:
        return [(dim, "━")] * width
    out = [(dim, "━")] * int(start - 0.5)
    if start > 0:
        out.append((dim, "╸"))
    out += [(lit, "━")] * (end - start)
    if end - width != 0:
        out.append((dim, "╺"))
    out += [(dim, "━")] * (width - end - 1)
    return out


def draw_part_text(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:  # noqa: ARG001  the drawers' signature
    """A section's title, a choice's label or arrow, a native slot's text: drawn as a Static draws its text."""
    node, comp = lay.node, lay.node.comp
    text: Text | str = ""
    if node.kind == "ctitle" and isinstance(comp, K.Collapsible):
        text = Text(f"{'▶' if comp.collapsed else '▼'} {comp.title}")
    elif node.kind == "sellabel" and isinstance(comp, K.Select):
        text = Text(comp.label)
    elif node.kind == "selarrow" and isinstance(comp, K.Select):
        text = Text("▲" if comp.expanded else "▼")
    elif node.kind == "native" and isinstance(comp, K.Native):
        text = comp.text
    c = lay.content
    inner = c if clip is None else c.intersection(clip)
    for i, line in enumerate(L.wrap(L.as_text(text), c.width)[: c.height]):
        grid.write(c.x, c.y + i, text_cells(line, st.look, c.width), inner)


def draw_checkbox(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """A tick box (the editor's Tick): `[x]` / `[ ]` in the button's look, then ` label ` in the label's."""
    comp = lay.node.comp
    if not isinstance(comp, K.Checkbox):
        return
    on = comp.value
    parts = comp.parts
    button = {"color": "$text-success" if on else "$panel-darken-2", "background": "$panel"}
    button |= parts.get("button", {}) | (parts.get("button-on", {}) if on else {})
    label: dict[str, str] = {}
    if has_focus(lay.node, state):
        label = {
            "color": "$block-cursor-foreground",
            "background": "$block-cursor-background",
            "text-style": "$block-cursor-text-style",
        }
    label |= parts.get("label", {})  # an app's rules beat a widget's default CSS, its :focus rules too
    if on:
        label |= parts.get("label-on", {})
    cells = [composed(st, button).cell(ch) for ch in ("[x]" if on else "[ ]")]
    look = composed(st, label)
    cells += [look.cell(ch) for ch in f" {comp.label} "]  # the label padded a cell each side, even an empty one
    c = lay.content
    if len(cells) > c.width:  # text-overflow: ellipsis
        cells = [*cells[: max(0, c.width - 1)], cells[min(len(cells), c.width) - 1]._replace(char="…")]
    grid.write(c.x, c.y, cells[: c.width], clip if clip is None else c.intersection(clip))


WRAP_CHUNK = re.compile(r"\S+\s*|\s+")  # a word and the whitespace after it (Textual's _wrap.chunks())


def wrap_width(width: int) -> int:
    """The width a soft-wrapped TextArea `width` cells wide wraps at: one cell is kept for the cursor."""
    return max(0, width - 1)


def wrap_breaks(line: str, width: int) -> list[int]:
    """Where Textual's soft-wrapped TextArea breaks `line` at `width` cells (compute_wrap_offsets(), no tabs).

    A word with its trailing whitespace goes to the next line when it doesn't fit what is left; a word wider than
    the width is folded at the characters.
    """
    breaks: list[int] = []
    offset = 0
    for m in WRAP_CHUNK.finditer(line):
        start, chunk = m.start(), m.group(0)
        w = cell_len(chunk)
        if width - offset >= w:
            offset += w
        elif w > width:  # folded: a line per `width` cells
            rows: list[str] = [""]
            total = 0
            for ch in chunk:
                cw = cell_len(ch)
                if total + cw > width:
                    rows.append(ch)
                    total = cw
                else:
                    rows[-1] += ch
                    total += cw
            for i, row in enumerate(rows):
                if start:
                    breaks.append(start)
                if i == len(rows) - 1:
                    offset = cell_len(row)
                else:
                    start += len(row)
        elif offset and start:
            breaks.append(start)
            offset = w
    return breaks


def wrapped_lines(text: str, width: int) -> list[str]:
    """`text`'s visual lines in a soft-wrapped TextArea whose lines wrap at `width` (`wrap_breaks()`)."""
    out: list[str] = []
    for line in text.split("\n"):
        cuts = [0, *(wrap_breaks(line, width) if width else []), len(line)]
        out += [line[a:b] for a, b in itertools.pairwise(cuts)] or [""]
    return out


def draw_code(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:  # noqa: ARG001
    """A code editor's text, a line per row, wrapped as Textual wraps it when soft-wrapped (the client draws its own)."""
    comp = lay.node.comp
    if not isinstance(comp, K.CodeEditor):
        return
    c = lay.content
    inner = c if clip is None else c.intersection(clip)
    cursor_line = Look(st.look.fg, st.background + Colour.parse("$boost"), st.look.flags)  # text-area--cursor-line
    lines = wrapped_lines(comp.text, wrap_width(c.width)) if comp.soft_wrap else comp.text.split("\n")
    first = len(wrapped_lines(comp.text.split("\n")[0], wrap_width(c.width))) if comp.soft_wrap else 1
    for i, line in enumerate(lines[: c.height]):
        grid.write(c.x, c.y + i, text_cells(Text(line), cursor_line if i < first else st.look, c.width), inner)


def draw_overlay(grid: Grid, lay: L.Laid, st: Styled, state: DrawState, clip: L.Rect | None) -> None:
    """An open choice's overlay: its options (the prompt dim), each padded a cell each side, the highlight shown."""
    comp = lay.node.comp
    if not isinstance(comp, K.OptionList):
        return
    highlighted = state.highlights.get(comp.id or "")
    c = lay.content
    offset = 0 if highlighted is None else max(0, highlighted - c.height + 1)
    listing = K.OptionList(options=comp.options, highlighted=highlighted, id=comp.id, classes=comp.classes)
    rows = option_rows(lay.node, c.width)
    pad = L.overlay_pad(lay.node)
    for y in range(c.height):
        at = offset + y
        if at >= len(rows):
            break
        index, line = rows[at]
        look = option_look(
            st, state, L.Node("overlay", listing, lay.node.styles, part="overlay"), index, listing.options[index]
        )
        text = Text(line.plain, style="dim") if index == 0 and comp.options[0].id == K.BLANK else line
        side = [look.cell(" ")] * pad
        grid.write(c.x, c.y + y, [*side, *text_cells(text, look, c.width - 2 * pad), *side], clip)
    if lay.scrollbar is not None:
        draw_scrollbar(grid, lay, offset, clip)


def editor_hit(layout: L.Layout, scroll: dict[str, int], x: int, y: int) -> tuple[str, str | None] | None:  # noqa: PLR0911  one answer per widget
    """What a click at (x, y) is on, when the topmost thing there is one of the editor's widgets.

    (The component's id, the option): a tree's node id (`>` before it: its arrow), a tab bar's pane id, an open
    choice's overlay option; None for the option on a section's title, a choice, a tick box. None: not one of them.
    """
    for lay in layout.at(x, y):
        node, comp = lay.node, lay.node.comp
        if comp is None or comp.id is None or node.kind in {"screen", "modal"}:
            continue
        if node.kind == "overlay" and isinstance(comp, K.OptionList):
            rows = option_rows(node, lay.content.width)
            at = y - lay.content.y
            inside = lay.content.contains(x, y) and 0 <= at < len(rows)
            return comp.id, comp.options[rows[at][0]].id if inside else None
        if node.kind == "tree" and isinstance(comp, K.Tree):
            at = y - lay.content.y + scroll.get(comp.id, 0)
            depths = L.tree_depths(comp)
            if not lay.content.contains(x, y) or not 0 <= at < len(depths):
                return comp.id, None
            tnode, depth = depths[at]
            col = x - lay.content.x - depth * L.TREE_GUIDE
            return comp.id, (">" if tnode.can_expand and 0 <= col < L.TREE_ICON else "") + tnode.id
        if node.kind == "tabbar" and isinstance(comp, K.Tabs):
            col = x - lay.region.x
            for p in comp.panes:
                width = Text(p.label).cell_len + 2
                if y == lay.region.y and 0 <= col < width:
                    return comp.id, p.id
                col -= width
            return comp.id, None
        if node.kind in {"ctitle", "selcur", "sellabel", "selarrow", "checkbox"}:
            return comp.id, None
        if node.kind not in {"tabbed", "switcher", "tabpane", "contents", "collapsible", "select"}:
            return None
    return None


EDITOR_DRAWERS = {
    "tree": draw_tree,
    "tabbar": draw_tabbar,
    "ctitle": draw_part_text,
    "sellabel": draw_part_text,
    "selarrow": draw_part_text,
    "native": draw_part_text,
    "checkbox": draw_checkbox,
    "code": draw_code,
    "overlay": draw_overlay,
}


def draw_scrollbar(grid: Grid, lay: L.Laid, offset: int, clip: L.Rect | None) -> None:
    """A vertical scrollbar as Textual's ScrollBarRender draws it (the thumb's ends in eighths)."""
    bar = lay.scrollbar
    if bar is None:
        return
    size = bar.height
    window = lay.content.height
    virtual = max(lay.virtual_height, window)  # Widget.window_virtual_size: a log shorter than its window has no thumb
    back = Colour.parse("$scrollbar-background")
    thumb = Colour.parse("$scrollbar")
    cells = [Look(thumb, back).cell(" ")] * size
    if window and size and virtual and size != virtual:
        ratio = virtual / size
        thumb_size = max(1, window / ratio)
        position = (size - thumb_size) * (offset / (virtual - window)) if virtual > window else 0
        n = len(VERTICAL_BARS)
        start = int(position * n)
        end = start + math.ceil(thumb_size * n)
        start_index, start_bar = divmod(max(0, start), n)
        end_index, end_bar = divmod(max(0, end), n)
        for i in range(start_index, min(end_index, size)):
            cells[i] = Look(back, thumb).cell(" ")
        if start_index < size and (ch := VERTICAL_BARS[n - 1 - start_bar]) != " ":
            cells[start_index] = Look(thumb, back).cell(ch)
        if end_index < size and (ch := VERTICAL_BARS[n - 1 - end_bar]) != " ":
            cells[end_index] = Look(back, thumb).cell(ch)
    for i, cell in enumerate(cells):
        for x in range(bar.x, bar.right):
            grid.put(x, bar.y + i, cell, clip)


def draw_header(grid: Grid, lay: L.Laid, st: Styled, state: DrawState) -> None:
    """The header: the icon, the title and sub-title centred (the sub-title dimmed), the clock's space."""
    r = lay.region
    look = st.plain
    grid.fill(r, look.cell(" "))
    grid.put(r.x + 1, r.y, look.cell(HEADER_ICON))
    middle = max(0, r.width - HEADER_ICON_WIDTH - HEADER_CLOCK_WIDTH)
    title = Text(state.title)
    if state.sub_title:
        title.append(" — ", "dim")
        title.append(state.sub_title, "dim")
    if title.cell_len > middle:
        title.truncate(middle, overflow="ellipsis")
    grid.write(r.x + HEADER_ICON_WIDTH, r.y, text_cells(title, look, middle, "center"))


def draw_footer(grid: Grid, lay: L.Laid, st: Styled, state: DrawState) -> None:
    """The footer: each shown key in bold in the key colour, then what it does; the palette key on the right."""
    r = lay.region
    look = st.plain
    grid.fill(r, look.cell(" "))
    key_look = Look(st.background + Colour.parse("$footer-key-foreground"), st.background, BOLD)
    desc_look = Look(st.background + Colour.parse("$footer-description-foreground"), st.background)
    cells: list[Cell] = []
    for key, desc in state.footer_keys:
        cells += [key_look.cell(ch) for ch in f" {key} "]
        cells += [desc_look.cell(ch) for ch in f"{desc} "]
    if state.palette:
        palette = [Look(st.background + Colour.parse("$foreground 20%"), st.background).cell("▏")]
        palette += [key_look.cell(ch) for ch in "^p"] + [desc_look.cell(ch) for ch in " palette"] + [look.cell(" ")]
        room = r.width - len(palette)
        grid.write(r.x, r.y, cells[: max(0, room)])
        grid.write(r.right - len(palette), r.y, palette)
    else:
        grid.write(r.x, r.y, cells[: r.width])


def toast_box(toast: Toast, cols: int) -> tuple[int, list[Text]]:
    """A toast's width and its text's lines (Toast: width 60, at most half its rack, padding 1 1, a left edge)."""
    width = min(TOAST_WIDTH, (cols - TOAST_RACK_BAR) // 2)
    inner = max(1, width - 3)  # the left edge and the padding
    lines = L.wrap(L.as_text(toast.text), inner)
    return width, lines


def draw_toasts(grid: Grid, state: DrawState) -> None:
    """The toasts, the newest lowest, against the screen's bottom right above the footer's row (ToastRack)."""
    if not state.toasts:
        return
    bottom = grid.rows - 1  # ToastRack: margin-bottom 1
    edge_colour = {"information": "$success", "warning": "$warning", "error": "$error"}
    back = Colour.parse("$background") + Colour.parse("$panel-lighten-1")
    fg = back + Colour.parse("$foreground")
    for toast in reversed(state.toasts):
        width, lines = toast_box(toast, grid.cols)
        height = len(lines) + 2
        top = bottom - height
        x = grid.cols - TOAST_RACK_BAR - width
        edge = Colour.parse(edge_colour.get(toast.severity, "$success"))
        look = Look(fg, back)
        for i in range(height):
            y = top + i
            grid.put(x, y, Look(back + edge, back).cell("▌"))
            row = [look.cell(" ")] * (width - 1)
            if 1 <= i <= len(lines):
                row = [look.cell(" "), *text_cells(lines[i - 1], look, width - 3), look.cell(" ")]
            grid.write(x + 1, y, row)
        bottom = top - 1  # margin-top 1 between toasts


# ============================================================================ the footer's keys


MAP_KIND = "map"  # the layout's kind of a kit Map


def footer_keys(
    presenter: Presenter,
    program_bindings: Iterable[KY.Binding],
    focused_kind: str | None,
    view: K.Component | None = None,
) -> list[tuple[str, str]]:
    """The footer's keys as (key shown, description): footer_bindings()' (`view`: the presenter's, when drawn)."""
    return [
        (KY.key_display(b), b.description) for b in footer_bindings(presenter, program_bindings, focused_kind, view)
    ]


def footer_bindings(
    presenter: Presenter,
    program_bindings: Iterable[KY.Binding],
    focused_kind: str | None,
    view: K.Component | None = None,
) -> list[KY.Binding]:
    """The bindings Textual's Footer shows, in its order.

    The focused widget's own keys first (they shadow the screen's, unless the screen's is a priority binding), then
    the screen's, then the app's; the shown ones, one per action.
    """
    chain: list[list[KY.Binding]] = []
    comp = presenter.focused_component()
    open_choice = isinstance(comp, K.Select) and comp.expanded
    if open_choice:  # the open overlay has the focus: SelectOverlay's keys
        chain.append([*(KY.Binding(k, f"_widget_{k}", show=False) for k in LIST_KEYS),
                      KY.Binding("escape", "dismiss", "Dismiss menu")])  # fmt: skip
    elif focused_kind in WIDGET_KEYS:
        chain.append([KY.Binding(k, f"_widget_{k}", show=False) for k in WIDGET_KEYS[focused_kind]])
    if focused_kind == MAP_KIND:  # MapView's own bindings (Go there, Stay, Recentre, Overview)
        from fights.present.map.state import MAP_BINDINGS  # noqa: PLC0415  map.state imports keys, which imports this

        own = comp.bindings if isinstance(comp, K.Map) else ()
        chain.append(KY.merged_bindings(MAP_BINDINGS, own))  # a map's owner's keys over MapView's
    chain.extend(KY.scoped_chain(presenter, view))  # the panes holding the focus, innermost first
    chain.append(list(presenter.BINDINGS))
    chain.append([*program_bindings, *APP_KEYS])
    if presenter.MODAL:
        chain = chain[: 1 + (1 if open_choice or focused_kind in WIDGET_KEYS else 0)]
    active: dict[str, KY.Binding] = {}
    for bindings in chain:
        for b in bindings:
            for key in b.keys:
                if key in active:
                    if b.priority and not active[key].priority:
                        active[key] = b
                else:
                    active[key] = b
    seen: dict[str, KY.Binding] = {}
    for b in active.values():
        if b.show and b.action not in seen:
            seen[b.action] = b
    return list(seen.values())


# ============================================================================ a whole screen


@dataclass
class ScreenState:
    """What a host keeps per presenter for drawing it: the hover and each list's and scroll pane's offset."""

    hover: tuple[str, int | None] | None = None
    scroll: dict[str, int] = field(default_factory=dict)
    mouse: tuple[int, int] | None = None  # the mouse's cell, while it is over the screen
    logs: dict[str, tuple[int, bool]] = field(default_factory=dict)  # each log's texts drawn, and at its bottom then
    selections: dict[str, tuple[tuple[int, int], tuple[int, int]]] = field(default_factory=dict)  # (x, line) ends
    selecting: tuple[str, tuple[int, int], tuple[int, int]] | None = None  # (log, its point, the screen cell) held


def selectable_log(layout: L.Layout, x: int, y: int) -> L.Laid | None:
    """The selectable log whose content holds cell (x, y), topmost, or None."""
    for lay in layout.at(x, y):
        if isinstance(lay.node.comp, K.Log) and lay.node.comp.selectable and lay.content.contains(x, y):
            return lay
        if lay.node.kind not in {"screen", "modal", "vertical", "horizontal", "scroll"}:
            return None
    return None


def log_point(lay: L.Laid, x: int, y: int, screen: ScreenState) -> tuple[int, int]:
    """Screen cell (x, y) as a log's (column, line), the line counted from its first (its scroll added)."""
    c = lay.content
    cx = max(0, min(c.width - 1, x - c.x))
    cy = max(0, min(c.height - 1, y - c.y))
    return cx, cy + screen.scroll.get(lay.node.name or "", 0)


def select_down(layout: L.Layout, screen: ScreenState, x: int, y: int) -> bool:
    """The mouse went down at (x, y): a selection starts there when it is a selectable log's; whether it is."""
    lay = selectable_log(layout, x, y)
    screen.selecting = None if lay is None else (lay.node.name or "", log_point(lay, x, y, screen), (x, y))
    return lay is not None


def select_move(layout: L.Layout, screen: ScreenState, x: int, y: int) -> bool:
    """The mouse moved to (x, y) while held on a log: its selection runs to there; whether it changed."""
    if screen.selecting is None:
        return False
    name, anchor, _ = screen.selecting
    lay = layout.of(name)
    if lay is None:
        return False
    span = (anchor, log_point(lay, x, y, screen))
    if screen.selections.get(name) == span:
        return False
    screen.selections[name] = span
    return True


def select_up(layout: L.Layout, screen: ScreenState, x: int, y: int) -> list:
    """The mouse went up: a drag's text as a TextSelected, a click (no move) clearing the selection there."""
    if screen.selecting is None:
        return []
    name, _, cell = screen.selecting
    screen.selecting = None
    lay = layout.of(name)
    if lay is None or not isinstance(lay.node.comp, K.Log):
        return []
    if cell == (x, y):  # a click: Textual clears the selection
        return [EV.TextSelected(name, "")] if screen.selections.pop(name, None) is not None else []
    span = screen.selections.get(name)
    if span is None:
        return []
    lines = [line.plain for line in L.log_lines(lay.node.comp, lay.content.width)]
    return [EV.TextSelected(name, BH.text_selection(lines, *span))]


def header_titles(view: K.Root, program: Program) -> tuple[str, str]:
    """The header's title and sub-title: the program's, the view's header's sub-title when it gives one."""
    header = next((c for c in K.walk(view) if isinstance(c, K.Header)), None)
    sub = header.sub_title if header is not None and header.sub_title is not None else program.SUB_TITLE
    title = header.title if header is not None and header.title is not None else program.TITLE
    return title, sub


def draw_screen(
    stack: list[Presenter],
    program: Program,
    size: tuple[int, int],
    states: dict[int, ScreenState] | None = None,
    *,
    toasts: list[Toast] | None = None,
    layout: L.Layout | None = None,
) -> tuple[Grid, L.Layout]:
    """The top of `stack` drawn at `size` (a dialog over the screen beneath it), and its layout.

    `states`: each presenter's ScreenState by `id()`; `toasts`: the notifications showing; `layout`: the top's,
    when the caller has just laid it out.
    """
    states = states or {}
    top = stack[-1]
    beneath = None
    if top.MODAL and len(stack) > 1:
        beneath, _ = draw_screen(stack[:-1], program, size, states)
    st = states.get(id(top)) or ScreenState()
    view = layout.root.comp if layout is not None and isinstance(layout.root.comp, K.Root) else top.view()
    if layout is None:
        layout = L.lay_out(view, *size, modal=top.MODAL, scroll=st.scroll)
        follow_logs(layout, st)  # a screen beneath a dialog: its logs at their ends too, as Textual's are
    focused = layout.of(top.focused) if top.focused else None
    title, sub = header_titles(view, program)
    state = DrawState(
        focused=top.focused,
        hover=st.hover,
        scroll=st.scroll,
        toasts=list(toasts or []),
        title=title,
        sub_title=sub,
        footer_keys=footer_keys(top, program.BINDINGS, focused.node.kind if focused is not None else None, view),
        palette=program.PALETTE,
        beneath=beneath,
        mouse=st.mouse,
        selections=st.selections,
        highlights=dict(top.highlighted),
        field_selected=getattr(top, "field_selected", None),
        validated=frozenset(getattr(top, "validated", ())),
    )
    return draw(layout, state), layout
