#!/usr/bin/env python3
"""How strong is a character: simulated duels against a ladder of reference opponents (stdlib only).

    uv run fights-rating data/fighters/x.json [more.json ...] [--creature wolf ...] [-n DUELS] [-j JOBS] [--report]

The ladder: humanoids with every stat at N (1-20, the engine's range) and only the common pool. A character's rating is the
level L at which it wins half its duels (interpolated between rungs), so it reads like a stat average: 5 is
an "average" person, and 6 x L is the stat sum it fights like (the builder's tiers: frail 24, average 30, fit
33, trained 36, elite 40). Both sides are played by the same AI (ai.py's choose(): the heuristic's best move,
no lookahead, no repeat penalty), so the number is relative: it says how a character compares, not how a person
would play them. The tiers are a builder's budget, not a requirement: --report shows a sheet's level next to its
tier and stat sum. Duels run in parallel processes (-j, default the CPU count) with the same result for any number.

A duel ends when someone is down, dead or out cold (a win for the other) or flees (a loss); MAX_TURNS without
that is a draw (half a win). Seeds are fixed, so the same sheet always gets the same rating and an edit shows
its real effect. The duels at level 5 also give the breakdown: damage dealt and taken per turn, how fights are
won and lost, and which actions the AI picked most (the most useful part for design).

Library: rate(char, pool) -> dict, duel(a, b, seed, pool) -> dict.
"""  # noqa: E501  the --help text, printed as is (RawDescriptionHelpFormatter)

from __future__ import annotations

import argparse
import copy
import itertools
import json
import os
import sys
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import dice as D
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Executor

DUELS = 60  # per rung
MAX_TURNS = 120  # both fighters' turns together
LEVELS = range(R.STAT_MIN + 1, R.STAT_MAX + 1)  # the ladder: every stat at 1 ... 20
BIG_STEP = 3  # rungs skipped while the score is one-sided (>= 90% or <= 10%)
REFERENCE = 5  # the rung the breakdown comes from
TIER_SUMS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}

EVEN = 0.5  # the score of a fighter as strong as the rung: the estimate is where the score crosses it
LOPSIDED_LOW, LOPSIDED_HIGH = 0.1, 0.9  # a score outside these is one-sided (BIG_STEP)
DUEL_GAP = 4  # cells between the two duellists at the start
DUEL_SIDES = {"fighter": "fighter", "opponent": "opponent"}  # by the copies' ids: whatever side their sheets name,
# they're enemies here

# the AI that plays both sides lives in ai.py (fight.py's "AI suggest" uses the same one)
actions_for, choose, options, moves, value = AI.actions_for, AI.choose, AI.options, AI.moves, AI.value


# --------------------------------------------------------------------------- duels


def fresh(c: dict, name: str) -> dict:
    """A fresh copy of sheet `c` named `name`, for a duel (its own actions included); its id is the name's slug."""
    out = B.fighter(c, name)
    out["actions"] = copy.deepcopy(c.get("actions", []))
    return out


def out_of_it(c: dict) -> str | None:
    """Why `c` is out of the duel (dead, down, out cold), or None."""
    s = R.st(c)
    if R.dead(c):
        return "dead"
    if s["hp"] <= 0:
        return "down"
    if "unconscious" in s["conditions"]:
        return "out cold"
    return None


def pick_choose(actor: dict, foe: dict, acts: list, scene: list, grid: dict, dice: D.Dice) -> AI.Move:  # noqa: PLR0917  the picker protocol: play_turn() calls picker(actor, foe, acts, scene, grid, dice)
    """The duel AI: moves(), then choose() (the heuristic's best move, ties by option order; the dice are not used)."""
    opts = AI.moves(actor, foe, acts, set(), scene, sides=DUEL_SIDES, grid=grid)
    return AI.choose(opts, actor, dice, scene, DUEL_SIDES, grid=grid)


