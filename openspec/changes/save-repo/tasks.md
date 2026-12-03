## 1. The saves root

- [ ] 1.1 `uv add platformdirs`; `paths.SAVES` by design.md 1 (`FIGHTS_SAVES`, else `<FIGHTS_DATA>/logs`, else the
      per-user folder), `paths.LOGS = SAVES`; check `fight.LOG_DIR`, `resolve.CLI_FIGHT`, the editor's `logs=` and
      every `--logs` help text follow
- [ ] 1.2 `tests/conftest.py`: `FIGHTS_SAVES` under `tmp_path` for every test (no test writes the per-user folder)
- [ ] 1.3 Tests (`tests/test_saverepo.py`): "The override", "The per-user default", "A data root keeps its logs";
      the settings delta's "Every setting's fights in one saves root"

## 2. Portable paths

- [ ] 2.1 `fightfiles.portable(path, folder)` and `fightfiles.located(stored, folder)` (design.md 2), beside
      `map_file()`
- [ ] 2.2 Route every path written into a save through `portable()`: the `fight.commands` head and `map`/`grid` ops
      (`session.py`), `fight.settings` (`present/fight/setup.py`), tournament, campaign and chronicle states (grep
      every `str(...)` of a path that lands in a save); every reader through `located()` (`session.py` replay,
      `setup.py` resume, `filenames.py`'s link rewrite keeps working on both forms)
- [ ] 2.3 Tests: "Written portable", "A save from another checkout resumes", "A sheet of the fight's own folder",
      "Found by its uuid" (fixtures only; the absolute path built to not exist)

## 3. The saves repo module

- [ ] 3.1 `src/fights/engine/saverepo.py`: the git runner (`GIT_TERMINAL_PROMPT=0`, timeouts, the fallback
      identity), `is_repo_root()`, `launch(root) -> SyncReport`, `close(root, started) -> SyncReport` (the messages
      of the spec, the touched top-level folders), divergence by `rev-list --left-right --count`, the ignore and
      attributes files (design.md 7, names from `world.LOCK_FILE`, `dm.HEARTBEAT_FILE`, `saves.TMP`, `saves.STAGE`)
- [ ] 3.2 `fights-saves` (`saverepo.main`, entry point in `pyproject.toml`): `where`, `init`, `clone`, `migrate`,
      `sync`, `--saves DIR`
- [ ] 3.3 Tests with real git in `tmp_path` (a bare repo as the remote, skipped when git is missing; one module
      fixture for the bare repo to keep within the budget): "Inside the game's checkout" (a `tmp_path` repo standing
      in for the checkout), "Git missing" (`PATH` without git), "Leftovers committed at launch", "Another machine's
      session arrives", "A session committed and pushed", "Offline" (a remote URL that doesn't exist), "Nothing
      played", "Played on two machines", "A chronicle with autosaves", "Bytes as written", "A new machine", "Clone
      into a used folder", "Migrating the old logs", "Where"
- [ ] 3.4 `tests/select.py` `RULES`: `saverepo.py`, `fightfiles.py` and `paths.py` select `tests/test_saverepo.py`

## 4. The web server

- [ ] 4.1 `serve(..., saves: Path | None)`: launch before `running.run()`, close in the `finally` after
      `server.stopped()`; `serve_fight`, `serve_flow` and the start menu pass `args.logs`, replay and icons `None`;
      reports printed
- [ ] 4.2 The start menu's `note`: the launch warning, else the old-saves hint (design.md 9)
- [ ] 4.3 Tests: the server-level scenarios through `serve()` with uvicorn stubbed (no browser, no socket) where
      3.3's module tests don't already prove them; "Before migrating" (the start menu harness, `tests/present.py`)

## 5. Docs and the gate

- [ ] 5.1 The manual: `docs/manual/command-line.md` (`fights-saves`, `FIGHTS_SAVES`, every `data/logs/...` example
      to `<saves>/...`), `getting-started.md`, and the pages showing `data/logs` paths (`playing.md`, `campaigns.md`,
      `tournaments.md`, `worlds.md`, `dm.md`, `scenarios.md`, `settings.md`, `fight-screen.md`); a section "Your saves
      on another machine" (init, migrate, clone, what syncs when, divergence); `uv run python docs/manual/generate.py`;
      no screenshot changes
- [ ] 5.2 Specs that name `data/logs/` as the default (`fight-screen`, `data-file-names`, `resolve-cli`): reword
      to the saves root at archive time
- [ ] 5.3 `docs/dev/architecture.md`: where state lives (the saves root, why outside the checkout, why only a repo
      root syncs, the portable path forms and the never-rewrite rule); `CLAUDE.md`'s layout line on `data/logs/`
- [ ] 5.4 ruff; `uv run python tests/select.py --run` green within the budget
- [ ] 5.5 On the user's machine after merge (not the implementer): `fights-saves init --remote <URL>`,
      `fights-saves migrate`
