> **V2:** part of the V2 foundation rebuild (see `docs/v2/plan.md`, row 7). Based on and merged into branch `v2`
> (branch `changes/v2-ai-from-rules` from `origin/v2`, PR against `v2`). It needs `v2-named-rolls` (#2) and
> `v2-effect-steps` (#6), and so everything before #6. It absorbs the parked change `exact-chance-playouts`.

## Why

The AI keeps its own model of the rules to score a move. `value()` calls `body()`, which reads the action's fields
(90 `a.get(...)` reads in `ai.py`) and re-derives what `resolve()` would do: the hit and crit odds (`hit_table()`,
a copy of the modifiers `resolve()` and `balance.roll_bonuses()` add), the damage (`_harm_damage()`, `blow_damage()`,
`mean_dice()`), the conditions by margin (`_harm_conditions()`), holds and compulsions (`_harm_hold_compel()`,
`resist_chance()`, `obeyed_turns()`, `obeys()`), where a shove ends and what the cells there do (`soft_landing()`,
`_harm_shoved()`, `shoved_harm()`, `effect_cost()`, `fail_chance()`, `fall_cost()`), a fall on the way
(`stop_chance()`), the range after the move (`range_after()`, `_add_range()`) and a hold's end-of-turn cost
(`hold_cost()`). About 600 lines of `ai.py` are a second rules engine. Each new mechanic must be taught twice, and
when it isn't the AI misjudges it silently (the soft ground, slide and hazard-shove work each added a branch here).

The playouts already go through `resolve()`, but they sample: 10 runs per move with `Dice(SIM_SEED + i)`, so luck
decides close picks, and `apart()`, `NOISE`, racing and `tied` exist to cope with it. `exact-chance-playouts` proposed
exact branches instead, but had to guess which `randint()` call was which (the draw order) and to hard-code the
damage thresholds that matter.

After #1-#6 the rules can answer both questions themselves: each effect step reports its `expected()` outcome, and
named rolls say which die is the attack, which the defense, which the damage. The AI can ask instead of
re-deriving.

## What Changes

- **The quick score asks the rules.** New `R.expect(state, command)` returns the move's outcome classes (stopped on
  the way or not; miss, hit, crit and each `min_margin` band of the attack pair), each with its exact weight and the
  typed events its steps' `expected()` report, numbers as expectations (damage keeps its small exact distribution).
  `ai.value()` scores those events with one table, `worth(event)`, which is the change of `trouble()` the event
  causes, signed by side, plus the strategy parts the AI keeps (lethality and done-with, "can finish them", focus,
  rescue, ally readiness, compulsion worth, submission payoff, range intent, the `LATER` parts, the place parts,
  style knobs). `body()` and its helpers go.
- **One scale.** The heuristic and the playouts' `evaluate()` use the same weights: `worth()` of a state-changing
  event equals `trouble(after) - trouble(before)` (tested). Today they disagree (a disarm is 3.0 in `value()` and
  half the weapon's worth in `trouble()`; "back on their feet" is 6 against `HARM["down"]` 10).
- **Exact playouts.** `lookahead()` enumerates the dice instead of sampling: `BranchDice` scripts named rolls and
  stops `resolve()` at the first unscripted one (safe, `resolve()` is pure); the attack and defense pair expands into
  margin classes from `R.opposed()`, damage into its exact sum distribution, other checks by value; branches whose
  states are equal merge, and branches alike but for HP and stamina coarsen into at most `DAMAGE_BANDS` (3) bands, so
  the thresholds that matter (down, a nerve check, waking) are found by the rules, not listed. `MAX_BRANCHES` (64) per
  move: beyond it the lightest branches are dropped and the explanation says "pruned". A move's score is the
  weighted mean change of `evaluate()`: no seeds, no noise.
- **Removed:** `body()`, `_body_self()`, `_engage()`, `_harm_damage()`, `_harm_conditions()`, `_harm_hold_compel()`,
  `soft_landing()`, `_harm_shoved()`, `_add_self_costs()`, `_add_range()`, `range_after()`, `mean_dice()`,
  `odds_for()`, `hit_odds()`, `hit_table()`, `resist_chance()`, `obeyed_turns()`, `obeys()`, `stop_chance()`,
  `blow_damage()`, `hold_cost()`, `hazard()`'s and `shoved_harm()`'s cost model (`effect_cost()`, `fail_chance()`,
  `fall_cost()`), `Dice`, `apart()`, racing (`RACE_RUNS`, `Budget.race`, `Budget.race_small`), `SIM_RUNS`,
  `SIM_SEED`, `NOISE`, `Budget.runs`. `balance.roll_bonuses()` and `odds()` delegate to `R.opposed()`.
- **Kept (strategy):** sides, lethality, `HARM` (now only the weights of `trouble()`), styles, threat and exposure,
  `place_score()` and `moves()`, stall pressure, `Repeats`, `Recent`, the neighbourhood and the work budget,
  `evaluate()`, `potential()`, `choose()`, `play_turn()`, `explain()`.
- **Measured, with a checkpoint:** the old scoring and sampled playouts stay behind switches (`ai.SCORE`,
  `Budget.exact`) until the author has seen mirror duels (new `choose()` against the old, at least 400; exact depth 1
  against `D1x10x3`) and the cost (ms per pick, the roster rating's wall time, branch counts). Then the old paths are
  deleted in this change.
- **The AI's decisions change on purpose:** the AI reference snapshots are refrozen and the roster ratings rerun,
  levels recorded in design.md. Explanations change wording ("pruned"; no "too close to call" from noise, only for
  exact ties).
- `exact-chance-playouts` is marked superseded on `v2`.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: move scores come from the rules' expectations on one scale with the evaluation; playouts are exact
  branches instead of sampled runs; ties are exact ties. The manual's AI page
  follows (house rule; no spec of its own).

## Impact

- `src/fights/engine/resolve.py` (or the V2 rules module): `R.expect(state, command)`, `R.opposed(state, command)`
  (the attack and defense modifiers and the margin thresholds, the same function `resolve()` uses to roll them).
  `R.expect_cells(state, who, cells, when)` for placement (beside the engine's effect code if #6 left cell effects
  outside the step types).
- `src/fights/engine/ai.py`: `value()` on `R.expect()`, `worth()`, `BranchDice`, `lookahead()` and `play_out()`
  rewritten; about 600 lines of rules modelling and 60 of noise handling deleted (inventory in design.md).
- `src/fights/engine/balance.py`: `roll_bonuses()` and `odds()` through `R.opposed()`; behaviour unchanged.
- `src/fights/engine/rating.py`: unchanged code; ratings move because `choose()` scores differently.
- Tests: `tests/test_ai.py`, `test_ai_grid.py`, `test_ai_hazards.py`, `test_search.py` and others that name removed
  helpers or exact part values; new tests for `R.expect()`, `worth()` against `trouble()`, `BranchDice`, merging,
  coarsening and the cap. `tests/__snapshots__/test_frozen_ai/` refrozen.
- Benches: `tests/bench_search.py` gains `E{depth}` candidates; `tests/bench_quality.py --what versus --param
  SCORE=legacy,rules`.
- Docs: `docs/dev/ai.md` (scoring, lookahead), `docs/dev/balance.md` (one line), `docs/manual/ai.md`; screenshot
  `ai-suggestion`.
