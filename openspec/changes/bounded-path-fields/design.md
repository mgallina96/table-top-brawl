## Context

`R.path_steps(grid, goal)` (`src/fights/engine/resolve.py`) returns `{cell: cost}`, the cheapest sum of entry costs
from every cell to `goal`. It is a bucketed cheapest-first search from the goal over the whole map (entry costs are
integers of at least 1), stored in `_PATHS`, an LRU dict keyed by `(id(grid), goal)` and capped at `PATH_FIELDS` =
256 fields. `path_searches` counts the searches (tests read it).

Its callers only look up a few cells, except one:

- `ai.py`: `field.get(cell)`, `cell in field`, `field[cell]` (`idle()`-style checks, `progress()`,
  `nearest_by_path()`, the dash/disengage destinations, `advance()`, `_choose_members()`, the stall gap);
- `resolve.py`: `path_distance()` and `default_destination()` (`field.get(...)`);
- `balance.map_regions()`: `set(R.path_steps(grid, start))`, the whole connected group (the map lint);
- tests: `field[cell]`, `field == {...}`, `len(R._PATHS) <= R.PATH_FIELDS`.

Measured on generated maps with sparse walls (`.scratch/bigmap.py`, `bigprof.py`, `bigmem.py`): one field costs
about 13 ms and 0.2 MB at 50×50, 50 ms and 0.9 MB at 100×100, 250 ms and 3.7 MB at 200×200, over 2 s and 33 MB at
500×500 (about 90 bytes per cell). Fighters move every turn, so the AI starts new fields every turn; at 300×300 the
fields were 3.3 s of a 3.4 s shallow suggestion (6 fighters).

## Goals / Non-Goals

**Goals:**

- Memory held by the cache is bounded whatever the map's size.
- The work of a field depends on how far the cells asked about are from the goal, not on the map's area.
- Exactly the same distances as today, so every decision, rating and the AI reference snapshots
  (`tests/test_frozen_ai.py`) stay as they are.
- Callers unchanged.

**Non-Goals:**

- Faster search for fighters far apart on a huge map: a march across 400 cells still searches a disc of that
  radius (see Risks).
- `R.reachable()` with no limit (`ai.in_the_way()`) and other whole-map passes: not measured as a cost; left alone.
- The fight screen and the editor on big maps (they draw a window of the map; untested at these sizes).

## Decisions

### 1. A field is searched lazily and resumed

A field becomes a `PathField` (a `collections.abc.Mapping`) holding the search state: `seen` ({cell: best cost so
far}), the buckets, the index `k` of the next bucket to process, and whether the search is exhausted. Since every
entry cost is at least 1, once buckets `0..k-1` are processed every cell whose final cost is at most `k` is final.
So `field[cell]`:

1. answers at once for a cell that can never have a distance: off the map, or blocking and not crossable (no
   search);
2. returns `seen[cell]` if it is there and `seen[cell] <= k` (final);
3. otherwise processes buckets until that holds or the search is exhausted, then returns it or raises `KeyError`.

`get` and `in` come from `Mapping` (through `__getitem__`); `__iter__`, `__len__` and so `==`, `set(field)`,
`dict(field)` finish the search first, then use `seen`. A cell with no path costs a full search of its connected
group, as today.

Why not a fixed search radius (stop at so many steps, "beyond reach in a few turns")? Callers compare distances of
cells far from the goal (a march's start against its destination, `_choose_members()` ordering everyone by path), so
a radius would turn real distances into `UNREACHABLE` ties and change decisions for far fighters: a refreeze, new
ratings and new odd behaviour to chase. The lazy search gives the same saving where the fighters are close, with
identical answers.

Why not A* per lookup? Each lookup would start over; the fields are shared by many lookups of the same goal in one
suggestion, which a resumable search keeps.

### 2. The cache is bounded by total cells

`PATH_FIELDS` is replaced by `PATH_CELLS = 1_000_000` cells across all fields (about 90 MB at the measured 90 bytes
a cell; 256 full fields of the warehouse are 640 000 cells, so the shipped maps keep what they cache today). The
cache tracks the total: a new field adds its cells, and a field that grows on a lookup adds what it grew by. After
any growth, the least recently used fields are dropped until the total is within the budget, never the field being
read (one field bigger than the budget is kept alone). A dropped field is searched again when asked, with the same
result. `path_searches` still counts searches started (a resumed field is not a new one).

### 3. Same entry point

`path_steps(grid, goal)` keeps its signature and returns the `PathField` (a field for a blocking goal is empty and
exhausted at once). Nothing outside `resolve.py` changes. `_PATHS` keeps `(id(grid), goal) -> (grid, field)` with the
grid identity check.

## Risks / Trade-offs

- [Fighters far apart on a huge map still cost a disc of their distance per goal] → the AI asks a far enemy's field
  for the actor's own cell only while marching; that is a few fields, once per goal cell. If it shows up in play, a
  goal-directed bound is a later change.
- [A lookup of a cell with no path searches the whole group] → same as today, and only on maps with closed-off
  regions.
- [Iterating a field finishes it] → only `balance.map_regions()` and tests do; same cost as today.
- [The budget evicts fields that are still useful, so a field is searched twice] → same distances, a little more
  work; the budget is far above what the shipped maps use.
- [A subtle settledness bug would change distances silently] → tests compare lazy lookups (in random order, and
  after a resume) with the finished field on maps with walls, crossable cells and costs; `tests/test_frozen_ai.py`
  catches any decision that moved.

## Migration Plan

None: an internal change. Rollback is reverting the commit.

## Open Questions

None.
