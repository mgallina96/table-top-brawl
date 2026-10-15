## Why

The pause between an AI-played fighter's pick showing and it being played is the constant `fight.DELAY` (0.8 s): the
only way to change it is to edit `fight.py`. A long AI-vs-AI brawl is slow to watch at that pace, while a scene the
user wants to follow move by move needs it slower. The speed should be set per fight, from the command line and while
the fight runs.

## What Changes

- `--delay SECONDS` on `fight.py`: the auto-play delay for this fight (a number ≥ 0; default 0.8). 0 means as fast as
  the screen can go.
- Keys to change it during the fight: `+` faster, `-` slower, stepping through a fixed ladder of delays; each change is
  logged and shown in a notification.
- The current delay shows in the screen (the footer or the sub-title) while any fighter is AI-played.
- The delay is saved with the per-fight settings (`delay` in `fight.settings`), so `--resume` keeps it; `--delay` given
  too wins. A settings file without it loads with the default.
- A change takes effect from the next scheduled auto turn (one already scheduled plays at the old pace).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-screen`: auto turns play after a per-fight delay that the user sets with `--delay` and changes with keys
  during the fight; the delay is saved in the fight settings and restored by `--resume`.

## Impact

- `fight.py`: `FightApp` (a per-fight `delay` used by `start_auto()` instead of the `DELAY` constant, which becomes the
  default; two bindings; `settings()` / `load_settings()`), `main()` (`--delay`, resume).
- Tests: `tests/test_fight.py` (keys change the delay within the ladder, `--delay` validation, settings round trip and
  older files). Existing auto-play tests that monkeypatch `DELAY` keep working through the default.
- Docs: `CLAUDE.md` (the auto-play bullet and the saved settings), `README.md` (the auto-play sentence).