class PickSuggest:
    """A duel picker that plays suggest()'s first move with `budget`.

    A duel picker that plays suggest()'s first move with `budget` (tests/bench_rating.py's lookahead candidates),
    with the repeat penalty of its own ai.Repeats when `repeats` (new_duel() starts it afresh). A plain object, so
    it pickles into the rating's worker processes. Ratings don't use it: measured, it buys no strength.
    """

    def __init__(self, budget: AI.Budget, *, repeats: bool = True) -> None:
        """Set up the picker with `budget`, and its repeat memory when `repeats`."""
        self.budget, self.repeats = budget, repeats
        self.memory = AI.Repeats()

    def new_duel(self) -> None:
        """A duel starts: the repeat memory starts afresh."""
        self.memory = AI.Repeats()

    def __call__(
        self, actor: dict, _foe: dict, acts: list[dict], scene: list[dict], grid: dict, _rng: D.Dice
    ) -> AI.Move:
        """The Move for `actor` this turn: suggest()'s first, after the repeat penalty."""
        ranked = AI.suggest(actor, scene, set(), DUEL_SIDES, acts=acts, grid=grid, budget=self.budget)
        if self.repeats:
            fp = self.memory.fingerprint(actor, scene, DUEL_SIDES, grid)
            ranked = self.memory.rank(ranked, R.fid(actor), fp)
            self.memory.record(R.fid(actor), ranked[0]["action"]["id"], fp)
        r = ranked[0]
        return AI.Move(
            r["action"],
            r["target"],
            r["object"],
            r["compel_target"],
            r.get("to"),
            r.get("away"),
            r.get("land"),
            then=r.get("then"),
        )


def duel(
    a: dict,
    b: dict,
    seed: int,
    pool: list[dict],
    max_turns: int = MAX_TURNS,
    *,
    picker: Callable[..., AI.Move] | tuple | None = None,
) -> dict:
    """One fight between fresh copies of `a` and `b`, and how it went.

    One fight between fresh copies of `a` and `b`. Returns {winner: 0|1|None, how, turns, dealt, taken,
    used (Counter of a's actions)}. `picker(actor, foe, acts, scene, grid, dice)` chooses each turn's Move
    (default pick_choose(), the rating's AI: the best move, no repeat penalty); a pair (for a, for b) gives each
    side its own; a picker with a new_duel() method is told when a duel starts.
    """
    pa, pb = picker if isinstance(picker, tuple) else (picker, picker)
    pickers = {"fighter": pa or pick_choose, "opponent": pb or pick_choose}
    for p in {id(p): p for p in pickers.values()}.values():
        if hasattr(p, "new_duel"):
            p.new_duel()
    dice = D.Dice(seed)
    x, y = fresh(a, "Fighter"), fresh(b, "Opponent")
    acts = {"fighter": actions_for(x, pool), "opponent": actions_for(y, pool)}
    scene = [x, y]
    grid = R.default_grid()
    sx, sy = R.start_cell(grid)
    west, east = (x, y) if seed % 2 == 0 else (y, x)  # who starts on the west side alternates between duels
    R.place(west, (sx, sy), [], grid)
    R.place(east, (sx + DUEL_GAP, sy), [west], grid)  # on the arena, out of reach: closing in is part of the duel
    order = sorted(
        scene,
        key=lambda c: (dice.roll("initiative", c) + R.initiative_of(c), dice.tiebreak("initiative", c)),
        reverse=True,
    )
    saved, traps = list(R.POOL), R.save_traps()
    R.POOL[:] = []
    R.clear_traps()  # the duel's arena is a fresh room
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    with AI.situation(), AI.neutral_styles():  # a rating measures the sheet, not the AI's taste for its style
        try:
            for turn in range(max_turns):
                actor = order[turn % 2]
                foe = y if actor is x else x
                res["turns"] = turn + 1
                hp = R.st(foe)["hp"]
                ev = AI.play_turn(
                    actor,
                    scene,
                    dice,
                    DUEL_SIDES,
                    env=set(),
                    grid=grid,
                    acts=acts[R.fid(actor)],
                    picker=pickers[R.fid(actor)],
                    targets=foe,
                )
                if ev is not None:
                    if actor is x:
                        res["used"][ev["action"]] += 1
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
            R.restore_traps(traps)
    return res


def duel_task(args: tuple) -> dict:
    """One rating duel in a worker process: everything comes in the arguments (nothing is loaded or opened)."""
    char, opp, seed, pool, picker = args
    return duel(char, opp, seed, pool, picker=picker)


def pool_for(jobs: int) -> ProcessPoolExecutor | None:
    """A process pool for `jobs` > 1 (None: play in this process)."""
    if jobs <= 1:
        return None
    return ProcessPoolExecutor(jobs)


