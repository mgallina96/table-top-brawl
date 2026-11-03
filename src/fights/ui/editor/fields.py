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
from fights.engine import schema as S
from fights.ui.editor.dialogs import CondList, Tick

if TYPE_CHECKING:
    from textual.app import ComposeResult


OBJECT_TAGS = B.OBJECT_TAGS  # light, heavy, swingable, throwable, breakable, sharp, ranged, consumable, ...
GEAR_CONDS = tuple(c for c in R.CONDITIONS if c not in R.GEAR_UNSTOPPABLE)  # what gear may stop
GEAR_MOD_KEYS = (*R.CATEGORIES, *R.GEAR_MOD_KEYS)  # what a piece's roll mod keys on

RANGE_KEYS = (*R.RANGES, "far")  # an object's range_mod: a to-hit change per distance

STAT_SPECS = list(R.STATS) + [f"{a}|{b}" for i, a in enumerate(R.STATS) for b in R.STATS[i + 1 :]]


@dataclass
class Field:
    """One field of a form: its dotted path, kind, label, help and choices."""

    path: str  # dotted path in the record ("requires.min_stat", "stats.STR")
    # text id enum bool flag int dice stat multi conds gives hurt minstat csv anygroups toggle holding size span
    # keyed (a small box per choice: a number each) pack
    kind: str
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
    "for bleeding, burning and poison it sets that instance). List one twice for two instances."
)


def _roll_rows() -> list[tuple]:
    """The `roll` object's rows: name, kind, help (the schema's description of the field) and choices."""
    kinds = {"attack": ("stat", STAT_SPECS), "defense": ("stat", STAT_SPECS), "to_hit": ("int", ()),
             "charge": ("bool", ()), "against": ("enum", ("target", "clinchers"))}  # fmt: skip
    return [(name, *kinds[name][:1], S.RollParams.model_fields[name].description, kinds[name][1]) for name in kinds]


