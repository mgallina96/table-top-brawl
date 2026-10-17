## Context

- **`ai.suggest()`** ranks every legal move by `value()`. It then plays the top `SIM_TOP` (5) moves through
  `lookahead()`, up to `SIM_RUNS` (100) runs each, on `R.fork()` copies. Run i uses `Dice(SIM_SEED + i)`. After
  `stronger-ai`, every profile races (`RACE_RUNS` 20, then moves `apart()` from the best stop).
- **One playout** is `R.resolve()` of the actor's move, `R.cleanup()`, then `evaluate()`. `evaluate()` is the
  actor's side's trouble change against the enemies', plus `POSITION_WEIGHT` × (own `potential()` − enemies').
  `value()`'s `LATER` parts (escapes, drags to a wall, the exit, exposure) are added on top because "one playout
  can't see" later turns.
- **`rating.duel()`** has the turn step: initiative order, `upkeep()` + `cleanup()` for a fighter who can't act or
  is `compel_stuck`, else `moves()` → pick → `resolve()` → `cleanup()`, ending on down / dead / out cold / fled.
- **`stronger-ai` part 1, measured:**
  - `choose()` costs about 1.1 ms a turn and the full lookahead 43 ms.
  - Mirror duels: the full lookahead won 45.7% [41.3, 50.2] against `choose()`.
  - With the repeat penalty removed it won 52.8% [48.3, 57.3].
  - Duels last 23-35 turns.

## Goals / Non-Goals

**Goals:**
- An AI that sees the reply and the turn after, measurably stronger in mirror duels than `choose()` and than today's
  lookahead.
- The fight screen stays within its timing targets.
- Ratings use it only if it pays for itself.

**Non-Goals:**
- A tree search (expectimax, MCTS): rollouts with a fixed policy first. A tree is a later step if rollouts show depth
  matters.
- Tuning `value()`'s weights (`tune-ai-weights`).
- Changing `choose()` itself.

## Decisions

### 1. Rollouts with `choose()` as the policy

`lookahead(r, actor, scene, ..., depth=0)`:

1. Resolve `r` and run `cleanup()` (today's playout).
2. Play `depth` more turns with `play_turn()`, starting after the actor in the scene's turn order. The order is the
   one the caller passes: the fight screen's `order`, the duel's. Without one, initiative order.
3. Score the scene with `evaluate()`.

Run i uses one `Dice(SIM_SEED + i)` for the whole rollout, so moves are still compared on common dice for as long as
their rollouts draw the same number. `depth=0` is today's playout exactly.

- **The policy:** `choose()` over `moves()`. It is the cheapest decent player and, measured, as strong as the full
  lookahead in duels. Rollouts inside rollouts are never used.
- **A turn counts as one fighter's turn,** so depth 2 in a duel is "the reply, then my next move".
- **A rollout stops early** when the fight is decided: one side has nobody able to act, or the actor fled.

### 2. `ai.play_turn(actor, scene, rng, sides, lethal, env, grid)`

This is the turn step taken out of `rating.duel()`, which then calls it: `upkeep()` + `cleanup()` for a fighter
who can't act or is `compel_stuck`, else `choose()` over `moves()`, `resolve()`, `cleanup()`. It returns the event
(or None for a skipped turn).

`rating.duel()` keeps its own bookkeeping: dealt, taken, used, the end. Its results are identical, and a test
compares a fixed-seed duel before and after.

### 3. Crowds

In the `FIGHT` profile a rollout plays only the actor's neighbourhood `members` (what playouts already use); everyone
else's turns are skipped without `upkeep()`. Depth is in the neighbourhood's turns. The work budget (`MAX_UNITS`)
counts each rollout turn as a unit and cuts depth before runs when it is exceeded. The explanation says
`budget cut`.

### 4. Evaluation variants (switches, measured)

- **`LATER` parts:** added as today, or dropped when `depth >= 2`, since the rollout now sees those turns and would
  count them twice.
- **`POSITION_WEIGHT`:** 1 (today), 0.5 or 0. A deep rollout may make the potential term redundant.
- **Control:** HP share only (own side's HP share minus the enemies'), to see how much `trouble()`'s weights matter.

### 5. Measure, then choose (the checkpoint)

`tests/bench_search.py` (offline, process-parallel like `bench_rating.py`, reusing its mirror pairs and
`interval()`):

- **Candidates:** `D{depth}x{runs}x{top}` for depth ∈ {0, 1, 2, 4, 8}, runs ∈ {10, 20, 50}, top ∈ {3, 5}, racing on.
  The evaluation variants are tried on the two best depths.
- **Strength:** mirror duels against `choose()` and against `D0x100x5` (today), at least 400 each. Also mirror fights
  of 3 a side on 20×20 for the crowd path.
- **Speed:** mean and p95 ms per suggestion on the arena with 2 and 4 fighters, `bench_grid.py --check` at the
  chosen settings, and the roster rating time at `-j 8` if used for ratings.
- **The proposal:** the strongest candidate whose fight-screen speed is within the targets (≤ 250 ms p95 on the arena
  with 4 fighters; `bench_grid.py` `TARGETS` for crowds), and, separately, whether any candidate meets the rating
  targets while beating `choose()` measurably.

The implementer commits the bench and its Results, opens the PR as a draft and stops. The author chooses.

### 6. After the checkpoint

- The chosen depth, runs, top and evaluation switches become the `DUEL` / `FIGHT` defaults.
- If ratings switch, `rating.duel()`'s picker becomes `suggest()` at the rating settings (no repeat penalty, as
  decided in `stronger-ai`).
