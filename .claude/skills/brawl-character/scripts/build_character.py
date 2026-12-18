#!/usr/bin/env python3
"""Validate a draft fighter and write <char_name>.json.

    python build_character.py draft.json [--out-dir DIR]

The draft holds name, tier, style, stats, reasons, the character's peculiar
actions (and optionally initiative_adjust/initiative_reason, willing_to_yield,
starting_holding, notes). Common actions are NOT stored: the resolver (src/fights/engine/resolve.py)
always provides them. This script normalizes stats to the tier budget, checks every
peculiar action against the schema, computes initiative and starting_status.
The sheet has no current_status: a fight keeps everyone's status in its own
folder (fight.state), so the sheet stays a definition.
Exit code 1 on errors (nothing written); warnings are printed but don't block.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from migrate_actions import migrate_action  # noqa: E402  a copy of src/fights/engine/steps/migrate.py

COMMON = HERE.parent / "references" / "common_actions"  # copies of the repo's data/common/actions/
COMMON_OBJECTS = HERE.parent / "references" / "common_objects"  # ... and data/common/objects/


def load_entries(root: Path, key: str) -> list:
    """The `key` lists of every .json file under `root` and its subfolders (names don't matter), merged."""
    files = sorted(
        (f for f in root.rglob("*.json") if not any(p.startswith(".") for p in f.relative_to(root).parts)),
        key=lambda f: f.relative_to(root).as_posix(),
    )
    return [e for f in files for e in json.loads(f.read_text(encoding="utf-8"))[key]]


STATS = ("STR", "AGI", "END", "TEC", "WIT", "NRV")
TIERS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}
STYLES = ("brawler", "grappler", "dodger", "trickster", "tank")
RANGES = ("apart", "striking", "clinch")
CATEGORIES = ("strike", "grapple", "movement", "defense", "dirty", "improvised", "recovery")
CONDITIONS = (
    "dazed",
    "winded",
    "off_balance",
    "blinded",
    "rattled",
    "cornered",
    "prone",
    "bleeding",
    "burning",  # bleeding that can be put out, spreads in a clinch and is cancelled by wet
    "poisoned",  # bleeding under its own name
    "wet",  # soaked: cancels burning, slippery
    "pinned",
    "guarding",
    "bracing",
    "bolstered",
    "slowed",  # speed x0.5
    "rooted",  # speed x0: no movement of their own
    "hastened",  # speed x1.5
    "bloodlust",  # attack +3, defense +1: a stronger bolstered (3 turns), usually from a trait
    "demoralized",  # attack -2 (3 turns), usually from a trait
    "unconscious",  # a knockout blow: works like a submission's pass_out (`turns` = how long they're out)
    "resist_blunt",  # halves that damage type while it lasts (3 turns)
    "resist_slashing",
    "resist_piercing",
    "resist_fire",
    "resist_poison",
    "resist_bleed",
    "resist_acid",
)
DAMAGE_TYPES = ("blunt", "slashing", "piercing", "fire", "poison", "bleed", "acid")
# down / wounded / compelled are states the engine applies (from HP, a `compel`); actions may require or forbid
# them (target_has, target_not, self_has, self_not) but never inflict them. `unconscious` and `compelled` may
# also be removed from the target (remove_target_conditions).
REQ_CONDITIONS = (*CONDITIONS, "down", "wounded", "compelled")
REMOVABLE_STATES = ("unconscious", "compelled")
SUBMISSION_KEYS = {"lock_at", "escape_penalty", "hold", "pass_out", "yield_check"}
HOLD_KEYS = {"stamina", "damage", "damage_type", "damage_also", "conditions"}
PASS_OUT_KEYS = {"at", "turns", "check", "dc"}
COMPEL_KEYS = {"category", "actions", "target", "turns", "min_margin", "fallback", "resist", "broken_by_damage"}
OBJECT_TAGS = (
    "light",
    "heavy",
    "swingable",
    "throwable",
    "breakable",
    "sharp",
    "ranged",
    "consumable",
    "bulky",
    "equipment",
)
SLOT_PIECES = {"head": 1, "body": 1, "hands": 1, "feet": 1, "accessory": 2}  # an object's wear.slot, pieces each
ENV_TAGS = ("wall", "blinding")
LISTS = ("before", "always", "on_hit", "on_crit", "on_miss")
ROLL_KEYS = {"attack", "defense", "to_hit", "charge", "against"}
ACTION_KEYS = {
    "id",
    "name",
    "description",
    "narration",
    "narration_hit",
    "narration_crit",
    "finishers",
    "hit_spot",
    "category",
    "target",
    "area",
    "range",
    "cost",
    "roll",
    "requires",
    "allow_prone",
    "allow_pinned",
    "light",
    *LISTS,
}
HIT = ("on_hit", "on_crit")
OPP, SELF, BOTH = ("opponent",), ("self",), ("opponent", "self")
AREA = ("opponent", "area")  # an area action (target: area) carries only the steps on whoever it catches
AREA_SHAPES = ("burst", "around", "line", "cone")
# what an area action can't ask of one defender
AREA_REFUSED_REQUIRES = (
    "target_has",
    "target_has_any",
    "target_not",
    "target_pinned_by_self",
    "target_holding",
    "target_pins_someone",
    "not_in_reach",
    "clinched",
    "target_type",
    "target_tags",
    "target_tags_any",
    "target_tags_not",
    "target_near",
    "target_size",
    "target_vs_self",
)
# effect step types: kind -> (params besides `step` and `min_margin`, the lists it goes in, the targets that may carry
# it, at most once). `min_margin` goes in on_hit and on_crit only. Mirrors src/fights/engine/steps/.
STEPS = {
    "damage": ({"dice", "stat", "held", "type", "also"}, HIT, AREA, True),
    "kill": (set(), HIT, AREA, True),
    "heal": ({"dice"}, HIT, AREA, True),
    "self_damage": ({"hp"}, HIT, AREA, True),
    "catch_breath": ({"stamina"}, HIT, SELF, True),
    "condition": ({"cond", "on", "turns"}, (*HIT, "on_miss"), (*BOTH, "area"), False),
    "remove": ({"conds", "on"}, HIT, (*BOTH, "area"), False),
    "clinch": (set(), HIT, OPP, True),
    "unclinch": (set(), HIT, OPP, True),
    "slip_away": (set(), HIT, OPP, True),
    "throw": (set(), HIT, OPP, True),
    "close_in": (set(), ("before",), OPP, True),
    "dash": (set(), ("before",), OPP, True),
    "disengage": (set(), HIT, OPP, True),
    "push": ({"cells"}, HIT, AREA, True),
    "drag": ({"cells"}, HIT, OPP, True),
    "flee": (set(), HIT, OPP, True),
    "disarm": (set(), HIT, OPP, True),
    "pick_up": ({"into"}, HIT, SELF, True),
    "stow": (set(), HIT, SELF, True),
    "draw": (set(), HIT, SELF, True),
    "throw_held": (set(), ("always",), AREA, True),
    "break_held": (set(), HIT, AREA, True),
    "use_held": ({"from"}, HIT, BOTH, True),
    "submission": (SUBMISSION_KEYS, HIT, OPP, True),
    "break_holds": ({"range"}, HIT, OPP, True),
    "compel": (COMPEL_KEYS, HIT, OPP, True),
    "spill": ({"kind", "turns", "check", "damage", "damage_type", "damage_also"}, ("always",), ("area",), True),
}
SPILL_KINDS = ("acid",)
SPILL_TURNS_MAX = 20
MOVERS = ("dash", "disengage", "drag")
RELATIONS = ("clinch", "unclinch", "slip_away", "throw")
CONFLICTS = {  # step types that can't share an action
    "dash": ("disengage", "drag", "push", *RELATIONS),
    "disengage": ("drag", "push", *RELATIONS),
    "drag": ("push", *RELATIONS),
}
REQ_KEYS = {
    "min_stat",
    "self_has",
    "self_not",
    "target_has",
    "target_has_any",
    "target_not",
    "target_pinned_by_self",
    "env_tag",
    "holding_tag",
    "not_holding",
    "pack_tag",
    "pack_not_empty",
    "not_clinched",
    "target_holding",
    "target_pins_someone",
    "not_in_reach",
    "self_type",
    "target_type",
    "clinched",
    "self_tags",
    "self_tags_any",
    "self_tags_not",
    "target_tags",
    "target_tags_any",
    "target_tags_not",
    "self_near",
    "target_near",
    "self_size",
    "target_size",
    "target_vs_self",
}
SIZES = ("small", "medium", "large", "huge")  # a sheet's `size` (medium: left out)
TAG = re.compile(r"[a-z0-9_]+")
CREATURE_TYPES = ("humanoid", "beast")
DICE = re.compile(r"^\d*d(4|6|8|10|12)$")
MAX_OWN_ACTIONS = 5
# the bounds the checks enforce (inclusive)
MAX_COST = 6  # an action's stamina cost
MAX_TO_HIT = 3  # an action's to_hit, -3..3
MAX_HEAL_AVG = 5  # an average heal above this is more than a small amount
MAX_TURNS = 10  # a condition's turns
MAX_STAT = 10  # a stat requirement, 1-10
STRONG_SCORE = 4.5  # the damage-per-stamina score above which an action looks strong
MAX_COMPEL_TURNS = 5
MAX_LOCK_AT = 5  # a submission's lock_at
MAX_ESCAPE_PENALTY = 6  # a submission's escape_penalty
MAX_INITIATIVE_ADJUST = 2  # initiative_adjust, -2..2
MIN_RANGE_MOD, MAX_RANGE_MOD = -10, 3  # a held object's range_mod


