#!/usr/bin/env python3
"""Deeper search measured (deeper-ai-search, part 1; not collected by pytest: run it by hand, it takes hours).

    uv run python tests/bench_search.py --what speed  [--cands ...]      # ms per suggestion, arena, 2 and 4 fighters
    uv run python tests/bench_search.py --what duels  --cands ... --ref Q1   # mirror duels against a reference
    uv run python tests/bench_search.py --what fights --cands ...        # mirror fights, 3 a side on 20x20 (FIGHT)
    uv run python tests/bench_search.py --what grid   --cands ...        # bench_grid.py --check with FIGHT = candidate
    uv run python tests/bench_search.py --what rating --cands ...        # the house-rule roster rating's wall time
    uv run python tests/bench_search.py --what report                    # the tables, from what was measured

Candidates: `Q1` is choose() (the rating's AI: the best heuristic move, no lookahead); `E{depth}` is suggest()'s
first move (DUEL profile, no repeat penalty) playing the 3 best moves out by exact branches (ai.lookahead(), no seeds,
no runs), every playout rolled on for `depth` more turns with choose() on both sides; suffixes `-B{n}` (MAX_BRANCHES),
`-N{n}` (DAMAGE_BANDS) and `-t{n}` (the moves played out) set the rest. `D{depth}x{runs}x{top}` is the sampled
playout (today's: D1x10x3, `runs` runs of the `top` best moves on seeded named rolls). In fights the candidate's
settings go on the FIGHT profile (pruning, work limit) and the reference is `D1x10x3`. `speed` also prints the branches
kept per move (mean, p95) and how often the cap dropped some.

Mirror duels are the strength gate stronger-ai set: tests/bench_rating.py's mirror pairs (the roster, the wolf and
the cyclops, baselines 3-7, the same sheet on both sides), each seed both ways round; at least 400 (`--seeds 10`).
Results are kept as JSON in OUT (one file per phase and candidate), so phases and stages run separately and a
measured comparison is never played again (delete its file to measure it again). Nothing is saved anywhere else.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_data  # noqa: E402  (sets FIGHTS_DATA: the fixtures, or data/ with --shipped)
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import ai  # noqa: E402
import bench_grid as G  # noqa: E402
import bench_quality as Q  # noqa: E402
import bench_rating as BR  # noqa: E402
from fights.engine import rating as RT  # noqa: E402
from fights.engine import resolve as R  # noqa: E402

OUT = Path(tempfile.gettempdir()) / "fights_bench_search"
DEPTHS = (0, 1, 2, 3)
GRID = ("D1x10x3", *(f"E{d}" for d in DEPTHS))
TODAY = "D1x10x3"
TARGET_P95 = 0.25  # s, a suggestion on the arena with 4 fighters
TARGET_ROSTER = 180.0  # s wall, -j 8
TARGET_SHEET = 30.0  # s wall for one sheet, -n 30, -j 8
SPEED_SCENES = 20  # scenes per fighter count
FIGHT_TURNS = 60  # rounds before a fight is judged on HP


# --------------------------------------------------------------------------- candidates


def parse(cid: str) -> dict:
    """A candidate id -> its settings: {depth, top, branches, bands} (empty for Q1)."""
    if cid == "Q1":
        return {}
    e = re.fullmatch(r"E(\d+)((?:-[BNt]\d+)*)", cid)
    if e:
        out = {
            "depth": int(e[1]),
            "top": 3,
            "later": True,
            "weight": None,
            "score": "trouble",
            "branches": None,
            "bands": None,
        }
        for key, val in re.findall(r"-([BNt])(\d+)", e[2]):
            out[{"B": "branches", "N": "bands", "t": "top"}[key]] = int(val)
        return out
    m = re.fullmatch(r"D(\d+)x(\d+)x(\d+)", cid)
    if not m:
        raise SystemExit(f"not a candidate: {cid}")
    return {"depth": int(m[1]), "runs": int(m[2]), "top": int(m[3]), "later": True, "weight": None, "score": "trouble"}


def budget(cid: str, base: ai.Budget = ai.DUEL) -> ai.Budget:
    s = parse(cid)
    return base._replace(
        name=cid,
        top=s["top"],
        depth=s["depth"],
        later=s["later"],
        weight=s["weight"],
        score=s["score"],
        exact=cid.startswith("E"),
        branches=s.get("branches"),
        bands=s.get("bands"),
        **({"runs": s["runs"], "race_small": True} if "runs" in s else {}),
    )


def picker(cid: str):
    """The duel picker of a candidate."""
    if cid == "Q1":
        return RT.pick_choose
    return RT.PickSuggest(budget(cid), repeats=False)


def save(name: str, data) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"{name}.json.tmp"
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, OUT / f"{name}.json")


def load(name: str):
    p = OUT / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# --------------------------------------------------------------------------- speed


def arena_scenes(n: int, count: int = SPEED_SCENES) -> list[list[dict]]:
    """`count` arena scenes of `n` roster fighters (two sides), placed at random and played on 0-8 turns by
    choose() so some are mid-fight."""
    grid = R.default_grid()
    out = []
    for k in range(count):
        rng = random.Random(1000 * n + k)
        chars = G.live([G.sheet(rng.randrange(len(G.SHEETS)), f"F{i}", "red" if i % 2 else "blue") for i in range(n)])
        cells = rng.sample([c for c in grid["cells"] if not R.blocking(grid, c)], n)
        for c, cell in zip(chars, cells, strict=True):
            R.st(c)["position"] = list(cell)
        with ai.situation():
            for t in range(rng.randint(0, 8)):
                c = chars[t % n]
                if ai.decided(c, chars, None, set()):
                    break
                ai.play_turn_scene(c, chars, D.Dice(rng), None, None, env=set(), grid=grid)
        actor = next((c for c in chars if R.can_act(c)), None)
        if actor is not None and not ai.decided(actor, chars, None, set()):
            out.append(chars[chars.index(actor) :] + chars[: chars.index(actor)])
    return out


class Counted:
    """R.resolve_scene() and ai.value() wrapped to count their calls (this process only): the work of a suggestion,
    which doesn't depend on how loaded the machine is."""

    def __init__(self):
        self.resolves = self.values = 0

    def __enter__(self):
        self.r, self.v = R.resolve_scene, ai.value

        def resolve(*a, **k):
            self.resolves += 1
            return self.r(*a, **k)

        def value(*a, **k):
            self.values += 1
            return self.v(*a, **k)

        R.resolve_scene, ai.value = resolve, value
        return self

    def __exit__(self, *exc):
        R.resolve_scene, ai.value = self.r, self.v


