## 1. The work count

- [x] 1.1 `ai.py`: `_WORK` becomes a `ContextVar[list[int] | None]`; `suggest()` sets it with a token and resets it;
      every reader (`value()`, `evaluate()`, `roll_on()`, `lookahead()`, `lookahead_exact()`, `_near_*()`,
      `suggest_near()`) goes through `_WORK.get()`
- [x] 1.2 Test (Two threads at once): two pruned `FIGHT` suggestions in two threads finish and each equals its
      single-threaded result

## 2. The potential's key

- [x] 2.1 Audit `potential()`'s call tree (`moves()` with `cells=POTENTIAL_CELLS, intents=False, movers=False`,
      `options()`, `legal()`, `R.why_not_scene()`, shallow `value()`, `area_moves()`, `share_hits()`, path fields,
      sight and cover) for every read of the scene, the state and the map; write the list down in `design.md`
      (Decision 1) with, for each, why it is within the radius or what of it goes in the key
- [x] 2.2 `potential_key(c, scene, env, sides, lethal, grid)`: the fighter's own part, the fighters, grapples, ground
      and terrain within the radius, and the scene-wide facts (the `ContextVar`s in force, sides, lethality, env, the
      map's identity, the "someone fights back" tests); cheap to build (tuples, no `repr` of whole statuses where a
      smaller digest says the same)
- [x] 2.3 `PotentialCache`: key → (potential, units), LRU past `POTENTIAL_CACHE_SIZE` (20,000); a hit charges the
      units (the `ChargedCache` rule, which it replaces); check mode (`FIGHTS_AI_CHECK_CACHE=1`) recomputes on a hit
      and raises naming the fighter and the differing key part
- [x] 2.4 `evaluate()` uses `potential_key()` with a `PotentialCache` (a plain dict cache from older callers keeps
      working); `situation_key()` removed if nothing else needs it
- [x] 2.5 Tests: A far change keeps the potential; A foe walking into reach changes it; A grapple or a dropped object
      nearby changes it; The check mode catches a stale entry; The cache is bounded

## 3. The lasting cache

- [x] 3.1 `suggest()`, `suggest_near()`, `_near_sampled()`, `play_out()` take `cache=` (None: a fresh
      `PotentialCache` per call, as today)
- [x] 3.2 The fight screen (`src/fights/present/fight/logic.py`, `auto.py`): one `PotentialCache` per fight, new on
      a new fight, a reset or a resume; passed by `think()` and `action_ai_suggest()` (the worker thread only reads
      and adds: one suggestion at a time, `thinking` already guards it)
- [x] 3.3 A fixture scene for big fights in `tests/fixtures/data/` (or built in the test from fixture sheets): about
      30 fighters on two sides on a map large enough to prune, shooters with long reach and a big creature with a
      footprint
- [x] 3.4 Test (A warm cache changes nothing): three other fighters' suggestions with one cache, then a fourth equals
      its no-cache suggestion (moves, order, scores, `cut`), in check mode

## 4. The pool

- [x] 4.1 `src/fights/engine/playpool.py`: `jobs()` (`FIGHTS_AI_JOBS`, default `min(4, cpu_count - 1)`), `shared()`
      (lazy, `spawn`, warmed workers, `atexit` shutdown, None on 1 job or after a failure), `close()`, and the
      worker's task: re-enter the context (`situation()`, `R.ai_view()`, `playing_as()`, `attitudes_in()`,
      `goals_in()`, `area_scene_in()`), run `lookahead()` with the worker's own lasting `PotentialCache`, return the
      run values; one pickle of `(r, actor, scene, kwargs, context)` per task
- [x] 4.2 `play_out()` with `pool=`: the race stage, the leaders' rest and the promoted move as tasks, one per move,
      results in task order, scored and ranked exactly as in-process; `BrokenProcessPool` (or any pool error) →
      in-process for this call, and `shared()` drops the pool
- [x] 4.3 `suggest()` takes `pool=`; `suggest_near()` hands it on only when the scene is pruned; the exact playouts
      ignore it
- [x] 4.4 The fight screen passes `playpool.shared()`; it calls `shared()` when a fight with more than `SMALL`
      fighters opens (off the main thread or before the app runs), and the resource tracker is started before
      Textual owns stderr (as `editor.py` does for ratings)
- [x] 4.5 Tests (one module, a 2-worker pool shared by its tests and closed at the end): The pool changes nothing;
      One job means in-process; A broken pool falls back; Small scenes stay in-process

## 5. Measure

- [x] 5.1 `tests/bench_grid.py`: a big-fight case (80 fighters, long-reach shooters, two big creatures; built from
      the fixtures, `--shipped` for the real sheets) timed in-process cold, in-process with a warm lasting cache, and
      with the pool; run in check mode by default; a `TARGETS` entry for it
- [x] 5.2 Re-time the user's Battlefield pick with `.scratch/aiperf/prof.py` (a copy of the fight folder, if one is
      in `data/logs/`; skip if not) and put before/after figures in `design.md` (Results)
- [x] 5.3 `uv run pytest tests/test_frozen_ai.py` passes without a refreeze (the picks must not move)

## 6. Docs

- [x] 6.1 `docs/dev/ai.md`: the potential's key and why it is exact (the audit's rule: a read is within the radius or
      in the key), the check mode, the lasting cache and its owner, the pool (when it is used, determinism, why moves
      are the unit, the fallback), `_WORK` as a `ContextVar`; the "Budgets and the work limit" section says hits
      charge their units
- [x] 6.2 `docs/manual/command-line.md`: `FIGHTS_AI_JOBS` (and `FIGHTS_AI_CHECK_CACHE` as a debugging switch) next to
      `FIGHTS_SETTING`
- [x] 6.3 `tests/select.py` `RULES`: `playpool.py` selects the new tests; the selection stays within the budget
- [x] 6.4 ruff format and check; `uv run python tests/select.py --run` green
