#!/usr/bin/env python3
"""Brawl editor (Textual): actions, creatures, fighters, objects, maps, scenarios and tilesets.

It holds the actions of the common pool, the creature templates and the fighter sheets, the
creatures and fighters themselves, the common objects, the maps, the scenarios and the tilesets: each made, edited,
copied and deleted here.

    uv run editor [--common DIR] [--creatures DIR] [--objects DIR] [--fighters DIR] [--maps DIR]
                            [--scenarios DIR] [--tilesets DIR] [--mirror DIR | --no-mirror] [--tiles NAME|PATH]

Left: every action, by file (data/common/actions/, data/common/creatures/, data/fighters/), grouped by category, the
common objects (data/common/objects/), the maps (data/maps/, subfolders included), the scenarios (data/scenarios/) and
the tilesets (data/tiles/). A map opens a painter (glyph palette, legend with its effects and lights, name, tags and
size); a scenario opens a placer (its map with the presets, slots, objects, zones and the selected wave, keys to add,
move and remove them) and its entry list (objectives and waves included); a tileset opens its tiles, rules and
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
from fights.engine import paths
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.ui import mapview as MV
from fights.engine import tilesets as T
from fights.ui.editor_legend import LegendDetailScreen  # re-exported
from fights.ui.editor_maps import (  # re-exported: editor.MapPainter, editor.LegendRow, ...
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
    LegendRow,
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
from fights.ui.editor_scenarios import (  # re-exported: editor.ScenarioPlacer, editor.wave_lines, ...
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
from fights.ui.editor_tree import GROUP_KIND, KIND_OF_SCOPE, TreePane  # re-exported
from fights.ui.editor_tiles import (  # re-exported: editor.TilesetForm, ...
    TILE_KEYS,
    RuleRow,
    TilesetForm,
    live,
    preview_text,
    tile_prompt,
)
from fights.ui.editor_fields import (  # re-exported: editor.FIELDS, editor.FieldRow, ...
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
from fights.ui.editor_docs import (  # re-exported: editor.Source, editor.MapDoc, ...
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
from fights.ui.editor_dialogs import (  # re-exported: editor.Tick, editor.NewFighterScreen, ...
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
FIGHTERS_PATH = paths.FIGHTERS
TILESETS_PATH = paths.TILES
RATING_JOBS = max(
    1, (os.cpu_count() or 2) - 1
)  # processes the strength rating plays its duels in (one core left for the screen)
NEW_ACTION = {
    "id": "new_action",
    "name": "new action",
    "category": "strike",
    "target": "opponent",
    "range": ["striking"],
    "cost": 2,
    "attack": "STR",
    "defense": "AGI",
    "damage": "1d6",
    "damage_stat": "STR",
}
TOGGLE_DEFAULTS = {  # what switching a section on writes
    "submission": True,
    "interrupt": {},
    "compel": {"category": "strike", "target": "actor", "turns": 1, "resist": {"stat": "NRV", "dc": 8}},
}
AREA_OF_KIND = {
    "scenario": "scenario_form",
    "map": "map_form",
}  # what New / Copy / Delete act on -> where the app reaches the area that makes, copies and deletes it
MODE_KIND = {
    "action": "action",
    "sheet": "fighter",
    "creature": "creature",
    "object": "object",
    "map": "map",
    "scenario": "scenario",
    "tileset": "tileset",
}  # the open form -> what New / Copy / Delete act on


# --------------------------------------------------------------------------- field specs







# --------------------------------------------------------------------------- dict paths






# --------------------------------------------------------------------------- widgets






# --------------------------------------------------------------------------- files




















def new_sheet_data(name: str, tier: str, style: str) -> dict:
    """A fresh fighter sheet: every stat at the tier's average, no own actions, no reasons yet.

    A fresh fighter sheet: every stat at the tier's average (the budget spread evenly, the remainder on the first
    stats), initiative, HP and stamina as the character builder derives them, no own actions, no reasons yet.
    Built by the skill's builder when it is there, else the same way here.
    """
    budget = B.TIERS.get(tier, B.TIERS["fit"])
    stats = {s: budget // len(R.STATS) for s in R.STATS}
    for s in R.STATS[: budget - sum(stats.values())]:
        stats[s] += 1
    bc = B.builder()
    if bc is not None:
        char, _, _ = bc.build({"name": name, "tier": tier, "style": style, "stats": stats})
        if char is not None:
            return char
    d = B.derived(stats)
    status = {
        "hp": d["hp"],
        "max_hp": d["hp"],
        "stamina": d["stamina"],
        "max_stamina": d["stamina"],
        "conditions": {},
        "holding": None,
        "range": {},
        "pinned_by": None,
        "submission_progress": 0,
        "low_hp_checked": False,
    }
    return {
        "schema_version": 1,
        "name": name,
        "tier": tier,
        "style": style,
        "willing_to_yield": True,
        "stats": stats,
        "reasons": {},
        "initiative": d["initiative"],
        "initiative_reason": "",
        "notes": "",
        "actions": [],
        "starting_status": status,
    }


def object_words(o: dict) -> str:
    """An object in a fight, in a line: how it hits swung and thrown, what it needs, what else it does."""
    tags = [t for t in (o.get("tags") or []) if isinstance(t, str)]
    swung = o.get("damage") or "its weight's dice"
    out = [", ".join(tags) or "no tags"]
    if "ranged" in tags:
        out.append(f"shot {swung}")
    else:
        if "swingable" in tags:
            out.append(f"swung {swung}")
        if "throwable" in tags:
            out.append("thrown one die step lower")
    if o.get("damage_stat"):
        out.append(f"+ {o['damage_stat']}")
    if isinstance(o.get("requires"), dict) and o["requires"]:
        out.append("needs " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    if o.get("bleeds") or "sharp" in tags:
        out.append("makes them bleed")
    if "breakable" in tags:
        out.append("breaks on a hit")
    if isinstance(o.get("range_mod"), dict) and o["range_mod"]:
        out.append(
            "to-hit "
            + ", ".join(f"{k} {v:+d}" if isinstance(v, int) else f"{k} {v}" for k, v in o["range_mod"].items())
        )
    return "; ".join(out)








# --------------------------------------------------------------------------- maps

ERRORS_SHOWN = 3  # blocking errors a refused save lists
TIER_SLACK = 2  # a rated stat sum this close to the tier's budget is about right






























































# --------------------------------------------------------------------------- scenarios















































# --------------------------------------------------------------------------- app




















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














class EditorApp(App):
    """The editor: the tree of records, the form for the open one, and its lint and figures."""

    TITLE = "Brawl editor"
    CSS = """
    #main { height: 1fr; }
    #left { width: 42; }
    #tree { height: 1fr; border: round $primary; }
    #tools { height: 1; }
    #tools Button { margin-right: 1; min-width: 6; }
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
    #map-body { height: 1fr; }
    #painter { width: 1fr; height: 1fr; border: round $primary; }
    #painter:focus { border: round $accent; }
    #palette-box { width: 44; }
    #palette { height: 10; border: round $secondary; }
    #legend-rows { height: 1fr; }
    #legend-add { margin-top: 1; }
    .legendrow { height: 1; }
    .legendrow Input.glyph { width: 3; }
    .legendrow Button.lmore { width: 13; min-width: 6; margin-right: 1; }
    .legendrow Input.lname { width: 1fr; }
    .legendrow Input.ltags { width: 12; margin-left: 1; }
    .legendrow Tick { width: 11; }
    .legendrow Input.lcost { width: 6; margin-left: 1; }
    .legendrow Select.lopaque { width: 18; margin-left: 1; }
    .legendrow Select.lcover { width: 14; margin-left: 1; }
    .legendrow Select.ltile { width: 26; margin-left: 1; }
    .legendrow Button { min-width: 3; }
    #form-scenario { padding: 0 1; }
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
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("ctrl+n", "new", "New", priority=True),
        Binding("ctrl+q", "quit_safely", "Quit", priority=True),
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
    ) -> None:
        """Set up the editor on the folders it edits (`tiles`: the painter's tileset, None: by the theme)."""
        super().__init__()
        self._init_records(objects, tilesets, logs, tiles)
        self._init_maps_scenarios(maps, scenarios)
        self._init_owners(common, creatures, fighters, mirror)

    def _init_records(self, objects: Path | None, tilesets: Path | None, logs: Path | None, tiles: str | None) -> None:
        """__init__(): the objects, tilesets, the tree's bookkeeping and the tileset drawn with."""
        self.objects_root = Path(objects) if objects is not None else Path(R.COMMON_OBJECTS_PATH)
        self.tilesets_root = Path(tilesets) if tilesets is not None else Path(TILESETS_PATH)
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
        self._live_timer = None
        self.tiles = tiles  # --tiles NAME|PATH; None: dark or light by the theme (pick_tiles())
        self.tileset = MV.load_tileset(tiles or "dark")
        # The rating's worker processes need multiprocessing's resource tracker on POSIX, and it can't start once
        # the app has taken over stderr. Windows has none (ensure_running() fails there on _posixsubprocess).
        if RATING_JOBS > 1 and os.name == "posix":
            from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only with jobs

            resource_tracker.ensure_running()

    def _init_maps_scenarios(self, maps: Path | None, scenarios: Path | None) -> None:
        """__init__(): the maps and the scenarios."""
        self.maps_root = None if maps is None else Path(maps)
        self.ready = False  # True once the start-up tree cursor has landed (for tests; the app never reads it)
        self.maps, self.skipped_maps = load_maps(self.maps_root)
        self.map: MapDoc | None = None  # the map the middle panel is editing (mode "map")
        self.new_kind: str | None = None  # "map" while a map or the Maps group is highlighted: New makes a map
        self.maps_node = None
        self._map_timer = None
        self.size_pending = False  # a crop confirmation is open
        self.scenarios_root = None if scenarios is None else Path(scenarios)
        self.scenarios, self.skipped_scenarios = load_scenarios(self.scenarios_root)
        self.scenario: ScenarioDoc | None = None  # the scenario the middle panel is editing (mode "scenario")
        self.entry: tuple | None = None  # the selected entry: (list, index) or ("wave_fighters", wave, index)
        self.who_shown = None  # what the objective's who list shows (show_entry_fields())
        self.scenarios_node = None
        self._scenario_timer = None

    def _init_owners(self, common: Path, creatures: Path, fighters: Path | None, mirror: Path | None) -> None:
        """__init__(): the common files, creatures and fighters, the mirrors, and the action form's state."""
        self.common_root, self.creatures_root, self.fighters_root = Path(common), Path(creatures), fighters
        self.mirror = mirror if mirror and Path(mirror).is_dir() else None
        objects_mirror = Path(mirror).parent / "common_objects" if mirror else None  # the actions mirror's sibling
        self.objects_mirror = objects_mirror if objects_mirror is not None and objects_mirror.is_dir() else None
        self.owners = load_owners(self.common_root, self.creatures_root, fighters)
        self.owner: Owner | None = None  # whose action or character the middle panel is editing
        self.new_owner: Owner | None = None  # where New puts an action: the file/creature/fighter last highlighted
        self.new_category: str | None = None  # ... and its category, when a category node was highlighted
        self.action: dict | None = None
        self.rows: dict[str, FieldRow] = {}  # the action form
        self.char_rows: dict[str, dict[str, FieldRow]] = {"sheet": {}, "creature": {}, "object": {}}
        self.mode = "action"  # what the middle panel edits: action | sheet | creature
        self.char: dict | None = None  # the sheet or creature template being edited
        self.rating_cache: dict = {}
        self.last_rating: dict | None = None
        self.stash: dict[str, object] = {}  # sections switched off, kept to switch back on
        self.gen = 0  # stats generation: results of an older edit are dropped
        self.peer_cache: dict = {}
        self.lock = threading.Lock()  # one simulation at a time (they borrow R.POOL)
        self._timer = None
        self.last_stats: dict | None = None

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        """The tree and its buttons, the forms and JSON tabs, the help line, the problems and the figures."""
        yield Header()
        with Horizontal(id="main"):
            yield TreePane(id="left")
            with Vertical(id="center"):
                with TabbedContent(id="tabs"):
                    with TabPane("Form", id="formtab"), ContentSwitcher(initial="form", id="forms"):
                        yield from self._compose_forms()
                        yield MapForm(id="form-map")
                        yield TilesetForm(id="form-tileset")
                        yield ScenarioForm(id="form-scenario")
                    with TabPane("JSON", id="jsontab"):
                        yield TextArea(id="json", tab_behavior="indent")
                        with Horizontal(id="jsonbar"):
                            yield Button("Apply JSON", id="apply", compact=True, variant="primary")
                yield Static("Hover or focus a field to see what it does.", id="help")
            with VerticalScroll(id="right"):
                yield from self._compose_matchup()
                yield Static(id="problems")
                yield Static(id="stats")
        yield Footer()

    def _compose_forms(self) -> ComposeResult:
        """The action form, then the sheet's, the creature's and the object's."""
        with VerticalScroll(id="form"):
            for title, fs in SECTIONS:
                with Collapsible(title=title, collapsed=title not in ("Basics", "Roll", "Damage and effects")):
                    for f in fs:
                        row = FieldRow(f)
                        self.rows[f.path] = row
                        yield row
        for kind in ("sheet", "creature", "object"):
            with VerticalScroll(id=f"form-{kind}"):
                yield Static(id=f"info-{kind}", classes="info")
                for title, fs in FORMS[kind]:
                    with Collapsible(title=title, collapsed=title == "Reasons"):
                        for f in fs:
                            row = FieldRow(f, kind)
                            self.char_rows[kind][f.path] = row
                            yield row

    def _compose_matchup(self) -> ComposeResult:
        """The right column's attacker and defender pickers."""
        with Horizontal(classes="matchup"):
            yield Label("attacker", classes="mlabel")
            yield Select(
                self.matchup_options(attacker=True),
                value="owner",
                allow_blank=False,
                id="attacker",
                compact=True,
                tooltip="who uses the action in the figures below",
            )
        with Horizontal(classes="matchup"):
            yield Label("defender", classes="mlabel")
            yield Select(
                self.matchup_options(attacker=False),
                value="base:5",
                allow_blank=False,
                id="defender",
                compact=True,
                tooltip="who it is used on",
            )

    def matchup_options(self, *, attacker: bool) -> list:
        """The attacker / defender lists: the owner, the baselines, then the creatures and fighters.

        The attacker / defender lists: the owner, the every-stat-N baselines, then the creatures and fighters by
        a stable key (`creature:<file>#<id>`, `sheet:<path>`, Owner.key), remembered in `matchup_keys`.
        """
        opts = [("its owner (common: every stat 5)", "owner")] if attacker else []
        opts += [(f"every stat {n}", f"base:{n}") for n in range(2, 10)]
        chars = [o for o in self.owners if o.scope == "creature"] + [o for o in self.owners if o.scope == "sheet"]
        self.matchup_keys.update({o.key: o for o in chars})
        opts += [(f"{'creature' if o.scope == 'creature' else 'fighter'}: {o.label}", o.key) for o in chars]
        return opts

    def rebuild_matchups(self) -> None:
        """Rebuild the attacker / defender lists after an add, a rename or a delete.

        The attacker / defender lists name fighters and creatures: rebuild them after an add, a rename or a
        delete. A selection keeps pointing to the same character (its key may change with a creature's id); a
        deleted one falls back to every stat 5.
        """
        old = dict(self.matchup_keys)
        self.matchup_keys = {}
        for wid, attacker in (("#attacker", True), ("#defender", False)):
            sel = self.main.query_one(wid, Select)
            keep = sel.value
            opts = self.matchup_options(attacker=attacker)
            o = old.get(keep)
            if o is not None:
                keep = o.key if o in self.owners else "base:5"
            with sel.prevent(Select.Changed):
                sel.set_options(opts)
                sel.value = keep if keep in {v for _, v in opts} else "base:5"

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
        it: by file name for a name (`dark`), by path for a file.
        """
        name = self.tiles or self.theme_tiles
        p = Path(name)
        if p.suffix == ".json" or p.exists():
            key = p.resolve()
            return next((d for d in self.tilesets if d.source.path.resolve() == key), None)
        return next((d for d in self.tilesets if d.source.path.stem == name), None)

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
            self.map_form.rebuild_legend_rows()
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
        tree = self.main.query_one(Tree)
        tree.show_root = False
        groups = self.groups = {
            "common": tree.root.add("Common actions", data={"group": "common"}, expand=True),
            "creature": tree.root.add("Creatures", data={"group": "creature"}, expand=False),
            "sheet": tree.root.add("Fighters", data={"group": "sheet"}, expand=False),
            "object": tree.root.add("Objects", data={"group": "object"}, expand=False),
        }
        self.tree_pane.fill_objects()
        for rel in self.skipped_objects:
            self.notify(f"objects/{rel} has no 'objects' list: skipped", severity="warning", timeout=8)
        self.maps_node = tree.root.add("Maps", data={"maps": True}, expand=False)
        for doc in self.maps:
            doc.node = self.maps_node.add_leaf(doc.label, data={"map": doc})
        for rel in self.skipped_maps:
            self.notify(f"maps/{rel} is not a JSON object: skipped", severity="warning", timeout=8)
        self.scenarios_node = tree.root.add("Scenarios", data={"scenarios": True}, expand=False)
        for doc in self.scenarios:
            doc.node = self.scenarios_node.add_leaf(doc.label, data={"scenario": doc})
        for rel in self.skipped_scenarios:
            self.notify(f"scenarios/{rel} is not a JSON object: skipped", severity="warning", timeout=8)
        self.groups["tileset"] = tree.root.add("Tilesets", data={"group": "tileset"}, expand=False)
        for doc in self.tilesets:
            doc.node = self.groups["tileset"].add_leaf(doc.label, data={"tileset": doc})
        for rel in self.skipped_tilesets:
            self.notify(f"tiles/{rel} is not a JSON object: skipped", severity="warning", timeout=8)
        self.scenario_form.placer().moved = self.scenario_form.show_scenario_status
        painter = self.main.query_one("#painter", MapPainter)
        painter.stroke, painter.picked, painter.moved = self.map_form.map_stroke, self.map_form.map_picked, self.map_form.show_map_status
        for o in self.owners:
            self.tree_pane.add_owner_node(o)
        self.main.query_one("#help", Static).can_focus = False
        first = next((o for o in self.owners if o.actions), None)
        if first:
            a = sorted_actions(first.actions)[0]
            self.select(first, a)
            first.nodes[id(a)].parent.expand()
            self.tree_pane.cursor_to(first, a)
        # after the cursor's move(), queued before it
        tree.call_after_refresh(setattr, self, "ready", True)  # noqa: FBT003  setattr is positional-only
        tree.focus()

    # ------------------------------------------------------------------ selection
    def select(self, o: Owner, a: dict) -> None:
        """Open action `a` of `o` in the form, with its matchup and figures."""
        self.owner, self.new_owner, self.action = o, o, a
        self.new_category = a.get("category") if a.get("category") in R.CATEGORIES else None
        self.mode, self.char, self.map, self.new_kind = "action", None, None, "action"
        self.main.query_one("#forms", ContentSwitcher).current = "form"
        self.show_matchup(on=True)
        self.stash = {}
        for path, row in self.rows.items():
            row.write(get_path(a, path))
        self.refresh_visibility()
        self.show_json()
        self.sub_title = f"{o.scope}: {o.label}"
        self.changed(recompute=True)

    def select_char(self, o: Owner) -> None:
        """Edit a fighter sheet or a creature template in the middle panel (its actions stay in the tree)."""
        self.owner, self.new_owner, self.action = o, o, None
        self.new_category = None
        self.mode, self.char, self.map, self.new_kind = o.scope, o.record(), None, KIND_OF_SCOPE[o.scope]
        self.main.query_one("#forms", ContentSwitcher).current = f"form-{o.scope}"
        self.show_matchup(on=False)
        for path, row in self.char_rows[o.scope].items():
            row.write(get_path(self.char, path))
        self.show_json()
        self.sub_title = f"{o.scope}: {o.label}"
        self.changed(recompute=True)

    def show_matchup(self, *, on: bool) -> None:
        """Show (`on`) or hide the matchup pickers."""
        for m in self.main.query(".matchup"):
            m.display = on

    def json_view(self) -> dict:
        """What the JSON tab shows: the action, or the character without its actions.

        What the JSON tab shows: the action, or the character without its actions (edited in the tree) and
        without a `current_status` left over from before fight states (kept as is on apply and save).
        """
        if self.mode == "action":
            return self.action
        if self.mode == "map":
            return self.map.data
        if self.mode == "scenario":
            return self.scenario.data
        if self.mode == "object":
            return self.object.obj
        if self.mode == "tileset":
            return self.tileset_doc.data
        return {k: v for k, v in self.char.items() if k not in ("actions", "current_status", "_path")}

    def show_json(self) -> None:
        """The JSON tab shows the open record."""
        self.main.query_one("#json", TextArea).load_text(json.dumps(self.json_view(), indent=2, ensure_ascii=False))

    def refresh_visibility(self) -> None:
        """Show each toggled section's fields only while it is on; self conditions roll or not."""
        a = self.action or {}
        for path, row in self.rows.items():
            root = path.split(".")[0]
            if root in TOGGLE_DEFAULTS and "." in path:
                row.display = root in a
        # self_conditions of a self action land without a roll (unless it rolls against clinchers)
        rolled = a.get("target", "opponent") != "self" or bool(a.get("vs_clinchers"))
        self.rows["self_conditions"].query_one(CondList).set_rolled(rolled=rolled)

    # ------------------------------------------------------------------ editing
    def row_of(self, w: Widget) -> FieldRow | None:
        """The form row holding widget `w`, or None."""
        for x in [w, *w.ancestors]:
            if isinstance(x, FieldRow):
                return x
        return None

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A typed value: to the form, legend, map, scenario or tileset field it belongs to."""
        if ev.value != ev.input.value:  # queued before the field was rewritten (another map, another record)
            return
        if row := self.row_of(ev.input):
            self.field_changed(row)
        elif (ev.input.id and ev.input.id[:3] == "ts-") or (ev.input.id or "").startswith("tile-"):
            self.tileset_field_changed(ev.input)
        elif (rr := self.rule_row_of(ev.input)) is not None:
            self.tile_rule_changed(rr, ev.input)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """The entry list, the tile list or the palette's highlight moved: follow it."""
        if ev.option_list.id == "ts-tiles" and ev.option_list.highlighted == ev.option_index:
            return self.tile_highlighted(ev.option.id, user=ev.option_list.has_focus)
        return None

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A picked value: to the matchup, form, legend, scenario or tileset field it belongs to."""
        if ev.select.id in ("attacker", "defender"):
            self.changed(recompute=True)
        elif row := self.row_of(ev.select):
            self.field_changed(row)
        elif ev.select.id in ("ts-floor", "ts-sample", "tile-lines") and ev.value == ev.select.value:
            self.tileset_field_changed(ev.select)
        elif (rr := self.rule_row_of(ev.select)) is not None and ev.value == ev.select.value:
            self.tile_rule_changed(rr, ev.select)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A tick: to the form, legend, scenario or tileset field it belongs to."""
        if row := self.row_of(ev.checkbox):
            self.field_changed(row)
        elif ev.checkbox.id == "ts-braille":
            self.tileset_field_changed(ev.checkbox)

    def field_changed(self, row: FieldRow) -> None:
        """An action field changed: write it into the action (unsaved), then lint and figures."""
        if row.form != "action":
            return self.char_field_changed(row)
        a = self.action
        if a is None:
            return None
        try:
            new = row.read()
        except ValueError:  # half-typed number
            return None
        path = row.f.path
        old = get_path(a, path)
        if row.f.kind == "toggle":
            if not self._toggle_section(a, path, new):
                return None
        else:
            if new == row.canon(old):
                return None
            set_path(a, path, new)
        self.mark_dirty()
        if path in ("id", "category") and self.owner:
            self.tree_pane.fill_owner(self.owner, a)  # re-sort, or move it to its new category
        if path in ("target", "vs_clinchers"):
            self.refresh_visibility()
        self.show_json()
        self.changed(recompute=True)
        return None

    def _toggle_section(self, a: dict, path: str, new: object) -> bool:
        """A section's toggle: switched on from the stash (or its defaults), off into the stash. False: no change."""
        if bool(new) == (path in a):
            return False
        if new:
            set_path(a, path, self.stash.pop(path, copy.deepcopy(TOGGLE_DEFAULTS[path])))
        else:
            self.stash[path] = a.pop(path)
        for p, r in self.rows.items():  # show the section's values
            if p.startswith(path + "."):
                r.write(get_path(a, p))
        self.refresh_visibility()
        return True

    def char_field_changed(self, row: FieldRow) -> None:
        """A character or object field changed: write it into the record, then lint and rating."""
        if row.form == "object":
            return self.object_field_changed(row)
        c = self.char
        if c is None or row.form != self.mode:
            return None
        try:
            new = row.read()
        except ValueError:
            return None
        path = row.f.path
        old = get_path(c, path)
        if new == row.canon(old):
            return None
        if path == "stats.END" and self.mode == "sheet" and isinstance(new, int):
            start = c.get("starting_status") or {}
            was = B.derived(c.get("stats", {}))
            if start.get("max_hp") == was["hp"] and start.get("max_stamina") == was["stamina"]:
                now = B.derived(dict(c["stats"], END=new))  # HP and stamina follow END, as the builder made them
                start.update(hp=now["hp"], max_hp=now["hp"], stamina=now["stamina"], max_stamina=now["stamina"])
        if row.f.kind == "holding":  # starting_status.holding is null when empty, never absent
            c.setdefault("starting_status", {})["holding"] = new
        else:
            set_path(c, path, new)
        if path == "name":
            self.owner.label = str(new or "?")
        if path in ("name", "id"):  # the matchup lists name them (by label) and key creatures by id
            self.rebuild_matchups()
        self.mark_dirty()
        self.show_json()
        self.changed(recompute=True)
        return None

    def mark_dirty(self, owner: Owner | None = None) -> None:
        """Mark the owner's file (default the open one) unsaved."""
        o = owner or self.owner
        if o:
            o.source.dirty = True
        self.show_dirty()

    def show_dirty(self) -> None:
        """The tree's unsaved marks and the title's count of unsaved files."""
        for x in self.owners:
            node = x.nodes.get("owner")
            if node:
                node.set_label(("* " if x.source.dirty else "") + x.label)
        for d in [*self.objects, *self.file_docs()]:
            if d.node is not None:
                d.node.set_label(("* " if d.source.dirty else "") + d.label)
        n = len(self.unsaved())
        self.title = f"Brawl editor ({n} unsaved file{'s' if n != 1 else ''})" if n else "Brawl editor"

    def file_docs(self) -> list:
        """Every live record that is a whole file of its own and has an undo history: maps, scenarios, tilesets."""
        return [*self.maps, *self.scenarios, *self.tilesets]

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
        return out | {r.source.rel for r in self.pending_deletes()}

    def on_descendant_focus(self, ev: events.DescendantFocus) -> None:
        """A field took the focus: its help shows under the form."""
        if row := self.row_of(ev.control):
            f = row.f
            self.main.query_one("#help", Static).update(Text.assemble((f"{f.path}", "bold"), "  ", f.help))
        elif isinstance(ev.control, MapPainter):
            self.main.query_one("#help", Static).update(Text.assemble(("map", "bold"), "  ", PAINTER_HELP))
        elif isinstance(ev.control, ScenarioPlacer):
            self.main.query_one("#help", Static).update(Text.assemble(("scenario", "bold"), "  ", SCENARIO_HELP))
        elif self.mode in ("map", "scenario") and ev.control.tooltip and ev.control.screen is self.main:
            self.main.query_one("#help", Static).update(str(ev.control.tooltip))

    # ------------------------------------------------------------------ problems and stats
    def common_actions(self) -> list:
        """Every common action the editor holds (unsaved edits too)."""
        return [a for o in self.owners if o.scope == "common" for a in o.actions]

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """The open action's lint: (errors, warnings)."""
        common = self.common_actions()
        siblings = common if o.scope == "common" else o.actions
        kind = R.creature_type(o.creature if o.creature is not None else o.source.data)
        return B.lint(
            a,
            [s for s in siblings if s is not a],
            common,
            o.scope,
            kind,
            known_tags=self.known_tags(),
            features=self.map_feature_tags(),
        )

    def map_feature_tags(self) -> set | None:
        """Every feature tag of the maps the editor holds, saved or not.

        Every feature tag of the maps the editor holds, saved or not (None without a maps folder: the shipped
        maps then).
        """
        if self.maps_root is None:
            return None
        out = set()
        for d in self.maps:
            legend = d.data.get("legend")
            for e in legend.values() if isinstance(legend, dict) else ():
                tags = e.get("tags") if isinstance(e, dict) else None
                out |= {t for t in tags if isinstance(t, str)} if isinstance(tags, list) else set()
        return out

    def known_tags(self) -> set:
        """Every tag a fighter or creature carries (in memory, unsaved edits included)."""
        out = set()
        for o in self.owners:
            rec = o.record()
            if rec is not None and isinstance(rec.get("tags"), list):
                out |= {t for t in rec["tags"] if isinstance(t, str)}
        return out

    def changed(self, *, recompute: bool) -> None:
        """After an edit: lint the open record and, with `recompute`, its figures again."""
        other = {
            "object": self.object_changed,
            "tileset": self.tileset_changed,
            "map": self.map_form.map_changed,
            "scenario": self.scenario_form.scenario_changed,
        }.get(self.mode)
        if other is not None:
            return other()
        if self.mode != "action":
            return self.char_changed(recompute=recompute)
        if self.action is None:
            return None
        errors, warnings = self.problems(self.owner, self.action)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.main.query_one("#problems", Static).update(t)
        if recompute:
            self.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.set_timer(0.3, self.compute_stats)
        return None

    # ------------------------------------------------------------------ characters
    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint: (errors, warnings) of its sheet or creature template."""
        c = o.record()
        if c is None:  # a common file: no character to check
            return [], []
        if o.scope == "sheet":
            names = {x.record().get("name") for x in self.owners if x.scope == "sheet" and x is not o}
            errors, warnings = B.lint_sheet(c, names)
            if c.get("name") != o.orig_name:
                warnings.append(
                    f"renamed: a saved fight (fight.state) knows them as {o.orig_name!r} and won't find their status"
                )
        else:
            ids = {x.creature.get("id") for x in self.owners if x.scope == "creature" and x is not o}
            errors, warnings = B.lint_creature(c, ids)
        bad = [a.get("id") for a in o.actions if self.problems(o, a)[0]]
        if bad:
            errors.append(f"actions with errors: {', '.join(map(str, bad))}")
        return errors, warnings

    def char_changed(self, *, recompute: bool) -> None:
        """After a character edit: its lint, and with `recompute` its strength rating."""
        o = self.owner
        errors, warnings = self.char_problems(o)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.main.query_one("#problems", Static).update(t)
        self.show_info()
        if recompute:
            self.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.set_timer(0.6, self.compute_rating)

    def show_info(self) -> None:
        """The line above the character form: what the stats give."""
        o, c = self.owner, self.char
        stats = c.get("stats") if isinstance(c.get("stats"), dict) else {}
        ok = not B.stats_errors(stats)
        t = Text()
        if ok:
            d = B.derived(stats)
            if o.scope == "sheet":
                st = c.get("starting_status") or {}
                hp, sta = st.get("max_hp", "?"), st.get("max_stamina", "?")
            else:
                hp, sta = c.get("hp", d["hp"]), c.get("stamina", d["stamina"])
            ini = c.get("initiative", d["initiative"])
            t.append("HP ", "bold").append(f"{hp}   ").append("stamina ", "bold").append(f"{sta}   ")
            t.append("initiative ", "bold").append(f"{ini}")
            if ini != d["initiative"]:
                t.append(f" (formula {d['initiative']})", "dim")
            spd = c.get("speed") or d["speed"]
            t.append("   speed ", "bold").append(f"{spd}")
            t.append(
                " (formula)" if not c.get("speed") else f" (formula {d['speed']})" if spd != d["speed"] else "", "dim"
            )
            total = sum(stats.values())
            t.append("   stat sum ", "bold").append(f"{total}")
            if o.scope == "sheet" and c.get("tier") in B.TIERS:
                budget = B.TIERS[c["tier"]]
                t.append(f" / {budget} ({c['tier']})", "green" if total == budget else "yellow")
        else:
            t.append("fix the stats to see HP, stamina and initiative", "yellow")
        self.main.query_one(f"#info-{o.scope}", Static).update(t)

    def rating_input(self) -> dict:
        """The character as a fresh sheet for the duels (a creature: one spawned instance)."""
        o, c = self.owner, self.char
        if o.scope == "creature":
            return R.creature_sheet(c, c.get("name") or "Creature")
        return {k: copy.deepcopy(v) for k, v in c.items() if k not in ("current_status", "_path", "reasons", "notes")}

    def compute_rating(self) -> None:
        """Rate the open character in a worker (cached; the errors first)."""
        if (
            self.mode not in ("sheet", "creature")
            or self.char is None
            or self.owner is None
            or not self.is_running
            or not self.screen_stack
        ):
            return None
        gen = self.gen
        box = self.main.query_one("#stats", Static)
        if self.char_problems(self.owner)[0]:
            box.update(Text("Strength: fix the errors first.", "yellow"))
            return None
        char = self.rating_input()
        if R.fixed(char):  # nothing to play: the reason at once
            return self.show_rating(gen, RT.rate(char))
        pool = copy.deepcopy(self.common_actions())
        key = json.dumps([char, pool], sort_keys=True, default=str)
        if key in self.rating_cache:
            return self.show_rating(gen, self.rating_cache[key])
        box.update(Text("Strength: fighting the ladder...", "dim"))
        self.run_worker(lambda: self.rating_worker(gen, char, pool, key), thread=True, group="rating")
        return None

    def rating_worker(self, gen: int, char: dict, pool: list[dict], key: str) -> None:
        """The worker of compute_rating(): the rating's duels, dropped when the edit `gen` is stale."""

        def progress(partial: dict) -> None:
            with contextlib.suppress(RuntimeError):
                self.call_from_thread(self.show_rating_progress, gen, partial)

        with self.lock:
            if gen != self.gen:
                return
            try:
                r = RT.rate(char, pool, stop=lambda: gen != self.gen, progress=progress, jobs=RATING_JOBS)
            except Exception as ex:  # noqa: BLE001  safety net: an own action the engine can't run
                r = {"error": f"{type(ex).__name__}: {ex}"}
        if r is None:  # superseded by a newer edit
            return
        if "error" not in r:
            self.rating_cache[key] = r
        with contextlib.suppress(RuntimeError):
            self.call_from_thread(self.show_rating, gen, r)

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

    def show_rating_progress(self, gen: int, partial: dict) -> None:
        """Each finished rung of the rating, while it runs."""
        if gen != self.gen or (box := self.stats_box()) is None:
            return
        done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(partial["rungs"].items()))
        box.update(Text(f"Strength: fighting the ladder... {done}", "dim"))

    def show_rating(self, gen: int, r: dict | None) -> None:
        """The rating, unless the edit `gen` is stale."""
        if gen != self.gen or self.owner is None or (box := self.stats_box()) is None:
            return
        self.last_rating = r
        box.update(render_rating(r, self.char, self.owner.scope))

    def fighter_for(self, key: str) -> dict:
        """The sheet a matchup key names: the owner, a baseline, a creature or a fighter."""
        kind, _, rest = key.partition(":")
        if kind == "owner":
            o = self.owner
            try:
                if o.scope == "sheet":
                    return B.fighter(o.source.data)
                if o.scope == "creature":
                    return R.creature_sheet(o.creature, o.label)
            except KeyError, TypeError:
                pass
            return B.baseline(5)
        if kind == "base":
            return B.baseline(int(rest))
        o = self.matchup_keys.get(key)
        if o is None or o not in self.owners:
            return B.baseline(5)
        return B.fighter(o.source.data) if kind == "sheet" else R.creature_sheet(o.creature, o.label)

    @property
    def main(self) -> Screen:
        """The editor's own screen (queries must not land on a confirm dialog that's open)."""
        return self.screen_stack[0]

    @property
    def scenario_form(self) -> ScenarioForm:
        """The scenario area: the form, the placer, the entry list and the entry fields (editor_scenarios.py)."""
        return self.main.query_one(ScenarioForm)

    @property
    def map_form(self) -> MapForm:
        """The map area: the form, the painter, the palette and the legend (editor_maps.py)."""
        return self.main.query_one(MapForm)

    @property
    def tree_pane(self) -> TreePane:
        """The tree and the New, Copy and Delete buttons (editor_tree.py)."""
        return self.main.query_one(TreePane)

    def compute_stats(self) -> None:
        """Simulate the open action in the matchup in a worker."""
        if self.action is None or not self.is_running or not self.screen_stack:
            return  # the debounce timer can fire while the app shuts down
        gen = self.gen
        a = copy.deepcopy(self.action)
        akey = self.main.query_one("#attacker", Select).value
        dkey = self.main.query_one("#defender", Select).value
        try:
            att, dfn = self.fighter_for(akey), self.fighter_for(dkey)
        except (KeyError, TypeError, ValueError) as ex:
            self.main.query_one("#stats", Static).update(Text(f"can't build the matchup: {ex}", "red"))
            return
        pool = copy.deepcopy(self.common_actions())
        mkey = (akey, dkey, self.owner.label if akey == "owner" else "")
        self.run_worker(lambda: self.stats_worker(gen, a, att, dfn, pool, mkey=mkey), thread=True, group="stats")

    def stats_worker(self, gen: int, a: dict, att: dict, dfn: dict, pool: list[dict], *, mkey: tuple) -> None:
        """The worker of compute_stats(): the action and its peers simulated, dropped when the edit `gen` is stale."""
        with self.lock:
            if gen != self.gen:
                return
            rep = B.analyze(a, att, dfn)
            grid = B.hit_grid(a)
            same = [
                p
                for p in pool
                if p.get("id") != a.get("id")
                and p.get("category") == a.get("category")
                and p.get("target", "opponent") == a.get("target", "opponent")
            ]
            peer_list = []
            for p in same:
                key = (json.dumps(p, sort_keys=True), mkey)
                if key not in self.peer_cache:
                    self.peer_cache[key] = B.analyze(p, att, dfn, B.PEER_SIMS)
                peer_list.append((p, self.peer_cache[key]))
        with contextlib.suppress(RuntimeError):  # the app closed while simulating
            self.call_from_thread(self.show_stats, gen, a, rep, grid, peer_list)

    def show_stats(self, gen: int, a: dict, rep: dict, grid: list[list[float]] | None, peer_list: list) -> None:
        """The figures, unless the edit `gen` is stale."""
        if gen != self.gen or (box := self.stats_box()) is None:
            return
        self.last_stats = {"report": rep, "grid": grid, "peers": peer_list}
        box.update(render_stats(a, rep, grid, peer_list))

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
    def copy_doc(
        src: MapDoc | ScenarioDoc,
        root: Path,
        name_taken: Callable[[str], bool],
        file_taken: Callable[[Path], bool],
        add: Callable[..., None],
    ) -> None:
        """`src` as "<name> copy" (a free name), in a free file of `root`, added by `add` (copy_map, copy_scenario)."""
        base = f"{src.name} copy"
        name, n = base, 2
        while name_taken(name):
            name, n = f"{base} {n}", n + 1
        stem = f"{slug(src.name)}_copy"
        path, n = root / f"{stem}.json", 2
        while file_taken(path):
            path, n = root / f"{stem}_{n}.json", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        add(data, path, like=src.source)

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
        node: TreeNode,
        select: Callable[..., None],
    ) -> None:
        """A new `kind` document under `node`, unsaved, and open it with `select` (add_map, add_scenario)."""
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

    def scenarios_naming(self, test: Callable[[ScenarioDoc, dict], bool]) -> list[str]:
        """The names of the scenarios the editor holds with a preset or a wave fighter for which `test(doc, entry)`."""
        out = []
        for doc in self.scenarios:
            waves = doc.data.get("waves") if isinstance(doc.data.get("waves"), list) else []
            entries = doc.entries("fighters") + [
                f for w in waves if isinstance(w, dict) for f in (w.get("fighters") or []) if isinstance(f, dict)
            ]
            if any(test(doc, e) for e in entries):
                out.append(doc.name)
        return out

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

    def open_owner(self, o: Owner) -> None:
        """A new character: open it and put the tree's cursor on it."""
        self.rebuild_matchups()
        self.show_dirty()
        self.select_char(o)
        tree = self.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(o.nodes.get("owner")))

    def check_new_fighter(self, v: dict) -> str | None:
        """Why a new fighter's name won't do, or None."""
        name = v["name"]
        if not name:
            return "A fighter needs a name."
        if taken := next(
            (o for o in self.sheet_owners() if str(o.source.data.get("name", "")).lower() == name.lower()), None
        ):
            return f"{taken.label} already has that name."
        if self.fighters_root is None:
            return "No fighters folder (--fighters)."
        path = Path(self.fighters_root) / f"{R.file_slug(name)}.json"
        if self.sheet_file_taken(path):
            return f"{path.name} already exists."
        return None

    def sheet_file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a sheet the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(o.source.path.resolve() == key for o in self.sheet_owners())

    def new_fighter(self) -> None:
        """New fighter: ask its name, tier and style, then add its sheet."""

        def done(v: dict | None) -> None:
            if v:
                path = Path(self.fighters_root) / f"{R.file_slug(v['name'])}.json"
                self.add_sheet(new_sheet_data(v["name"], v["tier"], v["style"]), path)

        self.push_screen(
            NewFighterScreen(
                self.check_new_fighter,
                [
                    Ask("name", placeholder="their name (Dock Worker)"),
                    Ask("tier", "select", "tier", "fit", [(f"{t} ({n})", t) for t, n in B.TIERS.items()]),
                    Ask("style", "select", "style", "brawler", [(s, s) for s in B.STYLES]),
                ],
            ),
            done,
        )

    def add_sheet(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new fighter in the tree, unsaved (its file is written on ctrl+s), and open it."""
        src = Source("sheet", path, data, dirty=True, trailing=True, rel=path.name)
        if like is not None:
            src.indent, src.newline, src.trailing = like.indent, like.newline, like.trailing
        o = Owner(src, data.setdefault("actions", []), "sheet", str(data.get("name") or path.stem), new=True)
        o.orig_name = o.label
        self.owners.append(o)
        self.tree_pane.add_owner_node(o)
        self.groups["sheet"].expand()
        self.open_owner(o)

    def copy_fighter(self) -> None:
        """The open fighter as "<name> copy" in its own file.

        The open fighter as "<name> copy" (numbered when taken) in its own file: the same stats and actions, a
        fresh status (no current_status).
        """
        src = self.owner if self.mode == "sheet" else None
        if src is None:
            return self.notify("Open a fighter to copy it", severity="warning")
        names = {str(o.source.data.get("name", "")).lower() for o in self.sheet_owners()}
        base = f"{src.source.data.get('name') or src.label} copy"
        name = numbered(base, lambda n: n.lower() in names, " ")
        stem = R.file_slug(name)
        path = numbered(stem, lambda s: self.sheet_file_taken(Path(self.fighters_root) / f"{s}.json"), "_")
        data = {k: copy.deepcopy(v) for k, v in src.source.data.items() if k not in ("current_status", "_path")}
        data["name"] = name
        self.add_sheet(data, Path(self.fighters_root) / f"{path}.json", like=src.source)
        return None

    def delete_fighter(self) -> None:
        """Delete the open fighter, once confirmed (the scenarios naming it are listed)."""
        o = self.owner if self.mode == "sheet" else None
        if o is None:
            return self.notify("Open a fighter to delete it", severity="warning")
        key = o.source.path.resolve()
        users = self.scenarios_naming(
            lambda doc, e: (p := self.scenario_form.preset_owner(doc, e.get("sheet"))) is not None and p.source.path.resolve() == key
        )
        self.confirm_delete(
            f"Delete {o.label} ({o.source.rel})?" + self.used_by(users, "this sheet"), lambda: self.drop_owner(o)
        )
        return None

    def drop_owner(self, o: Owner) -> None:
        """Delete a fighter or a creature: out of the tree and every list.

        Delete a fighter or a creature: out of the tree and every list; a creature's entry leaves its file's list
        (the file is rewritten on ctrl+s, kept when it is emptied), a sheet's file is removed on ctrl+s.
        """
        if o not in self.owners:
            return
        self.owners.remove(o)
        o.deleted = True
        self.trash.append(o)
        if o.scope == "creature":
            lst = o.source.data.get("creatures")
            if isinstance(lst, list):
                lst[:] = [t for t in lst if t is not o.creature]
            o.source.dirty = True
        if (node := o.nodes.get("owner")) is not None:
            node.remove()
        if self.owner is o:
            self.clear_panel()
        self.rebuild_matchups()
        self.show_dirty()
        if self.mode == "scenario":
            self.scenario_form.scenario_changed(now=True)

    def creature_file_options(self) -> list:
        """The creatures folder's files (relative), the ones the editor holds first."""
        rels = {s.rel: s for s in self.creature_sources()}
        return [(rel, rel) for rel in rels]

    def creature_sources(self) -> list[Source]:
        """Every creatures file, the editor's first, then the folder's other files.

        Every creatures file: the ones holding a template the editor knows, deleted ones and new ones, then the
        folder's other files (read when New first needs them).
        """
        out = {o.source.path.resolve(): o.source for o in self.owners if o.scope == "creature"}
        for r in self.trash:
            if isinstance(r, Owner) and r.scope == "creature":
                out.setdefault(r.source.path.resolve(), r.source)
        for s in self.extra_creature_sources:
            out.setdefault(s.path.resolve(), s)
        root = self.creatures_root
        if root.exists():
            for f in R.data_files(root):
                if f.resolve() not in out:
                    try:
                        s = Source.read("creatures", f, f.relative_to(root).as_posix() if root.is_dir() else f.name)
                    except OSError, ValueError:
                        continue
                    if isinstance(s.data, dict) and isinstance(s.data.get("creatures"), list):
                        self.extra_creature_sources.append(s)
                        out[f.resolve()] = s
        return sorted(out.values(), key=lambda s: s.rel)

    def creature_ids(self) -> set:
        """The ids of every creature template the editor holds."""
        return {str(o.creature.get("id")) for o in self.creature_owners()}

    def check_new_creature(self, v: dict) -> str | None:
        """Why a new creature's id, name or file won't do, or None."""
        cid = v["id"]
        if not cid or not re.fullmatch(r"[a-z0-9_]+", cid):
            return "The id must be snake_case: lower-case letters, digits and _ (rat_king)."
        if cid in self.creature_ids():
            return f"Another creature has the id {cid!r}."
        if not v["name"]:
            return "A creature needs a name (what each spawned one is called)."
        return _new_file_problem(v, self.creatures_root, self.creature_sources, "vermin")

    def new_creature(self) -> None:
        """New creature: ask its id, name, type and file, then add it."""
        if not self.creatures_root.is_dir():
            return self.notify("No creatures folder (--creatures)", severity="error")
        opts = self.creature_file_options()
        here = (
            self.new_file
            if isinstance(self.new_file, Source) and self.new_file.kind == "creatures"
            else (self.owner.source if self.owner is not None and self.owner.scope == "creature" else None)
        )
        default = here.rel if here is not None else (opts[0][1] if opts else None)

        def done(v: dict | None) -> None:
            if not v:
                return
            tpl = {
                "id": v["id"],
                "name": v["name"],
                "creature_type": v["creature_type"],
                "stats": dict.fromkeys(R.STATS, 5),
                "actions": [],
            }
            if v.get("new_file"):
                rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
                src = Source("creatures", self.creatures_root / rel, {"creatures": []}, trailing=True, rel=rel)
                self.extra_creature_sources.append(src)
            else:
                src = next(s for s in self.creature_sources() if s.rel == v["file"])
            self.add_creature(tpl, src)

        self.push_screen(
            NewCreatureScreen(
                self.check_new_creature,
                [
                    Ask("id", placeholder="snake_case id (rat_king)"),
                    Ask("name", placeholder="what each spawned one is called (Rat king)"),
                    Ask("creature_type", "select", "creature type", "humanoid", [(t, t) for t in R.CREATURE_TYPES]),
                    Ask("file", "select", "file", default, opts),
                    Ask("new_file", label="or a new file", placeholder="a new file of the folder (vermin.json)"),
                ],
            ),
            done,
        )
        return None

    def add_creature(self, tpl: dict, src: Source, after: Owner | None = None) -> None:
        """A creature template added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        lst = src.data.setdefault("creatures", [])
        if after is not None and after.creature in lst:
            lst.insert(next(i for i, t in enumerate(lst) if t is after.creature) + 1, tpl)
        else:
            lst.append(tpl)
        src.dirty = True
        o = Owner(src, tpl.setdefault("actions", []), "creature", str(tpl.get("name") or tpl.get("id")), tpl, new=True)
        o.orig_name = o.label
        same = [x for x in self.owners if x.scope == "creature" and x.source is src]
        ref = after if after is not None else (same[-1] if same else None)
        if ref is None:
            ref = next((x for x in reversed(self.owners) if x.scope in ("common", "creature")), None)
        self.owners.insert(self.owners.index(ref) + 1 if ref is not None else 0, o)
        self.tree_pane.add_owner_node(o, after=after if after is not None else (same[-1] if same else None))
        self.groups["creature"].expand()
        self.open_owner(o)

    def copy_creature(self) -> None:
        """The open creature as `<id>_copy` (numbered when taken), right after it in the same file."""
        src = self.owner if self.mode == "creature" else None
        if src is None:
            return self.notify("Open a creature to copy it", severity="warning")
        ids = self.creature_ids()
        tpl = copy.deepcopy(src.creature)
        tpl["id"] = numbered(f"{src.creature.get('id')}_copy", lambda i: i in ids, "_")
        tpl["name"] = f"{src.creature.get('name') or tpl['id']} copy"
        self.add_creature(tpl, src.source, after=src)
        return None

    def delete_creature(self) -> None:
        """Delete the open creature, once confirmed (the scenarios naming it are listed)."""
        o = self.owner if self.mode == "creature" else None
        if o is None:
            return self.notify("Open a creature to delete it", severity="warning")
        cid = o.creature.get("id")
        users = self.scenarios_naming(lambda _doc, e: e.get("creature") == cid)
        self.confirm_delete(
            f"Delete the creature {cid!r} ({o.label}) from {o.source.rel}?" + self.used_by(users, "this creature"),
            lambda: self.drop_owner(o),
        )
        return None

    # ------------------------------------------------------------------ tilesets
    def select_tileset(self, doc: TilesetDoc) -> None:
        """Edit a tileset in the middle panel: its tiles, rules, colours and a preview."""
        self.owner = self.new_owner = None
        self.action, self.char, self.map = None, None, None
        if doc is not self.tileset_doc or self.tile_sel not in doc.tiles:
            self.tile_sel = next(iter(doc.tiles), None)
        self.tileset_doc = doc
        self.mode, self.new_kind = "tileset", "tileset"
        self.main.query_one("#forms", ContentSwitcher).current = "form-tileset"
        self.show_matchup(on=False)
        self.refresh_tileset_form()
        self.show_json()
        self.sub_title = f"tileset: {doc.source.rel}"
        self.tileset_changed(now=True)

    def ts(self, wid: str) -> Widget:
        """The tileset form's widget `wid`."""
        return self.main.query_one(f"#{wid}")

    def refresh_tileset_form(self) -> None:
        """Every widget of the tileset form from its data (after a load, an undo, a JSON apply...)."""
        doc, data = self.tileset_doc, self.tileset_doc.data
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
        self.rebuild_tile_list()
        self.show_tile_fields()
        self.rebuild_tile_rules()
        self.ts("ts-preview").update(preview_text(data))

    def rebuild_tile_list(self) -> None:
        """The tile list of the open tileset, the selected tile highlighted."""
        doc = self.tileset_doc
        ol = self.ts("ts-tiles")
        ol.clear_options()
        ol.add_options([Option(tile_prompt(doc.tiles, n), id=n) for n in doc.tiles])
        if self.tile_sel in doc.tiles:
            ol.highlighted = list(doc.tiles).index(self.tile_sel)

    def show_tile_fields(self) -> None:
        """The selected tile's fields and what uses it."""
        doc, name = self.tileset_doc, self.tile_sel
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
        doc = self.tileset_doc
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

    def tile_highlighted(self, name: str, *, user: bool) -> None:
        """The tile list's highlight moved to `name` (by the `user`: New, Copy and Delete then act on tiles)."""
        if self.mode != "tileset" or self.tileset_doc is None or name not in self.tileset_doc.tiles:
            return
        if user:
            self.new_kind = "tile"  # New / Copy / Delete act on tiles while the list is in use
        if name == self.tile_sel:
            return
        self.tile_sel = name
        self.show_tile_fields()

    def tile_focus(self) -> bool:
        """Whether the focus is in the tileset form's tile list."""
        f = self.focused
        return f is not None and any(getattr(x, "id", None) == "ts-tiles-box" for x in [f, *f.ancestors])

    def tileset_edited(self, *, rules: bool = False, tiles: bool = True) -> None:
        """After a change to the open tileset: unsaved state, preview, tile list, lint and drawing follow.

        After a change to the open tileset: unsaved unless back to what is on disk, the preview and the tile
        list redrawn, lint (debounced), and the drawing follows when it is the tileset the editor draws with.
        """
        doc = self.tileset_doc
        doc.source.dirty = doc.touched()
        self.show_dirty()
        if tiles:
            self.rebuild_tile_list()
            self.show_tile_fields()
        if rules:
            self.rebuild_tile_rules()
        self.ts("ts-preview").update(preview_text(doc.data))
        self.show_json()
        self.tileset_changed()
        self.tileset_live()

    def tileset_live(self, doc: TilesetDoc | None = None) -> None:
        """The drawing tileset changed in memory: the painter, the placer and the tile pickers follow (0.2 s)."""
        if (doc or self.tileset_doc) is not self.drawing_doc():
            return
        if self._live_timer is not None:
            self._live_timer.stop()
        self._live_timer = self.set_timer(0.2, self.refresh_drawing_tileset)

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
        doc = self.tileset_doc if self.mode == "tileset" else None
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
        elif wid.startswith("tile-") and self.tile_sel in doc.tiles:
            changed = self._tile_change(trial, w, wid[5:])
        return changed

    def _tile_change(self, trial: dict, w: Input | Select, key: str) -> bool | None:
        """The selected tile's field `key` in `trial`: whether it changed, None while it isn't a value yet."""
        t = trial["tiles"][self.tile_sel]
        new = _tile_field_value(w, key)
        if new is _UNREAD:
            return None
        return self.set_key(t, key, new)

    def tile_rule_changed(self, row: RuleRow, w: Input | Select) -> None:
        """A default or object rule's tags, blocks, tile, glyph or fg.

        A default or object rule's tags, blocks, tile, glyph or fg (key by key, so untouched keys keep their
        place).
        """
        doc = self.tileset_doc if self.mode == "tileset" else None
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
        doc = self.tileset_doc
        key = "defaults" if row.kind == "default" else "objects"
        rules = doc.data.get(key)
        i, last = row.index, len(rules) - 1
        if b.has_class("rdel"):
            if i == last:
                return self.notify("The last rule is the catch-all: every entry needs one", severity="warning")
            doc.snapshot()
            del rules[i]
        else:
            j = i + (-1 if b.has_class("rup") else 1)
            if not 0 <= j <= last:
                return None
            if last in (i, j):
                return self.notify("The last rule stays the catch-all (no tags)", severity="warning")
            doc.snapshot()
            rules[i], rules[j] = rules[j], rules[i]
        self.tileset_edited(rules=True, tiles=False)
        return None

    def add_tile_rule(self, key: str) -> None:
        """+ rule: before the catch-all, asking for a tag to write, drawn like the catch-all until it is changed."""
        doc = self.tileset_doc if self.mode == "tileset" else None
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
            others = [d.data for d in self.tilesets if d is not doc and d.source.path.stem != "ascii"]
        return B.lint_tileset(doc.data, others)

    def tileset_changed(self, *, now: bool = False) -> None:
        """Lint the open tileset (debounced 0.2 s after an edit)."""
        return self.debounce("_ts_timer", self.show_tileset_problems, now=now)

    def show_tileset_problems(self) -> None:
        """The open tileset's lint into #problems, and its summary."""
        if self.mode != "tileset" or self.tileset_doc is None or not self.screen_stack:
            return
        try:
            box = self.main.query_one("#problems", Static)
        except NoMatches:
            return
        doc = self.tileset_doc
        errors, warnings = self.tileset_problems(doc)
        _put_problems(box, errors, warnings)
        if (sbox := self.stats_box()) is not None:
            sbox.update(self.tileset_summary(doc))

    def tileset_summary(self, doc: TilesetDoc) -> Text:
        """The tileset's summary: its tiles and the tiles the maps name that it lacks."""
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append("Tiles ", "bold").append(f"{len(doc.tiles)}\n")
        named = sorted(
            {
                e.get("tile")
                for m in self.maps
                for e in (m.data.get("legend") or {}).values()
                if isinstance(e, dict) and isinstance(e.get("tile"), str)
            }
            - set(doc.tiles)
        )
        t.append("Named by the maps, missing here ", "bold").append(", ".join(named) or "none", "" if named else "dim")
        if doc is self.drawing_doc():
            t.append("\n\nThe editor draws with this tileset: the painter and the placer show unsaved edits.", "dim")
        t.append(
            "\n\nDisplay only: no rule reads a tileset. The shipped dark, light and ascii can't be deleted.\n", "dim"
        )
        return t

    def apply_tileset_json(self) -> None:
        """Apply the JSON tab to the open tileset (one undo step)."""
        if (new := self.json_object("a tileset")) is None:
            return None
        doc = self.tileset_doc
        if new == doc.data:
            return self.notify("JSON applied (no change)")
        doc.snapshot()
        doc.restore(new)
        self.select_tileset(doc)
        self.tileset_edited(rules=True)
        self.notify("JSON applied")
        return None

    def action_tileset_undo(self) -> None:
        """ctrl+z on a tileset: undo."""
        if self.mode != "tileset":
            return None
        if not self.tileset_doc.step_back():
            return self.notify("Nothing to undo")
        self.after_tileset_step()
        return None

    def action_tileset_redo(self) -> None:
        """ctrl+y on a tileset: redo."""
        if self.mode != "tileset":
            return None
        if not self.tileset_doc.step_forward():
            return self.notify("Nothing to redo")
        self.after_tileset_step()
        return None

    def after_tileset_step(self) -> None:
        """After an undo or redo: unsaved state, form, JSON and lint follow."""
        doc = self.tileset_doc
        if self.tile_sel not in doc.tiles:
            self.tile_sel = next(iter(doc.tiles), None)
        doc.source.dirty = doc.touched()
        self.show_dirty()
        self.refresh_tileset_form()
        self.show_json()
        self.tileset_changed()
        self.tileset_live()

    # -- tiles: new, copy, rename, delete
    def maps_naming_tile(self, name: str) -> list[MapDoc]:
        """The maps whose legend names tile `name`."""
        return [
            m
            for m in self.maps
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
        doc = self.tileset_doc if self.mode == "tileset" else None
        if doc is None:
            return self.notify("Open a tileset to add a tile", severity="warning")

        def check(v: dict) -> str | None:
            return self.check_tile_name(v["name"], [doc])

        def done(v: dict | None) -> None:
            if not v:
                return
            name = v["name"]
            for d in self.tilesets if v["all"] else [doc]:
                if name in d.tiles or not isinstance(d.data.get("tiles"), dict):
                    continue
                floor = d.tiles.get(d.data.get("floor")) if isinstance(d.tiles.get(d.data.get("floor")), dict) else {}
                d.snapshot()
                d.data["tiles"][name] = {"glyph": "??", **{k: floor[k] for k in ("fg", "bg") if k in floor}}
                d.source.dirty = d.touched()
                self.tileset_live(d)
            self.tile_sel = name
            self.tileset_edited(rules=True)

        self.push_screen(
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
        doc, name = (self.tileset_doc, self.tile_sel) if self.mode == "tileset" else (None, None)
        if doc is None or name not in doc.tiles:
            return self.notify("Pick a tile to copy it", severity="warning")
        new = numbered(f"{name}_copy", lambda n: n in doc.tiles, "_")
        doc.snapshot()
        items = list(doc.data["tiles"].items())
        at = [n for n, _ in items].index(name) + 1
        items.insert(at, (new, copy.deepcopy(doc.tiles[name])))
        doc.data["tiles"] = dict(items)
        self.tile_sel = new
        self.tileset_edited(rules=True)
        return None

    def rename_tile(self) -> None:
        """Rename the selected tile in every tileset that has it, and in the maps that name it."""
        doc, old = (self.tileset_doc, self.tile_sel) if self.mode == "tileset" else (None, None)
        if doc is None or old not in doc.tiles:
            return self.notify("Pick a tile to rename it", severity="warning")
        holders = [d for d in self.tilesets if old in d.tiles]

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
                self.tileset_live(d)
            for m in self.maps_naming_tile(old):
                m.snapshot()
                for e in m.data["legend"].values():
                    if isinstance(e, dict) and e.get("tile") == old:
                        e["tile"] = new
                m.source.dirty = True
            self.tile_sel = new
            self.tileset_edited(rules=True)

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
            self.push_screen(ConfirmScreen(what, "Rename"), lambda yes: go(v["name"]) if yes else None)

        self.push_screen(
            RenameScreen(
                check, [Ask("name", label="new name", default=old)], heading=f"Rename the tile {old!r}", create="Rename"
            ),
            done,
        )
        return None

    def delete_tile(self) -> None:
        """Delete the selected tile, once confirmed (not the floor tile, nor one a default rule names)."""
        doc, name = (self.tileset_doc, self.tile_sel) if self.mode == "tileset" else (None, None)
        if doc is None or name not in doc.tiles:
            return self.notify("Pick a tile to delete it", severity="warning")
        if doc.data.get("floor") == name:
            return self.notify(f"{name!r} is {doc.name}'s floor tile: pick another floor first", severity="error")
        if rules := [
            i + 1 for i, r in enumerate(doc.data.get("defaults") or []) if isinstance(r, dict) and r.get("tile") == name
        ]:
            return self.notify(
                f"default rule {', '.join(map(str, rules))} of {doc.name} names {name!r}: change it first",
                severity="error",
            )
        maps = [m.name for m in self.maps_naming_tile(name)]

        def go() -> None:
            doc.snapshot()
            del doc.data["tiles"][name]
            self.tile_sel = next(iter(doc.tiles), None)
            self.tileset_edited(rules=True)

        self.confirm_delete(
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

    # -- tilesets: new, copy, delete
    def tileset_name_taken(self, name: str) -> bool:
        """Whether a tileset the editor holds has `name` (case-insensitive)."""
        return any(d.name.lower() == name.lower() for d in self.tilesets)

    def tileset_file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a tileset the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.tilesets)

    def new_tileset(self) -> None:
        """New tileset: a copy of the open one (else the first) under a new name, in `<slug>.json`."""
        base = (
            self.tileset_doc
            if self.mode == "tileset" and self.tileset_doc is not None
            else (self.tilesets[0] if self.tilesets else None)
        )
        if base is None:
            return self.notify("No tileset to start from (--tilesets)", severity="error")

        def check(v: dict) -> str | None:
            if not v["name"]:
                return "A tileset needs a name."
            if self.tileset_name_taken(v["name"]):
                return f"Another tileset is named {v['name']!r}."
            if self.tileset_file_taken(self.tilesets_root / f"{slug(v['name'])}.json"):
                return f"{slug(v['name'])}.json already exists."
            return None

        def done(v: dict | None) -> None:
            if v:
                self.add_tileset(base, v["name"], self.tilesets_root / f"{slug(v['name'])}.json")

        self.push_screen(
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
        src = self.tileset_doc if self.mode == "tileset" else None
        if src is None:
            return self.notify("Open a tileset to copy it", severity="warning")
        name = numbered(f"{src.name} copy", self.tileset_name_taken)
        stem = numbered(
            f"{slug(src.name)}_copy", lambda s: self.tileset_file_taken(self.tilesets_root / f"{s}.json"), "_"
        )
        self.add_tileset(src, name, self.tilesets_root / f"{stem}.json")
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
        self.tilesets.append(doc)
        doc.node = self.groups["tileset"].add_leaf(doc.label, data={"tileset": doc})
        self.groups["tileset"].expand()
        self.show_dirty()
        self.select_tileset(doc)
        tree = self.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def delete_tileset(self) -> None:
        """Delete the open tileset, once confirmed (not a shipped one)."""
        doc = self.tileset_doc if self.mode == "tileset" else None
        if doc is None:
            return self.notify("Open a tileset to delete it", severity="warning")
        if doc.source.path.stem in T.TILESETS:
            return self.notify(
                f"The shipped tilesets ({', '.join(T.TILESETS)}) can't be deleted: the fight screen "
                "and the editor pick them by theme",
                severity="error",
            )
        self.confirm_delete(
            f"Delete the tileset {doc.name!r} ({doc.source.rel})?", lambda: self.drop_doc(doc, self.tilesets)
        )
        return None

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
        if doc in (self.map, self.scenario, self.tileset_doc):
            if doc is self.scenario:
                self.scenario = None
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

    def select_object(self, doc: ObjectDoc) -> None:
        """Edit a common object in the middle panel."""
        self.owner = self.new_owner = None
        self.action, self.map, self.object = None, None, doc
        self.char = doc.obj
        self.mode, self.new_kind = "object", "object"
        self.main.query_one("#forms", ContentSwitcher).current = "form-object"
        self.show_matchup(on=False)
        for path, row in self.char_rows["object"].items():
            row.write(get_path(doc.obj, path))
        self.show_json()
        self.sub_title = f"object: {doc.name} ({doc.source.rel})"
        self.object_changed()

    def object_field_changed(self, row: FieldRow) -> None:
        """An object field changed: write it into the object (unsaved), then lint."""
        doc = self.object if self.mode == "object" else None
        if doc is None:
            return
        try:
            new = row.read()
        except ValueError:
            return
        path = row.f.path
        if new == row.canon(get_path(doc.obj, path)):
            return
        set_path(doc.obj, path, new)
        doc.source.dirty = True
        self.show_dirty()
        self.show_json()
        self.object_changed()

    def object_problems(self, doc: ObjectDoc) -> tuple[list, list]:
        """balance.lint_object() against the other objects' names, and a rename that scenarios still name."""
        others = [d.obj.get("name") for d in self.objects if d is not doc]
        errors, warnings = B.lint_object(doc.obj, others)
        if (
            not doc.new
            and doc.obj.get("name") != doc.orig_name
            and (users := self.scenarios_naming_object(doc.orig_name))
        ):
            warnings.append(
                f"renamed: {', '.join(users)} still {'names' if len(users) == 1 else 'name'} "
                f"{doc.orig_name!r} (their lint shows it)"
            )
        return errors, warnings

    def scenarios_naming_object(self, name: str) -> list[str]:
        """The scenarios the editor holds with an object or a `take` objective of that name (any case)."""
        key = str(name).lower()
        out = []
        for doc in self.scenarios:
            objs = doc.data.get("objectives") if isinstance(doc.data.get("objectives"), list) else []
            if any(str(e.get("name", "")).lower() == key for e in doc.entries("objects")) or any(
                isinstance(o, dict) and str(o.get("object", "")).lower() == key for o in objs
            ):
                out.append(doc.name)
        return out

    def object_changed(self) -> None:
        """The open object's lint into #problems, and its summary."""
        doc = self.object
        if self.mode != "object" or doc is None:
            return
        errors, warnings = self.object_problems(doc)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        self.main.query_one("#problems", Static).update(t)
        self.main.query_one("#info-object", Static).update(Text(object_words(doc.obj), "dim"))
        if (box := self.stats_box()) is not None:
            box.update(self.object_summary(doc))

    def object_summary(self, doc: ObjectDoc) -> Text:
        """The object's summary: what it does in a fight and who uses it."""
        o = doc.obj
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append("\nIn a fight\n", "bold").append(object_words(o) + "\n")
        users = self.scenarios_naming_object(doc.name)
        t.append("\nScenarios ", "bold").append(", ".join(users) or "none", "" if users else "dim")
        holders = [
            x.label
            for x in self.sheet_owners()
            if isinstance((x.source.data.get("starting_status") or {}).get("holding"), dict)
            and str(x.source.data["starting_status"]["holding"].get("name", "")).lower() == doc.name.lower()
        ]
        t.append("\nStarting with it ", "bold").append(", ".join(holders) or "nobody", "" if holders else "dim")
        t.append(
            "\n\nScenarios name objects by name: a rename or a delete shows in their lint. A sheet starting with "
            "it keeps its own copy.\n",
            "dim",
        )
        return t

    def apply_object_json(self) -> None:
        """Apply the JSON tab to the open object."""
        if (new := self.json_object("an object")) is None:
            return
        doc = self.object
        doc.obj.clear()
        doc.obj.update(new)
        doc.source.dirty = True
        self.show_dirty()
        self.select_object(doc)
        self.notify("JSON applied")

    def object_name_taken(self, name: str, doc: ObjectDoc | None = None) -> bool:
        """Whether another object than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and str(d.obj.get("name", "")).lower() == name.lower() for d in self.objects)

    def check_new_object(self, v: dict) -> str | None:
        """Why a new object's name or file won't do, or None."""
        if not v["name"]:
            return "An object needs a name."
        if self.object_name_taken(v["name"]):
            return f"Another object is named {v['name']!r}."
        return _new_file_problem(v, self.objects_root, lambda: self.object_sources, "weapons")

    def new_object(self) -> None:
        """New object: ask its name and file, then add it."""
        if not self.objects_root.is_dir():
            return self.notify("No objects folder (--objects)", severity="error")
        opts = [(s.rel, s.rel) for s in self.object_sources]
        here = (
            self.new_file
            if isinstance(self.new_file, Source) and self.new_file.kind == "objects"
            else (self.object.source if self.object is not None else None)
        )
        default = here.rel if here is not None else (opts[0][1] if opts else None)

        def done(v: dict | None) -> None:
            if not v:
                return
            if v.get("new_file"):
                rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
                src = Source("objects", self.objects_root / rel, {"objects": []}, trailing=True, rel=rel)
                self.object_sources.append(src)
            else:
                src = next(s for s in self.object_sources if s.rel == v["file"])
            self.add_object({"name": v["name"], "tags": []}, src)

        self.push_screen(
            NewObjectScreen(
                self.check_new_object,
                [
                    Ask("name", placeholder="what it is called (glass ashtray)"),
                    Ask("file", "select", "file", default, opts),
                    Ask("new_file", label="or a new file", placeholder="a new file of the folder (weapons.json)"),
                ],
            ),
            done,
        )
        return None

    def add_object(self, obj: dict, src: Source, after: ObjectDoc | None = None) -> None:
        """An object added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        lst = src.data.setdefault("objects", [])
        if after is not None and any(o is after.obj for o in lst):
            lst.insert(next(i for i, o in enumerate(lst) if o is after.obj) + 1, obj)
        else:
            lst.append(obj)
        src.dirty = True
        doc = ObjectDoc(src, obj, new=True)
        at = self.objects.index(after) + 1 if after is not None and after in self.objects else len(self.objects)
        self.objects.insert(at, doc)
        self.tree_pane.fill_objects()
        self.groups["object"].expand()
        self.show_dirty()
        self.select_object(doc)
        tree = self.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def copy_object(self) -> None:
        """The open object as "<name> copy" (numbered when taken), right after it in its file."""
        src = self.object if self.mode == "object" else None
        if src is None:
            return self.notify("Open an object to copy it", severity="warning")
        obj = copy.deepcopy(src.obj)
        obj["name"] = numbered(f"{src.name} copy", self.object_name_taken)
        self.add_object(obj, src.source, after=src)
        return None

    def delete_object(self) -> None:
        """Delete the open object, once confirmed (the scenarios naming it are listed)."""
        doc = self.object if self.mode == "object" else None
        if doc is None:
            return self.notify("Open an object to delete it", severity="warning")
        users = self.scenarios_naming_object(doc.name)
        self.confirm_delete(
            f"Delete the object {doc.name!r} from {doc.source.rel}?" + self.used_by(users, "it"),
            lambda: self.drop_object(doc),
        )
        return None

    def drop_object(self, doc: ObjectDoc) -> None:
        """Drop object `doc`: out of its file's list, the tree and every picker; its file is rewritten on ctrl+s."""
        if doc not in self.objects:
            return
        self.objects.remove(doc)
        doc.deleted = True
        self.trash.append(doc)
        lst = doc.source.data.get("objects")
        if isinstance(lst, list):
            lst[:] = [o for o in lst if o is not doc.obj]
        doc.source.dirty = True
        if doc.node is not None:
            doc.node.remove()
            doc.node = None
        if self.object is doc:
            self.object = None
            self.clear_panel()
        self.show_dirty()

    # ------------------------------------------------------------------ actions
    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button of the editor: New, Copy, Delete, Apply, and the map, scenario and tileset forms' buttons."""
        bid = ev.button.id
        press = {
            "apply": self.apply_json,
            "ts-newtile": self.new_tile,
            "ts-copytile": self.copy_tile,
            "ts-renametile": self.rename_tile,
            "ts-deltile": self.delete_tile,
        }.get(bid)
        if press is not None:
            press()
        elif bid in ("ts-adddefault", "ts-addobject"):
            self.add_tile_rule("defaults" if bid == "ts-adddefault" else "objects")
        elif (rr := self.rule_row_of(ev.button)) is not None:
            self.tile_rule_button(rr, ev.button)

    def unique_id(self, o: Owner, base: str) -> str:
        """`base`, or `base_2`, `base_3`... the first id the owner's actions (or the common ones) don't use."""
        taken = {a.get("id") for a in (self.common_actions() if o.scope == "common" else o.actions)}
        if base not in taken:
            return base
        n = 2
        while f"{base}_{n}" in taken:
            n += 1
        return f"{base}_{n}"

    def insert(self, o: Owner, a: dict) -> None:
        """Add action `a` to `o`, in the tree, unsaved, and open it."""
        o.actions.append(a)
        self.tree_pane.fill_owner(o, a)
        self.mark_dirty(o)
        self.select(o, a)

    def target_kind(self) -> str:
        """What New, Copy and Delete act on.

        What New, Copy and Delete act on: the kind of the node last highlighted in the tree (a group node too),
        else of the open form (design decision 3): action, fighter, creature, object, map, scenario, tileset or
        tile (a tile, while the tileset form's tile list has the focus).
        """
        if self.mode == "tileset" and self.tile_focus():
            return "tile"
        return self.new_kind or MODE_KIND.get(self.mode, "action")

    def dispatch(self, verb: str) -> bool:
        """New / Copy / Delete on what target_kind() names; False for actions (the caller's own branch)."""
        kind = self.target_kind()
        if kind == "action":
            return False
        where = AREA_OF_KIND.get(kind)
        fn = getattr(attrgetter(where)(self) if where else self, f"{verb}_{kind}", None)
        if fn is None:
            self.notify(f"{verb.capitalize()} doesn't work on a {kind}", severity="warning")
        else:
            fn()
        return True

    def action_new(self) -> None:
        """New (ctrl+n): a record of the highlighted kind."""
        if not self.dispatch("new"):
            self.new_action()

    def action_copy(self) -> None:
        """Copy: the highlighted kind of record, else the open action as `<id>_copy`."""
        if self.dispatch("copy"):
            return
        if self.action is None:
            return
        a = copy.deepcopy(self.action)
        a["id"] = self.unique_id(self.owner, f"{a.get('id', 'action')}_copy")
        self.insert(self.owner, a)

    def action_delete(self) -> None:
        """Delete: the highlighted kind of record, else the open action."""
        if not self.dispatch("delete"):
            self.delete_action()

    def confirm_delete(self, question: str, go: Callable[[], None]) -> None:
        """Every delete asks first, and says it happens on save."""
        self.push_screen(
            ConfirmScreen(f"{question} (Nothing is deleted until ctrl+s.)", "Delete"), lambda yes: go() if yes else None
        )

    def new_action(self) -> None:
        """A new action for the highlighted owner (in the highlighted category)."""
        o = self.new_owner or self.owner
        if o is None:
            return self.notify("Highlight a file, creature or fighter first", severity="warning")
        a = copy.deepcopy(NEW_ACTION)
        a["id"] = self.unique_id(o, a["id"])
        if self.new_category:  # New from a category node (or next to an action): same category
            a["category"] = self.new_category
        if o.scope == "creature" and R.creature_type(o.creature) == "beast":
            a.update(attack="AGI", damage_stat="STR", name="new move")
        self.insert(o, a)
        return None

    def delete_action(self) -> None:
        """Delete the open action, once confirmed."""
        if self.action is None:
            return
        o, a = self.owner, self.action

        def done() -> None:
            o.actions[:] = [x for x in o.actions if x is not a]
            self.mark_dirty(o)
            self.action = None
            nxt = sorted_actions(o.actions)[0] if o.actions else None
            self.tree_pane.fill_owner(o, nxt)
            if nxt is not None:
                self.select(o, nxt)
            else:
                self.main.query_one("#stats", Static).update("")
                self.main.query_one("#problems", Static).update("")

        self.confirm_delete(f"Delete {a.get('id')!r} from {o.label}?", done)

    def apply_json(self) -> None:
        """Apply the JSON tab to the open record."""
        other = {
            "object": self.apply_object_json,
            "tileset": self.apply_tileset_json,
            "map": self.map_form.apply_map_json,
            "scenario": self.scenario_form.apply_scenario_json,
        }.get(self.mode)
        if other is not None:
            return other()
        if self.mode != "action":
            return self.apply_char_json()
        if self.action is None:
            return None
        if (new := self.json_object("an action")) is None:
            return None
        a = self.action
        a.clear()
        a.update(new)
        self.mark_dirty()
        self.tree_pane.fill_owner(self.owner, a)
        self.select(self.owner, a)
        self.notify("JSON applied")
        return None

    def apply_char_json(self) -> None:
        """Apply the JSON tab to the open character (its actions and status kept)."""
        if (new := self.json_object("a character")) is None:
            return
        c = self.char
        keep = {k: c[k] for k in ("actions", "current_status", "_path") if k in c}  # not shown, not replaced
        merged = {k: keep[k] if k in keep else new[k] for k in c if k in keep or k in new}
        merged.update({k: v for k, v in new.items() if k not in merged})
        c.clear()
        c.update(merged)
        self.owner.label = str(c.get("name") or "?")
        self.mark_dirty()
        self.select_char(self.owner)
        self.notify("JSON applied")

    def blocking_errors(self) -> list[str]:
        """Every error that blocks ctrl+s, by record."""
        out = self._owner_errors()
        for docs, lint in (
            (self.objects, self.object_problems),
            (self.tilesets, self.tileset_problems),
            (self.maps, self.map_form.map_problems),
            (self.scenarios, self.scenario_form.scenario_problems),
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
                errors, _ = self.char_problems(o)
                out += [f"{o.label}: {e}" for e in errors if not e.startswith("actions with errors")]
            for a in o.actions:
                errors, _ = self.problems(o, a)
                out += [f"{o.label}.{a.get('id')}: {e}" for e in errors]
        return out

    def action_save(self) -> None:
        """ctrl+s: write every changed file (removes the deleted ones), unless an error blocks it."""
        if errs := self.blocking_errors():
            more = f" (+{len(errs) - ERRORS_SHOWN} more)" if len(errs) > ERRORS_SHOWN else ""
            return self.notify(
                "Not saved, fix first:\n" + "\n".join(errs[:ERRORS_SHOWN]) + more, severity="error", timeout=8
            )
        saved = []
        for r in self.pending_deletes():
            self.remove_file(r)
            saved.append(f"{r.source.rel} (deleted)")
        sources = [*self.entry_sources(), *(o.source for o in self.owners if o.scope == "sheet")]
        self.trash.clear()
        for src in sources:
            if not src.dirty:
                continue
            self.save_source(src)
            src.dirty = False
            saved.append(src.rel)
        for o in self.owners:
            o.new = False
        self._save_docs(saved)
        if not saved:
            return self.notify("Nothing to save")
        R.forget_common()  # the engine rereads the folders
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
        for d in self.scenarios:
            if d.source.dirty:
                self.save_source(d.source)
                d.source.dirty, d.new, d.saved = False, False, copy.deepcopy(d.data)
                saved.append(d.source.rel)
        for d in self.tilesets:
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
        data = {k: v for k, v in src.data.items() if k != "_path"}
        o.orig_name = data.get("name", o.orig_name)
        return data

    def remove_file(self, r: Owner | MapDoc | ScenarioDoc | TilesetDoc) -> None:
        """ctrl+s on a deleted sheet, map, scenario or tileset: its file goes, and so do the caches that know it."""
        src = r.source
        src.path.unlink(missing_ok=True)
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


def pct(x: float | None) -> str:
    """A chance as a percentage ("-" for none)."""
    return "-" if x is None else f"{x:.0%}"


def render_stats(a: dict, rep: dict, grid: list[list[float]] | None, peer_list: list) -> Text:
    """The action's balance figures for the right panel."""
    t = Text()
    if rep.get("blocked"):
        t.append(f"Can't simulate: {rep['blocked']}\n", "bold yellow")
        if rep.get("builder_score") is not None:
            t.append(f"builder score {rep['builder_score']:.1f}\n")
        return t
    if rep["notes"]:
        t.append("Scenario: " + "; ".join(rep["notes"]) + "\n", "dim")
    if rep.get("speed") is not None and a.get("target", "opponent") != "self":
        t.append("Reach ", "bold").append("any distance" if rep["reach"] is None else f"from {rep['reach']} cells away")
        t.append(f" (speed {rep['speed']})\n", "dim")
    if rep["rolled"]:
        t.append("Hit ", "bold").append(pct(rep["hit"]))
        t.append("   Crit ", "bold").append(pct(rep["crit"]) + "\n")
    else:
        t.append("Automatic", "bold").append(f" (works {pct(rep['hit'])})\n")
    if rep["avg_damage"] or a.get("damage") or a.get("held_damage"):
        _stats_damage(t, rep)
    _stats_effects(t, rep)
    if grid:
        t.append("\nHit chance, every stat at (attacker rows / defender columns)\n", "bold")
        t.append("        def 3  def 5  def 7\n", "dim")
        for lv, row in zip((3, 5, 7), grid, strict=False):
            t.append(f"  att {lv}" + "".join(f"{pct(x):>7}" for x in row) + "\n")
    peers = [(p, r) for p, r in peer_list if not r.get("blocked")]
    if peers:
        _stats_peers(t, a, rep, peers)
    if v := B.verdicts(a, rep, peer_list):
        t.append("\nLook closer\n", "bold yellow")
        for x in v:
            t.append(f"  ! {x}\n", "yellow")
    t.append(
        "\nSingle-use figures: what an action sets up (pins, compulsions, conditions) is worth more than they show.\n",
        "dim",
    )
    return t


def _stats_damage(t: Text, rep: dict) -> None:
    """render_stats(): the damage, per stamina, and the uses to down a fresh defender."""
    t.append("Damage ", "bold").append(
        f"{rep['avg_damage']:.1f} per use, {rep['avg_damage_on_hit']:.1f} on a hit, max {rep['max_damage']}\n"
    )
    ps = rep["per_stamina"]
    t.append("Per stamina ", "bold").append("free (cost 0)" if ps is None else f"{ps:.2f}")
    if rep.get("builder_score") is not None:
        t.append(f"   builder score {rep['builder_score']:.1f}", "dim")
    t.append("\n")
    if rep.get("uses_to_down"):
        t.append(f"~{rep['uses_to_down']:.1f} uses to down a fresh defender; one use downs them {pct(rep['down'])}\n")


def _stats_effects(t: Text, rep: dict) -> None:
    """render_stats(): healing, stamina, the conditions and flags given, submission and compulsion."""
    if rep.get("avg_healed"):
        t.append("Heals ", "bold").append(f"{rep['avg_healed']:.1f} HP per use\n")
    if rep.get("avg_stamina_gained"):
        t.append("Stamina ", "bold").append(f"+{rep['avg_stamina_gained']:.1f} per use\n")
    for key, title in (("target_conditions", "Defender gets"), ("self_conditions", "Attacker gets")):
        if rep.get(key):
            t.append(f"{title} ", "bold").append(", ".join(f"{k} {pct(v)}" for k, v in sorted(rep[key].items())) + "\n")
    flags = {k: v for k, v in rep.get("flags", {}).items() if k not in ("knockdown", "defender down")}
    if flags:
        t.append("Also ", "bold").append(", ".join(f"{k} {pct(v)}" for k, v in sorted(flags.items())) + "\n")
    if sub := rep.get("submission"):
        t.append("Submission ", "bold").append(f"locks after {sub['lock_at']} hits, ~{sub['uses_to_lock']:.1f} uses\n")
    if cp := rep.get("compel"):
        t.append("Compel ", "bold").append(
            f"lands {pct(cp['chance'])}, shaken off {pct(cp['resist'])} per check, "
            f"~{cp['expected_turns']:.1f} turns obeyed\n"
        )


def _stats_peers(t: Text, a: dict, rep: dict, peers: list) -> None:
    """render_stats(): the common actions of the same category, same matchup, by damage per stamina."""
    t.append(f"\nCommon {a.get('category')} actions, same matchup\n", "bold")
    t.append(f"  {'action':<18}{'cost':>4}{'hit':>6}{'dmg':>6}{'/st':>6}  effect\n", "dim")
    rows = [(p.get("id", "?"), p.get("cost", 0), r) for p, r in peers] + [("> this one", a.get("cost", 0), rep)]
    rows.sort(key=lambda x: -(x[2].get("per_stamina") or 0))
    for name, cost, r in rows:
        ps = r.get("per_stamina")
        line = (
            f"  {name[:17]:<18}{cost:>4}{pct(r.get('hit')):>6}{r.get('avg_damage', 0):>6.1f}"
            f"{'-' if ps is None else f'{ps:.2f}':>6}  {B.main_effect(r)[:18]}\n"
        )
        t.append(line, "bold cyan" if name == "> this one" else "")


def render_rating(r: dict, c: dict, scope: str) -> Text:
    """The character's strength rating for the right panel."""
    t = Text()
    if r.get("error") == RT.FIXED_UNRATED:
        return t.append(f"Strength: {r['error']}\n", "yellow")
    if "error" in r:
        return t.append(f"Strength: the duels failed: {r['error']}\n", "bold red")
    edge = {"above": "  (beats every rung)", "below": "  (loses to every rung)"}.get(r["beyond"], "")
    t.append("Strength  ", "bold").append(f"level {r['level']}", "bold cyan")
    t.append(f"  ({r['low']}-{r['high']}){edge}\n", "dim")
    t.append(
        f"fights like every stat at {r['level']}: a stat sum of {r['stat_sum']} "
        f"({r['tier'] if ' ' in r['tier'] else 'the ' + r['tier'] + ' budget'})\n"
    )
    if scope == "sheet" and c.get("tier") in B.TIERS:
        own = B.TIERS[c["tier"]]
        diff = r["stat_sum"] - own
        style = "green" if abs(diff) <= TIER_SLACK else "yellow"
        t.append(f"its tier says {c['tier']} ({own}): ", "dim").append(
            "about right"
            if abs(diff) <= TIER_SLACK
            else f"plays {'stronger' if diff > 0 else 'weaker'} than that by {abs(diff)}",
            style,
        ).append("\n")
    t.append("\nWins against every stat at N\n", "bold")
    for lv, sc in sorted(r["rungs"].items()):
        t.append(f"  {lv:>2}  ").append("#" * round(sc * 20), "cyan").append(" " * (20 - round(sc * 20)))
        t.append(f" {sc:4.0%}\n")
    bd = r["breakdown"]
    t.append(f"\nAgainst every stat {RT.REFERENCE}\n", "bold")
    t.append(
        f"  won {bd['won']:.0%}, lost {bd['lost']:.0%}, drawn {bd['drawn']:.0%}; ~{bd['turns']:.0f} turns a fight\n"
    )
    t.append(f"  deals {bd['dealt_per_turn']:.1f} damage a turn, takes {bd['taken_per_turn']:.1f}\n")
    for key, title in (("wins_by", "wins by"), ("losses_by", "loses by")):
        if bd[key]:
            t.append(f"  {title}: " + ", ".join(f"{k} {v:.0%}" for k, v in bd[key].items()) + "\n")
    if bd["used"]:
        t.append("\nWhat it uses most\n", "bold")
        for aid, share in bd["used"][:8]:
            t.append(f"  {aid[:24]:<25}{share:4.0%}\n")
    picky = [
        a.get("id")
        for a in c.get("actions", [])
        if any((a.get("requires") or {}).get(k) for k in ("target_tags", "target_tags_any"))
    ]
    if picky:
        t.append(
            f"\nNot used here: {', '.join(map(str, picky))} (they need a defender tag the reference opponents "
            "don't have).\n",
            "yellow",
        )
    t.append(
        f"\n{r['duels']} duels a rung, fixed seeds, both sides played by the same simple AI: a relative measure, "
        "not how a person would play them. Unsaved common edits count; scene tags don't.\n",
        "dim",
    )
    return t


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--common", default=str(R.COMMON_PATH), help="common actions folder (or one file)")
    p.add_argument("--creatures", default=str(R.COMMON_CREATURES_PATH), help="common creatures folder (or one file)")
    p.add_argument("--fighters", default=str(FIGHTERS_PATH), help="folder of fighter sheets")
    p.add_argument("--objects", default=str(R.COMMON_OBJECTS_PATH), help="common objects folder (or one file)")
    p.add_argument(
        "--mirror",
        default=str(MIRROR_PATH),
        help="where common action files are also copied on save "
        "(common object files go to its sibling common_objects/)",
    )
    p.add_argument("--no-mirror", action="store_true", help="don't copy common action or object files anywhere")
    p.add_argument("--maps", default=str(R.MAPS_PATH), help="folder of map files (subfolders included)")
    p.add_argument("--scenarios", default=str(R.SCENARIOS_PATH), help="folder of scenario files (subfolders included)")
    p.add_argument("--tilesets", default=str(TILESETS_PATH), help="folder of tileset files the editor edits")
    p.add_argument(
        "--tiles",
        metavar="NAME|PATH",
        help=f"how the painter draws maps: a tileset of data/tiles/ ({', '.join(MV.TILESETS)}) or a file "
        "(default: dark or light, following the theme)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the editor (`editor --help`)."""
    p = parser()
    args = p.parse_args(argv)
    if args.tiles:
        try:
            MV.load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    R.COMMON_PATH = Path(args.common)
    R.COMMON_CREATURES_PATH = Path(args.creatures)
    R.COMMON_OBJECTS_PATH = Path(args.objects)
    EditorApp(
        Path(args.common),
        Path(args.creatures),
        Path(args.fighters),
        None if args.no_mirror else Path(args.mirror),
        Path(args.maps),
        tiles=args.tiles,
        scenarios=Path(args.scenarios),
        objects=Path(args.objects),
        tilesets=Path(args.tilesets),
    ).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
