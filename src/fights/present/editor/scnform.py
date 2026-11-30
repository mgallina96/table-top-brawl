"""The scenario form on the editor presenter (`web-editor-scenarios`): fields, briefing, placer, entries.

`ScenarioArea` is the Textual `ScenarioForm` (with its `ScenarioPlacer` and `ScenarioRating`) as an area of the
editor presenter, as `MapArea` is the map form's: it holds the form's state (the zone being marked, the side
colours, the difficulty shown), the placer's `MapState` (`placer`, on the presenter's `maps`), builds the Form tab's
scenario form under `form-scenario` with the widget ids it has in Textual, and answers the events of its ids; the
selected entry is the model's `entry`. Its writes go to the scenario (one undo step each), the model's unsaved
marks and the presenter's right column, help line and sub-title. The words, the entries, the placer's layers, the
lint and the difficulty's work are `fights.present.editor.scenarios`'.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import map as PM
from fights.present.editor import codec as CD
from fights.present.editor import fog as FG
from fights.present.editor import forms as FM
from fights.present.editor import maps as MP
from fights.present.editor import records as PR
from fights.present.editor import scenarios as SC
from fights.present.editor.docs import SCENARIO_LISTS, ScenarioDoc, Source, cell_of
from fights.present.editor.pick import PickPresenter
from fights.present.map.view import map_component
from fights.present.presenter import ERROR, INFO, WARNING, Presenter

if TYPE_CHECKING:
    from pathlib import Path

    from fights.present.editor.model import EditorModel
    from fights.present.editor.presenter import EditorPresenter

PLACER = "placer"
FORM_ID = "form-scenario"
RATING = "scn-rating"  # the difficulty's timer and worker
RATING_JOBS = 1  # the rating's processes (the record half's RATING_JOBS: records.py's)
MAP_PANEL = KY.Panel("painter|placer|wd-placer", "Map", "M")
ENTRIES_PANEL = KY.Panel("entries", "Entries", "e")
ENTRY_PANEL = KY.Panel("entry-fields", "Entry", "d")
BRIEFING_PANEL = KY.Panel("scn-briefing", "Briefing", "b")

# the placer's own keys (ScenarioPlacer.BINDINGS): tried before MapView's while it has the focus
PLACER_BINDINGS = (
    KY.Binding("f", "scn_add('fighters')", "Add fighter"),
    KY.Binding("s", "scn_add('slots')", "Add slot"),
    KY.Binding("o", "scn_add('objects')", "Add object"),
    KY.Binding("w", "scn_add_wave", "Add wave"),
    KY.Binding("enter", "map.pick", "Move here"),
    KY.Binding("escape", "map.clear", "Cancel zone", show=False),
    KY.Binding("z", "scn_zone", "Zone"),
    KY.Binding("a", "scn_goal", "Goal"),
    KY.Binding("A", "scn_clear_goal", "Clear goal", show=False),
    KY.Binding("y", "scn_party_zone", "Party zone"),
    KY.Binding("Y", "scn_clear_party_zone", "Clear party zone", show=False),
    KY.Binding("x", "scn_trigger_zone", "Trigger zone", show=False),
    KY.Binding("X", "scn_clear_triggers", "Clear trigger zones", show=False),
    KY.Binding("c", "scn_clear_slot", "Clear slot"),
    KY.Binding("delete", "scn_remove", "Remove"),
    KY.Binding("v", "map.overview", "Overview", show=False),
)
FORM_BINDINGS = (KY.Binding("ctrl+z", "scn_undo", "Undo"), KY.Binding("ctrl+y", "scn_redo", "Redo"))

# EditorApp.CSS (the scenario form's rules), as the components' styles
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}
MAPLINE = {"height": "1"}
MLABEL = {"width": "8", "color": "$text-muted"}
ELABEL = {"width": "10", "color": "$text-muted"}  # #entry-fields .mapline Label
MINPUT = {"width": "1fr"}
MSELECT = {"width": "1fr"}
FOG_MODE = {"width": "18"}
FOG_CHOICE = {"width": "16"}
FOG_COLOUR = {"width": "10"}
FOG_FIELDS = ("scn-fog-mode", "scn-fog", "scn-fog-color")
BRIEFING = {"height": "4", "border": "round $secondary"}
BRIEFING_FOCUS = {"border": "round $warning"}
HEAD = {"height": "5"}  # a wide form: the fields and the briefing side by side, the rows left to the map
HEAD_FIELDS = {"width": "1fr", "height": "5"}
HEAD_BRIEFING = {"width": "1fr", "height": "5"}
WIDE_HEAD = 108  # the body's width from which they fit side by side (half of it holds the fog's line)
STATUS = {"height": "1", "color": "$text-muted"}
BODY = {"height": "1fr"}
STACKED = {"height": "1fr", "layout": "vertical"}
PLACER_STYLE = {"width": "1fr", "height": "1fr", "border": "round $primary"}
PLACER_FOCUS = {"border": "round $accent"}
ENTRIES_BOX = {"width": str(SC.ENTRIES_W)}
ENTRIES_BOX_STACKED = {"width": "1fr", "height": "1fr", "layout": "horizontal"}
ENTRY_SIDE = {"height": "auto"}
ENTRY_SIDE_STACKED = {"width": "52", "height": "1fr", "padding": "0 0 0 1"}
ENTRIES = {"height": "1fr", "border": "round $secondary"}
ENTRIES_STACKED = {"width": "1fr"}  # in the stacked body's row (Textual's default width there)
WARN_FOCUS = {"border": "round $warning"}
ENTRY_FIELDS = {"height": "auto", "max-height": "18", "border": "round $secondary", "scrollbar-size-vertical": "2"}
ENTRY_FIELDS_STACKED = {"max-height": "100%"}
BUTTONS = {"height": "1"}
BUTTON = {"margin": "0 1 0 0", "min-width": "3"}
WHO = {"height": "auto", "max-height": "6", "border": "none", "padding": "0"}
RULEBLOCK = {"height": "auto"}
RULELABEL = {"width": "auto", "color": "$text-muted"}
TITLE = {"height": "auto", "color": "$text-muted"}
TICK = {"background": "transparent"}
HIDE = {"display": "none"}

FIELD_TIPS = {
    "scn-name": "the scenario's name (the fight's scenario picker lists names)",
    "scn-tags": "scene tags added to the map's (requires.env_tag), comma separated",
    "scn-map": "the map, one of the editor's: written relative to the maps folder (else to the project, else absolute)",
    "scn-ratefor": "the right panel rates the scenario's difficulty for them (not saved in the scenario)",
    "scn-fog-mode": FG.MODE_TIP,
    "scn-fog": FG.DENSITY_TIP,
    "scn-fog-color": FG.COLOUR_TIP,
    "scn-briefing": 'the briefing: what the log says after "Scenario: <name>" when the fight starts',
    "add-objective": "a new objective (the first met wins)",
    "add-wave": "a new wave of reinforcements (w on the placer)",
    "ent-up": "the selected objective or wave one up",
    "ent-down": "the selected objective or wave one down",
    "ent-remove": "remove the selected entry (Delete on the placer)",
    "ent-id": "what objectives call this preset by (defeat, protect): snake_case, unique in the scenario; empty: "
    "none. Renaming it renames it in the objectives",
    "ent-greet": "what they say when a party fighter talks to them in a peaceful place (empty: they have nothing to "
    "say)",
    "ent-answers": "the answers, `;` between them, `> leave` or `> fight` after one that leaves the place or starts a "
    "fight (default: the talk ends)",
    "ent-creature": "which creature this entry is; everything else about the entry stays",
    "ent-count": "how many of this creature come as this one entry; above 1 a preset needs a zone (z); empty: one",
    "ent-holding": "what they hold when it starts: a common object (empty: the sheet's or creature's own)",
    "ent-pack": "what they carry: common objects by name, comma separated (empty: the sheet's or creature's own)",
    "ent-worn": "what they wear: common equipment by name, comma separated (empty: the sheet's or creature's own)",
    "ent-side": "the side they start on (any name); empty: the sheet's own (a creature: its pack)",
    "ent-label": "what the slot screen asks the player to fill",
    "ent-lethal": "how far the AI takes an enemy for them (empty: the sheet's own)",
    "ent-attitude": "how the AI plays them: aggressive, defensive, passive, avoiding, follow (empty: the sheet's own)",
    "ent-goal": "where the AI walks them to and holds (goal-zones): a on the placer marks it, A clears it; none: "
    "their side's first reach objective's zone",
    "ent-night": "where they are when a peaceful place opens at night: present, absent (gone home) or asleep (prone; "
    "a word or a fight wakes them); ignored anywhere else",
    "ent-auto": "the AI plays this fighter (presets: on by default, slots: off)",
    "ob-type": "what the side must do; a change drops the fields the new type doesn't take",
    "ob-side": "whose objective it is: a side of the scenario's presets, slots or waves (finish: empty, everyone races)",
    "ob-text": "how the outcome is said, after '<Side> win: ' (no digits)",
    "ob-rounds": "survive: the rounds to hold out (at least 1)",
    "ob-count": "escape: how many must flee; finish: how many must finish (empty: all)",
    "ob-object": "take: the common object to hold",
    "wv-when": "round: at the start of that round; entered: when one of a side ends a turn in the zone (z marks it); "
    "down: when that many of a side can't act",
    "wv-round": "the round it arrives at the start of",
    "wv-side": "entered: whose turn ending in the zone brings the wave",
    "wv-down": "down: the side counted",
    "wv-count": "down: how many of the side can't act",
    "wv-times": "how many times it comes in all (empty: once); more than once needs an 'every'",
    "wv-every": "the rounds between arrivals, at the start of the round (with 'times')",
    "wv-message": "the narrator's line when it arrives (no digits)",
}
SIDE_FIELDS = ("ent-side", "ob-side", "wv-side", "wv-down")
TEXT_FIELDS = (
    "scn-name", "scn-tags", "ent-count", "ent-id", "ent-greet", "ent-answers", "ent-side", "ent-label", "ob-side",
    "ob-text", "ob-rounds", "ob-count", "wv-round", "wv-side", "wv-down", "wv-count", "wv-times", "wv-every",
    "wv-message", "ent-pack", "ent-worn",
)  # fmt: skip
INT_FIELDS = frozenset({"ent-count", "ob-rounds", "ob-count", "wv-round", "wv-count", "wv-times", "wv-every"})
COUNTED = "A preset with a count stands in a zone: z marks another"
GOAL_KINDS = ("fighters", "wave_fighters")  # the entries that take a goal (g)
CHOICES = (
    "scn-map", "ent-creature", "ent-lethal", "ent-attitude", "ent-night", "ob-type", "ob-object", "wv-when",
    "ent-holding",
)  # fmt: skip


class ScenarioArea:
    """The scenario form of the editor presenter (see the module's docstring)."""

    PLACER_BINDINGS = PLACER_BINDINGS
    FORM_BINDINGS = FORM_BINDINGS
    AUTO = True  # the difficulty is worked out after an edit (the tests' conftest turns it off unless asked)

    def __init__(self, ed: EditorPresenter) -> None:
        """The area of `ed`: no zone being marked, the placer's state on the presenter."""
        self.ed = ed
        self.zoning = False  # z, y or x was pressed: Enter (or a drag) takes the corners
        self.party = False  # the zone being marked is the scenario's party_zone (y)
        self.trigger = False  # ... a new trigger zone (x)
        self.goal = False  # ... the selected preset's or wave fighter's goal (a)
        self.colors: dict = {}  # the side colours the placer gave (kept per map, as MapView's)
        self.briefing_version = 0
        self.rating: dict = {}  # what the difficulty panel shows (ScenarioRating.shown)
        self.cache: dict[str, dict] = {}
        self.gen = 0
        self.grid: dict | None = None
        self.rows: list | None = None
        self.empty = "No map to draw."
        self.sides: tuple | None = None  # the sides the side fields suggest: as before the last edit (Textual's)
        state = ed.add_map(PLACER, PM.MapState())
        state.fitted = True
        state.redraw = ed.touch  # a key the map answers itself changes the view

    # ------------------------------------------------------------------ the parts

    @property
    def model(self) -> EditorModel:
        """The editor's model."""
        return self.ed.model

    @property
    def doc(self) -> ScenarioDoc | None:
        """The open scenario (None unless the scenario form is up)."""
        m = self.model
        return m.scenario if m.mode == "scenario" else None

    @property
    def placer(self) -> PM.MapState:
        """The placer's state."""
        return self.ed.maps[PLACER]

    @property
    def entry(self) -> tuple | None:
        """The selected entry (the model's)."""
        return self.model.entry

    @entry.setter
    def entry(self, sel: tuple | None) -> None:
        self.model.entry = sel

    def tileset(self) -> dict:
        """The tileset the map side draws with."""
        return self.model.drawing_tileset()

    # ------------------------------------------------------------------ opening

    def open(self, doc: ScenarioDoc) -> None:
        """Edit a scenario in the form (ScenarioForm.select_scenario())."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        if doc is not m.scenario:
            m.entry = None
            self.colors = {}
            self.placer.cursor = None
        m.scenario = doc
        m.mode, m.new_kind = "scenario", "scenario"
        self.ed.fields, self.ed.steps = {}, {}
        self.zoning, self.placer.anchor = False, None
        self.reload()
        self.ed.sub_title = f"scenario: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def reload(self) -> None:
        """Every field from the data (after a load, an undo, a JSON apply...), the first entry selected if none."""
        doc = self.doc
        if doc is None:
            return
        self.forget_fields()
        self.briefing_version += 1
        if self.entry is not None and doc.entry(self.entry) is None:
            self.entry = None
        fresh = self.entry is None
        if fresh:
            self.entry = next(((k, 0) for k in SCENARIO_LISTS if doc.entries(k)), None)
        self.refresh_placer(refit=True)
        if fresh and (cell := SC.entry_cell(doc, self.entry, self.grid)) is not None:
            self.placer.cursor = cell
            self.placer.reveal(cell)

    def forget_fields(self) -> None:
        """The typed values of the scenario's and the entry's fields forgotten: they show the data again."""
        self.sides = None
        for k in (*TEXT_FIELDS, *CHOICES, *FOG_FIELDS):
            self.ed.values.pop(k, None)
        self.ed.selected.pop("ob-who", None)
        self.ed.selected.pop("ent-auto", None)

    def refresh_placer(self, *, refit: bool = False) -> None:
        """The placer's grid from the scenario's map (refitted when it changed): the layers are drawn from the view."""
        doc = self.doc
        if doc is None:
            return
        mdoc = self.model.scenario_map(doc)
        grid = MP.paint_grid(mdoc.data) if mdoc is not None else None
        raw = doc.data.get("map")
        self.empty = (
            f"The map {mdoc.name!r} is broken: fix it in its form."
            if mdoc is not None
            else f"No map {raw!r} among the editor's maps: pick one above."
            if raw
            else "Pick a map above."
        )
        old, self.grid = self.grid, grid
        p = self.placer
        p.grid = grid
        self.rows = MP.stacked_rows(mdoc.data) if grid is not None else None
        p.shade = set(grid["cells"]) if grid is not None else set()
        if grid is None:
            self.zoning, p.anchor = False, None
            p.drags = False
            return
        if p.window is None:
            p.window = PM.Viewport()
        if p.cursor is not None and p.cursor not in grid["cells"]:
            p.cursor = (min(p.cursor[0], grid["w"] - 1), min(p.cursor[1], grid["h"] - 1))
        if refit or old is None or (old["w"], old["h"]) != (grid["w"], grid["h"]):
            if p.fit_size is not None:
                p.refit()
            else:
                p.window.fit(grid, grid["w"], grid["h"])

    # ------------------------------------------------------------------ the view

    def stacked(self) -> bool:
        """Whether the body puts the placer above the entry list (from the body's size as laid out)."""
        size = self.ed.laid_sizes.get("scn-body")
        return size is not None and SC.stacked(size, self.grid)

    def wide_head(self) -> bool:
        """Whether the fields and the briefing fit side by side (from the body's size as laid out)."""
        size = self.ed.laid_sizes.get("scn-body")
        return size is not None and size[0] >= WIDE_HEAD

    def view(self) -> K.Pane:
        """The scenario form (ScenarioForm.compose()), from the open scenario."""
        doc = self.doc
        data = doc.data if doc is not None else {}
        v = self.ed.values
        tags = data.get("tags")
        name = data.get("name") if isinstance(data.get("name"), str) else ""
        line1 = K.Row(
            K.Static("name", style=MLABEL),
            self.field("scn-name", v.get("scn-name", name), "scenario name"),
            K.Static("tags", style=MLABEL),
            self.field(
                "scn-tags",
                v.get("scn-tags", ", ".join(map(str, tags)) if isinstance(tags, list) else ""),
                "none (scene tags: blinding, ...)",
            ),
            classes="mapline",
            style=MAPLINE,
        )
        raw = data.get("map")
        line2 = K.Row(
            K.Static("map", style=MLABEL),
            self.choice(
                "scn-map",
                SC.map_options(self.model, doc) if doc is not None else [],
                raw if isinstance(raw, str) and raw else None,
                "(no map)",
                style=MSELECT,
            ),
            K.Static("rate for", style=MLABEL),
            self.field("scn-ratefor", v.get("scn-ratefor", ""), "fighters' names, comma separated"),
            classes="mapline",
            style=MAPLINE,
        )
        own = data.get("fog") if FG.mode_of(data) == FG.OWN else None
        line3 = K.Row(
            K.Static("fog", style=MLABEL),
            self.choice("scn-fog-mode", list(FG.MODES), FG.mode_of(data), "fog", allow_blank=False, style=FOG_MODE),
            self.choice(
                "scn-fog", FG.density_options(), FG.density_of(own), "density", allow_blank=False, style=FOG_CHOICE
            ),
            self.field("scn-fog-color", v.get("scn-fog-color", FG.colour_of(own)), "#b8c2ca", style=FOG_COLOUR),
            classes="mapline",
            style=MAPLINE,
        )
        brief = data.get("briefing") if isinstance(data.get("briefing"), str) else ""
        briefing = K.Pane(
            title=BRIEFING_PANEL.title,
            key=BRIEFING_PANEL.key,
            body=(
                K.CodeEditor(
                    id="scn-briefing",
                    text=brief,
                    version=self.briefing_version,
                    soft_wrap=True,
                    style=BRIEFING | ({"height": "5"} if self.wide_head() else {}),
                    focus_style=BRIEFING_FOCUS if self.ed.focused == "scn-briefing" else {},
                    tooltip=FIELD_TIPS["scn-briefing"],
                ),
            ),
            classes="",
            style=HEAD_BRIEFING if self.wide_head() else {},
        )
        head = (
            (K.Row(K.Column(line1, line2, line3, style=HEAD_FIELDS), briefing, id="scn-head", style=HEAD),)
            if self.wide_head()
            else (line1, line2, line3, briefing)
        )
        stacked = self.stacked()
        status = K.Static(
            SC.status_text(self.model, doc, self.placer, zoning=self.zoning) if doc is not None else Text(),
            id="scn-status",
            style=STATUS,
        )
        side = K.Column(self.buttons(), self.entry_fields(stacked=stacked), id="entry-side",
                        style=ENTRY_SIDE_STACKED if stacked else ENTRY_SIDE)  # fmt: skip
        box = K.Column(
            self.entry_list(stacked=stacked),
            side,
            id="entries-box",
            style=ENTRIES_BOX_STACKED if stacked else ENTRIES_BOX,
        )
        body = K.Row(self.placer_view(stacked=stacked), box, id="scn-body", report_size=True,
                     style=STACKED if stacked else BODY)  # fmt: skip
        return K.Pane(id=FORM_ID, body=(*head, status, body), classes="", style=FORM_STYLE, bindings=FORM_BINDINGS)

    def field(self, cid: str, value: str, placeholder: str, **kw: object) -> K.Input:
        """A compact text field of the form, with its tooltip."""
        return K.Input(
            id=cid,
            value=value,
            placeholder=placeholder,
            compact=True,
            parts=FM.PLACEHOLDER,
            style=kw.pop("style", MINPUT),  # type: ignore[arg-type]
            tooltip=FIELD_TIPS.get(cid),
            **kw,  # type: ignore[arg-type]
        )

    def choice(
        self,
        cid: str,
        options: list[tuple[str, str]],
        value: object,
        prompt: str,
        *,
        allow_blank: bool = True,
        style: dict | None = None,
    ) -> K.Select:
        """A compact choice of the form (its value the typed one while the overlay is in use)."""
        val = self.ed.values.get(cid, K.BLANK if value is None else str(value))
        if val not in {x for _, x in options}:
            val = K.BLANK if allow_blank else (options[0][1] if options else K.BLANK)
        return K.Select(
            id=cid,
            expanded=self.ed.opened.get(cid, False),
            options=tuple((str(label), str(x)) for label, x in options),
            value=val,
            prompt=prompt,
            allow_blank=allow_blank,
            compact=True,
            parts=FM.CHOICE,
            style=style or MSELECT,
            tooltip=FIELD_TIPS.get(cid),
        )

    def placer_view(self, *, stacked: bool) -> K.Component:
        """The placer: the scenario on its map, the zone being marked, the selection (ScenarioPlacer.draw())."""
        p = self.placer
        doc = self.doc
        focused = self.ed.focused == PLACER
        style = dict(PLACER_STYLE)
        if stacked and self.grid is not None:
            style["height"] = str(self.grid["h"] + 2)
        if p.grid is None or doc is None:
            return K.Static(Text(self.empty, "yellow"), id=PLACER, style=style)
        p.drags = self.zoning
        layers = SC.placer_layers(self.model, doc, self.entry, p.grid)

        def detail(_frame: object) -> Text:
            return SC.placer_text(
                p.grid,  # type: ignore[arg-type]
                layers,
                cursor=p.cursor,
                anchor=p.anchor,
                zoning=self.zoning,
                window=p.window,
                rows=self.rows,
                tileset=self.tileset(),
                colors=self.colors,
            )

        def overview() -> tuple[Text, int]:
            cols, rows = p.fit_size or (None, None)
            return PM.overview_text(
                p.grid, layers.stubs, colors=self.colors, window=p.window, cursor=p.ov_cursor, cols=cols, rows=rows,
                glyph_rows=self.rows, tileset=self.tileset(),
            )  # fmt: skip

        comp = map_component(p, detail, overview, focused=focused, style=style, bindings=PLACER_BINDINGS, fit=True)
        comp = dataclasses.replace(comp, focus_style=PLACER_FOCUS if focused else {})
        return K.Pane(title=MAP_PANEL.title, key=MAP_PANEL.key, body=(comp,), classes="")

    def entry_list(self, *, stacked: bool = False) -> K.Pane:
        """The entry list (presets, slots, objects, objectives, waves and their fighters), the selection highlighted."""
        doc = self.doc
        opts: list[K.Option] = []
        if doc is not None:
            names = SC.entry_names(self.model, doc)
            sels = SC.entry_sels(doc)
            opts = [K.Option(SC.sel_id(s), SC.entry_label(doc, names, s)) for s in sels]
            if not doc.entries("objectives"):
                at = next((i for i, s in enumerate(sels) if s[0] == "waves"), len(sels))
                opts.insert(at, K.Option("no-objectives", Text(SC.NO_OBJECTIVES, "dim italic"), disabled=True))
        ids = [o.id for o in opts]
        key = SC.sel_id(self.entry) if self.entry else None
        if key in ids:
            self.ed.highlighted["entries"] = ids.index(key)
        hl = self.ed.highlighted.get("entries")
        if hl is not None and hl >= len(opts):
            hl = self.ed.highlighted["entries"] = None
        lst = K.OptionList(
            id="entries",
            options=tuple(opts),
            highlighted=hl,
            style=ENTRIES | (ENTRIES_STACKED if stacked else {}),
            focus_style=WARN_FOCUS if self.ed.focused == "entries" else {},
        )
        return K.Pane(title=ENTRIES_PANEL.title, key=ENTRIES_PANEL.key, body=(lst,), classes="")

    def buttons(self) -> K.Row:
        """+ objective, + wave, the arrows (an objective's or a wave's) and x."""
        e = self.doc.entry(self.entry) if self.doc is not None else None
        updown = e is not None and self.entry is not None and self.entry[0] in ("objectives", "waves")

        def button(bid: str, label: str, *, shown: bool = True) -> K.Button:
            return K.Button(
                id=bid, label=label, compact=True, style=BUTTON | ({} if shown else HIDE), tooltip=FIELD_TIPS[bid]
            )

        return K.Row(
            button("add-objective", "+ objective"),
            button("add-wave", "+ wave"),
            button("ent-up", "↑", shown=updown),
            button("ent-down", "↓", shown=updown),
            button("ent-remove", "x"),
            id="entry-buttons",
            style=BUTTONS,
        )

    def entry_fields(self, *, stacked: bool) -> K.Pane:
        """The selected entry's fields: the lines it takes and their values (show_entry_fields())."""
        doc = self.doc
        sel = self.entry
        e = doc.entry(sel) if doc is not None else None
        kind = sel[0] if e is not None and sel is not None else None
        people = kind in ("fighters", "slots", "wave_fighters")
        shown, otype, when, wkind = SC.entry_lines(e, kind, people=people)
        e = e or {}
        when = when or {}
        v = self.ed.values
        sides = self.sides if self.sides is not None else tuple(SC.scenario_sides(doc.data)) if doc else ()

        def text(key: str, value: object) -> str:
            return v.get(key, "" if value is None else str(value))

        def own(value: object) -> str:
            return value if isinstance(value, str) else ""

        def line(lid: str, label: str, *items: K.Component) -> K.Row:
            return K.Row(K.Static(label, style=ELABEL), *items, classes="mapline", id=lid,
                         style=MAPLINE | ({} if shown.get(lid, True) else HIDE))  # fmt: skip

        def inp(cid: str, value: object, placeholder: str) -> K.Input:
            kw: dict = {"suggestions": sides} if cid in SIDE_FIELDS else {}
            if cid in INT_FIELDS:
                kw["type"] = K.INTEGER
            return self.field(cid, text(cid, value), placeholder, **kw)

        title = (
            SC.NO_ENTRY if doc is None or kind is None else SC.entry_label(doc, SC.entry_names(self.model, doc), sel)
        )
        g = e.get("greeting") if kind == "fighters" and isinstance(e.get("greeting"), dict) else {}
        types = [(t, t) for t in R.schema.OBJECTIVE_TYPES]
        if kind == "objectives" and otype not in R.schema.OBJECTIVE_TYPES:
            types.append((f"{otype!r} (unknown)", str(otype)))
        common = [o for o in self.model.object_templates() if isinstance(o.get("name"), str)]
        names = [o["name"] for o in common]
        loaded = e if kind in ("fighters", "wave_fighters") else {}
        held = SC.loadout_parts("ent-holding", loaded, common)
        obj = e.get("object") if kind == "objectives" else None
        objs = [(n, n) for n in names] + (
            [(f"{obj} (not a common object)", obj)] if isinstance(obj, str) and obj not in names else []
        )
        ids = [f["id"] for f in doc.entries("fighters") if isinstance(f.get("id"), str) and f["id"]] if doc else []
        picked = [i for i in (e.get("who") or []) if isinstance(i, str)] if kind == "objectives" else []
        who_ids = list(dict.fromkeys(ids + picked))
        ticked = self.ed.selected.get("ob-who", picked)
        auto_on = (
            self.ed.ticked("ent-auto")
            if "ent-auto" in self.ed.selected
            else bool(e.get("auto", kind != "slots"))
            if people
            else False
        )
        body: list[K.Component] = [
            K.Static(title, id="entry-title", style=TITLE),
            line("ent-creature-line", "creature", self.choice(
                "ent-creature", SC.creature_options(self.model, e.get("creature")), e.get("creature"), "creature",
                allow_blank=False)),
            line("ent-count-line", "count", inp("ent-count", e.get("count") if shown["ent-count-line"] else None, "1")),
            line("ent-holding-line", "holding", self.choice(
                "ent-holding", CD.holding_choices(held, common), held.values[CD.VALUE] or None, "their own")),
            line("ent-pack-line", "pack", inp(
                "ent-pack", SC.loadout_parts("ent-pack", loaded, common).values[CD.VALUE], "their own")),
            line("ent-worn-line", "worn", inp(
                "ent-worn", SC.loadout_parts("ent-worn", loaded, common).values[CD.VALUE], "their own")),
            line("ent-id-line", "id", inp("ent-id", own(e.get("id")) if kind == "fighters" else "", "none (snake_case)")),  # noqa: E501  one line per field
            line("ent-greet-line", "greeting", inp("ent-greet", own(g.get("text")), "none")),
            line("ent-answers-line", "answers", inp("ent-answers", SC.answers_text(g.get("choices")), "just goodbye")),
            line("ent-side-line", "side", inp("ent-side", own(e.get("side")) if people else "", "on their own")),
            line("ent-label-line", "label", inp("ent-label", str(e.get("label", "")) if kind == "slots" else "",
                                                "label")),
            line("ent-lethal-line", "lethality", self.choice(
                "ent-lethal", [(x, x) for x in R.LETHALITY],
                e.get("lethality") if e.get("lethality") in R.LETHALITY else None, "the sheet's own")),
            line("ent-attitude-line", "attitude", self.choice(
                "ent-attitude", [(x, x) for x in R.ATTITUDES],
                e.get("attitude") if e.get("attitude") in R.ATTITUDES else None, "the sheet's own")),
            line("ent-goal-line", "goal", K.Static(
                SC.goal_line(e.get("goal")) if kind in ("fighters", "wave_fighters") else "", id="ent-goal")),
            line("ent-night-line", "at night", self.choice(
                "ent-night", [(x, x) for x in R.schema.NIGHT_PRESENCE],
                e.get("night") if kind == "fighters" and e.get("night") in R.schema.NIGHT_PRESENCE else None,
                "present")),
            K.Checkbox(id="ent-auto", label="AI plays them", value=auto_on, compact=True, parts=FM.TICK,
                       style=TICK | ({} if shown["ent-auto"] else HIDE), tooltip=FIELD_TIPS["ent-auto"]),
            line("ob-type-line", "type", self.choice("ob-type", types, otype, "Select", allow_blank=False)),
            line("ob-side-line", "side", inp("ob-side", own(e.get("side")) if kind == "objectives" else "", "side")),
            line("ob-text-line", "text", inp("ob-text", own(e.get("text")) if kind == "objectives" else "",
                                             "the default words")),
            K.Column(
                K.Static("who (the presets' ids)" if ids else "who: no preset has an id yet (give one in its fields)",
                         id="ob-who-label", style=RULELABEL),
                K.SelectionList(id="ob-who", options=tuple(K.Option(i, i) for i in who_ids), selected=tuple(ticked),
                                highlighted=self.ed.highlighted.get("ob-who", 0 if who_ids else None), style=WHO),
                classes="ruleblock", id="ob-who-line",
                style=RULEBLOCK | ({} if shown["ob-who-line"] else HIDE),
            ),
            line("ob-rounds-line", "rounds", inp("ob-rounds", e.get("rounds") if kind == "objectives" else None,
                                                 "rounds")),
            line("ob-count-line", "count", inp("ob-count", e.get("count") if kind == "objectives" else None,
                                               "all of the side")),
            line("ob-zone-line", "zone", K.Static(SC.zone_line(e.get("zone")) if kind == "objectives" else "",
                                                  id="ob-zone")),
            line("ob-object-line", "object", self.choice("ob-object", objs, obj if isinstance(obj, str) else None,
                                                         "an object")),
            line("wv-when-line", "when", self.choice("wv-when", [(k, k) for k in SC.WHEN_KINDS], wkind, "Select",
                                                     allow_blank=False)),
            line("wv-round-line", "round", inp("wv-round", when.get("round"), "round")),
            line("wv-side-line", "side", inp("wv-side", own(when.get("side")), "side")),
            line("wv-down-line", "down", inp("wv-down", own(when.get("down")), "side")),
            line("wv-count-line", "count", inp("wv-count", when.get("count"), "count")),
            line("wv-zone-line", "zone", K.Static(SC.zone_line(when.get("entered")) if kind == "waves" else "",
                                                  id="wv-zone")),
            line("wv-times-line", "times", inp("wv-times", e.get("times") if kind == "waves" else None, "once")),
            line("wv-every-line", "every", inp("wv-every", e.get("every") if kind == "waves" else None, "rounds")),
            line("wv-message-line", "message", inp("wv-message", own(e.get("message")) if kind == "waves" else "",
                                                   "what the narrator says")),
        ]  # fmt: skip
        return K.Pane(
            id="entry-fields",
            title=ENTRY_PANEL.title,
            key=ENTRY_PANEL.key,
            body=tuple(body),
            scroll=True,
            classes="",
            style=ENTRY_FIELDS | (ENTRY_FIELDS_STACKED if stacked else {}),
            focus_style=WARN_FOCUS if self.ed.focused == "entry-fields" else {},
        )

    def help_of(self, cid: str) -> Text | None:
        """The help line for the scenario form's component `cid` (the placer's keys, a field's tooltip), else None."""
        if cid == PLACER:
            return Text.assemble(("scenario", "bold"), "  ", SC.SCENARIO_HELP)
        tip = FIELD_TIPS.get(cid)
        return Text(tip) if tip else None

    # ------------------------------------------------------------------ the checks, the summary, the difficulty

    def changed(self) -> None:
        """The scenario's checks and its summary in the right column; its difficulty worked out again, debounced."""
        doc = self.doc
        if doc is None:
            return
        self.ed.problems = PR.lint_text(*SC.scenario_problems(self.model, doc))
        self.gen += 1
        self.show_summary()
        ctx = self.ed.ctx
        if ctx is not None:
            ctx.cancel(RATING)
            if self.AUTO:
                ctx.set_timer(SC.DELAY, RATING)

    def show_summary(self) -> None:
        """The right column's summary, the difficulty panel's state after it."""
        if (doc := self.doc) is not None:
            self.ed.stats = SC.summary_text(self.model, doc, self.grid, self.rating)

    def show(self, gen: int, shown: dict) -> None:
        """What the difficulty panel shows, unless the edit `gen` is stale."""
        if gen != self.gen:
            return
        self.rating = shown
        self.show_summary()

    def compute_rating(self) -> None:
        """Rate the open scenario in a worker (cached; errors and unknown names first: ScenarioRating.compute())."""
        doc, ctx = self.doc, self.ed.ctx
        if doc is None or ctx is None:
            return
        gen = self.gen
        if SC.scenario_problems(self.model, doc)[0]:
            self.show(gen, {"note": "fix the errors first"})
            return
        roster, missing = SC.party(self.model, self.ed.values.get("scn-ratefor", ""))
        got = SC.loaded(self.model, doc, self.grid)
        if got is None:
            self.show(gen, {"note": "no map"})
            return
        sc, grid = got
        error = f"Rate for: no fighter named {', '.join(missing)}" if missing else None
        roster = [] if missing else roster
        mdoc = self.model.scenario_map(doc)
        key = json.dumps([sc, roster, mdoc.data if mdoc is not None else None], sort_keys=True, default=str)
        if key in self.cache:
            self.show(gen, self.cache[key] | {"error": error})
            return
        self.show(gen, {"error": error, "party": [c["name"] for c in roster], "note": "rating..."})
        from fights.present.editor.presenter import LOCK  # noqa: PLC0415  the editor's one simulation lock

        def work(post: object) -> object:
            def stop() -> bool:
                return gen != self.gen

            with LOCK:
                if stop():
                    return None
                out = SC.rate(sc, grid, roster, error, stop=stop, post=lambda s: post((gen, dict(s))), jobs=RATING_JOBS)  # type: ignore[operator]
            return None if out is None else (gen, key, out)

        ctx.run_worker(work, RATING, progress=True)

    def on_timer(self, name: str) -> bool:
        """The difficulty's debounce fell due; whether it was the area's."""
        if name != RATING:
            return False
        self.compute_rating()
        return True

    def on_worker_progress(self, value: object) -> None:
        """A step of the difficulty's work: shown unless stale."""
        if isinstance(value, tuple):
            self.show(*value)

    def on_worker_done(self, result: object) -> None:
        """The difficulty, cached, unless a newer edit made it stale."""
        if not isinstance(result, tuple):
            return
        gen, key, out = result
        if "error" not in out["level"]:
            self.cache[key] = out
        self.show(gen, out)

    # ------------------------------------------------------------------ events

    IDS = frozenset(
        {
            PLACER, "entries", "entry-fields", "entry-buttons", "add-objective", "add-wave", "ent-up", "ent-down",
            "ent-remove", "ent-auto", "ob-who", "scn-briefing", "scn-ratefor", *TEXT_FIELDS, *CHOICES, *FOG_FIELDS,
        }
    )  # fmt: skip

    def owns(self, cid: str) -> bool:
        """Whether component `cid` is the scenario form's."""
        return cid in self.IDS

    def on_changed(self, cid: str, value: object) -> None:
        """A typed value, the briefing or a pick: to the scenario's, the entry's, the objective's or the wave's."""
        if cid == "scn-ratefor":
            self.changed()
        elif cid == "scn-briefing":
            self.ed.values.pop(cid, None)
            self.scenario_field(cid, value)
        elif cid in ("scn-name", "scn-tags", "scn-map"):
            self.scenario_field(cid, value)
        elif cid in FOG_FIELDS:
            self.fog_changed(cid, value)
        elif cid == "ent-creature":
            self.creature_changed(value)
        elif cid in ("ent-count", "ent-side", "ent-label", "ent-id", "ent-lethal", "ent-attitude", "ent-night"):
            self.entry_field(cid, None if value == K.BLANK else value)
        elif cid in SC.LOADOUT:
            self.loadout_changed(cid, None if value == K.BLANK else value)
        elif cid in ("ent-greet", "ent-answers"):
            self.greeting_changed()
        elif cid[:3] in ("ob-", "wv-"):
            self.rule_field(cid, None if value == K.BLANK else value)

    def on_toggled(self, cid: str, _on: bool) -> None:  # noqa: FBT001  the tick's state
        """The entry's AI tick, an objective's who."""
        if cid == "ent-auto":
            self.entry_field(cid, self.ed.ticked("ent-auto"))
            self.ed.selected.pop(cid, None)
        elif cid == "ob-who":
            self.rule_field(cid, list(self.ed.selected.get("ob-who", [])))

    def on_highlighted(self, cid: str, option: str | None) -> None:
        """The entry list's highlight moved: follow it (the placer's cursor to the entry, its fields shown)."""
        if cid != "entries" or self.doc is None or not option or option == "no-objectives":
            return
        sel = SC.sel_of(option)
        if sel == self.entry or self.doc.entry(sel) is None:
            return
        self.entry = sel
        self.forget_entry_fields()
        self.zoning, self.placer.anchor = False, None
        if (cell := SC.entry_cell(self.doc, sel, self.grid)) is not None:
            self.placer.cursor = cell
            self.placer.reveal(cell)

    def forget_entry_fields(self) -> None:
        """The entry's typed values forgotten (another entry, a removal), the sides suggested from the data."""
        self.sides = None
        for k in TEXT_FIELDS[2:] + CHOICES[1:]:
            self.ed.values.pop(k, None)
        self.ed.selected.pop("ob-who", None)

    def on_submitted(self, _cid: str) -> bool:
        """Enter in a field: nothing of the form's (the presenter's Enter binding answers it)."""
        return False

    def on_pressed(self, cid: str) -> None:
        """+ objective, + wave, the entry list's arrows and x."""
        if cid == "add-objective":
            self.add_objective()
        elif cid == "add-wave":
            self.add_wave()
        elif cid == "ent-remove":
            self.remove()
        elif cid in ("ent-up", "ent-down"):
            self.move_entry(-1 if cid == "ent-up" else 1)

    def on_map(self, event: EV.MapEvent) -> None:
        """Enter or a click: a zone's corner or the entry moved; Esc: the zone dropped; a drag: the zone marked."""
        if isinstance(event, EV.MapPicked):
            self.pick(event.cell)
        elif isinstance(event, EV.MapCleared):
            self.escape()
        elif isinstance(event, EV.ZoneMarked) and self.zoning:
            self.apply_zone(event.a, event.b)

    # ------------------------------------------------------------------ edits

    def edited(self, *, entries: bool = True, sides: bool = False) -> None:
        """After a change to the scenario: unsaved unless back to what is on disk, redrawn, linted.

        `entries`: the entry's fields show the data again (another entry selected); `sides`: the suggested sides
        kept as before the edit.
        """
        doc = self.doc
        if doc is None:
            return
        doc.source.dirty = doc.touched()
        if doc.entry(self.entry) is None:
            self.entry = None
        kept = self.sides
        if entries:
            self.forget_entry_fields()
        if sides:
            self.sides = kept
        self.refresh_placer()
        self.ed.show_json()
        self.changed()

    def scenario_field(self, cid: str, value: object) -> None:
        """Name, tags, map and briefing; untouched values write nothing back (one undo step per change)."""
        doc = self.doc
        if doc is None:
            return
        data = doc.data
        if cid == "scn-name":
            if value == data.get("name"):
                return
            doc.snapshot()
            data["name"] = value
        elif cid == "scn-tags":
            new = [t.strip() for t in str(value).split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []):
                return
            doc.snapshot()
            data["tags"] = new
        elif cid == "scn-briefing":
            if value == (data.get("briefing") if isinstance(data.get("briefing"), str) else ""):
                return
            doc.snapshot()
            if value:
                data["briefing"] = value
            else:
                data.pop("briefing", None)
        elif cid == "scn-map":
            self.ed.values.pop(cid, None)
            if value == K.BLANK or value == data.get("map"):
                return
            doc.snapshot()
            data["map"] = value
            self.colors = {}
            self.refresh_placer(refit=True)
        self.edited(entries=cid == "scn-map")

    def fog_changed(self, cid: str, value: object) -> None:
        """The fog's mode, density or colour: no key (as the map), `false` (no fog) or the scenario's own fog."""
        doc = self.doc
        if doc is None:
            return
        data = doc.data
        old = data.get("fog")
        own = old if isinstance(old, dict) else None
        colour = (
            FG.blank_or(value) if cid == "scn-fog-color" else self.ed.values.get("scn-fog-color", FG.colour_of(own))
        )
        if cid != "scn-fog-color":
            self.ed.values.pop(cid, None)
        mode = FG.blank_or(value) if cid == "scn-fog-mode" else FG.mode_of(data)
        new: dict | bool | None
        if cid == "scn-fog-mode":
            new = None  # as the map: no key
            if mode == FG.OWN:
                new = own or FG.fog_record(FG.DEFAULT_DENSITY, colour)
            elif mode == FG.CLEAR:
                new = False
        elif cid == "scn-fog":
            new = FG.fog_record(value, colour)
        else:  # the colour: only an own fog has one
            new = FG.fog_record(FG.density_of(own), colour) if own is not None else old
        if new == old and ("fog" in data) == (new is not None):
            return
        doc.snapshot()
        if new is None:
            data.pop("fog", None)
        else:
            data["fog"] = new
        self.edited(entries=False)

    def selected_entry(self) -> dict | None:
        """The selected entry, or None."""
        return self.doc.entry(self.entry) if self.doc is not None else None

    def entry_field(self, cid: str, value: object) -> None:
        """The selected entry's side, label, lethality, attitude, AI and a preset's id (one undo step).

        A value set back to its default is removed. A preset's id renamed is renamed in the objectives' `who` too.
        """
        doc, e = self.doc, self.selected_entry()
        kind = self.entry[0] if e is not None and self.entry is not None else None
        if doc is None or e is None or kind not in ("fighters", "slots", "wave_fighters"):
            return
        field_of = SC.entry_field(cid, value, kind)  # type: ignore[arg-type]
        if field_of is None:
            return
        key, new, default = field_of
        old = e.get(key, default)
        if new == old:
            return
        self.sides = tuple(SC.scenario_sides(doc.data))  # Textual's suggester asked before the field is shown again
        doc.snapshot()
        if new == default or new is None:
            e.pop(key, None)
        else:
            e[key] = new
        if key == "id" and isinstance(old, str) and old and new:
            for o in doc.entries("objectives"):
                if isinstance(o.get("who"), list):
                    o["who"] = [new if i == old else i for i in o["who"]]
        self.edited(entries=False, sides=True)

    def creature_changed(self, value: object) -> None:
        """The selected creature entry becomes creature `value`, all else kept (one undo step).

        A bigger creature that wouldn't fit on the entry's cell is refused with the reason.
        """
        self.ed.values.pop("ent-creature", None)
        doc, sel, e = self.doc, self.entry, self.selected_entry()
        if doc is None or sel is None or e is None or sel[0] not in ("fighters", "wave_fighters"):
            return
        if not e.get("creature") or value == K.BLANK or value == e["creature"]:
            return
        trial = copy.deepcopy(doc.data)
        new = doc.entry_of(trial, sel)
        new["creature"] = value
        cell = cell_of(e, self.grid) if self.grid is not None else None
        grows = cell is not None and SC.entry_foot(self.model, new) > SC.entry_foot(self.model, e)
        if grows and (why := SC.cell_problem(self.model, doc, trial, sel, cell, self.grid)):
            self.ed.notify(why, ERROR)
            return
        doc.snapshot()
        e["creature"] = value
        self.edited(entries=False)

    def loadout_changed(self, cid: str, value: object) -> None:
        """The selected preset's or wave fighter's holding, pack or worn (one undo step; blank or empty: no key).

        A name that isn't an object yet writes nothing.
        """
        doc, e = self.doc, self.selected_entry()
        if doc is None or e is None or self.entry is None or self.entry[0] not in ("fighters", "wave_fighters"):
            return
        try:
            new = SC.loadout_value(cid, value, e, self.model.object_templates())
        except ValueError:
            return
        key = SC.LOADOUT[cid].path
        if new == e.get(key):
            return
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        self.edited(entries=False)

    def greeting_changed(self) -> None:
        """The selected preset's greeting and answers typed: its `greeting` (both empty: none; one undo step)."""
        doc, e = self.doc, self.selected_entry()
        if doc is None or e is None or self.entry is None or self.entry[0] != "fighters":
            return
        g = e.get("greeting") if isinstance(e.get("greeting"), dict) else {}
        text = self.ed.values.get("ent-greet", g.get("text") if isinstance(g.get("text"), str) else "")
        choices = SC.parse_answers(self.ed.values.get("ent-answers", SC.answers_text(g.get("choices"))))
        new = ({"text": text} | ({"choices": choices} if choices else {})) if text.strip() or choices else None
        if new == e.get("greeting"):
            return
        doc.snapshot()
        if new is None:
            e.pop("greeting", None)
        else:
            e["greeting"] = new
        self.edited(entries=False)

    def rule_field(self, cid: str, value: object) -> None:
        """An objective's or a wave's field (one undo step per change; a field emptied is removed, a type or
        trigger change drops what the new kind doesn't take).
        """  # noqa: D205  two lines
        doc, e = self.doc, self.selected_entry()
        kind = self.entry[0] if e is not None and self.entry is not None else None
        if doc is None or e is None:
            return
        if kind == "objectives" and cid.startswith("ob-"):
            self.objective_changed(doc, e, cid, value)
        elif kind == "waves" and cid in ("wv-times", "wv-every"):
            self.wave_repeat_changed(doc, e, cid[3:], value)
        elif kind == "waves" and cid.startswith("wv-"):
            self.wave_changed(doc, e, cid, value)

    @staticmethod
    def int_of(value: object) -> int | None:
        """The integer in a field's text (None when empty; ValueError on a half-typed "-")."""
        text = str(value or "").strip()
        return int(text) if text else None

    def objective_changed(self, doc: ScenarioDoc, e: dict, cid: str, value: object) -> None:
        """An objective's field changed (one undo step; a type change drops what the new type doesn't take)."""
        if cid == "ob-type":
            self.ed.values.pop(cid, None)
            if value is None or value == e.get("type") or value not in R.schema.OBJECTIVE_TAKES:
                return
            doc.snapshot()
            keep = {
                k: v
                for k, v in e.items()
                if k in ("type", "side", "text")
                or k in R.schema.OBJECTIVE_TAKES[value]
                or k not in R.schema.OBJECTIVE_KEYS
            }
            keep["type"] = value
            e.clear()
            e.update(keep)
            self.edited()
            return
        if cid == "ob-who":
            new, key = (list(value) or None), "who"  # type: ignore[call-overload]
        elif cid == "ob-object":
            self.ed.values.pop(cid, None)
            new, key = value, "object"
        elif cid in ("ob-rounds", "ob-count"):
            try:
                new = self.int_of(value)
            except ValueError:
                return
            key = cid[3:]
        else:
            new, key = (str(value or "").strip() or None), cid[3:]
        if new == e.get(key):
            return
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        self.edited(entries=cid in ("ob-who", "ob-object"))

    def wave_changed(self, doc: ScenarioDoc, e: dict, cid: str, value: object) -> None:
        """A wave's field changed: its message or its trigger (one undo step)."""
        when = e.get("when") if isinstance(e.get("when"), dict) else None
        if cid == "wv-message":
            if value == e.get("message"):
                return
            doc.snapshot()
            e["message"] = value
            self.edited(entries=False)
            return
        if cid == "wv-when":
            self.ed.values.pop(cid, None)
            self.wave_when_changed(doc, e, when, value)
            return
        key = {"wv-round": "round", "wv-side": "side", "wv-down": "down", "wv-count": "count"}[cid]
        if key in ("round", "count"):
            try:
                new = self.int_of(value)
            except ValueError:
                return
        else:
            new = str(value or "").strip() or None
        when = {} if when is None else when
        if new == when.get(key):
            return
        doc.snapshot()
        if new is None:
            when.pop(key, None)
        else:
            when[key] = new
        e["when"] = when
        self.edited(entries=False)

    def wave_repeat_changed(self, doc: ScenarioDoc, e: dict, key: str, value: object) -> None:
        """A wave's `times` or `every` changed (one undo step; empty: the key goes)."""
        try:
            new = self.int_of(value)
        except ValueError:
            return
        if new == e.get(key):
            return
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        self.edited(entries=False)

    def wave_when_changed(self, doc: ScenarioDoc, e: dict, when: dict | None, k: object) -> None:
        """A wave's trigger kind changed: a fresh trigger of that kind (round 1, the cursor's cell, or a side down)."""
        cur = next((x for x in SC.WHEN_KINDS if (when or {}).get(x) is not None), None)
        if k == cur or k not in SC.WHEN_KINDS or (self.grid is None and k == "entered"):
            return
        doc.snapshot()
        side = next(iter(SC.scenario_sides(doc.data)), "players")
        cell = self.placer.cursor or (0, 0)
        e["when"] = (
            {"round": 1}
            if k == "round"
            else {"entered": SC.written_zone(cell, cell, self.grid), "side": side}  # type: ignore[arg-type]
            if k == "entered"
            else {"down": side, "count": 1}
        )
        self.edited()

    # ------------------------------------------------------------------ the placer's keys

    def usable(self) -> bool:
        """The placer has a map and shows its detail (its keys act)."""
        return self.doc is not None and self.grid is not None and not self.placer.overview

    def add(self, kind: str) -> None:
        """`f` / `s` / `o` on the placer: a preset (picked; with a wave selected, a fighter of that wave), a slot or
        an object (picked) on the cursor's cell.
        """  # noqa: D205  two lines
        doc, cell = self.doc, self.placer.cursor
        if not self.usable() or doc is None or cell is None:
            return
        grid = self.grid
        folder = doc.source.path.resolve().parent
        if kind == "slots":
            labels = {e.get("label") for e in doc.entries("slots")}
            n = len(doc.entries("slots")) + 1
            while f"Slot {n}" in labels:
                n += 1
            e: dict = {"label": f"Slot {n}"}
            cur = self.selected_entry()
            if self.entry and self.entry[0] == "slots" and cur and isinstance(cur.get("side"), str) and cur["side"]:
                e["side"] = cur["side"]
            e["at"] = SC.written(cell, grid)  # type: ignore[arg-type]
            self.add_entry("slots", e)
            return
        if kind == "objects":
            rows = [
                (o["name"], f"object:{o['name']}", True)
                for o in self.model.object_templates()
                if isinstance(o.get("name"), str)
            ]

            def got_object(oid: object) -> None:
                if isinstance(oid, str) and oid:
                    self.add_entry("objects", {"name": oid.partition(":")[2], "at": SC.written(cell, grid)})  # type: ignore[arg-type]

            self.ed.show(pick_presenter(OBJECT_PICK, rows), got_object)
            return
        rows = [(f"fighter: {o.label}", f"sheet:{o.source.path}", True) for o in self.model.sheet_owners()]
        rows += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
            for o in self.model.creature_owners()
        ]
        wave = SC.selected_wave(doc, self.entry)

        def got_preset(oid: object) -> None:
            if not isinstance(oid, str) or not oid:
                return
            what, _, rest = oid.partition(":")
            if what == "creature":
                e = {"creature": rest, "at": SC.written(cell, grid)}  # type: ignore[arg-type]
            else:
                o = self.model.sheet_owner_at(rest)
                if o is None:
                    return
                e = {"sheet": self.model.sheet_ref(folder, o), "at": SC.written(cell, grid)}  # type: ignore[arg-type]
            if wave is not None:
                self.add_wave_fighter(wave, e)
            else:
                self.add_entry("fighters", e)

        self.ed.show(pick_presenter(PRESET_PICK, rows), got_preset)

    def add_entry(self, kind: str, e: dict) -> None:
        """Add entry `e` to list `kind` of the open scenario and select it (one undo step)."""
        doc = self.doc
        if doc is None:
            return
        trial = copy.deepcopy(doc.data)
        if not isinstance(trial.get(kind), list):
            trial[kind] = []
        trial[kind].append(e)
        sel = (kind, len(trial[kind]) - 1)
        if "at" in e and (why := SC.cell_problem(self.model, doc, trial, sel, tuple(e["at"]), self.grid)):
            self.ed.notify(why, ERROR)
            return
        doc.snapshot()
        if not isinstance(doc.data.get(kind), list):
            doc.data[kind] = []
        doc.data[kind].append(e)
        self.entry = sel
        self.edited()

    def add_wave_fighter(self, wave: int, e: dict) -> None:
        """`f` with a wave selected: a fighter of that wave on the cursor's cell (off the map or a blocking cell is
        refused; they arrive later, so a taken cell isn't).
        """  # noqa: D205  two lines
        doc = self.doc
        if doc is None:
            return
        trial = copy.deepcopy(doc.data)
        w = trial["waves"][wave]
        if not isinstance(w.get("fighters"), list):
            w["fighters"] = []
        w["fighters"].append(e)
        sel = ("wave_fighters", wave, len(w["fighters"]) - 1)
        if why := SC.cell_problem(self.model, doc, trial, sel, cell_of(e, self.grid), self.grid):  # type: ignore[arg-type]
            self.ed.notify(why, ERROR)
            return
        doc.snapshot()
        live = doc.data["waves"][wave]
        if not isinstance(live.get("fighters"), list):
            live["fighters"] = []
        live["fighters"].append(e)
        self.entry = sel
        self.edited()

    def add_objective(self) -> None:
        """+ objective: last side standing for the first side the scenario has (players when it has none)."""
        if (doc := self.doc) is not None:
            side = next(iter(SC.scenario_sides(doc.data)), "players")
            self.add_entry("objectives", {"type": "last_side", "side": side})

    def add_wave(self) -> None:
        """`w` on the placer (or + wave): a wave at round 1 with nobody yet and a message to write."""
        if (doc := self.doc) is not None:
            n = len(doc.waves()) + 1
            self.add_entry(
                "waves",
                {
                    "when": {"round": 1},
                    "message": f"Write what the narrator says when wave {n} arrives.",
                    "fighters": [],
                },
            )

    def move_entry(self, step: int) -> None:
        """↑ / ↓: the selected objective (the first met wins) or wave one place up or down."""
        doc, sel = self.doc, self.entry
        if doc is None or not sel or sel[0] not in ("objectives", "waves"):
            self.ed.notify("Select an objective or a wave to move it", WARNING)
            return
        lst, i = doc.data[sel[0]], sel[1]
        j = i + step
        if not 0 <= j < len(lst):
            return
        doc.snapshot()
        lst[i], lst[j] = lst[j], lst[i]
        self.entry = (sel[0], j)
        self.edited()

    def pick(self, cell: tuple[int, int]) -> None:
        """Enter or a click on the placer: a zone's corner while marking one, else the selected entry moves there."""
        doc, p = self.doc, self.placer
        if doc is None:
            return
        if self.zoning:
            if p.anchor is None:
                p.anchor = cell
                return
            self.apply_zone(p.anchor, cell)
            return
        e = self.selected_entry()
        if e is None or self.entry is None or self.entry[0] in ("objectives", "waves"):
            self.ed.notify("Select a fighter, a slot or an object first (or add one: f, s, o)", WARNING)
            return
        if cell_of(e, self.grid) == cell:
            return
        counted = self.entry[0] == "fighters" and SC.entry_count(e) > 1
        if why := COUNTED if counted else SC.cell_problem(self.model, doc, doc.data, self.entry, cell, self.grid):
            self.ed.notify(why, ERROR)
            return
        doc.snapshot()
        e.pop("zone", None)
        e["at"] = SC.written(cell, self.grid)  # type: ignore[arg-type]
        self.edited()

    def zone(self) -> None:
        """`z`: mark the zone of the selected slot (its side's slots all take it), preset, reach objective, wave
        trigger (`entered`) or wave fighter: Enter on two opposite corners, or a drag.
        """  # noqa: D205  two lines
        if not self.usable():
            return
        sel, e = self.entry, self.selected_entry()
        if e is None or sel is None or sel[0] == "objects":
            self.ed.notify(
                "Select a slot, a preset, an objective, a wave or a wave's fighter to mark its zone", WARNING
            )
            return
        if sel[0] == "slots" and not (isinstance(e.get("side"), str) and e["side"]):
            self.ed.notify(f"slot {e.get('label')!r}: a zone needs a side", ERROR)
            return
        if sel[0] == "objectives" and "zone" not in R.schema.OBJECTIVE_TAKES.get(e.get("type"), ()):
            self.ed.notify(f"objectives: {e.get('type')} takes no zone (reach does)", WARNING)
            return
        self.zoning, self.placer.anchor, self.goal = True, None, False

    def goal_zone(self) -> None:
        """`a`: mark the selected preset's or wave fighter's goal (goal-zones): Enter on two corners, or a drag."""
        if not self.usable():
            return
        if self.entry is None or self.entry[0] not in GOAL_KINDS or self.selected_entry() is None:
            self.ed.notify("Select a preset or a wave's fighter to mark its goal", WARNING)
            return
        self.zoning, self.placer.anchor, self.goal = True, None, True

    def clear_goal(self) -> None:
        """`A`: the selected preset or wave fighter loses its goal (the key goes)."""
        sel, e = self.entry, self.selected_entry()
        if e is None or sel is None or sel[0] not in GOAL_KINDS:
            self.ed.notify("Select a preset or a wave's fighter to clear its goal", WARNING)
            return
        if "goal" not in e:
            return
        self.doc.snapshot()  # type: ignore[union-attr]
        e.pop("goal")
        self.edited()

    def party_zone(self) -> None:
        """`y`: mark the scenario's party_zone (Enter on two opposite corners)."""
        if self.usable():
            self.zoning, self.placer.anchor, self.party = True, None, True

    def trigger_zone(self) -> None:
        """`x`: mark a new trigger zone (Enter on two opposite corners)."""
        if self.usable():
            self.zoning, self.placer.anchor, self.trigger = True, None, True

    def clear_key(self, key: str) -> None:
        """`Y` / `X`: the party zone or the trigger zones removed."""
        doc = self.doc
        if doc is None or key not in doc.data:
            return
        doc.snapshot()
        doc.data.pop(key)
        self.edited()

    def apply_zone(self, a: tuple[int, int], b: tuple[int, int]) -> None:
        """The zone with corners `a` and `b` for the selected entry (a slot's side takes it on every slot); while
        marking the party zone or a trigger zone, that.
        """  # noqa: D205  two lines
        doc, sel, p = self.doc, self.entry, self.placer
        self.zoning, p.anchor = False, None
        if doc is None or self.grid is None:
            return
        rect = SC.written_zone(a, b, self.grid)
        if self.goal:
            self.apply_goal(rect)
            return
        if self.trigger or self.party:
            doc.snapshot()
            if self.trigger:
                doc.data.setdefault("triggers", []).append(list(rect))
            else:
                doc.data["party_zone"] = list(rect)
            self.trigger = self.party = False
            self.edited()
            return
        e = self.selected_entry()
        if e is None or sel is None:
            return
        doc.snapshot()
        if sel[0] == "slots":
            for s in doc.entries("slots"):
                if s.get("side") == e["side"]:
                    s.pop("at", None)
                    s["zone"] = list(rect)
        elif sel[0] == "waves":
            when = e.get("when") if isinstance(e.get("when"), dict) else {}
            side = when.get("side") if isinstance(when.get("side"), str) else next(
                iter(SC.scenario_sides(doc.data)), "players")  # fmt: skip
            e["when"] = {"entered": list(rect), "side": side}
        else:  # a reach objective, a wave fighter, a preset
            e.pop("at", None)
            e["zone"] = list(rect)
        if doc.data == doc.undo[-1]:
            doc.undo.pop()
        self.edited()

    def apply_goal(self, rect: list) -> None:
        """The goal `rect` (as the file writes it) for the selected preset or wave fighter: one undo step."""
        doc, sel, e = self.doc, self.entry, self.selected_entry()
        self.goal = False
        if doc is None or e is None or sel is None or sel[0] not in GOAL_KINDS:
            return
        doc.snapshot()
        e["goal"] = list(rect)
        if doc.data == doc.undo[-1]:
            doc.undo.pop()
        self.edited()

    def escape(self) -> None:
        """Esc on the placer: stop marking a zone."""
        if self.zoning:
            self.zoning, self.placer.anchor, self.party, self.trigger, self.goal = False, None, False, False, False

    def clear_slot(self) -> None:
        """`c`: the selected slot or wave fighter loses its cell and zone."""
        sel, e = self.entry, self.selected_entry()
        if e is None or sel is None or sel[0] not in ("slots", "wave_fighters"):
            self.ed.notify("Select a slot or a wave's fighter to clear its cell and zone", WARNING)
            return
        if "at" not in e and "zone" not in e:
            return
        self.doc.snapshot()  # type: ignore[union-attr]
        e.pop("at", None)
        e.pop("zone", None)
        self.edited()

    def remove(self) -> None:
        """Delete on the placer (or x): the selected entry goes (the next one in its list is selected)."""
        doc, sel = self.doc, self.entry
        if doc is None or sel is None or doc.entry(sel) is None:
            return
        lst = doc.entry_list(sel)
        i = sel[-1]
        doc.snapshot()
        del lst[i]  # type: ignore[index]
        n = len(lst)  # type: ignore[arg-type]
        self.entry = (*sel[:-1], min(i, n - 1)) if n else (("waves", sel[1]) if sel[0] == "wave_fighters" else None)
        self.edited()

    def undo(self, *, back: bool) -> None:
        """ctrl+z / ctrl+y on a scenario: a step back or forward; the form, the JSON and the lint follow."""
        doc = self.doc
        if doc is None:
            return
        if not (doc.step_back() if back else doc.step_forward()):
            self.ed.notify("Nothing to undo" if back else "Nothing to redo")
            return
        doc.source.dirty = doc.touched()
        self.zoning = False
        self.reload()
        self.ed.show_json()
        self.changed()

    # ------------------------------------------------------------------ New, Copy, Delete, JSON

    def new_scenario(self) -> None:
        """New scenario: ask its name and map, then add it."""
        m = self.model
        opts = [(d.label, str(i)) for i, d in enumerate(m.maps)]
        if not opts:
            self.ed.notify("No map to set a scenario on (--maps)", ERROR)
            return

        def done(r: object) -> None:
            if isinstance(r, dict):
                path = self.ed.folders.new_path("scenario")  # in the folder highlighted
                self.add_scenario(SC.new_data(r["name"], m.map_ref(m.maps[int(r["map"])])), path)

        self.ed.show(NewScenarioPresenter(lambda name: SC.check_new(m, name), opts), done)

    def copy_scenario(self) -> None:
        """The open scenario as "<name> copy", in a new file next to it; written on save."""
        src = self.doc
        if self.model.scenarios_root is None:
            self.ed.notify("No scenarios folder (--scenarios)", ERROR)
            return
        if src is None:
            self.ed.notify("Open a scenario to copy it", WARNING)
            return
        base = f"{src.name} copy"
        name, n = base, 2
        while SC.name_taken(self.model, name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_scenario(data, FN.new_path(src.source.path.parent), like=src.source)

    def add_scenario(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new scenario in the tree, unsaved (its file is written on ctrl+s), opened, the tree's cursor on it."""
        root = self.model.scenarios_root
        src = Source(
            "scenario", path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = ScenarioDoc(src, new=True)
        self.model.scenarios.append(doc)
        self.open(doc)
        self.ed.cursor_on("scenario", doc)

    def delete_scenario(self) -> None:
        """Delete the open scenario, once confirmed."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a scenario to delete it", WARNING)
            return
        self.ed.confirm_delete(
            f"Delete the scenario {doc.name!r} ({doc.source.rel})? Saved fights keep their own objectives and waves.",
            lambda: self.drop(doc),
        )

    def drop(self, doc: ScenarioDoc) -> None:
        """A scenario deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.scenarios:
            return
        m.scenarios.remove(doc)
        doc.deleted = True
        m.trash.append(doc)
        if m.scenario is doc:
            m.scenario = None
            self.ed.clear_panel()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open scenario (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a scenario")) is None:
            return
        if new == doc.data:
            self.ed.notify("JSON applied (no change)")
            return
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        doc.source.dirty = doc.touched()
        self.open(doc)
        self.ed.notify("JSON applied", INFO)


# ---------------------------------------------------------------------- the dialogs

PRESET_PICK = "A fighter or a creature for the cursor's cell (Enter), Esc cancels"
OBJECT_PICK = "An object for the cursor's cell (Enter), Esc cancels"


class PresetPickPresenter(PickPresenter):
    """f on the placer (PresetPickScreen): the editor's fighters (`sheet:<path>`) and creatures (`creature:<id>`)."""

    TITLE_TEXT = PRESET_PICK


class ObjectPickPresenter(PickPresenter):
    """o on the placer (ObjectPickScreen): the common objects (`object:<name>`)."""

    TITLE_TEXT = OBJECT_PICK


def pick_presenter(title: str, rows: list[tuple[str, str, bool]]) -> Presenter:
    """The pick presenter of the placer's kind `title` over `rows`: (label, id, pickable)."""
    kind = {PRESET_PICK: PresetPickPresenter, OBJECT_PICK: ObjectPickPresenter}.get(title)
    return kind(rows) if kind is not None else PickPresenter(title, rows)


NEWBOX = {"width": "64", "height": "auto", "border": "thick $primary", "background": "$surface", "padding": "1 2"}
NEWLINE = {"height": "auto", "margin": "1 0 0 0"}
NEWBUTTON = {"margin": "0 2 0 0"}
NEWERROR = {"color": "$error", "height": "auto"}


class NewScenarioPresenter(Presenter):
    """New scenario (NewScenarioScreen): a name and a map; Create once `check(name)` agrees, or Cancel."""

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (
        KY.Binding("escape", "cancel", "Cancel"),
        KY.Binding("enter", "create", "Create", show=False),  # Enter in the name
    )

    def __init__(self, check: object, maps: list[tuple[str, str]]) -> None:
        """The dialog; `check(name)` says why a name is refused; `maps` are (label, value) pairs."""
        super().__init__()
        self.check, self.map_rows = check, maps
        self.values.update({"newscn-name": "", "newscn-map": maps[0][1] if maps else K.BLANK})
        self.error = ""
        self.focused = "newscn-name"

    def view(self) -> K.Root:
        """The heading, the name, the map, the error line and the buttons."""
        v = self.values
        box = K.Column(
            K.Static("New scenario (written on ctrl+s)"),
            K.Input(id="newscn-name", value=v["newscn-name"], placeholder="name", parts=FM.PLACEHOLDER),
            K.Select(
                id="newscn-map",
                options=tuple(self.map_rows),
                value=v.get("newscn-map", K.BLANK),
                prompt="map",
                expanded=self.opened.get("newscn-map", False),
                parts=FM.CHOICE | {"current": {"margin": "1 0 0 0"}},  # `#newscn Horizontal`: SelectCurrent is one
            ),
            K.Static(self.error, id="newscn-error", style=NEWERROR),
            K.Row(
                K.Button(id="newscn-create", label="Create", variant="primary", style=NEWBUTTON),
                K.Button(id="newscn-cancel", label="Cancel", style=NEWBUTTON),
                style=NEWLINE,
            ),
            id="newscn",
            style=NEWBOX,
        )
        return K.Root(box, style={"align": "center middle"})

    def action_create(self) -> None:
        """Create: the new scenario's name and map, unless refused."""
        name = self.values["newscn-name"].strip()
        value = self.values.get("newscn-map", K.BLANK)
        why = self.check(name) or (None if value != K.BLANK else "Pick a map.")  # type: ignore[operator]
        if why:
            self.error = why
            return
        if self.ctx is not None:
            self.ctx.pop({"name": name, "map": value})

    def on_pressed(self, event: EV.Pressed) -> None:
        """Create or Cancel."""
        if event.target == "newscn-create":
            self.action_create()
        elif event.target == "newscn-cancel":
            self.action_cancel()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in a field cancels, as NewScenarioScreen's."""
        self.action_cancel()
