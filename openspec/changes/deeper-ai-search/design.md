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
