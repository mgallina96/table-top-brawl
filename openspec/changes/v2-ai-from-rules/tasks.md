## 0. Before starting

- [x] 0.1 `v2-named-rolls` and `v2-effect-steps` (and #1, #3-#5) are merged into `v2` and archived; branch
  `changes/v2-ai-from-rules` from `origin/v2`, PR against `v2`
- [x] 0.2 Recount the inventory table of design.md on the base (functions and lines as #6 left them) and note in
  design.md whether cell effects are step types (Open Question 1)

## 1. The rules report what a move does

- [x] 1.1 `R.opposed(state, command) -> Opposed(atk, dfn, thresholds)`: the modifiers `resolve()` adds before the
  attack and defense rolls, and the margin thresholds (0, `CRIT_MARGIN`, every step check's `min_margin`);
  `resolve()` rolls with it (no second copy of the modifiers in the engine)
- [x] 1.2 `R.expect(state, command) -> Expectation`: the "stopped on the way" class (today's `stop_chance()`
  rule, moved into the movement step), the margin classes with exact weights, each step's `expected(state, ctx)`
  events (damage with its sum distribution, conditions with their chance, relations, submission progress, compelled
  turns, stamina, objects, the cells a shove, drag or throw puts someone on with their `shoved` effects and falls);
  in the fighter's view (`R.ai_view()`)
- [x] 1.3 `R.expect_cells(state, who, cells, when)` (with the effect code if cell effects aren't steps)
- [x] 1.4 `balance.roll_bonuses()` through `R.opposed()`; `docs/dev/balance.md`: one line
- [x] 1.5 Tests (`tests/test_resolve.py` or a new `tests/test_expect.py`, `make_char` and the fixtures only): the
  haymaker's four classes (0.55, 0.17, 0.13, 0.15) and `dazed` 0.28; weights sum to 1; `R.expect()` against depth-0
  branches for every fixture common action on its `balance.scenario()`; `R.opposed()` gives 45% / 15% for a
  STR-vs-AGI strike at 5; the stopped class on the bar-like fixture map with a chair (AGI 3: 0.2); a test step type
  scored with no AI change; the balance tests unchanged

## 2. The AI asks (ends at the checkpoint)

- [x] 2.1 `ai.worth(event, state, actor, sides, lethal)`: the `trouble()` term per event, the override list of
  design Decision 3 as named constants, knobs per event type; `ai.SCORE` switch (`"legacy"` keeps today's
  `body()` for the measurement, `"rules"`)
- [x] 2.2 `value()` on `R.expect()` + `worth()` + the kept strategy parts (done-with, "can finish them" from the
  distribution, focus, rescue, ally readiness, `compel_worth()` with the compel step's expected turns and
  `R.compelled_block()`, `LATER` parts: hold escape from the hold step's expected events, `drag_worth()`,
  `trap_worth()` from the hit class's damage); same signature, memo and parts
- [x] 2.3 Strategy helpers off the action fields: `threat_of()`, `control_of()`, `hold_threat()`, `shot_threat()`,
  `fixed_shot()`, `worth_of()` from expected hit-class events; `words_only()` and `moves()`' cell choice from step
  kinds; `hazard()`, `push_harm()`, `shove_exposure()` from `R.expect_cells()` and `worth()`
- [x] 2.4 `BranchDice`, the branch driver (expand, merge, coarsen to `DAMAGE_BANDS`, cap at `MAX_BRANCHES` with
  "pruned"), `lookahead()` and `roll_on()` on it behind `Budget.exact`; exact ties (`EPS`) in `play_out()`
- [x] 2.5 Tests: `worth()` equals the `trouble()` change for every event type without an override; the dazed 0.7
  part; finishing at 3 HP is 6 × p × 6/8; a jab's branches sum to 1 with 0.45 on hits; a d10 check folds to two
  branches; the down branches of a `2d6` blow on 5 HP survive coarsening; the cap and "pruned"; no random generator
  in a suggestion (`random()` raises); the scene unchanged; exact ties by heuristic, 0.01 apart no tie
- [x] 2.6 Benches: `tests/bench_search.py` `E{depth}` candidates (exact) and branch counts;
  `tests/bench_quality.py --what versus --param SCORE=legacy,rules`; a fidelity report (top-4 agreement of `rules`
  with `legacy` on `bench_grid.frozen_cases()` scenes, the parts that differ most)
- [x] 2.7 Measure: mirror duels ≥ 400 `SCORE=legacy,rules`; `E1` against `D1x10x3` and `E2` against `D2x20x3`;
  ms per pick (2 and 4 fighters), `choose()` µs per pick and the roster rating's wall time per `SCORE`; branches per
  move; `bench_grid.py --check`. Results into design.md (Measurements)
- [x] 2.8 The selection green (`uv run python tests/select.py --run`; `test_frozen_ai.py` is expected to fail with
  `SCORE=rules` and is left for 3.3), ruff clean, push, PR, **stop** for the author (the author asked to run the plan without stopping: the checkpoint's rule was applied, see design.md)

## 3. After the checkpoint

- [x] 3.1 Apply the author's choices (exact or sampled playouts, depth, `MAX_BRANCHES`, `DAMAGE_BANDS`) and delete
  the losing paths: `SCORE` and `"legacy"` (`body()` and every helper design.md lists as rules), and with exact
  playouts `Dice`, `apart()`, racing, `Budget.runs` / `race` / `race_small`, `SIM_RUNS`, `SIM_SEED`, `NOISE`,
  `RACE_RUNS`, `Budget.exact`
- [x] 3.2 Update the tests that named removed helpers or exact old part values (`tests/test_ai.py`,
  `test_ai_grid.py`, `test_ai_hazards.py`, `test_ai_crowd.py`, `test_search.py`, `test_stall.py`, `test_yield.py`,
  `test_movement_conditions.py`, `test_resolve.py`), keeping what they check where it still holds
- [x] 3.3 Refreeze the AI reference: `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only, never
  under `-n`), in the commit that changes behaviour; say so in the PR
- [x] 3.4 Rerun the roster ratings: `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n
  30`, before and after levels into design.md (Roster ratings)
- [x] 3.5 `docs/dev/ai.md`: Scoring (`R.expect()`, `worth()`, the override list, knobs per event), Lookahead
  (`BranchDice`, merging, coarsening, the cap, exact ties), Budget fields; drop the removed helpers from the other
  bullets; `docs/dev/testing.md` if the AI tests' helpers changed
- [x] 3.6 Manual: `docs/manual/ai.md` (the chances are exact, the reply is the AI's guess, "pruned"); rerun `uv run
  python docs/manual/screenshots.py --only ai-suggestion`
- [x] 3.7 Quality pass (`ruff format --check .`, `ruff check .`, `pyscn analyze src` grade B or better, no function
  above complexity 19), the selection green, PR ready
