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

HERE = Path(__file__).resolve().parent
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
    "pinned",
    "guarding",
    "bracing",
    "bolstered",
    "slowed",  # speed x0.5
    "rooted",  # speed x0: no movement of their own
    "hastened",  # speed x1.5
    "unconscious",  # a knockout blow: works like a submission's pass_out (`turns` = how long they're out)
)
# down / wounded / compelled are states the engine applies (from HP, a `compel`); actions may require or forbid
# them (target_has, target_not, self_has, self_not) but never inflict them. `unconscious` and `compelled` may
# also be removed from the target (remove_target_conditions).
REQ_CONDITIONS = (*CONDITIONS, "down", "wounded", "compelled")
REMOVABLE_STATES = ("unconscious", "compelled")
SUBMISSION_KEYS = {"lock_at", "escape_penalty", "hold", "pass_out", "yield_check"}
HOLD_KEYS = {"stamina", "damage", "conditions"}
PASS_OUT_KEYS = {"at", "turns", "check", "dc"}
INTERRUPT_KEYS = {"range", "min_margin"}
COMPEL_KEYS = {"category", "actions", "target", "turns", "min_margin", "fallback", "resist", "broken_by_damage"}
OBJECT_TAGS = ("light", "heavy", "swingable", "throwable", "breakable", "sharp", "ranged")
ENV_TAGS = ("wall", "blinding")
ACTION_KEYS = {
    "id",
    "name",
    "description",
    "narration",
    "category",
    "target",
    "range",
    "cost",
    "attack",
    "defense",
    "to_hit",
    "auto",
    "damage",
    "damage_stat",
    "on_hit",
    "on_crit",
    "on_miss_self",
    "set_range",
    "self_conditions",
    "remove_self_conditions",
    "self_damage",
    "stamina_gain",
    "heal",
    "disarm",
    "requires",
    "allow_prone",
    "allow_pinned",
    "submission",
    "interrupt",
    "compel",
    "flee",
    "vs_clinchers",
    "remove_target_conditions",
    "picks_up",
    "held_damage",
    "held_after",
    "move",
    "push",
    "drag",
    "charge",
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
}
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
    """Check one peculiar action against the schema: errors block the sheet, warnings don't."""
    aid = a.get("id", "?")
    p = f"action '{aid}'"
    _check_fields(a, p, errors)
    tgt = a.get("target", "opponent")
    if tgt not in ("opponent", "self"):
        errors.append(f"{p}: target must be 'opponent' or 'self'")
    if not isinstance(a.get("cost", 0), int) or not 0 <= a.get("cost", 0) <= MAX_COST:
        errors.append(f"{p}: cost must be an int 0-6")
    _check_attack(a, p, tgt, errors)
    _check_disarm_heal(a, p, tgt, errors, warnings)
    if a.get("set_range") and a["set_range"] not in RANGES:
        errors.append(f"{p}: set_range must be one of {RANGES}")
    _check_conditions(a, p, errors)
    req = a.get("requires", {})
    _check_req_conditions(p, req, errors)
    _check_req_values(p, req, errors, warnings)
    _check_held(a, p, req, errors, warnings)
    check_submission(a, p, tgt, errors)
    check_compel(a, p, tgt, errors, warnings)
    _check_movers(a, p, tgt, req, errors)
    _check_interrupt(a, p, tgt, errors)
    _check_strength(a, p, tgt, warnings)


def _check_fields(a: dict, p: str, errors: list) -> None:
    """check_action(): unknown and missing fields, the narration, the id's and the category's form."""
    for k in set(a) - ACTION_KEYS:
        errors.append(f"{p}: unknown field '{k}'")
    for k in ("id", "name", "category"):
        if not a.get(k):
            errors.append(f"{p}: missing '{k}'")
    if "narration" in a and not (isinstance(a["narration"], str) and a["narration"].strip()):
        errors.append(f"{p}: narration must be a non-empty string")
    if a.get("id") and not re.fullmatch(r"[a-z][a-z0-9_]*", a["id"]):
        errors.append(f"{p}: id must be snake_case")
    if a.get("category") not in CATEGORIES:
        errors.append(f"{p}: category must be one of {CATEGORIES}")


