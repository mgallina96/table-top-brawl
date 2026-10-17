#!/usr/bin/env python3
"""How strong is a character: simulated duels against a ladder of reference opponents (stdlib only).

    uv run python rating.py fighters/x.json [more.json ...] [--creature wolf ...] [-n DUELS]

The ladder: humanoids with every stat at N (1-20, the engine's range) and only the common pool. A character's rating is the
level L at which it wins half its duels (interpolated between rungs), so it reads like a stat average: 5 is
an "average" person, and 6 x L is the stat sum it fights like (the builder's tiers: frail 24, average 30, fit
33, trained 36, elite 40). Both sides are played by the same simple AI (ai.py), so the number is relative:
it says how a character compares, not how a person would play them.

A duel ends when someone is down, dead or out cold (a win for the other) or flees (a loss); MAX_TURNS without
that is a draw (half a win). Seeds are fixed, so the same sheet always gets the same rating and an edit shows
its real effect. The duels at level 5 also give the breakdown: damage dealt and taken per turn, how fights are
won and lost, and which actions the AI picked most (the most useful part for design).

Library: rate(char, pool) -> dict, duel(a, b, seed, pool) -> dict.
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

import ai as AI
import balance as B
import resolve as R

DUELS = 60  # per rung
MAX_TURNS = 120  # both fighters' turns together
LEVELS = range(R.STAT_MIN + 1, R.STAT_MAX + 1)  # the ladder: every stat at 1 ... 20
BIG_STEP = 3  # rungs skipped while the score is one-sided (>= 90% or <= 10%)
REFERENCE = 5  # the rung the breakdown comes from
TIER_SUMS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}

DUEL_GAP = 4  # cells between the two duellists at the start
DUEL_SIDES = {"Fighter": "fighter", "Opponent": "opponent"}  # whatever side their sheets name, they're enemies here

# the AI that plays both sides lives in ai.py (fight.py's "AI suggest" uses the same one)
actions_for, choose, options, moves, value = AI.actions_for, AI.choose, AI.options, AI.moves, AI.value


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


def pick_choose(actor: dict, foe: dict, acts: list, scene: list, grid: dict, rng: random.Random,
                memory: AI.Repeats) -> AI.Move:
    """The duel AI as it is: moves(), then choose() (the heuristic, the best most of the time, seeded)."""
    opts = AI.moves(actor, foe, acts, set(), scene, sides=DUEL_SIDES, grid=grid)
    return AI.choose(opts, actor, rng, scene, DUEL_SIDES, grid=grid)


class PickBest:
    """A duel picker that always takes the heuristic's best move (choose() without the random pick; the duel's rng
    only rolls dice)."""

    def __call__(self, actor, foe, acts, scene, grid, rng, memory) -> AI.Move:
        opts = AI.moves(actor, foe, acts, set(), scene, sides=DUEL_SIDES, grid=grid)
        scored = sorted(((AI.value(m.action, actor, m.target, m.object, scene, DUEL_SIDES, ct=m.compel_target,
                                   to=m.to, extra=m.extra, grid=grid), i, m) for i, m in enumerate(opts)),
                        key=lambda x: (-x[0], x[1]))
        return scored[0][2]


class PickSuggest:
    """A duel picker that plays suggest()'s first move with `budget`, after the duel's repeat penalty (`memory`;
    `repeats` False: without it).
    A plain object, so it pickles into the rating's worker processes."""

    def __init__(self, budget: AI.Budget, repeats: bool = True):
        self.budget, self.repeats = budget, repeats

    def __call__(self, actor, foe, acts, scene, grid, rng, memory) -> AI.Move:
        ranked = AI.suggest(actor, scene, set(), DUEL_SIDES, acts=acts, grid=grid, budget=self.budget)
        if self.repeats:
            ranked = memory.rank(ranked, actor["name"], memory.fingerprint(actor, scene, DUEL_SIDES, grid))
        r = ranked[0]
        return AI.Move(r["action"], r["target"], r["object"], r["compel_target"], r.get("to"), r.get("away"),
                       r.get("land"))


