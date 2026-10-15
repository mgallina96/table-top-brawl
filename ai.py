"""The fight AI: scores every legal move for a fighter and suggests the best one.

One brain for two jobs: rating.py plays both sides of its duels with it, and fight.py's "AI suggest" (key i)
picks an action and a target for the fighter whose turn it is (you still confirm with Act or Dry run).

How a move is scored (value()): roughly in HP of damage, one move ahead.
- Who the target is matters: allies (same side) and enemies. side_of(): the fight's override, else the sheet's
  `side`, else spawned creatures of one template share a side ("pack:<id>"), else everyone is on their own.
- What an action does to its target is a harm score (damage, conditions inflicted, a lock, a compulsion, a
  disarm; healing, waking and the helpful conditions count negative), added for an enemy and subtracted for an
  ally. A submission hit is worth its share of the payoff (LOCK_WORTH, plus PASS_OUT_WORTH if it can choke them
  out) over the hits still needed, so the first squeeze of a choke counts too. So `help` goes to a downed ally and a strike to an enemy, with no per-action labels. Conditions take
  their weight from HARM (positive = bad for whoever gets it; guarding, bracing and bolstered are negative). A
  helpful condition on an ally is worth more when the ally is in reach of an enemy, little when they can't act.
- What it costs the actor (stamina, on_miss_self, self_damage) and gives them (self_conditions, escaping a pin,
  an object picked up: weapon_worth()) counts whatever the target. Someone held down with stamina to spare
  doesn't count what a move costs (stamina_cost()), and an escape attempt from a submission hold is worth its
  chance times what the hold would cost them from now on (hold_cost()): even a long shot beats waiting.
- A compulsion is worth the turns it is expected to last (the resist check, minus what is left of one already
  running) times what obeying takes away from the defender: their best move against their best obedient one
  (compel_worth(), which looks at the defender's options). A "choose" compulsion is tried on everyone it may
  name; sending the defender after an enemy of the actor is best.
- Lethality: how far a fighter takes an enemy (lethality_of(): the fight's override, else the sheet's
  `lethality`, else "down"). unconscious = stop when they can't act, down = stop when they're down (beating an
  unconscious one down is fine), dead = keep going on the downed. Harmful moves on an enemy who is done get
  DONE_PENALTY, so the AI turns to someone else (or waits) instead.
- With more than one enemy: the more hurt one is a better target (focus), and pulling a holder off an ally is
  worth a lot (rescue).

suggest() ranks every legal (action, target) with the parts of each score, for explaining the pick, and then
plays the best SIM_TOP of them SIM_RUNS times each through resolve() on copies of the scene (lookahead()),
scoring the outcome with evaluate(): that catches what the heuristic can't see (a pin now for a choke next turn,
a wild swing that leaves the actor exposed). choose() is the duel version: heuristic only (the lookahead is too
slow for hundreds of duels), the best most of the time, seeded randomness otherwise.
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
BARE_HANDS = 2.0  # what a hit does without an object, roughly: an object is worth what it adds to that
MAX_WEAPON = 12.0
TURNED = {"enemy": 1.0, "actor": 0.0, "ally": -1.5}  # per obeyed turn: who a "choose" compulsion sends them after
SIM_TOP = 5  # moves suggest() plays out
SIM_RUNS = 100  # runs per move (the same seeds for every move, so they are compared on the same dice)
SIM_SEED = 7919
NOISE = 2.0  # standard errors: closer playouts than this are a tie, which the heuristic breaks
LOCK_WORTH = 8.0  # a submission locked on an enemy
PASS_OUT_WORTH = 10.0  # ... and choking them out (a submission with pass_out)
HOLD_TROUBLE = LOCK_WORTH  # being caught in a submission hold, for evaluate()
PROGRESS_TROUBLE = 5.0  # per point of submission progress against them (a step towards a lock or passing out)
PIN_TROUBLE = 6.0  # pinned by someone, on top of the condition: the setup for a choke or a beating
POSITION_WEIGHT = 1.0  # evaluate(): how much each side's potential at the current range counts, against trouble
HOLD_TURNS = 3  # turns a submission hold is expected to keep hurting someone who doesn't get out of it
LATER = "later: "  # a part of value() about the turns after this one: lookahead() can't see it, so it is added on


def harm_of(cond: str) -> float:
    if cond in HARM:
        return HARM[cond]
    atk, dfn, _ = R.CONDITIONS.get(cond, (0, 0, None))  # a new condition: judge it by its modifiers
    return -(atk + dfn) / 2 if atk or dfn else 0.5


# --------------------------------------------------------------------------- sides and lethality


side_of = R.side_of  # the engine's (zone of control needs them); kept here for the AI's callers
allied = R.allied


def range_after(a: dict) -> str | None:
    """The distance a hit leaves actor and target at, as far as value() is concerned: `set_range`, or what a
    movement action does on the grid (a dash closes in, a disengage or a push puts them apart)."""
    if a.get("set_range"):
        return a["set_range"]
    if a.get("move") == "dash":
        return "striking"
    if a.get("move") == "disengage" or a.get("push"):
        return "apart"
    return None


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


def weapon_worth(actor: dict, obj: dict, acts=None) -> float:
    """What holding `obj` is worth to `actor`: what a hit with it adds to bare hands (thrown, if the actor's only
    way to use it is throwing it), more for a ranged weapon they can shoot (it works at any range). Nothing if
    none of their actions can use it."""
    acts = R.all_actions(actor) if acts is None else acts
    tags = set(obj.get("tags", []))
    uses = [a for a in acts if a.get("held_damage") and a.get("requires", {}).get("holding_tag") in (None, *tags)]
    if not uses:
        return 0.0
    thrown = all(a.get("held_after") == "drop" for a in uses)
    spec = obj.get("damage_stat") or next((a["damage_stat"] for a in uses if a.get("damage_stat")), "STR")
    per_hit = mean_dice(R.held_dice(obj, thrown=thrown)) + (R.stat(actor, spec) - 4) // 2
    worth = max(0.5, per_hit - BARE_HANDS)
    if "ranged" in tags and any(a.get("requires", {}).get("holding_tag") == "ranged" for a in uses):
        worth *= 1.5
    return min(worth, MAX_WEAPON)


def resist_chance(c: dict, res: dict) -> float:
    """Chance `c` passes a d10 + stat vs dc check (resist_compulsion())."""
    need = res.get("dc", 8) - R.stat(c, res.get("stat", "NRV"))
    return min(1.0, max(0.0, (11 - need) / 10))


def obeyed_turns(turns: int, q: float) -> float:
    """Expected turns a compulsion of `turns` turns is obeyed: the first always, then a resist check (chance q)
    after each turn but the last."""
    return sum((1 - q) ** k for k in range(max(0, turns)))


def obeys(spec: dict, forced: dict | None, a: dict, t: dict | None) -> bool:
    """Whether using `a` on `t` is what the compulsion asks for (resolve.compelled_block(), from the outside)."""
    if a["category"] not in spec["category"] and a["id"] not in spec["actions"]:
        return False
    return forced is None or a.get("target", "opponent") == "self" or t is forced


def compel_worth(a: dict, actor: dict, target: dict, ct: dict | None, scene, sides, lethal) -> tuple[float, float]:
    """(value of compelling `target` with `a`, the obeyed turns gained) when it lands. The value is those turns
    times what obeying costs the defender: their best move now against their best obedient one (the whole turn
    if nothing obeys and the fallback is skip). A compulsion already on them is replaced, so only the turns
    beyond what is left of it count."""
    spec = R.compel_spec(a)
    q = resist_chance(target, spec["resist"])
    left = R.st(target)["conditions"].get("compelled") if R.compulsion(target) else 0
    gain = max(0.0, obeyed_turns(spec["turns"], q) - obeyed_turns(left or 0, q))
    if not gain:
        return 0.0, 0.0
    forced = actor if spec["target"] == "actor" else ct if spec["target"] == "choose" else None
    best, comply = None, None
    for b, t, obj, c2 in options(target, scene, R.all_actions(target), set(), scene, free=True):
        v = value(b, target, t, obj, scene, sides, lethal, ct=c2, shallow=True)
        best = v if best is None else max(best, v)
        if obeys(spec, forced, b, t):
            comply = v if comply is None else max(comply, v)
    best = max(0.0, best or 0.0)
    if comply is None:
        comply = best if spec["fallback"] == "free" else 0.0
    return gain * max(0.0, best - max(0.0, comply)), gain


def value(a: dict, actor: dict, target: dict | None, obj, scene=(), sides=None, lethal=None, why=None,
          ct: dict | None = None, shallow: bool = False) -> float:
    """What using `a` (on `target`; `ct` = who a "choose" compulsion names) is worth to `actor` right now,
    roughly in HP of damage dealt. `why`, if a list, gets (label, amount) parts that add up to the result.
    `shallow` values a compulsion at a flat rate instead of looking at the defender's options (used for the
    defender's own moves inside compel_worth())."""
    parts = why if why is not None else []

    def add(label, x):
        if x:
            parts.append((label, x))

    s = R.st(actor)
    add("stamina", -stamina_cost(actor, a.get("cost", 0)))
    if a.get("target", "opponent") == "self":
        if a.get("vs_clinchers") or "prone" in a.get("remove_self_conditions", []):
            add("getting up" if R.has(actor, "prone") else "not on the ground", 8.0 if R.has(actor, "prone") else -5)
        elif a.get("stamina_gain"):
            low = s["stamina"] <= 3 or (s["stamina"] < s["max_stamina"] / 3)
            add("catching breath" if low else "not winded", 5.0 if low else 0.3)
            add("off balance in reach", -1.0 if R.clinched(actor) else 0)
        elif a.get("picks_up"):
            if obj is None or s.get("holding"):
                add("nothing to pick up", -5)
            else:
                add(f"picks up {obj['name']}", weapon_worth(actor, obj))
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
    conds = []  # the entries of `harm` that are conditions (a buff on an ally is worth more when they can use it)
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
        conds.append(len(harm))
        harm.append((c, chance * harm_of(c)))
    for e in a.get("on_crit", []):
        c = e if isinstance(e, str) else e["cond"]
        if c == "bleeding" or not R.has(target, c):
            conds.append(len(harm))
            harm.append((f"{c} on a crit", crit * harm_of(c)))
    for c in a.get("remove_target_conditions", []):
        if R.has(target, c) and c in R.st(target)["conditions"]:
            harm.append((f"rid of {c}", -p * harm_of(c)))
    if a.get("disarm"):
        harm.append(("disarm", p * (3.0 if ts.get("holding") else -2)))
    if spec := R.submission_spec(a):
        # each hit is worth its share of the payoff (the lock, and passing out if it can), over the hits still needed
        progress = ts.get("submission_progress", 0) if ts.get("submission_by") in (None, actor["name"]) else 0
        end = spec["pass_out"]["at"] if spec.get("pass_out") else spec["lock_at"]
        payoff = LOCK_WORTH + (PASS_OUT_WORTH if spec.get("pass_out") else 0)
        if progress < end:
            harm.append((f"hold ({progress + 1} of {end})", p * payoff / (end - progress)))
    if a.get("compel"):
        if shallow:
            harm.append(("compulsion", p * 3.0 * min(3, R.compel_spec(a)["turns"])))
        else:
            worth, turns = compel_worth(a, actor, target, ct, scene, sides, lethal)
            left = " (already compelled)" if R.compulsion(target) else ""
            harm.append((f"compulsion, {turns:.1f} more turns{left}", p * worth))
            if ct is not None and turns:
                who = "actor" if ct is actor else "ally" if allied(actor, ct, sides) else "enemy"
                add(f"sends them after {ct['name']}", p * turns * TURNED[who])
    total = sum(x for _, x in harm)
    if friend:
        ready = ally_readiness(target, scene, sides)
        for i, (label, x) in enumerate(harm):
            if i in conds and x < 0 and ready != 1.0:
                x, label = x * ready, f"{label} ({'in the fight' if ready > 1 else 'can not use it'})"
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
    if "pinned" in a.get("remove_self_conditions", []) and (cost := hold_cost(actor, scene)):
        add(f"{LATER}out of the hold", p * cost)  # even a long shot beats letting it run
    if a.get("self_damage"):
        add("self damage", -0.5 * a["self_damage"])
    r = R.get_range(actor, target)
    after = range_after(a)
    if not friend:
        if after == "clinch" and r != "clinch":
            add("into a clinch", p * 0.5)  # a step towards a pin
        if after == "striking" and r == "apart":
            add("closing in", 3.0)  # nothing else works from apart
        if after == "apart" and r != "apart":
            add("backing off", -2.0)  # a waste unless a compulsion forces it
    elif after == "striking" and r == "apart" and needs_help(target):
        add("going to help", 2.0)
    return sum(x for _, x in parts)


