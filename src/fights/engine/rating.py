#!/usr/bin/env python3
"""How strong is a character: simulated duels against a ladder of reference opponents (stdlib only).

    uv run fights-rating <setting>/fighters/x.json [more.json ...] [--creature wolf ...] [-n DUELS] [-j JOBS] [--report]
    uv run fights-rating --party NAME [--party NAME ...] [--scenario NAME [--quick]]    a party's level, a difficulty
    uv run fights-rating --scenario NAME [--size N]                                      a scenario's level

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

Library: rate(char, pool) -> dict, duel(a, b, seed, pool) -> dict, walk(rung) (the ladder's walk, shared with
difficulty.py's party and scenario levels), roster(), gated(), matched_tags(). Parties, scenarios and packs:
difficulty.py; the playouts and skirmishes: playout.py.
"""  # noqa: E501  the --help text, printed as is (RawDescriptionHelpFormatter)

from __future__ import annotations

import argparse
import copy
import functools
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
from fights.engine import events as EV
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.steps import PREDICATES, Check

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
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
ROSTER_DUELS = 20  # per member of a roster comparison
ROSTER_SEED = 7_000_000  # a roster's seeds: seed + ROSTER_SEED + 1000 * member + i (never a ladder's)
GATE_KEYS = frozenset({"target_tags", "target_tags_any", "target_type", "target_size", "target_vs_self"})  # gated()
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


def pick_choose(  # noqa: PLR0917  the picker protocol: play_turn() calls picker(actor, foe, acts, scene, grid, dice)
    actor: dict, foe: dict, acts: list, scene: list, grid: dict, dice: D.Dice, env: Iterable[str] = ()
) -> AI.Move:
    """The duel AI: moves(), then choose() (the heuristic's best move, ties by option order; the dice are not used).

    `env`: the scene tags the moves are checked against (none by default).
    """
    opts = AI.moves(actor, foe, acts, set(env), scene, sides=DUEL_SIDES, grid=grid)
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
            aim=r.get("aim"),
            targets=r.get("targets"),
            aims=r.get("aims"),
        )


def duel(
    a: dict,
    b: dict,
    seed: int,
    pool: list[dict],
    max_turns: int = MAX_TURNS,
    *,
    picker: Callable[..., AI.Move] | tuple | None = None,
    grid: dict | None = None,
    env: Iterable[str] = (),
) -> dict:
    """One fight between fresh copies of `a` and `b`, and how it went.

    One fight between fresh copies of `a` and `b`. Returns {winner: 0|1|None, how, turns, dealt, taken,
    used (Counter of a's actions)}. `picker(actor, foe, acts, scene, grid, dice)` chooses each turn's Move
    (default pick_choose(), the rating's AI: the best move, no repeat penalty); a pair (for a, for b) gives each
    side its own; a picker with a new_duel() method is told when a duel starts. `grid`: the map (default the arena),
    `env`: the scene tags, given to the fight's state and the default picker (default none).
    """
    pa, pb = picker if isinstance(picker, tuple) else (picker, picker)
    tags = frozenset(env)
    default = functools.partial(pick_choose, env=tags) if tags else pick_choose
    pickers = {"fighter": pa or default, "opponent": pb or default}
    for p in {id(p): p for p in pickers.values()}.values():
        if hasattr(p, "new_duel"):
            p.new_duel()
    dice = D.Dice(seed)
    x, y = fresh(a, "Fighter"), fresh(b, "Opponent")
    acts = {"fighter": actions_for(x, pool), "opponent": actions_for(y, pool)}
    grid = R.default_grid() if grid is None else grid
    state = R.new_state(R.make_defs([x, y], grid), [R.fid(x), R.fid(y)]).replace(sides=DUEL_SIDES)
    if tags:
        state = state.replace(env=tags)
    sx, sy = R.start_cell(grid)
    west, east = (x, y) if seed % 2 == 0 else (y, x)  # who starts on the west side alternates between duels
    state = R.place(state, R.fid(west), (sx, sy))
    view = state.view()  # on the arena, out of reach: closing in is part of the duel (on a map: the nearest free cell)
    cell = PO.free_near(view.by_id[R.fid(east)], (sx + DUEL_GAP, sy), view.fighters, grid)
    state = R.place(state, R.fid(east), cell)
    order = sorted(
        [x, y],
        key=lambda c: (dice.roll("initiative", c) + R.initiative_of(c), dice.tiebreak("initiative", c)),
        reverse=True,
    )
    res = {"winner": None, "how": "draw", "turns": 0, "dealt": 0, "taken": 0, "used": Counter(), "own_turns": 0}
    ids = (R.fid(x), R.fid(y))
    # a rating measures the sheet, not the AI's taste for its style or its attitude: everyone plays aggressive
    with AI.situation(), AI.neutral_styles(), AI.all_aggressive():
        for turn in range(max_turns):
            actor = order[turn % 2]
            foe_id = ids[1] if actor is x else ids[0]
            res["turns"] = turn + 1
            hp = state.fighters[foe_id]["hp"]
            state, ev = AI.play_turn(
                state, R.fid(actor), dice, acts=acts[R.fid(actor)], picker=pickers[R.fid(actor)], targets=[foe_id]
            )
            if ev is not None:
                if actor is x:
                    res["used"][ev.action] += 1
                    res["own_turns"] += 1
                    res["dealt"] += max(0, hp - state.fighters[foe_id]["hp"])
                else:
                    res["taken"] += max(0, hp - state.fighters[foe_id]["hp"])
                if ev.has(EV.Fled):
                    res["winner"] = 1 if actor is x else 0
                    res["how"] = "fled"
                    break
            for i, c in enumerate(state.view().fighters):
                if how := out_of_it(c):
                    res["winner"], res["how"] = 1 - i, how
                    break
            if res["winner"] is not None:
                break
    return res


