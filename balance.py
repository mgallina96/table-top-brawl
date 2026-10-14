#!/usr/bin/env python3
"""Balance reference and lint for actions, on top of resolve.py (stdlib only).

    python balance.py [--attacker N|SHEET] [--defender N|SHEET] [--category CAT] [--sheet SHEET ...] [-n N]

Prints every common action (plus the actions of the --sheet files) with its hit and crit chance, average damage
per use and per stamina point, against one matchup (default: every stat 5 on both sides), sorted by damage
per stamina within each category.

Numbers come from the engine itself: hit and crit chance are exact (all 100 pairs of d10s), everything else
is a fixed-seed Monte Carlo through resolve.resolve() on throwaway sheets, so a new mechanic shows up here
without touching this file. The scenario is built from the action's `requires` (range, conditions on either
side, a pin, a held object, scene tags, ...) so the action is legal; when it still isn't, the report says why.

These are single-use numbers: they undercount what an action sets up (a pin for a choke, a compulsion), so a
flag here means "look closer", not "nerf this".

Library: analyze(a, attacker, defender), hit_grid(a), peers(a, pool, attacker, defender), lint(a, ...).
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import random
import re
import sys
from pathlib import Path

import resolve as R

HERE = Path(__file__).resolve().parent
BUILDER_PATH = HERE / ".claude" / "skills" / "brawl-character" / "scripts" / "build_character.py"
SIMS = 2000  # Monte Carlo runs per analysis
PEER_SIMS = 600

# every action field resolve.py interprets, plus prose (same lists as tests/test_data.py)
ACTION_FIELDS = {
    "id", "name", "description", "narration", "category", "target", "range", "cost", "attack", "defense",
    "to_hit", "auto", "damage", "damage_stat", "on_hit", "on_crit", "on_miss_self", "self_conditions",
    "remove_self_conditions", "set_range", "requires", "allow_prone", "allow_pinned", "picks_up",
    "held_damage", "held_after", "submission", "stamina_gain", "heal", "disarm", "self_damage",
    "remove_target_conditions", "interrupt", "compel", "flee", "vs_clinchers",
}
REQUIRES_FIELDS = {
    "min_stat", "self_has", "self_not", "target_has", "target_has_any", "target_not", "env_tag",
    "holding_tag", "not_holding", "not_clinched", "target_pinned_by_self", "target_holding",
    "target_pins_someone", "not_in_reach", "self_type", "target_type", "clinched",
    "self_tags", "self_tags_any", "target_tags", "target_tags_any",
}
SUBMISSION_FIELDS = {"lock_at", "escape_penalty", "hold", "pass_out", "yield_check"}
HOLD_FIELDS = {"stamina", "damage", "conditions"}
PASS_OUT_FIELDS = {"at", "turns", "check", "dc"}
INTERRUPT_FIELDS = {"range", "min_margin"}
COMPEL_FIELDS = {"category", "actions", "target", "turns", "min_margin", "fallback", "resist", "broken_by_damage"}
CATEGORIES = ("strike", "grapple", "movement", "defense", "dirty", "improvised", "recovery")
DICE = re.compile(r"^\d*d\d+$")
OP_FACTOR = 1.25  # damage per stamina this far above the best common peer gets flagged


# --------------------------------------------------------------------------- lint


def stat_ok(spec) -> bool:
    return isinstance(spec, str) and bool(spec) and all(p in R.STATS for p in spec.split("|"))


def dice_ok(spec) -> bool:
    return isinstance(spec, str) and bool(DICE.match(spec.lower())) and int(spec.lower().split("d")[1]) >= 1


def engine_errors(a: dict) -> list[str]:
    """What would make the engine refuse or crash on this action (the rules tests/test_data.py enforces on the
    shipped data). Anything here blocks a save."""
    e = []
    if not isinstance(a.get("id"), str) or not re.fullmatch(r"[a-z0-9_]+", a.get("id") or ""):
        e.append("id must be snake_case (a-z, 0-9, _)")
    for k in ("name", "category"):
        if not isinstance(a.get(k), str) or not a[k].strip():
            e.append(f"missing {k}")
    if unknown := sorted(set(a) - ACTION_FIELDS - {"source"}):
        e.append(f"unknown fields {unknown}")
    if err := R.check_action_conditions(a):
        e.append(err)
    target = a.get("target")
    if target not in ("self", "opponent"):
        e.append("target must be self or opponent")
        target = "opponent"  # the engine's default, for the checks below
    req = a.get("requires", {})
    if not isinstance(req, dict):
        return e + ["requires must be an object"]
    if unknown := sorted(set(req) - REQUIRES_FIELDS):
        e.append(f"unknown requires keys {unknown}")
    for r in a.get("range", []):
        if r not in R.RANGES:
            e.append(f"range: unknown {r!r}")
    if a.get("set_range") and a["set_range"] not in R.RANGES:
        e.append(f"set_range must be one of {', '.join(R.RANGES)}")
    for k in ("attack", "defense"):
        if k in a and not stat_ok(a[k]):
            e.append(f"{k} must be a stat or 'A|B'")
    if a.get("damage_stat") and a["damage_stat"] not in R.STATS:
        e.append("damage_stat must be a single stat")
    for k in ("damage", "heal"):
        if a.get(k) and not dice_ok(a[k]):
            e.append(f"{k} must look like 1d6")
    if target == "opponent" and not a.get("auto") and not (a.get("attack") and a.get("defense")):
        e.append("a rolled opponent action needs attack and defense")
    if type(a.get("cost", 0)) is not int or a.get("cost", 0) < 0:
        e.append("cost must be an integer >= 0")
    for k in ("to_hit", "self_damage", "stamina_gain"):
        if k in a and type(a[k]) is not int:
            e.append(f"{k} must be an integer")
    for k, v in req.get("min_stat", {}).items():
        if k not in R.STATS or type(v) is not int:
            e.append("requires.min_stat maps stats to integers")
    for k in ("self_type", "target_type"):
        types = req.get(k)
        if types is not None and (not isinstance(types, list) or not types or set(types) - set(R.CREATURE_TYPES)):
            e.append(f"requires.{k} is a non-empty list of {', '.join(R.CREATURE_TYPES)}")
    for k in ("self_has", "self_not", "target_has", "target_not"):
        for c in req.get(k, []):
            if c not in R.CONDITIONS:
                e.append(f"requires.{k}: unknown condition {c!r}")
    for g in req.get("target_has_any", []):
        for c in [g] if isinstance(g, str) else g:
            if c not in R.CONDITIONS:
                e.append(f"requires.target_has_any: unknown condition {c!r}")
    if a.get("held_after") not in (None, "break_if_breakable", "drop"):
        e.append("held_after must be break_if_breakable or drop")
    e += submission_errors(a, target) + compel_errors(a, target)
    if a.get("vs_clinchers") and not (target == "self" and a.get("attack") and a.get("defense") and req.get("clinched")):
        e.append("vs_clinchers is a self action with attack, defense and requires.clinched")
    if a.get("flee") and not (target == "opponent" and a.get("range") == ["apart"] and req.get("not_in_reach")):
        e.append("flee is an opponent action with range [apart] and requires.not_in_reach")
    if "interrupt" in a:
        ir = a["interrupt"]
        if target != "opponent" or not isinstance(ir, dict):
            e.append("interrupt is an object on an opponent action")
        else:
            if unknown := sorted(set(ir) - INTERRUPT_FIELDS):
                e.append(f"unknown interrupt keys {unknown}")
            if ir.get("range", "striking") not in R.RANGES:
                e.append("interrupt.range must be apart, striking or clinch")
    return e


def submission_errors(a: dict, target: str) -> list[str]:
    sub = a.get("submission")
    if sub is None or sub is True:
        return []
    if not isinstance(sub, dict) or target != "opponent":
        return ["submission is true or an object, on an opponent action"]
    e = []
    if unknown := sorted(set(sub) - SUBMISSION_FIELDS):
        e.append(f"unknown submission keys {unknown}")
    if type(sub.get("lock_at", 2)) is not int or sub.get("lock_at", 2) < 1:
        e.append("submission.lock_at must be an integer >= 1")
    if type(sub.get("escape_penalty", 0)) is not int:
        e.append("submission.escape_penalty must be an integer")
    hold = sub.get("hold") or {}
    if unknown := sorted(set(hold) - HOLD_FIELDS):
        e.append(f"unknown submission.hold keys {unknown}")
    if hold.get("damage") and not dice_ok(hold["damage"]):
        e.append("submission.hold.damage must look like 1d4")
    po = sub.get("pass_out")
    if po is not None:
        if not isinstance(po, dict) or type(po.get("at")) is not int:
            return e + ["submission.pass_out needs an integer 'at'"]
        if unknown := sorted(set(po) - PASS_OUT_FIELDS):
            e.append(f"unknown submission.pass_out keys {unknown}")
        if po["at"] < sub.get("lock_at", 2):
            e.append("submission.pass_out.at can't come before lock_at")
        if po.get("check", "END") not in R.STATS:
            e.append("submission.pass_out.check must be a stat")
        if type(po.get("turns", 3)) is not int or po.get("turns", 3) < 1:
            e.append("submission.pass_out.turns must be an integer >= 1")
    return e


def compel_errors(a: dict, target: str) -> list[str]:
    cp = a.get("compel")
    if cp is None:
        return []
    if not isinstance(cp, dict) or target != "opponent":
        return ["compel is an object on an opponent action"]
    e = []
    if unknown := sorted(set(cp) - COMPEL_FIELDS):
        e.append(f"unknown compel keys {unknown}")
    spec = R.compel_spec(a)
    if not spec["category"] and not spec["actions"]:
        e.append("compel needs a category and/or action ids")
    if set(spec["category"]) - set(CATEGORIES):
        e.append(f"compel.category must be among {', '.join(CATEGORIES)}")
    if spec["target"] not in R.COMPEL_TARGETS:
        e.append(f"compel.target must be {', '.join(R.COMPEL_TARGETS)}")
    if spec["fallback"] not in R.COMPEL_FALLBACKS:
        e.append(f"compel.fallback must be {' or '.join(R.COMPEL_FALLBACKS)}")
    if type(spec["turns"]) is not int or spec["turns"] < 1:
        e.append("compel.turns must be an integer >= 1")
    if type(spec["min_margin"]) is not int:
        e.append("compel.min_margin must be an integer")
    res = cp.get("resist")
    if not isinstance(res, dict) or set(res) - {"stat", "dc"}:
        e.append("compel needs a resist check {stat, dc}")
    elif not stat_ok(res.get("stat", "NRV")) or type(res.get("dc", 8)) is not int:
        e.append("compel.resist is {stat, dc}")
    bd = spec["broken_by_damage"]
    if bd is not None and (type(bd) is not int or bd < 1):
        e.append("compel.broken_by_damage must be an integer >= 1")
    return e


_BUILDER = None


def builder():
    """The brawl-character skill's build_character module (its check_action holds the guidelines for new
    actions), or None when the skill isn't there."""
    global _BUILDER
    if _BUILDER is None:
        if not BUILDER_PATH.exists():
            _BUILDER = False
        else:
            spec = importlib.util.spec_from_file_location("build_character", BUILDER_PATH)
            _BUILDER = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_BUILDER)
    return _BUILDER or None