def held(c: dict) -> bool:
    """Pinned by someone or caught in a submission hold."""
    s = R.st(c)
    return bool(s.get("pinned_by") or s.get("submission_hold"))


def spare(c: dict, stamina: int) -> bool:
    """Someone held down with `stamina` left still has plenty: all they can do with it is struggle."""
    return held(c) and stamina >= R.st(c)["max_stamina"] / 2


def stamina_cost(c: dict, cost: int) -> float:
    """What spending `cost` stamina is worth to `c`: nothing for someone held down with stamina to spare."""
    return 0.0 if spare(c, R.st(c)["stamina"] - cost) else STAMINA_WEIGHT * cost


def hold_cost(c: dict, scene=()) -> float:
    """What staying in the submission hold on `c` costs them from now on: HOLD_TURNS of what it does at the end
    of each of their turns (damage, stamina, conditions), plus PASS_OUT_WORTH if it can choke them out (the
    holder's action, found in `scene`). 0 when they aren't in a hold."""
    hold = R.st(c).get("submission_hold")
    if not hold:
        return 0.0
    h = hold.get("hold") or {}
    per_turn = mean_dice(h.get("damage")) + STAMINA_WEIGHT * h.get("stamina", 0)
    per_turn += sum(harm_of(x) for x, _ in R.cond_entries(h.get("conditions", [])))
    holder = next((o for o in scene if o["name"] == hold.get("by")), None)
    act = next((a for a in R.all_actions(holder) if a["id"] == hold.get("action")), None) if holder else None
    spec = R.submission_spec(act) if act else None
    return HOLD_TURNS * per_turn + (PASS_OUT_WORTH if spec and spec.get("pass_out") else 0.0)


