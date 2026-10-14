"""The fight AI (stdlib only): scores every legal move for a fighter and suggests the best one.

One brain for two jobs: rating.py plays both sides of its duels with it, and fight.py's "AI suggest" (key i)
picks an action and a target for the fighter whose turn it is (you still confirm with Act or Dry run).

How a move is scored (value()): roughly in HP of damage, one move ahead, no lookahead.
- Who the target is matters: allies (same side) and enemies. side_of(): the fight's override, else the sheet's
  `side`, else spawned creatures of one template share a side ("pack:<id>"), else everyone is on their own.
- What an action does to its target is a harm score (damage, conditions inflicted, a lock, a compulsion, a
  disarm; healing, waking and the helpful conditions count negative), added for an enemy and subtracted for an
  ally. So `help` goes to a downed ally and a strike to an enemy, with no per-action labels. Conditions take
  their weight from HARM (positive = bad for whoever gets it; guarding, bracing and bolstered are negative).
- What it costs the actor (stamina, on_miss_self, self_damage) and gives them (self_conditions, escaping a pin)
  counts whatever the target.
- Lethality: how far a fighter takes an enemy (lethality_of(): the fight's override, else the sheet's
  `lethality`, else "down"). unconscious = stop when they can't act, down = stop when they're down (beating an
  unconscious one down is fine), dead = keep going on the downed. Harmful moves on an enemy who is done get
  DONE_PENALTY, so the AI turns to someone else (or waits) instead.
- With more than one enemy: the more hurt one is a better target (focus), and pulling a holder off an ally is
  worth a lot (rescue).

suggest() ranks every legal (action, target) with the parts of each score, for explaining the pick; choose() is
the duel version (the best most of the time, seeded randomness otherwise).
"""

from __future__ import annotations

import random

import balance as B
import resolve as R

LETHALITY = R.LETHALITY
DEFAULT_LETHALITY = "down"
# what a condition is worth to whoever gets it, in HP of damage: positive = bad for them (a rough guide, not a rule)
HARM = {
    "dazed": 2.5, "winded": 1.5, "off_balance": 1.0, "blinded": 2.5, "rattled": 0.8, "cornered": 1.0,
    "prone": 3.0, "bleeding": 2.0, "pinned": 4.0, "unconscious": 10.0, "compelled": 2.0, "down": 10.0,
    "wounded": 3.0, "guarding": -0.3, "bracing": -0.2, "bolstered": -2.0,
}
STAMINA_WEIGHT = 0.2  # value of one stamina point spent
DONE_PENALTY = 50.0  # harming an enemy who is already as far gone as the actor's lethality allows
RESCUE = 8.0  # pulling a holder off an ally
FOCUS = 1.0  # times the share of HP an enemy has lost: finish the hurt ones first (only with 2+ enemies)


def harm_of(cond: str) -> float:
    if cond in HARM:
        return HARM[cond]
    atk, dfn, _ = R.CONDITIONS.get(cond, (0, 0, None))  # a new condition: judge it by its modifiers
    return -(atk + dfn) / 2 if atk or dfn else 0.5


# --------------------------------------------------------------------------- sides and lethality


def side_of(c: dict, sides: dict | None = None) -> str | None:
    """The fight's override (`sides`, by name), else the sheet's `side`, else creatures of one template stick
    together; None = on their own."""
    if sides and c["name"] in sides:
        return sides[c["name"]] or None
    if c.get("side"):
        return c["side"]
    return f"pack:{c['creature']}" if c.get("creature") else None


def allied(a: dict, b: dict, sides: dict | None = None) -> bool:
    if a is b:
        return True
    sa, sb = side_of(a, sides), side_of(b, sides)
    return sa is not None and sa == sb


def lethality_of(c: dict, lethal: dict | None = None) -> str:
    v = (lethal or {}).get(c["name"]) or c.get("lethality") or DEFAULT_LETHALITY
    return v if v in LETHALITY else DEFAULT_LETHALITY


