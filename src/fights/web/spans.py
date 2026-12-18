"""Rich `Text` on the wire: a pane's text as lines of spans, the map's text as cells, colours as Textual draws them.

A span is `[text, style]` (text_lines()), its style what the Rich style sets itself (own(): `fg`, `bg` and the flags
that are on); the client composes the rest. A map cell's colours are resolved here, once, the way Textual draws them
in a truecolor terminal, so the browser paints the RGB the Textual screen shows:

- a named or 256-colour (ANSI) colour through the terminal theme Textual's dark mode uses (`MONOKAI`, which Rich
  ships too: rich.terminal_theme);
- the default colour (none given) is the pane's foreground or background (`fg`, `bg`: theme tokens);
- `dim` blends the foreground toward the background by DIM_FACTOR (Textual's ANSIToTruecolor filter);
- `reverse` swaps the two.

A map cell is `[glyph, fg, bg, flags]`: the two characters map_text() draws per cell, with the flags as a bit mask
(FLAG_BITS).
"""

from __future__ import annotations

import io
import itertools
import json
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING


from rich.console import Console
from rich.style import Style
from rich.terminal_theme import MONOKAI

if TYPE_CHECKING:
    from rich.color import Color
    from rich.text import Text

DIM_FACTOR = 0.66  # Textual's default (textual.constants.DIM_FACTOR): dim = 66% of the way from background to colour
CELL = 2  # characters per map cell (map_text())
FLAG_BITS = {"b": 1, "i": 2, "u": 4, "s": 8}  # a map cell's flags: bold, italic, underline, strike
FLOOR = 16  # a map cell's flag: its glyph is bare floor texture (web-ground-layers: drawn under the marks)
FLOOR_META = "floor"  # the style meta that sets it (fights.present.map.draw.FLOOR_META)
LABEL = (
    32  # a map cell's flag: its glyph is a fighter's label or a body (web-lying-labels: the one a lying fighter turns)
)
LABEL_META = "label"  # the style meta that sets it (fights.present.map.draw.LABEL_META)
FIGURE = 64  # a map cell's flag: a blank cell of a figure's footprint in its label's look (glyph-icons)
FIGURE_META = "figure"  # the style meta that sets it (fights.present.map.draw.FIGURE_META)
SOLID = 128  # a map cell's flag: a living fighter stands on it (drawn over the floor's marks and their light)
SOLID_META = "solid"  # the style meta that sets it (fights.present.map.draw.SOLID_META)
TOP = 256  # a map cell's flag: drawn over every layer, the figures included (a callout's cells)
TOP_META = "top"  # the style meta that sets it (fights.present.map.draw.TOP_META)
WATER = 512  # a map cell's flag: bare water, drawn as the client's looping mosaic (liquid-surfaces)
LAVA = 1024  # a map cell's flag: bare lava, likewise
CONTROL = (
    2048  # a map cell's flag: a control (the actor, a pick, the aim), drawn again above every layer (side-overlay)
)
CONTROL_META = "control"  # the style meta that sets it (fights.present.map.draw.CONTROL_META)
ACTOR = 4096  # a map cell's flag: the acting fighter's, its highlight painted over the floor's layers (side-overlay)
ACTOR_META = "actor"  # the style meta that sets it (fights.present.map.draw.ACTOR_META)
LIQUID_META = "liquid"  # the style meta that sets them, its value the liquid (fights.present.map.draw.LIQUID_META)
LIQUID_FLAGS = {"water": WATER, "lava": LAVA}
THEME_JSON = Path(__file__).resolve().parent / "theme.json"

CONSOLE = Console(file=io.StringIO(), color_system="truecolor", width=100_000, legacy_windows=False)


@cache
def theme() -> dict[str, str]:
    """The theme's tokens (theme.json, kept with web/client/src/theme.css), `#rrggbb` where they have no alpha."""
    tokens = json.loads(THEME_JSON.read_text(encoding="utf-8"))["tokens"]
    return {k: v.lower() for k, v in tokens.items()}


def hex_of(rgb: tuple[int, int, int]) -> str:
    """`#rrggbb` of an (r, g, b) triplet."""
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _triplet(value: str) -> tuple[int, int, int]:
    """(r, g, b) of `#rrggbb`."""
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


@cache
def colour(color: Color | None, *, foreground: bool) -> str | None:
    """`#rrggbb` of a Rich colour (ANSI ones through MONOKAI), None for the default colour."""
    if color is None or color.is_default:
        return None
    return hex_of(tuple(color.get_truecolor(MONOKAI, foreground=foreground)))


def blend(back: str, fore: str, factor: float) -> str:
    """`fore` blended toward `back`: `factor` 1 is `fore`, 0 is `back` (Textual's dim_color(), truncated the same)."""
    b, f = _triplet(back), _triplet(fore)
    return hex_of(tuple(int(x + (y - x) * factor) for x, y in zip(b, f, strict=True)))


@cache
def resolve(style: Style, fg: str, bg: str) -> dict:
    """The wire style of a Rich style on a pane whose default colours are `fg` and `bg`."""
    fore = colour(style.color, foreground=True) or fg
    back = colour(style.bgcolor, foreground=False) or bg
    if style.dim:
        fore = blend(back, fore, DIM_FACTOR)
    if style.reverse:
        fore, back = back, fore
    out: dict = {"fg": fore, "bg": back}
    for key, on in (("b", style.bold), ("i", style.italic), ("u", style.underline), ("s", style.strike)):
        if on:
            out[key] = 1
    return out