- `frozen_ai.json` is refrozen, the roster is rerated, and the old and new levels go in the Results.

## Risks / Trade-offs

- **Cost grows with depth × fighters.** Mitigated by racing, by the neighbourhood in crowds, and by cutting depth
  first under the work budget. The bench measures it before anything ships.
- **A greedy policy in rollouts misjudges lines that need a plan,** such as a grapple setup a greedy player wouldn't
  follow up. A deeper rollout then makes them look worse than they are. If the bench shows depth plateauing early,
  the next step is a tree, not deeper rollouts.
- **Common dice across longer rollouts diverge sooner** (different moves draw different numbers of dice), so the
  noise between moves rises with depth. More runs or fewer moves may be the better trade, which the grid covers.
- **Determinism:** rollouts use only `Dice(seed + i)` and deterministic `choose()`, so a seed still gives one result.

## Open Questions

- Depth, runs, top, the evaluation switches and whether ratings switch: decided at the checkpoint.

## Results (part 1, the measurement)

Measured with `tests/bench_search.py` on the author's machine (Apple M1, 4P + 4E cores, `-j 8` ≈ 3.2x). Part 1
changes no behaviour: at the defaults (`depth` 0, `later` on, `weight` None, `score` "trouble") `tests/frozen_ai.json`
passes unchanged, and `rating.duel()` through `ai.play_turn()` reproduces the old loop move for move
(`tests/test_search.py::TestPlayTurn`).

How it was measured, and where it departs from the plan:
- **Duels:** mirror duels, `bench_rating.py`'s mirror pairs (13 sheets, the wolf, the cyclops, baselines 3-7) with 10
  seeds each, both ways round: 400 duels per comparison, draws half, 95% interval (`interval()`). Every `D`
  candidate, the reference `D0x100x5` included, picks `suggest()`'s first move with **no repeat penalty** (as rating
  duels do since stronger-ai). In a duel the turn order after the actor is always "the opponent, then me", so no
  order is passed.
- **The grid was pruned in stages** (all 30 at 400 duels against both references would have been about 5 hours on a
  shared machine):
  1. depth sweep at `x20x3` against `Q1`: 0, 1, 2, 4, 8;
  2. runs × top around depths 1 and 2 (`D1x{10,20,50}x3`, `D1x{10,20}x5`, `D2x10x{3,5}`, `D2x20x3`, `D4x10x3`), and
     against today's lookahead for `D1x10x3`, `D1x20x3`, `D2x10x3`, `D2x20x3`, `D4x20x3`;
  3. the evaluation variants on the two best depths, 1 and 2, at `x10x3`.
  Not measured, and why: **depth 8** beyond `D8x20x3` (slower than depth 4 and not stronger: dominated); **depth 4**
  beyond `x10x3`/`x20x3` (no stronger than depth 2 at twice the cost); **`x50` at depth ≥ 2** (over 1.7 s p95 on the
  arena with 4 fighters, and runs bought nothing at depth 1); **depth 0** beyond `x20x3` and `x100x5` (stronger-ai
  measured those level with each other).
