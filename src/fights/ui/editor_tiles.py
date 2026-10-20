"""The editor's tileset form (editor.py, mode "tileset"): the widgets, the compact file layout and the preview.

A tileset (data/tiles/*.json, schema.Tileset) says how map cells are drawn: its tiles by name, the default rules
(legend tags -> tile), the floor tile, the object rules, the side colours and the overview colours. The editor
loads every file raw into a TilesetDoc and edits it through this form; the app (editor.py) owns the logic, this
module only builds the widgets and draws.
"""

from __future__ import annotations

import json
from typing import ClassVar, TYPE_CHECKING

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Collapsible, Input, Label, OptionList, Select, Static

from fights.engine import schema as S
from fights.ui import mapview as MV
from fights.ui.editor_dialogs import Tick

if TYPE_CHECKING:
    from textual.app import ComposeResult

TILESET_COMPACT = ("tiles", "defaults", "objects")  # written an entry per line, as the shipped ones
GLYPH_LEN = 2  # a tile's glyph: the two characters of one cell
TILE_KEYS = ("glyph", "fg", "bg", "variants", "checker", "join", "lines", "light", "light_color")  # the tile fields
LINES_CHOICES = [("double", "double"), ("single", "single"), ("heavy", "heavy")]  # a joined tile's lines
TILE_HELP = {
    "glyph": "2 characters, each single-width in a terminal (empty: the map's glyph doubled, the ascii look)",
    "fg": "the glyph's colour: #rrggbb, or default (empty: the terminal's)",
    "bg": "the cell's background: #rrggbb, or default (empty: none)",
    "variants": 'floor variants: 2-character glyphs in quotes, comma separated ("· ", "  ", " ."), picked per cell '
    "by a stable hash; empty: none",
    "checker": "a background on cells where x + y is odd (#rrggbb); empty: none",
    "join": "a group (snake_case): box-drawing lines towards the neighbours of the same group (walls, counters)",
    "lines": "a joined tile's line style (unset: double)",
    "light": f"a cell drawn with it lights what it sees within this many cells (1-{S.LIGHT_MAX}); empty: none",
    "light_color": "the light's colour (#rrggbb; empty: the default warm light)",
}


