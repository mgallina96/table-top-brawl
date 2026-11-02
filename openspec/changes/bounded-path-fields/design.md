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

## What changed in practice

- `path_steps()` already took a footprint (`n`, added after this change was written): footprint fields are lazy too,
  `PathField` holding both expansions (`_one_bucket()`, `_big_bucket()`, the bodies of the old `_one_steps()` and
  `_big_steps()`), and `_never()` answers at once for a top-left whose square doesn't stand.
- A lock (`_PATH_LOCK`, an `RLock` round `path_steps()` and every resumed search): the fight screen runs the AI in a
  worker thread while the main thread asks `steps_to()` (the roster, the action list), and a field is no longer
  frozen once made. The fast path (a final cost) takes no lock; it reads `k` before the cost.
- The running total of cells is a module counter, `path_cells`, so `tests/test_layout.py` lists it with
  `path_searches` among the engine's allowed caches and counters.
- Processed buckets are dropped (and all of them once the search is exhausted), so a field holds about its `seen`.
- `get` and `in` are overridden with a fast path (a final cost is one dict lookup) rather than inherited through
  `__getitem__`; `__repr__` shows the finished field.

## Results

`.scratch/bigmap.py` (generated nÃ—n maps, `ai.suggest()` shallow then deep in the same process, so the deep run
reuses the shallow run's fields), milliseconds, before â†’ after:

| map | scene | shallow | deep |
|---|---|---|---|
| 50Ã—50 | camps35, 6 | 58 â†’ 49 | 997 â†’ 1033 |
| 50Ã—50 | melee, 12 | 409 â†’ 303 | 8816 â†’ 7859 |
| 100Ã—100 | camps35, 12 | 361 â†’ 230 | 5940 â†’ 5668 |
| 100Ã—100 | melee, 12 | 323 â†’ 189 | 12092 â†’ 11311 |
| 200Ã—200 | camps35, 6 | 860 â†’ 431 | 324 â†’ 551 |
| 200Ã—200 | melee, 12 | 1213 â†’ 395 | 11170 â†’ 10206 |
| 300Ã—300 | camps35, 12 | 2249 â†’ 1053 | 947 â†’ 1958 |
| 300Ã—300 | melee, 6 | 2390 â†’ 119 | 4141 â†’ 3051 |
| 300Ã—300 | melee, 12 | 2943 â†’ 355 | 12982 â†’ 12817 |
| 500Ã—500 | melee, 12 | â€” â†’ 364 | â€” â†’ 9599 |
| 500Ã—500 | camps35, 12 | â€” â†’ 11570 | â€” â†’ 49703 |

Close fighters (melee) no longer pay for the map's area: 300Ã—300 and 500Ã—500 shallow suggestions cost what 50Ã—50 ones
do. Fighters far apart (camps35, the spread-out scenes) still search a disc of their distance per goal, as the Risks
say; their deep run is slower than before where it used to reuse the shallow run's whole-map fields and now resumes
them further (still within a factor of about 2, and those maps were beyond use before). A goal-directed bound for
far marches stays a later change.

Peak memory of a field-heavy run at 200Ã—200 (`.scratch/peakmem.py`: 8 shallow suggestions of 12 fighters, then 300
goals each asked one far cell; `tracemalloc`): before 785 MB (256 whole fields), 103 s; after 112 MB (103 fields within
`PATH_CELLS`), 29 s.

The AI reference snapshots (`tests/test_frozen_ai.py`) pass unchanged.
