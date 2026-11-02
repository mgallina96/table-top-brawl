"""How dangerous a scenario is for a party, and one scale for parties, scenarios and packs ("level L for N").

Engine only. Every figure comes from fights played by the same AI on every side (playout.py), so it is relative: it
says how a party and a scenario compare, not how a person would play them.

- `difficulty(sc, party)`: RUNS fixed-seed playouts (run i: Dice(seed + i)) in batches of BATCH, a partial result
  after every batch, the same result for any number of jobs: the party's score (wins + draws / 2), deaths, down
  share, knockdowns, HP left, rounds, the band (band()) with its range, and a line per fighter.
- `table_difficulty(entries, party)`: an encounter table ({scenario, weight}) as the weighted average of its entries.
- `party_level(party)`: the level of a same-size party of baselines it ties with in skirmishes on the arena (a party
  of one: its duel rating). `scenario_level(sc)`: the level at which a party of baselines filling its party side's
  slots wins it half the time. `pack(c)`: how many copies of `c` fight like one level-5 person. `quick()`: a party's
  level against a scenario's, without playing anything.

Seeds never overlap: difficulty run i is seed + i; scenario level seed + 1000 * L + i; party level
seed + 3_000_000 + 1000 * L + i; pack seed + 5_000_000 + 100_000 * k + i (rating.py's roster: seed + 7_000_000 + ...).
"""

from __future__ import annotations

import math
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, wait
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import playout as PO
from fights.engine import rating as RT
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from concurrent.futures import Executor

RUNS = 48  # playouts of a difficulty
BATCH = 8  # playouts between two partial results
SCENARIO_RUNS = 16  # playouts per rung of a scenario level
PARTY_SKIRMISHES = 40  # skirmishes per rung of a party level
PACK_SKIRMISHES = 20  # skirmishes per group of a pack figure
MAX_PACK = 6  # the biggest group a pack figure tries
TOP_ACTIONS = 5  # actions listed per fighter
PARTY_SEED, PACK_SEED, PACK_STEP = 3_000_000, 5_000_000, 100_000

BANDS = ("trivial", "easy", "hard", "deadly")  # easiest first
DEADLY_SCORE, DEADLY_DEATHS = 0.5, 0.5  # deadly: S below, or D at least
HARD_SCORE, HARD_DEATHS, HARD_DOWN = 0.8, 0.1, 0.5  # hard: S below, or D at least, or Dn at least
EASY_SCORE, EASY_DOWN = 0.95, 0.1  # easy: S below, or Dn at least
QUICK_TRIVIAL, QUICK_EASY, QUICK_HARD = 2, 0.5, -1  # quick(): d at least these for trivial, easy, hard


# ---------------------------------------------------------------------------- bands


def band(score: float, deaths: float, down: float) -> str:
    """The first band that matches: deadly, hard, easy, else trivial (the thresholds above)."""
    if score < DEADLY_SCORE or deaths >= DEADLY_DEATHS:
        return "deadly"
    if score < HARD_SCORE or deaths >= HARD_DEATHS or down >= HARD_DOWN:
        return "hard"
    if score < EASY_SCORE or down >= EASY_DOWN:
        return "easy"
    return "trivial"


def band_range(score: float, deaths: float, down: float, runs: int) -> tuple[str, str]:
    """The bands at the score minus and plus its error (sqrt(0.25 / runs), kept within 0 and 1): (low, high)."""
    e = math.sqrt(0.25 / max(1, runs))
    return band(max(0.0, score - e), deaths, down), band(min(1.0, score + e), deaths, down)


def band_text(r: dict) -> str:
    """The band in words: "hard", or "hard (deadly to easy)" when the range spans more than one band."""
    lo, hi = r["range"]
    return r["band"] if lo == hi else f"{r['band']} ({lo} to {hi})"


# ---------------------------------------------------------------------------- the runs


def run_task(args: tuple) -> dict:
    """One playout in a worker process: everything comes in the arguments (the scenario as loaded, the party)."""
    sc, party, side, statuses, env, seed, grid = args
    dice = D.Dice(seed)  # a party_zone's placement rolls first, as a random encounter places the party
    return PO.play(PO.setup(sc, party, side=side, statuses=statuses, env=env, grid=grid, dice=dice), dice)


