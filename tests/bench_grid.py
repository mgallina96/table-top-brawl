#!/usr/bin/env python3
"""Grid AI benchmarks and strength gates (not collected by pytest: run it by hand).

    uv run python tests/bench_grid.py                 # timings of the scenes (shallow and deep suggestions)
    uv run python tests/bench_grid.py --check         # the same, and fail when a target is missed
    uv run python tests/bench_grid.py --freeze        # retired: prints the refreeze command (FREEZE_CMD) and fails
    uv run python tests/bench_grid.py --quality       # the strength gates against the unpruned AI (slow: minutes)

The scenes are synthetic maps (sparse walls, one exit) with the roster's sheets cycled into two sides; the timed
actor is the first fighter. `frozen_cases()` is what tests/test_frozen_ai.py compares with its syrupy snapshots
(tests/__snapshots__/test_frozen_ai/), refrozen with `uv run pytest tests/test_frozen_ai.py --snapshot-update`.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_data  # noqa: E402  (sets FIGHTS_DATA: the fixtures, or data/ with --shipped)
from fights.engine import ai  # noqa: E402
from fights.engine import rating  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402
from fights.engine import session as SE  # noqa: E402

FREEZE_CMD = "uv run pytest tests/test_frozen_ai.py --snapshot-update"  # this file only, never under -n
OUT = Path(tempfile.gettempdir()) / "fights_bench_grid"
SHEETS = sorted(paths.FIGHTERS.glob("*.json"))

# targets of the change (design.md): seconds for one suggestion by the actor, deep unless said
TARGETS = {  # seconds per deep pick; dense melee relaxed to 0.5-2 s (design.md, Results)
    ("melee", 12): 1.0,
    ("melee", 24): 2.0,
    ("melee", 48): 2.5,
    ("camps10", 48): 0.25,
    ("camps35", 48): 0.25,
    ("bar", 6): 1.0,  # add-grid-terrain: maps/bar.json (costs, crossable cells, sight, effects), camps 0.3 apart
    ("bar", 12): 2.0,  # as dense as a 24-fighter melee: the same budget
}
BAR = paths.MAPS / "bar.json"


# --------------------------------------------------------------------------- scenes


def mkmap(n: int, name: str, walls: float = 0.04):
    """An n x n map: walls on the border, sparse obstacles, a door in the middle of the bottom row."""
    OUT.mkdir(exist_ok=True)
    rng = random.Random(1)
    rows = []
    for y in range(n):
        r = ""
        for x in range(n):
            r += "#" if x in (0, n - 1) or y in (0, n - 1) or rng.random() < walls else "."
        rows.append(r)
    rows[n - 1] = rows[n - 1][: n // 2] + "D" + rows[n - 1][n // 2 + 1 :]
    p = OUT / f"{name}.json"
    p.write_text(
        json.dumps(
            {
                "name": name,
                "rows": rows,
                "legend": {
                    "#": {"name": "wall", "tags": ["wall"], "blocks": True},
                    ".": {"name": "floor", "tags": []},
                    "D": {"name": "door", "tags": ["exit"]},
                },
            }
        )
    )
    return R.load_map(str(p))


def mkmap_rows(rows: list[str], name: str):
    OUT.mkdir(exist_ok=True)
    p = OUT / f"{name}.json"
    p.write_text(
        json.dumps(
            {
                "name": name,
                "rows": rows,
                "legend": {
                    "#": {"name": "wall", "tags": ["wall"], "blocks": True},
                    ".": {"name": "floor", "tags": []},
                    "D": {"name": "door", "tags": ["exit"]},
                },
            }
        )
    )
    return R.load_map(str(p))


def sheet(i: int, name: str, side: str) -> dict:
    d = json.loads(SHEETS[i % len(SHEETS)].read_text(encoding="utf-8"))
    d["name"], d["side"], d["_id"] = name, side, name
    d.pop("current_status", None)
    return d


def live(sheets: list[dict], grid: dict | None = None) -> list:
    """The sheets joined to a fight in memory (nothing written), as live fighters: statuses fresh, nobody placed."""
    session = SE.Session(R.new_state(R.make_defs([], grid or R.default_grid()), []))
    return [session.join(c, R.fresh_status(c)) for c in sheets]


def scene(n: int, grid: dict, seed: int = 3, spread: float = 1.0) -> list[dict]:
    """n roster fighters in two camps (`spread` of the map apart: 0 = one melee), placed on free cells."""
    rng = random.Random(seed)
    chars = live([sheet(i, f"F{i}", "red" if i % 2 else "blue") for i in range(n)], grid)
    w = grid["w"]
    mid = w // 2
    for i, c in enumerate(chars):
        while True:
            cx = int(mid * (1 - spread * 0.7)) if i % 2 else int(mid + mid * spread * 0.7)
            cell = (min(w - 2, max(1, cx + rng.randint(-3, 3))), rng.randint(max(1, mid - 6), min(w - 2, mid + 6)))
            if not R.blocking(grid, cell) and all(R.position(o) != cell for o in chars[:i] if R.position(o)):
                R.st(c)["position"] = list(cell)
                break
    return chars


SCENES = {"camps35": 1.0, "camps10": 0.3, "melee": 0.0}


def suggest_kw() -> dict:
    return {"budget": ai.FIGHT} if hasattr(ai, "FIGHT") else {}


def timed(fn, *a, **kw):
    t = time.perf_counter()
    out = fn(*a, **kw)
    return time.perf_counter() - t, out


def timings(sizes=(10, 20, 50), counts=(2, 6, 12, 24, 48), deep_max: int = 48, only=None) -> dict:
    out = {}
    for kind, spread in SCENES.items():
        if only and kind not in only:
            continue
        for size in sizes:
            grid = mkmap(size, f"m{size}")
            for n in counts:
                if size * size < 8 * n:
                    continue
                chars = scene(n, grid, spread=spread)
                dt1, r = timed(ai.suggest, chars[0], chars, set(), grid=grid, deep=False, **suggest_kw())
                dt2 = None
                if n <= deep_max:
                    dt2, _ = timed(ai.suggest, chars[0], chars, set(), grid=grid, deep=True, **suggest_kw())
                out[(kind, size, n)] = (dt1, dt2, len(r))
                print(
                    f"{kind:8} {size}x{size} n={n:2d} shallow {dt1 * 1000:8.0f} ms ({len(r):3d} moves)"
                    + (f"  deep {dt2 * 1000:8.0f} ms" if dt2 is not None else ""),
                    flush=True,
                )
    if not only or "bar" in only:  # the terrain scene: the shipped bar, 6 and 12 fighters
        grid = R.load_map(str(BAR))
        for n in (6, 12):
            chars = scene(n, grid, spread=0.3)
            dt1, r = timed(ai.suggest, chars[0], chars, set(), grid=grid, deep=False, **suggest_kw())
            dt2, _ = timed(ai.suggest, chars[0], chars, set(), grid=grid, deep=True, **suggest_kw())
            out[("bar", grid["w"], n)] = (dt1, dt2, len(r))
            print(
                f"{'bar':8} {grid['w']}x{grid['h']} n={n:2d} shallow {dt1 * 1000:8.0f} ms ({len(r):3d} moves)"
                f"  deep {dt2 * 1000:8.0f} ms",
                flush=True,
            )
    return out


# --------------------------------------------------------------------------- frozen reference


def view(r: dict) -> list:
    to = r.get("to")
    return [
        r["action"]["id"],
        r["target"]["name"] if r["target"] else None,
        list(to) if to else None,
        round(r["score"], 4),
    ]


def frozen_cases() -> dict:
    """Suggestions and duels on the shipped roster and creatures, all on the arena: what a refactor of the AI that
    claims to change nothing must reproduce."""
    out: dict = {"suggest": {}, "duels": {}}
    grid = R.default_grid()
    pool = R.common_actions()
    for seed in (1, 2, 3, 4):
        for n in (2, 3, 4):
            rng = random.Random(seed * 10 + n)
            chars = live(
                [sheet(rng.randrange(len(SHEETS)), f"F{i}", "red" if i % 2 else "blue") for i in range(n)], grid
            )
            cells = rng.sample([c for c in grid["cells"] if not R.blocking(grid, c)], n)
            for c, cell in zip(chars, cells, strict=True):
                R.st(c)["position"] = list(cell)
            for deep in (False, True):
                r = ai.suggest(chars[0], chars, set(), grid=grid, deep=deep)
                out["suggest"][f"{seed}-{n}-{'deep' if deep else 'shallow'}"] = [view(x) for x in r[:4]]
    foes = [(Path(f).stem, json.loads(Path(f).read_text(encoding="utf-8"))) for f in map(str, SHEETS[:6])]
    foes += [(cid, R.creature_sheet(R.creature_template(cid), cid)) for cid in ("wolf", "cyclops")]
    for i, (na, a) in enumerate(foes):
        for j, (nb, b) in enumerate(foes):
            if i < j and (i + j) % 3 == 0:
                for seed in (11, 12):
                    r = rating.duel(a, b, seed, pool)
                    out["duels"][f"{na}-{nb}-{seed}"] = [
                        r["winner"],
                        r["how"],
                        r["turns"],
                        r["dealt"],
                        r["taken"],
                        sorted(r["used"].items()),
                    ]
    return out


# --------------------------------------------------------------------------- the strength gates


def lower95(wins: float, n: int) -> float:
    p = wins / n
    return p - 1.96 * math.sqrt(max(p * (1 - p), 0.25 / n) / n)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true")
    p.add_argument(bench_data.SHIPPED_FLAG, action="store_true", help=bench_data.SHIPPED_HELP)
    p.add_argument("--freeze", action="store_true")
    p.add_argument("--quality", action="store_true")
    p.add_argument("--only", action="append", help="scene kinds to time (camps35, camps10, melee, bar)")
    p.add_argument("--sizes", default="10,20,50")
    p.add_argument("--counts", default="2,6,12,24,48")
    args, rest = p.parse_known_args(argv)
    if args.freeze:
        print(f"--freeze is retired: the AI reference is a syrupy snapshot now. Refreeze it with\n    {FREEZE_CMD}")
        return 2
    if args.quality:
        import bench_quality  # noqa: PLC0415  (kept apart: it needs the profile code)

        return bench_quality.run(rest)
    res = timings(
        tuple(int(x) for x in args.sizes.split(",")), tuple(int(x) for x in args.counts.split(",")), only=args.only
    )
    if args.check:
        bad = [
            (k, v[1], TARGETS[(k[0], k[2])])
            for k, v in res.items()
            if (k[1] == 50 or k[0] == "bar")
            and (k[0], k[2]) in TARGETS
            and v[1] is not None
            and v[1] > TARGETS[(k[0], k[2])]
        ]
        for k, got, want in bad:
            print(f"MISSED {k}: {got * 1000:.0f} ms > {want * 1000:.0f} ms")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