def rung(
    char: dict,
    level: int,
    pool: list[dict],
    n: int,
    seed: int = 0,
    *,
    stop: Callable[[], bool] | None = None,
    picker: Callable[..., AI.Move] | tuple | None = None,
    jobs: int = 1,
    executor: Executor | None = None,
) -> dict | None:
    """The duels against baseline(level), and the share of them won. None if stopped.

    n duels against baseline(level): {level, score (wins + draws/2, as a share), results}. None if stopped.
    With `jobs` > 1 (or an `executor` to reuse) the duels run in worker processes; the results are kept in duel
    order, so the rung is the same for any number of jobs.
    """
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
        try:
            futs = [ex.submit(duel_task, (char, opp, s, pool, picker)) for s in seeds]
            pending = set(futs)
            while pending:
                _done, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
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
    """What a rung's duels say: won, lost and drawn shares, turns, damage per turn, actions used."""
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


FIXED_UNRATED = "fixed creatures aren't rated: they don't duel"


def rate(
    char: dict,
    pool: list[dict] | None = None,
    n: int | None = None,
    seed: int = 0,
    stop: Callable[[], bool] | None = None,
    *,
    progress: Callable[[dict], None] | None = None,
    picker: Callable[..., AI.Move] | tuple | None = None,
    jobs: int = 1,
) -> dict | None:
    """The character's rating: the stat level they fight like, with its range and breakdown.

    The character's rating: {level (equivalent stat level, interpolated), low/high (the uncertainty),
    stat_sum (6 x level), tier (the closest builder tier), rungs {level: score}, breakdown (vs level 5)}.
    `stop()` aborts (returns None); `progress(partial)` is called after every rung. `picker`: see duel(). `jobs`
    > 1 plays each rung's duels in that many processes (one pool for the whole ladder): the same result.
    A fixed creature (a trap) isn't rated: {"error": FIXED_UNRATED}.
    """
    if R.fixed(char):
        return {"error": FIXED_UNRATED}
    pool = R.common_actions() if pool is None else pool
    n = n or DUELS
    ex = pool_for(jobs)
    try:
        return ladder(char, pool, n, seed, stop, progress=progress, picker=picker, ex=ex)
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)


def ladder(
    char: dict,
    pool: list[dict],
    n: int,
    seed: int,
    stop: Callable[[], bool] | None,
    *,
    progress: Callable[[dict], None] | None,
    picker: Callable[..., AI.Move] | tuple | None,
    ex: Executor | None,
) -> dict | None:
    """rate()'s walk up or down the ladder from REFERENCE until the score crosses 50%."""
    rungs: dict[int, dict] = {}

    def run(level: int) -> dict | None:
        if level not in rungs:
            r = rung(char, level, pool, n, seed, stop=stop, picker=picker, executor=ex)
            if r is None:
                return None
            rungs[level] = r
            if progress:
                progress({"rungs": {k: v["score"] for k, v in rungs.items()}})
        return rungs[level]

    if run(REFERENCE) is None:
        return None
    way = 1 if rungs[REFERENCE]["score"] >= EVEN else -1
    level = REFERENCE
    while True:  # walk until the score crosses 50%: big steps while it's one-sided, then rung by rung
        lopsided = not LOPSIDED_LOW < rungs[level]["score"] < LOPSIDED_HIGH
        nxt = min(LEVELS[-1], max(LEVELS[0], level + way * (BIG_STEP if lopsided else 1)))
        if nxt == level:
            break
        r = run(nxt)
        if r is None:
            return None
        if (r["score"] < EVEN) == (way > 0):  # crossed: fill in the rungs jumped over, for a close estimate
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
    """The level where the score crosses 50%, with a rough range.

    The level where the score crosses 50% (linear between the two rungs around it), with a rough range from
    the binomial error of those rungs.
    """

    def cross(sc: dict) -> float:
        ks = sorted(sc)
        for lo, hi in itertools.pairwise(ks):
            if (sc[lo] - EVEN) * (sc[hi] - EVEN) <= 0 and sc[lo] != sc[hi]:
                return lo + (sc[lo] - EVEN) / (sc[lo] - sc[hi]) * (hi - lo)
        if all(v >= EVEN for v in sc.values()):  # off the ladder: half a level beyond its end
            return float(ks[-1]) + (0.5 if sc[ks[-1]] > EVEN else 0)
        return float(ks[0]) - (0.5 if sc[ks[0]] < EVEN else 0)

    err = (0.25 / n) ** 0.5
    level = cross(scores)
    a = cross({k: min(1, v + err) for k, v in scores.items()})
    b = cross({k: max(0, v - err) for k, v in scores.items()})
    beyond = (
        "above"
        if all(v > EVEN for v in scores.values()) and max(scores) == LEVELS[-1]
        else ("below" if all(v < EVEN for v in scores.values()) and min(scores) == LEVELS[0] else None)
    )
    return {"level": round(level, 1), "low": round(min(a, b), 1), "high": round(max(a, b), 1), "beyond": beyond}