def _played(
    tasks: list[tuple], stop: Callable[[], bool] | None, ex: Executor | None, play: Callable[[tuple], dict]
) -> list[dict] | None:
    """Every task played (in worker processes with `ex`), results in task order; None when stopped."""
    if ex is None:
        out = []
        for t in tasks:
            if stop and stop():
                return None
            out.append(play(t))
        return out
    futs = [ex.submit(play, t) for t in tasks]
    pending = set(futs)
    while pending:
        _done, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
        if stop and stop():
            for f in futs:
                f.cancel()
            return None
    return [f.result() for f in futs]


def score_of(results: Sequence[dict]) -> float:
    """Wins plus half the draws, as a share of the runs."""
    return sum(1.0 if r["result"] == PO.WIN else 0.5 if r["result"] == PO.DRAW else 0.0 for r in results) / max(
        1, len(results)
    )


def summary(results: Sequence[dict], pl: PO.Playout) -> dict:
    """What the runs say, for the party of `pl`: the numbers, the band and its range, a line per fighter."""
    n = len(results)
    party = pl.party
    deaths = sum(sum(r["fighters"][f]["dead"] for f in party if f in r["fighters"]) for r in results) / n
    down = sum(any(r["fighters"][f]["down"] for f in party if f in r["fighters"]) for r in results) / n
    knock = sum(sum(r["fighters"][f]["knockdowns"] for f in party if f in r["fighters"]) for r in results) / n
    hp = sum(_hp_share([r["fighters"][f] for f in party if f in r["fighters"]]) for r in results) / n
    score = score_of(results)
    return {
        "runs": n,
        "score": score,
        "won": sum(r["result"] == PO.WIN for r in results) / n,
        "lost": sum(r["result"] == PO.LOSE for r in results) / n,
        "drawn": sum(r["result"] == PO.DRAW for r in results) / n,
        "deaths": deaths,
        "down_share": down,
        "knockdowns": knock,
        "hp_left": hp,
        "rounds": sum(r["rounds"] for r in results) / n,
        "band": band(score, deaths, down),
        "range": band_range(score, deaths, down, n),
        "fighters": breakdown(results, party),
        "notes": list(pl.notes),
        "side": pl.side,
        "size": len(party),
    }


def _hp_share(recs: list[dict]) -> float:
    """The party's HP left as a share of its max (the dead count 0)."""
    total = sum(r["max_hp"] for r in recs)
    return sum(r["hp"] for r in recs) / total if total else 0.0


def breakdown(results: Sequence[dict], party: Sequence[str]) -> list[dict]:
    """A line per fighter of any side, party first in party order, then the foes as they first appear.

    Shares are over the runs the fighter took part in (`runs`): down, dead, out cold, fled; means of the HP left as a
    share of max (0 when dead), knockdowns, damage dealt and taken; the TOP_ACTIONS actions it played most.
    """
    seen: list[str] = [f for f in party if any(f in r["fighters"] for r in results)]
    for r in results:
        seen += [f for f in r["fighters"] if f not in seen]
    lines = []
    for f in seen:
        recs = [r["fighters"][f] for r in results if f in r["fighters"]]
        k = len(recs)
        used = Counter()
        for x in recs:
            used.update(x["used"])
        total = sum(used.values()) or 1
        lines.append(
            {
                "id": f,
                "name": recs[0]["name"],
                "side": recs[0]["side"],
                "party": f in party,
                "runs": k,
                "down": sum(x["down"] for x in recs) / k,
                "dead": sum(x["dead"] for x in recs) / k,
                "out_cold": sum(x["out_cold"] for x in recs) / k,
                "fled": sum(x["fled"] for x in recs) / k,
                "hp_left": sum(x["hp"] / x["max_hp"] for x in recs) / k,
                "knockdowns": sum(x["knockdowns"] for x in recs) / k,
                "dealt": sum(x["dealt"] for x in recs) / k,
                "taken": sum(x["taken"] for x in recs) / k,
                "used": [(a, v / total) for a, v in used.most_common(TOP_ACTIONS)],
            }
        )
    return lines