def duel_task(args: tuple) -> dict:
    """One rating duel in a worker process: everything comes in the arguments (nothing is loaded or opened)."""
    char, opp, seed, pool, picker, grid, env = args
    return duel(char, opp, seed, pool, picker=picker, grid=grid, env=env)


def pool_for(jobs: int) -> ProcessPoolExecutor | None:
    """A process pool for `jobs` > 1 (None: play in this process)."""
    if jobs <= 1:
        return None
    return ProcessPoolExecutor(jobs)


def opponent(level: int, tags: Iterable[str] = ()) -> dict:
    """The rung's reference opponent: baseline(level), with `tags` (the tag-matched ladder) when given."""
    opp = B.baseline(level)
    if tags:
        opp["tags"] = sorted(tags)
    return opp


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
    grid: dict | None = None,
    env: Iterable[str] = (),
    tags: Iterable[str] = (),
) -> dict | None:
    """The duels against baseline(level), and the share of them won. None if stopped.

    n duels against baseline(level) (with `tags`: opponent()): {level, score (wins + draws/2, as a share), results}.
    None if stopped. With `jobs` > 1 (or an `executor` to reuse) the duels run in worker processes; the results are
    kept in duel order, so the rung is the same for any number of jobs. `grid`, `env`: see duel().
    """
    seeds = [seed + 1000 * level + i for i in range(n)]
    got = duels(
        char,
        opponent(level, tags),
        seeds,
        pool,
        stop=stop,
        picker=picker,
        jobs=jobs,
        executor=executor,
        grid=grid,
        env=env,
    )
    return None if got is None else {"level": level, **got}


