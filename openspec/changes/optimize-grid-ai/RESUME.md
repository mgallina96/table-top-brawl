# RESUME (optimize-grid-ai, work stopped early: credits)

## Done (tasks ticked in tasks.md)
1.1-1.3, 2.1-2.6, 3.1-3.4, 4.1-4.5, 5.1-5.4, 6.1, 6.4, 7.1-7.4, 8.1-8.3.
Code: ai.py (budgets DUEL/FIGHT, neighbourhood(), advance move, path fields use, racing, work limit, view split),
resolve.py (path_steps, mover-only sync_ranges, base_problem split, memo_actions, load_map fast path),
fight.py (worker thread think()/thought(), AUTO_ROUNDS, neighbourhood fingerprint), rating.py (situation scope),
tests: bench_grid.py, bench_quality.py, frozen_ai.json + test_frozen_ai, test_ai_speed, test_path, test_ai_far, test_ai_crowd, test_fight additions.

## Left
- 6.2 self-play gate not finished (150-210 fights of 6 a side on 20x20 done; see numbers). 6.3 final tuning, writing numbers into design.md.
- 9.1 re-time + rating rerun record in design.md; 9.2 CLAUDE.md update; delta specs in this change need editing for the deviations below.
- Full `uv run pytest -n auto` NOT rerun after the last changes (compelled-target fix, safety fallback, WIDE). Run it first.
- bench_grid.py --check TARGETS not met in dense melee (see timings); decide: loosen targets in design.md or tune further.

## Numbers measured
- Rating before (origin/main): 52 s; after step 3: ~66 s wall (noisy, duels themselves faster: 0.78 -> 0.65 s per 20 duels); levels unchanged within error (frail < elite kept).
- Timings (50x50, one actor deep, FIGHT, K=5/2, no contention): camps35 ~1-3 ms (march); camps10 n=12/24/48: 70-140 / 100-280 / 130-510 ms; melee n=12/24/48: 450-830 / 1000-1200 / 560-2000 ms. Before: melee 24/48 deep 19 s / 26 s. Shallow <= 200 ms everywhere. Target 250 ms met for marching and camps, NOT dense melee.
- Decision agreement (FIGHT vs DUEL, 387 turns, 6/12/24 fighters): top-1 80.9%, within-0.25 regret 92.8%, mean regret 2.3% of mean |score| overall, 4.3% on pruned turns (gate 5% ok); strict top-1 gate 90% NOT met (ties between equal targets; K=8/4 gives 87%). 24-fighter group regret 9% driven by one outlier (reference prefers waiting because killing a 1 HP enemy lowers allies' potentials). SIM_TOP 3 failed (6.7% regret). Racing costs little (race 100: 82.2% top-1).
- Self-play 6 a side 20x20, FIGHT vs DUEL, sides swapped, draw adjudicated by remaining HP: 150 fights 52.0% [44.0,60.0]; 180 fights 53.3% [46.0,60.6]. Note: lower-95% >= 45% needs ~400 fights even for equal strength.
Commands (run in FOREGROUND with long tool timeout; background processes get starved on this machine):
  cd tests; ../.venv/Scripts/python.exe bench_quality.py --what decisions --workers 12
  ../.venv/Scripts/python.exe bench_quality.py --what selfplay --workers 15 --fights 30 --per-side 6 --rounds 30 --size 20 --start N   (batches accumulate in %TEMP%\fights_bench_grid\selfplay_*.json; use start 0,15,30,...)
  uv run python tests/bench_grid.py --sizes 50 --counts 12,24,48 ; uv run python tests/bench_grid.py --freeze

## Deviations from design.md
- Fix: dash/disengage towards an ally only offered to help one, no "closer" worth for allies (reference AI valued closing in on friends); frozen_ai.json refrozen twice (after advance move, after this fix).
- Neighbourhood has members (K targets + holders, K_HELP 3 nearest needy allies, K_HURT 2, K_WEAK 2, forced compulsion target), local (adds everyone within 2*speed+1, needed for move legality) and wide (horizon); playouts use members + shooters (WIDE=1); moves/value use local. Fallback to DUEL if nothing legal.
- FIGHT equals DUEL only when everyone is within the horizon and <= SMALL there; racing only when pruned. Calm fighters (no enemy within horizon) march with no lookahead.
- MAX_UNITS 150_000 (benchmarks use <= ~20k). Dice wrapper detects playouts that draw no dice (exact).
- AUTO_ROUNDS counts auto_streak turns vs 30 * len(order).

## Known issues
- test_fight new worker tests are timing sensitive (settle tries); a hung run was caused by a since-fixed crowd() infinite loop in test_ai_crowd.
- Not run: full test suite after last edits.
