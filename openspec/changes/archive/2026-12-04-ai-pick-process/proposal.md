## Why

The fight screen computes the AI's pick in a worker *thread* of its own process. Only the playouts of a big
suggestion go to the playout pool's processes; move generation, the potentials, the ranking and every smaller
suggestion run in that thread and hold the GIL against the screen. In a crowded fight (the grocery store fight on
2026-12-03: 79 fighters over the fight, picks of 1 to 15 s) the screen stays responsive but slow: measured headless,
a map toggle (`m`) that takes 0.1-0.15 s idle takes 0.25-0.4 s while a pick runs in-process, and the player reported
seconds on Windows. The screen should not share its interpreter with the AI at all.

## What Changes

- A new engine module runs the whole `ai.suggest()` of a fight-screen pick in a persistent **pick process**: one
  spawned worker per program, started when a fight opens (where the playout pool is warmed up today), holding the
  fight's definitions by name and a lasting potential cache per fight, as the playout workers do.
- The playout pool moves inside the pick process: the pick worker plays its suggestions' playouts on a pool of its
  own (`FIGHTS_AI_JOBS` workers, as today), so a pick with the process is as parallel as one without it. The screen's
  process starts no playout pool while the pick process is up.
- `Inputs.suggest()` (the one entry the fight screen's three callers share: the auto turn's pick, the suggest key and
  the AI turn stream) sends the suggestion to the pick process when there is one; the calling thread only waits on
  the result, so the GIL stays with the screen. The ranking comes back with its fighters, actions and ground objects
  resolved to the caller's own scene and definitions, so everything after the pick (explanation, checks, play) is
  unchanged.
- Cancelling (the stream's cancel flag) reaches the pick process: the computation stops and its result is ignored.
- A pick through the process SHALL be identical to the same pick in-process (same ranking, same scores), so fights,
  replays and the frozen AI snapshots don't move.
- Fallbacks: `FIGHTS_AI_PROCESS=0`, a process that can't start or breaks, or a task that fails: the suggestion runs
  in-process as today (the thread, with the playout pool if one can start). Tests default to in-process (conftest), as
  they do for the pool.

## Capabilities

### New Capabilities

- `ai-pick-process`: the pick process, how a fight screen's suggestion is sent to it and comes back, cancelling,
  identity with the in-process result, the fallbacks and the switch.

### Modified Capabilities

- `fight-ai`: "Big suggestions play out on persistent workers": the fight screen no longer passes the shared pool
  from its own process; the pool belongs to the pick process when there is one (in-process fallback unchanged).

## Impact

- New `src/fights/engine/pickproc.py` (engine: no Textual); `src/fights/engine/playpool.py` shares its naming
  pickler and its definitions bookkeeping with it.
- `src/fights/present/fight/auto.py` (`Inputs.suggest()`), `stream.py` and `logic.py` (`action_ai_suggest()`,
  `playpool.warm_up()` at fight open) pass the pick process instead of the pool.
- `tests/conftest.py` sets `FIGHTS_AI_PROCESS=0`; a new `tests/test_pickproc.py` owns one process per module.
- Docs: `docs/dev/ai.md` (the pick process beside the pool), `docs/manual/command-line.md` (the environment variable).
- No change to the rules, the AI's decisions, the fight log or the web protocol.
