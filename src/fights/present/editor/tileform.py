"""The tileset form on the editor presenter (`web-editor-maps`): the tileset's fields, its tiles, rules and colours.

`TilesetArea` is the TUI's `TilesetForm` (with its `TileList` and `RuleRow`s) as an area of the editor presenter:
it builds the Form tab's tileset form under `form-tileset` with the widget ids it had in the TUI (`ts-name`,
`ts-tiles`, `tile-fg`, ...; a rule row's fields `rule-<list>-<i>-<field>`, classed as the old row's widgets were),
and answers the events of its ids. The open tileset and the selected tile are the model's (`tileset_doc`,
`tile_sel`); an edit is one undo step of the tileset (`TilesetDoc`), unsaved unless back to what is on disk, and
the drawing tileset (the model's) follows at once. The pure helpers are `fights.present.editor.maps`'.
"""

from __future__ import annotations

import copy
import json
import re
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import filenames as FN
from fights.engine import schema as S
from fights.engine import tilesets as T
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.editor import forms as FM
from fights.present.editor import maps as MP
from fights.present.editor import records as PR
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import Source, TilesetDoc, numbered
from fights.present.presenter import ERROR, INFO, WARNING

if TYPE_CHECKING:
    from pathlib import Path

    from fights.present.editor.docs import MapDoc
    from fights.present.editor.presenter import EditorPresenter

TILES = "ts-tiles"
RIGHT = "ts-right"
TILES_PANEL = KY.Panel(TILES, "Tiles", "T")  # the presenter's EDITOR_PANELS rows
RULES_PANEL = KY.Panel(RIGHT, "Rules", "R")
FORM_BINDINGS = (KY.Binding("ctrl+z", "tileset_undo", "Undo"), KY.Binding("ctrl+y", "tileset_redo", "Redo"))
RULE_LISTS = {"default": "defaults", "object": "objects"}  # a rule row's kind -> the tileset's list
SWATCHED = ("fg", "bg", "checker", "light_color")
OVERVIEW = ("floor", "block", "feature")
TILE_BUTTONS = ("ts-newtile", "ts-copytile", "ts-renametile", "ts-deltile")
SECTIONS = (
    ("ts-defaults-box", "Default rules (legend tags -> tile; the first that matches wins)"),
    ("ts-objects-box", "Object rules (object tags -> glyph)"),
    ("ts-colours-box", "Side and overview colours"),
)

# the TUI editor's CSS (the tileset form's rules), as the components' styles
FORM_STYLE = {"padding": "0 1"}  # #form-tileset
MAPLINE = {"height": "1"}  # .mapline
LABEL = {"width": "8", "color": "$text-muted"}  # .mapline Label
RLABEL = {"width": "18", "color": "$text-muted"}  # #ts-right .mapline Label
INPUT = {"width": "1fr"}  # .mapline Input
SELECT = {"width": "1fr"}  # .mapline Select
TICK = {"background": "transparent"}  # Tick
PREVIEW = {"height": "auto", "max-height": "8", "border": "round $secondary", "padding": "0 1"}  # .tspreview
BODY = {"height": "1fr"}  # #ts-body
TILES_BOX = {"width": "36"}  # #ts-tiles-box
TILE_LIST = {"height": "1fr", "border": "round $secondary", "scrollbar-size-vertical": "2"}  # #ts-tiles
FOCUSED = {"border": "round $warning"}  # #ts-tiles:focus, #ts-right:focus
TILE_BUTTONS_ROW = {"height": "1"}  # #ts-tile-buttons
TILE_BUTTON = {"margin": "0 1 0 0", "min-width": "3"}  # #ts-tile-buttons Button
RIGHT_STYLE = {"width": "1fr", "padding": "0 0 0 1", "border": "round $secondary", "scrollbar-size-vertical": "2"}
SWATCH = {"width": "4", "margin": "0 0 0 1"}  # .swatch
RULES = {"height": "auto"}  # #ts-defaults, #ts-objects
RULE_ROW = {"height": "1"}  # .rulerow
RTAGS = {"width": "1fr"}
RBLOCKS = {"width": "18", "margin": "0 0 0 1"}
RTILE = {"width": "24", "margin": "0 0 0 1"}
RGLYPH = {"width": "5", "margin": "0 0 0 1"}
RFG = {"width": "10", "margin": "0 0 0 1"}
RBUTTON = {"min-width": "3", "margin": "0 0 0 1"}