def _check_attack(a: dict, p: str, tgt: str, errors: list) -> None:
    """check_action(): an opponent action's range and stats, to_hit, damage and damage_stat."""
    if tgt == "opponent":
        rng = a.get("range")
        if not rng or any(r not in RANGES for r in rng):
            errors.append(f"{p}: range must be a non-empty list of {RANGES}")
        if not a.get("auto") and (not stat_ok(a.get("attack")) or not stat_ok(a.get("defense"))):
            errors.append(f"{p}: needs attack and defense stats (e.g. 'STR' or 'STR|TEC')")
    if "to_hit" in a and not (isinstance(a["to_hit"], int) and -MAX_TO_HIT <= a["to_hit"] <= MAX_TO_HIT):
        errors.append(f"{p}: to_hit must be an int -3..3")
    if a.get("damage") and not DICE.match(str(a["damage"])):
        errors.append(f"{p}: damage must look like 1d6")
    if a.get("damage_stat") and a["damage_stat"] not in STATS:
        errors.append(f"{p}: damage_stat must be a stat")


def _check_disarm_heal(a: dict, p: str, tgt: str, errors: list, warnings: list) -> None:
    """check_action(): disarm and heal."""
    if a.get("disarm") and tgt != "opponent":
        errors.append(f"{p}: disarm needs target 'opponent'")
    if a.get("disarm") and not a.get("requires", {}).get("target_holding"):
        warnings.append(f"{p}: disarm should require target_holding (common 'disarm' needs TEC 5)")
    if a.get("heal"):
        if not DICE.match(str(a["heal"])):
            errors.append(f"{p}: heal must look like 1d4")
        elif avg(a["heal"]) > MAX_HEAL_AVG:
            warnings.append(f"{p}: heal {a['heal']} is more than a small amount (common 'help' is 1d4)")
        if tgt != "opponent":
            errors.append(
                f"{p}: heal works on the targeted character; use target 'opponent' (it can also target an ally)"
            )
        if not a.get("cost"):
            warnings.append(f"{p}: free healing; give it a stamina cost (common 'help' costs 2)")
        if a.get("damage"):
            warnings.append(f"{p}: heal together with damage is unusual")


def _check_conditions(a: dict, p: str, errors: list) -> None:
    """check_action(): the condition lists' entries and the conditions they (and a submission's hold) name."""
    conds = []
    for key in (
        "on_hit",
        "on_crit",
        "on_miss_self",
        "self_conditions",
        "remove_self_conditions",
        "remove_target_conditions",
    ):
        for c in a.get(key, []):
            name = c.get("cond") if isinstance(c, dict) else c
            if isinstance(c, dict) and (key.startswith("remove_") or set(c) - {"cond", "min_margin", "turns"}):
                errors.append(
                    f"{p}: {key} entries are 'cond' or {{'cond','min_margin','turns'}}"
                    + (" (remove lists take names only)" if key.startswith("remove_") else "")
                )
            if (
                isinstance(c, dict)
                and "turns" in c
                and (type(c["turns"]) is not int or not 1 <= c["turns"] <= MAX_TURNS)
            ):
                errors.append(f"{p}: {key}: turns must be an int 1-10")
            conds.append(name)
    if isinstance(a.get("submission"), dict):
        conds += (a["submission"].get("hold") or {}).get("conditions", [])
    for c in conds:
        if c not in CONDITIONS and not (c in REMOVABLE_STATES and c in a.get("remove_target_conditions", [])):
            errors.append(f"{p}: unknown condition '{c}' (allowed: {', '.join(CONDITIONS)})")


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


def _check_held(a: dict, p: str, req: dict, errors: list, warnings: list) -> None:
    """check_action(): held_after, held_damage, and a submission without a pin."""
    if a.get("held_after") not in (None, "break_if_breakable", "drop"):
        errors.append(f"{p}: held_after must be 'break_if_breakable' or 'drop'")
    if a.get("held_damage") and not req.get("holding_tag"):
        errors.append(f"{p}: held_damage needs requires.holding_tag")
    if a.get("submission") and not req.get("target_pinned_by_self"):
        warnings.append(f"{p}: submission without requiring a pin is very strong")