def tileset_json_compact(data: dict, indent: int = 2) -> str:
    """A tileset as the shipped ones are written: each key on its line, each tile and rule on one line.

    A tileset as the shipped ones are written: each key on its line, each tile, default rule and object rule on one
    line, everything else inline.
    """
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    parts = []
    for k, v in data.items():
        if k == "tiles" and isinstance(v, dict) and v:
            body = ",\n".join(f"{pad * 2}{dump(n)}: {dump(t)}" for n, t in v.items())
            parts.append(f"{pad}{dump(k)}: {{\n{body}\n{pad}}}")
        elif k in TILESET_COMPACT and isinstance(v, list) and v:
            body = ",\n".join(f"{pad * 2}{dump(e)}" for e in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"


def live(data: dict) -> dict | None:
    """The tileset as the drawing code takes it (notes aside, a fresh memo), or None while the schema refuses it."""
    if S.tileset_error(data):
        return None
    ts = json.loads(json.dumps({k: v for k, v in data.items() if not k.startswith("_")}))
    ts["_memo"] = {}
    return ts


def colour_ok(v: object) -> bool:
    """`v` is a colour a tile may name: #rrggbb or default."""
    return isinstance(v, str) and (v == "default" or bool(S.COLOUR.fullmatch(v)))


def tile_prompt(tiles: dict, name: str) -> Text:
    """A tile list entry: the tile drawn in its own glyph and colours, then its name.

    A tile list entry: the tile drawn in its own glyph and colours (a colour that isn't one left out), then its name.
    """
    t = tiles.get(name) if isinstance(tiles.get(name), dict) else {}
    t = {k: v for k, v in t.items() if k not in ("fg", "bg", "checker") or colour_ok(v)}
    if not (isinstance(t.get("glyph"), str) and len(t["glyph"]) == GLYPH_LEN):
        t.pop("glyph", None)
    try:
        sample = MV.tile_sample(t, "·")  # a tile with no glyph: the map's glyph doubled
    except TypeError, ValueError, AttributeError:
        sample = Text("??")
    return Text.assemble(sample, f"  {name}")


def preview_text(data: dict) -> Text:
    """The preview strip: the floor, every tile, every object rule's glyph, each in its own look.

    The preview strip: the floor, every tile, every object rule's glyph, each in its own look (a broken entry as ??).
    """
    t = Text()
    tiles = data.get("tiles") if isinstance(data.get("tiles"), dict) else {}
    floor = data.get("floor")
    if floor in tiles:
        t.append_text(tile_prompt(tiles, floor)).append(" (floor)   ", "dim")
    for name in tiles:
        if name != floor:
            t.append_text(tile_prompt(tiles, name)).append("   ")
    t.append("\nobjects ", "dim")
    for r in data.get("objects") if isinstance(data.get("objects"), list) else []:
        if isinstance(r, dict):
            fg = r.get("fg") if colour_ok(r.get("fg")) and r["fg"] != "default" else None
            t.append(str(r.get("glyph") or "??"), fg or "").append(
                f" {', '.join(r.get('tags') or []) or 'any'}   ", "dim"
            )
    sides = data.get("sides") if isinstance(data.get("sides"), list) else []
    if sides:
        t.append("\nsides ", "dim")
        for c in sides:
            t.append("  ", f"on {c}" if isinstance(c, str) and S.COLOUR.fullmatch(c) else "").append(" ")
    return t


class RuleRow(Horizontal):
    """A default rule or an object rule of the tileset, with up, down and remove.

    A default rule (`kind` "default": tags, blocks, tile) or an object rule ("object": tags, glyph, fg), with up, down
    and remove. `index` is its place in the list.
    """

    def __init__(self, kind: str, index: int, rule: dict, tiles: list[str]) -> None:
        """Set up the row for `rule`, at `index` of the `kind` rules; `tiles`: the tile names offered."""
        super().__init__(classes="rulerow")
        self.kind, self.index = kind, index
        tags = rule.get("tags") if isinstance(rule.get("tags"), list) else []
        self.tags = Input(
            ", ".join(map(str, tags)),
            placeholder="any tags",
            compact=True,
            classes="rtags",
            tooltip="the legend entry's (or object's) tags this rule asks for, comma separated; empty: every entry",
        )
        if kind == "default":
            b = rule.get("blocks")
            self.blocks = Select(
                [("blocks", "true"), ("doesn't block", "false")],
                value=Select.NULL if b is None else ("true" if b else "false"),
                prompt="either",
                compact=True,
                classes="rblocks",
                tooltip="whether the entry blocks (empty: either)",
            )
            own = rule.get("tile")
            self.tile = Select(
                [(t, t) for t in tiles]
                + ([(f"{own} (no such tile)", own)] if isinstance(own, str) and own not in tiles else []),
                value=own if isinstance(own, str) else Select.NULL,
                prompt="tile",
                compact=True,
                classes="rtile",
                tooltip="the tile the entry gets",
            )
        else:
            self.glyph = Input(
                str(rule.get("glyph") or ""),
                placeholder="??",
                max_length=2,
                compact=True,
                classes="rglyph",
                tooltip="the object's glyph: 2 single-width characters",
            )
            self.fg = Input(
                str(rule.get("fg") or ""),
                placeholder="fg",
                compact=True,
                classes="rfg",
                tooltip="its colour (#rrggbb); empty: the terminal's",
            )

    def compose(self) -> ComposeResult:
        """The rule's fields and its up, down and remove buttons."""
        yield self.tags
        if self.kind == "default":
            yield self.blocks
            yield self.tile
        else:
            yield self.glyph
            yield self.fg
        yield Button("↑", classes="rup", compact=True, tooltip="one up (the first rule that matches wins)")
        yield Button("↓", classes="rdown", compact=True, tooltip="one down")
        yield Button("x", classes="rdel", compact=True, tooltip="remove the rule")


class TilesetForm(Vertical):
    """The tileset form; ctrl+z / ctrl+y work from any of its fields."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "app.tileset_undo", "Undo"),
        Binding("ctrl+y", "app.tileset_redo", "Redo"),
    ]

    def compose(self) -> ComposeResult:
        """The form: name, floor, legend, braille; the preview; the tiles and their fields; rules, colours."""
        with Horizontal(classes="mapline"):
            yield Label("name")
            yield Input(
                placeholder="tileset name",
                id="ts-name",
                compact=True,
                tooltip="the tileset's name (--tiles takes it by file name)",
            )
            yield Label("floor")
            yield Select([], prompt="floor tile", id="ts-floor", compact=True, tooltip="the floor's tile")
            yield Label("legend")
            yield Select(
                [("label", "label"), ("square", "square")],
                allow_blank=False,
                id="ts-sample",
                compact=True,
                tooltip="side_sample: how the legend shows a side (a sample label, or the old square)",
            )
            yield Tick(
                "braille",
                id="ts-braille",
                compact=True,
                tooltip="a big map's overview may use braille (off: half blocks only)",
            )
        yield Static(id="ts-preview", classes="tspreview")
        with Horizontal(id="ts-body"):
            with Vertical(id="ts-tiles-box"):
                yield OptionList(id="ts-tiles")
                with Horizontal(id="ts-tile-buttons"):
                    yield Button(
                        "+ tile",
                        id="ts-newtile",
                        compact=True,
                        tooltip="a new tile (ctrl+n with the list focused); in every tileset by default",
                    )
                    yield Button("copy", id="ts-copytile", compact=True, tooltip="the tile as <name>_copy")
                    yield Button(
                        "rename",
                        id="ts-renametile",
                        compact=True,
                        tooltip="rename it in every tileset, their rules and the maps that name it",
                    )
                    yield Button("x", id="ts-deltile", compact=True, variant="error", tooltip="delete the tile")
            with VerticalScroll(id="ts-right"):
                yield Static(id="ts-tile-title")
                for key in TILE_KEYS:
                    with Horizontal(classes="mapline"):
                        yield Label(key)
                        if key == "lines":
                            yield Select(
                                LINES_CHOICES,
                                prompt="unset (double)",
                                id="tile-lines",
                                compact=True,
                                tooltip=TILE_HELP[key],
                            )
                        else:
                            yield Input(
                                placeholder="none",
                                id=f"tile-{key}",
                                compact=True,
                                tooltip=TILE_HELP[key],
                                type="integer" if key == "light" else "text",
                            )
                        if key in ("fg", "bg", "checker", "light_color"):
                            yield Static(id=f"tile-{key}-swatch", classes="swatch")
                with Collapsible(
                    title="Default rules (legend tags -> tile; the first that matches wins)",
                    collapsed=True,
                    id="ts-defaults-box",
                ):
                    yield Vertical(id="ts-defaults")
                    yield Button("+ rule", id="ts-adddefault", compact=True, tooltip="a rule before the last")
                with Collapsible(title="Object rules (object tags -> glyph)", collapsed=True, id="ts-objects-box"):
                    yield Vertical(id="ts-objects")
                    yield Button("+ rule", id="ts-addobject", compact=True, tooltip="a rule before the last")
                with Collapsible(title="Side and overview colours", collapsed=True, id="ts-colours-box"):
                    with Horizontal(classes="mapline"):
                        yield Label("sides")
                        yield Input(
                            placeholder="the default palette",
                            id="ts-sides",
                            compact=True,
                            tooltip="the side colours handed out in order (#rrggbb, comma separated); "
                            "empty: the default palette",
                        )
                    for key in ("floor", "block", "feature"):
                        with Horizontal(classes="mapline"):
                            yield Label(f"overview {key}")
                            yield Input(
                                placeholder="from the tiles",
                                id=f"ts-ov-{key}",
                                compact=True,
                                tooltip=f"the overview's {key} colour (#rrggbb); empty: from the tiles",
                            )
