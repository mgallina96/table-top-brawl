"""The map form on the editor presenter (`web-editor-maps`): the painter, the palette, the legend, layers, levels.

`MapArea` is the Textual `MapForm` (with its `MapPainter`, `LegendPanel` and `LevelBar`) as an area of the editor
presenter: it holds the form's state (the glyph painted, the layer, the risk digit and the area painted), the
painter's `MapState` (`painter`, kept on the presenter's `maps`), builds the Form tab's map form under `form-map` with
the widget ids it has in Textual, and answers the events of its ids. Its writes go to the model (the map's data, its
unsaved mark) and to the presenter's right column, help line and sub-title. The pure helpers are
`fights.present.editor.maps`'.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tilesets as T
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import map as PM
from fights.present.editor import fog as FG
from fights.present.editor import forms as FM
from fights.present.editor import layers as LY
from fights.present.editor import maps as MP
from fights.present.editor import records as PR
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import MapDoc, Source
from fights.present.map.view import map_component
from fights.present.presenter import ERROR, INFO, WARNING, Presenter

if TYPE_CHECKING:
    from fights.present.editor.presenter import EditorPresenter

PAINTER = "painter"
MAP_PANEL = KY.Panel("painter|placer|wd-placer", "Map", "M")  # the presenter's EDITOR_PANELS rows
GLYPHS_PANEL = KY.Panel("palette", "Glyphs", "g")
PALETTE = "palette"
TILESET = "dark"  # the drawing tileset (EditorApp's --tiles default on a dark theme)

# the painter's own keys (MapPainter.BINDINGS): tried before MapView's while it has the focus
PAINTER_BINDINGS = (
    KY.Binding("space", "map_paint", "Paint"),
    KY.Binding("enter", "map.pick", "Paint", show=False),
    KY.Binding("escape", "map.clear", "Drop anchor", show=False),
    KY.Binding("r", "map_tool('fill')", "Fill"),
    KY.Binding("o", "map_tool('outline')", "Outline"),
    KY.Binding("minus", "map_tool('line')", "Line"),
    KY.Binding("e", "map_eyedrop", "Pick glyph"),
    *(KY.Binding(str(d), f"map_digit({d})", f"Risk {d}", show=False) for d in range(10)),
)
FORM_BINDINGS = (KY.Binding("ctrl+z", "map_undo", "Undo"), KY.Binding("ctrl+y", "map_redo", "Redo"))

# EditorApp.CSS (the map form's rules) and LevelBar.DEFAULT_CSS, as the components' styles
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}
MAPLINE = {"height": "1"}
MLABEL = {"width": "8", "color": "$text-muted"}
MINPUT = {"width": "1fr"}
MSMALL = {"width": "8", "margin": "0 2 0 0"}
FOG_CHOICE = {"width": "16"}
FOG_COLOUR = {"width": "10"}
STATUS = {"height": "1", "color": "$text-muted"}
BODY = {"height": "1fr"}
PAINT_COL = {"width": "1fr", "height": "1fr"}
LAYER_BAR = {"height": "1"}
LAYER_BUTTON = {"min-width": "8", "margin": "0 1 0 0"}
LAYER_LABEL = {"width": "auto", "color": "$text-muted"}
LEVEL_BAR = {"height": "1"}
LEVEL_BUTTON = {"min-width": "3", "margin": "0 1 0 0"}
LEVEL_SHOWN = {"text-style": "bold reverse"}  # LevelBar Button.-shown
LEVEL_HIDDEN = {"text-style": "bold"}  # a button's own (said, so an inline style switches between the two)
PAINTER_STYLE = {"width": "1fr", "height": "1fr", "border": "round $primary"}
PAINTER_FOCUS = {"border": "round $accent"}
PALETTE_BOX = {"width": "44"}
PALETTE_STYLE = {"height": "1fr", "min-height": "5", "border": "round $secondary"}
PALETTE_FOCUS = {"border": "round $warning"}
AUTO = {"height": "auto"}
NOTE = {"height": "auto", "color": "$text-muted"}
LLINE = {"height": "1"}
LLABEL = {"width": "6", "color": "$text-muted"}
LGAP = {"width": "7", "padding": "0 0 0 1", "color": "$text-muted"}
LINPUT = {"width": "1fr"}
LGLYPH = {"width": "3"}
LCOST = {"width": "6"}
LSELECT = {"width": "1fr"}
LTICK = {"width": "1fr", "background": "transparent"}
LBUTTON = {"min-width": "3", "margin": "0 1 0 0"}
HIDE = {"display": "none"}
MORE_WIDTH = {"width": "7"}  # Textual lays the button out at its first label, "more…", and keeps that width

LAYER_TIPS = {
    LY.CELLS: "paint the map's cells (the legend)",
    LY.RISK: "an overworld map's risk: the digits 0-9 paint a cell's chance of an encounter (ten times the digit, in "
    "percent)",
    LY.AREAS: "an overworld map's areas, each with its own encounter table",
    LY.CEILING: "lights over the cells of the level shown (a lamp, a torch, candles), blocking nothing: painted "
    "with the ceiling's lights (each one's kind, radius, colour and blink under the palette); never drawn in a fight, "
    "only their light",
}
# the legend panel's fields (LegendPanel's widgets): id -> its tooltip
LEGEND_TIPS = {
    "lg-glyph": "the glyph in the rows: one character no other entry uses (its cells follow)",
    "lg-name": "what the narrator calls it (the bar, the door)",
    "lg-tags": "feature tags, comma separated: wall, exit, tree... (self_near / target_near)",
    "lg-cost": "cost: steps it takes to enter (empty = 1: floor); on a blocking cell it makes it crossable (a table, "
    "the bar)",
    "lg-opaque": "opaque: blocks line of sight (unset: when it blocks); a window blocks but is see-through, a crowd "
    "lets you pass but is opaque",
    "lg-cover": "cover: a defender next to it adds it to their defense against a throw or a shot over it from 2 or "
    "more cells away (low 1: a table, a bench; high 2: the bar, a dumpster). It never hides anyone; on an opaque cell "
    "it never applies",
    "lg-blocks": "nobody can stand on or pass it (a wall, the bar); with a cost it can be crossed",
    "lg-hidden": "a trap: drawn and named as floor in a fight until one of its effects goes off on the cell (it must "
    "look like floor: no blocks, cost, opaque, cover, slide or soft)",
    "lg-slide": "sliding ground (a polished floor, ice): a fighter pushed onto it skids on the same way, up to 3 more "
    "cells, until ground that doesn't slide, a wall (slammed into it) or someone. Walking is unchanged",
    "lg-soft": "soft ground (a mat 2, padded ropes 1): a hit that throws, drags or pushes someone onto it, or knocks "
    "them down on it, deals this much less damage; its own shoved effects too",
    "lg-tile": "how it is drawn (display only): a tile of the tileset, or the default its tags pick",
    "lg-under": "a wet tile's floor (a puddle, an oil spill): the tile the browser draws under its film (display only; "
    "unset: the tileset's floor)",
    "lg-remove": "remove this entry (its cells become floor)",
    "lg-between": "between levels: open air (nothing to stand on: whoever is put there falls to the level below; never "
    "on the ground level, and nothing else: no blocks, cost, effects, cover, slide, soft or hidden) or a stair up "
    "(linked to the cell right above it, on the next level; not on the top level)",
}
FIELD_TIPS = {
    "map-name": "the map's name (the map picker lists names)",
    "map-desc": "the place in a line or two, for the prose narrator (l): what it is, what it looks and smells like",
    "map-tags": "scene tags of the whole map (requires.env_tag), comma separated; merged with --env",
    "map-w": f"1-{MP.MAX_SIDE}, applied on Enter: columns are added (floor) or cropped on the right",
    "map-h": f"1-{MP.MAX_SIDE}, applied on Enter: rows are added (floor) or cropped at the bottom",
    "map-dark": "a dark map: only the legend's lights light it (their cells within reach and in sight); a throw or a "
    "shot from 2 or more cells at someone on an unlit cell is harder (+2 to the defense)",
    "map-fog": FG.DENSITY_TIP,
    "map-fog-color": FG.COLOUR_TIP,
    "map-encounters": MP.TABLE_HELP,
    "area-name": "the selected area's name",
    "area-table": MP.TABLE_HELP,
    "area-add": "a new area named as the name field says (its glyph: the name's last word's letter)",
    "cl-kind": "a fire flickers (a torch, candles); a lamp is steady, or blinks",
    "cl-light": f"its radius: it lights the cells it sees within about this many cells (1-{S.LIGHT_MAX}), in the rules "
    "too (a dark map's lit cells)",
    "cl-color": "its colour, #rrggbb (empty: the default warm light)",
    "cl-blink": "a lamp that goes dark at random moments in the browser (for the rules it is always on)",
    "cl-add": "a new ceiling light (a lamp), its glyph the first free letter; painted next",
    "cl-remove": "remove this light: every cell it hangs over loses it",
    "legend-add": "a new legend entry with an unused glyph",
    "lv-add": "add a level on top: all open air, the map's size",
    "lv-edit": "rename the level painted, move it up or down, remove it",
}


def drawing_tileset(model: object) -> dict:
    """The tileset the map side draws with (the model's: --tiles or the theme's, its unsaved edits shown)."""
    return model.drawing_tileset()  # type: ignore[attr-defined]


class MapArea:
    """The map form of the editor presenter (see the module's docstring)."""

    PAINTER_BINDINGS = PAINTER_BINDINGS  # the painter's keys and the form's (the manual's key reference reads them)
    FORM_BINDINGS = FORM_BINDINGS

    def __init__(self, ed: EditorPresenter) -> None:
        """The area of `ed`: the floor glyph painted, the cells layer, the painter's state on the presenter."""
        self.ed = ed
        self.glyph = "."
        self.layer = LY.CELLS
        self.risk = "0"
        self.area = LY.EMPTY
        self.light = LY.EMPTY  # the ceiling light painted (its glyph; `.` erases)
        self.tool: str | None = None
        self.saved: dict[int, dict] = {}  # each map's data as on disk (an undone edit isn't unsaved)
        self.size_pending = False
        state = ed.add_map(PAINTER, PM.MapState())
        state.keep_cursor = True
        state.fitted = True
        state.redraw = ed.touch  # a key the map answers itself changes the view (the cursor, the window, a level)
        self.rows: list = []

    @property
    def tileset(self) -> dict:
        """The tileset the painter, the palette and the summary draw with (the model's drawing tileset)."""
        return drawing_tileset(self.model)

    # ------------------------------------------------------------------ the parts

    @property
    def model(self) -> object:
        """The editor's model."""
        return self.ed.model

    @property
    def doc(self) -> MapDoc | None:
        """The open map (None unless the map form is up)."""
        m = self.model
        return m.map if m.mode == "map" else None  # type: ignore[attr-defined]

    @property
    def painter(self) -> PM.MapState:
        """The painter's state."""
        return self.ed.maps[PAINTER]

    def legend(self) -> dict:
        """The open map's legend ({} when it isn't an object)."""
        lg = self.doc.data.get("legend") if self.doc is not None else None
        return lg if isinstance(lg, dict) else {}

    def area_legend(self) -> dict:
        """The open map's area legend ({} without one)."""
        areas = self.doc.data.get("areas") if self.doc is not None else None
        legend = areas.get("legend") if isinstance(areas, dict) else None
        return legend if isinstance(legend, dict) else {}

    def entry(self) -> dict | None:
        """The legend entry the panel edits (the glyph painted's; None for the plain floor or none)."""
        e = self.legend().get(self.glyph)
        return e if isinstance(e, dict) else None

    # ------------------------------------------------------------------ opening

    def open(self, doc: MapDoc) -> None:
        """Edit a map in the form: name, tags, size, the painter, the palette and the legend (MapForm.select_map())."""
        m = self.model
        m.owner = m.new_owner = None  # type: ignore[attr-defined]
        m.action, m.char, m.map = None, None, doc  # type: ignore[attr-defined]
        m.mode, m.new_kind = "map", "map"  # type: ignore[attr-defined]
        self.ed.fields, self.ed.steps = {}, {}
        if id(doc) not in self.saved and not doc.source.dirty:
            self.saved[id(doc)] = copy.deepcopy(doc.data)
        if self.glyph not in ([".", *self.legend()]):
            self.glyph = "."
        self.painter.anchor = self.tool = None
        self.ed.values.pop("map-fog-color", None)
        self.show(doc.data)
        self.ed.sub_title = f"map: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def show(self, data: dict | None) -> None:
        """The painter on `data` (a new map, or its rows or legend changed): its grid again, the window refitted."""
        p = self.painter
        grid = None if data is None else MP.paint_grid(data)
        p.grid = grid
        if grid is None:
            p.shade, p.anchor, self.tool, self.rows = set(), None, None, []
            return
        p.shade = set(grid["cells"])
        self.rows = MP.stacked_rows(data)  # type: ignore[arg-type]
        if p.window is None:
            p.window = PM.Viewport()
        if p.cursor is not None and p.cursor not in p.shade:
            p.cursor = (min(p.cursor[0], grid["w"] - 1), min(p.cursor[1], grid["h"] - 1))
        if p.anchor not in p.shade:
            p.anchor = self.tool = None
        if p.fit_size is not None:
            p.refit()
        else:
            p.window.fit(grid, grid["w"], grid["h"])

    # ------------------------------------------------------------------ the view

    def view(self) -> K.Pane:
        """The map form (MapForm.compose()), from the open map."""
        doc = self.doc
        data = doc.data if doc is not None else {}
        tags = data.get("tags")
        w, h = MP.map_size(data) or ("", "")
        f = self.ed.values
        name = K.Input(
            id="map-name",
            value=data.get("name") if isinstance(data.get("name"), str) else "",
            placeholder="map name",
            compact=True,
            parts=FM.PLACEHOLDER,
            style=MINPUT,
            tooltip=FIELD_TIPS["map-name"],
        )
        line1 = K.Row(
            K.Static("name", style=MLABEL),
            name,
            K.Static("tags", style=MLABEL),
            K.Input(
                id="map-tags",
                value=", ".join(map(str, tags)) if isinstance(tags, list) else "",
                placeholder="none (scene tags: blinding, ...)",
                compact=True,
                parts=FM.PLACEHOLDER,
                style=MINPUT,
                tooltip=FIELD_TIPS["map-tags"],
            ),
            K.Static("description", style=MLABEL),
            K.Input(
                id="map-desc",
                value=data.get("description") if isinstance(data.get("description"), str) else "",
                placeholder="the place, for the narrator",
                compact=True,
                parts=FM.PLACEHOLDER,
                style=MINPUT,
                tooltip=FIELD_TIPS["map-desc"],
            ),
            classes="mapline",
            style=MAPLINE,
        )
        line2 = K.Row(
            K.Static("width", style=MLABEL),
            K.Input(
                id="map-w",
                value=f.get("map-w", str(w)),
                type=K.INTEGER,
                compact=True,
                classes="small",
                style=MSMALL,
                tooltip=FIELD_TIPS["map-w"],
            ),
            K.Static("height", style=MLABEL),
            K.Input(
                id="map-h",
                value=f.get("map-h", str(h)),
                type=K.INTEGER,
                compact=True,
                classes="small",
                style=MSMALL,
                tooltip=FIELD_TIPS["map-h"],
            ),
            K.Checkbox(
                id="map-dark",
                label="dark",
                value=data.get("dark") is True,
                compact=True,
                parts=FM.TICK,
                style={"background": "transparent"},
                tooltip=FIELD_TIPS["map-dark"],
            ),
            *self.fog_fields(data),
            classes="mapline",
            style=MAPLINE,
        )
        paint_col = K.Column(self.layer_bar(), self.level_bar(), self.painter_view(), id="paint-col", style=PAINT_COL)
        body = K.Row(paint_col, self.palette_box(), id="map-body", style=BODY)
        return K.Pane(
            id="form-map",
            body=(line1, line2, K.Static(self.status_text(), id="map-status", style=STATUS), body),
            classes="",
            style=FORM_STYLE,
            bindings=FORM_BINDINGS,
        )

    def fog_fields(self, data: dict) -> tuple[K.Component, ...]:
        """The map's fog: its density (0: none) and its colour (empty: the default)."""
        fog = data.get("fog")
        return (
            K.Static("fog", style=MLABEL),
            K.Select(
                id="map-fog",
                expanded=self.ed.opened.get("map-fog", False),
                options=tuple(FG.density_options()),
                value=FG.density_of(fog),
                prompt="fog",
                allow_blank=False,
                compact=True,
                parts=FM.CHOICE,
                style=FOG_CHOICE,
                tooltip=FIELD_TIPS["map-fog"],
            ),
            K.Input(
                id="map-fog-color",
                value=self.ed.values.get("map-fog-color", FG.colour_of(fog)),
                placeholder="#b8c2ca",
                compact=True,
                parts=FM.PLACEHOLDER,
                style=FOG_COLOUR,
                tooltip=FIELD_TIPS["map-fog-color"],
            ),
        )

    def layer_bar(self) -> K.Row:
        """The layer buttons (the one painted marked) and the map's default encounter table."""
        data = self.doc.data if self.doc is not None else {}
        buttons = [
            K.Button(
                id=f"layer-{layer}",
                label=layer,
                compact=True,
                variant="primary" if layer == self.layer else "default",
                classes="layer",
                style=LAYER_BUTTON,
                tooltip=LAYER_TIPS[layer],
            )
            for layer in LY.LAYERS
        ]
        return K.Row(
            *buttons,
            K.Static(" encounters ", style=LAYER_LABEL),
            K.Input(
                id="map-encounters",
                value=self.ed.values.get("map-encounters", LY.table_text(data.get("encounters"))),
                placeholder="the map's default encounter table",
                compact=True,
                parts=FM.PLACEHOLDER,
                style=MINPUT,
                tooltip=FIELD_TIPS["map-encounters"],
            ),
            id="layer-bar",
            style=LAYER_BAR,
        )

    def level_bar(self) -> K.Row:
        """A button per level (the one painted marked), `+` and `level…` (LevelBar)."""
        data = self.doc.data if self.doc is not None else None
        names = MP.level_names(data) if data is not None else []
        shown = self.painter.level or 0
        picks = [
            K.Button(
                id=f"level-{z}",
                label=names[z] if len(names[z]) <= MP.LEVEL_LABEL else names[z][: MP.LEVEL_LABEL - 1] + "…",
                compact=True,
                classes="lvpick -shown" if z == shown else "lvpick",
                style=LEVEL_BUTTON | (LEVEL_SHOWN if z == shown else LEVEL_HIDDEN),
                tooltip=f"paint {names[z]} (< / > on the map: the level on the left / right)",
            )
            for z in PM.level_order({"levels": len(names)})
        ]
        return K.Row(
            *picks,
            K.Button(
                id="lv-add", label="+", compact=True, classes="lvadd", style=LEVEL_BUTTON, tooltip=FIELD_TIPS["lv-add"]
            ),
            K.Button(
                id="lv-edit",
                label="level…",
                compact=True,
                classes="lvedit",
                style=LEVEL_BUTTON,
                tooltip=FIELD_TIPS["lv-edit"],
            ),
            id="level-bar",
            style=LEVEL_BAR,
        )

    def painter_view(self) -> K.Component:
        """The painter: the map with the pending shape, the anchor and the cursor (MapPainter.draw())."""
        p = self.painter
        focused = self.ed.focused == PAINTER
        if p.grid is None:
            return K.Static(Text(MP.BROKEN, "yellow"), id=PAINTER, style=PAINTER_STYLE)

        def detail(_frame: object) -> Text:
            return MP.paint_text(
                p.grid,
                self.doc.data if self.doc is not None else None,
                self.rows,
                cursor=p.cursor,
                anchor=p.anchor,
                tool=self.tool,
                window=p.window,
                tileset=self.tileset,
                layer=self.layer,
            )

        def overview() -> tuple[Text, int]:
            cols, rows = p.fit_size or (None, None)
            return PM.overview_text(
                p.grid, (), window=p.window, cursor=p.ov_cursor, cols=cols, rows=rows, glyph_rows=self.rows,
                tileset=self.tileset,
            )  # fmt: skip

        comp = map_component(
            p, detail, overview, focused=focused, style=PAINTER_STYLE, bindings=PAINTER_BINDINGS, fit=True
        )
        comp = dataclasses.replace(comp, focus_style=PAINTER_FOCUS if focused else {})
        return K.Pane(title=MAP_PANEL.title, key=MAP_PANEL.key, body=(comp,), classes="")

    def palette_options(self) -> tuple[tuple[K.Option, ...], int]:
        """The palette's options and its highlight: the legend's glyphs, or the risk digits, or the areas."""
        if self.layer == LY.RISK:
            ids = [str(d) for d in range(10)]
            opts = tuple(K.Option(d, Text(f"{d}  {int(d) * 10}%")) for d in ids)
            return opts, ids.index(self.risk if self.risk in ids else "0")
        if self.layer == LY.AREAS:
            legend = self.area_legend()
            ids = [LY.EMPTY, *legend]
            if self.area not in ids:
                self.area = LY.EMPTY
            names = {g: (a.get("name") if isinstance(a, dict) else "?") for g, a in legend.items()}
            return tuple(K.Option(g, Text(f"{g}  {names.get(g, 'no area')}")) for g in ids), ids.index(self.area)
        if self.layer == LY.CEILING:
            legend = LY.ceiling_legend(self.doc.data if self.doc is not None else None)
            ids = [LY.EMPTY, *legend]
            if self.light not in ids:
                self.light = LY.EMPTY
            return tuple(K.Option(g, Text(LY.ceiling_label(g, legend.get(g)))) for g in ids), ids.index(self.light)
        lg = self.legend()
        glyphs = ["."] + [g for g in lg if g != "."]
        if self.glyph not in glyphs:
            self.glyph = "."
        return tuple(K.Option(g, MP.palette_label(g, lg.get(g))) for g in glyphs), glyphs.index(self.glyph)

    def palette_box(self) -> K.Column:
        """The palette, the legend panel, `+ add feature` and the area panel (on the areas layer)."""
        opts, at = self.palette_options()
        self.ed.highlighted[PALETTE] = at
        palette = K.OptionList(
            id=PALETTE,
            options=opts,
            highlighted=at,
            style=PALETTE_STYLE,
            focus_style=PALETTE_FOCUS if self.ed.focused == PALETTE else {},
        )
        cells = self.layer == LY.CELLS
        area = self.area_legend().get(self.area)
        area_panel = K.Column(
            K.Input(
                id="area-name",
                value=self.ed.values.get("area-name", area.get("name", "") if isinstance(area, dict) else ""),
                placeholder="area name",
                compact=True,
                parts=FM.PLACEHOLDER,
                tooltip=FIELD_TIPS["area-name"],
            ),
            K.Input(
                id="area-table",
                value=self.ed.values.get(
                    "area-table", LY.table_text(area.get("encounters")) if isinstance(area, dict) else ""
                ),
                placeholder="its encounter table",
                compact=True,
                parts=FM.PLACEHOLDER,
                tooltip=FIELD_TIPS["area-table"],
            ),
            K.Button(id="area-add", label="+ add area", compact=True, tooltip=FIELD_TIPS["area-add"]),
            id="area-panel",
            style=AUTO | ({} if self.layer == LY.AREAS else HIDE),
        )
        return K.Column(
            K.Pane(title=GLYPHS_PANEL.title, key=GLYPHS_PANEL.key, body=(palette,), classes=""),
            self.legend_panel(shown=cells),
            K.Button(
                id="legend-add",
                label="+ add feature",
                compact=True,
                style={} if cells else HIDE,
                tooltip=FIELD_TIPS["legend-add"],
            ),
            area_panel,
            self.ceiling_panel(),
            id="palette-box",
            style=PALETTE_BOX,
        )

    def ceiling_panel(self) -> K.Column:
        """The ceiling layer's panel: the selected light's kind, radius, colour and blink (a lamp's), + add, remove."""
        light = LY.ceiling_legend(self.doc.data if self.doc is not None else None).get(self.light)
        v = self.ed.values
        fields: list[K.Component] = []
        if isinstance(light, dict):
            fire = light.get("kind") == "fire"
            fields = [
                K.Row(
                    K.Static("kind", style=LLABEL),
                    K.Select(
                        id="cl-kind",
                        expanded=self.ed.opened.get("cl-kind", False),
                        options=LY.CEILING_KIND_CHOICES,
                        value=str(light.get("kind", "lamp")),
                        prompt="kind",
                        allow_blank=False,
                        compact=True,
                        parts=FM.CHOICE,
                        style=LSELECT,
                        tooltip=FIELD_TIPS["cl-kind"],
                    ),
                    style=LLINE,
                ),
                K.Row(
                    K.Static("radius", style=LLABEL),
                    K.Input(
                        id="cl-light",
                        value=v.get("cl-light", str(light.get("light", ""))),
                        type=K.INTEGER,
                        compact=True,
                        style=LCOST,
                        tooltip=FIELD_TIPS["cl-light"],
                    ),
                    K.Static("colour", style=LGAP),
                    K.Input(
                        id="cl-color",
                        value=v.get("cl-color", str(light.get("color") or "")),
                        placeholder=PM.LIGHT_COLOR,
                        compact=True,
                        parts=FM.PLACEHOLDER,
                        style=LINPUT,
                        tooltip=FIELD_TIPS["cl-color"],
                    ),
                    style=LLINE,
                ),
                K.Row(
                    K.Checkbox(
                        id="cl-blink",
                        label="blinks",
                        value=light.get("blink") is True,
                        compact=True,
                        parts=FM.TICK,
                        style=LTICK | (HIDE if fire else {}),  # a fire flickers of itself: no blink
                        tooltip=FIELD_TIPS["cl-blink"],
                    ),
                    K.Button(
                        id="cl-remove", label="remove", compact=True, style=LBUTTON, tooltip=FIELD_TIPS["cl-remove"]
                    ),
                    style=LLINE,
                ),
            ]
        return K.Column(
            *fields,
            K.Button(id="cl-add", label="+ add light", compact=True, tooltip=FIELD_TIPS["cl-add"]),
            id="ceiling-panel",
            style=AUTO | ({} if self.layer == LY.CEILING else HIDE),
        )

    def legend_panel(self, *, shown: bool) -> K.Column:
        """The legend entry panel (`legend-entry`): the glyph painted's entry, or the floor's note."""
        e = self.entry()
        note = MP.FLOOR_NOTE if self.glyph == "." and self.doc is not None else ""
        if e is None:
            fields = K.Column(id="legend-fields", style=AUTO | HIDE)
            return K.Column(
                fields,
                K.Static(note, id="legend-note", style=NOTE),
                id="legend-entry",
                style=AUTO | ({} if shown else HIDE),
            )
        v = self.ed.values
        tags, cost, op, cov, own = e.get("tags"), e.get("cost"), e.get("opaque"), e.get("cover"), e.get("tile")

        def inp(cid: str, value: str, placeholder: str, style: dict, **kw: object) -> K.Input:
            return K.Input(
                id=cid,
                value=v.get(cid, value),
                placeholder=placeholder,
                compact=True,
                parts=FM.PLACEHOLDER,
                style=style,
                tooltip=LEGEND_TIPS[cid],
                **kw,  # type: ignore[arg-type]
            )

        def choice(cid: str, options: list, value: object, prompt: str) -> K.Select:
            val = K.BLANK if value is None else str(value)
            return K.Select(
                id=cid,
                expanded=self.ed.opened.get(cid, False),
                options=tuple((label, str(x)) for label, x in options),
                value=val,
                prompt=prompt,
                compact=True,
                parts=FM.CHOICE,
                style=LSELECT,
                tooltip=LEGEND_TIPS[cid],
            )

        def tick(cid: str, label: str, value: bool) -> K.Checkbox:  # noqa: FBT001  the tick's value
            return K.Checkbox(
                id=cid, label=label, value=value, compact=True, parts=FM.TICK, style=LTICK, tooltip=LEGEND_TIPS[cid]
            )

        def lline(*items: K.Component) -> K.Row:
            return K.Row(*items, classes="lline", style=LLINE)

        tile_opts = MP.tile_options(self.tileset, own)
        default = MP.default_tile(self.tileset, self.glyph, e)
        fields = K.Column(
            lline(
                K.Static("glyph", style=LLABEL),
                inp("lg-glyph", self.glyph, "", LGLYPH, max_length=1),
                K.Static("name", style=LGAP),
                inp("lg-name", str(e.get("name", "")), "name", LINPUT),
            ),
            lline(
                K.Static("tags", style=LLABEL),
                inp("lg-tags", ", ".join(map(str, tags)) if isinstance(tags, list) else "", "none", LINPUT),
            ),
            lline(
                K.Static("cost", style=LLABEL),
                inp("lg-cost", str(cost) if cost is not None else "", "1", LCOST, type=K.INTEGER),
                K.Static("sight", style=LGAP),
                choice("lg-opaque", MP.SIGHT_CHOICES, None if op is None else MP.SIGHT_OF[bool(op)], "as blocks"),
            ),
            lline(
                K.Static("cover", style=LLABEL),
                choice("lg-cover", MP.COVER_CHOICES, cov if cov in (1, 2) else None, "no cover"),
                K.Static("ground", style=LGAP),
                choice("lg-soft", MP.SOFT_CHOICES, e["soft"] if e.get("soft") in (1, 2) else None, "hard"),
            ),
            lline(
                tick("lg-blocks", "blocks", bool(e.get("blocks"))),
                tick("lg-hidden", "hidden", bool(e.get("hidden"))),
                tick("lg-slide", "slide", e.get("slide") is True),
            ),
            lline(
                K.Static("tile", style=LLABEL),
                choice("lg-tile", tile_opts, own if isinstance(own, str) else None, f"(default: {default})"),
                K.Static("under", style=LGAP),
                choice("lg-under", MP.under_options(self.tileset, e.get("under")), e.get("under"), "the floor"),
            ),
            lline(
                K.Button(
                    id="lg-more",
                    classes="lmore",
                    label=MP.more_label(e),
                    compact=True,
                    style=LBUTTON | MORE_WIDTH,
                    tooltip=MP.more_tooltip(e),
                ),
                K.Button(
                    id="lg-remove",
                    label="remove",
                    compact=True,
                    classes="ldel",
                    style=LBUTTON,
                    tooltip=LEGEND_TIPS["lg-remove"],
                ),
                choice("lg-between", MP.BETWEEN_CHOICES, MP.between_of(e), "levels: none"),
            ),
            id="legend-fields",
            style=AUTO,
        )
        return K.Column(
            fields,
            K.Static("", id="legend-note", style=NOTE | HIDE),
            id="legend-entry",
            style=AUTO | ({} if shown else HIDE),
        )

    # ------------------------------------------------------------------ the status line, the summary, the lint

    def status_text(self) -> Text:
        """The line above the painter: the cursor's cell, the glyph and the tool being drawn (show_map_status())."""
        p = self.painter
        t = Text()
        if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
            t.append(f"{R.fmt_cell(p.cursor, p.grid)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
        if self.layer != LY.CELLS and p.grid is not None and p.cursor is not None:
            rows = MP.layer_rows(self.doc.data if self.doc is not None else None, p.grid, self.layer)
            x, y = p.cursor
            ch = rows[y][x] if y < len(rows) else LY.EMPTY
            if self.layer == LY.RISK:
                t.append(f"risk {int(ch) * 10 if ch.isdigit() else 0}%   ", "magenta")
                t.append("painting risk ", "dim").append(self.risk, "bold")
                t.append("   0-9 paint, r fill, o outline, - line, e pick", "dim")
            elif self.layer == LY.CEILING:
                legend = LY.ceiling_legend(self.doc.data if self.doc is not None else None)
                t.append(f"{LY.ceiling_label(ch, legend.get(ch)).split('  ', 1)[1]}   ", "magenta")
                t.append("painting light ", "dim").append(self.light, "bold")
            else:
                area = self.area_legend().get(ch)
                t.append(f"{area.get('name') if isinstance(area, dict) else 'no area'}   ", "magenta")
                t.append("painting area ", "dim").append(self.area, "bold")
            return t
        t.append("painting ", "dim").append(self.glyph, "bold")
        if p.anchor is not None and self.tool is not None:
            t.append(
                f"   {self.tool} from {R.fmt_cell(p.anchor)}: {MP.TOOL_KEYS[self.tool]} again to apply, Esc to drop",
                "cyan",
            )
        else:
            t.append("   space paint, r fill, o outline, - line, e pick, ctrl+z undo", "dim")
        return t

    def problems(self, doc: MapDoc) -> tuple[list, list]:
        """The map's lint (the model's: balance.lint_map() with the other maps and every action the editor holds)."""
        return self.model.map_problems(doc)  # type: ignore[attr-defined]

    def changed(self) -> None:
        """The map's checks and its summary in the right column, its unsaved mark from what it holds."""
        doc = self.doc
        if doc is None:
            return
        if id(doc) in self.saved:  # an edit undone isn't unsaved
            doc.source.dirty = doc.new or doc.data != self.saved[id(doc)]
        self.ed.problems = PR.lint_text(*self.problems(doc))
        self.ed.stats = self.summary(doc)

    def summary(self, doc: MapDoc) -> Text:
        """Size, cells to stand on and blocking, exits, regions, and the selected glyph's entry (show_map_summary())."""
        grid = self.painter.grid
        t = Text()
        t.append(f"{doc.name}", "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        if grid is None:
            return t.append("The rows or the legend are broken: no summary.\n", "yellow")
        cells = grid["cells"].values()
        stand = sum(not c["blocks"] for c in cells)
        exits = [
            R.fmt_cell(c)
            for c, e in sorted(grid["cells"].items(), key=lambda i: (i[0][1], i[0][0]))
            if "exit" in e["tags"]
        ]
        regions = B.map_regions(grid)
        t.append("Size ", "bold").append(f"{grid['w']}x{grid['h']}\n")
        if R.leveled(grid):
            t.append("Levels ", "bold").append(", ".join(MP.level_names(doc.data)) + "\n")
        t.append("Cells ", "bold").append(f"{stand} to stand on, {len(grid['cells']) - stand} blocking")
        if hidden := len(grid.get("hidden_cells", ())):
            t.append(f", {hidden} hidden (traps the fight sees as floor)")
        t.append("\n")
        shown = MP.EXITS_SHOWN
        t.append("Exits ", "bold").append(
            (f"{len(exits)}: " + ", ".join(exits[:shown]) + (" ..." if len(exits) > shown else "")) if exits else "none"
        )
        t.append("\n")
        t.append("Regions ", "bold").append(", ".join(str(len(r)) for r in regions[:8]) or "none")
        t.append(" (cells you can walk between)\n" if len(regions) > 1 else "\n", "dim")
        g = self.glyph
        lg = self.legend()
        e = lg.get(g) if isinstance(lg.get(g), dict) else (MP.FLOOR if g == "." else {})
        t.append("\nPainting ", "bold").append(f"{g}  {e.get('name', '?')}")
        extra = [f"tags {', '.join(e['tags'])}"] if e.get("tags") else []
        extra += ["blocks"] if e.get("blocks") else []
        extra += [MP.terrain_words(e)] if MP.terrain_words(e) else []
        t.append(f"  ({'; '.join(extra)})\n" if extra else "\n", "dim")
        t.append("\nTiles ", "bold").append(f"({self.tileset['name']})\n", "dim")
        for g2, x in lg.items():
            if isinstance(x, dict):
                name, how = MP.resolved_tile(self.tileset, g2, x)
                t.append(f"  {g2}  {x.get('name', '?')}: ").append(f"{name} ({how})\n", "dim")
        terrain = [(g2, x) for g2, x in lg.items() if isinstance(x, dict) and MP.terrain_words(x)]
        if terrain:
            t.append("\nTerrain\n", "bold")
            for g2, x in terrain:
                t.append(f"  {g2}  {x.get('name', '?')}: ").append(MP.terrain_words(x) + "\n", "dim")
        t.append(
            "\nSaving a map changes no saved fight (fight.state, fight.settings): a fight resumed on it "
            "loads the new version.\n",
            "dim",
        )
        return t

    def help_of(self, cid: str) -> Text | None:
        """The help line for the map form's component `cid` (the painter's keys, a field's tooltip), else None."""
        if cid == PAINTER:
            return Text.assemble(("map", "bold"), "  ", MP.PAINTER_HELP)
        if cid == "lg-more" and (e := self.entry()) is not None:
            return Text(MP.more_tooltip(e))
        tip = FIELD_TIPS.get(cid) or LEGEND_TIPS.get(cid) or LAYER_TIPS.get(cid.removeprefix("layer-"))
        return Text(tip) if tip else None

    def after_edit(self, *, rows: bool = True, legend: bool = False) -> None:
        """A change to the map's rows, legend or levels (an undo too): drawn again, unsaved, linted."""
        doc = self.doc
        if doc is None:
            return
        doc.source.dirty = True
        if legend:
            self.drop_entry_values()
        if rows or legend:
            self.show(doc.data)
        for k in ("map-w", "map-h"):
            self.ed.values.pop(k, None)
        self.ed.show_json()
        self.changed()

    def drop_entry_values(self) -> None:
        """The legend panel's typed values forgotten: it shows the entry as it is now."""
        for k in list(self.ed.values):
            if k.startswith("lg-"):
                del self.ed.values[k]

    # ------------------------------------------------------------------ events

    IDS = frozenset(
        {
            "map-name", "map-tags", "map-desc", "map-w", "map-h", "map-dark", "map-fog", "map-fog-color",
            "map-encounters",
            "area-name", "area-table", "cl-kind", "cl-light", "cl-color", "cl-blink", "cl-add", "cl-remove",
            "area-add", "legend-add", PALETTE, PAINTER, "lv-add", "lv-edit", *LEGEND_TIPS,
            *(f"layer-{x}" for x in LY.LAYERS), "lg-more",
        }
    )  # fmt: skip

    def owns(self, cid: str) -> bool:
        """Whether component `cid` is the map form's."""
        return cid in self.IDS or cid.startswith("level-")

    def on_changed(self, cid: str, value: str) -> None:
        """A typed value or a pick: the name or tags, a legend field (the size waits for Enter)."""
        doc = self.doc
        if doc is None:
            return
        if cid in ("map-name", "map-tags", "map-desc"):
            self.ed.values.pop(cid, None)
            self.field_changed(cid, value)
        elif cid in ("map-fog", "map-fog-color"):
            self.fog_changed(cid, value)
        elif cid == "area-name":
            self.area_name_changed(value)
        elif cid.startswith("cl-"):
            self.ceiling_changed(cid, value)
        elif cid.startswith("lg-"):
            self.legend_changed(cid, value)

    def on_toggled(self, cid: str, on: bool) -> None:  # noqa: FBT001  the tick's state
        """The map's dark, or a legend tick."""
        if cid == "map-dark":
            self.dark_changed(dark=on)
        elif cid.startswith("lg-"):
            self.legend_changed(cid, on)
        elif cid == "cl-blink":
            self.ceiling_changed(cid, on)
        self.ed.selected.pop(cid, None)  # the view says the tick from the data

    def on_submitted(self, cid: str) -> bool:
        """Enter in the width or height (resize) or a table; whether it was the form's."""
        if cid in ("map-w", "map-h"):
            self.apply_size()
            return True
        if cid in ("map-encounters", "area-table"):
            self.table_entered(cid)
            return True
        return False

    def on_highlighted(self, cid: str, option: str) -> None:
        """The palette's highlight moved: paint with that glyph (digit, area), its entry in the panel."""
        if cid != PALETTE or self.doc is None:
            return
        if self.layer == LY.RISK:
            self.risk = option
        elif self.layer == LY.AREAS:
            self.area = option
            for k in ("area-name", "area-table"):
                self.ed.values.pop(k, None)
        elif self.layer == LY.CEILING:
            self.light = option
            self.drop_ceiling_values()
        else:
            if option != self.glyph:
                self.drop_entry_values()
            self.glyph = option
            self.ed.stats = self.summary(self.doc)

    def on_pressed(self, cid: str) -> None:
        """A layer, + add area, + add feature, the legend panel's remove and more…, the level bar."""
        if cid.startswith("layer-"):
            self.set_layer(cid.removeprefix("layer-"))
        elif cid == "area-add":
            self.add_area()
        elif cid == "cl-add":
            self.add_ceiling_light()
        elif cid == "cl-remove":
            self.remove_ceiling_light()
        elif cid == "legend-add":
            self.add_legend()
        elif cid == "lg-remove":
            self.remove_legend()
        elif cid == "lg-more":
            self.open_detail()
        elif cid.startswith("level-"):
            self.select_level(int(cid.removeprefix("level-")))
            self.ed.focused = PAINTER
        elif cid == "lv-add":
            self.add_level()
        elif cid == "lv-edit":
            self.edit_level()

    def on_map(self, event: EV.MapEvent) -> None:
        """Enter or a click: a stroke on the cell; Esc: the anchor dropped."""
        if isinstance(event, EV.MapPicked):
            self.stroke([event.cell])
        elif isinstance(event, EV.MapCleared):
            self.painter.anchor = self.tool = None

    # ------------------------------------------------------------------ painting

    def action_paint(self) -> None:
        """Space: the selected glyph on the cursor's cell."""
        p = self.painter
        if p.grid is not None and p.cursor is not None and not p.overview:
            self.stroke([p.cursor])

    def action_tool(self, kind: str) -> None:
        """First press: the anchor; the second press of the same key applies the shape to the cursor."""
        p = self.painter
        if p.grid is None or p.cursor is None or p.overview:
            return
        if p.anchor is None or self.tool != kind:
            p.anchor, self.tool = p.cursor, kind
            return
        cells = MP.SHAPES[kind](p.anchor, p.cursor)
        p.anchor = self.tool = None
        self.stroke(cells)

    def action_digit(self, d: int) -> None:
        """A digit on the risk layer: that risk on the cursor's cell (and the shapes paint it next)."""
        p = self.painter
        if self.layer != LY.RISK or p.grid is None or p.cursor is None or p.overview:
            return
        self.risk = str(d)
        self.stroke([p.cursor])

    def action_eyedrop(self) -> None:
        """`e`: the glyph under the cursor (on a layer, its risk digit or area glyph); the palette follows."""
        p = self.painter
        if p.grid is None or p.cursor is None:
            return
        x, y = p.cursor
        if self.layer != LY.CELLS:
            rows = MP.layer_rows(self.doc.data if self.doc is not None else None, p.grid, self.layer)
            ch = rows[y][x] if y < len(rows) else LY.EMPTY
            if self.layer == LY.RISK:
                self.risk = "0" if ch == LY.EMPTY else ch
            elif self.layer == LY.CEILING:
                self.light = ch
                self.drop_ceiling_values()
            else:
                self.area = ch
            return
        self.drop_entry_values()
        self.glyph = self.rows[y][x]
        if self.doc is not None:
            self.ed.stats = self.summary(self.doc)

    def stroke(self, cells: list[tuple[int, int]]) -> None:
        """A paint stroke on `cells`: one undo step, then drawn again and linted (map_stroke())."""
        p, doc = self.painter, self.doc
        if doc is None or p.grid is None:
            return
        if self.layer != LY.CELLS:
            self.layer_stroke(cells)
            return
        on_ground = any(y < p.grid["h"] for _x, y in cells)
        if doc.paint(cells, self.glyph):
            if on_ground and self.glyph in MP.open_glyphs(self.legend()):
                self.ed.notify(
                    f"`{self.glyph}` is open air on the ground level: nothing is below it (the map can't be saved so)",
                    WARNING,
                )
            self.after_edit()

    def layer_stroke(self, cells: list[tuple[int, int]]) -> None:
        """A stroke on the risk or area layer: the digit or area glyph on `cells` (made on the first paint)."""
        p, doc = self.painter, self.doc
        w, h = p.grid["w"], p.grid["h"]  # type: ignore[index]
        if self.layer == LY.CEILING:  # every level's: the cells are on the level shown
            trial = copy.deepcopy(doc.data)  # type: ignore[union-attr]
            if LY.paint_ceiling(trial, cells, self.light, w, h):
                doc.snapshot()  # type: ignore[union-attr]
                LY.paint_ceiling(doc.data, cells, self.light, w, h)  # type: ignore[union-attr]
                self.after_edit()
            return
        cells = [(x, y) for x, y in cells if 0 <= y < h]
        if self.layer == LY.RISK:
            ch = LY.EMPTY if self.risk == "0" else self.risk
            old = LY.fitted(doc.data.get("risk"), w, h)  # type: ignore[union-attr]
        else:
            ch = self.area
            old = LY.fitted((doc.data.get("areas") or {}).get("rows"), w, h)  # type: ignore[union-attr]
        new = LY.paint(old, cells, ch)
        key = "risk" if self.layer == LY.RISK else "areas"
        if new == old and key in doc.data:  # type: ignore[union-attr]
            return
        doc.snapshot()  # type: ignore[union-attr]
        if self.layer == LY.RISK:
            doc.data["risk"] = new  # type: ignore[union-attr]
        else:
            areas = doc.data.get("areas") if isinstance(doc.data.get("areas"), dict) else {}  # type: ignore[union-attr]
            doc.data["areas"] = {"rows": new, "legend": areas.get("legend", {})}  # type: ignore[union-attr]
        self.after_edit()

    def action_undo(self) -> None:
        """ctrl+z on a map: undo."""
        doc = self.doc
        if doc is not None and doc.step_back():
            self.after_edit(legend=True)
            self.changed()
        elif doc is not None:
            self.ed.notify("Nothing to undo")

    def action_redo(self) -> None:
        """ctrl+y on a map: redo."""
        doc = self.doc
        if doc is not None and doc.step_forward():
            self.after_edit(legend=True)
        elif doc is not None:
            self.ed.notify("Nothing to redo")

    # ------------------------------------------------------------------ layers and levels

    def set_layer(self, layer: str) -> None:
        """Paint `layer` from now on: the palette, the panel and the painter follow."""
        self.layer = layer
        self.painter.anchor = self.tool = None
        for k in ("area-name", "area-table"):
            self.ed.values.pop(k, None)
        self.drop_ceiling_values()

    # ------------------------------------------------------------------ the ceiling (ceiling-lights)

    def drop_ceiling_values(self) -> None:
        """The ceiling panel's typed values forgotten: it shows the selected light as it is now."""
        for k in ("cl-light", "cl-color"):
            self.ed.values.pop(k, None)

    def add_ceiling_light(self) -> None:
        """+ add light: a new lamp preset, its glyph the first free letter; painted next."""
        doc = self.doc
        if doc is None or self.painter.grid is None:
            return
        legend = LY.ceiling_legend(doc.data)
        g = LY.new_ceiling_glyph(legend)
        if g is None:
            self.ed.notify("No glyph left for another ceiling light", ERROR)
            return
        w, h = self.painter.grid["w"], self.painter.grid["h"]
        doc.snapshot()
        rows = LY.fitted(LY.ceiling_of(doc.data).get("rows"), w, h)
        doc.data["ceiling"] = {"rows": rows, "legend": {**legend, g: dict(LY.NEW_CEILING_LIGHT)}}
        self.light = g
        self.drop_ceiling_values()
        self.after_edit(rows=False)

    def remove_ceiling_light(self) -> None:
        """The selected ceiling light removed: its preset and every cell it hangs over."""
        doc = self.doc
        legend = LY.ceiling_legend(doc.data if doc is not None else None)
        if doc is None or self.light not in legend:
            return
        doc.snapshot()
        LY.erase_ceiling_glyph(doc.data, self.light)
        del legend[self.light]
        self.light = LY.EMPTY
        self.drop_ceiling_values()
        self.after_edit()

    def ceiling_changed(self, cid: str, value: object) -> None:
        """The ceiling panel's kind, radius, colour or blink: written into the selected light (one undo step)."""
        doc = self.doc
        light = LY.ceiling_legend(doc.data if doc is not None else None).get(self.light)
        if doc is None or not isinstance(light, dict):
            return
        new = dict(light)
        if cid == "cl-kind" and value in ("fire", "lamp"):
            new["kind"] = value
            if value == "fire":
                new.pop("blink", None)  # a fire flickers of itself
        elif cid == "cl-light":
            text = str(value).strip()
            if not text.isdigit() or not 1 <= int(text) <= S.LIGHT_MAX:
                return  # half typed: wait for a radius
            new["light"] = int(text)
        elif cid == "cl-color":
            text = str(value).strip()
            if text and not S.COLOUR.fullmatch(text):
                return  # half typed: wait for #rrggbb
            new.pop("color", None)
            new |= {"color": text} if text else {}
        elif cid == "cl-blink":
            new.pop("blink", None)
            new |= {"blink": True} if value and new.get("kind") == "lamp" else {}
        if new == light:
            return
        doc.snapshot()
        light.clear()
        light.update(new)
        self.after_edit(rows=False)

    def add_area(self) -> None:
        """+ add area: a new area named as the name field says, its glyph picked from the name; painted next."""
        doc = self.doc
        if doc is None or self.painter.grid is None:
            return
        area = self.area_legend().get(self.area)
        typed = self.ed.values.get("area-name", area.get("name", "") if isinstance(area, dict) else "")
        name = typed.strip() or "an area"
        legend = self.area_legend()
        g = LY.new_area_glyph(name, legend)
        if g is None:
            self.ed.notify("No glyph left for another area", ERROR)
            return
        w, h = self.painter.grid["w"], self.painter.grid["h"]
        doc.snapshot()
        areas = doc.data.get("areas") if isinstance(doc.data.get("areas"), dict) else {}
        doc.data["areas"] = {"rows": LY.fitted(areas.get("rows"), w, h), "legend": {**legend, g: {"name": name}}}
        self.area = g
        for k in ("area-name", "area-table"):
            self.ed.values.pop(k, None)
        self.after_edit(legend=True)

    def area_name_changed(self, value: str) -> None:
        """The area panel's name: the selected area renamed (nothing selected: the name a new area takes)."""
        area = self.area_legend().get(self.area)
        if not isinstance(area, dict) or not value.strip() or area.get("name") == value.strip():
            return
        self.doc.snapshot()  # type: ignore[union-attr]
        area["name"] = value.strip()
        self.ed.values.pop("area-name", None)
        self.after_edit(rows=False)

    def table_entered(self, cid: str) -> None:
        """A table typed (Enter): the map's default table, or the selected area's."""
        doc = self.doc
        if doc is None:
            return
        entries, why = LY.parse_table(self.ed.values.get(cid, ""), LY.scenario_file)
        if why is not None:
            self.ed.notify(why, ERROR)
            return
        self.ed.values.pop(cid, None)
        if cid == "map-encounters":
            if entries == (doc.data.get("encounters") or []):
                return
            doc.snapshot()
            if entries:
                doc.data["encounters"] = entries
            else:
                doc.data.pop("encounters", None)
        else:
            area = self.area_legend().get(self.area)
            if not isinstance(area, dict) or entries == (area.get("encounters") or []):
                return
            doc.snapshot()
            if entries:
                area["encounters"] = entries
            else:
                area.pop("encounters", None)
        self.after_edit(rows=False)

    def select_level(self, z: int) -> None:
        """Paint level `z` (the painter shows it)."""
        p = self.painter
        if p.grid is not None and p.show_level(z):
            p.follow, p.overview = False, False

    def add_level(self) -> None:
        """`+`: a level on top, all open air (the legend's open-air entry, made when missing); the painter on it."""
        doc = self.doc
        if doc is None:
            return
        data, size = doc.data, MP.map_size(doc.data)
        levels = MP.map_levels(data)
        if size is None or levels is None or not isinstance(data.get("legend"), dict):
            self.ed.notify("Fix the rows in the JSON tab first", ERROR)
            return
        lg = data["legend"]
        g = next((x for x in lg if x in MP.open_glyphs(lg)), None)
        new = None if g is not None else next((c for c in MP.OPEN_GLYPHS if c not in lg), None)
        if g is None and new is None:
            self.ed.notify("No free glyph left for open air", WARNING)
            return
        doc.snapshot()
        if g is None:
            g, lg[new] = new, MP.open_air_entry(self.tileset)
        names = set(MP.level_names(data))
        n = len(levels) + 1
        while f"Level {n}" in names:
            n += 1
        data["levels"] = [*levels, {"name": f"Level {n}", "rows": [g * size[0]] * size[1]}]
        self.after_edit(legend=new is not None)
        self.select_level(len(levels) + 1)

    def edit_level(self) -> None:
        """`level…`: rename the level painted, move it up or down or remove it (the ground stays first)."""
        doc = self.doc
        if doc is None or self.painter.grid is None:
            return
        z, names = self.painter.level or 0, MP.level_names(doc.data)
        asks = [Ask("name", label="name", default=names[z])]
        if z:
            asks.append(Ask("move", "select", "this level", default="stay", options=MP.LEVEL_MOVES))

        def check(values: dict) -> str | None:
            move = values.get("move")
            if not values["name"]:
                return "A level needs a name."
            if move == "up" and z == len(names) - 1:
                return "It is the top level already."
            if move == "down" and z == 1:
                return "The ground level stays at the bottom: level 1 can't go below it."
            return None

        def done(values: dict) -> None:
            if self.doc is not doc:
                return
            if values.get("move") == "remove":
                self.remove_level(doc, z)
                return
            self.change_level(doc, z, values["name"], {"up": 1, "down": -1}.get(values.get("move"), 0))

        heading = f"Level {z}: {names[z]}" if z else f"The ground level: {names[0]}"
        self.ed.ask(asks, heading, check, done, create="Apply")

    def change_level(self, doc: MapDoc, z: int, name: str, step: int) -> None:
        """Level `z` renamed `name` (the ground: `ground_name`) and moved `step` levels (one undo step)."""
        data = doc.data
        renamed = name != MP.level_names(data)[z]
        if not renamed and not step:
            return
        doc.snapshot()
        if renamed and z == 0:
            data["ground_name"] = name
        elif renamed:
            data["levels"][z - 1]["name"] = name
        if step:
            lv = data["levels"]
            lv[z - 1], lv[z - 1 + step] = lv[z - 1 + step], lv[z - 1]
        self.after_edit()
        self.select_level(z + step)

    def remove_level(self, doc: MapDoc, z: int) -> None:
        """Level `z` (never the ground) removed, once confirmed (one undo step); the painter on the level below."""
        name = MP.level_names(doc.data)[z]

        def go() -> None:
            if self.doc is not doc:
                return
            doc.snapshot()
            del doc.data["levels"][z - 1]
            if not doc.data["levels"]:
                doc.data.pop("levels")
            self.after_edit()
            self.select_level(z - 1)

        self.ed.confirm(
            f"Remove the level {name!r} and everything painted on it? (Not saved until ctrl+s)", "Remove", go
        )

    # ------------------------------------------------------------------ the fields

    def field_changed(self, cid: str, value: str) -> None:
        """Name, description and scene tags; untouched values write nothing back (an empty description: no key)."""
        doc = self.doc
        data = doc.data  # type: ignore[union-attr]
        if cid == "map-name":
            if value == data.get("name"):
                return
            data["name"] = value
        elif cid == "map-desc":
            text = value.strip()
            if text == (data.get("description") or ""):
                return
            if text:
                data["description"] = text
            else:
                data.pop("description", None)
        else:
            new = [t.strip() for t in value.split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []) and (new or "tags" not in data):
                return
            if new:
                data["tags"] = new
            else:
                data.pop("tags", None)
        doc.source.dirty = True  # type: ignore[union-attr]
        self.ed.show_json()
        self.changed()

    def dark_changed(self, *, dark: bool) -> None:
        """The map's dark tick: `"dark": true`, or no key (one undo step; the same value writes nothing)."""
        doc = self.doc
        if doc is None or dark == (doc.data.get("dark") is True):
            return
        doc.snapshot()
        if dark:
            doc.data["dark"] = True
        else:
            doc.data.pop("dark", None)
        self.after_edit()

    def fog_changed(self, cid: str, value: object) -> None:
        """The fog's density or colour: `"fog": {"density": d, "color": c}`, no key at 0 (one undo step a change)."""
        doc = self.doc
        if doc is None:
            return
        old = doc.data.get("fog")
        density = value if cid == "map-fog" else FG.density_of(old)
        colour = value if cid == "map-fog-color" else self.ed.values.get("map-fog-color", FG.colour_of(old))
        new = FG.fog_record(density, colour)
        if new == old:
            return
        doc.snapshot()
        if new is None:
            doc.data.pop("fog", None)
        else:
            doc.data["fog"] = new
        self.after_edit(rows=False)

    def apply_size(self) -> None:
        """Width / height on Enter: grow with floor on the right and at the bottom, crop there (asking first)."""
        doc = self.doc
        if doc is None or self.size_pending:
            return
        data = doc.data
        cur = MP.map_size(data)
        try:
            w, h = (int(self.ed.values.get(f"map-{k}", str((cur or ("", ""))[i]))) for i, k in enumerate("wh"))
        except ValueError:
            self.reset_size()
            return
        if cur is None:
            self.ed.notify("Fix the rows in the JSON tab first", ERROR)
            self.reset_size()
            return
        if (w, h) == cur:
            self.reset_size()
            return
        if not (1 <= w <= MP.MAX_SIDE and 1 <= h <= MP.MAX_SIDE):
            self.ed.notify(f"Width and height go from 1 to {MP.MAX_SIDE}", ERROR)
            self.reset_size()
            return

        def go() -> None:
            self.size_pending = False
            if self.doc is not doc:
                return
            doc.snapshot()
            MP.each_rows(doc.data, lambda rows: MP.resize_rows(rows, w, h))
            LY.resize_ceiling(doc.data, w, h)
            self.after_edit()

        if lost := MP.lost_cells(data, w, h):
            self.size_pending = True

            def answered(ok: bool) -> None:  # noqa: FBT001  the question's answer
                self.size_pending = False
                if ok:
                    go()
                else:
                    self.reset_size()

            self.ed.show(
                self.ed.confirm_presenter(
                    f"Cropping to {w}x{h} loses {lost} cell{'s' if lost != 1 else ''} that aren't floor. Crop? (Not "
                    "saved until ctrl+s)",
                    "Crop",
                ),
                answered,
            )
            return
        go()

    def reset_size(self) -> None:
        """The size fields show the map's size again."""
        self.ed.values.pop("map-w", None)
        self.ed.values.pop("map-h", None)

    # ------------------------------------------------------------------ the legend panel

    def legend_changed(self, cid: str, value: object) -> None:  # noqa: PLR0911, PLR0912, PLR0915  one case per field
        """A legend panel's field changed: written into its entry, then drawn again and linted."""
        doc, e = self.doc, self.entry()
        if doc is None or e is None:
            return
        g = self.glyph
        if cid == "lg-glyph":
            self.rename_glyph(str(value))
            return
        pick = None if value == K.BLANK else value
        changed, redraw = False, False
        if cid == "lg-name":
            if value != e.get("name"):
                e["name"] = value
                changed = True
        elif cid == "lg-tags":
            new = [t.strip() for t in str(value).split(",") if t.strip()]
            if new != (e.get("tags") if isinstance(e.get("tags"), list) else []):
                e["tags"] = new  # an empty list is written as [] (the shipped maps' style)
                changed = redraw = True
        elif cid == "lg-blocks":
            if bool(value) != bool(e.get("blocks")):
                doc.snapshot()
                if value:
                    e["blocks"] = True
                else:
                    e.pop("blocks", None)
                changed = redraw = True
        elif cid == "lg-hidden":
            if bool(value) == bool(e.get("hidden")):
                return
            if value and (rule := MP._not_floor_like(e)):  # noqa: SLF001  the legend's own check
                self.ed.notify(f"legend {g!r}: {rule}", ERROR)
                return
            doc.snapshot()
            if value:
                e["hidden"] = True
            else:
                e.pop("hidden", None)
            changed = redraw = True
        elif cid == "lg-cost":
            text = str(value).strip()
            try:
                new_cost = int(text) if text else None
            except ValueError:
                return  # half typed ("-"): wait for a number
            changed = redraw = MP._set_legend_key(doc, e, "cost", new_cost)  # noqa: SLF001
        elif cid == "lg-tile":
            changed = redraw = MP._set_legend_key(doc, e, "tile", pick)  # noqa: SLF001
        elif cid == "lg-under":
            changed = redraw = MP._set_legend_key(doc, e, "under", pick)  # noqa: SLF001
        elif cid == "lg-opaque":
            changed = MP._set_legend_key(doc, e, "opaque", None if pick is None else pick == "opaque")  # noqa: SLF001
        elif cid == "lg-cover":
            new = None if pick is None else int(str(pick))
            if new == e.get("cover") and (new is not None or "cover" not in e):
                return
            if new and e.get("hidden"):
                self.ed.values.pop(cid, None)
                self.ed.notify(f"legend {g!r}: {MP.HIDDEN_COVER}", ERROR)
                return
            doc.snapshot()
            if new is None:
                e.pop("cover", None)
            else:
                e["cover"] = new
            changed = True
        elif cid == "lg-slide":
            if bool(value) == (e.get("slide") is True):
                return
            if value and e.get("hidden"):
                self.ed.notify(f"legend {g!r}: {MP.HIDDEN_GROUND}", ERROR)
                return
            changed = MP._set_legend_key(doc, e, "slide", True if value else None)  # noqa: SLF001
        elif cid == "lg-soft":
            new = None if pick is None else int(str(pick))
            if new and e.get("hidden"):
                self.ed.values.pop(cid, None)
                self.ed.notify(f"legend {g!r}: {MP.HIDDEN_GROUND}", ERROR)
                return
            changed = MP._set_legend_key(doc, e, "soft", new)  # noqa: SLF001
        elif cid == "lg-between":
            cur = MP.between_of(e)
            if pick == cur:
                return
            if why := MP.between_problem(pick, g, e, doc.data):  # type: ignore[arg-type]
                self.ed.values.pop(cid, None)
                self.ed.notify(f"legend {g!r}: {why}", ERROR)
                return
            doc.snapshot()
            e.pop("open", None)
            e.pop("up", None)
            if pick is not None:
                e[str(pick)] = True
            changed = redraw = True
        if not changed:
            return
        if cid not in ("lg-name", "lg-tags", "lg-cost"):
            self.ed.values.pop(cid, None)
        doc.source.dirty = True
        if redraw:
            self.show(doc.data)
        self.ed.show_json()
        self.changed()

    def rename_glyph(self, new: str) -> None:
        """A legend entry's glyph changed: its cells follow (one undo step). A taken or blank glyph is refused."""
        old, lg, doc = self.glyph, self.legend(), self.doc
        if new in (old, ""):
            return
        self.ed.values.pop("lg-glyph", None)
        if len(new) != 1 or not new.isprintable() or new.isspace():
            self.ed.notify(f"{new!r} can't be a glyph: one printable character", ERROR)
            return
        if new in lg:
            name = lg[new].get("name", "?") if isinstance(lg[new], dict) else "?"
            self.ed.notify(f'`{new}` is already "{name}"', ERROR)
            return
        doc.snapshot()  # type: ignore[union-attr]
        doc.data["legend"] = {(new if g == old else g): e for g, e in lg.items()}  # type: ignore[union-attr]
        MP.each_rows(doc.data, lambda rows: [r.replace(old, new) if isinstance(r, str) else r for r in rows])  # type: ignore[union-attr]
        self.glyph = new  # the panel stays on the renamed entry
        self.after_edit()

    def add_legend(self) -> None:
        """`+ add feature`: a new legend entry on the first free glyph, highlighted in the palette and the panel."""
        doc = self.doc
        if doc is None or not isinstance(doc.data.get("legend"), dict):
            return
        lg = self.legend()
        g = next((c for c in MP.NEW_GLYPHS if c not in lg), None)
        if g is None:
            self.ed.notify("No free glyph left", WARNING)
            return
        doc.snapshot()
        lg[g] = {"name": "new feature", "tags": []}
        self.glyph = g
        self.after_edit(rows=False, legend=True)

    def remove_legend(self) -> None:
        """Remove the panel's entry; one whose glyph is on the map (any level) asks first, its cells turned to floor."""
        doc, g = self.doc, self.glyph
        if doc is None or g not in self.legend():
            return

        def go() -> None:
            if g not in self.legend():
                return
            doc.snapshot()
            MP.each_rows(doc.data, lambda rows: [r.replace(g, ".") if isinstance(r, str) else r for r in rows])
            del doc.data["legend"][g]
            self.after_edit(legend=True)

        rows = [r for z in range(len(MP.level_names(doc.data))) for r in MP.level_rows_of(doc.data, z)]
        if g != "." and any(isinstance(r, str) and g in r for r in rows):
            name = self.legend()[g].get("name", "?")
            self.ed.confirm(
                f"`{g}` ({name}) is on the map: its cells become floor. Remove it? (Not saved until ctrl+s)",
                "Remove",
                go,
            )
            return
        go()

    def open_detail(self) -> None:
        """more… on the legend panel: the entry's effects, spent name and light in the legend dialog (one undo)."""
        doc, g = self.doc, self.glyph
        e = self.entry()
        if doc is None or e is None:
            return
        from fights.present.editor.legend import LegendDetail  # noqa: PLC0415  the dialog imports this module

        def done(new: dict | None) -> None:
            if new is None or self.doc is not doc or not isinstance(self.legend().get(g), dict):
                return
            cur = self.legend()[g]
            if new == cur:
                return
            doc.snapshot()
            cur.clear()
            cur.update(new)
            self.after_edit(legend=True)

        self.ed.show(LegendDetail(g, e), done)

    # ------------------------------------------------------------------ New, Copy, Delete, JSON

    def name_taken(self, name: str, doc: MapDoc | None = None) -> bool:
        """Whether another map than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.model.maps)  # type: ignore[attr-defined]

    def check_new(self, name: str, w: int, h: int, *, walls: bool) -> str | None:
        """Why a new map's name or size won't do, or None."""
        if not name:
            return "A map needs a name."
        if self.name_taken(name):
            return f"Another map is named {name!r}."
        if why := MP._new_map_size_problem(w, h, walls=walls):  # noqa: SLF001  the form's own check
            return why
        if self.model.maps_root is None:  # type: ignore[attr-defined]
            return "No maps folder (--maps)."
        return None

    def new_map(self) -> None:
        """New map: ask its name and size, then add it."""

        def done(r: dict | None) -> None:
            if r:
                data = MP.new_map_data(r["name"], r["w"], r["h"], walls=r["walls"])
                self.add_map(data, self.ed.folders.new_path("map"))

        self.ed.show(NewMapPresenter(self.check_new), done)

    def copy_map(self) -> None:
        """The open map as "<name> copy", in a new file next to it; written on save."""
        src = self.doc
        if self.model.maps_root is None:  # type: ignore[attr-defined]
            self.ed.notify("No maps folder (--maps)", ERROR)
            return
        if src is None:
            self.ed.notify("Open a map to copy it", WARNING)
            return
        base = f"{src.name} copy"
        name, n = base, 2
        while self.name_taken(name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_map(data, FN.new_path(src.source.path.parent), like=src.source)

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved (its file is written on ctrl+s), opened, the tree's cursor on it."""
        root = self.model.maps_root  # type: ignore[attr-defined]
        src = Source(
            "map", path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = MapDoc(src, new=True)
        self.model.maps.append(doc)  # type: ignore[attr-defined]
        self.open(doc)
        self.ed.cursor_on("map", doc)

    def fights_on(self, path: Path) -> list[str]:
        """The saved fights whose fight.settings put them on this map file (read only, for the delete's question)."""
        logs = self.model.logs_root  # type: ignore[attr-defined]
        if logs is None or not logs.is_dir():
            return []
        key, out = path.resolve(), []
        for f in sorted(logs.glob(f"*/{MP.FIGHT_SETTINGS}")):
            try:
                m = json.loads(f.read_text(encoding="utf-8")).get("map")
            except OSError, ValueError, AttributeError:
                continue
            if isinstance(m, str) and m and Path(FN.located(m, f.parent)).resolve() == key:
                out.append(f.parent.name)
        return out

    def delete_map(self) -> None:
        """Delete the open map, once confirmed (the scenarios and saved fights on it are listed)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a map to delete it", WARNING)
            return
        m = self.model
        users = [s.name for s in m.scenarios if m.scenario_map(s) is doc]  # type: ignore[attr-defined]
        fights = self.fights_on(doc.source.path)
        more = f" Saved fights on it (they won't resume): {', '.join(fights)}." if fights else ""
        self.ed.confirm_delete(
            f"Delete the map {doc.name!r} ({doc.source.rel})?" + m.used_by(users, "it") + more,  # type: ignore[attr-defined]
            lambda: self.drop(doc),
        )

    def drop(self, doc: MapDoc) -> None:
        """A map deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.maps:  # type: ignore[attr-defined]
            return
        m.maps.remove(doc)  # type: ignore[attr-defined]
        doc.deleted = True
        m.trash.append(doc)  # type: ignore[attr-defined]
        if m.map is doc:  # type: ignore[attr-defined]
            self.ed.clear_panel()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open map (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a map")) is None:
            return
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        doc.source.dirty = True
        self.saved.pop(id(doc), None)
        self.open(doc)
        self.ed.notify("JSON applied", INFO)

    def saved_now(self) -> None:
        """After a save: each map's data as written is what an undo comes back to."""
        for d in self.model.maps:  # type: ignore[attr-defined]
            if not d.source.dirty:
                self.saved[id(d)] = copy.deepcopy(d.data)

    def forget(self, path: Path) -> None:
        """A map file changed or went: the engine, the drawing and the action lint read it anew."""
        R.forget_map(path)
        PM.forget_layouts(path)
        B.forget_feature_tags()


# ---------------------------------------------------------------------- New map

NEWBOX = {"width": "64", "height": "auto", "border": "thick $primary", "background": "$surface", "padding": "1 2"}
NEWLINE = {"height": "auto", "margin": "1 0 0 0"}
NEWSMALL = {"width": "10", "margin": "0 2 0 0"}
NEWBUTTON = {"margin": "0 2 0 0"}
NEWERROR = {"color": "$error", "height": "auto"}


class NewMapPresenter(Presenter):
    """New map (NewMapScreen): a name, a width, a height and walls around; Create once `check` agrees, or Cancel."""

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (
        KY.Binding("escape", "cancel", "Cancel"),
        KY.Binding("enter", "create", "Create", show=False),  # Enter in a field
    )

    def __init__(self, check: object) -> None:
        """The dialog; `check(name, w, h, walls=)` says why a choice is refused."""
        super().__init__()
        self.check = check
        self.values.update({"newmap-name": "", "newmap-w": "20", "newmap-h": "15"})
        self.selected["newmap-walls"] = ["newmap-walls"]
        self.error = ""
        self.focused = "newmap-name"

    def view(self) -> K.Root:
        """The heading, the name, the size and walls, the error line and the buttons."""
        v = self.values
        box = K.Column(
            K.Static("New map (written on ctrl+s)"),
            K.Input(id="newmap-name", value=v["newmap-name"], placeholder="name", parts=FM.PLACEHOLDER),
            K.Row(
                K.Input(
                    id="newmap-w",
                    value=v["newmap-w"],
                    placeholder="width",
                    type=K.INTEGER,
                    classes="small",
                    style=NEWSMALL,
                ),
                K.Input(
                    id="newmap-h",
                    value=v["newmap-h"],
                    placeholder="height",
                    type=K.INTEGER,
                    classes="small",
                    style=NEWSMALL,
                ),
                K.Checkbox(
                    id="newmap-walls",
                    label="walls around",
                    value=self.ticked("newmap-walls"),
                    parts=FM.TICK,
                    style={"background": "transparent"},
                ),
                style=NEWLINE,
            ),
            K.Static(self.error, id="newmap-error", style=NEWERROR),
            K.Row(
                K.Button(id="newmap-create", label="Create", variant="primary", style=NEWBUTTON),
                K.Button(id="newmap-cancel", label="Cancel", style=NEWBUTTON),
                style=NEWLINE,
            ),
            id="newmap",
            style=NEWBOX,
        )
        return K.Root(box, style={"align": "center middle"})

    def action_create(self) -> None:
        """Create: the new map's name, size and walls, unless `check` refuses them."""
        name = self.values["newmap-name"].strip()
        try:
            w, h = int(self.values["newmap-w"]), int(self.values["newmap-h"])
        except ValueError:
            w = h = 0
        walls = self.ticked("newmap-walls")
        if why := self.check(name, w, h, walls=walls):  # type: ignore[operator]
            self.error = why
            return
        if self.ctx is not None:
            self.ctx.pop({"name": name, "w": w, "h": h, "walls": walls})

    def on_pressed(self, event: EV.Pressed) -> None:
        """Create or Cancel."""
        if event.target == "newmap-create":
            self.action_create()
        elif event.target == "newmap-cancel":
            self.action_cancel()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in a field cancels, as NewMapScreen's."""
        self.action_cancel()
