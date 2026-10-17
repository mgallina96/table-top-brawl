## 0. Before starting

- [x] 0.1 `stronger-ai` is merged and archived; rebase on main

## 1. Measure (ends at the checkpoint)

- [x] 1.1 `ai.play_turn()` (the duel's turn step); `rating.duel()` uses it; test: a fixed-seed duel is unchanged
- [x] 1.2 `lookahead(..., depth=0, order=None)` rolls forward with `play_turn()`, one `Dice(SIM_SEED + i)` per run,
  early stop on a decided fight; `Budget.depth` (default 0 = today); crowd rollouts play the neighbourhood's members
  only; rollout turns count in `MAX_UNITS`, depth cut before runs
- [x] 1.3 Evaluation switches (defaults = today): drop `LATER` parts at depth >= 2; `POSITION_WEIGHT`; an HP-share
  control
- [x] 1.4 Tests: depth 0 equals today's scores; a counter seen at depth 2; a decided run stops; repeatable; scene
  and pool untouched; `frozen_ai.json` unchanged at the defaults
- [x] 1.5 `tests/bench_search.py` (offline): candidates `D{0,1,2,4,8}x{10,20,50}x{3,5}` with racing; evaluation
  variants on the two best depths; mirror duels (≥ 400) against `choose()` and against `D0x100x5`; mirror fights 3 a
  side on 20×20; ms per suggestion (mean, p95) on the arena with 2 and 4 fighters; `bench_grid.py --check` at the
  best settings; roster rating time at `-j 8` for candidates within reach of the rating targets
- [x] 1.6 Write the Results and the proposal into design.md, keep `uv run pytest -n auto` green, push, open the PR as
  a **draft** and **stop**: the author picks the depth, runs, top, evaluation and whether ratings switch

## 2. After the checkpoint

- [x] 2.1 The chosen settings become the `DUEL` / `FIGHT` defaults; refreeze `tests/frozen_ai.json`
- [x] 2.2 If ratings switch: `rating.duel()` picks with `suggest()` at the rating settings (no repeat penalty);
  otherwise record why they stay on `choose()` (ratings stay on `choose()`: design, Decided 2)
- [x] 2.3 Rerun the roster (house-rule command) and record old and new levels; look at the biggest movers'
  breakdowns (skipped: the rating AI is unchanged, so are the levels)
- [x] 2.4 Delta spec for `strength-rating` if ratings switched; update the depth value in the `fight-ai` delta (no `strength-rating` delta)
- [x] 2.5 `uv run pytest -n auto` green; `tests/bench_grid.py --check` within targets (camps10 48 misses, as on main: design, timings)
- [x] 2.6 CLAUDE.md: AI (rollouts, `play_turn()`, depth, the evaluation switches), Strength rating if changed, the
  tests paragraph (`bench_search.py`)