def slug(name: str) -> str:
    """A file name for a character's name: ascii, snake_case ("character" when nothing is left)."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "character"


def stat_ok(spec: object) -> bool:
    """`spec` is a stat or an `A|B` pair of stats."""
    return isinstance(spec, str) and all(p in STATS for p in spec.split("|"))


def avg(dice: str) -> float:
    """The average roll of dice like 2d6."""
    n, s = dice.split("d")
    return int(n or 1) * (int(s) + 1) / 2


def check_action(a: dict, errors: list, warnings: list) -> None:
    """Check one peculiar action against the schema: errors block the sheet, warnings don't.

    An action written the old way (effect fields at the top level) is converted first (migrate_actions.py).
    """
    a = migrate_action(a)
    aid = a.get("id", "?")
    p = f"action '{aid}'"
    _check_fields(a, p, errors)
    tgt = a.get("target", "opponent")
    if tgt not in ("opponent", "self", "area"):
        errors.append(f"{p}: target must be 'opponent', 'self' or 'area'")
    _check_area(a, p, tgt, errors)
    if not isinstance(a.get("cost", 0), int) or not 0 <= a.get("cost", 0) <= MAX_COST:
        errors.append(f"{p}: cost must be an int 0-6")
    if tgt == "opponent":
        rng = a.get("range")
        if not rng or any(r not in RANGES for r in rng):
            errors.append(f"{p}: range must be a non-empty list of {RANGES}")
    _check_roll(a, p, tgt, errors)
    req = a.get("requires", {})
    _check_steps(a, p, tgt, errors, warnings)
    _check_req_conditions(p, req, errors)
    _check_req_values(p, req, errors, warnings)
    _check_held(a, p, req, errors)
    _check_strength(a, p, tgt, warnings)


def _check_area(a: dict, p: str, tgt: str, errors: list) -> None:
    """check_action(): an area action's `area` (shape, size, a burst's aim_range), its roll, no range, no defender."""
    if tgt != "area":
        if "area" in a:
            errors.append(f"{p}: area is for an action with target: area")
        return
    area = a.get("area")
    if not isinstance(area, dict):
        errors.append(f"{p}: an area action needs an area {{shape, size}}")
        return
    errors += [f"{p}: unknown area key '{k}'" for k in set(area) - {"shape", "size", "aim_range"}]
    if area.get("shape") not in AREA_SHAPES:
        errors.append(f"{p}: area.shape must be one of {AREA_SHAPES}")
    if not isinstance(area.get("size"), int) or area["size"] < 1:
        errors.append(f"{p}: area.size must be an int >= 1")
    burst = area.get("shape") == "burst"
    if burst and not (isinstance(area.get("aim_range"), int) and area["aim_range"] >= 1):
        errors.append(f"{p}: a burst needs aim_range (an int >= 1)")
    if not burst and "aim_range" in area:
        errors.append(f"{p}: aim_range is for a burst")
    if "roll" not in a:
        errors.append(f"{p}: an area action needs a roll")
    if a.get("range"):
        errors.append(f"{p}: an area action has no range (its area says where it reaches)")
    req = a.get("requires", {})
    errors += [f"{p}: requires.{k}: an area action has no one defender" for k in AREA_REFUSED_REQUIRES if k in req]


def _check_fields(a: dict, p: str, errors: list) -> None:
    """check_action(): unknown and missing fields, the narration, the id's and the category's form."""
    for k in set(a) - ACTION_KEYS:
        errors.append(f"{p}: unknown field '{k}'")
    for k in ("id", "name", "category"):
        if not a.get(k):
            errors.append(f"{p}: missing '{k}'")
    for k in ("narration_hit", "narration_crit"):
        if k in a and not (isinstance(a[k], str) and a[k].strip()):
            errors.append(f"{p}: {k} must be a non-empty string")
    if "hit_spot" in a and not (a["hit_spot"] is False or (a["hit_spot"] is True and a.get("target") == "opponent")):
        errors.append(f"{p}: hit_spot is true or false, and only for an opponent action")
    ideas = a.get("finishers", [])
    for idea in ideas if isinstance(ideas, list) else [None]:
        given = [idea[k] for k in ("text", "id") if k in idea] if isinstance(idea, dict) else []
        if len(given) != 1 or not isinstance(given[0], str) or not given[0].strip():
            errors.append(
                f'{p}: finishers must be a list of {{"text" (or a common one\'s "id"): ..., "chance": percent}}'
            )
            break
    if "narration" in a and not (isinstance(a["narration"], str) and a["narration"].strip()):
        errors.append(f"{p}: narration must be a non-empty string")
    if a.get("id") and not re.fullmatch(r"[a-z][a-z0-9_]*", a["id"]):
        errors.append(f"{p}: id must be snake_case")
    if a.get("category") not in CATEGORIES:
        errors.append(f"{p}: category must be one of {CATEGORIES}")


def _check_roll(a: dict, p: str, tgt: str, errors: list) -> None:
    """check_action(): the roll's stats, to_hit and `against`, and what a roll needs."""
    roll = a.get("roll")
    if roll is None:
        return
    if not isinstance(roll, dict):
        errors.append(f"{p}: roll is an object")
        return
    for k in set(roll) - ROLL_KEYS:
        errors.append(f"{p}: unknown roll key '{k}'")
    if not stat_ok(roll.get("attack")) or not stat_ok(roll.get("defense")):
        errors.append(f"{p}: needs attack and defense stats (e.g. 'STR' or 'STR|TEC')")
    if "to_hit" in roll and not (isinstance(roll["to_hit"], int) and -MAX_TO_HIT <= roll["to_hit"] <= MAX_TO_HIT):
        errors.append(f"{p}: to_hit must be an int -3..3")
    against = roll.get("against", "target")
    if against not in ("target", "clinchers"):
        errors.append(f"{p}: roll.against must be 'target' or 'clinchers'")
    elif (against == "clinchers") != (tgt == "self") or (
        against == "clinchers" and not a.get("requires", {}).get("clinched")
    ):
        errors.append(f"{p}: a self action rolls only against clinchers, with requires.clinched")
    if roll.get("charge") and tgt != "opponent":
        errors.append(f"{p}: charge is for an opponent action")


