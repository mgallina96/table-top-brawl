#!/usr/bin/env python3
"""Brawl editor (Textual): the actions of the common pool, the creature templates and the fighter sheets, and
the creatures and fighters themselves.

    uv run python editor.py [--common DIR] [--creatures DIR] [--fighters DIR] [--maps DIR] [--mirror DIR | --no-mirror]

Left: every action, by file (common_actions/, common_creatures/, fighters/), grouped by category, and the maps
(maps/, subfolders included). A map opens a painter (glyph palette, legend, name, tags and size). Middle: a form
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
import copy
import json
import os
import re
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.content import Content
from textual.screen import ModalScreen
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
    Static,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)
from textual.widgets.option_list import Option

import balance as B
import mapview as MV
import rating as RT
import resolve as R

HERE = Path(__file__).resolve().parent
MIRROR_PATH = HERE / ".claude" / "skills" / "brawl-character" / "references" / "common_actions"
FIGHTERS_PATH = HERE / "fighters"
RATING_JOBS = max(1, (os.cpu_count() or 2) - 1)  # processes the strength rating plays its duels in (one core left for the screen)
OBJECT_TAGS = ("light", "heavy", "swingable", "throwable", "breakable", "sharp", "ranged")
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


# --------------------------------------------------------------------------- field specs


@dataclass
class Field:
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
    ("Basics", [
        Field("id", "id", "id", "Unique snake_case id. On a sheet, an id equal to a common action replaces that "
              "common action for this character."),
        Field("name", "text", "name", "Short label, used in beats and in the turn summary (\"tries: rugby tackle\")."),
        Field("category", "enum", "category", "strike, grapple, movement, defense, dirty, improvised or recovery. "
              "Stances react to it: guarding absorbs strike/improvised/dirty, bracing absorbs grapple/movement "
              "(+3 defense, then consumed). Compulsions can ask for a category.", B.CATEGORIES, blank=False),
        Field("target", "enum", "target", "opponent: aimed at someone (rolls attack vs defense unless auto). self: "
              "never rolls (except vs_clinchers) and needs no defender.", ("opponent", "self"), blank=False),
        Field("description", "text", "description", "How this character does it, for the narrator (required for "
              "peculiar actions). Shown in the fight TUI."),
        Field("narration", "text", "narration", "Optional: what the turn summary says about the move instead of "
              "description. No numbers, no game words like 'turn'."),
    ]),
    ("Roll", [
        Field("range", "multi", "range", "Distances at which an opponent action is usable (empty = any).", R.RANGES),
        Field("cost", "int", "cost", "Stamina paid up front, hit or miss (0-6 for new actions). Everyone regains "
              "+1 at the start of their turn (not while winded); at 0 stamina, -2 attack and defense."),
        Field("auto", "bool", "auto", "No roll: always succeeds (no crit)."),
        Field("attack", "stat", "attack", "Attacker's stat: d10 + stat + to_hit + modifiers. 'A|B' uses the "
              "better of the two.", STAT_SPECS),
        Field("defense", "stat", "defense", "Defender's stat: d10 + stat + modifiers. Ties go to the defender; a "
              "margin of 5+ is a crit (+2 damage and on_crit). AGI defense is 2 lower when cornered.", STAT_SPECS),
        Field("to_hit", "int", "to_hit", "Attacker modifier, -3..3 for new actions. Each point is about 10% hit "
              "chance at even stats."),
    ]),
    ("Damage and effects", [
        Field("damage", "dice", "damage", "Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a "
              "crit."),
        Field("damage_stat", "stat", "damage_stat", "Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, "
              "-1 at 2-3. A single stat.", R.STATS),
        Field("on_hit", "conds", "on_hit", "Conditions on the defender when it lands. " + CONDS_HELP, tuple(R.CONDITIONS)),
        Field("on_crit", "conds", "on_crit", "Extra conditions on the defender on a crit (margin 5+). " + CONDS_HELP,
              tuple(R.CONDITIONS)),
        Field("set_range", "enum", "set_range", "Distance between attacker and defender after a hit. On the grid "
              "clinch <-> striking changes only the grip; apart from striking or clinch steps the attacker one "
              "cell out of reach; striking or clinch on an action usable from apart closes in from 2 cells away "
              "first (tackle).", R.RANGES),
        Field("move", "enum", "move", "The action is the turn's movement on the grid. dash: up to twice the "
              "speed, zone of control applies (close_in: auto, no attack). disengage: rolled; on a hit up to the "
              "speed, free of the enemies next to them (back_off). Not with set_range or push.", R.MOVES),
        Field("push", "int", "push", "On a hit the defender is pushed this many cells straight away from the "
              "attacker, stopping before a wall or someone else (shove: 1). Empty = no push."),
        Field("drag", "int", "drag", "A clinch action: on a hit the attacker moves up to this many cells to the chosen "
              "cell and the defender follows into the cell behind, still clinched (drag: 2). Not with move, push or "
              "set_range. Empty = no drag."),
        Field("charge", "bool", "charge", "+1 attack and +1 damage when this turn's move covered 2 or more cells in "
              "a straight line and ended next to the defender (tackle, lunge, ram)."),
        Field("remove_target_conditions", "multi", "remove from target", "On a hit the defender loses these. "
              "unconscious wakes them (dazed); compelled ends a compulsion.", tuple(R.CONDITIONS)),
        Field("disarm", "bool", "disarm", "On a hit the defender drops what they hold (pair with requires."
              "target_holding)."),
        Field("heal", "dice", "heal", "Restores HP to the targeted character on a hit (an ally). Capped at max HP; "
              "a downed target pushed above 0 gets up but stays wounded. Keep it small (common help: 1d4)."),
    ]),
    ("Attacker", [
        Field("self_conditions", "conds", "self_conditions", "Conditions on the attacker: always for self actions, "
              "on a hit for opponent actions. " + CONDS_HELP, tuple(R.CONDITIONS)),
        Field("on_miss_self", "conds", "on_miss_self", "Conditions on the attacker when it misses (the price of a "
              "wild swing). " + CONDS_HELP, tuple(R.CONDITIONS), rolled=False),
        Field("remove_self_conditions", "multi", "remove from self", "Removed from the attacker on success "
              "(pinned also releases the pin).", tuple(R.CONDITIONS)),
        Field("self_damage", "int", "self_damage", "The attacker loses this much HP (never below 1)."),
        Field("stamina_gain", "int", "stamina_gain", "Self actions: regain this + END // 4 stamina. Leaves them "
              "off_balance if an opponent is in reach."),
        Field("allow_prone", "bool", "allow_prone", "Usable while on the ground (prone, down)."),
        Field("allow_pinned", "bool", "allow_pinned", "Usable while pinned."),
    ]),
    ("Requirements", [
        Field("requires.min_stat", "minstat", "min_stat", "The attacker needs at least these stats (empty = no "
              "gate). Use it for skilled moves (throw TEC 5, kick AGI 4, compel WIT 7)."),
        Field("requires.self_type", "multi", "self_type", "The attacker must be one of these creature types. A "
              "common action whose self_type excludes a character isn't in their pool at all.", R.CREATURE_TYPES),
        Field("requires.target_type", "multi", "target_type", "The defender must be one of these creature types.",
              R.CREATURE_TYPES),
        Field("requires.self_has", "multi", "self_has", "The attacker must have all of these conditions.",
              tuple(R.CONDITIONS)),
        Field("requires.self_not", "multi", "self_not", "The attacker must have none of these.", tuple(R.CONDITIONS)),
        Field("requires.target_has", "multi", "target_has", "The defender must have all of these (down: aim at "
              "someone at 0 HP; prone counts down and unconscious too).", tuple(R.CONDITIONS)),
        Field("requires.target_not", "multi", "target_not", "The defender must have none of these.",
              tuple(R.CONDITIONS)),
        Field("requires.target_has_any", "anygroups", "target_has_any", "The defender needs at least one group. "
              "Groups are separated by commas, conditions within a group joined with +: 'prone+dazed, unconscious'."),
        Field("requires.self_tags", "csv", "self_tags", "The attacker must carry all of these tags (a fighter's or "
              "creature's `tags`: undead, armored, wolf...). Comma separated."),
        Field("requires.self_tags_any", "anygroups", "self_tags_any", "The attacker needs at least one group of "
              "tags. Groups are separated by commas, tags within a group joined with +: 'undead+large, boss'."),
        Field("requires.target_tags", "csv", "target_tags", "The defender must carry all of these tags. Comma "
              "separated."),
        Field("requires.target_tags_any", "anygroups", "target_tags_any", "The defender needs at least one group "
              "of tags: 'undead+large, boss' = undead and large, or a boss."),
        Field("requires.self_tags_not", "csv", "self_tags_not", "The attacker must carry none of these tags (a beast "
              "that won't bite its own: wolf). Comma separated."),
        Field("requires.target_tags_not", "csv", "target_tags_not", "The defender must carry none of these tags "
              "(poison that does nothing to the undead: undead). Comma separated."),
        Field("requires.env_tag", "text", "env_tag", "A scene tag that must be present (standard: wall, blinding; "
              "anything else must be passed with --env)."),
        Field("requires.self_near", "csv", "self_near", "Map feature tags (wall, exit, tree...): the attacker stands on "
              "or next to a cell with every one of them. Comma separated; warned when no shipped map has the tag."),
        Field("requires.target_near", "csv", "target_near", "The same for the defender: next to every one of these "
              "features (wall_slam: wall)."),
        Field("requires.holding_tag", "enum", "holding_tag", "The attacker must hold an object with this tag.",
              OBJECT_TAGS),
        Field("requires.not_holding", "bool", "not_holding", "The attacker's hands must be empty."),
        Field("requires.clinched", "bool", "clinched", "The attacker must be in a clinch with someone."),
        Field("requires.not_clinched", "bool", "not_clinched", "The attacker must not be in a clinch."),
        Field("requires.not_in_reach", "bool", "not_in_reach", "Nobody is within striking range or in a clinch "
              "with the attacker (flee)."),
        Field("requires.target_pinned_by_self", "bool", "target_pinned_by_self", "The defender must be pinned by "
              "the attacker (pair with submissions)."),
        Field("requires.target_holding", "bool", "target_holding", "The defender must be holding something."),
        Field("requires.target_pins_someone", "bool", "target_pins_someone", "The defender is holding someone down "
              "(pin or submission). Implied by interrupt."),
    ]),
    ("Objects", [
        Field("picks_up", "bool", "picks_up", "Self action that picks up an object from the ground pool (or a new "
              "scene object)."),
        Field("held_damage", "bool", "held_damage", "Damage comes from the held object (its own damage, else its "
              "requirements, else light 1d6 / heavy 1d10). Heavy + margin 3 dazes, sharp makes them bleed. Needs "
              "requires.holding_tag."),
        Field("held_after", "enum", "held_after", "drop: thrown, leaves the hand hit or miss (one die step less). "
              "break_if_breakable: a breakable object breaks on a hit.", ("drop", "break_if_breakable")),
    ]),
    ("Submission", [
        Field("submission", "toggle", "submission", "A hold. Each hit adds 1 to the defender's progress; at lock_at "
              "they're locked (the hold's effects start, escaping is harder). Pair it with requires."
              "target_pinned_by_self. Left with every field empty it is `true` (a plain lock after 2 hits)."),
        Field("submission.lock_at", "int", "lock_at", "Hits needed to lock it (default 2)."),
        Field("submission.escape_penalty", "int", "escape_penalty", "To-hit penalty (0-6) on the defender's escape "
              "moves (any action that removes pinned) while locked."),
        Field("submission.yield_check", "bool", "yield_check", "One nerve check (d10 + NRV vs 8) the moment the "
              "lock closes; a fail makes them want to yield."),
        Field("submission.hold.stamina", "int", "hold: stamina", "Stamina the locked defender loses at the end of "
              "each of their turns."),
        Field("submission.hold.damage", "dice", "hold: damage", "Damage the locked defender takes at the end of each "
              "of their turns (can down them)."),
        Field("submission.hold.conditions", "conds", "hold: conditions", "Conditions the locked defender gets at the "
              "end of each of their turns. " + CONDS_HELP, tuple(R.CONDITIONS), rolled=False),
        Field("submission.pass_out.at", "int", "pass_out: at", "From this hit on (>= lock_at), each hit forces a "
              "check: d10 + check stat vs dc + (progress - at). A fail knocks them unconscious. Empty = no "
              "knockout."),
        Field("submission.pass_out.turns", "int", "pass_out: turns", "How many of their own turns they stay "
              "unconscious (default 3)."),
        Field("submission.pass_out.check", "stat", "pass_out: check", "Stat for the pass-out check (default END).",
              R.STATS),
        Field("submission.pass_out.dc", "int", "pass_out: dc", "Difficulty of the pass-out check (default 10)."),
    ]),
    ("Compel", [
        Field("compel", "toggle", "compel", "A mind game for high-WIT characters (gate it with min_stat WIT 7, "
              "contest WIT vs NRV). On a hit the defender may only use the given kind of action on their next "
              "turns. Expensive: cost 2-4."),
        Field("compel.category", "multi", "category", "Categories the defender may use.", B.CATEGORIES),
        Field("compel.actions", "csv", "actions", "Action ids the defender may use, comma separated "
              "(close_in, back_off)."),
        Field("compel.target", "enum", "target", "free: any target. actor: must go after the compeller "
              "(provoking). choose: the compeller names who, when acting (never the defender).", R.COMPEL_TARGETS),
        Field("compel.turns", "int", "turns", "How many of the defender's turns it lasts (1-5, default 1). The first "
              "is always obeyed, so N turns give N-1 resist checks."),
        Field("compel.min_margin", "int", "min_margin", "Hit margin needed for it to take hold (default 0)."),
        Field("compel.fallback", "enum", "fallback", "When nothing they're compelled to do is legal: free = act "
              "normally that turn (default), skip = lose the turn.", R.COMPEL_FALLBACKS),
        Field("compel.resist.stat", "stat", "resist: stat", "End of each compelled turn but the last: d10 + this "
              "stat vs dc shakes it off (default NRV).", STAT_SPECS),
        Field("compel.resist.dc", "int", "resist: dc", "Difficulty to shake it off (default 8). A low dc makes a "
              "long duration fair."),
        Field("compel.broken_by_damage", "int", "broken_by_damage", "A hit of this much damage snaps them out of "
              "it (empty = never)."),
    ]),
    ("Interrupt", [
        Field("interrupt", "toggle", "interrupt", "The defender is holding someone down (pin or submission): on a "
              "hit everyone they hold is released. Needs the held characters' sheets in the scene."),
        Field("interrupt.range", "enum", "range", "Distance between the holder and each released character "
              "(default striking; clinch breaks the hold but keeps the grapple).", R.RANGES),
        Field("interrupt.min_margin", "int", "min_margin", "Hit margin needed to break the hold (default 0)."),
    ]),
    ("Special", [
        Field("flee", "bool", "flee", "On a hit the attacker gets away and leaves the fight. Opponent action, range "
              "[apart], requires.not_in_reach (AGI vs AGI, cost 2)."),
        Field("vs_clinchers", "bool", "vs_clinchers", "Self action that rolls attack vs defense against every "
              "opponent clinched with the attacker; it works only if it beats them all. Needs requires.clinched."),
    ]),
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
FIXED_HELP = ("Ticked: a fixture (a trap, a turret). Only its own actions (no common pool), never moves and is never "
              "moved, can't be grappled or compelled, no zone of control, no flanking, no nerve; it doesn't keep a "
              "fight going and isn't rated. Needs at least one own action.")
STAT_FIELDS = [Field(f"stats.{k}", "int", k, STAT_HELP[k]) for k in R.STATS]
SHEET_SECTIONS = [
    ("Identity", [
        Field("name", "text", "name", "The fighter's name. Names are identities in a fight (distance, pins, holds, "
              "compulsions), so two fighters in the same fight can't share one."),
        Field("tier", "enum", "tier", "The builder's stat budget: frail 24, average 30, fit 33, trained 36, elite "
              "40 (the stats should sum to it). Compare with the strength rating on the right.", tuple(B.TIERS)),
        Field("style", "enum", "style", "How they fight (brawler, grappler, dodger, trickster, tank): a note for "
              "the builder and the narrator; the engine doesn't read it.", B.STYLES),
        Field("creature_type", "enum", "creature_type", "humanoid (default), beast or construct. Beasts lose the common hand, "
              "object and speech moves.", R.CREATURE_TYPES),
        Field("willing_to_yield", "flag", "willing to yield", "Unticked: never wants out, whatever the nerve check "
              "says (the low-HP check can't make them yield).", default=True),
        Field("fixed", "flag", "fixed", FIXED_HELP, default=False),
        Field("tags", "csv", "tags", "Free snake_case words actions can ask for (requires.self_tags, target_tags, "
              "..._tags_any): undead, armored, cop, ... Comma separated."),
        Field("side", "text", "side", "The team they start a fight on (any name: bar, cops, ...). Same side = "
              "allies for the AI; empty = on their own. The fight screen can change it for one fight."),
        Field("lethality", "enum", "lethality", "How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, down = stops once they're down (the default), dead = keeps going on the downed. The fight screen can change it for one fight.", R.LETHALITY),
        Field("notes", "text", "notes", "Free notes for the narrator."),
    ]),
    ("Stats", STAT_FIELDS),
    ("Reasons", [Field(f"reasons.{k}", "text", k, f"Why their {k} is what it is (the builder asks for one per "
                       "stat).") for k in R.STATS]),
    ("Initiative", [
        Field("initiative", "int", "initiative", "Added to a d10 for the turn order. The builder sets "
              "(2 x AGI + WIT) // 3, adjusted by -2..+2 with a reason; empty = the formula."),
        Field("initiative_reason", "text", "initiative reason", "Why the initiative differs from the formula."),
    ]),
    ("Movement", [
        Field("speed", "int", "speed", "Cells covered in a free move before the action (a dash covers twice as many). Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form."),
    ]),
    ("Equipment", [
        Field("starting_status.holding", "holding", "starting with", "An object in hand when the fight starts "
              "(from common_objects/), or nothing. A personal object written by the builder is kept as is."),
    ]),
]
CREATURE_SECTIONS = [
    ("Identity", [
        Field("id", "id", "id", "Unique snake_case id: what --creature and the roster's spawn use."),
        Field("name", "text", "name", "The name each spawned instance gets (Wolf, Wolf 2, ...)."),
        Field("creature_type", "enum", "creature_type", "humanoid (default), beast or construct. Beasts lose the common hand, "
              "object and speech moves.", R.CREATURE_TYPES),
        Field("description", "text", "description", "What it is, for the narrator."),
        Field("willing_to_yield", "flag", "willing to yield", "Unticked: never wants out (a pack animal that "
              "fights to the end).", default=True),
        Field("fixed", "flag", "fixed", FIXED_HELP, default=False),
        Field("tags", "csv", "tags", "Free snake_case words actions can ask for (requires.self_tags, target_tags, "
              "..._tags_any); every spawned instance carries them: undead, pack, large, ... Comma separated."),
        Field("side", "text", "side", "The team every spawned instance starts on. Empty = the instances of this "
              "creature stick together (one pack) and are against everyone else."),
        Field("lethality", "enum", "lethality", "How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, down = stops once they're down (the default), dead = keeps going on the downed. The fight screen can change it for one fight.", R.LETHALITY),
        Field("notes", "text", "notes", "Free notes."),
    ]),
    ("Stats", [Field(f.path, f.kind, f.label, f.help) for f in STAT_FIELDS]),
    ("Overrides", [
        Field("hp", "int", "hp", "Max HP; empty = 18 + 2 x END, like the character builder."),
        Field("stamina", "int", "stamina", "Max stamina; empty = 10 + END."),
        Field("initiative", "int", "initiative", "Turn-order bonus; empty = (2 x AGI + WIT) // 3."),
        Field("speed", "int", "speed", "Cells covered in a free move before the action (a dash covers twice as many). Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form."),
    ]),
]
FORMS = {"action": SECTIONS, "sheet": SHEET_SECTIONS, "creature": CREATURE_SECTIONS}
for _sections in FORMS.values():
    for _title, _fs in _sections:
        for _f in _fs:
            _f.section = _title


# --------------------------------------------------------------------------- dict paths


def get_path(a: dict, path: str):
    cur = a
    for p in path.split("."):
        if cur is True:  # submission: true
            cur = {}
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def set_path(a: dict, path: str, value):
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


class Tick(Checkbox):
    """A checkbox drawn as [x] / [ ], so off never looks ticked."""

    @property
    def _button(self) -> Content:
        return Content.assemble(("[x]" if self.value else "[ ]", self.get_visual_style("toggle--button")))


class CondRow(Horizontal):
    def __init__(self, entry, choices, rolled: bool = True):
        super().__init__(classes="condrow")
        cond = entry if isinstance(entry, str) else (entry or {}).get("cond")
        margin = "" if isinstance(entry, str) or entry is None else str(entry.get("min_margin", ""))
        turns = "" if isinstance(entry, str) or entry is None else str(entry.get("turns", ""))
        opts = [(c, c) for c in choices] + ([(cond, cond)] if cond and cond not in choices else [])
        self.sel = Select(opts, value=cond if cond else Select.NULL, prompt="condition", compact=True)
        self.margin = Input(margin, placeholder="any margin", type="integer", compact=True, classes="small",
                            tooltip="min_margin: hit margin needed for this condition (empty = any hit)")
        self.turns = Input(turns, placeholder="std turns", type="integer", compact=True, classes="small",
                           tooltip="turns: how long it lasts (empty = the condition's default)")
        self.gone = False
        self.show_margin(rolled)

    def show_margin(self, rolled: bool) -> None:
        """The margin box only where a roll decides; one already filled in stays, so it can be cleared (lint
        warns about it)."""
        self.margin.display = rolled or bool(self.margin.value.strip())

    def compose(self) -> ComposeResult:
        yield self.sel
        yield self.margin
        yield self.turns
        yield Button("x", classes="del", compact=True, tooltip="remove this condition")

    def entry(self):
        if self.gone or self.sel.is_blank():
            return None
        e = {"cond": self.sel.value}
        for key, inp in (("min_margin", self.margin), ("turns", self.turns)):
            if inp.value.strip():
                e[key] = int(inp.value)
        return e["cond"] if len(e) == 1 else e


class CondList(Vertical):
    def __init__(self, choices, rolled: bool = True):
        super().__init__(classes="condlist")
        self.choices = choices
        self.rolled = rolled  # see Field.rolled; self_conditions changes with the action (set_rolled)

    def set_rolled(self, rolled: bool) -> None:
        self.rolled = rolled
        for r in self.rows():
            r.show_margin(rolled)

    def compose(self) -> ComposeResult:
        yield Button("+ add condition", classes="add", compact=True)

    def rows(self) -> list[CondRow]:
        return [r for r in self.query(CondRow) if not r.gone]

    def set_value(self, entries):
        for r in self.query(CondRow):
            r.gone = True
            r.remove()
        add = self.query_one(".add")
        for e in entries or []:
            self.mount(CondRow(e, self.choices, self.rolled), before=add)

    def value(self):
        out = [e for e in (r.entry() for r in self.rows()) if e is not None]
        return out or None

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        ev.stop()
        if ev.button.has_class("add"):
            row = CondRow(None, self.choices, self.rolled)
            self.mount(row, before=self.query_one(".add"))
            row.call_after_refresh(row.sel.focus)
            return
        row = next(a for a in ev.button.ancestors if isinstance(a, CondRow))
        row.gone = True
        row.remove()
        self.app.field_changed(self.app.row_of(self))


class FieldRow(Vertical):
    """One field of the form: a label and the widget(s) for its kind, with read/write in action terms."""

    def __init__(self, f: Field, form: str = "action"):
        super().__init__(classes=f"fieldrow kind-{f.kind}")
        self.f = f
        self.form = form  # action | sheet | creature: which record it edits
        self.custom = None  # holding: a personal object that isn't a common one, offered as is
        self.tooltip = f.help

    def compose(self) -> ComposeResult:
        f = self.f
        with Horizontal(classes="line"):
            yield Label(f.label, classes="flabel")
            if f.kind in ("bool", "toggle", "flag"):
                yield Tick("", compact=True, tooltip=f.help)
            elif f.kind == "holding":
                yield Select(holding_options(), compact=True, tooltip=f.help, prompt="nothing")
            elif f.kind in ("text", "id", "dice", "csv", "anygroups"):
                ph = {"dice": "none (e.g. 1d6)", "csv": "none (e.g. back_off, flee)",
                      "anygroups": "none (e.g. prone+dazed, unconscious)"}.get(f.kind, "none")
                yield Input(placeholder=ph, compact=True, tooltip=f.help)
            elif f.kind == "int":
                yield Input(placeholder="none", type="integer", compact=True, tooltip=f.help, classes="small")
            elif f.kind in ("enum", "stat"):
                yield Select([(c, c) for c in f.choices], allow_blank=f.blank, compact=True, tooltip=f.help,
                             prompt="none")
            elif f.kind == "minstat":
                for s in R.STATS:
                    yield Input(placeholder=s, type="integer", compact=True, classes="small stat", name=s,
                                tooltip=f"{s} needed (empty = any)")
            elif f.kind == "multi":
                with Grid(classes="ticks"):
                    for c in f.choices:
                        yield Tick(c, compact=True, name=c, tooltip=f.help)
            elif f.kind == "conds":
                yield CondList(f.choices, f.rolled)

    # -- the value, in the action's terms (None = field absent)
    def read(self):
        f, k = self.f, self.f.kind
        if k in ("bool", "toggle"):
            return True if self.query_one(Checkbox).value else None
        if k == "flag":
            return self.query_one(Checkbox).value
        if k == "holding":
            s = self.query_one(Select)
            if s.is_blank():
                return None
            return copy.deepcopy(self.custom) if s.value == CUSTOM else common_object(s.value)
        if k == "multi":
            on = {t.name for t in self.query(Tick) if t.value}
            return [c for c in f.choices if c in on] or None
        if k == "conds":
            return self.query_one(CondList).value()
        if k in ("enum", "stat"):
            s = self.query_one(Select)
            return None if s.is_blank() else s.value
        if k == "minstat":
            out = {i.name: int(i.value) for i in self.query(Input) if i.value.strip()}
            return out or None
        raw = self.query_one(Input).value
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

    def write(self, v):
        f, k = self.f, self.f.kind
        if k in ("bool", "toggle"):
            self.query_one(Checkbox).value = bool(v)
        elif k == "flag":
            self.query_one(Checkbox).value = bool(f.default if v is None else v)
        elif k == "holding":
            s = self.query_one(Select)
            self.custom = None
            if v is None:
                s.set_options(holding_options())
                s.clear()
            elif v == common_object(v.get("name", "")):
                s.set_options(holding_options())
                s.value = v["name"]
            else:  # a personal object: keep it as an option of its own
                self.custom = copy.deepcopy(v)
                s.set_options(holding_options() + [(f"{v.get('name', '?')} (own object)", CUSTOM)])
                s.value = CUSTOM
        elif k == "multi":
            vals = [v] if isinstance(v, str) else list(v or [])
            for t in self.query(Tick):
                t.value = t.name in vals
        elif k == "conds":
            self.query_one(CondList).set_value(v)
        elif k in ("enum", "stat"):
            s = self.query_one(Select)
            if v is None:
                if f.blank:
                    s.clear()
                return
            if v not in f.choices:  # keep an unusual value (a three-way stat spec) instead of losing it
                s.set_options([(c, c) for c in f.choices] + [(str(v), v)])
            s.value = v
        elif k == "minstat":
            for i in self.query(Input):
                i.value = str((v or {}).get(i.name, ""))
        elif k == "csv":
            self.query_one(Input).value = ", ".join(v or [])
        elif k == "anygroups":
            self.query_one(Input).value = ", ".join(g if isinstance(g, str) else "+".join(g) for g in v or [])
        else:
            self.query_one(Input).value = "" if v is None else str(v)

    def canon(self, v):
        """What the widget reads back after write(v): equal to read() means nothing changed."""
        k = self.f.kind
        if k == "flag":
            return bool(self.f.default if v is None else v)
        if v is None:
            return None
        if k in ("bool", "toggle"):
            return True if v else None
        if k == "multi":
            vals = [v] if isinstance(v, str) else list(v)
            return [c for c in self.f.choices if c in vals] or None
        if k == "conds":
            out = []
            for e in v:
                if isinstance(e, dict) and set(e) == {"cond"}:
                    e = e["cond"]
                out.append(e)
            return out or None
        if k == "anygroups":
            return [g[0] if isinstance(g, list) and len(g) == 1 else g for g in v] or None
        if k in ("text", "id", "dice"):
            return v if str(v).strip() else None
        return v


class ConfirmScreen(ModalScreen[bool]):
    CSS = """
    ConfirmScreen { align: center middle; }
    #box { width: 64; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
    #box Horizontal { height: 3; margin-top: 1; }
    #box Button { margin-right: 2; }
    """
    BINDINGS = [Binding("escape", "no", "Cancel")]

    def __init__(self, question: str, yes: str = "Yes"):
        super().__init__()
        self.question, self.yes = question, yes

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static(self.question)
            with Horizontal():
                yield Button(self.yes, id="yes", variant="error")
                yield Button("Cancel", id="no")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        self.dismiss(ev.button.id == "yes")

    def action_no(self) -> None:
        self.dismiss(False)


# --------------------------------------------------------------------------- files


@dataclass
class Source:
    """A JSON file holding actions: a common actions file, a creatures file or a fighter sheet."""

    kind: str  # common | creatures | sheet | map
    path: Path
    data: dict
    indent: int = 2
    newline: str = "\n"
    trailing: bool = False
    dirty: bool = False
    rel: str = ""  # path relative to its folder (common files: also the mirror's)
    layout: str = "json"  # maps: compact (rows and legend entries one per line, arena.json) or json (json.dumps)

    @classmethod
    def read(cls, kind: str, path: Path, rel: str = "") -> Source:
        raw = path.read_bytes().decode("utf-8")
        m = re.match(r"\{\r?\n( +)", raw)
        return cls(kind, path, json.loads(raw), len(m.group(1)) if m else 2, "\r\n" if "\r\n" in raw else "\n",
                   raw.endswith("\n"), rel=rel or path.name)

    @classmethod
    def read_map(cls, path: Path, rel: str = "") -> Source:
        """A map file, with the layout it was written in (compact when the compact writer gives back its text)."""
        src = cls.read("map", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == map_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    def text(self, data: dict | None = None) -> str:
        data = self.data if data is None else data
        if self.kind == "map" and self.layout == "compact":
            t = map_json_compact(data, self.indent)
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

    def record(self) -> dict | None:
        """What the character form edits: the creature template, or the whole sheet."""
        return self.creature if self.scope == "creature" else self.source.data if self.scope == "sheet" else None


CUSTOM = "__own_object__"


def holding_options() -> list:
    return [(o["name"], o["name"]) for o in R.common_objects()]


def common_object(name: str) -> dict | None:
    o = next((o for o in R.common_objects() if o["name"] == name), None)
    return copy.deepcopy(o) if o else None


def sorted_actions(actions: list) -> list:
    """Display order in the tree (the files keep theirs): by category, then id."""
    return sorted(actions, key=lambda a: (str(a.get("category") or "?"), str(a.get("id") or "")))


def write_atomic(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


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
            except (OSError, ValueError):
                continue
            if isinstance(src.data, dict) and isinstance(src.data.get("actions"), list):
                owners.append(Owner(src, src.data["actions"], "sheet", src.data.get("name", f.stem)))
    for o in owners:
        o.orig_name = o.label
    return owners


# --------------------------------------------------------------------------- maps

MAX_SIDE = 120  # widest / tallest map the form makes
PAINTER_HELP = ("Arrows / hjkl move the cursor, H J K L pan, z overview, c recentre. Space, Enter or a click paint "
                "the selected glyph; r fill, o outline, - line: press at one corner, move, press again (Esc drops "
                "it); e takes the glyph under the cursor; ctrl+z / ctrl+y undo and redo.")
UNDO_MAX = 100  # strokes, resizes and legend changes kept for ctrl+z
NEW_GLYPHS = "#CDTPBW+=*" + "ABEFGHIJKLMNOQRSUVXYZ"  # what Add offers first, in order
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
FLOOR = {"name": "the floor", "tags": []}
DOOR = {"name": "the door", "tags": ["exit"]}


def map_json_compact(data: dict, indent: int = 2) -> str:
    """A map as arena.json is written: the rows one per line, each legend entry on one line, other keys inline."""
    pad = " " * indent

    def dump(v) -> str:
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


def new_map_data(name: str, w: int, h: int, walls: bool) -> dict:
    """A fresh map: walled (a `#` border, a `D` door in the middle of the bottom row, `.` inside) or all floor."""
    if not walls:
        return {"name": name, "rows": ["." * w for _ in range(h)], "legend": {".": dict(FLOOR)}}
    rows = ["#" * w] + ["#" + "." * (w - 2) + "#" for _ in range(h - 2)] + ["#" * w]
    rows[-1] = rows[-1][: w // 2] + "D" + rows[-1][w // 2 + 1:]
    return {"name": name, "rows": rows,
            "legend": {"#": copy.deepcopy(WALL), ".": dict(FLOOR), "D": copy.deepcopy(DOOR)}}


def rect_cells(a, b) -> list:
    return [(x, y) for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1)
            for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1)]


def outline_cells(a, b) -> list:
    x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
    return [c for c in rect_cells(a, b) if c[0] in (x0, x1) or c[1] in (y0, y1)]


def line_cells(a, b) -> list:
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


def paint_rows(rows: list, cells, glyph: str) -> list:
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
    """The grid to draw a map being edited with, or None when its rows or legend can't make one (fix it in the
    JSON tab)."""
    if map_size(data) is None or not isinstance(data.get("legend"), dict):
        return None
    try:
        return R.grid_of({**data, "name": str(data.get("name"))})
    except (KeyError, TypeError, AttributeError):
        return None


@dataclass
class MapDoc:
    """A map file being edited: its Source (the data is the file's, not the engine's grid) and the undo stacks of
    (rows, legend) snapshots."""

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None

    @property
    def data(self) -> dict:
        return self.source.data

    @property
    def name(self) -> str:
        n = self.data.get("name")
        return n if isinstance(n, str) and n.strip() else self.source.path.stem

    @property
    def label(self) -> str:
        """The tree label: the name, plus the path for a map in a subfolder."""
        return self.name + (f" ({self.source.rel})" if "/" in self.source.rel else "")

    def state(self) -> tuple:
        return copy.deepcopy(self.data.get("rows")), copy.deepcopy(self.data.get("legend"))

    def restore(self, st: tuple) -> None:
        for key, v in zip(("rows", "legend"), st):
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
        if not self.undo:
            return False
        self.redo.append(self.state())
        self.restore(self.undo.pop())
        return True

    def step_forward(self) -> bool:
        if not self.redo:
            return False
        self.undo.append(self.state())
        self.restore(self.redo.pop())
        return True

    def paint(self, cells, glyph: str) -> bool:
        """Put `glyph` on `cells` (one undo step); False when nothing changed."""
        rows = self.data["rows"]
        new = paint_rows(rows, cells, glyph)
        if new == rows:
            return False
        self.snapshot()
        self.data["rows"] = new
        return True


def load_maps(root: Path | None) -> tuple[list[MapDoc], list[str]]:
    """Every map file R.map_catalog() lists under `root`, read raw (a file the engine rejects is still opened when
    it is a JSON object; its lint shows why), and the files skipped because they aren't one."""
    if root is None or not Path(root).exists():
        return [], []
    root = Path(root)
    docs, skipped = [], []
    for entry in R.map_catalog(root):
        f = Path(entry["path"])
        rel = f.relative_to(root).as_posix() if root.is_dir() else f.name
        try:
            src = Source.read_map(f, rel)
        except (OSError, ValueError):
            skipped.append(rel)
            continue
        if not isinstance(src.data, dict):
            skipped.append(rel)
            continue
        docs.append(MapDoc(src))
    return docs, skipped


