# 1. Save per-fight settings (sides, lethality, later auto)

## Why

The sides screen (`g`) and `--side` / `--lethality` set this fight's sides and lethality in `FightApp.sides`
and `FightApp.lethal`, but they live only in memory. Resuming a fight (passing the same sheets again) starts
from the sheets' defaults; only the log records what was set. Auto-play (feature 2) will add a third per-fight
setting.

## Current state

- `FightApp.__init__(..., sides, lethal)`. `main()` parses `--side NAME=SIDE` / `--lethality NAME=LEVEL`.
- `SidesScreen` writes straight into `app.sides` / `app.lethal`; `FightApp.after_sides()` logs them.
- Every fight has a folder `logs/<stamp>/` (`FightApp.creature_dir`), today used only for spawned creatures'
  sheets (created when the first creature spawns). The log file is `logs/<stamp>.txt`.
- `ai.side_of()` / `ai.lethality_of()` read the override dicts first, by fighter name.

## Approach

1. Write `logs/<stamp>/fight.json` = `{"sides": {...}, "lethal": {...}, "auto": [...]}` whenever these change:
   in `after_sides()`, at mount if CLI flags were given, and from the auto toggle.
   - Create the folder if needed. `--no-log` still has a `creature_dir`, so keep writing there.
2. Add `--resume DIR` to `fight.py`:
   - load every `*.json` sheet in `DIR` (spawned creatures),
   - plus the sheets listed in `fight.json` (store their absolute paths there too: `"sheets": [...]`),
   - read the overrides,
   - reuse `DIR` as `creature_dir` so new spawns go to the same place.

   Command-line flags given with `--resume` override what was loaded.
3. Keep names as keys, like everywhere else. A fighter who left and rejoins keeps their entry.

## Pitfalls

- A fighter renamed in the editor between sessions no longer matches; ignore unknown names quietly.
- `fight.json` must not be picked up as a sheet: the roster scans the fight folder for `*.json`
  (`FightApp.roster_dirs()`, `RosterScreen.candidates()`). Either name it `fight.settings` or skip it in
  those scans (and in `--resume`).
- Don't write when nothing changed. Use an atomic write (tempfile + `os.replace`), like `R.save`.

## Tests (`tests/test_fight.py`)

- Changing sides in `SidesScreen` writes the file.
- `--resume` restores `sides` / `lethal` and the spawned creatures.
- The roster doesn't offer `fight.json` as a sheet.
- `--resume` combined with `--side` lets the flag win.