TIPS = {
    "ts-name": "the tileset's name (--tiles takes it by file name)",
    "ts-floor": "the floor's tile",
    "ts-sample": "side_sample: how the legend shows a side (a sample label, or the old square)",
    "ts-braille": "a big map's overview may use braille (off: half blocks only)",
    "ts-newtile": "a new tile (ctrl+n with the list focused); in every tileset by default",
    "ts-copytile": "the tile as <name>_copy",
    "ts-renametile": "rename it in every tileset, their rules and the maps that name it",
    "ts-deltile": "delete the tile",
    "ts-adddefault": "a rule before the last",
    "ts-addobject": "a rule before the last",
    "ts-sides": "the side colours handed out in order (#rrggbb, comma separated); empty: the default palette",
    **{f"ts-ov-{k}": f"the overview's {k} colour (#rrggbb); empty: from the tiles" for k in OVERVIEW},
}
RULE_TIPS = {
    "tags": "the legend entry's (or object's) tags this rule asks for, comma separated; empty: every entry",
    "blocks": "whether the entry blocks (empty: either)",
    "tile": "the tile the entry gets",
    "glyph": "the object's glyph: 2 single-width characters",
    "fg": "its colour (#rrggbb); empty: the terminal's",
    "up": "one up (the first rule that matches wins)",
    "down": "one down",
    "del": "remove the rule",
}
BLOCKS_CHOICES = (("blocks", "true"), ("doesn't block", "false"))
SELECTS = {  # the tile fields picked from a list: (choices, the prompt when unset)
    "lines": (MP.LINES_CHOICES, "unset (double)"),
    "liquid": (MP.LIQUID_CHOICES, "unset (solid)"),
    "wet": (MP.WET_CHOICES, "unset (dry)"),
    "flames": (MP.FLAMES_CHOICES, "unset (none)"),
    "face": (MP.FACE_CHOICES, "unset (plain)"),
}
NUMBERS = frozenset({"height", "inset"})  # the tile fields typed as a number (web-map-3d)
_UNREAD = object()  # a tile's field that isn't a value yet (half typed)


def rule_id(kind: str, i: int, part: str) -> str:
    """The id of rule `i`'s field or button `part` (`kind`: "default" or "object")."""
    return f"rule-{RULE_LISTS[kind]}-{i}-{part}"


def parse_rule_id(cid: str) -> tuple[str, int, str] | None:
    """(kind, index, part) of a rule row's component id, else None."""
    m = re.fullmatch(r"rule-(defaults|objects)-(\d+)-(\w+)", cid)
    if m is None:
        return None
    kind = "default" if m.group(1) == "defaults" else "object"
    return kind, int(m.group(2)), m.group(3)


def tile_field_value(key: str, value: str) -> object:  # noqa: PLR0911  one return per kind of field
    """The selected tile's field `key` as its component holds `value` (None: removed), or _UNREAD."""
    if key in SELECTS:
        return None if value == K.BLANK else value
    if key == "light":
        try:
            return int(value) if value.strip() else None
        except ValueError:
            return _UNREAD
    if key in NUMBERS:  # the 3D shape's height and inset: a number, the schema checks its range
        try:
            number = float(value) if value.strip() else None
        except ValueError:
            return _UNREAD
        return int(number) if number is not None and number.is_integer() else number  # 1, not 1.0, in the file
    if key == "variants":  # "· ", "  ", " .": JSON strings, comma separated
        try:
            new = json.loads(f"[{value}]") or None
        except ValueError:
            return _UNREAD  # half typed
        if new is not None and not all(isinstance(x, str) for x in new):
            return _UNREAD
        return new
    if key == "glyph":
        return value or None  # a glyph may end in a space ("· ")
    return value.strip() or None


def set_key(d: dict, key: str, new: object) -> bool:
    """Set `key` of `d` to `new` (None removes it); False when nothing changes."""
    if new is None:
        if key not in d:
            return False
        d.pop(key)
        return True
    if d.get(key) == new and key in d:
        return False
    d[key] = new
    return True


