## Why

The engine's cheapest path between two cells is whichever its search finds first. It expands neighbours in a fixed
direction order (north first), so on open floor a move often zigzags: on the bar, a dash from 4,8 to 10,8 goes up to
6,6 and back down to row 8, though walking along row 8 costs the same. Until `map-overlays` and `map-motion` nobody
saw it. Now the path preview draws it, and the animation walks it, so fighters visibly wander.

## What Changes

- **The path a move takes to its destination** (`R.move_path()`, and the walk `resolve()` records and applies) is,
  among the cheapest ways, the straightest. The order of preference is:
  1. **Cost** (unchanged: which cells are reachable, and at what cost, doesn't change);
  2. **Fewest known `enter`-effect cells** (unchanged: today's hazard tie-break comes first);
  3. **The least deviation from the straight line** between the start and the destination: the sum, over the cells
     entered, of the squared cross product of (destination − start) and (cell − start);
  4. **The order the search found them**, as today, so it stays deterministic.
- **Where it applies:** free moves, dashes, disengages, flee walks and drags (`drag_paths()` per destination).
  `reachable()`'s set and costs, `path_steps()` distances and every AI decision are unchanged. The AI never reads a
  path's shape: charges use the endpoints (`charge_run()`).
- **Rules can still differ in one way:** among equally cheap paths with the same number of `enter`-effect cells, a
  different cell may be entered (chairs instead of glass). That is as arbitrary today, so it's accepted and recorded.
- **What follows from it:** the path preview and the motion follow automatically, and the outcome's `moved.path` is
  the straight one.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: the path of a move (new requirement).

## Impact

- **`resolve.py`:** `move_path()` (and `walk()`) use a per-destination cheapest-first search with the lexicographic
  cost (cost, hazard cells, deviation). `_search()` stays as it is for `reachable()`.
- **Tests:** `tests/test_grid.py` / `test_terrain.py` (straight on open floor, diagonals, round an obstacle,
  hazard tie-break first, determinism), `tests/test_motion.py` (the bar's 4,8 → 10,8 stays on row 8);
  `tests/test_frozen_ai.py` and the roster ratings unchanged.
- No AI, narration-text or display code change beyond what follows from the path.
