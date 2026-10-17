## 1. Engine

- [ ] 1.1 `move_path()`: per-destination cheapest-first search with key (cost, known enter-effect cells, deviation),
  same movement rules as `_search()`; `walk()` uses it for free moves, dashes, disengages and flee walks
- [ ] 1.2 `drag_paths()`: straightest of the equal ways per destination (key (steps, deviation))
- [ ] 1.3 `reachable()`, `_search()`, `path_steps()` untouched

## 2. Tests

- [ ] 2.1 `tests/test_grid.py`: along a row, a diagonal, an L-shaped open move hugging the line, round an obstacle,
  determinism; reachable sets and costs unchanged on the arena, the warehouse and the bar (compared cell by cell
  against `_search()`)
- [ ] 2.2 `tests/test_terrain.py`: the hazard tie-break still first
- [ ] 2.3 `tests/test_motion.py`: the bar's 4,8 → 10,8 dash stays on row 8 in the recorded path and the frames
- [ ] 2.4 `tests/test_frozen_ai.py` unchanged; the roster rating output identical to main; `bench_grid.py --check` no
  worse than main
- [ ] 2.5 `uv run pytest -n auto` green

## 3. Docs

- [ ] 3.1 CLAUDE.md: the path of a move (the key and where it applies)