def needs_help(c: dict) -> bool:
    return not R.can_act(c) or R.has(c, "pinned") or bool(R.compulsion(c))


def ally_readiness(c: dict, scene, sides) -> float:
    """How much a buff is worth on ally `c`: little if they can't act, more if an enemy is within their reach."""
    if not R.can_act(c):
        return 0.2
    near = any(
        o is not c and not R.dead(o) and not allied(c, o, sides) and R.get_range(c, o) != "apart" for o in scene
    )
    return 1.5 if near else 1.0


def options(actor: dict, targets, acts: list, env: set, scene: list, free: bool = False, sides=None) -> list:
    """Every legal (action, target, object, compel_target) for the actor; `targets` is whoever they may aim at
    (one opponent in a duel, everyone else in a fight). A pick-up is offered once per kind of object on the
    ground, a "choose" compulsion once per character it may name (the actor first). `free` ignores a compulsion
    the actor is under (what they would do without it). `sides` (the fight's) decide zones of control. Moves are
    judged from where the actor stands: dash and disengage go to their default destination."""
    targets = [targets] if isinstance(targets, dict) else list(targets)
    out = []
    for a in acts:
        if a.get("target", "opponent") == "self":
            if a.get("picks_up"):
                seen = set()
                for obj in R.POOL:
                    key = obj["name"].lower()
                    if key not in seen and legal(a, actor, None, env, obj, scene, None, free, sides):
                        out.append((a, None, obj, None))
                    seen.add(key)
            elif legal(a, actor, None, env, None, scene, None, free, sides):
                out.append((a, None, None, None))
            continue
        spec = R.compel_spec(a)
        named = [None]
        if spec and spec["target"] == "choose":
            named = [actor] + [c for c in scene if c is not actor and not R.dead(c)]
        for t in targets:
            if t is actor or R.dead(t):
                continue
            for ct in named:
                if legal(a, actor, t, env, None, scene, ct, free, sides):
                    out.append((a, t, None, ct))
    return out


