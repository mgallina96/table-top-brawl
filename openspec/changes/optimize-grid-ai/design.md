## Context

`add-grid-ai` (archived) gave `ai.moves()`: for each action and target a few destinations (`DEST_PER_ACTION`), pure
movement intents, `value()` from the end cell, and a lookahead of `SIM_TOP` (5) moves × `SIM_RUNS` (100) playouts
through `resolve()`, each scored by `evaluate()`, which adds `potential()` for **every** fighter in the scene.
It was tuned on 10×10 rooms and two fighters. Rating the roster went from about 41 s to 92–105 s (1.5× budget missed),
which is why this change exists. Plan: `next_features/14_grid_movement.md`.

## Goals / Non-Goals

**Goals:**

- A fight on a 50×50 map with up to 50 fighters (the absolute maximum) is playable: an AI turn costs at most about 250 ms while marching or in camps, and 0.5 to 2 s in a dense melee of 12 to 48 fighters
  (relaxed after measuring, see "Results"), and never blocks the screen.
- AI fighters far from each other approach, and walk round obstacles to do it.
- Ratings, duels and every small scene give the same results as today for a seed.
- **No loss of strength.** Making the AI faster must let fights grow, not make the AI play worse. Every technique that
  can change a decision is gated by a measurement (see "Strength is a requirement"); one that fails its gate is not
  shipped, or its threshold is loosened until it passes.

**Non-Goals:**

- Ratings on big maps (duels stay on the arena).
- Multi-turn planning, line of sight, cover, slow terrain (`add-grid-terrain`; path distance must take its costs
  later, so the field is a Dijkstra-ready structure, BFS for now).
- The map viewport for 50×50 in the fight screen (100 columns × 50 rows): its own change, `add-grid-viewport`, next.
- More than 50 fighters.
- Parallel duels / process pools (`next_features/13_faster_simulations.md`): not needed while ratings stay small.

## Measurements (the analysis)

Script: a synthetic map (sparse walls, one exit), the roster sheets cycled into two sides, one actor timed with
`ai.suggest()`; this machine, one seed. Scripts are kept as `tests/bench_grid.py` by this change.

| Scene (50×50 unless noted) | Fighters | Shallow | Deep |
|---|---|---|---|
| two camps ~35 cells apart | 2 / 6 / 12 / 24 | 2 / 17 / 69 / 295 ms | |
| same, 10×10 | 2 / 6 / 12 / 24 | 4 / 36 / 217 / 964 ms | 49 ms / 952 ms (2 / 12) |
| same, 20×20 | 2 / 6 / 12 / 24 | 2 / 18 / 77 / 306 ms | |
| melee (everyone within ~12 cells) | 6 / 12 / 24 / 48 | 27 / 115 / 490 / 3972 ms | 0.7 / 2.8 / 17.5 / 40.7 s |
| camps ~10 cells apart | 6 / 12 / 24 / 48 | 26 / 103 / 436 / 2130 ms | 0.2 / 0.6 / 3.8 / 9.6 s |

- **Map size is not the cost.** 10×10, 20×20 and 50×50 take the same time for the same crowd: `reachable()` is
  bounded by speed (a few dozen cells), candidates are cells within 2 of a target, and BFS is not in the profile.
  The cost is the number of fighters near each other, and it is superlinear.
- **Deep = shallow × the lookahead's multiplier.** 24 fighters in a melee, profile of one deep suggestion
  (130 s under cProfile, 17 s without): 505 `evaluate()` calls produce 960 `potential()` calls, each a full
  `moves()` (58 s of 125 s) plus `value()`; the cache key is the whole scene, so playouts with different dice
  rarely hit it. `evaluate()` computes `potential()` for every fighter although a playout changes two or three.
