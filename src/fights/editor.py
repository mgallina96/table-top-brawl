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
from fights.ui.editor.legend import LegendDetailScreen  # re-exported
from fights.ui.editor.mappick import MapPickScreen, PickMap  # re-exported
from fights.ui.editor.maps import (  # re-exported: editor.MapPainter, editor.LegendPanel, ...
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
    MapPainter,
    MapForm,
    SIGHT_CHOICES,
    SIGHT_OF,
    COVER_CHOICES,
    default_tile,
    resolved_tile,
    tile_options,
    LegendPanel,
    more_label,
    more_tooltip,
    HIDDEN_RULE,
    HIDDEN_COVER,
    terrain_words,
    _stop_and_create,
    NewMapScreen,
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
from fights.ui.editor.folders import Folders
from fights.ui.editor.inherit import Inherit
from fights.ui.editor.objects import ObjectForm, object_words  # re-exported
from fights.ui.editor import panes as EP
from fights.ui.editor.panes import CenterPane
from fights.ui.editor.records import (  # re-exported: editor.render_stats, ...
    NEW_ACTION,
    RATING_JOBS,
    TIER_SLACK,
    TOGGLE_DEFAULTS,
    RecordForm,
    Records,
    SidePane,
    _stats_damage,
    _stats_effects,
    _stats_peers,
    new_sheet_data,
    pct,
    render_rating,
    render_stats,
    start_rating_tracker,
)
from fights.ui.editor.tree import GROUP_KIND, KIND_OF_SCOPE, TreePane  # re-exported
from fights.ui.editor.tiles import (  # re-exported: editor.TilesetForm, ...
    TILE_KEYS,
    RuleRow,
    TilesetForm,
    live,
    preview_text,
    tile_prompt,
    _UNREAD,
    _tile_field_value,
    _tile_variants,
)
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
    "fighter": "records",
    "creature": "records",
    "object": "object_form",
    "map": "map_form",
    "scenario": "scenario_form",
    "tournament": "tournament_form",
    "campaign": "campaign_form",
    "world": "world_form",
    "tileset": "tileset_form",
    "tile": "tileset_form.tile_list",
}  # what New / Copy / Delete act on -> where the app reaches the area that makes, copies and deletes it
FORM_MODES = (
    "object",
    "tileset",
    "map",
    "scenario",
    "tournament",
    "campaign",
    "world",
)  # with a form area: app.<mode>_form
MODE_KIND = {
    "action": "action",
    "sheet": "fighter",
    "creature": "creature",
    "object": "object",
    "map": "map",
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "tileset": "tileset",
}  # the open form -> what New / Copy / Delete act on


# --------------------------------------------------------------------------- field specs


# --------------------------------------------------------------------------- dict paths


# --------------------------------------------------------------------------- widgets


# --------------------------------------------------------------------------- files


# --------------------------------------------------------------------------- maps

ERRORS_SHOWN = 3  # blocking errors a refused save lists


# --------------------------------------------------------------------------- scenarios


# --------------------------------------------------------------------------- app


