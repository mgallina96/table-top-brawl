## Why

The fight screen's AI only suggests (`i`): every turn still needs a person to press Act. Marking some fighters as
AI-played, so their turns play themselves while the user plays the rest, is the next step towards AI characters in
scenes.

## What Changes

- A per-fight set of auto fighters (`FightApp.auto`, by name), toggled with a key for the fighter whose turn it is, in
  the sides screen (a third column), and with `--auto NAME` (repeatable) on the command line.
- The set is saved with the other per-fight settings (`auto` in `fight.settings`), so `--resume` brings it back.
- An auto fighter's turn plays itself: the AI suggestion is picked (as `i` does), logged with its reason, and acted
  after a short delay so the log can be followed.
- Pause (`p`) and single step (`.`) keys for auto-play.
- Stop conditions: the fight ends as today; auto-play also pauses when only auto fighters on one side are left, when a
  suggestion is blocked, and after a cap of consecutive auto turns.
- `[AI]` next to auto fighters in the status table.
- No sheet field for now (an `"ai": true` default is left as an open question).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-screen`: adds AI-played fighters (auto turns), their controls (toggle, pause, step, `--auto`), stop conditions,
  how they show in the status table and log, and `auto` in the saved fight settings.

## Impact

- `fight.py`: `FightApp` (`auto`, `begin_turn()`, a timer-driven auto turn, new bindings, `refresh_status()`,
  `settings()` / `load_settings()`), `SidesScreen` (auto column), `main()` (`--auto`).
- `ai.py`: no change (uses `suggest()` / `explain()` as they are).
- Tests: `tests/test_fight.py` (auto turns, pause/step, cap, settings round trip).
- Docs: `CLAUDE.md` (the fight loop paragraph, the saved settings, the AI "In the fight screen" bullet), `README.md` (AI
  suggestions paragraph).
