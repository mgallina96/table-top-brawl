## Context

Today `R.load(path)` reads a sheet and keeps its file path in `_path`, and `R.save(c)` writes the whole dict back
(atomically). Everything that changes a fighter goes through `save()`: `fight.py` (Act, skipped turns, placement,
join and leave, the range key, `--reset`, `--place`) and the CLI (`act`, `place`, `range`, `upkeep`, `reset`). The
ground is `R.POOL`, loaded from `R.POOL_PATH` (`objects.json`, `--pool`) by `load_pool()` and written by
`save_pool()`. A fight folder (`FightApp.creature_dir`, `logs/<stamp>/`) holds `fight.settings` and the spawned
creatures' sheets. `logs/` is gitignored. The engine only ever reads and writes `current_status` of a character in
memory (`fork()` relies on this, and `test_simulation.py` asserts it).

## Goals / Non-Goals

**Goals:**
- A fight never writes a sheet file or a tracked file.
- Each fight keeps its own state, and resuming gives it back.
- The engine, the AI, ratings and balance don't change. Results for a seed stay the same.

**Non-Goals:**
- Carrying the state of one fight into a new one (a wounded fighter entering the next scene). `--resume` covers
  going on with the same fight. A `--from DIR` that seeds a new fight from an old one's state is a possible follow-up.
- Two processes playing the same fight folder at once.
- Keying states by something other than the name. Names are identities everywhere already (range, pins, holds).

## Decisions

### The in-memory shape stays, only the IO layer moves

A loaded character is still `{..., "current_status": {...}, "_path": path}`. That keeps every engine function, test
helper (`make_char`) and `fork()` as they are. Only `load()`, `save()`, `load_pool()`, `save_pool()` and their
callers change. *Alternative:* a separate `{name: status}` map passed to the engine. Rejected: it would touch every
engine function for no gain.

### `R.FIGHT` and `open_fight(folder)`

In `resolve.py`:

- `STATE = "fight.state"` (not `*.json`, like `fight.settings`, so the roster and the creature-name scan never take it
  for a sheet).
- `open_fight(folder)` reads `<folder>/fight.state` when it exists, into `FIGHT = {"dir": Path, "status": {name:
  status}, "ground": [...], "legacy": bool}`, and loads the ground into `POOL` (`place_pool()` as `load_pool()` does
  today). A folder that doesn't exist yet is fine: it is created on the first save.
  - Invalid JSON: `SystemExit("<path>: invalid JSON (...)")`.
  - Anything other than an object with `status` (object) and `ground` (list): `SystemExit` naming the file.
- `legacy` is true when the folder has a `fight.settings` but no `fight.state`: a fight from before this change.
- `close_fight()` sets `FIGHT = None` and empties `POOL` (used by tests and by the editor).

`R.load(path)` builds `current_status`:

1. the open fight's entry for the sheet's `name`, when there is one;
2. else, in a `legacy` fight, the sheet's own leftover `current_status`;
3. else a deep copy of `starting_status`, without `position` and `died_at` (as `cmd_reset()` does today).

A leftover `current_status` in the file is otherwise ignored. With no fight open (ratings, balance, the editor) it is
always the starting status. The schema check runs on the file as read, so a leftover is still checked for shape at
load, as today.

`R.save(c)` stores `copy.deepcopy(c["current_status"])` under `c["name"]` in `FIGHT["status"]` and writes the state
file. `R.save_all(chars)` stores them all and writes once (Act saves every fighter: one write instead of one per
fighter). `save_pool()` copies `POOL` into `FIGHT["ground"]` and writes. Each write is the whole file, atomic
(tempfile in the folder + `os.replace`), `indent=2`, `ensure_ascii=False`. With `FIGHT` None, `save()`,
`save_all()` and `save_pool()` raise `RuntimeError("no fight open")`. That is a programming error, never a user one,
and it guarantees nothing falls back to writing a sheet.

`R.forget_status(names)` drops entries (reset). Entries of characters not in the current scene stay: a fighter who
fled may rejoin and get their state back.

### The CLI's scratch fight