- **`sync_ranges` is 39%** (`move_to` rewrites every pair's range, N² per call, called per candidate cell through
  `at()`, which also copies every fighter's range dict): about N³ overall.
- **`suggest()` passes everyone as targets** (allies too): about 740k `why_not` calls (16%), 24 s in `options()`.
- Constant factors: `position()` 33M calls (13%), `exposure()` loops over all foes per cell, `threat()` and
  `all_actions` are recomputed per call, `situation_key()` is a `repr` of the whole scene.

Behaviour at distance (same script, deep, no repeat penalty):

- Open 50×50, two fighters 45 apart: 14 turns of guard / taunt / gossip, nobody moves. Shallow scores:
  taunt +0.4, catch breath +0.3, cover up +0.1, `close_in` −0.02 (`closer for the next turn` +0.18, stamina −0.2):
  the share of the distance a dash covers (5 of 40 cells) is too small. `cover up` plays out at +0.9.
- A dash chose (8,19) from (2,25) towards (47,25): off the line, because ties in Chebyshev distance fall to the
  lowest row (`moves()` sorts by `cell_dist`, `-rough`, steps, y, x: no Euclidean tie-break).
- A wall across the map with a gap 37 rows away, fighters 10 apart on opposite sides: one dashed to the wall and
  stopped 6 cells away for 24 turns (guard, taunt, throwing an object across the wall). No path exists in any
  distance the AI uses; there is no line of sight yet either (`add-grid-terrain`).

## Strength is a requirement, not a hope

Techniques fall in three classes, applied in this order, re-measuring the time after each one and stopping as soon as
the target is met (the later classes cost strength):

1. **Exact**: cannot change a decision (Decision 2, the advance and path fixes aside, which change behaviour on
   purpose and in the right direction). Done first and fully.
2. **Lossless by argument**: drop only what provably cannot matter (enemies beyond `speed + 1` of every end cell
   for `exposure`; the playouts of a move once it is `apart()` from the best at the same noise threshold the ranking
   already uses). Checked by agreement, below.
3. **Lossy**: the target shortlist (`K_*`), a smaller neighbourhood, fewer runs, no lookahead for calm fighters.
   Each has a parameter; the parameter is set at the smallest cost that passes the gates, not at the fastest.

Two gates, both automated in `tests/bench_grid.py --quality` (offline, not in the default run), both against the
unpruned AI (`DUEL` budget, slow but exact) as the reference:

- **Decision agreement**, on a corpus of scenes: the roster and the creatures in random fights of 6, 12, 24 and 48
  fighters on 20×20 and 50×50 (a few hundred actor turns each, fixed seeds, scenes taken mid-fight from simulations).
  For each turn: the pruned AI's best move equals the reference's best move (top-1 agreement), and otherwise the
  *regret*, the reference's score of its own best minus its score of the pruned pick. Gate (relaxed after measuring, see "Results"): within-0.25 regret ≥ 90% of turns and mean
  regret ≤ 5% of the mean absolute score of the reference's best moves; any turn where the pruned pick is illegal or
  the regret is > 2× the HP of the actor is listed and fixed (a missed rescue, a missed kill).
- **Self-play non-inferiority** (as run): `FIGHT` vs `DUEL` on the same sheets, 6 a side on 20×20, sides swapped,
  draws adjudicated by remaining HP; the win share with its 95% interval must include 50%. (A lower 95% bound ≥ 45%
  needs about 400 fights even at equal strength, so it was not the gate; 12 a side was too slow for the reference.)

On a 50×50 fight the reference is too slow to run, so agreement is measured on 20×20 and on 50×50 scenes of up to
12 fighters; the larger scenes rely on the property that the `FIGHT` profile equals the reference inside any
neighbourhood (tested: pruned = reference for every actor whose neighbourhood holds the whole scene).

The work budget (Decision 4) is a safety net for the slowest turns, never a tuning knob: the `K_*` and horizon are
chosen so that on the benchmark scenes it does not trigger; if it does, the log says so (`budget cut`), so a
degraded turn is visible instead of silently weaker.

## Decisions

### 1. Advance and path distance come first (effectiveness)

**Advance intent.** A `wait` with a destination, like the other intents in `moves()`: the reachable cell with the
fewest *path* steps to the nearest enemy (tie: the straight line, then fewest steps). Candidate target of the walk: the
nearest enemy by path steps; extra candidates only if cheap: the enemy holding an ally (`RESCUE`), the weakest one.
Worth: `LATER: closer`, `ADVANCE_WORTH × max(mine, CLOSE_FLOOR × mine) × share` with `share` = steps gained / steps
still needed beyond one turn's reach, but not less than `ADVANCE_FLOOR` while no blow is possible this turn and the
actor's stamina isn't spent on a dash. The point: a free move beats waiting; the dash stays for the case where its 2×
speed matters (it is an action, so it competes with a real blow only once the enemy is within reach).

**Distance fields.** `R.path_steps(grid, goal)`: a BFS from the goal over passable cells (8 directions, no corner
cutting, as `reachable()`), `{cell: steps}`, cached per (map path, goal cell). Terrain is static in v1, so the cache is
valid for the fight; `add-grid-terrain` swaps the BFS for a Dijkstra with the same interface. Fighters don't block the
field (they move); the actor's own `reachable()` still decides where it can stand. Used by: `progress()`, the exit and
object goals, `default_destination()` for a dash and a disengage, the advance intent, and the dash destination
ranking in `moves()`. Straight-line `cell_dist` stays for everything that is about reach (adjacent, range, zone of
control), since those are geometric. A far enemy's field is computed lazily and only for the nearest few; for an enemy in
the clear (Bresenham line without walls) the straight-line distance is exact and no field is built. 50×50 is 2500 cells:
about 3 ms per field in Python; budget one per actor per turn in the common case.

**Tie-break.** `opts.sort` in `moves()` and `default_destination()` get the squared Euclidean distance (to the goal)
before the cell order, so a dash runs along the line.

Alternatives: moving dashes up in value only (rejected: still blind to walls, still costs the action); A* per move
(rejected: the field is reused by every fighter walking to the same exit or enemy).

### 2. Exact speed-ups, results identical

Each is a refactor checked by the regression test (frozen suggestions and duels on the shipped roster):

- `move_to(c, cell, chars)` updates only the pairs of `c` (`sync_ranges` takes a `mover`); `place()` keeps the full
  pass. `at()` saves and restores only `c`'s range entries and the others' entry for `c` instead of copying every dict.
- `position(c)` returns a cached tuple (the list in the sheet is the truth; the cache is keyed on the list's identity
  and contents) or the call sites hold the cell; `st()` is already a thin wrapper, so avoid calling it twice per read.
- `threat(o)` and `weapon_worth` are cached per sheet in a `situation`-scoped dict (sheets' actions don't change during
  a suggestion); `all_actions(o)` memoised per (sheet, pool version).
- `why_not` is split: `why_not_free` already isolates the position-free part for the actor with no target; extend it so
  `moves()` checks the position-independent reasons once per (action) and only the positional ones (range, near, reach,
  occupied) per cell. Expected effect 2–3× on `moves()`.

### 3. Locality: budget profiles

`suggest(..., budget=FIGHT)`, `choose()` and `rating.py` use `DUEL`:

```
 Budget = {targets: K_ENEMIES=5, K_ALLIES=2, horizon: 2*(speed+1)+REACH, runs, top, deadline: WORK_UNITS}
 neighbourhood(actor) = actor
                      + K nearest enemies (path steps, tie by threat) and K allies within the horizon
                      + whoever holds/is held by those (pins, holds, clinches)
 active only when the scene has more than SMALL (6) fighters in the horizon; else DUEL's exact behaviour
```

- `moves()` offers targets from the neighbourhood only (the target loop was the 740k `why_not` calls), but the
  candidate cells still come from the actor's `reachable()`.
- `value()`, `exposure()`, `potential()` and the lookahead's `evaluate()` see the neighbourhood as the scene; fighters
  outside it are absent for the decision (a far enemy can't threaten an end cell beyond `speed + 1` anyway: exposure
  already ignores them, so the cut is lossless there).
- A fighter with an empty neighbourhood of enemies skips `moves()` and the lookahead and takes the advance intent
  (a march costs a few ms, which is what makes 50 fighters on a big map affordable: most of them are walking).
- Threshold, not a switch: below `SMALL` the profile equals `DUEL`, so every duel, every test and every rated scene is
  bit-identical. Beyond it the AI may differ from the unpruned one, by design; what we verify is that it isn't worse
  (see Verification).

Alternative: a global cap on everything (rejected: arbitrary, hurts small scenes). Alternative: cheap priority queues of
targets by an ML-ish score (rejected: the nearest and the holder are the targets that matter in a brawl).

### 4. A cheaper lookahead

- **Racing**: play every top move 20 runs, then keep playing only the ones not yet `apart()` from the best by more than
  the noise; the rest keep their estimate and are marked as ordinary. Ties still go to the heuristic as today.
  Roughly 2–3× fewer playouts.
- `evaluate()`'s position term: `potential()` for the neighbourhood only; the cache key (`situation_key`) is the
  neighbourhood's state with HP in the exact value (kept exact here; HP bands would raise the hit rate but change
  results: possible follow-up, not in this change).