def duels(
    char: dict,
    opp: dict,
    seeds: list[int],
    pool: list[dict],
    *,
    stop: Callable[[], bool] | None = None,
    picker: Callable[..., AI.Move] | tuple | None = None,
    jobs: int = 1,
    executor: Executor | None = None,
    grid: dict | None = None,
    env: Iterable[str] = (),
) -> dict | None:
    """A duel of `char` against `opp` for every seed: {score, results} (results in seed order); None if stopped."""
    env = tuple(env)
    own = executor is None and jobs > 1
    ex = pool_for(jobs) if own else executor
    if ex is None:
        results = []
        for s in seeds:
            if stop and stop():
                return None
            results.append(duel(char, opp, s, pool, picker=picker, grid=grid, env=env))
    else:
        try:
            futs = [ex.submit(duel_task, (char, opp, s, pool, picker, grid, env)) for s in seeds]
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
    score = sum(1.0 if r["winner"] == 0 else 0.5 if r["winner"] is None else 0.0 for r in results) / len(seeds)
    return {"score": score, "results": results}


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
    grid: dict | None = None,
    env: Iterable[str] = (),
    tags: Iterable[str] = (),
) -> dict | None:
    """The character's rating: the stat level they fight like, with its range and breakdown.

    The character's rating: {level (equivalent stat level, interpolated), low/high (the uncertainty),
    stat_sum (6 x level), tier (the closest builder tier), rungs {level: score}, breakdown (vs level 5), gated
    (gated())}. `stop()` aborts (returns None); `progress(partial)` is called after every rung. `picker`: see duel().
    `jobs` > 1 plays each rung's duels in that many processes (one pool for the whole ladder): the same result.
    `grid` and `env`: the map and scene tags of every duel (default the arena, none); `tags`: the opponents' tags
    (the tag-matched ladder, matched_tags()). A fixed creature (a trap) isn't rated: {"error": FIXED_UNRATED}.
    """
    if R.fixed(char):
        return {"error": FIXED_UNRATED}
    pool = R.common_actions() if pool is None else pool
    n = n or DUELS
    ex = pool_for(jobs)
    try:
        out = ladder(char, pool, n, seed, stop, progress=progress, picker=picker, ex=ex, grid=grid, env=env, tags=tags)
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    if out is not None:
        out["gated"] = gated(char)
    return out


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
    grid: dict | None = None,
    env: Iterable[str] = (),
    tags: Iterable[str] = (),
) -> dict | None:
    """rate()'s walk (walk()) with duels against baseline(level), and the breakdown at REFERENCE."""

    def one(level: int) -> dict | None:
        return rung(char, level, pool, n, seed, stop=stop, picker=picker, executor=ex, grid=grid, env=env, tags=tags)

    walked = walk(one, n, progress)
    if walked is None:
        return None
    out = {"rungs": walked["rungs"], "breakdown": breakdown(walked["results"][REFERENCE]), "duels": n}
    out.update({k: walked[k] for k in ("level", "low", "high", "beyond")})
    out["stat_sum"] = round(6 * out["level"])
    out["tier"] = tier_of(6 * out["level"])
    return out


def walk(run_rung: Callable[[int], dict | None], n: int, progress: Callable[[dict], None] | None) -> dict | None:
    """The walk up or down the ladder from REFERENCE until the score crosses 50%, and the estimate.

    `run_rung(level)` plays a rung ({score, results}; None: stopped) with `n` fights; big steps while the score is
    one-sided, then rung by rung, then the rungs jumped over around the crossing. `progress({"rungs": scores})` after
    every rung. {rungs, level, low, high, beyond (estimate()), results: {level: the rung's results}}; None if stopped.
    """
    rungs: dict[int, dict] = {}

    def run(level: int) -> dict | None:
        if level not in rungs:
            r = run_rung(level)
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
    out = {"rungs": scores, "results": {k: v["results"] for k, v in rungs.items()}}
    out.update(estimate(scores, n))
    return out


# --------------------------------------------------------------------------- roster, gated actions, matched tags


def roster_of(char: dict, sheets: Iterable[dict]) -> list[dict]:
    """The roster `char` is measured against: `sheets` without the sheet itself (by path, else by name)."""
    path = char.get("_path")
    me = str(Path(path).resolve()) if path else None
    out = []
    for c in sheets:
        if me is not None and c.get("_path"):
            if str(Path(c["_path"]).resolve()) == me:
                continue
        elif c.get("name") == char.get("name"):
            continue
        out.append(c)
    return out


def roster(
    char: dict,
    sheets: Iterable[dict],
    pool: list[dict] | None = None,
    *,
    n: int | None = None,
    seed: int = 0,
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    jobs: int = 1,
    grid: dict | None = None,
    env: Iterable[str] = (),
) -> dict | None:
    """`char` against every sheet of a roster (roster_of(): itself left out), `n` fixed-seed duels each.

    Every fighter fresh with its own actions and tags; seeds seed + ROSTER_SEED + 1000 * j + i for member j. {beats
    (members scored at least one half against, draws as half), of (the roster's size), score (over every duel),
    members: [(name, score)]}; `progress(partial)` after every member; None when stopped.
    """
    pool = R.common_actions() if pool is None else pool
    n = n or ROSTER_DUELS
    members = roster_of(char, sheets)
    ex = pool_for(jobs)
    done: list[tuple[str, float]] = []
    try:
        for j, m in enumerate(members):
            seeds = [seed + ROSTER_SEED + 1000 * j + i for i in range(n)]
            got = duels(char, m, seeds, pool, stop=stop, executor=ex, grid=grid, env=env)
            if got is None:
                return None
            done.append((m.get("name", "?"), got["score"]))
            if progress:
                progress({"members": list(done), "of": len(members)})
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    beats = sum(sc >= EVEN for _, sc in done)
    score = sum(sc for _, sc in done) / len(done) if done else 0.0
    return {"beats": beats, "of": len(members), "score": score, "members": done}