def _check_steps(a: dict, p: str, tgt: str, errors: list, warnings: list) -> None:
    """check_action(): every step list: known step types in their lists, their params, the rules between them."""
    seen: dict[str, int] = {}
    for name in LISTS:
        entries = a.get(name, [])
        if not isinstance(entries, list):
            errors.append(f"{p}: {name} must be a list")
            continue
        for i, s in enumerate(entries):
            where = f"{p}: {name}[{i}]"
            kind = s.get("step") if isinstance(s, dict) else None
            if kind not in STEPS:
                errors.append(f"{where}: unknown step {kind!r}")
                continue
            seen[kind] = seen.get(kind, 0) + 1
            if STEPS[kind][3] and seen[kind] > 1:
                errors.append(f"{p}: {kind} appears twice")
            _check_placement(name, kind, s, f"{where} {kind}", errors, tgt=tgt)
            STEP_CHECKS.get(kind, _nothing)(Ctx(a, s, f"{where} {kind}", errors, warnings))
    for kind, others in CONFLICTS.items():
        errors += [f"{p}: {kind} and {o} can't be combined" for o in others if kind in seen and o in seen]


def _check_placement(name: str, kind: str, s: dict, w: str, errors: list, *, tgt: str) -> None:
    """_check_steps(): the list a step is in, who carries it, its keys and its margin."""
    params, lists, targets, _ = STEPS[kind]
    if name not in lists:
        errors.append(f"{w}: can't go in {name}")
    if tgt not in targets:
        if targets == ("area",):
            errors.append(f"{w}: only in an area action")
        elif tgt == "area":
            errors.append(f"{w}: can't be in an area action (it needs one defender)")
        else:
            errors.append(f"{w}: only on {'a self' if targets == ('self',) else 'an opponent'} action")
    errors += [f"{w}: unknown key '{k}'" for k in set(s) - params - {"step", "min_margin"}]
    if s.get("min_margin") and name not in HIT:
        errors.append(f"{w}: min_margin has no effect in {name}")
    if not isinstance(s.get("min_margin", 0), int):
        errors.append(f"{w}: min_margin must be an int")


class Ctx(NamedTuple):
    """What a step's checker is given: the action, the step, how to name it, and where its problems go."""

    a: dict
    s: dict
    w: str
    errors: list
    warnings: list


def _nothing(c: Ctx) -> None:
    """A step type with no params of its own to check."""


