## Why

Two tests compare against hand-made snapshots: `tests/test_frozen_ai.py` against `tests/frozen_ai.json` (refrozen by
`uv run python tests/bench_grid.py --freeze`) and `tests/test_viewport.py` against `tests/frozen_arena_map.json` (no
command to refreeze it). Each has its own write path, a failure prints two large dicts that differ somewhere, and a
new snapshot test would need a third mechanism. syrupy gives one standard way: `assert value == snapshot`, a
readable diff on failure, and `--snapshot-update` to accept an intended change.

## What Changes

- Add `syrupy` as a dev dependency.
- `tests/test_frozen_ai.py` compares `bench_grid.frozen_cases()` with JSON snapshots (syrupy's JSON extension, so the
  files stay readable JSON) under `tests/__snapshots__/`; `tests/frozen_ai.json` is replaced, with the same content.
- `tests/test_viewport.py`'s arena drawing compares with a JSON snapshot; `tests/frozen_arena_map.json` is replaced,
  with the same content.
- **BREAKING (workflow)**: refreezing the AI reference becomes `uv run pytest tests/test_frozen_ai.py
  --snapshot-update`; `bench_grid.py --freeze` only prints that command. The house rules (`CLAUDE.md`,
  `openspec/config.yaml`, the change-implementer agent if it names it) and the specs say the new command.
- New snapshot-style tests use syrupy from now on (`docs/dev/testing.md`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-ai`: "AI changes are tracked by a frozen reference": the reference is a syrupy snapshot, refrozen with
  `--snapshot-update`.
- `fight-screen`: the frozen arena drawing scenario names the snapshot instead of `tests/frozen_arena_map.json`.
- `test-suite`: snapshot tests use syrupy, and a snapshot is updated only on purpose, for the test file that changed.

## Impact

- `pyproject.toml` / `uv.lock`, `tests/test_frozen_ai.py`, `tests/test_viewport.py`, `tests/bench_grid.py`
  (`--freeze`, `FROZEN`), docstrings in `tests/bench_data.py` and `tests/test_ai_speed.py`, `tests/select.py` if it
  routes `frozen_ai.json`, `tests/__snapshots__/` (new), the two JSON files removed.
- Docs and rules: `CLAUDE.md`, `openspec/config.yaml`, `docs/dev/testing.md`, `docs/dev/ai.md`, the agent file.
- No engine or app change: the AI's choices and the drawing are unchanged (the snapshots hold the same data).