@cache
def _style(style: str | Style) -> Style:
    """A span's style parsed (Rich's own parser, as rendering would: a name it doesn't know is no style).

    A str label read as markup makes a bracketed word a style (a preset's "[mech]"): Rich and Textual draw it as
    nothing, where get_style() without a default raised and the screen never reached the tab.
    """
    return CONSOLE.get_style(style, default=Style.null()) if isinstance(style, str) else style


def _chars(text: Text) -> list[tuple[str, Style]]:
    """The segments Rich renders `text` into (styles combined, string styles parsed), newlines included.

    A text whose spans follow each other without overlapping and with no style of its own (map_text()'s: one span per
    cell) is cut at its spans directly, as rendering would cut it; any other goes through Rich's render().
    """
    plain, spans = text.plain, text.spans
    if not text.style and all(a.end <= b.start for a, b in itertools.pairwise(spans)):
        out: list[tuple[str, Style | None]] = []
        at = 0
        for span in spans:
            if span.start > at:
                out.append((plain[at : span.start], None))
            if span.end > span.start:
                out.append((plain[span.start : span.end], _style(span.style)))
            at = max(at, span.end)
        if at < len(plain):
            out.append((plain[at:], None))
        return out
    return [(seg.text, seg.style) for seg in text.render(CONSOLE, end="") if seg.text]


NEWLINE = chr(10)
WIRE_FLAGS = (("b", "bold"), ("i", "italic"), ("u", "underline"), ("s", "strike"), ("d", "dim"), ("r", "reverse"))


@cache
def own(style: Style) -> dict:
    """What a Rich style sets itself (protocol v2): `fg` and `bg` resolved through MONOKAI, the flags that are on.

    The colours it doesn't set, and `dim` and `reverse` (which need the colours beneath), are the client's.
    """
    out: dict = {}
    if (fore := colour(style.color, foreground=True)) is not None:
        out["fg"] = fore
    if (back := colour(style.bgcolor, foreground=False)) is not None:
        out["bg"] = back
    for key, name in WIRE_FLAGS:
        if getattr(style, name):
            out[key] = 1
    return out


def text_lines(text: Text) -> list[list[list]]:
    """`text` as lines of spans `[text, style]` (own()'s styles; neighbours with the same one merged).

    The text's own style is under every span's (Text.render() leaves it out: a Static's whole text in one style).
    """
    lines: list[list[list]] = [[]]
    base = _style(text.style) if text.style else None
    for chunk, piece in _chars(text):
        style = piece if base is None else (base if piece is None else base + piece)
        wire = own(style) if style is not None else {}
        for i, part in enumerate(chunk.split(NEWLINE)):
            if i:
                lines.append([])
            if not part:
                continue
            line = lines[-1]
            if line and line[-1][1] == wire:
                line[-1][0] += part
            else:
                line.append([part, wire])
    return lines


def flags_of(wire: dict) -> int:
    """The bit mask of a wire style's flags (FLAG_BITS)."""
    return sum(bit for key, bit in FLAG_BITS.items() if wire.get(key))


def cells(text: Text, fg: str | None = None, bg: str | None = None, width: int = CELL) -> list[list[list]]:
    """The map's `text` (map_text(): two characters per cell) as rows of `[glyph, fg, bg, flags]`.

    A cell takes the style of its first character (map_text() styles a cell's two characters alike); `width`: the
    characters a cell holds (1 in the overview). A style whose meta has FLOOR_META (map_text(floor_flag=)) adds the
    FLOOR flag, LABEL_META the LABEL flag, FIGURE_META the FIGURE flag, SOLID_META the SOLID flag, TOP_META the TOP
    flag, LIQUID_META the WATER or LAVA flag (by its value), CONTROL_META the CONTROL flag and ACTOR_META the ACTOR
    flag (side-overlay).
    """
    fg = fg or theme()["foreground"]
    bg = bg or theme()["background"]
    rows: list[list[list]] = [[]]
    pending = ""  # the cell's characters so far
    first: dict | None = None
    floor = 0
    for chunk, style in _chars(text):
        wire = resolve(style, fg, bg) if style is not None else {"fg": fg, "bg": bg}
        bare = FLOOR if style is not None and style.meta.get(FLOOR_META) else 0
        bare |= LABEL if style is not None and style.meta.get(LABEL_META) else 0
        bare |= FIGURE if style is not None and style.meta.get(FIGURE_META) else 0
        bare |= SOLID if style is not None and style.meta.get(SOLID_META) else 0
        bare |= TOP if style is not None and style.meta.get(TOP_META) else 0
        bare |= CONTROL if style is not None and style.meta.get(CONTROL_META) else 0
        bare |= ACTOR if style is not None and style.meta.get(ACTOR_META) else 0
        bare |= LIQUID_FLAGS.get(style.meta.get(LIQUID_META), 0) if style is not None else 0
        for ch in chunk:
            if ch == "\n":
                rows.append([])
                pending, first = "", None
                continue
            if not pending:
                first, floor = wire, bare
            pending += ch
            if len(pending) == width:
                rows[-1].append([pending, first["fg"], first["bg"], flags_of(first) | floor])
                pending = ""
    return rows