- **Speed** was measured serially in one process (20 arena scenes per fighter count, roster sheets placed at random
  and played 0-8 turns by `choose()`). The machine was shared with another implementer's test runs: the stage that
  ran at load 3-18 is reported (an earlier run at load 15-60 was thrown away). Besides wall ms the bench records the
  work per suggestion (`resolve()` and `value()` calls), which doesn't depend on load; CPU ms matched wall ms within
  2%.
- **Mirror fights:** 3 a side on 20×20 (`bench_quality.camps()`), 100 fights per candidate (50 scenes, both ways
  round), the candidate's settings on the `FIGHT` profile against `FIGHT` as it is; rounds after 60 go to the side
  with more HP. The fights pass the rolled initiative order to `suggest(order=)`.
- **Rating time** was measured for `D1x10x3` only (the cheapest strong candidate); every other candidate is slower
  per pick, so it is further from the targets.

### Strength and speed

| Candidate | ms, arena 2 fighters (mean / p95) | ms, arena 4 fighters (mean / p95) | vs Q1 (choose) | won-lost both ways | vs D0x100x5 (today) | won-lost | mirror fights vs FIGHT |
|---|---|---|---|---|---|---|---|
| Q1 | 2 / 2 | 5 / 7 | (reference) | | | | |
| D0x20x3 | 20 / 27 | 39 / 79 | 51.0% [46.1, 55.9] | 29-24 | | | |
| D0x100x5 (today) | 48 / 67 | 78 / 165 | 52.8% [47.9, 57.6] | 38-27 | (reference) | | |
| **D1x10x3** | 64 / 96 | 203 / 270 | **57.5% [52.7, 62.3]** | 50-20 | **55.5% [50.6, 60.4]** | 44-21 | 53.5% [43.7, 63.3] |
| D1x10x5 | 109 / 156 | 345 / 447 | 56.8% [51.9, 61.6] | 49-21 | | | |
| D1x20x3 | 173 / 300 | 480 / 626 | 56.6% [51.8, 61.5] | 44-17 | 57.0% [52.1, 61.9] | 41-15 | |
| D1x20x5 | 210 / 298 | 622 / 922 | 56.4% [51.5, 61.2] | 42-16 | | | |
| D1x50x3 | 239 / 459 | 718 / 1016 | 56.5% [51.6, 61.4] | 49-23 | | | |
| D2x10x3 | 109 / 144 | 372 / 572 | 55.4% [50.5, 60.2] | 37-15 | 54.4% [49.5, 59.3] | 44-27 | 56.0% [46.3, 65.7] |
| D2x10x5 | 174 / 223 | 608 / 934 | 55.2% [50.4, 60.1] | 42-21 | | | |
| D2x20x3 | 205 / 284 | 734 / 1193 | 57.6% [52.8, 62.5] | 52-21 | 56.6% [51.8, 61.5] | 50-23 | |
| D4x10x3 | 183 / 247 | 664 / 1170 | 55.2% [50.4, 60.1] | 33-12 | | | |
| D4x20x3 | 377 / 545 | 1315 / 2334 | 58.2% [53.4, 63.1] | 48-15 | 54.1% [49.2, 59.0] | 34-19 | |
| D8x20x3 | 654 / 912 | 2330 / 3825 | 54.6% [49.7, 59.5] | 35-16 | | | |

### Evaluation variants (against Q1, 400 mirror duels each)

