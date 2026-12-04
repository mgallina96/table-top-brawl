## Context

A fight screen's AI pick is `Inputs.suggest()` (`src/fights/present/fight/auto.py`), called from three places:

- `AutoPlay.think()`: the auto turn's pick, in a worker thread (`FightLogic.in_worker()`), with
  `pool=playpool.shared()` and the fight's lasting `FightLogic.potentials`;
- `FightLogic.action_ai_suggest()`: the suggest key, on the screen's thread, with `pool=playpool.ready()` (never
  waits for a pool to start);
- the AI turn stream's worker (`stream.py`, presenter hosts only), with `pool=playpool.shared()` and a cancel flag.

`ai.suggest()` is pure Python and CPU-bound. The playout pool (`playpool.py`, ai-speed) takes only the playouts of a
pruned `FIGHT` suggestion (`play_out()`); everything else (moves(), rough(), potentials, the ranking, every suggestion
with at most `SMALL` fighters near) runs in the calling thread and holds the GIL. Measured on the grocery store fight
(headless Textual, 200x55): a map toggle (`m`) idle 0.1-0.15 s; with a mid-fight pick (8 s) running in a thread
in-process 0.25-0.4 s; with that pick's playouts on the pool 0.1-0.2 s (but the pool covers only part of each pick).
The player saw seconds on Windows.

The pool already solves the hard parts of crossing a process boundary: `_Pickler`/`_Unpickler` name the fight's
definitions (maps, library, `Defs` and their sheets) by `persistent_id` so they are pickled once and kept per worker;
`playout_context()`/`played_as_context()` carry the context variables a worker must set again; a worker keeps a
lasting `PotentialCache` per caller's cache token; a `LiveFighter` pickles as a plain `Fighter`; workers are `spawn`ed
and quiet. A spawned `ProcessPoolExecutor` worker is not daemonic and can start its own pool (checked on Python 3.14).

## Goals / Non-Goals

**Goals:**

- No AI computation of a fight-screen pick in the screen's process when the pick process is up: the calling thread
  only waits on a future.
- The same ranking, scores and tie order as in-process, so seeded fights, replays and the frozen AI snapshots are
  unchanged.
- Playouts as parallel as today (the pool lives on, inside the pick process).
- Fallbacks that never stop a fight: in-process as today.

**Non-Goals:**

- Moving the AI turn stream's play-ahead (its `resolve()` of the turns ahead) out of the thread: only its
  `suggest()` calls go to the process. That is the expensive part; the rest is milliseconds a turn.
- Making the suggest key asynchronous: it stays a call on the screen's thread that waits for its answer (with the
  process, the screen's process waits idle instead of computing; it still waits).
- Ratings, duels, skirmishes, balance and the CLI: they stay in-process (no screen to keep alive).
- The Textual screen's drawing cost, and the AI's own speed (a separate concern).

## Decisions

### One pick process per program, owning the playout pool

`pickproc.shared()` returns the program's `PickProcess` (a `ProcessPoolExecutor(1, spawn)`, quiet workers), started
on first use; `pickproc.warm_up()` starts it in a background thread where `playpool.warm_up()` is called today (a big
fight's `start()`), and `ready()` returns it only once up (the suggest key's rule). Inside the worker, suggestions pass
`playpool.shared()` of *that* process, so its pool is created there once and kept. The screen's process then never
creates a playout pool while the pick process is up (`shared()` is only reached on the fallback path).

*Alternatives.* Send the whole suggestion as a task to an existing playout worker with no pool inside: simpler, but a
pick would lose its playout parallelism (measured 3.7 s with the pool against 8.3 s without on the same pick). Keep the
pool in the screen's process and have the pick process ask the parent for playouts: a two-way protocol for no gain.
Several pick processes: one pick at a time is what the screen asks for; the stream computes sequentially.

### The ranking comes back by name

The task is `(consts, blob)` like a playout task: the definitions by name (the pool's `_named()` bookkeeping, shared:
factored into a small helper both modules use), and a blob of `(the inputs' values, the scene, the context)`. The
worker unpickles the scene once per task, runs `ai.suggest()` under `played_as_context()`-style context (attitudes,
goals, all-aggressive, neutral styles, area scene; the inputs already carry attitudes, goals, order, stall, repeats as
values), and pickles the ranking with `persistent_id`s for (a) each fighter of the task's scene, by index, and (b) the
fight's named definitions. The caller unpickles it against its own scene list and its kept definitions, so an entry's
`target`, `compel_target`, `targets` and `_move` fighters are the caller's own objects and its `action` dicts are the
caller's own sheet or library dicts (identity preserved, as `actions.check()` and the explanation expect). Anything
else (a ground object dict, numbers, notes) comes back as an equal copy, exactly as it would be read.

`repeats` is a callable in `Inputs.suggest()`; it is built from `played` and `fingerprint` (values), so the worker
rebuilds it from those values instead of pickling a closure.

### Same result, by construction and by test