def lint(a: dict, siblings=(), common=(), scope: str = "common", kind: str = "humanoid",
         known_tags=None) -> tuple[list[str], list[str]]:
    """(errors, warnings) for action `a`. Errors break the engine or the data tests (tests/test_data.py) and block
    a save; warnings are the character builder's guidelines (shipped data breaks some on purpose) and scope
    checks. `siblings` are the other actions sharing the id space (every common action, or the owner's own);
    `common` is the common pool, which a sheet or creature action with the same id silently replaces; `scope`
    is common, creature or sheet, and `kind` the creature type of a creature template. `known_tags` (the tags
    the fighters and creatures carry) turns a required tag nobody has into a warning: probably a typo."""
    errors = engine_errors(a)
    if any(s.get("id") == a.get("id") for s in siblings):
        errors.append(f"duplicate id {a.get('id')!r}")
    self_type = a.get("requires", {}).get("self_type") if isinstance(a.get("requires"), dict) else None
    if scope == "common" and self_type and "humanoid" not in self_type:
        errors.append("a common action must be open to humanoids (requires.self_type)")
    if scope == "creature":
        if not isinstance(a.get("description"), str) or not a["description"].strip():
            errors.append("a creature's action needs a description")
        if self_type and kind not in self_type:
            errors.append(f"requires.self_type excludes this creature's own type ({kind})")
    warnings = []
    unrolled = [("on_miss_self", a.get("on_miss_self"))]  # where resolve() applies entries without a margin
    if a.get("target", "opponent") == "self" and not a.get("vs_clinchers"):
        unrolled.append(("self_conditions", a.get("self_conditions")))
    if isinstance(a.get("submission"), dict):
        unrolled.append(("submission.hold.conditions", (a["submission"].get("hold") or {}).get("conditions")))
    for key, entries in unrolled:
        if isinstance(entries, list) and any(isinstance(e, dict) and e.get("min_margin") for e in entries):
            warnings.append(f"{key}: min_margin has no effect there (nothing is rolled), the condition always applies")
    req = a.get("requires") if isinstance(a.get("requires"), dict) else {}
    if known_tags is not None and not errors:
        asked = [t for who in ("self", "target") for t in req.get(f"{who}_tags", [])]
        asked += [t for who in ("self", "target") for g in R.tag_groups(req.get(f"{who}_tags_any", [])) for t in g]
        if unknown := sorted(set(asked) - set(known_tags)):
            warnings.append(f"no fighter or creature is tagged {', '.join(unknown)}")
    shadowed = next((c for c in common if c.get("id") == a.get("id")), None)
    if scope != "common" and shadowed is not None:
        usable = kind in shadowed.get("requires", {}).get("self_type", R.CREATURE_TYPES)
        if scope == "creature" and usable:
            errors.append(f"replaces the common action {a['id']!r}, which a {kind} already has: pick another id")
        else:
            warnings.append(f"replaces the common action {a['id']!r} for this character")
    if b := builder():
        errs, warns = [], []
        try:
            b.check_action({k: v for k, v in a.items() if k != "source"}, errs, warns)
        except Exception as ex:  # malformed shapes the engine check already reported
            errs.append(f"(builder check crashed: {ex})")
        prefix = re.compile(r"^action '[^']*': ")
        warnings += [prefix.sub("", m) for m in errs + warns if prefix.sub("", m) not in " ".join(errors)]
    return errors, warnings


