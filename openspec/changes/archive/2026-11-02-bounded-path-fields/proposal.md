## Why

Path distance (`R.path_steps()`) searches the whole map for every goal cell, and the AI asks for a new goal every
time a fighter moves. On the shipped maps (up to the 50×50 warehouse) that costs a few milliseconds, but it grows
with the map's area: measured on generated maps, one field takes about 13 ms at 50×50, 250 ms at 200×200 and over
2 s at 500×500, and at 300×300 it is almost all of an AI turn. The cache that holds the fields keeps 256 of them
whatever their size (`PATH_FIELDS`, commented "a few kilobytes"), but a field is about 0.9 MB at 100×100, 3.7 MB at
200×200 and 33 MB at 500×500. A full cache is then about 1 GB at 200×200 and 8.5 GB at 500×500, so a long fight on a
big map runs out of memory before it gets slow. This change removes both limits, so maps well beyond 100×100 can be
used.

## What Changes

- The distance-field cache is bounded by the number of cells it holds in total (all fields together), not by a
  fixed count of fields: many small fields still fit, a few big ones push the oldest out, and memory stays bounded on
  any map.
- Each distance field is searched only as far as it is asked about: a lookup of a cell runs the search from the goal
  until that cell's distance is final (or nothing is left to search), then stops, and a later lookup resumes from
  there. The distances are exactly those of today's whole-map search, so no decision changes; the work depends on
  how far apart the cells asked about are (about the fighters' speeds when they are close), not on the map's size.
  Code that needs the whole field (iterating it, its size, comparing it, `balance.map_regions()`) still gets all of
  it: the search finishes first.
- No behaviour change for players, creators or the AI: same distances, same choices, the AI reference
  snapshots (`tests/test_frozen_ai.py`) unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grid-movement`: the "Path distance" requirement says a field is computed once per map and goal and reused for the
  rest of the fight; it now says fields are searched only as far as asked, resumed when asked further, and kept in a
  cache bounded by total cells (a field pushed out is searched again when needed, with the same result).

## Impact

- `src/fights/engine/resolve.py`: `path_steps()`, `_PATHS`, `PATH_FIELDS` (replaced by a total-cells budget), and a
  small field class with `get`, `in`, `[]`, iteration, `len` and equality, so the callers in `ai.py`, `balance.py`
  and `resolve.py` (`path_distance()`, `default_destination()`) keep working unchanged.
- `tests/test_path.py`: the cache-size test moves to the cells budget; new tests for lazy lookups matching the full
  search and for the budget.
- `docs/dev/grid.md` (path distance and its cache) and `docs/dev/ai.md` (where it says "cached per map and goal").
- Not affected: the fight screen, the editor, data, the manual.