ROLL_ROWS = _roll_rows()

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
                "never rolls (except vs_clinchers) and needs no defender. area: one attack against everyone in an "
                "area (the Area section), allies included, each defending on their own; no range.",
                ("opponent", "self", "area"),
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
        "Area",
        [
            Field(
                "area.shape",
                "enum",
                "shape",
                S.Area.model_fields["shape"].description,
                S.AREA_SHAPES,  # may be blank: an action that isn't an area has none (choosing area gives one)
            ),
            Field("area.size", "int", "size", S.Area.model_fields["size"].description),
            Field("area.aim_range", "int", "aim_range", S.Area.model_fields["aim_range"].description),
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
            Field(
                "charges",
                "int",
                "charges",
                "How many times it can be played between two recharges (hit or miss), like a spell slot: they come "
                "back at a fight's start, between campaign steps and tournament rounds, and after a full sleep in a "
                "world. Empty: no limit. Give a heal charges, or the lint warns.",
            ),
            Field(
                "roll",
                "toggle",
                "rolled",
                "Ticked: the action rolls attack against defense. Unticked: it just works (no roll, no crit; a "
                "self action never rolls except against clinchers).",
            ),
            *[Field(f"roll.{name}", kind, name, help_, ch) for name, kind, help_, ch in ROLL_ROWS],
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
                "requires.self_size",
                "span",
                "self_size",
                "The attacker's size must be within these (min and max both inclusive, either may be left empty): "
                "a stomp only the large can make, min large.",
                R.SIZES,
            ),
            Field(
                "requires.target_size",
                "span",
                "target_size",
                "The defender's size must be within these (min and max both inclusive, either may be left empty).",
                R.SIZES,
            ),
            Field(
                "requires.target_vs_self",
                "enum",
                "target_vs_self",
                "The defender's size against the attacker's: smaller, not_larger, same, not_smaller or larger (empty = "
                "any). Throws, drags, pushes, pins and holds already refuse anyone bigger than the attacker.",
                R.TARGET_VS_SELF,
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
                "A scene tag that must be present (standard: wall, blinding, dark: a world's fight that starts at "
                "night; anything else must be passed with --env).",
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
            Field(
                "requires.pack_tag",
                "enum",
                "pack_tag",
                "Something in the attacker's pack must have this tag (use_packed: consumable); the command names "
                "which item.",
                OBJECT_TAGS,
            ),
            Field("requires.pack_not_empty", "bool", "pack_not_empty", "The attacker must carry something (draw)."),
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
        "Stance",
        [
            Field("allow_prone", "bool", "allow_prone", "Usable while on the ground (prone, down)."),
            Field("allow_pinned", "bool", "allow_pinned", "Usable while pinned."),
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

ATTITUDE_HELP = (
    "How the AI plays them: aggressive = goes after the enemy (the default), defensive = holds its ground and hits "
    "back only at someone in reach or who attacked them, passive = never attacks (covers up, steps away, gives up "
    "when cornered and hit), avoiding = never attacks and heads for the exit, follow = never attacks and stays next "
    "to the nearest aggressive or defensive ally (avoiding without one). The fight screen can change it for one fight."
)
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
                "size",
                "size",
                "size",
                "small, medium (the default: no key), large (2x2 cells on the map) or huge (3x3). Nobody can throw, "
                "drag, push, pin or hold someone bigger than themselves; size changes no roll.",
                R.SIZES,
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
            Field("attitude", "enum", "attitude", ATTITUDE_HELP, R.ATTITUDES),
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
                "(from <setting>/common/objects/), or nothing. A personal object written by the builder is kept as is.",
            ),
            Field(
                "starting_status.pack",
                "pack",
                "pack",
                "What they carry but don't hold when the fight starts: common objects by name, comma separated "
                "(bandage, pocket knife); a personal object already there is kept by its name. The pack holds 2 x STR "
                "+ 2 of weight (a light object 1, a heavy one 8, else 1 + its STR requirement, at least 2); nothing "
                "bulky. Empty: nothing.",
            ),
            Field(
                "starting_status.worn",
                "pack",
                "worn",
                "The equipment they wear when the fight starts: common objects tagged equipment by name, comma "
                "separated (motorcycle helmet, leather jacket); a personal piece already there is kept by its name. "
                "One piece per slot (head, body, hands, feet), two accessories; worn pieces weigh in the pack's load. "
                "Empty: nothing.",
            ),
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
            Field(
                "size",
                "size",
                "size",
                "small, medium (the default: no key), large (2x2 cells on the map) or huge (3x3). Nobody can throw, "
                "drag, push, pin or hold someone bigger than themselves; size changes no roll.",
                R.SIZES,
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
                "pack",
                "pack",
                "pack",
                "What every spawned instance carries: common objects by name, comma separated (money, bandage); a "
                "personal object already there (money with its own count) is kept by its name. Empty: nothing.",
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
            Field("attitude", "enum", "attitude", ATTITUDE_HELP, R.ATTITUDES),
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
                "bleed), ranged (shot, not swung), consumable (used up: needs a Use), bulky (held but never put "
                "in a pack: a chair, a pool cue), equipment (worn: needs a Wear), stackable (a count of them: "
                "money, bolts), container (holds Contents, lies on the ground: a till, a locker), money (what the "
                "purse counts). Actions ask for them (requires.holding_tag).",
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
                "inflicts",
                "conds",
                "inflicts",
                "The conditions a hit with it gives, after the action's own (a torch burns, a bucket soaks). "
                + CONDS_HELP,
                tuple(R.CONDITIONS),
            ),
            Field(
                "range_mod",
                "rangemod",
                "range_mod",
                "A ranged object's to-hit change by distance, -10..3: apart, "
                "striking, clinch, and far for 6 cells or more; empty = none.",
            ),
            Field(
                "uses",
                "int",
                "uses",
                "A consumable: how many times it can be used (empty = once); the last use leaves the hand empty.",
            ),
            Field(
                "weight",
                "int",
                "weight",
                "How much it weighs in a pack (at least 1); a pack holds 2 x STR + 2. Empty: derived, shown "
                "in the box (light 1, heavy 8, else 1 + its STR requirement, at least 2).",
            ),
            Field(
                "count",
                "int",
                "count",
                "A stack (tag stackable): how many there are (empty = 1). Equal stacks merge in a pack, on a cell "
                "and in a container.",
            ),
            Field(
                "bundle",
                "int",
                "bundle",
                "A stack: how many weigh as one (empty = 1); a stack weighs its weight times count / bundle, rounded "
                "up (money: a hundred weigh 1).",
            ),
            Field(
                "value",
                "int",
                "value",
                "What it is worth in the setting's currency, per unit of a stack (0 or more). A trade with someone "
                "outside the party pays it; empty: worthless (it can be given, and on someone else's side it is not "
                "for sale). Money has none.",
            ),
        ],
    ),
    (
        "Container",
        [
            Field(
                "contents",
                "pack",
                "contents",
                "A container (tag container): what it holds, common objects by name, comma separated (money, "
                "bandage); a personal object already in it is kept by its name. Empty: nothing in it.",
            ),
            Field(
                "lock.stat",
                "stat",
                "lock stat",
                "A container's lock: the stat a fighter rolls with to open it (d10 + stat); 'A|B' for the better "
                "of two. Empty: no lock.",
                tuple(STAT_SPECS),
            ),
            Field(
                "lock.dc",
                "int",
                "lock dc",
                "The lock's dc: meeting it opens the lock for good; each fighter gets one try (a till 7, a locker 9).",
            ),
        ],
    ),
    (
        "Use",
        [
            Field(
                "use.heal",
                "dice",
                "heal",
                "A consumable (tag consumable): dice of HP back for whoever it is used on, capped at max HP; it lifts "
                "a downed fighter back up. The rows of Use together are what using it does; all empty = no use.",
            ),
            Field(
                "use.stamina",
                "int",
                "stamina",
                "Stamina back (capped at the maximum); a negative number takes stamina (to 0 at the least).",
            ),
            Field(
                "use.remove",
                "multi",
                "remove",
                "Conditions it ends (bleeding, poisoned, dazed, unconscious wakes them, ...).",
                tuple(R.CONDITIONS),
            ),
            Field(
                "use.gives",
                "gives",
                "gives",
                "Conditions it gives, good or bad (hastened, slowed, poisoned): 'turns' overrides how long it lasts; "
                "a check (a stat and a dc: d10 + the stat meeting the dc) avoids that one.",
                tuple(R.CONDITIONS),
            ),
            Field(
                "use.hurt",
                "hurt",
                "hurt",
                "HP it costs whoever it is used on (never below 1); with a stat and a dc, a check that avoids it.",
            ),
            Field(
                "use.mend",
                "int",
                "mend",
                "Wounds (knockdowns) it takes off, `wounded` gone at none: once per person between two full sleeps "
                "(mended); with nothing else it can do, it is refused on someone with no wound or mended already.",
            ),
        ],
    ),
    (
        "Wear",
        [
            Field(
                "wear.slot",
                "enum",
                "slot",
                "A piece of equipment (tag equipment): where it is worn, head, body, hands, feet (one piece each) or "
                "accessory (two). Empty removes the whole Wear. The other rows are what wearing it does (one at "
                "least).",
                R.SLOTS,
            ),
            Field(
                "wear.stats",
                "keyed",
                "stats",
                "Bonuses or penalties to the wearer's stats, -3 to +3 (a kevlar vest: AGI -1); every rule reads them.",
                R.STATS,
            ),
            Field(
                "wear.soak",
                "keyed",
                "soak",
                "Damage it takes off a hit, 1 to 5, by kind: blunt, sharp (a sharp or bleeding weapon), shot (a ranged "
                "one), fall; after soft ground, never below 0. Bleeding, burning and poison aren't soaked.",
                R.SOAK_KINDS,
            ),
            Field(
                "wear.mods.attack",
                "keyed",
                "attack",
                "To-hit terms by the action's category, shot (from 2 or more cells) or all, -3 to +3, named after the "
                "piece in the roll (brass knuckles: strike +1).",
                GEAR_MOD_KEYS,
            ),
            Field(
                "wear.mods.defense",
                "keyed",
                "defense",
                "Defense terms against an action of the category, shot or all, -3 to +3, named after the piece.",
                GEAR_MOD_KEYS,
            ),
            Field(
                "wear.immune",
                "multi",
                "immune",
                "Conditions it stops outright (a gas mask: poisoned, blinded): the log says the piece kept them off.",
                GEAR_CONDS,
            ),
            Field(
                "wear.resist",
                "gives",
                "resist",
                "Conditions it lets the wearer resist: a stat and a dc each (the roll gear_check, d10 + the stat "
                "meeting the dc keeps it off); leave turns empty.",
                GEAR_CONDS,
            ),
        ],
    ),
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
        self.own: dict[str, dict] = {}  # pack: the personal objects in it, by name, kept as they are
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
            elif f.kind in ("text", "id", "dice", "csv", "anygroups", "pack"):
                ph = {
                    "dice": "none (e.g. 1d6)",
                    "csv": "none (e.g. back_off, flee)",
                    "anygroups": "none (e.g. prone+dazed, unconscious)",
                    "pack": "nothing (e.g. bandage, pocket knife)",
                }.get(f.kind, "none")
                yield Input(placeholder=ph, compact=True, tooltip=f.help)
            elif f.kind == "int":
                yield Input(placeholder="none", type="integer", compact=True, tooltip=f.help, classes="small")
            elif f.kind in ("enum", "stat"):
                yield Select(
                    [(c, c) for c in f.choices], allow_blank=f.blank, compact=True, tooltip=f.help, prompt="none"
                )
            elif f.kind == "size":
                yield Select([(c, c) for c in f.choices], allow_blank=False, compact=True, tooltip=f.help)
            elif f.kind == "span":
                for end in ("min", "max"):
                    yield Select(
                        [(c, c) for c in f.choices], compact=True, prompt=f"any {end}", name=end, tooltip=f"{end} size"
                    )
            elif f.kind in ("minstat", "rangemod", "hurt", "keyed"):
                yield from self._small_inputs(f)
            elif f.kind == "multi":
                with Grid(classes="ticks"):
                    for c in f.choices:
                        yield Tick(c, compact=True, name=c, tooltip=f.help)
            elif f.kind in ("conds", "gives"):  # a consumable's gives: a check (stat and dc) instead of a margin
                gives = f.kind == "gives"
                yield CondList(f.choices, rolled=f.rolled and not gives, stats=tuple(STAT_SPECS) if gives else ())

    @staticmethod
    def _small_inputs(f: Field) -> ComposeResult:
        """The widgets of a row of small boxes: a minimum per stat, a to-hit per distance, or HP with a check."""
        if f.kind == "hurt":
            yield Input(placeholder="HP", type="integer", compact=True, classes="small", name="hp", tooltip=f.help)
            yield Select([(c, c) for c in STAT_SPECS], compact=True, prompt="no check", tooltip="check: the stat")
            yield Input(placeholder="dc", type="integer", compact=True, classes="small", name="dc", tooltip="dc")
            return
        if f.kind == "keyed":
            for key in f.choices:
                yield Input(
                    placeholder=key, type="integer", compact=True, classes="small range", name=key, tooltip=f"{key}"
                )
            return
        stat = f.kind == "minstat"
        for key in R.STATS if stat else RANGE_KEYS:
            yield Input(
                placeholder=key,
                type="integer",
                compact=True,
                classes="small stat" if stat else "small range",
                name=key,
                tooltip=f"{key} needed (empty = any)" if stat else f"to-hit {key} (empty = no change)",
            )

    def templates(self) -> list:
        """The common objects a holding field offers: the editor's in memory (unsaved edits too)."""
        objects = getattr(self.app, "object_templates", None)
        return objects() if objects is not None else R.common_objects()

    # -- the value, in the action's terms (None = field absent)
    def read(self) -> object:
        """The field's value in the record's terms (None: the field is absent)."""
        f, k = self.f, self.f.kind
        if k in ("bool", "toggle", "flag", "holding", "multi", "conds", "gives"):
            return self._read_choice(f, k)
        if k == "hurt":
            return self._read_hurt()
        if k in ("enum", "stat", "size", "span"):
            return self._read_select(k)
        if k in ("minstat", "rangemod", "keyed"):
            out = {i.name: int(i.value) for i in self.query(Input) if i.value.strip()}
            return out or None
        raw = self.query_one(Input).value
        if k == "pack":
            return self._read_pack(raw)
        return self._read_text(k, raw)

    def _read_select(self, k: str) -> object:
        """read() of a kind picked from a list: enum, stat, size (medium: absent), span ({min, max})."""
        if k == "span":
            out = {s.name: s.value for s in self.query(Select) if not s.is_blank()}
            return out or None
        s = self.query_one(Select)
        if s.is_blank() or (k == "size" and s.value == "medium"):
            return None
        return s.value

    def _write_select(self, f: Field, k: str, v: object) -> None:
        """write() of a size or a span."""
        if k == "size":
            self.query_one(Select).value = v if v in f.choices else "medium"
            return
        for sel in self.query(Select):
            end = (v or {}).get(sel.name)
            if end in f.choices:
                sel.value = end
            else:
                sel.clear()

    def _read_pack(self, raw: str) -> list | None:
        """read() of a pack field: each name a personal object of the pack or a common one (ValueError: unknown yet)."""
        out = []
        for name in (x.strip() for x in raw.split(",")):
            if not name:
                continue
            o = copy.deepcopy(self.own[name]) if name in self.own else common_object(name, self.templates())
            if o is None:
                raise ValueError(name)  # not an object's name (yet)
            out.append(o)
        return out or None

    def _write_pack(self, v: list | None) -> None:
        """write() of a pack field: the names; the personal objects among them kept by name."""
        items = [o for o in v or [] if isinstance(o, dict)]
        self.own = {
            o.get("name", "?"): copy.deepcopy(o)
            for o in items
            if o != common_object(o.get("name", ""), self.templates())
        }
        self.query_one(Input).value = ", ".join(str(o.get("name", "?")) for o in items)

    def _read_choice(self, f: Field, k: str) -> object:
        """read() of a ticked or picked kind: bool, toggle, flag, holding, multi, conds, gives."""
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

    def _read_hurt(self) -> object:
        """read() of a hurt field: the HP (None when empty), or {hp, check} with a stat and a dc."""
        hp = self._named("hp").value.strip()
        if not hp:
            return None
        stat, dc = self.query_one(Select), self._named("dc").value.strip()
        if stat.is_blank() or not dc:
            return int(hp)
        return {"hp": int(hp), "check": {"stat": stat.value, "dc": int(dc)}}

    def _write_hurt(self, v: object) -> None:
        """write() of a hurt field: a number or {hp, check}."""
        rec = v if isinstance(v, dict) else {"hp": v} if v is not None else {}
        chk = rec.get("check") or {}
        self._named("hp").value = "" if rec.get("hp") is None else str(rec["hp"])
        self._write_choice(Field("", "stat", "", "", tuple(STAT_SPECS)), chk.get("stat"))
        self._named("dc").value = str(chk.get("dc", ""))

    def _named(self, name: str) -> Input:
        """The row's Input called `name`."""
        return next(i for i in self.query(Input) if i.name == name)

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
        elif k in ("holding", "hurt", "pack", "size", "span"):
            writers = {"holding": self._write_holding, "hurt": self._write_hurt, "pack": self._write_pack}
            writers.get(k, lambda x: self._write_select(f, k, x))(v)
        elif k == "multi":
            vals = [v] if isinstance(v, str) else list(v or [])
            for t in self.query(Tick):
                t.value = t.name in vals
        elif k in ("conds", "gives"):
            self.query_one(CondList).set_value(v)
        elif k in ("enum", "stat"):
            self._write_choice(f, v)
        elif k in ("minstat", "rangemod", "keyed"):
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
        if k == "size":
            return None if v == "medium" else v
        if k in ("minstat", "rangemod", "span", "keyed"):
            return dict(v) or None if isinstance(v, dict) else v
        if k in ("bool", "toggle"):
            return True if v else None
        return self._canon_list(k, v)

    def _canon_list(self, k: str, v: object) -> object:
        """canon() of a value that isn't None, for the kinds after bool and toggle."""
        if k == "multi":
            vals = [v] if isinstance(v, str) else list(v)
            return [c for c in self.f.choices if c in vals] or None
        if k in ("conds", "gives"):
            out = []
            for e in v:
                out.append(e["cond"] if isinstance(e, dict) and set(e) == {"cond"} else e)
            return out or None
        if k == "anygroups":
            return [g[0] if isinstance(g, list) and len(g) == 1 else g for g in v] or None
        if k == "pack":
            return list(v) or None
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