def _check_damage(c: Ctx) -> None:
    """A damage step: dice (or a held object's) and a stat."""
    if not c.s.get("dice") and not c.s.get("held"):
        c.errors.append(f"{c.w}: needs dice, or held: true")
    elif c.s.get("dice") is not None and not DICE.match(str(c.s["dice"])):
        c.errors.append(f"{c.w}: dice must look like 1d6")
    if c.s.get("stat") is not None and c.s["stat"] not in STATS:
        c.errors.append(f"{c.w}: stat must be a stat")
    if c.s.get("type") is not None and c.s["type"] not in DAMAGE_TYPES:
        c.errors.append(f"{c.w}: type must be one of {', '.join(DAMAGE_TYPES)}")
    for x in c.s.get("also") or []:
        if not isinstance(x, dict) or not DICE.match(str(x.get("dice"))) or x.get("type") not in DAMAGE_TYPES:
            c.errors.append(f"{c.w}: each of also needs dice and a damage type ({', '.join(DAMAGE_TYPES)})")


def _check_heal(c: Ctx) -> None:
    """A heal step: dice, and the guidelines (a small amount, not free, not with damage)."""
    if not DICE.match(str(c.s.get("dice"))):
        c.errors.append(f"{c.w}: dice must look like 1d4")
    elif avg(c.s["dice"]) > MAX_HEAL_AVG:
        c.warnings.append(f"{c.w}: heal {c.s['dice']} is more than a small amount (common 'help' is 1d4)")
    if not c.a.get("cost"):
        c.warnings.append(f"{c.w}: free healing; give it a stamina cost (common 'help' costs 2)")
    if _steps(c.a, "damage"):
        c.warnings.append(f"{c.w}: heal together with damage is unusual")


def _check_count(key: str) -> Callable[..., None]:
    """The checker of a step whose one param `key` is an int of at least 1 (push, drag, self_damage, catch_breath)."""

    def check(c: Ctx) -> None:
        if type(c.s.get(key)) is not int or c.s[key] < 1:
            c.errors.append(f"{c.w}: {key} must be an int >= 1")

    return check


def _check_drag(c: Ctx) -> None:
    """A drag step: a clinch action with cells."""
    _check_count("cells")(c)
    if c.a.get("range") != ["clinch"]:
        c.errors.append(f"{c.w}: drag needs range ['clinch']")


def _check_flee(c: Ctx) -> None:
    """A flee step: out of reach, from apart."""
    if c.a.get("range") != ["apart"] or not c.a.get("requires", {}).get("not_in_reach"):
        c.errors.append(f"{c.w}: flee needs range ['apart'] and requires.not_in_reach")


def _check_close_in(c: Ctx) -> None:
    """A close_in step: for an action usable from apart."""
    if "apart" not in c.a.get("range", []):
        c.errors.append(f"{c.w}: close_in needs apart in the range")


def _check_relation(c: Ctx) -> None:
    """A clinch, unclinch or throw step: an action usable apart steps in first (a throw also lands them prone)."""
    if c.s["step"] == "throw" and (c.a.get("range") != ["clinch"] or not _gives(c.a, "prone")):
        c.errors.append(f"{c.w}: throw needs range ['clinch'] and a prone condition step")
    if "apart" in c.a.get("range", []) and not _steps(c.a, "close_in"):
        c.errors.append(f"{c.w}: an action usable apart needs a close_in step")


def _check_disarm(c: Ctx) -> None:
    """A disarm step: the defender should be required to hold something."""
    if not c.a.get("requires", {}).get("target_holding"):
        c.warnings.append(f"{c.w}: disarm should require target_holding (common 'disarm' needs TEC 5)")


def _check_break_held(c: Ctx) -> None:
    """A break_held step follows the damage of a held object."""
    if not any(x.get("held") for x in _steps(c.a, "damage")):
        c.errors.append(f"{c.w}: break_held needs a damage step with held: true")


def _check_break_holds(c: Ctx) -> None:
    """A break_holds step: where the holder and the held end up."""
    if c.s.get("range", "striking") not in RANGES:
        c.errors.append(f"{c.w}: range must be one of {RANGES}")


def _check_submission(c: Ctx) -> None:
    """A submission step: its params, and the guideline that it needs a pin."""
    check_submission(c.s, c.w, c.errors)
    if not c.a.get("requires", {}).get("target_pinned_by_self"):
        c.warnings.append(f"{c.w}: submission without requiring a pin is very strong")


def _check_compel_step(c: Ctx) -> None:
    """A compel step."""
    check_compel(c.a, c.s, c.w, c.errors, c.warnings)


def _check_condition_step(c: Ctx) -> None:
    """A condition or remove step: who it is for, the conditions it names (and a condition's turns)."""
    if c.s.get("on", "target") not in ("target", "self"):
        c.errors.append(f"{c.w}: on must be 'target' or 'self'")
    if c.s["step"] == "condition":
        names = [c.s.get("cond")]
        if "turns" in c.s and (type(c.s["turns"]) is not int or not 1 <= c.s["turns"] <= MAX_TURNS):
            c.errors.append(f"{c.w}: turns must be an int 1-10")
    else:
        names = c.s.get("conds") if isinstance(c.s.get("conds"), list) and c.s["conds"] else []
        if not names:
            c.errors.append(f"{c.w}: conds is a non-empty list of condition names")
    for cond in names:
        if cond not in CONDITIONS and not (c.s["step"] == "remove" and cond in REMOVABLE_STATES):
            c.errors.append(f"{c.w}: unknown condition '{cond}' (allowed: {', '.join(CONDITIONS)})")


def _check_spill(c: Ctx) -> None:
    """A spill step: its kind, its turns (1-20) and its damage dice."""
    if c.s.get("kind") not in SPILL_KINDS:
        c.errors.append(f"{c.w}: kind is one of {', '.join(SPILL_KINDS)}")
    turns = c.s.get("turns")
    if type(turns) is not int or not 1 <= turns <= SPILL_TURNS_MAX:
        c.errors.append(f"{c.w}: turns must be an int 1-{SPILL_TURNS_MAX}")
    if not (isinstance(c.s.get("damage"), str) and DICE.match(c.s["damage"])):
        c.errors.append(f"{c.w}: damage must be dice like 1d4")