class TilesetArea:
    """The tileset form of the editor presenter (see the module's docstring)."""

    FORM_BINDINGS = FORM_BINDINGS  # ctrl+z and ctrl+y anywhere in the form (the manual's key reference reads them)

    def __init__(self, ed: EditorPresenter) -> None:
        """The area of `ed`."""
        self.ed = ed

    # ------------------------------------------------------------------ the parts

    @property
    def model(self) -> object:
        """The editor's model."""
        return self.ed.model

    @property
    def doc(self) -> TilesetDoc | None:
        """The open tileset (None unless the tileset form is up)."""
        m = self.model
        return m.tileset_doc if m.mode == "tileset" else None  # type: ignore[attr-defined]

    @property
    def tile(self) -> str | None:
        """The selected tile's name."""
        return self.model.tile_sel  # type: ignore[attr-defined]

    @tile.setter
    def tile(self, name: str | None) -> None:
        self.model.tile_sel = name  # type: ignore[attr-defined]

    def owns(self, cid: str) -> bool:
        """Whether component `cid` is the tileset form's."""
        return cid.startswith(("ts-", "tile-", "rule-"))

    def tile_focus(self) -> bool:
        """Whether the focus is in the tile list or its buttons (New, Copy and Delete act on a tile then)."""
        return self.model.mode == "tileset" and self.ed.focused in (TILES, *TILE_BUTTONS)  # type: ignore[attr-defined]

    def drop_values(self, prefix: tuple[str, ...] = ("ts-", "tile-", "rule-")) -> None:
        """The typed values of the form's fields forgotten: they show the tileset as it is now."""
        for k in list(self.ed.values):
            if k.startswith(prefix):
                del self.ed.values[k]

    # ------------------------------------------------------------------ opening

    def open(self, doc: TilesetDoc) -> None:
        """Edit a tileset in the form: its tiles, rules, colours and a preview (TilesetForm.select_tileset())."""
        m = self.model
        m.owner = m.new_owner = None  # type: ignore[attr-defined]
        m.action, m.char, m.map = None, None, None  # type: ignore[attr-defined]
        if doc is not m.tileset_doc or self.tile not in doc.tiles:  # type: ignore[attr-defined]
            self.tile = next(iter(doc.tiles), None)
        m.tileset_doc = doc  # type: ignore[attr-defined]
        m.mode, m.new_kind = "tileset", "tileset"  # type: ignore[attr-defined]
        self.ed.fields, self.ed.steps = {}, {}
        self.drop_values()
        self.ed.sub_title = f"tileset: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    # ------------------------------------------------------------------ the view

    def view(self) -> K.Pane:
        """The tileset form (TilesetForm.compose()), from the open tileset."""
        doc = self.doc
        data = doc.data if doc is not None else {}
        tiles = list(doc.tiles) if doc is not None else []
        v = self.ed.values
        floor = data.get("floor")
        sample = data.get("side_sample") if data.get("side_sample") in ("label", "square") else "label"
        line = K.Row(
            K.Static("name", style=LABEL),
            K.Input(
                id="ts-name",
                value=v.get("ts-name", data.get("name") if isinstance(data.get("name"), str) else ""),
                placeholder="tileset name",
                compact=True,
                parts=FM.PLACEHOLDER,
                style=INPUT,
                tooltip=TIPS["ts-name"],
            ),
            K.Static("floor", style=LABEL),
            K.Select(
                id="ts-floor",
                options=tuple((t, t) for t in tiles),
                value=floor if floor in tiles else K.BLANK,
                prompt="floor tile",
                compact=True,
                expanded=self.ed.opened.get("ts-floor", False),
                parts=FM.CHOICE,
                style=SELECT,
                tooltip=TIPS["ts-floor"],
            ),
            K.Static("legend", style=LABEL),
            K.Select(
                id="ts-sample",
                options=(("label", "label"), ("square", "square")),
                value=sample,
                allow_blank=False,
                compact=True,
                expanded=self.ed.opened.get("ts-sample", False),
                parts=FM.CHOICE,
                style=SELECT,
                tooltip=TIPS["ts-sample"],
            ),
            K.Checkbox(
                id="ts-braille",
                label="braille",
                value=data.get("braille", True) is not False,
                compact=True,
                parts=FM.TICK,
                style=TICK,
                tooltip=TIPS["ts-braille"],
            ),
            classes="mapline",
            style=MAPLINE,
        )
        preview = K.Static(MP.preview_text(data), id="ts-preview", classes="tspreview", style=PREVIEW)
        body = K.Row(self.tile_list(), self.right(), id="ts-body", style=BODY)
        return K.Pane(
            id="form-tileset", body=(line, preview, body), classes="", style=FORM_STYLE, bindings=FORM_BINDINGS
        )

    def tile_list(self) -> K.Column:
        """The tile list and its buttons (TileList)."""
        doc = self.doc
        tiles = doc.tiles if doc is not None else {}
        at = list(tiles).index(self.tile) if self.tile in tiles else None
        if at is not None:
            self.ed.highlighted[TILES] = at
        listing = K.OptionList(
            id=TILES,
            options=tuple(K.Option(n, MP.tile_prompt(tiles, n)) for n in tiles),
            highlighted=at,
            style=TILE_LIST,
            focus_style=FOCUSED if self.ed.focused == TILES else {},
        )
        buttons = K.Row(
            K.Button(id="ts-newtile", label="+ tile", compact=True, style=TILE_BUTTON, tooltip=TIPS["ts-newtile"]),
            K.Button(id="ts-copytile", label="copy", compact=True, style=TILE_BUTTON, tooltip=TIPS["ts-copytile"]),
            K.Button(
                id="ts-renametile", label="rename", compact=True, style=TILE_BUTTON, tooltip=TIPS["ts-renametile"]
            ),
            K.Button(
                id="ts-deltile", label="x", compact=True, variant="error", style=TILE_BUTTON, tooltip=TIPS["ts-deltile"]
            ),
            id="ts-tile-buttons",
            style=TILE_BUTTONS_ROW,
        )
        return K.Column(
            K.Pane(title=TILES_PANEL.title, key=TILES_PANEL.key, body=(listing,), classes=""),
            buttons,
            id="ts-tiles-box",
            style=TILES_BOX,
        )

    def right(self) -> K.Pane:
        """The selected tile's title and fields, then the rules and colours in their sections (#ts-right)."""
        doc = self.doc
        data = doc.data if doc is not None else {}
        name = self.tile
        t = doc.tiles.get(name) if doc is not None and isinstance(doc.tiles.get(name), dict) else {}
        body: list[K.Component] = [K.Static(self.tile_title(), id="ts-tile-title")]
        v = self.ed.values
        for key in MP.TILE_KEYS:
            cid = f"tile-{key}"
            value = t.get(key)
            if key in SELECTS:
                choices, prompt = SELECTS[key]
                field: K.Component = K.Select(
                    id=cid,
                    options=tuple(choices),
                    value=value if value in {v for _, v in choices} else K.BLANK,
                    prompt=prompt,
                    compact=True,
                    expanded=self.ed.opened.get(cid, False),
                    parts=FM.CHOICE,
                    style=SELECT,
                    tooltip=MP.TILE_HELP[key],
                )
            else:
                if key == "variants":  # quoted: a variant's spaces count
                    text = (
                        ", ".join(json.dumps(x, ensure_ascii=False) for x in value) if isinstance(value, list) else ""
                    )
                else:
                    text = "" if value is None else str(value)
                field = K.Input(
                    id=cid,
                    value=v.get(cid, text),
                    placeholder="none",
                    type=K.INTEGER if key == "light" else "text",
                    max_length=MP.GLYPH_LEN if key == "glyph" else 0,
                    compact=True,
                    parts=FM.PLACEHOLDER,
                    style=INPUT,
                    tooltip=MP.TILE_HELP[key],
                )
            items: list[K.Component] = [K.Static(key, style=RLABEL), field]
            if key in SWATCHED:
                ok = isinstance(value, str) and S.COLOUR.fullmatch(value)
                swatch = Text("    ", style=f"on {value}") if ok else Text("")
                items.append(K.Static(swatch, id=f"{cid}-swatch", classes="swatch", style=SWATCH))
            body.append(K.Row(*items, classes="mapline", style=MAPLINE))
        tiles = list(doc.tiles) if doc is not None else []
        for (sid, title), key in zip(SECTIONS[:2], ("defaults", "objects"), strict=True):
            kind = "default" if key == "defaults" else "object"
            rules = data.get(key) if isinstance(data.get(key), list) else []
            rows = [self.rule_row(kind, i, r, tiles) for i, r in enumerate(rules) if isinstance(r, dict)]
            add = "ts-adddefault" if key == "defaults" else "ts-addobject"
            body.append(
                self.section(
                    sid,
                    title,
                    [
                        K.Column(*rows, id=f"ts-{key}", style=RULES),
                        K.Button(id=add, label="+ rule", compact=True, tooltip=TIPS[add]),
                    ],
                )
            )
        sides = data.get("sides")
        ov = data.get("overview") if isinstance(data.get("overview"), dict) else {}
        colours = [
            K.Row(
                K.Static("sides", style=RLABEL),
                K.Input(
                    id="ts-sides",
                    value=v.get("ts-sides", ", ".join(map(str, sides)) if isinstance(sides, list) else ""),
                    placeholder="the default palette",
                    compact=True,
                    parts=FM.PLACEHOLDER,
                    style=INPUT,
                    tooltip=TIPS["ts-sides"],
                ),
                classes="mapline",
                style=MAPLINE,
            )
        ]
        for key in OVERVIEW:
            cid = f"ts-ov-{key}"
            colours.append(
                K.Row(
                    K.Static(f"overview {key}", style=RLABEL),
                    K.Input(
                        id=cid,
                        value=v.get(cid, str(ov.get(key) or "")),
                        placeholder="from the tiles",
                        compact=True,
                        parts=FM.PLACEHOLDER,
                        style=INPUT,
                        tooltip=TIPS[cid],
                    ),
                    classes="mapline",
                    style=MAPLINE,
                )
            )
        body.append(self.section(*SECTIONS[2], colours))
        return K.Pane(
            id=RIGHT,
            title=RULES_PANEL.title,
            key=RULES_PANEL.key,
            body=tuple(body),
            scroll=True,
            classes="",
            style=RIGHT_STYLE,
            focus_style=FOCUSED if self.ed.focused == RIGHT else {},
        )

    def section(self, sid: str, title: str, body: list[K.Component]) -> K.Collapsible:
        """A collapsible section of the right column, closed until opened."""
        return FM.section(sid, title, body, collapsed=not self.ed.opened.get(sid, False))

    def tile_title(self) -> Text:
        """The selected tile drawn in its look and named, with what uses it (the floor, the default rules)."""
        doc, name = self.doc, self.tile
        if doc is None or name is None:
            return Text("No tile: + tile adds one.")
        uses = ["floor"] if doc.data.get("floor") == name else []
        uses += [
            f"default rule {i + 1}"
            for i, r in enumerate(doc.data.get("defaults") or [])
            if isinstance(r, dict) and r.get("tile") == name
        ]
        return Text.assemble(MP.tile_prompt(doc.tiles, name), (f"   {', '.join(uses)}" if uses else "", "dim"))

    def rule_row(self, kind: str, i: int, rule: dict, tiles: list[str]) -> K.Row:
        """A default rule (tags, blocks, tile) or an object rule (tags, glyph, fg), with up, down and remove."""
        v = self.ed.values
        tags = rule.get("tags") if isinstance(rule.get("tags"), list) else []

        def inp(part: str, value: str, placeholder: str, style: dict, **kw: object) -> K.Input:
            cid = rule_id(kind, i, part)
            return K.Input(
                id=cid,
                value=v.get(cid, value),
                placeholder=placeholder,
                compact=True,
                classes=f"r{part}",
                parts=FM.PLACEHOLDER,
                style=style,
                tooltip=RULE_TIPS[part],
                **kw,  # type: ignore[arg-type]
            )

        def choice(part: str, options: tuple, value: str, prompt: str, style: dict) -> K.Select:
            cid = rule_id(kind, i, part)
            return K.Select(
                id=cid,
                options=options,
                value=value,
                prompt=prompt,
                compact=True,
                expanded=self.ed.opened.get(cid, False),
                classes=f"r{part}",
                parts=FM.CHOICE,
                style=style,
                tooltip=RULE_TIPS[part],
            )

        items: list[K.Component] = [inp("tags", ", ".join(map(str, tags)), "any tags", RTAGS)]
        if kind == "default":
            b = rule.get("blocks")
            items.append(
                choice(
                    "blocks", BLOCKS_CHOICES, K.BLANK if b is None else ("true" if b else "false"), "either", RBLOCKS
                )
            )
            own = rule.get("tile")
            options = tuple((t, t) for t in tiles)
            if isinstance(own, str) and own not in tiles:
                options += ((f"{own} (no such tile)", own),)
            items.append(choice("tile", options, own if isinstance(own, str) else K.BLANK, "tile", RTILE))
        else:
            items.append(inp("glyph", str(rule.get("glyph") or ""), "??", RGLYPH, max_length=MP.GLYPH_LEN))
            items.append(inp("fg", str(rule.get("fg") or ""), "fg", RFG))
        for part, label in (("up", "↑"), ("down", "↓"), ("del", "x")):
            items.append(
                K.Button(
                    id=rule_id(kind, i, part),
                    label=label,
                    compact=True,
                    classes=f"r{part}",
                    style=RBUTTON,
                    tooltip=RULE_TIPS[part],
                )
            )
        return K.Row(*items, classes="rulerow", style=RULE_ROW, id=f"rule-{RULE_LISTS[kind]}-{i}")

    # ------------------------------------------------------------------ the lint and the summary

    def changed(self) -> None:
        """The open tileset's checks and summary in the right column."""
        doc = self.doc
        if doc is None:
            return
        self.ed.problems = PR.lint_text(*self.model.tileset_problems(doc))  # type: ignore[attr-defined]
        self.ed.stats = self.summary(doc)

    def summary(self, doc: TilesetDoc) -> Text:
        """The tileset's summary: its tiles and the tiles the maps name that it lacks."""
        m = self.model
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append("Tiles ", "bold").append(f"{len(doc.tiles)}\n")
        named = sorted(
            {
                e.get("tile")
                for mp in m.maps  # type: ignore[attr-defined]
                for e in (mp.data.get("legend") or {}).values()
                if isinstance(e, dict) and isinstance(e.get("tile"), str)
            }
            - set(doc.tiles)
        )
        t.append("Named by the maps, missing here ", "bold").append(", ".join(named) or "none", "" if named else "dim")
        if doc is m.drawing_doc():  # type: ignore[attr-defined]
            t.append("\n\nThe editor draws with this tileset: the painter and the placer show unsaved edits.", "dim")
        t.append("\n\nDisplay only: no rule reads a tileset. The shipped dark and ascii can't be deleted.\n", "dim")
        return t

    def edited(self, *, rules: bool = False) -> None:
        """After a change to the open tileset: unsaved unless back to what is on disk, the drawing, JSON and lint."""
        doc = self.doc
        if doc is None:
            return
        doc.source.dirty = doc.touched()
        if rules:
            self.drop_values(("rule-",))
        self.live(doc)
        self.ed.show_json()
        self.changed()

    def live(self, doc: TilesetDoc) -> None:
        """A tileset changed in memory: when it is the drawing one, the painter and the tile pickers follow."""
        if doc is self.model.drawing_doc():  # type: ignore[attr-defined]
            self.model.refresh_tileset()  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ events

    def on_changed(self, cid: str, value: str) -> None:
        """A typed value or a pick: the tileset's field, the tile's, or a rule's."""
        if (rule := parse_rule_id(cid)) is not None:
            self.rule_changed(*rule, value)
        else:
            self.field_changed(cid, value)

    def on_toggled(self, cid: str, on: bool) -> None:  # noqa: FBT001  the tick's state
        """The braille tick."""
        if cid == "ts-braille":
            self.field_changed(cid, on)
        self.ed.selected.pop(cid, None)  # the view says the tick from the data

    def on_submitted(self, cid: str) -> bool:
        """Enter in a field: nothing of the form's (the presenter's Enter)."""
        del cid
        return False

    def on_highlighted(self, cid: str, option: str) -> None:
        """The tile list's highlight moved: show that tile (by the user: New, Copy and Delete then act on tiles)."""
        doc = self.doc
        if cid != TILES or doc is None or option not in doc.tiles:
            return
        if self.ed.focused == TILES:
            self.model.new_kind = "tile"  # type: ignore[attr-defined]
        if option == self.tile:
            return
        self.tile = option
        self.drop_values(("tile-",))

    def on_pressed(self, cid: str) -> None:
        """+ tile, copy, rename, x; + rule; a rule's arrows and x."""
        press = {
            "ts-newtile": self.new_tile,
            "ts-copytile": self.copy_tile,
            "ts-renametile": self.rename_tile,
            "ts-deltile": self.delete_tile,
        }.get(cid)
        if press is not None:
            press()
        elif cid in ("ts-adddefault", "ts-addobject"):
            self.add_rule("defaults" if cid == "ts-adddefault" else "objects")
        elif (rule := parse_rule_id(cid)) is not None:
            self.rule_button(*rule)

    def on_map(self, event: object) -> None:
        """No map here."""
        del event

    def help_of(self, cid: str) -> Text | None:
        """The help line for a field of the form: none (the TUI's tileset form left the line as it was)."""
        del cid

    # ------------------------------------------------------------------ the fields

    def field_changed(self, cid: str, value: object) -> None:
        """The tileset's own fields and the selected tile's (one undo step per change; a field emptied is removed)."""
        doc = self.doc
        if doc is None:
            return
        data = doc.data
        trial = copy.deepcopy(data)
        changed = self.change(doc, trial, cid, value)
        if not changed or trial == data:
            return
        doc.snapshot()
        doc.restore(trial)
        self.edited()

    def change(self, doc: TilesetDoc, trial: dict, cid: str, value: object) -> bool | None:  # noqa: PLR0911  one return per field
        """field_changed()'s edit of `trial` for the field `cid`: whether it changed (None: leave it be)."""
        data = doc.data
        if cid == "ts-name":
            return set_key(trial, "name", value)
        if cid == "ts-floor":
            return value != K.BLANK and set_key(trial, "floor", value)
        if cid == "ts-sample":
            return set_key(trial, "side_sample", None if value == "label" and "side_sample" not in data else value)
        if cid == "ts-braille":
            return set_key(trial, "braille", None if value and "braille" not in data else bool(value))
        if cid == "ts-sides":
            cs = [c.strip() for c in str(value).split(",") if c.strip()]
            return set_key(trial, "sides", cs or None)
        if cid.startswith("ts-ov-"):
            ov = dict(trial.get("overview") or {}) if isinstance(trial.get("overview"), dict) else {}
            set_key(ov, cid.removeprefix("ts-ov-"), str(value).strip() or None)
            return set_key(trial, "overview", ov or None)
        if cid.startswith("tile-") and self.tile in doc.tiles:
            new = tile_field_value(cid.removeprefix("tile-"), str(value))
            if new is _UNREAD:
                return None
            return set_key(trial["tiles"][self.tile], cid.removeprefix("tile-"), new)
        return None

    def rule_changed(self, kind: str, i: int, part: str, value: str) -> None:
        """A default or object rule's tags, blocks, tile, glyph or fg (key by key: untouched keys keep their place)."""
        doc = self.doc
        key = RULE_LISTS[kind]
        rules = doc.data.get(key) if doc is not None else None
        if not isinstance(rules, list) or not 0 <= i < len(rules):
            return
        trial = copy.deepcopy(doc.data)  # type: ignore[union-attr]
        r = trial[key][i]
        if part == "tags":
            tags = [t.strip() for t in value.split(",") if t.strip()]
            changed = set_key(r, "tags", tags or None)
        elif kind == "default" and part == "blocks":
            changed = set_key(r, "blocks", None if value == K.BLANK else value == "true")
        elif kind == "default" and part == "tile":
            changed = value != K.BLANK and set_key(r, "tile", value)
        elif kind == "object" and part == "glyph":
            changed = set_key(r, "glyph", value or None)
        elif kind == "object" and part == "fg":
            changed = set_key(r, "fg", value.strip() or None)
        else:
            return
        if not changed:
            return
        doc.snapshot()  # type: ignore[union-attr]
        doc.restore(trial)  # type: ignore[union-attr]
        self.edited()

    def rule_button(self, kind: str, i: int, part: str) -> None:
        """↑ ↓ x on a rule; the last rule stays the catch-all the schema asks for."""
        doc = self.doc
        rules = doc.data.get(RULE_LISTS[kind]) if doc is not None else None
        if not isinstance(rules, list) or not 0 <= i < len(rules):
            return
        last = len(rules) - 1
        if part == "del":
            if i == last:
                self.ed.notify("The last rule is the catch-all: every entry needs one", WARNING)
                return
            doc.snapshot()  # type: ignore[union-attr]
            del rules[i]
        elif part in ("up", "down"):
            j = i + (-1 if part == "up" else 1)
            if not 0 <= j <= last:
                return
            if last in (i, j):
                self.ed.notify("The last rule stays the catch-all (no tags)", WARNING)
                return
            doc.snapshot()  # type: ignore[union-attr]
            rules[i], rules[j] = rules[j], rules[i]
        else:
            return
        self.edited(rules=True)

    def add_rule(self, key: str) -> None:
        """+ rule: before the catch-all, asking for a tag to write, drawn like the catch-all until it is changed."""
        doc = self.doc
        rules = doc.data.get(key) if doc is not None else None
        if not isinstance(rules, list) or not rules:
            return
        doc.snapshot()  # type: ignore[union-attr]
        new = {k: v for k, v in copy.deepcopy(rules[-1]).items() if k != "blocks"}
        rules.insert(len(rules) - 1, {"tags": ["new_tag"], **{k: v for k, v in new.items() if k != "tags"}})
        self.edited(rules=True)

    # ------------------------------------------------------------------ undo, redo, JSON

    def action_undo(self) -> None:
        """ctrl+z on a tileset: undo."""
        doc = self.doc
        if doc is None:
            return
        if not doc.step_back():
            self.ed.notify("Nothing to undo")
            return
        self.after_step()

    def action_redo(self) -> None:
        """ctrl+y on a tileset: redo."""
        doc = self.doc
        if doc is None:
            return
        if not doc.step_forward():
            self.ed.notify("Nothing to redo")
            return
        self.after_step()

    def after_step(self) -> None:
        """After an undo or redo: the selected tile kept when it still is, the form as the tileset is now."""
        doc = self.doc
        if doc is None:
            return
        if self.tile not in doc.tiles:
            self.tile = next(iter(doc.tiles), None)
        self.drop_values()
        self.edited()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open tileset (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a tileset")) is None:
            return
        if new == doc.data:
            self.ed.notify("JSON applied (no change)", INFO)
            return
        doc.snapshot()
        doc.restore(new)
        self.open(doc)
        self.edited(rules=True)
        self.ed.notify("JSON applied", INFO)

    # ------------------------------------------------------------------ tiles: new, copy, rename, delete

    def maps_naming_tile(self, name: str) -> list[MapDoc]:
        """The maps whose legend names tile `name`."""
        return [
            m
            for m in self.model.maps  # type: ignore[attr-defined]
            if any(isinstance(e, dict) and e.get("tile") == name for e in (m.data.get("legend") or {}).values())
        ]

    @staticmethod
    def check_tile_name(name: str, docs: list[TilesetDoc]) -> str | None:
        """Why a tile name won't do in `docs`, or None."""
        if not name or not re.fullmatch(r"[a-z0-9_]+", name):
            return "A tile's name is snake_case: lower-case letters, digits and _ (pool_table)."
        if taken := [d.name for d in docs if name in d.tiles]:
            return f"{', '.join(taken)} already {'has' if len(taken) == 1 else 'have'} a tile {name!r}."
        return None

    def new_tile(self) -> None:
        """New tile: ask its name, then add it to the open tileset (and every one, by default; one undo step each)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a tileset to add a tile", WARNING)
            return

        def done(v: dict) -> None:
            name = v["name"]
            for d in self.model.tilesets if v["all"] else [doc]:  # type: ignore[attr-defined]
                if name in d.tiles or not isinstance(d.data.get("tiles"), dict):
                    continue
                floor = d.tiles.get(d.data.get("floor")) if isinstance(d.tiles.get(d.data.get("floor")), dict) else {}
                d.snapshot()
                d.data["tiles"][name] = {"glyph": "??", **{k: floor[k] for k in ("fg", "bg") if k in floor}}
                d.source.dirty = d.touched()
                self.live(d)
            self.tile = name
            self.drop_values(("tile-",))
            self.edited(rules=True)

        self.ed.ask(
            [
                Ask("name", placeholder="snake_case (pool_table)"),
                Ask(
                    "all",
                    "tick",
                    "add to every tileset (each copy starts from its floor's colours, glyph ??)",
                    default=True,
                ),
            ],
            "New tile (written on ctrl+s)",
            lambda v: self.check_tile_name(v["name"], [doc]),
            done,
        )

    def copy_tile(self) -> None:
        """Copy the selected tile as `<name>_copy`, after it (one undo step)."""
        doc, name = self.doc, self.tile
        if doc is None or name not in doc.tiles:
            self.ed.notify("Pick a tile to copy it", WARNING)
            return
        new = numbered(f"{name}_copy", lambda n: n in doc.tiles, "_")
        doc.snapshot()
        items = list(doc.data["tiles"].items())
        at = [n for n, _ in items].index(name) + 1
        items.insert(at, (new, copy.deepcopy(doc.tiles[name])))
        doc.data["tiles"] = dict(items)
        self.tile = new
        self.drop_values(("tile-",))
        self.edited(rules=True)

    def rename_tile(self) -> None:
        """Rename the selected tile in every tileset that has it, and in the maps that name it (asked, confirmed)."""
        doc, old = self.doc, self.tile
        if doc is None or old not in doc.tiles:
            self.ed.notify("Pick a tile to rename it", WARNING)
            return
        holders = [d for d in self.model.tilesets if old in d.tiles]  # type: ignore[attr-defined]

        def check(v: dict) -> str | None:
            return self.check_tile_name(v["name"], holders) if v["name"] != old else "That is its name already."

        def go(new: str) -> None:
            for d in holders:
                d.snapshot()
                d.data["tiles"] = {(new if n == old else n): t for n, t in d.tiles.items()}
                if d.data.get("floor") == old:
                    d.data["floor"] = new
                for r in d.data.get("defaults") or []:
                    if isinstance(r, dict) and r.get("tile") == old:
                        r["tile"] = new
                d.source.dirty = d.touched()
                self.live(d)
            for m in self.maps_naming_tile(old):
                m.snapshot()
                for e in m.data["legend"].values():
                    if isinstance(e, dict) and e.get("tile") == old:
                        e["tile"] = new
                m.source.dirty = True
            self.tile = new
            self.drop_values(("tile-",))
            self.edited(rules=True)

        def done(v: dict) -> None:
            maps = [m.name for m in self.maps_naming_tile(old)]
            what = (
                f"Rename the tile {old!r} to {v['name']!r} in {', '.join(d.name for d in holders)} (their floor "
                "and default rules too)"
                + (f" and in the legends of {', '.join(maps)}" if maps else "")
                + "? Every file it changes is marked unsaved."
            )
            self.ed.confirm(what, "Rename", lambda: go(v["name"]))

        self.ed.ask([Ask("name", label="new name", default=old)], f"Rename the tile {old!r}", check, done, "Rename")

    def delete_tile(self) -> None:
        """Delete the selected tile, once confirmed (not the floor tile, nor one a default rule names)."""
        doc, name = self.doc, self.tile
        if doc is None or name not in doc.tiles:
            self.ed.notify("Pick a tile to delete it", WARNING)
            return
        if doc.data.get("floor") == name:
            self.ed.notify(f"{name!r} is {doc.name}'s floor tile: pick another floor first", ERROR)
            return
        if rules := [
            i + 1 for i, r in enumerate(doc.data.get("defaults") or []) if isinstance(r, dict) and r.get("tile") == name
        ]:
            self.ed.notify(
                f"default rule {', '.join(map(str, rules))} of {doc.name} names {name!r}: change it first", ERROR
            )
            return
        maps = [m.name for m in self.maps_naming_tile(name)]

        def go() -> None:
            if self.doc is not doc or name not in doc.tiles:
                return
            doc.snapshot()
            del doc.data["tiles"][name]
            self.tile = next(iter(doc.tiles), None)
            self.drop_values(("tile-",))
            self.edited(rules=True)

        uses = (
            f" {', '.join(maps)} {'names' if len(maps) == 1 else 'name'} it: drawn as its default there "
            "(the map lint warns)."
            if maps
            else ""
        )
        self.ed.confirm_delete(f"Delete the tile {name!r} from {doc.name}?" + uses, go)

    # ------------------------------------------------------------------ tilesets: new, copy, delete

    def name_taken(self, name: str) -> bool:
        """Whether a tileset the editor holds has `name` (case-insensitive)."""
        return any(d.name.lower() == name.lower() for d in self.model.tilesets)  # type: ignore[attr-defined]

    def new_tileset(self) -> None:
        """New tileset: a copy of the open one (else the first) under a new name, in a new file of the folder."""
        m = self.model
        base = self.doc or (m.tilesets[0] if m.tilesets else None)  # type: ignore[attr-defined]
        if base is None:
            self.ed.notify("No tileset to start from (--tilesets)", ERROR)
            return

        def check(v: dict) -> str | None:
            if not v["name"]:
                return "A tileset needs a name."
            if self.name_taken(v["name"]):
                return f"Another tileset is named {v['name']!r}."
            return None

        self.ed.ask(
            [Ask("name", placeholder="its name (dusk)")],
            f"New tileset: a copy of {base.name} (written on ctrl+s)",
            check,
            lambda v: self.add_tileset(base, v["name"], self.ed.folders.new_path("tileset")),
        )

    def copy_tileset(self) -> None:
        """Copy the open tileset as "<name> copy" in a new file next to it."""
        src = self.doc
        if src is None:
            self.ed.notify("Open a tileset to copy it", WARNING)
            return
        name = numbered(f"{src.name} copy", self.name_taken)
        self.add_tileset(src, name, FN.new_path(src.source.path.parent))

    def add_tileset(self, like: TilesetDoc, name: str, path: Path) -> None:
        """A new tileset like `like` named `name` at `path`, unsaved, opened, the tree's cursor on it."""
        data = copy.deepcopy(like.data)
        data["name"] = name
        src = Source(
            "tileset",
            path,
            data,
            like.source.indent,
            like.source.newline,
            like.source.trailing,
            dirty=True,
            rel=path.relative_to(self.model.tilesets_root).as_posix(),  # type: ignore[attr-defined]
            layout=like.source.layout,
        )
        doc = TilesetDoc(src, new=True)
        self.model.tilesets.append(doc)  # type: ignore[attr-defined]
        self.open(doc)
        self.ed.cursor_on("tileset", doc)

    def delete_tileset(self) -> None:
        """Delete the open tileset, once confirmed (not a shipped one)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a tileset to delete it", WARNING)
            return
        if doc.name in T.TILESETS or doc.source.path.stem in T.TILESETS:
            self.ed.notify(
                f"The shipped tilesets ({', '.join(T.TILESETS)}) can't be deleted: the fight screen "
                "and the editor pick them by theme",
                ERROR,
            )
            return
        self.ed.confirm_delete(f"Delete the tileset {doc.name!r} ({doc.source.rel})?", lambda: self.drop(doc))

    def drop(self, doc: TilesetDoc) -> None:
        """A tileset deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.tilesets:  # type: ignore[attr-defined]
            return
        m.tilesets.remove(doc)  # type: ignore[attr-defined]
        doc.deleted = True
        m.trash.append(doc)  # type: ignore[attr-defined]
        if m.tileset_doc is doc:  # type: ignore[attr-defined]
            m.tileset_doc = None  # type: ignore[attr-defined]
            self.ed.clear_panel()
        self.model.refresh_tileset()  # type: ignore[attr-defined]  # the drawing one gone: its file
