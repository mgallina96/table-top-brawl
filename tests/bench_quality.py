"""The AI's strength gate and quality figures (slow, not collected by pytest; also run by `tests/bench_grid.py --quality`).

- versus (the strength gate, stronger-ai): `--what versus --param NAME=OLD,NEW` plays mirror duels, the same sheet
  on both sides (the roster and baselines 3-7, tests/bench_rating.py's mirror pairs), one side with ai.NAME = OLD
  and the other with NEW, then the other way round on the same seed; at least 400 (`--duels`). NAME is a module
  attribute of ai.py (`HAZARD_WEIGHT`, `SCORE`'s old value is gone, ...) or a field of a profile (`DUEL.depth`); values are JSON
  (`true`, `2.5`) or plain text. `--picker suggest` (default: the fight screen's AI, suggest() with `--budget`,
  first move, no repeat penalty) or `choose` (the rating's AI). Gate: the NEW side's 95% interval reaches 50%. With
  `--with-fights` it also plays mirror fights (`--fights`, `--per-side`, `--size`: OLD as red against NEW as blue,
  then swapped), for behaviour that only matters in crowds; `--map maps/bar.json` plays them on a shipped map and
  `--duels 0` skips the duels (terrain: `--param HAZARD_WEIGHT=0,1 --duels 0 --with-fights --map maps/bar.json`).
- decisions (information, not a gate): mid-fight scenes of 6, 12 and 24 fighters (fixed-seed simulations on 20x20
  and 50x50 maps) and, for each, a few actors' turns: the pruned best move against the reference's (top-1
  agreement) and the regret, the reference's playout score of its own best move minus that of the pruned pick.
  Picks that are illegal or whose regret is above twice the actor's HP are listed.
- selfplay: whole fights between the FIGHT and DUEL profiles on the same sheets (sides swapped), the pruned side's
  win share (draws half) with its 95% interval; and the pruned AI on both sides against the reference on both sides
  for fight length and who wins.
- standoff (ai-breaks-standoffs): the author's free-for-all of 2026-10-17 replayed (tests/fixtures/
  standoff_warehouse.json: 11 roster sheets from fighters/, read only, on the warehouse, all on their own) with the
  fight screen's AI (FIGHT, ai.Repeats, ai.Stall) for `--seeds` seeds up to `--rounds` (200) rounds, with the stall
  pressure off (today) and on: the share of idle turns (ai.idle()), the longest quiet stretch, rounds to the last
  fighter standing and the worst two-cell streak (turns in a row moving back and forth between two cells).
  `--stall STEP/ROUNDS[,STEP/ROUNDS ...]` names the pressure settings tried (default 1.0/2).

- deathmatch (ai-traps-as-scenery): the Death Match scenario (data/scenarios/death_match.json: two blade traps by the
  spikes, Red and Blue at opposite gates, a ghoul at round 5) with two different roster sheets in the slots (picked by
  the seed), everyone played by the fight screen's AI, for `--seeds` seeds up to `--rounds` (60) rounds: the share of
  the fighters' acts aimed at a fixture, how many fights end with one side standing (the traps don't count) and the
  rounds that took. Target: under 10% over at least 100 seeds.

Every fight here (play(), the standoff) keeps an ai.Stall and passes its quiet rounds to suggest(), as the fight
screen does: `--param STALL_STEP=0,1.0` turns the pressure off for one side.

Everything runs in worker processes (one task per scene, duel or fight, all seeded).
"""

from __future__ import annotations

import copy
import json
import math
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_data  # noqa: E402  (sets FIGHTS_DATA: the fixtures, or data/ with --shipped)
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import ai  # noqa: E402
import bench_grid as G  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402

CREATURES = ("wolf", "cyclops")


# --------------------------------------------------------------------------- scenes and fights


def roster_sheet(i: int, name: str, side: str) -> dict:
    """The i-th fighter of the cycle: the shipped sheets, then the creatures."""
    cycle = len(G.SHEETS) + len(CREATURES)
    k = i % cycle
    if k < len(G.SHEETS):
        return G.sheet(k, name, side)
    c = R.creature_sheet(R.creature_template(CREATURES[k - len(G.SHEETS)]), name)
    c["side"] = side
    return c


