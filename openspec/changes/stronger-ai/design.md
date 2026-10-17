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

## Open Questions

- Which candidate, and the time targets: decided at the checkpoint.
