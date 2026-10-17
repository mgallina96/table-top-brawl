## Why

The Textual tests (`tests/test_editor.py`, `tests/test_fight.py`) fail now and then under `uv run pytest -n auto` on a
loaded machine, and pass alone and in CI. The failing test is a different one in each run. Seen so far:

- editor: `test_sheet_edit_and_save_when_fresh`, `test_speed_left_to_the_formula`, `test_move_and_push_fields`,
  `test_map_warnings_dont_block_and_the_engine_sees_the_save`, `test_sheet_json_has_no_status`;
- fight screen: `TestTwoColumns::test_the_arena_centred`.

They share one pattern: change something, `await pilot.pause()` once (or a fixed `pause(0.2)`), then assert.

- **Why that's fragile:** setting an `Input`'s or a `Select`'s value posts a `Changed` message. The handler that
  updates the record or the lint panel runs when that message is processed. Some updates are deferred again
  (`call_after_refresh`, `call_later`): the editor's start-up tree cursor, `fit_map()`, `fit_resized()`, the
  debounced lint.
- **What goes wrong:** one pause usually covers it. Under load it sometimes doesn't, and the assertion sees the state
  before the update.
- **The existing helpers have the same limit:** `until()` in `test_editor.py` gives up after 20 × 25 ms, and
  `relaid()` in `test_fight.py` is three bare pauses. Both are bounded by a count, not by what they wait for.

A flaky suite costs a rerun every time and teaches everyone to ignore red runs.

## What Changes

- **Shared helpers, time-bounded and condition-based**, in a new `tests/tui.py`:
  - `await until(pilot, cond, timeout=5.0)` pauses until `cond()` holds. It fails with a message naming what was
    awaited.
  - `await settled(pilot)` pauses until the app has no pending messages, timers or `call_later` callbacks for two
    pauses in a row.
  - `start(app, pilot)` waits for the app's own "ready" signal instead of `pause(0.2)`.
- **Ready signals in the apps:** `EditorApp.ready` turns true once the start-up cursor has landed. `FightApp.ready`
  turns true once `start()` has run and the first `fit_map()` / `fit_log()` were applied. They are plain attributes
  and change no behaviour.
- **Tests rewritten to wait for what they assert:** every "change, pause, assert" is either `await until(pilot,
  lambda: <the assertion>)` or `await settled(pilot)` before the assertion. `relaid()` becomes `settled()`. The old
  `until()` in `test_editor.py` and `settle()` in `test_fight.py` become the shared one.
- **A stress run to find the rest:** `tests/stress.sh` (offline, not in CI) runs the TUI test files 10 times with
  `-n 16` on 8 cores and lists every test that failed at least once. The change is done when it lists none.
- **A convention in CLAUDE.md:** a TUI test never asserts right after a bare `pause()`. It awaits the condition.

## Capabilities

### New Capabilities

- `test-suite`: how the TUI tests wait, the ready signals, and the stress run.

### Modified Capabilities

None. The ready attributes don't change what either app does.

## Impact

- New `tests/tui.py`, `tests/stress.sh`.
- `tests/test_editor.py`, `tests/test_fight.py`, and the other files that drive `FightApp`: `test_compel.py`,
  `test_yield.py`, `test_summary.py`, `test_creatures.py`, `test_scramble.py`.
- `editor.py`, `fight.py`: one `ready` attribute each.
- CLAUDE.md: the tests paragraph.
- No change to behaviour, data or the AI. Suite time should stay about the same: a condition wait returns as soon as
  it holds.
