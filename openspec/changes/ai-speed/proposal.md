## Why

On the Battlefield, once the second mech is on the map (82 fighters), one rifleman's auto-play pick takes 4.5 s. A
profile of that pick (`AI.suggest(..., budget=AI.FIGHT)` on a copy of the fight folder) puts 96% of it in the
playouts and about 76% in `potential()`: at the end of every playout run `evaluate()` asks each fighter in view what
the best they could do from where they stand is (a `moves()` and `value()` pass, about 4 ms a fighter). The cache that
should spare that work is keyed on the whole scene (`situation_key()`), so one HP lost anywhere invalidates every
fighter's entry: in one pick, 852 `potential()` calls for 17 fighters, of which only 394 differed in the fighter's own
surroundings, and none of it survives to the next turn. The work limit (`MAX_UNITS`) doesn't help: it never cut that
pick. And the playouts run one after the other on one core of eight.

The fix must not change what the AI decides: same picks, same scores, same seeds.

## What Changes

- **A potential is cached on the fighter's own surroundings.** The key of a fighter's potential becomes what that
  potential can actually read: the fighter's own state and cell, the fighters, ground objects and grapples within
  the fighter's reach plus one move, and the few scene-wide facts `moves()` reads (who fights back, the fight's
  sides, lethality, attitudes, goals, env, the map). Anything beyond that radius can't change it, so the cached value
  is the one a fresh call returns.
- **The cache lasts the fight.** The fight screen keeps one potential cache for the whole fight and passes it to
  every suggestion (auto-play and `i`), bounded in size, so the potentials of the fighters a turn didn't touch are
  reused by the next fighter's pick. A hit still charges the work units the computation cost (as `ChargedCache` does
  now), so the work limit cuts exactly where it did.
- **The playouts run on persistent worker processes.** A pool of worker processes, started once (on the first big
  suggestion) and kept for the program's life, plays the played-out moves' runs in parallel: each move's runs (the
  race stage, then the rest for the leaders, then a promoted move) go to a worker with the scene, and come back as the
  same list of run values the in-process `lookahead()` returns. The dice are the runs' own seeded `Dice(seed + i)`, so
  the values, and the pick, are the in-process ones. Each worker keeps its own lasting potential cache. Only a
  pruned `FIGHT` suggestion (more than `SMALL` fighters near) uses the pool; duels, ratings, tests and small scenes
  stay in-process, and the pool is off when the worker count is 1 or the pool can't start.
- **The work counter is per call, not module-wide.** `_WORK` becomes a `ContextVar`, so two suggestions in two
  threads (or a worker and its caller) never share or reset each other's count. Today a suggestion in another
  thread while the fight screen's worker thinks fails with `TypeError: 'NoneType' object is not subscriptable`.
- **A setting for the worker count.** `FIGHTS_AI_JOBS` (environment): the number of playout workers, default
  `min(4, cpu_count - 1)`; `1` (or `0`) keeps everything in-process.
- **A benchmark of a big fight.** `tests/bench_grid.py` gets a battlefield-like case (80 fighters, shooters with long
  reach, two big creatures) timed in-process and with the pool, so the gain is measured and kept.

Not in this change: making the work limit count a call's cost rather than calls (it would cut more in big fights and
so change picks), and free-threaded Python (real threads with no copying; a bigger migration, later if the pool isn't
enough).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-ai`: suggestions in big fights reuse potentials across the fight and play out in parallel, with picks
  identical to the in-process, uncached ones; the work counter is per call.

## Impact

- `src/fights/engine/ai.py`: `situation_key()` / `evaluate()`'s cache (a local key per fighter, a lasting bounded
  cache type), `_WORK` as a `ContextVar`, `play_out()` handing runs to the pool, `suggest()` taking the cache and the
  pool.
- A new engine module for the pool (`src/fights/engine/playpool.py`): the persistent `ProcessPoolExecutor`, the worker's
  task (rebuild the context: situation, AI view, style, attitudes, goals, area scene; run `lookahead()`), shutdown at
  exit. No Textual.
- `src/fights/present/fight/auto.py`, `src/fights/present/fight/logic.py`: the fight's lasting cache, passed with the
  pool to `AI.suggest()`.
- `tests/bench_grid.py`: the big-fight case. `docs/dev/ai.md`: the cache's key and why it is exact, the pool, the
  `ContextVar`. `docs/manual/command-line.md`: `FIGHTS_AI_JOBS`.
- No data, no screen, no AI decision changes: the frozen snapshots stay as they are.