def roster_text(r: dict) -> str:
    """The roster line: "beats 7 of 12, 61% of duels"."""
    return f"beats {r['beats']} of {r['of']}, {r['score']:.0%} of duels"


def gated(char: dict) -> dict:
    """The own actions the reference opponent (a medium humanoid with no tags) can never be the target of.

    From the defender requirement predicates (GATE_KEYS: their own check against baseline(REFERENCE)); {actions:
    [(id, [the requirement in words])], share (of the own actions), own (their count)}.
    """
    opp = B.baseline(REFERENCE)
    me = B.fighter(char)
    me["size"] = R.size(char)
    own = [a for a in char.get("actions", []) if isinstance(a, dict)]
    out = []
    for a in own:
        req = a.get("requires") or {}
        why = []
        for p in PREDICATES:
            if not any(k in req for k in GATE_KEYS & set(p.keys)):
                continue
            keys = {k: req[k] for k in p.keys if k in req and k in GATE_KEYS}
            if p.check(keys, Check(a=a, actor=me, target=opp, others=(), grid={}, env=set())):
                why += p.describe(keys)
        if why:
            out.append((a.get("id", "?"), why))
    return {"actions": out, "share": len(out) / len(own) if own else 0.0, "own": len(own)}


def gated_text(g: dict) -> str:
    """The gated actions in words, or "" when there are none."""
    if not g["actions"]:
        return ""
    each = "; ".join(f"{aid} ({', '.join(why)})" for aid, why in g["actions"])
    return f"never usable against the reference opponent: {each} ({g['share']:.0%} of its own actions)"


def matched_tags(char: dict) -> list[str]:
    """The tags the tag-matched ladder's opponents get.

    Every `target_tags` entry and the first entry (a tag, or a group of tags) of each `target_tags_any` of the
    character's own actions, never a tag one of them excludes with `target_tags_not`.
    """
    want, barred = [], set()
    for a in char.get("actions", []):
        req = (a.get("requires") or {}) if isinstance(a, dict) else {}
        want += list(req.get("target_tags", []))
        if groups := R.tag_groups(req.get("target_tags_any", [])):
            want += groups[0]
        barred |= set(req.get("target_tags_not", []))
    return [t for t in dict.fromkeys(want) if t not in barred]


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
    p.add_argument(
        "-n",
        type=int,
        default=None,
        help=f"duels per rung (default {DUELS}); the runs of a difficulty (48) or a roster comparison "
        f"({ROSTER_DUELS} a member), the skirmishes or runs per rung of a party or scenario level",
    )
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
    p.add_argument(
        "--party",
        action="append",
        default=[],
        metavar="NAME",
        help="a party member (repeatable): a sheet's name or path, or creature:ID; alone, the party's level",
    )
    p.add_argument(
        "--party-status",
        metavar="FOLDER",
        help="the party as it is: a campaign folder's living party with the statuses it carries",
    )
    p.add_argument(
        "--scenario",
        metavar="NAME",
        help="a scenario: with a party its difficulty for them, alone its level (the party side's slots)",
    )
    p.add_argument("--side", help="the scenario's party side (default: the side of its first slot)")
    p.add_argument("--size", type=int, help="the scenario level's party size (default: the party side's slots)")
    p.add_argument(
        "--quick",
        action="store_true",
        help="with --party and --scenario: compare the party's level with the scenario's, no playout",
    )
    p.add_argument("--pack", action="store_true", help="each creature's pack figure: how many make one level-5 person")
    p.add_argument("--roster", metavar="DIR", help="a roster line under every rated sheet: duels against DIR's sheets")
    p.add_argument(
        "--match-tags",
        action="store_true",
        help="the tag-matched level next to the plain one (opponents with the tags the actions ask for)",
    )
    p.add_argument("--map", metavar="NAME", help="duels and skirmishes on this map (default the arena)")
    p.add_argument("--env", default="", metavar="TAGS", help="scene tags for every fight, comma separated")
    SET.add_argument(p)
    return p