LOAD = getattr(os, "getloadavg", lambda: (0.0,))  # no load average on Windows


def time_cand(cid: str, scenes) -> dict:
    """Wall and CPU ms per suggestion (mean, p95), and the work: resolve() and value() calls per suggestion."""
    walls, cpus, work, kept, pruned = [], [], [], [], []
    for chars in scenes:
        with Counted() as n:
            t, c = time.perf_counter(), time.process_time()
            if cid == "Q1":
                with ai.situation():
                    ai.choose(ai.moves(chars[0], chars, R.all_actions(chars[0]), set(), chars), chars[0], None, chars)
            else:
                ranked = ai.suggest(chars[0], chars, set(), budget=budget(cid))
                kept += [r["branches"] for r in ranked if r.get("branches")]
                pruned += [bool(r.get("pruned")) for r in ranked if r.get("branches")]
            walls.append(time.perf_counter() - t)
            cpus.append(time.process_time() - c)
        work.append((n.resolves, n.values))

    def p95(xs):
        xs = sorted(xs)
        return xs[math.ceil(0.95 * len(xs)) - 1]

    return {
        "ms_mean": 1000 * statistics.mean(walls),
        "ms_p95": 1000 * p95(walls),
        "cpu_mean": 1000 * statistics.mean(cpus),
        "cpu_p95": 1000 * p95(cpus),
        "resolves": statistics.mean(w[0] for w in work),
        "values": statistics.mean(w[1] for w in work),
        "resolves_p95": p95([w[0] for w in work]),
        "load": LOAD()[0],
        "scenes": len(walls),
        "branches_mean": statistics.mean(kept) if kept else None,
        "branches_p95": p95(kept) if kept else None,
        "capped": sum(pruned) / len(pruned) if pruned else None,
    }


