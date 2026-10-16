#!/usr/bin/env python3
"""Brawl editor (Textual): the actions of the common pool, the creature templates and the fighter sheets, and
the creatures and fighters themselves.

    uv run python editor.py [--common DIR] [--creatures DIR] [--fighters DIR] [--mirror DIR | --no-mirror]

Left: every action, by file (common_actions/, common_creatures/, fighters/), grouped by category. Middle: a form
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
    Select,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)

import balance as B
import rating as RT
import resolve as R

HERE = Path(__file__).resolve().parent
MIRROR_PATH = HERE / ".claude" / "skills" / "brawl-character" / "references" / "common_actions"
FIGHTERS_PATH = HERE / "fighters"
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
STAT_FIELDS = [Field(f"stats.{k}", "int", k, STAT_HELP[k]) for k in R.STATS]
SHEET_SECTIONS = [
    ("Identity", [
        Field("name", "text", "name", "The fighter's name. Names are identities in a fight (distance, pins, holds, "
              "compulsions), so two fighters in the same fight can't share one."),
        Field("tier", "enum", "tier", "The builder's stat budget: frail 24, average 30, fit 33, trained 36, elite "
              "40 (the stats should sum to it). Compare with the strength rating on the right.", tuple(B.TIERS)),
        Field("style", "enum", "style", "How they fight (brawler, grappler, dodger, trickster, tank): a note for "
              "the builder and the narrator; the engine doesn't read it.", B.STYLES),
        Field("creature_type", "enum", "creature_type", "humanoid (default) or beast. Beasts lose the common hand, "
              "object and speech moves.", R.CREATURE_TYPES),
        Field("willing_to_yield", "flag", "willing to yield", "Unticked: never wants out, whatever the nerve check "
              "says (the low-HP check can't make them yield).", default=True),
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
        Field("creature_type", "enum", "creature_type", "humanoid (default) or beast. Beasts lose the common hand, "
              "object and speech moves.", R.CREATURE_TYPES),
        Field("description", "text", "description", "What it is, for the narrator."),
        Field("willing_to_yield", "flag", "willing to yield", "Unticked: never wants out (a pack animal that "
              "fights to the end).", default=True),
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

    kind: str  # common | creatures | sheet
    path: Path
    data: dict
    indent: int = 2
    newline: str = "\n"
    trailing: bool = False
    dirty: bool = False
    rel: str = ""  # path relative to its folder (common files: also the mirror's)

    @classmethod
    def read(cls, kind: str, path: Path, rel: str = "") -> Source:
        raw = path.read_bytes().decode("utf-8")
        m = re.match(r"\{\r?\n( +)", raw)
        return cls(kind, path, json.loads(raw), len(m.group(1)) if m else 2, "\r\n" if "\r\n" in raw else "\n",
                   raw.endswith("\n"), rel=rel or path.name)

    def text(self, data: dict | None = None) -> str:
        t = json.dumps(self.data if data is None else data, indent=self.indent, ensure_ascii=False)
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
    orig_start: dict | None = None  # sheets: starting_status as loaded (current_status equal to it = fresh)
    orig_name: str = ""
    reset_current: bool = False  # sheets: on save, current_status <- starting_status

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
                owners.append(Owner(src, src.data["actions"], "sheet", src.data.get("name", f.stem),
                                    orig_start=copy.deepcopy(src.data.get("starting_status"))))
    for o in owners:
        o.orig_name = o.label
    return owners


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
    #reset-current { margin: 0 1 1 1; }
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
    #json-status { height: 12; }
    #status-label { margin-top: 1; color: $text-muted; }
    #jsonbar { height: 1; }
    """
    BINDINGS = [
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("ctrl+n", "new", "New action", priority=True),
        Binding("ctrl+q", "quit_safely", "Quit", priority=True),
    ]

    def __init__(self, common: Path = R.COMMON_PATH, creatures: Path = R.COMMON_CREATURES_PATH,
                 fighters: Path | None = FIGHTERS_PATH, mirror: Path | None = MIRROR_PATH):
        super().__init__()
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
                                if kind == "sheet":
                                    yield Button("Reset current status to starting on save", id="reset-current",
                                                 compact=True, tooltip="the sheet is mid-fight: start it fresh")
                                for title, fs in FORMS[kind]:
                                    with Collapsible(title=title, collapsed=title == "Reasons"):
                                        for f in fs:
                                            row = FieldRow(f, kind)
                                            self.char_rows[kind][f.path] = row
                                            yield row
                    with TabPane("JSON", id="jsontab"):
                        yield TextArea(id="json", tab_behavior="indent")
                        with Horizontal(id="jsonbar"):
                            yield Button("Apply JSON", id="apply", compact=True, variant="primary")
                        yield Label("current_status (the fight state, read-only: reset it from the form)",
                                    id="status-label")
                        yield TextArea(id="json-status", read_only=True)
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

    def on_mount(self) -> None:
        tree = self.main.query_one(Tree)
        tree.show_root = False
        groups = {
            "common": tree.root.add("Common actions", expand=True),
            "creature": tree.root.add("Creatures", expand=False),
            "sheet": tree.root.add("Fighters", expand=False),
        }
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
        self.mode, self.char = "action", None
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
        self.mode, self.char = o.scope, o.record()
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
        """What the JSON tab shows: the action, or the character without its actions (edited in the tree) and,
        for a sheet, without the fight state."""
        if self.mode == "action":
            return self.action
        return {k: v for k, v in self.char.items() if k not in ("actions", "current_status", "_path")}

    def show_json(self) -> None:
        self.main.query_one("#json", TextArea).load_text(json.dumps(self.json_view(), indent=2, ensure_ascii=False))
        sheet = self.mode == "sheet"
        for wid in ("#status-label", "#json-status"):
            self.main.query_one(wid).display = sheet
        if sheet:
            status = self.char.get("current_status")
            self.main.query_one("#json-status", TextArea).load_text(json.dumps(status, indent=2, ensure_ascii=False))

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
        if row := self.row_of(ev.input):
            self.field_changed(row)

    def on_select_changed(self, ev: Select.Changed) -> None:
        if ev.select.id in ("attacker", "defender"):
            self.changed(recompute=True)
        elif row := self.row_of(ev.select):
            self.field_changed(row)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        if row := self.row_of(ev.checkbox):
            self.field_changed(row)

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
        n = len({x.source.path for x in self.owners if x.source.dirty})
        self.title = f"Brawl editor ({n} unsaved file{'s' if n != 1 else ''})" if n else "Brawl editor"

    def on_descendant_focus(self, ev) -> None:
        if row := self.row_of(ev.control):
            f = row.f
            self.main.query_one("#help", Static).update(Text.assemble((f"{f.path}", "bold"), "  ", f.help))

    # ------------------------------------------------------------------ problems and stats
    def common_actions(self) -> list:
        return [a for o in self.owners if o.scope == "common" for a in o.actions]

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        common = self.common_actions()
        siblings = common if o.scope == "common" else o.actions
        kind = R.creature_type(o.creature if o.creature is not None else o.source.data)
        return B.lint(a, [s for s in siblings if s is not a], common, o.scope, kind, self.known_tags())

    def known_tags(self) -> set:
        """Every tag a fighter or creature carries (in memory, unsaved edits included)."""
        out = set()
        for o in self.owners:
            rec = o.record()
            if rec is not None and isinstance(rec.get("tags"), list):
                out |= {t for t in rec["tags"] if isinstance(t, str)}
        return out

    def changed(self, recompute: bool) -> None:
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
            if c.get("name") != o.orig_name and not self.fresh(o):
                warnings.append("renamed while a fight is in progress: reset the current status, or the fight "
                                "loses track of them")
        else:
            ids = {x.creature.get("id") for x in self.owners if x.scope == "creature" and x is not o}
            errors, warnings = B.lint_creature(c, ids)
        bad = [a.get("id") for a in o.actions if self.problems(o, a)[0]]
        if bad:
            errors.append(f"actions with errors: {', '.join(map(str, bad))}")
        return errors, warnings

    def fresh(self, o: Owner) -> bool:
        """The sheet isn't in the middle of a fight (its current status is still the starting one)."""
        return o.source.data.get("current_status") == o.orig_start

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
        """The line above the character form: what the stats give, and (sheets) where the fight state stands."""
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
        reset = self.main.query_one("#reset-current", Button)
        if o.scope == "sheet":
            cur = c.get("current_status") or {}
            if self.fresh(o):
                t.append("\nNot in a fight: the current status follows the starting one when saved.", "dim")
            elif o.reset_current:
                t.append("\nThe current status will be reset to the starting one when saved.", "cyan")
            else:
                conds = ", ".join(sorted(cur.get("conditions", {}))) or "no conditions"
                t.append(f"\nMid-fight: HP {cur.get('hp')}/{cur.get('max_hp')}, {conds}. Kept as is when saved; "
                         "changes to HP or stamina apply after a reset.", "yellow")
            reset.display = not self.fresh(o) and not o.reset_current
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
                r = RT.rate(char, pool, stop=lambda: gen != self.gen, progress=progress)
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

    def reset_current(self) -> None:
        if self.mode == "sheet":
            self.owner.reset_current = True
            self.mark_dirty()
            self.changed(recompute=False)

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
        elif bid == "reset-current":
            self.reset_current()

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
        if self.action is None:
            return
        a = copy.deepcopy(self.action)
        a["id"] = self.unique_id(self.owner, f"{a.get('id', 'action')}_copy")
        self.insert(self.owner, a)

    def action_delete(self) -> None:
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

    def sheet_to_save(self, src: Source) -> dict:
        """Everything the editor holds, but the fight state comes from disk (a fight may have run since it was
        loaded): kept as is mid-fight, set to the new starting status when the sheet was fresh or a reset was
        asked for."""
        o = next(x for x in self.owners if x.source is src)
        disk = json.loads(src.path.read_text(encoding="utf-8"))
        cur = disk.get("current_status")
        data = {k: v for k, v in src.data.items() if k != "_path"}
        start = data.get("starting_status")
        if o.reset_current or cur is None or cur == o.orig_start:
            cur = copy.deepcopy(start)
        data["current_status"] = cur
        src.data["current_status"] = copy.deepcopy(cur)
        o.orig_start, o.reset_current, o.orig_name = copy.deepcopy(start), False, data.get("name", o.orig_name)
        return data

    def action_quit_safely(self) -> None:
        dirty = sorted({o.source.rel for o in self.owners if o.source.dirty})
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
    args = p.parse_args(argv)
    R.COMMON_PATH = Path(args.common)
    R.COMMON_CREATURES_PATH = Path(args.creatures)
    EditorApp(Path(args.common), Path(args.creatures), Path(args.fighters),
              None if args.no_mirror else Path(args.mirror)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