The worker runs the same `ai.suggest()` with the same arguments; the potential cache only changes cost, never values
("A warm cache changes nothing", fight-ai), and its work units are charged on hits, so the work limit cuts in the same
places. The worker's lasting cache is keyed by `FightLogic.potentials.token`, so a resume or a reset (a new
`PotentialCache`) starts a fresh one, as in-process. Test: the same pick on a fixture scene with and without the
process gives equal rankings (moves, targets by id, scores, order).

### Cancelling

`Inputs.suggest(cancel=)` keeps its `threading.Event`. The waiting thread polls the future (a short timeout loop); when
the event is set it sets the pick process's shared `multiprocessing.Event` (created with the executor and handed to
the worker by its initializer; one task at a time, cleared at each task's start). `ai.suggest()` in the worker takes
that event as its cancel flag (it only calls `is_set()`), raises `Cancelled`, and the waiting thread raises
`Cancelled` as the in-process call would. A result that still arrives for a dropped stream is ignored as today.

### Fallbacks and the switch

- `FIGHTS_AI_PROCESS=0` (or `false`/`off`): no pick process; everything as today.
- The process can't start, or breaks (`BrokenProcessPool`, `OSError`, a pickling error): `shared()` drops it for the
  rest of the program and the call runs in-process (the thread, with `playpool.shared()` as today).
- A task fails with another exception: this call runs in-process (logged at info, like the pool), the process stays.
- `tests/conftest.py` sets `FIGHTS_AI_PROCESS=0` by default (with `FIGHTS_AI_JOBS=1`); `tests/test_pickproc.py` makes
  one process per module.

## Risks / Trade-offs

- [Pickling the scene each task costs time] → It is what a playout task already does per move; a pick pickles it once.
  Measure on the grocery fight (`.scratch/` script); a task should add milliseconds, not more.
- [Identity of returned objects] → Only named definitions and the task's fighters come back as the caller's objects;
  a test asserts `target is` a fighter of the caller's scene and `action is` the caller's sheet action.
- [Memory: one more Python process plus the pool's] → Same pool size as today; one extra interpreter (tens of MB).
- [The work done ahead by the stream is still a thread] → Its non-suggest work is small; measured as part of the
  change's check (see tasks).
- [Windows spawn start-up] → The process starts in the background at a big fight's start, like the pool; the first
  pick before it is ready runs in-process (`think()` uses `shared()`, which may wait for start-up; the suggest key uses
  `ready()` and never waits).

## Migration Plan

None: no saved data changes. Rollback: `FIGHTS_AI_PROCESS=0`, or revert the change.

## Open Questions

None blocking. Whether the stream's play-ahead should follow into the process can be decided from the measurement
after this lands.

## What changed in practice

- **Cancelling uses a shared task number, not a `multiprocessing.Event`.** The worker's flag for task n is set when a
  `RawValue` holds n. An Event would have to be cleared at each task's start, and a cancel from a dropped stream could
  stop the suggest key's task queued behind it; a number names exactly the task to stop and needs no clearing.
- **`pickproc.ready()` is "up and idle".** The suggest key never waits for a start-up (as designed) and never queues
  behind a stream's pick either: when the process is busy it computes in-process, as before the change.
- **`Inputs.suggest(pool=)` is a callable** (`playpool.shared` or `playpool.ready`), asked only on the in-process
  path, so the screen's process starts no pool while the pick process works, and still has one when it falls back.
  `Inputs.arguments()` builds suggest()'s arguments for both paths (the budget included, read from `AI.FIGHT` at call
  time), and `ai.Repeats.counted()` rebuilds the repeat penalty from the counts on both sides.
- **A big fight's start warms the pick process when `pickproc.in_use()`** (up, or on and not failed), else the
  screen's pool; the pick worker's start task calls `playpool.warm_up()` there, so its pool starts with it.
- **The ranking also names the ground's objects and the actor's pool actions** (by index), so `object is` holds as
  well as `target is` and `action is` (`select_pick()` finds a pick-up by identity in the ground).
- **Tests.** The seeded-fight scenario plays with the stream off (the Textual screen's way, a pick per turn) so every
  pick goes through `think()`; "No pool in the screen's process" runs an auto turn of eight fighters with
  `FIGHTS_AI_JOBS=2` in the test's process (so a wrong `playpool.shared()` call would start one) and checks the
  pool is the pick process's (`pickproc.worker_pool_state()`), while "Same ranking" checks that pool played the
  playouts of the 30-fighter scene.
- **Measured (task 4.1)** on the grocery store fight (copy in `.scratch/`, Woman 20's turn, 48 fighters present,
  headless 200x55, `m` pressed four times per case, time to the last `App._display` write): idle 0.12-0.17 s; a pick
  in-process without the pool 0.23-0.34 s; in-process with the pool 0.06-0.14 s; through the pick process
  0.06-0.14 s. The pick: 2.65-2.68 s in-process with a pool of 4, 2.69-2.70 s through the process (same ranking),
  6.3 s in-process without a pool; definitions pickled once 15-17 ms (230 KiB), the task 4-5 ms (64 KiB).