def speed(cands) -> None:
    """In this process, one candidate at a time (alone on the machine, for honest timings)."""
    scenes = {n: arena_scenes(n) for n in (2, 4)}
    for cid in cands:
        if load(f"speed_{cid}"):
            continue
        row = {str(n): time_cand(cid, sc) for n, sc in scenes.items()}
        save(f"speed_{cid}", row)
        print(
            f"{cid:14} "
            + ", ".join(
                f"{n} fighters {r['ms_mean']:7.1f} ms (p95 {r['ms_p95']:7.1f}, cpu {r['cpu_mean']:7.1f}, "
                f"{r['resolves']:7.0f} resolves, {r['values']:7.0f} values)"
                for n, r in row.items()
            )
            + f" load {row['4']['load']:.1f}"
            + (
                ""
                if row["4"]["branches_mean"] is None
                else f", branches {row['4']['branches_mean']:.1f} (p95 {row['4']['branches_p95']:.0f}), "
                f"capped {row['4']['capped']:.0%}"
            ),
            flush=True,
        )


# --------------------------------------------------------------------------- mirror duels


def duel_task(args: tuple) -> dict:
    """One mirror pair on one seed: the candidate as the Fighter, then as the Opponent."""
    name, sheet, seed, cand, ref, pool = args
    pc, pr = BR.Timed(picker(cand)), BR.Timed(picker(ref))
    one = RT.duel(sheet, sheet, seed, pool, picker=(pc, pr))
    two = RT.duel(sheet, sheet, seed, pool, picker=(pr, pc))

    def score(r, side):
        return 0.5 if r["winner"] is None else float(r["winner"] == side)

    return {
        "name": name,
        "seed": seed,
        "scores": [score(one, 0), score(two, 1)],
        "turns": [one["turns"], two["turns"]],
        "draws": [one["winner"] is None, two["winner"] is None],
        "cand_s": sum(pc.times),
        "cand_picks": len(pc.times),
    }


def summarize(rows: list[dict]) -> dict:
    sc = [x for r in rows for x in r["scores"]]
    n = len(sc)
    lo, hi = BR.interval(sum(sc), n)
    return {
        "n": n,
        "share": sum(sc) / n,
        "lo": lo,
        "hi": hi,
        "won_both": sum(r["scores"] == [1.0, 1.0] for r in rows),
        "lost_both": sum(r["scores"] == [0.0, 0.0] for r in rows),
        "draws": sum(d for r in rows for d in r["draws"]) / n,
        "turns": statistics.mean(x for r in rows for x in r["turns"]),
        "cand_ms": 1000 * sum(r["cand_s"] for r in rows) / max(1, sum(r["cand_picks"] for r in rows)),
    }


def duels(cands, ref: str, workers: int, seeds: int) -> None:
    """Every candidate against `ref` in mirror duels, all in one process pool (the long ones first, so the pool
    stays busy); each comparison is saved as soon as it is complete."""
    pool = R.common_actions()
    pairs = BR.mirror_pairs(seeds)
    todo = [c for c in cands if c != ref and not load(f"duels_{c}_vs_{ref}")]
    if not todo:
        return
    t0 = time.perf_counter()
    with ProcessPoolExecutor(workers) as ex:
        futs = {}
        for c in sorted(todo, key=lambda c: -cost(c)):
            futs[c] = [ex.submit(duel_task, (n, s, seed, c, ref, pool)) for n, s, _, _, seed in pairs]
        for c in sorted(todo, key=lambda c: -cost(c)):
            rows = [f.result() for f in futs[c]]
            res = summarize(rows)
            res["wall_since_start"] = time.perf_counter() - t0
            save(f"duels_{c}_vs_{ref}", {"summary": res, "rows": rows})
            print(
                f"{c:14} vs {ref:9}: {res['share']:.1%} [{res['lo']:.1%}, {res['hi']:.1%}] of {res['n']}, "
                f"won-lost both ways {res['won_both']}-{res['lost_both']}, turns {res['turns']:.1f}, "
                f"{res['cand_ms']:.0f} ms a pick",
                flush=True,
            )


def cost(cid: str) -> float:
    """A rough cost of a candidate's pick, to schedule the slow ones first."""
    if cid == "Q1":
        return 1
    s = parse(cid)
    if "runs" in s:
        return s["runs"] * s["top"] * (1 + 1.5 * s["depth"])
    return 12 * s["top"] * (1 + 3 * s["depth"])


# --------------------------------------------------------------------------- mirror fights (FIGHT)


def fight_turn(actor, chars, order, grid, rng, budgets) -> None:
    if not R.can_act(actor) or R.compel_stuck(actor, set(), chars):
        if not R.dead(actor):
            R.upkeep_scene(actor, rng)
            R.cleanup_scene(chars)
        return
    ranked = ai.suggest(actor, chars, set(), grid=grid, budget=budgets[actor["side"]], order=order)
    best = ranked[0]
    ev = R.resolve_scene(
        actor,
        best["action"],
        best["target"],
        best["object"],
        rng,
        chars,
        best["compel_target"],
        to=best.get("to"),
        away=best.get("away"),
        grid=grid,
        land=best.get("land"),
    )
    R.cleanup_scene(chars)
    if ev.has(EV.Fled):
        order.remove(actor)
        chars.remove(actor)


