## Context

- **Where the state lives today** (`src/fights/engine/resolve.py`): `FIGHT` (`open_fight()`: `{dir, status, ground,
  legacy, grid}`), `POOL` (the ground, a list shared by everyone, loaded by `open_fight()`, written by `save_pool()`),
  `TRAPS` (`{"spent", "revealed"}` sets) with `trap_state()`, `save_traps()`/`restore_traps()`, and `ai_view()`, which
  sets the ContextVars `HIDE_UNREVEALED` and `_TRAPS_VIEW` (a private copy for the AI's playouts); `_PLACED`
  (`set_range()`'s hint); `_ACTIONS_MEMO` (`memo_actions()`, around one AI suggestion or duel); the definition caches
  `_COMMON`, `_COMMON_OBJECTS`, `_COMMON_CREATURES`. About 90 uses inside `resolve.py`.
- **The status on the sheet**: `R.load(path)` returns the sheet dict with `current_status` (the fight's entry, else in
  a `legacy` folder the sheet's leftover, else `fresh_status()`); the engine mutates it through `st(c)` (about 195
  calls in `src/`), and callers write it back with `save()`/`save_all(chars, pool=)`.
- **Simulations undo by hand**: `R.fork(chars)` (`dict(c, current_status=deepcopy(...))`); `ai.lookahead()` saves
  `R.POOL`, enters `R.ai_view()` and resets the trap copy every run; `rating.duel()` and `balance.simulate()` save and
  restore `R.POOL` (and the traps); `FightApp.do_action(dry=True)` deep-copies the scene and restores `R.POOL` and the
  traps; `ui/editor/records.py` holds a lock because simulations "borrow R.POOL".
- **Signatures**: `why_not(a, actor, target, env, obj, others, compel_target, *, to, then, sides, grid, skip_base)` and
  `resolve(actor, a, target, obj, rng, others, compel_target, *, to, then, away, sides, grid, land)`, both
  `# noqa: PLR0917`.
- **Files of a fight folder**: `fight.state` (`{"status": {name: status}, "ground", "terrain", "map"?}`),
  `fight.settings` (sheets, sides, lethal, env, auto, delay, map, zones, scenario..., round), `log.txt` and
  `narration.txt` (text for people). Nothing records the commands; the fight screen's `random.Random(seed)` restarts
  from the seed on resume, so a seed alone doesn't reproduce a resumed fight.
- **Cost measured** (`.scratch/fork_cost.py`, four fixture fighters): `R.fork()` 14.4 µs, a hand-written status
  copy 1.3 µs, `fork()` + `resolve()` of a jab 55 µs. The 2026-10-15 profile (`next_features/13_faster_simulations.md`):
  half of a rating's time is `ai.options()` (mostly `why_not()`), 40% `ai.value()`, `resolve()` a small share.
- **V2 order**: `v2-fighter-ids` (#1) lands first: every sheet and creature instance has an `id`, and every reference
  in the state (`fight.state`'s keys, `range`, `pinned_by`, `submission_by`, `compelled.by`) is an id. Typed events
  (#4) and grapples (#5) build on this change.

## Goals / Non-Goals

**Goals:**

- No module-level fight state: a fight is a `FightState` value; the engine's functions take a state and return a new
  one; simulations need no save and restore.
- Sheets and the common pools are read-only definitions referenced by id.
- One `Command` type instead of the long positional signatures.
- A fight folder records its opening state and every change, so a fight can be replayed and undone.
- Old fight folders still open; seeded results stay the same; the game works after each task group.
- Rating and lookahead no slower than 10% (measured).

**Non-Goals:**

- Typed events (the outcome dict stays as it is: #4), grapples or derived range (#5), effect steps (#6), the AI
  asking the rules (#7).
- Immutable data structures all the way down: statuses stay plain dicts, and the rules keep mutating them inside one
  `resolve()` call (on a private copy).
- Undo on the fight screen, parallel ratings: both become small once this lands.

## Decisions

### 1. The shape of `FightState`

```python
@dataclass(frozen=True, slots=True)
class FightState:
    defs: Defs                      # read-only definitions, shared by every state of the fight (Decision 2)
    fighters: Mapping[str, dict]    # id -> status: today's current_status dict, same keys (range keyed by id)
    present: frozenset[str]         # who is in the scene now (joined, not left or fled)
    ground: tuple[dict, ...]        # the objects on the ground (today's POOL entries)
    traps: Traps                    # Traps(spent: frozenset[(x, y, i)], revealed: frozenset[cell])
    sides: Mapping[str, str]        # id -> side (default: the sheet's side, else its own id)
    env: frozenset[str]             # the scene tags
    hide_unrevealed: bool = False   # the AI's view: unrevealed hidden cells don't fire (was HIDE_UNREVEALED)
```

- Methods: `status(id)`, `fighter(id)` (a view, Decision 3), `scene()` (views of `present`, in join order),
  `replace(**changes)`, `with_status(id, status)`, `ai_view()` (`replace(hide_unrevealed=True)`), `record()` /
  `from_record()` (Decision 8).
- **A value by convention**: frozen at the top level, and nothing in the engine writes a state's dicts after it is
  built. Enforced by tests, not at run time (Decision 3, Risks).
- Statuses stay dicts with today's keys, so the rules' 195 `st(c)[...]` sites don't change. A typed per-fighter
  record (the plan's `Fighter`) is left to the changes that reshape the keys (#5 moves `range`, `pinned_by` and the
  holds into `grapples`, a new field next to `fighters`).
- **Who is in the scene**: `present` replaces "the sheets the caller passed". The CLI's state keeps entries of
  fighters not in the scene (fight-state spec, "A fighter who left"); they are in `fighters` and not in `present`.
- **Not in the state**: turn order and whose turn it is (the fight screen rolls initiative again on resume and the
  engine never checks whose turn it is), lethality, auto-play, zones, scenario objectives and waves
  (`scenario_state`), all app settings in `fight.settings`. Turn order may join later (Open questions).
- **The round is not in the state**: the engine never reads it; it is the scenario state's (`ScenarioState.round`,
  `FightApp.round_no`), saved in `fight.settings`. The plan's target lists it; it joins with the turn order (Open
  questions).
- Alternative considered: `sides` only, with `env` per command. Rejected: the fight screen's scene tags are
  fight-wide and would be passed on every call; the command can still override them (Decision 4).

### 2. Definitions: `Defs` and `Library`

- `Library(actions, objects, creatures)`: the common pools, loaded by `R.library(common=, objects=, creatures=)`
  (cached by the folders' paths, a pure function of read-only files; `R.reload_library()` clears it). It replaces
  `common_actions()`'s `_COMMON`, `_COMMON_OBJECTS` and `_COMMON_CREATURES` and the CLI's rebinding of
  `R.COMMON_PATH` by `--common` (main builds a `Library` from its arguments instead).
- `Library.pool(sheet)`: a sheet's action pool (today's `_all_actions()`), cached by the sheet's id on the library.
  Definitions never change while they are in a `Defs`, so the cache never goes stale; this replaces
  `memo_actions()` and `_ACTIONS_MEMO`. The editor, whose pool is unsaved, builds its own `Library` from its documents
  (rating already takes a `pool`).
- `Defs(sheets: Mapping[str, dict], library: Library, grid: dict)`: the sheets by id (each with `_path` when it came
  from a file), the library and the map. Joining or spawning someone makes a new `Defs` with one more sheet (a dict of
  references, cheap); states share it otherwise.
- `R.load(path)` returns the definition only: validated, `_path` set, no `current_status`. A `current_status` left in
  the file is dropped (it is read only by the migration of a pre-fight-state folder, Decision 8).
- Map caches (`_GRIDS`, `_SIGHT`, `_COVER`, `_LIT`, `_PATHS`, `_LANDING`, `_FEATURES`) stay: they memoise pure
  functions of read-only maps. `_SHOWN` (which map `fmt_cell()` names cells on) stays: narration, not fight state.

### 3. Fighter views and copy-on-resolve

`Fighter` is a small view: `Fighter(sheet, status, scene)`, with `__getitem__`, `get`, `__contains__` and `keys`
reading the sheet, `.id`, `.status` and `.scene` (the working copy it belongs to). `st(c)` returns `c.status`. So the
rules (`has()`, `mods()`, `get_range()`, `knock_down()`, ...) keep their bodies; what they reached through globals
they reach through `c.scene`: `c.scene.ground` for `POOL`, `c.scene.traps` for `trap_state()`, `c.scene.state` for
`hide_unrevealed`, the sides, the env and the grid. The few functions without a fighter (`place_pool()`,
`ground_record()`, `spawn_object()`) take the state or the working copy.

`resolve(state, command, dice)`:

1. `work = state.thaw()`: a `Scene` (private) with each present fighter's status copied by `copy_status()` (a
   hand-written copier: the top-level dict, `conditions`, `range`, `position`, `died_at`, `holding`, `compelled`,
   `submission_hold`; any other nested value through `copy.deepcopy`), the ground entries copied one level, the trap
   sets copied, and one `Fighter` per present fighter (stable identity for the whole call, so the rules' `is`
   comparisons and `id()` maps keep working).
2. Today's body (`_resolve()`, `describe_move()`, the move after, `end_turn()`) runs on the views.
3. `work.freeze()` builds the new `FightState`: the touched statuses, the absent fighters' entries shared with the
   input, a new ground tuple and new trap frozensets.

Cost: one `copy_status()` per present fighter per call, about 0.3 µs each, 2-3% of a resolved jab. Lookahead already
paid a `fork()` (14 µs) per run, so a playout of depth 1 trades one `fork()` for two thaws and comes out cheaper;
`why_not()` copies nothing (it reads) except when `to` asks for the action to be judged from another cell, which
already copies today.

Alternatives considered:

- **Persistent structures** (`pyrsistent`, `immutables`, frozen dataclasses for statuses): every one of the rules'
  mutations (`s["conditions"]["down"] = None`, `s["hp"] -= n`, ...) would be rewritten. That is change #6's territory
  if ever, and the copy costs microseconds.
- **Copy-on-write per fighter** (copy a status the first time a rule touches it): saves little at four fighters, and
  needs every write site to go through a setter.
- **Keep mutating, copy at the caller** (`fork()` everywhere): what we have; it is the bug class this change removes.

### 4. `Command`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    actor: str                              # an id (a Fighter is accepted and turned into its id)
    action: str | Mapping                   # an id in the actor's pool, or an inline action (tests, balance, the editor)
    target: str | None = None
    others: tuple[str, ...] | None = None   # the scene beside actor and target; None = everyone present
    object: int | Mapping | None = None     # an index into state.ground (a pick-up from the ground), or a new object
    compel_target: str | None = None
    to: Cell | None = None                  # the move before the action, a dash's or a drag's cell
    then: Cell | None = None                # the move after the action
    away: Cell | None = None                # where a slip-away ends
    land: Cell | None = None                # where a thrown defender lands
    env: frozenset[str] | None = None       # None = state.env (the CLI's --env overrides per command)
```

- `sides` and `grid` are no longer arguments: they are the state's (`state.sides`, `state.defs.grid`).
- `object` by index: identity (`o is POOL[i]`) doesn't survive a copy. The working copy turns the index into its own
  entry, and the "remove it from the ground only if it is a ground entry" rule (objects spec, "Picking up") reads
  "only if it is an index". The fight screen's object picker already encodes an index (`ui/fight/actions.py`,
  `R.POOL[int(v[1:])]`) and `ui/fight/auto.py` already turns the AI's object back into one; the AI's `Move` tuples
  (built by iterating `R.POOL` in `ai.options()` and `ai.moves()`) carry the index instead of the dict.
- `others`: explicit for the CLI (`--with`), `None` everywhere else.
- `Command.record()` / `from_record()`: the log's form (cells as files write them, through `cells_out()`, so levels
  survive; an inline action written whole).
- `--force` is not part of the command: it skips `why_not()` in the CLI, and the log entry carries `"forced"`.

### 5. The engine API

| Today | After |
|---|---|
| `why_not(a, actor, target, env, obj, others, compel_target, *, to, then, sides, grid, skip_base)` | `why_not(state, command, *, skip_base=False) -> str \| None` |
| `resolve(actor, a, target, obj, rng, others, compel_target, *, to, then, away, sides, grid, land)` | `resolve(state, command, dice) -> (FightState, dict)` |
| `upkeep(c, rng, grid)` | `upkeep(state, actor_id, dice) -> (FightState, dict)` |
| `cleanup(chars)` | `cleanup(state) -> (FightState, list[tuple[str, str]])` |
| `place(c, cell, chars, grid)` | `place(state, id, cell) -> FightState` |
| `set_range(a, b, r, others, grid)`, `relate(a, b, r)` | `set_range(state, a, b, r)`, `relate(state, a, b, r)` |
| `spawn_object(name, count, at, grid)` | `spawn_object(state, name, count=1, at=None) -> FightState` |
| `fork(chars)` | gone: a state is already a value |
| `load(path)` with status | `load(path)` definition only; `new_state(defs, ids, statuses=None)` |

`R.step(state, command, dice)` is `resolve()` then `cleanup()`, the unit `Session.act()`, `ai.play_turn()` and the
replay use. The view-level `why_not` (today's body, renamed `why_not_scene(a, actor, target, scene, ...)`) stays the
AI's inner loop: `ai.options()` probes every action and target every turn, and building a `Command` and views per
probe would add to the half of a rating it already is. It is engine-internal, documented in `docs/dev/ai.md`, and
`v2-ai-from-rules` decides its future.

### 6. `Session`: the one mutable thing

```python
class Session:                       # src/fights/engine/session.py
    folder: Path | None              # None: in memory (nothing written)
    state: FightState                # the current state
    log: list[dict]                  # the entries since the opening
    def act(self, command, dice, *, forced=None) -> dict      # step(), logged with the dice drawn
    def resolve(self, command, dice) -> dict                  # resolve() without the cleanup (tests), logged as an act
    def upkeep(self, actor, dice) -> dict
    def place(...); relate(...); set_range(...); join(sheet, status=None); leave(id); set_status(id, status)
    def edit(self, id) -> dict       # a fresh copy of the status, put in a new current state, for in-place setup
    def spawn_object(...); set_ground(objects); set_sides(...); set_env(...); reset(ids); use_map(grid)
    def undo(self) -> dict | None    # the entry taken back
```

- `R.open_fight(folder, grid=None, *, library=None) -> Session` replaces the global `FIGHT`. The CLI opens
  `--fight` (default `R.CLI_FIGHT`), the fight screen its folder (`creature_dir`), a tournament each match's folder.
  Nothing else opens one: rating, balance and the editor never touch a folder.
- **One commit point**: every method computes the new state with the pure functions, then `_commit(entry, state)`
  appends the entry to `fight.commands`, keeps the old state in `history` (memory) and rewrites `fight.state`
  (atomically, as today). A change that doesn't go through a method can't happen, so the log is complete by
  construction.
- `edit(id)`: for setup code (tests' arrangements, the placement screen's snapshot restore) that writes into a
  status. The returned dict belongs only to the new current state (no older state shares it); it is logged as a
  `status` entry at the next commit or save.
- `save()` writes `fight.state` alone (a session whose log is turned off, `log=False`, still saves).
- Saving without a folder raises `RuntimeError("no fight open")`, as `R.save()` does today.

### 7. The command log, replay and undo

`fight.commands` in the fight's folder, JSON lines (not `*.json`, like `fight.state` and `fight.settings`, so the
roster and the creature-name scan never read it):

```json
{"format": 1, "seed": 41, "opening": {...fight.state record...}, "sheets": {"<id>": "<absolute path>"}}
{"n": 1, "op": "place", "id": "<id>", "cell": [3, 4]}
{"n": 2, "op": "act", "command": {"actor": "<id>", "action": "jab", "target": "<id>"}, "dice": [[1, 10, 9], [1, 10, 2], [1, 4, 3]]}
{"n": 3, "op": "upkeep", "id": "<id>", "dice": [[1, 10, 6]]}
```

- **Ops**: `act`, `upkeep`, `place`, `range` (the fight screen's range key and the CLI's `range`), `join` (sheet path,
  status when not fresh), `leave`, `status` (an edit, a carried tournament status, a reset to fresh), `ground` (the
  whole ground after an object was added or removed outside an action), `sides`, `env`, `reset` (the CLI's,
  ids + empty ground), `map` (another map: everyone placed fresh, traps cleared). One function per op in
  `session.py` both applies it live and replays it.
- **Dice are recorded, not just the seed**: `RecordingDice(dice)` wraps whatever the caller passes and writes each
  draw as `[low, high, value]`; the replay hands them back through `ReplayDice`, which fails with "replay: entry 12
  drew randint(1, 6), the log has (1, 10)" on a mismatch. A seed alone wouldn't do: the fight screen's generator
  restarts on resume, and dry runs and initiative draw from it between commands. The header keeps the seed for
  reference. When `v2-named-rolls` lands (before or after this change), each draw also carries its roll's name.
- **Replay**: `R.replay(folder) -> Session`: the opening state, then every entry through its op, with the definitions
  as they are now. A sheet edited since may make the replay diverge (`ReplayDice` says where).
- **Undo**: `Session.undo()` drops the last entry; the state is the previous one from `history`, else a replay of the
  log without it. It rewrites both files. The opening can't be undone ("nothing to undo"). `fights-resolve undo`
  exposes it; the fight screen doesn't yet (Open questions).
- **What isn't logged**: dry runs, AI suggestions, initiative rolls, app settings (they change no state).
- **Crash safety**: `fight.state` records `seq` (the last entry it includes). On open, an entry past `seq` (the line
  was appended, the state not yet replaced) is replayed; a `seq` past the log's end (an older log, a deleted file)
  starts a new log whose opening is the state as it is.

### 8. `fight.state` version 3 and the migration

```json
{"version": 3, "seq": 14, "fighters": {"<id>": {"hp": 6, ...}}, "present": ["<id>", ...], "ground": [...],
 "terrain": {"spent": [...], "revealed": [...]}, "sides": {"<id>": "red"}, "env": ["wall"],
 "map": "<path, only on a map with levels, as today>"}
```

Read by `state.read_state(folder, defs)`, one migration chain, each step a function of the record:

1. **No `fight.state`, a `fight.settings`** (a folder from before fight states, today's `legacy`): the statuses come
   from the listed sheets' leftover `current_status`, else fresh.
2. **No `version`, keys are names** (before `v2-fighter-ids`): `v2-fighter-ids`' own name-to-id step.
3. **`version` 2, keys are ids** (written by `v2-fighter-ids`): `status` becomes `fighters`; `present`, `sides` and `env` come
   from the folder's `fight.settings` when it has them (the fight screen's fights), else everyone recorded is
   present, the sheets' sides, no tags (the CLI's).

The next save writes version 3. A file from the future (`version` > 3) stops with "fight.state: version 4 is newer than
this program". Cells keep today's rules (`status_cells()`, `to_cell()` / `from_cell()` with the fight's map).

### 9. Sides and scene tags leave `fight.settings`

They are engine inputs now (zone of control reads the sides, legality the tags), so they live in the state and are
logged (`sides`, `env`). `save_settings()` stops writing them; `load_settings()` still reads them from an
older file for the migration (Decision 8, step 3). `--side`, `--env` given on a resume become `sides` / `env` entries
at the start. The round stays in `fight.settings` (`round`, the scenario state's).

### 10. The AI, rating and balance

- `ai.suggest(state, actor_id, ...)`, `ai.choose(state, actor_id, ...)` and `ai.play_turn(state, actor_id, dice, ...)
  -> (state, outcome)` take a state at the boundary and build views once (`state.thaw()` without copying for read-only
  scoring: `state.view()`, views over the state's own dicts, never written). Internals keep their `actor, scene`
  arguments.
- `lookahead()`: per run `s, ev = R.step(state.ai_view(), command, Dice(seed + i))`, then `roll_on()` on states, then
  `evaluate()` on `s`'s views. Saving `R.POOL`, `R.ai_view()`, the trap reset per run and `R.fork()` go. The cache
  key (`ai.py`'s `repr([(c["name"], R.st(c)) ...]) + R.POOL names`) reads the state's fighters and ground.
- `rating.duel()`: `R.new_state(Defs(...), [x, y])`, placed with `R.place()`, played with `play_turn()`. The POOL and
  trap save/restore go: a new state has an empty ground and no traps. `duel_task()` (the worker entry) already takes
  everything in its arguments; it now takes the `Library` too, which makes parallel ratings straightforward later.
- `balance.scenario()` returns a state (and the command to analyse); `simulate()` calls `R.resolve(state, command,
  rng)` n times on the same input state. No fork, no POOL juggling.
- The editor (`ui/editor/records.py`): ratings and figures get a `Library` built from the editor's documents; the
  lock "one simulation at a time (they borrow R.POOL)" goes.

### 11. The fight screen

- `FightApp.session` (a `Session`); `FightApp.chars` becomes a property: the current state's views in roster order,
  so the read sites in `fight.py` and `ui/fight/*` (roster, map, log, turn panel) keep `c["name"]` and `R.st(c)`.
  Views are rebuilt when the state changes (one list per commit), and code that kept a view across a turn holds an id
  instead (`last_target`, `actor` -> `actor_id` where a turn crosses a commit).
- Act: `self.session.act(command, self.rng)`. The animation's `before` is the previous state (no `R.fork()`).
- Dry run: `R.step(self.session.state, command, self.rng)`, the outcome logged as DRY RUN and the returned state
  drawn; nothing to restore (the pool and trap restore go).
- Upkeep, the range key, placement (`place`, the placement screen's `u` restores its snapshot through `set_status`
  entries), joining and leaving (`join`/`leave`), spawning objects (`spawn_object`), the sides screen (`set_sides`),
  scene tags (`set_env`), a new map (`use_map`), `--reset` (a `reset` of everyone)
  are session methods.
- Map previews and stubs that built `{**c, "current_status": ...}` dicts (`fight.py` 2702, 3314,
  `ui/editor/scenarios.py` 1184, `ui/fight/tournament.py` 180) build `Fighter` views over a status instead
  (`Fighter.stub(sheet, status)`).

### 12. Scenarios, objectives, waves, tournaments

- `start_scenario()` opens the folder's session and joins the slots, presets and creatures, places them, spawns the
  ground (`spawn_object`), one entry each.
- `objectives.py` reads views (`R.st(c)` unchanged); waves join through `Session.join()`.
- Tournaments: `TournamentState.start_match()` sets the carried statuses with `set_status` entries instead of writing
  `fight["status"][n]`; `is_dead(status)` calls `R.dead_status(status)` (no fake `{"current_status": status}` sheet).
  `tournament.json` is unchanged (its statuses are the tournament's record, keyed as #1 leaves them).

### 13. The tests

- `conftest.py`: `_fight` opens a `Session` in `tmp_path / "fight"` and yields it (`R.CLI_FIGHT` still points
  there); `make_char(...)` writes the sheet, joins it to that session (`current` through `edit()`), and returns a
  **live** `Fighter`: a view whose `.status` is the session's current status for that id, so the 1 320 `make_char`
  calls and the reads `R.st(a)["hp"]` keep working across commands. `_clean_globals` keeps only the path rebinding
  that `main()` still does (`COMMON_PATH` and friends become arguments of `R.library()`, so it may go entirely).
- Mechanical rewrites, by a codemod in `.scratch/` (Python `ast` positions + text splice, keeping each file's
  newlines), then by hand for what it can't map:
  - `R.resolve(actor, a, target, obj, rng, others, ct, **kw)` -> `fight.resolve(R.Command(actor=..., action=...,
    ...), rng)` (about 460 calls; `Session.resolve()` is `resolve()` without the cleanup, as those tests expect);
  - `R.why_not(a, actor, target, env, obj, others, ct, **kw)` -> `R.why_not(fight.state, R.Command(...))` (about 160);
  - writes `R.st(a)[k] = v`, `R.st(a)[...].update(...)` -> `fight.edit(a)[k] = v` (about 290);
  - `R.POOL` -> `fight.state.ground` (reads) / `fight.set_ground(...)` (writes) (about 160); `R.TRAPS` ->
    `fight.state.traps` (about 50); `R.save(c)`, `R.save_all(...)` -> removed (the session saves at each commit) or
    `fight.save()` (about 95); `x["current_status"]` -> `R.st(x)` or `fight.edit(x)` (about 100); `R.fork(...)` ->
    the state value (28); `R.open_fight(folder)` -> a returned session (about 40, mostly `test_fight_state.py`).
- `ScriptedRNG` is unchanged (the draws happen in the same order).
- `tests/invariants.py`'s `check_sheets_unchanged()` becomes `check_defs_unchanged()` (definitions identical, by
  deep comparison, every turn), and a new `check_input_unchanged()` compares a deep copy of the input state with the
  input after every `resolve()` in the random fights.

### 14. Staging

Each task group leaves the game playable and the suite green:

1. Definitions (`Library`, `Defs`, `R.load()` still adding a status for the old callers).
2. Views and the working copy inside the engine: the rules reach the ground, traps and AI view through `c.scene`;
   the old signatures build a scene around `POOL`/`TRAPS` (kept inside `resolve.py` until group 7).
3. `FightState`, `Command` and the pure API next to the old functions, which become thin wrappers over it.
4. `Session`, `fight.state` version 3, the migration, the log, replay, undo; the CLI on top.
5. The AI, rating, balance and the editor on states.
6. The fight screen, scenarios and tournaments on the session.
7. The tests migrate; the wrappers and every global go (`POOL`, `FIGHT`, `TRAPS`, `HIDE_UNREVEALED`, `_TRAPS_VIEW`,
   `_PLACED`, `_ACTIONS_MEMO`, `_COMMON*`, `fork`, `save*`, `forget_status`, `close_fight`, `ai_view`,
   `memo_actions`); a layout test keeps them gone.

## Risks / Trade-offs

- **A rule that writes into something the copier didn't copy** (a nested dict of a status, a ground entry's tags)
  would change the input state. Mitigation: `copy_status()` falls back to `deepcopy` for keys it doesn't know;
  `check_input_unchanged()` runs after every resolve of the random fights (`tests/test_invariants.py`) and of the
  hypothesis tests.
- **Stale views**: code that keeps a `Fighter` from before a commit reads an old status. Mitigation: the app holds
  ids across commits; the live views tests get from `make_char` always read the current state.
- **The test migration is large** (about 1 300 rewritten call sites). Mitigation: the codemod does the mechanical
  part; the old signatures stay as wrappers until group 7, so tests migrate file by file with the suite green.
- **Speed**: two thaws per playout instead of one fork; `Command` objects per AI move. Mitigation: measured before and
  after (tasks 0.2 and 9.1), within 10%; the AI's inner legality loop stays view-level.
- **Replay diverges after a sheet edit**: the log replays with the definitions of now. Accepted: undo says where it
  can't go back past, and `fight.state` (not the log) is what a resume reads.
- **`fight.settings` and `fight.state` both written per turn**: as today, each atomically; they hold disjoint keys
  now.
- **Two files per change** (`fight.commands` append + `fight.state` replace): the `seq` check repairs the gap a crash
  can leave (Decision 7).

## Migration Plan

- Old `fight.state` files and pre-fight-state folders load through the chain in Decision 8 and are written in
  version 3 at the next save; nothing has to be run by hand. `data/logs/` (54 entries on the author's machine) keeps
  resuming.
- `fight.settings` written before this change keep their `sides` and `env`; they are read once into the state
  and left out of the next write.
- A fight folder without `fight.commands` starts its log at the first open after this change (its opening is the
  migrated state); undo can't go back past it.
- Library users: `R.load()` gives a definition; `R.open_fight()` returns a `Session`; `docs/dev/cli.md`'s library-use
  paragraph is rewritten.
- Rollback: the branch `v2` keeps `main` as it was; a version-3 file is not read by `main` (it stops with its usual
  "expected an object with status" message).

## Open Questions

- **Undo on the fight screen**: a key (`ctrl+z`?) that takes the last turn back, with a log line "# undone: ..." in
  `log.txt` (the text log is append-only). Proposed as a follow-up on `v2` once this lands; the author may prefer it
  here.
- **Turn order and round in the state**: initiative, whose turn it is and the round would let a resume go on with
  the same order and an undo go back to the right actor and round. Left out to keep the scope (the engine reads
  none of them); it would be three fields and a `turn` op, and `ScenarioState.round` would read the state's.
- **`scenario_state`** (objectives met, waves arrived) stays in `fight.settings`, so undoing past a wave's arrival
  leaves the wave marked as arrived. Fine without fight-screen undo; to settle with it.

## Assumptions about the other V2 changes

- **`v2-fighter-ids` (#1), merged first**: every loaded sheet and creature instance has an id (`R.fid(c)`, kept in memory as `c["_id"]`: the sheet file's stem); the
  status references (`range`, `pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by`) and `fight.state`'s
  `status` keys are ids; it ships the name-to-id migration of an older `fight.state`, which Decision 8 chains. If it
  keys `sides` in `fight.settings` by id too, step 3 reads them as they are.
- **`v2-named-rolls` (#2), either order**: `dice` is whatever object the engine draws from at the time (a
  `random.Random`-like today). `RecordingDice` / `ReplayDice` wrap that interface; whichever change lands second adds
  the roll's name to each recorded draw. `ScriptedRNG` is untouched here.
- **`v2-typed-events` (#4)**: takes the outcome dict this change leaves as it is, and the second element of
  `resolve()`'s return value becomes its event list. The log stores no outcomes, so it doesn't change.
- **`v2-grid-relations` (#5)**: adds `grapples` next to `fighters` in `FightState` (and to the version-3 record, as
  version 4 with a migration) and removes `range` from the statuses and `relate()` / `set_range()` from the API and the
  log's `range` op (a `range` entry in an older log replays as a placement).
- **`v2-ai-from-rules` (#7)**: decides whether the view-level `why_not_scene()` stays the AI's inner loop.