def done_with(target: dict, level: str) -> bool:
    """`target` is as far gone as an attacker with this lethality takes anyone."""
    if level == "unconscious":
        return not R.can_act(target)
    if level == "down":
        return R.st(target)["hp"] <= 0
    return R.dead(target)


def goal_hp(target: dict, level: str) -> float:
    """HP the target has to reach for the attacker to be done with them (0 = down, below -max/2 = dead)."""
    return -R.st(target)["max_hp"] / 2 - 1 if level == "dead" else 0


# --------------------------------------------------------------------------- actions


def actions_for(c: dict, pool) -> list:
    """Like R.all_actions, but with the common pool given (the editor's unsaved edits count)."""
    own = {a["id"]: a for a in c.get("actions", [])}
    kind = R.creature_type(c)
    merged = [
        own.pop(a["id"]) if a["id"] in own else a
        for a in pool
        if a["id"] in own or kind in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)
    ]
    return merged + list(own.values())


def mean_dice(spec: str | None) -> float:
    if not spec:
        return 0.0
    n, s = spec.lower().split("d")
    return int(n or 1) * (int(s) + 1) / 2


def hit_odds(a: dict, actor: dict, target: dict) -> tuple[float, list[int]]:
    """Exact chance to land `a` now, and the 100 possible margins (as resolve() would roll them)."""
    s = R.st(actor)
    atk = R.stat(actor, a["attack"]) + a.get("to_hit", 0) + R.mods(actor)[0] - R.escape_penalty(actor, a)
    if s["stamina"] - a.get("cost", 0) + (0 if "winded" in s["conditions"] else 1) <= 0:
        atk -= 2  # paying for it leaves them empty
    wep = s.get("holding")
    if a.get("held_damage") and wep and "ranged" in wep.get("tags", []):
        atk += wep.get("range_mod", {}).get(R.get_range(actor, target), 0)
    dfn = R.stat(target, a["defense"]) + R.mods(target)[1]
    if R.has(target, "cornered") and "AGI" in a["defense"].split("|"):
        dfn -= 2
    for stance, cats in R.STANCES.items():
        if R.has(target, stance) and a["category"] in cats:
            dfn += 3
    ms = B.margins(atk, dfn)
    return sum(m > 0 for m in ms) / 100, ms