def difficulty(
    sc: dict,
    party: Sequence[dict],
    *,
    n: int = RUNS,
    seed: int = 0,
    side: str | None = None,
    statuses: dict[int, dict] | None = None,
    env: str = "",
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    jobs: int = 1,
    grid: dict | None = None,
) -> dict | None:
    """Scenario `sc` (R.load_scenario()) rated for `party` (sheets; `statuses` by party index: as it is).

    `n` playouts, run i with Dice(seed + i), in batches of BATCH (worker processes when `jobs` > 1): summary() of the
    runs, `progress(partial)` after every batch (the partial after k runs is the result of n = k), `stop()` cancels
    the runs not started (None). {"error": playout.NO_PARTY_SIDE} when the party's side has no slot. `grid`: the
    scenario's map as the caller holds it (default: loaded from its `map_path`).
    """
    try:
        pl = PO.setup(sc, party, side=side, statuses=statuses, env=env, grid=grid)
    except ValueError as e:
        return {"error": str(e)}
    party = list(party)
    tasks = [(sc, party, side, statuses, env, seed + i, grid) for i in range(n)]
    ex = RT.pool_for(jobs)
    results: list[dict] = []
    try:
        for b in range(0, n, BATCH):
            got = _played(tasks[b : b + BATCH], stop, ex, run_task)
            if got is None:
                return None
            results += got
            if progress and len(results) < n:
                progress(summary(results, pl))
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    out = summary(results, pl)
    if progress:
        progress(out)
    return out


def table_difficulty(entries: Sequence[dict], party: Sequence[dict], **kw: object) -> dict | None:
    """An encounter table rated for `party`: each entry ({scenario, weight}) by difficulty() with the same seeds and
    runs, then the score, the deaths per run and the down share averaged by weight and banded as a scenario's.

    {score, deaths, down_share, band, range, entries: [each entry's own result]}; None when stopped.
    """  # noqa: D205  the summary is one sentence over two lines
    rated = []
    for e in entries:
        r = difficulty(e["scenario"], party, **kw)
        if r is None:
            return None
        rated.append(r)
    weights = [float(e.get("weight", 1)) for e in entries]
    total = sum(w for w, r in zip(weights, rated, strict=True) if "error" not in r) or 1.0
    ok = [(w, r) for w, r in zip(weights, rated, strict=True) if "error" not in r]
    score = sum(w * r["score"] for w, r in ok) / total
    deaths = sum(w * r["deaths"] for w, r in ok) / total
    down = sum(w * r["down_share"] for w, r in ok) / total
    runs = min((r["runs"] for _, r in ok), default=1)
    return {
        "score": score,
        "deaths": deaths,
        "down_share": down,
        "band": band(score, deaths, down),
        "range": band_range(score, deaths, down, runs),
        "entries": rated,
    }


# ---------------------------------------------------------------------------- the scale


def baselines(level: int, size: int) -> list[dict]:
    """A party of `size` baselines with every stat at `level` ("Baseline 1", "Baseline 2", ...)."""
    return [B.baseline(level, f"Baseline {k + 1}") for k in range(size)]


def _skirmish_task(args: tuple) -> dict:
    """One skirmish in a worker process."""
    sides, seed, pool, grid, env = args
    return PO.skirmish(sides, seed, pool, grid=grid, env=env)


def _skirmish_score(results: Sequence[dict]) -> float:
    """Side 0's wins plus half the draws, as a share."""
    return sum(1.0 if r["winner"] == 0 else 0.5 if r["winner"] is None else 0.0 for r in results) / max(1, len(results))


def party_level(
    party: Sequence[dict],
    pool: list[dict] | None = None,
    *,
    n: int | None = None,
    seed: int = 0,
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    jobs: int = 1,
    grid: dict | None = None,
    env: Sequence[str] = (),
) -> dict | None:
    """The party's level "for N": the level of a same-size party of baselines it ties with (rating.walk()).

    A party of one is its duel rating (rating.rate()). Skirmishes on the arena (or `grid`), `n` a rung, seeds
    seed + PARTY_SEED + 1000 * L + i. {level, low, high, beyond, rungs, size, runs}; None when stopped.
    """
    pool = R.common_actions() if pool is None else pool
    size = len(party)
    if size == 1:
        r = RT.rate(party[0], pool, n, seed, stop, progress=progress, jobs=jobs, grid=grid, env=env)
        if r is None or "error" in r:
            return r
        return {**r, "size": 1}
    n = n or PARTY_SKIRMISHES
    ex = RT.pool_for(jobs)

    def rung(level: int) -> dict | None:
        tasks = [
            ([list(party), baselines(level, size)], seed + PARTY_SEED + 1000 * level + i, pool, grid, tuple(env))
            for i in range(n)
        ]
        got = _played(tasks, stop, ex, _skirmish_task)
        return None if got is None else {"level": level, "score": _skirmish_score(got), "results": got}

    try:
        out = RT.walk(rung, n, progress)
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    if out is None:
        return None
    out.pop("results")
    return {**out, "size": size, "runs": n}


