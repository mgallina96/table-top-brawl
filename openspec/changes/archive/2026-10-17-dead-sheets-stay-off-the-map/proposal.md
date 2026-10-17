## Why

A dead fighter has no cell (`bury()` takes them off the map; since `show-the-dead` it records `died_at`, where the
body is drawn). But every place that asks "who isn't placed?" only looks at `position`, so a dead sheet counts as
unplaced:

- **The fight screen:** a dead sheet passed at the start (a fight resumed after a death, or a dead sheet given with
  the others) is put on the placement screen and then auto-placed on a free cell, as if alive: the body moves to a
  new cell and blocks it.
- **The CLI:** after a death, `act` and `options` refuse any scene that still lists the dead sheet (`--with`) with
  `{"error": "not placed", "names": ["Dario"]}`, and the only way out, `place`, would put the corpse back on the map.
- **The engine:** `place()` and the setup helper `set_range()` accept a dead fighter and give them a cell.

## What Changes

- The dead never count as unplaced: the fight screen's start (placement screen, auto-placement, the "On <map>:" log
  line), the CLI's `act`/`options` check, and `drop_misfits()` leave them out. A dead sheet with a `died_at` that
  fits the map is drawn as a body there, as `show-the-dead` already does; one without (or after the map picker
  cleared it) is simply not on the map.
- `place_problem()` refuses the dead: "<name> is dead", so `place()`, the CLI's `place`, `--place NAME=X,Y` and the
  placement screen can't put a body back on a cell. `set_range()` raises the same reason when either fighter is dead.
- The rest is unchanged: the dead still get no turns, can't join (joiners must be standing) and are not targets.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: positions (the dead can't be placed).
- `fight-screen`: placing fighters (the dead are not placed).
- `resolve-cli`: `place` refuses the dead; `act`/`options` don't ask for the dead to be placed.

## Impact

- `resolve.py`: `place_problem()`, `set_range()`, `cmd_act()` / `cmd_options()` unplaced check.
- `fight.py`: `start()` (the `unplaced` list), `after_placement()`, `drop_misfits()`, `--place` in `main()`.
- Tests: `tests/test_grid.py`, `tests/test_cli.py`, `tests/test_fight.py`. No AI, rating or narration change.