STEP_CHECKS = {
    "damage": _check_damage,
    "heal": _check_heal,
    "condition": _check_condition_step,
    "remove": _check_condition_step,
    "push": _check_count("cells"),
    "drag": _check_drag,
    "self_damage": _check_count("hp"),
    "catch_breath": _check_count("stamina"),
    "flee": _check_flee,
    "close_in": _check_close_in,
    "clinch": _check_relation,
    "unclinch": _check_relation,
    "throw": _check_relation,
    "disarm": _check_disarm,
    "break_held": _check_break_held,
    "break_holds": _check_break_holds,
    "submission": _check_submission,
    "compel": _check_compel_step,
    "spill": _check_spill,
}


def _steps(a: dict, kind: str) -> list:
    """The action's steps of this type (in every list)."""
    return [s for n in LISTS for s in a.get(n, []) if isinstance(s, dict) and s.get("step") == kind]


def _gives(a: dict, cond: str) -> bool:
    """Whether a condition step in on_hit gives the defender `cond`."""
    return any(s.get("cond") == cond and s.get("on", "target") == "target" for s in a.get("on_hit", []))


def _check_req_conditions(p: str, req: dict, errors: list) -> None:
    """check_action(): unknown requires keys and the conditions requires names."""
    for k in set(req) - REQ_KEYS:
        errors.append(f"{p}: unknown requires key '{k}'")
    for k in ("self_has", "self_not", "target_has", "target_not"):
        for c in req.get(k, []):
            if c not in REQ_CONDITIONS:
                errors.append(f"{p}: requires.{k} unknown condition '{c}'")
    for g in req.get("target_has_any", []):
        for c in [g] if isinstance(g, str) else g:
            if c not in REQ_CONDITIONS:
                errors.append(f"{p}: requires.target_has_any unknown condition '{c}'")


def _check_req_values(p: str, req: dict, errors: list, warnings: list) -> None:
    """check_action(): requires' min_stat, env_tag, types, tags and holding_tag."""
    for k, v in req.get("min_stat", {}).items():
        if k not in STATS or not isinstance(v, int) or not 1 <= v <= MAX_STAT:
            errors.append(f"{p}: requires.min_stat must map stats to 1-10")
    if req.get("env_tag") and req["env_tag"] not in ENV_TAGS:
        warnings.append(f"{p}: env_tag '{req['env_tag']}' is custom; remember to pass it with --env")
    for k in ("self_type", "target_type"):
        types = req.get(k)
        if types is not None and (not isinstance(types, list) or not types or set(types) - set(CREATURE_TYPES)):
            errors.append(f"{p}: requires.{k} is a list of {CREATURE_TYPES}")
    for who in ("self", "target"):
        tags = list(req.get(f"{who}_tags", [])) + list(req.get(f"{who}_tags_not", []))
        tags += [t for g in req.get(f"{who}_tags_any", []) for t in ([g] if isinstance(g, str) else g)]
        if not all(isinstance(t, str) and TAG.fullmatch(t) for t in tags):
            errors.append(f"{p}: requires.{who}_tags / {who}_tags_any / {who}_tags_not take snake_case tags")
    if req.get("holding_tag") and req["holding_tag"] not in OBJECT_TAGS:
        errors.append(f"{p}: holding_tag must be one of {OBJECT_TAGS}")


def _check_held(a: dict, p: str, req: dict, errors: list) -> None:
    """check_action(): a held-object damage step needs a held object."""
    if any(s.get("held") for s in _steps(a, "damage")) and not req.get("holding_tag"):
        errors.append(f"{p}: a damage step with held: true needs requires.holding_tag")


def _check_strength(a: dict, p: str, tgt: str, warnings: list) -> None:
    """check_action()'s balance heuristic: expected damage per stamina point."""
    dmg = next((s for s in a.get("on_hit", []) if s.get("step") == "damage" and s.get("dice")), None)
    if dmg and DICE.match(str(dmg["dice"])) and tgt == "opponent" and not _steps(a, "heal"):
        conds = sum(
            1 for s in a.get("on_hit", []) if s.get("step") == "condition" and s.get("on", "target") == "target"
        )
        eff = (avg(dmg["dice"]) + 1.5 * conds + (a.get("roll") or {}).get("to_hit", 0)) / max(1, a.get("cost", 0))
        if eff > STRONG_SCORE:
            warnings.append(f"{p}: looks strong for its cost (score {eff:.1f}; common strikes are 1.3-3.5)")


def check_compel(a: dict, cp: dict, w: str, errors: list, warnings: list) -> None:
    """A `compel` step makes the defender use a category (or listed action ids) on their next turns.

    See references/action_schema.md.
    """
    cats = cp.get("category", [])
    cats = [cats] if isinstance(cats, str) else cats
    if not cats and not cp.get("actions"):
        errors.append(f"{w}: needs a category and/or a list of action ids")
    for c in cats:
        if c not in CATEGORIES:
            errors.append(f"{w}: category must be among {CATEGORIES}")
    if not all(isinstance(x, str) for x in cp.get("actions", [])):
        errors.append(f"{w}: actions is a list of action ids")
    if cp.get("target", "free") not in ("free", "actor", "choose"):
        errors.append(f"{w}: target must be free, actor or choose")
    turns = cp.get("turns", 1)
    if not isinstance(turns, int) or not 1 <= turns <= MAX_COMPEL_TURNS:
        errors.append(f"{w}: turns must be an int 1-5")
    if cp.get("fallback", "free") not in ("free", "skip"):
        errors.append(f"{w}: fallback must be free or skip")
    _check_compel_resist(cp, w, errors)
    if not a.get("requires", {}).get("min_stat", {}).get("WIT"):
        warnings.append(f"{w}: compel usually needs requires.min_stat WIT (7+)")
    for k in set(cp) - COMPEL_KEYS:
        errors.append(f"{w}: unknown key '{k}'")


def _check_compel_resist(cp: dict, w: str, errors: list) -> None:
    """check_compel(): resist and broken_by_damage."""
    res = cp.get("resist")
    if res is None:
        errors.append(f"{w}: missing 'resist' ({{'stat': 'NRV', 'dc': 8}})")
    elif (
        not isinstance(res, dict)
        or set(res) - {"stat", "dc"}
        or not stat_ok(res.get("stat", "NRV"))
        or not isinstance(res.get("dc", 8), int)
    ):
        errors.append(f"{w}: resist is {{'stat': 'NRV', 'dc': 8}}")
    bd = cp.get("broken_by_damage")
    if bd is not None and (not isinstance(bd, int) or bd < 1):
        errors.append(f"{w}: broken_by_damage must be an int >= 1")