def legal(a, actor, t, env, obj, scene, ct, free: bool, sides=None) -> bool:
    if not free:
        return R.why_not(a, actor, t, env, obj, scene, ct, sides=sides) is None
    return (R.why_not_free(a, actor, t, env, obj, scene) is None
            and R.movement_problem(a, actor, t, None, scene, sides, None) is None
            and R.compel_target_problem(a, t, ct) is None)


def choose(opts: list, actor: dict, rng: random.Random, scene=(), sides=None, lethal=None):
    """The duel AI: the best-valued option most of the time, otherwise one of the next best (seeded)."""
    scored = sorted(
        ((value(a, actor, t, obj, scene, sides, lethal, ct=ct), i, (a, t, obj, ct))
         for i, (a, t, obj, ct) in enumerate(opts)),
        key=lambda x: (-x[0], x[1]),
    )
    if len(scored) > 1 and rng.random() < 0.15:
        return rng.choice(scored[1:4])[2]
    return scored[0][2]


# --------------------------------------------------------------------------- lookahead


def trouble(c: dict) -> float:
    """How badly off `c` is, in HP terms: HP lost, the conditions on them (HARM), a pin or a submission on them;
    stamina and a held weapon count for them."""
    s = R.st(c)
    t = s["max_hp"] - s["hp"]
    for cond, timer in s["conditions"].items():
        t += harm_of(cond) * (len(timer) if cond == "bleeding" and isinstance(timer, list) else 1)
    if s.get("pinned_by"):
        t += PIN_TROUBLE
    if s.get("submission_hold"):
        t += HOLD_TROUBLE
    t += PROGRESS_TROUBLE * s.get("submission_progress", 0)
    # held down, stamina beyond half is spare: all they can do with it is struggle (stamina_cost())
    t -= STAMINA_WEIGHT * (min(s["stamina"], s["max_stamina"] / 2) if held(c) else s["stamina"])
    if s.get("holding"):
        t -= weapon_worth(c, s["holding"]) / 2
    return t


