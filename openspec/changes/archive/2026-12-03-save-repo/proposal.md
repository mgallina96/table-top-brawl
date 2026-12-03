## Why

Everything a play session writes (fight folders, tournaments, campaigns, chronicles and their save slots) lands in
`data/logs/`, inside the checkout, and only `.gitignore` keeps it out of the repo. So the saves live on one machine:
a re-clone loses them and another installation can't continue a chronicle. Playing must still never change the
repo's status, so the saves can't be tracked there. They get a home of their own instead, outside the checkout,
which may be its own git repo that the game commits, pulls and pushes by itself.

## What Changes

- **BREAKING (default location)**: the saves root (`paths.LOGS`, every program's `--logs` default) moves out of the
  checkout to a per-user folder (`%APPDATA%\fights\saves` on Windows, the platform's user data folder elsewhere),
  overridable with `FIGHTS_SAVES`. With `FIGHTS_DATA` set and no `FIGHTS_SAVES` (the tests), it stays
  `<FIGHTS_DATA>/logs`. `--logs DIR` still wins for one run.
- **A saves repo**: the saves root MAY be a git repository (its own private remote). The game never requires it: no
  git, no repo, no remote means saving works exactly as today.
- **Sync around a web session**: when `fight --web` starts, it commits whatever was left uncommitted (a killed
  process, the CLI, the DM tool) and pulls with `--ff-only`. When it stops (ctrl+c), it commits the session and
  pushes. A failed pull or push (offline, no remote) is a warning, never an error. Histories that have diverged are
  never merged automatically: the warning says so and names the command to run; play goes on locally.
- **What is never committed**: a `.gitignore` written by `init` keeps out the chronicle lock and the DM heartbeat,
  saves being written (`*.tmp`, `load.tmp`), the chronicles' autosave slots (`saves/auto-*`: git's history already
  plays that part) and the CLI's scratch fight (`cli/`); a `.gitattributes` stores every file byte for byte (no
  line-ending conversion of `fight.commands`).
- **A `fights-saves` command**: `where` (the saves root and its sync status), `init [--remote URL]`, `clone URL`
  (a new machine), `migrate [--from DIR]` (move the old `data/logs/` folders in), `sync` (the launch and close steps
  by hand).
- **A hint for old saves**: when the new root is empty and `data/logs/` still holds fights, the start menu's message
  line says to run `fights-saves migrate`.

## Capabilities

### New Capabilities
- `save-repo`: the saves root and its override, the optional git repo, the launch and close sync of a web session,
  the ignore rules, the `fights-saves` command and the migration.

### Modified Capabilities
- `settings`: "The shipped settings" says the logs stay at `data/logs/`; they move to the saves root, still shared by
  every setting (the exports stay at the data root).

## Impact

- Engine: `src/fights/engine/paths.py` (`LOGS` from the saves root), a new `src/fights/engine/saverepo.py` (git by
  `subprocess`, no Textual), its CLI `fights-saves` in `pyproject.toml`.
- Web: `src/fights/web/server.py` (`serve()` runs the launch step before uvicorn and the close step in its
  `finally`, for `fight --web` only), the start menu's `note` for the warnings.
- Dependency: `platformdirs` (the per-user folder).
- Tests: `tests/conftest.py` keeps saves under `tmp_path`; the sync tests use real git in `tmp_path` (a bare repo as
  the remote), skipped when git is missing.
- Docs: `docs/manual/command-line.md`, `getting-started.md` and the pages that show `data/logs/...` paths; a new
  manual section on moving saves between machines; `docs/dev/architecture.md` (where state lives).
- The TUI (frozen at `tui-last`) gets no hooks: its sessions are committed by the next web launch's leftover step.
