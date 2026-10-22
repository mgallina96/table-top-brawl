## 1. Tests from the specs

- [x] 1.1 `tests/test_ai_crowd.py`: `test_twenty_wolves_against_six_people_do_not_stall` parametrized over seeds 1–8,
  with the same bounds (decision 2). Check that some seeds fail before the fix.
- [x] 1.2 A unit test of the walking-towards-a-pack scenario: the march's net is at least 1.0, and it ranks above
  `catch_breath`, `guard` and `wait`.

## 2. The fix

- [x] 2.1 `src/fights/engine/ai.py` `_walker_goal()`: the floor on the net (decision 1), and the docstrings of it and
  `advance()`.
- [x] 2.2 `uv run pytest tests/test_ai*.py tests/test_stall.py tests/test_terrain.py` green.

## 3. AI change bookkeeping

- [x] 3.1 Refreeze `tests/frozen_ai.json` in the behaviour commit, and record the scenes that moved in the design.
- [x] 3.2 Rerun the roster ratings and record them against the ones before.

## 4. Docs and checks

- [x] 4.1 `docs/dev/ai.md`: the march's floor is net of its exposure and terrain.
- [x] 4.2 `uv run pytest -n auto` green; `uv run ruff format --check .` and `uv run ruff check .` clean;
  `uv run pyscn analyze src` grade B or better.
