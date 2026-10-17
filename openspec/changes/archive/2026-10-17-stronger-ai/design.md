## Context

- **`rating.duel(a, b, seed, pool)`** plays two fighters on the arena, `DUEL_GAP` (4) cells apart. Each turn is
  `AI.moves()` then `AI.choose()`: `value()` over every move, the best 85% of the time, else a random one of the next
  three, with the duel's seeded rng.
- **`rung()`** plays `DUELS` (60, `-n`) duels against `balance.baseline(level)`. **`rate()`** walks `LEVELS` from 5,
  jumping `BIG_STEP` while a rung is one-sided.
- **`suggest(actor, scene, env, ..., deep=True, budget=)`** ranks every move by `value()`, then `lookahead()` plays
  the top `SIM_TOP` (5) moves `SIM_RUNS` (100) times each on `R.fork()` copies. Run i uses seed `SIM_SEED + i` for
  every move. Moves are scored by `evaluate()` (trouble + `POSITION_WEIGHT` × potential). Moves not `apart()` from
  the best by `NOISE` (2) standard errors are `tied` and broken by the heuristic.
- **Racing** (`RACE_RUNS` = 20 runs, then stop the clearly-behind moves) only runs when the `FIGHT` profile pruned
  the scene.
- **Speed today:**
  - about 60-150 ms per suggestion on the arena with 2-4 fighters;
  - `choose()` is a few ms;
  - the roster rating (`rating.py fighters/*.json --creature wolf --creature cyclops -n 30`) is about 66 s wall.
- **Repeat avoidance lives in `fight.py`:**
  - `FightApp.history` counts (fighter, action id, `fingerprint()`);
  - `rank_with_repeats()` subtracts `REPEAT_STEP * n(n+1)/2` (0.5) from played-out moves and re-ranks;
  - `fingerprint()` covers the actor's neighbourhood.
- **`tests/bench_quality.py`** has process-parallel self-play (`selfplay()`, `interval()`) and decision agreement for
  `FIGHT` vs `DUEL`.
- The machine has 8 cores.

## Goals / Non-Goals

**Goals:**
- Ratings measure what a sheet can do when played well: the lookahead AI, the best move, repeat avoidance.
- The AI is judged by strength and speed only.
- A roster rating stays usable (target below), and so does the editor's rating panel.
- Results stay deterministic for a seed, whatever the number of parallel jobs.

**Non-Goals:**
- Tuning `value()`'s weights by self-play (`DONE_PENALTY`, `HARM`, `FLANK_WORTH`, ...). A possible follow-up,
  `tune-ai-weights`, uses the strength gate this change sets up.
- A deeper search (two-ply, MCTS). Also a follow-up, judged by the same gate.
- Changing the fight screen's behaviour. Its suggestions only change through racing in small scenes, if that is kept.

## Decisions

### 1. Measure first, then choose (the checkpoint)

`tests/bench_rating.py` (offline, not collected, like `bench_grid.py`) defines rating candidates as small configs:

| Id | Pick | Lookahead |
|---|---|---|
| `Q0` | `choose()` as today (85% best) | none |
| `Q1` | `choose()`, always the best | none |
| `L{runs}x{top}[r]` | best of `suggest()` after the repeat penalty | `runs` × `top`, `r` = racing on |

The lookahead candidates measured are: `L10x3r`, `L20x3r`, `L20x5r`, `L50x5r`, `L100x5r` and `L100x5`. The last one
is the **ceiling**, today's full fight-screen lookahead without racing.

For each candidate it reports:

- **Speed:**
  - mean and p95 ms per AI turn in arena duels;
  - s per rung of 30 duels;
  - the house-rule roster rating's wall time with `-j 1` and `-j 8` (measured, not projected).
- **Strength:** head-to-head duels against `Q0` and against the ceiling.
  - Pairs: every roster sheet against every other and against baselines 4, 5 and 6, both colours. Sheet S is played
    by the candidate and T by the reference, then swapped, with the same seed.
  - Draws count half.
  - At least 400 duels per comparison, and the win share with its 95% interval (`interval()` from `bench_quality.py`).
- **Levels:** each roster sheet's and creature's level, with `low`/`high`, and the shift from `Q0`.
- **Duel length:** mean turns and the share of draws (a stronger AI may stall less or more).

