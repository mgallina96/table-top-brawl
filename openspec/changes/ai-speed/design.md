## Context

A pruned `FIGHT` suggestion (`suggest()` → `suggest_near()` → `_near_sampled()`) ranks the moves, probes the cost of
one playout (`lookahead(runs=1)`, then one rolled out to `budget.depth`), decides from the work units (`_WORK`)
whether to cut, then calls `play_out()`: every top move gets `RACE_RUNS` runs, the leaders that aren't yet `apart()`
get the rest, and a promoted move (`promoted()`) is played out last. Every run ends in `evaluate()`, whose position
term sums `potential()` over the playout's scene; `potential()` is a full `moves()` + `value()` pass for one fighter.

Measured on a copy of the user's Battlefield fight (82 fighters, Rifleman 64 to move, `.scratch/aiperf/prof.py`):
4.5 s a pick, 96% in `play_out()`, 76% in `potential()` (852 calls for 17 fighters; 394 distinct by the fighter's own
surroundings). The potential cache is a dict keyed by `(situation_key(scene), fid)`, where `situation_key()` is every
fighter's id and status plus the ground and the grapples, so any change anywhere misses for everyone; a
`ChargedCache` lives for one `_near_sampled()` call. The pick was not cut (`MAX_UNITS` 15,000 not reached).

Facts that shape the design:
- The playouts are deterministic: run `i` of every move uses `Dice(seed + i)` and plays on its own working copy of the
  state; nothing a run does is seen by another run or another move, except through the potential cache, which is a
  memo of a pure function.
- `_WORK` is a module global set and restored by `suggest()`. Once `play_out()` starts, nothing reads `_WORK` to
  decide anything: the cut is decided before it (`_near_sampled()`, `_cut_to_budget()`).
- Pickling a whole 82-fighter scene (fighters share one `Scene`, which holds the `FightState`) takes about 2 ms and
  400 KB; the map about 0.4 ms and 70 KB. A suggestion's `r` dict references the scene's fighters and the actor's pack
  objects; pickling `(r, actor, scene)` in one `dumps` keeps those identities.
- The engine already runs a `ProcessPoolExecutor` for ratings (`rating.pool_for()`, `duel_task()` with everything in
  its arguments); the editor starts multiprocessing's resource tracker before Textual owns stderr.
- The machine is 8 cores, CPython 3.14 with the GIL: threads would not run the pure-Python AI in parallel.

## Goals / Non-Goals

**Goals:**
- The Battlefield pick above at 1.5 s or less with the pool (about 3×), and noticeably faster in-process too.
- Picks identical to today's: same order, same scores, for any worker count, cache state or history of the fight.
- The frozen AI snapshots unchanged; duels, ratings and small scenes untouched (in-process, no pool).

**Non-Goals:**
- Changing the work limit's accounting (counting cost instead of calls): it would change picks.
- Free-threaded Python, threads for the AI, or parallel ratings changes.
- Parallel exact playouts (`Budget.exact`, off by default): they keep running in-process.

## Decisions

### 1. A potential's cache key is what that potential can read