STATUS_KEYS = {"hp", "max_hp", "stamina", "max_stamina", "conditions", "range", "holding", "pinned_by",
               "submission_progress", "low_hp_checked"}
TIERS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}  # the builder's stat budgets
STYLES = ("brawler", "grappler", "dodger", "trickster", "tank")
MAX_OWN_ACTIONS = 5


def derived(stats: dict) -> dict:
    """What the character builder derives from the stats: HP, stamina and the initiative formula."""
    end = stats.get("END", 0) if isinstance(stats.get("END"), int) else 0
    agi = stats.get("AGI", 0) if isinstance(stats.get("AGI"), int) else 0
    wit = stats.get("WIT", 0) if isinstance(stats.get("WIT"), int) else 0
    return {"hp": 18 + 2 * end, "stamina": 10 + end, "initiative": (2 * agi + wit) // 3}


def stats_errors(stats) -> list[str]:
    if not isinstance(stats, dict):
        return ["stats must be an object"]
    e = []
    for k in R.STATS:
        v = stats.get(k)
        if type(v) is not int or not R.STAT_MIN <= v <= R.STAT_MAX:
            e.append(f"stat {k} must be an integer {R.STAT_MIN}-{R.STAT_MAX}")
    if extra := sorted(set(stats) - set(R.STATS)):
        e.append(f"unknown stats {extra}")
    return e


def own_action_errors(c: dict) -> list[str]:
    ids = [a.get("id") for a in c.get("actions", [])]
    dup = sorted({i for i in ids if ids.count(i) > 1 and isinstance(i, str)})
    return [f"duplicate action id {d!r}" for d in dup]


def lint_sheet(c: dict, other_names=()) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a fighter sheet. Errors: what R.load and tests/test_data.py reject. Warnings: the
    character builder's guidelines (tier budget, stats 1-10, reasons, initiative, HP from END, own actions) and
    a name another sheet already uses (a fight refuses two fighters with the same name)."""
    e, w = [], []
    if not isinstance(c.get("name"), str) or not c["name"].strip():
        e.append("needs a name")
    e += stats_errors(c.get("stats"))
    if R.creature_type(c) not in R.CREATURE_TYPES:
        e.append(f"creature_type must be one of {', '.join(R.CREATURE_TYPES)}")
    if not isinstance(c.get("actions"), list):
        e.append("actions must be a list")
    e += own_action_errors(c)
    if "initiative" in c and type(c["initiative"]) is not int:
        e.append("initiative must be an integer")
    if "willing_to_yield" in c and not isinstance(c["willing_to_yield"], bool):
        e.append("willing_to_yield must be true or false")
    if err := R.tags_error(c.get("tags", [])):
        e.append(err)
    if err := R.side_error(c):
        e.append(err)
    for key in ("starting_status", "current_status"):
        s = c.get(key)
        if not isinstance(s, dict) or STATUS_KEYS - set(s):
            e.append(f"{key} must have {', '.join(sorted(STATUS_KEYS))}")
            continue
        if not 0 <= s["stamina"] <= s["max_stamina"]:
            e.append(f"{key}: stamina must be between 0 and max_stamina")
        if s["hp"] > s["max_hp"]:
            e.append(f"{key}: hp above max_hp")
        if set(s["conditions"]) - set(R.CONDITIONS):
            e.append(f"{key}: unknown conditions {sorted(set(s['conditions']) - set(R.CONDITIONS))}")
        if s.get("holding") is not None and (err := R.check_object(s["holding"])):
            e.append(f"{key}.holding: {err}")
    start = c.get("starting_status")
    if isinstance(start, dict) and not e:
        if start["hp"] != start["max_hp"] or start["conditions"]:
            e.append("starting_status must be fresh (full HP, no conditions)")
    if e:
        return e, w
    stats = c["stats"]
    if c.get("name") in other_names:
        w.append(f"another sheet is also called {c['name']!r}: they can't be in the same fight")
    if c.get("tier") not in TIERS:
        w.append(f"tier should be one of {', '.join(TIERS)}")
    elif sum(stats.values()) != TIERS[c["tier"]]:
        w.append(f"stats sum {sum(stats.values())}, the {c['tier']} budget is {TIERS[c['tier']]}")
    if c.get("style") not in STYLES:
        w.append(f"style should be one of {', '.join(STYLES)}")
    if any(not 1 <= v <= 10 for v in stats.values()):
        w.append("the builder keeps stats within 1-10")
    reasons = c.get("reasons") if isinstance(c.get("reasons"), dict) else {}
    if missing := [k for k in R.STATS if not reasons.get(k)]:
        w.append(f"no reason given for {', '.join(missing)}")
    d = derived(stats)
    if start["max_hp"] != d["hp"] or start["max_stamina"] != d["stamina"]:
        w.append(f"HP/stamina {start['max_hp']}/{start['max_stamina']}, the builder gives {d['hp']}/{d['stamina']} "
                 "from END")
    adj = R.initiative_of(c) - d["initiative"]
    if not -2 <= adj <= 2:
        w.append(f"initiative {R.initiative_of(c)} is {adj:+d} from the formula ({d['initiative']}); the builder "
                 "allows -2..+2")
    elif adj and not c.get("initiative_reason"):
        w.append("initiative differs from the formula without an initiative_reason")
    n = len(c.get("actions", []))
    if n > MAX_OWN_ACTIONS:
        w.append(f"{n} own actions; the builder keeps it to {MAX_OWN_ACTIONS} or fewer")
    if not n:
        w.append("no own actions: only the common pool")
    return e, w


def lint_creature(t: dict, other_ids=()) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a creature template: R.check_creature (what loading the folder rejects), a
    duplicate id, and missing prose."""
    e, w = [], []
    probe = {k: v for k, v in t.items() if k != "actions"}
    if err := R.check_creature(dict(probe, actions=[])):
        e.append(err)
    e += own_action_errors(t)
    if t.get("id") in other_ids:
        e.append(f"another creature already has the id {t['id']!r}")
    if not e:
        if not t.get("description"):
            w.append("no description")
        if any(not 1 <= v <= 10 for v in t["stats"].values()):
            w.append("stats outside 1-10")
    return e, w


def builder_score(a: dict) -> float | None:
    """The builder's heuristic: (average damage + 1.5 x on_hit conditions + to_hit) / cost. Common strikes are
    1.3-3.5, the builder warns above 4.5."""
    if not a.get("damage") or a.get("target", "opponent") != "opponent" or not dice_ok(a["damage"]):
        return None
    n, s = a["damage"].lower().split("d")
    avg = int(n or 1) * (int(s) + 1) / 2
    return (avg + 1.5 * len(a.get("on_hit", [])) + a.get("to_hit", 0)) / max(1, a.get("cost", 0))


# --------------------------------------------------------------------------- matchups


def baseline(level: int = 5, name: str = "Baseline", kind: str = "humanoid") -> dict:
    """A sheet with every stat at `level` (HP and stamina like the character builder)."""
    tpl = {"id": "baseline", "name": name, "creature_type": kind, "stats": dict.fromkeys(R.STATS, level)}
    return R.creature_sheet(tpl, name)


def fighter(sheet: dict, name: str | None = None) -> dict:
    """A clean copy of a sheet for simulations: fresh status, no prose, no own actions."""
    c = {
        "name": name or sheet["name"],
        "creature_type": R.creature_type(sheet),
        "willing_to_yield": sheet.get("willing_to_yield", True),
        "stats": dict(sheet["stats"]),
        "actions": [],
        "starting_status": copy.deepcopy(sheet["starting_status"]),
        "current_status": copy.deepcopy(sheet["starting_status"]),
    }
    c["current_status"]["range"] = {}
    return c


def give(c: dict, cond: str, by: dict | None = None):
    """Put `c` in condition `cond` for a scenario (engine states included)."""
    s = R.st(c)
    if cond == "down":
        s["hp"] = 0
        s["conditions"]["down"] = None
    elif cond == "wounded":
        s["knockdowns"] = s.get("knockdowns", 0) + 1
        s["conditions"]["wounded"] = None
    elif cond == "bleeding":
        s["conditions"]["bleeding"] = [3]
    elif cond == "compelled":
        s["conditions"]["compelled"] = 2
        s["compelled"] = {"by": None, "name": "compelled", "category": list(CATEGORIES), "actions": [],
                          "target": None, "fallback": "free", "resist": {"stat": "NRV", "dc": 8}}
    elif cond == "pinned" and by is not None:
        R.set_range(c, by, "clinch")
        s["pinned_by"] = by["name"]
        s["conditions"]["pinned"] = None
    else:
        s["conditions"][cond] = R.CONDITIONS[cond][2]


def object_with(tag: str) -> dict:
    o = next((o for o in R.common_objects() if tag in o.get("tags", [])), None)
    return copy.deepcopy(o) if o else {"name": f"{tag} object", "tags": [tag]}


def scenario(a: dict, attacker: dict, defender: dict) -> dict:
    """Throwaway sheets set up so `a` is legal: {actor, target, others, env, obj, compel_target, notes}."""
    actor, target = fighter(attacker, "Attacker"), fighter(defender, "Defender")
    third = fighter(defender, "Bystander")
    notes = []
    req = a.get("requires", {})
    for k, v in req.get("min_stat", {}).items():
        if k in actor["stats"] and actor["stats"][k] < v:
            actor["stats"][k] = v
            notes.append(f"attacker {k} raised to {v} (min_stat)")
    if self_type := req.get("self_type"):
        if R.creature_type(actor) not in self_type:
            actor["creature_type"] = self_type[0]
            notes.append(f"attacker treated as {self_type[0]}")
    for who, c in (("self", actor), ("target", target)):
        wanted = list(req.get(f"{who}_tags", [])) + (R.tag_groups(req.get(f"{who}_tags_any", [])) or [[]])[0]
        if new := [t for t in wanted if t not in R.tags(c)]:
            c["tags"] = sorted(R.tags(c) | set(new))
            notes.append(f"{'attacker' if who == 'self' else 'defender'} tagged {', '.join(new)}")
    if target_type := req.get("target_type"):
        if R.creature_type(target) not in target_type:
            target["creature_type"] = target_type[0]
            notes.append(f"defender treated as {target_type[0]}")
    s = R.st(actor)
    s["stamina"] = s["max_stamina"] = max(s["max_stamina"], a.get("cost", 0))
    self_target = a.get("target", "opponent") == "self"
    ranges = a.get("range") or list(R.RANGES)
    r = "apart" if req.get("not_in_reach") else ranges[0]
    if req.get("clinched") or a.get("vs_clinchers") or req.get("target_pinned_by_self"):
        r = "clinch"
    if not self_target or r == "clinch":
        R.set_range(actor, target, r)
    if r != "apart":
        notes.append(f"at {r} range")
    for c in req.get("self_has", []):
        give(actor, c, target)
        notes.append(f"attacker is {c}")
    groups = [[g] if isinstance(g, str) else g for g in req.get("target_has_any", [])]
    for c in req.get("target_has", []) + (groups[0] if groups else []):
        give(target, c, actor)
        notes.append(f"defender is {c}")
    if req.get("target_pinned_by_self"):
        give(target, "pinned", actor)
        notes.append("defender is pinned by the attacker")
    env = set()
    if req.get("env_tag"):
        env.add(req["env_tag"])
        notes.append(f"scene has {req['env_tag']}")
    if req.get("holding_tag"):
        s["holding"] = object_with(req["holding_tag"])
        notes.append(f"attacker holds {s['holding']['name']}")
    elif req.get("not_holding"):
        s["holding"] = None
    if req.get("target_holding"):
        R.st(target)["holding"] = object_with("light")
        notes.append(f"defender holds {R.st(target)['holding']['name']}")
    if req.get("target_pins_someone") or a.get("interrupt") is not None:
        give(third, "pinned", target)
        notes.append("defender is pinning a bystander")
    obj = None
    if a.get("picks_up"):
        obj = object_with("light")
        notes.append(f"picks up {obj['name']}")
    spec = R.compel_spec(a)
    compel_target = third if spec and spec["target"] == "choose" else None
    return {"actor": actor, "target": None if self_target else target, "defender": target, "others": [third],
            "env": env, "obj": obj, "compel_target": compel_target, "notes": notes}


def margins(atk: int, dfn: int) -> list[int]:
    """Every attack margin for d10 + atk vs d10 + dfn (100 equally likely pairs)."""
    return [x + atk - (y + dfn) for x in range(1, 11) for y in range(1, 11)]


def roll_bonuses(a: dict, sc: dict, vs: dict | None = None) -> tuple[int, int]:
    """The fixed parts of attack and defense for `a` in scenario `sc`, as resolve() adds them (after the start
    of the turn and the cost)."""
    actor = copy.deepcopy(sc["actor"])
    target = vs or sc["defender"]
    R.start_turn(actor)
    R.st(actor)["stamina"] -= a.get("cost", 0)
    atk = R.stat(actor, a["attack"]) + a.get("to_hit", 0) + R.mods(actor)[0] - R.escape_penalty(actor, a)
    wep = R.st(actor).get("holding")
    if a.get("held_damage") and wep and "ranged" in wep.get("tags", []):
        atk += wep.get("range_mod", {}).get(R.get_range(actor, target), 0)
    dfn = R.stat(target, a["defense"]) + R.mods(target)[1]
    if R.has(target, "cornered") and "AGI" in a["defense"].split("|"):
        dfn -= 2
    return atk, dfn


def odds(atk: int, dfn: int) -> tuple[float, float]:
    ms = margins(atk, dfn)
    return sum(m > 0 for m in ms) / 100, sum(m >= 5 for m in ms) / 100


def rolls(a: dict) -> bool:
    if a.get("target", "opponent") == "self":
        return bool(a.get("vs_clinchers"))
    return not a.get("auto")


def simulate(a: dict, sc: dict, n: int, seed: int = 0) -> dict:
    """Run resolve() n times on copies of the scenario; tallies of what happened."""
    rng = random.Random(seed)
    pool = list(R.POOL)
    t = {"hits": 0, "crits": 0, "damage": [], "healed": 0.0, "stamina": 0.0, "target_conds": {}, "self_conds": {},
         "flags": {}}
    try:
        for _ in range(n):
            actor, defender, others = copy.deepcopy((sc["actor"], sc["defender"], sc["others"]))
            target = defender if sc["target"] is not None else None
            ct = others[0] if sc["compel_target"] is not None else None
            R.POOL[:] = []
            obj = copy.deepcopy(sc["obj"])
            if obj is not None:
                R.POOL.append(obj)
            ev = R.resolve(actor, a, target, obj, rng, [actor, defender] + others, ct)
            t["hits"] += ev["result"] in ("hit", "crit", "auto")
            t["crits"] += ev["result"] == "crit"
            t["damage"].append(ev["damage"])
            t["healed"] += ev.get("healed", 0)
            t["stamina"] += ev.get("stamina_gained", 0)
            for c in ev["target_conditions"]:
                t["target_conds"][c] = t["target_conds"].get(c, 0) + 1
            for c in ev["actor_conditions"]:
                t["self_conds"][c] = t["self_conds"].get(c, 0) + 1
            for f in ev["flags"]:
                if ":" in f:
                    who, tag = f.split(":", 1)
                    key = f"{'attacker' if who == 'Attacker' else 'defender' if who == 'Defender' else who.lower()} {tag}"
                    t["flags"][key] = t["flags"].get(key, 0) + 1
                elif f == "knockdown":
                    t["flags"]["knockdown"] = t["flags"].get("knockdown", 0) + 1
    finally:
        R.POOL[:] = pool
    return t


def analyze(a: dict, attacker: dict | None = None, defender: dict | None = None, n: int | None = None,
            seed: int = 0) -> dict:
    """What one use of `a` does on average, attacker vs defender (default: every stat 5). Keys: blocked (why
    it can't be simulated, or None), notes (scenario assumptions), rolled, hit, crit (exact), avg_damage
    (per use), avg_damage_on_hit, per_stamina, down (chance the defender goes down), uses_to_down,
    target_conditions / self_conditions / flags ({name: chance}), avg_healed, avg_stamina_gained,
    builder_score, plus submission (uses_to_lock) and compel (chance, expected_turns) when relevant."""
    n = n or SIMS
    attacker = attacker or baseline()
    defender = defender or baseline()
    out = {"blocked": None, "notes": [], "builder_score": builder_score(a)}
    if engine_errors(a):
        out["blocked"] = "fix the errors first"
        return out
    sc = scenario(a, attacker, defender)
    out["notes"] = sc["notes"]
    why = R.why_not(a, sc["actor"], sc["target"], sc["env"], sc["obj"], [sc["actor"], sc["defender"]] + sc["others"],
                    sc["compel_target"])
    if why:
        out["blocked"] = why
        return out
    out["rolled"] = rolls(a)
    if out["rolled"]:
        atk, dfn = roll_bonuses(a, sc)
        out["hit"], out["crit"] = odds(atk, dfn)
    try:
        t = simulate(a, sc, n, seed)
    except Exception as ex:  # an action shape the engine can't run
        out["blocked"] = f"the engine failed: {type(ex).__name__}: {ex}"
        return out
    if not out["rolled"]:
        out["hit"], out["crit"] = t["hits"] / n, 0.0
    dmg = t["damage"]
    hits = sum(d > 0 for d in dmg)
    out["avg_damage"] = sum(dmg) / n
    out["avg_damage_on_hit"] = sum(dmg) / hits if hits else 0.0
    out["max_damage"] = max(dmg) if dmg else 0
    cost = a.get("cost", 0)
    out["per_stamina"] = out["avg_damage"] / cost if cost else None
    hp = R.st(sc["defender"])["hp"]
    out["uses_to_down"] = hp / out["avg_damage"] if out["avg_damage"] and hp > 0 else None
    out["target_conditions"] = {k: v / n for k, v in t["target_conds"].items()}
    out["self_conditions"] = {k: v / n for k, v in t["self_conds"].items()}
    out["flags"] = {k: v / n for k, v in t["flags"].items()}
    out["down"] = out["flags"].get("defender down", 0.0)
    out["avg_healed"] = t["healed"] / n
    out["avg_stamina_gained"] = t["stamina"] / n
    sub = R.submission_spec(a)
    if sub and out["hit"]:
        out["submission"] = {"lock_at": sub["lock_at"], "uses_to_lock": sub["lock_at"] / out["hit"]}
    spec = R.compel_spec(a)
    if spec:
        lands = out["flags"].get("defender compelled", 0.0)
        res = spec["resist"]
        p_resist = sum(d + R.stat(sc["defender"], res.get("stat", "NRV")) >= res.get("dc", 8) for d in range(1, 11)) / 10
        turns = sum((1 - p_resist) ** k for k in range(max(1, spec["turns"])))
        out["compel"] = {"chance": lands, "resist": p_resist, "expected_turns": turns}
    return out


def hit_grid(a: dict, levels=(3, 5, 7)) -> list[list[float]] | None:
    """Exact hit chance with every stat at level i (attacker, rows) vs level j (defender, columns), in the
    action's scenario. None for actions that don't roll or can't be set up."""
    if not rolls(a) or engine_errors(a):
        return None
    grid = []
    for la in levels:
        row = []
        for ld in levels:
            sc = scenario(a, baseline(la), baseline(ld))
            if a.get("requires", {}).get("min_stat"):  # the gate applies to the row's stats, not a raised copy
                if any(la < v for v in a["requires"]["min_stat"].values()):
                    row.append(None)
                    continue
            row.append(odds(*roll_bonuses(a, sc))[0])
        grid.append(row)
    return grid


def peers(a: dict, pool, attacker: dict | None = None, defender: dict | None = None, n: int | None = None) -> list:
    """(action, analysis) for the actions of `pool` in the same category and with the same kind of target,
    `a` excluded, best damage per stamina first."""
    same = [
        p for p in pool
        if p.get("id") != a.get("id") and p.get("category") == a.get("category")
        and p.get("target", "opponent") == a.get("target", "opponent")
    ]
    out = [(p, analyze(p, attacker, defender, n or PEER_SIMS)) for p in same]
    return sorted(out, key=lambda pa: -(pa[1].get("per_stamina") or pa[1].get("avg_damage") or 0))


def main_effect(rep: dict) -> str:
    """The likeliest thing besides damage a use does to the defender (a condition or a flag), e.g. "prone 28%"."""
    if rep.get("avg_healed"):
        return f"heals {rep['avg_healed']:.1f}"
    effects = dict(rep.get("target_conditions", {}))
    effects.update({k.removeprefix("defender "): v for k, v in rep.get("flags", {}).items()
                    if k.startswith("defender ") and k != "defender down"})
    if not effects:
        return ""
    k = max(effects, key=effects.get)
    return f"{k} {effects[k]:.0%}"


def verdicts(a: dict, rep: dict, peer_list) -> list[str]:
    """Plain warnings about a report: things worth a closer look, not rules."""
    out = []
    if rep.get("blocked"):
        return out
    score = rep.get("builder_score")
    if score is not None and score > 4.5:
        out.append(f"builder score {score:.1f} is above 4.5 (common strikes 1.3-3.5)")
    if rep.get("rolled") and rep.get("hit", 0) >= 0.85 and rep.get("avg_damage", 0) > 0:
        out.append(f"hits {rep['hit']:.0%} of the time at even stats")
    if a.get("cost", 0) == 0 and rep.get("avg_damage", 0) > 0:
        out.append("free damage: cost 0")
    ps = rep.get("per_stamina")
    best = max((p[1].get("per_stamina") or 0 for p in peer_list if not p[1].get("blocked")), default=0)
    if ps and best and ps > best * OP_FACTOR:
        out.append(f"damage per stamina {ps:.2f} beats every common {a.get('category')} action (best {best:.2f})")
    if rep.get("down", 0) >= 0.2:
        out.append(f"downs a fresh defender in one use {rep['down']:.0%} of the time")
    return out


# --------------------------------------------------------------------------- cli


def matchup_arg(v: str) -> dict:
    if v.isdigit():
        return baseline(int(v))
    return R.load(v)


def fmt_pct(x) -> str:
    return "  -" if x is None else f"{x:4.0%}"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--attacker", default="5", help="every stat at N, or a sheet (default 5)")
    p.add_argument("--defender", default="5", help="every stat at N, or a sheet (default 5)")
    p.add_argument("--category", help="only this category")
    p.add_argument("--sheet", action="append", default=[], help="also list this sheet's own actions")
    p.add_argument("--common", help="folder (or one file) of common actions")
    p.add_argument("-n", type=int, default=SIMS, help=f"simulations per action (default {SIMS})")
    args = p.parse_args(argv)
    if args.common:
        R.COMMON_PATH = Path(args.common)
    att, dfn = matchup_arg(args.attacker), matchup_arg(args.defender)
    rows = [("common", a) for a in R.common_actions()]
    for f in args.sheet:
        c = R.load(f)
        rows += [(c["name"], a) for a in c["actions"]]
    if args.category:
        rows = [r for r in rows if r[1].get("category") == args.category]
    reps = [(src, a, analyze(a, att, dfn, args.n)) for src, a in rows]
    reps.sort(key=lambda r: (r[1].get("category", ""), -(r[2].get("per_stamina") or 0)))
    print(f"{'category':<11}{'action':<22}{'source':<14}{'cost':>4} {'hit':>5}{'crit':>5}{'dmg':>6}{'/st':>6}{'down':>5}  notes")
    for src, a, rep in reps:
        line = f"{a.get('category', '?'):<11}{a['id'][:21]:<22}{src[:13]:<14}{a.get('cost', 0):>4} "
        if rep["blocked"]:
            print(line + f"  blocked: {rep['blocked']}")
            continue
        ps = rep["per_stamina"]
        conds = ", ".join(f"{k} {v:.0%}" for k, v in rep["target_conditions"].items())
        conds += "".join(f", {k} {v:.0%}" for k, v in rep["flags"].items() if k not in ("knockdown", "defender down"))
        print(
            line
            + f"{fmt_pct(rep['hit']):>5}{fmt_pct(rep['crit'] if rep['rolled'] else None):>5}"
            + f"{rep['avg_damage']:>6.1f}{'' if ps is None else f'{ps:.2f}':>6}{fmt_pct(rep['down']):>5}  {conds}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
