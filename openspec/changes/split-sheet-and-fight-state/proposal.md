## Why

A character sheet (`fighters/<name>.json`) is two things at once: the character (stats, actions, starting status,
prose) and the state of the last fight they were in (`current_status`). Every fight, every CLI `act` and every
`reset` rewrites the sheet, and `objects.json` (the ground) changes with them. This keeps causing trouble:

- **Noise in the repo:** after a fight, `git status` shows modified sheets and `objects.json` that are only state.
  Two sheets were committed dead (`irina_prikhodko.json`, `julia_hartman.json`) and broke a data test.
- **One state per character:** a fighter can't be in two fights, and starting a new fight means `--reset`, which
  throws away the state of the old one.
- **The editor has to work around it:** saving a sheet re-reads it, keeps `current_status` mid-fight or replaces it
  when it was still fresh (`orig_start`, `reset_current`, the "Reset current status" button), and the JSON tab shows
  it read-only.

Fights already have their own folder (`logs/<date>_<time>/`, gitignored) with `fight.settings`. The state belongs
there.

## What Changes

- **Sheets are only definitions.** `current_status` is no longer stored in a sheet file. `R.load()` gives the
  character in memory a `current_status`: the open fight's entry for that name, else a fresh copy of
  `starting_status`. The engine (`resolve()`, `why_not()`, the AI, ratings, balance) is unchanged: in memory a
  character still has `current_status`.
- **A fight state file.** Each fight folder gets `fight.state`: `{"status": {name: current_status}, "ground":
  [objects]}`, written atomically. `R.open_fight(folder)` opens it. `R.save(c)` and `R.save_pool()` write it and never
  a sheet. Without an open fight, `R.save()` refuses ("no fight open").
- **The ground moves in too.** The pool of objects on the ground is part of the fight's state. `objects.json` and the
  `--pool` options are removed.
- **The fight screen** opens its own folder (`logs/<date>_<time>/`, or the `--resume` folder). A new fight always
  starts fresh, so `--reset` only means something with `--resume`: everyone back to their starting status and the
  ground empty. `--resume` brings back where everyone was. A sheet that joins mid-fight takes this fight's state for
  it if it has one (it fled earlier), else starts fresh.
- **The CLI** gets `--fight DIR` (before the subcommand), default `logs/cli/`: a standing scratch fight the narrator
  keeps using one action at a time. `act`, `place`, `range`, `upkeep`, `spawn` and `reset` write its state. `status`
  and `options` read it.
- **The editor** saves a sheet as it holds it. `current_status` handling, the reset button and the read-only status
  under the JSON tab go away.
- **Migration:** `current_status` is stripped from every shipped sheet and `objects.json` is deleted. Sheets that
  still carry one load fine: the leftover is ignored, except when resuming a fight folder from before this change
  (no `fight.state` yet), where it is that fight's state. The editor and the data lint warn about a leftover.
- **The builder skill** (`brawl-character`) stops writing `current_status`. Spawned creatures' sheets have none
  either.

## Capabilities

### New Capabilities

- `fight-state`: where a fight's state lives (`fight.state`), how sheets get their status in memory, and the old
  fight folders.

### Modified Capabilities

- `resolve-cli`: `--fight DIR` (default `logs/cli/`) replaces `--pool`. Act, place, range, reset and the ground write
  the fight's state, not the sheets.
- `objects`: the ground pool is saved in the fight's state.
- `data-validation`: `current_status` is no longer required in a sheet, and a leftover is a warning.
- `editor`: saving a sheet writes the sheet only. The JSON tab has no status.
- `fight-screen`: a new fight starts fresh. `--reset` goes with `--resume`. Acting saves the fight's state. Joiners
  take this fight's state.
- `creatures`: instance sheets carry no current status.

## Impact

- `resolve.py`: `load()`, `save()`, `open_fight()`, `FIGHT`, `load_pool()`/`save_pool()`, `POOL_PATH` removed,
  `creature_sheet()`, `cmd_reset()`, `cmd_status()`, `--fight`.
- `schema.py`: `LoadSheet`/`Sheet` with an optional `current_status`. `balance.lint_sheet()`: the leftover warning.
- `fight.py`: `main()` (`--reset`, `--pool`, `R.open_fight()`), `join()` and the roster's reset, dry runs (unchanged,
  on copies).
- `editor.py`: `Owner.orig_start`, `reset_current`, `sheet_to_save()`, the reset button, `#json-status`.
- `.claude/skills/brawl-character/`: `build_character.py`, `SKILL.md`.
- Data: every `fighters/*.json` loses `current_status`; `objects.json` is deleted.
- Tests: `conftest.py` opens a fight in `tmp_path` for every test, so nothing can be written to the repo. The tests
  that read a sheet's status back from the file after a CLI or TUI act read the fight's state instead.
- Docs: CLAUDE.md (Commands, Character sheets, Object pool, Library use, the editor and fight paragraphs).
- No change to rules, the AI, ratings or narration: results for a seed stay the same.
