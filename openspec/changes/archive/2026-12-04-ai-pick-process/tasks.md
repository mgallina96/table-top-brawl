## 1. The pick process (engine)

- [x] 1.1 `playpool.py`: factor the definitions-by-name bookkeeping (`_named()`, the kept pickles, `_Pickler` /
      `_Unpickler`, the worker's `_CONSTS`) into helpers the pick process can share; the pool's behaviour and its
      tests unchanged
- [x] 1.2 New `src/fights/engine/pickproc.py`: `PickProcess` (one spawned `ProcessPoolExecutor` worker, quiet, with a
      shared `multiprocessing.Event` handed in by the initializer), `jobs`-style switch `FIGHTS_AI_PROCESS`
      (`0`/`false`/`off`: none), `shared()` (start on first use; None when off, failed or broken), `ready()` (only if
      up, never starts), `warm_up()` (start in a background thread), `start_tracker()` covered by the pool's
- [x] 1.3 The worker's task: definitions unpickled once and kept, the scene and the inputs' values unpickled, the
      lasting `PotentialCache` per caller's token (bounded like the pool's `WORKER_CACHES`), `ai.suggest()` under the
      context `playout_context()` carries, with `pool=playpool.shared()` of the worker's own process and the shared
      event as `cancel`; the event cleared at each task's start
- [x] 1.4 The ranking pickled back with `persistent_id`s for the task's scene fighters (by index) and the named
      definitions, unpickled by the caller against its own scene and kept definitions; `Cancelled` travels back as
      `Cancelled`
- [x] 1.5 `PickProcess.suggest(inputs, scene, cache, cancel)`: submit, wait polling the future and the caller's
      `threading.Event` (setting the shared event on cancel), return the ranking; `BrokenProcessPool` / `OSError` /
      pickling errors mark it broken (dropped by `shared()`), any other task error returns None for an in-process
      retry of this call (logged at info)

## 2. The fight screen uses it

- [x] 2.1 `auto.py`: `Inputs.suggest()` takes the pick process (or None) beside the pool; with one, it sends the call
      there and falls back in-process (with the pool) on None; `AutoPlay.think()` passes `pickproc.shared()`
- [x] 2.2 `logic.py`: `action_ai_suggest()` passes `pickproc.ready()`; the fight's `start()` calls `pickproc.warm_up()`
      where it calls `playpool.warm_up()` today, and warms the screen's pool only when the pick process is off
- [x] 2.3 `stream.py`: the stream worker's `inputs.suggest()` passes `pickproc.shared()` and its cancel flag
- [x] 2.4 `fight.py` `main()` (and the web host's start): the tracker started before an app owns stderr when the pick
      process is on, as for the pool

## 3. Tests (one per spec scenario)

- [x] 3.1 `tests/conftest.py`: `FIGHTS_AI_PROCESS=0` by default; `tests/test_pickproc.py` makes one pick process per
      module (fixture), small fixture scenes only
- [x] 3.2 Fight-screen picks run in a pick process: a pick leaves the screen's process (the process's task count, and
      a patched in-process `ai.suggest` never called); the suggest key never waits for start-up
- [x] 3.3 A pick from the process equals the pick in-process: same ranking (30-fighter fixture scene, pruned
      `FIGHT`); the caller's own objects (`target is`, `action is`); a seeded fight unchanged (presenter harness, four
      AI-played fighters, 20 turns, `fight.commands` equal)
- [x] 3.4 The playout pool lives in the pick process: no pool created in the screen's process
- [x] 3.5 A cancelled pick stops in the process: cancelled while computing, then the next pick returns
- [x] 3.6 Falls back: switched off; a broken process (worker killed) falls back and later picks don't use it
- [x] 3.7 `fight-ai` "Big suggestions play out on persistent workers": its existing tests still pass (`test_playpool.py`)
- [x] 3.8 `tests/select.py` RULES: `src/fights/engine/pickproc.py` selects the same areas as `playpool.py`; the
      selection stays within the budget

## 4. Check and docs

- [x] 4.1 Measure on the grocery store fight (a `.scratch/` script, not a test): the screen's latency for `m` while a
      mid-fight pick runs, with and without the process; the pick's time with and without it (pickling cost in
      milliseconds); report the numbers in the PR
- [x] 4.2 `docs/dev/ai.md`: the pick process beside the pool (why a process, what crosses by name, the cancel event,
      the fallbacks, the test switch); the AI turn stream's note that only its suggestions moved
- [x] 4.3 `docs/manual/command-line.md`: `FIGHTS_AI_PROCESS` next to `FIGHTS_AI_JOBS`
- [x] 4.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green within the
      budget
