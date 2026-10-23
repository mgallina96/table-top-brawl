## 1. Setup

- [x] 1.1 `uv add --dev syrupy`

## 2. The AI reference

- [x] 2.1 `tests/test_frozen_ai.py`: two assertions (`suggest`, `duels`) against JSON snapshots
  (`snapshot.use_extension(JSONSnapshotExtension)`), values through `json.loads(json.dumps(...))`
- [x] 2.2 Write the snapshots with `uv run pytest tests/test_frozen_ai.py --snapshot-update`; a throwaway script in
  `.scratch/` checks they load to the same data as `tests/frozen_ai.json` (stop if not); then delete
  `tests/frozen_ai.json`
- [x] 2.3 `tests/bench_grid.py`: `--freeze` prints the new command and exits non-zero; `FROZEN` removed;
  `frozen_cases()` kept; docstrings in `bench_grid.py`, `bench_data.py`, `test_frozen_ai.py`, `test_ai_speed.py`
  updated

## 3. The arena drawing

- [x] 3.1 `tests/test_viewport.py`: `draw_arena() == snapshot` (JSON extension); the other four drawings compare with
  `draw_arena()`; check once that the snapshot loads to `tests/frozen_arena_map.json`'s data; delete the file
- [x] 3.2 Confirm that `--snapshot-update` on one test file leaves the other file's snapshot untouched

## 4. Rules and docs

- [x] 4.1 Replace `bench_grid.py --freeze` / `frozen_ai.json` / `frozen_arena_map.json` with the snapshot wording in
  `CLAUDE.md`, `openspec/config.yaml`, `.claude/agents/change-implementer.md` (if named), `docs/dev/testing.md`,
  `docs/dev/ai.md`, and the live specs other than those in this change's deltas (search the repo; archived changes
  stay as they are)
- [x] 4.2 `tests/select.py`: route `tests/__snapshots__/` like the files it replaces, if those were routed;
  `tests/test_select.py` passes
- [x] 4.3 `docs/dev/testing.md`: snapshot tests use syrupy; update one file at a time, never the whole suite, never
  under `-n`

## 5. Check

- [x] 5.1 Change one frozen value locally and see the diff on failure; revert
- [x] 5.2 `uv run python tests/select.py --run`; ruff clean