def camps(n: int, grid: dict, seed: int, gap: int = 10, per_side: bool = False) -> list[dict]:
    """n fighters (n // 2 a side, the same sheets on both: a mirror) in two camps `gap` cells apart, on free cells."""
    rng = random.Random(seed)
    half = n // 2
    picks = [rng.randrange(1000) for _ in range(half)]
    chars = []
    for k in range(half):
        chars.append(roster_sheet(picks[k], f"R{k}", "red"))
        chars.append(roster_sheet(picks[k], f"B{k}", "blue"))
    chars = G.live(chars, grid)
    w, h = grid["w"], grid["h"]
    mid_x, mid_y = w // 2, h // 2
    for c in chars:
        red = c["name"].startswith("R")
        cx = mid_x - gap // 2 - 1 if red else mid_x + gap // 2 + 1
        for spread in range(2, 20):
            cell = (
                min(w - 2, max(1, cx + rng.randint(-spread // 2, spread // 2))),
                min(h - 2, max(1, mid_y + rng.randint(-spread, spread))),
            )
            if not R.blocking(grid, cell) and all(R.position(o) != cell for o in chars if R.position(o)):
                R.st(c)["position"] = list(cell)
                break
        else:
            raise RuntimeError("no room")
    return chars


def side_budget(c: dict, budgets: dict) -> ai.Budget:
    b = budgets[c["side"]]
    return getattr(ai, b) if isinstance(b, str) else b  # a profile's name: read when it plays (versus fights)


def turn(
    actor: dict,
    chars: list,
    order: list,
    grid: dict,
    rng: D.Dice,
    budgets: dict,
    env=frozenset(),
    deep: bool = True,
    params: dict | None = None,
    stall: ai.Stall | None = None,
) -> bool:
    """One fighter's turn by the AI (the best suggestion, deep) or a skipped one; False when they fled. `params`
    {side: (name, value)} sets an ai.py parameter while that side thinks (versus). `stall` is the fight's clock:
    its quiet rounds go to suggest() and the turn is noted on it."""
    before = ai.Stall.view(chars, grid, actor=actor) if stall is not None else None
    try:
        return _turn(actor, chars, order, grid, rng, budgets, env, deep, params, stall)
    finally:
        if stall is not None:
            stall.note(before, ai.Stall.view(chars, grid), len(order))


def _turn(actor, chars, order, grid, rng, budgets, env, deep, params, stall) -> bool:
    if not R.can_act(actor) or R.compel_stuck(actor, set(env), chars):
        if not R.dead(actor):
            R.upkeep_scene(actor, rng, grid)
            R.cleanup_scene(chars)
        return True
    with param(*(params or {}).get(actor["side"], (None, None))):
        ranked = ai.suggest(
            actor,
            chars,
            set(env),
            grid=grid,
            budget=side_budget(actor, budgets),
            deep=deep,
            stall=stall.quiet if stall is not None else 0,
        )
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
        return False
    return True


def finished(chars: list) -> str | None:
    """The side left standing, "" for none, None while two sides can still act."""
    sides = {c["side"] for c in chars if R.can_act(c)}
    if len(sides) > 1:
        return None
    return next(iter(sides), "")


def play(
    chars: list,
    grid: dict,
    seed: int,
    budgets: dict,
    max_rounds: int = 60,
    stop_round: int | None = None,
    deep: bool = True,
    params: dict | None = None,
):
    """A fight to the end (or `max_rounds` rounds, or `stop_round`): returns (winner side or None, rounds, order)."""
    rng = D.Dice(seed)  # the same draws as random.Random(seed)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    rounds = 0
    stall = ai.Stall()
    try:
        while rounds < max_rounds and (stop_round is None or rounds < stop_round):
            for actor in list(order):
                if actor not in order:
                    continue
                if (w := finished(chars)) is not None:
                    return (w or None), rounds, order
                turn(actor, chars, order, grid, rng, budgets, deep=deep, params=params, stall=stall)
            rounds += 1
        return None, rounds, order
    finally:
        pass


# --------------------------------------------------------------------------- decisions


def key_of(r: dict) -> tuple:
    return (
        r["action"]["id"],
        (r["target"] or {}).get("name"),
        tuple(r["to"]) if r.get("to") else None,
        (r["object"] or {}).get("name"),
        (r["compel_target"] or {}).get("name"),
        tuple(r["away"]) if r.get("away") else None,
    )


def later_of(r: dict) -> float:
    return sum(x for label, x in r["parts"] if label.startswith(ai.LATER))


def reference_score(r: dict, actor, chars, env, grid) -> float:
    """The reference's playout score of move `r` on the whole scene (what suggest() would give it if it were played out)."""
    mean, _ = ai.lookahead(r, actor, chars, None, None, env=env, cache={}, grid=grid, depth=ai.SEARCH_DEPTH)
    return mean + later_of(r)


def compare(chars: list, actor: dict, grid: dict, cfg: dict) -> dict:
    env = set()
    budget = ai.FIGHT._replace(k_enemies=cfg["ke"], k_allies=cfg["ka"])
    ref = ai.suggest(actor, chars, env, grid=grid, budget=ai.DUEL)
    saved = (ai.POTENTIAL_CELLS, ai.WIDE)
    ai.POTENTIAL_CELLS, ai.WIDE = cfg["pcells"], cfg["wide"]
    try:
        t0 = time.perf_counter()
        got = ai.suggest(actor, chars, env, grid=grid, budget=budget)
        spent = time.perf_counter() - t0
    finally:
        ai.POTENTIAL_CELLS, ai.WIDE = saved
    best, pick = ref[0], got[0]
    same = key_of(best) == key_of(pick)
    near = {key_of(r) for r in ref[: ai.SEARCH_TOP] if r.get("simulated") and (r is best or r.get("tied"))}
    legal = (
        R.why_not_scene(
            pick["action"],
            actor,
            pick["target"],
            env,
            pick["object"],
            chars,
            pick["compel_target"],
            to=pick.get("to"),
            grid=grid,
        )
        is None
    )
    regret = 0.0
    if not same:
        again = next((r for r in ref if key_of(r) == key_of(pick) and r.get("simulated")), None)
        regret = best["score"] - (again["score"] if again else reference_score(pick, actor, chars, env, grid))
    engaged = any(
        c is not actor
        and R.on_grid(c)
        and not ai.allied(actor, c, None)
        and R.cell_dist(R.position(c), R.position(actor)) <= ai.horizon(actor, budget)
        for c in chars
    )
    return {
        "same": same,
        "equal": key_of(pick) in near or same,
        "regret": regret,
        "ref": best["score"],
        "legal": legal,
        "ms": spent * 1000,
        "hp": R.st(actor)["hp"],
        "engaged": engaged,
        "n": len(chars),
        "cut": bool(pick.get("cut")),
        "ref_pick": f"{best['action']['id']}->{(best['target'] or {}).get('name')}",
        "pick": f"{pick['action']['id']}->{(pick['target'] or {}).get('name')}",
    }


def scene_task(args: tuple) -> list[dict]:
    """Simulate one fight of n fighters and compare the profiles on a few actors in a few of its rounds."""
    n, size, seed, rounds, actors, cfg = args
    grid = G.mkmap(size, f"q{size}_{os.getpid()}")
    chars = camps(n, grid, seed, gap=max(6, size // 3))
    rng = random.Random(seed)
    out = []
    done = 0
    for r in rounds:
        if r > done:  # the fight goes on from where it was (the same seed: the same order), quickly: no lookahead
            play(chars, grid, seed + 1, {"red": ai.FIGHT, "blue": ai.FIGHT}, stop_round=r - done, deep=False)
        done = r
        able = [c for c in chars if R.can_act(c)]
        if len({c["side"] for c in able}) < 2:
            break
        for actor in rng.sample(able, min(actors, len(able))):
            res = compare(chars, actor, grid, cfg)
            res.update(n=n, size=size, seed=seed, round=r)
            out.append(res)
    return out


def decisions(cfg: dict, workers: int) -> dict:
    tasks = []
    for n, size, seeds in ((6, 20, 14), (6, 50, 6), (12, 20, 14), (12, 50, 6), (24, 20, 6)):
        for s in range(seeds):
            tasks.append((n, size, 100 * n + s, (1, 4, 8), 3, cfg))
    rows = []
    t0 = time.perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        for part in pool.map(scene_task, tasks):
            rows += part
    print(f"{len(rows)} actor turns in {time.perf_counter() - t0:.0f} s")
    return report_decisions(rows)


def report_decisions(rows: list[dict]) -> dict:
    def summary(sub: list[dict], label: str):
        if not sub:
            return None
        top1 = sum(r["same"] for r in sub) / len(sub)
        eq = sum(r["equal"] for r in sub) / len(sub)
        scale = sum(abs(r["ref"]) for r in sub) / len(sub) or 1.0
        reg = sum(r["regret"] for r in sub) / len(sub)
        print(
            f"  {label:34} turns {len(sub):4d}  top-1 {top1:6.1%}  or tied with the best {eq:6.1%}  "
            f"mean regret {reg:6.3f} = {reg / scale:6.1%} of {scale:5.2f}"
        )
        return top1, reg / scale

    (G.OUT / "decisions.json").write_text(json.dumps(rows), encoding="utf-8")
    print("decision agreement (pruned FIGHT against the DUEL reference)")
    allr = summary(rows, "all turns")
    eng = summary([r for r in rows if r["engaged"]], "enemy within the horizon")
    summary([r for r in rows if r["engaged"] and r["n"] > ai.SMALL], "... and pruned (more than SMALL)")
    for n in sorted({r["n"] for r in rows}):
        summary([r for r in rows if r["n"] == n], f"{n} fighters")
        sub = sorted(r["ms"] for r in rows if r["n"] == n)
        print(
            f"      time per turn: median {sub[len(sub) // 2]:.0f} ms, 90th {sub[int(len(sub) * 0.9)]:.0f} ms, "
            f"max {sub[-1]:.0f} ms"
        )
    same_action = sum(r["pick"].split("->")[0] == r["ref_pick"].split("->")[0] for r in rows) / len(rows)
    close = sum(r["regret"] <= 0.25 for r in rows) / len(rows)
    print(f"  same action (any target) {same_action:.1%}; regret within 0.25 of the reference's best {close:.1%}")
    bad = [r for r in rows if not r["legal"] or r["regret"] > 2 * max(1, r["hp"])]
    for r in bad:
        print("  LIST:", {k: r[k] for k in ("n", "size", "seed", "round", "legal", "hp", "regret", "pick", "ref_pick")})
    cut = sum(r["cut"] for r in rows)
    print(f"  budget cut on {cut} turns; {len(bad)} listed")
    return {"all": allr, "engaged": eng, "bad": len(bad)}


# --------------------------------------------------------------------------- self-play


def fight_task(args: tuple) -> dict:
    """One whole fight: `red` and `blue` are budget names ("fight" or "duel")."""
    per_side, size, seed, red, blue, cfg = args
    fight_b = ai.FIGHT._replace(k_enemies=cfg["ke"], k_allies=cfg["ka"])
    budgets = {"red": fight_b if red == "fight" else ai.DUEL, "blue": fight_b if blue == "fight" else ai.DUEL}
    grid = G.mkmap(size, f"q{size}_{os.getpid()}")
    chars = camps(2 * per_side, grid, seed, gap=max(6, size // 3))
    winner, rounds, _ = play(chars, grid, seed + 7, budgets, max_rounds=cfg["rounds"])
    if winner is None:  # nobody finished in time: the side with the most hit points left is ahead
        hp = {s: sum(max(0, R.st(c)["hp"]) for c in chars if c["side"] == s) for s in ("red", "blue")}
        if hp["red"] != hp["blue"]:
            winner = max(hp, key=hp.get)
    left = {s: sum(R.can_act(c) for c in chars if c["side"] == s) for s in ("red", "blue")}
    return {
        "seed": seed,
        "red": red,
        "blue": blue,
        "winner": winner,
        "rounds": rounds,
        "left": left,
        "finished": rounds < cfg["rounds"],
    }


def interval(wins: float, n: int) -> tuple[float, float]:
    p = wins / n
    se = math.sqrt(max(p * (1 - p), 0.25 / n) / n)
    return p - 1.96 * se, p + 1.96 * se


def selfplay(cfg: dict, workers: int, fights: int, per_side: int, size: int, start: int = 0) -> dict:
    """Pairs of fights on the same scene: FIGHT as red against DUEL as blue, then the other way round. The rows
    are kept in a file per `start` (a batch), and the report covers every batch of this shape found."""
    tasks = []
    for s in range(start, start + fights // 2):
        seed = 5000 + s
        tasks.append((per_side, size, seed, "fight", "duel", cfg))
        tasks.append((per_side, size, seed, "duel", "fight", cfg))
    t0 = time.perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(fight_task, tasks))
    print(f"{len(rows)} fights in {time.perf_counter() - t0:.0f} s")
    (G.OUT / f"selfplay_{per_side}x{size}_{start}.json").write_text(json.dumps(rows), encoding="utf-8")
    rows = [r for p in sorted(G.OUT.glob(f"selfplay_{per_side}x{size}_*.json")) for r in json.loads(p.read_text())]
    score = []
    for r in rows:
        mine = "red" if r["red"] == "fight" else "blue"
        score.append(1.0 if r["winner"] == mine else 0.5 if r["winner"] is None else 0.0)
    share = sum(score) / len(score)
    lo, hi = interval(sum(score), len(score))
    pairs = [(score[i] + score[i + 1]) / 2 for i in range(0, len(score), 2)]  # same scene, both ways round
    pm = sum(pairs) / len(pairs)
    pse = math.sqrt(sum((x - pm) ** 2 for x in pairs) / max(1, len(pairs) - 1) / len(pairs))
    print(
        f"selfplay {per_side} a side on {size}x{size}: FIGHT win share {share:.1%} (95% {lo:.1%} .. {hi:.1%}); "
        f"paired by scene {pm - 1.96 * pse:.1%} .. {pm + 1.96 * pse:.1%}; "
        f"draws {sum(r['winner'] is None for r in rows)}; mean rounds {sum(r['rounds'] for r in rows) / len(rows):.1f}"
    )
    return {"share": share, "lo": lo, "hi": hi, "pairs_lo": pm - 1.96 * pse, "rows": rows}


def whole_fights(cfg: dict, workers: int, fights: int, per_side: int, size: int) -> None:
    """FIGHT on both sides against DUEL on both sides: how long fights last and who wins."""
    out = {}
    for name in ("fight", "duel"):
        tasks = [(per_side, size, 7000 + s, name, name, cfg) for s in range(fights)]
        with ProcessPoolExecutor(workers) as pool:
            rows = list(pool.map(fight_task, tasks))
        out[name] = rows
        reds = sum(r["winner"] == "red" for r in rows)
        draws = sum(r["winner"] is None for r in rows)
        print(
            f"  both sides {name:5}: rounds {sum(r['rounds'] for r in rows) / len(rows):5.1f}, red wins {reds}, "
            f"blue wins {len(rows) - reds - draws}, draws {draws}, survivors "
            f"{sum(sum(r['left'].values()) for r in rows) / len(rows):.1f}"
        )


# --------------------------------------------------------------------------- standoff (ai-breaks-standoffs)

STANDOFF = Path(__file__).resolve().parent / "fixtures" / "standoff_warehouse.json"


def standoff_scene() -> tuple[list[dict], dict, dict]:
    """The author's fight as it started: (sheets, grid, lethal). Sheets are read from paths.FIGHTERS and copied: nothing
    here is ever saved (no `_path`)."""
    spec = json.loads(STANDOFF.read_text(encoding="utf-8"))
    grid = R.load_map(str(R.resolve_scenario_path(spec["map"], None, R.scenario_map_bases())))  # under data/
    chars = []
    for f in spec["fighters"]:
        c = copy.deepcopy(R.load(str(R.resolve_scenario_path(f["sheet"], None, R.scenario_sheet_bases()))))
        c.pop("_path", None)
        assert c["name"] == f["name"], (c["name"], f["name"])
        chars.append(c)
    chars = G.live(chars, grid)
    for c, f in zip(chars, spec["fighters"], strict=True):
        R.st(c)["position"] = list(f["cell"])
    lethal = {R.fid(c): spec["lethality"] for c in chars}
    return chars, grid, lethal


def standoff_task(args: tuple) -> dict:
    """One replay of the author's fight with the fight screen's AI (FIGHT, Repeats, Stall). `pressure` False plays
    today's AI (the clock runs for the figures, suggest() gets stall 0); `step`, `quiet` set STALL_STEP and
    QUIET_ROUNDS."""
    seed, pressure, step, quiet, max_rounds = args
    ai.STALL_STEP, ai.QUIET_ROUNDS = step, quiet
    chars, grid, lethal = standoff_scene()
    rng = D.Dice(seed)  # the same draws as random.Random(seed)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    stall, memory = ai.Stall(), ai.Repeats()
    acts = idles = 0
    max_quiet = max_run = 0
    used: dict = {}
    streak: dict = {}  # name -> (cells of the current back-and-forth, its length)
    worst = (0, None)
    rounds, finished = 0, False
    t0 = time.perf_counter()
    try:
        while rounds < max_rounds and not finished:
            for actor in list(order):
                if actor not in order:
                    continue
                if sum(R.can_act(c) for c in chars) <= 1:
                    finished = True
                    break
                before = ai.Stall.view(chars, grid, None, lethal, actor=actor)
                if not R.can_act(actor) or R.compel_stuck(actor, set(), chars):
                    if not R.dead(actor):
                        R.upkeep_scene(actor, rng, grid)
                        R.cleanup_scene(chars)
                else:
                    fp = memory.fingerprint(actor, chars, None, grid)
                    ranked = ai.suggest(
                        actor,
                        chars,
                        set(),
                        None,
                        lethal,
                        grid=grid,
                        budget=ai.FIGHT,
                        order=list(order),
                        stall=stall.quiet if pressure else 0,
                        repeats=memory.penalty(R.fid(actor), fp),
                    )
                    if any(r.get("simulated") for r in ranked):
                        ranked = memory.rank(ranked, R.fid(actor), fp)
                    best = ranked[0]
                    acts += 1
                    if ai.idle(best, actor, chars, None, lethal, grid=grid):
                        idles += 1
                        used[best["action"]["id"]] = used.get(best["action"]["id"], 0) + 1
                    start = R.position(actor)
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
                    memory.record(R.fid(actor), best["action"]["id"], fp)
                    end = R.position(actor)
                    cells, n = streak.get(actor["name"], (frozenset(), 0))
                    if start is not None and end is not None and start != end:
                        both = cells | {start, end}
                        cells, n = (both, n + 1) if len(both) <= 2 else (frozenset((start, end)), 1)
                    else:
                        cells, n = frozenset(), 0
                    streak[actor["name"]] = (cells, n)
                    if n > worst[0]:
                        worst = (n, actor["name"])
                    if ev.get("fled"):
                        order.remove(actor)
                        chars.remove(actor)
                stall.note(before, ai.Stall.view(chars, grid, None, lethal), len(order))
                max_quiet, max_run = max(max_quiet, stall.quiet), max(max_run, stall.run)
            else:
                rounds += 1
        finished = finished or sum(R.can_act(c) for c in chars) <= 1
    finally:
        pass
    return {
        "seed": seed,
        "pressure": pressure,
        "step": step,
        "quiet": quiet,
        "acts": acts,
        "idle": idles,
        "max_quiet_rounds": max_quiet,
        "max_quiet_turns": max_run,
        "rounds": rounds,
        "finished": finished,
        "standing": sum(R.can_act(c) for c in chars),
        "streak": worst[0],
        "streak_by": worst[1],
        "idle_moves": used,
        "s": time.perf_counter() - t0,
    }


def report_standoff(rows: list[dict], label: str) -> dict:
    acts = sum(r["acts"] for r in rows)
    share = sum(r["idle"] for r in rows) / max(1, acts)
    done = [r for r in rows if r["finished"]]
    rounds = sorted(r["rounds"] for r in rows)
    worst = max(rows, key=lambda r: r["streak"])
    quiet = sorted(r["max_quiet_rounds"] for r in rows)
    used: dict = {}
    for r in rows:
        for k, v in r["idle_moves"].items():
            used[k] = used.get(k, 0) + v
    top = ", ".join(f"{k} {v}" for k, v in sorted(used.items(), key=lambda kv: -kv[1])[:5])
    ok = share <= 0.25 and len(done) == len(rows) and worst["streak"] <= 6
    print(
        f"standoff {label}: {len(rows)} seeds, idle share {share:.1%} of {acts} acts; finished {len(done)}/"
        f"{len(rows)}; rounds median {rounds[len(rounds) // 2]}, max {rounds[-1]}; longest quiet stretch "
        f"{quiet[-1]} rounds (median {quiet[len(quiet) // 2]}, {max(r['max_quiet_turns'] for r in rows)} turns); "
        f"worst two-cell streak {worst['streak']} ({worst['streak_by']}, seed {worst['seed']}); "
        f"{sum(r['s'] for r in rows):.0f} s of play; idle moves: {top}; "
        f"targets {'met' if ok else 'MISSED'}",
        flush=True,
    )
    return {
        "label": label,
        "share": share,
        "finished": len(done),
        "seeds": len(rows),
        "rounds": rounds,
        "max_quiet": quiet[-1],
        "streak": worst["streak"],
        "ok": ok,
    }


def standoff(args) -> list[dict]:
    """The author's fight, pressure off and on (each `--stall` setting), `--seeds` seeds each."""
    settings = [(False, ai.STALL_STEP, ai.QUIET_ROUNDS)] if not args.no_off else []
    for item in filter(None, args.stall.split(",")):
        step, _, quiet = item.partition("/")
        settings.append((True, float(step), int(quiet or ai.QUIET_ROUNDS)))
    G.OUT.mkdir(exist_ok=True)
    out = []
    for pressure, step, quiet in settings:
        tasks = [(1000 + s, pressure, step, quiet, args.rounds) for s in range(args.seeds)]
        with ProcessPoolExecutor(args.workers) as ex:
            rows = list(ex.map(standoff_task, tasks))
        label = f"pressure {step:g}/{quiet}" if pressure else "pressure off"
        (G.OUT / f"standoff_{label.replace(' ', '_').replace('/', '-')}.json").write_text(
            json.dumps(rows), encoding="utf-8"
        )
        out.append(report_standoff(rows, label))
    return out


# --------------------------------------------------------------------------- deathmatch (ai-traps-as-scenery)

DEATH_MATCH = paths.SCENARIOS / "death_match.json"


def deathmatch_scene(seed: int) -> tuple[list[dict], dict, dict, dict]:
    """Death Match as the fight screen sets it up, in memory (nothing spawned or saved): its blade traps on their
    cells, two different roster sheets (picked by `seed`) in the Red and Blue slots, the objects on the ground.
    Returns (chars, grid, lethal, scenario)."""
    sc = R.load_scenario(DEATH_MATCH)
    grid = R.load_map(sc["map_path"]) if sc["map_path"] else R.default_grid()
    rng = random.Random(seed)
    picks = rng.sample(range(len(G.SHEETS)), 2)
    chars, lethal, count, cells = [], {}, {}, []
    for f in sc["fighters"]:
        tpl = R.creature_template(f["creature"])
        k = count[f["creature"]] = count.get(f["creature"], 0) + 1
        c = R.creature_sheet(tpl, tpl["name"] if k == 1 else f"{tpl['name']} {k}")
        if f.get("side"):
            c["side"] = f["side"]
        chars.append(c)
        cells.append(f["at"])
    for k, s in zip(picks, sc["slots"], strict=True):
        c = G.sheet(k, s["label"], s["side"])
        c["_sheet"] = G.SHEETS[k].stem
        if s.get("lethality"):
            lethal[R.fid(c)] = s["lethality"]
        chars.append(c)
        cells.append(s["at"])
    chars = G.live(chars, grid)
    for c, cell in zip(chars, cells, strict=True):
        R.st(c)["position"] = list(cell)
    for o in sc["objects"]:
        chars[0].session.spawn_object(o["name"], 1, o["at"])
    return chars, grid, lethal, sc


def deathmatch_wave(sc: dict, rnd: int, chars: list, order: list, lethal: dict) -> None:
    """The scenario's round waves (Death Match: a ghoul at round 5), brought in when round `rnd` starts, each
    fighter on its cell if it is free: they act last in the round order."""
    for w in sc["waves"]:
        if w["when"].get("round") != rnd:
            continue
        for f in w["fighters"]:
            if not f.get("creature") or R.occupant(tuple(f["at"]), chars) is not None:
                continue
            tpl = R.creature_template(f["creature"])
            c = R.creature_sheet(tpl, tpl["name"])
            if f.get("side"):
                c["side"] = f["side"]
            if f.get("lethality"):
                lethal[R.fid(c)] = f["lethality"]
            c = chars[0].session.join(c, R.fresh_status(c))
            R.st(c)["position"] = list(f["at"])
            chars.append(c)
            order.append(c)


def deathmatch_task(args: tuple) -> dict:
    """One Death Match with the fight screen's AI on every side (FIGHT, Repeats, Stall), up to `max_rounds` rounds:
    the fighters' acts (not the traps'), the ones aimed at a fixture, whether one side was left standing (the traps
    don't count, as on the fight screen) and the rounds it took."""
    seed, max_rounds = args
    chars, grid, lethal, sc = deathmatch_scene(seed)
    sheets = [c["_sheet"] for c in chars if c.get("_sheet")]
    rng = D.Dice(seed)  # the same draws as random.Random(seed)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    stall, memory = ai.Stall(), ai.Repeats()
    acts = at_trap = 0
    first: dict = {}  # each slot fighter's first act that was aimed at someone: who
    rounds, winner = 0, None

    def standing_sides():
        return {c["side"] for c in chars if not R.fixed(c) and R.can_act(c)}

    t0 = time.perf_counter()
    try:
        while rounds < max_rounds and winner is None:
            if rounds:
                deathmatch_wave(sc, rounds + 1, chars, order, lethal)
            for actor in list(order):
                if actor not in order:
                    continue
                if len(left := standing_sides()) <= 1:
                    winner = next(iter(left), "")
                    break
                before = ai.Stall.view(chars, grid, None, lethal, actor=actor)
                if (
                    not R.can_act(actor)
                    or R.compel_stuck(actor, set(), chars)
                    or R.fixed_idle(actor, set(), chars, grid)
                ):
                    if not R.dead(actor):
                        R.upkeep_scene(actor, rng, grid)
                        R.cleanup_scene(chars)
                else:
                    fp = memory.fingerprint(actor, chars, None, grid)
                    ranked = ai.suggest(
                        actor,
                        chars,
                        set(),
                        None,
                        lethal,
                        grid=grid,
                        budget=ai.FIGHT,
                        order=list(order),
                        stall=stall.quiet,
                        repeats=memory.penalty(R.fid(actor), fp),
                    )
                    if any(r.get("simulated") for r in ranked):
                        ranked = memory.rank(ranked, R.fid(actor), fp)
                    best = ranked[0]
                    if not R.fixed(actor):
                        acts += 1
                        t = best["target"]
                        hit_trap = t is not None and R.fixed(t)
                        at_trap += hit_trap
                        if t is not None and actor.get("_sheet") and actor["name"] not in first:
                            first[actor["name"]] = t["name"]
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
                    memory.record(R.fid(actor), best["action"]["id"], fp)
                    if ev.get("fled"):
                        order.remove(actor)
                        chars.remove(actor)
                stall.note(before, ai.Stall.view(chars, grid, None, lethal), len(order))
            else:
                rounds += 1
        if winner is None and len(left := standing_sides()) <= 1:
            winner = next(iter(left), "")
    finally:
        pass
    return {
        "seed": seed,
        "sheets": sheets,
        "acts": acts,
        "at_trap": at_trap,
        "finished": winner is not None,
        "winner": winner or None,
        "rounds": rounds,
        "first": first,
        "s": time.perf_counter() - t0,
    }


def report_deathmatch(rows: list[dict], label: str = "") -> dict:
    acts = sum(r["acts"] for r in rows)
    share = sum(r["at_trap"] for r in rows) / max(1, acts)
    done = [r for r in rows if r["finished"]]
    rounds = sorted(r["rounds"] for r in done) or [0]
    mean = sum(r["rounds"] for r in done) / max(1, len(done))
    wins: dict = {}
    for r in done:
        wins[r["winner"] or "nobody"] = wins.get(r["winner"] or "nobody", 0) + 1
    firsts = [n for r in rows for n in r["first"].values()]
    trap_first = sum(n.startswith("Blade") for n in firsts) / max(1, len(firsts))
    ok = share < 0.10 and len(rows) >= 100
    print(
        f"deathmatch{label}: {len(rows)} seeds, {share:.1%} of {acts} acts aimed at a fixture (first blow at a "
        f"trap {trap_first:.0%}); finished {len(done)}/{len(rows)} ({len(done) / max(1, len(rows)):.0%}); rounds "
        f"to the end mean {mean:.1f}, median {rounds[len(rounds) // 2]}, max {rounds[-1]}; won by "
        f"{', '.join(f'{k} {v}' for k, v in sorted(wins.items()))}; {sum(r['s'] for r in rows):.0f} s of play; "
        f"target (under 10% over 100+ seeds) {'met' if ok else 'MISSED'}",
        flush=True,
    )
    return {"share": share, "acts": acts, "finished": len(done), "seeds": len(rows), "mean_rounds": mean, "ok": ok}


def deathmatch(args) -> dict:
    """Death Match, `--seeds` seeds, both slots AI-played, up to `--rounds` rounds."""
    tasks = [(2000 + s, args.rounds) for s in range(args.seeds)]
    with ProcessPoolExecutor(args.workers) as ex:
        rows = list(ex.map(deathmatch_task, tasks))
    G.OUT.mkdir(exist_ok=True)
    (G.OUT / "deathmatch.json").write_text(json.dumps(rows), encoding="utf-8")
    return report_deathmatch(rows)


# --------------------------------------------------------------------------- versus (the strength gate)


@contextmanager
def param(name: str | None, value):
    """ai.NAME = value for a while (NAME may be PROFILE.field, a field of a budget profile); None: nothing."""
    if name is None:
        yield
        return
    head, _, field = name.partition(".")
    old = getattr(ai, head)
    setattr(ai, head, old._replace(**{field: value}) if field else value)
    try:
        yield
    finally:
        setattr(ai, head, old)


def parse_param(text: str) -> tuple[str, object, object]:
    """ "NAME=OLD,NEW" -> (NAME, old, new); values are JSON when they parse, else text."""
    name, _, values = text.partition("=")
    old, sep, new = values.partition(",")
    if not name or not sep:
        raise SystemExit(f"--param wants NAME=OLD,NEW, not {text!r}")
    head = name.partition(".")[0]
    if not hasattr(ai, head):
        raise SystemExit(f"ai.py has no {head!r}")

    def val(v):
        try:
            return json.loads(v)
        except ValueError:
            return v

    return name, val(old), val(new)


class Versus:
    """A duel picker that thinks with ai.NAME = value: suggest()'s first move with the profile `budget` (read
    while the parameter is set), or choose()'s (the rating's AI)."""

    def __init__(self, name: str, value, how: str = "suggest", budget: str = "DUEL"):
        self.name, self.value, self.how, self.budget = name, value, how, budget

    def __call__(self, actor, foe, acts, scene, grid, rng):
        from fights.engine import rating as RT

        with param(self.name, self.value):
            if self.how == "choose":
                return RT.pick_choose(actor, foe, acts, scene, grid, rng)
            r = ai.suggest(actor, scene, set(), RT.DUEL_SIDES, acts=acts, grid=grid, budget=getattr(ai, self.budget))[0]
            return ai.Move(
                r["action"],
                r["target"],
                r["object"],
                r["compel_target"],
                r.get("to"),
                r.get("away"),
                r.get("land"),
                then=r.get("then"),
            )


def versus_duel_task(args: tuple) -> dict:
    """One mirror pair on one seed: OLD as the Fighter and NEW as the Opponent, then the other way round."""
    from fights.engine import rating as RT

    name, sheet, seed, old, new, pool = args
    one = RT.duel(sheet, sheet, seed, pool, picker=(old, new))
    two = RT.duel(sheet, sheet, seed, pool, picker=(new, old))

    def score(r, side):
        return 0.5 if r["winner"] is None else float(r["winner"] == side)

    return {
        "name": name,
        "seed": seed,
        "scores": [score(one, 1), score(two, 0)],
        "turns": [one["turns"], two["turns"]],
        "draws": [one["winner"] is None, two["winner"] is None],
    }


def versus_fight_task(args: tuple) -> dict:
    """One mirror fight: red thinks with OLD, blue with NEW (or swapped); the score is NEW's."""
    per_side, size, seed, name, red, blue, new_side, rounds, map_path = args
    grid = R.load_map(map_path) if map_path else G.mkmap(size, f"v{size}_{os.getpid()}")
    chars = camps(2 * per_side, grid, seed, gap=max(6, size // 3))
    params = {"red": (name, red), "blue": (name, blue)}
    winner, n, _ = play(chars, grid, seed + 7, {"red": "FIGHT", "blue": "FIGHT"}, max_rounds=rounds, params=params)
    if winner is None:  # nobody finished in time: the side with the most hit points left is ahead
        hp = {s: sum(max(0, R.st(c)["hp"]) for c in chars if c["side"] == s) for s in ("red", "blue")}
        if hp["red"] != hp["blue"]:
            winner = max(hp, key=hp.get)
    return {
        "seed": seed,
        "score": 0.5 if winner is None else float(winner == new_side),
        "rounds": n,
        "draw": winner is None,
    }


def versus(args) -> dict:
    """The strength gate: NEW against OLD in mirror duels (and fights): NEW's win share with its 95% interval."""
    import bench_rating as BR

    name, old, new = parse_param(args.param)
    pool = R.common_actions()
    out = {"param": name, "old": old, "new": new}
    if args.duels:  # --duels 0: the mirror fights alone (a map-only parameter: the duels are on the arena)
        pairs = BR.mirror_pairs(max(1, math.ceil(args.duels / 2 / len(BR.mirror_pairs(1)))))
        po, pn = (Versus(name, old, args.picker, args.budget), Versus(name, new, args.picker, args.budget))
        t0 = time.perf_counter()
        with ProcessPoolExecutor(args.workers) as ex:
            rows = list(
                ex.map(versus_duel_task, [(n, s, seed, po, pn, pool) for n, s, _, _, seed in pairs], chunksize=2)
            )
        sc = [x for r in rows for x in r["scores"]]
        lo, hi = interval(sum(sc), len(sc))
        share = sum(sc) / len(sc)
        out.update(
            duels=len(sc),
            share=share,
            lo=lo,
            hi=hi,
            draws=sum(d for r in rows for d in r["draws"]) / len(sc),
            passes=hi >= 0.5 and len(sc) >= 400,
        )
        print(
            f"versus {name}: {old!r} -> {new!r}, {args.picker} picks: NEW wins {share:.1%} (95% {lo:.1%} .. "
            f"{hi:.1%}) of {len(sc)} mirror duels, draws {out['draws']:.1%}, {time.perf_counter() - t0:.0f} s: "
            f"{'passes' if out['passes'] else 'too few duels for' if len(sc) < 400 else 'FAILS'} the gate",
            flush=True,
        )
    if args.with_fights:
        tasks = []
        for s in range(args.fights // 2):
            seed = 9000 + s
            tasks.append((args.per_side, args.size, seed, name, old, new, "blue", args.rounds, args.map))
            tasks.append((args.per_side, args.size, seed, name, new, old, "red", args.rounds, args.map))
        with ProcessPoolExecutor(args.workers) as ex:
            fights = list(ex.map(versus_fight_task, tasks))
        fs = [r["score"] for r in fights]
        flo, fhi = interval(sum(fs), len(fs))
        out.update(fights=len(fs), fight_share=sum(fs) / len(fs), fight_lo=flo, fight_hi=fhi)
        where = args.map or f"{args.size}x{args.size}"
        print(
            f"  mirror fights {args.per_side} a side on {where}: NEW wins {sum(fs) / len(fs):.1%} "
            f"(95% {flo:.1%} .. {fhi:.1%}) of {len(fs)}, draws {sum(r['draw'] for r in fights)}",
            flush=True,
        )
    return out


def run(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument(bench_data.SHIPPED_FLAG, action="store_true", help=bench_data.SHIPPED_HELP)
    p.add_argument(
        "--what", default="all", choices=["decisions", "selfplay", "whole", "versus", "standoff", "deathmatch", "all"]
    )
    p.add_argument("--seeds", type=int, default=20, help="standoff: seeds per setting; deathmatch: seeds")
    p.add_argument("--stall", default="1.0/2", help="standoff: STALL_STEP/QUIET_ROUNDS settings tried, comma separated")
    p.add_argument("--no-off", action="store_true", help="standoff: skip the run with the pressure off")
    p.add_argument("--param", help="versus: NAME=OLD,NEW (an ai.py attribute or PROFILE.field)")
    p.add_argument("--duels", type=int, default=400, help="versus: at least this many mirror duels")
    p.add_argument("--picker", default="suggest", choices=["suggest", "choose"], help="versus: the AI the duels use")
    p.add_argument("--budget", default="DUEL", help="versus: the profile suggest() plays with in the duels")
    p.add_argument("--with-fights", action="store_true", help="versus: mirror fights too (--fights, --per-side)")
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--fights", type=int, default=200)
    p.add_argument("--per-side", type=int, default=12)
    p.add_argument("--size", type=int, default=20)
    p.add_argument("--map", help="versus: the mirror fights' map file (default: a synthetic --size map)")
    p.add_argument("--ke", type=int, default=ai.K_ENEMIES)
    p.add_argument("--ka", type=int, default=ai.K_ALLIES)
    p.add_argument("--rounds", type=int, default=60)
    p.add_argument("--start", type=int, default=0, help="first scene seed of this batch of self-play")
    p.add_argument("--pcells", type=int, default=ai.POTENTIAL_CELLS)
    p.add_argument("--wide", type=int, default=1)
    args, _ = p.parse_known_args(argv if argv is not None else sys.argv[1:])
    cfg = {"ke": args.ke, "ka": args.ka, "rounds": args.rounds, "pcells": args.pcells, "wide": args.wide}
    print("config", cfg)
    if args.what == "standoff":
        if args.rounds == 60:  # the default of the other fights: the standoff's cap is 200
            args.rounds = 200
        standoff(args)
        return 0
    if args.what == "deathmatch":
        deathmatch(args)
        return 0
    if args.what == "versus":
        if not args.param:
            p.error("--what versus needs --param NAME=OLD,NEW")
        versus(args)
        return 0
    if args.what in ("decisions", "all"):
        decisions(cfg, args.workers)
    if args.what in ("selfplay", "all"):
        selfplay(cfg, args.workers, args.fights, args.per_side, args.size, args.start)
    if args.what in ("whole", "all"):
        whole_fights(cfg, args.workers, max(10, args.fights // 5), args.per_side, args.size)
    return 0


if __name__ == "__main__":
    sys.exit(run())
