## 0. Before starting

- [x] 0.1 `v2-fighter-ids` is merged into `v2`; branch `changes/v2-fight-state-value` from `origin/v2`, PR against `v2`
- [x] 0.2 Baselines into design.md: `uv run fights-rating` on three fixture-style sheets with `-n 30` (wall time),
  `uv run python tests/bench_grid.py --check`, the fork/resolve micro-timing (`.scratch/fork_cost.py`), and the core
  suite's time (no fork/resolve micro-timing: `fork` is gone; the rating and `bench_grid` numbers are in design.md)

## 1. Definitions as values (the game works, old API intact)

- [x] 1.1 `src/fights/engine/state.py`: `Library` (actions, objects, creatures; `R.library(common=, objects=,
  creatures=)` cached by paths, `R.reload_library()`), `Library.pool(sheet)` cached by sheet id; `common_actions()`,
  `common_objects()`, `common_creatures()` read the default library; `_COMMON`, `_COMMON_OBJECTS`, `_COMMON_CREATURES`
  go
- [x] 1.2 `all_actions()` reads `Library.pool()`; `memo_actions()` and `_ACTIONS_MEMO` go (`ai.py:466`)
- [ ] 1.3 (CLI done; `fight.py` and the editor still rebind `R.COMMON_*_PATH`, see design.md "What changed in practice") `main()` of the CLI, `fight.py` and the editor build a `Library` from `--common`, `--common-objects`,
  `--common-creatures` / their folders instead of rebinding `R.COMMON_PATH`; `conftest.py`'s `_clean_globals` keeps
  only what still exists
- [x] 1.4 Tests: two libraries from two folders side by side give two pools; a pool is computed once per sheet per
  library; `test_common_folders.py` passes unchanged

## 2. Views and the working copy inside the engine

- [x] 2.1 `Fighter(sheet, status, scene)` view (`__getitem__`, `get`, `__contains__`, `keys`, `.id`, `.status`,
  `.scene`, `Fighter.stub(sheet, status)`); `st(c)` returns `c.status`
- [x] 2.2 `Scene` (the working copy): statuses by `copy_status()` (known keys by hand, the rest `deepcopy`), ground
  entries copied one level, trap sets copied, one `Fighter` per present fighter, `freeze()`
- [x] 2.3 The rules reach the ground, traps, AI view, sides, env and grid through `c.scene` (the ~90 uses of `POOL`,
  `FIGHT`, `TRAPS`, `trap_state()`, `_TRAPS_VIEW`, `HIDE_UNREVEALED` in `resolve.py`); `place_pool()`,
  `ground_record()`, `spawn_object()` take the scene; until group 7 the old signatures wrap a scene around
  `POOL`/`TRAPS` (inside `resolve.py` only)
- [x] 2.4 `uv run python tests/select.py --run` green with no test changed

## 3. `FightState`, `Command` and the pure API

