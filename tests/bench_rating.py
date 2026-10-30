#!/usr/bin/env python3
"""Rating AIs measured (stronger-ai, part 1; not collected by pytest: run it by hand, it takes a while).

    uv run python tests/bench_rating.py --what speed        # ms per AI turn, s per 30-duel rung (serial and -j 8)
    uv run python tests/bench_rating.py --what levels       # the house-rule roster rating per candidate, -j 8 (wall time, levels)
    uv run python tests/bench_rating.py --what strength     # head-to-head duels against Q0 and the ceiling
    uv run python tests/bench_rating.py --what mirror       # extra: mirror duels (the same sheet on both sides)
    uv run python tests/bench_rating.py --what serial       # the roster rating at -j 1 (the cheap candidates only)
    uv run python tests/bench_rating.py --what report       # the tables and the proposal, from what was measured
    uv run python tests/bench_rating.py --what all

Candidates (`CANDIDATES`): Q0 is the duel AI before stronger-ai (the best move 85% of the time, pick_q0()), Q1
choose() always taking the best (the rating's AI since then), E{depth} the best of suggest() after the duel's repeat
penalty (rating.PickSuggest), playing the 3 best moves out by exact branches with the reply played `depth` turns deep
(a final `n` drops the repeat penalty: a diagnostic). E2 is the ceiling.

The roster is the shipped sheets (fighters/*.json, read only) and the wolf and the cyclops; the house-rule rating is
`rating.py fighters/*.json --creature wolf --creature cyclops -n 30`. Duels never save anything. Results are kept as
JSON in OUT, one file per phase and candidate, so the phases can be run (and rerun) separately.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_data  # noqa: E402  (sets FIGHTS_DATA: the fixtures, or data/ with --shipped)
from fights.engine import ai  # noqa: E402
from fights.engine import balance as B  # noqa: E402
from fights.engine import rating as RT  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402

OUT = Path(tempfile.gettempdir()) / "fights_bench_rating"
SHEETS = sorted(paths.FIGHTERS.glob("*.json"))
CREATURES = ("wolf", "cyclops")
ROSTER_N = 30  # duels per rung in the house-rule rating
CANDIDATES = ("Q0", "Q1", "E0", "E1", "E2")
CEILING = "E2"
SERIAL = ("Q0", "Q1", "E0", "E1")  # measured at -j 1; the others are estimated from these
BASELINES = (4, 5, 6)
TARGET_ROSTER = 180.0  # s wall, -j 8
TARGET_SHEET = 30.0  # s wall for one sheet, -n 30, -j 8


def picker(cid: str):
    """The duel picker of a candidate id."""
    if cid == "Q0":
        return pick_q0
    if cid == "Q1":
        return RT.pick_choose  # the rating's AI since stronger-ai
    plain = cid.endswith("n")  # a diagnostic: the lookahead without the repeat penalty
    depth = int(cid[1:].rstrip("n"))
    return RT.PickSuggest(ai.DUEL._replace(name=cid, depth=depth), repeats=not plain)


def pick_q0(actor, foe, acts, scene, grid, rng) -> ai.Move:
    """The duel AI before stronger-ai: the best-valued move, but 15% of the time one of the next three (the duel's
    rng)."""
    opts = ai.moves(actor, foe, acts, set(), scene, sides=RT.DUEL_SIDES, grid=grid)
    scored = sorted(
        (
            (
                ai.value(
                    m.action,
                    actor,
                    m.target,
                    m.object,
                    scene,
                    sides=RT.DUEL_SIDES,
                    ct=m.compel_target,
                    to=m.to,
                    extra=m.extra,
                    grid=grid,
                ),
                i,
                m,
            )
            for i, m in enumerate(opts)
        ),
        key=lambda x: (-x[0], x[1]),
    )
    if len(scored) > 1 and rng.source.random() < 0.15:
        return rng.source.choice(scored[1:4])[2]
    return scored[0][2]


def roster() -> list[tuple[str, dict]]:
    out = [(p.stem, json.loads(p.read_text(encoding="utf-8"))) for p in SHEETS]
    return out + [(cid, R.creature_sheet(R.creature_template(cid), cid)) for cid in CREATURES]


def save(name: str, data) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


def load(name: str):
    p = OUT / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


class Timed:
    """A picker that keeps how long each of its picks took (seconds)."""

    def __init__(self, inner):
        self.inner, self.times = inner, []

    def new_duel(self):
        if hasattr(self.inner, "new_duel"):
            self.inner.new_duel()

    def __call__(self, *args):
        t = time.perf_counter()
        try:
            return self.inner(*args)
        finally:
            self.times.append(time.perf_counter() - t)


# --------------------------------------------------------------------------- speed


def speed(cands, workers: int) -> None:
    """In this process, one at a time: each roster entry against baseline 5 (one seed), the candidate on both sides,
    every pick timed; then a 30-duel rung (baseline 5 against level 5) at -j 1 and -j `workers`."""
    pool = R.common_actions()
    for cid in cands:
        times, turns = [], []
        for i, (_, c) in enumerate(roster()):
            p = Timed(picker(cid))
            r = RT.duel(c, B.baseline(5), 900 + i, pool, picker=p)
            times += p.times
            turns.append(r["turns"])
        t = time.perf_counter()
        one = RT.rung(B.baseline(5), 5, pool, ROSTER_N, picker=picker(cid))
        rung1 = time.perf_counter() - t
        t = time.perf_counter()
        many = RT.rung(B.baseline(5), 5, pool, ROSTER_N, picker=picker(cid), jobs=workers)
        rungj = time.perf_counter() - t
        assert one == many, cid  # the same rung whatever the number of jobs
        times.sort()
        row = {
            "ms_mean": 1000 * statistics.mean(times),
            "ms_p95": 1000 * times[int(0.95 * (len(times) - 1))],
            "picks": len(times),
            "turns": statistics.mean(turns),
            "rung_j1": rung1,
            "rung_j": rungj,
            "workers": workers,
        }
        save(f"speed_{cid}", row)
        print(
            f"{cid:8} {row['ms_mean']:6.1f} ms/turn (p95 {row['ms_p95']:6.1f}), rung of {ROSTER_N}: "
            f"{rung1:6.1f} s at -j 1, {rungj:6.1f} s at -j {workers}",
            flush=True,
        )


# --------------------------------------------------------------------------- levels (the house-rule rating)


def roster_rating(cid: str, jobs: int) -> dict:
    rows, total = {}, 0.0
    for name, c in roster():
        t = time.perf_counter()
        r = RT.rate(c, n=ROSTER_N, picker=picker(cid), jobs=jobs)
        dt = time.perf_counter() - t
        total += dt
        bd = r["breakdown"]
        rows[name] = {
            "level": r["level"],
            "low": r["low"],
            "high": r["high"],
            "beyond": r["beyond"],
            "rungs": r["rungs"],
            "seconds": dt,
            "turns": bd["turns"],
            "drawn": bd["drawn"],
            "used": bd["used"][:4],
            "tier": c.get("tier"),
        }
        print(f"  {cid:8} -j {jobs} {name:24} level {r['level']:5} ({r['low']}-{r['high']}) {dt:6.1f} s", flush=True)
    return {"jobs": jobs, "wall": total, "sheets": rows}


def levels(cands, workers: int) -> None:
    for cid in cands:
        res = roster_rating(cid, workers)
        save(f"levels_{cid}", res)
        print(f"{cid:8} roster at -j {workers}: {res['wall']:.0f} s", flush=True)


def serial(cands) -> None:
    for cid in cands:
        res = roster_rating(cid, 1)
        save(f"serial_{cid}", res)
        j = load(f"levels_{cid}")
        if j is not None:  # the same levels at -j 1 as at -j 8
            res = json.loads(json.dumps(res))  # the same keys as the file's (rung levels as strings)
            same = all(j["sheets"][k]["rungs"] == v["rungs"] for k, v in res["sheets"].items())
            print(
                f"{cid:8} roster at -j 1: {res['wall']:.0f} s; levels identical to -j {j['jobs']}: {same}", flush=True
            )


# --------------------------------------------------------------------------- strength (head to head)


def pairs(seeds: int) -> list[tuple]:
    """(S, T, seed): every roster entry against every other and against baselines 4, 5 and 6."""
    ros = roster()
    out = []
    k = 0
    for i, (ns, s) in enumerate(ros):
        opps = [(nt, t) for nt, t in ros[i + 1 :]] + [(f"baseline {lv}", B.baseline(lv)) for lv in BASELINES]
        for nt, t in opps:
            for j in range(seeds):
                out.append((ns, s, nt, t, 20000 + 10 * k + j))
            k += 1
    return out


def h2h_task(args: tuple) -> dict:
    """S against T on one seed, twice: the candidate playing S and the reference T, then the other way round."""
    ns, s, nt, t, seed, cand, ref, pool = args
    pc, pr = Timed(picker(cand)), Timed(picker(ref))
    one = RT.duel(s, t, seed, pool, picker=(pc, pr))
    two = RT.duel(s, t, seed, pool, picker=(pr, pc))

    def score(r, side):
        return 0.5 if r["winner"] is None else float(r["winner"] == side)

    return {
        "s": ns,
        "t": nt,
        "seed": seed,
        "scores": [score(one, 0), score(two, 1)],
        "turns": [one["turns"], two["turns"]],
        "draws": [one["winner"] is None, two["winner"] is None],
        "cand_s": sum(pc.times),
        "ref_s": sum(pr.times),
        "cand_picks": len(pc.times),
        "ref_picks": len(pr.times),
    }


def interval(wins: float, n: int) -> tuple[float, float]:
    """The 95% interval of a share (bench_quality.interval)."""
    p = wins / n
    se = math.sqrt(max(p * (1 - p), 0.25 / n) / n)
    return p - 1.96 * se, p + 1.96 * se


def comparisons(cands) -> list[tuple[str, str]]:
    out = [(c, "Q0") for c in cands if c != "Q0"]
    out += [(c, CEILING) for c in cands if c not in (CEILING, "Q0")]
    return out  # Q0 against the ceiling is the ceiling against Q0, seen from the other side


def strength(cands, workers: int, seeds: int) -> None:
    pool = R.common_actions()
    ps = pairs(seeds)
    for cand, ref in comparisons(cands):
        t = time.perf_counter()
        tasks = [(*p, cand, ref, pool) for p in ps]
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(h2h_task, tasks, chunksize=2))
        res = summarize(rows)
        res["seconds"] = time.perf_counter() - t
        save(f"h2h_{cand}_vs_{ref}", {"summary": res, "rows": rows})
        print(
            f"{cand:8} vs {ref:8}: {res['share']:.1%} [{res['lo']:.1%}, {res['hi']:.1%}] of {res['n']} duels, "
            f"draws {res['draws']:.1%}, turns {res['turns']:.1f} ({res['seconds']:.0f} s)",
            flush=True,
        )


def summarize(rows: list[dict]) -> dict:
    sc = [x for r in rows for x in r["scores"]]
    n = len(sc)
    lo, hi = interval(sum(sc), n)
    pm = [sum(r["scores"]) / 2 for r in rows]  # both ways round on one seed
    m = statistics.mean(pm)
    pse = statistics.stdev(pm) / math.sqrt(len(pm)) if len(pm) > 1 else 0.0
    return {
        "n": n,
        "share": sum(sc) / n,
        "lo": lo,
        "hi": hi,
        "paired_lo": m - 1.96 * pse,
        "paired_hi": m + 1.96 * pse,
        "draws": sum(d for r in rows for d in r["draws"]) / n,
        "turns": statistics.mean(x for r in rows for x in r["turns"]),
        "cand_ms": 1000 * sum(r["cand_s"] for r in rows) / max(1, sum(r["cand_picks"] for r in rows)),
        "ref_ms": 1000 * sum(r["ref_s"] for r in rows) / max(1, sum(r["ref_picks"] for r in rows)),
    }


def mirror_pairs(seeds: int) -> list[tuple]:
    """(S, S, seed): every roster entry and baselines 3-7 against themselves, where only the AI can make a difference."""
    ents = roster() + [(f"baseline {lv}", B.baseline(lv)) for lv in (3, 4, 5, 6, 7)]
    return [(n, c, n, c, 40000 + 100 * i + j) for i, (n, c) in enumerate(ents) for j in range(seeds)]


MIRRORS = (("Q1", "Q0"), ("E1", "Q0"), ("E2", "Q0"), ("E2n", "Q0"), ("E1", "E2"), ("E2n", "E2"))


def mirror(workers: int, seeds: int) -> None:
    """Extra to the design's head-to-head: mirror duels (the same sheet on both sides), the most sensitive test of
    the AI alone."""
    pool = R.common_actions()
    ps = mirror_pairs(seeds)
    for cand, ref in MIRRORS:
        if load(f"mirror_{cand}_vs_{ref}"):
            continue  # measured already (delete the file in OUT to measure again)
        t = time.perf_counter()
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(h2h_task, [(*p, cand, ref, pool) for p in ps], chunksize=2))
        res = summarize(rows)
        res["seconds"] = time.perf_counter() - t
        save(f"mirror_{cand}_vs_{ref}", {"summary": res, "rows": rows})
        print(
            f"mirror {cand:8} vs {ref:8}: {res['share']:.1%} [{res['lo']:.1%}, {res['hi']:.1%}] of {res['n']} duels, "
            f"draws {res['draws']:.1%}, turns {res['turns']:.1f} ({res['seconds']:.0f} s)",
            flush=True,
        )


# --------------------------------------------------------------------------- the report


def strength_of(cand: str, ref: str) -> dict | None:
    """cand's share against ref (measured either way round: ref against cand is 1 - share)."""
    if cand == ref:
        return {"n": 0, "share": 0.5, "lo": 0.5, "hi": 0.5, "draws": None, "turns": None, "self": True}
    d = load(f"h2h_{cand}_vs_{ref}")
    if d:
        return d["summary"]
    d = load(f"h2h_{ref}_vs_{cand}")
    if d:
        s = d["summary"]
        return {**s, "share": 1 - s["share"], "lo": 1 - s["hi"], "hi": 1 - s["lo"]}
    return None


