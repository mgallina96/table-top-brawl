"""The editor's record forms (editor.py): every field of an action, a sheet, a creature and an object, and FieldRow.

A Field is one form field: its dotted path in the record, its kind, label, help and choices. SECTIONS (actions),
SHEET_SECTIONS, CREATURE_SECTIONS and OBJECT_SECTIONS group them as the forms show them; FieldRow is one field's
widgets, read and written in the record's terms (None: the field is absent).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import Checkbox, Input, Label, Select

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.ui.editor_dialogs import CondList, Tick

if TYPE_CHECKING:
    from textual.app import ComposeResult


OBJECT_TAGS = B.OBJECT_TAGS  # light, heavy, swingable, throwable, breakable, sharp, ranged

RANGE_KEYS = (*R.RANGES, "far")  # an object's range_mod: a to-hit change per distance

STAT_SPECS = list(R.STATS) + [f"{a}|{b}" for i, a in enumerate(R.STATS) for b in R.STATS[i + 1 :]]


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
                "How this character does it, for the narrator (required for peculiar actions). Shown in the fight TUI. "
                "Over 100 characters without a narration: a warning (the narrator line shows it in parentheses).",
            ),
            Field(
                "narration",
                "text",
                "narration",
                "Optional: what the turn summary says about the move instead of "
                "description. No numbers, no game words like 'turn'. Keep it to 100 characters.",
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
            Field(
                "name", "text", "name", "The name each spawned instance gets, numbered from 1 (Wolf 1, Wolf 2, ...)."
            ),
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


CUSTOM = "__own_object__"


def holding_options(objects: list[dict] | None = None) -> list:
    """The holding field's options: the common objects (or `objects`) by name."""
    return [(o["name"], o["name"]) for o in (R.common_objects() if objects is None else objects)]


def common_object(name: str, objects: list[dict] | None = None) -> dict | None:
    """A copy of the common object (or of `objects`) named `name`, or None."""
    o = next((o for o in (R.common_objects() if objects is None else objects) if o.get("name") == name), None)
    return copy.deepcopy(o) if o else None