def _check_movers(a: dict, p: str, tgt: str, req: dict, errors: list) -> None:
    """check_action(): vs_clinchers and flee."""
    if a.get("vs_clinchers") and (
        tgt != "self" or not a.get("attack") or not a.get("defense") or not req.get("clinched")
    ):
        errors.append(f"{p}: vs_clinchers is a self action with attack, defense and requires.clinched")
    if a.get("flee") and (tgt != "opponent" or a.get("range") != ["apart"] or not req.get("not_in_reach")):
        errors.append(f"{p}: flee is an opponent action with range [apart] and requires.not_in_reach")


def _check_interrupt(a: dict, p: str, tgt: str, errors: list) -> None:
    """check_action(): interrupt."""
    if a.get("interrupt") is not None:
        ir = a["interrupt"]
        if tgt != "opponent" or not isinstance(ir, dict):
            errors.append(f"{p}: interrupt is an object on an opponent action")
        else:
            for k in set(ir) - INTERRUPT_KEYS:
                errors.append(f"{p}: unknown interrupt key '{k}'")
            if ir.get("range", "striking") not in RANGES:
                errors.append(f"{p}: interrupt.range must be one of {RANGES}")
            if not isinstance(ir.get("min_margin", 0), int):
                errors.append(f"{p}: interrupt.min_margin must be an int")


def _check_strength(a: dict, p: str, tgt: str, warnings: list) -> None:
    """check_action()'s balance heuristic: expected damage per stamina point."""
    if a.get("damage") and tgt == "opponent" and not a.get("heal"):
        eff = (avg(a["damage"]) + 1.5 * len(a.get("on_hit", [])) + a.get("to_hit", 0)) / max(1, a.get("cost", 0))
        if eff > STRONG_SCORE:
            warnings.append(f"{p}: looks strong for its cost (score {eff:.1f}; common strikes are 1.3-3.5)")


def check_compel(a: dict, p: str, tgt: str, errors: list, warnings: list) -> None:
    """`compel` makes the defender use a category (or listed action ids) on their next turns.

    `compel` makes the defender use a category (or listed action ids) on their next turns, see
    references/action_schema.md.
    """
    cp = a.get("compel")
    if cp is None:
        return None
    if tgt != "opponent" or not isinstance(cp, dict):
        return errors.append(f"{p}: compel is an object on an opponent action")
    for k in set(cp) - COMPEL_KEYS:
        errors.append(f"{p}: unknown compel key '{k}'")
    cats = cp.get("category", [])
    cats = [cats] if isinstance(cats, str) else cats
    if not cats and not cp.get("actions"):
        errors.append(f"{p}: compel needs a category and/or a list of action ids")
    for c in cats:
        if c not in CATEGORIES:
            errors.append(f"{p}: compel.category must be among {CATEGORIES}")
    if not all(isinstance(x, str) for x in cp.get("actions", [])):
        errors.append(f"{p}: compel.actions is a list of action ids")
    if cp.get("target", "free") not in ("free", "actor", "choose"):
        errors.append(f"{p}: compel.target must be free, actor or choose")
    turns = cp.get("turns", 1)
    if not isinstance(turns, int) or not 1 <= turns <= MAX_COMPEL_TURNS:
        errors.append(f"{p}: compel.turns must be an int 1-5")
    if not isinstance(cp.get("min_margin", 0), int):
        errors.append(f"{p}: compel.min_margin must be an int")
    if cp.get("fallback", "free") not in ("free", "skip"):
        errors.append(f"{p}: compel.fallback must be free or skip")
    _check_compel_resist(cp, p, errors)
    if not a.get("requires", {}).get("min_stat", {}).get("WIT"):
        warnings.append(f"{p}: compel usually needs requires.min_stat WIT (7+)")
    return None


