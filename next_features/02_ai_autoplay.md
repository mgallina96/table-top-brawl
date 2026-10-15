# 2. AI plays a fighter on its own (auto turns)

## Why

The next step after `i` (suggest only): mark some fighters as AI-controlled so their turns play themselves,
while the user keeps playing the others. This is the "slowly introduce AI characters" path.

## Current state

- `FightApp.action_ai_suggest()` selects the best move from `ai.suggest()` (target, action, object, compel
  target) and focuses Act. Nothing plays until the user confirms.
- A turn is played by `FightApp.do_action(dry=False)` (Act). It saves, cleans up, logs, advances `self.turn` and
  calls `begin_turn()`.
- `begin_turn()` skips fighters who can't act (`upkeep`), restores remembered picks and focuses the actions list.

## Approach

1. **Per-fight flag.** `FightApp.auto: set[str]` of fighter names.
   - Toggle with a key (e.g. `A`, shift+a) for the fighter whose turn it is, and in `SidesScreen` as a third
     column.
   - `--auto NAME` (repeatable) on the command line.
   - Save it with the other per-fight settings: add `auto` (a sorted list) to `FightApp.settings()` and
     `load_settings()`, so `--resume` brings it back.
   - Optional sheet default `"ai": true`, if wanted. Then also add it to `resolve.load` validation, the
     editor forms and the builder, like `side`.
2. **Playing an auto turn.** At the end of `begin_turn()`, if the actor is in `auto`:
   - call `action_ai_suggest()`,
   - then `self.set_timer(DELAY, lambda: self.do_action(dry=False))`, with a delay of about 0.6–1 s so a person
     can follow the log,
   - guard the timer callback: the fight may have ended, the turn changed, or the user paused in between.
3. **Pause and step.** A key that pauses auto-play (`p`) and one that plays a single auto turn (`.`). Without
   these, two auto fighters play the whole fight in seconds.
4. **Stop conditions.**
   - `finish()` already ends the fight.
   - Also stop when only auto fighters are left and they're all on one side: nothing left to fight.
   - Cap consecutive auto turns (e.g. 200) to avoid an endless loop when all moves are "wait".
5. **Visibility.** Show `[AI]` next to auto fighters in the status table (`refresh_status`). Log the AI's line
   (`ai.explain`) before the action, dimmed, so the transcript shows why.

## Pitfalls

- A pick-up needs a pool object: `ai.options()` uses `R.POOL[0]`. Make sure the pool highlight matches.
  `action_ai_suggest` does it for the suggestion; `do_action` reads `chosen_object()`.
- "choose" compulsions need `compel_name`; `action_ai_suggest` sets it.
- `do_action` returns early when `check()` blocks. That shouldn't happen after a suggestion, but log it and pause
  auto-play instead of looping.
- Timer callbacks after the app exits: guard with `self.is_running`, as `editor.compute_stats` does.
- Tests: `RecordingApp` / `drive()` in `tests/test_fight.py`. Use a tiny delay (monkeypatch `DELAY`) and
  `pilot.pause()` in a loop, like `until()` in `tests/test_editor.py`.

## Tests

- Two fighters, one auto: after the human acts, the auto fighter's turn plays without input.
- Pause stops it; step plays exactly one turn.
- Two auto fighters fight to the end; turns stay under the cap.
- An auto fighter whose suggestion is "wait" doesn't loop forever.