def check_submission(sub: dict, w: str, errors: list) -> None:
    """A `submission` step: a hold that locks after `lock_at` hits, see references/action_schema.md."""
    for k in set(sub) - SUBMISSION_KEYS:
        errors.append(f"{w}: unknown key '{k}'")
    lock = sub.get("lock_at", 2)
    if not isinstance(lock, int) or not 1 <= lock <= MAX_LOCK_AT:
        errors.append(f"{w}: lock_at must be an int 1-5")
    if not isinstance(sub.get("escape_penalty", 0), int) or not 0 <= sub.get("escape_penalty", 0) <= MAX_ESCAPE_PENALTY:
        errors.append(f"{w}: escape_penalty must be an int 0-6")
    hold = sub.get("hold") or {}
    for k in set(hold) - HOLD_KEYS:
        errors.append(f"{w}: unknown hold key '{k}'")
    if hold.get("damage") and not DICE.match(str(hold["damage"])):
        errors.append(f"{w}: hold.damage must look like 1d4")
    if not isinstance(hold.get("stamina", 0), int):
        errors.append(f"{w}: hold.stamina must be an int")
    for c in hold.get("conditions", []):
        if (c.get("cond") if isinstance(c, dict) else c) not in CONDITIONS:
            errors.append(f"{w}: unknown condition '{c}' in hold.conditions (allowed: {', '.join(CONDITIONS)})")
    po = sub.get("pass_out")
    if po is not None:
        _check_pass_out(po, lock, w, errors)


def _check_pass_out(po: object, lock: int, w: str, errors: list) -> None:
    """check_submission(): pass_out."""
    if not isinstance(po, dict) or not isinstance(po.get("at"), int):
        return errors.append(f"{w}: pass_out needs an int 'at'")
    for k in set(po) - PASS_OUT_KEYS:
        errors.append(f"{w}: unknown pass_out key '{k}'")
    if po["at"] < lock:
        errors.append(f"{w}: pass_out.at can't come before lock_at")
    if po.get("check", "END") not in STATS:
        errors.append(f"{w}: pass_out.check must be a stat")
    if not isinstance(po.get("turns", 3), int) or po.get("turns", 3) < 1:
        errors.append(f"{w}: pass_out.turns must be an int >= 1")
    return None


def normalize_stats(stats: dict, tier: str, warnings: list) -> dict:
    """The draft's stats as ints 1-10, rebalanced to the tier's budget."""
    budget = TIERS[tier]
    out = {}
    for s in STATS:
        try:
            out[s] = max(1, min(10, round(float(stats.get(s, 5)))))
        except TypeError, ValueError:
            warnings.append(f"stat {s} invalid, set to 5")
            out[s] = 5
    total = sum(out.values())
    if total != budget:
        warnings.append(f"stats sum {total}, rebalanced to {budget} for tier '{tier}' — consider fixing them yourself")
    while sum(out.values()) > budget:
        k = max(STATS, key=lambda x: (out[x], -STATS.index(x)))
        out[k] -= 1
    while sum(out.values()) < budget:
        k = min(STATS, key=lambda x: (out[x], STATS.index(x)))
        out[k] += 1
    return out


def build(draft: dict) -> tuple[dict | None, list, list]:
    """The sheet built from a draft: (the sheet, None on errors; the errors; the warnings)."""
    errors, warnings = [], []
    name = str(draft.get("name", "")).strip()
    if not name:
        errors.append("missing name")
    tier = draft.get("tier")
    if tier not in TIERS:
        errors.append(f"tier must be one of {list(TIERS)}")
        tier = "fit"
    style = draft.get("style")
    if style not in STYLES:
        errors.append(f"style must be one of {STYLES}")
    stats = normalize_stats(draft.get("stats", {}), tier, warnings)
    reasons = draft.get("reasons", {})
    for s in STATS:
        if not reasons.get(s):
            warnings.append(f"no reason given for {s}")

    actions = _build_actions(draft, errors, warnings)
    initiative = _initiative(draft, stats, errors, warnings)
    holding = _starting_holding(draft, errors, warnings)
    tags, kind = _check_extras(draft, errors)
    traits = _check_traits(draft.get("traits", []), errors)
    status = _starting_status(stats, holding)
    if pack := _starting_pack(draft, stats, errors, warnings):
        status["pack"] = pack
    if worn := _starting_worn(draft, stats, pack, errors, warnings):
        status["worn"] = worn
    if errors:
        return None, errors, warnings
    char = {
        "schema_version": 2,
        "name": name,
        "tier": tier,
        "style": style,
        "willing_to_yield": bool(draft.get("willing_to_yield", True)),
        **({"creature_type": kind} if kind != "humanoid" else {}),
        **({"size": draft["size"]} if draft.get("size", "medium") != "medium" else {}),
        **({"tags": tags} if tags else {}),
        **({"side": draft["side"]} if draft.get("side") else {}),
        **({"lethality": draft["lethality"]} if draft.get("lethality") else {}),
        **({"ai_style": draft["ai_style"]} if draft.get("ai_style") else {}),
        **({"traits": traits} if traits else {}),
        "stats": stats,
        "reasons": reasons,
        "initiative": initiative,
        "initiative_reason": draft.get("initiative_reason", ""),
        "notes": draft.get("notes", ""),
        "actions": actions,
        "starting_status": status,
    }
    return char, errors, warnings


