## 1. Tests

- [x] 1.1 Tests for the four scenarios of the creatures delta: two wolves, a lone wolf, more wolves later, and an old
  fight with a bare name.
- [x] 1.2 Update the expected spawned names and files in existing tests (decision 3).

## 2. Engine

- [x] 2.1 `R.spawn_creature()`: number from 1, from 2 when the bare name is taken; the docstring.
- [x] 2.2 If `tests/test_frozen_ai.py` fails only on names, refreeze `frozen_ai.json` (`uv run python tests/bench_grid.py
  --freeze`).

## 3. Docs

- [x] 3.1 `docs/dev/engine.md` (creatures) and the manual pages that show spawned names. Rerun the affected
  screenshots.

## 4. Checks

- [x] 4.1 `uv run python tests/select.py --run` green; ruff clean; pyscn grade B or better.