**Selection rule**, printed as the proposal. Among the candidates whose strength against the ceiling isn't measurably
lower (the interval's upper bound ≥ 50%) and that meet the time targets, take the cheapest by roster time. If none
meets the targets, list the trade-off and leave the choice open.

**Time targets** (the author confirms them at the checkpoint):

| What | Target |
|---|---|
| Roster rating (house-rule command), `-j 8` | ≤ 180 s wall |
| One sheet, `-n 30`, `-j 8` | ≤ 30 s |
| A fight-screen suggestion (`bench_grid.py` `TARGETS`) | unchanged |

**Racing in small scenes:** the bench also compares `L100x5r` with `L100x5` head to head. If the interval includes
50%, racing goes into every profile (Decision 4). Otherwise `DUEL` and `FIGHT` keep all their runs for small scenes,
and only `RATE` uses whatever the selection picked.

**The checkpoint:** the implementer commits the bench and its results (a "Results" section in this design: the
tables above, the proposal), opens the PR as a **draft** and stops. The author picks the candidate and the targets.
Then the rest is implemented on the same branch.

### 2. `ai.RATE` and the duel pick

- **The profile:** `RATE = Budget(...)` is a profile like `DUEL`: no pruning (duels have two fighters), with
  `top`/`runs`/racing from the chosen candidate. `Budget` gains `top`, `runs` and `race` fields where it doesn't
  have them yet. `DUEL` and `FIGHT` keep `SIM_TOP`/`SIM_RUNS`.
- **The duel's pick:** `rating.duel()` calls `AI.suggest(actor, scene, set(), DUEL_SIDES, budget=AI.RATE,
  grid=grid)`, re-ranks the result through the duel's `Repeats`, and plays the first entry's move. No random pick: the
  duel's rng only rolls the dice and the initiative.
- **Seeds:** lookahead seeds are `SIM_SEED + i` as today, independent of the duel. The duel stays repeatable.
- **`choose()`** keeps the heuristic pick without the 15%: always the best, ties by index as today. It is used by
  `quick` ratings only.
- **Quick mode:** `rate(..., quick=True)`, `rating.py --quick`. It exists so that mechanics tests (every sheet rates,
  stop, progress) stay fast, and so the editor can show a first estimate.

*Alternative:* keep a little randomness to model a human player. Rejected: the author wants the best move. Variety
belongs to `add-ai-personalities`.

### 3. `ai.Repeats`

`fight.py`'s `history`, `fingerprint()` and `rank_with_repeats()` move to `ai.py` as a small class:

- `Repeats()`;
- `.fingerprint(actor, scene, sides, grid)`;
- `.record(actor, action_id, fp)`;
- `.rank(ranked, actor, fp)`, returning the re-ranked list and the penalty applied, for `explain_pick()`.

`REPEAT_STEP` moves with it. `FightApp` holds one per fight, with the same behaviour and the same tests. Each duel
creates its own and records every turn.

### 4. Racing everywhere (if the measurement allows)

`lookahead()` races whenever the profile says `race=True`: `RATE` per the selection, and `DUEL`/`FIGHT` if the
racing comparison passed. The racing rule itself is unchanged: `RACE_RUNS` first, then stop moves `apart()` from the
best by more than `NOISE`.

### 5. Parallel duels

`rung(..., jobs=)` sends its duels to a `concurrent.futures.ProcessPoolExecutor`.

- Each task is `(char, opponent, seed, pool)`, all plain dicts, so they pickle.
- Results are collected into a list indexed by duel number, so the rung's score and the breakdown don't depend on
  completion order.
- `jobs=1` runs in-process with no pool (tests, and the reference for the identity test).
- `rate(..., jobs=)` reuses one executor for the whole ladder.
- `stop` is polled as results arrive. On stop, pending futures are cancelled and the executor is shut down with
  `cancel_futures=True`.
- Default `jobs`: `os.cpu_count()` for the CLI. The editor uses `max(1, os.cpu_count() - 1)`, to keep the screen
  responsive.
- **Module state:** workers import `resolve`, `ai` and `rating` fresh. The common pool comes in the task (`pool` is
  already passed), and `R.POOL` is saved and restored inside `duel()` as today. A worker never opens a fight
  (`split-sheet-and-fight-state`): duels don't save.

**The editor** keeps its thread worker, `gen` and `progress`. The thread drives the executor. It shows the quick
estimate first (`quick=True`, `jobs=1`, labelled "quick") and then the full rating.

### 6. The strength gate

The `fight-ai` requirement "Speed does not cost strength" becomes: a change that alters decisions is measured by
self-play against the behaviour before it.

- **How:** the old behaviour stays reachable through a parameter or profile during the measurement, as `FIGHT` vs
  `DUEL` did. `bench_quality.py --what versus --param NAME=OLD,NEW` plays mirror fights and duels.
- **Duels:** at least 400, with the new side's win share interval's upper bound ≥ 50%. In words: not measurably
  weaker; better is welcome.
- **Speed:** the `bench_grid.py` targets, and the rating targets above.

Agreement and regret stay in `bench_quality.py --what decisions` as information.

`frozen_ai.json` stays as a refactor guard: a refactor must not change it. A change that alters behaviour on purpose
refreezes it in the same commit and says so. The tier assertion in `test_rating.py` is replaced by
`rating.py --report`, which prints the roster with each level, tier and stat sum. The `config.yaml` house rule
becomes: "If the AI's decisions change, run the strength gate and the timing benchmarks; ratings may move: rerun the
roster and record the new levels in the change."

### 7. Optional speed-ups (only if the targets are missed)

- **HP bands in the situation cache key** (`situation_key`): more potential cache hits.
- **Calm turns get `RACE_RUNS` only:** when no move can reach an enemy this turn and none is in reach of the actor.

Each is behind a parameter and passes the strength gate, or it isn't shipped.

## Risks / Trade-offs

- **Ratings move a lot.** That's the point. The design's Results keep the old and new levels side by side, so a
  surprise can be checked by reading duels (`breakdown()` shows the actions used).
- **The lookahead AI could find an engine bug rather than a loophole.** That is still worth finding. The breakdown's
  most-used actions make it visible, and the fix goes in the engine.
- **CI time:** rating tests use `quick` except one `RATE` determinism test (one rung, few duels). The suite must not
  grow by more than about 15 s on `-n auto`.
- **Process pools in tests and in the editor:** pickling and startup cost about 0.2 s per pool. The identity test
  runs `jobs=2` once. On macOS the `spawn` start method re-imports modules, so nothing at import time may depend on
  a test's monkeypatches. Workers get everything through arguments.
- **Repeat avoidance in duels changes ratings too.** It belongs with "the best move with loop avoidance".

## Decided at the checkpoint (the author, 2026-10-17)

The measurement (Results, below) changes Decisions 2-7. What part 2 implements:

1. **Ratings use Q1.** Rating duels pick with `choose()`, always the best-valued move (ties by option order), no
   random pick, no lookahead. There is no `RATE` profile and no `quick` mode: every rating is already quick (16 s
   for the roster at `-j 8`). The lookahead bought no strength in duels at 8x the cost.
2. **No repeat penalty in rating duels.** It measurably cost strength there (L100x5n vs L100x5: 54.9% [50.4, 59.3]):
   in a duel a repeated situation mostly means a missed blow, and the same blow is still best. `ai.Repeats` stays
   (part 1) for the fight screen, where it breaks auto-play loops; duels don't create one.
3. **Racing in every profile.** `DUEL` and `FIGHT` get `race_small=True`: every played-out move stops after
   `RACE_RUNS` once it is `apart()` from the best (L100x5r vs L100x5: 49.8% [45.8, 53.8], about a third faster). The
   fight screen's and the CLI's suggestions change; `frozen_ai.json` is refrozen.
4. **Mirror duels are the strength gate** (Decision 6): the same sheet on both sides, sides swapped, at least 400
   duels, the new behaviour's 95% interval reaching 50% or above. Duels between different sheets barely separate AIs
   (the stronger sheet wins both ways round in about 82% of pairs), so they are reported, not used as the gate.
   `tests/bench_quality.py --what versus --param NAME=OLD,NEW` plays mirror duels (and mirror fights for profiles
   that only matter in crowds), reusing `bench_rating.py`'s mirror pairs.

Unchanged from the design: parallel duels (Decision 5; the editor without the quick estimate), `rating.py
--report` instead of the tier test, the house rule. Decision 7's speed-ups are dropped: the targets are met.

Where strength has to come from instead (a separate change, `deeper-ai-search`): a search that looks more than one
turn ahead, and an evaluation that judges positions better than the heuristic does (the lookahead leaned weaker in
mirror duels, 45.7% [41.3, 50.2] against Q0).

## Results (part 1, the measurement)

Measured with `tests/bench_rating.py --what all` (plus `--what mirror`) on the author's machine: Apple M1, 8 cores
(4 performance + 4 efficiency), so `-j 8` gives about 3.2x, not 8x. Every number below is measured unless marked
"est.". Part 1 changed no behaviour: `tests/frozen_ai.json` passes unchanged, the default duel picker is today's
`choose()`, and the roster levels at `-j 1` and `-j 8` are identical for every candidate measured both ways.

Notes on the candidates:
- `r` (racing) changes nothing for `L10x3r`, `L20x3r` and `L20x5r`: racing plays `RACE_RUNS` (20) runs first, so
  with 20 runs or fewer no move is ever stopped early. Those three are really "no racing".
- Every `L` candidate plays with the duel's repeat penalty (`ai.Repeats`, as the design says). `L100x5n` (an extra
  diagnostic, not in the design) is the ceiling without it.
- `Budget` got `top`, `runs` (None = `SIM_TOP`/`SIM_RUNS` read when it plays, so `bench_quality.py`'s patching of
  the module constants keeps working) and `race_small` (race in scenes the profile doesn't prune: two duellists).
  The existing `race` field keeps its meaning (FIGHT, beyond `small`).

### Speed

ms per AI turn: the roster against baseline 5, one duel each, the candidate on both sides, alone on the machine.
A rung is 30 duels of baseline 5 against level 5. The roster is the house-rule rating (`rating.py fighters/*.json
--creature wolf --creature cyclops -n 30`, 13 sheets and 2 creatures). The `-j 1` roster time is measured for Q0,
Q1, L10x3r and L20x3r; for the others it is **estimated** as the `-j 8` time times L20x3r's measured serial/parallel
ratio (3.2).

| Candidate | ms per AI turn (mean) | p95 | s per 30-duel rung, -j 1 | -j 8 | roster -j 1 | roster -j 8 | slowest sheet -j 8 |
|---|---|---|---|---|---|---|---|
| Q0 | 1.1 | 2.1 | 1.0 s | 0.5 s | 34 s | 14 s | 1.4 s |
| Q1 | 1.1 | 1.8 | 0.8 s | 0.5 s | 37 s | 16 s | 2.1 s |
| L10x3r | 11.8 | 19.5 | 10.5 s | 2.6 s | 363 s | 112 s | 13.8 s |
| L20x3r | 15.7 | 25.8 | 13.0 s | 3.0 s | 402 s | 125 s | 10.4 s |
| L20x5r | 21.5 | 35.9 | 19.8 s | 4.5 s | 606 s (est.) | 189 s | 14.9 s |
| L50x5r | 27.7 | 45.7 | 23.7 s | 5.4 s | 803 s (est.) | 250 s | 32.3 s |
| L100x5r | 31.8 | 59.7 | 30.9 s | 7.2 s | 994 s (est.) | 310 s | 34.0 s |
| L100x5 | 43.5 | 71.4 | 39.6 s | 10.6 s | 1491 s (est.) | 464 s | 55.3 s |

The ceiling is faster than the design assumed (43 ms a turn, not 60-150): playouts in which nothing is rolled stop
after one run. Time targets (≤ 180 s roster, ≤ 30 s a sheet, both `-j 8`): met by Q0, Q1, L10x3r and L20x3r;
L20x5r misses the roster target by 9 s; L50x5r and above miss both.

### Strength: head to head (as designed)

Every roster entry against every other and against baselines 4, 5 and 6 (150 pairs), two seeds each, both ways
round on the same seed: 600 duels per comparison. The candidate's win share, draws half, with the 95% interval
(`interval()`). The paired interval (by seed, both ways round) is narrower and agrees in every row.

| Candidate | vs Q0 | vs ceiling (L100x5) | draws vs ceiling | mean turns vs ceiling |
|---|---|---|---|---|
| Q0 | (reference) | 49.8% [45.8%, 53.8%] | 0.0% | 21.1 |
| Q1 | 49.5% [45.5%, 53.5%] | 51.8% [47.8%, 55.8%] | 0.0% | 22.7 |
| L10x3r | 50.2% [46.2%, 54.2%] | 49.9% [45.9%, 53.9%] | 0.5% | 23.9 |
| L20x3r | 50.5% [46.5%, 54.5%] | 50.3% [46.3%, 54.3%] | 0.0% | 23.2 |
| L20x5r | 49.2% [45.2%, 53.2%] | 50.3% [46.3%, 54.3%] | 0.0% | 24.0 |
| L50x5r | 51.0% [47.0%, 55.0%] | 48.6% [44.6%, 52.6%] | 0.2% | 23.5 |
| L100x5r | 50.7% [46.7%, 54.7%] | 49.8% [45.8%, 53.8%] | 0.0% | 23.2 |
| L100x5 | 50.2% [46.2%, 54.2%] | (reference) | - | - |

These pairs are weak at telling AIs apart: in about 82% of them the stronger sheet wins both ways round whoever
plays it, so only the remaining ~18% carry information about the AI. Nothing is measurably stronger or weaker than
anything else.

### Strength: mirror duels (extra, not in the design)

To get a sharper test, the same sheet on both sides: the 15 roster entries and baselines 3-7, 12 seeds each, both
ways round: 480 duels per comparison. "AI-decided" counts the seeds where the candidate won both ways round against
those where it lost both.

| Candidate | Reference | share | AI-decided seeds (won-lost) |
|---|---|---|---|
| Q1 | Q0 | 50.8% [46.4%, 55.3%] | 62-58 |
| L20x3r | Q0 | 48.5% [44.1%, 53.0%] | 58-66 |
| L100x5r | Q0 | 47.5% [43.0%, 52.0%] | 59-71 |
| L100x5 | Q0 | 45.7% [41.3%, 50.2%] | 50-71 |
| L100x5r | L100x5 | 49.4% [44.9%, 53.8%] | 9-13 |
| L20x3r | L100x5 | 53.8% [49.3%, 58.2%] | 44-26 |
| L100x5n | Q0 | 52.8% [48.3%, 57.3%] | 68-54 |
| L100x5n | L100x5 | 54.9% [50.4%, 59.3%] | 39-18 |

What this says:
- **The lookahead does not make duels stronger.** Against today's heuristic AI, the full lookahead with the repeat
  penalty trends weaker (45.7% [41.3, 50.2], just short of measurably weaker), and more runs trend weaker, not
  stronger (L20x3r 48.5%, L100x5r 47.5%, L100x5 45.7%).
- **The repeat penalty costs strength in duels.** The ceiling without it beats the ceiling with it, measurably
  (54.9% [50.4, 59.3]). In a duel the "same situation" mostly means "my blow missed and nothing changed", and then
  the same blow is usually still the best move; the penalty pushes the duellist off it. The design's Decision 3
  ("each duel creates its own Repeats") should be reconsidered: duels without it, or a much smaller step.
- Without the penalty the ceiling is level with Q0 or slightly ahead (52.8% [48.3, 57.3]): not measurably stronger.
- Q1 (always the best heuristic move) is level with Q0.

### Levels

The house-rule roster rating per candidate (`-n 30`, `-j 8`). Level [low-high], then the shift from Q0. Both sides
of every duel are played by the candidate (the ladder's baselines too), so a shift is relative to how the baselines
play.

| Sheet | Q0 | Q1 | L10x3r | L20x3r | L20x5r | L50x5r | L100x5r | L100x5 |
|---|---|---|---|---|---|---|---|---|
| aida_grassi (average) | 5.1 [4.5-5.3] | 5.5 [5.3-5.6] +0.4 | 5.2 [5.0-5.4] +0.1 | 4.9 [4.7-5.5] -0.2 | 5.0 [4.5-5.3] -0.1 | 5.1 [4.5-5.3] +0.0 | 5.0 [4.5-5.3] -0.1 | 5.0 [4.5-5.2] -0.1 |
| aria_calder (average) | 4.6 [4.4-4.8] | 5.1 [4.5-5.3] +0.5 | 4.8 [4.6-5.5] +0.2 | 4.8 [4.6-5.0] +0.2 | 5.2 [4.5-5.4] +0.6 | 4.9 [4.7-5.5] +0.3 | 4.8 [4.6-4.9] +0.2 | 4.7 [4.5-4.8] +0.1 |
| britney_rogers (fit) | 5.1 [4.5-5.2] | 4.8 [4.6-5.0] -0.3 | 5.3 [5.2-5.5] +0.2 | 5.0 [4.5-5.2] -0.1 | 5.1 [4.5-5.3] +0.0 | 5.1 [4.5-5.2] +0.0 | 5.1 [4.5-5.2] +0.0 | 5.1 [4.5-5.3] +0.0 |
| daisy_murray (average) | 5.2 [4.5-5.4] | 5.5 [5.3-5.7] +0.3 | 5.4 [5.3-5.6] +0.2 | 5.4 [5.2-5.5] +0.2 | 5.3 [5.2-5.5] +0.1 | 5.0 [4.5-5.3] -0.2 | 4.9 [4.7-5.5] -0.3 | 5.1 [4.5-5.3] -0.1 |
| hatsumi_masane (fit) | 5.2 [5.1-5.4] | 5.5 [5.4-5.6] +0.3 | 5.6 [5.5-5.7] +0.4 | 5.5 [5.4-5.6] +0.3 | 5.3 [5.1-5.5] +0.1 | 5.5 [5.4-5.7] +0.3 | 5.4 [5.3-5.5] +0.2 | 5.5 [5.3-5.6] +0.3 |
| irina_prikhodko (frail) | 3.3 [3.2-3.5] | 3.6 [3.5-3.8] +0.3 | 3.3 [3.1-3.4] +0.0 | 3.4 [3.2-3.5] +0.1 | 3.4 [3.3-3.5] +0.1 | 3.7 [3.6-3.8] +0.4 | 3.6 [3.5-3.7] +0.3 | 3.5 [3.3-3.6] +0.2 |
| julia_hartman (average) | 5.1 [4.5-5.3] | 5.4 [5.3-5.5] +0.3 | 5.4 [5.3-5.5] +0.3 | 5.2 [5.1-5.4] +0.1 | 5.3 [5.1-5.4] +0.2 | 5.1 [4.5-5.3] +0.0 | 5.1 [4.5-5.3] +0.0 | 5.3 [5.1-5.5] +0.2 |
| lola_corredor (average) | 5.0 [4.5-5.2] | 4.8 [4.6-5.5] -0.2 | 4.6 [4.5-4.8] -0.4 | 5.0 [4.5-5.2] +0.0 | 5.3 [5.1-5.4] +0.3 | 5.1 [4.5-5.3] +0.1 | 5.2 [5.0-5.3] +0.2 | 5.1 [4.5-5.2] +0.1 |
| luz_avalos (fit) | 5.8 [5.6-5.9] | 5.9 [5.7-6.2] +0.1 | 5.8 [5.6-6.5] +0.0 | 5.6 [5.4-5.8] -0.2 | 5.8 [5.6-6.0] +0.0 | 5.7 [5.5-5.9] -0.1 | 5.7 [5.5-5.8] -0.1 | 5.7 [5.5-5.7] -0.1 |
| marie_claire_girardot (frail) | 3.6 [3.4-3.8] | 3.8 [3.6-4.0] +0.2 | 4.1 [3.8-4.3] +0.5 | 3.8 [3.6-4.0] +0.2 | 3.8 [3.6-3.9] +0.2 | 3.8 [3.6-3.9] +0.2 | 3.9 [3.7-4.1] +0.3 | 3.8 [3.6-4.1] +0.2 |
| pete_rammer (fit) | 8.2 [7.6-8.6] | 8.3 [7.6-9.5] +0.1 | 7.8 [7.5-8.5] -0.4 | 7.7 [7.3-8.5] -0.5 | 7.5 [7.2-7.8] -0.7 | 7.5 [7.3-7.8] -0.7 | 7.6 [7.3-7.9] -0.6 | 7.6 [7.3-7.9] -0.6 |
| zoie_ross (fit) | 5.5 [5.3-5.6] | 5.5 [5.4-5.6] +0.0 | 5.1 [4.5-5.3] -0.4 | 5.2 [5.1-5.4] -0.3 | 5.2 [5.1-5.4] -0.3 | 5.4 [5.2-5.5] -0.1 | 5.3 [5.1-5.4] -0.2 | 5.3 [5.2-5.5] -0.2 |
| zoya_mitchell (elite) | 9.4 [9.3-9.5] | 9.6 [9.5-9.7] +0.2 | 9.4 [9.2-9.5] +0.0 | 8.7 [8.5-8.9] -0.7 | 8.8 [8.6-8.9] -0.6 | 8.8 [8.5-9.0] -0.6 | 8.7 [8.6-8.8] -0.7 | 8.7 [8.6-8.8] -0.7 |
| wolf (creature) | 5.8 [5.6-6.5] | 6.2 [6.0-6.4] +0.4 | 5.9 [5.7-6.1] +0.1 | 6.1 [5.9-6.3] +0.3 | 5.9 [5.7-6.1] +0.1 | 5.8 [5.7-6.0] +0.0 | 5.9 [5.7-6.1] +0.1 | 5.9 [5.7-6.1] +0.1 |
| cyclops (creature) | 11.6 [11.1-12.5] | 11.6 [11.2-12.0] +0.0 | 10.9 [10.6-11.5] -0.7 | 10.9 [10.5-11.5] -0.7 | 10.7 [10.4-11.0] -0.9 | 10.5 [10.0-11.0] -1.1 | 10.6 [10.2-11.0] -1.0 | 10.6 [10.2-11.0] -1.0 |


Biggest movers, against Q0 (the same in every lookahead candidate, so not noise):
- **cyclops** 11.6 → 10.5-10.9 (-0.7 to -1.1). With Q0 it uses `trample` 80% of the time; with the lookahead about
  52-62%, mixing in `slap` / `body_shot`.
- **zoya_mitchell** (elite) 9.4 → 8.7 (-0.7 from L20x3r on). Q0 shoots 86% of the time; the lookahead about 60%,
  with `rangefinder_jab` / `jab` / `cross` in between. With Q1 she shoots 100% and rates 9.6.
- **pete_rammer** 8.2 → 7.5-7.8 (-0.4 to -0.7), `sledgehammer` 63% → 68-83%, and `catch_breath` appears.
- Everyone else moves by 0.4 or less, mostly within the low-high range. The frail sheets stay the lowest
  (3.3-4.1) and the tiers hold roughly for every candidate.

In short: the stronger sheets lose a little because the lookahead mixes in weaker moves between their big ones,
which matches the mirror duels (the lookahead with the repeat penalty is not better than the heuristic). No loophole
showed up: no sheet's level rose by more than 0.6.

### Duel length

The roster against level 5, from the ratings: mean turns (both fighters' turns) and the share of draws.

| Candidate | mean turns | draws |
|---|---|---|
| Q0 | 25.5 | 0.0% |
| Q1 | 23.3 | 0.0% |
| L10x3r | 26.1 | 0.0% |
| L20x3r | 24.8 | 0.0% |
| L20x5r | 26.2 | 0.0% |
| L50x5r | 26.3 | 0.0% |
| L100x5r | 26.2 | 0.0% |
| L100x5 | 26.7 | 0.0% |

Mirror duels last longer under the lookahead (about 35 turns against 29 for Q0/Q1), with up to 3% draws between
two lookahead AIs.

### Racing

L100x5r against L100x5: 49.8% [45.8%, 53.8%] head to head and 49.4% [44.9%, 53.8%] in mirror duels. Both intervals
include 50%: **racing costs no measurable strength**, and it saves about a third of the time (31.8 against 43.5 ms a
turn, 310 against 464 s for the roster). Per Decision 4, racing may go into every profile.

### The proposal

The selection rule, applied as written: candidates whose interval against the ceiling reaches 50% (every one does)
and that meet the time targets (Q0, Q1, L10x3r, L20x3r), the cheapest by roster time: **Q0**.

Q0 is what the change sets out to remove (the random 15%), so the rule's real answer is the next one:
**Q1** (`choose()` always taking the best move): 16 s for the roster at `-j 8`, 37 s at `-j 1`, level with Q0 and
with the ceiling in every comparison. Among the lookahead candidates, **L20x3r** is the cheapest that also has the
lowest slowest-sheet time (125 s roster, 10.4 s for the slowest sheet); L10x3r is 13 s cheaper for the roster.

For the author to decide:
1. **Q1 or a lookahead (L20x3r)?** Measured, the lookahead buys no strength in duels, costs 8x the time, and lowers
   the strong sheets by 0.5-1.0. The case for it is the design's: a loophole that needs a turn to show. None showed.
2. **The repeat penalty in duels.** It measurably costs strength (L100x5n vs L100x5). If a lookahead is chosen,
   duels without `Repeats` (or a smaller step) are the better choice; the fight screen keeps it either way.
3. **Racing:** passes; it can go into every profile.
4. **Time targets:** Q1 meets them by far; L20x3r and L10x3r meet them; L20x5r is 9 s over on the roster.
5. The head-to-head of the design (different sheets) barely separates AIs; for the strength gate of Decision 6,
   mirror duels (`--what mirror`) are the more sensitive test.

## The roster rerun (part 2: Q0 → Q1)

`uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30 --report` with the shipped
behaviour (duels pick with `choose()`, always the best move, no repeat penalty): 12 s wall at the default `-j 8`.
The levels are exactly the bench's Q1 column (`PickBest` there is today's `pick_choose()`).

| Sheet | tier | stat sum | Q0 (before) | Q1 (now) | shift | rated as |
|---|---|---|---|---|---|---|
| aida_grassi | average | 30 | 5.1 [4.5-5.3] | 5.5 [5.3-5.6] | +0.4 | fit |
| aria_calder | average | 30 | 4.6 [4.4-4.8] | 5.1 [4.5-5.3] | +0.5 | average |
| britney_rogers | fit | 33 | 5.1 [4.5-5.2] | 4.8 [4.6-5.0] | -0.3 | average |
| daisy_murray | average | 30 | 5.2 [4.5-5.4] | 5.5 [5.3-5.7] | +0.3 | fit |
| hatsumi_masane | fit | 33 | 5.2 [5.1-5.4] | 5.5 [5.4-5.6] | +0.3 | fit |
| irina_prikhodko | frail | 24 | 3.3 [3.2-3.5] | 3.6 [3.5-3.8] | +0.3 | frail |
| julia_hartman | average | 30 | 5.1 [4.5-5.3] | 5.4 [5.3-5.5] | +0.3 | fit |
| lola_corredor | average | 30 | 5.0 [4.5-5.2] | 4.8 [4.6-5.5] | -0.2 | average |
| luz_avalos | fit | 33 | 5.8 [5.6-5.9] | 5.9 [5.7-6.2] | +0.1 | trained |
| marie_claire_girardot | frail | 24 | 3.6 [3.4-3.8] | 3.8 [3.6-4.0] | +0.2 | frail |
| pete_rammer | fit | 33 | 8.2 [7.6-8.6] | 8.3 [7.6-9.5] | +0.1 | above elite |
| zoie_ross | fit | 33 | 5.5 [5.3-5.6] | 5.5 [5.4-5.6] | +0.0 | fit |
| zoya_mitchell | elite | 40 | 9.4 [9.3-9.5] | 9.6 [9.5-9.7] | +0.2 | above elite |
| wolf | creature | 29 | 5.8 [5.6-6.5] | 6.2 [6.0-6.4] | +0.4 | trained |
| cyclops | creature | 37 | 11.6 [11.1-12.5] | 11.6 [11.2-12.0] | +0.0 | above elite |

Nothing moves by more than 0.5. The small rises are the ladder's baselines, which also play the best move now and
fall a little behind sheets with a strong move to repeat. The frail sheets stay the lowest. pete_rammer (fit) still
rates above elite (the sledgehammer, 78% of his moves) and britney_rogers (fit) rates as average: `--report` shows
both next to their tier, as the calibration requirement asks, and neither is a test failure any more.

**The strength gate's first use** (task 5.2): racing in `DUEL`, measured in part 1 as L100x5r against L100x5 in
480 mirror duels: 49.4% [44.9%, 53.8%] (and 49.8% [45.8%, 53.8%] head to head). The interval reaches 50%, so racing
passes, and it is shipped in `DUEL` and `FIGHT` (`race_small=True`). `bench_grid.py` timings: two- to six-fighter
scenes are 15-35% faster (e.g. melee 20x20 with 6: 317 → 272 ms deep), larger scenes unchanged; the one target
missed (camps10 50x50 with 48, about 390 ms against 250) is missed on main by the same amount.