`potential(c, scene, env, sides, lethal, grid=)` runs `moves(c, foes, acts, ..., cells=POTENTIAL_CELLS,
intents=False, movers=False)` and `value(..., shallow=True, style=NEUTRAL)` on each targeted move. The new key,
`potential_key(c, scene, ...)`, is built from:
- `c`'s id, status (`R.st(c)`), cell and footprint, held object and pack;
- for every fighter in `scene` within `c`'s *radius*: id, cell, status, held object (the radius: `far_reach(c, scene,
  grid)` plus `R.speed(c)` plus the footprint, plus a margin for a target's footprint), and the grapples touching them;
- the ground objects and the terrain state (spent and revealed traps, fires, anything `state.terrain` or the cells'
  live effects hold) within that radius;
- the scene-wide facts the pass reads: sides, lethality, attitudes and goals in force (the `ContextVar`s), env, the
  map's identity, and any "is there someone in the scene who..." test (`by_attitude()`'s "someone who fights back",
  `harmless_last()`).

The implementer audits `potential()`'s call tree (`moves()` with those flags, `options()`, `legal()`,
`R.why_not_scene()`, `value()` shallow, `area_moves()`, `share_hits()`, path fields) for every read of the scene, and
each read is either inside the radius or in the key. A read that can reach the whole map (a path search to the
nearest enemy, a sight test across the map) puts what it depends on in the key (for instance every fighter's cell
when paths are searched past the radius), never an approximation: correctness first, hit rate second. The radius is
a bound to prove in the audit, not a tuning knob.

Alternatives: keeping the whole-scene key and only making the cache last longer (misses every run, since every run
changes some HP); a key of the fighter's own status only (fast, wrong: a foe walking into reach changes the
potential).

### 2. A safety net: the check mode

`FIGHTS_AI_CHECK_CACHE=1` makes every hit recompute the potential and raise if the value differs, naming the fighter
and the part of the scene that differed from the stored key's (the key's parts are kept beside the value in check
mode). The equivalence tests and `bench_grid.py` run with it; normal play does not.

### 3. A lasting, bounded cache

`PotentialCache` (in `ai.py`): a dict of key → (potential, work units), least-recently-used eviction past
`POTENTIAL_CACHE_SIZE` entries (20,000: an entry is a float and a key of about 30 tuples). It replaces `ChargedCache`
and keeps its rule: a hit charges the stored units to `_WORK`, so the probes in `_near_sampled()` measure the same
cost with or without a warm cache and the work limit cuts in the same places. `suggest()` and `play_out()` take
`cache=` (None: a fresh one for the call, today's behaviour). The fight screen owns one per fight (`FightLogic`,
created with the fight, dropped on a new fight, a reset or a resume) and passes it from `think()` and
`action_ai_suggest()`. Undo needs nothing: the key is the situation, not the turn.

`evaluate()`'s per-call `scenes` and the probe's cache use the same object, so the probe's potentials serve the
playouts as today.

### 4. `_WORK` as a `ContextVar`

`_WORK: ContextVar[list[int] | None]`; `suggest()` sets it with a token and resets it, readers do
`w = _WORK.get()` and `if w is not None: w[0] += n`. The list stays mutable so nested calls in one context share the
count, as today. A worker thread (the fight screen's `think()`) starts its own context; a pool worker sets its own per
task.

### 5. A persistent pool of playout workers

`src/fights/engine/playpool.py`:
- `shared() -> PlayPool | None`: the process-wide pool, created on first call with `jobs()` workers
  (`FIGHTS_AI_JOBS`, default `min(4, os.cpu_count() - 1)`, at least 1); None when `jobs()` is 1 or less, or when
  starting failed once (logged, then in-process for the rest of the program). Shut down at exit (`atexit`), and
  `close()` for tests.
- `PlayPool.lookaheads(tasks) -> list[list[float]]`: each task is `(r, actor, scene, kwargs, context)` with the
  context the worker must re-enter: `situation()`, `R.ai_view(actor)`, `playing_as(actor, style)`,
  `attitudes_in()`, `goals_in()`, `area_scene_in()`, and the scene-wide state any of them reads. One `pickle` per
  task of the tuple keeps the identities `r` relies on. The worker runs `lookahead()` with its own process-wide
  `PotentialCache` (keyed exactly as in-process, so it is valid across tasks and turns) and returns the run values.
  Results come back in task order.
- Workers use the `spawn` start method (macOS default; no fork of a Textual process) and are warmed on creation (each
  imports `fights.engine.ai` and loads the setting's library), so the first big suggestion doesn't pay the imports.
  The fight screen calls `shared()` when a fight with more than `SMALL` fighters opens, so the start-up happens
  before the first auto turn. The resource tracker is started before Textual owns stderr, as the editor does for
  ratings.

`play_out()` takes `pool=None`. With a pool, the race stage sends one task per top move (`runs=stage`), then one per
leader for `first=stage`, then the promoted move; the values are added and ranked exactly as in-process. Moves are
the unit of work (3 to 5 tasks a pick): splitting by runs would need per-run tasks and more pickling for no gain at
`SEARCH_TOP` 3 and 4 workers. The probes stay in-process (they decide the cut and are two runs).

`suggest()` takes `pool=`; `suggest_near()` passes it to `_near_sampled()` only when the scene is pruned (`pruned`
true). The fight screen passes `playpool.shared()`. Nothing else does: `choose()`, `play_turn()`, `rating`,
`playout.skirmish()`, `difficulty`, the CLI and the tests stay in-process, so a rating worker never starts a pool of
its own.

Alternatives: threads (no gain under the GIL); free-threaded 3.14t (shared memory, but every module-level cache in
`ai.py`/`resolve.py` must be made thread-safe and the dependencies vetted: a later option); a pool per suggestion
(about a second of spawn and imports each time).

### 6. Equivalence is the test

- A test scene from the fixtures, big enough to be pruned (`tests/fixtures/data/`: about 30 fighters, two sides,
  shooters, a big creature with a footprint), on which `suggest()` gives identical ranked output (actions, targets,
  destinations, scores, `cut`) with: no cache; a warm lasting cache from earlier suggestions of other fighters; and a
  pool of 2 workers.
- A potential test: after an unrelated change far from a fighter (another fighter loses HP or moves beyond the
  radius), the lasting cache hits; after a change within the radius (a foe steps into reach, a grapple, an object
  dropped next to it) it misses; and the cached value equals a fresh `potential()` in each case, in check mode.
- `_WORK` in two threads: two suggestions at once both finish and each one's work count is its own.

## Risks / Trade-offs

- [The key misses a read and a cached potential is stale] → the audit, the check mode on in the equivalence tests
  and the benchmark, and the frozen snapshots; a stale potential is a quiet wrong pick, so the check mode is part of
  the bench run's default.
- [Spawning workers while Textual owns the terminal] → start the resource tracker before Textual (as the editor
  does), workers never write to stdout/stderr, the pool is created by `shared()` from a worker thread or before the
  app runs.
- [Workers' memory] → 4 processes with the engine and a 20,000-entry cache each: tens of MB. Acceptable; the size
  is a constant.
- [The pool's overhead on a small pruned scene] → pickling is about 2 ms a task; a pruned scene's pick is 0.3 s and
  up, so the pool never loses by much. Scenes at or below `SMALL` never use it.
- [A worker dies] → `BrokenProcessPool` makes `shared()` drop the pool and the call fall back to in-process for that
  suggestion and the rest of the program; the pick is the same.
- [A test spawning processes is slow] → one test with a 2-worker pool, the pool shared by the module's tests and
  closed at the end; the rest of the tests stay in-process.
