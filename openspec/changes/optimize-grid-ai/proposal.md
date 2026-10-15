## Why

`add-grid-ai` keeps the AI fast enough for small rooms (12×8, 10×10) by pruning destinations by range and keeping
three per action. Bigger rooms (a warehouse, a street, a club with several areas) multiply the reachable cells and
the `why_not` calls, which slows suggestions, auto-play and above all the strength ratings (thousands of duels).
Agreed as a later step (plan: `next_features/14_grid_movement.md`; see also `next_features/13_faster_simulations.md`
for parallel duels). **Draft: only the proposal; it becomes concrete once timings on bigger maps exist.**

## What Changes

- **Distance fields**: one BFS per fighter per turn (cached), giving every cell's step count; reachability, exposure
  and "turns to reach" read it instead of rerunning BFS per candidate.
- **Cheaper legality**: split `why_not` into the position-independent part (stamina, conditions, tags, objects),
  checked once per action, and the positional part (range, near, reach), checked per cell.
- **Candidate rings**: only the cells on the target's ring (range-dependent) intersected with the actor's reachable set,
  computed from the distance field.
- **Caching potentials** per (fighter, cell) across the lookahead's playouts of one turn.
- **Benchmarks**: a `tests/bench_grid.py` (not in the default run) timing suggestions and a roster rating on 10×10,
  20×15 and 30×20 maps; targets set from the first measurements.
- Possibly the parallel duels from `13_faster_simulations.md`.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: the same choices, computed faster (results stay identical for a seed: a hard requirement).
- `strength-rating`: timings.

## Impact

- `ai.py`, `resolve.py` (`why_not` split, distance fields), `rating.py`; results identical before/after for the
  shipped data and seeds (a regression test compares them).
