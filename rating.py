#!/usr/bin/env python3
"""How strong is a character: simulated duels against a ladder of reference opponents (stdlib only).

    python rating.py fighters/x.json [more.json ...] [--creature wolf ...] [-n DUELS]

The ladder: humanoids with every stat at N (1-20, the engine's range) and only the common pool. A character's rating is the
level L at which it wins half its duels (interpolated between rungs), so it reads like a stat average: 5 is
an "average" person, and 6 x L is the stat sum it fights like (the builder's tiers: frail 24, average 30, fit
33, trained 36, elite 40). Both sides are played by the same simple AI (choose()), so the number is relative:
it says how a character compares, not how a person would play them.

A duel ends when someone is down, dead or out cold (a win for the other) or flees (a loss); MAX_TURNS without
that is a draw (half a win). Seeds are fixed, so the same sheet always gets the same rating and an edit shows
its real effect. The duels at level 5 also give the breakdown: damage dealt and taken per turn, how fights are
won and lost, and which actions the AI picked most (the most useful part for design).

Library: rate(char, pool) -> dict, duel(a, b, seed, pool) -> dict, actions_for(c, pool), choose(...).
"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import random
import sys
from collections import Counter
from pathlib import Path

import balance as B
import resolve as R

DUELS = 60  # per rung
MAX_TURNS = 120  # both fighters' turns together
LEVELS = range(R.STAT_MIN + 1, R.STAT_MAX + 1)  # the ladder: every stat at 1 ... 20
BIG_STEP = 3  # rungs skipped while the score is one-sided (>= 90% or <= 10%)
REFERENCE = 5  # the rung the breakdown comes from
TIER_SUMS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}

# what a condition on the opponent is worth, in HP-damage terms (a rough guide for the AI, not a rule)
COND_VALUE = {
    "dazed": 2.5, "winded": 1.5, "off_balance": 1.0, "blinded": 2.5, "rattled": 0.8, "cornered": 1.0,
    "prone": 3.0, "bleeding": 2.0, "pinned": 4.0, "unconscious": 10.0, "compelled": 2.0,
}
SELF_VALUE = {"guarding": 0.3, "bracing": 0.2, "bolstered": 2.0}  # good things to give oneself
STAMINA_WEIGHT = 0.2  # value of one stamina point spent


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


def value(a: dict, actor: dict, target: dict | None, obj) -> float:
    """What using `a` (on `target`) is worth to `actor` right now, roughly in HP of damage dealt."""
    s = R.st(actor)
    cost = a.get("cost", 0)
    v = -STAMINA_WEIGHT * cost
    if a.get("target", "opponent") == "self":
        if a.get("vs_clinchers") or "prone" in a.get("remove_self_conditions", []):
            return v + (8.0 if R.has(actor, "prone") else -5)
        if a.get("stamina_gain"):
            low = s["stamina"] <= 3 or (s["stamina"] < s["max_stamina"] / 3)
            return v + (5.0 if low else 0.3) - (1.0 if R.clinched(actor) else 0)
        if a.get("picks_up"):
            return v + (3.0 if obj is not None and not s.get("holding") else -5)
        gain = sum(SELF_VALUE.get(c, -COND_VALUE.get(c, 0)) for c, _ in R.cond_entries(a.get("self_conditions", [])))
        gain += sum(COND_VALUE.get(c, 0) for c in a.get("remove_self_conditions", []) if R.has(actor, c))
        return v + gain
    # opponent actions
    if a.get("flee"):
        return v - 20  # only when a compulsion leaves nothing else
    if a.get("heal") or "unconscious" in a.get("remove_target_conditions", []):
        return v - 10  # helping the enemy
    if a.get("auto"):
        p, ms = 1.0, [0] * 100
        crit = 0.0
    else:
        p, ms = hit_odds(a, actor, target)
        crit = sum(m >= 5 for m in ms) / 100
    ts = R.st(target)
    dice = a.get("damage")
    if a.get("held_damage") and s.get("holding"):
        dice = R.held_dice(s["holding"], thrown=a.get("held_after") == "drop")
    dmg = 0.0
    if dice:
        stat_spec = a.get("damage_stat")
        if a.get("held_damage") and s.get("holding"):
            stat_spec = s["holding"].get("damage_stat") or stat_spec
        per_hit = max(1.0, mean_dice(dice) + ((R.stat(actor, stat_spec) - 4) // 2 if stat_spec else 0))
        dmg = p * per_hit + crit * 2
        if per_hit >= ts["hp"] > 0:
            dmg += p * 6  # it can finish them
    v += dmg
    for e in a.get("on_hit", []):
        c = e if isinstance(e, str) else e["cond"]
        mm = 0 if isinstance(e, str) else e.get("min_margin", 0)
        if c != "bleeding" and R.has(target, c):
            continue
        v += sum(m > 0 and m >= mm for m in ms) / 100 * COND_VALUE.get(c, 0.5)
    for e in a.get("on_crit", []):
        c = e if isinstance(e, str) else e["cond"]
        if c == "bleeding" or not R.has(target, c):
            v += crit * COND_VALUE.get(c, 0.5)
    for e in a.get("on_miss_self", []):
        c = e if isinstance(e, str) else e["cond"]
        v -= (1 - p) * COND_VALUE.get(c, 0.5)
    for c, _ in R.cond_entries(a.get("self_conditions", [])):
        v += p * SELF_VALUE.get(c, -COND_VALUE.get(c, 0))
    for c in a.get("remove_self_conditions", []):
        if R.has(actor, c):
            v += p * (6.0 if c == "pinned" else COND_VALUE.get(c, 1.0))
    if a.get("self_damage"):
        v -= 0.5 * a["self_damage"]
    if a.get("disarm"):
        v += p * (3.0 if ts.get("holding") else -2)
    if spec := R.submission_spec(a):
        progress = ts.get("submission_progress", 0) if ts.get("submission_by") in (None, actor["name"]) else 0
        v += p * (3.0 + (5.0 if progress + 1 >= spec["lock_at"] else 0))
        if (po := spec.get("pass_out")) and progress + 1 >= po["at"]:
            v += p * 5.0
    if a.get("compel"):
        v += p * 3.0 * min(3, R.compel_spec(a)["turns"])
    if a.get("set_range") == "clinch" and R.get_range(actor, target) != "clinch":
        v += p * 0.5  # a step towards a pin
    if a.get("set_range") == "striking" and R.get_range(actor, target) == "apart":
        v += 3.0  # closing in: nothing else works from apart
    if a.get("set_range") == "apart" and R.get_range(actor, target) != "apart":
        v -= 2.0  # backing off is a waste in a duel (a compulsion may still force it)
    return v


def options(actor: dict, foe: dict, acts: list, env: set, scene: list) -> list:
    """Every legal (action, target, object, compel_target) for the actor."""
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
            if R.why_not(a, actor, foe, env, None, scene, ct) is None:
                out.append((a, foe, None, ct))
    return out


def choose(opts: list, actor: dict, rng: random.Random):
    """The AI: the best-valued option most of the time, otherwise one of the next best (seeded)."""
    scored = sorted(((value(a, actor, t, obj), i, (a, t, obj, ct)) for i, (a, t, obj, ct) in enumerate(opts)),
                    key=lambda x: (-x[0], x[1]))
    if len(scored) > 1 and rng.random() < 0.15:
        return rng.choice(scored[1:4])[2]
    return scored[0][2]


# --------------------------------------------------------------------------- duels


def fresh(c: dict, name: str) -> dict:
    out = B.fighter(c, name)
    out["actions"] = copy.deepcopy(c.get("actions", []))
    return out


def out_of_it(c: dict) -> str | None:
    s = R.st(c)
    if R.dead(c):
        return "dead"
    if s["hp"] <= 0:
        return "down"
    if "unconscious" in s["conditions"]:
        return "out cold"
    return None


def duel(a: dict, b: dict, seed: int, pool, max_turns: int = MAX_TURNS) -> dict:
    """One fight between fresh copies of `a` and `b`. Returns {winner: 0|1|None, how, turns, dealt, taken,
    used (Counter of a's actions)}."""
    rng = random.Random(seed)
    x, y = fresh(a, "Fighter"), fresh(b, "Opponent")
    acts = {"Fighter": actions_for(x, pool), "Opponent": actions_for(y, pool)}
    scene = [x, y]
    order = sorted(scene, key=lambda c: (rng.randint(1, 10) + R.initiative_of(c), rng.random()), reverse=True)
    saved = list(R.POOL)
    R.POOL[:] = []
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    try:
        for turn in range(max_turns):
            actor = order[turn % 2]
            foe = y if actor is x else x
            res["turns"] = turn + 1
            if not R.can_act(actor) or R.compel_stuck(actor, set(), scene):
                R.upkeep(actor, rng)
                R.cleanup(scene)
            else:
                opts = options(actor, foe, acts[actor["name"]], set(), scene)
                a_, t, obj, ct = choose(opts, actor, rng)
                hp = R.st(foe)["hp"]
                ev = R.resolve(actor, a_, t, obj, rng, scene, ct)
                R.cleanup(scene)
                if actor is x:
                    res["used"][a_["id"]] += 1
                    res["own_turns"] += 1
                    res["dealt"] += max(0, hp - R.st(foe)["hp"])
                else:
                    res["taken"] += max(0, hp - R.st(foe)["hp"])
                if ev.get("fled"):
                    res["winner"] = 1 if actor is x else 0
                    res["how"] = "fled"
                    break
            for i, c in enumerate((x, y)):
                if how := out_of_it(c):
                    res["winner"], res["how"] = 1 - i, how
                    break
            if res["winner"] is not None:
                break
    finally:
        R.POOL[:] = saved
    return res


def rung(char: dict, level: int, pool, n: int, seed: int = 0, stop=None) -> dict | None:
    """n duels against baseline(level): {level, score (wins + draws/2, as a share), results}. None if stopped."""
    opp = B.baseline(level)
    results = []
    for i in range(n):
        if stop and stop():
            return None
        results.append(duel(char, opp, seed + 1000 * level + i, pool))
    score = sum(1.0 if r["winner"] == 0 else 0.5 if r["winner"] is None else 0.0 for r in results) / n
    return {"level": level, "score": score, "results": results}


def breakdown(results: list) -> dict:
    n = len(results)
    own = sum(r["own_turns"] for r in results) or 1
    used = Counter()
    for r in results:
        used.update(r["used"])
    total = sum(used.values()) or 1
    wins = Counter(r["how"] for r in results if r["winner"] == 0)
    losses = Counter(r["how"] for r in results if r["winner"] == 1)
    return {
        "won": sum(r["winner"] == 0 for r in results) / n,
        "lost": sum(r["winner"] == 1 for r in results) / n,
        "drawn": sum(r["winner"] is None for r in results) / n,
        "turns": sum(r["turns"] for r in results) / n,
        "dealt_per_turn": sum(r["dealt"] for r in results) / own,
        "taken_per_turn": sum(r["taken"] for r in results) / own,
        "wins_by": {k: v / n for k, v in wins.most_common()},
        "losses_by": {k: v / n for k, v in losses.most_common()},
        "used": [(k, v / total) for k, v in used.most_common()],
    }


def rate(char: dict, pool=None, n: int | None = None, seed: int = 0, stop=None, progress=None) -> dict | None:
    """The character's rating: {level (equivalent stat level, interpolated), low/high (the uncertainty),
    stat_sum (6 x level), tier (the closest builder tier), rungs {level: score}, breakdown (vs level 5)}.
    `stop()` aborts (returns None); `progress(partial)` is called after every rung."""
    pool = R.common_actions() if pool is None else pool
    n = n or DUELS
    rungs: dict[int, dict] = {}

    def run(level):
        if level not in rungs:
            r = rung(char, level, pool, n, seed, stop)
            if r is None:
                return None
            rungs[level] = r
            if progress:
                progress({"rungs": {k: v["score"] for k, v in rungs.items()}})
        return rungs[level]

    if run(REFERENCE) is None:
        return None
    way = 1 if rungs[REFERENCE]["score"] >= 0.5 else -1
    level = REFERENCE
    while True:  # walk until the score crosses 50%: big steps while it's one-sided, then rung by rung
        lopsided = not 0.1 < rungs[level]["score"] < 0.9
        nxt = min(LEVELS[-1], max(LEVELS[0], level + way * (BIG_STEP if lopsided else 1)))
        if nxt == level:
            break
        r = run(nxt)
        if r is None:
            return None
        if (r["score"] < 0.5) == (way > 0):  # crossed: fill in the rungs jumped over, for a close estimate
            for lv in range(level + way, nxt, way):
                if run(lv) is None:
                    return None
            break
        level = nxt
    scores = {k: v["score"] for k, v in sorted(rungs.items())}
    out = {"rungs": scores, "breakdown": breakdown(rungs[REFERENCE]["results"]), "duels": n}
    out.update(estimate(scores, n))
    out["stat_sum"] = round(6 * out["level"])
    out["tier"] = tier_of(6 * out["level"])
    return out


def tier_of(stat_sum: float) -> str:
    """The builder tier whose budget is closest ("above elite" / "below frail" well outside them)."""
    if stat_sum > TIER_SUMS["elite"] + 3:
        return "above elite"
    if stat_sum < TIER_SUMS["frail"] - 3:
        return "below frail"
    return min(TIER_SUMS, key=lambda t: abs(TIER_SUMS[t] - stat_sum))


def estimate(scores: dict, n: int) -> dict:
    """The level where the score crosses 50% (linear between the two rungs around it), with a rough range from
    the binomial error of those rungs."""

    def cross(sc: dict) -> float:
        ks = sorted(sc)
        for lo, hi in itertools.pairwise(ks):
            if (sc[lo] - 0.5) * (sc[hi] - 0.5) <= 0 and sc[lo] != sc[hi]:
                return lo + (sc[lo] - 0.5) / (sc[lo] - sc[hi]) * (hi - lo)
        if all(v >= 0.5 for v in sc.values()):
            return float(ks[-1]) + (0.5 if sc[ks[-1]] > 0.5 else 0)
        return float(ks[0]) - (0.5 if sc[ks[0]] < 0.5 else 0)

    err = (0.25 / n) ** 0.5
    level = cross(scores)
    a = cross({k: min(1, v + err) for k, v in scores.items()})
    b = cross({k: max(0, v - err) for k, v in scores.items()})
    beyond = "above" if all(v > 0.5 for v in scores.values()) and max(scores) == LEVELS[-1] else (
        "below" if all(v < 0.5 for v in scores.values()) and min(scores) == LEVELS[0] else None)
    return {"level": round(level, 1), "low": round(min(a, b), 1), "high": round(max(a, b), 1), "beyond": beyond}


# --------------------------------------------------------------------------- cli


def describe(name: str, r: dict) -> str:
    bd = r["breakdown"]
    top = ", ".join(f"{k} {v:.0%}" for k, v in bd["used"][:5])
    edge = {"above": " (beats every rung)", "below": " (loses to every rung)"}.get(r["beyond"], "")
    return (
        f"{name:<24} level {r['level']:>4} ({r['low']}-{r['high']}){edge}  ~ stat sum {r['stat_sum']} ({r['tier']})\n"
        f"{'':<24} vs level {REFERENCE}: won {bd['won']:.0%} lost {bd['lost']:.0%} drawn {bd['drawn']:.0%}, "
        f"deals {bd['dealt_per_turn']:.1f}/turn, takes {bd['taken_per_turn']:.1f}/turn; uses {top}"
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="character sheets")
    p.add_argument("--creature", action="append", default=[], metavar="ID", help="rate a common creature")
    p.add_argument("--level", type=int, action="append", default=[], help="rate a baseline with every stat at N")
    p.add_argument("-n", type=int, default=DUELS, help=f"duels per rung (default {DUELS})")
    args = p.parse_args(argv)
    chars = [(Path(f).stem, json.loads(Path(f).read_text(encoding="utf-8"))) for f in args.files]
    chars += [(cid, R.creature_sheet(R.creature_template(cid), cid)) for cid in args.creature]
    chars += [(f"baseline {lv}", B.baseline(lv)) for lv in args.level]
    for name, c in chars:
        tier = f" [{c['tier']}]" if c.get("tier") else ""
        print(describe(name + tier, rate(c, n=args.n)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