def potential(c: dict, scene, env, sides=None, lethal=None) -> float:
    """What `c` could do to an opponent from where they stand: the best shallow value() of their moves at the
    current range that target someone not allied and don't change the range (the flat "closing in" parts of
    value() would inflate it); 0 if they can't act or have none."""
    if not R.can_act(c):
        return 0.0
    foes = [o for o in scene if o is not c and not allied(c, o, sides)]
    best = 0.0
    for a, t, obj, ct in options(c, foes, R.all_actions(c), env or set(), list(scene), sides=sides):
        if t is None or range_after(a):
            continue
        best = max(best, value(a, c, t, obj, scene, sides, lethal, ct=ct, shallow=True))
    return best


def situation_key(scene) -> str:
    """Everything that decides what the fighters can do and how well (for caching potential())."""
    return repr([(c["name"], R.st(c)) for c in scene]) + repr(sorted(o["name"] for o in R.POOL))


def evaluate(actor: dict, scene, sides=None, lethal=None, env=None, cache: dict | None = None) -> float:
    """The scene from `actor`'s side: how badly off the enemies are, minus how badly off the actor and their
    allies are. An enemy the actor is done with (lethality) counts as just done, however much more they took;
    one killed when the actor's lethality stops short of that costs DONE_PENALTY. Plus the position term:
    POSITION_WEIGHT times the potential() of the actor's side minus the enemies' (with `env`; `cache` keeps
    potentials by situation)."""
    level = lethality_of(actor, lethal)
    total = 0.0
    if env is not None:
        key = situation_key(scene)
        pos = 0.0
        for c in scene:
            k = (key, c["name"])
            if cache is None or k not in cache:
                p = potential(c, scene, env, sides, lethal)
                if cache is not None:
                    cache[k] = p
            else:
                p = cache[k]
            pos += p if allied(actor, c, sides) else -p
        total += POSITION_WEIGHT * pos
    for c in scene:
        if allied(actor, c, sides):
            total -= trouble(c)
            continue
        if R.dead(c) and level != "dead":
            total -= DONE_PENALTY
        total += R.st(c)["max_hp"] - goal_hp(c, level) + HARM["down"] if done_with(c, level) else trouble(c)
    return total