def _check_compel_resist(cp: dict, p: str, errors: list) -> None:
    """check_compel(): resist and broken_by_damage."""
    res = cp.get("resist")
    if res is None:
        errors.append(f"{p}: compel needs a resist check {{'stat': 'NRV', 'dc': 8}}")
    elif (
        not isinstance(res, dict)
        or set(res) - {"stat", "dc"}
        or not stat_ok(res.get("stat", "NRV"))
        or not isinstance(res.get("dc", 8), int)
    ):
        errors.append(f"{p}: compel.resist is {{'stat': 'NRV', 'dc': 8}}")
    bd = cp.get("broken_by_damage")
    if bd is not None and (not isinstance(bd, int) or bd < 1):
        errors.append(f"{p}: compel.broken_by_damage must be an int >= 1")


def check_submission(a: dict, p: str, tgt: str, errors: list) -> None:
    """`submission` is true (a plain lock after 2 hits) or an object, see references/action_schema.md."""
    sub = a.get("submission")
    if sub is None or sub is True:
        return None
    if not isinstance(sub, dict) or tgt != "opponent":
        return errors.append(f"{p}: submission is true or an object on an opponent action")
    for k in set(sub) - SUBMISSION_KEYS:
        errors.append(f"{p}: unknown submission key '{k}'")
    lock = sub.get("lock_at", 2)
    if not isinstance(lock, int) or not 1 <= lock <= MAX_LOCK_AT:
        errors.append(f"{p}: submission.lock_at must be an int 1-5")
    if not isinstance(sub.get("escape_penalty", 0), int) or not 0 <= sub.get("escape_penalty", 0) <= MAX_ESCAPE_PENALTY:
        errors.append(f"{p}: submission.escape_penalty must be an int 0-6")
    hold = sub.get("hold") or {}
    for k in set(hold) - HOLD_KEYS:
        errors.append(f"{p}: unknown submission.hold key '{k}'")
    if hold.get("damage") and not DICE.match(str(hold["damage"])):
        errors.append(f"{p}: submission.hold.damage must look like 1d4")
    if not isinstance(hold.get("stamina", 0), int):
        errors.append(f"{p}: submission.hold.stamina must be an int")
    po = sub.get("pass_out")
    if po is not None:
        _check_pass_out(po, lock, p, errors)
    return None


def _check_pass_out(po: object, lock: int, p: str, errors: list) -> None:
    """check_submission(): pass_out."""
    if not isinstance(po, dict) or not isinstance(po.get("at"), int):
        return errors.append(f"{p}: submission.pass_out needs an int 'at'")
    for k in set(po) - PASS_OUT_KEYS:
        errors.append(f"{p}: unknown submission.pass_out key '{k}'")
    if po["at"] < lock:
        errors.append(f"{p}: submission.pass_out.at can't come before lock_at")
    if po.get("check", "END") not in STATS:
        errors.append(f"{p}: submission.pass_out.check must be a stat")
    if not isinstance(po.get("turns", 3), int) or po.get("turns", 3) < 1:
        errors.append(f"{p}: submission.pass_out.turns must be an int >= 1")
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
    status = _starting_status(stats, holding)
    if errors:
        return None, errors, warnings
    char = {
        "schema_version": 1,
        "name": name,
        "tier": tier,
        "style": style,
        "willing_to_yield": bool(draft.get("willing_to_yield", True)),
        **({"creature_type": kind} if kind != "humanoid" else {}),
        **({"tags": tags} if tags else {}),
        **({"side": draft["side"]} if draft.get("side") else {}),
        **({"lethality": draft["lethality"]} if draft.get("lethality") else {}),
        **({"ai_style": draft["ai_style"]} if draft.get("ai_style") else {}),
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
    actions = [copy.deepcopy(a) for a in draft.get("actions", [])]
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
    for k in set(holding) - {"name", "tags", "requires", "damage", "damage_stat", "range_mod", "bleeds"}:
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
    return tags, kind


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
        "range": {},
        "pinned_by": None,
        "submission_progress": 0,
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