def _build_actions(draft: dict, errors: list, warnings: list) -> list:
    """build()'s peculiar actions, copied from the draft and checked."""
    common = {a["id"]: a for a in load_entries(COMMON, "actions")}
    actions = [migrate_action(copy.deepcopy(a)) for a in draft.get("actions", [])]  # an old-style draft converts
    ids = [a.get("id") for a in actions]
    for dup in {i for i in ids if ids.count(i) > 1}:
        errors.append(f"duplicate action id '{dup}'")
    for a in actions:
        if a.get("id") in common:
            errors.append(
                f"action '{a['id']}' is a common action id; common actions are always available, "
                f"give a peculiar action its own id"
            )
        if not a.get("description"):
            errors.append(f"action '{a.get('id')}': description required (how this character does it)")
        check_action(a, errors, warnings)
    if not actions:
        warnings.append("no peculiar actions: the character only has the common pool")
    if len(actions) > MAX_OWN_ACTIONS:
        warnings.append(f"{len(actions)} peculiar actions; keep it to {MAX_OWN_ACTIONS} or fewer")
    return actions


def _initiative(draft: dict, stats: dict, errors: list, warnings: list) -> int:
    """build()'s initiative: (2 AGI + WIT) / 3 plus the draft's initiative_adjust."""
    adj = draft.get("initiative_adjust", 0)
    if not isinstance(adj, int) or not -MAX_INITIATIVE_ADJUST <= adj <= MAX_INITIATIVE_ADJUST:
        errors.append("initiative_adjust must be an int -2..2")
        adj = 0
    if adj and not draft.get("initiative_reason"):
        warnings.append("initiative_adjust set without initiative_reason")
    return (2 * stats["AGI"] + stats["WIT"]) // 3 + adj


def _starting_holding(draft: dict, errors: list, warnings: list) -> dict | None:
    """build()'s starting_holding: a common object by name, or the draft's object, checked."""
    holding = draft.get("starting_holding")
    if isinstance(holding, str):  # a common object by name
        templates = {o["name"].lower(): o for o in load_entries(COMMON_OBJECTS, "objects")}
        if holding.lower() in templates:
            holding = copy.deepcopy(templates[holding.lower()])
        else:
            errors.append(
                f"starting_holding '{holding}' is not a common object ({', '.join(templates)}); "
                f"give a full object or pick one of these"
            )
            holding = None
    if holding:
        _check_holding(holding, errors, warnings)
    return holding


def _starting_pack(draft: dict, stats: dict, errors: list, warnings: list) -> list:
    """build()'s starting_pack: common objects by name or the draft's objects, within 2 x STR + 2 and none bulky."""
    entries = draft.get("starting_pack") or []
    if not isinstance(entries, list):
        errors.append("starting_pack must be a list of objects (names of common objects, or objects)")
        return []
    templates = {o["name"].lower(): o for o in load_entries(COMMON_OBJECTS, "objects")}
    pack = []
    for o in entries:
        if isinstance(o, str):
            if o.lower() not in templates:
                errors.append(f"starting_pack: '{o}' is not a common object; give a full object or pick a common one")
                continue
            o = copy.deepcopy(templates[o.lower()])  # noqa: PLW2901  the name becomes its record
        _check_holding(o, errors, warnings)
        if "bulky" in o.get("tags", []):
            errors.append(f"starting_pack: {o.get('name')} is too bulky to carry")
        pack.append(o)
    load, cap = sum(weight(o) for o in pack), 2 * stats["STR"] + 2
    if load > cap:
        errors.append(f"starting_pack: load {load} of {cap} (2 x STR + 2)")
    return pack


def _starting_worn(draft: dict, stats: dict, pack: list, errors: list, warnings: list) -> list:
    """build()'s starting_worn: equipment by name or the draft's objects, one per slot (two accessories).

    Worn pieces weigh in the pack's load with the pack.
    """
    entries = draft.get("starting_worn") or []
    if not isinstance(entries, list):
        errors.append("starting_worn must be a list of objects (names of common equipment, or objects)")
        return []
    templates = {o["name"].lower(): o for o in load_entries(COMMON_OBJECTS, "objects")}
    worn = []
    for o in entries:
        if isinstance(o, str):
            if o.lower() not in templates:
                errors.append(f"starting_worn: '{o}' is not a common object; give a full object or pick a common one")
                continue
            o = copy.deepcopy(templates[o.lower()])  # noqa: PLW2901  the name becomes its record
        _check_holding(o, errors, warnings)
        if "equipment" not in o.get("tags", []) or not isinstance(o.get("wear"), dict):
            errors.append(f"starting_worn: {o.get('name')} isn't equipment")
            continue
        worn.append(o)
    for slot, most in SLOT_PIECES.items():
        on = [o["name"] for o in worn if o["wear"].get("slot") == slot]
        if len(on) > most:
            errors.append(f"starting_worn: {len(on)} pieces for the {slot} ({', '.join(on)}), at most {most}")
    load, cap = sum(weight(o) for o in [*pack, *worn]), 2 * stats["STR"] + 2
    if worn and load > cap:
        errors.append(f"starting_worn: load {load} of {cap} with the pack (2 x STR + 2)")
    return worn


def weight(o: dict) -> int:
    """What an object weighs in a pack (the engine's resolve.weight())."""
    if isinstance(o.get("weight"), int):
        return o["weight"]
    tags = o.get("tags", [])
    if "light" in tags:
        return 1
    if "heavy" in tags:
        return 8
    return max(2, 1 + (o.get("requires") or {}).get("STR", 0))


def _weight_errors(o: dict) -> list[str]:
    """An object's `weight`, when it has one: an integer of at least 1."""
    w = o.get("weight", 1)
    return [] if isinstance(w, int) and w >= 1 else ["starting_holding.weight must be an integer >= 1"]


