## Why

`add-grid-ai` made the AI walk, flank and fetch, and kept it fast enough for small rooms (10×10, 12×8) by pruning
destinations. Measured on a synthetic 50×50 map (analysis in `design.md`), two things break at the scale we want for
fights (a 50×50 map, up to 50 fighters, the absolute maximum):

- **It is too slow, and not because of the map.** Map size costs almost nothing (reachable cells are bounded by
  speed); the number of fighters near each other does. One deep suggestion costs 0.7 s with 6 fighters in a melee,
  2.8 s with 12, 17 s with 24 and 41 s with 48 (shallow: 27 ms, 115 ms, 490 ms, 4 s), growing about N² to N³.
  Auto-play with a few dozen AI fighters freezes the screen.
- **It doesn't get there.** Two fighters 45 cells apart on an open map never move (guard, taunt, guard...): closing in
  is worth less than waiting, and only `close_in` can approach. Behind a wall with a gap they walk to the wall and
  stop, because every distance is straight-line.

The strength ratings keep running small duels on the arena and must not change; only the fight AI scales.

## What Changes

- **Advance and pathfinding** (effectiveness, first): a free "advance" intent towards the nearest enemy (or the
  weakest, or the one holding an ally) that always beats waiting when no blow is possible this turn; dash and
  disengage destinations tie-break towards the straight line; *path distance* (a BFS from a goal, cached per map and
  goal cell) replaces Chebyshev distance for advancing, exit and object goals and the default dash destination, so the
  AI walks round walls to a gap or a door.
- **Exact speed-ups** (results identical): `move_to` updates only the mover's pairs instead of every pair;
  `at()` stops copying every fighter's range; `position()` and `threat()`/`all_actions` get cheaper or cached;
  `why_not` splits into a position-independent part (once per action) and a positional part (per cell).
- **Locality** (the fix that scales): a budget profile for `suggest()`. `DUEL` (ratings, tests, small scenes) is
  today's exact behaviour. `FIGHT` limits the targets to the few nearest enemies and allies (plus whoever holds or is
  held by them) and runs `value`, `potential` and the lookahead on the actor's neighbourhood only, so the cost stops
  depending on how many fighters exist. It only prunes beyond a threshold; below it the result equals `DUEL`'s.
- **A cheaper lookahead**: playouts of a move stop once it is clearly worse than the best (`apart()`), `potential`
  is computed only near the action, the cache key is the neighbourhood's state, and the whole is bounded by a work
  budget counted in units (not wall-clock time), so a seed still gives one result.
- **Fight screen with many AI fighters**: the AI pick runs in a worker thread so the screen doesn't freeze;
  `AUTO_CAP` counts rounds, not turns; the repeat penalty's `fingerprint()` covers the neighbourhood, not the whole
  scene; fighters with no enemy in reach skip the lookahead.
- **Strength gates**: speed must not cost strength. Exact changes go first; every technique that can change a
  decision must pass a measured gate against the unpruned AI (top-1 agreement and score regret on a corpus of scenes,
  and self-play non-inferiority over at least 200 fights) or it is not shipped (`tests/bench_grid.py --quality`).
- **Benchmarks**: `tests/bench_grid.py` (not in the default run) with the scenes from the analysis (two camps, melee,
  a wall with a gap) at N = 2, 6, 12, 24, 48 on 10×10, 20×20 and 50×50; targets in `design.md`.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: advancing, path distance, budget profiles, locality, a bounded lookahead; the same choices for small
  scenes.
- `fight-screen`: AI turns off the UI thread, the auto cap per round, a local fingerprint.
- `grid-movement`: path distance fields and the default destinations that use them.

## Impact

- `ai.py` (`moves()`, `suggest()`, `lookahead()`, `evaluate()`, `potential()`), `resolve.py` (`move_to`, `sync_ranges`,
  `position`, the `why_not` split, distance fields, `default_destination`), `fight.py` (`auto_pick`, `AUTO_CAP`,
  `fingerprint()`), new `tests/bench_grid.py`.
- Ratings and every scene inside the `DUEL` budget: results identical for a seed (a regression test compares frozen
  suggestions and duel outcomes). Scenes beyond the budget may choose differently from the unpruned AI by design.
- The roster rating rerun is still required for any `value()` change (the advance intent touches it).
