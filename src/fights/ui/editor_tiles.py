"""The editor's tileset area (editor.py, mode "tileset"): the tileset form, its tiles and rules, and the preview.

A tileset (data/tiles/*.json, schema.Tileset) says how map cells are drawn: its tiles by name, the default rules
(legend tags -> tile), the floor tile, the object rules, the side colours and the overview colours. The editor
loads every file raw into a TilesetDoc (editor_docs.py) and edits it through TilesetForm, which handles its own
fields and buttons; New, Copy, Rename and Delete of a tile or a tileset are here too.
"""

from __future__ import annotations

import copy
import json
import re
from typing import ClassVar, TYPE_CHECKING

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    ContentSwitcher,
    Input,
    Label,
    OptionList,
    Select,
    Static,
    Tree,
)
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tilesets as T
from fights.ui import mapview as MV
from fights.ui.editor_dialogs import Ask, NewTileScreen, NewTilesetScreen, RenameScreen, Tick
from fights.ui.editor_docs import ConfirmScreen, Source, TilesetDoc, _put_problems, numbered, slug

if TYPE_CHECKING:
    from pathlib import Path
    from textual.app import ComposeResult
    from textual.widget import Widget

    from fights.editor import EditorApp
    from fights.ui.editor_docs import MapDoc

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


_UNREAD = object()  # _tile_field_value(): the field isn't a value yet (half typed)


def _tile_field_value(w: Input | Select, key: str) -> object:
    """The selected tile's field `key` as its widget `w` holds it (None: removed), or _UNREAD."""
    if key == "lines":
        return None if w.is_blank() else w.value
    if key == "light":
        try:
            return int(w.value) if w.value.strip() else None
        except ValueError:
            return _UNREAD
    if key == "variants":  # "· ", "  ", " .": JSON strings, comma separated
        return _tile_variants(w)
    if key == "glyph":
        return w.value or None  # a glyph may end in a space ("· ")
    return w.value.strip() or None


def _tile_variants(w: Input) -> object:
    """A tile's variants field: its JSON strings, None for none, or _UNREAD."""
    try:
        new = json.loads(f"[{w.value}]") or None
    except ValueError:
        return _UNREAD  # half typed
    if new is not None and not all(isinstance(x, str) for x in new):
        return _UNREAD
    return new


