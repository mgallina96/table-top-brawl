## Context

Every play session writes under one folder, `paths.LOGS = DATA / "logs"` (`src/fights/engine/paths.py`), the default
of every program's `--logs`: fight folders (`new_fight_folder()`), `<stamp>_tournament`, `<stamp>_campaign`,
`<stamp>_chronicle` folders (with their `saves/` slots, `src/fights/engine/saves.py`), and the CLI's scratch fight
`cli/` (`resolve.CLI_FIGHT`). It sits in the checkout, ignored by `.gitignore`; about 14 MB after seven weeks.

The saves aren't portable today for a second reason: they record **absolute paths into the checkout**. 82 of the 83
`fight.settings` in the user's `data/logs/` list sheets as `C:\Users\...\Fights\data\settings\modern-city\fighters\
<uuid>.json`, and some list sheets copied into the fight folder itself (creatures made for the fight). The same kind
of path is in the `fight.commands` head (`sheets`) and its `map`/`grid` ops (`session.py`), and in the tournament,
campaign and chronicle states. A clone at another path, or on another machine, wouldn't resume them.

Decided with the user: the saves get their own git repo; the game commits by itself when the app closes, also pulls
on launch and pushes on close; the chronicles' autosave slots are not tracked. The Textual UI is frozen
(`tui-last`): only the web server gets hooks.

## Goals / Non-Goals

**Goals:** the saves live outside the checkout; a saves root that is a git repo stays in sync with its remote around
every `fight --web` session with no command typed; a save made on one machine resumes on another with the same
content; nothing about the game repo's status changes by playing; no git at all keeps today's behaviour.

