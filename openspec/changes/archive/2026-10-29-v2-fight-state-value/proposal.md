> **V2 change #3, the pivot** (see `docs/v2/plan.md`): based on and merged into the branch `v2`, not `main`. Needs
> `v2-fighter-ids` (#1) merged into `v2` first.

## Why

A fight's state is spread over module globals and the sheets themselves:

- `R.FIGHT` (the open fight: `{dir, status, ground, legacy, grid}`), `R.POOL` (the ground), `R.TRAPS` (spent and
  revealed traps) with the ContextVars `HIDE_UNREVEALED` / `_TRAPS_VIEW` for the AI's private copy, `_PLACED`
  (`set_range()`'s hint), `_ACTIONS_MEMO` (`memo_actions()`), and the definition caches `_COMMON`,
  `_COMMON_OBJECTS`, `_COMMON_CREATURES`;
- a `current_status` dict that `R.load()` hangs on every sheet dict, which the engine mutates in place.

So every simulation has to put things back by hand: `R.fork()` copies only `current_status`, `ai.lookahead()` saves
and restores `R.POOL` and enters `R.ai_view()`, `rating.duel()` and `balance.simulate()` save and restore `R.POOL` and
the traps, the fight screen's dry run deep-copies the scene and restores `R.POOL` and `R.save_traps()`, the editor
serialises its simulations behind a lock because "they borrow R.POOL", and `conftest.py` resets `_COMMON*` and opens
and closes a fight around every test. A fight can't be replayed or undone, because nothing records what was done to
it, only where it ended up. And `resolve()` / `why_not()` take eleven-plus positional and keyword arguments
(`# noqa: PLR0917`).

## What Changes

- **`FightState`, a value** (new module `src/fights/engine/state.py`): everything that changes during a fight, keyed
  by fighter id: each fighter's status (today's `current_status` dict, same keys), who is present, the ground, the
  traps, the sides, the scene tags and the AI's-view switch. It points to `Defs`, the read-only
  definitions it is played with (sheets by id, the common library, the map), which every state of a fight shares.
  Nothing mutates a `FightState` once built.
- **Definitions are values**: `Library` (common actions, objects, creatures) replaces the `_COMMON*` caches;
  `R.load(path)` returns the sheet only, with no `current_status`; a sheet's action pool is cached on the `Library`,
  replacing `memo_actions()`.
- **`Command`**: one frozen dataclass for one action (actor, action, target, others, object, compel target, `to`,
  `then`, `away`, `land`, env), by ids. It replaces the positional signatures and their `noqa: PLR0917`.
- **Pure engine API**: `resolve(state, command, dice) -> (new_state, outcome)`, `why_not(state, command)`,
  `upkeep(state, actor, dice)`, `cleanup(state)`, `place(state, ...)`, `set_range(state, ...)`,
  `spawn_object(state, ...)` return new states and never change their input. Inside, `resolve()` thaws the state into
  a working copy (statuses copied by a hand-written copier, about 1.3 µs for four fighters against 14 µs for today's
  `fork()` and 55 µs for a resolved jab), runs today's rules on it, and freezes the result. The outcome dict is
  unchanged (typed events are `v2-typed-events`); the pairwise range map stays (`v2-grid-relations` removes it).
- **`Session`** (new module `src/fights/engine/session.py`): the one mutable thing, a fight folder with its current
  state. `R.open_fight(folder)` returns one instead of setting `R.FIGHT`. Every change to its state goes through one
  commit point that appends an entry to the fight's command log and rewrites `fight.state`.
- **The command log `fight.commands`** (JSON lines, beside `fight.state`): the opening state and seed, then one entry
  per change (`act` with its command and the dice it drew, `upkeep`, `place`, `range`, `join`, `leave`, `status`,
  `ground`, `sides`, `env`, `reset`, `map`). `R.replay(folder)` rebuilds a fight from it;
  `Session.undo()` takes the last entry back.
- **`fight.state` version 3**: `{"version": 3, "seq", "fighters": {id: status}, "present", "ground", "terrain",
  "sides", "env", "map"?}`. Older files (by name, or version 2 by id, folders from before fight states) load
  through a one-way migration on read and are written in version 3 at the next save.
- **`sides` and `env` move from `fight.settings` to `fight.state`** (they are engine inputs); an older
  `fight.settings` that has them gives the opening values once.
- **The CLI** builds commands, applies them to its `Session`, and gains `undo` (takes the last change of the fight
  back, prints what it undid). **BREAKING** for library users: `R.load()` gives no status, `R.save()`,
  `R.save_all()`, `R.save_pool()`, `R.forget_status()`, `R.close_fight()`, `R.fork()`, `R.FIGHT`, `R.POOL`,
  `R.TRAPS`, `R.ai_view()` and `R.memo_actions()` are gone.
- **Every caller moves**: the CLI commands, `fight.py` and `src/fights/ui/fight/*` (the app holds a `Session`; a dry
  run is just a resolve whose result is shown and dropped), the AI (`lookahead()`, `play_turn()`, `roll_on()` on
  states; the view-level `why_not` stays its inner loop), `rating.duel()` (a fresh state per duel, nothing to
  restore), `balance.simulate()`, the editor's rating and figures (its lock goes), scenarios, objectives and waves,
  tournaments (carried statuses become `status` entries), `conftest.py`'s `_fight` and `make_char`, and the tests.
- **Not in this change**: undo on the fight screen (the log and `Session.undo()` make it a small follow-up; see
  design, Open questions), parallel ratings (now easy, done when wanted), typed events, grapples.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-state`: the state is a value keyed by id, the file is version 3 with a migration, the command log, replay,
  undo, sessions instead of `R.FIGHT` and `R.save*()`.
- `action-resolution`: `resolve()` and `why_not()` take a state and a `Command`; resolving never changes its input
  (replaces "Copies for simulation").
- `fight-invariants`: definitions never change while a fight is played (was: nothing outside `current_status`).
- `objects`: the ground is the state's `ground`, a pick-up names a ground entry by index.
- `resolve-cli`: `act`, `reset` and safe saves through the session and its log; new `undo`.
- `fight-screen`: act and dry run on state values; sides and scene tags saved in `fight.state`.
- `fight-ai`: playouts on state values, nothing to restore.
- `balance-analysis`: simulations on state values.
- `strength-rating`: duels on a fresh state, the caller's fight untouched.
- `test-suite`: the property tests build states, no module state to reset.

## Impact

- New `src/fights/engine/state.py` (`FightState`, `Defs`, `Library`, `Fighter`, `Command`, `Traps`, the working copy,
  `fight.state` read/write and migration) and `src/fights/engine/session.py` (`Session`, the log, `replay()`,
  `undo()`), both engine modules (no Textual).
- `src/fights/engine/resolve.py`: about 90 uses of `POOL`, `FIGHT`, `TRAPS`, `trap_state()`, `_TRAPS_VIEW` and
  `HIDE_UNREVEALED` move to the working copy; `open_fight()` returns a session; `save*`, `forget_status`,
  `close_fight`, `fork`, `ai_view`, `memo_actions` and the trap helpers go; the CLI's `cmd_*` use the session; new
  `cmd_undo`.
- `src/fights/engine/ai.py` (`lookahead()`, `play_turn()`, `roll_on()`, `suggest()`, `choose()`, five `R.POOL`
  reads), `rating.py` (`duel()`), `balance.py` (`simulate()`, `scenario()`), `objectives.py`, `tournament.py`.
- `src/fights/fight.py` (37 lines with `R.POOL`, `R.FIGHT`, `R.save*`, `current_status` or `R.fork`; the dry run),
  `src/fights/ui/fight/{map,actions,auto,tournament}.py`, `src/fights/ui/editor/{records,scenarios}.py`,
  `src/fights/editor.py`.
- Tests: `conftest.py` (`_fight` yields a `Session`, `make_char` adds to it, `_clean_globals` shrinks), and the
  patterns that touch state: about 460 `R.resolve(` calls in 31 files, 160 `R.why_not(` in 25, 550 `R.st(` in 39
  (about 290 of them writes), 160 `R.POOL` in 29, 50 `R.TRAPS` in 11, 95 `R.save`/`R.save_all` in 21, 100
  `["current_status"]` in 22, 40 `R.open_fight` in 5, 28 `R.fork` in 9, 1 320 `make_char(` calls in 34 files (they
  keep working). Migrated by a codemod (`.scratch/`), then by hand.
- Files: `fight.state` version 3 (old ones migrate), new `fight.commands`, `fight.settings` without `sides` and `env`. `data/` stays loadable.
- Docs: `docs/dev/engine.md`, `cli.md`, `ai.md`, `rating.md`, `balance.md`, `fight-screen.md`, `scenarios.md`,
  `editor.md`, `testing.md`; CLAUDE.md's module list; manual `command-line.md` (`undo`, the fight folder's files) and
  `fight-screen.md` (the fight folder's files).
- Seeded results should not change (the dice are drawn in the same order); if `tests/test_frozen_ai.py` moves, the
  cause is found and the refreeze is explained (tasks 9).
