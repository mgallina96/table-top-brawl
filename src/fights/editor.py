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
from fights.ui.editor_tiles import (  # re-exported: editor.TilesetForm, ...
    TILE_KEYS,
    RuleRow,
    TilesetForm,
    live,
    preview_text,
    tile_prompt,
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
FIGHT_SETTINGS = "fight.settings"  # a saved fight's settings in its folder (fight.SETTINGS; the editor reads it only)
RATING_JOBS = max(
    1, (os.cpu_count() or 2) - 1
)  # processes the strength rating plays its duels in (one core left for the screen)
OBJECT_TAGS = B.OBJECT_TAGS  # light, heavy, swingable, throwable, breakable, sharp, ranged
RANGE_KEYS = (*R.RANGES, "far")  # an object's range_mod: a to-hit change per distance
STAT_SPECS = list(R.STATS) + [f"{a}|{b}" for i, a in enumerate(R.STATS) for b in R.STATS[i + 1 :]]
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
PRUNE = ("requires", "submission.hold", "submission.pass_out", "compel.resist")  # dropped when emptied
GROUP_KIND = {
    "common": "action",
    "creature": "creature",
    "sheet": "fighter",
    "object": "object",
    "tileset": "tileset",
}  # a tree group node -> what New / Copy / Delete act on
KIND_OF_SCOPE = {"common": "action", "creature": "creature", "sheet": "fighter"}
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


@dataclass
class Field:
    """One field of a form: its dotted path, kind, label, help and choices."""

    path: str  # dotted path in the record ("requires.min_stat", "stats.STR")
    kind: str  # text id enum bool flag int dice stat multi conds minstat csv anygroups toggle holding
    label: str
    help: str
    choices: tuple = ()
    blank: bool = True  # enums: may be left empty (= field absent)
    section: str = ""
    default: object = None  # flag: the value when the field is absent
    rolled: bool = True  # conds: entries apply after a roll, so a min_margin means something


CONDS_HELP = (
    "One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how "
    "many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; "
    "for bleeding it sets that instance). List bleeding twice for two instances."
)
SECTIONS = [
    (
        "Basics",
        [
            Field(
                "id",
                "id",
                "id",
                "Unique snake_case id. On a sheet, an id equal to a common action replaces that "
                "common action for this character.",
            ),
            Field(
                "name", "text", "name", 'Short label, used in beats and in the turn summary ("tries: rugby tackle").'
            ),
            Field(
                "category",
                "enum",
                "category",
                "strike, grapple, movement, defense, dirty, improvised or recovery. "
                "Stances react to it: guarding absorbs strike/improvised/dirty, bracing absorbs grapple/movement "
                "(+3 defense, then consumed). Compulsions can ask for a category.",
                B.CATEGORIES,
                blank=False,
            ),
            Field(
                "target",
                "enum",
                "target",
                "opponent: aimed at someone (rolls attack vs defense unless auto). self: "
                "never rolls (except vs_clinchers) and needs no defender.",
                ("opponent", "self"),
                blank=False,
            ),
            Field(
                "description",
                "text",
                "description",
                "How this character does it, for the narrator (required for peculiar actions). Shown in the fight TUI.",
            ),
            Field(
                "narration",
                "text",
                "narration",
                "Optional: what the turn summary says about the move instead of "
                "description. No numbers, no game words like 'turn'.",
            ),
        ],
    ),
    (
        "Roll",
        [
            Field(
                "range", "multi", "range", "Distances at which an opponent action is usable (empty = any).", R.RANGES
            ),
            Field(
                "cost",
                "int",
                "cost",
                "Stamina paid up front, hit or miss (0-6 for new actions). Everyone regains "
                "+1 at the start of their turn (not while winded); at 0 stamina, -2 attack and defense.",
            ),
            Field("auto", "bool", "auto", "No roll: always succeeds (no crit)."),
            Field(
                "attack",
                "stat",
                "attack",
                "Attacker's stat: d10 + stat + to_hit + modifiers. 'A|B' uses the better of the two.",
                STAT_SPECS,
            ),
            Field(
                "defense",
                "stat",
                "defense",
                "Defender's stat: d10 + stat + modifiers. Ties go to the defender; a "
                "margin of 5+ is a crit (+2 damage and on_crit). AGI defense is 2 lower when cornered.",
                STAT_SPECS,
            ),
            Field(
                "to_hit",
                "int",
                "to_hit",
                "Attacker modifier, -3..3 for new actions. Each point is about 10% hit chance at even stats.",
            ),
        ],
    ),
    (
        "Damage and effects",
        [
            Field(
                "damage",
                "dice",
                "damage",
                "Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a crit.",
            ),
            Field(
                "damage_stat",
                "stat",
                "damage_stat",
                "Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, -1 at 2-3. A single stat.",
                R.STATS,
            ),
            Field(
                "on_hit",
                "conds",
                "on_hit",
                "Conditions on the defender when it lands. " + CONDS_HELP,
                tuple(R.CONDITIONS),
            ),
            Field(
                "on_crit",
                "conds",
                "on_crit",
                "Extra conditions on the defender on a crit (margin 5+). " + CONDS_HELP,
                tuple(R.CONDITIONS),
            ),
            Field(
                "set_range",
                "enum",
                "set_range",
                "Distance between attacker and defender after a hit. On the grid "
                "clinch <-> striking changes only the grip; apart from striking or clinch steps the attacker one "
                "cell out of reach; striking or clinch on an action usable from apart closes in from 2 cells away "
                "first (tackle).",
                R.RANGES,
            ),
            Field(
                "move",
                "enum",
                "move",
                "The action is the turn's movement on the grid. dash: up to twice the "
                "speed, zone of control applies (close_in: auto, no attack). disengage: rolled; on a hit up to the "
                "speed, free of the enemies next to them (back_off). Not with set_range or push.",
                R.MOVES,
            ),
            Field(
                "push",
                "int",
                "push",
                "On a hit the defender is pushed this many cells straight away from the "
                "attacker, stopping before a wall or someone else (shove: 1). Empty = no push.",
            ),
            Field(
                "drag",
                "int",
                "drag",
                "A clinch action: on a hit the attacker moves up to this many cells to the chosen "
                "cell and the defender follows into the cell behind, still clinched (drag: 2). Not with move, push or "
                "set_range. Empty = no drag.",
            ),
            Field(
                "charge",
                "bool",
                "charge",
                "+1 attack and +1 damage when this turn's move covered 2 or more cells in "
                "a straight line and ended next to the defender (tackle, lunge, ram).",
            ),
            Field(
                "remove_target_conditions",
                "multi",
                "remove from target",
                "On a hit the defender loses these. unconscious wakes them (dazed); compelled ends a compulsion.",
                tuple(R.CONDITIONS),
            ),
            Field(
                "disarm",
                "bool",
                "disarm",
                "On a hit the defender drops what they hold (pair with requires.target_holding).",
            ),
            Field(
                "heal",
                "dice",
                "heal",
                "Restores HP to the targeted character on a hit (an ally). Capped at max HP; "
                "a downed target pushed above 0 gets up but stays wounded. Keep it small (common help: 1d4).",
            ),
        ],
    ),
    (
        "Attacker",
        [
            Field(
                "self_conditions",
                "conds",
                "self_conditions",
                "Conditions on the attacker: always for self actions, on a hit for opponent actions. " + CONDS_HELP,
                tuple(R.CONDITIONS),
            ),
            Field(
                "on_miss_self",
                "conds",
                "on_miss_self",
                "Conditions on the attacker when it misses (the price of a wild swing). " + CONDS_HELP,
                tuple(R.CONDITIONS),
                rolled=False,
            ),
            Field(
                "remove_self_conditions",
                "multi",
                "remove from self",
                "Removed from the attacker on success (pinned also releases the pin).",
                tuple(R.CONDITIONS),
            ),
            Field("self_damage", "int", "self_damage", "The attacker loses this much HP (never below 1)."),
            Field(
                "stamina_gain",
                "int",
                "stamina_gain",
                "Self actions: regain this + END // 4 stamina. Leaves them off_balance if an opponent is in reach.",
            ),
            Field("allow_prone", "bool", "allow_prone", "Usable while on the ground (prone, down)."),
            Field("allow_pinned", "bool", "allow_pinned", "Usable while pinned."),
        ],
    ),
    (
        "Requirements",
        [
            Field(
                "requires.min_stat",
                "minstat",
                "min_stat",
                "The attacker needs at least these stats (empty = no "
                "gate). Use it for skilled moves (throw TEC 5, kick AGI 4, compel WIT 7).",
            ),
            Field(
                "requires.self_type",
                "multi",
                "self_type",
                "The attacker must be one of these creature types. A "
                "common action whose self_type excludes a character isn't in their pool at all.",
                R.CREATURE_TYPES,
            ),
            Field(
                "requires.target_type",
                "multi",
                "target_type",
                "The defender must be one of these creature types.",
                R.CREATURE_TYPES,
            ),
            Field(
                "requires.self_has",
                "multi",
                "self_has",
                "The attacker must have all of these conditions.",
                tuple(R.CONDITIONS),
            ),
            Field(
                "requires.self_not", "multi", "self_not", "The attacker must have none of these.", tuple(R.CONDITIONS)
            ),
            Field(
                "requires.target_has",
                "multi",
                "target_has",
                "The defender must have all of these (down: aim at "
                "someone at 0 HP; prone counts down and unconscious too).",
                tuple(R.CONDITIONS),
            ),
            Field(
                "requires.target_not",
                "multi",
                "target_not",
                "The defender must have none of these.",
                tuple(R.CONDITIONS),
            ),
            Field(
                "requires.target_has_any",
                "anygroups",
                "target_has_any",
                "The defender needs at least one group. "
                "Groups are separated by commas, conditions within a group joined with +: 'prone+dazed, unconscious'.",
            ),
            Field(
                "requires.self_tags",
                "csv",
                "self_tags",
                "The attacker must carry all of these tags (a fighter's or "
                "creature's `tags`: undead, armored, wolf...). Comma separated.",
            ),
            Field(
                "requires.self_tags_any",
                "anygroups",
                "self_tags_any",
                "The attacker needs at least one group of "
                "tags. Groups are separated by commas, tags within a group joined with +: 'undead+large, boss'.",
            ),
            Field(
                "requires.target_tags",
                "csv",
                "target_tags",
                "The defender must carry all of these tags. Comma separated.",
            ),
            Field(
                "requires.target_tags_any",
                "anygroups",
                "target_tags_any",
                "The defender needs at least one group of tags: 'undead+large, boss' = undead and large, or a boss.",
            ),
            Field(
                "requires.self_tags_not",
                "csv",
                "self_tags_not",
                "The attacker must carry none of these tags (a beast that won't bite its own: wolf). Comma separated.",
            ),
            Field(
                "requires.target_tags_not",
                "csv",
                "target_tags_not",
                "The defender must carry none of these tags "
                "(poison that does nothing to the undead: undead). Comma separated.",
            ),
            Field(
                "requires.env_tag",
                "text",
                "env_tag",
                "A scene tag that must be present (standard: wall, blinding; anything else must be passed with --env).",
            ),
            Field(
                "requires.self_near",
                "csv",
                "self_near",
                "Map feature tags (wall, exit, tree...): the attacker stands on "
                "or next to a cell with every one of them. Comma separated; warned when no shipped map has the tag.",
            ),
            Field(
                "requires.target_near",
                "csv",
                "target_near",
                "The same for the defender: next to every one of these features (wall_slam: wall).",
            ),
            Field(
                "requires.holding_tag",
                "enum",
                "holding_tag",
                "The attacker must hold an object with this tag.",
                OBJECT_TAGS,
            ),
            Field("requires.not_holding", "bool", "not_holding", "The attacker's hands must be empty."),
            Field("requires.clinched", "bool", "clinched", "The attacker must be in a clinch with someone."),
            Field("requires.not_clinched", "bool", "not_clinched", "The attacker must not be in a clinch."),
            Field(
                "requires.not_in_reach",
                "bool",
                "not_in_reach",
                "Nobody is within striking range or in a clinch with the attacker (flee).",
            ),
            Field(
                "requires.target_pinned_by_self",
                "bool",
                "target_pinned_by_self",
                "The defender must be pinned by the attacker (pair with submissions).",
            ),
            Field("requires.target_holding", "bool", "target_holding", "The defender must be holding something."),
            Field(
                "requires.target_pins_someone",
                "bool",
                "target_pins_someone",
                "The defender is holding someone down (pin or submission). Implied by interrupt.",
            ),
        ],
    ),
    (
        "Objects",
        [
            Field(
                "picks_up",
                "bool",
                "picks_up",
                "Self action that picks up an object from the ground pool (or a new scene object).",
            ),
            Field(
                "held_damage",
                "bool",
                "held_damage",
                "Damage comes from the held object (its own damage, else its "
                "requirements, else light 1d6 / heavy 1d10). Heavy + margin 3 dazes, sharp makes them bleed. Needs "
                "requires.holding_tag.",
            ),
            Field(
                "held_after",
                "enum",
                "held_after",
                "drop: thrown, leaves the hand hit or miss (one die step less). "
                "break_if_breakable: a breakable object breaks on a hit.",
                ("drop", "break_if_breakable"),
            ),
        ],
    ),
    (
        "Submission",
        [
            Field(
                "submission",
                "toggle",
                "submission",
                "A hold. Each hit adds 1 to the defender's progress; at lock_at "
                "they're locked (the hold's effects start, escaping is harder). Pair it with requires."
                "target_pinned_by_self. Left with every field empty it is `true` (a plain lock after 2 hits).",
            ),
            Field("submission.lock_at", "int", "lock_at", "Hits needed to lock it (default 2)."),
            Field(
                "submission.escape_penalty",
                "int",
                "escape_penalty",
                "To-hit penalty (0-6) on the defender's escape moves (any action that removes pinned) while locked.",
            ),
            Field(
                "submission.yield_check",
                "bool",
                "yield_check",
                "One nerve check (d10 + NRV vs 8) the moment the lock closes; a fail makes them want to yield.",
            ),
            Field(
                "submission.hold.stamina",
                "int",
                "hold: stamina",
                "Stamina the locked defender loses at the end of each of their turns.",
            ),
            Field(
                "submission.hold.damage",
                "dice",
                "hold: damage",
                "Damage the locked defender takes at the end of each of their turns (can down them).",
            ),
            Field(
                "submission.hold.conditions",
                "conds",
                "hold: conditions",
                "Conditions the locked defender gets at the end of each of their turns. " + CONDS_HELP,
                tuple(R.CONDITIONS),
                rolled=False,
            ),
            Field(
                "submission.pass_out.at",
                "int",
                "pass_out: at",
                "From this hit on (>= lock_at), each hit forces a "
                "check: d10 + check stat vs dc + (progress - at). A fail knocks them unconscious. Empty = no "
                "knockout.",
            ),
            Field(
                "submission.pass_out.turns",
                "int",
                "pass_out: turns",
                "How many of their own turns they stay unconscious (default 3).",
            ),
            Field(
                "submission.pass_out.check",
                "stat",
                "pass_out: check",
                "Stat for the pass-out check (default END).",
                R.STATS,
            ),
            Field("submission.pass_out.dc", "int", "pass_out: dc", "Difficulty of the pass-out check (default 10)."),
        ],
    ),
    (
        "Compel",
        [
            Field(
                "compel",
                "toggle",
                "compel",
                "A mind game for high-WIT characters (gate it with min_stat WIT 7, "
                "contest WIT vs NRV). On a hit the defender may only use the given kind of action on their next "
                "turns. Expensive: cost 2-4.",
            ),
            Field("compel.category", "multi", "category", "Categories the defender may use.", B.CATEGORIES),
            Field(
                "compel.actions",
                "csv",
                "actions",
                "Action ids the defender may use, comma separated (close_in, back_off).",
            ),
            Field(
                "compel.target",
                "enum",
                "target",
                "free: any target. actor: must go after the compeller "
                "(provoking). choose: the compeller names who, when acting (never the defender).",
                R.COMPEL_TARGETS,
            ),
            Field(
                "compel.turns",
                "int",
                "turns",
                "How many of the defender's turns it lasts (1-5, default 1). The first "
                "is always obeyed, so N turns give N-1 resist checks.",
            ),
            Field("compel.min_margin", "int", "min_margin", "Hit margin needed for it to take hold (default 0)."),
            Field(
                "compel.fallback",
                "enum",
                "fallback",
                "When nothing they're compelled to do is legal: free = act "
                "normally that turn (default), skip = lose the turn.",
                R.COMPEL_FALLBACKS,
            ),
            Field(
                "compel.resist.stat",
                "stat",
                "resist: stat",
                "End of each compelled turn but the last: d10 + this stat vs dc shakes it off (default NRV).",
                STAT_SPECS,
            ),
            Field(
                "compel.resist.dc",
                "int",
                "resist: dc",
                "Difficulty to shake it off (default 8). A low dc makes a long duration fair.",
            ),
            Field(
                "compel.broken_by_damage",
                "int",
                "broken_by_damage",
                "A hit of this much damage snaps them out of it (empty = never).",
            ),
        ],
    ),
    (
        "Interrupt",
        [
            Field(
                "interrupt",
                "toggle",
                "interrupt",
                "The defender is holding someone down (pin or submission): on a "
                "hit everyone they hold is released. Needs the held characters' sheets in the scene.",
            ),
            Field(
                "interrupt.range",
                "enum",
                "range",
                "Distance between the holder and each released character "
                "(default striking; clinch breaks the hold but keeps the grapple).",
                R.RANGES,
            ),
            Field("interrupt.min_margin", "int", "min_margin", "Hit margin needed to break the hold (default 0)."),
        ],
    ),
    (
        "Special",
        [
            Field(
                "flee",
                "bool",
                "flee",
                "On a hit the attacker gets away and leaves the fight. Opponent action, range "
                "[apart], requires.not_in_reach (AGI vs AGI, cost 2).",
            ),
            Field(
                "vs_clinchers",
                "bool",
                "vs_clinchers",
                "Self action that rolls attack vs defense against every "
                "opponent clinched with the attacker; it works only if it beats them all. Needs requires.clinched.",
            ),
        ],
    ),
]
FIELDS = [f for _, fs in SECTIONS for f in fs]

STAT_HELP = {
    "STR": "Strength: attack and damage of most blows and grapples (damage_stat adds (STR - 4) // 2), holding "
    "and escaping holds, heavy objects.",
    "AGI": "Agility: the usual defense against strikes and grabs, kicks, getting away; twice in the initiative "
    "formula.",
    "END": "Endurance: HP (18 + 2 x END) and stamina (10 + END), defense against body shots, staying conscious "
    "in a choke, catching breath.",
    "TEC": "Technique: trained strikes (jab, cross), throws, chokes and locks, disarming, shooting.",
    "WIT": "Wits: in the initiative formula; mind games (compel actions are gated on WIT 7).",
    "NRV": "Nerve: defense against taunts and fear, the nerve check below 30% HP (wanting to yield), shaking off "
    "compulsions.",
}
FIXED_HELP = (
    "Ticked: a fixture (a trap, a turret). Only its own actions (no common pool), never moves and is never "
    "moved, can't be grappled or compelled, no zone of control, no flanking, no nerve; it doesn't keep a "
    "fight going and isn't rated. Needs at least one own action."
)
STAT_FIELDS = [Field(f"stats.{k}", "int", k, STAT_HELP[k]) for k in R.STATS]
SHEET_SECTIONS = [
    (
        "Identity",
        [
            Field(
                "name",
                "text",
                "name",
                "The fighter's name. Names are identities in a fight (distance, pins, holds, "
                "compulsions), so two fighters in the same fight can't share one.",
            ),
            Field(
                "tier",
                "enum",
                "tier",
                "The builder's stat budget: frail 24, average 30, fit 33, trained 36, elite "
                "40 (the stats should sum to it). Compare with the strength rating on the right.",
                tuple(B.TIERS),
            ),
            Field(
                "style",
                "enum",
                "style",
                "How they fight (brawler, grappler, dodger, trickster, tank): the builder's "
                "budget, a note for the narrator, and how the AI plays them unless AI style says otherwise.",
                B.STYLES,
            ),
            Field(
                "creature_type",
                "enum",
                "creature_type",
                "humanoid (default), beast or construct. Beasts lose the common hand, object and speech moves.",
                R.CREATURE_TYPES,
            ),
            Field(
                "willing_to_yield",
                "flag",
                "willing to yield",
                "Unticked: never wants out, whatever the nerve check says (the low-HP check can't make them yield).",
                default=True,
            ),
            Field("fixed", "flag", "fixed", FIXED_HELP, default=False),
            Field(
                "tags",
                "csv",
                "tags",
                "Free snake_case words actions can ask for (requires.self_tags, target_tags, "
                "..._tags_any): undead, armored, cop, ... Comma separated.",
            ),
            Field(
                "side",
                "text",
                "side",
                "The team they start a fight on (any name: bar, cops, ...). Same side = "
                "allies for the AI; empty = on their own. The fight screen can change it for one fight.",
            ),
            Field(
                "lethality",
                "enum",
                "lethality",
                (
                    "How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, "
                    "down = stops once they're down (the default), dead = keeps going on the downed. "
                    "The fight screen can change it for one fight."
                ),
                R.LETHALITY,
            ),
            Field(
                "ai_style",
                "enum",
                "AI style",
                "How the AI plays them, when it should differ from the style: brawler "
                "(more damage, less care), grappler (holds and pins), dodger (defense, careful), trickster "
                "(conditions, compulsions), tank (defense, spends stamina freely). Blank = play the style; an unknown "
                "style plays neutral. Strength ratings ignore it.",
                R.STYLES,
            ),
            Field("notes", "text", "notes", "Free notes for the narrator."),
        ],
    ),
    ("Stats", STAT_FIELDS),
    (
        "Reasons",
        [
            Field(f"reasons.{k}", "text", k, f"Why their {k} is what it is (the builder asks for one per stat).")
            for k in R.STATS
        ],
    ),
    (
        "Initiative",
        [
            Field(
                "initiative",
                "int",
                "initiative",
                "Added to a d10 for the turn order. The builder sets "
                "(2 x AGI + WIT) // 3, adjusted by -2..+2 with a reason; empty = the formula.",
            ),
            Field("initiative_reason", "text", "initiative reason", "Why the initiative differs from the formula."),
        ],
    ),
    (
        "Movement",
        [
            Field(
                "speed",
                "int",
                "speed",
                (
                    "Cells covered in a free move before the action (a dash covers twice as many). "
                    "Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form."
                ),
            )
        ],
    ),
    (
        "Equipment",
        [
            Field(
                "starting_status.holding",
                "holding",
                "starting with",
                "An object in hand when the fight starts "
                "(from data/common/objects/), or nothing. A personal object written by the builder is kept as is.",
            )
        ],
    ),
]
CREATURE_SECTIONS = [
    (
        "Identity",
        [
            Field("id", "id", "id", "Unique snake_case id: what --creature and the roster's spawn use."),
            Field("name", "text", "name", "The name each spawned instance gets (Wolf, Wolf 2, ...)."),
            Field(
                "creature_type",
                "enum",
                "creature_type",
                "humanoid (default), beast or construct. Beasts lose the common hand, object and speech moves.",
                R.CREATURE_TYPES,
            ),
            Field("description", "text", "description", "What it is, for the narrator."),
            Field(
                "willing_to_yield",
                "flag",
                "willing to yield",
                "Unticked: never wants out (a pack animal that fights to the end).",
                default=True,
            ),
            Field("fixed", "flag", "fixed", FIXED_HELP, default=False),
            Field(
                "tags",
                "csv",
                "tags",
                "Free snake_case words actions can ask for (requires.self_tags, target_tags, "
                "..._tags_any); every spawned instance carries them: undead, pack, large, ... Comma separated.",
            ),
            Field(
                "side",
                "text",
                "side",
                "The team every spawned instance starts on. Empty = the instances of this "
                "creature stick together (one pack) and are against everyone else.",
            ),
            Field(
                "lethality",
                "enum",
                "lethality",
                (
                    "How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, "
                    "down = stops once they're down (the default), dead = keeps going on the downed. "
                    "The fight screen can change it for one fight."
                ),
                R.LETHALITY,
            ),
            Field("notes", "text", "notes", "Free notes."),
        ],
    ),
    ("Stats", [Field(f.path, f.kind, f.label, f.help) for f in STAT_FIELDS]),
    (
        "Overrides",
        [
            Field("hp", "int", "hp", "Max HP; empty = 18 + 2 x END, like the character builder."),
            Field("stamina", "int", "stamina", "Max stamina; empty = 10 + END."),
            Field("initiative", "int", "initiative", "Turn-order bonus; empty = (2 x AGI + WIT) // 3."),
            Field(
                "speed",
                "int",
                "speed",
                (
                    "Cells covered in a free move before the action (a dash covers twice as many). "
                    "Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form."
                ),
            ),
        ],
    ),
]
OBJECT_SECTIONS = [
    (
        "Object",
        [
            Field(
                "name",
                "text",
                "name",
                "What it is called: in the narrator's words, the fight's ground list and a "
                "scenario's objects (by name, any case). Two objects can't share a name.",
            ),
            Field(
                "tags",
                "csv",
                "tags",
                "What it is, comma separated: light (one hand, quick), heavy (two hands, slow, "
                "dazes on a big hit), swingable (a club), throwable, breakable (breaks on a hit), sharp (makes them "
                "bleed), ranged (shot, not swung). Actions ask for them (requires.holding_tag).",
            ),
            Field(
                "requires",
                "minstat",
                "requires",
                "Stats needed to pick it up at all (empty = anyone): a hard gate, an engine block for a heavy thing.",
            ),
            Field(
                "damage",
                "dice",
                "damage",
                "Its own dice when swung (d4 to d12); thrown it is one die step lower. "
                "Empty: from its highest requirement (up to 1: 1d4, 3: 1d6, 5: 1d8, more: 1d10), else its tags "
                "(heavy 1d10, else 1d6).",
            ),
            Field(
                "damage_stat",
                "stat",
                "damage_stat",
                "The stat whose bonus, (stat - 4) // 2, it adds instead of the action's; 'A|B' for the better of two.",
                tuple(STAT_SPECS),
            ),
            Field("bleeds", "bool", "bleeds", "Ticked: a hit makes the target bleed (sharp objects always do)."),
            Field(
                "range_mod",
                "rangemod",
                "range_mod",
                "A ranged object's to-hit change by distance, -10..3: apart, "
                "striking, clinch, and far for 6 cells or more; empty = none.",
            ),
        ],
    )
]
OBJECT_FIELDS = [f for _, fs in OBJECT_SECTIONS for f in fs]
FORMS = {"action": SECTIONS, "sheet": SHEET_SECTIONS, "creature": CREATURE_SECTIONS, "object": OBJECT_SECTIONS}
for _sections in FORMS.values():
    for _title, _fs in _sections:
        for _f in _fs:
            _f.section = _title


# --------------------------------------------------------------------------- dict paths


def get_path(a: dict, path: str) -> object:
    """The value at a dotted path of `a` (None when a part is missing; `submission: true` reads as {})."""
    cur = a
    for p in path.split("."):
        if cur is True:  # submission: true
            cur = {}
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def set_path(a: dict, path: str, value: object) -> None:
    """Set (value not None) or remove a dotted path, creating and pruning the dicts on the way."""
    parts = path.split(".")
    if value is None:
        chain = [a]
        for p in parts[:-1]:
            nxt = chain[-1].get(p) if isinstance(chain[-1], dict) else None
            if not isinstance(nxt, dict):
                return
            chain.append(nxt)
        chain[-1].pop(parts[-1], None)
        for i in range(len(parts) - 1, 0, -1):  # prune emptied parents
            sub = ".".join(parts[:i])
            if chain[i]:
                break
            if sub in PRUNE:
                chain[i - 1].pop(parts[i - 1], None)
            elif sub == "submission":
                chain[i - 1]["submission"] = True
        return
    cur = a
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


# --------------------------------------------------------------------------- widgets


class FieldRow(Vertical):
    """One field of the form: a label and the widget(s) for its kind, with read/write in action terms."""

    def __init__(self, f: Field, form: str = "action") -> None:
        """Set up the row for field `f` of the `form` record (action, sheet, creature or object)."""
        super().__init__(classes=f"fieldrow kind-{f.kind}")
        self.f = f
        self.form = form  # action | sheet | creature: which record it edits
        self.custom = None  # holding: a personal object that isn't a common one, offered as is
        self.tooltip = f.help

    def compose(self) -> ComposeResult:
        """The label and the widget(s) for the field's kind."""
        f = self.f
        with Horizontal(classes="line"):
            yield Label(f.label, classes="flabel")
            if f.kind in ("bool", "toggle", "flag"):
                yield Tick("", compact=True, tooltip=f.help)
            elif f.kind == "holding":
                yield Select(holding_options(self.templates()), compact=True, tooltip=f.help, prompt="nothing")
            elif f.kind in ("text", "id", "dice", "csv", "anygroups"):
                ph = {
                    "dice": "none (e.g. 1d6)",
                    "csv": "none (e.g. back_off, flee)",
                    "anygroups": "none (e.g. prone+dazed, unconscious)",
                }.get(f.kind, "none")
                yield Input(placeholder=ph, compact=True, tooltip=f.help)
            elif f.kind == "int":
                yield Input(placeholder="none", type="integer", compact=True, tooltip=f.help, classes="small")
            elif f.kind in ("enum", "stat"):
                yield Select(
                    [(c, c) for c in f.choices], allow_blank=f.blank, compact=True, tooltip=f.help, prompt="none"
                )
            elif f.kind == "minstat":
                for s in R.STATS:
                    yield Input(
                        placeholder=s,
                        type="integer",
                        compact=True,
                        classes="small stat",
                        name=s,
                        tooltip=f"{s} needed (empty = any)",
                    )
            elif f.kind == "rangemod":
                for r in RANGE_KEYS:
                    yield Input(
                        placeholder=r,
                        type="integer",
                        compact=True,
                        classes="small range",
                        name=r,
                        tooltip=f"to-hit {r} (empty = no change)",
                    )
            elif f.kind == "multi":
                with Grid(classes="ticks"):
                    for c in f.choices:
                        yield Tick(c, compact=True, name=c, tooltip=f.help)
            elif f.kind == "conds":
                yield CondList(f.choices, rolled=f.rolled)

    def templates(self) -> list:
        """The common objects a holding field offers: the editor's in memory (unsaved edits too)."""
        objects = getattr(self.app, "object_templates", None)
        return objects() if objects is not None else R.common_objects()

    # -- the value, in the action's terms (None = field absent)
    def read(self) -> object:
        """The field's value in the record's terms (None: the field is absent)."""
        f, k = self.f, self.f.kind
        if k in ("bool", "toggle", "flag", "holding", "multi", "conds"):
            return self._read_choice(f, k)
        if k in ("enum", "stat"):
            s = self.query_one(Select)
            return None if s.is_blank() else s.value
        if k in ("minstat", "rangemod"):
            out = {i.name: int(i.value) for i in self.query(Input) if i.value.strip()}
            return out or None
        raw = self.query_one(Input).value
        return self._read_text(k, raw)

    def _read_choice(self, f: Field, k: str) -> object:
        """read() of a ticked or picked kind: bool, toggle, flag, holding, multi, conds."""
        if k in ("bool", "toggle"):
            return True if self.query_one(Checkbox).value else None
        if k == "flag":
            return self.query_one(Checkbox).value
        if k == "holding":
            s = self.query_one(Select)
            if s.is_blank():
                return None
            return copy.deepcopy(self.custom) if s.value == CUSTOM else common_object(s.value, self.templates())
        if k == "multi":
            on = {t.name for t in self.query(Tick) if t.value}
            return [c for c in f.choices if c in on] or None
        return self.query_one(CondList).value()

    @staticmethod
    def _read_text(k: str, raw: str) -> object:
        """read() of a typed kind: the Input's text `raw` as an int, a list, groups, or the text itself."""
        if k == "int":
            return int(raw) if raw.strip() else None  # ValueError on "-": not a value yet
        if k == "csv":
            return [x.strip() for x in raw.split(",") if x.strip()] or None
        if k == "anygroups":
            groups = []
            for g in raw.split(","):
                parts = [p.strip() for p in g.split("+") if p.strip()]
                if parts:
                    groups.append(parts[0] if len(parts) == 1 else parts)
            return groups or None
        return raw if raw.strip() else None

    def write(self, v: object) -> None:
        """Show value `v` (None: the field is absent) in the field's widgets."""
        f, k = self.f, self.f.kind
        if k in ("bool", "toggle"):
            self.query_one(Checkbox).value = bool(v)
        elif k == "flag":
            self.query_one(Checkbox).value = bool(f.default if v is None else v)
        elif k == "holding":
            self._write_holding(v)
        elif k == "multi":
            vals = [v] if isinstance(v, str) else list(v or [])
            for t in self.query(Tick):
                t.value = t.name in vals
        elif k == "conds":
            self.query_one(CondList).set_value(v)
        elif k in ("enum", "stat"):
            self._write_choice(f, v)
        elif k in ("minstat", "rangemod"):
            for i in self.query(Input):
                i.value = str((v or {}).get(i.name, ""))
        elif k == "csv":
            self.query_one(Input).value = ", ".join(v or [])
        elif k == "anygroups":
            self.query_one(Input).value = ", ".join(g if isinstance(g, str) else "+".join(g) for g in v or [])
        else:
            self.query_one(Input).value = "" if v is None else str(v)

    def _write_holding(self, v: dict | None) -> None:
        """write() of a holding field: a common object, a personal one, or none."""
        s = self.query_one(Select)
        self.custom = None
        if v is None:
            s.set_options(holding_options(self.templates()))
            s.clear()
        elif v == common_object(v.get("name", ""), self.templates()):
            s.set_options(holding_options(self.templates()))
            s.value = v["name"]
        else:  # a personal object: keep it as an option of its own
            self.custom = copy.deepcopy(v)
            s.set_options([*holding_options(self.templates()), (f"{v.get('name', '?')} (own object)", CUSTOM)])
            s.value = CUSTOM

    def _write_choice(self, f: Field, v: object) -> None:
        """write() of an enum or stat field."""
        s = self.query_one(Select)
        if v is None:
            if f.blank:
                s.clear()
            return
        if v not in f.choices:  # keep an unusual value (a three-way stat spec) instead of losing it
            s.set_options([(c, c) for c in f.choices] + [(str(v), v)])
        s.value = v

    def canon(self, v: object) -> object:
        """What the widget reads back after write(v): equal to read() means nothing changed."""
        k = self.f.kind
        if k == "flag":
            return bool(self.f.default if v is None else v)
        if v is None:
            return None
        if k in ("minstat", "rangemod"):
            return dict(v) or None if isinstance(v, dict) else v
        if k in ("bool", "toggle"):
            return True if v else None
        return self._canon_list(k, v)

    def _canon_list(self, k: str, v: object) -> object:
        """canon() of a value that isn't None, for the kinds after bool and toggle."""
        if k == "multi":
            vals = [v] if isinstance(v, str) else list(v)
            return [c for c in self.f.choices if c in vals] or None
        if k == "conds":
            out = []
            for e in v:
                out.append(e["cond"] if isinstance(e, dict) and set(e) == {"cond"} else e)
            return out or None
        if k == "anygroups":
            return [g[0] if isinstance(g, list) and len(g) == 1 else g for g in v] or None
        if k in ("text", "id", "dice"):
            return v if str(v).strip() else None
        return v


class ConfirmScreen(ModalScreen[bool]):
    """A yes / cancel question: dismissed with True for yes."""

    CSS = """
    ConfirmScreen { align: center middle; }
    #box { width: 64; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
    #box Horizontal { height: 3; margin-top: 1; }
    #box Button { margin-right: 2; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "no", "Cancel")]

    def __init__(self, question: str, yes: str = "Yes") -> None:
        """Set up the dialog: the `question` and the label of its yes button."""
        super().__init__()
        self.question, self.yes = question, yes

    def compose(self) -> ComposeResult:
        """The question and its two buttons."""
        with Vertical(id="box"):
            yield Static(self.question)
            with Horizontal():
                yield Button(self.yes, id="yes", variant="error")
                yield Button("Cancel", id="no")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button: True for yes, False for cancel."""
        self.dismiss(ev.button.id == "yes")

    def action_no(self) -> None:
        """Esc: cancel (False)."""
        self.dismiss(result=False)


# --------------------------------------------------------------------------- files


@dataclass
class Source:
    """A JSON file holding actions: a common actions file, a creatures file or a fighter sheet."""

    kind: str  # common | creatures | sheet | map | scenario
    path: Path
    data: dict
    indent: int = 2
    newline: str = "\n"
    trailing: bool = False
    dirty: bool = False
    rel: str = ""  # path relative to its folder (common files: also the mirror's)
    layout: str = (
        "json"  # maps and scenarios: compact (rows, legend entries, a scenario's entries one per line) or json
    )

    @classmethod
    def read(cls, kind: str, path: Path, rel: str = "") -> Source:
        """A JSON file, read raw: its data, indent, newline style and final newline."""
        raw = path.read_bytes().decode("utf-8")
        m = re.match(r"\{\r?\n( +)", raw)
        return cls(
            kind,
            path,
            json.loads(raw),
            len(m.group(1)) if m else 2,
            "\r\n" if "\r\n" in raw else "\n",
            raw.endswith("\n"),
            rel=rel or path.name,
        )

    @classmethod
    def read_map(cls, path: Path, rel: str = "") -> Source:
        """A map file, with the layout it was written in (compact when the compact writer gives back its text)."""
        src = cls.read("map", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == map_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    @classmethod
    def read_scenario(cls, path: Path, rel: str = "") -> Source:
        """A scenario file, with the layout it was written in.

        Compact when scenario_json_compact() gives back its text.
        """
        src = cls.read("scenario", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == scenario_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    @classmethod
    def read_tileset(cls, path: Path, rel: str = "") -> Source:
        """A tileset file, with the layout it was written in.

        Compact when tileset_json_compact() gives back its text.
        """
        src = cls.read("tileset", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == tileset_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    def text(self, data: dict | None = None) -> str:
        """The file's text for `data` (default its own), in its layout, indent and newline style."""
        data = self.data if data is None else data
        if self.kind == "tileset" and self.layout == "compact":
            t = tileset_json_compact(data, self.indent)
        elif self.kind == "map" and self.layout == "compact":
            t = map_json_compact(data, self.indent)
        elif self.kind == "scenario" and self.layout == "compact":
            t = scenario_json_compact(data, self.indent)
        else:
            t = json.dumps(data, indent=self.indent, ensure_ascii=False)
        t += "\n" if self.trailing else ""
        return t.replace("\n", self.newline)


@dataclass
class Owner:
    """Whoever an action list belongs to: the common pool (one file of it), a creature template, a sheet."""

    source: Source
    actions: list  # the very list inside source.data
    scope: str  # common | creature | sheet
    label: str
    creature: dict | None = None
    nodes: dict = field(default_factory=dict)
    orig_name: str = ""
    new: bool = False  # not on disk yet (New / Copy): a sheet's file is written on ctrl+s
    deleted: bool = False  # Delete: out of the tree and every list; its file or entry goes on ctrl+s

    @property
    def key(self) -> str:
        """A stable key for the matchup lists: `sheet:<path>`, `creature:<file>#<id>`, `common:<path>`."""
        if self.scope == "creature":
            return f"creature:{self.source.path}#{self.creature.get('id')}"
        return f"{self.scope}:{self.source.path}"

    def record(self) -> dict | None:
        """What the character form edits: the creature template, or the whole sheet."""
        return self.creature if self.scope == "creature" else self.source.data if self.scope == "sheet" else None


CUSTOM = "__own_object__"


def holding_options(objects: list[dict] | None = None) -> list:
    """The holding field's options: the common objects (or `objects`) by name."""
    return [(o["name"], o["name"]) for o in (R.common_objects() if objects is None else objects)]


def common_object(name: str, objects: list[dict] | None = None) -> dict | None:
    """A copy of the common object (or of `objects`) named `name`, or None."""
    o = next((o for o in (R.common_objects() if objects is None else objects) if o.get("name") == name), None)
    return copy.deepcopy(o) if o else None


@dataclass
class ObjectDoc:
    """A common object being edited: the very dict inside its Source's `objects` list, and the Source (the file)."""

    source: Source
    obj: dict
    new: bool = False  # added by New / Copy: its file is rewritten on ctrl+s
    deleted: bool = False
    node: object = None
    orig_name: str = ""
    in_file = True  # an entry of a file's list, not a file of its own (whole_file())

    def __post_init__(self) -> None:
        """Remember the name the object was loaded with."""
        self.orig_name = self.orig_name or str(self.obj.get("name", ""))

    @property
    def name(self) -> str:
        """The object's name ("?" when it has none)."""
        n = self.obj.get("name")
        return n if isinstance(n, str) and n.strip() else "?"

    @property
    def label(self) -> str:
        """What the tree shows: the object's name."""
        return self.name


def load_objects(root: Path | None) -> tuple[list[ObjectDoc], list[Source], list[str]]:
    """Every common object under `root` (R.data_files()), read raw: a Source per file and an ObjectDoc per entry.

    A file that isn't an object with an `objects` list is skipped (its relative path in the third list).
    """
    if root is None or not Path(root).exists():
        return [], [], []
    root = Path(root)
    docs, sources, skipped = [], [], []
    for f in R.data_files(root):
        rel = f.relative_to(root).as_posix() if root.is_dir() else f.name
        try:
            src = Source.read("objects", f, rel)
        except OSError, ValueError:
            skipped.append(rel)
            continue
        if not isinstance(src.data, dict) or not isinstance(src.data.get("objects"), list):
            skipped.append(rel)
            continue
        sources.append(src)
        docs += [ObjectDoc(src, o) for o in src.data["objects"] if isinstance(o, dict)]
    return docs, sources, skipped


def sorted_actions(actions: list) -> list:
    """Display order in the tree (the files keep theirs): by category, then id."""
    return sorted(actions, key=lambda a: (str(a.get("category") or "?"), str(a.get("id") or "")))


def numbered(base: str, taken: Callable[[str], bool], sep: str = " ") -> str:
    """`base`, or `base<sep>2`, `base<sep>3`... the first that `taken()` refuses."""
    if not taken(base):
        return base
    n = 2
    while taken(f"{base}{sep}{n}"):
        n += 1
    return f"{base}{sep}{n}"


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


def whole_file(r: object) -> bool:
    """A record that is a file of its own (a sheet, a map, a scenario, a tileset), not an entry of a list."""
    return not (isinstance(r, Owner) and r.scope != "sheet") and not getattr(r, "in_file", False)


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file (no half-written file on a crash)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    Path(tmp).replace(path)


def load_owners(common: Path, creatures: Path, fighters: Path | None) -> list[Owner]:
    """Every action list, with what it belongs to (see Owner), in tree order."""
    owners = []
    for f in R.data_files(common):
        src = Source.read("common", f, f.relative_to(common).as_posix() if common.is_dir() else f.name)
        owners.append(Owner(src, src.data.setdefault("actions", []), "common", src.rel))
    for f in R.data_files(creatures):
        src = Source.read("creatures", f, f.relative_to(creatures).as_posix() if creatures.is_dir() else f.name)
        for t in src.data.get("creatures", []):
            owners.append(Owner(src, t.setdefault("actions", []), "creature", t.get("name", t.get("id", "?")), t))
    if fighters and fighters.is_dir():
        for f in sorted(fighters.glob("*.json")):
            try:
                src = Source.read("sheet", f)
            except OSError, ValueError:
                continue
            if isinstance(src.data, dict) and isinstance(src.data.get("actions"), list):
                owners.append(Owner(src, src.data["actions"], "sheet", src.data.get("name", f.stem)))
    for o in owners:
        o.orig_name = o.label
    return owners


# --------------------------------------------------------------------------- maps

MAX_SIDE = 120  # widest / tallest map the form makes
MIN_WALLED = 3  # narrowest / shortest map with walls around
EXITS_SHOWN = 8  # exits the map summary lists by cell
XY = 2  # a cell: [x, y]
ZONE = 4  # a zone: [x1, y1, x2, y2]
ERRORS_SHOWN = 3  # blocking errors a refused save lists
TIER_SLACK = 2  # a rated stat sum this close to the tier's budget is about right
PAINTER_HELP = (
    "Arrows / hjkl move the cursor, H J K L pan, z overview, c recentre. Space, Enter or a click paint "
    "the selected glyph; r fill, o outline, - line: press at one corner, move, press again (Esc drops "
    "it); e takes the glyph under the cursor; ctrl+z / ctrl+y undo and redo."
)
UNDO_MAX = 100  # strokes, resizes and legend changes kept for ctrl+z
NEW_GLYPHS = "#CDTPBW+=*" + "ABEFGHIJKLMNOQRSUVXYZ"  # what Add offers first, in order
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
FLOOR = {"name": "the floor", "tags": []}
DOOR = {"name": "the door", "tags": ["exit"]}


def map_json_compact(data: dict, indent: int = 2) -> str:
    """A map as arena.json is written: the rows one per line, each legend entry on one line, other keys inline."""
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    parts = []
    for k, v in data.items():
        if k == "rows" and isinstance(v, list) and v:
            body = ",\n".join(f"{pad * 2}{dump(r)}" for r in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        elif k == "legend" and isinstance(v, dict) and v:
            body = ",\n".join(f"{pad * 2}{dump(g)}: {dump(e)}" for g, e in v.items())
            parts.append(f"{pad}{dump(k)}: {{\n{body}\n{pad}}}")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"


def slug(name: str) -> str:
    """A file stem from a map name: "Back Alley" -> back_alley."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "map"


def new_map_data(name: str, w: int, h: int, *, walls: bool) -> dict:
    """A fresh map: walled (a `#` border, a `D` door in the middle of the bottom row, `.` inside) or all floor."""
    if not walls:
        return {"name": name, "rows": ["." * w for _ in range(h)], "legend": {".": dict(FLOOR)}}
    rows = ["#" * w] + ["#" + "." * (w - 2) + "#" for _ in range(h - 2)] + ["#" * w]
    rows[-1] = rows[-1][: w // 2] + "D" + rows[-1][w // 2 + 1 :]
    return {
        "name": name,
        "rows": rows,
        "legend": {"#": copy.deepcopy(WALL), ".": dict(FLOOR), "D": copy.deepcopy(DOOR)},
    }


def rect_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """Every cell of the rectangle with corners `a` and `b`."""
    return [
        (x, y) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1) for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1)
    ]


def outline_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """The cells of the rectangle's border, corners `a` and `b`."""
    x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
    return [c for c in rect_cells(a, b) if c[0] in (x0, x1) or c[1] in (y0, y1)]


def line_cells(a: tuple[int, int], b: tuple[int, int]) -> list:
    """The cells from a to b: straight or diagonal when they line up, else Bresenham's line."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x1 > x0 else -1), (1 if y1 > y0 else -1)
    err, out = dx + dy, []
    while True:
        out.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return out
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


SHAPES = {"fill": rect_cells, "outline": outline_cells, "line": line_cells}
TOOL_KEYS = {"fill": "r", "outline": "o", "line": "-"}


def paint_rows(rows: list, cells: Iterable[tuple[int, int]], glyph: str) -> list:
    """The rows with `glyph` on every cell of `cells` on the map (strings replaced, never ragged)."""
    out = [list(r) for r in rows]
    for x, y in cells:
        if 0 <= y < len(out) and 0 <= x < len(out[y]):
            out[y][x] = glyph
    return ["".join(r) for r in out]


def resize_rows(rows: list, w: int, h: int) -> list:
    """Grown with floor on the right and at the bottom, or cropped there."""
    out = [(r + "." * w)[:w] for r in rows[:h]]
    return out + ["." * w] * (h - len(out))


def map_size(data: dict) -> tuple | None:
    """(width, height) of a map whose rows are a non-empty list of strings of one length, else None."""
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(r, str) for r in rows):
        return None
    if len({len(r) for r in rows}) != 1 or not rows[0]:
        return None
    return len(rows[0]), len(rows)


def paint_grid(data: dict) -> dict | None:
    """The grid to draw a map being edited with, or None when its rows or legend can't make one.

    (Fix it in the JSON tab.)
    """
    if map_size(data) is None or not isinstance(data.get("legend"), dict):
        return None
    try:
        return R.grid_of({**data, "name": str(data.get("name"))})
    except KeyError, TypeError, AttributeError:
        return None


class _SourceDoc:
    """What every edited file shares: its data is its Source's, its name the record's or the file's stem."""

    @property
    def data(self) -> dict:
        return self.source.data

    @property
    def name(self) -> str:
        n = self.data.get("name")
        return n if isinstance(n, str) and n.strip() else self.source.path.stem


class _WholeDocUndo(_SourceDoc):
    """Undo stacks of whole-record snapshots against `saved`, the record as on disk (ScenarioDoc, TilesetDoc)."""

    def touched(self) -> bool:
        return self.new or self.data != self.saved

    def snapshot(self) -> None:
        self.undo.append(copy.deepcopy(self.data))
        del self.undo[:-UNDO_MAX]
        self.redo.clear()

    def restore(self, st: dict) -> None:
        self.data.clear()
        self.data.update(copy.deepcopy(st))

    def step_back(self) -> bool:
        if not self.undo:
            return False
        self.redo.append(copy.deepcopy(self.data))
        self.restore(self.undo.pop())
        return True

    def step_forward(self) -> bool:
        if not self.redo:
            return False
        self.undo.append(copy.deepcopy(self.data))
        self.restore(self.redo.pop())
        return True


@dataclass
class MapDoc(_SourceDoc):
    """A map file being edited: its Source and the undo stacks of (rows, legend) snapshots.

    A map file being edited: its Source (the data is the file's, not the engine's grid) and the undo stacks of
    (rows, legend) snapshots.
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    @property
    def label(self) -> str:
        """The tree label: the name, plus the path for a map in a subfolder."""
        return self.name + (f" ({self.source.rel})" if "/" in self.source.rel else "")

    def state(self) -> tuple:
        """What an undo step keeps: copies of the rows and the legend."""
        return copy.deepcopy(self.data.get("rows")), copy.deepcopy(self.data.get("legend"))

    def restore(self, st: tuple) -> None:
        """Put back the rows and legend of an undo step (None: the key is removed)."""
        for key, v in zip(("rows", "legend"), st, strict=False):
            if v is None:
                self.data.pop(key, None)
            else:
                self.data[key] = v

    def snapshot(self) -> None:
        """Before a stroke, a resize or a legend change: what ctrl+z goes back to."""
        self.undo.append(self.state())
        del self.undo[:-UNDO_MAX]
        self.redo.clear()

    def step_back(self) -> bool:
        """Undo (ctrl+z): False when there is nothing to undo."""
        if not self.undo:
            return False
        self.redo.append(self.state())
        self.restore(self.undo.pop())
        return True

    def step_forward(self) -> bool:
        """Redo (ctrl+y): False when there is nothing to redo."""
        if not self.redo:
            return False
        self.undo.append(self.state())
        self.restore(self.redo.pop())
        return True

    def paint(self, cells: Iterable[tuple[int, int]], glyph: str) -> bool:
        """Put `glyph` on `cells` (one undo step); False when nothing changed."""
        rows = self.data["rows"]
        new = paint_rows(rows, cells, glyph)
        if new == rows:
            return False
        self.snapshot()
        self.data["rows"] = new
        return True


def load_maps(root: Path | None) -> tuple[list[MapDoc], list[str]]:
    """Every map file R.map_catalog() lists under `root`, read raw, and the files skipped.

    Every map file R.map_catalog() lists under `root`, read raw (a file the engine rejects is still opened when
    it is a JSON object; its lint shows why), and the files skipped because they aren't one.
    """
    return _load_docs(root, lambda r: (Path(entry["path"]) for entry in R.map_catalog(r)), Source.read_map, MapDoc)


def _load_docs(
    root: Path | None,
    files: Callable[[Path], Iterable[Path]],
    read: Callable[[Path, str], Source],
    make: Callable[[Source], object],
) -> tuple[list, list[str]]:
    """The documents `make` builds from `files(root)`, and the files skipped (load_maps(), load_scenarios()).

    The documents `make` builds from each of `files(root)` that `read` reads as a JSON object, and the files
    skipped because they aren't one (load_maps(), load_scenarios()).
    """
    if root is None or not Path(root).exists():
        return [], []
    root = Path(root)
    docs, skipped = [], []
    for f in files(root):
        rel = f.relative_to(root).as_posix() if root.is_dir() else f.name
        try:
            src = read(f, rel)
        except OSError, ValueError:
            skipped.append(rel)
            continue
        if not isinstance(src.data, dict):
            skipped.append(rel)
            continue
        docs.append(make(src))
    return docs, skipped


class FittedMap(MV.MapView):
    """A MapView whose window fits its content size and whose cursor stays put when it loses the focus.

    A MapView whose window fits its own content size (refitted on resize) and whose cursor stays where it was when
    it loses the focus: the map painter and the scenario placer. Subclasses set `grid` and draw in draw().
    """

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the map with its own viewport, redrawn by draw()."""
        super().__init__(*args, **kw)
        self.window = MV.Viewport()
        self.redraw = self.draw

    def draw(self) -> None:
        """Draw the map (each subclass draws its own)."""

    def fit(self) -> None:
        """Fit the window to the content size and keep the cursor in view (once laid out)."""
        if self.grid is None:
            return None
        size = self.content_size
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.call_after_refresh(self.refit)
        self.window.fit(self.grid, max(1, size.width // 2), max(1, size.height))
        self.reveal(self.cursor)
        return None

    def refit(self) -> None:
        """Fit and redraw, once the map has a size and a grid."""
        if self.grid is not None and self.content_size.width and self.content_size.height:
            self.fit()
            self.draw()

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: fit the window again and redraw."""
        self.fit()
        self.draw()

    def on_blur(self) -> None:  # the cursor stays where it was (MapView drops it)
        """The focus leaves the map: the overview closes, the cursor stays."""
        self.overview = False
        self.draw()


class MapPainter(FittedMap):
    """The map being edited, through a window that follows the cursor.

    The map being edited, through a window that follows the cursor (MapView's keys: arrows/hjkl, H J K L pan,
    PgUp/PgDn, the wheel, z overview, c recentre). Every cell is a cursor cell. Space, Enter or a click paint the
    selected glyph; r, o and - fill, outline and draw a line from an anchor (first press) to the cursor (second
    press), Esc drops the anchor; e takes the glyph under the cursor. The owner sets `stroke(cells)` (apply a
    paint), `picked(glyph)` (eyedropper) and `moved()` (the cursor or the tool changed).
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("space", "paint", "Paint"),
        Binding("enter", "pick", "Paint", show=False),
        Binding("escape", "clear", "Drop anchor", show=False),
        Binding("r", "tool('fill')", "Fill"),
        Binding("o", "tool('outline')", "Outline"),
        Binding("minus", "tool('line')", "Line"),
        Binding("e", "eyedrop", "Pick glyph"),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the painter: the floor glyph, no anchor or tool, and callbacks that do nothing yet."""
        super().__init__(*args, **kw)
        self.data: dict | None = None
        self.glyph = "."
        self.anchor: tuple | None = None
        self.tool: str | None = None
        self.stroke = lambda _cells: None
        self.picked = lambda _glyph: None
        self.moved = lambda: None
        self.pick = lambda cell: self.stroke([cell])
        self.clear = self.cancel

    def show(self, data: dict | None) -> None:
        """Draw `data` (a new map, or its rows or legend changed): the grid is rebuilt and the window refitted."""
        self.data = data
        self.grid = None if data is None else paint_grid(data)
        if self.grid is None:
            self.shade, self.anchor, self.tool = set(), None, None
        else:
            self.shade = set(self.grid["cells"])
            if self.cursor is not None and self.cursor not in self.shade:
                self.cursor = (min(self.cursor[0], self.grid["w"] - 1), min(self.cursor[1], self.grid["h"] - 1))
            if self.anchor not in self.shade:
                self.anchor = self.tool = None
            self.fit()
        self.draw()

    def preview(self) -> list:
        """The cells the pending shape would paint (from the anchor to the cursor)."""
        if self.anchor is None or self.tool is None or self.cursor is None:
            return []
        return SHAPES[self.tool](self.anchor, self.cursor)

    def draw(self) -> None:
        """Draw the map, the pending shape, the anchor and the cursor (or the overview)."""
        if self.grid is None:
            self.update(Text("The rows or the legend are broken: fix them in the JSON tab to paint.", "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(
                self.grid,
                (),
                window=self.window,
                cursor=self.ov_cursor,
                cols=size.width or None,
                rows=size.height or None,
                glyph_rows=self.data["rows"],
                tileset=self.app.tileset,
            )
            self.update(t)
        else:
            self.update(
                MV.map_text(
                    self.grid,
                    (),
                    shade=set(self.preview()),
                    cursor=self.cursor,
                    anchor=self.anchor,
                    window=self.window,
                    rows=self.data["rows"],
                    tileset=self.app.tileset,
                )
            )
        self.moved()

    def action_paint(self) -> None:
        """Space: paint the selected glyph on the cursor's cell."""
        if self.grid is not None and self.cursor is not None and not self.overview:
            self.stroke([self.cursor])

    def action_tool(self, kind: str) -> None:
        """First press: the anchor; the second press of the same key applies the shape to the cursor."""
        if self.grid is None or self.cursor is None or self.overview:
            return None
        if self.anchor is None or self.tool != kind:
            self.anchor, self.tool = self.cursor, kind
            return self.draw()
        cells = SHAPES[kind](self.anchor, self.cursor)
        self.anchor = self.tool = None
        self.stroke(cells)
        self.draw()
        return None

    def cancel(self) -> None:
        """Drop the anchor and the tool (Esc)."""
        self.anchor = self.tool = None
        self.draw()

    def action_eyedrop(self) -> None:
        """`e`: take the glyph under the cursor."""
        if self.grid is None or self.cursor is None:
            return
        x, y = self.cursor
        self.glyph = self.data["rows"][y][x]
        self.picked(self.glyph)
        self.draw()


class MapForm(Vertical):
    """The map form; ctrl+z / ctrl+y work from any of its fields."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "app.map_undo", "Undo"),
        Binding("ctrl+y", "app.map_redo", "Redo"),
    ]


SIGHT_CHOICES = [("opaque", "opaque"), ("see-through", "clear")]  # a legend entry's `opaque` (unset: as blocks)
SIGHT_OF = {True: "opaque", False: "clear"}
COVER_CHOICES = [("low cover", 1), ("high cover", 2)]  # a legend entry's `cover` (unset: none)


def default_tile(tileset: dict, glyph: str, e: dict) -> str:
    """The tile a legend entry gets from the tileset's defaults (its tags and blocks; `.` the floor's)."""
    tags = e.get("tags") if isinstance(e.get("tags"), list) else []
    return MV.tile_name(
        tileset,
        {"tags": [t for t in tags if isinstance(t, str)], "blocks": e.get("blocks") is True},
        floor=glyph == ".",
    )


def resolved_tile(tileset: dict, glyph: str, e: dict) -> tuple[str, str]:
    """(the tile an entry is drawn with, how: "named", "default", or "named 'x' isn't in the tileset")."""
    own = e.get("tile")
    if isinstance(own, str) and own in tileset["tiles"]:
        return own, "named"
    how = f"'{own}' isn't in the {tileset['name']} tileset, its default" if isinstance(own, str) else "default"
    return default_tile(tileset, glyph, e), how


def tile_options(tileset: dict, own: object) -> list:
    """The tile picker's options: every tile of the tileset (a named tile it lacks too, marked)."""
    opts = [(t, t) for t in tileset["tiles"]]
    if isinstance(own, str) and own not in tileset["tiles"]:
        opts.append((f"{own} (not in {tileset['name']})", own))
    return opts


class LegendRow(Horizontal):
    """One legend entry's row, bound to a map and a glyph (the key it edits).

    One legend entry: glyph, more… (effects, spent name, light: LegendDetailScreen), name, tags, cost, sight,
    cover, blocks, hidden, tile, remove. Bound to a map and a glyph (the key it edits).
    """

    def __init__(self, doc: MapDoc, glyph: str, tileset: dict | None = None) -> None:
        """Set up the row for legend entry `glyph` of map `doc`, drawn with `tileset`."""
        super().__init__(classes="legendrow")
        self.doc, self.glyph, self.gone = doc, glyph, False
        self.tileset = MV.load_tileset(tileset)
        e = doc.data["legend"][glyph]
        tags = e.get("tags")
        self.g = Input(
            glyph,
            max_length=1,
            compact=True,
            classes="glyph",
            tooltip="the glyph in the rows: one character no other entry uses (its cells follow)",
        )
        self.name_in = Input(
            str(e.get("name", "")),
            placeholder="name",
            compact=True,
            classes="lname",
            tooltip="what the narrator calls it (the bar, the door)",
        )
        self.tags_in = Input(
            ", ".join(map(str, tags)) if isinstance(tags, list) else "",
            placeholder="tags",
            compact=True,
            classes="ltags",
            tooltip="feature tags, comma separated: wall, exit, tree... (self_near / target_near)",
        )
        cost = e.get("cost")
        self.cost_in = Input(
            str(cost) if cost is not None else "",
            placeholder="cost",
            type="integer",
            compact=True,
            classes="lcost",
            tooltip="cost: steps it takes to enter (empty = 1: floor); on a "
            "blocking cell it makes it crossable (a table, the bar)",
        )
        op = e.get("opaque")
        self.opaque = Select(
            SIGHT_CHOICES,
            value=Select.NULL if op is None else SIGHT_OF[bool(op)],
            prompt="sight: as blocks",
            compact=True,
            classes="lopaque",
            tooltip="opaque: blocks line of sight (unset: when it blocks); a window blocks but is "
            "see-through, a crowd lets you pass but is opaque",
        )
        cov = e.get("cover")
        self.cover = Select(
            COVER_CHOICES,
            value=cov if cov in (1, 2) else Select.NULL,
            prompt="no cover",
            compact=True,
            classes="lcover",
            tooltip="cover: a defender next to it adds it to their defense against a throw or a "
            "shot over it from 2 or more cells away (low 1: a table, a bench; high 2: the "
            "bar, a dumpster). It never hides anyone; on an opaque cell it never applies",
        )
        self.blocks = Tick(
            "blocks",
            bool(e.get("blocks")),
            compact=True,
            tooltip="nobody can stand on or pass it (a wall, the bar); with a cost it can be crossed",
        )
        self.hidden = Tick(
            "hidden",
            bool(e.get("hidden")),
            compact=True,
            tooltip="a trap: drawn and named as floor in a fight until one of its effects goes off "
            "on the cell (it must look like floor: no blocks, cost, opaque or cover)",
        )
        own = e.get("tile")
        self.tile = Select(
            tile_options(self.tileset, own),
            value=own if isinstance(own, str) else Select.NULL,
            prompt=self.default_prompt(),
            compact=True,
            classes="ltile",
            tooltip="how it is drawn (display only): a tile of the tileset, or the default its tags pick",
        )

        self.more = Button(more_label(e), classes="lmore", compact=True, tooltip=more_tooltip(e))

    def default_prompt(self) -> str:
        """The tile picker's prompt: the tile the entry gets by default."""
        e = self.doc.data["legend"].get(self.glyph)
        return f"(default: {default_tile(self.tileset, self.glyph, e if isinstance(e, dict) else {})})"

    def compose(self) -> ComposeResult:
        """The row's widgets in order."""
        yield self.g
        yield self.more
        yield self.name_in
        yield self.tags_in
        yield self.cost_in
        yield self.opaque
        yield self.cover
        yield self.blocks
        yield self.hidden
        yield self.tile
        yield Button("x", classes="ldel", compact=True, tooltip="remove this entry (its cells become floor)")


def more_label(e: dict) -> str:
    """The legend row's button to its effects and light: "effects (2)", "light", or "more…"."""
    n = len(e.get("effects")) if isinstance(e.get("effects"), list) else 0
    return f"effects ({n})" if n else "light" if e.get("light") else "more…"


def more_tooltip(e: dict) -> str:
    """The more… button's tooltip: the entry's terrain words and light."""
    words = terrain_words(e)
    light = f"light {e['light']}" + (f" {e['light_color']}" if e.get("light_color") else "") if e.get("light") else ""
    return "; ".join(x for x in (words, light) if x) or "effects (a trap, a hazard), the name once spent, a light"


HIDDEN_RULE = "a hidden entry must look like floor (no blocks, cost or opaque)"  # schema.LegendEntry's message
HIDDEN_COVER = "a hidden entry must look like floor (no cover)"  # ... and its cover's


def terrain_words(e: dict) -> str:
    """A legend entry's terrain in one line for the summary (empty when it has none).

    A legend entry's terrain in one line for the summary: cost (slow, or crossable on a blocking cell), sight,
    and each effect ("enter: AGI 6 or prone"); "" when it has none.
    """
    out = []
    cost = e.get("cost")
    if isinstance(cost, int) and not isinstance(cost, bool):
        out.append(f"crossable, cost {cost}" if e.get("blocks") else f"slow, cost {cost}")
    if e.get("opaque") is True and not e.get("blocks"):
        out.append("blocks sight")
    elif e.get("opaque") is False and e.get("blocks"):
        out.append("see-through")
    if e.get("cover") in (1, 2):
        out.append({1: "low cover", 2: "high cover"}[e["cover"]])
    for x in e.get("effects", []) if isinstance(e.get("effects"), list) else []:
        if not isinstance(x, dict):
            continue
        what = [
            c if isinstance(c, str) else str(c.get("cond"))
            for c in x.get("conditions", [])
            if isinstance(c, (str, dict))
        ]
        what += [f"{x['damage']} damage"] if x.get("damage") else []
        chk = x.get("check") if isinstance(x.get("check"), dict) else None
        body = (f"{chk.get('stat')} {chk.get('dc')} or " if chk else "") + ", ".join(map(str, what))
        out.append(
            f"{x.get('when')}{' once' if x.get('once') is True else ''}: {body}"
            + (f" ({x['text']})" if isinstance(x.get("text"), str) else "")
        )
    if e.get("hidden") is True:
        out.append("hidden" + (f", then {e['spent_name']}" if isinstance(e.get("spent_name"), str) else ""))
    return "; ".join(out)


def _stop_and_create(screen: NewMapScreen | NewScenarioScreen, ev: Input.Submitted) -> None:
    """Enter in a New dialog's field: create (NewMapScreen, NewScenarioScreen)."""
    ev.stop()
    screen.create()


class NewMapScreen(ModalScreen[dict | None]):
    """New map: a name, a size and whether to put walls around.

    `check(name, w, h, walls)` returns why it is refused (None: fine).
    """

    CSS = """
    NewMapScreen { align: center middle; }
    #newmap { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #newmap Horizontal { height: auto; margin-top: 1; }
    #newmap Input.small { width: 10; margin-right: 2; }
    #newmap Button { margin-right: 2; }
    #newmap-error { color: $error; height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, check: Callable[..., str | None]) -> None:
        """Set up the dialog; `check(name, w, h, walls=)` says why a choice is refused."""
        super().__init__()
        self.check = check

    def compose(self) -> ComposeResult:
        """Name, width, height, walls and the buttons."""
        with Vertical(id="newmap"):
            yield Static("New map (written on ctrl+s)")
            yield Input(placeholder="name", id="newmap-name")
            with Horizontal():
                yield Input("20", placeholder="width", type="integer", id="newmap-w", classes="small")
                yield Input("15", placeholder="height", type="integer", id="newmap-h", classes="small")
                yield Tick("walls around", value=True, id="newmap-walls")
            yield Static("", id="newmap-error")
            with Horizontal():
                yield Button("Create", id="newmap-create", variant="primary")
                yield Button("Cancel", id="newmap-cancel")

    def create(self) -> None:
        """Create: the new map's name, size and walls, unless `check` refuses them."""
        name = self.query_one("#newmap-name", Input).value.strip()
        try:
            w, h = (int(self.query_one(f"#newmap-{k}", Input).value) for k in ("w", "h"))
        except ValueError:
            w = h = 0
        walls = self.query_one("#newmap-walls", Tick).value
        if why := self.check(name, w, h, walls=walls):
            self.query_one("#newmap-error", Static).update(why)
            return
        self.dismiss({"name": name, "w": w, "h": h, "walls": walls})

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Create or Cancel."""
        ev.stop()
        self.create() if ev.button.id == "newmap-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in a field: create."""
        _stop_and_create(self, ev)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """Keep the field's change inside the dialog."""
        ev.stop()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """Keep the tick's change inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


# --------------------------------------------------------------------------- scenarios

SCENARIO_LISTS = ("fighters", "slots", "objects")  # the entry lists, in the entry list's order
SCENARIO_COMPACT = (*SCENARIO_LISTS, "objectives", "waves")  # lists written an entry per line
KIND_WORD = {
    "fighters": "Preset",
    "slots": "Slot",
    "objects": "Object",
    "objectives": "Objective",
    "waves": "Wave",
    "wave_fighters": "Wave",
}
NO_OBJECTIVES = "No objectives: every side wins by being the last one standing (+ objective adds one)"
ENTRIES_W = 44  # the entry list's width beside the placer (#entries-box)
STACK_ENTRIES = 10  # rows the entry list needs under a placer that shows a whole map
WAVE_BG = "on #4a2e5a"  # the selected wave's fighters on the placer
SCENARIO_HELP = (
    "Arrows / hjkl move the cursor, H J K L pan, v overview. f adds a fighter or a creature on the "
    "cursor (to the selected wave when one is selected), s a slot, o an object, w a wave; Enter or a "
    "click moves the selected entry there; z marks the zone of the selected slot, reach objective, wave "
    "trigger or wave fighter (Enter on two opposite corners, Esc cancels); c clears a slot's or wave "
    "fighter's cell and zone; Delete removes the entry; ctrl+z / ctrl+y undo and redo."
)
SELECT_BG = "on #2e6b3a"  # the selected entry's cell or zone on the placer


def scenario_json_compact(data: dict, indent: int = 2) -> str:
    """A scenario as the shipped ones are written.

    A scenario as the shipped ones are written: each key on its line, each entry of `fighters`, `objects`,
    `slots`, `objectives` and `waves` on one line, everything else inline.
    """
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    parts = []
    for k, v in data.items():
        if k in SCENARIO_COMPACT and isinstance(v, list) and v:
            body = ",\n".join(f"{pad * 2}{dump(e)}" for e in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"


def objective_words(o: object) -> str:
    """One objective in a few words ("players: escape, 1 out", "pack: last side standing")."""
    if not isinstance(o, dict):
        return f"{o!r} (not an objective)"
    kind, side = o.get("type"), o.get("side")
    what = {
        "last_side": "last side standing",
        "defeat": "defeat " + (", ".join(map(str, o.get("who") or [])) or "every enemy"),
        "survive": f"survive {o.get('rounds')} rounds",
        "escape": f"escape, {o.get('count') or 'all'} out",
        "reach": f"reach {o.get('zone')}",
        "take": f"take the {o.get('object')}",
        "protect": "protect " + ", ".join(map(str, o.get("who") or [])) + " (or lose)",
    }.get(kind, repr(kind))
    return f"{side}: {what}" + (f'  "{o["text"]}"' if isinstance(o.get("text"), str) else "")


def objective_lines(data: dict) -> list[str]:
    """The scenario summary's objectives: each in words, or the default (last side standing for every side)."""
    objs = data.get("objectives") if isinstance(data, dict) else None
    if isinstance(objs, list) and objs:
        return [objective_words(o) for o in objs]
    sides = [e.get("side") for k in ("fighters", "slots") for e in (data.get(k) or []) if isinstance(e, dict)]
    sides = [s for s in dict.fromkeys(sides) if isinstance(s, str) and s]
    return [f"none: last side standing wins ({', '.join(sides) or 'no sides'})"]


def wave_lines(data: dict) -> list[str]:
    """The scenario summary's waves: the trigger, who comes and the message."""
    waves = data.get("waves") if isinstance(data, dict) else None
    if not isinstance(waves, list) or not waves:
        return ["none"]
    out = []
    for w in waves:
        if not isinstance(w, dict):
            out.append(f"{w!r} (not a wave)")
            continue
        when = w.get("when") if isinstance(w.get("when"), dict) else {}
        if when.get("round") is not None:
            trig = f"round {when['round']}"
        elif when.get("entered") is not None:
            trig = f"{when.get('side')} enter {when['entered']}"
        elif when.get("down") is not None:
            trig = f"{when.get('count')} of {when['down']} down"
        else:
            trig = "?"
        who = [f.get("sheet") or f.get("creature") or "?" for f in (w.get("fighters") or []) if isinstance(f, dict)]
        out.append(f'{trig}: {", ".join(who) or "nobody"}  "{w.get("message", "")}"')
    return out


def zone_of(e: dict) -> tuple | None:
    """A slot's zone as (x1, y1, x2, y2), corners sorted; None without a well-formed one."""
    z = e.get("zone") if isinstance(e, dict) else None
    if not (isinstance(z, list) and len(z) == ZONE and all(isinstance(v, int) and not isinstance(v, bool) for v in z)):
        return None
    return min(z[0], z[2]), min(z[1], z[3]), max(z[0], z[2]), max(z[1], z[3])


def cell_of(e: dict) -> tuple | None:
    """An entry's `at` as a cell; None without a well-formed one."""
    at = e.get("at") if isinstance(e, dict) else None
    if isinstance(at, list) and len(at) == XY and all(isinstance(v, int) and not isinstance(v, bool) for v in at):
        return tuple(at)
    return None


def where_text(e: dict) -> str:
    """Where an entry stands in words: its cell, its zone, or "no cell"."""
    if (c := cell_of(e)) is not None:
        return R.fmt_cell(c)
    if (z := zone_of(e)) is not None:
        return f"zone {R.fmt_cell(z[:2])}–{R.fmt_cell(z[2:])}"
    return "no cell"


def entry_list_in(data: dict, sel: tuple | None) -> list | None:
    """The list of a scenario record holding entry `sel` (a wave's fighters for ("wave_fighters", wave, i))."""
    if sel is None or not isinstance(data, dict):
        return None
    if sel[0] == "wave_fighters":
        w = entry_in(data, ("waves", sel[1]))
        v = w.get("fighters") if w is not None else None
    else:
        v = data.get(sel[0])
    return v if isinstance(v, list) else None


def entry_in(data: dict, sel: tuple | None) -> dict | None:
    """The entry `sel` names in `data`, or None."""
    lst = entry_list_in(data, sel)
    i = sel[-1] if sel is not None else None
    if lst is not None and 0 <= i < len(lst) and isinstance(lst[i], dict):
        return lst[i]
    return None


def wave_trigger(w: dict) -> str:
    """A wave's trigger in a few words: "round 4", "players enter 2,14–15,22", "2 of dogs down"."""
    when = w.get("when") if isinstance(w.get("when"), dict) else {}
    if when.get("round") is not None:
        return f"round {when['round']}"
    if when.get("entered") is not None:
        z = zone_of({"zone": when["entered"]})
        return f"{when.get('side')} enter {where_text({'zone': list(z)})[5:] if z else when['entered']}"
    if when.get("down") is not None:
        return f"{when.get('count')} of {when['down']} down"
    return "?"


@dataclass
class ScenarioDoc(_WholeDocUndo):
    """A scenario file being edited: its Source and undo stacks of whole-scenario snapshots.

    A scenario file being edited: its Source (the record as written) and undo stacks of whole-scenario
    snapshots; `saved` is the record as on disk (an edit undone back to it isn't unsaved).
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    saved: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new scenario has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name, with the file when it is in a subfolder."""
        return self.name + (f" ({self.source.rel})" if "/" in self.source.rel else "")

    def entries(self, kind: str) -> list:
        """The entries of list `kind` that are objects."""
        v = self.data.get(kind)
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def entry(self, sel: tuple | None) -> dict | None:
        """The entry `sel` names.

        The entry `sel` names: (list, index) of fighters, slots, objects, objectives or waves, or
        ("wave_fighters", wave, index).
        """
        return entry_in(self.data, sel)

    entry_of = staticmethod(entry_in)

    def entry_list(self, sel: tuple | None) -> list | None:
        """The list holding entry `sel` (a wave's fighters for a wave fighter)."""
        return entry_list_in(self.data, sel)

    def waves(self) -> list:
        """The scenario's waves."""
        return self.entries("waves")


def load_scenarios(root: Path | None) -> tuple[list[ScenarioDoc], list[str]]:
    """Every scenario file under `root`, read raw; the files that aren't a JSON object are skipped.

    Every scenario file under `root` (R.data_files(), the order R.scenario_catalog() lists), read raw: a file the
    schema rejects still opens when it is a JSON object (its lint shows why); the others are skipped.
    """
    return _load_docs(root, R.data_files, Source.read_scenario, ScenarioDoc)


@dataclass
class TilesetDoc(_WholeDocUndo):
    """A tileset file being edited: its Source and undo stacks of whole-tileset snapshots.

    A tileset file being edited: its Source (the record as written) and undo stacks of whole-tileset snapshots;
    `saved` is the record as on disk (an edit undone back to it isn't unsaved).
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False
    node: object = None
    saved: object = None
    deleted: bool = False

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new tileset has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name, with the file when its stem differs."""
        return self.name + ("" if self.source.path.stem == self.name else f" ({self.source.rel})")

    @property
    def tiles(self) -> dict:
        """The tileset's tiles ({} when they aren't an object)."""
        t = self.data.get("tiles")
        return t if isinstance(t, dict) else {}


def load_tilesets(root: Path | None) -> tuple[list[TilesetDoc], list[str]]:
    """Every tileset file of `root` (*.json), read raw; the files that aren't a JSON object are skipped.

    Every tileset file of `root` (*.json), read raw: a file the schema refuses still opens when it is a JSON object
    (its lint says why); the others are skipped.
    """
    if root is None or not Path(root).is_dir():
        return [], []
    docs, skipped = [], []
    for f in sorted(Path(root).glob("*.json")):
        try:
            src = Source.read_tileset(f, f.name)
        except OSError, ValueError:
            skipped.append(f.name)
            continue
        if not isinstance(src.data, dict):
            skipped.append(f.name)
            continue
        docs.append(TilesetDoc(src))
    return docs, skipped


class ScenarioPlacer(FittedMap):
    """The scenario's map with its presets, slots, objects and zones, and the keys that edit them.

    The scenario's map (the editor's record of it, unsaved edits included) with its presets as fighter labels in
    side colours, its slots as S1, S2..., its objects by the tileset's object rules and its slot zones shaded; the
    selected entry's cell or zone on SELECT_BG. The owner (the app) fills `grid`, `rows`, `stubs`, `objects`,
    `zones` and `selected` and answers the keys: f / s / o add a preset, a slot or an object on the cursor, Enter or
    a click move the selected entry there, z marks the selected slot's zone (Enter on two corners, Esc cancels),
    c clears the slot's cell and zone, Delete removes the entry. `v` is MapView's overview (`z` is the zone here).
    """

    HELP_GROUP = "Scenario"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("f", "add('fighters')", "Add fighter"),
        Binding("s", "add('slots')", "Add slot"),
        Binding("o", "add('objects')", "Add object"),
        Binding("w", "add_wave", "Add wave"),
        Binding("enter", "pick", "Move here"),
        Binding("escape", "clear", "Cancel zone", show=False),
        Binding("z", "zone", "Zone"),
        Binding("c", "clear_slot", "Clear slot"),
        Binding("delete", "remove", "Remove"),
        Binding("v", "overview", "Overview", show=False),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the placer: nothing to draw until the app fills it."""
        super().__init__(*args, **kw)
        self.rows: list | None = None
        self.stubs: list = []  # stand-in sheets for the presets and slots with a cell (built fresh each refresh)
        self.objects: list = []
        self.zones: set = set()
        self.selected: set = set()
        self.waves: set = set()  # the cells of the selected wave's fighters (WAVE_BG)
        self.anchor: tuple | None = None  # the zone's first corner
        self.zoning = False  # z was pressed: Enter takes the corners
        self.side_colors: dict = {}
        self.empty = "No map to draw."
        self.moved = lambda: None
        self.pick = lambda cell: self.app.scenario_pick(cell)  # noqa: PLW0108  late binding: self.app at call time
        self.clear = lambda: self.app.scenario_escape()  # noqa: PLW0108  late binding: self.app at call time

    def zone_preview(self) -> list:
        """The cells of the zone being marked (from its first corner to the cursor)."""
        if not self.zoning or self.anchor is None or self.cursor is None:
            return []
        return rect_cells(self.anchor, self.cursor)

    def draw(self) -> None:
        """Draw the map, the presets, slots, objects, zones and the selection (or the overview)."""
        if self.grid is None:
            self.update(Text(self.empty, "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(
                self.grid,
                self.stubs,
                colors=self.side_colors,
                window=self.window,
                cursor=self.ov_cursor,
                cols=size.width or None,
                rows=size.height or None,
                glyph_rows=self.rows,
                tileset=self.app.tileset,
            )
            self.update(t)
        else:
            sel = self.selected
            self.update(
                MV.map_text(
                    self.grid,
                    self.stubs,
                    colors=self.side_colors,
                    shade=set(self.zone_preview()),
                    cursor=self.cursor,
                    anchor=self.anchor if self.zoning else None,
                    zone=self.zones - sel,
                    objects=self.objects,
                    window=self.window,
                    rows=self.rows,
                    tileset=self.app.tileset,
                    overlay=lambda c: SELECT_BG if c in sel else WAVE_BG if c in self.waves else None,
                )
            )
        self.moved()

    def action_add(self, kind: str) -> None:
        """`f` / `s` / `o`: add a preset, a slot or an object on the cursor."""
        if self.grid is not None and not self.overview:
            self.app.scenario_add(kind)

    def action_add_wave(self) -> None:
        """`w`: add a wave."""
        if self.grid is not None and not self.overview:
            self.app.add_wave()

    def action_zone(self) -> None:
        """`z`: mark the selected entry's zone."""
        if self.grid is not None and not self.overview:
            self.app.scenario_zone()

    def action_clear_slot(self) -> None:
        """`c`: clear the selected slot's cell and zone."""
        self.app.scenario_clear_slot()

    def action_remove(self) -> None:
        """Delete: remove the selected entry."""
        self.app.scenario_remove()

    def action_overview(self) -> None:
        """`v`: MapView's overview."""
        super().action_z()


class PickScreen(ModalScreen[str | None]):
    """A list to pick one thing from: Enter or a click picks (the option's id), Esc cancels."""

    CSS = """
    PickScreen { align: center middle; }
    #pickbox { width: 64; height: 24; border: thick $primary; background: $surface; padding: 1 2; }
    #picklist { height: 1fr; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]
    TITLE_TEXT = "Pick one (Enter), Esc cancels"

    def __init__(self, options: list[tuple[str, str]]) -> None:
        """Set up the list: `options` are (label, id) pairs."""
        super().__init__()
        self.options = options

    def compose(self) -> ComposeResult:
        """The title and the list."""
        with Vertical(id="pickbox"):
            yield Static(self.TITLE_TEXT)
            yield OptionList(*(Option(label, id=oid) for label, oid in self.options), id="picklist")

    def on_mount(self) -> None:
        """The list takes the focus."""
        self.query_one("#picklist", OptionList).focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter or a click: the option's id."""
        ev.stop()
        self.dismiss(ev.option.id)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the highlight inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


class PresetPickScreen(PickScreen):
    """f on the placer: the editor's fighters (by name, `sheet:<path>`) and creatures (by id, `creature:<id>`)."""

    TITLE_TEXT = "A fighter or a creature for the cursor's cell (Enter), Esc cancels"


class ObjectPickScreen(PickScreen):
    """o on the placer: the common objects (`object:<name>`)."""

    TITLE_TEXT = "An object for the cursor's cell (Enter), Esc cancels"


WHEN_KINDS = ("round", "entered", "down")  # a wave's trigger
OBJECTIVE_HELP = {
    "last_side": "the side wins when it is the only one left standing",
    "defeat": "the side wins once every preset of `who` (else every enemy) is down or gone",
    "survive": "the side wins when `rounds` rounds have passed and one of it can still act",
    "escape": "the side wins once `count` of it (default all) fled",
    "reach": "the side wins when one of it ends a turn in the zone (z marks it)",
    "take": "the side wins when one of it ends a turn holding the object",
    "protect": "the side loses when one of `who` is down",
}


def rule_fields() -> ComposeResult:
    """The entry fields of an objective (ob-*) and a wave's trigger and message (wv-*), shown for those entries."""

    def line(key: str, label: str, widget: Widget) -> ComposeResult:
        with Horizontal(classes="mapline", id=f"{key}-line"):
            yield Label(label)
            yield widget

    sides = {"suggester": SuggestFromList([], case_sensitive=False), "compact": True}
    yield from line(
        "ob-type",
        "type",
        Select(
            [(t, t) for t in R.schema.OBJECTIVE_TYPES],
            allow_blank=False,
            id="ob-type",
            compact=True,
            tooltip="what the side must do; a change drops the fields the new type doesn't take",
        ),
    )
    yield from line(
        "ob-side",
        "side",
        Input(
            placeholder="side",
            id="ob-side",
            tooltip="whose objective it is: a side of the scenario's presets, slots or waves",
            **sides,
        ),
    )
    yield from line(
        "ob-text",
        "text",
        Input(
            placeholder="the default words",
            id="ob-text",
            compact=True,
            tooltip="how the outcome is said, after '<Side> win: ' (no digits)",
        ),
    )
    with Vertical(classes="ruleblock", id="ob-who-line"):
        yield Label("who")
        yield SelectionList(id="ob-who", compact=True)
    yield from line(
        "ob-rounds",
        "rounds",
        Input(
            placeholder="rounds",
            type="integer",
            id="ob-rounds",
            compact=True,
            tooltip="survive: the rounds to hold out (at least 1)",
        ),
    )
    yield from line(
        "ob-count",
        "count",
        Input(
            placeholder="all of the side",
            type="integer",
            id="ob-count",
            compact=True,
            tooltip="escape: how many must flee (empty: all)",
        ),
    )
    yield from line("ob-zone", "zone", Static(id="ob-zone"))
    yield from line(
        "ob-object",
        "object",
        Select([], prompt="an object", id="ob-object", compact=True, tooltip="take: the common object to hold"),
    )
    yield from line(
        "wv-when",
        "when",
        Select(
            [(k, k) for k in WHEN_KINDS],
            allow_blank=False,
            id="wv-when",
            compact=True,
            tooltip="round: at the start of that round; entered: "
            "when one of a side ends a turn in the zone (z marks it); down: when "
            "that many of a side can't act",
        ),
    )
    yield from line(
        "wv-round",
        "round",
        Input(
            placeholder="round",
            type="integer",
            id="wv-round",
            compact=True,
            tooltip="the round it arrives at the start of",
        ),
    )
    yield from line(
        "wv-side",
        "side",
        Input(
            placeholder="side", id="wv-side", tooltip="entered: whose turn ending in the zone brings the wave", **sides
        ),
    )
    yield from line(
        "wv-down", "down", Input(placeholder="side", id="wv-down", tooltip="down: the side counted", **sides)
    )
    yield from line(
        "wv-count",
        "count",
        Input(
            placeholder="count",
            type="integer",
            id="wv-count",
            compact=True,
            tooltip="down: how many of the side can't act",
        ),
    )
    yield from line("wv-zone", "zone", Static(id="wv-zone"))
    yield from line(
        "wv-message",
        "message",
        Input(
            placeholder="what the narrator says",
            id="wv-message",
            compact=True,
            tooltip="the narrator's line when it arrives (no digits)",
        ),
    )


class ScenarioForm(Vertical):
    """The scenario form; ctrl+z / ctrl+y work from any of its fields.

    A resize refits its body (the placer beside or above the entry list).
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "app.scenario_undo", "Undo"),
        Binding("ctrl+y", "app.scenario_redo", "Redo"),
    ]

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: refit the scenario body."""
        if self.app.mode == "scenario" and self.app.scenario is not None:
            self.app.fit_scenario_body()


class NewScenarioScreen(ModalScreen[dict | None]):
    """New scenario: a name and a map (the editor's maps). `check(name)` returns why it is refused (None: fine)."""

    CSS = """
    NewScenarioScreen { align: center middle; }
    #newscn { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #newscn Horizontal { height: auto; margin-top: 1; }
    #newscn Button { margin-right: 2; }
    #newscn-error { color: $error; height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, check: Callable[[str], str | None], maps: list[tuple[str, str]]) -> None:
        """Set up the dialog: `check(name)` says why a name is refused; `maps` are (label, value) pairs."""
        super().__init__()
        self.check, self.maps = check, maps

    def compose(self) -> ComposeResult:
        """Name, map and the buttons."""
        with Vertical(id="newscn"):
            yield Static("New scenario (written on ctrl+s)")
            yield Input(placeholder="name", id="newscn-name")
            yield Select(self.maps, value=self.maps[0][1] if self.maps else Select.NULL, prompt="map", id="newscn-map")
            yield Static("", id="newscn-error")
            with Horizontal():
                yield Button("Create", id="newscn-create", variant="primary")
                yield Button("Cancel", id="newscn-cancel")

    def create(self) -> None:
        """Create: the new scenario's name and map, unless refused."""
        name = self.query_one("#newscn-name", Input).value.strip()
        sel = self.query_one("#newscn-map", Select)
        why = self.check(name) or (None if not sel.is_blank() else "Pick a map.")
        if why:
            self.query_one("#newscn-error", Static).update(why)
            return
        self.dismiss({"name": name, "map": sel.value})

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Create or Cancel."""
        ev.stop()
        self.create() if ev.button.id == "newscn-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the name: create."""
        _stop_and_create(self, ev)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """Keep the field's change inside the dialog."""
        ev.stop()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """Keep the map choice inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


# --------------------------------------------------------------------------- app


def _resolve_in(doc: ScenarioDoc, raw: object, bases: Callable[[], list[Path]], at: Callable[[Path], object]) -> object:
    """What `at` finds at the path `raw` names in scenario `doc`, or None.

    What `at` finds at the path `raw` names in scenario `doc` (R.resolve_scenario_path() over `bases()`), or None
    (EditorApp.scenario_map, EditorApp.preset_owner).
    """
    if not isinstance(raw, str) or not raw:
        return None
    p = R.resolve_scenario_path(raw, doc.source.path.resolve().parent, bases(), exists=lambda q: at(q) is not None)
    return None if p is None else at(p)


def _new_file_problem(v: dict, root: Path, sources: Callable[[], Iterable[Source]], example: str) -> str | None:
    """Why a New dialog's file choice won't do (a new file's name, or none picked), or None (creatures, objects)."""
    if v.get("new_file"):
        nf = v["new_file"]
        if not re.fullmatch(r"[a-z0-9_]+(\.json)?", nf):
            return f"A new file is a snake_case name ({example}, or {example}.json)."
        rel = nf if nf.endswith(".json") else f"{nf}.json"
        if (root / rel).exists() or rel in {s.rel for s in sources()}:
            return f"{rel} already exists: pick it in the list."
    elif not v.get("file"):
        return "Pick a file, or name a new one."
    return None


def _put_problems(box: Static, errors: list, warnings: list) -> None:
    """The lint into #problems: errors, warnings, or "no problems" (the map's, the scenario's, the tileset's)."""
    t = Text()
    for e in errors:
        t.append(f"error: {e}\n", "bold red")
    for w in warnings:
        t.append(f"warning: {w}\n", "yellow")
    if not errors and not warnings:
        t.append("no problems\n", "green")
    box.update(t)


def _mapline(first: str, first_input: dict, second: str, second_input: dict) -> ComposeResult:
    """A form line of two labelled inputs (EditorApp.compose: the map's and the scenario's)."""
    with Horizontal(classes="mapline"):
        yield Label(first)
        yield Input(**first_input)
        yield Label(second)
        yield Input(**second_input)


def _entry_lines(e: dict, kind: str, *, people: bool) -> tuple[dict, object, dict | None, str | None]:
    """Which lines of the scenario's entry fields show for entry `e` of `kind`.

    Which lines of the scenario's entry fields show for entry `e` of `kind` (EditorApp.show_entry_fields), with
    an objective's type, and a wave's trigger and its kind.
    """
    shown = {
        "ent-side-line": people,
        "ent-lethal-line": people,
        "ent-auto": people,
        "ent-label-line": kind == "slots",
        "ent-id-line": kind == "fighters",
    }
    otype = e.get("type") if kind == "objectives" else None
    takes = R.schema.OBJECTIVE_TAKES.get(otype, ())
    for k in ("type", "side", "text"):
        shown[f"ob-{k}-line"] = kind == "objectives"
    for k in ("who", "rounds", "count", "zone", "object"):
        shown[f"ob-{k}-line"] = kind == "objectives" and k in takes
    when = e.get("when") if kind == "waves" and isinstance(e.get("when"), dict) else {}
    wkind = next((k for k in WHEN_KINDS if when.get(k) is not None), "round") if kind == "waves" else None
    shown.update(
        {
            "wv-when-line": kind == "waves",
            "wv-message-line": kind == "waves",
            "wv-round-line": wkind == "round",
            "wv-side-line": wkind == "entered",
            "wv-zone-line": wkind == "entered",
            "wv-down-line": wkind == "down",
            "wv-count-line": wkind == "down",
        }
    )
    return shown, otype, when, wkind


def _put_entry(main: Screen, wid: str, v: object) -> None:
    """An entry field's Input shows `v` (empty for None)."""
    main.query_one(f"#{wid}", Input).value = "" if v is None else str(v)


def _choose_entry(main: Screen, wid: str, v: object) -> None:
    """An entry field's Select picks `v` (cleared for None), without a Changed."""
    sel = main.query_one(f"#{wid}", Select)
    with sel.prevent(Select.Changed):
        if v is None or v is Select.NULL:
            sel.clear()
        else:
            sel.value = v


def _show_people_fields(main: Screen, e: dict, kind: str) -> None:
    """EditorApp.show_entry_fields() of a fighter, a slot or a wave fighter."""
    _put_entry(main, "ent-side", e.get("side") if isinstance(e.get("side"), str) else "")
    _put_entry(main, "ent-label", str(e.get("label", "")) if kind == "slots" else "")
    _put_entry(main, "ent-id", e.get("id") if kind == "fighters" and isinstance(e.get("id"), str) else "")
    sel = main.query_one("#ent-lethal", Select)
    if e.get("lethality") in R.LETHALITY:
        sel.value = e["lethality"]
    else:
        sel.clear()
    main.query_one("#ent-auto", Tick).value = bool(e.get("auto", kind != "slots"))


def _show_wave_fields(main: Screen, e: dict, when: dict, wkind: str) -> None:
    """EditorApp.show_entry_fields() of a wave: its trigger and its message."""
    _choose_entry(main, "wv-when", wkind)
    _put_entry(main, "wv-round", when.get("round"))
    _put_entry(main, "wv-side", when.get("side") if isinstance(when.get("side"), str) else "")
    _put_entry(main, "wv-down", when.get("down") if isinstance(when.get("down"), str) else "")
    _put_entry(main, "wv-count", when.get("count"))
    _put_entry(main, "wv-message", e.get("message") if isinstance(e.get("message"), str) else "")
    z = zone_of({"zone": when.get("entered")})
    main.query_one("#wv-zone", Static).update(
        where_text({"zone": list(z)})[5:] + "  (z marks it)" if z else "none: z on the placer marks it"
    )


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


def _new_map_size_problem(w: int, h: int, *, walls: bool) -> str | None:
    """EditorApp.check_new_map(): why the size won't do, or None."""
    if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
        return f"Width and height go from 1 to {MAX_SIDE}."
    if walls and (w < MIN_WALLED or h < MIN_WALLED):
        return "Walls around need at least 3x3."
    return None


def _people_label(e: dict, kind: str, names: dict, sel: tuple) -> str:
    """EditorApp.entry_label() of a slot, a wave fighter or a preset."""
    bits = [e["side"]] if isinstance(e.get("side"), str) and e.get("side") else []
    bits += ["AI"] if e.get("auto", kind != "slots") else []
    bits += [e["lethality"]] if e.get("lethality") else []
    paren = f" ({', '.join(bits)})" if bits else ""
    if kind == "slots":
        return f"Slot {names[sel]}: {e.get('label')}{paren} {where_text(e)}"
    if kind == "wave_fighters":
        where = where_text(e) if cell_of(e) or zone_of(e) else "by an exit"
        return f"Wave {sel[1] + 1}: {names.get(sel, '?')}{paren} {where}"
    pid = f" [{e['id']}]" if isinstance(e.get("id"), str) and e.get("id") else ""
    return f"Preset: {names[sel]}{pid}{paren} {where_text(e)}"


def _entry_field(w: Input | Select | Tick, kind: str) -> tuple | None:
    """The key, new value and default of the entry field `w`, or None when `kind` doesn't take it.

    EditorApp.entry_field_changed(): (key, new value, default) of the entry field `w`, or None when `kind`
    doesn't take it.
    """
    if w.id == "ent-side":
        r = "side", w.value.strip() or None, None
    elif w.id == "ent-label":
        if kind != "slots":
            return None
        r = "label", w.value, object()
    elif w.id == "ent-id":
        if kind != "fighters":
            return None
        r = "id", w.value.strip() or None, None
    elif w.id == "ent-lethal":
        r = "lethality", None if w.is_blank() else w.value, None
    else:
        r = "auto", w.value, kind != "slots"
    return r


def _summary_who(t: Text, doc: ScenarioDoc, names: dict) -> None:
    """show_scenario_summary(): who is in the scenario (presets and slots), by side."""
    sides: dict = {}
    for kind in ("fighters", "slots"):
        for i, e in enumerate(doc.data.get(kind) or []):
            if not isinstance(e, dict):
                continue
            side = e.get("side") if isinstance(e.get("side"), str) and e.get("side") else None
            who = names[(kind, i)] + (f" {e.get('label')}" if kind == "slots" else "")
            who += " (AI)" if e.get("auto", kind == "fighters") else ""
            sides.setdefault(side, []).append(who)
    t.append("\nWho\n", "bold")
    if not sides:
        t.append("  nobody yet\n", "dim")
    for side, who in sides.items():
        t.append(f"  {side or 'own side (sheet or pack)'}: ", "bold" if side else "dim").append(", ".join(who) + "\n")


def _summary_zones(t: Text, doc: ScenarioDoc, names: dict, grid: dict | None) -> None:
    """show_scenario_summary(): each slot zone's free cells against its slots."""
    zones: dict = {}
    for i, e in enumerate(doc.data.get("slots") or []):
        if isinstance(e, dict) and (z := zone_of(e)) is not None:
            zones.setdefault((e.get("side"), z), []).append(names[("slots", i)])
    if zones:
        t.append("\nZones\n", "bold")
        held = {cell_of(e) for k in ("fighters", "slots") for e in doc.entries(k)} - {None}
        for (side, z), slots in zones.items():
            cells = rect_cells(z[:2], z[2:])
            free = (
                sum(1 for c in cells if c in grid["cells"] and not grid["cells"][c]["blocks"] and c not in held)
                if grid is not None
                else "?"
            )
            t.append(f"  {side or '(no side)'} {where_text({'zone': list(z)})[5:]}: ")
            t.append(
                f"{free} free cells for {len(slots)} slot{'s' if len(slots) != 1 else ''} ({', '.join(slots)})\n",
                "red" if isinstance(free, int) and free < len(slots) else "",
            )


def _set_legend_key(doc: MapDoc, e: dict, key: str, new: object) -> bool:
    """A legend entry's `key` set to `new` (None removes it), one undo step; False when it already is."""
    if new == e.get(key) and (new is not None or key not in e):
        return False
    doc.snapshot()
    if new is None:
        e.pop(key, None)
    else:
        e[key] = new
    return True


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
            with Vertical(id="left"):
                yield Tree("actions", id="tree")
                yield from self._compose_tools()
            with Vertical(id="center"):
                with TabbedContent(id="tabs"):
                    with TabPane("Form", id="formtab"), ContentSwitcher(initial="form", id="forms"):
                        yield from self._compose_forms()
                        yield from self._compose_map_form()
                        yield TilesetForm(id="form-tileset")
                        yield from self._compose_scenario_form()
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

    def _compose_tools(self) -> ComposeResult:
        """The New, Copy and Delete buttons under the tree."""
        with Horizontal(id="tools"):
            yield Button(
                "New",
                id="new",
                compact=True,
                tooltip="a new record of the highlighted kind: an "
                "action, fighter, creature, object, map, scenario, tileset or tile (ctrl+n)",
            )
            yield Button("Copy", id="copy", compact=True, tooltip="duplicate the highlighted record")
            yield Button(
                "Delete",
                id="delete",
                compact=True,
                variant="error",
                tooltip="delete the highlighted record (after a confirmation; on ctrl+s)",
            )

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

    def _compose_map_form(self) -> ComposeResult:
        """The map form: name, tags, size, the painter and its legend."""
        with MapForm(id="form-map"):
            yield from _mapline(
                "name",
                {
                    "placeholder": "map name",
                    "id": "map-name",
                    "compact": True,
                    "tooltip": "the map's name (the map picker lists names)",
                },
                "tags",
                {
                    "placeholder": "none (scene tags: blinding, ...)",
                    "id": "map-tags",
                    "compact": True,
                    "tooltip": "scene tags of the whole map (requires.env_tag), comma separated; merged with --env",
                },
            )
            yield from _mapline(
                "width",
                {
                    "type": "integer",
                    "id": "map-w",
                    "compact": True,
                    "classes": "small",
                    "tooltip": f"1-{MAX_SIDE}, applied on Enter: columns are added (floor) or cropped on the right",
                },
                "height",
                {
                    "type": "integer",
                    "id": "map-h",
                    "compact": True,
                    "classes": "small",
                    "tooltip": f"1-{MAX_SIDE}, applied on Enter: rows are added (floor) or cropped at the bottom",
                },
            )
            yield Static(id="map-status")
            with Horizontal(id="map-body"):
                yield MapPainter(id="painter")
                with Vertical(id="palette-box"):
                    yield OptionList(id="palette")
                    yield VerticalScroll(id="legend-rows")
                    yield Button(
                        "+ add feature",
                        id="legend-add",
                        compact=True,
                        tooltip="a new legend entry with an unused glyph",
                    )

    def _compose_scenario_form(self) -> ComposeResult:
        """The scenario form: name, tags, map, briefing, the placer and its entries."""
        with ScenarioForm(id="form-scenario"):
            yield from _mapline(
                "name",
                {
                    "placeholder": "scenario name",
                    "id": "scn-name",
                    "compact": True,
                    "tooltip": "the scenario's name (the fight's scenario picker lists names)",
                },
                "tags",
                {
                    "placeholder": "none (scene tags: blinding, ...)",
                    "id": "scn-tags",
                    "compact": True,
                    "tooltip": "scene tags added to the map's (requires.env_tag), comma separated",
                },
            )
            with Horizontal(classes="mapline"):
                yield Label("map")
                yield Select(
                    [],
                    prompt="(no map)",
                    id="scn-map",
                    compact=True,
                    tooltip="the map, one of the editor's: written relative to the maps "
                    "folder (else to the scenario's folder)",
                )
            yield TextArea(
                id="scn-briefing",
                soft_wrap=True,
                tooltip='the briefing: what the log says after "Scenario: <name>" when the fight starts',
            )
            yield Static(id="scn-status")
            with Horizontal(id="scn-body"):
                yield ScenarioPlacer(id="placer")
                with Vertical(id="entries-box"):
                    yield OptionList(id="entries")
                    with Vertical(id="entry-side"):
                        with Horizontal(id="entry-buttons"):
                            yield Button(
                                "+ objective",
                                id="add-objective",
                                compact=True,
                                tooltip="a new objective (the first met wins)",
                            )
                            yield Button(
                                "+ wave",
                                id="add-wave",
                                compact=True,
                                tooltip="a new wave of reinforcements (w on the placer)",
                            )
                            yield Button(
                                "↑", id="ent-up", compact=True, tooltip="the selected objective or wave one up"
                            )
                            yield Button(
                                "↓", id="ent-down", compact=True, tooltip="the selected objective or wave one down"
                            )
                            yield Button(
                                "x",
                                id="ent-remove",
                                compact=True,
                                tooltip="remove the selected entry (Delete on the placer)",
                            )
                        yield from self._compose_entry_fields()

    def _compose_entry_fields(self) -> ComposeResult:
        """The selected scenario entry's fields, and the objectives' and waves'."""
        with VerticalScroll(id="entry-fields"):
            yield Static(id="entry-title")
            with Horizontal(classes="mapline", id="ent-id-line"):
                yield Label("id")
                yield Input(
                    placeholder="none (snake_case)",
                    id="ent-id",
                    compact=True,
                    tooltip="what objectives call this preset by (defeat, "
                    "protect): snake_case, unique in the scenario; empty: "
                    "none. Renaming it renames it in the objectives",
                )
            with Horizontal(classes="mapline", id="ent-side-line"):
                yield Label("side")
                yield Input(
                    placeholder="on their own",
                    id="ent-side",
                    compact=True,
                    suggester=SuggestFromList([], case_sensitive=False),
                    tooltip="the side they start on (any name); empty: the sheet's own (a creature: its pack)",
                )
            with Horizontal(classes="mapline", id="ent-label-line"):
                yield Label("label")
                yield Input(
                    placeholder="label",
                    id="ent-label",
                    compact=True,
                    tooltip="what the slot screen asks the player to fill",
                )
            with Horizontal(classes="mapline", id="ent-lethal-line"):
                yield Label("lethality")
                yield Select(
                    [(x, x) for x in R.LETHALITY],
                    prompt="the sheet's own",
                    id="ent-lethal",
                    compact=True,
                    tooltip="how far the AI takes an enemy for them (empty: the sheet's own)",
                )
            yield Tick(
                "AI plays them",
                id="ent-auto",
                compact=True,
                tooltip="the AI plays this fighter (presets: on by default, slots: off)",
            )
            yield from rule_fields()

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
            self.rebuild_legend_rows()
            self.painter().show(self.map.data)
            self.map_changed(now=True)
        if self.mode == "scenario" and self.scenario is not None:
            self.placer().side_colors.clear()
            self.refresh_placer()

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
        self.fill_objects()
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
        self.placer().moved = self.show_scenario_status
        painter = self.main.query_one("#painter", MapPainter)
        painter.stroke, painter.picked, painter.moved = self.map_stroke, self.map_picked, self.show_map_status
        for o in self.owners:
            self.add_owner_node(o)
        self.main.query_one("#help", Static).can_focus = False
        first = next((o for o in self.owners if o.actions), None)
        if first:
            a = sorted_actions(first.actions)[0]
            self.select(first, a)
            first.nodes[id(a)].parent.expand()
            self.cursor_to(first, a)
        # after the cursor's move(), queued before it
        tree.call_after_refresh(setattr, self, "ready", True)  # noqa: FBT003  setattr is positional-only
        tree.focus()

    def add_owner_node(self, o: Owner, after: Owner | None = None) -> None:
        """An owner's node in its group (a creature under its file's node, made on first use), and its actions.

        `after`: an owner whose node the new one goes right after (a copy next to its original).
        """
        parent = self.groups[o.scope]
        if o.scope == "creature":
            key = o.source.path
            if key not in self.creature_files:
                self.creature_files[key] = parent.add(
                    o.source.rel, data={"group": "creature", "file": o.source}, expand=True
                )
            parent = self.creature_files[key]
        ref = after.nodes.get("owner") if after is not None else None
        if ref is not None and ref.parent is parent:
            node = parent.add(o.label, data={"owner": o}, after=ref, expand=False)
        else:
            node = parent.add(o.label, data={"owner": o}, expand=o.scope == "common")
        o.nodes["owner"] = node
        self.fill_owner(o)

    def fill_owner(self, o: Owner, show: dict | None = None) -> None:
        """(Re)build an owner's subtree: a node per category, its actions sorted by id.

        (Re)build an owner's subtree: a node per category, alphabetical, its actions sorted by id. Categories
        the user opened stay open; the one holding `show` is opened and the cursor put on it.
        """
        owner_node = o.nodes["owner"]
        opened = {n.data["category"] for n in owner_node.children if n.is_expanded}
        owner_node.remove_children()
        o.nodes = {"owner": owner_node}
        groups: dict[str, list] = {}
        for a in sorted_actions(o.actions):
            groups.setdefault(str(a.get("category") or "?"), []).append(a)
        if not groups and o.scope != "common":  # somewhere to stand for New: an action for this character
            owner_node.add_leaf("[dim](no own actions: New adds one)[/dim]", data={"owner": o, "category": None})
        for cat in sorted(groups):
            show_here = show is not None and any(a is show for a in groups[cat])
            cnode = owner_node.add(
                f"{cat} [dim]({len(groups[cat])})[/dim]",
                data={"owner": o, "category": cat},
                expand=cat in opened or show_here,
            )
            for a in groups[cat]:
                o.nodes[id(a)] = cnode.add_leaf(str(a.get("id") or "?"), data={"owner": o, "action": a})
        if show is not None:
            owner_node.expand()
            self.cursor_to(o, show)

    def cursor_to(self, o: Owner, a: dict) -> None:
        """Put the tree cursor on `a` once the tree has laid out its new lines.

        Put the tree cursor on `a` once the tree has laid out its new lines (a node's line isn't known
        before; by then the subtree may have been rebuilt again, so look the node up then).
        """
        tree = self.main.query_one(Tree)

        def move() -> None:
            if (node := o.nodes.get(id(a))) is not None:
                tree.move_cursor(node)

        tree.call_after_refresh(move)

    # ------------------------------------------------------------------ selection
    def on_tree_node_highlighted(self, ev: Tree.NodeHighlighted) -> None:
        """The tree cursor moved (by the user): New acts on that kind, and a record opens in the form."""
        if not ev.control.has_focus:  # the cursor moved because the tree was rebuilt, not by the user
            return
        d = ev.node.data or {}
        if self._highlight_doc(d):
            return
        if (g := d.get("group")) is not None:  # Common actions, Creatures (or a creatures file), Fighters, ...
            self.new_kind = GROUP_KIND[g]
            self.new_file = d.get("file")
            return
        self._highlight_record(d)

    def _highlight_doc(self, d: dict) -> bool:
        """A scenario, map, object or tileset node (or the Scenarios or Maps group) highlighted: True once handled."""
        if d.get("scenario") is not None:
            if d["scenario"] is not self.scenario or self.mode != "scenario":
                self.select_scenario(d["scenario"])
            self.new_kind = "scenario"
        elif d.get("scenarios"):
            self.new_kind = "scenario"
        elif d.get("map") is not None:
            if d["map"] is not self.map or self.mode != "map":
                self.select_map(d["map"])
            self.new_kind = "map"
        elif d.get("object") is not None:
            if d["object"] is not self.object or self.mode != "object":
                self.select_object(d["object"])
        elif d.get("tileset") is not None:
            if d["tileset"] is not self.tileset_doc or self.mode != "tileset":
                self.select_tileset(d["tileset"])
            self.new_kind = "tileset"
        elif d.get("maps"):
            self.new_kind = "map"
        else:
            return False
        return True

    def _highlight_record(self, d: dict) -> None:
        """An action, a sheet or creature, a category or a common file highlighted."""
        if d.get("action") is not None:
            if d["action"] is not self.action:
                self.select(d["owner"], d["action"])
        elif d.get("owner") and "category" not in d and d["owner"].scope != "common":
            if d["owner"].record() is not self.char:
                self.select_char(d["owner"])
            self.new_kind = KIND_OF_SCOPE[d["owner"].scope]
        elif d.get("owner"):  # a category or a common file: only where New goes, the form stays as it is
            self.new_kind = "action"
            self.new_owner = d["owner"]
            self.new_category = d.get("category") if d.get("category") in R.CATEGORIES else None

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
        elif (lr := self.legend_row_of(ev.input)) is not None:
            self.legend_changed(lr, ev.input)
        elif ev.input.id in ("map-name", "map-tags"):
            self.map_field_changed(ev.input)
        elif ev.input.id in ("scn-name", "scn-tags"):
            self.scenario_field_changed(ev.input)
        elif ev.input.id in ("ent-side", "ent-label", "ent-id"):
            self.entry_field_changed(ev.input)
        elif ev.input.id and ev.input.id[:3] in ("ob-", "wv-"):
            self.rule_field_changed(ev.input)
        elif (ev.input.id and ev.input.id[:3] == "ts-") or (ev.input.id or "").startswith("tile-"):
            self.tileset_field_changed(ev.input)
        elif (rr := self.rule_row_of(ev.input)) is not None:
            self.tile_rule_changed(rr, ev.input)

    def on_text_area_changed(self, ev: TextArea.Changed) -> None:
        """The scenario's briefing changed."""
        if ev.text_area.id == "scn-briefing":
            self.scenario_field_changed(ev.text_area)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the map's width or height: resize."""
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()

    def on_input_blurred(self, ev: Input.Blurred) -> None:
        """Leaving the map's width or height: resize."""
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """The entry list, the tile list or the palette's highlight moved: follow it."""
        if ev.option_list.id == "entries" and ev.option_list.highlighted == ev.option_index:
            return self.entry_highlighted(ev.option.id)
        if ev.option_list.id == "ts-tiles" and ev.option_list.highlighted == ev.option_index:
            return self.tile_highlighted(ev.option.id, user=ev.option_list.has_focus)
        if ev.option_list.id != "palette" or ev.option_list.highlighted != ev.option_index:
            return None  # an event from before the palette was rebuilt
        painter = self.main.query_one("#painter", MapPainter)
        painter.glyph = ev.option.id
        self.show_map_status()
        if self.map is not None:
            self.show_map_summary()
        return None

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A picked value: to the matchup, form, legend, scenario or tileset field it belongs to."""
        if ev.select.id in ("attacker", "defender"):
            self.changed(recompute=True)
        elif row := self.row_of(ev.select):
            self.field_changed(row)
        elif (lr := self.legend_row_of(ev.select)) is not None and ev.value == ev.select.value:
            self.legend_changed(lr, ev.select)
        elif ev.select.id == "scn-map" and ev.value == ev.select.value:
            self.scenario_field_changed(ev.select)
        elif ev.select.id == "ent-lethal" and ev.value == ev.select.value:
            self.entry_field_changed(ev.select)
        elif ev.select.id in ("ob-type", "ob-object", "wv-when") and ev.value == ev.select.value:
            self.rule_field_changed(ev.select)
        elif ev.select.id in ("ts-floor", "ts-sample", "tile-lines") and ev.value == ev.select.value:
            self.tileset_field_changed(ev.select)
        elif (rr := self.rule_row_of(ev.select)) is not None and ev.value == ev.select.value:
            self.tile_rule_changed(rr, ev.select)

    def on_selection_list_selected_changed(self, ev: SelectionList.SelectedChanged) -> None:
        """The objective's who list changed."""
        if ev.selection_list.id == "ob-who":
            self.rule_field_changed(ev.selection_list)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """A tick: to the form, legend, scenario or tileset field it belongs to."""
        if row := self.row_of(ev.checkbox):
            self.field_changed(row)
        elif (lr := self.legend_row_of(ev.checkbox)) is not None:
            self.legend_changed(lr, ev.checkbox)
        elif ev.checkbox.id == "ent-auto":
            self.entry_field_changed(ev.checkbox)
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
            self.fill_owner(self.owner, a)  # re-sort, or move it to its new category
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
            a, [s for s in siblings if s is not a], common, o.scope, kind, self.known_tags(), self.map_feature_tags()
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
            "map": self.map_changed,
            "scenario": self.scenario_changed,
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
    def painter(self) -> MapPainter:
        """The map painter."""
        return self.main.query_one("#painter", MapPainter)

    def legend_row_of(self, w: Widget) -> LegendRow | None:
        """The legend row holding widget `w`, or None."""
        return next((x for x in [w, *w.ancestors] if isinstance(x, LegendRow)), None)

    def select_map(self, doc: MapDoc) -> None:
        """Edit a map in the middle panel: name, tags, size, the painter, the palette and the legend."""
        self.owner = self.new_owner = None
        self.action, self.char, self.map = None, None, doc
        self.mode, self.new_kind = "map", "map"
        self.main.query_one("#forms", ContentSwitcher).current = "form-map"
        self.show_matchup(on=False)
        self.painter().anchor = self.painter().tool = None
        self.refresh_map_form()
        self.show_json()
        self.sub_title = f"map: {doc.source.rel}"
        self.map_changed(now=True)

    def refresh_map_form(self, *, legend: bool = True) -> None:
        """Every widget of the map form from the map's data (after a load, an undo, a JSON apply...)."""
        doc, main = self.map, self.main
        data = doc.data
        main.query_one("#map-name", Input).value = data.get("name") if isinstance(data.get("name"), str) else ""
        tags = data.get("tags")
        main.query_one("#map-tags", Input).value = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        self.show_size()
        if legend:
            self.rebuild_legend_rows()
        self.rebuild_palette()
        self.painter().show(data)

    def show_size(self) -> None:
        """The map's width and height in their fields."""
        w, h = map_size(self.map.data) or ("", "")
        self.main.query_one("#map-w", Input).value = str(w)
        self.main.query_one("#map-h", Input).value = str(h)

    def legend(self) -> dict:
        """The open map's legend ({} when it isn't an object)."""
        lg = self.map.data.get("legend")
        return lg if isinstance(lg, dict) else {}

    def rebuild_palette(self) -> None:
        """The palette: `.` floor first, then the legend's glyphs in file order.

        `.` floor first, then the legend's glyphs in file order; the painting glyph stays selected when it still
        exists (else floor).
        """
        lg = self.legend()
        glyphs = ["."] + [g for g in lg if g != "."]
        pal = self.main.query_one("#palette", OptionList)
        painter = self.painter()
        if painter.glyph not in glyphs:
            painter.glyph = "."
        pal.clear_options()

        def label(g: str) -> Text:
            e = lg.get(g) if isinstance(lg.get(g), dict) else FLOOR
            return Text.assemble(("· " if g == "." else g * 2, "bold"), f"  {g}  {e.get('name', '?')}")

        pal.add_options([Option(label(g), id=g) for g in glyphs])
        pal.highlighted = glyphs.index(painter.glyph)

    def rebuild_legend_rows(self) -> None:
        """A row per legend entry of the open map."""
        box = self.main.query_one("#legend-rows", VerticalScroll)
        for r in box.query(LegendRow):
            r.gone = True
            r.remove()
        box.mount_all([LegendRow(self.map, g, self.tileset) for g, e in self.legend().items() if isinstance(e, dict)])

    def mark_map_dirty(self, doc: MapDoc | None = None) -> None:
        """Mark the map (default the open one) unsaved."""
        (doc or self.map).source.dirty = True
        self.show_dirty()

    def after_map_edit(self, *, rows: bool = True, legend: bool = False) -> None:
        """A change to the map's rows or legend: redraw, mark unsaved, lint."""
        self.mark_map_dirty()
        if legend:
            self.rebuild_legend_rows()
            self.rebuild_palette()
        if rows or legend:
            self.painter().show(self.map.data)
        self.show_size()
        self.show_json()
        self.map_changed()

    def map_stroke(self, cells: list[tuple[int, int]]) -> None:
        """A paint stroke on `cells`: one undo step, then redraw and lint."""
        if self.map is None or self.painter().grid is None:
            return
        if self.map.paint(cells, self.painter().glyph):
            self.after_map_edit()

    def map_picked(self, glyph: str) -> None:
        """The eyedropper: the palette follows."""
        pal = self.main.query_one("#palette", OptionList)
        idx = next((i for i in range(pal.option_count) if pal.get_option_at_index(i).id == glyph), None)
        if idx is not None:
            pal.highlighted = idx
        self.show_map_summary()

    def action_map_undo(self) -> None:
        """ctrl+z on a map: undo."""
        if self.mode == "map" and self.map.step_back():
            self.after_map_edit(legend=True)
        elif self.mode == "map":
            self.notify("Nothing to undo")

    def action_map_redo(self) -> None:
        """ctrl+y on a map: redo."""
        if self.mode == "map" and self.map.step_forward():
            self.after_map_edit(legend=True)
        elif self.mode == "map":
            self.notify("Nothing to redo")

    def map_field_changed(self, inp: Input) -> None:
        """Name and scene tags; untouched values write nothing back."""
        data = self.map.data if self.mode == "map" else None
        if data is None:
            return
        if inp.id == "map-name":
            if inp.value == data.get("name"):
                return
            data["name"] = inp.value
            self.map.node.set_label(self.map.label)
        else:
            new = [t.strip() for t in inp.value.split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []) and (new or "tags" not in data):
                return
            if new:
                data["tags"] = new
            else:
                data.pop("tags", None)
        self.mark_map_dirty()
        self.show_json()
        self.map_changed()

    def legend_changed(self, row: LegendRow, w: Input | Select | Checkbox) -> None:
        """A legend row's field changed: write it into its entry, then redraw and lint."""
        doc = self.map
        lg = self.legend() if doc is not None else {}
        if row.gone or row.doc is not doc or row.glyph not in lg:
            return None
        e = lg[row.glyph]
        if w is row.g:
            return self.rename_glyph(row, w.value)
        edit = self._legend_edit(row, w)
        if edit is None or not edit(row, w, doc, e):
            return None
        self.mark_map_dirty()
        self.show_json()
        self.map_changed()
        return None

    def _legend_edit(self, row: LegendRow, w: Input | Select | Checkbox) -> Callable[..., bool] | None:
        """The legend_changed() step for the field `w` is on a legend row (None for another widget)."""
        for field_w, edit in (
            (row.name_in, self._legend_name),
            (row.tags_in, self._legend_tags),
            (row.blocks, self._legend_blocks),
            (row.hidden, self._legend_hidden),
            (row.cost_in, self._legend_cost),
            (row.tile, self._legend_tile),
            (row.opaque, self._legend_opaque),
            (row.cover, self._legend_cover),
        ):
            if w is field_w:
                return edit
        return None

    # Each _legend_<field> applies a legend row's edit to its entry `e`: True when it changed (the map is then dirty).
    def _legend_name(self, _row: LegendRow, w: Input | Select | Checkbox, _doc: MapDoc, e: dict) -> bool:
        if w.value == e.get("name"):
            return False
        e["name"] = w.value
        self.rebuild_palette()
        return True

    def _legend_tags(self, row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = [t.strip() for t in w.value.split(",") if t.strip()]
        if new == (e.get("tags") if isinstance(e.get("tags"), list) else []):
            return False
        e["tags"] = new  # an empty list is written as [] (the shipped maps' style)
        row.tile.prompt = row.default_prompt()
        self.painter().show(doc.data)  # the tags may pick another tile
        return True

    def _legend_blocks(self, row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        if w.value == bool(e.get("blocks")):
            return False
        doc.snapshot()
        if w.value:
            e["blocks"] = True
        else:
            e.pop("blocks", None)
        row.tile.prompt = row.default_prompt()
        self.painter().show(doc.data)
        return True

    def _legend_hidden(self, row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        if w.value == bool(e.get("hidden")):
            return False
        if w.value and (
            e.get("blocks") or (isinstance(e.get("cost"), int) and e["cost"] > 1) or e.get("opaque") or e.get("cover")
        ):
            w.value = False
            rule = HIDDEN_COVER if e.get("cover") else HIDDEN_RULE
            self.notify(f"legend {row.glyph!r}: {rule}", severity="error")
            return False
        doc.snapshot()
        if w.value:
            e["hidden"] = True
        else:
            e.pop("hidden", None)
        self.painter().show(doc.data)
        return True

    def _legend_cost(self, _row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        text = w.value.strip()
        try:
            new = int(text) if text else None
        except ValueError:
            return False  # half typed ("-"): wait for a number
        if not _set_legend_key(doc, e, "cost", new):  # empty: 1, the default
            return False
        self.painter().show(doc.data)
        return True

    def _legend_tile(self, _row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else w.value
        if not _set_legend_key(doc, e, "tile", new):  # None: the default, the tileset's rules
            return False
        self.painter().show(doc.data)
        return True

    def _legend_opaque(self, _row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else w.value == "opaque"
        return _set_legend_key(doc, e, "opaque", new)  # None: unset, as blocks

    def _legend_cover(self, row: LegendRow, w: Input | Select | Checkbox, doc: MapDoc, e: dict) -> bool:
        new = None if w.value is Select.NULL else int(w.value)
        if new == e.get("cover") and (new is not None or "cover" not in e):
            return False
        if new and e.get("hidden"):
            w.value = Select.NULL
            self.notify(f"legend {row.glyph!r}: {HIDDEN_COVER}", severity="error")
            return False
        doc.snapshot()
        if new is None:
            e.pop("cover", None)  # unset: no cover
        else:
            e["cover"] = new
        return True

    def open_legend_detail(self, row: LegendRow) -> None:
        """more… on a legend row: its effects, spent name and light in LegendDetailScreen; Apply is one undo step."""
        doc, g = self.map, row.glyph
        if row.gone or row.doc is not doc or not isinstance(self.legend().get(g), dict):
            return

        def done(new: dict | None) -> None:
            if new is None or self.map is not doc or not isinstance(self.legend().get(g), dict):
                return
            e = self.legend()[g]
            if new == e:
                return
            doc.snapshot()
            e.clear()
            e.update(new)
            self.after_map_edit(legend=True)

        self.push_screen(LegendDetailScreen(g, self.legend()[g]), done)

    def rename_glyph(self, row: LegendRow, new: str) -> None:
        """A legend entry's glyph changed: its cells follow (one undo step). A taken or blank glyph is refused."""
        old, lg = row.glyph, self.legend()
        if new in (old, ""):
            return None
        if len(new) != 1 or not new.isprintable() or new.isspace():
            row.g.value = old
            return self.notify(f"{new!r} can't be a glyph: one printable character", severity="error")
        if new in lg:
            row.g.value = old
            name = lg[new].get("name", "?") if isinstance(lg[new], dict) else "?"
            return self.notify(f'`{new}` is already "{name}"', severity="error")
        doc = self.map
        doc.snapshot()
        doc.data["legend"] = {(new if g == old else g): e for g, e in lg.items()}
        if isinstance(doc.data.get("rows"), list):
            doc.data["rows"] = [r.replace(old, new) if isinstance(r, str) else r for r in doc.data["rows"]]
        row.glyph = new
        if self.painter().glyph == old:
            self.painter().glyph = new
        self.after_map_edit()
        self.rebuild_palette()
        return None

    def add_legend(self) -> None:
        """`+ add feature`: a new legend entry on the first free glyph."""
        if self.mode != "map" or not isinstance(self.map.data.get("legend"), dict):
            return None
        lg = self.legend()
        g = next((c for c in NEW_GLYPHS if c not in lg), None)
        if g is None:
            return self.notify("No free glyph left", severity="warning")
        self.map.snapshot()
        lg[g] = {"name": "new feature", "tags": []}
        self.after_map_edit(rows=False, legend=True)
        return None

    def remove_legend(self, row: LegendRow) -> None:
        """Remove an entry; one whose glyph is on the map asks first and turns those cells into floor."""
        doc, g = self.map, row.glyph
        if row.gone or row.doc is not doc or g not in self.legend():
            return None

        def go(yes: bool | None = True) -> None:  # noqa: FBT001, FBT002  Textual passes a screen result positionally
            if not yes or g not in self.legend():
                return
            doc.snapshot()
            if isinstance(doc.data.get("rows"), list):
                doc.data["rows"] = [r.replace(g, ".") if isinstance(r, str) else r for r in doc.data["rows"]]
            del doc.data["legend"][g]
            self.after_map_edit(legend=True)

        rows = doc.data.get("rows") if isinstance(doc.data.get("rows"), list) else []
        if g != "." and any(isinstance(r, str) and g in r for r in rows):
            name = self.legend()[g].get("name", "?")
            return self.push_screen(
                ConfirmScreen(
                    f"`{g}` ({name}) is on the map: its cells become floor. Remove it? (Not saved until ctrl+s)",
                    "Remove",
                ),
                go,
            )
        go()
        return None

    def apply_size(self) -> None:
        """Width / height (on Enter or leaving the field): grow or crop the map.

        Width / height (on Enter or leaving the field): grow with floor on the right and at the bottom, crop
        there (asking first when a cropped cell isn't floor).
        """
        if self.mode != "map" or self.size_pending:
            return None
        data = self.map.data
        cur = map_size(data)
        try:
            w, h = (int(self.main.query_one(f"#map-{k}", Input).value) for k in ("w", "h"))
        except ValueError:
            return self.show_size() if cur else None
        if cur is None:
            self.notify("Fix the rows in the JSON tab first", severity="error")
            return self.show_size()
        if (w, h) == cur:
            return None
        if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
            self.notify(f"Width and height go from 1 to {MAX_SIDE}", severity="error")
            return self.show_size()
        return self._resize_map(data, w, h)

    def _resize_map(self, data: dict, w: int, h: int) -> object:
        """apply_size() to a valid new size: resized now, or once a crop that loses cells is confirmed."""
        doc = self.map

        def go(yes: bool | None = True) -> None:  # noqa: FBT001, FBT002  Textual passes a screen result positionally
            self.size_pending = False
            if not yes or self.map is not doc:
                return self.show_size() if self.map is doc else None
            doc.snapshot()
            doc.data["rows"] = resize_rows(doc.data["rows"], w, h)
            self.after_map_edit()
            return None

        rows = data["rows"]
        lost = sum(g != "." for y, r in enumerate(rows) for x, g in enumerate(r) if x >= w or y >= h)
        if lost:
            self.size_pending = True
            return self.push_screen(
                ConfirmScreen(
                    f"Cropping to {w}x{h} loses {lost} cell{'s' if lost != 1 else ''} that aren't floor. Crop? (Not "
                    "saved until ctrl+s)",
                    "Crop",
                ),
                go,
            )
        go()
        return None

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """balance.lint_map() with the other maps' names and every action the editor holds (unsaved ones too)."""
        others = [d.data.get("name") for d in self.maps if d is not doc]
        return B.lint_map(doc.data, others, [a for o in self.owners for a in o.actions], tileset=self.tileset)

    def map_changed(self, *, now: bool = False) -> None:
        """Lint the open map into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self._debounce("_map_timer", self.show_map_problems, now=now)

    def _debounce(self, timer: str, show: Callable[[], None], *, now: bool) -> None:
        """Stop the pending lint timer `timer` names; then `show` now, or in 0.2 s (map, scenario, tileset)."""
        if getattr(self, timer) is not None:
            getattr(self, timer).stop()
            setattr(self, timer, None)
        if now:
            return show()
        setattr(self, timer, self.set_timer(0.2, show))
        return None

    def show_map_problems(self) -> None:
        """Lint the open map into #problems and show its summary."""
        self._show_problems("map", self.map, self.map_problems, self.show_map_summary)

    def _show_problems(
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

    def show_map_summary(self) -> None:
        """Size, cells to stand on and blocking, exits, connected regions, and the selected glyph's entry."""
        if self.mode != "map" or (box := self.stats_box()) is None:
            return
        doc, grid = self.map, self.painter().grid
        t = Text()
        t.append(f"{doc.name}", "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        if grid is None:
            box.update(t.append("The rows or the legend are broken: no summary.\n", "yellow"))
            return
        cells = grid["cells"].values()
        stand = sum(not c["blocks"] for c in cells)
        exits = [
            R.fmt_cell(c)
            for c, e in sorted(grid["cells"].items(), key=lambda i: (i[0][1], i[0][0]))
            if "exit" in e["tags"]
        ]
        regions = B.map_regions(grid)
        t.append("Size ", "bold").append(f"{grid['w']}x{grid['h']}\n")
        t.append("Cells ", "bold").append(f"{stand} to stand on, {len(grid['cells']) - stand} blocking")
        if hidden := len(grid.get("hidden_cells", ())):
            t.append(f", {hidden} hidden (traps the fight sees as floor)")
        t.append("\n")
        t.append("Exits ", "bold").append(
            (f"{len(exits)}: " + ", ".join(exits[:EXITS_SHOWN]) + (" ..." if len(exits) > EXITS_SHOWN else ""))
            if exits
            else "none"
        )
        t.append("\n")
        t.append("Regions ", "bold").append(", ".join(str(len(r)) for r in regions[:8]) or "none")
        t.append(" (cells you can walk between)\n" if len(regions) > 1 else "\n", "dim")
        g = self.painter().glyph
        e = self.legend().get(g) if isinstance(self.legend().get(g), dict) else (FLOOR if g == "." else {})
        t.append("\nPainting ", "bold").append(f"{g}  {e.get('name', '?')}")
        extra = [f"tags {', '.join(e['tags'])}"] if e.get("tags") else []
        extra += ["blocks"] if e.get("blocks") else []
        extra += [terrain_words(e)] if terrain_words(e) else []
        t.append(f"  ({'; '.join(extra)})\n" if extra else "\n", "dim")
        t.append("\nTiles ", "bold").append(f"({self.tileset['name']})\n", "dim")
        for g, x in self.legend().items():
            if isinstance(x, dict):
                name, how = resolved_tile(self.tileset, g, x)
                t.append(f"  {g}  {x.get('name', '?')}: ").append(f"{name} ({how})\n", "dim")
        terrain = [(g, x) for g, x in self.legend().items() if isinstance(x, dict) and terrain_words(x)]
        if terrain:
            t.append("\nTerrain\n", "bold")
            for g, x in terrain:
                t.append(f"  {g}  {x.get('name', '?')}: ").append(terrain_words(x) + "\n", "dim")
        t.append(
            "\nSaving a map changes no saved fight (fight.state, fight.settings): a fight resumed on it "
            "loads the new version.\n",
            "dim",
        )
        box.update(t)

    def show_map_status(self) -> None:
        """The line above the painter: the cursor's cell, the glyph and the tool being drawn."""
        if self.mode != "map":
            return
        try:
            line = self.main.query_one("#map-status", Static)
        except NoMatches:
            return
        p = self.painter()
        t = Text()
        if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
            t.append(f"{R.fmt_cell(p.cursor)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
        t.append("painting ", "dim").append(p.glyph, "bold")
        if p.anchor is not None:
            t.append(
                f"   {p.tool} from {R.fmt_cell(p.anchor)}: {TOOL_KEYS[p.tool]} again to apply, Esc to drop", "cyan"
            )
        else:
            t.append("   space paint, r fill, o outline, - line, e pick, ctrl+z undo", "dim")
        line.update(t)

    def map_name_taken(self, name: str, doc: MapDoc | None = None) -> bool:
        """Whether another map than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.maps)

    def map_file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a map the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.maps)

    def check_new_map(self, name: str, w: int, h: int, *, walls: bool) -> str | None:
        """Why a new map's name or size won't do, or None."""
        if not name:
            return "A map needs a name."
        if self.map_name_taken(name):
            return f"Another map is named {name!r}."
        if why := _new_map_size_problem(w, h, walls=walls):
            return why
        if self.maps_root is None:
            return "No maps folder (--maps)."
        path = self.maps_root / f"{slug(name)}.json"
        if self.map_file_taken(path):
            return f"{path.name} already exists."
        return None

    def new_map(self) -> None:
        """New map: ask its name and size, then add it."""

        def done(r: dict | None) -> None:
            if r:
                data = new_map_data(r["name"], r["w"], r["h"], walls=r["walls"])
                self.add_map(data, self.maps_root / f"{slug(r['name'])}.json")

        self.push_screen(NewMapScreen(self.check_new_map), done)

    def copy_map(self) -> None:
        """The open map as "<name> copy", in a free file of the top-level maps folder; written on save."""
        src = self.map
        if self.maps_root is None:
            return self.notify("No maps folder (--maps)", severity="error")
        self._copy_doc(src, self.maps_root, self.map_name_taken, self.map_file_taken, self.add_map)
        return None

    @staticmethod
    def _copy_doc(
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

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self._add_doc(
            "map",
            data,
            path,
            like=like,
            root=self.maps_root,
            make=MapDoc,
            docs=self.maps,
            node=self.maps_node,
            select=self.select_map,
        )

    def _add_doc(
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

    def _json_object(self, what: str) -> dict | None:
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

    def apply_map_json(self) -> None:
        """Apply the JSON tab to the open map (one undo step)."""
        if (new := self._json_object("a map")) is None:
            return
        doc = self.map
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        self.mark_map_dirty()
        doc.node.set_label(("* " if doc.source.dirty else "") + doc.label)
        self.select_map(doc)
        self.notify("JSON applied")

    # ------------------------------------------------------------------ scenarios
    def placer(self) -> ScenarioPlacer:
        """The scenario placer."""
        return self.main.query_one("#placer", ScenarioPlacer)

    def scenario_map_bases(self) -> tuple:
        """Where a scenario's map is looked for after its own folder: the editor's maps folder, then the project."""
        return R.scenario_map_bases() if self.maps_root is None else (self.maps_root, paths.ROOT)

    def scenario_sheet_bases(self) -> tuple:
        """... and a preset's sheet: the folder holding the editor's fighters folder, then the project."""
        return R.scenario_sheet_bases() if self.fighters_root is None else (Path(self.fighters_root).parent, paths.ROOT)

    def map_doc_at(self, p: str | Path) -> MapDoc | None:
        """The map the editor holds at file `p`, or None."""
        key = Path(p).resolve()
        return next((d for d in self.maps if d.source.path.resolve() == key), None)

    def sheet_owner_at(self, p: str | Path) -> Owner | None:
        """The sheet the editor holds at file `p`, or None."""
        key = Path(p).resolve()
        return next((o for o in self.owners if o.scope == "sheet" and o.source.path.resolve() == key), None)

    def scenario_map(self, doc: ScenarioDoc) -> MapDoc | None:
        """The editor's map a scenario names (R.resolve_scenario_path()'s order, with the editor's folders)."""
        raw = doc.data.get("map")
        return _resolve_in(doc, raw, self.scenario_map_bases, self.map_doc_at)

    def preset_owner(self, doc: ScenarioDoc, raw: object) -> Owner | None:
        """The fighter a preset's `sheet` names (the editor's), or None."""
        return _resolve_in(doc, raw, self.scenario_sheet_bases, self.sheet_owner_at)

    @staticmethod
    def ref_to(path: Path, base: Path | None, folder: Path) -> str:
        """How a scenario writes a file: relative to `base` when it is inside it, else to the scenario's folder."""
        path = path.resolve()
        if base is not None:
            try:
                return path.relative_to(Path(base).resolve()).as_posix()
            except ValueError:
                pass
        return Path(os.path.relpath(path, folder.resolve())).as_posix()

    def map_ref(self, folder: Path, mdoc: MapDoc) -> str:
        """How a scenario in `folder` names map `mdoc`."""
        return self.ref_to(mdoc.source.path, self.maps_root, folder)

    def sheet_ref(self, folder: Path, o: Owner) -> str:
        """How a scenario in `folder` names the sheet of `o`."""
        base = None if self.fighters_root is None else Path(self.fighters_root).parent
        return self.ref_to(o.source.path, base, folder)

    def creature_templates(self) -> list:
        """Every creature template the editor holds."""
        return [o.creature for o in self.owners if o.scope == "creature"]

    def entry_names(self, doc: ScenarioDoc, data: dict | None = None) -> dict:
        """A name for every entry of the scenario, as it will be in the fight.

        {sel: name}: a preset's name as it will be in the fight (a sheet's name, a creature's with its number), a
        slot's `S1`, `S2`..., a wave fighter's as it will arrive (creatures numbered after the presets and the waves
        before).
        """
        data = doc.data if data is None else data
        by_id = {t.get("id"): t for t in self.creature_templates()}
        out, n = {}, {}

        def name_of(e: dict) -> str:
            if e.get("sheet"):
                o = self.preset_owner(doc, e["sheet"])
                name = o.source.data.get("name") if o is not None else None
                return name if isinstance(name, str) and name else Path(str(e["sheet"])).stem
            cid = str(e.get("creature"))
            k = n[cid] = n.get(cid, 0) + 1
            base = (by_id.get(cid) or {}).get("name") or cid
            return base if k == 1 else f"{base} {k}"

        for i, e in enumerate(data.get("fighters") or []):
            if isinstance(e, dict):
                out[("fighters", i)] = name_of(e)
        for i, _e in enumerate(data.get("slots") or []):
            out[("slots", i)] = f"S{i + 1}"
        for wi, w in enumerate(data.get("waves") or [] if isinstance(data.get("waves"), list) else []):
            for fi, e in enumerate(w.get("fighters") or [] if isinstance(w, dict) else []):
                if isinstance(e, dict):
                    out[("wave_fighters", wi, fi)] = name_of(e)
        return out

    def lint_label(self, names: dict, data: dict, sel: tuple) -> str:
        """An entry as balance.lint_scenario() names it.

        An entry as balance.lint_scenario() names it ("Guard dog", "slot 'First in'", "iron pipe", "wave 1: Wolf
        3").
        """
        e = ScenarioDoc.entry_of(data, sel)
        if sel[0] == "slots":
            return f"slot {e.get('label')!r}"
        if sel[0] == "objects":
            return str(e.get("name"))
        if sel[0] == "wave_fighters":
            return f"wave {sel[1] + 1}: {names.get(sel, '?')}"
        return names.get(sel, "?")

    def cell_problem(self, doc: ScenarioDoc, data: dict, sel: tuple, cell: tuple[int, int]) -> str | None:
        """Why entry `sel` of `data` can't stand on `cell`, in the lint's words; None: fine.

        Why entry `sel` of `data` can't stand on `cell`, in the lint's words (off the map, a blocking cell, a
        cell another preset or slot holds; objects and wave fighters only the first two); None: fine.
        """
        grid = self.placer().grid
        if grid is None:
            return "the map can't be drawn: fix it first"
        names = self.entry_names(doc, data)
        label = self.lint_label(names, data, sel)
        if cell not in grid["cells"]:
            return f"{label}: cell {R.fmt_cell(cell)} is off the map ({grid['w']}x{grid['h']})"
        if grid["cells"][cell]["blocks"]:
            return f"{label}: cell {R.fmt_cell(cell)} blocks ({grid['cells'][cell]['name']})"
        if sel[0] in ("objects", "wave_fighters"):
            return None
        for kind in ("fighters", "slots"):
            for i, e in enumerate(data.get(kind) or []):
                if (kind, i) != sel and cell_of(e) == cell:
                    return f"{self.lint_label(names, data, (kind, i))} and {label} share cell {R.fmt_cell(cell)}"
        return None

    def select_scenario(self, doc: ScenarioDoc) -> None:
        """Edit a scenario in the middle panel: name, tags, map, briefing, the placer and the entry list."""
        self.owner = self.new_owner = None
        self.action, self.char, self.map = None, None, None
        if doc is not self.scenario:
            self.entry = None
            self.placer().side_colors.clear()
            self.placer().cursor = None
        self.scenario = doc
        self.mode, self.new_kind = "scenario", "scenario"
        self.main.query_one("#forms", ContentSwitcher).current = "form-scenario"
        self.show_matchup(on=False)
        self.placer().zoning, self.placer().anchor = False, None
        self.refresh_scenario_form()
        self.show_json()
        self.sub_title = f"scenario: {doc.source.rel}"
        self.scenario_changed(now=True)

    def refresh_scenario_form(self) -> None:
        """Every widget of the scenario form from its data (after a load, an undo, a JSON apply...)."""
        doc, main, data = self.scenario, self.main, self.scenario.data
        main.query_one("#scn-name", Input).value = data.get("name") if isinstance(data.get("name"), str) else ""
        tags = data.get("tags")
        main.query_one("#scn-tags", Input).value = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        brief = main.query_one("#scn-briefing", TextArea)
        text = data.get("briefing") if isinstance(data.get("briefing"), str) else ""
        if brief.text != text:
            brief.load_text(text)
        self.show_map_select()
        if self.entry is not None and doc.entry(self.entry) is None:
            self.entry = None
        if self.entry is None:
            self.entry = next(((k, 0) for k in SCENARIO_LISTS if doc.entries(k)), None)
            if (cell := self.entry_cell(self.entry)) is not None:
                self.placer().cursor = cell
        self.refresh_placer(refit=True)
        self.rebuild_entries()
        self.show_entry_fields()

    def show_map_select(self) -> None:
        """The map Select: the editor's maps by name.

        The map Select: the editor's maps by name; the one the scenario names keeps its written value (so
        showing it writes nothing back); a map that isn't the editor's is listed as written.
        """
        doc = self.scenario
        raw = doc.data.get("map")
        cur = self.scenario_map(doc)
        folder = doc.source.path.resolve().parent
        opts = [(m.label, raw if m is cur else self.map_ref(folder, m)) for m in self.maps]
        if isinstance(raw, str) and raw and cur is None:
            opts.append((f"{raw} (not one of the editor's maps)", raw))
        sel = self.main.query_one("#scn-map", Select)
        with sel.prevent(Select.Changed):
            sel.set_options(opts)
            if isinstance(raw, str) and raw:
                sel.value = raw
            else:
                sel.clear()

    def entry_zone(self, sel: tuple | None) -> tuple | None:
        """The zone an entry marks: a slot's or a wave fighter's `zone`, a reach objective's, an `entered` trigger's."""
        e = self.scenario.entry(sel) if self.scenario is not None else None
        if e is None:
            return None
        if sel[0] == "waves":
            when = e.get("when") if isinstance(e.get("when"), dict) else {}
            return zone_of({"zone": when.get("entered")})
        return zone_of(e)

    def entry_cell(self, sel: tuple | None) -> tuple | None:
        """The cell an entry stands on (a zone's first corner), or None."""
        e = self.scenario.entry(sel) if self.scenario is not None else None
        if e is None:
            return None
        z = self.entry_zone(sel)
        return cell_of(e) or (z[:2] if z else None)

    def selected_wave(self) -> int | None:
        """The wave the selection is in (the wave itself or one of its fighters), else None."""
        if self.entry and self.entry[0] in ("waves", "wave_fighters") and self.scenario.entry(("waves", self.entry[1])):
            return self.entry[1]
        return None

    def refresh_placer(self, *, refit: bool = False) -> None:
        """Draw the scenario on its map.

        Draw the scenario on its map: the stand-ins (presets by name, slots S1..., fresh sheets on their cells,
        full HP and no conditions, so no fade and no marker; the selected wave's fighters on WAVE_BG), the objects,
        the slot zones (and the selected objective's or trigger's) and the selection.
        """
        doc, placer = self.scenario, self.placer()
        mdoc = self.scenario_map(doc)
        grid = paint_grid(mdoc.data) if mdoc is not None else None
        raw = doc.data.get("map")
        placer.empty = (
            f"The map {mdoc.name!r} is broken: fix it in its form."
            if mdoc is not None
            else f"No map {raw!r} among the editor's maps: pick one above."
            if raw
            else "Pick a map above."
        )
        old = placer.grid
        placer.grid = grid
        placer.rows = mdoc.data["rows"] if grid is not None else None
        placer.shade = set(grid["cells"]) if grid is not None else set()
        if grid is None:
            placer.stubs, placer.objects, placer.zones, placer.selected = [], [], set(), set()
            placer.waves = set()
            placer.zoning, placer.anchor = False, None
            return placer.draw()
        if placer.cursor is not None and placer.cursor not in grid["cells"]:
            placer.cursor = (min(placer.cursor[0], grid["w"] - 1), min(placer.cursor[1], grid["h"] - 1))
        names = self.entry_names(doc)
        wave = self.selected_wave()
        stubs, wave_cells = [], set()
        sels = [(k, i) for k in ("fighters", "slots") for i in range(len(doc.data.get(k) or []))]
        if wave is not None:
            sels += [("wave_fighters", wave, i) for i in range(len(doc.waves()[wave].get("fighters") or []))]
        for sel in sels:
            e = doc.entry(sel)
            cell = cell_of(e) if e is not None else None
            if cell is None or cell not in grid["cells"]:
                continue
            side = e.get("side") if isinstance(e.get("side"), str) and e.get("side") else None
            stubs.append(
                {
                    "name": names.get(sel, "?"),
                    "side": side,
                    "current_status": {"hp": 1, "max_hp": 1, "conditions": {}, "position": list(cell)},
                }
            )
            if sel[0] == "wave_fighters":
                wave_cells.add(cell)
        placer.stubs, placer.waves = stubs, wave_cells
        kinds = {o["name"].lower(): o for o in self.object_templates() if isinstance(o.get("name"), str)}
        placer.objects = [
            {
                "name": e.get("name"),
                "tags": (kinds.get(str(e.get("name")).lower()) or {}).get("tags", []),
                "at": list(cell_of(e)),
            }
            for e in doc.entries("objects")
            if cell_of(e) is not None
        ]

        def cells(z: tuple | None) -> set:
            return {c for c in rect_cells(z[:2], z[2:]) if c in grid["cells"]} if z else set()

        zones = set()
        for e in doc.entries("slots"):
            zones |= cells(zone_of(e))
        sel = self.entry
        if sel is not None and sel[0] in ("objectives", "waves"):
            zones |= cells(self.entry_zone(sel))  # a reach objective's or an entered trigger's, while selected
        placer.zones = zones
        e = doc.entry(sel)
        placer.selected = (
            set()
            if e is None or (sel and sel[0] in ("objectives", "waves"))
            else {cell_of(e)}
            if cell_of(e) is not None
            else cells(zone_of(e))
        )
        if refit or old is None or (old["w"], old["h"]) != (grid["w"], grid["h"]):
            self.fit_scenario_body()
            placer.fit()
        placer.draw()
        return None

    def fit_scenario_body(self) -> None:
        """Fit the placer to the form: the whole map beside or above the entry list when it fits.

        The placer shows the whole map whenever 2 x width by height cells fit the form: beside the entry list
        when both fit side by side, else above it (the body `stacked`, the placer as tall as the map); a map too big
        for either stays beside the list, through the window or the overview.
        """
        body, placer = self.main.query_one("#scn-body"), self.placer()
        size, grid = body.content_size, placer.grid
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.call_after_refresh(self.fit_scenario_body) if self.mode == "scenario" else None
        need_w, need_h = (2 * grid["w"] + 2, grid["h"] + 2) if grid is not None else (0, 0)
        stacked = (
            grid is not None
            and need_w + ENTRIES_W > size.width
            and need_w <= size.width
            and need_h + STACK_ENTRIES <= size.height
        )
        if stacked:
            placer.styles.height = need_h
        else:
            placer.styles.height = None
        body.set_class(stacked, "stacked")
        return None

    def entry_label(self, doc: ScenarioDoc, names: dict, sel: tuple) -> str:
        """The entry list's line for entry `sel`."""
        e = doc.entry(sel)
        kind = sel[0]
        if e is None:
            return f"{KIND_WORD.get(kind, kind)}: ?"
        if kind == "objects":
            return f"Object: {e.get('name')} {where_text(e)}"
        if kind == "objectives":
            return f"Objective {sel[1] + 1}: {objective_words(e)}"
        if kind == "waves":
            return f'Wave {sel[1] + 1}: {wave_trigger(e)}  "{e.get("message", "")}"'
        return _people_label(e, kind, names, sel)

    def entry_sels(self, doc: ScenarioDoc) -> list:
        """Every entry in the entry list's order.

        Every entry in the entry list's order: presets, slots, objects, objectives, then each wave followed by
        its fighters.
        """
        out = [
            (k, i)
            for k in (*SCENARIO_LISTS, "objectives")
            for i in range(len(doc.data.get(k) or []))
            if isinstance(doc.data.get(k), list) and isinstance(doc.data[k][i], dict)
        ]
        for wi, w in enumerate(doc.data.get("waves") or [] if isinstance(doc.data.get("waves"), list) else []):
            if not isinstance(w, dict):
                continue
            out.append(("waves", wi))
            fs = w.get("fighters") if isinstance(w.get("fighters"), list) else []
            out += [("wave_fighters", wi, fi) for fi, f in enumerate(fs) if isinstance(f, dict)]
        return out

    @staticmethod
    def sel_id(sel: tuple) -> str:
        """The entry list's option id of entry `sel`."""
        return ":".join(map(str, sel))

    def rebuild_entries(self) -> None:
        """The entry list, the selected entry highlighted.

        The entry list (presets, slots, objects, objectives, waves and their fighters), the selected entry
        highlighted; with no objectives, a line says the default.
        """
        doc = self.scenario
        names = self.entry_names(doc)
        ol = self.main.query_one("#entries", OptionList)
        sels = self.entry_sels(doc)
        opts = [Option(self.entry_label(doc, names, s), id=self.sel_id(s)) for s in sels]
        if not doc.entries("objectives"):
            at = next((i for i, s in enumerate(sels) if s[0] in ("waves",)), len(sels))
            opts.insert(at, Option(Text(NO_OBJECTIVES, "dim italic"), disabled=True))
        ol.clear_options()
        ol.add_options(opts)
        ids = [o.id for o in opts]
        key = self.sel_id(self.entry) if self.entry else None
        if key in ids:
            ol.highlighted = ids.index(key)

    def entry_highlighted(self, oid: str | None) -> None:
        """An entry picked in the list: the placer's cursor goes to it and its fields show."""
        if self.mode != "scenario" or self.scenario is None or not oid:
            return
        kind, *rest = oid.split(":")
        sel = (kind, *map(int, rest))
        if sel == self.entry or self.scenario.entry(sel) is None:
            return
        self.entry = sel
        placer = self.placer()
        placer.zoning, placer.anchor = False, None
        if (cell := self.entry_cell(sel)) is not None:
            placer.cursor = cell
            placer.reveal(cell)
        self.refresh_placer()
        self.show_entry_fields()

    def scenario_sides(self, data: dict | None = None) -> list:
        """The sides the scenario's presets, slots and wave fighters are on, in order (the side fields offer them)."""
        data = self.scenario.data if data is None else data
        entries = [e for k in ("fighters", "slots") for e in (data.get(k) or []) if isinstance(e, dict)]
        for w in data.get("waves") or [] if isinstance(data.get("waves"), list) else []:
            entries += [f for f in (w.get("fighters") or []) if isinstance(f, dict)] if isinstance(w, dict) else []
        return list(dict.fromkeys(e["side"] for e in entries if isinstance(e.get("side"), str) and e["side"]))

    def show_entry_fields(self) -> None:
        """The entry fields for the selected entry: the lines it takes and their values."""
        main, doc = self.main, self.scenario
        e = doc.entry(self.entry) if doc else None
        kind = self.entry[0] if e is not None else None
        title = main.query_one("#entry-title", Static)
        people = kind in ("fighters", "slots", "wave_fighters")
        shown, otype, when, wkind = _entry_lines(e, kind, people=people)
        for wid, on in shown.items():
            main.query_one(f"#{wid}").display = on
        updown = kind in ("objectives", "waves")
        main.query_one("#ent-up").display = main.query_one("#ent-down").display = updown
        sides = self.scenario_sides() if doc else []
        for wid in ("ent-side", "ob-side", "wv-side", "wv-down"):
            main.query_one(f"#{wid}", Input).suggester = SuggestFromList(sides, case_sensitive=False)
        if e is None:
            title.update("No entry: f adds a fighter, s a slot, o an object, w a wave on the placer's cursor.")
            return
        names = self.entry_names(doc)
        title.update(self.entry_label(doc, names, self.entry))
        if people:
            _show_people_fields(main, e, kind)
        elif kind == "objectives":
            self._show_objective_fields(main, doc, e, otype)
        elif kind == "waves":
            _show_wave_fields(main, e, when, wkind)

    def _show_objective_fields(self, main: Screen, doc: ScenarioDoc, e: dict, otype: object) -> None:
        """show_entry_fields() of an objective: its type, side, text, rounds, count and zone, then its choices."""
        if otype not in R.schema.OBJECTIVE_TYPES:
            sel = main.query_one("#ob-type", Select)
            with sel.prevent(Select.Changed):
                sel.set_options([(t, t) for t in R.schema.OBJECTIVE_TYPES] + [(f"{otype!r} (unknown)", otype)])
        _choose_entry(main, "ob-type", otype)
        _put_entry(main, "ob-side", e.get("side") if isinstance(e.get("side"), str) else "")
        _put_entry(main, "ob-text", e.get("text") if isinstance(e.get("text"), str) else "")
        _put_entry(main, "ob-rounds", e.get("rounds"))
        _put_entry(main, "ob-count", e.get("count"))
        z = zone_of(e)
        main.query_one("#ob-zone", Static).update(
            where_text({"zone": list(z)})[5:] + "  (z marks it)" if z else "none: z on the placer marks it"
        )
        self._show_objective_choices(main, doc, e)

    def _show_objective_choices(self, main: Screen, doc: ScenarioDoc, e: dict) -> None:
        """An objective's object (the common ones, plus its own) and who (the presets' ids, plus the picked ones)."""
        objs = main.query_one("#ob-object", Select)
        names_ = [o["name"] for o in self.object_templates() if isinstance(o.get("name"), str)]
        own = e.get("object")
        opts = [(n, n) for n in names_] + (
            [(f"{own} (not a common object)", own)] if isinstance(own, str) and own not in names_ else []
        )
        with objs.prevent(Select.Changed):
            objs.set_options(opts)
            if isinstance(own, str):
                objs.value = own
        who = main.query_one("#ob-who", SelectionList)
        ids = [f["id"] for f in doc.entries("fighters") if isinstance(f.get("id"), str) and f["id"]]
        picked = [i for i in (e.get("who") or []) if isinstance(i, str)]
        shown = (self.entry, tuple(dict.fromkeys(ids + picked)), tuple(picked))
        if shown != self.who_shown:  # rebuilt only when it changes (a rebuild loses the highlight)
            self.who_shown = shown
            with who.prevent(SelectionList.SelectedChanged):
                who.clear_options()
                who.add_options([(i, i, i in picked) for i in shown[1]])
        main.query_one("#ob-who-line Label", Label).update(
            "who (the presets' ids)" if ids else "who: no preset has an id yet (give one in its fields)"
        )

    def scenario_edited(self, *, entries: bool = True) -> None:
        """After a change to the scenario: unsaved unless back to what is on disk, redraw, lint."""
        doc = self.scenario
        doc.source.dirty = doc.touched()
        self.show_dirty()
        if doc.entry(self.entry) is None:
            self.entry = None
        self.refresh_placer()
        if entries:
            self.rebuild_entries()
            self.show_entry_fields()
        self.show_json()
        self.scenario_changed()

    def scenario_field_changed(self, w: Input | TextArea | Select) -> None:
        """Name, tags, map and briefing; untouched values write nothing back (one undo step per change)."""
        doc = self.scenario if self.mode == "scenario" else None
        if doc is None:
            return
        data = doc.data
        if w.id == "scn-name":
            if w.value == data.get("name"):
                return
            doc.snapshot()
            data["name"] = w.value
        elif w.id == "scn-tags":
            new = [t.strip() for t in w.value.split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []):
                return
            doc.snapshot()
            data["tags"] = new
        elif w.id == "scn-briefing":
            new = w.text
            if new == (data.get("briefing") if isinstance(data.get("briefing"), str) else ""):
                return
            doc.snapshot()
            if new:
                data["briefing"] = new
            else:
                data.pop("briefing", None)
        elif w.id == "scn-map":
            if w.is_blank() or w.value == data.get("map"):
                return
            doc.snapshot()
            data["map"] = w.value
            self.placer().side_colors.clear()
            self.refresh_placer(refit=True)
        self.scenario_edited(entries=w.id == "scn-map")

    def entry_field_changed(self, w: Input | Select | Tick) -> None:
        """The selected entry's side, label, lethality, AI and a preset's id.

        The selected entry's side, label, lethality, AI and a preset's id; a value set back to its default is
        removed. A preset's id renamed is renamed in the objectives' `who` too (one undo step).
        """
        doc = self.scenario if self.mode == "scenario" else None
        e = doc.entry(self.entry) if doc is not None else None
        kind = self.entry[0] if e is not None else None
        if kind not in ("fighters", "slots", "wave_fighters"):
            return
        field_of = _entry_field(w, kind)
        if field_of is None:
            return
        key, new, default = field_of
        old = e.get(key, default)
        if new == old:
            return
        doc.snapshot()
        if new == default or new is None:
            e.pop(key, None)
        else:
            e[key] = new
        if key == "id" and isinstance(old, str) and old and new:
            for o in doc.entries("objectives"):
                if isinstance(o.get("who"), list):
                    o["who"] = [new if i == old else i for i in o["who"]]
        self.scenario_edited(entries=key in ("side", "auto", "lethality", "id", "label"))

    def rule_field_changed(self, w: Input | Select) -> None:
        """An objective's or a wave's field (one undo step per change).

        An objective's or a wave's field (one undo step per change; a field emptied is removed, a type or
        trigger change drops what the new kind doesn't take).
        """
        doc = self.scenario if self.mode == "scenario" else None
        e = doc.entry(self.entry) if doc is not None else None
        kind = self.entry[0] if e is not None else None
        wid = w.id
        if kind == "objectives" and wid.startswith("ob-"):
            return self.objective_changed(doc, e, wid, w)
        if kind == "waves" and wid.startswith("wv-"):
            return self.wave_changed(doc, e, wid, w)
        return None

    @staticmethod
    def int_of(w: Input) -> int | None:
        """The integer in Input `w` (None when empty)."""
        text = w.value.strip()
        return int(text) if text else None  # ValueError on a half-typed "-"

    def objective_changed(self, doc: ScenarioDoc, e: dict, wid: str, w: Input | Select) -> None:
        """An objective's field changed (one undo step; a type change drops what the new type doesn't take)."""
        if wid == "ob-type":
            t = w.value
            if t == e.get("type") or t is Select.NULL:
                return None
            doc.snapshot()
            keep = {
                k: v
                for k, v in e.items()
                if k in ("type", "side", "text") or k in R.schema.OBJECTIVE_TAKES[t] or k not in R.schema.OBJECTIVE_KEYS
            }
            keep["type"] = t
            e.clear()
            e.update(keep)
            return self.scenario_edited()
        if wid == "ob-who":
            new = list(w.selected) or None
            key = "who"
        elif wid == "ob-object":
            new, key = (None if w.is_blank() else w.value), "object"
        elif wid in ("ob-rounds", "ob-count"):
            try:
                new = self.int_of(w)
            except ValueError:
                return None
            key = wid[3:]
        else:
            new, key = (w.value.strip() or None), wid[3:]
        if new == e.get(key):
            return None
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        self.scenario_edited(entries=True)
        return None

    def wave_changed(self, doc: ScenarioDoc, e: dict, wid: str, w: Input | Select) -> None:
        """A wave's field changed: its message or its trigger (one undo step)."""
        when = e.get("when") if isinstance(e.get("when"), dict) else None
        if wid == "wv-message":
            new = w.value
            if new == e.get("message"):
                return None
            doc.snapshot()
            e["message"] = new
            return self.scenario_edited()
        if wid == "wv-when":
            return self._wave_when_changed(doc, e, when, w)
        key = {"wv-round": "round", "wv-side": "side", "wv-down": "down", "wv-count": "count"}[wid]
        if key in ("round", "count"):
            try:
                new = self.int_of(w)
            except ValueError:
                return None
        else:
            new = w.value.strip() or None
        if when is None:
            when = {}
        if new == when.get(key):
            return None
        doc.snapshot()
        if new is None:
            when.pop(key, None)
        else:
            when[key] = new
        e["when"] = when
        self.scenario_edited()
        return None

    def _wave_when_changed(self, doc: ScenarioDoc, e: dict, when: dict, w: Select) -> None:
        """A wave's trigger kind changed: a fresh trigger of that kind (round 1, the cursor's cell, or a side down)."""
        k = w.value
        cur = next((x for x in WHEN_KINDS if (when or {}).get(x) is not None), None)
        if k == cur or k is Select.NULL:
            return None
        doc.snapshot()
        side = next(iter(self.scenario_sides()), "players")
        cell = self.placer().cursor or (0, 0)
        e["when"] = (
            {"round": 1}
            if k == "round"
            else {"entered": [cell[0], cell[1], cell[0], cell[1]], "side": side}
            if k == "entered"
            else {"down": side, "count": 1}
        )
        return self.scenario_edited()

    def scenario_add(self, kind: str) -> None:
        """`f` / `s` / `o` on the placer: a preset, a slot or an object on the cursor's cell.

        f / s / o on the placer: a preset (picked; with a wave selected, a fighter of that wave), a slot or an
        object (picked) on the cursor's cell.
        """
        doc, cell = self.scenario, self.placer().cursor
        if self.mode != "scenario" or doc is None or cell is None:
            return None
        folder = doc.source.path.resolve().parent
        if kind == "slots":
            labels = {e.get("label") for e in doc.entries("slots")}
            n = len(doc.entries("slots")) + 1
            while f"Slot {n}" in labels:
                n += 1
            e = {"label": f"Slot {n}"}
            cur = doc.entry(self.entry)
            if self.entry and self.entry[0] == "slots" and isinstance(cur.get("side"), str) and cur["side"]:
                e["side"] = cur["side"]
            e["at"] = list(cell)
            return self.add_entry("slots", e)
        if kind == "objects":
            opts = [
                (o["name"], f"object:{o['name']}") for o in self.object_templates() if isinstance(o.get("name"), str)
            ]

            def got_object(oid: str | None) -> None:
                if oid:
                    self.add_entry("objects", {"name": oid.partition(":")[2], "at": list(cell)})

            return self.push_screen(ObjectPickScreen(opts), got_object)
        opts = [(f"fighter: {o.label}", f"sheet:{o.source.path}") for o in self.sheet_owners()]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}")
            for o in self.creature_owners()
        ]
        wave = self.selected_wave()

        def got_preset(oid: str | None) -> None:
            if not oid:
                return None
            what, _, rest = oid.partition(":")
            if what == "creature":
                e = {"creature": rest, "at": list(cell)}
            else:
                o = self.sheet_owner_at(rest)
                if o is None:
                    return None
                e = {"sheet": self.sheet_ref(folder, o), "at": list(cell)}
            if wave is not None:
                return self.add_wave_fighter(wave, e)
            self.add_entry("fighters", e)
            return None

        self.push_screen(PresetPickScreen(opts), got_preset)
        return None

    def add_entry(self, kind: str, e: dict) -> None:
        """Add entry `e` to list `kind` of the open scenario and select it (one undo step)."""
        doc = self.scenario
        if self.mode != "scenario" or doc is None:
            return None
        trial = copy.deepcopy(doc.data)
        if not isinstance(trial.get(kind), list):
            trial[kind] = []
        trial[kind].append(e)
        sel = (kind, len(trial[kind]) - 1)
        if "at" in e and (why := self.cell_problem(doc, trial, sel, tuple(e["at"]))):
            return self.notify(why, severity="error")
        doc.snapshot()
        if not isinstance(doc.data.get(kind), list):
            doc.data[kind] = []
        doc.data[kind].append(e)
        self.entry = sel
        self.scenario_edited()
        return None

    def add_wave_fighter(self, wave: int, e: dict) -> None:
        """`f` with a wave selected: a fighter of that wave on the cursor's cell.

        f with a wave selected: a fighter of that wave on the cursor's cell (off the map or a blocking cell is
        refused; they arrive later, so a taken cell isn't).
        """
        doc = self.scenario
        trial = copy.deepcopy(doc.data)
        w = trial["waves"][wave]
        if not isinstance(w.get("fighters"), list):
            w["fighters"] = []
        w["fighters"].append(e)
        sel = ("wave_fighters", wave, len(w["fighters"]) - 1)
        if why := self.cell_problem(doc, trial, sel, tuple(e["at"])):
            return self.notify(why, severity="error")
        doc.snapshot()
        live = doc.data["waves"][wave]
        if not isinstance(live.get("fighters"), list):
            live["fighters"] = []
        live["fighters"].append(e)
        self.entry = sel
        self.scenario_edited()
        return None

    def add_objective(self) -> None:
        """+ objective: last side standing for the first side the scenario has (players when it has none)."""
        doc = self.scenario if self.mode == "scenario" else None
        if doc is None:
            return
        side = next(iter(self.scenario_sides()), "players")
        self.add_entry("objectives", {"type": "last_side", "side": side})

    def add_wave(self) -> None:
        """`w` on the placer (or + wave): a wave at round 1 with nobody yet and a message to write.

        w on the placer (or + wave): a wave at round 1 with nobody yet and a message to write (the lint asks for
        both until they are there).
        """
        doc = self.scenario if self.mode == "scenario" else None
        if doc is None:
            return
        n = len(doc.waves()) + 1
        self.add_entry(
            "waves",
            {"when": {"round": 1}, "message": f"Write what the narrator says when wave {n} arrives.", "fighters": []},
        )

    def move_entry(self, step: int) -> None:
        """↑ / ↓: the selected objective (the first met wins) or wave one place up or down."""
        doc, sel = self.scenario, self.entry
        if self.mode != "scenario" or doc is None or not sel or sel[0] not in ("objectives", "waves"):
            return self.notify("Select an objective or a wave to move it", severity="warning")
        lst, i = doc.data[sel[0]], sel[1]
        j = i + step
        if not 0 <= j < len(lst):
            return None
        doc.snapshot()
        lst[i], lst[j] = lst[j], lst[i]
        self.entry = (sel[0], j)
        self.scenario_edited()
        return None

    def scenario_pick(self, cell: tuple[int, int]) -> None:
        """Enter or a click on the placer: a zone's corner while marking one, else the selected entry moves there."""
        doc, placer = self.scenario, self.placer()
        if self.mode != "scenario" or doc is None:
            return None
        if placer.zoning:
            return self._zone_corner(placer, cell)
        e = doc.entry(self.entry)
        if e is None or self.entry[0] in ("objectives", "waves"):
            return self.notify("Select a fighter, a slot or an object first (or add one: f, s, o)", severity="warning")
        if cell_of(e) == cell:
            return None
        if why := self.cell_problem(doc, doc.data, self.entry, cell):
            return self.notify(why, severity="error")
        doc.snapshot()
        e.pop("zone", None)
        e["at"] = list(cell)
        self.scenario_edited()
        return None

    def _zone_corner(self, placer: ScenarioPlacer, cell: tuple[int, int]) -> None:
        """scenario_pick() while marking a zone: the first corner, or the second (the zone is applied)."""
        if placer.anchor is None:
            placer.anchor = cell
            return placer.draw()
        return self.apply_zone(placer.anchor, cell)

    def selected_slot(self) -> dict | None:
        """The selected slot, or None."""
        if self.scenario is None or not self.entry or self.entry[0] != "slots":
            return None
        return self.scenario.entry(self.entry)

    def scenario_zone(self) -> None:
        """`z`: mark the zone of the selected entry (Enter on two opposite corners).

        z: mark the zone of the selected slot (its side's slots all take it), reach objective, wave trigger
        (`entered`) or wave fighter: Enter on two opposite corners.
        """
        doc, sel = self.scenario, self.entry
        e = doc.entry(sel) if doc is not None else None
        if e is None or sel[0] == "objects" or sel[0] == "fighters":
            return self.notify(
                "Select a slot, an objective, a wave or a wave's fighter to mark its zone", severity="warning"
            )
        if sel[0] == "slots" and not (isinstance(e.get("side"), str) and e["side"]):
            return self.notify(f"slot {e.get('label')!r}: a zone needs a side", severity="error")
        if sel[0] == "objectives" and "zone" not in R.schema.OBJECTIVE_TAKES.get(e.get("type"), ()):
            return self.notify(f"objectives: {e.get('type')} takes no zone (reach does)", severity="warning")
        placer = self.placer()
        placer.zoning, placer.anchor = True, None
        placer.draw()
        return None

    def apply_zone(self, a: tuple[int, int], b: tuple[int, int]) -> None:
        """The zone with corners `a` and `b` for the selected entry (a slot's side takes it on every slot)."""
        placer, doc, sel = self.placer(), self.scenario, self.entry
        placer.zoning, placer.anchor = False, None
        e = doc.entry(sel) if doc is not None else None
        if e is None:
            return placer.draw()
        rect = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
        doc.snapshot()
        if sel[0] == "slots":
            for s in doc.entries("slots"):
                if s.get("side") == e["side"]:
                    s.pop("at", None)
                    s["zone"] = list(rect)
        elif sel[0] == "waves":
            when = e.get("when") if isinstance(e.get("when"), dict) else {}
            side = (
                when.get("side") if isinstance(when.get("side"), str) else next(iter(self.scenario_sides()), "players")
            )
            e["when"] = {"entered": list(rect), "side": side}
        else:  # a reach objective, a wave fighter
            e.pop("at", None)
            e["zone"] = list(rect)
        if doc.data == doc.undo[-1]:
            doc.undo.pop()
        self.scenario_edited()
        return None

    def scenario_escape(self) -> None:
        """Esc on the placer: stop marking a zone."""
        placer = self.placer()
        if placer.zoning:
            placer.zoning, placer.anchor = False, None
            placer.draw()

    def scenario_clear_slot(self) -> None:
        """`c`: the selected slot or wave fighter loses its cell and zone.

        c: the selected slot or wave fighter loses its cell and zone (the fight places a slot like anyone without
        a cell; a wave fighter arrives by an exit).
        """
        sel = self.entry
        e = self.scenario.entry(sel) if self.scenario is not None else None
        if e is None or sel[0] not in ("slots", "wave_fighters"):
            return self.notify("Select a slot or a wave's fighter to clear its cell and zone", severity="warning")
        if "at" not in e and "zone" not in e:
            return None
        self.scenario.snapshot()
        e.pop("at", None)
        e.pop("zone", None)
        self.scenario_edited()
        return None

    def scenario_remove(self) -> None:
        """Delete on the placer (or x): the selected entry goes (the next one in its list is selected)."""
        doc = self.scenario
        if self.mode != "scenario" or doc is None or doc.entry(self.entry) is None:
            return
        lst = doc.entry_list(self.entry)
        i = self.entry[-1]
        doc.snapshot()
        del lst[i]
        n = len(lst)
        self.entry = (
            (*self.entry[:-1], min(i, n - 1))
            if n
            else (("waves", self.entry[1]) if self.entry[0] == "wave_fighters" else None)
        )
        self.scenario_edited()

    def action_scenario_undo(self) -> None:
        """ctrl+z on a scenario: undo."""
        if self.mode != "scenario":
            return None
        if not self.scenario.step_back():
            return self.notify("Nothing to undo")
        self.after_scenario_step()
        return None

    def action_scenario_redo(self) -> None:
        """ctrl+y on a scenario: redo."""
        if self.mode != "scenario":
            return None
        if not self.scenario.step_forward():
            return self.notify("Nothing to redo")
        self.after_scenario_step()
        return None

    def after_scenario_step(self) -> None:
        """After an undo or redo: unsaved state, form, JSON and lint follow."""
        doc = self.scenario
        doc.source.dirty = doc.touched()
        self.show_dirty()
        doc.node.set_label(("* " if doc.source.dirty else "") + doc.label)
        self.placer().zoning = False
        self.refresh_scenario_form()
        self.show_json()
        self.scenario_changed()

    def scenario_problems(self, doc: ScenarioDoc) -> tuple[list, list]:
        """balance.lint_scenario() on what the editor holds (unsaved edits too).

        balance.lint_scenario() on what the editor holds: its maps, sheets and creatures (unsaved edits too) and
        the common objects; files the editor doesn't hold are read from disk.
        """
        gone = self.trashed_paths()  # deleted, still on disk until ctrl+s: as if gone

        def grid_for(p: str | Path) -> dict | None:
            d = self.map_doc_at(p)
            if d is None and Path(p).resolve() in gone:
                return None
            return d.data if d is not None else B._read_map(Path(p))

        def sheet_for(p: str | Path) -> dict | None:
            o = self.sheet_owner_at(p)
            if o is None and Path(p).resolve() in gone:
                return None
            if o is None:
                return B._read_sheet(Path(p))
            if err := R.schema.load_error(o.source.data):
                raise SystemExit(err)
            return o.source.data

        return B.lint_scenario(
            doc.data,
            doc.source.path,
            grid_for=grid_for,
            sheet_for=sheet_for,
            creatures=self.creature_templates(),
            objects=self.object_templates(),
            map_bases=self.scenario_map_bases(),
            sheet_bases=self.scenario_sheet_bases(),
        )

    def scenario_changed(self, *, now: bool = False) -> None:
        """Lint the open scenario into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self._debounce("_scenario_timer", self.show_scenario_problems, now=now)

    def show_scenario_problems(self) -> None:
        """Lint the open scenario into #problems and show its summary."""
        self._show_problems("scenario", self.scenario, self.scenario_problems, self.show_scenario_summary)

    def show_scenario_summary(self) -> None:
        """The map, who is in it by side (presets and slots), each zone's free cells against its slots, the objects."""
        if self.mode != "scenario" or (box := self.stats_box()) is None:
            return
        doc = self.scenario
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        mdoc, grid = self.scenario_map(doc), self.placer().grid
        t.append("Map ", "bold")
        if mdoc is None:
            t.append(f"{doc.data.get('map')!r} isn't one of the editor's maps\n", "yellow")
        else:
            size = f"{grid['w']}x{grid['h']}" if grid is not None else "broken"
            t.append(f"{mdoc.name}  {size}  ").append(f"{mdoc.source.rel}\n", "dim")
        names = self.entry_names(doc)
        _summary_who(t, doc, names)
        _summary_zones(t, doc, names, grid)
        objs = doc.entries("objects")
        t.append("\nObjects ", "bold").append(", ".join(f"{e.get('name')} {where_text(e)}" for e in objs) or "none")
        t.append("\n\nObjectives", "bold").append("  (in the entry list: + objective)\n", "dim")
        for line in objective_lines(doc.data):
            t.append(f"  {line}\n")
        t.append("\nWaves", "bold").append("  (in the entry list: w or + wave)\n", "dim")
        for line in wave_lines(doc.data):
            t.append(f"  {line}\n")
        t.append(
            "\nPresets and sheets are referred to by file and creature id: renaming one keeps the scenario working.\n",
            "dim",
        )
        box.update(t)

    def show_scenario_status(self) -> None:
        """The line above the placer: the cursor's cell and what is there, or the zone being marked."""
        if self.mode != "scenario":
            return
        try:
            line = self.main.query_one("#scn-status", Static)
        except NoMatches:
            return
        p = self.placer()
        t = Text()
        if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
            t.append(f"{R.fmt_cell(p.cursor)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
        if p.zoning:
            t.append(
                f"zone from {R.fmt_cell(p.anchor)}: Enter on the opposite corner"
                if p.anchor is not None
                else "zone: Enter on a corner",
                "cyan",
            ).append(", Esc cancels", "cyan")
        else:
            unplaced = [
                n
                for sel, n in self.entry_names(self.scenario).items()
                if sel[0] == "slots"
                and cell_of(self.scenario.data["slots"][sel[1]]) is None
                and zone_of(self.scenario.data["slots"][sel[1]]) is None
            ]
            if unplaced:
                t.append(f"no cell: {', '.join(unplaced)}   ", "yellow")
            t.append("f fighter, s slot, o object, w wave, Enter move, z zone, c clear, Del remove", "dim")
        line.update(t)

    def scenario_name_taken(self, name: str, doc: ScenarioDoc | None = None) -> bool:
        """Whether another scenario than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.scenarios)

    def scenario_file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a scenario the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.scenarios)

    def check_new_scenario(self, name: str) -> str | None:
        """Why a new scenario's name won't do, or None."""
        if not name:
            return "A scenario needs a name."
        if self.scenario_name_taken(name):
            return f"Another scenario is named {name!r}."
        if self.scenarios_root is None:
            return "No scenarios folder (--scenarios)."
        path = self.scenarios_root / f"{slug(name)}.json"
        if self.scenario_file_taken(path):
            return f"{path.name} already exists."
        return None

    def new_scenario(self) -> None:
        """New scenario: ask its name and map, then add it."""
        opts = [(m.label, str(i)) for i, m in enumerate(self.maps)]
        if not opts:
            return self.notify("No map to set a scenario on (--maps)", severity="error")

        def done(r: dict | None) -> None:
            if r:
                path = self.scenarios_root / f"{slug(r['name'])}.json"
                data = {
                    "name": r["name"],
                    "map": self.map_ref(path.parent, self.maps[int(r["map"])]),
                    "tags": [],
                    "fighters": [],
                    "objects": [],
                    "slots": [],
                }
                self.add_scenario(data, path)

        self.push_screen(NewScenarioScreen(self.check_new_scenario, opts), done)
        return None

    def copy_scenario(self) -> None:
        """The open scenario as "<name> copy", in a free file of the top-level scenarios folder; written on save."""
        src = self.scenario
        if self.scenarios_root is None:
            return self.notify("No scenarios folder (--scenarios)", severity="error")
        self._copy_doc(src, self.scenarios_root, self.scenario_name_taken, self.scenario_file_taken, self.add_scenario)
        return None

    def add_scenario(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new scenario in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self._add_doc(
            "scenario",
            data,
            path,
            like=like,
            root=self.scenarios_root,
            make=ScenarioDoc,
            docs=self.scenarios,
            node=self.scenarios_node,
            select=self.select_scenario,
        )

    def apply_scenario_json(self) -> None:
        """Apply the JSON tab to the open scenario (one undo step)."""
        if (new := self._json_object("a scenario")) is None:
            return None
        doc = self.scenario
        if new == doc.data:
            return self.notify("JSON applied (no change)")
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        doc.source.dirty = doc.touched()
        self.show_dirty()
        self.select_scenario(doc)
        self.notify("JSON applied")
        return None

    # ------------------------------------------------------------------ characters: new, copy, delete
    def sheet_owners(self) -> list[Owner]:
        """Every fighter sheet the editor holds."""
        return [o for o in self.owners if o.scope == "sheet"]

    def creature_owners(self) -> list[Owner]:
        """Every creature template the editor holds, by owner."""
        return [o for o in self.owners if o.scope == "creature"]

    def trashed_paths(self) -> set:
        """The resolved paths of the deleted whole-file records: the scenario lint takes them as gone."""
        return {r.source.path.resolve() for r in self.trash if whole_file(r)}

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
        self.add_owner_node(o)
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
            lambda doc, e: (p := self.preset_owner(doc, e.get("sheet"))) is not None and p.source.path.resolve() == key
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
            self.scenario_changed(now=True)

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
        self.add_owner_node(o, after=after if after is not None else (same[-1] if same else None))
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
        return self._debounce("_ts_timer", self.show_tileset_problems, now=now)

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
        if (new := self._json_object("a tileset")) is None:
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
    def fights_on(self, path: Path) -> list[str]:
        """The saved fights whose fight.settings put them on this map file.

        The saved fights (folders of the logs folder) whose fight.settings put them on this map file: read only,
        for the delete's confirmation (a resume of one would fail).
        """
        if self.logs_root is None or not self.logs_root.is_dir():
            return []
        key, out = path.resolve(), []
        for f in sorted(self.logs_root.glob(f"*/{FIGHT_SETTINGS}")):
            try:
                m = json.loads(f.read_text(encoding="utf-8")).get("map")
            except OSError, ValueError, AttributeError:
                continue
            if isinstance(m, str) and m and Path(m).resolve() == key:
                out.append(f.parent.name)
        return out

    def delete_map(self) -> None:
        """Delete the open map, once confirmed (the scenarios and saved fights on it are listed)."""
        doc = self.map if self.mode == "map" else None
        if doc is None:
            return self.notify("Open a map to delete it", severity="warning")
        users = [s.name for s in self.scenarios if self.scenario_map(s) is doc]
        fights = self.fights_on(doc.source.path)
        more = f" Saved fights on it (they won't resume): {', '.join(fights)}." if fights else ""
        self.confirm_delete(
            f"Delete the map {doc.name!r} ({doc.source.rel})?" + self.used_by(users, "it") + more,
            lambda: self.drop_doc(doc, self.maps),
        )
        return None

    def delete_scenario(self) -> None:
        """Delete the open scenario, once confirmed."""
        doc = self.scenario if self.mode == "scenario" else None
        if doc is None:
            return self.notify("Open a scenario to delete it", severity="warning")
        self.confirm_delete(
            f"Delete the scenario {doc.name!r} ({doc.source.rel})? Saved fights keep their own objectives and waves.",
            lambda: self.drop_doc(doc, self.scenarios),
        )
        return None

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

    def fill_objects(self) -> None:
        """(Re)build the Objects group: a node per object in file order.

        (Re)build the Objects group: a node per object in file order, under a node per file when there are
        several files.
        """
        group = self.groups["object"]
        group.remove_children()
        many = len(self.object_sources) > 1
        for s in self.object_sources:
            parent = group.add(s.rel, data={"group": "object", "file": s}, expand=True) if many else group
            for d in self.objects:
                if d.source is s:
                    d.node = parent.add_leaf(("* " if s.dirty else "") + d.label, data={"object": d})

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
        if (new := self._json_object("an object")) is None:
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
        self.fill_objects()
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
            "new": self.action_new,
            "copy": self.action_copy,
            "delete": self.action_delete,
            "apply": self.apply_json,
            "legend-add": self.add_legend,
            "add-objective": self.add_objective,
            "add-wave": self.add_wave,
            "ent-remove": self.scenario_remove,
            "ts-newtile": self.new_tile,
            "ts-copytile": self.copy_tile,
            "ts-renametile": self.rename_tile,
            "ts-deltile": self.delete_tile,
        }.get(bid)
        if press is not None:
            press()
        elif bid in ("ent-up", "ent-down"):
            self.move_entry(-1 if bid == "ent-up" else 1)
        elif bid in ("ts-adddefault", "ts-addobject"):
            self.add_tile_rule("defaults" if bid == "ts-adddefault" else "objects")
        elif (rr := self.rule_row_of(ev.button)) is not None:
            self.tile_rule_button(rr, ev.button)
        elif ev.button.has_class("ldel") and (lr := self.legend_row_of(ev.button)) is not None:
            self.remove_legend(lr)
        elif ev.button.has_class("lmore") and (lr := self.legend_row_of(ev.button)) is not None:
            self.open_legend_detail(lr)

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
        self.fill_owner(o, a)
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
        fn = getattr(self, f"{verb}_{kind}", None)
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
            self.fill_owner(o, nxt)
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
            "map": self.apply_map_json,
            "scenario": self.apply_scenario_json,
        }.get(self.mode)
        if other is not None:
            return other()
        if self.mode != "action":
            return self.apply_char_json()
        if self.action is None:
            return None
        if (new := self._json_object("an action")) is None:
            return None
        a = self.action
        a.clear()
        a.update(new)
        self.mark_dirty()
        self.fill_owner(self.owner, a)
        self.select(self.owner, a)
        self.notify("JSON applied")
        return None

    def apply_char_json(self) -> None:
        """Apply the JSON tab to the open character (its actions and status kept)."""
        if (new := self._json_object("a character")) is None:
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
            (self.maps, self.map_problems),
            (self.scenarios, self.scenario_problems),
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
        R._COMMON = R._COMMON_CREATURES = R._COMMON_OBJECTS = None  # the engine rereads the folders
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
            self.forget_map_file(src.path)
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
            self.forget_map_file(src.path)
        if isinstance(r, TilesetDoc):
            T.forget(src.path)

    def forget_map_file(self, path: Path) -> None:
        """A map file changed or went: the next load_map() reads it again; mapview and the action lint too."""
        R.forget_map(path)
        key = str(path.resolve())
        for k in [k for k in MV._LAYOUTS if str(Path(k).resolve()) == key]:
            del MV._LAYOUTS[k]
        B._FEATURE_TAGS = None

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