def fight_task(args: tuple) -> dict:
    """One mirror fight: red plays `red`, blue `blue` (candidate ids on the FIGHT profile); NEW's score."""
    per_side, size, seed, red, blue, cand_side = args
    grid = G.mkmap(size, f"s{size}_{os.getpid()}")
    chars = Q.camps(2 * per_side, grid, seed, gap=max(6, size // 3))
    budgets = {s: (ai.FIGHT if c == TODAY else budget(c, ai.FIGHT)) for s, c in (("red", red), ("blue", blue))}
    rng = D.Dice(seed + 7)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    rounds, winner = 0, None
    t = time.perf_counter()
    try:
        with ai.situation():
            while rounds < FIGHT_TURNS:
                for actor in list(order):
                    if actor not in order:
                        continue
                    if (w := Q.finished(chars)) is not None:
                        winner = w or None
                        break
                    fight_turn(actor, chars, order, grid, rng, budgets)
                else:
                    rounds += 1
                    continue
                break
    finally:
        pass
    if winner is None:  # nobody finished in time: the side with the most hit points left is ahead
        hp = {s: sum(max(0, R.st(c)["hp"]) for c in chars if c["side"] == s) for s in ("red", "blue")}
        if hp["red"] != hp["blue"]:
            winner = max(hp, key=hp.get)
    return {
        "seed": seed,
        "score": 0.5 if winner is None else float(winner == cand_side),
        "rounds": rounds,
        "draw": winner is None,
        "seconds": time.perf_counter() - t,
    }


def fights(cands, workers: int, n: int, per_side: int = 3, size: int = 20) -> None:
    todo = [c for c in cands if c != TODAY and not load(f"fights_{c}")]
    if not todo:
        return
    with ProcessPoolExecutor(workers) as ex:
        futs = {}
        for c in todo:
            tasks = []
            for s in range(n // 2):
                seed = 9000 + s
                tasks.append((per_side, size, seed, TODAY, c, "blue"))
                tasks.append((per_side, size, seed, c, TODAY, "red"))
            futs[c] = [ex.submit(fight_task, t) for t in tasks]
        for c in todo:
            rows = [f.result() for f in futs[c]]
            fs = [r["score"] for r in rows]
            lo, hi = BR.interval(sum(fs), len(fs))
            res = {
                "n": len(fs),
                "share": sum(fs) / len(fs),
                "lo": lo,
                "hi": hi,
                "draws": sum(r["draw"] for r in rows),
                "rounds": statistics.mean(r["rounds"] for r in rows),
                "seconds": statistics.mean(r["seconds"] for r in rows),
            }
            save(f"fights_{c}", {"summary": res, "rows": rows})
            print(
                f"{c:14} vs FIGHT, {per_side} a side on {size}x{size}: {res['share']:.1%} [{lo:.1%}, {hi:.1%}] "
                f"of {res['n']}, draws {res['draws']}, rounds {res['rounds']:.1f}",
                flush=True,
            )


# --------------------------------------------------------------------------- bench_grid and the rating


def grid_check(cands) -> None:
    """bench_grid.py --check (50x50, 12-48 fighters) with ai.FIGHT set to the candidate's settings."""
    for cid in cands:
        old = ai.FIGHT
        ai.FIGHT = budget(cid, old)
        try:
            res = G.timings((50,), (12, 24, 48))
        finally:
            ai.FIGHT = old
        bad = {
            f"{k[0]} {k[2]}": [v[1], G.TARGETS[(k[0], k[2])]]
            for k, v in res.items()
            if (k[0], k[2]) in G.TARGETS and v[1] is not None and v[1] > G.TARGETS[(k[0], k[2])]
        }
        save(f"grid_{cid}", {"deep": {f"{k[0]} {k[2]}": v[1] for k, v in res.items()}, "missed": bad})
        print(f"{cid:14} bench_grid targets: {'met' if not bad else 'MISSED ' + ', '.join(bad)}", flush=True)


def rating(cands, workers: int) -> None:
    """The house-rule roster rating (tests/bench_rating.py's roster, -n 30) with the candidate playing every duel."""
    for cid in cands:
        if load(f"rating_{cid}"):
            continue
        rows, total = {}, 0.0
        for name, c in BR.roster():
            t = time.perf_counter()
            r = RT.rate(c, n=BR.ROSTER_N, picker=picker(cid), jobs=workers)
            dt = time.perf_counter() - t
            total += dt
            rows[name] = {"level": r["level"], "low": r["low"], "high": r["high"], "seconds": dt}
            print(f"  {cid:14} {name:24} level {r['level']:5} ({r['low']}-{r['high']}) {dt:6.1f} s", flush=True)
        save(f"rating_{cid}", {"jobs": workers, "wall": total, "sheets": rows})
        print(f"{cid:14} roster at -j {workers}: {total:.0f} s", flush=True)


# --------------------------------------------------------------------------- the report


def pct(s) -> str:
    return "-" if not s else f"{s['share']:.1%} [{s['lo']:.1%}, {s['hi']:.1%}]"


def report() -> int:
    names = sorted(
        {p.stem.split("_", 1)[1].split("_vs_")[0] for p in OUT.glob("*.json")} - {"Q1"},
        key=lambda c: (parse(c)["depth"], parse(c)["top"], c) if c[0] == "E" else (99, 0, 0, c),
    )
    q1 = load("speed_Q1") or {}
    print(
        "| Candidate | ms, 2 fighters (mean / p95) | ms, 4 fighters (mean / p95) | vs Q1 (choose) | won-lost "
        "| vs D1x10x3 (today) | won-lost | turns | mirror fights vs FIGHT |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for c in ["Q1", *names]:
        sp = load(f"speed_{c}") or {}

        def ms(n):
            r = sp.get(n)
            return "-" if not r else f"{r['ms_mean']:.0f} / {r['ms_p95']:.0f}"

        a, b = load(f"duels_{c}_vs_Q1"), load(f"duels_{c}_vs_{TODAY}")
        a, b = a and a["summary"], b and b["summary"]
        f = load(f"fights_{c}")
        wl = lambda s: "-" if not s else f"{s['won_both']}-{s['lost_both']}"  # noqa: E731
        turns = (a or b or {}).get("turns")
        print(
            f"| {c} | {ms('2')} | {ms('4')} | {pct(a)} | {wl(a)} | {pct(b)} | {wl(b)} | "
            f"{'-' if turns is None else f'{turns:.1f}'} | {pct(f and f['summary'])} |"
        )
    if q1:
        print(f"\nQ1 (choose) speed: {q1['2']['ms_mean']:.1f} ms (2 fighters), {q1['4']['ms_mean']:.1f} ms (4).")
    for p in sorted(OUT.glob("grid_*.json")):
        g = json.loads(p.read_text())
        print(
            f"\nbench_grid with FIGHT = {p.stem[5:]}: "
            + ", ".join(f"{k} {v * 1000:.0f} ms" for k, v in g["deep"].items() if v is not None)
            + ("; targets met" if not g["missed"] else f"; MISSED {g['missed']}")
        )
    for p in sorted(OUT.glob("rating_*.json")):
        g = json.loads(p.read_text())
        print(
            f"\nroster rating with {p.stem[7:]}: {g['wall']:.0f} s at -j {g['jobs']}, slowest sheet "
            f"{max(r['seconds'] for r in g['sheets'].values()):.0f} s"
        )
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(bench_data.SHIPPED_FLAG, action="store_true", help=bench_data.SHIPPED_HELP)
    p.add_argument("--what", required=True, choices=["speed", "duels", "fights", "grid", "rating", "report"])
    p.add_argument("--cands", default=",".join(GRID), help="candidate ids, comma-separated (default: the grid)")
    p.add_argument("--ref", default="Q1", help="duels: the reference (Q1 or an E... id)")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 8)
    p.add_argument("--seeds", type=int, default=10, help="duels: seeds per mirror entry (10: 400 duels)")
    p.add_argument("--fights", type=int, default=100, help="fights: mirror fights per candidate (half each way)")
    args = p.parse_args(argv)
    cands = [c for c in args.cands.split(",") if c]
    for c in cands:
        parse(c)
    if args.what == "speed":
        speed(cands)
    elif args.what == "duels":
        duels(cands, args.ref, args.workers, args.seeds)
    elif args.what == "fights":
        fights(cands, args.workers, args.fights)
    elif args.what == "grid":
        grid_check(cands)
    elif args.what == "rating":
        rating(cands, args.workers)
    else:
        return report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