class EditorApp(App):
    """The editor: the tree of records, the form for the open one, and its lint and figures."""

    PANELS = EP.EDITOR_PANELS  # the panel keys (ui/editor/panes.py)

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
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("ctrl+n", "new", "New", priority=True),
        Binding("alt+n", "new", "New", priority=True, show=False),  # ctrl+n never reaches a browser tab
        Binding("ctrl+e", "export", "Export", priority=True),
        Binding("ctrl+q", "quit_safely", "Quit", priority=True),
        Binding("escape", "leave_field", "Leave the field", priority=True, show=False),
        *panel_bindings(EP.EDITOR_PANELS),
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
        super().__init__()
        self._init_records(objects, tilesets, logs, tiles)
        self._init_maps_scenarios(maps, scenarios)
        self.tournaments_root = None if tournaments is None else root_of(tournaments)
        self.tournaments, self.skipped_tournaments = load_tournaments(self.tournaments_root)
        self.tournament: TournamentDoc | None = None  # the tournament the middle panel is editing (mode "tournament")
        self._tournament_timer = None
        self.campaigns_root = None if campaigns is None else root_of(campaigns)
        self.campaigns, self.skipped_campaigns = load_campaigns(self.campaigns_root)
        self.campaign: CampaignDoc | None = None  # the campaign the middle panel is editing (mode "campaign")
        self._campaign_timer = None
        self.worlds_root = None if worlds is None else root_of(worlds)
        self.worlds, self.skipped_worlds = load_worlds(self.worlds_root)
        self.world: WorldDoc | None = None  # the world the middle panel is editing (mode "world")
        self.open_at: str | None = None  # --open world:NAME[/ID]: shown once the editor is up
        self._world_timer = None
        self._init_owners(common, creatures, fighters, mirror)
        self.folders = Folders(self)  # the one-file kinds' folders, the marks and the moves (editor/folders.py)
        self.inherit = Inherit(self)  # the active setting: inherited records, overrides, hides (editor/inherit.py)

    def _init_records(self, objects: Path | None, tilesets: Path | None, logs: Path | None, tiles: str | None) -> None:
        """__init__(): the objects, tilesets, the tree's bookkeeping and the tileset drawn with."""
        self.objects_root = root_of(objects if objects is not None else R.COMMON_OBJECTS_PATH)
        self.tilesets_root = root_of(tilesets if tilesets is not None else TILESETS_PATH)
        self.logs_root = None if logs is None else Path(logs)  # saved fights, read only (a deleted map's users)
        self.trash: list = []  # deleted records, still on disk until ctrl+s (Owner, ObjectDoc, MapDoc, ...)
        self.matchup_keys: dict = {}  # matchup key -> Owner (matchup_options())
        self.groups: dict = {}  # the tree's group nodes by kind
        self.creature_files: dict = {}  # a creatures file's path -> its tree node
        self.new_file = None  # the creatures (or objects) file node last highlighted: where New puts the record
        self.extra_creature_sources: list = []  # creatures files no template the editor holds is in (New uses them)
        self.objects, self.object_sources, self.skipped_objects = load_objects(self.objects_root)
        self.object: ObjectDoc | None = None  # the object the middle panel is editing (mode "object")
        self.tilesets, self.skipped_tilesets = load_tilesets(self.tilesets_root)
        self.tileset_doc: TilesetDoc | None = None  # the tileset the middle panel is editing (mode "tileset")
        self.tile_sel: str | None = None  # the tile its form shows
        self.theme_tiles = "dark"  # what --tiles defaults to: dark or light by the theme (pick_tiles())
        self._ts_timer = None
        self.live_timer = None  # the drawing tileset's pending refresh (TilesetForm.tileset_live())
        self.tiles = tiles  # --tiles NAME|PATH; None: dark or light by the theme (pick_tiles())
        self.tileset = MV.load_tileset(tiles or "dark")
        start_rating_tracker()

    def _init_maps_scenarios(self, maps: Path | None, scenarios: Path | None) -> None:
        """__init__(): the maps and the scenarios."""
        self.maps_root = None if maps is None else root_of(maps)
        self.ready = False  # True once the start-up tree cursor has landed (for tests; the app never reads it)
        self.maps, self.skipped_maps = load_maps(self.maps_root)
        self.map: MapDoc | None = None  # the map the middle panel is editing (mode "map")
        self.new_kind: str | None = None  # "map" while a map or the Maps group is highlighted: New makes a map
        self.maps_node = None
        self._map_timer = None
        self.size_pending = False  # a crop confirmation is open
        self.scenarios_root = None if scenarios is None else root_of(scenarios)
        self.scenarios, self.skipped_scenarios = load_scenarios(self.scenarios_root)
        self.scenario: ScenarioDoc | None = None  # the scenario the middle panel is editing (mode "scenario")
        self.entry: tuple | None = None  # the selected entry: (list, index) or ("wave_fighters", wave, index)
        self.who_shown = None  # what the objective's who list shows (show_entry_fields())
        self.scenarios_node = None
        self._scenario_timer = None

    def _init_owners(self, common: Path, creatures: Path, fighters: Path | None, mirror: Path | None) -> None:
        """__init__(): the common files, creatures and fighters, the mirrors, and the action form's state."""
        self.common_root, self.creatures_root = root_of(common), root_of(creatures)
        self.fighters_root = None if fighters is None else root_of(fighters)
        if not SET.mirrors():  # only the base setting's common files are the skill's (settings.mirrors())
            mirror = None
        self.mirror = mirror if mirror and Path(mirror).is_dir() else None
        objects_mirror = Path(mirror).parent / "common_objects" if mirror else None  # the actions mirror's sibling
        self.objects_mirror = objects_mirror if objects_mirror is not None and objects_mirror.is_dir() else None
        self.owners = load_owners(self.common_root, self.creatures_root, fighters)
        self.owner: Owner | None = None  # whose action or character the middle panel is editing
        self.new_owner: Owner | None = None  # where New puts an action: the file/creature/fighter last highlighted
        self.new_category: str | None = None  # ... and its category, when a category node was highlighted
        self.action: dict | None = None
        self.rows: dict[str, FieldRow] = {}  # the action form
        self.step_lists: dict = {}  # its five step lists, by name
        self.char_rows: dict[str, dict[str, FieldRow]] = {"sheet": {}, "creature": {}, "object": {}}
        self.mode = "action"  # what the middle panel edits: action | sheet | creature
        self.char: dict | None = None  # the sheet or creature template being edited
        self.rating_cache: dict = {}
        self.last_rating: dict | None = None
        self.stash: dict[str, object] = {}  # sections switched off, kept to switch back on
        self.gen = 0  # stats generation: results of an older edit are dropped
        self.peer_cache: dict = {}
        self.last_stats: dict | None = None
        self.records = Records(self)  # the action, fighter and creature forms' logic (editor/records.py)

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        """The tree and its buttons, the forms and JSON tabs, the help line, the problems and the figures."""
        yield Header()
        with Horizontal(id="main"):
            yield TreePane(id="left")
            yield CenterPane(id="center")
            yield SidePane(id="right")
        yield Footer()

    def pick_tiles(self, *changed: object) -> None:
        """The painter's tileset: --tiles, else `light` on a light theme and `dark` otherwise.

        The painter's tileset: --tiles, else `light` on a light theme and `dark` otherwise (again on a theme
        change: the painter, the legend rows and the summary follow).
        """
        if not self.tiles:
            self.theme_tiles = "dark" if self.current_theme.dark else "light"
        self.refresh_drawing_tileset(redraw=bool(changed))

    def drawing_doc(self) -> TilesetDoc | None:
        """The editor's record of the tileset it draws with, if it holds it.

        The editor's record of the tileset it draws with (--tiles, else dark or light by the theme), if it holds
        it: by its `name` (or file stem) for a name (`dark`), by path for a file.
        """
        name = self.tiles or self.theme_tiles
        p = Path(name)
        if p.suffix == ".json" or p.exists():
            key = p.resolve()
            return next((d for d in self.tilesets if d.source.path.resolve() == key), None)
        return next((d for d in self.tilesets if name in (d.name, d.source.path.stem)), None)

    def refresh_drawing_tileset(self, *, redraw: bool = True) -> None:
        """Set self.tileset: the editor's record of the drawing tileset when valid, else the file.

        self.tileset: the editor's in-memory record of the drawing tileset when it holds a valid one (unsaved
        edits show at once), else the file. On a change the open map or scenario redraws.
        """
        doc = self.drawing_doc()
        ts = live(doc.data) if doc is not None else None
        if ts is None:
            ts = MV.load_tileset(self.tiles or self.theme_tiles)
        strip = lambda t: {k: v for k, v in t.items() if k != "_memo"}  # noqa: E731
        if strip(ts) == strip(self.tileset):
            return
        self.tileset = ts
        if not redraw:
            return
        if self.mode == "map" and self.map is not None:
            self.map_form.show_legend_entry()
            self.map_form.painter().show(self.map.data)
            self.map_form.map_changed(now=True)
        if self.mode == "scenario" and self.scenario is not None:
            self.scenario_form.placer().side_colors.clear()
            self.scenario_form.refresh_placer()

    def on_mount(self) -> None:
        """Fill the tree with every record, follow the theme, and open the first action with its cursor."""
        self.pick_tiles()
        if not self.tiles:
            self.theme_changed_signal.subscribe(self, self.pick_tiles)
        EP.title_panels(self)
        self.title = editor_title()  # with the active setting's name
        tree = self.main.query_one(Tree)
        tree.show_root = False
        self.groups = {
            "common": tree.root.add("Common actions", data={"group": "common"}, expand=True),
            "creature": tree.root.add("Creatures", data={"group": "creature"}, expand=False),
            "sheet": tree.root.add("Fighters", data={"group": "sheet"}, expand=False),
            "object": tree.root.add("Objects", data={"group": "object"}, expand=False),
        }
        self.tree_pane.fill_objects()
        self.maps_node = tree.root.add("Maps", data={"maps": True}, expand=False)
        self.scenarios_node = tree.root.add("Scenarios", data={"scenarios": True}, expand=False)
        self.groups["tournament"] = tree.root.add("Tournaments", data={"group": "tournament"}, expand=False)
        self.groups["campaign"] = tree.root.add("Campaigns", data={"group": "campaign"}, expand=False)
        self.groups["world"] = tree.root.add("Worlds", data={"group": "world"}, expand=False)
        self.groups["tileset"] = tree.root.add("Tilesets", data={"group": "tileset"}, expand=False)
        self.folders.fill_all()  # each one-file kind's folders, then its records (the fighters' with their actions)
        for what, skipped, why in (
            ("objects", self.skipped_objects, "has no 'objects' list"),
            ("maps", self.skipped_maps, "is not a JSON object"),
            ("scenarios", self.skipped_scenarios, "is not a JSON object"),
            ("tournaments", self.skipped_tournaments, "is not a JSON object"),
            ("campaigns", self.skipped_campaigns, "is not a JSON object"),
            ("worlds", self.skipped_worlds, "is not a JSON object"),
            ("tiles", self.skipped_tilesets, "is not a JSON object"),
        ):
            for rel in skipped:
                self.notify(f"{what}/{rel} {why}: skipped", severity="warning", timeout=8)
        for problem in SET.problems()[0]:  # the setting lint's errors (settings.problems())
            self.notify(problem, severity="error", timeout=8)
        self.scenario_form.placer().moved = self.scenario_form.show_scenario_status
        painter = self.main.query_one("#painter", MapPainter)
        painter.stroke, painter.picked, painter.moved = (
            self.map_form.map_stroke,
            self.map_form.map_picked,
            self.map_form.show_map_status,
        )
        for o in self.owners:
            if o.scope != "sheet":  # the fighters are in (fill_all())
                self.tree_pane.add_owner_node(o)
        self.main.query_one("#help", Static).can_focus = False
        target = self.open_target(self.open_at) if self.open_at else None
        first = next((o for o in self.owners if o.actions), None)
        if first and target is None:
            a = sorted_actions(first.actions)[0]
            self.select(first, a)
            first.nodes[id(a)].parent.expand()
            self.tree_pane.cursor_to(first, a)
        # after the cursor's move(), queued before it
        tree.call_after_refresh(setattr, self, "ready", True)  # noqa: FBT003  setattr is positional-only
        tree.focus()
        if target is not None:
            tree.call_after_refresh(self.show_target, *target)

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

    # ------------------------------------------------------------------ selection
    def select(self, o: Owner, a: dict) -> None:
        """Open action `a` of `o` in the form, with its matchup and figures."""
        self.owner, self.new_owner, self.action = o, o, a
        self.new_category = a.get("category") if a.get("category") in R.CATEGORIES else None
        self.mode, self.char, self.map, self.new_kind = "action", None, None, "action"
        self.main.query_one("#forms", ContentSwitcher).current = "form"
        self.records.show_matchup(on=True)
        self.stash = {}
        for path, row in self.rows.items():
            row.write(get_path(a, path))
        for lst in self.step_lists.values():
            lst.load(a)
        if o.migrated and not o.told:
            o.told = True
            self.notify("old action format: converted here, save to rewrite the file", severity="warning")
        self.records.refresh_visibility()
        self.show_json()
        self.sub_title = f"{o.scope}: {o.label}"
        self.changed(recompute=True)

    def select_char(self, o: Owner) -> None:
        """Edit a fighter sheet or a creature template in the middle panel (its actions stay in the tree)."""
        self.owner, self.new_owner, self.action = o, o, None
        self.new_category = None
        self.mode, self.char, self.map, self.new_kind = o.scope, o.record(), None, KIND_OF_SCOPE[o.scope]
        self.main.query_one("#forms", ContentSwitcher).current = f"form-{o.scope}"
        self.records.show_matchup(on=False)
        for path, row in self.char_rows[o.scope].items():
            row.write(get_path(self.char, path))
        self.show_json()
        self.sub_title = f"{o.scope}: {o.label}"
        self.changed(recompute=True)

    def json_view(self) -> dict:
        """What the JSON tab shows: the action, or the character without its actions.

        What the JSON tab shows: the action, or the character without its actions (edited in the tree) and
        without a `current_status` left over from before fight states (kept as is on apply and save).
        """
        if self.mode == "action":
            return self.action
        if self.mode in ("map", "scenario", "tournament", "campaign", "world"):
            return getattr(self, self.mode).data
        if self.mode == "object":
            return self.object.obj
        if self.mode == "tileset":
            return self.tileset_doc.data
        return {k: v for k, v in self.char.items() if k not in ("actions", "current_status", "_path", "_id")}

    def show_json(self) -> None:
        """The JSON tab shows the open record."""
        self.main.query_one("#json", TextArea).load_text(json.dumps(self.json_view(), indent=2, ensure_ascii=False))

    # ------------------------------------------------------------------ editing
    def row_of(self, w: Widget) -> FieldRow | None:
        """The form row holding widget `w`, or None."""
        for x in [w, *w.ancestors]:
            if isinstance(x, FieldRow):
                return x
        return None

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A typed value in a record form's field (the map, scenario and tileset forms handle their own)."""
        if ev.value != ev.input.value:  # queued before the field was rewritten (another map, another record)
            return
        if row := self.row_of(ev.input):
            self.field_changed(row)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A picked value in a record form's field."""
        if row := self.row_of(ev.select):
            self.field_changed(row)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A tick in a record form's field."""
        if row := self.row_of(ev.checkbox):
            self.field_changed(row)

    def field_changed(self, row: FieldRow) -> None:
        """A form field changed: to the area of the record it edits (an object, a character or an action)."""
        if row.form == "object":
            return self.object_form.object_field_changed(row)
        if row.form == "step":
            return self.records.step_field_changed(row)
        if row.form != "action":
            return self.records.char_field_changed(row)
        return self.records.action_field_changed(row)

    def mark_dirty(self, owner: Owner | None = None) -> None:
        """Mark the owner's file (default the open one) unsaved."""
        o = owner or self.owner
        if o:
            o.source.dirty = True
        self.show_dirty()

    def show_dirty(self) -> None:
        """The tree's unsaved marks and the title's count of unsaved files."""
        for x in [*self.owners, *self.objects, *self.file_docs()]:
            node = x.nodes.get("owner") if isinstance(x, Owner) else x.node
            if node is not None:
                node.set_label(self.folders.label(x))  # marked, unsaved (written or moved)
        self.folders.relabel()  # the folders' counts
        n = len(self.unsaved())
        title = editor_title()
        self.title = f"{title} ({n} unsaved file{'s' if n != 1 else ''})" if n else title

    def file_docs(self) -> list:
        """Every live record that is a whole file of its own: maps, scenarios, tournaments, campaigns, tilesets."""
        return [*self.maps, *self.scenarios, *self.tournaments, *self.campaigns, *self.worlds, *self.tilesets]

    def entry_sources(self) -> list:
        """Every file of records kept in a list (common actions, creatures, objects), once each.

        Every file of records kept in a list (common actions, creatures, objects), deleted entries' files too
        (deleting the last creature of a file still rewrites it), once each.
        """
        srcs = [o.source for o in self.owners if o.scope != "sheet"] + [d.source for d in self.objects]
        srcs += self.object_sources
        srcs += [r.source for r in self.trash if not whole_file(r)]
        return list({id(s): s for s in srcs}.values())

    def pending_deletes(self) -> list:
        """The deleted records whose own file ctrl+s removes (never written ones aside)."""
        return [r for r in self.trash if whole_file(r) and not r.new]

    def unsaved(self) -> set:
        """The relative paths of every file ctrl+s would write or remove."""
        out = {s.rel for s in self.entry_sources() if s.dirty}
        out |= {o.source.rel for o in self.owners if o.scope == "sheet" and o.source.dirty}
        out |= {d.source.rel for d in self.file_docs() if d.source.dirty}
        out |= self.folders.unsaved()  # moved files, folders made or removed
        return out | {r.source.rel for r in self.pending_deletes()}

    def show_help(self, row: FieldRow) -> None:
        """A field's help under the form; a sheet's pack adds its load against the capacity."""
        f, extra = row.f, ""
        if f.kind == "pack" and isinstance(self.char, dict):
            with contextlib.suppress(KeyError, TypeError, ValueError, AttributeError):
                pack = (self.char.get("starting_status") or {}).get("pack") or []
                extra = f"  Now: load {sum(R.weight(o) for o in pack)} of {R.capacity(self.char)}."
        self.main.query_one("#help", Static).update(Text.assemble((f"{f.path}", "bold"), "  ", f.help + extra))

    def on_descendant_focus(self, ev: events.DescendantFocus) -> None:
        """A field took the focus: its help shows under the form."""
        if row := self.row_of(ev.control):
            self.show_help(row)
        elif isinstance(ev.control, MapPainter):
            self.main.query_one("#help", Static).update(Text.assemble(("map", "bold"), "  ", PAINTER_HELP))
        elif isinstance(ev.control, ScenarioPlacer):
            self.main.query_one("#help", Static).update(Text.assemble(("scenario", "bold"), "  ", SCENARIO_HELP))
        elif isinstance(ev.control, WorldPlacer):
            self.main.query_one("#help", Static).update(Text.assemble(("world map", "bold"), "  ", WORLD_HELP))
        elif self.mode in ("map", "scenario") and ev.control.tooltip and ev.control.screen is self.main:
            self.main.query_one("#help", Static).update(str(ev.control.tooltip))

    # ------------------------------------------------------------------ problems and stats
    def common_actions(self) -> list:
        """Every common action the editor holds (unsaved edits too)."""
        return [a for o in self.owners if o.scope == "common" for a in o.actions]

    def changed(self, *, recompute: bool) -> None:
        """After an edit: lint the open record and, with `recompute`, its figures again."""
        return self.to_open_area("changed", recompute=recompute)

    def to_open_area(self, verb: str, **kw: object) -> None:
        """The open record's area does `verb`: the object, tileset, map or scenario form's, else the record area's.

        changed(): `<kind>_changed()` of the object, tileset, map or scenario form, else the record area's
        `char_changed(**kw)` or `action_changed(**kw)`; apply_json: `apply_<kind>_json()`, else the record area's
        `apply_char_json()` or `apply_action_json()`.
        """
        if (kind := self.mode) in FORM_MODES:
            area = getattr(self, f"{kind}_form")
            name = f"{kind}_changed" if verb == "changed" else f"apply_{kind}_json"
            return getattr(area, name)()
        who = "action" if self.mode == "action" else "char"
        name = f"{who}_changed" if verb == "changed" else f"apply_{who}_json"
        return getattr(self.records, name)(**kw)

    # ------------------------------------------------------------------ characters
    def stats_box(self) -> Static | None:
        """The right panel, or None while the app shuts down.

        The right panel, or None while the app shuts down (a worker's result can arrive after the screen
        is gone).
        """
        if not self.screen_stack:
            return None
        try:
            return self.main.query_one("#stats", Static)
        except NoMatches:
            return None

    @property
    def main(self) -> Screen:
        """The editor's own screen (queries must not land on a confirm dialog that's open)."""
        return self.screen_stack[0]

    @property
    def object_form(self) -> ObjectForm:
        """The object area: the common object's form (editor/objects.py)."""
        return self.main.query_one(ObjectForm)

    @property
    def tileset_form(self) -> TilesetForm:
        """The tileset area: its tiles, rules, colours and preview (editor/tiles.py)."""
        return self.main.query_one(TilesetForm)

    @property
    def scenario_form(self) -> ScenarioForm:
        """The scenario area: the form, the placer, the entry list and the entry fields (editor/scenarios.py)."""
        return self.main.query_one(ScenarioForm)

    @property
    def tournament_form(self) -> TournamentForm:
        """The tournament area: its fields, participants and rounds (editor/tournaments.py)."""
        return self.main.query_one(TournamentForm)

    @property
    def campaign_form(self) -> CampaignForm:
        """The campaign area: its fields, roster, steps and endings (editor/campaigns.py)."""
        return self.main.query_one(CampaignForm)

    @property
    def world_form(self) -> WorldForm:
        """The world area: its fields, roster, maps with their entries, places (editor/worlds.py)."""
        return self.main.query_one(WorldForm)

    @property
    def map_form(self) -> MapForm:
        """The map area: the form, the painter, the palette and the legend (editor/maps.py)."""
        return self.main.query_one(MapForm)

    @property
    def tree_pane(self) -> TreePane:
        """The tree and the New, Copy and Delete buttons (editor/tree.py)."""
        return self.main.query_one(TreePane)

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
        try:
            box = self.main.query_one("#problems", Static)
        except NoMatches:
            return
        errors, warnings = lint(doc)
        _put_problems(box, errors, warnings)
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
        """A new `kind` document in its folder's node, unsaved, and open it with `select` (add_map, add_scenario)."""
        node = self.folders.node_for_path(kind, path)
        src = Source(
            kind, path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = make(src, new=True)
        docs.append(doc)
        doc.node = node.add_leaf(doc.label, data={kind: doc})
        node.expand()
        self.show_dirty()
        select(doc)
        tree = self.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def json_object(self, what: str) -> dict | None:
        """The #json pane's text as a JSON object, or None once it is said why it isn't one (the apply_*_json)."""
        try:
            new = json.loads(self.main.query_one("#json", TextArea).text)
        except json.JSONDecodeError as e:
            self.notify(f"invalid JSON: {e}", severity="error")
            return None
        if not isinstance(new, dict):
            self.notify(f"{what} is a JSON object", severity="error")
            return None
        return new

    # ------------------------------------------------------------------ scenarios
    # ------------------------------------------------------------------ characters: new, copy, delete
    def sheet_owners(self) -> list[Owner]:
        """Every fighter sheet the editor holds."""
        return [o for o in self.owners if o.scope == "sheet"]

    def creature_owners(self) -> list[Owner]:
        """Every creature template the editor holds, by owner."""
        return [o for o in self.owners if o.scope == "creature"]

    def used_by(self, names: list[str], what: str) -> str:
        """The confirmation's words for the scenarios `names` that name `what` ("" for none)."""
        return (
            f" {', '.join(names)} {'names' if len(names) == 1 else 'name'} {what}: "
            f"{'its' if len(names) == 1 else 'their'} lint will show the error."
            if names
            else ""
        )

    def clear_panel(self) -> None:
        """The open record was deleted: nothing in the middle panel edits it any more."""
        self.owner = self.char = self.action = None
        self.map = None
        self.gen += 1  # a rating or stats worker still running for it drops its result
        if self.new_owner is not None and self.new_owner not in self.owners:
            self.new_owner = None
        self.mode = "action"
        self.main.query_one("#forms", ContentSwitcher).current = "form"
        self.main.query_one("#problems", Static).update("")
        self.main.query_one("#stats", Static).update("")
        self.sub_title = ""

    # ------------------------------------------------------------------ tilesets
    # ------------------------------------------------------------------ deleting maps and scenarios
    def drop_doc(self, doc: MapDoc | ScenarioDoc | TilesetDoc, docs: list) -> None:
        """Delete a map, scenario or tileset: out of the tree and every list; its file goes on ctrl+s."""
        if doc not in docs:
            return
        docs.remove(doc)
        doc.deleted = True
        self.trash.append(doc)
        if doc.node is not None:
            doc.node.remove()
            doc.node = None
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

    # ------------------------------------------------------------------ objects
    def object_templates(self) -> list:
        """The common objects as the editor holds them (unsaved edits too).

        The common objects as the editor holds them (unsaved edits too): the holding field, the scenario lint,
        the placer's object picker and the objectives' `take` choices use these.
        """
        return [d.obj for d in self.objects]

    # ------------------------------------------------------------------ actions
    def target_kind(self) -> str:
        """What New, Copy and Delete act on.

        What New, Copy and Delete act on: the kind of the node last highlighted in the tree (a group node too),
        else of the open form (design decision 3): action, fighter, creature, object, map, scenario, tileset or
        tile (a tile, while the tileset form's tile list has the focus).
        """
        if self.mode == "tileset" and self.tileset_form.tile_list.tile_focus():
            return "tile"
        return self.new_kind or MODE_KIND.get(self.mode, "action")

    def dispatch(self, verb: str) -> bool:
        """New / Copy / Delete on what target_kind() names; False for actions (the caller's own branch)."""
        kind = self.target_kind()
        if kind == "action":
            return False
        fn = getattr(attrgetter(AREA_OF_KIND[kind])(self), f"{verb}_{kind}", None)
        if fn is None:
            self.notify(f"{verb.capitalize()} doesn't work on a {kind}", severity="warning")
        else:
            fn()
        return True

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: focus the panel `pid` (editor/panes.py), or say there is none for this record."""
        EP.focus_editor_panel(self, pid)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Esc leaves a text field of the main screen; anywhere else it is the widget's or the dialog's own."""
        if action == "leave_field":
            return EP.in_text_field(self)
        return super().check_action(action, parameters)

    def action_leave_field(self) -> None:
        """Esc in a text field: the focus goes to the panel that holds it, else the tree."""
        EP.leave_field(self)

    def action_new(self) -> None:
        """New (ctrl+n): a record of the highlighted kind."""
        if not self.dispatch("new"):
            self.records.new_action()

    def action_copy(self) -> None:
        """Copy: the highlighted kind of record, else the open action as `<id>_copy`."""
        if self.dispatch("copy"):
            return
        if self.action is None:
            return
        a = copy.deepcopy(self.action)
        a["id"] = self.records.unique_id(self.owner, f"{a.get('id', 'action')}_copy")
        self.records.insert(self.owner, a)

    def action_export(self) -> None:
        """Export (ctrl+e): a readable copy of the open fighter, map, scenario, tournament or tileset."""
        self.tree_pane.export()

    def action_delete(self) -> None:
        """Delete: the highlighted folder (its records move up), else the highlighted kind of record or the action."""
        if self.folders.delete_folder():
            return
        if not self.dispatch("delete"):
            self.records.delete_action()

    def confirm_delete(self, question: str, go: Callable[[], None]) -> None:
        """Every delete asks first, and says it happens on save (an inherited record: whether to hide it)."""
        if (name := self.inherit.open_inherited()) is not None:
            self.push_screen(
                ConfirmScreen(f"Hide {name} in this setting? (Nothing changes until ctrl+s.)", "Hide"),
                lambda yes: go() if yes else None,
            )
            return
        self.push_screen(
            ConfirmScreen(f"{question} (Nothing is deleted until ctrl+s.)", "Delete"), lambda yes: go() if yes else None
        )

    def apply_json(self) -> None:
        """Apply the JSON tab to the open record."""
        return self.to_open_area("apply_json")

    def blocking_errors(self) -> list[str]:
        """Every error that blocks ctrl+s, by record."""
        out = self._owner_errors()
        for docs, lint in (
            (self.objects, self.object_form.object_problems),
            (self.tilesets, self.tileset_form.tileset_problems),
            (self.maps, self.map_form.map_problems),
            (self.scenarios, self.scenario_form.scenario_problems),
            (self.tournaments, self.tournament_form.tournament_problems),
            (self.campaigns, self.campaign_form.campaign_problems),
            (self.worlds, self.world_form.world_problems),
        ):
            for d in docs:
                if d.source.dirty:
                    out += [f"{d.label}: {e}" for e in lint(d)[0]]
        return out

    def _owner_errors(self) -> list[str]:
        """blocking_errors() of the unsaved sheets, creature files and common files, and their actions."""
        out = []
        for o in self.owners:
            if not o.source.dirty:
                continue
            if o.scope != "common":
                errors, _ = self.records.char_problems(o)
                out += [f"{o.label}: {e}" for e in errors if not e.startswith("actions with errors")]
            for a in o.actions:
                errors, _ = self.records.problems(o, a)
                out += [f"{o.label}.{a.get('id')}: {e}" for e in errors]
        return out

    def action_save(self) -> None:
        """ctrl+s: write every changed file (removes the deleted ones), unless an error blocks it."""
        if errs := self.blocking_errors():
            more = f" (+{len(errs) - ERRORS_SHOWN} more)" if len(errs) > ERRORS_SHOWN else ""
            return self.notify(
                "Not saved, fix first:\n" + "\n".join(errs[:ERRORS_SHOWN]) + more, severity="error", timeout=8
            )
        self.inherit.before_save()  # inherited records' changes go to the active setting's own folder, or hide
        saved = []
        for r in self.pending_deletes():
            self.remove_file(r)
            saved.append(f"{r.source.rel} (deleted)")
        sources = [*self.entry_sources(), *(o.source for o in self.owners if o.scope == "sheet")]
        self.trash.clear()
        self.folders.before_save(saved)  # new folders, links to moved files rewritten, moved files copied
        for src in sources:
            if not src.dirty:
                continue
            self.save_source(src)
            src.dirty = False
            saved.append(src.rel)
        for o in self.owners:
            o.new = False
        self._save_docs(saved)
        self.folders.after_save(saved)  # the moved files' old copies and the emptied folders go
        self.inherit.after_save()  # dropped overrides bring the inherited record back; hides take effect
        if not saved:
            return self.notify("Nothing to save")
        R.reload_library()  # the engine rereads the folders
        for d in self.objects:
            d.new, d.orig_name = False, str(d.obj.get("name", ""))
        self.peer_cache.clear()
        self.show_dirty()
        self.notify("Saved " + ", ".join(saved))
        return None

    def _save_docs(self, saved: list) -> None:
        """action_save(): the unsaved maps, scenarios and tilesets, written; their files added to `saved`."""
        for d in self.maps:
            if d.source.dirty:
                self.save_source(d.source)
                d.source.dirty, d.new = False, False
                saved.append(d.source.rel)
        for d in [*self.scenarios, *self.tournaments, *self.campaigns, *self.worlds, *self.tilesets]:
            if d.source.dirty:
                self.save_source(d.source)
                d.source.dirty, d.new, d.saved = False, False, copy.deepcopy(d.data)
                saved.append(d.source.rel)

    def save_source(self, src: Source) -> None:
        """Write `src` to its file (and to the mirror for a common actions or objects file)."""
        data = src.data
        if src.kind == "sheet":
            data = self.sheet_to_save(src)
        text = src.text(data)
        write_atomic(src.path, text)
        if src.kind == "common" and self.mirror:
            write_atomic(Path(self.mirror) / src.rel, text)
        if src.kind == "objects" and self.objects_mirror:
            write_atomic(Path(self.objects_mirror) / src.rel, text)
        if src.kind == "map":  # the next load_map() reads the new file; nothing that refers to the map is touched
            self.map_form.forget_map_file(src.path)
        if src.kind == "tileset":  # the engine and the map drawing load the saved file from now on
            T.forget(src.path)

    def sheet_to_save(self, src: Source) -> dict:
        """Everything the editor holds, as it holds it.

        Everything the editor holds, as it holds it: a sheet is only a definition (a fight's state lives in its
        own fight.state). A `current_status` left over from before fight states is written back as loaded.
        """
        o = next(x for x in self.owners if x.source is src)
        data = {k: v for k, v in src.data.items() if k not in ("_path", "_id")}
        o.orig_name = data.get("name", o.orig_name)
        return data

    def remove_file(self, r: Owner | MapDoc | ScenarioDoc | TilesetDoc) -> None:
        """ctrl+s on a deleted sheet, map, scenario or tileset: its file goes, and so do the caches that know it."""
        src = r.source
        if self.inherit.remove_inherited(src):  # an inherited record is hidden in the setting, its file kept
            return
        src.path.unlink(missing_ok=True)
        if src.moved_from is not None:  # moved, then deleted: the file is still where it was
            src.moved_from.unlink(missing_ok=True)
        if isinstance(r, MapDoc):
            self.map_form.forget_map_file(src.path)
        if isinstance(r, TilesetDoc):
            T.forget(src.path)

    def action_quit_safely(self) -> None:
        """ctrl+q: quit, asking first when changes aren't saved."""
        dirty = sorted(self.unsaved())
        if not dirty:
            return self.exit()
        self.push_screen(
            ConfirmScreen(f"Unsaved changes in {', '.join(dirty)}. Quit anyway?", "Discard and quit"),
            lambda yes: self.exit() if yes else None,
        )
        return None


# --------------------------------------------------------------------------- stats rendering


def root_of(folder: str | Path) -> Path:
    """A folder the editor edits: a setting's layers as they are, anything else as a path."""
    return folder if isinstance(folder, SET.Layers) else Path(folder)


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


if __name__ == "__main__":
    sys.exit(main())
