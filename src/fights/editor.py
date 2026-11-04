#!/usr/bin/env python3
"""Brawl editor (Textual): actions, creatures, fighters, objects, maps, scenarios and tilesets.

It holds the actions of the common pool, the creature templates and the fighter sheets, the
creatures and fighters themselves, the common objects, the maps, the scenarios and the tilesets: each made, edited,
copied and deleted here.

    uv run editor [--common DIR] [--creatures DIR] [--objects DIR] [--fighters DIR] [--maps DIR]
                            [--scenarios DIR] [--tilesets DIR] [--mirror DIR | --no-mirror] [--tiles NAME|PATH]

Left (all in the active setting, <setting> = data/settings/<id>/, its parent's records marked): every action, by
file (<setting>/common/actions/, common/creatures/, fighters/), grouped by category, the common objects
(<setting>/common/objects/), the maps (<setting>/maps/, subfolders included), the scenarios (<setting>/scenarios/)
and the tilesets (<setting>/tiles/). A map opens a painter (glyph palette, legend with its effects and lights, name,
tags and size); a scenario opens a placer (its map with the presets, slots, objects, zones and the selected wave, keys
to add, move and remove them) and its entry list (objectives and waves included); a tileset opens its tiles, rules and
colours. New, Copy and Delete act on the highlighted kind of record; nothing is written before ctrl+s. Middle: a form
for what is highlighted: an action, or a creature or fighter (its name in the tree); every field with its help
(hover for the tooltip; the focused field's help is shown under the form), and the raw JSON for anything the
form can't express. Right: engine errors (they block a save), the character builder's guidelines (warnings),
and for an action balance figures from balance.py (hit and crit chance, damage per use and per stamina point,
what it inflicts, a hit-chance grid by stats, the common actions of the same category in the same matchup); for
a creature or fighter its strength from rating.py (duels against opponents with every stat at N: the level it
fights at, how it wins, what it uses).

Edits stay in memory until ctrl+s, which saves every changed file (a common file is also copied into the
brawl-character skill's references/common_actions/). Only the fields you touch change: a field emptied or set
back to its default is removed, everything else keeps its form.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import re
import sys
import tempfile
import threading
from operator import attrgetter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.suggester import SuggestFromList
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    ContentSwitcher,
    Footer,
    Header,
    Input,
    Label,
    OptionList,
    Select,
    SelectionList,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.ui import mapview as MV
from fights.ui.panels import panel_bindings
from fights.engine import tilesets as T
from fights.ui.editor.mappick import MapPickScreen, PickMap  # re-exported
from fights.ui.editor.maps import (  # re-exported: editor.FittedMap, editor.rect_cells, ...
    FIGHT_SETTINGS,
    MAX_SIDE,
    MIN_WALLED,
    EXITS_SHOWN,
    PAINTER_HELP,
    NEW_GLYPHS,
    WALL,
    FLOOR,
    DOOR,
    new_map_data,
    rect_cells,
    outline_cells,
    line_cells,
    SHAPES,
    TOOL_KEYS,
    resize_rows,
    map_size,
    paint_grid,
    FittedMap,
    SIGHT_CHOICES,
    SIGHT_OF,
    COVER_CHOICES,
    default_tile,
    resolved_tile,
    tile_options,
    more_label,
    more_tooltip,
    HIDDEN_RULE,
    HIDDEN_COVER,
    terrain_words,
    _stop_and_create,
    _mapline,
    _new_map_size_problem,
    _set_legend_key,
)
from fights.ui.editor.scenarios import (  # re-exported: editor.ScenarioPlacer, editor.wave_lines, ...
    KIND_WORD,
    NO_OBJECTIVES,
    ENTRIES_W,
    STACK_ENTRIES,
    WAVE_BG,
    SCENARIO_HELP,
    SELECT_BG,
    objective_words,
    objective_lines,
    wave_lines,
    where_text,
    wave_trigger,
    ScenarioPlacer,
    PickScreen,
    PresetPickScreen,
    ObjectPickScreen,
    WHEN_KINDS,
    OBJECTIVE_HELP,
    rule_fields,
    ScenarioForm,
    NewScenarioScreen,
    _resolve_in,
    _entry_lines,
    _put_entry,
    _choose_entry,
    _show_people_fields,
    _show_wave_fields,
    _people_label,
    _entry_field,
    _summary_who,
    _summary_zones,
)
from fights.present.editor.model import ERRORS_SHOWN, MODE_KIND, EditorModel, SaveHooks, root_of
from fights.present.editor import forms as FM
from fights.present import kit as K
from fights.present.editor import mapform as MF
from fights.present.editor import maps as MP
from fights.present.editor import folders as FO
from fights.present.editor import objects as PO
from fights.present.editor import records as PRC
from fights.present.editor import steps as PS
from fights.present.editor.moves import FolderModel
from fights.present.editor import presenter as PE
from fights.present.editor import tree as TR
from fights.present.editor.presenter import EditorPresenter, EditorProgram
from fights.ui.editor import export as EX
from fights.ui.panels import focus_panel
from fights.ui.presenter_host import PresenterApp, screen_for
from fights.ui.editor.folders import FolderPickScreen, Folders
from fights.ui.editor.inherit import Inherit
from fights.ui.editor.objects import object_words  # re-exported
from fights.ui.editor import panes as EP
from fights.ui.editor.records import (  # re-exported: editor.render_stats, ...
    NEW_ACTION,
    RATING_JOBS,
    TIER_SLACK,
    TOGGLE_DEFAULTS,
    _stats_damage,
    _stats_effects,
    _stats_peers,
    new_sheet_data,
    pct,
    render_rating,
    render_stats,
    start_rating_tracker,
)
from fights.ui.editor.tree import GROUP_KIND, KIND_OF_SCOPE  # re-exported
from fights.ui.editor.tiles import (  # re-exported: editor.TILE_KEYS, editor.preview_text, ...
    TILE_KEYS,
    live,
    preview_text,
    tile_prompt,
)
from fights.present.editor.legend import LegendDetail
from fights.present.editor.mapform import NewMapPresenter
from fights.ui.editor.fields import (  # re-exported: editor.FIELDS, editor.FieldRow, ...
    OBJECT_TAGS,
    RANGE_KEYS,
    STAT_SPECS,
    Field,
    CONDS_HELP,
    SECTIONS,
    FIELDS,
    STAT_HELP,
    FIXED_HELP,
    STAT_FIELDS,
    SHEET_SECTIONS,
    CREATURE_SECTIONS,
    OBJECT_SECTIONS,
    OBJECT_FIELDS,
    FORMS,
    FieldRow,
    CUSTOM,
    holding_options,
    common_object,
)
from fights.ui.editor.tournaments import TournamentForm  # re-exported: editor.TournamentForm
from fights.ui.editor.campaigns import CampaignForm  # re-exported: editor.CampaignForm
from fights.ui.editor.world_placer import WorldPlacer  # re-exported: editor.WorldPlacer
from fights.ui.editor.worlds import PLACER_HELP as WORLD_HELP
from fights.ui.editor.worlds import WorldForm  # re-exported: editor.WorldForm
from fights.ui.editor.docs import (  # re-exported: editor.Source, editor.MapDoc, ...
    ConfirmScreen,
    Source,
    Owner,
    ObjectDoc,
    load_objects,
    sorted_actions,
    numbered,
    whole_file,
    write_atomic,
    load_owners,
    UNDO_MAX,
    map_json_compact,
    slug,
    paint_rows,
    _SourceDoc,
    _WholeDocUndo,
    MapDoc,
    load_maps,
    _load_docs,
    SCENARIO_LISTS,
    SCENARIO_COMPACT,
    scenario_json_compact,
    XY,
    ZONE,
    zone_of,
    cell_of,
    entry_list_in,
    entry_in,
    ScenarioDoc,
    load_scenarios,
    TournamentDoc,
    load_tournaments,
    CampaignDoc,
    WorldDoc,
    load_campaigns,
    load_worlds,
    TilesetDoc,
    load_tilesets,
    _put_problems,
    _new_file_problem,
    get_path,
    set_path,
    PRUNE,
    TILESET_COMPACT,
    tileset_json_compact,
)
from fights.ui.editor.dialogs import (  # re-exported: editor.Tick, editor.NewFighterScreen, ...
    Ask,
    AskScreen,
    CondList,
    CondRow,
    NewCreatureScreen,
    NewFighterScreen,
    NewObjectScreen,
    NewTileScreen,
    NewTilesetScreen,
    RenameScreen,
    Tick,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from textual import events
    from textual.screen import Screen
    from textual.widget import Widget
    from textual.widgets.tree import TreeNode

MIRROR_PATH = paths.SKILL / "references" / "common_actions"
FIGHTERS_PATH = R.FIGHTERS_PATH  # settings.activate() points it at a setting
TILESETS_PATH = T.TILES_PATH
AREA_OF_KIND = {
    "scenario": "scenario_form",
    "tournament": "tournament_form",
    "campaign": "campaign_form",
    "world": "world_form",
}  # what New / Copy / Delete act on in a native form -> where the app reaches the form that makes it
FORM_MODES = ("scenario", "tournament", "campaign", "world")  # with a native form: app.<mode>_form


# --------------------------------------------------------------------------- field specs


# --------------------------------------------------------------------------- dict paths


# --------------------------------------------------------------------------- widgets


# --------------------------------------------------------------------------- files


# --------------------------------------------------------------------------- maps


# --------------------------------------------------------------------------- scenarios


# --------------------------------------------------------------------------- app


class EditorApp(PresenterApp):
    """The editor: the tree of records, the form for the open one, and its lint and figures."""

    PANELS = PE.EDITOR_PANELS  # the panel keys (the presenter's table; ui/editor/panes.py: the native forms' rows)

    TITLE = "Brawl editor"
    CSS = """
    #main { height: 1fr; }
    #left { width: 42; }
    #tree { height: 1fr; border: round $primary; }
    #tools { height: 2; grid-size: 4; grid-columns: 1fr; grid-gutter: 0 1; }
    #tools Button { width: 100%; min-width: 6; content-align: left middle; text-align: left; }
    #center { width: 1fr; }
    #tabs { height: 1fr; }
    #form, #form-sheet, #form-creature { padding: 0 1; }
    #help { height: 5; border: round $secondary; padding: 0 1; }
    #right { width: 64; border: round $secondary; padding: 0 1; }
    .matchup { height: 1; }
    .matchup Select { width: 1fr; }
    .mlabel { width: 10; color: $text-muted; }
    .info { padding: 0 1; margin-bottom: 1; }
    #problems { margin-top: 1; }
    .fieldrow { height: auto; }
    .line { height: auto; }
    .flabel { width: 22; color: $text-muted; }
    .line Input { width: 1fr; }
    .line Select { width: 1fr; }
    Input.small { width: 12; }
    .line Input.stat { width: 7; margin-right: 1; }
    .line Input.range { width: 10; margin-right: 1; }
    /* empty fields: dim italic placeholder, clearly not a value */
    Input > .input--placeholder { color: $text-disabled; text-style: italic; }
    SelectCurrent Static#label { color: $text-disabled; text-style: italic; }
    SelectCurrent.-has-value Static#label { color: $foreground; text-style: none; }
    /* toggles: [ ] and a dim label when off, a green [x] and a bright label when on */
    Tick { background: transparent; }
    Tick > .toggle--button { color: $text-muted; background: transparent; }
    Tick > .toggle--label { color: $text-muted; }
    Tick.-on > .toggle--button { color: $text-success; text-style: bold; }
    Tick.-on > .toggle--label { color: $foreground; text-style: bold; }
    .ticks { grid-size: 4; grid-gutter: 0 1; height: auto; width: 1fr; }
    .ticks Tick { width: 1fr; }
    .line > Tick { width: 6; }
    .condlist { width: 1fr; height: auto; }
    .condrow { height: 1; }
    .condrow Select { width: 22; }
    .condrow Input.small { width: 12; margin-left: 1; }
    .condrow Button { margin-left: 1; min-width: 3; }
    Collapsible { height: auto; padding-bottom: 0; }
    Collapsible > Contents { padding: 0 0 0 1; }
    #json { height: 1fr; }
    #jsonbar { height: 1; }
    #form-map { padding: 0 1; }
    .mapline { height: 1; }
    .mapline Label { width: 8; color: $text-muted; }
    .mapline Input { width: 1fr; }
    .mapline Input.small { width: 8; margin-right: 2; }
    #map-status { height: 1; color: $text-muted; }
    #layer-bar { height: 1; }
    #layer-bar Button { min-width: 8; margin-right: 1; }
    #layer-bar Label { color: $text-muted; }
    #map-encounters { width: 1fr; }
    #area-panel { height: auto; display: none; }
    #map-body { height: 1fr; }
    #paint-col { width: 1fr; height: 1fr; }
    #painter { width: 1fr; height: 1fr; border: round $primary; }
    #painter:focus { border: round $accent; }
    #palette-box { width: 44; }
    #palette { height: 1fr; min-height: 5; border: round $secondary; }
    #legend-entry { height: auto; }
    #legend-fields { height: auto; }
    #legend-note { height: auto; color: $text-muted; }
    .lline { height: 1; }
    .lline Label { width: 6; color: $text-muted; }
    .lline Label.lgap { width: 7; padding-left: 1; }
    .lline Input { width: 1fr; }
    .lline Input.glyph { width: 3; }
    .lline Input.lcost { width: 6; }
    .lline Select { width: 1fr; }
    .lline Tick { width: 1fr; }
    .lline Button { min-width: 3; margin-right: 1; }
    #form-scenario { padding: 0 1; }
    #form-tournament { padding: 0 1; }
    #form-campaign { padding: 0 1; }
    #form-world { padding: 0 1; }
    #wd-mapbox, #wd-details, #wd-entrybox, #wd-placebox, #wd-roadbox, #wd-groupbox, #wd-ends { height: auto; }
    #wd-hint { height: auto; color: $text-muted; }
    #wd-body { height: auto; }
    #wd-placer { width: 1fr; height: 12; border: round $primary; }
    #wd-placer:focus { border: round $accent; }
    #wd-column { width: 1fr; height: auto; padding-left: 1; }
    #wd-body.stacked { layout: vertical; }
    #wd-body.stacked #wd-column { padding-left: 0; }
    #wd-things { height: auto; max-height: 12; border: round $secondary; }
    #wd-unhead { color: $text-muted; }
    #wd-unplaced { height: auto; max-height: 6; }
    #wd-keys, #wd-mapnote, #wd-eto { height: auto; margin-top: 1; }
    #wd-premove { margin-top: 1; }
    .cphead { color: $text-muted; margin-top: 1; }
    .cpbar { height: 1; }
    .cpbar Button { margin-right: 1; min-width: 4; }
    .cpbar Select { width: 32; margin-right: 1; }
    #cp-roster { height: auto; max-height: 12; }
    #cp-anyone { height: auto; }
    #cp-stepbox, #cp-sets, #cp-joins, #cp-next, #cp-endings { height: auto; }
    .cprow { height: 1; layout: grid; grid-gutter: 0 1; }
    .cpset, .cpjoin { grid-size: 3; grid-columns: 1fr 1fr 3; }
    .cpnext { grid-size: 6; grid-columns: 12 1fr 1fr 1fr 3 3; }
    .cpend { grid-size: 4; grid-columns: 1fr 10 2fr 3; }
    .cprow Button { min-width: 3; }
    .cprow Input, .cprow Select { width: 100%; }
    #cp-scenario { width: 1fr; content-align: left middle; text-align: left; }
    .tnline { height: 1; margin-bottom: 1; }
    .tnline Label { width: 14; }
    .tnline Input { width: 1fr; }
    .tnline Select { width: 1fr; }
    #tn-need { height: auto; }
    .tnhead { text-style: bold; margin-top: 1; }
    #tn-people { height: auto; max-height: 18; }
    #tn-peoplebar, .tnround { height: 1; }
    #tn-peoplebar Button { margin-right: 1; min-width: 4; }
    .tnround { layout: grid; grid-size: 3; grid-columns: 1fr 11 3; grid-gutter: 0 1; }
    .tnround Button { min-width: 3; }
    .tnround Button.tnpick { width: 100%; content-align: left middle; text-align: left; }
    .tnround Input { width: 100%; }
    .tnroundhead Label { color: $text-muted; }
    #tn-rounds, #tn-playoffrounds { height: auto; }
    #form-tileset { padding: 0 1; }
    .tspreview { height: auto; max-height: 8; border: round $secondary; padding: 0 1; }
    #ts-body { height: 1fr; }
    #ts-tiles-box { width: 36; }
    #ts-tiles { height: 1fr; border: round $secondary; }
    #ts-tile-buttons { height: 1; }
    #ts-tile-buttons Button { margin-right: 1; min-width: 3; }
    #ts-right { width: 1fr; padding-left: 1; }
    #ts-right .mapline Label { width: 18; }
    .swatch { width: 4; margin-left: 1; }
    .rulerow { height: 1; }
    .rulerow Input.rtags { width: 1fr; }
    .rulerow Select.rblocks { width: 18; margin-left: 1; }
    .rulerow Select.rtile { width: 24; margin-left: 1; }
    .rulerow Input.rglyph { width: 5; margin-left: 1; }
    .rulerow Input.rfg { width: 10; margin-left: 1; }
    .rulerow Button { min-width: 3; margin-left: 1; }
    #ts-defaults, #ts-objects { height: auto; }
    .mapline Select { width: 1fr; }
    #scn-briefing { height: 4; }
    #scn-status { height: 1; color: $text-muted; }
    #scn-body { height: 1fr; }
    #placer { width: 1fr; height: 1fr; border: round $primary; }
    #placer:focus { border: round $accent; }
    #entries-box { width: 44; }
    #entry-side { height: auto; }
    #scn-body.stacked { layout: vertical; }
    #scn-body.stacked #entries-box { width: 1fr; height: 1fr; layout: horizontal; }
    #scn-body.stacked #entry-side { width: 52; height: 1fr; padding-left: 1; }
    #scn-body.stacked #entry-fields { max-height: 100%; }
    #entries { height: 1fr; border: round $secondary; }
    #entry-fields { height: auto; max-height: 18; }
    #entry-buttons { height: 1; }
    #entry-buttons Button { margin-right: 1; min-width: 3; }
    #ob-who { height: auto; max-height: 6; }
    .ruleblock { height: auto; }
    .ruleblock Label { color: $text-muted; }
    #entry-title { height: auto; color: $text-muted; }
    #entry-fields .mapline Label { width: 10; }
    #entry-fields, #ts-right, #tn-people, #scn-briefing { border: round $secondary; }
    #right:focus, #palette:focus, #entries:focus, #ts-tiles:focus, #entry-fields:focus, #ts-right:focus,
    #tn-people:focus, #scn-briefing:focus { border: round $warning; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [  # the editor presenter's, as the app's (the key reference reads them)
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("ctrl+n", "new", "New", priority=True),
        Binding("alt+n", "new", "New", priority=True, show=False),  # ctrl+n never reaches a browser tab
        Binding("ctrl+e", "export", "Export", priority=True),
        Binding("ctrl+q", "quit_safely", "Quit", priority=True),
        # Esc in a native form's field or the JSON: the focus to its panel; active only there (check_action())
        Binding("escape", "leave_field", "Leave the field", priority=True, show=False),
        *panel_bindings(PE.EDITOR_PANELS),
    ]

    def __init__(
        self,
        common: Path = R.COMMON_PATH,
        creatures: Path = R.COMMON_CREATURES_PATH,
        fighters: Path | None = FIGHTERS_PATH,
        mirror: Path | None = MIRROR_PATH,
        maps: Path | None = R.MAPS_PATH,
        *,
        tiles: str | None = None,
        scenarios: Path | None = R.SCENARIOS_PATH,
        objects: Path | None = None,
        tilesets: Path | None = None,
        logs: Path | None = paths.LOGS,
        tournaments: Path | None = R.TOURNAMENTS_PATH,
        campaigns: Path | None = R.CAMPAIGNS_PATH,
        worlds: Path | None = R.WORLDS_PATH,
    ) -> None:
        """Set up the editor on the folders it edits (`tiles`: the painter's tileset, None: by the theme)."""
        model = EditorModel(
            common,
            creatures,
            fighters,
            mirror,
            maps,
            scenarios=scenarios,
            objects=objects if objects is not None else R.COMMON_OBJECTS_PATH,
            tilesets=tilesets if tilesets is not None else TILESETS_PATH,
            logs=logs,
            tournaments=tournaments,
            campaigns=campaigns,
            worlds=worlds,
        )
        model.folders = TreeFolders(model, self)
        super().__init__(EditorProgram(model, native=self))
        start_rating_tracker()
        self.model = model
        self._init_view(tiles)
        self.ed: EditorPresenter = self.program.first()  # the editor presenter: the shell and the record half
        self.folders = self.ed.folders  # the one-file kinds' folders, the marks and the moves (the model's)
        self.inherit = self.ed.inherit  # the active setting: inherited records, overrides, hides

    def _init_view(self, tiles: str | None) -> None:
        """__init__(): what the app holds beside the model: the native forms' timers and state, --tiles."""
        self.tiles = tiles  # --tiles NAME|PATH (the model's); None: dark or light by the theme (pick_tiles())
        self.who_shown = None  # what the objective's who list shows (show_entry_fields())
        self._scenario_timer = None
        self._tournament_timer = None
        self._campaign_timer = None
        self._world_timer = None
        self.records = RecordsShim(self)  # what the native forms ask of the record half (the matchup, the duels' lock)

    # ------------------------------------------------------------------ the start
    def on_mount(self) -> None:
        """The theme followed (the presenter's screen is the default one: get_default_screen())."""
        self.pick_tiles()
        if not self.tiles:
            self.theme_changed_signal.subscribe(self, self.pick_tiles)

    def get_default_screen(self) -> Screen:
        """The editor presenter's screen, under every other one, its native forms made first.

        So `app.query()` and `screen_stack[0]` find it, as they found the old editor's own screen.
        """
        self.natives = {kind: NATIVE_CLASSES[kind](id=f"form-{kind}") for kind in NATIVE_FORMS}
        return screen_for(self.ed)

    def mounted(self) -> None:
        """The presenter's screen is up (EditorPresenter.mounted()): the native forms wired, --open shown."""
        EP.title_panels(self)
        self.scenario_form.placer().moved = self.scenario_form.show_scenario_status
        self.main.query_one("#help", Static).can_focus = False
        target = self.open_target(self.open_at) if self.open_at else None
        if target is not None:
            self.call_after_refresh(self.show_target, *target)

    def pick_tiles(self, *changed: object) -> None:
        """The painter's tileset: --tiles, else `light` on a light theme and `dark` otherwise.

        The painter's tileset: --tiles, else `light` on a light theme and `dark` otherwise (again on a theme
        change: the painter, the legend rows and the summary follow).
        """
        if not self.tiles:
            self.theme_tiles = "dark" if self.current_theme.dark else "light"
        self.refresh_drawing_tileset(redraw=bool(changed))

    def drawing_doc(self) -> TilesetDoc | None:
        """The editor's record of the tileset it draws with, if it holds it (the model's)."""
        return self.model.drawing_doc()

    @property
    def tileset(self) -> dict:
        """The tileset the map side draws with (the model's: --tiles or the theme's, its unsaved edits shown)."""
        return self.model.drawing_tileset()

    def refresh_drawing_tileset(self, *, redraw: bool = True) -> None:
        """The drawing tileset made again (the model's); on a change the open map or scenario redraws."""
        if not self.model.refresh_tileset() or not redraw:
            return
        if self.mode == "map" and self.map is not None:
            self.ed.map_area.show(self.map.data)
            self.ed.map_area.changed()
            self.redraw()
        if self.mode == "scenario" and self.scenario is not None:
            self.scenario_form.placer().side_colors.clear()
            self.scenario_form.refresh_placer()

    def open_target(self, what: str) -> tuple[WorldDoc, str | None] | None:
        """--open world:NAME[/ID]: the world it names and the id in it (None, with a warning, for no such world)."""
        kind, _, rest = what.partition(":")
        doc, rid = None, None
        if kind == "world":
            doc = self.world_named(rest)
            if doc is None and "/" in rest:
                name, rid = rest.rsplit("/", 1)
                doc = self.world_named(name)
        if doc is None:
            self.notify(f"--open: no world {rest or what!r}", severity="warning", timeout=8)
            return None
        return doc, rid

    def show_target(self, doc: WorldDoc, rid: str | None) -> None:
        """--open: the world's form, at its place, entry or NPC `rid`; a warning when it has none by that id."""
        self.world_form.select_world(doc)
        if rid and (why := self.world_form.open_record(rid)):
            self.notify(why, severity="warning", timeout=8)

    def world_named(self, name: str) -> WorldDoc | None:
        """The world whose name, file stem or path is `name` (any case), or None."""
        low = name.lower()
        for d in self.worlds:
            if low in (str(d.name).lower(), d.source.path.stem.lower()) or str(d.source.path) == name:
                return d
        return None

    # ------------------------------------------------------------------ the presenter's screen
    @property
    def main(self) -> Screen:
        """The editor presenter's screen (queries must not land on a dialog that's open)."""
        return next((s for s in self.screen_stack if getattr(s, "presenter", None) is self.ed), self.screen_stack[0])

    def redraw(self) -> None:
        """The editor's screen drawn again from the presenter (a native form changed what it shows)."""
        screen = self.main
        if getattr(screen, "presenter", None) is self.ed and screen.is_attached:
            self.ed.touch()
            screen.redraw()  # type: ignore[attr-defined]

    def after_redraw(self, screen: object) -> None:
        """The editor's screen was drawn again (the adapter's hook): the records' tree nodes, the fields' names."""
        if getattr(screen, "presenter", None) is not self.ed:
            return
        self.sync_nodes()
        widgets = getattr(screen, "widgets", {})
        templates = self.ed.templates()
        states = [*self.ed.fields.values(), *(x for b in self.ed.steps.values() for blk in b for x in blk.values())]
        for st in states:
            if (row := widgets.get(st.row_id)) is not None:
                row.f = st.f  # what the old FieldRow carried: its field, and read()
                row.read = lambda st=st: st.value(templates)
                row.write = lambda v, st=st: self.write_field(st, v)
        for cid, (_, part) in self.ed.index.parts.items():
            w = widgets.get(cid)
            if w is not None and w.name is None:
                w._name = part  # noqa: SLF001  a field's part as its widget's name (the form's own were so named)

    def set_subtitle(self, text: str) -> None:
        """The header's sub-title (a native form's record)."""
        self.ed.sub_title = text
        self.redraw()

    def show_help(self, text: Text | str) -> None:
        """The help line under the form (a native form's widget focused)."""
        self.ed.help = text if isinstance(text, Text) else Text(text)
        self.redraw()

    def show_form(self, _form_id: str = "") -> None:
        """A native form opened (its kind is the model's mode): the switcher shows it."""
        self.ed.not_here = None
        self.ed.show_json()
        self.redraw()

    def problems_box(self) -> SideBox:
        """The right column's checks, as a native form writes them."""
        return SideBox(self, "problems")

    def stats_box(self) -> SideBox | None:
        """The right column's figures or summary, as a native form writes them (None while the app shuts down)."""
        return SideBox(self, "stats") if self.screen_stack else None

    def tree_cursor(self, kind: str, doc: object) -> None:
        """The tree's cursor on a one-file record of `kind` (its folder and group opened), quietly."""
        rel = self.folders.rel_dir(kind, doc)
        self.ed.open_folder(kind, rel if rel in self.folders.dirs.get(kind, set()) else "")
        self.ed.cursors["tree"] = TR.doc_id(kind, doc)
        self.ed.folders.highlight_record(doc)
        self.redraw()

    # ------------------------------------------------------------------ the views the native forms and tests read
    @property
    def rows(self) -> RowsView:
        """The action form's rows by field path (their widgets)."""
        return RowsView(self)

    @property
    def char_rows(self) -> dict[str, RowsView]:
        """The sheet, creature and object forms' rows by field path (the shown form's widgets)."""
        return {scope: RowsView(self) for scope in ("sheet", "creature", "object")}

    @property
    def step_lists(self) -> dict[str, StepListView]:
        """The open action's step lists, by name."""
        return {name: StepListView(self, name) for name in PS.LIST_TITLES}

    def tree_node(self, nid: str) -> TreeNode | None:
        """The Textual node of the editor tree's node `nid`."""
        screen = self.main
        return getattr(screen, "tree_nodes", {}).get("tree", {}).get(nid)

    @property
    def groups(self) -> dict[str, TreeNode | None]:
        """The tree's group nodes by key (`common`, `creature`, `sheet`, `object`, ..., `tileset`)."""
        return {key: self.tree_node(TR.group_id(key)) for key, _ in TR.GROUPS}

    @property
    def maps_node(self) -> TreeNode | None:
        """The Maps group's node."""
        return self.tree_node(TR.group_id("map"))

    @property
    def scenarios_node(self) -> TreeNode | None:
        """The Scenarios group's node."""
        return self.tree_node(TR.group_id("scenario"))

    @property
    def creature_files(self) -> dict[Path, TreeNode | None]:
        """Each creatures file's node, by its path."""
        paths_ = {o.source.path for o in self.owners if o.scope == "creature"}
        return {p: self.tree_node(f"file:creature:{p}") for p in paths_}

    def sync_nodes(self) -> None:
        """Each record's `nodes` / `node` set to its node in the Textual tree (what the tree's tests read)."""
        index = getattr(self.main, "tree_nodes", {}).get("tree", {})
        for o in self.owners:
            o.nodes = {}
        for doc in [*self.objects, *self.model.file_docs()]:
            doc.node = None
        for nid, ref in self.ed.refs.items():
            tn = index.get(nid)
            kind = ref[0]
            if kind == "owner" and ref[1] is not None:
                ref[1].nodes["owner"] = tn
            elif kind == "action" and ref[1] is not None and ref[2] is not None:
                ref[1].nodes[id(ref[2])] = tn
            elif kind in ("object", *FO.RECORD_LISTS) and len(ref) > 1 and ref[1] is not None:
                ref[1].node = tn

    # ------------------------------------------------------------------ the native forms' hooks (EditorPresenter)
    def open(self, kind: str, doc: object) -> None:
        """A map-side record highlighted in the tree: its form opens it."""
        getattr(getattr(self, f"{kind}_form"), f"select_{kind}")(doc)

    def verb(self, verb: str) -> None:
        """New, Copy or Delete on a map-side kind (or a tile): its form's."""
        self.dispatch(verb)

    def export(self) -> None:
        """Export a map-side record (a readable copy, editor/export.py)."""
        EX.export(self)

    def focus_panel(self, pid: str) -> bool:
        """A panel key the presenter's view doesn't hold: a native form's own panel (the painter, the palette...)."""
        if pid == EP.FORM.id:
            return EP.focus_form(self)
        return focus_panel(self, pid)

    def tile_focus(self) -> bool:
        """Whether the tileset form's tile list has the focus (New, Copy, Delete act on a tile then)."""
        return self.ed.tileset_area.tile_focus()

    def lint_hooks(self) -> dict:
        """The native forms' lint, by the model's list name (what blocks a save; maps and tilesets: the model's)."""
        return {
            "scenarios": self.scenario_form.scenario_problems,
            "tournaments": self.tournament_form.tournament_problems,
            "campaigns": self.campaign_form.campaign_problems,
            "worlds": self.world_form.world_problems,
        }

    def forget_map(self, path: Path) -> None:
        """A saved or removed map file read anew next time."""
        self.ed.map_area.forget(path)

    def saved(self) -> None:
        """After a save: the drawing tileset reread, the shown form linted again."""
        self.refresh_drawing_tileset()
        if self.mode in FORM_MODES:
            self.changed(recompute=False)

    # ------------------------------------------------------------------ the record half (the presenter's)
    def select(self, o: Owner, a: dict) -> None:
        """Open action `a` of `o` in the form, with its matchup and figures, the tree's cursor on it."""
        self.ed.open_action(o, a)
        self.ed.expanded.setdefault("tree", set()).update(
            {
                TR.group_id(TR.GROUP_OF_KIND.get(o.scope, o.scope)),
                TR.owner_id(o),
                f"category:{o.key}:{a.get('category') or '?'}",
            }
        )
        self.ed.cursors["tree"] = f"action:{o.key}:{a.get('id') or '?'}"
        self.redraw()

    def select_char(self, o: Owner) -> None:
        """Edit a fighter sheet or a creature template in the middle panel (its actions stay in the tree)."""
        self.ed.open_char(o)
        tree_open = self.ed.expanded.setdefault("tree", set())
        tree_open.add(TR.group_id(o.scope))
        if o.scope == "creature":
            tree_open.add(f"file:creature:{o.source.path}")
        if o.scope == "sheet":
            rel = self.folders.rel_dir("fighter", o)
            self.ed.open_folder("fighter", rel if rel in self.folders.dirs["fighter"] else "")
        self.ed.cursors["tree"] = TR.owner_id(o)
        self.redraw()

    def json_view(self) -> dict:
        """What the JSON tab shows (EditorModel.json_view())."""
        return self.model.json_view()

    def show_json(self) -> None:
        """The JSON tab shows the open record."""
        self.ed.show_json()
        self.redraw()

    def mark_dirty(self, owner: Owner | None = None) -> None:
        """Mark the owner's file (default the open one) unsaved."""
        o = owner or self.owner
        if o:
            o.source.dirty = True
        self.show_dirty()

    def show_dirty(self) -> None:
        """The tree's unsaved marks and the title's count of unsaved files (the presenter draws them)."""
        self.redraw()

    def file_docs(self) -> list:
        """Every live record that is a whole file of its own (EditorModel.file_docs())."""
        return self.model.file_docs()

    def entry_sources(self) -> list:
        """Every file of records kept in a list (EditorModel.entry_sources())."""
        return self.model.entry_sources()

    def pending_deletes(self) -> list:
        """The deleted records whose own file ctrl+s removes (EditorModel.pending_deletes())."""
        return self.model.pending_deletes()

    def unsaved(self) -> set:
        """The relative paths of every file ctrl+s would write or remove (EditorModel.unsaved())."""
        return self.model.unsaved()

    def on_descendant_focus(self, ev: events.DescendantFocus) -> None:
        """A native form's widget took the focus: its help shows under the form."""
        if isinstance(ev.control, ScenarioPlacer):
            self.show_help(Text.assemble(("scenario", "bold"), "  ", SCENARIO_HELP))
        elif isinstance(ev.control, WorldPlacer):
            self.show_help(Text.assemble(("world map", "bold"), "  ", WORLD_HELP))
        elif (
            self.mode == "scenario"
            and ev.control.tooltip
            and ev.control.screen is self.main
            and any(isinstance(a, NATIVE_TYPES) for a in ev.control.ancestors)
        ):
            self.show_help(str(ev.control.tooltip))

    # ------------------------------------------------------------------ problems and stats
    def common_actions(self) -> list:
        """Every common action the editor holds (EditorModel.common_actions())."""
        return self.model.common_actions()

    def changed(self, *, recompute: bool = False) -> None:
        """After an edit: lint the open record and, with `recompute`, its figures again."""
        return self.to_open_area("changed", recompute=recompute)

    def to_open_area(self, verb: str, **kw: object) -> None:
        """The open record's area does `verb`: a native form's, else the presenter's.

        changed(): `<kind>_changed()` of the tileset, map, scenario, ... form, else the presenter's `changed()`;
        apply_json: `apply_<kind>_json()`, else the presenter's `apply_json()`.
        """
        if (kind := self.mode) in FORM_MODES:
            area = getattr(self, f"{kind}_form")
            name = f"{kind}_changed" if verb == "changed" else f"apply_{kind}_json"
            return getattr(area, name)()
        if verb == "changed":
            self.ed.changed(recompute=bool(kw.get("recompute")))
        else:
            self.ed.apply_json()
        self.redraw()
        return None

    @property
    def object_form(self) -> ObjectArea:
        """The object area: the presenter's object form (fights.present.editor.objects), as the old form's calls."""
        return ObjectArea(self)

    @property
    def tree_pane(self) -> TreeArea:
        """The tree's old calls (the presenter computes the tree from the model)."""
        return TreeArea(self)

    def write_field(self, st: FM.FieldState, value: object) -> None:
        """A field shown with `value` (the record unchanged until field_changed(): FieldRow.write())."""
        new = FM.field_state(st.f, value, st.base, self.ed.templates())
        for table in (self.ed.fields, *(blk for b in self.ed.steps.values() for blk in b)):
            for path, x in list(table.items()):
                if x is st:
                    table[path] = new
        self.redraw()

    def field_changed(self, row: Widget) -> None:
        """A field's row changed (its widgets set by hand): the presenter reads it again."""
        st = next((x for x in self.ed.fields.values() if row.id == x.row_id), None)
        if st is None:
            st = next(
                (x for b in self.ed.steps.values() for blk in b for x in blk.values() if row.id == x.row_id), None
            )
        if st is not None:
            self.ed.field_changed(st)
            self.redraw()

    @property
    def tileset_form(self) -> TilesetFormView:
        """The tileset area: the presenter's tileset form (fights.present.editor.tileform), as the old form's calls."""
        return TilesetFormView(self)

    @property
    def scenario_form(self) -> ScenarioForm:
        """The scenario area: the form, the placer, the entry list and the entry fields (editor/scenarios.py)."""
        return self.natives["scenario"]  # type: ignore[return-value]

    @property
    def tournament_form(self) -> TournamentForm:
        """The tournament area: its fields, participants and rounds (editor/tournaments.py)."""
        return self.natives["tournament"]  # type: ignore[return-value]

    @property
    def campaign_form(self) -> CampaignForm:
        """The campaign area: its fields, roster, steps and endings (editor/campaigns.py)."""
        return self.natives["campaign"]  # type: ignore[return-value]

    @property
    def world_form(self) -> WorldForm:
        """The world area: its fields, roster, maps with their entries, places (editor/worlds.py)."""
        return self.natives["world"]  # type: ignore[return-value]

    @property
    def map_form(self) -> MapFormView:
        """The map area: the presenter's map form (fights.present.editor.mapform), as the old form's calls."""
        return MapFormView(self)

    # ------------------------------------------------------------------ maps
    def debounce(self, timer: str, show: Callable[[], None], *, now: bool) -> None:
        """Stop the pending lint timer `timer` names; then `show` now, or in 0.2 s (map, scenario, tileset)."""
        if getattr(self, timer) is not None:
            getattr(self, timer).stop()
            setattr(self, timer, None)
        if now:
            return show()
        setattr(self, timer, self.set_timer(0.2, show))
        return None

    def show_problems(
        self,
        mode: str,
        doc: MapDoc | ScenarioDoc | None,
        lint: Callable[..., tuple[list, list]],
        summary: Callable[[], None],
    ) -> None:
        """`lint(doc)` into #problems, then `summary()`, while `doc` is open in `mode` (a map, a scenario)."""
        if self.mode != mode or doc is None or not self.screen_stack:
            return
        errors, warnings = lint(doc)
        _put_problems(self.problems_box(), errors, warnings)
        summary()

    @staticmethod
    def copy_doc(src: MapDoc | ScenarioDoc, name_taken: Callable[[str], bool], add: Callable[..., None]) -> None:
        """`src` as "<name> copy" (a free name), in a new `<uuid4>.json` next to it, added by `add` (copy_map, ...)."""
        base = f"{src.name} copy"
        name, n = base, 2
        while name_taken(name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        add(data, FN.new_path(src.source.path.parent), like=src.source)

    def add_doc(
        self,
        kind: str,
        data: dict,
        path: Path,
        *,
        like: Source | None,
        root: Path,
        make: Callable[..., MapDoc | ScenarioDoc],
        docs: list,
        select: Callable[..., None],
    ) -> None:
        """A new `kind` document in its folder, unsaved, the tree's cursor on it, opened with `select`."""
        src = Source(
            kind, path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = make(src, new=True)
        docs.append(doc)
        self.tree_added(kind, doc)
        select(doc)

    def tree_added(self, kind: str, doc: object) -> None:
        """A new one-file record in the tree: its folder opened, the cursor on it."""
        self.tree_cursor(kind, doc)

    def json_object(self, what: str) -> dict | None:
        """The JSON tab's text as a JSON object, or None once it is said why it isn't one (the apply_*_json)."""
        self.sync_json()
        try:
            new = json.loads(self.ed.json_text)
        except json.JSONDecodeError as e:
            self.notify(f"invalid JSON: {e}", severity="error")
            return None
        if not isinstance(new, dict):
            self.notify(f"{what} is a JSON object", severity="error")
            return None
        return new

    # ------------------------------------------------------------------ characters
    def sheet_owners(self) -> list[Owner]:
        """Every fighter sheet the editor holds."""
        return self.model.sheet_owners()

    def creature_owners(self) -> list[Owner]:
        """Every creature template the editor holds, by owner."""
        return self.model.creature_owners()

    def used_by(self, names: list[str], what: str) -> str:
        """The confirmation's words for the scenarios `names` that name `what` (EditorModel.used_by())."""
        return EditorModel.used_by(names, what)

    def clear_panel(self) -> None:
        """The open record was deleted: nothing in the middle panel edits it any more."""
        self.ed.clear_panel()
        self.redraw()

    def drop_doc(self, doc: MapDoc | ScenarioDoc | TilesetDoc, docs: list) -> None:
        """Delete a map, scenario or tileset: out of the tree and every list; its file goes on ctrl+s."""
        if doc not in docs:
            return
        docs.remove(doc)
        doc.deleted = True
        self.trash.append(doc)
        if doc in (self.map, self.scenario, self.tournament, self.campaign, self.world, self.tileset_doc):
            if doc is self.scenario:
                self.scenario = None
            if doc is self.tournament:
                self.tournament = None
            if doc is self.campaign:
                self.campaign = None
            if doc is self.world:
                self.world = None
            if doc is self.tileset_doc:
                self.tileset_doc = None
            self.clear_panel()
        self.show_dirty()

    def object_templates(self) -> list:
        """The common objects as the editor holds them (EditorModel.object_templates())."""
        return self.model.object_templates()

    # ------------------------------------------------------------------ New, Copy, Delete, Export, save, quit
    def target_kind(self) -> str:
        """What New, Copy and Delete act on (EditorModel.target_kind(); a tile while its list has the focus)."""
        return self.ed.target_kind()

    def dispatch(self, verb: str) -> bool:
        """New / Copy / Delete on what target_kind() names, when a native form makes it; False otherwise."""
        kind = self.target_kind()
        if kind not in NATIVE_KINDS:
            return False
        fn = getattr(attrgetter(AREA_OF_KIND[kind])(self), f"{verb}_{kind}", None)
        if fn is None:
            self.notify(f"{verb.capitalize()} doesn't work on a {kind}", severity="warning")
        else:
            fn()
        return True

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Esc leaves a native form's text field; anywhere else it is the presenter's, the widget's or a dialog's."""
        if action == "leave_field":
            return self.in_native_field()
        return super().check_action(action, parameters)

    def in_native_field(self) -> bool:
        """The focus is in a text field, a closed choice or a text area of a native form on the editor's screen."""
        f = self.focused
        if f is None or self.screen is not self.main or not EP.in_text_field(self):
            return False
        if isinstance(f, TextArea):  # the JSON tab's too: Esc would move a TextArea's focus on, not out
            return True
        return any(isinstance(a, NATIVE_TYPES) for a in f.ancestors)

    def action_leave_field(self) -> None:
        """Esc in a native form's text field: the focus goes to the panel that holds it, else the tree."""
        EP.leave_field(self)

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: the presenter's panel, or a native form's (the painter, the palette...)."""
        self.ed.action_focus_panel(pid)
        self.redraw()

    def action_new(self) -> None:
        """New (ctrl+n): a record of the highlighted kind."""
        self.ed.action_new()
        self.redraw()

    def action_copy(self) -> None:
        """Copy: the highlighted kind of record, else the open action as `<id>_copy`."""
        self.ed.action_copy()
        self.redraw()

    def action_export(self) -> None:
        """Export (ctrl+e): a readable copy of the open fighter, map, scenario, tournament or tileset."""
        self.ed.action_export()
        self.redraw()

    def action_delete(self) -> None:
        """Delete: the highlighted folder (its records move up), else the highlighted kind of record or the action."""
        self.ed.action_delete()
        self.redraw()

    def confirm_delete(self, question: str, go: Callable[[], None]) -> None:
        """Every delete asks first, and says it happens on save (an inherited record: whether to hide it)."""
        self.ed.confirm_delete(question, go)

    def dialog(self, d: object, then: Callable[[object], None]) -> None:
        """An editor presenter's dialog as the Textual editor's own screen of the same spec (EditorPresenter.show()).

        AskPresenter: an AskScreen (NewFighterScreen, NewCreatureScreen, NewObjectScreen by its heading);
        ConfirmPresenter: a ConfirmScreen; FolderPickPresenter: Move's FolderPickScreen (its answer the folder).
        """

        def answered(value: object) -> None:
            then(value)
            self.redraw()

        if isinstance(d, PE.ConfirmPresenter):
            self.push_screen(ConfirmScreen(d.question, d.yes), lambda ok: answered(bool(ok)))
        elif isinstance(d, PE.FolderPickPresenter):
            rows = [(label, FolderPickScreen.option_id(rel), ok) for label, rel, ok in d.rows]
            self.push_screen(
                FolderPickScreen(rows),
                lambda oid: answered(None if oid is None else str(oid).removeprefix(FolderPickScreen.PREFIX)),
            )
        elif isinstance(d, PE.AskPresenter):
            screen = next((cls for word, cls in ASK_SCREENS.items() if d.heading.startswith(word)), AskScreen)
            self.push_screen(screen(d.check, d.asks, heading=d.heading, create=d.create_label), answered)
        else:  # the map side's own dialogs (New map, the legend dialog): drawn from the presenter
            self.push_screen(self.screen_of(d), answered)  # type: ignore[arg-type]

    def apply_json(self) -> None:
        """Apply the JSON tab to the open record."""
        self.sync_json()
        return self.to_open_area("apply_json")

    def sync_json(self) -> None:
        """The JSON tab's text as the TextArea holds it now (its Changed may still be on its way)."""
        with contextlib.suppress(NoMatches):
            self.ed.json_text = self.main.query_one("#json", TextArea).text

    def blocking_errors(self) -> list[str]:
        """Every error that blocks ctrl+s, by record (EditorModel.blocking_errors(), the forms' lint hooked)."""
        self.model.lint_hooks.update(self.lint_hooks())
        self.model.lint_hooks["objects"] = lambda d: PO.object_problems(self.model, d)
        return self.model.blocking_errors()

    def action_save(self) -> None:
        """ctrl+s: write every changed file (removes the deleted ones), unless an error blocks it."""
        self.ed.action_save()
        self.redraw()

    def action_quit_safely(self) -> None:
        """ctrl+q: quit, asking first when changes aren't saved."""
        self.ed.action_quit_safely()


class TreeFolders(FolderModel):
    """The model's folders (FolderModel) that also find a folder's node in the Textual tree (`app.folders`)."""

    def __init__(self, model: EditorModel, app: EditorApp) -> None:
        """The folders of `model`, drawn in `app`'s tree."""
        super().__init__(model)
        self.app = app

    def node(self, kind: str, rel: str) -> TreeNode | None:
        """The Textual node of folder `rel` of `kind` (its group's for "")."""
        return self.app.tree_node(TR.folder_id(kind, rel))

    def group(self, kind: str) -> TreeNode | None:
        """The Textual node of `kind`'s group."""
        return self.app.tree_node(TR.group_id(TR.GROUP_OF_KIND.get(kind, kind)))


class RowsView:
    """The shown form's rows by field path (`app.rows`, `app.char_rows[scope]`): each row's widget, `#row-<path>`."""

    def __init__(self, app: EditorApp, base: str = "") -> None:
        """The rows of `app`'s form; `base`: a step block's ids' stem (`on_hit-0-`)."""
        self.app, self.base = app, base

    def __getitem__(self, path: str) -> Widget:
        """The row of field `path`."""
        try:
            return self.app.main.query_one(f"#row-{self.base}{FM.slug(path)}")
        except NoMatches as e:
            raise KeyError(path) from e

    def get(self, path: str, default: object = None) -> object:
        """The row of field `path`, else `default`."""
        try:
            return self[path]
        except KeyError:
            return default

    def __contains__(self, path: object) -> bool:
        """Whether the shown form has a row for `path`."""
        return self.get(str(path)) is not None

    def items(self) -> list[tuple[str, Widget]]:
        """(path, row) for each field of the shown form."""
        out = []
        for path in self.app.ed.fields if not self.base else ():
            row = self.get(path)
            if row is not None:
                out.append((path, row))
        return out


class StepBlockView:
    """One step block of a step list as the form shows it: its widget's queries and its rows by path."""

    def __init__(self, app: EditorApp, name: str, i: int) -> None:
        """Block `i` of list `name`."""
        self.app, self.name, self.i = app, name, i
        self.rows = RowsView(app, f"{name}-{i}-")

    def widget(self) -> Widget:
        """The block's widget."""
        return self.app.main.query_one(f"#step-{self.name}-{self.i}")

    def query_one(self, *args: object) -> Widget:
        """A widget in the block."""
        return self.widget().query_one(*args)  # type: ignore[arg-type]

    def query(self, *args: object) -> object:
        """Widgets in the block."""
        return self.widget().query(*args)  # type: ignore[arg-type]


class StepListView:
    """A step list of the open action (`app.step_lists[name]`): its blocks, add() a step as "+ step" does."""

    def __init__(self, app: EditorApp, name: str) -> None:
        """The list `name` of `app`'s open action."""
        self.app, self.name = app, name

    @property
    def blocks(self) -> list[StepBlockView]:
        """The list's blocks, in order."""
        n = len(self.app.ed.steps.get(self.name, []))
        return [StepBlockView(self.app, self.name, i) for i in range(n)]

    def add(self, kind: str) -> None:
        """A step of `kind` added where the engine plays it."""
        self.app.ed.add_step(self.name, kind)
        self.app.redraw()

    def kinds(self) -> list[str]:
        """The kinds "+ step" offers."""
        return list(PS.allowed_kinds(self.name, self.app.action or {}))


class ObjectArea:
    """The object form's old calls (select_object(), its lint, New, Copy, Delete) on the presenter and the model."""

    def __init__(self, app: EditorApp) -> None:
        """The object area of `app`."""
        self.app = app

    def select_object(self, doc: ObjectDoc) -> None:
        """Open object `doc`, the tree's cursor on it."""
        ed = self.app.ed
        ed.open_object(doc)
        ed.expanded.setdefault("tree", set()).update({TR.group_id("object"), f"file:object:{doc.source.path}"})
        ed.cursors["tree"] = f"object:{doc.source.path}:{doc.name}"
        self.app.redraw()

    def object_problems(self, doc: ObjectDoc) -> tuple[list, list]:
        """The object's lint."""
        return PO.object_problems(self.app.model, doc)

    def scenarios_naming_object(self, name: str) -> list[str]:
        """The scenarios naming an object."""
        return PO.scenarios_naming_object(self.app.model, name)

    def object_summary(self, doc: ObjectDoc) -> Text:
        """The object's summary."""
        return PO.object_summary(self.app.model, doc)

    def new_object(self) -> None:
        """New object (the presenter's dialog)."""
        self.app.ed.new_object()
        self.app.redraw()


class SelectView:
    """A legend panel's choice as the old form's Select was read: its value an int (cover, soft), Select.NULL blank."""

    def __init__(self, widget: object) -> None:
        """The choice drawn as `widget` (Textual's Select, or the harness's view of it)."""
        object.__setattr__(self, "widget", widget)

    def __getattr__(self, name: str) -> object:
        """The widget's own attribute."""
        return getattr(self.widget, name)

    @property
    def value(self) -> object:
        """The picked value: Select.NULL when blank, an int for a number."""
        v = self.widget.value  # type: ignore[attr-defined]
        if v in (K.BLANK, Select.NULL, None):
            return Select.NULL
        return int(v) if isinstance(v, str) and v.isdigit() else v

    @value.setter
    def value(self, value: object) -> None:
        """Pick `value` (Select.NULL or None: blank)."""
        self.widget.value = K.BLANK if value is Select.NULL or value is None else str(value)  # type: ignore[attr-defined]

    def __setattr__(self, name: str, value: object) -> None:
        """`value` is the choice's; anything else the widget's."""
        if name == "value":
            SelectView.value.fset(self, value)  # type: ignore[attr-defined]
        else:
            setattr(self.widget, name, value)

    def is_blank(self) -> bool:
        """Whether nothing is picked."""
        return self.value is Select.NULL

    def clear(self) -> None:
        """Nothing picked."""
        self.value = Select.NULL


LEGEND_WIDGETS = {
    "g": "lg-glyph",
    "name_in": "lg-name",
    "tags_in": "lg-tags",
    "cost_in": "lg-cost",
    "opaque": "lg-opaque",
    "cover": "lg-cover",
    "blocks": "lg-blocks",
    "hidden": "lg-hidden",
    "slide": "lg-slide",
    "soft": "lg-soft",
    "tile": "lg-tile",
    "more": "lg-more",
    "remove": "lg-remove",
    "between": "lg-between",
}  # the old LegendPanel's widgets -> the legend panel's ids
LEGEND_CHOICES = ("opaque", "cover", "soft", "tile", "between")


class LegendPanelView:
    """The legend panel (`app.map_form.panel()`) as the old LegendPanel was read: its glyph and its widgets."""

    def __init__(self, app: EditorApp) -> None:
        """The legend panel of `app`'s map form."""
        self.app = app

    @property
    def glyph(self) -> str | None:
        """The glyph whose entry the panel edits (the glyph painted; None for the plain floor's note)."""
        area = self.app.ed.map_area
        return area.glyph if area.entry() is not None else None

    @property
    def region(self) -> object:
        """Where the panel is laid out (#legend-entry's region)."""
        return self.app.main.query_one("#legend-entry").region

    @property
    def note(self) -> Widget:
        """The plain floor's note."""
        return self.app.main.query_one("#legend-note")

    def entry(self) -> dict | None:
        """The entry the panel edits."""
        return self.app.ed.map_area.entry()

    def __getattr__(self, name: str) -> object:
        """A field of the panel (`g`, `name_in`, `cost_in`, `opaque`, ...), by its id."""
        cid = LEGEND_WIDGETS.get(name)
        if cid is None:
            raise AttributeError(name)
        w = self.app.main.query_one(f"#{cid}")
        if name not in LEGEND_CHOICES:
            return w
        views = self.app.__dict__.setdefault("_selects", {})  # one per choice: `app.focused is panel.cover` holds
        if cid not in views or views[cid].widget is not w:
            views[cid] = SelectView(w)
        return views[cid]

    def query_one(self, selector: str, kind: object = None) -> object:
        """A widget of the panel."""
        return self.app.main.query_one("#legend-entry").query_one(selector, kind)  # type: ignore[call-arg]


class PainterView:
    """The painter (`app.map_form.painter()`) as the old MapPainter was read: the map's state and the form's."""

    AREA: ClassVar[dict[str, str]] = {
        "glyph": "glyph",
        "tool": "tool",
        "paint_layer": "layer",
        "risk": "risk",
        "area": "area",
        "rows": "rows",
    }

    def __init__(self, app: EditorApp) -> None:
        """The painter of `app`'s map form."""
        object.__setattr__(self, "app", app)

    @property
    def state(self) -> object:
        """The painter's MapState."""
        return self.app.ed.map_area.painter

    @property
    def area(self) -> object:
        """The map form."""
        return self.app.ed.map_area

    def __getattr__(self, name: str) -> object:
        """The form's glyph, tool and layer, else the map's state (cursor, anchor, grid, window, level, ...)."""
        if name in self.AREA:
            return getattr(self.area, self.AREA[name])
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """Set the form's glyph (the panel follows) or the map's state, drawn again."""
        if name == "update":  # a test watching what draw() shows
            object.__setattr__(self, name, value)
            return
        if name == "glyph":
            self.area.drop_entry_values()
            self.area.glyph = value
        elif name in self.AREA:
            setattr(self.area, self.AREA[name], value)
        else:
            setattr(self.state, name, value)
        self.app.redraw()

    @property
    def data(self) -> dict | None:
        """The open map's data."""
        doc = self.area.doc
        return doc.data if doc is not None else None

    def focus(self) -> None:
        """The focus on the painter."""
        self.app.ed.focused = MF.PAINTER
        self.app.redraw()

    @property
    def has_focus(self) -> bool:
        """Whether the painter has the focus."""
        return self.app.ed.focused == MF.PAINTER

    def render(self) -> Text:
        """What the painter shows (the map with its overlays, or the broken map's line)."""
        comp = K.find(self.app.ed.view(), MF.PAINTER)
        text = getattr(comp, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    def draw(self) -> None:
        """Drawn again (what it shows given to `update()`, as a Static's update() is given it: a test may watch it)."""
        self.app.redraw()
        self.update(self.render())

    def update(self, text: Text) -> None:
        """What draw() shows (nothing more here: the view draws it)."""

    def preview(self) -> list:
        """The cells the pending shape would paint (from the anchor to the cursor)."""
        return MP.shape_preview(self.area.tool, self.state.anchor, self.state.cursor)

    def show(self, data: dict | None) -> None:
        """The painter on `data` again."""
        self.area.show(data)
        self.app.redraw()

    def _act(self, name: str, *args: object) -> None:
        getattr(self.area, name)(*args)
        self.app.redraw()

    def action_paint(self) -> None:
        """Space."""
        self._act("action_paint")

    def action_tool(self, kind: str) -> None:
        """r, o, -."""
        self._act("action_tool", kind)

    def action_eyedrop(self) -> None:
        """The eyedropper (e)."""
        self._act("action_eyedrop")

    def action_digit(self, d: int) -> None:
        """A digit on the risk layer."""
        self._act("action_digit", d)

    def cancel(self) -> None:
        """Esc: the anchor dropped."""
        self.state.anchor = None
        self.area.tool = None
        self.app.redraw()


class LevelBarView:
    """The level bar (`app.map_form.level_bar()`) as the old LevelBar was read: the names, the level, its actions."""

    def __init__(self, app: EditorApp) -> None:
        """The level bar of `app`'s map form."""
        self.app = app

    @property
    def names(self) -> list[str]:
        """The levels' names, the ground first ([] without a map)."""
        doc = self.app.ed.map_area.doc
        return MP.level_names(doc.data) if doc is not None else []

    @property
    def level(self) -> int:
        """The level painted."""
        return self.app.ed.map_area.painter.level or 0

    @property
    def picks(self) -> list:
        """The levels' buttons, as the bar shows them left to right (the one painted has the class `-shown`)."""
        return list(self.app.main.query(".lvpick"))

    def _act(self, name: str, *args: object) -> None:
        getattr(self.app.ed.map_area, name)(*args)
        self.app.redraw()

    def select_level(self, z: int) -> None:
        """Paint level `z`."""
        self._act("select_level", z)

    def add_level(self) -> None:
        """`+`."""
        self._act("add_level")

    def edit_level(self) -> None:
        """`level…`."""
        self._act("edit_level")


class MapFormView:
    """The map form's old calls (`app.map_form`) on the presenter's map area (fights.present.editor.mapform)."""

    def __init__(self, app: EditorApp) -> None:
        """The map form of `app`."""
        self.app = app

    @property
    def area(self) -> MF.MapArea:
        """The presenter's map area."""
        return self.app.ed.map_area

    def _act(self, name: str, *args: object, **kw: object) -> object:
        out = getattr(self.area, name)(*args, **kw)
        self.app.redraw()
        return out

    def select_map(self, doc: MapDoc) -> None:
        """Open map `doc`, the tree's cursor on it."""
        self.area.open(doc)
        self.app.ed.cursor_on("map", doc)
        self.app.redraw()

    def painter(self) -> PainterView:
        """The painter."""
        return PainterView(self.app)

    def panel(self) -> LegendPanelView:
        """The legend panel."""
        return LegendPanelView(self.app)

    def level_bar(self) -> LevelBarView:
        """The level bar."""
        return LevelBarView(self.app)

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """A map's lint (the model's)."""
        return self.app.model.map_problems(doc)

    def show_legend_entry(self, glyph: str | None = None) -> None:
        """The legend panel on `glyph` (None: the glyph painted), as a highlight of the palette does."""
        if glyph is not None and glyph != self.area.glyph:
            self.area.drop_entry_values()
            self.area.glyph = glyph
        self.app.redraw()

    def map_changed(self, *, now: bool = False) -> None:
        """The map's checks and summary again."""
        del now
        self._act("changed")

    def show_map_status(self) -> None:
        """The status line again."""
        self.app.redraw()

    def map_stroke(self, cells: list) -> None:
        """A paint stroke on `cells`."""
        self._act("stroke", cells)

    def map_picked(self, glyph: str) -> None:
        """The glyph painted."""
        self.show_legend_entry(glyph)

    def add_legend(self) -> None:
        """`+ add feature`."""
        self._act("add_legend")

    def remove_legend(self, panel: object = None) -> None:
        """The panel's `remove`."""
        del panel
        self._act("remove_legend")

    def action_map_undo(self) -> None:
        """ctrl+z."""
        self._act("action_undo")

    def action_map_redo(self) -> None:
        """ctrl+y."""
        self._act("action_redo")

    def apply_size(self) -> None:
        """The width and height applied (Enter)."""
        self._act("apply_size")

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved, opened."""
        self._act("add_map", data, path, like)

    def new_map(self) -> None:
        """New map."""
        self._act("new_map")

    def copy_map(self) -> None:
        """Copy the open map."""
        self._act("copy_map")

    def delete_map(self) -> None:
        """Delete the open map."""
        self._act("delete_map")

    def forget_map_file(self, path: Path) -> None:
        """A map file read anew next time."""
        self.area.forget(path)


class TileListView:
    """The tile list's old calls (`app.tileset_form.tile_list`) on the presenter's tileset area."""

    def __init__(self, app: EditorApp) -> None:
        """The tile list of `app`'s tileset form."""
        self.app = app

    def tile_focus(self) -> bool:
        """Whether the focus is in the tile list."""
        return self.app.ed.tileset_area.tile_focus()

    def __getattr__(self, name: str) -> object:
        """new_tile(), copy_tile(), rename_tile(), delete_tile(), maps_naming_tile(), check_tile_name()."""
        fn = getattr(self.app.ed.tileset_area, name)

        def call(*args: object, **kw: object) -> object:
            out = fn(*args, **kw)
            self.app.redraw()
            return out

        return call


class TilesetFormView:
    """The tileset form's old calls (`app.tileset_form`) on the presenter's tileset area (tileform)."""

    def __init__(self, app: EditorApp) -> None:
        """The tileset form of `app`."""
        self.app = app

    @property
    def tile_list(self) -> TileListView:
        """The tile list and its buttons."""
        return TileListView(self.app)

    def select_tileset(self, doc: TilesetDoc) -> None:
        """Open tileset `doc`, the tree's cursor on it."""
        self.app.ed.tileset_area.open(doc)
        self.app.ed.cursor_on("tileset", doc)
        self.app.redraw()

    def tileset_problems(self, doc: TilesetDoc) -> tuple[list, list]:
        """A tileset's lint (the model's)."""
        return self.app.model.tileset_problems(doc)

    def __getattr__(self, name: str) -> object:
        """The area's own calls (new_tileset(), copy_tileset(), delete_tileset(), action_undo(), ...), drawn after."""
        aliases = {"action_tileset_undo": "action_undo", "action_tileset_redo": "action_redo",
                   "apply_tileset_json": "apply_json", "tileset_summary": "summary"}  # fmt: skip
        fn = getattr(self.app.ed.tileset_area, aliases.get(name, name))

        def call(*args: object, **kw: object) -> object:
            out = fn(*args, **kw)
            self.app.redraw()
            return out

        return call


class TreeArea:
    """The tree's old calls: the presenter's tree is the model's, so they draw it again."""

    def __init__(self, app: EditorApp) -> None:
        """The tree of `app`."""
        self.app = app

    def fill_owner(self, o: Owner, show: dict | None = None) -> None:
        """An owner's subtree again (`show`: the cursor on that action)."""
        if show is not None:
            self.app.select(o, show)
        self.app.redraw()

    def fill_objects(self) -> None:
        """The objects again."""
        self.app.redraw()


class SideBox:
    """The right column's checks (`problems`) or figures (`stats`) as a native form writes them: into the presenter."""

    def __init__(self, app: EditorApp, which: str) -> None:
        """The box `which` of `app`'s editor presenter."""
        self.app, self.which = app, which

    def update(self, text: object = "") -> None:
        """Show `text` in the box, as a Static shows a new text."""
        setattr(self.app.ed, self.which, text if isinstance(text, Text) else Text(str(text)))
        self.app.redraw()

    def render(self) -> Text:
        """What the box shows."""
        return getattr(self.app.ed, self.which)


class RecordsShim:
    """What the native forms and the tests ask of the record half: the presenter's and the model's.

    The matchup off (the presenter hides it), the duels' lock, the checks, the figures, New fighter.
    """

    lock = PE.LOCK

    def __init__(self, app: EditorApp) -> None:
        """The record half of `app`."""
        self.app = app

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """An action's lint (EditorModel.problems())."""
        return self.app.model.problems(o, a)

    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint (EditorModel.char_problems())."""
        return self.app.model.char_problems(o)

    def matchup_options(self, *, attacker: bool) -> list:
        """The matchup's choices (EditorModel.matchup_options())."""
        return self.app.model.matchup_options(attacker=attacker)

    def compute_stats(self) -> None:
        """The figures again (the presenter's worker)."""
        self.app.ed.compute_stats()

    def fighter_for(self, key: str) -> dict:
        """The fighter a matchup key stands for."""
        return PRC.fighter_for(self.app.model, key)

    def new_fighter(self) -> None:
        """New fighter: the presenter's dialog."""
        ed, m = self.app.ed, self.app.model
        ed.ask(
            PRC.new_fighter_asks(),
            "New fighter (written on ctrl+s)",
            lambda v: PRC.check_new_fighter(m, v),
            ed.new_fighter,
        )

    @staticmethod
    def show_matchup(*, on: bool) -> None:
        """The presenter shows the matchup for an action only: nothing to do."""
        del on


NATIVE_FORMS = PE.NATIVE_FORMS
NATIVE_KINDS = NATIVE_FORMS  # New / Copy / Delete made by a native form
NATIVE_CLASSES = {"scenario": ScenarioForm, "tournament": TournamentForm, "campaign": CampaignForm, "world": WorldForm}
NATIVE_TYPES = tuple(NATIVE_CLASSES.values())
ASK_SCREENS = {"New fighter": NewFighterScreen, "New creature": NewCreatureScreen, "New object": NewObjectScreen}


# --------------------------------------------------------------------------- stats rendering


MODEL_ATTRS = (
    *("objects_root", "tilesets_root", "logs_root", "maps_root", "scenarios_root", "tournaments_root"),
    *("campaigns_root", "worlds_root", "common_root", "creatures_root", "fighters_root", "mirror", "objects_mirror"),
    *("owners", "objects", "object_sources", "skipped_objects", "tilesets", "skipped_tilesets", "maps"),
    *("skipped_maps", "scenarios", "skipped_scenarios", "tournaments", "skipped_tournaments", "campaigns"),
    *("skipped_campaigns", "worlds", "skipped_worlds"),
    *("mode", "owner", "action", "char", "object", "map", "scenario", "tournament", "campaign", "world"),
    *("tileset_doc", "tile_sel", "entry", "new_owner", "new_category", "new_kind", "stash"),
    *("trash", "extra_creature_sources", "matchup_keys", "rating_cache", "last_rating", "peer_cache", "last_stats"),
    *("gen", "open_at", "tiles", "theme_tiles"),
)  # what EditorApp reads and sets on its EditorModel


def _model_property(name: str) -> property:
    """A property of EditorApp that reads and sets `name` on its model."""

    def get(app: EditorApp) -> object:
        return getattr(app.model, name)

    def put(app: EditorApp, value: object) -> None:
        setattr(app.model, name, value)

    return property(get, put, doc=f"EditorModel.{name}")


for _name in MODEL_ATTRS:
    setattr(EditorApp, _name, _model_property(_name))


def editor_title() -> str:
    """The title: "Brawl editor", and the active setting's name when the data holds settings."""
    active = SET.active()
    return f"Brawl editor: {active.name}" if active is not None and SET.is_tree() else "Brawl editor"


FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "common": ("fights.engine.resolve", "COMMON_PATH"),
    "creatures": ("fights.engine.resolve", "COMMON_CREATURES_PATH"),
    "objects": ("fights.engine.resolve", "COMMON_OBJECTS_PATH"),
    "fighters": ("fights.editor", "FIGHTERS_PATH"),
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tilesets": ("fights.editor", "TILESETS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "worlds": ("fights.engine.resolve", "WORLDS_PATH"),
}


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--common", default=R.COMMON_PATH, help="common actions folder (or one file)")
    p.add_argument("--creatures", default=R.COMMON_CREATURES_PATH, help="common creatures folder (or one file)")
    p.add_argument("--fighters", default=FIGHTERS_PATH, help="folder of fighter sheets")
    p.add_argument("--objects", default=R.COMMON_OBJECTS_PATH, help="common objects folder (or one file)")
    p.add_argument(
        "--mirror",
        default=str(MIRROR_PATH),
        help="where common action files are also copied on save "
        "(common object files go to its sibling common_objects/)",
    )
    p.add_argument("--no-mirror", action="store_true", help="don't copy common action or object files anywhere")
    p.add_argument("--maps", default=R.MAPS_PATH, help="folder of map files (subfolders included)")
    p.add_argument("--scenarios", default=R.SCENARIOS_PATH, help="folder of scenario files (subfolders included)")
    p.add_argument("--tilesets", default=TILESETS_PATH, help="folder of tileset files the editor edits")
    p.add_argument("--tournaments", default=R.TOURNAMENTS_PATH, help="folder of tournament files (subfolders included)")
    p.add_argument("--campaigns", default=R.CAMPAIGNS_PATH, help="folder of campaign files (subfolders included)")
    p.add_argument("--worlds", default=R.WORLDS_PATH, help="folder of world files (subfolders included)")
    p.add_argument(
        "--open",
        metavar="world:NAME[/ID]",
        help="open a world's form at once, scrolled to its place, entry or NPC with that id (the DM's E during play)",
    )
    p.add_argument(
        "--tiles",
        metavar="NAME|PATH",
        help=f"how the painter draws maps: a tileset's name ({', '.join(MV.TILESETS)}) or a file "
        "(default: dark or light, following the theme)",
    )
    p.add_argument(
        "--web",
        action="store_true",
        help="the editor in the browser: actions, fighters, creatures, objects, maps, tilesets, folders (not yet: "
        "scenarios, tournaments, campaigns, worlds)",
    )
    p.add_argument("--port", type=int, default=0, help="with --web: the port to serve on (default: a free one)")
    p.add_argument(
        "--lan", action="store_true", help="with --web: serve on every interface, with a token in the address"
    )
    p.add_argument("--no-browser", action="store_true", help="with --web: don't open the browser")
    SET.add_argument(p)
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the editor (`editor --help`)."""
    p = parser()
    args = p.parse_args(argv)
    given = {k for k in FOLDER_OPTIONS if getattr(args, k) is not p.get_default(k)}
    SET.activate_from(p, args)
    for k, (module, attr) in FOLDER_OPTIONS.items():  # a folder not given: the setting's layers of that kind
        setattr(args, k, getattr(sys.modules[module], attr) if k not in given else Path(getattr(args, k)))
    if args.tiles:
        try:
            MV.load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    R.use_library(R.library(args.common, args.objects, args.creatures))
    if args.web:
        return run_web(args)
    app = EditorApp(
        args.common,
        args.creatures,
        args.fighters,
        None if args.no_mirror else Path(args.mirror),
        args.maps,
        tiles=args.tiles,
        scenarios=args.scenarios,
        objects=args.objects,
        tilesets=args.tilesets,
        tournaments=args.tournaments,
        campaigns=args.campaigns,
        worlds=args.worlds,
    )
    app.open_at = args.open
    app.run()
    return 0


def web_model(args: argparse.Namespace) -> EditorModel:
    """The editor's model on the command line's folders, as EditorApp builds it (a tab's own)."""
    model = EditorModel(
        args.common,
        args.creatures,
        args.fighters,
        None if args.no_mirror else Path(args.mirror),
        args.maps,
        scenarios=args.scenarios,
        objects=args.objects,
        tilesets=args.tilesets,
        logs=paths.LOGS,
        tournaments=args.tournaments,
        campaigns=args.campaigns,
        worlds=args.worlds,
    )
    model.open_at = args.open
    return model


def run_web(args: argparse.Namespace) -> int:
    """`editor --web`: the editor presenter served to the browser, a model of its own for each tab."""
    from fights.present.editor.presenter import EditorProgram  # noqa: PLC0415  the web host only when asked for
    from fights.web import server as WEB  # noqa: PLC0415

    return WEB.serve(lambda: EditorProgram(web_model(args)), port=args.port, lan=args.lan, browser=not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
