# 13. Faster simulations (profile first; numpy / multiprocessing if it pays)

## Current state

Three places play many fights through `resolve()`:

- `rating.py`: `rate()` plays `DUELS` fixed-seed duels per rung of the ladder; the editor runs it in a thread
  worker after a 0.6 s debounce.
- `balance.py`: `simulate()` runs `resolve()` many times on throwaway sheets for the per-action figures.
- The test suite (2–3 minutes; see `09_polish.md`).

Hit and crit odds are already exact (`balance.odds()`, 100 d10 pairs), so there is little array math to
vectorize. The cost is most likely in `resolve()` itself, `copy.deepcopy` of sheets, and `ai.value()` scoring
every legal move.

## Approach

1. **Profile before adding anything**: `uv run python -m cProfile -s cumtime rating.py fighters/x.json -n 30` and the
   same for `balance.py`. Note the top functions here.
2. Cheap wins first, depending on the profile: avoid repeated `deepcopy` (copy only `current_status`), cache
   `all_actions()` per character within a duel, memoize `why_not()` parts that don't change within a turn.
3. **Parallel duels**: duels are independent and seeded, so `concurrent.futures.ProcessPoolExecutor` (stdlib)
   can spread a rung's duels over cores with identical results. On Windows, workers re-import the module
   (`spawn`), so module-level state (`R.POOL`, `_COMMON*`) must be passed in or reloaded in each worker.
4. **numpy** only if the profile shows numeric hot spots (e.g. the binomial interval in `rating.py`, or AI
   scoring that can be expressed as arrays). Don't add it for its own sake.
5. Tests: `pytest-xdist` (`-n auto`) as in `09_polish.md`.

## Pitfalls

- Results must stay identical for a given seed (the roster calibration in `tests/test_rating.py` and the
  editor's `rating_cache` rely on it). Parallel runs must give each duel the same seed as the serial run.
- The editor cancels stale ratings between duels (`gen`, `stop`); a process pool needs a way to cancel too
  (cancel pending futures, ignore late results).

## Tests

Same ratings and balance figures before and after for a fixed seed (a snapshot test on two or three sheets),
plus timing noted in this file.