def scenario_level(
    sc: dict,
    size: int | None = None,
    *,
    side: str | None = None,
    n: int | None = None,
    seed: int = 0,
    env: str = "",
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    jobs: int = 1,
    grid: dict | None = None,
) -> dict | None:
    """The scenario's level "for N": where a party of N baselines wins it half the time (draws as half).

    N is `size`, else the party side's slots; `n` playouts a rung, seeds seed + 1000 * L + i. The ladder is walked on
    the scenario's own score (one minus the party's), so it climbs like a duel rating: `beyond` "above" means no party
    up to the top rung wins it half the time. {level, low, high, beyond, rungs (the party's score at each level),
    size, runs}; {"error": playout.NO_PARTY_SIDE} with no slot on the party's side; None when stopped. `progress`
    gets the party's scores so far.
    """
    who = PO.party_side(sc, side)
    slots = sum(s.get("side") == who for s in sc["slots"]) if who is not None else 0
    if not slots:
        return {"error": PO.NO_PARTY_SIDE}
    size = size or slots
    n = n or SCENARIO_RUNS
    ex = RT.pool_for(jobs)

    def rung(level: int) -> dict | None:
        party = baselines(level, size)
        tasks = [(sc, party, side, None, env, seed + 1000 * level + i, grid) for i in range(n)]
        got = _played(tasks, stop, ex, run_task)
        return None if got is None else {"level": level, "score": 1 - score_of(got), "results": got}

    def party_scores(partial: dict) -> None:
        progress({"rungs": {k: 1 - v for k, v in partial["rungs"].items()}})

    try:
        out = RT.walk(rung, n, party_scores if progress else None)
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    if out is None:
        return None
    out.pop("results")
    out["rungs"] = {k: 1 - v for k, v in out["rungs"].items()}
    return {**out, "size": size, "runs": n}


def pack(
    c: dict,
    pool: list[dict] | None = None,
    *,
    n: int | None = None,
    seed: int = 0,
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    jobs: int = 1,
    grid: dict | None = None,
    env: Sequence[str] = (),
) -> dict | None:
    """How many copies of `c` fight like one level-5 person (rating.REFERENCE): groups of 1 to MAX_PACK.

    Each group ("Wolf", "Wolf 2", ...) skirmishes `n` times against one baseline at the reference rung, seeds
    seed + PACK_SEED + PACK_STEP * k + i; the figure is the smallest group scoring at least one half (None: more than
    MAX_PACK). {figure, text, groups: {k: score}}; None when stopped. `progress(partial)` after every group.
    """
    if R.fixed(c):
        return {"error": RT.FIXED_UNRATED}
    pool = R.common_actions() if pool is None else pool
    n = n or PACK_SKIRMISHES
    ex = RT.pool_for(jobs)
    groups: dict[int, float] = {}
    figure = None
    try:
        for k in range(1, MAX_PACK + 1):
            group = [dict(c) for _ in range(k)]
            opp = [B.baseline(RT.REFERENCE)]
            tasks = [([group, opp], seed + PACK_SEED + PACK_STEP * k + i, pool, grid, tuple(env)) for i in range(n)]
            got = _played(tasks, stop, ex, _skirmish_task)
            if got is None:
                return None
            groups[k] = _skirmish_score(got)
            if progress:
                progress({"groups": dict(groups)})
            if groups[k] >= RT.EVEN:
                figure = k
                break
    finally:
        if ex is not None:
            ex.shutdown(wait=True, cancel_futures=True)
    text = f"more than {MAX_PACK}" if figure is None else str(figure)
    return {"figure": figure, "text": text, "groups": groups, "runs": n}


def quick(party: dict, scenario: dict) -> dict:
    """A party's level against a scenario's for the same number of fighters, without playing anything.

    `party` and `scenario` are levels ({level, size}). d = party - scenario: trivial from QUICK_TRIVIAL, easy from
    QUICK_EASY, hard from QUICK_HARD, else deadly; {"estimate": band, "d": d}. Different sizes: {"error": "simulate:
    ..."}.
    """
    if party["size"] != scenario["size"]:
        return {"error": f"simulate: the party has {party['size']}, the scenario rates for {scenario['size']}"}
    d = party["level"] - scenario["level"]
    if d >= QUICK_TRIVIAL:
        est = "trivial"
    elif d >= QUICK_EASY:
        est = "easy"
    elif d >= QUICK_HARD:
        est = "hard"
    else:
        est = "deadly"
    return {"estimate": est, "d": round(d, 1)}