def _progress(label: str) -> Callable[[dict], None] | None:
    """A progress printer on stderr (only when it is a terminal)."""
    if not sys.stderr.isatty():
        return None

    def say(partial: dict) -> None:
        bits = partial.get("rungs") or partial.get("groups") or {}
        done = ", ".join(f"{k}: {v:.0%}" for k, v in sorted(bits.items()))
        if "runs" in partial:
            done = f"{partial['runs']} runs, score {partial['score']:.0%}"
        if "members" in partial:
            done = f"{len(partial['members'])} of {partial['of']}"
        print(f"\r{label}... {done}", end="", file=sys.stderr, flush=True)

    return say


def _party_sheet(arg: str) -> dict:
    """A --party argument: creature:ID, else a sheet's name or path."""
    if arg.startswith("creature:"):
        cid = arg.split(":", 1)[1]
        tpl = R.creature_template(cid)
        return R.creature_sheet(tpl, tpl["name"])
    return R.load(FN.lookup(arg, R.FIGHTERS_PATH))


def _campaign_party(folder: str) -> tuple[list[dict], dict[int, dict]]:
    """--party-status: a campaign folder's living party (sheets) and the statuses it carries, by party index."""
    from fights.engine import campaign as C  # noqa: PLC0415  campaign imports the tournament module, only for this

    state = C.CampaignState.load(folder)
    party, statuses = [], {}
    for k, fid in enumerate(state.living()):
        party.append(R.load(state.sheet_for(fid)))
        if fid in state.status:
            statuses[k] = state.status[fid]
    return party, statuses


def difficulty_lines(r: dict) -> list[str]:
    """The command line's lines for a scenario's difficulty: the numbers, then a line per fighter."""
    from fights.engine import difficulty as DF  # noqa: PLC0415  difficulty imports this module

    out = [
        f"score {r['score']:.0%} (won {r['won']:.0%} lost {r['lost']:.0%} drawn {r['drawn']:.0%})  {DF.band_text(r)}",
        (
            f"deaths {r['deaths']:.2f} a run, someone down in {r['down_share']:.0%}, "
            f"knockdowns {r['knockdowns']:.1f}, HP left {r['hp_left']:.0%}, ~{r['rounds']:.0f} rounds "
            f"({r['runs']} runs, the AI plays both sides)"
        ),
    ]
    out += [f"  note: {n}" for n in r["notes"]]
    for f in r["fighters"]:
        top = ", ".join(f"{k} {v:.0%}" for k, v in f["used"])
        part = "" if f["runs"] == r["runs"] else f" (in {f['runs']} of {r['runs']} runs)"
        out.append(
            f"  {f['name'][:22]:<23}{'party' if f['party'] else (f['side'] or '-')[:8]:<9}"
            f"down {f['down']:.0%} dead {f['dead']:.0%} out cold {f['out_cold']:.0%} fled {f['fled']:.0%}, "
            f"HP left {f['hp_left']:.0%}, deals {f['dealt']:.1f} takes {f['taken']:.1f}; uses {top}{part}"
        )
    return out


def level_line(name: str, r: dict) -> str:
    """A party's or scenario's level: "level 6.2 (5.4-7.0) for 3"."""
    if "error" in r:
        return f"{name}: {r['error']}"
    edge = {"above": " (beats every rung)", "below": " (loses to every rung)"}.get(r.get("beyond"), "")
    return f"{name:<24} level {r['level']:>4} ({r['low']}-{r['high']}) for {r['size']}{edge}"