def lookahead(r: dict, actor: dict, scene: list, sides=None, lethal=None, runs: int = SIM_RUNS,
              seed: int = SIM_SEED, env=None, cache: dict | None = None) -> list[float]:
    """Play suggestion `r` `runs` times through resolve() on copies of the scene (R.fork()) and return the change
    of evaluate() in each run. Run i uses seed + i for every move, so moves are compared on the same dice (as far
    as they draw the same number of dice). The ground pool is restored."""
    where = {id(c): i for i, c in enumerate(scene)}
    pick = lambda copies, c: None if c is None else copies[where[id(c)]]  # noqa: E731
    before = evaluate(actor, scene, sides, lethal, env, cache)
    saved = list(R.POOL)
    out = []
    try:
        for i in range(runs):
            copies = R.fork(scene)
            me = copies[where[id(actor)]]
            R.POOL[:] = saved
            ev = R.resolve(me, r["action"], pick(copies, r["target"]), r["object"], random.Random(seed + i), copies,
                           pick(copies, r["compel_target"]), sides=sides)
            R.cleanup(copies)
            out.append((-20.0 if ev.get("fled") else evaluate(me, copies, sides, lethal, env, cache)) - before)
    finally:
        R.POOL[:] = saved
    return out


def apart(a: list[float], b: list[float]) -> bool:
    """Whether two moves' playouts (run by run, on the same seeds) differ by more than their noise: the mean
    difference beyond NOISE standard errors of it. Moves that draw a different number of dice don't see the same
    rolls (an escape attempt rolls before the hold's damage), so close results can be luck."""
    d = [x - y for x, y in zip(a, b, strict=True)]
    mean = sum(d) / len(d)
    var = sum((x - mean) ** 2 for x in d) / max(1, len(d) - 1)
    return abs(mean) > NOISE * (var / len(d)) ** 0.5


def suggest(actor: dict, scene: list, env: set, sides=None, lethal=None, acts=None, deep: bool = True) -> list[dict]:
    """Every legal move for `actor`, best first: {action, target, object, compel_target, score, parts}. `parts`
    are the (label, amount) pieces of the heuristic score, to explain the pick. With `deep`, the SIM_TOP best
    are played out (lookahead()): they come first, ranked by that (`simulated` true, `heuristic` the old score),
    except that the ones within the noise of the best (apart()) are ordered by the heuristic (`tied` true)."""
    acts = R.all_actions(actor) if acts is None else acts
    scene = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    ranked = []
    for i, (a, t, obj, ct) in enumerate(options(actor, scene, acts, env, scene, sides=sides)):
        parts: list = []
        score = value(a, actor, t, obj, scene, sides, lethal, parts, ct=ct)
        ranked.append({"action": a, "target": t, "object": obj, "compel_target": ct, "score": score,
                       "parts": parts, "_i": i})
    ranked.sort(key=lambda r: (-r["score"], r["_i"]))
    if deep:
        top = ranked[:SIM_TOP]
        runs = {}
        cache: dict = {}
        for r in top:
            r["heuristic"], r["simulated"] = r["score"], True
            # the playout sees this turn; what value() says about the turns after it is added on
            later = sum(x for label, x in r["parts"] if label.startswith(LATER))
            runs[r["_i"]] = [x + later for x in lookahead(r, actor, scene, sides, lethal, env=env, cache=cache)]
            r["score"] = sum(runs[r["_i"]]) / len(runs[r["_i"]])
        top.sort(key=lambda r: (-r["score"], r["_i"]))
        # the moves the playout can't tell from the best one (exact ties, e.g. who a compulsion names, or within
        # the noise): the heuristic orders them, ahead of the rest
        tied = [r for r in top if not apart(runs[r["_i"]], runs[top[0]["_i"]])]
        tied.sort(key=lambda r: (-r["heuristic"], r["_i"]))
        for r in tied[1:]:
            r["tied"] = True
        ranked[:SIM_TOP] = tied + [r for r in top if r not in tied]
    return ranked


def explain(r: dict, top: int = 4) -> str:
    """One line: the move, its score and the biggest parts of it."""
    who = f" on {r['target']['name']}" if r["target"] is not None else ""
    if r.get("compel_target") is not None:
        who += f" (after {r['compel_target']['name']})"
    bits = ", ".join(f"{lab} {x:+.1f}" for lab, x in sorted(r["parts"], key=lambda p: -abs(p[1]))[:top])
    if r.get("simulated"):
        close = ", too close to call" if r.get("tied") else ""
        return f"{r['action']['name']}{who}: {r['score']:+.1f} played out{close} (heuristic {r['heuristic']:.1f}: {bits})"
    return f"{r['action']['name']}{who}: {r['score']:.1f} ({bits})"