def pct(s: dict | None) -> str:
    if s is None:
        return "-"
    if s.get("self"):
        return "(reference)"
    return f"{s['share']:.1%} [{s['lo']:.1%}, {s['hi']:.1%}]"


def roster_times(cid: str) -> dict:
    """Wall times of the roster rating: -j 8 measured; -j 1 measured, or estimated (marked) from the -j 8 time
    times the serial/parallel ratio of the most expensive candidate measured both ways."""
    lv, se = load(f"levels_{cid}"), load(f"serial_{cid}")
    out = {
        "j8": lv["wall"] if lv else None,
        "sheet_max": max(r["seconds"] for r in lv["sheets"].values()) if lv else None,
        "j1": se["wall"] if se else None,
        "j1_estimated": False,
    }
    if out["j1"] is None and lv:
        both = [(load(f"serial_{c}"), load(f"levels_{c}")) for c in SERIAL]
        both = [(s, j) for s, j in both if s and j]
        if both:
            s, j = max(both, key=lambda x: x[0]["wall"])
            out["j1"], out["j1_estimated"] = lv["wall"] * s["wall"] / j["wall"], True
    return out


def report(cands) -> int:
    print("### Speed\n")
    print(
        "| Candidate | ms per AI turn (mean) | p95 | s per 30-duel rung, -j 1 | -j 8 | roster -j 1 | roster -j 8 "
        "| slowest sheet -j 8 |"
    )
    print("|---|---|---|---|---|---|---|---|")
    times = {}
    for cid in cands:
        sp = load(f"speed_{cid}") or {}
        rt = times[cid] = roster_times(cid)
        j1 = "-" if rt["j1"] is None else f"{rt['j1']:.0f} s" + (" (est.)" if rt["j1_estimated"] else "")

        def f(x, unit=" s", nd=0):
            return "-" if x is None else f"{x:.{nd}f}{unit}"

        print(
            f"| {cid} | {f(sp.get('ms_mean'), '', 1)} | {f(sp.get('ms_p95'), '', 1)} | {f(sp.get('rung_j1'), ' s', 1)} "
            f"| {f(sp.get('rung_j'), ' s', 1)} | {j1} | {f(rt['j8'])} | {f(rt['sheet_max'], ' s', 1)} |"
        )
    print("\n### Strength (head to head, the candidate's win share, draws half, 95% interval)\n")
    print("| Candidate | vs Q0 | vs ceiling (E2) | draws vs ceiling | mean turns vs ceiling |")
    print("|---|---|---|---|---|")
    vs_ceiling = {}
    for cid in cands:
        q, c = strength_of(cid, "Q0"), strength_of(cid, CEILING)
        vs_ceiling[cid] = c
        dr = "-" if not c or c.get("draws") is None else f"{c['draws']:.1%}"
        tu = "-" if not c or c.get("turns") is None else f"{c['turns']:.1f}"
        print(f"| {cid} | {pct(q)} | {pct(c)} | {dr} | {tu} |")
    print("\n### Mirror duels (extra: the same sheet on both sides; 95% interval)\n")
    print("| Candidate | Reference | share | AI-decided pairs (won-lost) |")
    print("|---|---|---|---|")
    for cand, ref in MIRRORS:
        d = load(f"mirror_{cand}_vs_{ref}")
        if d:
            won = sum(r["scores"] == [1.0, 1.0] for r in d["rows"])
            lost = sum(r["scores"] == [0.0, 0.0] for r in d["rows"])
            print(f"| {cand} | {ref} | {pct(d['summary'])} | {won}-{lost} |")
    print("\n### Levels (house-rule roster rating, -n 30; level [low-high], shift from Q0)\n")
    base = load("levels_Q0")
    have = [c for c in cands if load(f"levels_{c}")]
    print("| Sheet | " + " | ".join(have) + " |")
    print("|---|" + "---|" * len(have))
    names = [n for n, _ in roster()]
    movers = []
    for n in names:
        cells = []
        for cid in have:
            r = load(f"levels_{cid}")["sheets"][n]
            cell = f"{r['level']} [{r['low']}-{r['high']}]"
            if base and cid != "Q0":
                d = r["level"] - base["sheets"][n]["level"]
                cell += f" {d:+.1f}"
                movers.append((abs(d), d, n, cid))
            cells.append(cell)
        tier = (load(f"levels_{have[0]}")["sheets"][n].get("tier") or "creature") if have else ""
        print(f"| {n} ({tier}) | " + " | ".join(cells) + " |")
    print("\n### Duel length (the roster against level 5, from the ratings)\n")
    print("| Candidate | mean turns | draws |")
    print("|---|---|---|")
    for cid in have:
        rows = load(f"levels_{cid}")["sheets"].values()
        print(
            f"| {cid} | {statistics.mean(r['turns'] for r in rows):.1f} | "
            f"{statistics.mean(r['drawn'] for r in rows):.1%} |"
        )
    print("\n### Proposal\n")
    ok = []
    for cid in cands:
        rt, c = times[cid], vs_ceiling[cid]
        strong = c is not None and c["hi"] >= 0.5
        fast = rt["j8"] is not None and rt["j8"] <= TARGET_ROSTER and rt["sheet_max"] <= TARGET_SHEET
        print(
            f"- {cid}: strength vs ceiling {'ok' if strong else 'measurably weaker' if c else 'not measured'}, "
            f"time {'ok' if fast else 'over target' if rt['j8'] is not None else 'not measured'}"
            + ("" if rt["j8"] is None else f" (roster {rt['j8']:.0f} s, slowest sheet {rt['sheet_max']:.1f} s)")
        )
        if strong and fast:
            ok.append(cid)
    if ok:
        pick = min(ok, key=lambda c: times[c]["j8"])
        print(f"\nProposed: **{pick}** (the cheapest by roster time among {', '.join(ok)}).")
    else:
        print(
            "\nNo candidate is both not measurably weaker than the ceiling and within the time targets: "
            "the choice is a trade-off (above)."
        )
    if movers:
        print("\nBiggest movers: " + ", ".join(f"{n} {d:+.1f} ({cid})" for _, d, n, cid in sorted(movers)[::-1][:8]))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(bench_data.SHIPPED_FLAG, action="store_true", help=bench_data.SHIPPED_HELP)
    p.add_argument(
        "--what", default="all", choices=["speed", "levels", "strength", "mirror", "serial", "report", "all"]
    )
    p.add_argument("--candidates", default=",".join(CANDIDATES))
    p.add_argument("--serial", default=",".join(SERIAL), help="candidates rated at -j 1 too")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 8)
    p.add_argument("--seeds", type=int, default=2, help="seeds per pair in the head-to-head (2: 600 duels)")
    p.add_argument("--mirror-seeds", type=int, default=12, help="seeds per sheet in the mirror duels (12: 480 duels)")
    args = p.parse_args(argv)
    cands = [c for c in args.candidates.split(",") if c]
    if args.what in ("speed", "all"):
        speed(cands, args.workers)
    if args.what in ("levels", "all"):
        levels(cands, args.workers)
    if args.what in ("strength", "all"):
        strength(cands, args.workers, args.seeds)
    if args.what in ("mirror", "all"):
        mirror(args.workers, args.mirror_seeds)
    if args.what in ("serial", "all"):
        serial([c for c in args.serial.split(",") if c])
    if args.what in ("report", "all"):
        report(cands)
    return 0


if __name__ == "__main__":
    sys.exit(main())
