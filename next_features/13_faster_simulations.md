# 13. Faster simulations: what is left

## Done (2026-10-15)

- **Profiled** `uv run python -m cProfile -m fights.engine.rating data/fighters/pete_rammer.json -n 30` (about 2 s, 120 duels):
  about half the time goes to `ai.options()` (mostly `R.why_not()`), about 40% to `ai.value()` (`hit_odds()`,
  `B.margins()`); `resolve()` itself is a small share, and sheet copies don't show up (duels copy once per duel).
- **`R.fork(chars)`** (replaced by `FightState.thaw()`, v2-fight-state-value): copies only `current_status` (the engine never changes anything else of a sheet;
  `tests/test_simulation.py` asserts it every turn). Used by `balance.simulate()` (about 40% faster: 0.37 s ->
  0.22 s for five analyses) and by `ai.lookahead()`, where a deep copy would be most of the cost (about 50 of
  64 microseconds per simulated move).

## Left, only if it becomes a problem

1. **Parallel duels** for `src/fights/engine/rating.py` (`concurrent.futures.ProcessPoolExecutor`, stdlib): duels are independent
   and seeded, so spreading a rung's duels over cores gives identical results. Worth it if rating the whole
   roster (about 30 s for 15 sheets at `-n 30`) gets in the way, e.g. while tuning `ai.value()`.
    - On Windows workers re-import the modules (`spawn`): about 0.3 s each (pydantic), so use a pool that lives
      for the whole run, not one per rung.
    - A duel is a value (`new_state()` of the two sheets) and `duel_task()` takes the `Library`, so a worker is given a
      task and nothing else: no module state (the ground, the traps, the common pool) has to be shipped to it.
    - The editor cancels stale ratings between duels (`gen`, `stop`): cancel pending futures, ignore late results.
    - Each duel must keep its seed (`seed + 1000 * level + i`), so results don't change.
2. **Cheaper legality** if `options()` dominates more: `why_not()` runs for every action x target each turn;
   the checks that don't depend on the target (stamina, own conditions, stats) could run once per action.
3. **numpy**: not useful here (the odds are already exact; the time is in Python-level rule checks).

## Pitfalls

- Results must stay identical for a given seed (`tests/test_rating.py`, the editor's `rating_cache`).