**Non-Goals:** merging diverged histories; syncing while a session runs (per action or per autosave); syncing the
content (sheets, maps: that is the game repo, pulled as usual); bundling content into saves (a save names content by
uuid; both machines are expected at the same commit of the game); the TUI; a UI screen for sync (the console and
the start menu's message line are enough); exports (`data/exports/` stays).

## Decisions

1. **The saves root.** `paths.SAVES` resolves, in order: `FIGHTS_SAVES`; with `FIGHTS_DATA` set, `<DATA>/logs` (the
   tests and any hand-pointed data root keep today's place); else `platformdirs.user_data_dir("fights",
   appauthor=False, roaming=True) / "saves"` (`%APPDATA%\fights\saves` on Windows). `paths.LOGS = SAVES`, so every
   `--logs` default, `CLI_FIGHT` and `fight.LOG_DIR` follow with no other change; `--logs DIR` still wins. The folder
   is created on first write, as `data/logs/` is today. *Alternative:* a key in `data/settings.json` — rejected:
   that file is tracked, and the saves' place is a fact of the machine, not of the repo.

2. **Portable paths in saves.** One pair of functions in `src/fights/engine/fightfiles.py`: `portable(path, folder)`
   for every path written into a save, and `located(stored, folder)` for every one read. Written forms:
   `$DATA/<posix path under DATA>` (a sheet, map, scenario, tournament of the content), `$FIGHT/<name>` (a file in the
   save's own folder, such as a creature's sheet copied there), `$SAVES/<posix path under the saves root>` (a
   tournament or campaign naming its fights' folders); anything else stays absolute (a sheet outside both, given by
   path). Reading an old path: an absolute path that exists is used; one that doesn't is re-anchored, first by its
   segments (`.../data/<rest>` → `DATA/<rest>` and `.../logs/<rest>` → `SAVES/<rest>`), then by its uuid stem in the
   active setting chain's folder of that kind; a relative path is read as today. **Old files are never rewritten**
   (`fight.commands` is append-only): the read fallback is what makes them portable. Writers to cover: the
   `fight.commands` head and `map`/`grid` ops (`session.py`), `fight.settings` (`present/fight/setup.py`), the
   tournament, campaign and chronicle states; the implementer greps for every `str(path)` that lands in a save and
   routes it through `portable()`. *Alternative:* rewrite every old file in `migrate` — rejected: it breaks the log's
   append-only rule and the fallback is needed anyway for saves synced from a machine not yet updated.

3. **Git by `subprocess`, in `src/fights/engine/saverepo.py`.** No library (GitPython, dulwich): the commands are
   few (`status --porcelain`, `add -A`, `commit`, `pull --ff-only`, `push`, `rev-list --left-right --count
   HEAD...@{u}`). Every call has `GIT_TERMINAL_PROMPT=0` (a missing credential fails, never waits for typing) and a
   timeout (10 s local, 30 s network). Commits use the user's git identity, else `-c user.name=fights -c
   user.email=fights@localhost`. Every outcome is a value (`SyncReport`: what was done, warnings), never an exception
   out of the module: the server prints the report and goes on.

4. **Which folder syncs.** A web session syncs its `--logs` folder only when that folder **is the top of** a git work
   tree (`git rev-parse --show-toplevel` equals it). A folder inside another repo (`--logs data/logs` in the
   checkout) is never synced: the game repo must never get a commit from playing.

5. **When.** In `web/server.py`'s `serve()`, which gains `saves: Path | None` (passed by the `fight --web` paths:
   `serve_fight`, `serve_flow`, the start menu; `None` for `fights-web --replay` and `--icons`):
   - *launch*, before uvicorn starts: commit leftovers (`Saves left uncommitted, found at launch`), then `pull
     --ff-only` when there is an upstream;
   - *close*, in the `finally` after uvicorn stops (ctrl+c): commit (`Play session <date> <start>–<end> on <host>`,
     the body listing the top-level folders touched), then `push` when there is an upstream.
   Committing per action or per chronicle autosave was rejected: noise in the history and a git process on the hot
   path. The other writers (`fights-resolve`, `fights-world`, the TUI) get no hooks: the next launch's leftover commit
   picks up what they wrote.

6. **No merging.** A pull that can't fast-forward is diagnosed with `rev-list`: behind and ahead both above zero is
   *diverged*. The warning says the two machines have both moved on and to reconcile with `git -C <root> pull` (or
   `rebase`) by hand, then `fights-saves sync`; launch goes on with the local saves, and close still commits but
   doesn't push. Fight logs are append-only files whose merge would corrupt a state; a human picks.

7. **Ignore rules and attributes**, written by `init` and `clone` when missing (never overwritten):
   `.gitignore`: `chronicle.lock`, `chronicle.dm` (`world.LOCK_FILE`, `dm.HEARTBEAT_FILE`), `*.tmp` and `load.tmp`
   (`saves.TMP`, `saves.STAGE`), `saves/auto-*/` (the autosave slots: git's history already plays their part, and
   ten whole-folder copies per chronicle would bloat it), `/cli/` (the CLI's scratch fight). `.gitattributes`:
   `* -text` (bytes as written: no CRLF conversion of logs on Windows).

8. **`fights-saves`** (`saverepo.main`, an entry point): `where` (the root, whether it is a repo, its upstream, ahead
   and behind, dirty or not), `init [--remote URL]` (git init, the two files, a first commit, the remote and a first
   push when given), `clone URL` (into the root, which must be missing or empty), `migrate [--from DIR]` (default
   `paths.SHIPPED / "logs"`: moves each top-level entry into the root, skipping and naming any that exists there; a
   commit when the root is a repo), `sync` (the launch then the close step, by hand). Each takes `--saves DIR`.

9. **The old-saves hint.** When the start menu opens with the default root empty and `paths.SHIPPED / "logs"`
   holding entries, its `note` says `Your saves are still in data/logs: run fights-saves migrate`. A launch sync
   warning (diverged, pull failed) goes on the same line; both go to the console too.

## Risks / Trade-offs

- [A hard kill (closing the console window) skips the close step] → the next launch commits the leftovers; the
  push happens at the next clean close. `sync` does both by hand.
- [Two servers on one root, or the DM tool writing while the server closes] → the commit may catch a half-written
  session; the next commit completes it. The chronicle's own lock and `*.tmp` slots keep the files themselves whole.
- [Playing on two machines without syncing] → divergence is reported, never merged; nothing is lost, the user
  reconciles once.
- [A slow or hanging remote on close] → the 30 s timeout bounds ctrl+c's wait; the commit is already made.
- [The content differs between the machines (a sheet deleted on one)] → resume fails as today with the missing
  file named; out of scope.
- [Moving the default breaks muscle memory (`data/logs/<folder>` in commands and docs)] → `fights-saves where`
  prints the root; the manual's examples change to `<saves>/...`; `FIGHTS_SAVES=data/logs` keeps the old place for
  anyone who wants it (not synced: it is inside the checkout).

## Migration Plan

Land the change; on the user's machine: `uv run fights-saves init --remote <private repo URL>`, then
`uv run fights-saves migrate`, then play. Another machine: `uv run fights-saves clone <URL>`. Rollback: set
`FIGHTS_SAVES` to `data/logs` and move the folders back; the saves stay readable either way (the read fallback).

## Open Questions

None blocking. Whether to also ignore whole chronicle `saves/` (quick, named, backup) is left for later: they are
small and the user named only the autosaves.

## What changed in practice

- **`portable()` and `located()` live in `filenames.py`** (`FN.portable()`, `FN.located()`, with `portable_tree()` and
  `located_tree()` for whole JSON values); `fightfiles` re-exports the two names. `fightfiles` imports `playout`, which
  imports `session` and `campaign`: those (and `tournament`, `world`) couldn't import `fightfiles` without a cycle,
  while every one of them already imports `filenames`.
- **`$FIGHT/` takes a sub-path** (`$FIGHT/participants/<name>.json`, a chronicle's place folders), not only a name.
- **Where paths are converted.** The fight log: its header walked whole (its opening record's map too), entries and
  `fight.state` only at their `sheet` and `map` keys (`session.PATH_KEYS`), so a long fight's writes stay cheap;
  `fight.state`'s `map` is written portable too (the design listed only the log and `fight.settings`). The tournament
  and campaign states (`RunState.save()`), the chronicle's state file and every line of its log are walked whole. A
  reader locates them on read (`session.read_log()`, `load_settings()`, the run states' `load()`, `world.read_log()`,
  `_saved_state()`, the save slots' meta, the editor's "fights on this map", `R.settings_sheets()`), and the uuid
  migration's link rewrite (`Links.path()`) understands `$DATA/` and `$FIGHT/` paths.
- **The chronicle keeps rows as they read back** (`world.canonical()`: portable then located), because `refresh()` and
  `undo()` compare the rows in memory with the log on disk.
- **The re-anchoring order**: segments (`data/` on the data root, `logs/` on the saves root, the last occurrence
  first), then the file's name in the save's own folder, then the uuid stem in the folder of the kind its parent
  folders name (`fighters`, `maps`, `scenarios`, `tournaments`, `campaigns`, `worlds`).
- **The autosave rule is `**/saves/auto-*/`**: in `.gitignore` a pattern with an inner slash is anchored at the root,
  so `saves/auto-*/` would never match a chronicle folder's slots.
- **The launch warning reaches the start menu through the arguments**: `serve()` gained `launched` (a callback given
  the launch's `SyncReport`); the `fight --web` start menu keeps the report's note on `args.sync_note`, which
  `start_menu()` and `PlayLoop` give the menu as its `note`. `serve_fight` and `serve_flow` sync without a menu.
  `fight --web --dm` (the DM app's own server) doesn't sync: the players' server does.
- **The old-saves hint** reads `paths.OLD_LOGS` (the checkout's `data/logs/`, a constant so the tests point it at
  `tmp_path`) and ignores hidden entries, so a root that `init` already made a repo still gets the hint until migrated.
  It goes to the console too (`serve()`).
- **Git details**: `pull --ff-only --no-rebase` (a global `pull.rebase` can't turn it into a rebase);
  `GIT_SSH_COMMAND` defaults to `ssh -oBatchMode=yes` beside `GIT_TERMINAL_PROMPT=0`; the fallback identity is given
  per missing key; the close pushes only when the branch is ahead; `clone` commits the ignore and attributes files when
  it had to write them; `migrate` leaves hidden entries alone.
- **Task 3.4**: `tests/select.py`'s RULES pick UI groups, not test files; `tests/test_saverepo.py` is core (no app),
  so every selection runs it. `saverepo.py` got a rule of its own (the fight group: the start menu's note).
- **Tests**: "A save from another checkout resumes" uses the fixtures' flat layout (`C:\elsewhere\Fights\data\fighters\
  ...`); "Bytes as written" writes the log with LF itself (the session writes in text mode: CRLF on Windows).