def value(a: dict, actor: dict, target: dict | None, obj, scene=(), sides=None, lethal=None, why=None) -> float:
    """What using `a` (on `target`) is worth to `actor` right now, roughly in HP of damage dealt. `why`, if a
    list, gets (label, amount) parts that add up to the result."""
    parts = why if why is not None else []

    def add(label, x):
        if x:
            parts.append((label, x))

    s = R.st(actor)
    add("stamina", -STAMINA_WEIGHT * a.get("cost", 0))
    if a.get("target", "opponent") == "self":
        if a.get("vs_clinchers") or "prone" in a.get("remove_self_conditions", []):
            add("getting up" if R.has(actor, "prone") else "not on the ground", 8.0 if R.has(actor, "prone") else -5)
        elif a.get("stamina_gain"):
            low = s["stamina"] <= 3 or (s["stamina"] < s["max_stamina"] / 3)
            add("catching breath" if low else "not winded", 5.0 if low else 0.3)
            add("off balance in reach", -1.0 if R.clinched(actor) else 0)
        elif a.get("picks_up"):
            ok = obj is not None and not s.get("holding")
            add("a weapon" if ok else "nothing to pick up", 3.0 if ok else -5)
        else:
            for c, _ in R.cond_entries(a.get("self_conditions", [])):
                add(c, -harm_of(c))
            for c in a.get("remove_self_conditions", []):
                if R.has(actor, c):
                    add(f"rid of {c}", harm_of(c))
        return sum(x for _, x in parts)

    # aimed at someone: what it does to them (harm), signed by who they are
    friend = allied(actor, target, sides)
    if a.get("flee"):
        add("fleeing", -20)  # only when a compulsion leaves nothing else
        return sum(x for _, x in parts)
    if a.get("auto"):
        p, ms, crit = 1.0, [0] * 100, 0.0
    else:
        p, ms = hit_odds(a, actor, target)
        crit = sum(m >= 5 for m in ms) / 100
    ts = R.st(target)
    level = lethality_of(actor, lethal)
    harm = []  # (label, amount): bad for the target when positive
    dice = a.get("damage")
    if a.get("held_damage") and s.get("holding"):
        dice = R.held_dice(s["holding"], thrown=a.get("held_after") == "drop")
    if dice:
        stat_spec = a.get("damage_stat")
        if a.get("held_damage") and s.get("holding"):
            stat_spec = s["holding"].get("damage_stat") or stat_spec
        per_hit = max(1.0, mean_dice(dice) + ((R.stat(actor, stat_spec) - 4) // 2 if stat_spec else 0))
        harm.append((f"{p:.0%} x {per_hit:.1f} damage", p * per_hit + crit * 2))
        if not friend and ts["hp"] - per_hit <= goal_hp(target, level) < ts["hp"]:
            harm.append(("can finish them", p * 6))
    if a.get("heal") and not R.dead(target):
        missing = ts["max_hp"] - ts["hp"]
        harm.append(("healing", -p * min(mean_dice(a["heal"]), missing)))
        if ts["hp"] <= 0 and ts["hp"] + mean_dice(a["heal"]) > 0:
            harm.append(("back on their feet", -p * 6))
    for e in a.get("on_hit", []):
        c = e if isinstance(e, str) else e["cond"]
        mm = 0 if isinstance(e, str) else e.get("min_margin", 0)
        if c != "bleeding" and R.has(target, c):
            continue
        chance = sum(m > 0 and m >= mm for m in ms) / 100 if not a.get("auto") else 1.0
        harm.append((c, chance * harm_of(c)))
    for e in a.get("on_crit", []):
        c = e if isinstance(e, str) else e["cond"]
        if c == "bleeding" or not R.has(target, c):
            harm.append((f"{c} on a crit", crit * harm_of(c)))
    for c in a.get("remove_target_conditions", []):
        if R.has(target, c) and c in R.st(target)["conditions"]:
            harm.append((f"rid of {c}", -p * harm_of(c)))
    if a.get("disarm"):
        harm.append(("disarm", p * (3.0 if ts.get("holding") else -2)))
    if spec := R.submission_spec(a):
        progress = ts.get("submission_progress", 0) if ts.get("submission_by") in (None, actor["name"]) else 0
        harm.append(("hold", p * (3.0 + (5.0 if progress + 1 >= spec["lock_at"] else 0))))
        if (po := spec.get("pass_out")) and progress + 1 >= po["at"]:
            harm.append(("can choke them out", p * 5.0))
    if a.get("compel"):
        harm.append(("compulsion", p * 3.0 * min(3, R.compel_spec(a)["turns"])))
    total = sum(x for _, x in harm)
    if friend:
        for label, x in harm:
            add(label, -x)
    else:
        for label, x in harm:
            add(label, x)
        if total > 0 and done_with(target, level):
            add(f"already {'dead' if R.dead(target) else 'down' if ts['hp'] <= 0 else 'out cold'} "
                f"(lethality {level})", -DONE_PENALTY)
        foes = [o for o in scene if o is not actor and not allied(actor, o, sides) and not R.dead(o)]
        if total > 0 and len(foes) > 1:
            add("hurt already", FOCUS * (1 - max(0, ts["hp"]) / ts["max_hp"]))
        if a.get("interrupt") is not None and any(allied(actor, v, sides) for v in R.held_by(target, scene)):
            add("pulls them off an ally", p * RESCUE)
    # what it costs or gives the actor, whoever the target is
    for e in a.get("on_miss_self", []):
        c = e if isinstance(e, str) else e["cond"]
        add(f"{c} on a miss", -(1 - p) * harm_of(c))
    for c, _ in R.cond_entries(a.get("self_conditions", [])):
        add(f"self: {c}", p * -harm_of(c))
    for c in a.get("remove_self_conditions", []):
        if R.has(actor, c):
            add(f"rid of {c}", p * (6.0 if c == "pinned" else HARM.get(c, 1.0)))
    if a.get("self_damage"):
        add("self damage", -0.5 * a["self_damage"])
    r = R.get_range(actor, target)
    if not friend:
        if a.get("set_range") == "clinch" and r != "clinch":
            add("into a clinch", p * 0.5)  # a step towards a pin
        if a.get("set_range") == "striking" and r == "apart":
            add("closing in", 3.0)  # nothing else works from apart
        if a.get("set_range") == "apart" and r != "apart":
            add("backing off", -2.0)  # a waste unless a compulsion forces it
    elif a.get("set_range") == "striking" and r == "apart" and needs_help(target):
        add("going to help", 2.0)
    return sum(x for _, x in parts)


def needs_help(c: dict) -> bool:
    return not R.can_act(c) or R.has(c, "pinned") or bool(R.compulsion(c))


def options(actor: dict, targets, acts: list, env: set, scene: list) -> list:
    """Every legal (action, target, object, compel_target) for the actor; `targets` is whoever they may aim at
    (one opponent in a duel, everyone else in a fight)."""
    targets = [targets] if isinstance(targets, dict) else list(targets)
    out = []
    for a in acts:
        if a.get("target", "opponent") == "self":
            obj = R.POOL[0] if a.get("picks_up") and R.POOL else None
            if a.get("picks_up") and obj is None:
                continue
            if R.why_not(a, actor, None, env, obj, scene) is None:
                out.append((a, None, obj, None))
        else:
            spec = R.compel_spec(a)
            ct = actor if spec and spec["target"] == "choose" else None
            for t in targets:
                if t is actor or R.dead(t):
                    continue
                if R.why_not(a, actor, t, env, None, scene, ct) is None:
                    out.append((a, t, None, ct))
    return out


def choose(opts: list, actor: dict, rng: random.Random, scene=(), sides=None, lethal=None):
    """The duel AI: the best-valued option most of the time, otherwise one of the next best (seeded)."""
    scored = sorted(
        ((value(a, actor, t, obj, scene, sides, lethal), i, (a, t, obj, ct)) for i, (a, t, obj, ct) in enumerate(opts)),
        key=lambda x: (-x[0], x[1]),
    )
    if len(scored) > 1 and rng.random() < 0.15:
        return rng.choice(scored[1:4])[2]
    return scored[0][2]


def suggest(actor: dict, scene: list, env: set, sides=None, lethal=None, acts=None) -> list[dict]:
    """Every legal move for `actor`, best first: {action, target, object, compel_target, score, parts}. `parts`
    are the (label, amount) pieces of the score, to explain the pick."""
    acts = R.all_actions(actor) if acts is None else acts
    ranked = []
    for i, (a, t, obj, ct) in enumerate(options(actor, scene, acts, env, scene)):
        parts: list = []
        score = value(a, actor, t, obj, scene, sides, lethal, parts)
        ranked.append({"action": a, "target": t, "object": obj, "compel_target": ct, "score": score,
                       "parts": parts, "_i": i})
    ranked.sort(key=lambda r: (-r["score"], r["_i"]))
    return ranked


def explain(r: dict, top: int = 4) -> str:
    """One line: the move, its score and the biggest parts of it."""
    who = f" on {r['target']['name']}" if r["target"] is not None else ""
    bits = sorted(r["parts"], key=lambda p: -abs(p[1]))[:top]
    return f"{r['action']['name']}{who}: {r['score']:.1f} (" + ", ".join(f"{lab} {x:+.1f}" for lab, x in bits) + ")"