| Variant | depth 1 (`D1x10x3`) | depth 2 (`D2x10x3`) | ms, 4 fighters (mean / p95), depth 1 / depth 2 |
|---|---|---|---|
| as today (trouble, LATER kept, weight 1) | 57.5% [52.7, 62.3] | 55.4% [50.5, 60.2] | 203 / 270, 372 / 572 |
| `-L` LATER dropped (depth ≥ 2 only) | (no-op) | 55.4% [50.5, 60.2] | -, 375 / 591 |
| `-W0.5` position weight 0.5 | 56.8% [51.9, 61.6] | 56.8% [51.9, 61.6] | 206 / 277, 376 / 580 |
| `-W0` no position term | 52.5% [47.6, 57.4] | 58.0% [53.2, 62.8] | 158 / 250, 317 / 555 |
| `-H` HP shares only (control) | 57.8% [52.9, 62.6] | 57.8% [52.9, 62.6] | 158 / 250, 311 / 514 |

### Crowds (`bench_grid.py --check` timings with `FIGHT` set to the candidate; 50×50, deep picks)

| FIGHT = | camps10 12 / 24 / 48 | melee 12 / 24 / 48 | targets |
|---|---|---|---|
| today (D0x100x5) | 110 / 220 / 438 ms | 400 / 437 / 326 ms | misses camps10 48 (250 ms) |
| D1x10x3 | 449 / 791 / 1241 ms | 733 / 1086 / 1253 ms | misses camps10 48 |
| D1x10x3-H | 394 / 676 / 1080 ms | 569 / 829 / 1077 ms | misses camps10 48 |
| D2x10x3 | 1203 / 1407 / 2207 ms | 1217 / 1732 / 2126 ms | misses camps10 48 and melee 12 (1 s) |

`camps10` 48 already misses its 250 ms target on main today (391-438 ms measured, `bench_grid.py --check` on the main
checkout too): not caused by this change, but no rollout candidate brings it back. The melee targets (1 / 2 / 2.5 s)
hold for depth 1.

### Ratings

| AI in the duels | roster rating, `-j 8` | slowest sheet | targets (≤ 180 s, ≤ 30 s a sheet) |
|---|---|---|---|
| Q1 (today) | 18 s | 2.3 s | met |
| D1x10x3 | 508 s (load 3-22 during the run) | 64.6 s (zoie_ross) | both missed, about 28x Q1 |

Levels with D1x10x3 against Q1 (information; ratings don't switch): within ±0.7 for every sheet; the biggest movers
are the cyclops 11.6 → 10.9, britney_rogers 4.8 → 5.4, lola_corredor 4.8 → 5.2 and wolf 6.2 → 5.8. The frail sheets
stay lowest (3.8, 3.9).

### What it says

- **Seeing the reply is what pays.** Depth 1 (one more turn: the opponent's reply) is measurably stronger than
  `choose()` in every runs × top tried (56.4-57.5%), and measurably stronger than today's lookahead (D1x10x3 55.5%
  [50.6, 60.4], D1x20x3 57.0% [52.1, 61.9]). Depth 0 is level with `choose()`, as stronger-ai found.
- **Depth plateaus at 1.** Depths 1, 2 and 4 are within noise of each other (55-58%); depth 8 trends lower (54.6%),
  as the design's risk said (a greedy policy over many turns, noisier common dice). Deeper rollouts are not the next
  step: if more strength is wanted, it is a search over the reply (a tree, e.g. expectimax over the opponent's best
  few replies), or a better rollout policy, not longer rollouts.
- **More runs or moves buy nothing at depth 1:** `x10x3` is as strong as `x20x3`, `x20x5` and `x50x3`, at a third
  to a quarter of the cost.
- **The evaluation hardly matters once the reply is seen.** The HP-share control is as strong as `trouble()` at both
  depths, the position weight at 0.5 changes nothing, and dropping LATER at depth 2 changes nothing. The one outlier
  is depth 1 without the position term (52.5%), which suggests that at depth 1 the position term stands in for the
  actor's own next turn; at depth 2 (where that turn is played) it can go (58.0%). All intervals overlap.
- **Crowds:** mirror fights 3 a side lean the same way but are **inconclusive**: 100 fights can't tell (53.5%
  and 56.0%, intervals ±10%).