class TileList(Vertical):
    """The tileset form's tile list (#ts-tiles-box): the open tileset's tiles, and New, Copy, Rename and Delete."""

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open tileset, the selected tile and the mode."""
        return self.app

    @property
    def form(self) -> TilesetForm:
        """The tileset form it is part of."""
        return self.editor.tileset_form

    def compose(self) -> ComposeResult:
        """The tiles, then the buttons under them."""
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

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """The tile list's highlight moved: show that tile."""
        ev.stop()
        if ev.option_list.id == "ts-tiles" and ev.option_list.highlighted == ev.option_index:
            self.tile_highlighted(ev.option.id, user=ev.option_list.has_focus)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ tile, copy, rename, x."""
        press = {
            "ts-newtile": self.new_tile,
            "ts-copytile": self.copy_tile,
            "ts-renametile": self.rename_tile,
            "ts-deltile": self.delete_tile,
        }.get(ev.button.id)
        if press is not None:
            ev.stop()
            press()

    def rebuild_tile_list(self) -> None:
        """The tile list of the open tileset, the selected tile highlighted."""
        doc = self.editor.tileset_doc
        ol = self.form.ts("ts-tiles")
        ol.clear_options()
        ol.add_options([Option(tile_prompt(doc.tiles, n), id=n) for n in doc.tiles])
        if self.editor.tile_sel in doc.tiles:
            ol.highlighted = list(doc.tiles).index(self.editor.tile_sel)

    def tile_highlighted(self, name: str, *, user: bool) -> None:
        """The tile list's highlight moved to `name` (by the `user`: New, Copy and Delete then act on tiles)."""
        if (
            self.editor.mode != "tileset"
            or self.editor.tileset_doc is None
            or name not in self.editor.tileset_doc.tiles
        ):
            return
        if user:
            self.editor.new_kind = "tile"  # New / Copy / Delete act on tiles while the list is in use
        if name == self.editor.tile_sel:
            return
        self.editor.tile_sel = name
        self.form.show_tile_fields()

    def tile_focus(self) -> bool:
        """Whether the focus is in the tileset form's tile list."""
        f = self.editor.focused
        return f is not None and any(getattr(x, "id", None) == "ts-tiles-box" for x in [f, *f.ancestors])

    # -- tiles: new, copy, rename, delete
    def maps_naming_tile(self, name: str) -> list[MapDoc]:
        """The maps whose legend names tile `name`."""
        return [
            m
            for m in self.editor.maps
            if any(isinstance(e, dict) and e.get("tile") == name for e in (m.data.get("legend") or {}).values())
        ]

    def check_tile_name(self, name: str, docs: list[TilesetDoc]) -> str | None:
        """Why a tile name won't do in `docs`, or None."""
        if not name or not re.fullmatch(r"[a-z0-9_]+", name):
            return "A tile's name is snake_case: lower-case letters, digits and _ (pool_table)."
        if taken := [d.name for d in docs if name in d.tiles]:
            return f"{', '.join(taken)} already {'has' if len(taken) == 1 else 'have'} a tile {name!r}."
        return None

    def new_tile(self) -> None:
        """New tile: ask its name, then add it to the open tileset (one undo step)."""
        doc = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        if doc is None:
            return self.editor.notify("Open a tileset to add a tile", severity="warning")

        def check(v: dict) -> str | None:
            return self.check_tile_name(v["name"], [doc])

        def done(v: dict | None) -> None:
            if not v:
                return
            name = v["name"]
            for d in self.editor.tilesets if v["all"] else [doc]:
                if name in d.tiles or not isinstance(d.data.get("tiles"), dict):
                    continue
                floor = d.tiles.get(d.data.get("floor")) if isinstance(d.tiles.get(d.data.get("floor")), dict) else {}
                d.snapshot()
                d.data["tiles"][name] = {"glyph": "??", **{k: floor[k] for k in ("fg", "bg") if k in floor}}
                d.source.dirty = d.touched()
                self.form.tileset_live(d)
            self.editor.tile_sel = name
            self.form.tileset_edited(rules=True)

        self.editor.push_screen(
            NewTileScreen(
                check,
                [
                    Ask("name", placeholder="snake_case (pool_table)"),
                    Ask(
                        "all",
                        "tick",
                        "add to every tileset (each copy starts from its floor's colours, glyph ??)",
                        default=True,
                    ),
                ],
            ),
            done,
        )
        return None

    def copy_tile(self) -> None:
        """Copy the selected tile as `<name>_copy` (one undo step)."""
        doc, name = (self.editor.tileset_doc, self.editor.tile_sel) if self.editor.mode == "tileset" else (None, None)
        if doc is None or name not in doc.tiles:
            return self.editor.notify("Pick a tile to copy it", severity="warning")
        new = numbered(f"{name}_copy", lambda n: n in doc.tiles, "_")
        doc.snapshot()
        items = list(doc.data["tiles"].items())
        at = [n for n, _ in items].index(name) + 1
        items.insert(at, (new, copy.deepcopy(doc.tiles[name])))
        doc.data["tiles"] = dict(items)
        self.editor.tile_sel = new
        self.form.tileset_edited(rules=True)
        return None

    def rename_tile(self) -> None:
        """Rename the selected tile in every tileset that has it, and in the maps that name it."""
        doc, old = (self.editor.tileset_doc, self.editor.tile_sel) if self.editor.mode == "tileset" else (None, None)
        if doc is None or old not in doc.tiles:
            return self.editor.notify("Pick a tile to rename it", severity="warning")
        holders = [d for d in self.editor.tilesets if old in d.tiles]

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
                self.form.tileset_live(d)
            for m in self.maps_naming_tile(old):
                m.snapshot()
                for e in m.data["legend"].values():
                    if isinstance(e, dict) and e.get("tile") == old:
                        e["tile"] = new
                m.source.dirty = True
            self.editor.tile_sel = new
            self.form.tileset_edited(rules=True)

        def done(v: dict | None) -> None:
            if not v:
                return
            maps = [m.name for m in self.maps_naming_tile(old)]
            what = (
                f"Rename the tile {old!r} to {v['name']!r} in {', '.join(d.name for d in holders)} (their floor "
                "and default rules too)"
                + (f" and in the legends of {', '.join(maps)}" if maps else "")
                + "? Every file it changes is marked unsaved."
            )
            self.editor.push_screen(ConfirmScreen(what, "Rename"), lambda yes: go(v["name"]) if yes else None)

        self.editor.push_screen(
            RenameScreen(
                check, [Ask("name", label="new name", default=old)], heading=f"Rename the tile {old!r}", create="Rename"
            ),
            done,
        )
        return None

    def delete_tile(self) -> None:
        """Delete the selected tile, once confirmed (not the floor tile, nor one a default rule names)."""
        doc, name = (self.editor.tileset_doc, self.editor.tile_sel) if self.editor.mode == "tileset" else (None, None)
        if doc is None or name not in doc.tiles:
            return self.editor.notify("Pick a tile to delete it", severity="warning")
        if doc.data.get("floor") == name:
            return self.editor.notify(
                f"{name!r} is {doc.name}'s floor tile: pick another floor first", severity="error"
            )
        if rules := [
            i + 1 for i, r in enumerate(doc.data.get("defaults") or []) if isinstance(r, dict) and r.get("tile") == name
        ]:
            return self.editor.notify(
                f"default rule {', '.join(map(str, rules))} of {doc.name} names {name!r}: change it first",
                severity="error",
            )
        maps = [m.name for m in self.maps_naming_tile(name)]

        def go() -> None:
            doc.snapshot()
            del doc.data["tiles"][name]
            self.editor.tile_sel = next(iter(doc.tiles), None)
            self.form.tileset_edited(rules=True)

        self.editor.confirm_delete(
            f"Delete the tile {name!r} from {doc.name}?"
            + (
                f" {', '.join(maps)} {'names' if len(maps) == 1 else 'name'} it: drawn as its default there "
                "(the map lint warns)."
                if maps
                else ""
            ),
            go,
        )
        return None