def duel(a: dict, b: dict, seed: int, pool, max_turns: int = MAX_TURNS, picker=None) -> dict:
    """One fight between fresh copies of `a` and `b`. Returns {winner: 0|1|None, how, turns, dealt, taken,
    used (Counter of a's actions)}. `picker(actor, foe, acts, scene, grid, rng, memory)` chooses each turn's Move
    (default pick_choose(), today's duel AI); a pair (for a, for b) gives each side its own. `memory` is the duel's
    ai.Repeats, which records every move played."""
    pa, pb = picker if isinstance(picker, tuple) else (picker, picker)
    pickers = {"Fighter": pa or pick_choose, "Opponent": pb or pick_choose}
    memory = AI.Repeats()
    rng = random.Random(seed)
    x, y = fresh(a, "Fighter"), fresh(b, "Opponent")
    acts = {"Fighter": actions_for(x, pool), "Opponent": actions_for(y, pool)}
    scene = [x, y]
    grid = R.default_grid()
    sx, sy = R.start_cell(grid)
    west, east = (x, y) if seed % 2 == 0 else (y, x)  # who starts on the west side alternates between duels
    R.place(west, (sx, sy), [], grid)
    R.place(east, (sx + DUEL_GAP, sy), [west], grid)  # on the arena, out of reach: closing in is part of the duel
    order = sorted(scene, key=lambda c: (rng.randint(1, 10) + R.initiative_of(c), rng.random()), reverse=True)
    saved = list(R.POOL)
    R.POOL[:] = []
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    with AI.situation():
        try:
            for turn in range(max_turns):
                actor = order[turn % 2]
                foe = y if actor is x else x
                res["turns"] = turn + 1
                if not R.can_act(actor) or R.compel_stuck(actor, set(), scene):
                    R.upkeep(actor, rng)
                    R.cleanup(scene)
                else:
                    m = pickers[actor["name"]](actor, foe, acts[actor["name"]], scene, grid, rng, memory)
                    a_ = m.action
                    memory.record(actor["name"], a_["id"], memory.fingerprint(actor, scene, DUEL_SIDES, grid))
                    hp = R.st(foe)["hp"]
                    ev = R.resolve(actor, a_, m.target, m.object, rng, scene, m.compel_target, to=m.to, away=m.away,
                                   sides=DUEL_SIDES, grid=grid, land=m.land)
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


def duel_task(args: tuple) -> dict:
    """One rating duel in a worker process: everything comes in the arguments (nothing is loaded or opened)."""
    char, opp, seed, pool, picker = args
    return duel(char, opp, seed, pool, picker=picker)


def pool_for(jobs: int):
    """A process pool for `jobs` > 1 (None: play in this process)."""
    if jobs <= 1:
        return None
    from concurrent.futures import ProcessPoolExecutor
    return ProcessPoolExecutor(jobs)


def rung(char: dict, level: int, pool, n: int, seed: int = 0, stop=None, picker=None, jobs: int = 1,
         executor=None) -> dict | None:
    """n duels against baseline(level): {level, score (wins + draws/2, as a share), results}. None if stopped.
    With `jobs` > 1 (or an `executor` to reuse) the duels run in worker processes; the results are kept in duel
    order, so the rung is the same for any number of jobs."""
    opp = B.baseline(level)
    seeds = [seed + 1000 * level + i for i in range(n)]
    own = executor is None and jobs > 1
    ex = pool_for(jobs) if own else executor
    if ex is None:
        results = []
        for s in seeds:
            if stop and stop():
                return None
            results.append(duel(char, opp, s, pool, picker=picker))
    else:
        from concurrent.futures import FIRST_COMPLETED, wait
        try:
            futs = [ex.submit(duel_task, (char, opp, s, pool, picker)) for s in seeds]
            pending = set(futs)
            while pending:
                done, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
                if stop and stop():
                    for f in futs:
                        f.cancel()
                    return None
            results = [f.result() for f in futs]
        finally:
            if own:
                ex.shutdown(wait=True, cancel_futures=True)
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


def rate(char: dict, pool=None, n: int | None = None, seed: int = 0, stop=None, progress=None, picker=None,
         jobs: int = 1) -> dict | None:
    """The character's rating: {level (equivalent stat level, interpolated), low/high (the uncertainty),
    stat_sum (6 x level), tier (the closest builder tier), rungs {level: score}, breakdown (vs level 5)}.
    `stop()` aborts (returns None); `progress(partial)` is called after every rung. `picker`: see duel(). `jobs`
    > 1 plays each rung's duels in that many processes (one pool for the whole ladder): the same result."""
    pool = R.common_actions() if pool is None else pool
    n = n or DUELS
    ex = pool_for(jobs)
    try:
        return ladder(char, pool, n, seed, stop, progress, picker, ex)
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)


def ladder(char, pool, n, seed, stop, progress, picker, ex) -> dict | None:
    rungs: dict[int, dict] = {}

    def run(level):
        if level not in rungs:
            r = rung(char, level, pool, n, seed, stop, picker, executor=ex)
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
