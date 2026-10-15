## 1. State and settings

- [ ] 1.1 Add `FightApp.auto: set[str]`, `auto_paused`, a consecutive-auto-turn counter, and module constants `DELAY`
  and `AUTO_CAP`
- [ ] 1.2 Add `auto` (sorted list) to `FightApp.settings()`; make `load_settings()` return it (default empty)
- [ ] 1.3 `main()`: `--auto NAME` (repeatable, unknown names are an error); with `--resume`, start from the saved list
  and add the flags; pass `auto` to `FightApp`

## 2. Playing auto turns

- [ ] 2.1 At the end of `begin_turn()`, if the actor is auto and not paused: call `action_ai_suggest()`, log
  `ai.explain(best)` dimmed, and schedule `set_timer(DELAY, ...)` capturing `turn_no`
- [ ] 2.2 Timer callback: return unless running, not over, not paused and still the same `turn_no`; then
  `do_action(dry=False)`
- [ ] 2.3 Pause with a log line when the suggestion is blocked by `check()` or there is no legal move
- [ ] 2.4 Pause when every fighter able to act is auto and all are allies (`ai.allied` with `self.sides`)
- [ ] 2.5 Count consecutive auto turns (reset on a user turn); pause at `AUTO_CAP`

## 3. Controls and visibility

- [ ] 3.1 Bindings: `A` toggles the actor's auto flag, `p` pauses/resumes, `.` plays one auto turn (also while paused)
- [ ] 3.2 `SidesScreen`: a checkbox column per fighter for auto; changes are saved with the settings on close
- [ ] 3.3 `refresh_status()`: show `[AI]` after auto fighters' names

## 4. Tests (`tests/test_fight.py`, `DELAY` monkeypatched to ~0)

- [ ] 4.1 Two fighters, one auto: after the user acts, the auto fighter's turn plays without input
- [ ] 4.2 Pause stops auto-play; step plays exactly one turn and stays paused
- [ ] 4.3 Two auto enemies fight to the end within `AUTO_CAP` turns
- [ ] 4.4 An auto fighter whose only move is "wait" doesn't loop forever (pauses at the cap)
- [ ] 4.5 An auto pick-up takes the object the suggestion chose
- [ ] 4.6 `--auto` sets the flag; an unknown name is an error; `--resume` restores `auto`, and an older settings file
  loads with none
- [ ] 4.7 A stale timer (paused, or the turn changed) plays nothing

## 5. Docs

- [ ] 5.1 `CLAUDE.md`: auto fighters in the fight loop paragraph, `auto` in the saved settings, the keys in the AI "In
  the fight screen" bullet
- [ ] 5.2 `README.md`: a sentence on auto fighters next to AI suggestions