def _main_party(args: argparse.Namespace, jobs: int, grid: dict | None, env: list[str]) -> int:
    """--party / --party-status / --scenario: a party's level, a scenario's level or difficulty, or --quick."""
    from fights.engine import difficulty as DF  # noqa: PLC0415  difficulty imports this module

    statuses: dict[int, dict] = {}
    if args.party_status:
        party, statuses = _campaign_party(args.party_status)
    else:
        party = [_party_sheet(a) for a in args.party]
    sc = None
    if args.scenario:
        path = R.find_scenario(args.scenario, R.SCENARIOS_PATH)
        if path is None:
            print(f"--scenario: no scenario {args.scenario!r}", file=sys.stderr)
            return 2
        sc = R.load_scenario(path)
    names = ", ".join(c["name"] for c in party)
    if sc is None:
        r = DF.party_level(party, n=args.n, jobs=jobs, grid=grid, env=env, progress=_progress("party"))
        print(level_line(names, r), flush=True)
        return 0
    if not party:
        r = DF.scenario_level(sc, args.size, side=args.side, n=args.n, jobs=jobs, env=",".join(env),
                              progress=_progress("scenario"))  # fmt: skip
        print(level_line(sc["name"], r), flush=True)
        return 0
    if args.quick:
        pr = DF.party_level(party, n=args.n, jobs=jobs, grid=grid, env=env, progress=_progress("party"))
        sr = DF.scenario_level(sc, len(party), side=args.side, n=args.n, jobs=jobs, env=",".join(env),
                               progress=_progress("scenario"))  # fmt: skip
        print(level_line(names, pr), flush=True)
        print(level_line(sc["name"], sr), flush=True)
        if "error" not in sr and "error" not in pr:
            q = DF.quick(pr, sr)
            print(
                q.get("error") or f"estimate: {q['estimate']} (levels {q['d']:+} apart; the playout is the real answer)"
            )
        return 0
    r = DF.difficulty(sc, party, n=args.n or DF.RUNS, side=args.side, statuses=statuses, env=",".join(env), jobs=jobs,
                      progress=_progress("runs"))  # fmt: skip
    if "error" in r:
        print(f"{sc['name']}: {r['error']}", flush=True)
        return 0
    print(f"{sc['name']} for {names}", flush=True)
    for line in difficulty_lines(r):
        print(line, flush=True)
    return 0


def extra_lines(  # noqa: PLR0917  main()'s values, in its order
    c: dict, r: dict, args: argparse.Namespace, jobs: int, grid: dict | None, env: list[str]
) -> list[str]:
    """The lines under a rating: gated actions, the tag-matched level, the roster line, the pack figure."""
    from fights.engine import difficulty as DF  # noqa: PLC0415  difficulty imports this module

    pad = f"{'':<24} "
    out = [pad + t] if (t := gated_text(r["gated"])) else []
    if args.match_tags and (tags := matched_tags(c)):
        m = rate(c, n=args.n, jobs=jobs, grid=grid, env=env, tags=tags)
        out.append(f"{pad}tag-matched ({', '.join(tags)}): level {m['level']} ({m['low']}-{m['high']})")
    if args.roster:
        sheets = [R.load(str(f)) for f in R.data_files(args.roster)]
        ro = roster(c, sheets, n=args.n, jobs=jobs, grid=grid, env=env, progress=_progress("roster"))
        out.append(f"{pad}roster: {roster_text(ro)}")
    if args.pack:
        pk = DF.pack(c, n=args.n, jobs=jobs, grid=grid, env=env, progress=_progress("pack"))
        out.append(f"{pad}pack: {pk['text']} make one level-{REFERENCE} person")
    return out


def main(argv: list[str] | None = None) -> int:
    """The command line: rate every sheet, creature and baseline given, and print each (or a party, a scenario)."""
    p = parser()
    args = p.parse_args(argv)
    SET.activate_from(p, args)
    jobs = max(1, args.jobs)
    grid = R.load_map(FN.lookup(args.map, R.MAPS_PATH)) if args.map else None
    env = [t.strip() for t in args.env.split(",") if t.strip()]
    if args.party or args.party_status or args.scenario:
        return _main_party(args, jobs, grid, env)
    chars = []
    for f in args.files:
        path = FN.lookup(f, R.FIGHTERS_PATH)
        c = json.loads(Path(path).read_text(encoding="utf-8"))
        chars.append((str(c.get("name") or Path(f).stem), c | {"_path": str(Path(path).resolve())}))
    chars += [(cid, R.creature_sheet(R.creature_template(cid), cid)) for cid in args.creature]
    chars += [(f"baseline {lv}", B.baseline(lv)) for lv in args.level]
    if args.report:
        print(f"{'':<24} {'tier':<9} {'stats':>5}  {'level':>6} {'(range)':<12} {'~sum':>4}  rated as")
    for name, c in chars:
        r = rate(c, n=args.n, jobs=jobs, grid=grid, env=env, progress=_progress(name))
        if "error" in r:  # a fixed creature: the reason, and on with the others
            print(f"{name}: {r['error']}", flush=True)
        elif args.report:
            print(report_line(name, c, r), flush=True)
        else:
            tier = f" [{c['tier']}]" if c.get("tier") else ""
            print(describe(name + tier, r), flush=True)
            for line in extra_lines(c, r, args, jobs, grid, env):
                print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