A global option `--fight DIR`, default `logs/cli/` next to `resolve.py` (`HERE / "logs" / "cli"`, the same base as
`fight.py`'s `LOG_DIR`), is opened in `main()` before the subcommand runs, in place of `load_pool()`:

- `act`, `place`, `range`, `upkeep`, `spawn` and `reset` write its state. A dry run and a blocked action write
  nothing.
- `status`, `options`, `pool` and `initiative` only read it.

`reset FILES...` drops the named fighters' entries and empties the ground (today: starting status into the sheet,
pool emptied). `--pool` is removed. Passing it gives argparse's usual "unrecognized arguments", which is better than
silently writing somewhere else.

`spawn-creature --out DIR` still writes instance sheets (definitions) and no state.

### The fight screen

`main()`:

- Opens `R.open_fight(creature_dir)` (the new `logs/<stamp>/`, or the `--resume` folder) before loading sheets, in
  place of `R.load_pool()`. `--no-log` doesn't change the folder: the state is saved there as the settings and the
  creatures are today.
- A new folder has no state, so a new fight is fresh. The "fight is already over (use --reset)" refusal can then only
  happen on `--resume`.
- `--reset` with `--resume` forgets every entry and empties the ground (one save). Without `--resume` there is
  nothing to reset: it is accepted and a line on stderr says a new fight always starts fresh.
- `--pool` is removed.

`FightApp(..., creature_dir=None)` (tests and library use) gets its fight from whoever opened one (conftest). The app
never opens or closes one itself. Every `R.save(c)` call stays a `R.save(c)` call, and the loops become
`R.save_all(...)`.

Joining (`join()`) loads the sheet through `R.load()`, so a fighter who was in this fight (fled, or left through the
roster) comes back as they left. The roster's "reset" toggle replaces their status with the starting status, as
today. A sheet new to the fight starts fresh either way.

A dry run is unchanged: deep copies, `R.POOL` restored, no save.

### The editor

`sheet_to_save()` writes what the editor holds. The sheet is no longer re-read to keep `current_status`.
`Owner.orig_start`, `Owner.reset_current`, the "Reset current status" button and `#json-status` are removed.

A leftover `current_status` is kept exactly as it is on disk, so an old fight's resume can still read it. It gets a
lint warning: `current_status is left over from before fight states: only resuming an old fight reads it`. The JSON
tab shows the character without `actions` and without a leftover `current_status`, and applying keeps both.

The editor never opens a fight. It only loads raw files, as today.

### Schema

`LoadSheet.current_status` and `Sheet.current_status` become optional. `Sheet` still checks one when present, so
`lint_sheet()` doesn't change for old files beyond the warning. `test_data.py` asserts that no shipped sheet has one.

### Migration

A one-off in the change: strip `current_status` from every `fighters/*.json`, keeping each file's indent, newline
style and final newline. Then `git rm objects.json`. The builder skill's `build_character.py` stops adding
`current_status`, its `SKILL.md` says why, and `creature_sheet()` stops adding one.

### Tests

`conftest.py` gets an autouse fixture: `R.open_fight(tmp_path / "fight")`, then `R.close_fight()` after the test. So
every `R.save()` in a test lands in `tmp_path`. The "tests never write fighters/*.json or objects.json" rule then holds
by construction. The fixtures that monkeypatched `R.POOL_PATH` go away.

Tests that act through the CLI and read the sheet file back read the state instead, through a helper
`state_of(folder, name)` in conftest. CLI tests pass `--fight <tmp>` explicitly.

## Risks / Trade-offs

- **Renaming a sheet mid-fight loses its state** (the key is the name). → On load, a fight-screen resume whose state
  has an entry matching no loaded sheet says so on stderr ("fight.state: no sheet named Marco (renamed?)"). The
  entry is kept.
- **The CLI's scratch fight is invisible state again.** It now lives in `logs/cli/`, outside git, and `reset` or
  `--fight` elsewhere starts clean. → `status` prints `"fight": "<dir>"` so it is clear which one is in use.
- **Writing the whole state on every save** is a few KB per fighter. `save_all()` keeps Act at one write.
- **Old fight folders** need the sheets' leftover status. They resume once with it (`legacy`). The first save writes
  `fight.state` and from then on they are ordinary.

## Migration Plan

1. Land the code with a lenient loader (leftovers accepted).
2. In the same PR, strip the shipped sheets and delete `objects.json`.
3. Any sheet kept outside the repo keeps working. Its leftover is ignored, and the editor's warning points it out.
