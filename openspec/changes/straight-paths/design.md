## Context

- **`R._search(c, chars, grid, sides, budget, zoc, ignore, paths=)`** is `reachable()`'s cheapest-first search:
  - it uses buckets by cost, each bucket in discovery order, neighbours expanded in `DIRECTIONS` order;
  - plain breadth-first (`_bfs()`) runs on maps with no costs or effects;
  - ties of cost go to the way through fewer known `enter`-effect cells;
  - with `paths=True` it returns parents.
- **Paths:** `move_path()` walks the parents back. `walk()` applies the move and records `moved.path` and the cells
  entered (for enter effects).
- **Charges:** `charge_run(start, end)` uses the endpoints only.
- **The AI** uses `reachable()` cells, costs and `path_steps()` distances, never a path's shape.

## Goals / Non-Goals

**Goals:**
- Paths that look like what a person would walk: straight when nothing is in the way, then hugging the line.
- No change to reachability, cost, the hazard preference or any AI decision.

**Non-Goals:**
- Smoother "any-angle" paths (the grid is 8-directional).
- Changing which destinations the AI picks.

## Decisions

### 1. A per-destination search with a lexicographic cost

`move_path(c, cell, ...)` runs a small cheapest-first search from the start towards `cell`. A path's key is the tuple
`(cost, hazard_cells, deviation)`, compared lexicographically:

- **cost** and **hazard cells** are exactly `_search()`'s (same rules: blocking, crossable, enemies, zone of control,
  corners, budget);
- **deviation** adds `cross((dest − start), (n − start))²` for each cell n entered. That is an integer, 0 on the line,
  growing with the distance from it.

All three components are non-negative and additive, so a heap-based search with tuple keys finds the lexicographic
minimum. The neighbour order breaks the remaining ties as today.

Only the cells within budget are expanded (speed ≤ 8 for a free move, 2× for a dash), so it costs one small search
per resolved move or preview.

*Alternative:* post-process the found path (string pulling). Rejected: with costs, zone of control and corners, a
pulled path can become illegal or more expensive; the search is exact.

### 2. Where it's used

- **`walk()`:** uses `move_path()` for free moves, dashes, disengages and flee walks, so the applied cells and the
  recorded `moved.path` are the straight ones.
- **`drag_paths()`:** per destination, it picks the straightest of the drag's equal ways the same way (a drag ignores
  costs, so the key is `(steps, deviation)`).
- **Unchanged:** `reachable()` and `_search()` (the AI's hot path) and `path_steps()`.

### 3. What can change in a fight

On a map with `enter` effects, two equally cheap paths with the same number of hazard cells may now enter different
hazard cells than before. Today's choice between them was arbitrary (north first), and so is the new one, but it is
straighter. On the arena and every map without effects, nothing a rule reads changes: endpoints, costs and charges are
the same. `tests/test_frozen_ai.py` and the roster rating confirm it.

## Risks / Trade-offs

- **An extra search per move:** small (budget-bounded), and only for resolved moves and previews, never inside the
  AI's move enumeration. Checked with `bench_grid.py --check` (no regression).
- **Two paths with equal deviation** (symmetric around the line) are broken by direction order, so they are still
  deterministic.

## Open Questions

None.
