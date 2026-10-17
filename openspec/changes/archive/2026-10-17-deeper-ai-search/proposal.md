## Why

`stronger-ai` measured that the fight screen's lookahead makes duels no stronger than the plain heuristic. With the
same sheet on both sides, the full lookahead (100 runs × 5 moves) won 45.7% [41.3, 50.2] against `choose()`.

The reason is in `ai.lookahead()`: a playout resolves **only the actor's own move**, then scores the scene with
`evaluate()`. Nobody replies.

- **What it adds over `value()`:** the dice are sampled instead of taken as an expectation, and the position term
  (`potential()`) is added.
- **What it misses:** a move that sets up the next turn, a move that leaves the actor open to a counter, a grapple that
  pays off two turns later. It sees none of these, apart from the hand-written `LATER` guesses in `value()`.

That one-turn horizon is the biggest limit on the AI's strength. It is also why a loophole that needs a turn to pay
off can't be found.

## What Changes

**Measure first, then choose (a checkpoint, as in `stronger-ai`).**

- **Rollouts that continue the fight:** after the actor's move, the playout goes on for `depth` more turns in
  initiative order, every fighter picking with `choose()`. The scene is then scored by `evaluate()`.
  - `choose()` is cheap (about 1 ms a turn) and as strong as anything measured.
  - The turn step (`upkeep()` for those who can't act or are `compel_stuck`, `cleanup()`, flee and death) is the one
    `rating.duel()` already plays. It moves into `ai.play_turn()` so duels and rollouts share it.
- **Evaluation variants measured with it:** whether the `LATER` parts still count once the rollout can see the later
  turns, `POSITION_WEIGHT` (0, 0.5, 1), and an HP-share-only evaluation as a control.
- **The bench:** `tests/bench_search.py` (offline) measures depths 0 (today), 1, 2, 4 and 8 turns, with 10, 20 or
  50 runs and the top 3 or 5 moves, racing on.
  - **Strength:** mirror duels (the gate `stronger-ai` set) against `choose()` and against today's lookahead, at
    least 400 duels each.
  - **Speed:** ms per suggestion on the arena with 2-4 fighters, and `bench_grid.py`'s crowd scenes.
  - **Rating:** the roster rating time if the candidate were used for ratings.

**Then, with the chosen settings:**

- **The fight screen** (`DUEL` and `FIGHT`) uses the chosen depth and evaluation, within the timing targets. In
  crowds the rollout plays only the actor's neighbourhood; everyone else passes.
- **Ratings:** they switch to the deeper search only if it is measurably stronger than `choose()` in mirror duels
  and the roster rating stays within the targets (≤ 180 s at `-j 8`, ≤ 30 s per sheet). Otherwise they stay on
  `choose()` and the result is recorded.
- **Repeat avoidance** stays on the fight screen's top-level ranking. Rollouts don't use it.
- `frozen_ai.json` is refrozen. Ratings may move, and the new levels are recorded.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: suggestions roll the fight forward several turns. `ai.play_turn()` is the shared turn step. The
  evaluation variants are chosen by measurement.
- `strength-rating`: only if the checkpoint switches ratings to the deeper search.

## Impact

- `ai.py`: `play_turn()`, `lookahead(..., depth=)`, `Budget.depth`, the evaluation switches.
- `rating.py`: `duel()` uses `ai.play_turn()` (same results).
- New `tests/bench_search.py`.
- Tests: rollout depth, determinism, scene and pool untouched, `play_turn()` equal to the duel's old step.
- CLAUDE.md, `frozen_ai.json`.
- **Depends on `stronger-ai`:** racing everywhere, `choose()` without the random pick, and the mirror-duel gate. It
  is implemented after that merges.
- Not here: tuning `value()`'s weights by self-play (`tune-ai-weights`, later; a deeper search may change which
  weights matter).