# --------------------------------------------------------------------------- cli


def describe(name: str, r: dict) -> str:
    """The command line's two lines for a rating."""
    bd = r["breakdown"]
    top = ", ".join(f"{k} {v:.0%}" for k, v in bd["used"][:5])
    edge = {"above": " (beats every rung)", "below": " (loses to every rung)"}.get(r["beyond"], "")
    return (
        f"{name:<24} level {r['level']:>4} ({r['low']}-{r['high']}){edge}  ~ stat sum {r['stat_sum']} ({r['tier']})\n"
        f"{'':<24} vs level {REFERENCE}: won {bd['won']:.0%} lost {bd['lost']:.0%} drawn {bd['drawn']:.0%}, "
        f"deals {bd['dealt_per_turn']:.1f}/turn, takes {bd['taken_per_turn']:.1f}/turn; uses {top}"
    )


def stat_sum(c: dict) -> int:
    """The sum of the sheet's stats."""
    return sum(c.get("stats", {}).values())


def report_line(name: str, c: dict, r: dict) -> str:
    """One row of --report: the level next to the sheet's own tier and stat sum.

    One row of --report: the level next to the sheet's own tier and stat sum, so a sheet whose level differs
    from its tier stands out.
    """
    edge = {"above": "+", "below": "-"}.get(r["beyond"], "")
    return (
        f"{name:<24} {c.get('tier') or '-':<9} {stat_sum(c):>5}  {r['level']:>5}{edge:<1} "
        f"({r['low']}-{r['high']}){'':<2} {r['stat_sum']:>4}  {r['tier']}"
    )


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="character sheets: files or fighters' names")
    p.add_argument("--creature", action="append", default=[], metavar="ID", help="rate a common creature")
    p.add_argument("--level", type=int, action="append", default=[], help="rate a baseline with every stat at N")
    p.add_argument("-n", type=int, default=DUELS, help=f"duels per rung (default {DUELS})")
    p.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=os.cpu_count() or 1,
        help="duels played at once, in worker processes (default: the CPU count; the same result for any)",
    )
    p.add_argument(
        "--report",
        action="store_true",
        help="one line per sheet: its tier and stat sum next to the level, the rated stat sum and tier",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    """The command line: rate every sheet, creature and baseline given, and print each."""
    p = parser()
    args = p.parse_args(argv)
    sheets = [json.loads(Path(FN.lookup(f, R.FIGHTERS_PATH)).read_text(encoding="utf-8")) for f in args.files]
    chars = [(str(c.get("name") or Path(f).stem), c) for f, c in zip(args.files, sheets, strict=True)]
    chars += [(cid, R.creature_sheet(R.creature_template(cid), cid)) for cid in args.creature]
    chars += [(f"baseline {lv}", B.baseline(lv)) for lv in args.level]
    jobs = max(1, args.jobs)
    if args.report:
        print(f"{'':<24} {'tier':<9} {'stats':>5}  {'level':>6} {'(range)':<12} {'~sum':>4}  rated as")
    for name, c in chars:
        r = rate(c, n=args.n, jobs=jobs)
        if "error" in r:  # a fixed creature: the reason, and on with the others
            print(f"{name}: {r['error']}", flush=True)
        elif args.report:
            print(report_line(name, c, r), flush=True)
        else:
            tier = f" [{c['tier']}]" if c.get("tier") else ""
            print(describe(name + tier, r), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
