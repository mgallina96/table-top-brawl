#!/usr/bin/env python3
"""The quick score on the rules' expectations against the old model, scene by scene (not collected by pytest).

    uv run python tests/bench_fidelity.py [--scenes N]

The scenes are bench_grid.frozen_cases()'s (the shipped roster, 2-4 fighters on the arena, seeds 1-4, the first
fighter to move), plus more of the same kind (`--scenes`). Each is ranked by the heuristic alone (suggest(deep=False))
with `ai.SCORE` "legacy" (value() on body(), the AI's own model of the rules) and "rules" (value() on R.expect() and
worth()). Printed: how often the best move agrees, how many of the legacy top 4 the rules' top 4 hold, the mean
difference of the score of a move both rank, and the parts (by label) that differ most, so what moved and why is
visible. Information for the checkpoint, not a gate.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_data  # noqa: E402,F401  (sets FIGHTS_DATA before fights is imported)
import bench_grid as G  # noqa: E402
from fights.engine import ai  # noqa: E402
from fights.engine import resolve as R  # noqa: E402

TOP = 4


def scenes(count: int) -> list[tuple[list[dict], dict]]:
    """`count` scenes: the frozen cases first (seeds 1-4, 2-4 fighters), then more of the same from higher seeds."""
    grid = R.default_grid()
    out = []
    seed = 1
    while len(out) < count:
        for n in (2, 3, 4):
            rng = random.Random(seed * 10 + n)
            chars = G.live(
                [G.sheet(rng.randrange(len(G.SHEETS)), f"F{i}", "red" if i % 2 else "blue") for i in range(n)], grid
            )
            cells = rng.sample([c for c in grid["cells"] if not R.blocking(grid, c)], n)
            for c, cell in zip(chars, cells, strict=True):
                R.st(c)["position"] = list(cell)
            out.append((chars, grid))
        seed += 1
    return out[:count]


def key(r: dict) -> tuple:
    """A move, for comparing rankings: action, target, the cell it goes to, the cell it goes to after."""
    return r["action"]["id"], (r["target"] or {}).get("name"), tuple(r["to"]) if r.get("to") else None, r.get("then")


def _name(label: str) -> str:
    """A part's label without its figures ("45% x 4.5 damage" is "damage"), so the same part adds up across moves."""
    words = [w for w in label.split() if not any(ch.isdigit() for ch in w) and w != "x"]
    return " ".join(words) or label


def ranked(chars: list[dict], grid: dict, mode: str) -> list[dict]:
    """The heuristic ranking of the first fighter's moves with ai.SCORE = `mode`."""
    old, ai.SCORE = ai.SCORE, mode
    try:
        return ai.suggest(chars[0], chars, set(), grid=grid, deep=False)
    finally:
        ai.SCORE = old


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scenes", type=int, default=120)
    p.add_argument(bench_data.SHIPPED_FLAG, action="store_true", help=bench_data.SHIPPED_HELP)
    args = p.parse_args(argv)
    best = held = total = 0
    gaps: list[float] = []
    parts: dict[str, list[float]] = defaultdict(list)
    for chars, grid in scenes(args.scenes):
        old, new = ranked(chars, grid, "legacy"), ranked(chars, grid, "rules")
        total += 1
        best += key(old[0]) == key(new[0])
        held += len({key(r) for r in old[:TOP]} & {key(r) for r in new[:TOP]})
        by_new = {key(r): r for r in new}
        for r in old:
            twin = by_new.get(key(r))
            if twin is None:
                continue
            gaps.append(twin["score"] - r["score"])
            mine, theirs = dict(r["parts"]), dict(twin["parts"])
            for label in mine.keys() | theirs.keys():
                parts[_name(label)].append(theirs.get(label, 0.0) - mine.get(label, 0.0))
    print(
        f"{total} scenes: the best move agrees in {best / total:.0%}, the rules' top {TOP} hold "
        f"{held / (TOP * total):.0%} of the legacy top {TOP}"
    )
    print(
        f"mean score difference (rules - legacy) over {len(gaps)} moves: {sum(gaps) / len(gaps):+.2f}, "
        f"mean |difference| {sum(abs(g) for g in gaps) / len(gaps):.2f}"
    )
    print("parts that differ most (rules - legacy, mean over the moves that carry them, count):")
    worst = sorted(parts.items(), key=lambda kv: -abs(sum(kv[1])) / max(1, len(gaps)))[:12]
    for label, xs in worst:
        print(f"  {label:34} {sum(xs) / len(xs):+6.2f}  x{len(xs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
