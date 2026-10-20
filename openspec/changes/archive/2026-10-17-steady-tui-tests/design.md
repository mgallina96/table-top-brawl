## Context

- **The apps under test:** Textual 8.2.8. Tests run each app with `App.run_test()` inside `asyncio.run()`, with no
  pytest-asyncio. `drive()` (editor) starts with `pilot.pause(0.2)` "to let the start-up cursor land", and
  `run_app()` (fight) starts with one `pilot.pause()`.
- **How much waiting there is:** about 300 bare `await pilot.pause()` calls in `test_editor.py` and `test_fight.py`,
  7 timed pauses, and 14 `relaid()` calls.
- **Deferred work** the tests depend on:
  - editor: `tree.call_after_refresh(move)` for the start-up cursor; `call_after_refresh(self.refit)` for the
    painter; the 0.2 s map lint and the 0.3 s stats debounces (the tests already wait for workers through
    `stats()`);
  - fight: `on_resize()` → `call_later(fit_resized)`; `move_details()` removing and mounting the details box;
    `fit_map()`, `fit_log()`.
- **What `pilot.pause()` does:** with no delay it waits for the screen's pending messages once. A handler that posts
  more messages, or defers with `call_after_refresh`, needs another round. Under load the refresh it waits for may not
  have happened yet.

## Goals / Non-Goals

**Goals:**
- No intermittent failures under `-n auto` on a loaded machine.
- The tests say what they wait for.

**Non-Goals:**
- Speeding the suite up.
- Changing how the apps defer work.
- Retrying failed tests (`pytest-rerunfailures`): it hides real races instead of removing them.

## Decisions

### 1. Wait for conditions, bounded by time

`tests/tui.py`:

```python
async def until(pilot, cond, timeout=5.0, what=None):
    """Pause until cond() holds; fail after `timeout` seconds naming `what` (else the condition's source line)."""


async def settled(pilot, timeout=5.0):
    """Pause until two pauses in a row change nothing pending: no queued messages on the app and its screens, no
    `call_later` / `call_after_refresh` callbacks, no running workers; fail after `timeout`."""
```

- **Why a time bound:** a count of tries (today's `until()`: 20 × 25 ms) is too short when the machine is loaded, and
  needlessly long when it isn't.
- **Why 5 s:** far above a normal settle, which takes milliseconds, and still a quick failure for a real bug.
- **`until()` is the default**, because it says what the test needs. `settled()` is for "after this, everything has
  happened" places, such as before reading a whole rendered pane.
- **How `settled()` knows nothing is pending:** it reads Textual's public state where there is one (`app.workers`,
  the message queues' `qsize()`). The deferred-callback queue is private, so it falls back to two consecutive pauses
  with an `asyncio.sleep(0)` between them. It's verified in the stress run, not by argument.

### 2. Ready signals

`EditorApp.ready` (False → True at the end of the start-up `move()` callback) and `FightApp.ready` (True after
`start()`'s first `fit_map()` / `fit_log()`, or after the map picker's `picked()` → `start()` when one is shown).
`drive()` and `run_app()` then do `await until(pilot, lambda: app.ready, what="app ready")` instead of a fixed pause.
They are plain attributes, never read by the apps.

### 3. Rewrite rule

- **A change followed by an assertion** becomes `await until(pilot, lambda: <assertion>)`. Where the assertion
  isn't a single expression, the test first waits for the key fact (`o.record()["speed"] == 6`), then asserts the
  rest.
- **`relaid()`** becomes `settled()`.
- **Bare `pause()` calls** that only let a keypress land, with no assertion after them, stay.
- The six known tests come first, then the rest of the TUI files.

### 4. The stress run

`tests/stress.sh [N=10]`: `for i in 1..N: uv run pytest -n 16 -q tests/test_editor.py tests/test_fight.py
tests/test_compel.py tests/test_yield.py tests/test_summary.py tests/test_creatures.py tests/test_scramble.py`. It
collects the failing node ids into a sorted count. `-n 16` on 8 cores is the load that showed the flakes. It's offline
and isn't wired into CI, since it takes minutes.

## Risks / Trade-offs

- **A wrong condition can pass too early**, before a later update overwrites the value. → Wait for the final fact
  being asserted, not an intermediate one. Where a value passes through stages, use `settled()`.
- **`settled()` relies on Textual details** that may change on an upgrade. → Kept in one function, so an upgrade
  touches one place; the stress run catches a regression.
- **The suite could get slower** if conditions are slow to turn true. A condition wait returns as soon as it holds,
  so it should be no slower than today's fixed pauses, and the 0.2 s start-up pause is gone.

## Results

### Before

`tests/stress.sh 10` on main (b8d531e), 8 cores, 16 workers; the machine was also running other work (load average
around 14 during runs 4-10), so the runs took 52-118 s instead of about 50 s. 15 failures in 10 runs, 9 of 10 runs
with at least one, 11 tests:

| count | test |
|---|---|
| 3 | `test_editor.py::test_creature_edit_and_save` |
| 2 | `test_fight.py::TestTwoColumns::test_the_arena_centred` |
| 2 | `test_editor.py::test_new_creature_action` |
| 1 | `test_editor.py::test_speed_left_to_the_formula` |
| 1 | `test_editor.py::test_sheet_edit_and_save_when_fresh` |
| 1 | `test_editor.py::test_save_refused_on_errors` |
| 1 | `test_editor.py::test_rename_updates_the_matchup_lists` |
| 1 | `test_editor.py::test_positional_fields_in_the_editor` |
| 1 | `test_editor.py::test_move_and_push_fields` |
| 1 | `test_editor.py::test_browsing_every_action_changes_nothing` |
| 1 | `test_editor.py::test_an_unsaved_map_tag_silences_the_action_lint` |

### After

`tests/stress.sh 10` on this branch (`tests/test_tui.py` added to the files): **no failures**, 473 passed in each of
the 10 runs, 88-114 s per run. The load average was 20-22 the whole time, higher than during the baseline, because
another change's benchmarks were running.

Suite time under `uv run pytest -n auto`: the machine was never idle, so these numbers only bound it. Run back to
back: branch 175 s (load 16), main 294 s (load 13, rising), branch 477 s (load 55). Earlier, one pair: main 169 s,
branch 198 s. Not enough to measure a difference, only that it is no great slowdown. The extra cost per wait is a
second pause (`settled()` needs two quiet ones), and the fixed 0.2 s start-up pause and the 0.5 s stats pause are gone.

Deviations from the plan:
- `tui.press(pilot, *keys)` / `tui.click(pilot, ...)`: the pilot's, then `settled()`. A keypress is a change too,
  and most tests assert right after one.
- `settled(..., workers=False)` and `start(..., workers=False, screen=...)`: the auto-play tests look at the app
  while the AI's worker thinks, and a FightApp with a map catalog stops on its picker before `ready`. A fight whose
  AI plays every side is never settled (`TestAutoplay.run(still=False)` waits for `ready` only).
- `settled()` returns once the app is exiting: it never lays out again.
- `stats()` in `test_editor.py` waits for the figures of the latest edit (`app.gen`, recorded by wrapping the app's
  `show_stats` in the test), not for "no workers": `settled()` already waits for the stats worker.