### The proposal

- **Fight screen (`DUEL` and `FIGHT`): `D1x10x3-H`**, i.e. `depth=1, runs=10, top=3, score="hp"`: 57.8%
  [52.9, 62.6] against `choose()`, the cheapest strong candidate, and the only one within the arena target (p95
  250 ms with 4 fighters, at the limit). Crowds stay within the melee targets; camps10 48 stays missed as today.
  - Alternative, if the author prefers to keep `trouble()` (it values pins and submission progress, which the HP
    control can't see outside the rollout): **`D1x10x3`**, as strong (57.5%; 55.5% against today), 270 ms p95 with 4
    fighters, 8% over the arena target.
  - Both are slower than today everywhere: depth 1 costs about 2.5x today's lookahead with 4 fighters on the arena
    (203 vs 78 ms mean) and 2.5-3x in crowds.
- **Ratings stay on `choose()`.** The cheapest candidate that beats `choose()` measurably (D1x10x3) rates the roster
  in 508 s at `-j 8` and the slowest sheet in 65 s, against targets of 180 s and 30 s. No candidate meets the rating
  targets.
- **Next step for strength:** a tree over the reply, not deeper rollouts (the plateau above).

## Decided at the checkpoint (the author, 2026-10-17)

1. **The fight screen (`DUEL` and `FIGHT`) plays depth 1, 10 runs, top 3, with today's evaluation** (`trouble()`,
   LATER kept, position weight 1: the switches stay available, off by default). `ai.SEARCH_DEPTH`, `SEARCH_RUNS`,
   `SEARCH_TOP` hold the values; `SIM_TOP` / `SIM_RUNS` stay `lookahead()`'s and `Budget(top=None, runs=None)`'s
   defaults. The fight screen passes its turn order (`suggest(..., order=)`). `frozen_ai.json` is refrozen: the deep
   suggestions change (12 of 24 cases), the shallow ones and the duels don't.
2. **Ratings stay on `choose()`.** A depth-1 pick costs about 40-130x a `choose()` pick (64 vs 1.5 ms on the arena
   with 2 fighters, 136-165 ms a pick in the duels), and the roster rating took 508 s at `-j 8` (target 180 s), the
   slowest sheet 65 s (target 30 s). No rating change, no `strength-rating` delta, and the roster is not rerun
   (task 2.3): the duels' AI is unchanged, so every level is the same.
3. **The mirror fights are inconclusive** and no more were played: 100 fights can't separate candidates. (The
   D2x10x3 fights had already finished when the stop came: 56.0% [46.3, 65.7], as inconclusive as D1x10x3's 53.5%
   [43.7, 63.3].)
4. **Deeper rollouts plateau** (depths 1-4 level, 8 lower). Likely causes: few effects that last many turns (a lock,
   a pin, a compulsion are the exceptions) plus the rollout noise that grows with depth (common dice diverge, a
   greedy policy plays the later turns). A tree search is the follow-up if multi-turn setups matter.

### After the checkpoint: timings at the chosen settings

`tests/bench_grid.py --check` (50x50, deep picks), against main (same machine, minutes apart):

| Scene | main (D0x100x5) | this change (D1x10x3) | target |
|---|---|---|---|
| camps10 12 | 108 ms | 447 ms | - |
| camps10 24 | 219 ms | 798 ms | - |
| camps10 48 | 418 ms | 1221 ms | 250 ms (missed on main too) |
| melee 12 | 403 ms | 743 ms | 1.0 s |
| melee 24 | 406 ms | 1096 ms | 2.0 s |
| melee 48 | 328 ms | 1253 ms | 2.5 s |
| camps35 12-48 | 0-1 ms | 0-1 ms | 0.25 s |

The melee targets hold; camps10 48, already over its target on main, is about 3x further over. Not tuned here:
the cost is the rollout's `choose()` (most of a depth-1 pick's `value()` calls: 1237 a pick against 354 for
D0x20x3 on the arena with 2 fighters), so a cheaper
rollout policy or a tighter `MAX_UNITS` for rollouts would be the lever, measured by the strength gate.
