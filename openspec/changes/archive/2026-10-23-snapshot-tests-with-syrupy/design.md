## Context

- `tests/test_frozen_ai.py`: `now = json.loads(json.dumps(bench_grid.frozen_cases()))`, then `now["suggest"] ==
  frozen["suggest"]` and `now["duels"] == frozen["duels"]`. `bench_grid.py --freeze` writes `tests/frozen_ai.json`.
  `bench_data.py` sets `FIGHTS_DATA` to the fixtures, which the reference was frozen on.
- `tests/test_viewport.py`: `draw_arena(window, tileset)` returns `{"plain", "spans"}`; two tests compare five
  drawings with `tests/frozen_arena_map.json` (the drawing from before windows and tiles: it must never change).
- The rule "a change to the AI's decisions refreezes frozen_ai.json with `bench_grid.py --freeze`" is in `CLAUDE.md`,
  `openspec/config.yaml`, the fight-ai spec and the docs.

## Goals / Non-Goals

**Goals:** one snapshot mechanism; readable diffs; the same reference data (no change of content); the rules naming
the new command.

**Non-Goals:** turning exact-string tests into snapshots (narration and summaries stay explicit asserts: their
expected text is the spec); TUI screenshot snapshots (pytest-textual-snapshot) for now.

## Decisions

- **JSON extension, one file per assertion.** `snapshot.use_extension(JSONSnapshotExtension)` writes one `.json` per
  assertion under `tests/__snapshots__/<test file>/`: readable and diffable in PRs, like today's files. The AI
  reference is split into two assertions (`suggest`, `duels`) so a failure says which; values go through
  `json.loads(json.dumps(...))` first, as now (tuples become lists).
- **Same content.** The snapshots are first written with `--snapshot-update` from the current code, then a throwaway
  script checks they load to the same data as the old JSON files; only then are the old files deleted. If they
  differ, stop: something already drifted.
- **The arena drawing is one snapshot.** All five drawings of the two viewport tests must equal the same frozen
  value: snapshot the plain drawing once (`draw_arena() == snapshot`), and compare the other four with `draw_arena()`
  (with a window, the ascii tileset by name and as a loaded set), so they still prove "as before windows and tiles".
- **Refreezing.** `uv run pytest tests/test_frozen_ai.py --snapshot-update`, never a whole-suite update and never under
  `-n` (syrupy's unused-snapshot cleanup is only safe for the files collected). `bench_grid.py --freeze` prints that
  command and exits non-zero, so old habits get pointed the right way; `frozen_cases()` stays in `bench_grid.py`.
- **Unused snapshots:** syrupy's default (reported, not a failure).

## Risks / Trade-offs

- [`--snapshot-update` on a partial run deletes snapshots of tests not collected] → documented as "only the test file
  that changed"; the implementer confirms once that an update of one file leaves the other's snapshot alone.
- [xdist and syrupy] → comparisons are read-only and safe in parallel; updates run without `-n`.
- [A careless `--snapshot-update` accepts an AI change silently] → the same risk as `--freeze` today; the rule (say it
  in the PR, rerun the ratings) is unchanged.

## Open Questions

None.

## What changed in practice

- A third test read `tests/frozen_arena_map.json`: `test_viewport.py`'s
  `TestOverlays.test_off_by_default_the_frozen_drawing_holds` (`draw_arena() == frozen`). Its drawing is exactly the
  one the snapshot test pins (`draw_arena()` with no overlay), so it now compares `draw_arena()` with
  `draw_arena(tileset="ascii")` and keeps its `marks={}` and `overlay_for` checks; the snapshot stays one file.
- The snapshot fixture is local to each test file (`snapshot_json` in `test_frozen_ai.py`, `use_extension` inline in
  `test_viewport.py`), not in `conftest.py`, to keep the shared file untouched.
- `bench_grid.py --freeze` exits 2 after printing `FREEZE_CMD`.
- `tests/select.py` never routed the two JSON files, so it routes nothing for `tests/__snapshots__/` either.
- Checked: the three snapshots load to the same data as the old files; `--snapshot-update` on `test_frozen_ai.py`
  left `test_viewport.py`'s snapshot byte for byte (and the reverse); an edited snapshot fails with a diff.
- The live specs outside this change's deltas that named the old files (`dev-tooling`, `test-suite`'s "Changing what
  a fighter holds") now name the snapshots.
