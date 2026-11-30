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

**The audit (task 2.1).** `potential(c, scene, env, sides, lethal, grid)` reads, through `moves(cells=POTENTIAL_CELLS,
intents=False, movers=False)` and a shallow, neutral `value()` per targeted move:

| Read | Where | Within the radius, or in the key |
| --- | --- | --- |
| `c`'s status, sheet, style | everywhere | key: its status as text, `style_for(c)` (the actor's `playing_as()`, `neutral_styles()`), the definitions by id |
| who is a foe | `real_foe()`, `allied()`: sides, sheets | key: `sides`, the home scene's sides, the definitions |
| **every foe's status, wherever** | `options()` over every foe: `taunt` and `fear` (the common pool, `apart`, any distance in sight), any gun (`shoot`); `_done_and_focus()` (HP), `harmless_last()`, `by_attitude()` (who fights back), `exposure()` / `foe_rows()` (a shooter within `THROW_RANGE` of any cell), `in_the_way()` (a path search with no limit) | **key: every non-ally's whole status, wherever it stands.** Sight has no radius, and testing it from every cell the fighter could reach costs more than the potential: no foe is left out |
| allies next to a target | `R.flank_ally()`, a held ally (`_holds_ally()`) | key: an ally within `FLANK_GAP` (2) of any foe, footprints added |
| allies in the way | `R.reachable()` (occupied cells), `then_cells()`, a throw's landing | key: an ally within `potential_radius()`: speed + `R.jump_reach()` + footprint + `THROW_RANGE` + `POTENTIAL_MARGIN` (3) |
| allies an area catches | `area_moves()` / `area_parts()` from where `c` stands | key: the radius grows to the farthest usable area's aim range + size + `R.precision_spread()` + footprint |
| allies a barrage's wild shells catch | `with_splits()`, `share_hits()` (targets anywhere) | key: every ally whole when `c` can use a spread action |
| allies anywhere | `leader_of()` (cell, down, attitude), `trap_worth()` / `menace()` (a fixture's threat to the side), `in_the_way()` (paths past everyone) | key: a far ally's cell, whether it is down, whether it can act; every ally whole with a fixture in the scene or levels on the map |
| the scene's members | the foes list, the targets' order, the "someone fights back" test | key: the members' ids, in order |
| the fight beyond the scene | `R.reach_of()` through `R.scene_statuses()` (the origin state's fighters) | key: those within the radius, whole |
| ground, grapples, traps | `R.ground_of()`, clinch and hold relations, `cells_harm()` with the hidden-trap view | key: the home scene's ground, grapples and traps as text, `hide_unrevealed`, `R.trap_state()` |
| env, lethality, attitudes, goals, the map | `usable()`, `done_with()`, `by_attitude()`, `goal_view()` / zone fields, sight, cover, paths | key: env, lethal, the overrides in force (`_ATTITUDES`, `_GOALS`, `_ALL_AGGRESSIVE`), the map by id |
| `area_scene_in()`, a march (`_MARCH`) | `catchable()`, `trap_worth()` | not cached while in force (computed every time) |

The wider key than the design expected: every enemy, wherever. The design's measurement (394 distinct of 852 calls)
bounded the radius of a melee fighter by its blows and forgot the words, which every humanoid has and which reach
anyone in sight; and the 852 calls held only 426 distinct whole scenes (the same scene asked twice). Measured again
with the key as built: 404 distinct keys for those 426 scenes, so within one pick the key saves little; the hits
come from scenes that come back (the next fighter's pick, the same pick asked again) and from the allies left out
(see Results).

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

## What changed in practice

- **The key holds every enemy** (Decision 1's audit): the words and the guns reach anyone in sight. The locality is
  the allies': a far ally counts by its cell and whether it is down or can act. An area action the fighter can use
  widens the radius to what it catches; a spread action, a fixture in the scene or levels on the map put every ally
  in whole.
- **The check mode compares the units too**, and it found two per-suggestion memos of `situation()` that weren't
  pure, which a lasting cache would have turned into picks that depend on what was asked before:
  `in_the_way()`'s memo returned the fixture of an earlier working copy (never `is` one of the scene asked about: the
  trap wasn't left out of the foes); it now keeps the fixture's id and gives back the scene's own. `pushers()` and
  `shove_exposure()` keyed on `id()`s of working-copy fighters that a later copy could reuse; the objects are now kept
  with the entry. Neither moved the frozen snapshots (no fixture in them).
- **`_CACHE`, `expect._CACHE`, `_MARCH` and `_NEUTRAL_STYLES` are `ContextVar`s too**, not only `_WORK`: two
  suggestions in two threads shared them the same way (the first to finish emptied the other's memo).
- **The fight's definitions travel by name to the workers** (`pickle`'s `persistent_id`): the map, the library and
  the sheets are pickled once in the caller and unpickled once per worker. Unpickling them for every task left each
  worker's map caches (paths, sight, cover) cold on every task and held every copy alive in them.
- **`LiveFighter` pickles as a plain `Fighter`** of the session's current state: `action_ai_suggest()` (and the
  tests' fighters) pass the session's live views, which had no pickling, so every task failed and the call fell
  back to in-process, silently. The pool tests count the tasks whose values came back (`PlayoutPool.played`).
- **Moves stay the unit of work.** Splitting a move's runs into chunks (four tasks a worker) was tried: no faster on
  the Battlefield (2.09 / 1.63 s for the first two picks by move, 1.93 / 1.78 s by chunk), since the chunks lose the
  potentials the runs of one move share.
- **The tests' big scene** is `bench_grid.big_scene()` (the fixture roster in two lines, every fourth fighter with a
  pistol, a cyclops behind each line) on `big_map()`, 30 fighters, with `FIGHT._replace(runs=4)` (the pruned path, a
  test's time). The conftest sets `FIGHTS_AI_JOBS=1`, so no fight screen of the suite starts a pool.

## Results

The user's Battlefield (82 fighters, a copy of the fight folder; FIGHT, the turn's actor Rifleman 64, then the next
five fighters in the turn order), this machine (8 cores, 4 workers):

| | Rifleman 64 | the next five picks |
| --- | --- | --- |
| before (main) | 4.48 s | 4.15, 4.01, 2.94, 3.89, 1.94 s |
| in-process, a new cache per pick | 4.51 s | 4.18, 4.03, 2.99, 3.95, 1.98 s |
| in-process, one lasting cache (the fight screen) | 4.68 s | 4.26, 4.17, 3.10, 4.01, 2.05 s |
| the same picks again, the cache warm | 1.13 s | 1.90, 1.40, 0.99, 1.69, 0.17 s |
| the pool, new workers | 2.20 s | 1.68, 2.31, 1.32, 1.56, 1.21 s |
| the pool, the same picks again | 1.78 s | 1.44, 1.92, 1.10, 1.54, 0.88 s |

Every pick identical to main's (moves, order, scores as `repr`, `cut` marks), in-process and on the pool, the
in-process ones in check mode. The lasting cache's hit rate over the six picks: 40% (1,157 of 2,919 lookups; 23% in
the first pick, about half in the second). The goal of 1.5 s on the pool isn't met (1.8 to 2.2 s): a pick on the pool
waits for its slowest move's ten runs, and the probes and the ranking stay in the caller (about 0.3 s).

`tests/bench_grid.py --big` (80 fixture fighters, check mode first): in-process 10.0 s (8.8 s on another run), the
same pick with the cache warm 6.8 s (72% hits), on the pool 3.8 s, the next fighter's pick on the warm pool 3.7 s.