- [x] 3.1 `FightState` (design Decision 1), `Traps`, `Defs`, `new_state(defs, ids, statuses=None)`, `thaw()`,
  `view()` (read-only views over the state's own dicts), `ai_view()`, `with_status()`, `replace()`
- [x] 3.2 `Command` (Decision 4) with `record()` / `from_record()` (cells through `cells_out()` / `to_cell()`), ids
  from `Fighter`s, an inline action kept whole
- [x] 3.3 `resolve(state, command, dice)`, `why_not(state, command, *, skip_base=False)`, `upkeep(state, id, dice)`,
  `cleanup(state)`, `step()`, `place()`, `set_range()`, `relate()`, `spawn_object()` on states (Decision 5); today's
  view-level body kept as `why_not_scene()` for the AI; the old signatures call the new functions (wrappers, gone in
  group 7); `_PLACED` goes (`set_range()` sees the whole state)
- [x] 3.4 Tests (in `tests/test_fight_state.py`, class `TestValue`, and `tests/invariants.py`): the input state is equal to its deep copy after `resolve()`, `upkeep()`,
  `cleanup()` (a strike, a pick-up by index, a drop, a trap, a submission, a compulsion, a fall off a level, a
  creature spawn's join); the same command twice gives equal results; `Command` round-trips through `record()`; env
  from the command beats the state's; `others=None` means everyone present; the spec scenarios of action-resolution
  "One command, one new state" and fight-state "A fight is a value"

## 4. `Session`, `fight.state` version 3, the log, replay, undo; the CLI

- [x] 4.1 `src/fights/engine/session.py`: `Session` (Decision 6) with one method per op and `_commit()`; `edit()`;
  `R.open_fight(folder, grid=None, *, library=None) -> Session`; `FIGHT`, `save()`, `save_all()`, `save_pool()`,
  `forget_status()`, `close_fight()` go (old callers move in this group and groups 5-6)
- [x] 4.2 `fight.state` version 3 (`record()` / `read_state()`), `seq`; the migration chain (Decision 8): pre-fight-state
  folders, name-keyed (#1's step), id-keyed version 2 with `fight.settings`' `sides`/`env`; "version N is newer"
- [x] 4.3 `fight.commands` (Decision 7): header, entries, `RecordingDice` / `ReplayDice`, `R.replay(folder)`,
  `Session.undo()` (history in memory, else replay), the `seq` catch-up on open
- [x] 4.4 The CLI on the session: `cmd_act` (a `Command`, `why_not()`, `session.act()`, `--force` logged as
  `forced`, `--dry-run` a plain `step()`), `cmd_upkeep`, `cmd_range`, `cmd_place`, `cmd_reset`, `cmd_spawn`,
  `cmd_spawn_creature`, `cmd_status`, `cmd_options`, `cmd_pool`, `cmd_initiative`; new `cmd_undo`; `R.load()` returns
  definitions (the status from the session)
- [x] 4.5 Tests (`tests/test_fight_state.py`, `tests/test_cli.py`): every fight-state and resolve-cli scenario of this
  change; an old version-2 file by id and a pre-fight-state folder (built in `tmp_path` by `TestOlderFolders` and `tests/test_fighter_ids.py`'s `TestMigration`) open and rewrite as version 3; `seq` catch-up;
  replay of a scripted 10-turn fight equals `fight.state`; replay after an edited sheet stops naming the entry; undo
  of an act, a place, a join, a ground change; undo at the opening; every `Session` method writes exactly one entry
  (parametrised over the methods)

## 5. The AI, rating, balance and the editor on states

- [x] 5.1 `ai.suggest()`, `ai.choose()`, `ai.play_turn()` (returns `(state, outcome)`), `roll_on()`, `lookahead()` on
  states (Decision 10); `Move` objects carry the ground index; the five `R.POOL` reads read the scene's ground; the
  cache key reads the state; `R.ai_view()`, the POOL save and the trap reset per run go
- [x] 5.2 `rating.duel()` on `new_state()`; POOL/trap save and restore go; `duel_task()` takes the `Library`
- [x] 5.3 `balance.scenario()` returns a state and a command; `simulate()` resolves the same state n times; the POOL
  juggling goes; `balance.py:1557`'s `R.start_turn(actor)` acts on the scenario state
- [x] 5.4 The editor (`ui/editor/records.py`): rating and figures with a `Library` from its documents; the
  "they borrow R.POOL" lock goes; `ui/editor/scenarios.py`'s preview stub uses `Fighter.stub()`
- [x] 5.5 Tests: the fight-ai, balance-analysis and strength-rating scenarios of this change;
  `tests/test_frozen_ai.py`, `tests/test_rating.py` and `tests/test_balance.py` pass unchanged (seeded results the
  same)

## 6. The fight screen, scenarios and tournaments on the session

- [x] 6.1 `FightApp.session`; `chars` a property of views in roster order, rebuilt per commit; ids where a turn
  crosses a commit (Decision 11)
- [x] 6.2 Act through `session.act()`; the animation's `before` is the previous state; the dry run a plain `step()`
  (the POOL/trap restore and the deep copies go); upkeep, the range key, placement and its `u` snapshot, join, leave,
  fleeing, spawning objects, the sides screen, scene tags, a new map, `--reset`, `--place` through session methods
- [x] 6.3 `fight.settings` without `sides` and `env` (`save_settings()`, `load_settings()` reading old ones for the
  migration); `unknown_entries()` reads the state's `fighters`
- [x] 6.4 `ui/fight/{map,actions,auto,tournament}.py`: `R.POOL` -> the state's ground, `R.fork()` -> the state, the
  tournament's `{"current_status": ...}` participant stub -> `Fighter.stub()`
- [x] 6.5 Scenarios (`fight.py`'s `start_scenario()`, waves) and objectives through the session; tournaments
  (`TournamentState.start_match()` sets carried statuses with `set_status`, `is_dead()` uses `R.dead_status()`,
  `ui/fight/tournament.py`'s resume opens the match's session)
- [x] 6.6 Tests: the fight-screen scenarios of this change (dry run leaves `fight.commands` alone; act appends one
  entry; resume of a fight whose `fight.settings` has `sides` and `env` keeps them and drops them from the next
  write); `tests/test_fight.py`, `tests/test_tournaments.py`, `tests/test_objectives.py` green

## 7. The tests migrate; the old API goes

- [x] 7.1 `conftest.py`: `_fight` yields a `Session`; `make_char` joins and returns a live view (`current` through
  `edit()`); `pair` uses `set_range()` on the session; `saved_status()` reads the session's `fight.state` by id
- [x] 7.2 The codemod in `.scratch/` (design Decision 13; keeps each file's newlines): `R.resolve(` (~460) ->
  `fight.resolve(R.Command(...), rng)`, `R.why_not(` (~160), status writes (~290) -> `fight.edit()`, `R.POOL` (~160),
  `R.TRAPS` (~50), `R.save*` (~95), `["current_status"]` (~100), `R.fork(` (28), `R.open_fight(` (~40); the rest by
  hand, file by file, the suite green after each batch
- [x] 7.3 `tests/invariants.py`: `check_sheets_unchanged()` -> `check_defs_unchanged()`, new
  `check_input_unchanged()` run after every turn of `tests/test_invariants.py`'s random fights and the hypothesis
  tests in `tests/test_properties.py` (which build a new state per example and stop resetting `R.POOL` / `R.TRAPS`)
- [x] 7.4 Remove the wrappers and every global: `POOL`, `FIGHT`, `TRAPS`, `HIDE_UNREVEALED`, `_TRAPS_VIEW`, `_PLACED`,
  `fork`, `save`, `save_all`, `save_pool`, `forget_status`, `close_fight`, `ai_view`, `memo_actions`, `save_traps`,
  `restore_traps`, `clear_traps`, `traps_from`, `traps_record` (moved into `state.py`), the old `resolve`/`why_not`
  signatures and their `noqa: PLR0917`
- [x] 7.5 `tests/test_layout.py`: no `global` statement in `src/fights/engine/` except the map caches' whitelist, and
  the engine's module list includes `state` and `session`; `tests/bench_*.py` updated to the new API
- [x] 7.6 `uv run python tests/select.py --run` green; `uv run pytest -n auto --dist worksteal --full` once (the whole
  suite moves)

## 8. Quality

- [x] 8.1 `uv run ruff format --check .` and `uv run ruff check .` report nothing; no function above pyscn complexity
  19, `FightApp` and `EditorApp` CBO 15 or less, `Session` and `FightState` under CBO 20; `pyscn analyze src` grade B
  or better

## 9. Speed and seeded results

- [x] 9.1 The baselines of 0.2 again; rating and `bench_grid.py --check` within 10% (else profile: `copy_status()`,
  view building, `Command` per AI probe); results into design.md
- [x] 9.2 `tests/test_frozen_ai.py` and the rating levels are expected unchanged (same draws in the same order). If
  the snapshots move, find the cause (an iteration order taken from the state instead of the caller's list, ...);
  fix it, or refreeze (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file only) with the reason in
  the PR, and rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`, recording
  the levels here

## 10. Docs

- [x] 10.1 `docs/dev/engine.md`: **Fight state** rewritten (`FightState`, `Defs`, `Library`, views, the working copy,
  `copy_status()`'s key list to extend with a new nested status key, version 3 and the migration, `Session`, the log,
  replay, undo); **Character sheets** (no `current_status` in memory); **Object pool** (the state's ground, pick-up
  by index)
- [x] 10.2 `docs/dev/cli.md`: library use rewritten (`open_fight()` -> `Session`, `Command`, `resolve(state, command,
  dice)`, `why_not(state, command)`, `step()`), `undo`; `docs/dev/ai.md` (playouts on states, `why_not_scene()`),
  `docs/dev/rating.md` (no POOL restore, `duel_task()` with the library), `docs/dev/balance.md` (`scenario()` returns
  a state), `docs/dev/fight-screen.md` (`FightApp.session`, `chars`, dry run, `fight.commands`, settings without sides
  and env), `docs/dev/scenarios.md` (tournament carried statuses), `docs/dev/editor.md` (the lock gone),
  `docs/dev/testing.md` (`_fight` yields a session, live `make_char` views, `fight.edit()`, the invariants)
- [x] 10.3 CLAUDE.md: the engine module list gains `state` and `session`; the `fights-resolve undo` command line;
  "A new status key must be read with `.get()`" gains "and copied by `copy_status()` when nested"
- [x] 10.4 Manual: `docs/manual/command-line.md` (`undo`; the fight folder holds `fight.state` and `fight.commands`),
  `docs/manual/fight-screen.md` (the fight folder's files, next to `log.txt`); rerun `uv run python
  docs/manual/generate.py`; no screenshot changes
- [x] 10.5 `next_features/13_faster_simulations.md`: parallel duels no longer need module state shipped to workers
