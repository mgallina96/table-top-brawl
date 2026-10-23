## 1. Tests first (tests/test_path.py)

- [ ] 1.1 Lazy lookups match the finished field: on a fixture-style map with walls, a crossable cell and cost-2
  cells, ask every cell of a fresh field in a seeded random order and compare with `dict(R.path_steps(...))` of the
  same goal (cells with no path: absent, `get` gives the default, `in` is False)
- [ ] 1.2 Only as far as asked: on an open 200×200 map (built in the test, `tmp_path`), a cell 3 steps from the goal
  answers 3 while the field holds a small number of cells (well under the map's 40 000); asking a far cell then grows
  it (resumed, `path_searches` up by one only)
- [ ] 1.3 Off-map and blocking non-crossable cells answer "no distance" without searching
- [ ] 1.4 The cells budget: with `R.PATH_CELLS` patched small (`monkeypatch`), asking many fields keeps the cached
  total within it, the field being read is never dropped (also when it alone is bigger than the budget), and a
  dropped field asked again gives the same distances
- [ ] 1.5 Replace the `PATH_FIELDS` test; keep the existing ones (`==` with a dict, `[cell]`, one search per goal,
  the terrain tests in `tests/test_terrain.py`) passing unchanged

## 2. The lazy field (src/fights/engine/resolve.py)

- [ ] 2.1 Add `PathField(Mapping)`: the grid, the goal, `seen`, the buckets, the next bucket index, `exhausted`;
  `_settle(cell)` processes buckets until `seen[cell] <= k` or exhausted (the same neighbour, corner and crossing
  rules as today's loop); `__getitem__` answers at once for off-map and blocking non-crossable cells; `__iter__` and
  `__len__` finish the search first. Keep every function at pyscn complexity 19 or less
- [ ] 2.2 `path_steps()` returns the cached `PathField` (new one: `path_searches += 1`, nothing searched yet beyond
  the goal); a blocking goal gives an empty, exhausted field
- [ ] 2.3 Replace `PATH_FIELDS` with `PATH_CELLS = 1_000_000`: the cache keeps a running total of cells; a field
  reports its growth after each settle, and the least recently used other fields are dropped until the total is
  within the budget; reading a field makes it the most recent
- [ ] 2.4 Check the callers still work unchanged: `ai.py` (`get`, `in`, `[]`), `path_distance()`,
  `default_destination()`, `balance.map_regions()` (`set(field)` finishes it)

## 3. Checks

- [ ] 3.1 `tests/test_frozen_ai.py` passes without a refreeze (the distances are the same; a failure is a bug here,
  not a reason to refreeze)
- [ ] 3.2 Rerun `.scratch/bigmap.py 50 100 200 300 500` style timings (copy the script into the branch's `.scratch/`
  if missing: generated n×n maps from `tests/bench_grid.py`'s `mkmap()`, 6 and 12 fighters, shallow and deep
  `ai.suggest()`) and record before/after numbers in this change's design.md under a "Results" heading; record peak
  memory of a field-heavy run at 200×200
- [ ] 3.3 `uv run python tests/select.py --run`, ruff format/check clean, pyscn grade B or better

## 4. Docs

- [ ] 4.1 `docs/dev/grid.md`: path distance is a lazy, resumable field (`PathField`) in a cache bounded by
  `PATH_CELLS`
- [ ] 4.2 `docs/dev/ai.md`: "cached per map and goal" becomes "searched as far as asked, cached within a cells
  budget"
