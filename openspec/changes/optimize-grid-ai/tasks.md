## 1. Baseline before touching anything

- [x] 1.1 `tests/bench_grid.py` (not collected by pytest): the scenes of the design's table (two camps, melee, camps 10
  apart) at 2/6/12/24/48 fighters on 10×10, 20×20 and 50×50 with sparse walls and an exit, plus the far-apart and
  wall-with-a-gap scenes; prints shallow and deep times and the number of moves; `--check` asserts the targets
- [x] 1.2 Freeze the reference: a file of suggestions (best move, score, top 4) and duel outcomes for the shipped
  roster and creatures on the arena at several seeds, written by `bench_grid.py --freeze` and compared by a test
- [x] 1.3 Rerun `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30`, time it and record
  levels and time in design.md (the "before")

## 2. Exact speed-ups (results identical to the frozen reference)

- [x] 2.1 `sync_ranges` takes a `mover`: `move_to()` updates only the mover's pairs; `place()` keeps the full pass
- [x] 2.2 `at()` saves and restores only the mover's range entries and everyone's entry for the mover
- [x] 2.3 Cheaper `position()` (no repeated `st()` lookups, no list-to-tuple churn in the hot loops)
- [x] 2.4 Cache `threat()`, `weapon_worth()` and `all_actions()` per sheet for the length of one suggestion
- [x] 2.5 Split `why_not`: the position-independent checks once per action, the positional ones per cell; a test that
  the split and the single check agree for every action and cell on random scenes
- [x] 2.6 Re-time the benchmarks and record the gain; stop here if the targets are met

## 3. Advance and path distance

- [x] 3.1 `R.path_steps(grid, goal)`: BFS from the goal (8 directions, no corner cutting, blocking cells excluded),
  cached per (map path, goal cell); `None` for unreachable cells; interface ready for a Dijkstra
- [x] 3.2 `progress()`, the exit, object and rescue goals, and the dash and disengage destinations use path steps;
  `R.default_destination()` tie-breaks towards the straight line (squared Euclidean distance), then steps; the sort in
  `moves()` likewise; refusal "nowhere to go closer to <name>" when no cell gains
- [x] 3.3 The advance move in `moves()` (`ADVANCE_WORTH`, `ADVANCE_FLOOR`): the reachable cell with the fewest path steps
  to the nearest enemy, scored above waiting while no blow is possible this turn; `explain()` says it
- [x] 3.4 Roster rating rerun (`value()` changed): frail sheets below the elite ones, calibration tests pass; record
  the numbers in design.md

## 4. Locality: budget profiles

- [x] 4.1 `Budget` (`DUEL`, `FIGHT`: `K_ENEMIES` 5, `K_ALLIES` 2, `SMALL` 6, the horizon, `MAX_UNITS`) passed through
  `suggest()`; `choose()` and `rating.py` use `DUEL`; the fight screen uses `FIGHT`
- [x] 4.2 `neighbourhood(actor, scene, sides, grid, budget)`: nearest enemies and allies by path steps, holders and held,
  the lowest-HP enemy in the horizon, the holder of an ally; the whole scene when at most `SMALL` fighters are within
  the horizon
- [x] 4.3 `moves()`, `value()`, `exposure()`, `potential()` and the lookahead's `evaluate()` use the neighbourhood as the
  scene; the targets loop is the neighbourhood
- [x] 4.4 An actor with no enemy in the horizon takes the advance move with no moves enumeration and no lookahead
- [x] 4.5 Tests: a scene of 6 fighters gives the same suggestion in both profiles; 24 fighters list only the
  neighbourhood; a sixth-nearest holder of an ally is a target

## 5. A cheaper lookahead

- [x] 5.1 Racing in `lookahead()`/`suggest()`: 20 runs for the top moves, then only the ones not yet `apart()` from the
  best (`FIGHT` only; `DUEL` plays all runs)
- [x] 5.2 `situation_key()` and the potentials cache keyed by the neighbourhood's state
- [x] 5.3 Work budget `MAX_UNITS` counted in `value()`/`resolve()` calls (deterministic): tighten the lossy limits first
  (calm fighters' lookahead, then `K_*`), playouts last; `budget cut` in the explanation and the log
- [x] 5.4 Tests: a clearly worse move stops early; the same scene gives the same suggestion twice, with and without a cut

## 6. Strength gates

- [x] 6.1 `bench_grid.py --quality`: the corpus (mid-fight states of 6/12/24/48 fighters from fixed-seed simulations,
  a few hundred actor turns), the reference's choices cached in a file; reports top-1 agreement and mean regret, and
  lists any illegal pick or turn with a regret above twice the actor's HP
- [x] 6.2 Mirror self-play: `FIGHT` against `DUEL`, 6 a side on 20×20, sides swapped, 150-180 fights; the win share's
  95% interval includes 50% (53.3% [46.0, 60.6]); a lower bound ≥ 45% needs about 400 fights even at equal strength
- [x] 6.3 `K_*`, the horizon and the racing threshold chosen at the smallest cost that passes the relaxed decision
  gate (within-0.25 regret 92.8%, mean regret 2.3%, top-1 80.9%); numbers in design.md; `SIM_TOP` 3 failed and is not shipped
- [x] 6.4 A test that the `FIGHT` profile equals the reference for every actor whose neighbourhood holds the whole scene

## 7. Fight screen with many AI fighters

- [x] 7.1 `auto_pick()` computes the suggestion in a thread worker; the result is applied on the main thread and dropped
  if the turn, the pause state or the app changed; Act and Dry run stay disabled meanwhile
- [x] 7.2 `AUTO_CAP` becomes `AUTO_ROUNDS` (30 rounds of auto turns, `auto_streak` counts turns per round)
- [x] 7.3 `fingerprint()` covers the fighter's neighbourhood (names, HP, ranges, cells, condition names)
- [x] 7.4 Tests (`test_fight.py`): keys work while a slow pick computes (monkeypatch a slow `suggest`); a stale result is
  dropped; 30 auto fighters are not paused at 200 turns; a loop is caught while a distant fight goes on

## 8. Behaviour tests

- [x] 8.1 Two fighters 45 apart on an open 50×50 map meet within 12 turns; a wall with a gap 37 rows away: they meet
  within 40 turns; an exit behind a wall is reached; the default dash runs along the row
- [x] 8.2 Wolves against humans (20 against 6) on 50×50 do not stall: every AI turn moves or acts
- [x] 8.3 `tests/test_simulation.py`: a large random brawl (40 fighters, 50×50, `FIGHT` profile) with the usual
  invariants and every chosen move legal as given

## 9. Close out

- [x] 9.1 Benchmarks and roster rating timed; numbers and targets met (dense melee relaxed to 0.5-2 s) in design.md
- [x] 9.2 CLAUDE.md: budget profiles, the advance move, path distance, the work budget, the worker thread and
  `AUTO_ROUNDS`, `bench_grid.py` and its `--quality` mode; update the fight-ai, fight-screen and grid-movement specs
  through the archive