class TilesetForm(Vertical):
    """The tileset form (the tileset area): its tiles, rules and colours, and a preview.

    ctrl+z / ctrl+y work from any of its fields. It handles its own fields' events; the open tileset, the selected
    tile and the mode are the app's.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "tileset_undo", "Undo"),
        Binding("ctrl+y", "tileset_redo", "Redo"),
    ]

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open tileset, the selected tile, the mode and the other areas."""
        return self.app

    @property
    def tile_list(self) -> TileList:
        """The tile list and its buttons."""
        return self.query_one(TileList)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A typed value: to the tileset's, the tile's or a rule's field it belongs to."""
        ev.stop()
        if ev.value != ev.input.value:  # queued before the field was rewritten (another tileset, another tile)
            return
        if (ev.input.id and ev.input.id[:3] == "ts-") or (ev.input.id or "").startswith("tile-"):
            self.tileset_field_changed(ev.input)
        elif (rr := self.rule_row_of(ev.input)) is not None:
            self.tile_rule_changed(rr, ev.input)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A picked value: the floor, the legend's side sample, a tile's lines or a rule's."""
        ev.stop()
        if ev.value != ev.select.value:
            return
        if ev.select.id in ("ts-floor", "ts-sample", "tile-lines"):
            self.tileset_field_changed(ev.select)
        elif (rr := self.rule_row_of(ev.select)) is not None:
            self.tile_rule_changed(rr, ev.select)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """The braille tick."""
        ev.stop()
        if ev.checkbox.id == "ts-braille":
            self.tileset_field_changed(ev.checkbox)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ rule, and a rule's arrows and x."""
        ev.stop()
        bid = ev.button.id
        if bid in ("ts-adddefault", "ts-addobject"):
            self.add_tile_rule("defaults" if bid == "ts-adddefault" else "objects")
        elif (rr := self.rule_row_of(ev.button)) is not None:
            self.tile_rule_button(rr, ev.button)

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
            yield TileList(id="ts-tiles-box")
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

    def select_tileset(self, doc: TilesetDoc) -> None:
        """Edit a tileset in the middle panel: its tiles, rules, colours and a preview."""
        self.editor.owner = self.editor.new_owner = None
        self.editor.action, self.editor.char, self.editor.map = None, None, None
        if doc is not self.editor.tileset_doc or self.editor.tile_sel not in doc.tiles:
            self.editor.tile_sel = next(iter(doc.tiles), None)
        self.editor.tileset_doc = doc
        self.editor.mode, self.editor.new_kind = "tileset", "tileset"
        self.editor.main.query_one("#forms", ContentSwitcher).current = "form-tileset"
        self.editor.records.show_matchup(on=False)
        self.refresh_tileset_form()
        self.editor.show_json()
        self.editor.sub_title = f"tileset: {doc.source.rel}"
        self.tileset_changed(now=True)

    def ts(self, wid: str) -> Widget:
        """The tileset form's widget `wid`."""
        return self.editor.main.query_one(f"#{wid}")

    def refresh_tileset_form(self) -> None:
        """Every widget of the tileset form from its data (after a load, an undo, a JSON apply...)."""
        doc, data = self.editor.tileset_doc, self.editor.tileset_doc.data
        self.ts("ts-name").value = data.get("name") if isinstance(data.get("name"), str) else ""
        floor = self.ts("ts-floor")
        with floor.prevent(Select.Changed):
            floor.set_options([(t, t) for t in doc.tiles])
            if data.get("floor") in doc.tiles:
                floor.value = data["floor"]
        sample = self.ts("ts-sample")
        with sample.prevent(Select.Changed):
            sample.value = data.get("side_sample") if data.get("side_sample") in ("label", "square") else "label"
        braille = self.ts("ts-braille")
        with braille.prevent(Checkbox.Changed):
            braille.value = data.get("braille", True) is not False
        sides = data.get("sides")
        self.ts("ts-sides").value = ", ".join(map(str, sides)) if isinstance(sides, list) else ""
        ov = data.get("overview") if isinstance(data.get("overview"), dict) else {}
        for key in ("floor", "block", "feature"):
            self.ts(f"ts-ov-{key}").value = str(ov.get(key) or "")
        self.tile_list.rebuild_tile_list()
        self.show_tile_fields()
        self.rebuild_tile_rules()
        self.ts("ts-preview").update(preview_text(data))

    def show_tile_fields(self) -> None:
        """The selected tile's fields and what uses it."""
        doc, name = self.editor.tileset_doc, self.editor.tile_sel
        t = doc.tiles.get(name) if isinstance(doc.tiles.get(name), dict) else {}
        title = self.ts("ts-tile-title")
        if name is None:
            title.update("No tile: + tile adds one.")
        else:
            uses = ["floor"] if doc.data.get("floor") == name else []
            uses += [
                f"default rule {i + 1}"
                for i, r in enumerate(doc.data.get("defaults") or [])
                if isinstance(r, dict) and r.get("tile") == name
            ]
            title.update(Text.assemble(tile_prompt(doc.tiles, name), (f"   {', '.join(uses)}" if uses else "", "dim")))
        for key in TILE_KEYS:
            v = t.get(key)
            if key == "lines":
                sel = self.ts("tile-lines")
                with sel.prevent(Select.Changed):
                    if v in ("double", "single", "heavy"):
                        sel.value = v
                    else:
                        sel.clear()
                continue
            if key == "variants":  # quoted: a variant's spaces count
                text = ", ".join(json.dumps(x, ensure_ascii=False) for x in v) if isinstance(v, list) else ""
            else:
                text = "" if v is None else str(v)
            self.ts(f"tile-{key}").value = text
            if key in ("fg", "bg", "checker", "light_color"):
                ok = isinstance(v, str) and R.schema.COLOUR.fullmatch(v)
                self.ts(f"tile-{key}-swatch").update(Text("    ", style=f"on {v}") if ok else Text(""))

    def rebuild_tile_rules(self) -> None:
        """A rule row per default and object rule of the open tileset."""
        doc = self.editor.tileset_doc
        tiles = list(doc.tiles)
        for key, box in (("defaults", "ts-defaults"), ("objects", "ts-objects")):
            holder = self.ts(box)
            holder.remove_children()
            rules = doc.data.get(key) if isinstance(doc.data.get(key), list) else []
            holder.mount_all(
                [
                    RuleRow("default" if key == "defaults" else "object", i, r, tiles)
                    for i, r in enumerate(rules)
                    if isinstance(r, dict)
                ]
            )

    def rule_row_of(self, w: Widget) -> RuleRow | None:
        """The rule row holding widget `w`, or None."""
        return next((x for x in [w, *w.ancestors] if isinstance(x, RuleRow)), None)

    def tileset_edited(self, *, rules: bool = False, tiles: bool = True) -> None:
        """After a change to the open tileset: unsaved state, preview, tile list, lint and drawing follow.

        After a change to the open tileset: unsaved unless back to what is on disk, the preview and the tile
        list redrawn, lint (debounced), and the drawing follows when it is the tileset the editor draws with.
        """
        doc = self.editor.tileset_doc
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        if tiles:
            self.tile_list.rebuild_tile_list()
            self.show_tile_fields()
        if rules:
            self.rebuild_tile_rules()
        self.ts("ts-preview").update(preview_text(doc.data))
        self.editor.show_json()
        self.tileset_changed()
        self.tileset_live()

    def tileset_live(self, doc: TilesetDoc | None = None) -> None:
        """The drawing tileset changed in memory: the painter, the placer and the tile pickers follow (0.2 s)."""
        if (doc or self.editor.tileset_doc) is not self.editor.drawing_doc():
            return
        if self.editor.live_timer is not None:
            self.editor.live_timer.stop()
        self.editor.live_timer = self.editor.set_timer(0.2, self.editor.refresh_drawing_tileset)

    def set_key(self, d: dict, key: str, new: object) -> bool:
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

    def tileset_field_changed(self, w: Input | Select | Tick) -> None:
        """The tileset's own fields and the selected tile's (one undo step per change).

        The tileset's own fields and the selected tile's (one undo step per change; a field emptied is
        removed).
        """
        doc = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        if doc is None:
            return
        data, wid = doc.data, w.id
        trial = copy.deepcopy(data)
        changed = self._tileset_change(doc, data, trial, w, wid)
        if changed is None:
            return
        if not changed or trial == data:
            return
        doc.snapshot()
        doc.restore(trial)
        if wid == "ts-name" and doc.node is not None:
            doc.node.set_label(doc.label)
        self.tileset_edited(tiles=wid.startswith("tile-") or wid == "ts-floor")

    def _tileset_change(
        self, doc: TilesetDoc, data: dict, trial: dict, w: Input | Select | Tick, wid: str
    ) -> bool | None:
        """tileset_field_changed()'s edit of `trial` for the field `wid`: whether it changed, None to leave it be."""
        changed = None
        if wid == "ts-name":
            changed = self.set_key(trial, "name", w.value)
        elif wid == "ts-floor":
            changed = not w.is_blank() and self.set_key(trial, "floor", w.value)
        elif wid == "ts-sample":
            changed = self.set_key(
                trial, "side_sample", None if w.value == "label" and "side_sample" not in data else w.value
            )
        elif wid == "ts-braille":
            changed = self.set_key(trial, "braille", None if w.value and "braille" not in data else w.value)
        elif wid == "ts-sides":
            cs = [c.strip() for c in w.value.split(",") if c.strip()]
            changed = self.set_key(trial, "sides", cs or None)
        elif wid.startswith("ts-ov-"):
            ov = dict(trial.get("overview") or {}) if isinstance(trial.get("overview"), dict) else {}
            self.set_key(ov, wid[6:], w.value.strip() or None)
            changed = self.set_key(trial, "overview", ov or None)
        elif wid.startswith("tile-") and self.editor.tile_sel in doc.tiles:
            changed = self._tile_change(trial, w, wid[5:])
        return changed

    def _tile_change(self, trial: dict, w: Input | Select, key: str) -> bool | None:
        """The selected tile's field `key` in `trial`: whether it changed, None while it isn't a value yet."""
        t = trial["tiles"][self.editor.tile_sel]
        new = _tile_field_value(w, key)
        if new is _UNREAD:
            return None
        return self.set_key(t, key, new)

    def tile_rule_changed(self, row: RuleRow, w: Input | Select) -> None:
        """A default or object rule's tags, blocks, tile, glyph or fg.

        A default or object rule's tags, blocks, tile, glyph or fg (key by key, so untouched keys keep their
        place).
        """
        doc = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        key = "defaults" if row.kind == "default" else "objects"
        rules = doc.data.get(key) if doc is not None else None
        if not isinstance(rules, list) or not 0 <= row.index < len(rules):
            return
        trial = copy.deepcopy(doc.data)
        r = trial[key][row.index]
        if w is row.tags:
            tags = [t.strip() for t in w.value.split(",") if t.strip()]
            changed = self.set_key(r, "tags", tags or None)
        elif row.kind == "default" and w is row.blocks:
            changed = self.set_key(r, "blocks", None if w.is_blank() else w.value == "true")
        elif row.kind == "default" and w is row.tile:
            changed = not w.is_blank() and self.set_key(r, "tile", w.value)
        elif row.kind == "object" and w is row.glyph:
            changed = self.set_key(r, "glyph", w.value or None)
        elif row.kind == "object" and w is row.fg:
            changed = self.set_key(r, "fg", w.value.strip() or None)
        else:
            return
        if not changed:
            return
        doc.snapshot()
        doc.restore(trial)
        self.tileset_edited(tiles=False)

    def tile_rule_button(self, row: RuleRow, b: Button) -> None:
        """↑ ↓ x on a rule; the last rule stays the catch-all the schema asks for."""
        doc = self.editor.tileset_doc
        key = "defaults" if row.kind == "default" else "objects"
        rules = doc.data.get(key)
        i, last = row.index, len(rules) - 1
        if b.has_class("rdel"):
            if i == last:
                return self.editor.notify("The last rule is the catch-all: every entry needs one", severity="warning")
            doc.snapshot()
            del rules[i]
        else:
            j = i + (-1 if b.has_class("rup") else 1)
            if not 0 <= j <= last:
                return None
            if last in (i, j):
                return self.editor.notify("The last rule stays the catch-all (no tags)", severity="warning")
            doc.snapshot()
            rules[i], rules[j] = rules[j], rules[i]
        self.tileset_edited(rules=True, tiles=False)
        return None

    def add_tile_rule(self, key: str) -> None:
        """+ rule: before the catch-all, asking for a tag to write, drawn like the catch-all until it is changed."""
        doc = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        rules = doc.data.get(key) if doc is not None else None
        if not isinstance(rules, list) or not rules:
            return
        doc.snapshot()
        new = {k: v for k, v in copy.deepcopy(rules[-1]).items() if k != "blocks"}
        rules.insert(len(rules) - 1, {"tags": ["new_tag"], **{k: v for k, v in new.items() if k != "tags"}})
        self.tileset_edited(rules=True, tiles=False)

    def tileset_problems(self, doc: TilesetDoc) -> tuple[list, list]:
        """balance.lint_tileset() against the other tilesets the editor holds, ascii aside (it has its own few)."""
        if doc.source.path.stem == "ascii":
            others = []
        else:
            others = [d.data for d in self.editor.tilesets if d is not doc and d.source.path.stem != "ascii"]
        return B.lint_tileset(doc.data, others)

    def tileset_changed(self, *, now: bool = False) -> None:
        """Lint the open tileset (debounced 0.2 s after an edit)."""
        return self.editor.debounce("_ts_timer", self.show_tileset_problems, now=now)

    def show_tileset_problems(self) -> None:
        """The open tileset's lint into #problems, and its summary."""
        if self.editor.mode != "tileset" or self.editor.tileset_doc is None or not self.editor.screen_stack:
            return
        try:
            box = self.editor.main.query_one("#problems", Static)
        except NoMatches:
            return
        doc = self.editor.tileset_doc
        errors, warnings = self.tileset_problems(doc)
        _put_problems(box, errors, warnings)
        if (sbox := self.editor.stats_box()) is not None:
            sbox.update(self.tileset_summary(doc))

    def tileset_summary(self, doc: TilesetDoc) -> Text:
        """The tileset's summary: its tiles and the tiles the maps name that it lacks."""
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append("Tiles ", "bold").append(f"{len(doc.tiles)}\n")
        named = sorted(
            {
                e.get("tile")
                for m in self.editor.maps
                for e in (m.data.get("legend") or {}).values()
                if isinstance(e, dict) and isinstance(e.get("tile"), str)
            }
            - set(doc.tiles)
        )
        t.append("Named by the maps, missing here ", "bold").append(", ".join(named) or "none", "" if named else "dim")
        if doc is self.editor.drawing_doc():
            t.append("\n\nThe editor draws with this tileset: the painter and the placer show unsaved edits.", "dim")
        t.append(
            "\n\nDisplay only: no rule reads a tileset. The shipped dark, light and ascii can't be deleted.\n", "dim"
        )
        return t

    def apply_tileset_json(self) -> None:
        """Apply the JSON tab to the open tileset (one undo step)."""
        if (new := self.editor.json_object("a tileset")) is None:
            return None
        doc = self.editor.tileset_doc
        if new == doc.data:
            return self.editor.notify("JSON applied (no change)")
        doc.snapshot()
        doc.restore(new)
        self.select_tileset(doc)
        self.tileset_edited(rules=True)
        self.editor.notify("JSON applied")
        return None

    def action_tileset_undo(self) -> None:
        """ctrl+z on a tileset: undo."""
        if self.editor.mode != "tileset":
            return None
        if not self.editor.tileset_doc.step_back():
            return self.editor.notify("Nothing to undo")
        self.after_tileset_step()
        return None

    def action_tileset_redo(self) -> None:
        """ctrl+y on a tileset: redo."""
        if self.editor.mode != "tileset":
            return None
        if not self.editor.tileset_doc.step_forward():
            return self.editor.notify("Nothing to redo")
        self.after_tileset_step()
        return None

    def after_tileset_step(self) -> None:
        """After an undo or redo: unsaved state, form, JSON and lint follow."""
        doc = self.editor.tileset_doc
        if self.editor.tile_sel not in doc.tiles:
            self.editor.tile_sel = next(iter(doc.tiles), None)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.refresh_tileset_form()
        self.editor.show_json()
        self.tileset_changed()
        self.tileset_live()

    # -- tilesets: new, copy, delete
    def tileset_name_taken(self, name: str) -> bool:
        """Whether a tileset the editor holds has `name` (case-insensitive)."""
        return any(d.name.lower() == name.lower() for d in self.editor.tilesets)

    def tileset_file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a tileset the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.editor.tilesets)

    def new_tileset(self) -> None:
        """New tileset: a copy of the open one (else the first) under a new name, in `<slug>.json`."""
        base = (
            self.editor.tileset_doc
            if self.editor.mode == "tileset" and self.editor.tileset_doc is not None
            else (self.editor.tilesets[0] if self.editor.tilesets else None)
        )
        if base is None:
            return self.editor.notify("No tileset to start from (--tilesets)", severity="error")

        def check(v: dict) -> str | None:
            if not v["name"]:
                return "A tileset needs a name."
            if self.tileset_name_taken(v["name"]):
                return f"Another tileset is named {v['name']!r}."
            if self.tileset_file_taken(self.editor.tilesets_root / f"{slug(v['name'])}.json"):
                return f"{slug(v['name'])}.json already exists."
            return None

        def done(v: dict | None) -> None:
            if v:
                self.add_tileset(base, v["name"], self.editor.tilesets_root / f"{slug(v['name'])}.json")

        self.editor.push_screen(
            NewTilesetScreen(
                check,
                [Ask("name", placeholder="its name (dusk)")],
                heading=f"New tileset: a copy of {base.name} (written on ctrl+s)",
            ),
            done,
        )
        return None

    def copy_tileset(self) -> None:
        """Copy the open tileset as "<name> copy" in a free file."""
        src = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        if src is None:
            return self.editor.notify("Open a tileset to copy it", severity="warning")
        name = numbered(f"{src.name} copy", self.tileset_name_taken)
        stem = numbered(
            f"{slug(src.name)}_copy", lambda s: self.tileset_file_taken(self.editor.tilesets_root / f"{s}.json"), "_"
        )
        self.add_tileset(src, name, self.editor.tilesets_root / f"{stem}.json")
        return None

    def add_tileset(self, like: TilesetDoc, name: str, path: Path) -> None:
        """A new tileset like `like` named `name` at `path`, unsaved, and open it."""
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
            rel=path.name,
            layout=like.source.layout,
        )
        doc = TilesetDoc(src, new=True)
        self.editor.tilesets.append(doc)
        doc.node = self.editor.groups["tileset"].add_leaf(doc.label, data={"tileset": doc})
        self.editor.groups["tileset"].expand()
        self.editor.show_dirty()
        self.select_tileset(doc)
        tree = self.editor.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def delete_tileset(self) -> None:
        """Delete the open tileset, once confirmed (not a shipped one)."""
        doc = self.editor.tileset_doc if self.editor.mode == "tileset" else None
        if doc is None:
            return self.editor.notify("Open a tileset to delete it", severity="warning")
        if doc.source.path.stem in T.TILESETS:
            return self.editor.notify(
                f"The shipped tilesets ({', '.join(T.TILESETS)}) can't be deleted: the fight screen "
                "and the editor pick them by theme",
                severity="error",
            )
        self.editor.confirm_delete(
            f"Delete the tileset {doc.name!r} ({doc.source.rel})?",
            lambda: self.editor.drop_doc(doc, self.editor.tilesets),
        )
        return None
