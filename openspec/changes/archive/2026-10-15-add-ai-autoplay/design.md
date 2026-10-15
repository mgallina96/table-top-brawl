## Context

`FightApp.action_ai_suggest()` already selects the best move from `ai.suggest()` (target, action, the object to pick up,
the compel target) and focuses Act, without playing it. A real turn is `FightApp.do_action(dry=False)`: it validates
through `check()`, resolves, saves, logs, advances the turn and calls `begin_turn()`, which skips fighters who can't
act (`upkeep()`) and restores remembered picks.

Per-fight settings are saved since the fight-settings work: `FightApp.settings()` returns
`{sheets, sides, lethal, env}`, `save_settings()` writes `fight.settings` in the fight's folder when it changed, and
`--resume DIR` reads it back through `load_settings()`. `ai.options()` now offers one pick-up per kind of object on the
ground, and `action_ai_suggest()` highlights the very pool object the suggestion chose, so `chosen_object()` returns
it. (The original note's worry that `ai.options()` always uses `R.POOL[0]` is out of date.)

## Goals / Non-Goals

**Goals:**

- Turns of fighters marked auto play without input, visibly and at a followable pace.
- The user can pause, step, and take a fighter back at any time.
- A resumed fight keeps who is auto.
- No endless loops.

**Non-Goals:**

- A sheet-level default (`"ai": true`); left open.
- Different AI behaviour per fighter (that is the `add-ai-personalities` change).
- Using this loop in `rating.py` (its duels have their own loop).

## Decisions

1. **Reuse the suggestion path, then `do_action(dry=False)`.** An auto turn calls `action_ai_suggest()` (which sets
   target, action, object highlight and compel target exactly like `i`) and then acts through the normal `do_action`.
   Rationale: one code path for user and AI turns, with the same checks, saving, logging, summaries and settings writes.
   Alternative considered: calling `R.resolve()` directly with the suggestion; rejected because it would duplicate
   saving, cleanup, flee handling and logging.

2. **Delay with `set_timer(DELAY, ...)`, guarded.** `DELAY` about 0.8 s (a module constant, monkeypatched in tests). The
   callback checks that the app is running, the fight isn't over, auto-play isn't paused, and it is still the same
   turn (`turn_no` captured when scheduled) before acting. Rationale: a person can follow the log; stale timers after a
   pause, a roster change or quitting do nothing. Alternative: a worker loop; rejected, Textual timers are simpler and
   run on the UI thread.

3. **Controls.** Toggle the actor's auto flag with `A` (shift+a; `a` already focuses the actions list), pause/resume
   with `p`, step with `.` (plays one auto turn even while paused). The sides screen gets a third column (a checkbox per
   fighter). `--auto NAME` is repeatable and validated like `--side` (an unknown name is an error).

4. **Saved with the settings.** `settings()` gains `auto` (a sorted list of names); `load_settings()` returns it (empty
   when absent, so older files still load); `--resume` restores it and `--auto` flags given too are added. Unknown names
   in the file are ignored, as for sides.

5. **Stop conditions.** Besides `finish()`: pause auto-play (with a log line saying why) when every fighter still able
   to act is auto and they are all on one side (`ai.allied()` with the fight's sides); when `check()` blocks the
   suggested move or `suggest()` returns nothing; and after `AUTO_CAP` (200) consecutive auto turns without a user turn
   in between. Rationale: a paused fight is recoverable, a loop is not.

6. **Visibility.** `[AI]` after the name in the status table; before each auto act the AI's line (`ai.explain(best)`) is
   logged dimmed, so the transcript shows why each move was made.

## Risks / Trade-offs

- [Two auto fighters finish a fight in seconds] → the delay, plus pause and step.
- [A timer fires after the turn changed or the app quit] → the guard in Decision 2 (as `editor.compute_stats` guards
  with `is_running`).
- [A blocked suggestion loops] → pause auto-play and log it instead of retrying.
- ["choose" compulsions need a compel target] → `action_ai_suggest()` already sets `compel_name`.
- [Pick-ups need the pool highlight to match] → `action_ai_suggest()` highlights the chosen object by identity; a test
  covers an auto pick-up.
- [Tests are timing-sensitive] → monkeypatch `DELAY` to ~0 and wait with a bounded `pilot.pause()` loop (like `until()`
  in `tests/test_editor.py`).

## Open Questions

- Should a sheet be able to default to auto (`"ai": true`, validated in the schema and editable in the editor and
  builder)? Not needed for a first version.
