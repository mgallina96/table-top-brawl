## 1. Baseline

- [ ] 1.1 `tests/stress.sh [N]` (16 workers, the TUI test files, failure counts or "no failures")
- [ ] 1.2 Run it on main (N=10) and record the failing tests and counts in design.md ("Before")

## 2. Helpers and ready signals

- [ ] 2.1 `tests/tui.py`: `until(pilot, cond, timeout=5.0, what=None)` and `settled(pilot, timeout=5.0)`; tests for
  both (a condition that turns true after a deferred callback; a timeout names `what`)
- [ ] 2.2 `EditorApp.ready` (set by the start-up cursor callback) and `FightApp.ready` (after `start()`'s first
  `fit_map()` / `fit_log()`, also after the map picker); `drive()` and `run_app()` wait for it instead of a fixed
  pause

## 3. Rewrite

- [ ] 3.1 The known flaky tests first: `test_sheet_edit_and_save_when_fresh`, `test_speed_left_to_the_formula`,
  `test_move_and_push_fields`, `test_map_warnings_dont_block_and_the_engine_sees_the_save`,
  `test_sheet_json_has_no_status`, `TestTwoColumns::test_the_arena_centred`
- [ ] 3.2 Every other "change, pause, assert" in `test_editor.py` and `test_fight.py` waits for its condition;
  `relaid()` becomes `settled()`; the local `until()` / `settle()` become the shared ones
- [ ] 3.3 The other files that drive `FightApp` (`test_compel.py`, `test_yield.py`, `test_summary.py`,
  `test_creatures.py`, `test_scramble.py`)
- [ ] 3.4 Whatever 1.2 listed beyond these

## 4. Verify and docs

- [ ] 4.1 `tests/stress.sh` (N=10) prints "no failures"; record it in design.md ("After"), with the suite's time
  under `-n auto` before and after
- [ ] 4.2 `uv run pytest -n auto` green
- [ ] 4.3 CLAUDE.md tests paragraph: `tests/tui.py` (`until`, `settled`), the apps' `ready`, never assert after a
  bare pause, `tests/stress.sh`; the change-implementer agent note is the author's to update