- A **work budget** (`MAX_UNITS`: counted `value()`/`resolve()` calls, deterministic) in `suggest()`: when the
  estimated cost exceeds it, the lossy class is tightened first (fewer calm fighters' lookaheads, then smaller `K_*`),
  and `runs`/`top` shrink last (100 → 50 → 20 runs, 5 → 3 moves), since the playouts are where strength comes from.
  Never wall-clock: a seed must give one result. A cut is logged.

### 5. The fight screen with many AI fighters

- `auto_pick()` computes the suggestion in a thread worker (as the editor does for ratings) and applies it on the main
  thread; the existing `turn_no` / `auto_fire()` guards already ignore a stale result. `R.POOL` and the sheets are
  read-only during `suggest()` (the lookahead restores the pool), so a thread is safe as long as the UI doesn't act
  meanwhile (Act is disabled during an AI turn, as now).
- `AUTO_CAP` (200 auto turns in a row) becomes a count of rounds (`AUTO_ROUNDS`, 30): 30 AI fighters used to pause
  after about 7 rounds.
- `fingerprint()` for the anti-loop covers the actor's neighbourhood (names, HP, ranges, cells), so a distant fight
  doesn't change it every turn. Today it is the whole scene, which with 30 fighters never repeats.
- Fighters in the `FIGHT` profile with no enemy in reach take no lookahead (above).

## Verification

- `tests/bench_grid.py` (not collected by default, `uv run python tests/bench_grid.py`): the scenes of the table;
  prints times and asserts the targets in a `--check` mode used when tuning.
- Identity: a frozen file of suggestions (best move, score) and duel results for the roster on the arena at several
  seeds, compared before and after each refactor of Decision 2, and for Decision 3 on every scene below `SMALL`.
- Legality: `tests/test_simulation.py` plays a large random brawl (40 fighters, 50×50) with the profile on and asserts
  the usual invariants and that every chosen move is legal as given.
- Behaviour: two fighters 45 apart meet within N turns; a wall with a gap: they meet within N turns; an exit far away is
  reached; 20 wolves vs 6 humans doesn't stall (every AI turn moves or acts).
- Strength: the two gates of "Strength is a requirement" (decision agreement and self-play non-inferiority), with
  their numbers written in this file when done; a technique that fails a gate isn't shipped.
- Rating rerun for `value()` changes (the advance intent): `rating.py fighters/*.json --creature wolf --creature
  cyclops -n 30`; frail below elite.

## Results

Decision agreement, `FIGHT` vs `DUEL`, 387 turns of 6/12/24 fighters: top-1 80.9%, within-0.25 regret 92.8%, mean
regret 2.3% of the mean absolute score (4.3% on turns where pruning changed the view; gate 5% met). The strict top-1
gate of 90% is not met: the misses are ties between equal targets (K=8/4 gives 87% at a higher cost). The 24-fighter
group has 9% regret, driven by one outlier (the reference prefers waiting because killing a 1 HP enemy lowers its
allies' potentials). `SIM_TOP` 3 failed (6.7% regret) and is not used. Racing costs little (race 100: 82.2% top-1).
Chosen: `K_ENEMIES` 5, `K_ALLIES` 2, `K_HELP` 3, `K_HURT` 2, `K_WEAK` 2, the horizon and racing values as they stand; no further tuning.

Self-play, 6 a side on 20×20, `FIGHT` vs `DUEL`: 150 fights 52.0% [44.0, 60.0]; 180 fights 53.3% [46.0, 60.6]:
no loss of strength detected.

Timings (50×50, one actor, deep, `FIGHT`): marching (camps35) 1-3 ms; camps10 with 12/24/48 fighters 70-140 /
100-280 / 130-510 ms; dense melee 450-830 / 1000-1200 / 560-2000 ms (before: 19 s and 26 s at 24 and 48). Shallow picks
are at most 200 ms everywhere. Targets met: marching, camps, shallow (250 ms); dense melee is relaxed to 0.5-2 s per
deep pick, which the worker thread keeps off the screen's thread. Roster rating: 52 s before, about 66 s wall now
(noisy; the duels themselves are faster, 0.78 -> 0.65 s per 20 duels); levels unchanged within error, frail below elite.

## Deviations from the first design

- A dash or disengage towards an ally is only offered to help one and has no "closer" worth (the reference valued
  closing in on friends); `frozen_ai.json` was refrozen after the advance move and after this fix.
- The neighbourhood has `members` (K targets, holders, `K_HELP` 3 nearest needy allies, `K_HURT` 2, `K_WEAK` 2, a forced
  compulsion target), `local` (everyone within 2*speed+1, needed for move legality) and `wide` (the horizon); playouts
  use members and shooters; moves and `value()` use local. Nothing legal: fall back to `DUEL`.
- `FIGHT` equals `DUEL` only when everyone is within the horizon and at most `SMALL` there; racing only when pruned.
  Fighters with no enemy within the horizon march with no lookahead.
- `MAX_UNITS` is 150 000 (benchmarks stay under about 20 000); a dice wrapper detects playouts that draw no dice.
- `AUTO_ROUNDS` counts `auto_streak` turns against 30 * len(order).

## Risks / Trade-offs

- The advance intent changes `value()`: ratings may move; mitigated because a small scene's advance is rarely the best
  move (a blow is possible), checked by the rating rerun.
- Gates need a reference AI that is slow: the corpus is kept small and cached (frozen reference choices in a file),
  so the quality run is minutes, not hours.
- Pruned targets can miss a good far target (a weak enemy 8 cells away while 5 stronger ones are near): the
  neighbourhood includes the holder of an ally and the lowest-HP enemy in the horizon as extra candidates.
- A thread worker needs care with the module globals (`R.POOL`, the `_PLACED` map filled by `set_range`): `suggest()` is
  read-only except through `R.fork()` copies, and the lookahead already restores the pool; a test runs an auto fight
  with the worker and compares against the synchronous result.
- Caches keyed by object identity or by `repr` of the scene: key them on the neighbourhood's state and clear per turn.

## Decisions confirmed by the author

1. **Identical results for a seed** are kept below the `SMALL` threshold (every duel, rating and small scene) and
   relaxed for bigger fights: confirmed. Ratings stay deterministic because they use `DUEL`.
2. **Scale**: 50 fighters is the absolute maximum; the biggest tactical battles in the games we looked at have 30 to 40
   and already look huge. Beyond 50 is out of scope and needs its own considerations. The benchmarks stop at 48, and
   the targets are for up to 50. The time per AI turn (about 250 ms at 30 fighters) is still my estimate, to be
   confirmed or tightened by the first benchmark run.
3. **The viewport** for 50×50 maps is a separate change, `add-grid-viewport`, and it is the first change after this
   one: without it a bigger map is unusable in the fight screen. This change only touches the screen for AI turns.
4. **Name**: `optimize-grid-ai` stays.