class MapPainter(MV.MapView):
    """The map being edited, through a window that follows the cursor (MapView's keys: arrows/hjkl, H J K L pan,
    PgUp/PgDn, the wheel, z overview, c recentre). Every cell is a cursor cell. Space, Enter or a click paint the
    selected glyph; r, o and - fill, outline and draw a line from an anchor (first press) to the cursor (second
    press), Esc drops the anchor; e takes the glyph under the cursor. The owner sets `stroke(cells)` (apply a
    paint), `picked(glyph)` (eyedropper) and `moved()` (the cursor or the tool changed)."""

    BINDINGS = [
        Binding("space", "paint", "Paint"),
        Binding("enter", "pick", "Paint", show=False),
        Binding("escape", "clear", "Drop anchor", show=False),
        Binding("r", "tool('fill')", "Fill"),
        Binding("o", "tool('outline')", "Outline"),
        Binding("minus", "tool('line')", "Line"),
        Binding("e", "eyedrop", "Pick glyph"),
    ]

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.data: dict | None = None
        self.glyph = "."
        self.anchor: tuple | None = None
        self.tool: str | None = None
        self.window = MV.Viewport()
        self.stroke = lambda cells: None
        self.picked = lambda glyph: None
        self.moved = lambda: None
        self.redraw = self.draw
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

    def fit(self) -> None:
        if self.grid is None:
            return
        size = self.content_size
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.call_after_refresh(self.refit)
        self.window.fit(self.grid, max(1, size.width // 2), max(1, size.height))
        self.reveal(self.cursor)

    def refit(self) -> None:
        if self.grid is not None and self.content_size.width and self.content_size.height:
            self.fit()
            self.draw()

    def on_resize(self, ev) -> None:
        self.fit()
        self.draw()

    def on_blur(self) -> None:  # the cursor stays where it was (MapView drops it)
        self.overview = False
        self.draw()

    def preview(self) -> list:
        if self.anchor is None or self.tool is None or self.cursor is None:
            return []
        return SHAPES[self.tool](self.anchor, self.cursor)

    def draw(self) -> None:
        if self.grid is None:
            self.update(Text("The rows or the legend are broken: fix them in the JSON tab to paint.", "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(self.grid, (), window=self.window, cursor=self.ov_cursor,
                                                cols=size.width or None, rows=size.height or None,
                                                glyph_rows=self.data["rows"], tileset=self.app.tileset)
            self.update(t)
        else:
            self.update(MV.map_text(self.grid, (), shade=set(self.preview()), cursor=self.cursor, anchor=self.anchor,
                                    window=self.window, rows=self.data["rows"], tileset=self.app.tileset))
        self.moved()

    def action_paint(self) -> None:
        if self.grid is not None and self.cursor is not None and not self.overview:
            self.stroke([self.cursor])

    def action_tool(self, kind: str) -> None:
        """First press: the anchor; the second press of the same key applies the shape to the cursor."""
        if self.grid is None or self.cursor is None or self.overview:
            return
        if self.anchor is None or self.tool != kind:
            self.anchor, self.tool = self.cursor, kind
            return self.draw()
        cells = SHAPES[kind](self.anchor, self.cursor)
        self.anchor = self.tool = None
        self.stroke(cells)
        self.draw()

    def cancel(self) -> None:
        self.anchor = self.tool = None
        self.draw()

    def action_eyedrop(self) -> None:
        if self.grid is None or self.cursor is None:
            return
        x, y = self.cursor
        self.glyph = self.data["rows"][y][x]
        self.picked(self.glyph)
        self.draw()


class MapForm(Vertical):
    """The map form; ctrl+z / ctrl+y work from any of its fields."""

    BINDINGS = [
        Binding("ctrl+z", "app.map_undo", "Undo"),
        Binding("ctrl+y", "app.map_redo", "Redo"),
    ]


SIGHT_CHOICES = [("opaque", "opaque"), ("see-through", "clear")]  # a legend entry's `opaque` (unset: as blocks)
SIGHT_OF = {True: "opaque", False: "clear"}


def default_tile(tileset: dict, glyph: str, e: dict) -> str:
    """The tile a legend entry gets from the tileset's defaults (its tags and blocks; `.` the floor's)."""
    tags = e.get("tags") if isinstance(e.get("tags"), list) else []
    return MV.tile_name(tileset, {"tags": [t for t in tags if isinstance(t, str)], "blocks": e.get("blocks") is True},
                        floor=glyph == ".")


def resolved_tile(tileset: dict, glyph: str, e: dict) -> tuple[str, str]:
    """(the tile an entry is drawn with, how: "named", "default", or "named 'x' isn't in the tileset")."""
    own = e.get("tile")
    if isinstance(own, str) and own in tileset["tiles"]:
        return own, "named"
    how = f"'{own}' isn't in the {tileset['name']} tileset, its default" if isinstance(own, str) else "default"
    return default_tile(tileset, glyph, e), how


def tile_options(tileset: dict, own) -> list:
    """The tile picker's options: every tile of the tileset (a named tile it lacks too, marked)."""
    opts = [(t, t) for t in tileset["tiles"]]
    if isinstance(own, str) and own not in tileset["tiles"]:
        opts.append((f"{own} (not in {tileset['name']})", own))
    return opts


class LegendRow(Horizontal):
    """One legend entry: glyph, name, tags, cost, sight, blocks, hidden, tile, remove. Bound to a map and a glyph
    (the key it edits). Effects are edited in the JSON tab (the summary lists them)."""

    def __init__(self, doc: MapDoc, glyph: str, tileset: dict | None = None):
        super().__init__(classes="legendrow")
        self.doc, self.glyph, self.gone = doc, glyph, False
        self.tileset = MV.load_tileset(tileset)
        e = doc.data["legend"][glyph]
        tags = e.get("tags")
        self.g = Input(glyph, max_length=1, compact=True, classes="glyph",
                       tooltip="the glyph in the rows: one character no other entry uses (its cells follow)")
        self.name_in = Input(str(e.get("name", "")), placeholder="name", compact=True, classes="lname",
                             tooltip="what the narrator calls it (the bar, the door)")
        self.tags_in = Input(", ".join(map(str, tags)) if isinstance(tags, list) else "", placeholder="tags",
                             compact=True, classes="ltags",
                             tooltip="feature tags, comma separated: wall, exit, tree... (self_near / target_near)")
        cost = e.get("cost")
        self.cost_in = Input(str(cost) if cost is not None else "", placeholder="cost", type="integer", compact=True,
                             classes="lcost", tooltip="cost: steps it takes to enter (empty = 1: floor); on a "
                                                      "blocking cell it makes it crossable (a table, the bar)")
        op = e.get("opaque")
        self.opaque = Select(SIGHT_CHOICES, value=Select.NULL if op is None else SIGHT_OF[bool(op)],
                             prompt="sight: as blocks", compact=True, classes="lopaque",
                             tooltip="opaque: blocks line of sight (unset: when it blocks); a window blocks but is "
                                     "see-through, a crowd lets you pass but is opaque")
        self.blocks = Tick("blocks", bool(e.get("blocks")), compact=True,
                           tooltip="nobody can stand on or pass it (a wall, the bar); with a cost it can be crossed")
        self.hidden = Tick("hidden", bool(e.get("hidden")), compact=True,
                           tooltip="a trap: drawn and named as floor in a fight until one of its effects goes off "
                                   "on the cell (it must look like floor: no blocks, cost or opaque)")
        own = e.get("tile")
        self.tile = Select(tile_options(self.tileset, own), value=own if isinstance(own, str) else Select.NULL,
                           prompt=self.default_prompt(), compact=True, classes="ltile",
                           tooltip="how it is drawn (display only): a tile of the tileset, or the default its tags "
                                   "pick")

    def default_prompt(self) -> str:
        e = self.doc.data["legend"].get(self.glyph)
        return f"(default: {default_tile(self.tileset, self.glyph, e if isinstance(e, dict) else {})})"

    def compose(self) -> ComposeResult:
        yield self.g
        yield self.name_in
        yield self.tags_in
        yield self.cost_in
        yield self.opaque
        yield self.blocks
        yield self.hidden
        yield self.tile
        yield Button("x", classes="ldel", compact=True, tooltip="remove this entry (its cells become floor)")


HIDDEN_RULE = "a hidden entry must look like floor (no blocks, cost or opaque)"  # schema.LegendEntry's message


def terrain_words(e: dict) -> str:
    """A legend entry's terrain in one line for the summary: cost (slow, or crossable on a blocking cell), sight,
    and each effect ("enter: AGI 6 or prone"); "" when it has none."""
    out = []
    cost = e.get("cost")
    if isinstance(cost, int) and not isinstance(cost, bool):
        out.append(f"crossable, cost {cost}" if e.get("blocks") else f"slow, cost {cost}")
    if e.get("opaque") is True and not e.get("blocks"):
        out.append("blocks sight")
    elif e.get("opaque") is False and e.get("blocks"):
        out.append("see-through")
    for x in e.get("effects", []) if isinstance(e.get("effects"), list) else []:
        if not isinstance(x, dict):
            continue
        what = [c if isinstance(c, str) else str(c.get("cond")) for c in x.get("conditions", [])
                if isinstance(c, (str, dict))]
        what += [f"{x['damage']} damage"] if x.get("damage") else []
        chk = x.get("check") if isinstance(x.get("check"), dict) else None
        body = (f"{chk.get('stat')} {chk.get('dc')} or " if chk else "") + ", ".join(map(str, what))
        out.append(f"{x.get('when')}{' once' if x.get('once') is True else ''}: {body}"
                   + (f" ({x['text']})" if isinstance(x.get("text"), str) else ""))
    if e.get("hidden") is True:
        out.append("hidden" + (f", then {e['spent_name']}" if isinstance(e.get("spent_name"), str) else ""))
    return "; ".join(out)


class NewMapScreen(ModalScreen[dict | None]):
    """New map: a name, a size and whether to put walls around. `check(name, w, h, walls)` returns why it is
    refused (None: fine)."""

    CSS = """
    NewMapScreen { align: center middle; }
    #newmap { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #newmap Horizontal { height: auto; margin-top: 1; }
    #newmap Input.small { width: 10; margin-right: 2; }
    #newmap Button { margin-right: 2; }
    #newmap-error { color: $error; height: auto; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, check):
        super().__init__()
        self.check = check

    def compose(self) -> ComposeResult:
        with Vertical(id="newmap"):
            yield Static("New map (written on ctrl+s)")
            yield Input(placeholder="name", id="newmap-name")
            with Horizontal():
                yield Input("20", placeholder="width", type="integer", id="newmap-w", classes="small")
                yield Input("15", placeholder="height", type="integer", id="newmap-h", classes="small")
                yield Tick("walls around", True, id="newmap-walls")
            yield Static("", id="newmap-error")
            with Horizontal():
                yield Button("Create", id="newmap-create", variant="primary")
                yield Button("Cancel", id="newmap-cancel")

    def create(self) -> None:
        name = self.query_one("#newmap-name", Input).value.strip()
        try:
            w, h = (int(self.query_one(f"#newmap-{k}", Input).value) for k in ("w", "h"))
        except ValueError:
            w = h = 0
        walls = self.query_one("#newmap-walls", Tick).value
        if why := self.check(name, w, h, walls):
            self.query_one("#newmap-error", Static).update(why)
            return
        self.dismiss({"name": name, "w": w, "h": h, "walls": walls})

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        ev.stop()
        self.create() if ev.button.id == "newmap-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        ev.stop()
        self.create()

    def on_input_changed(self, ev: Input.Changed) -> None:
        ev.stop()

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        ev.stop()

    def action_cancel(self) -> None:
        self.dismiss(None)


# --------------------------------------------------------------------------- app


class EditorApp(App):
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
    .legendrow Input.lname { width: 1fr; }
    .legendrow Input.ltags { width: 12; margin-left: 1; }
    .legendrow Tick { width: 11; }
    .legendrow Input.lcost { width: 6; margin-left: 1; }
    .legendrow Select.lopaque { width: 18; margin-left: 1; }
    .legendrow Select.ltile { width: 26; margin-left: 1; }
    .legendrow Button { min-width: 3; }
    """
    BINDINGS = [
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("ctrl+n", "new", "New action", priority=True),
        Binding("ctrl+q", "quit_safely", "Quit", priority=True),
    ]

    def __init__(self, common: Path = R.COMMON_PATH, creatures: Path = R.COMMON_CREATURES_PATH,
                 fighters: Path | None = FIGHTERS_PATH, mirror: Path | None = MIRROR_PATH,
                 maps: Path | None = R.MAPS_PATH, tiles: str | None = None):
        super().__init__()
        self.tiles = tiles  # --tiles NAME|PATH; None: dark or light by the theme (pick_tiles())
        self.tileset = MV.load_tileset(tiles or "dark")
        if RATING_JOBS > 1:  # the rating's worker processes need multiprocessing's resource tracker, which can't
            from multiprocessing import resource_tracker  # start once the app has taken over stderr

            resource_tracker.ensure_running()
        self.maps_root = None if maps is None else Path(maps)
        self.ready = False  # True once the start-up tree cursor has landed (for tests; the app never reads it)
        self.maps, self.skipped_maps = load_maps(self.maps_root)
        self.map: MapDoc | None = None  # the map the middle panel is editing (mode "map")
        self.new_kind: str | None = None  # "map" while a map or the Maps group is highlighted: New makes a map
        self.maps_node = None
        self._map_timer = None
        self.size_pending = False  # a crop confirmation is open
        self.common_root, self.creatures_root, self.fighters_root = Path(common), Path(creatures), fighters
        self.mirror = mirror if mirror and Path(mirror).is_dir() else None
        self.owners = load_owners(self.common_root, self.creatures_root, fighters)
        self.owner: Owner | None = None  # whose action or character the middle panel is editing
        self.new_owner: Owner | None = None  # where New puts an action: the file/creature/fighter last highlighted
        self.new_category: str | None = None  # ... and its category, when a category node was highlighted
        self.action: dict | None = None
        self.rows: dict[str, FieldRow] = {}  # the action form
        self.char_rows: dict[str, dict[str, FieldRow]] = {"sheet": {}, "creature": {}}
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
        yield Header()
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield Tree("actions", id="tree")
                with Horizontal(id="tools"):
                    yield Button("New", id="new", compact=True, tooltip="new action in this file (ctrl+n)")
                    yield Button("Copy", id="copy", compact=True, tooltip="duplicate the highlighted action")
                    yield Button("Delete", id="delete", compact=True, variant="error",
                                 tooltip="delete the highlighted action")
            with Vertical(id="center"):
                with TabbedContent(id="tabs"):
                    with TabPane("Form", id="formtab"), ContentSwitcher(initial="form", id="forms"):
                        with VerticalScroll(id="form"):
                            for title, fs in SECTIONS:
                                with Collapsible(title=title, collapsed=title not in ("Basics", "Roll",
                                                                                      "Damage and effects")):
                                    for f in fs:
                                        row = FieldRow(f)
                                        self.rows[f.path] = row
                                        yield row
                        for kind in ("sheet", "creature"):
                            with VerticalScroll(id=f"form-{kind}"):
                                yield Static(id=f"info-{kind}", classes="info")
                                for title, fs in FORMS[kind]:
                                    with Collapsible(title=title, collapsed=title == "Reasons"):
                                        for f in fs:
                                            row = FieldRow(f, kind)
                                            self.char_rows[kind][f.path] = row
                                            yield row
                        with MapForm(id="form-map"):
                            with Horizontal(classes="mapline"):
                                yield Label("name")
                                yield Input(placeholder="map name", id="map-name", compact=True,
                                            tooltip="the map's name (the map picker lists names)")
                                yield Label("tags")
                                yield Input(placeholder="none (scene tags: blinding, ...)", id="map-tags",
                                            compact=True, tooltip="scene tags of the whole map (requires.env_tag), "
                                            "comma separated; merged with --env")
                            with Horizontal(classes="mapline"):
                                yield Label("width")
                                yield Input(type="integer", id="map-w", compact=True, classes="small",
                                            tooltip=f"1-{MAX_SIDE}, applied on Enter: columns are added (floor) or "
                                            "cropped on the right")
                                yield Label("height")
                                yield Input(type="integer", id="map-h", compact=True, classes="small",
                                            tooltip=f"1-{MAX_SIDE}, applied on Enter: rows are added (floor) or "
                                            "cropped at the bottom")
                            yield Static(id="map-status")
                            with Horizontal(id="map-body"):
                                yield MapPainter(id="painter")
                                with Vertical(id="palette-box"):
                                    yield OptionList(id="palette")
                                    yield VerticalScroll(id="legend-rows")
                                    yield Button("+ add feature", id="legend-add", compact=True,
                                                 tooltip="a new legend entry with an unused glyph")
                    with TabPane("JSON", id="jsontab"):
                        yield TextArea(id="json", tab_behavior="indent")
                        with Horizontal(id="jsonbar"):
                            yield Button("Apply JSON", id="apply", compact=True, variant="primary")
                yield Static("Hover or focus a field to see what it does.", id="help")
            with VerticalScroll(id="right"):
                with Horizontal(classes="matchup"):
                    yield Label("attacker", classes="mlabel")
                    yield Select(self.matchup_options(True), value="owner", allow_blank=False, id="attacker",
                                 compact=True, tooltip="who uses the action in the figures below")
                with Horizontal(classes="matchup"):
                    yield Label("defender", classes="mlabel")
                    yield Select(self.matchup_options(False), value="base:5", allow_blank=False, id="defender",
                                 compact=True, tooltip="who it is used on")
                yield Static(id="problems")
                yield Static(id="stats")
        yield Footer()

    def matchup_options(self, attacker: bool) -> list:
        opts = [("its owner (common: every stat 5)", "owner")] if attacker else []
        opts += [(f"every stat {n}", f"base:{n}") for n in range(2, 10)]
        opts += [(f"creature: {o.label}", f"creature:{i}") for i, o in enumerate(self.owners) if o.scope == "creature"]
        opts += [(f"fighter: {o.label}", f"sheet:{i}") for i, o in enumerate(self.owners) if o.scope == "sheet"]
        return opts

    def rebuild_matchups(self) -> None:
        """The attacker / defender lists name fighters and creatures: rebuild them after a rename, keeping the
        selection."""
        for wid, attacker in (("#attacker", True), ("#defender", False)):
            sel = self.main.query_one(wid, Select)
            keep = sel.value
            with sel.prevent(Select.Changed):
                sel.set_options(self.matchup_options(attacker))
                sel.value = keep

    def pick_tiles(self, *changed) -> None:
        """The painter's tileset: --tiles, else `light` on a light theme and `dark` otherwise (again on a theme
        change: the painter, the legend rows and the summary follow)."""
        if self.tiles:
            return
        ts = MV.load_tileset("dark" if self.current_theme.dark else "light")
        if ts is self.tileset:
            return
        self.tileset = ts
        if changed and self.mode == "map" and self.map is not None:
            self.rebuild_legend_rows()
            self.painter().show(self.map.data)
            self.map_changed(now=True)

    def on_mount(self) -> None:
        self.pick_tiles()
        if not self.tiles:
            self.theme_changed_signal.subscribe(self, self.pick_tiles)
        tree = self.main.query_one(Tree)
        tree.show_root = False
        groups = {
            "common": tree.root.add("Common actions", expand=True),
            "creature": tree.root.add("Creatures", expand=False),
            "sheet": tree.root.add("Fighters", expand=False),
        }
        self.maps_node = tree.root.add("Maps", data={"maps": True}, expand=False)
        for doc in self.maps:
            doc.node = self.maps_node.add_leaf(doc.label, data={"map": doc})
        for rel in self.skipped_maps:
            self.notify(f"maps/{rel} is not a JSON object: skipped", severity="warning", timeout=8)
        painter = self.main.query_one("#painter", MapPainter)
        painter.stroke, painter.picked, painter.moved = self.map_stroke, self.map_picked, self.show_map_status
        files = {}
        for o in self.owners:
            parent = groups[o.scope]
            if o.scope == "creature":
                key = o.source.path
                if key not in files:
                    files[key] = parent.add(o.source.rel, expand=True)
                parent = files[key]
            node = parent.add(o.label, data={"owner": o}, expand=o.scope == "common")
            o.nodes["owner"] = node
            self.fill_owner(o)
        self.main.query_one("#help", Static).can_focus = False
        first = next((o for o in self.owners if o.actions), None)
        if first:
            a = sorted_actions(first.actions)[0]
            self.select(first, a)
            first.nodes[id(a)].parent.expand()
            self.cursor_to(first, a)
        tree.call_after_refresh(setattr, self, "ready", True)  # after the cursor's move(), queued before it
        tree.focus()

    def fill_owner(self, o: Owner, show: dict | None = None) -> None:
        """(Re)build an owner's subtree: a node per category, alphabetical, its actions sorted by id. Categories
        the user opened stay open; the one holding `show` is opened and the cursor put on it."""
        owner_node = o.nodes["owner"]
        opened = {n.data["category"] for n in owner_node.children if n.is_expanded}
        owner_node.remove_children()
        o.nodes = {"owner": owner_node}
        groups: dict[str, list] = {}
        for a in sorted_actions(o.actions):
            groups.setdefault(str(a.get("category") or "?"), []).append(a)
        for cat in sorted(groups):
            show_here = show is not None and any(a is show for a in groups[cat])
            cnode = owner_node.add(f"{cat} [dim]({len(groups[cat])})[/dim]", data={"owner": o, "category": cat},
                                   expand=cat in opened or show_here)
            for a in groups[cat]:
                o.nodes[id(a)] = cnode.add_leaf(str(a.get("id") or "?"), data={"owner": o, "action": a})
        if show is not None:
            owner_node.expand()
            self.cursor_to(o, show)

    def cursor_to(self, o: Owner, a: dict) -> None:
        """Put the tree cursor on `a` once the tree has laid out its new lines (a node's line isn't known
        before; by then the subtree may have been rebuilt again, so look the node up then)."""
        tree = self.main.query_one(Tree)

        def move() -> None:
            if (node := o.nodes.get(id(a))) is not None:
                tree.move_cursor(node)

        tree.call_after_refresh(move)

    # ------------------------------------------------------------------ selection
    def on_tree_node_highlighted(self, ev: Tree.NodeHighlighted) -> None:
        if not ev.control.has_focus:  # the cursor moved because the tree was rebuilt, not by the user
            return
        d = ev.node.data or {}
        if d.get("map") is not None:
            if d["map"] is not self.map or self.mode != "map":
                self.select_map(d["map"])
            return
        if d.get("maps"):
            self.new_kind = "map"
            return
        self.new_kind = None
        if d.get("action") is not None and d["action"] is not self.action:
            self.select(d["owner"], d["action"])
        elif d.get("owner") and "category" not in d and d["owner"].scope != "common":
            if d["owner"].record() is not self.char:
                self.select_char(d["owner"])
        elif d.get("owner"):  # a category or a common file: only where New goes, the form stays as it is
            self.new_owner = d["owner"]
            self.new_category = d.get("category") if d.get("category") in R.CATEGORIES else None

    def select(self, o: Owner, a: dict) -> None:
        self.owner, self.new_owner, self.action = o, o, a
        self.new_category = a.get("category") if a.get("category") in R.CATEGORIES else None
        self.mode, self.char, self.map, self.new_kind = "action", None, None, None
        self.main.query_one("#forms", ContentSwitcher).current = "form"
        self.show_matchup(True)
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
        self.mode, self.char, self.map, self.new_kind = o.scope, o.record(), None, None
        self.main.query_one("#forms", ContentSwitcher).current = f"form-{o.scope}"
        self.show_matchup(False)
        for path, row in self.char_rows[o.scope].items():
            row.write(get_path(self.char, path))
        self.show_json()
        self.sub_title = f"{o.scope}: {o.label}"
        self.changed(recompute=True)

    def show_matchup(self, on: bool) -> None:
        for m in self.main.query(".matchup"):
            m.display = on

    def json_view(self) -> dict:
        """What the JSON tab shows: the action, or the character without its actions (edited in the tree) and
        without a `current_status` left over from before fight states (kept as is on apply and save)."""
        if self.mode == "action":
            return self.action
        if self.mode == "map":
            return self.map.data
        return {k: v for k, v in self.char.items() if k not in ("actions", "current_status", "_path")}

    def show_json(self) -> None:
        self.main.query_one("#json", TextArea).load_text(json.dumps(self.json_view(), indent=2, ensure_ascii=False))

    def refresh_visibility(self) -> None:
        a = self.action or {}
        for path, row in self.rows.items():
            root = path.split(".")[0]
            if root in TOGGLE_DEFAULTS and "." in path:
                row.display = root in a
        # self_conditions of a self action land without a roll (unless it rolls against clinchers)
        rolled = a.get("target", "opponent") != "self" or bool(a.get("vs_clinchers"))
        self.rows["self_conditions"].query_one(CondList).set_rolled(rolled)

    # ------------------------------------------------------------------ editing
    def row_of(self, w) -> FieldRow | None:
        for x in [w, *w.ancestors]:
            if isinstance(x, FieldRow):
                return x
        return None

    def on_input_changed(self, ev: Input.Changed) -> None:
        if ev.value != ev.input.value:  # queued before the field was rewritten (another map, another record)
            return
        if row := self.row_of(ev.input):
            self.field_changed(row)
        elif (lr := self.legend_row_of(ev.input)) is not None:
            self.legend_changed(lr, ev.input)
        elif ev.input.id in ("map-name", "map-tags"):
            self.map_field_changed(ev.input)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()

    def on_input_blurred(self, ev: Input.Blurred) -> None:
        if ev.input.id in ("map-w", "map-h"):
            self.apply_size()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        if ev.option_list.id != "palette" or ev.option_list.highlighted != ev.option_index:
            return  # an event from before the palette was rebuilt
        painter = self.main.query_one("#painter", MapPainter)
        painter.glyph = ev.option.id
        self.show_map_status()
        if self.map is not None:
            self.show_map_summary()

    def on_select_changed(self, ev: Select.Changed) -> None:
        if ev.select.id in ("attacker", "defender"):
            self.changed(recompute=True)
        elif row := self.row_of(ev.select):
            self.field_changed(row)
        elif (lr := self.legend_row_of(ev.select)) is not None and ev.value == ev.select.value:
            self.legend_changed(lr, ev.select)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        if row := self.row_of(ev.checkbox):
            self.field_changed(row)
        elif (lr := self.legend_row_of(ev.checkbox)) is not None:
            self.legend_changed(lr, ev.checkbox)

    def field_changed(self, row: FieldRow) -> None:
        if row.form != "action":
            return self.char_field_changed(row)
        a = self.action
        if a is None:
            return
        try:
            new = row.read()
        except ValueError:  # half-typed number
            return
        path = row.f.path
        old = get_path(a, path)
        if row.f.kind == "toggle":
            if bool(new) == (path in a):
                return
            if new:
                set_path(a, path, self.stash.pop(path, copy.deepcopy(TOGGLE_DEFAULTS[path])))
            else:
                self.stash[path] = a.pop(path)
            for p, r in self.rows.items():  # show the section's values
                if p.startswith(path + "."):
                    r.write(get_path(a, p))
            self.refresh_visibility()
        else:
            if new == row.canon(old):
                return
            set_path(a, path, new)
        self.mark_dirty()
        if path in ("id", "category") and self.owner:
            self.fill_owner(self.owner, a)  # re-sort, or move it to its new category
        if path in ("target", "vs_clinchers"):
            self.refresh_visibility()
        self.show_json()
        self.changed(recompute=True)

    def char_field_changed(self, row: FieldRow) -> None:
        c = self.char
        if c is None or row.form != self.mode:
            return
        try:
            new = row.read()
        except ValueError:
            return
        path = row.f.path
        old = get_path(c, path)
        if new == row.canon(old):
            return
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
            self.rebuild_matchups()
        self.mark_dirty()
        self.show_json()
        self.changed(recompute=True)

    def mark_dirty(self, owner: Owner | None = None) -> None:
        o = owner or self.owner
        if o:
            o.source.dirty = True
        self.show_dirty()

    def show_dirty(self) -> None:
        for x in self.owners:
            node = x.nodes.get("owner")
            if node:
                node.set_label(("* " if x.source.dirty else "") + x.label)
        for d in self.maps:
            if d.node is not None:
                d.node.set_label(("* " if d.source.dirty else "") + d.label)
        n = len({x.source.path for x in self.owners if x.source.dirty} | {d.source.path for d in self.maps
                                                                          if d.source.dirty})
        self.title = f"Brawl editor ({n} unsaved file{'s' if n != 1 else ''})" if n else "Brawl editor"

    def on_descendant_focus(self, ev) -> None:
        if row := self.row_of(ev.control):
            f = row.f
            self.main.query_one("#help", Static).update(Text.assemble((f"{f.path}", "bold"), "  ", f.help))
        elif isinstance(ev.control, MapPainter):
            self.main.query_one("#help", Static).update(Text.assemble(("map", "bold"), "  ", PAINTER_HELP))
        elif self.mode == "map" and ev.control.tooltip and ev.control.screen is self.main:
            self.main.query_one("#help", Static).update(str(ev.control.tooltip))

    # ------------------------------------------------------------------ problems and stats
    def common_actions(self) -> list:
        return [a for o in self.owners if o.scope == "common" for a in o.actions]

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        common = self.common_actions()
        siblings = common if o.scope == "common" else o.actions
        kind = R.creature_type(o.creature if o.creature is not None else o.source.data)
        return B.lint(a, [s for s in siblings if s is not a], common, o.scope, kind, self.known_tags(),
                      self.map_feature_tags())

    def map_feature_tags(self) -> set | None:
        """Every feature tag of the maps the editor holds, saved or not (None without a maps folder: the shipped
        maps then)."""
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

    def changed(self, recompute: bool) -> None:
        if self.mode == "map":
            return self.map_changed()
        if self.mode != "action":
            return self.char_changed(recompute)
        if self.action is None:
            return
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

    # ------------------------------------------------------------------ characters
    def char_problems(self, o: Owner) -> tuple[list, list]:
        c = o.record()
        if c is None:  # a common file: no character to check
            return [], []
        if o.scope == "sheet":
            names = {x.record().get("name") for x in self.owners if x.scope == "sheet" and x is not o}
            errors, warnings = B.lint_sheet(c, names)
            if c.get("name") != o.orig_name:
                warnings.append(f"renamed: a saved fight (fight.state) knows them as {o.orig_name!r} and won't "
                                "find their status")
        else:
            ids = {x.creature.get("id") for x in self.owners if x.scope == "creature" and x is not o}
            errors, warnings = B.lint_creature(c, ids)
        bad = [a.get("id") for a in o.actions if self.problems(o, a)[0]]
        if bad:
            errors.append(f"actions with errors: {', '.join(map(str, bad))}")
        return errors, warnings

    def char_changed(self, recompute: bool) -> None:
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
            t.append(" (formula)" if not c.get("speed") else f" (formula {d['speed']})" if spd != d["speed"] else "",
                     "dim")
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
        if self.mode == "action" or self.char is None or not self.is_running or not self.screen_stack:
            return
        gen = self.gen
        box = self.main.query_one("#stats", Static)
        if self.char_problems(self.owner)[0]:
            box.update(Text("Strength: fix the errors first.", "yellow"))
            return
        char = self.rating_input()
        if R.fixed(char):  # nothing to play: the reason at once
            return self.show_rating(gen, RT.rate(char))
        pool = copy.deepcopy(self.common_actions())
        key = json.dumps([char, pool], sort_keys=True, default=str)
        if key in self.rating_cache:
            return self.show_rating(gen, self.rating_cache[key])
        box.update(Text("Strength: fighting the ladder...", "dim"))
        self.run_worker(lambda: self.rating_worker(gen, char, pool, key), thread=True, group="rating")

    def rating_worker(self, gen, char, pool, key) -> None:
        def progress(partial):
            try:
                self.call_from_thread(self.show_rating_progress, gen, partial)
            except RuntimeError:
                pass

        with self.lock:
            if gen != self.gen:
                return
            try:
                r = RT.rate(char, pool, stop=lambda: gen != self.gen, progress=progress, jobs=RATING_JOBS)
            except Exception as ex:  # an own action the engine can't run
                r = {"error": f"{type(ex).__name__}: {ex}"}
        if r is None:  # superseded by a newer edit
            return
        if "error" not in r:
            self.rating_cache[key] = r
        try:
            self.call_from_thread(self.show_rating, gen, r)
        except RuntimeError:
            pass

    def stats_box(self) -> Static | None:
        """The right panel, or None while the app shuts down (a worker's result can arrive after the screen
        is gone)."""
        if not self.screen_stack:
            return None
        try:
            return self.main.query_one("#stats", Static)
        except NoMatches:
            return None

    def show_rating_progress(self, gen, partial) -> None:
        if gen != self.gen or (box := self.stats_box()) is None:
            return
        done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(partial["rungs"].items()))
        box.update(Text(f"Strength: fighting the ladder... {done}", "dim"))

    def show_rating(self, gen, r) -> None:
        if gen != self.gen or (box := self.stats_box()) is None:
            return
        self.last_rating = r
        box.update(render_rating(r, self.char, self.owner.scope))

    def fighter_for(self, key: str) -> dict:
        kind, _, rest = key.partition(":")
        if kind == "owner":
            o = self.owner
            try:
                if o.scope == "sheet":
                    return B.fighter(o.source.data)
                if o.scope == "creature":
                    return R.creature_sheet(o.creature, o.label)
            except (KeyError, TypeError):
                pass
            return B.baseline(5)
        if kind == "base":
            return B.baseline(int(rest))
        o = self.owners[int(rest)]
        return B.fighter(o.source.data) if kind == "sheet" else R.creature_sheet(o.creature, o.label)

    @property
    def main(self):
        """The editor's own screen (queries must not land on a confirm dialog that's open)."""
        return self.screen_stack[0]

    def compute_stats(self) -> None:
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
        self.run_worker(lambda: self.stats_worker(gen, a, att, dfn, pool, mkey), thread=True, group="stats")

    def stats_worker(self, gen, a, att, dfn, pool, mkey) -> None:
        with self.lock:
            if gen != self.gen:
                return
            rep = B.analyze(a, att, dfn)
            grid = B.hit_grid(a)
            same = [p for p in pool if p.get("id") != a.get("id") and p.get("category") == a.get("category")
                    and p.get("target", "opponent") == a.get("target", "opponent")]
            peer_list = []
            for p in same:
                key = (json.dumps(p, sort_keys=True), mkey)
                if key not in self.peer_cache:
                    self.peer_cache[key] = B.analyze(p, att, dfn, B.PEER_SIMS)
                peer_list.append((p, self.peer_cache[key]))
        try:
            self.call_from_thread(self.show_stats, gen, a, rep, grid, peer_list)
        except RuntimeError:  # the app closed while simulating
            pass

    def show_stats(self, gen, a, rep, grid, peer_list) -> None:
        if gen != self.gen or (box := self.stats_box()) is None:
            return
        self.last_stats = {"report": rep, "grid": grid, "peers": peer_list}
        box.update(render_stats(a, rep, grid, peer_list))

    # ------------------------------------------------------------------ maps
    def painter(self) -> MapPainter:
        return self.main.query_one("#painter", MapPainter)

    def legend_row_of(self, w) -> LegendRow | None:
        return next((x for x in [w, *w.ancestors] if isinstance(x, LegendRow)), None)

    def select_map(self, doc: MapDoc) -> None:
        """Edit a map in the middle panel: name, tags, size, the painter, the palette and the legend."""
        self.owner = self.new_owner = None
        self.action, self.char, self.map = None, None, doc
        self.mode, self.new_kind = "map", "map"
        self.main.query_one("#forms", ContentSwitcher).current = "form-map"
        self.show_matchup(False)
        self.painter().anchor = self.painter().tool = None
        self.refresh_map_form()
        self.show_json()
        self.sub_title = f"map: {doc.source.rel}"
        self.map_changed(now=True)

    def refresh_map_form(self, legend: bool = True) -> None:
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
        w, h = map_size(self.map.data) or ("", "")
        self.main.query_one("#map-w", Input).value = str(w)
        self.main.query_one("#map-h", Input).value = str(h)

    def legend(self) -> dict:
        lg = self.map.data.get("legend")
        return lg if isinstance(lg, dict) else {}

    def rebuild_palette(self) -> None:
        """`.` floor first, then the legend's glyphs in file order; the painting glyph stays selected when it still
        exists (else floor)."""
        lg = self.legend()
        glyphs = ["."] + [g for g in lg if g != "."]
        pal = self.main.query_one("#palette", OptionList)
        painter = self.painter()
        if painter.glyph not in glyphs:
            painter.glyph = "."
        pal.clear_options()

        def label(g):
            e = lg.get(g) if isinstance(lg.get(g), dict) else FLOOR
            return Text.assemble(("· " if g == "." else g * 2, "bold"), f"  {g}  {e.get('name', '?')}")

        pal.add_options([Option(label(g), id=g) for g in glyphs])
        pal.highlighted = glyphs.index(painter.glyph)

    def rebuild_legend_rows(self) -> None:
        box = self.main.query_one("#legend-rows", VerticalScroll)
        for r in box.query(LegendRow):
            r.gone = True
            r.remove()
        box.mount_all([LegendRow(self.map, g, self.tileset) for g, e in self.legend().items() if isinstance(e, dict)])

    def mark_map_dirty(self, doc: MapDoc | None = None) -> None:
        (doc or self.map).source.dirty = True
        self.show_dirty()

    def after_map_edit(self, rows: bool = True, legend: bool = False) -> None:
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

    def map_stroke(self, cells) -> None:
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
        if self.mode == "map" and self.map.step_back():
            self.after_map_edit(legend=True)
        elif self.mode == "map":
            self.notify("Nothing to undo")

    def action_map_redo(self) -> None:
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

    def legend_changed(self, row: LegendRow, w) -> None:
        doc = self.map
        lg = self.legend() if doc is not None else {}
        if row.gone or row.doc is not doc or row.glyph not in lg:
            return
        e = lg[row.glyph]
        if w is row.g:
            return self.rename_glyph(row, w.value)
        if w is row.name_in:
            if w.value == e.get("name"):
                return
            e["name"] = w.value
            self.rebuild_palette()
        elif w is row.tags_in:
            new = [t.strip() for t in w.value.split(",") if t.strip()]
            if new == (e.get("tags") if isinstance(e.get("tags"), list) else []):
                return
            e["tags"] = new  # an empty list is written as [] (the shipped maps' style)
            row.tile.prompt = row.default_prompt()
            self.painter().show(doc.data)  # the tags may pick another tile
        elif w is row.blocks:
            if w.value == bool(e.get("blocks")):
                return
            doc.snapshot()
            if w.value:
                e["blocks"] = True
            else:
                e.pop("blocks", None)
            row.tile.prompt = row.default_prompt()
            self.painter().show(doc.data)
        elif w is row.hidden:
            if w.value == bool(e.get("hidden")):
                return
            if w.value and (e.get("blocks") or (isinstance(e.get("cost"), int) and e["cost"] > 1)
                            or e.get("opaque")):
                w.value = False
                return self.notify(f"legend {row.glyph!r}: {HIDDEN_RULE}", severity="error")
            doc.snapshot()
            if w.value:
                e["hidden"] = True
            else:
                e.pop("hidden", None)
            self.painter().show(doc.data)
        elif w is row.cost_in:
            text = w.value.strip()
            try:
                new = int(text) if text else None
            except ValueError:
                return  # half typed ("-"): wait for a number
            if new == e.get("cost") and (new is not None or "cost" not in e):
                return
            doc.snapshot()
            if new is None:
                e.pop("cost", None)  # empty: 1, the default
            else:
                e["cost"] = new
            self.painter().show(doc.data)
        elif w is row.tile:
            new = None if w.value is Select.NULL else w.value
            if new == e.get("tile") and (new is not None or "tile" not in e):
                return
            doc.snapshot()
            if new is None:
                e.pop("tile", None)  # the default: the tileset's rules
            else:
                e["tile"] = new
            self.painter().show(doc.data)
        elif w is row.opaque:
            new = None if w.value is Select.NULL else w.value == "opaque"
            if new == e.get("opaque") and (new is not None or "opaque" not in e):
                return
            doc.snapshot()
            if new is None:
                e.pop("opaque", None)  # unset: as blocks
            else:
                e["opaque"] = new
        else:
            return
        self.mark_map_dirty()
        self.show_json()
        self.map_changed()

    def rename_glyph(self, row: LegendRow, new: str) -> None:
        """A legend entry's glyph changed: its cells follow (one undo step). A taken or blank glyph is refused."""
        old, lg = row.glyph, self.legend()
        if new == old or new == "":
            return
        if len(new) != 1 or not new.isprintable() or new.isspace():
            row.g.value = old
            return self.notify(f"{new!r} can't be a glyph: one printable character", severity="error")
        if new in lg:
            row.g.value = old
            name = lg[new].get("name", "?") if isinstance(lg[new], dict) else "?"
            return self.notify(f"`{new}` is already \"{name}\"", severity="error")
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

    def add_legend(self) -> None:
        if self.mode != "map" or not isinstance(self.map.data.get("legend"), dict):
            return
        lg = self.legend()
        g = next((c for c in NEW_GLYPHS if c not in lg), None)
        if g is None:
            return self.notify("No free glyph left", severity="warning")
        self.map.snapshot()
        lg[g] = {"name": "new feature", "tags": []}
        self.after_map_edit(rows=False, legend=True)

    def remove_legend(self, row: LegendRow) -> None:
        """Remove an entry; one whose glyph is on the map asks first and turns those cells into floor."""
        doc, g = self.map, row.glyph
        if row.gone or row.doc is not doc or g not in self.legend():
            return

        def go(yes: bool | None = True) -> None:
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
            return self.push_screen(ConfirmScreen(f"`{g}` ({name}) is on the map: its cells become floor. Remove it? "
                                                  "(Not saved until ctrl+s)", "Remove"), go)
        go()

    def apply_size(self) -> None:
        """Width / height (on Enter or leaving the field): grow with floor on the right and at the bottom, crop
        there (asking first when a cropped cell isn't floor)."""
        if self.mode != "map" or self.size_pending:
            return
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
            return
        if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
            self.notify(f"Width and height go from 1 to {MAX_SIDE}", severity="error")
            return self.show_size()
        doc = self.map

        def go(yes: bool | None = True) -> None:
            self.size_pending = False
            if not yes or self.map is not doc:
                return self.show_size() if self.map is doc else None
            doc.snapshot()
            doc.data["rows"] = resize_rows(doc.data["rows"], w, h)
            self.after_map_edit()

        rows = data["rows"]
        lost = sum(g != "." for y, r in enumerate(rows) for x, g in enumerate(r) if x >= w or y >= h)
        if lost:
            self.size_pending = True
            return self.push_screen(ConfirmScreen(
                f"Cropping to {w}x{h} loses {lost} cell{'s' if lost != 1 else ''} that aren't floor. Crop? (Not "
                "saved until ctrl+s)", "Crop"), go)
        go()

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """balance.lint_map() with the other maps' names and every action the editor holds (unsaved ones too)."""
        others = [d.data.get("name") for d in self.maps if d is not doc]
        return B.lint_map(doc.data, others, [a for o in self.owners for a in o.actions], tileset=self.tileset)

    def map_changed(self, now: bool = False) -> None:
        """Lint the open map into #problems (debounced 0.2 s after an edit) and show its summary."""
        if self._map_timer is not None:
            self._map_timer.stop()
            self._map_timer = None
        if now:
            return self.show_map_problems()
        self._map_timer = self.set_timer(0.2, self.show_map_problems)

    def show_map_problems(self) -> None:
        if self.mode != "map" or self.map is None or not self.screen_stack:
            return
        try:
            box = self.main.query_one("#problems", Static)
        except NoMatches:
            return
        errors, warnings = self.map_problems(self.map)
        t = Text()
        for e in errors:
            t.append(f"error: {e}\n", "bold red")
        for w in warnings:
            t.append(f"warning: {w}\n", "yellow")
        if not errors and not warnings:
            t.append("no problems\n", "green")
        box.update(t)
        self.show_map_summary()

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
        exits = [R.fmt_cell(c) for c, e in sorted(grid["cells"].items(), key=lambda i: (i[0][1], i[0][0]))
                 if "exit" in e["tags"]]
        regions = B.map_regions(grid)
        t.append("Size ", "bold").append(f"{grid['w']}x{grid['h']}\n")
        t.append("Cells ", "bold").append(f"{stand} to stand on, {len(grid['cells']) - stand} blocking")
        if hidden := len(grid.get("hidden_cells", ())):
            t.append(f", {hidden} hidden (traps the fight sees as floor)")
        t.append("\n")
        t.append("Exits ", "bold").append((f"{len(exits)}: " + ", ".join(exits[:8]) +
                                           (" ..." if len(exits) > 8 else "")) if exits else "none")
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
        t.append("\nSaving a map changes no saved fight (fight.state, fight.settings): a fight resumed on it "
                 "loads the new version.\n", "dim")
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
            t.append(f"   {p.tool} from {R.fmt_cell(p.anchor)}: {TOOL_KEYS[p.tool]} again to apply, Esc to drop",
                     "cyan")
        else:
            t.append("   space paint, r fill, o outline, - line, e pick, ctrl+z undo", "dim")
        line.update(t)

    def map_name_taken(self, name: str, doc: MapDoc | None = None) -> bool:
        return any(d is not doc and d.name.lower() == name.lower() for d in self.maps)

    def map_file_taken(self, path: Path) -> bool:
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.maps)

    def check_new_map(self, name: str, w: int, h: int, walls: bool) -> str | None:
        if not name:
            return "A map needs a name."
        if self.map_name_taken(name):
            return f"Another map is named {name!r}."
        if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
            return f"Width and height go from 1 to {MAX_SIDE}."
        if walls and (w < 3 or h < 3):
            return "Walls around need at least 3x3."
        if self.maps_root is None:
            return "No maps folder (--maps)."
        path = self.maps_root / f"{slug(name)}.json"
        if self.map_file_taken(path):
            return f"{path.name} already exists."
        return None

    def new_map(self) -> None:
        def done(r: dict | None) -> None:
            if r:
                data = new_map_data(r["name"], r["w"], r["h"], r["walls"])
                self.add_map(data, self.maps_root / f"{slug(r['name'])}.json")

        self.push_screen(NewMapScreen(self.check_new_map), done)

    def copy_map(self) -> None:
        """The open map as "<name> copy", in a free file of the top-level maps folder; written on save."""
        src = self.map
        if self.maps_root is None:
            return self.notify("No maps folder (--maps)", severity="error")
        base = f"{src.name} copy"
        name, n = base, 2
        while self.map_name_taken(name):
            name, n = f"{base} {n}", n + 1
        stem = f"{slug(src.name)}_copy"
        path, n = self.maps_root / f"{stem}.json", 2
        while self.map_file_taken(path):
            path, n = self.maps_root / f"{stem}_{n}.json", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_map(data, path, like=src.source)

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved (its file is written on ctrl+s), and open it."""
        src = Source("map", path, data, dirty=True, trailing=True, rel=path.relative_to(self.maps_root).as_posix(),
                     layout="compact")
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = MapDoc(src, new=True)
        self.maps.append(doc)
        doc.node = self.maps_node.add_leaf(doc.label, data={"map": doc})
        self.maps_node.expand()
        self.show_dirty()
        self.select_map(doc)
        tree = self.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(doc.node))

    def apply_map_json(self) -> None:
        try:
            new = json.loads(self.main.query_one("#json", TextArea).text)
        except json.JSONDecodeError as e:
            return self.notify(f"invalid JSON: {e}", severity="error")
        if not isinstance(new, dict):
            return self.notify("a map is a JSON object", severity="error")
        doc = self.map
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        self.mark_map_dirty()
        doc.node.set_label(("* " if doc.source.dirty else "") + doc.label)
        self.select_map(doc)
        self.notify("JSON applied")

    # ------------------------------------------------------------------ actions
    def on_button_pressed(self, ev: Button.Pressed) -> None:
        bid = ev.button.id
        if bid == "new":
            self.action_new()
        elif bid == "copy":
            self.action_copy()
        elif bid == "delete":
            self.action_delete()
        elif bid == "apply":
            self.apply_json()
        elif bid == "legend-add":
            self.add_legend()
        elif ev.button.has_class("ldel") and (lr := self.legend_row_of(ev.button)) is not None:
            self.remove_legend(lr)

    def unique_id(self, o: Owner, base: str) -> str:
        taken = {a.get("id") for a in (self.common_actions() if o.scope == "common" else o.actions)}
        if base not in taken:
            return base
        n = 2
        while f"{base}_{n}" in taken:
            n += 1
        return f"{base}_{n}"

    def insert(self, o: Owner, a: dict) -> None:
        o.actions.append(a)
        self.fill_owner(o, a)
        self.mark_dirty(o)
        self.select(o, a)

    def action_new(self) -> None:
        if self.new_kind == "map" or self.mode == "map":
            return self.new_map()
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

    def action_copy(self) -> None:
        if self.mode == "map":
            return self.copy_map()
        if self.action is None:
            return
        a = copy.deepcopy(self.action)
        a["id"] = self.unique_id(self.owner, f"{a.get('id', 'action')}_copy")
        self.insert(self.owner, a)

    def action_delete(self) -> None:
        if self.mode == "map":
            return self.notify("Map files aren't deleted from the editor", severity="warning")
        if self.action is None:
            return
        o, a = self.owner, self.action

        def done(yes: bool | None) -> None:
            if not yes:
                return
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

        self.push_screen(ConfirmScreen(f"Delete {a.get('id')!r} from {o.label}? (Not saved until ctrl+s)", "Delete"),
                         done)

    def apply_json(self) -> None:
        if self.mode == "map":
            return self.apply_map_json()
        if self.mode != "action":
            return self.apply_char_json()
        if self.action is None:
            return
        try:
            new = json.loads(self.main.query_one("#json", TextArea).text)
        except json.JSONDecodeError as e:
            return self.notify(f"invalid JSON: {e}", severity="error")
        if not isinstance(new, dict):
            return self.notify("an action is a JSON object", severity="error")
        a = self.action
        a.clear()
        a.update(new)
        self.mark_dirty()
        self.fill_owner(self.owner, a)
        self.select(self.owner, a)
        self.notify("JSON applied")

    def apply_char_json(self) -> None:
        try:
            new = json.loads(self.main.query_one("#json", TextArea).text)
        except json.JSONDecodeError as e:
            return self.notify(f"invalid JSON: {e}", severity="error")
        if not isinstance(new, dict):
            return self.notify("a character is a JSON object", severity="error")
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
        for d in self.maps:
            if d.source.dirty:
                out += [f"{d.label}: {e}" for e in self.map_problems(d)[0]]
        return out

    def action_save(self) -> None:
        if errs := self.blocking_errors():
            more = f" (+{len(errs) - 3} more)" if len(errs) > 3 else ""
            return self.notify("Not saved, fix first:\n" + "\n".join(errs[:3]) + more, severity="error", timeout=8)
        saved = []
        for src in {id(o.source): o.source for o in self.owners if o.source.dirty}.values():
            self.save_source(src)
            src.dirty = False
            saved.append(src.rel)
        for d in self.maps:
            if d.source.dirty:
                self.save_source(d.source)
                d.source.dirty, d.new = False, False
                saved.append(d.source.rel)
        if not saved:
            return self.notify("Nothing to save")
        R._COMMON = R._COMMON_CREATURES = None  # the engine rereads the folders
        self.peer_cache.clear()
        self.show_dirty()
        self.notify("Saved " + ", ".join(saved))

    def save_source(self, src: Source) -> None:
        data = src.data
        if src.kind == "sheet":
            data = self.sheet_to_save(src)
        text = src.text(data)
        write_atomic(src.path, text)
        if src.kind == "common" and self.mirror:
            write_atomic(Path(self.mirror) / src.rel, text)
        if src.kind == "map":  # the next load_map() reads the new file; nothing that refers to the map is touched
            R.forget_map(src.path)
            key = str(src.path.resolve())
            for k in [k for k in MV._LAYOUTS if str(Path(k).resolve()) == key]:
                del MV._LAYOUTS[k]
            B._FEATURE_TAGS = None

    def sheet_to_save(self, src: Source) -> dict:
        """Everything the editor holds, as it holds it: a sheet is only a definition (a fight's state lives in its
        own fight.state). A `current_status` left over from before fight states is written back as loaded."""
        o = next(x for x in self.owners if x.source is src)
        data = {k: v for k, v in src.data.items() if k != "_path"}
        o.orig_name = data.get("name", o.orig_name)
        return data

    def action_quit_safely(self) -> None:
        dirty = sorted({o.source.rel for o in self.owners if o.source.dirty}
                       | {d.source.rel for d in self.maps if d.source.dirty})
        if not dirty:
            return self.exit()
        self.push_screen(ConfirmScreen(f"Unsaved changes in {', '.join(dirty)}. Quit anyway?", "Discard and quit"),
                         lambda yes: self.exit() if yes else None)


# --------------------------------------------------------------------------- stats rendering


def pct(x) -> str:
    return "-" if x is None else f"{x:.0%}"


def render_stats(a: dict, rep: dict, grid, peer_list) -> Text:
    t = Text()
    if rep.get("blocked"):
        t.append(f"Can't simulate: {rep['blocked']}\n", "bold yellow")
        if rep.get("builder_score") is not None:
            t.append(f"builder score {rep['builder_score']:.1f}\n")
        return t
    if rep["notes"]:
        t.append("Scenario: " + "; ".join(rep["notes"]) + "\n", "dim")
    if rep.get("speed") is not None and a.get("target", "opponent") != "self":
        t.append("Reach ", "bold").append(
            "any distance" if rep["reach"] is None else f"from {rep['reach']} cells away")
        t.append(f" (speed {rep['speed']})\n", "dim")
    if rep["rolled"]:
        t.append("Hit ", "bold").append(pct(rep["hit"]))
        t.append("   Crit ", "bold").append(pct(rep["crit"]) + "\n")
    else:
        t.append("Automatic", "bold").append(f" (works {pct(rep['hit'])})\n")
    if rep["avg_damage"] or a.get("damage") or a.get("held_damage"):
        t.append("Damage ", "bold").append(
            f"{rep['avg_damage']:.1f} per use, {rep['avg_damage_on_hit']:.1f} on a hit, max {rep['max_damage']}\n")
        ps = rep["per_stamina"]
        t.append("Per stamina ", "bold").append("free (cost 0)" if ps is None else f"{ps:.2f}")
        if rep.get("builder_score") is not None:
            t.append(f"   builder score {rep['builder_score']:.1f}", "dim")
        t.append("\n")
        if rep.get("uses_to_down"):
            t.append(f"~{rep['uses_to_down']:.1f} uses to down a fresh defender; one use downs them {pct(rep['down'])}\n")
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
            f"lands {pct(cp['chance'])}, shaken off {pct(cp['resist'])} per check, ~{cp['expected_turns']:.1f} turns obeyed\n")
    if grid:
        t.append("\nHit chance, every stat at (attacker rows / defender columns)\n", "bold")
        t.append("        def 3  def 5  def 7\n", "dim")
        for lv, row in zip((3, 5, 7), grid):
            t.append(f"  att {lv}" + "".join(f"{pct(x):>7}" for x in row) + "\n")
    peers = [(p, r) for p, r in peer_list if not r.get("blocked")]
    if peers:
        t.append(f"\nCommon {a.get('category')} actions, same matchup\n", "bold")
        t.append(f"  {'action':<18}{'cost':>4}{'hit':>6}{'dmg':>6}{'/st':>6}  effect\n", "dim")
        rows = [(p.get("id", "?"), p.get("cost", 0), r) for p, r in peers] + [("> this one", a.get("cost", 0), rep)]
        rows.sort(key=lambda x: -(x[2].get("per_stamina") or 0))
        for name, cost, r in rows:
            ps = r.get("per_stamina")
            line = f"  {name[:17]:<18}{cost:>4}{pct(r.get('hit')):>6}{r.get('avg_damage', 0):>6.1f}" \
                   f"{'-' if ps is None else f'{ps:.2f}':>6}  {B.main_effect(r)[:18]}\n"
            t.append(line, "bold cyan" if name == "> this one" else "")
    if v := B.verdicts(a, rep, peer_list):
        t.append("\nLook closer\n", "bold yellow")
        for x in v:
            t.append(f"  ! {x}\n", "yellow")
    t.append("\nSingle-use figures: what an action sets up (pins, compulsions, conditions) is worth more than they "
             "show.\n", "dim")
    return t


def render_rating(r: dict, c: dict, scope: str) -> Text:
    t = Text()
    if r.get("error") == RT.FIXED_UNRATED:
        return t.append(f"Strength: {r['error']}\n", "yellow")
    if "error" in r:
        return t.append(f"Strength: the duels failed: {r['error']}\n", "bold red")
    edge = {"above": "  (beats every rung)", "below": "  (loses to every rung)"}.get(r["beyond"], "")
    t.append("Strength  ", "bold").append(f"level {r['level']}", "bold cyan")
    t.append(f"  ({r['low']}-{r['high']}){edge}\n", "dim")
    t.append(f"fights like every stat at {r['level']}: a stat sum of {r['stat_sum']} ({r['tier'] if ' ' in r['tier'] else 'the ' + r['tier'] + ' budget'})\n")
    if scope == "sheet" and c.get("tier") in B.TIERS:
        own = B.TIERS[c["tier"]]
        diff = r["stat_sum"] - own
        style = "green" if abs(diff) <= 2 else "yellow"
        t.append(f"its tier says {c['tier']} ({own}): ", "dim").append(
            "about right" if abs(diff) <= 2 else f"plays {'stronger' if diff > 0 else 'weaker'} than that by {abs(diff)}",
            style).append("\n")
    t.append("\nWins against every stat at N\n", "bold")
    for lv, sc in sorted(r["rungs"].items()):
        t.append(f"  {lv:>2}  ").append("#" * round(sc * 20), "cyan").append(" " * (20 - round(sc * 20)))
        t.append(f" {sc:4.0%}\n")
    bd = r["breakdown"]
    t.append(f"\nAgainst every stat {RT.REFERENCE}\n", "bold")
    t.append(f"  won {bd['won']:.0%}, lost {bd['lost']:.0%}, drawn {bd['drawn']:.0%}; ~{bd['turns']:.0f} turns a fight\n")
    t.append(f"  deals {bd['dealt_per_turn']:.1f} damage a turn, takes {bd['taken_per_turn']:.1f}\n")
    for key, title in (("wins_by", "wins by"), ("losses_by", "loses by")):
        if bd[key]:
            t.append(f"  {title}: " + ", ".join(f"{k} {v:.0%}" for k, v in bd[key].items()) + "\n")
    if bd["used"]:
        t.append("\nWhat it uses most\n", "bold")
        for aid, share in bd["used"][:8]:
            t.append(f"  {aid[:24]:<25}{share:4.0%}\n")
    picky = [a.get("id") for a in c.get("actions", [])
             if any((a.get("requires") or {}).get(k) for k in ("target_tags", "target_tags_any"))]
    if picky:
        t.append(f"\nNot used here: {', '.join(map(str, picky))} (they need a defender tag the reference opponents "
                 "don't have).\n", "yellow")
    t.append(f"\n{r['duels']} duels a rung, fixed seeds, both sides played by the same simple AI: a relative measure, "
             "not how a person would play them. Unsaved common edits count; scene tags don't.\n", "dim")
    return t


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--common", default=str(R.COMMON_PATH), help="common actions folder (or one file)")
    p.add_argument("--creatures", default=str(R.COMMON_CREATURES_PATH), help="common creatures folder (or one file)")
    p.add_argument("--fighters", default=str(FIGHTERS_PATH), help="folder of fighter sheets")
    p.add_argument("--mirror", default=str(MIRROR_PATH), help="where common action files are also copied on save")
    p.add_argument("--no-mirror", action="store_true", help="don't copy common action files anywhere")
    p.add_argument("--maps", default=str(R.MAPS_PATH), help="folder of map files (subfolders included)")
    p.add_argument("--tiles", metavar="NAME|PATH",
                   help=f"how the painter draws maps: a tileset of tiles/ ({', '.join(MV.TILESETS)}) or a file "
                        "(default: dark or light, following the theme)")
    args = p.parse_args(argv)
    if args.tiles:
        try:
            MV.load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    R.COMMON_PATH = Path(args.common)
    R.COMMON_CREATURES_PATH = Path(args.creatures)
    EditorApp(Path(args.common), Path(args.creatures), Path(args.fighters),
              None if args.no_mirror else Path(args.mirror), Path(args.maps), args.tiles).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