def _check_holding(holding: dict, errors: list, warnings: list) -> None:
    """_starting_holding(): the object's tags, damage, bleeds, range_mod, fields and requires."""
    bad = set(holding.get("tags", [])) - set(OBJECT_TAGS)
    if bad or not holding.get("name"):
        errors.append(f"starting_holding needs a name and tags from {OBJECT_TAGS}")
    if "ranged" in holding.get("tags", []) and not holding.get("damage"):
        warnings.append("starting_holding is ranged but has no damage; set one (e.g. 1d8)")
    if "bleeds" in holding and not isinstance(holding["bleeds"], bool):
        errors.append("starting_holding.bleeds must be true or false")
    for k, v in holding.get("range_mod", {}).items():
        if k not in RANGES or not isinstance(v, int) or not MIN_RANGE_MOD <= v <= MAX_RANGE_MOD:
            errors.append("starting_holding.range_mod must map apart/striking/clinch to -10..3")
    for e in holding.get("inflicts", []):
        if (e.get("cond") if isinstance(e, dict) else e) not in CONDITIONS:
            errors.append(f"starting_holding.inflicts: unknown condition '{e}' (allowed: {', '.join(CONDITIONS)})")
    known = {
        "name",
        "tags",
        "requires",
        "damage",
        "damage_stat",
        "range_mod",
        "bleeds",
        "inflicts",
        "use",
        "uses",
        "wear",
    }
    errors += _weight_errors(holding)
    for k in set(holding) - known - {"weight"}:
        errors.append(f"starting_holding: unknown field '{k}'")
    for k, v in holding.get("requires", {}).items():
        if k not in STATS or not isinstance(v, int) or not 1 <= v <= MAX_STAT:
            errors.append("starting_holding.requires must map stats to 1-10")
    if holding.get("damage") and not DICE.match(str(holding["damage"])):
        errors.append("starting_holding.damage must look like 1d8")
    if holding.get("damage_stat") and not stat_ok(holding["damage_stat"]):
        errors.append("starting_holding.damage_stat must be a stat or 'A|B'")


def _check_extras(draft: dict, errors: list) -> tuple:
    """build(): tags, side, lethality, ai_style and creature_type; returns (tags, creature type)."""
    tags = draft.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) and TAG.fullmatch(t) for t in tags):
        errors.append("tags must be a list of snake_case words (undead, armored, ...)")
        tags = []
    if "side" in draft and not (isinstance(draft["side"], str) and draft["side"].strip()):
        errors.append("side must be a non-empty name (the team they start on)")
    if draft.get("lethality") not in (None, "unconscious", "down", "dead"):
        errors.append("lethality must be unconscious, down or dead")
    if "ai_style" in draft and draft["ai_style"] not in STYLES:
        errors.append(f"ai_style must be one of {STYLES}")
    kind = draft.get("creature_type", "humanoid")
    if kind not in CREATURE_TYPES:
        errors.append(f"creature_type must be one of {CREATURE_TYPES}")
    if draft.get("size", "medium") not in SIZES:
        errors.append(f"size must be one of {SIZES}")
    if any(t in SIZES for t in tags):
        errors.append("a size is not a tag: give it as `size` (small, large, huge; medium is the default)")
    return tags, kind


TRAIT_KEYS = {"id", "name", "description", "on", "who", "within", "gives", "text"}
TRAIT_WHO_KEYS = {"side", "tags", "not_tags", "creature_type"}
TRAIT_ON = ("died", "down")
TRAIT_WITHIN_MAX = 30


def _check_traits(traits: object, errors: list) -> list:  # noqa: PLR0912  one check per field, as the schema's
    """build(): the sheet's `traits` (passive reactions to deaths and downs nearby), checked as the engine does."""
    if not isinstance(traits, list) or not all(isinstance(t, dict) for t in traits):
        errors.append("traits must be a list of objects")
        return []
    ids = [t.get("id") for t in traits]
    for i, t in enumerate(traits):
        w = f"traits[{i}]"
        if extra := sorted(set(t) - TRAIT_KEYS):
            errors.append(f"{w}: unknown keys {extra}")
        if not (isinstance(t.get("id"), str) and TAG.fullmatch(t["id"])):
            errors.append(f"{w}: id must be snake_case")
        elif ids.count(t["id"]) > 1:
            errors.append(f"{w}: duplicate trait id {t['id']!r}")
        for key in ("name", "description"):
            if not (isinstance(t.get(key), str) and t[key].strip()):
                errors.append(f"{w}: missing {key}")
        if t.get("on") not in TRAIT_ON:
            errors.append(f"{w}: on must be one of {TRAIT_ON}")
        who = t.get("who", {})
        if not isinstance(who, dict) or set(who) - TRAIT_WHO_KEYS:
            errors.append(f"{w}: who takes only {sorted(TRAIT_WHO_KEYS)}")
        elif who.get("side", "any") not in ("ally", "foe", "any"):
            errors.append(f"{w}: who.side must be ally, foe or any")
        elif who.get("creature_type", "humanoid") not in CREATURE_TYPES:
            errors.append(f"{w}: who.creature_type must be one of {CREATURE_TYPES}")
        within = t.get("within", 5)
        if type(within) is not int or not 1 <= within <= TRAIT_WITHIN_MAX:
            errors.append(f"{w}: within must be an integer from 1 to {TRAIT_WITHIN_MAX}")
        gives = t.get("gives")
        if not isinstance(gives, dict) or gives.get("cond") not in CONDITIONS:
            errors.append(f"{w}: gives.cond must be a condition ({', '.join(CONDITIONS)})")
        elif "turns" in gives and not (type(gives["turns"]) is int and gives["turns"] >= 1):
            errors.append(f"{w}: gives.turns must be an integer >= 1")
        if "text" in t and (not isinstance(t["text"], str) or any(ch.isdigit() for ch in t["text"])):
            errors.append(f"{w}: text must be words with no digits")
    return copy.deepcopy(traits)


def _starting_status(stats: dict, holding: dict | None) -> dict:
    """build()'s starting_status: full HP and stamina from END, holding `holding`."""
    max_hp = 18 + 2 * stats["END"]
    max_st = 10 + stats["END"]
    return {
        "hp": max_hp,
        "max_hp": max_hp,
        "stamina": max_st,
        "max_stamina": max_st,
        "conditions": {},
        "holding": holding,
        "low_hp_checked": False,
    }


def main(argv: list[str] | None = None) -> int:
    """Build the sheet from the draft file and write it; returns the exit code."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("draft")
    p.add_argument("--out-dir", default=".")
    args = p.parse_args(argv)
    draft = json.loads(Path(args.draft).read_text(encoding="utf-8"))
    char, errors, warnings = build(draft)
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        return 1
    path = Path(args.out_dir) / f"{slug(char['name'])}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(char, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"written {path} ({len(char['actions'])} peculiar actions, HP {char['starting_status']['max_hp']}, "
        f"stamina {char['starting_status']['max_stamina']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
