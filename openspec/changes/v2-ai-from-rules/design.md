## Context

- **Assumed landed** (the V2 plan, changes #1-#6): fighters are referred to by id; dice are drawn by purpose
  (`dice.roll("attack", actor, "1d10")`, #2); a fight is a `FightState` value and `R.resolve(state, command, dice)`
  returns `(new_state, events)` without touching `state` (#3); `resolve()` emits typed events (#4); range bands come
  from positions and the clinch, pin and hold are `state.grapples` relations (#5); an action is `requires` plus effect
  steps, each step type a class with `check`, `apply`, `describe`, `expected` (#6). Names below (`R.expect`,
  `Damaged`, `ConditionAdded` ...) follow those changes; where they named things differently, theirs win.
- **Today's scoring** (line numbers and counts at `bf60e19`; recount on the base): `value()` (`ai.py:567`) calls
  `body()` (`:677`), which reads the action's fields and re-derives what `resolve()` would do. `ai.py` has 90
  `a.get("...")` reads of action fields, 11 `mean_dice()` calls, 12 `harm_of()` calls, 7 `R.shove_cells()` calls.
  `hit_table()` repeats the modifiers that `resolve()` adds and that `balance.roll_bonuses()` repeats a third time.
- **Today's playouts:** `play_out()` plays the 3 best moves (`SEARCH_TOP`) 10 runs each (`SEARCH_RUNS`), depth 1
  (`SEARCH_DEPTH`), `lookahead()` on `R.fork()` copies with `Dice(SIM_SEED + i)`, restoring `R.POOL` and the trap state
  by hand; ties by `apart()` (`NOISE` 2 standard errors), racing after `RACE_RUNS` (20, never reached at 10 runs).
  About 65 ms a pick on the arena with 2 fighters, 200 with 4.
- **Ratings** use `choose()`, the heuristic alone (`rating.pick_choose()`), so a new `value()` moves them.
- **`exact-chance-playouts`** (parked) designed exact branches on today's engine: `BranchDice` over anonymous
  `randint()` calls, the attack pair found by position (`balance.rolls()`), a `need=` keyword on single checks, a
  hard-coded list of damage thresholds, a sampled fallback past `MAX_BRANCHES`.

## Goals / Non-Goals

**Goals:**
- No second model of the rules in `ai.py`: every effect the AI scores comes from the rules (a step's `expected()` or
  a branch through `resolve()`). A new step type needs no AI code to be scored.
- One scale: the heuristic's worth of an effect equals the change it makes to `trouble()`, the playouts' evaluation,
  except for a short, named list of strategy overrides.
- Exact, noise-free playouts through `resolve()`, at about the cost of `D1x10x3`.
- Delete what is replaced: the harm model, `Dice`, the noise handling.

**Non-Goals:**
- Changing the strategy: sides, lethality, styles, threat and exposure, where to stand, stall pressure, Repeats,
  recency, the neighbourhood and work budget stay as they are (their inputs come from the rules now).
- A tree over moves (only dice branch), deeper default search, parallel suggestions.
- Making `balance.simulate()` exact (it stays a fixed-seed Monte Carlo; a later change can use the branches).
- Agreement with the old AI or unchanged ratings (house rule).

## Inventory: what `ai.py` keeps and what goes

Line counts at `bf60e19` (4 580 lines in all).

| Group | Functions (lines) | Kind | Fate |
|---|---|---|---|
| Effect of a move on its target | `body` (118), `_body_self` (23), `_engage` (25), `_harm_damage` (37), `_harm_conditions` (35), `_harm_hold_compel` (37), `_add_self_costs` (15), `_add_range` (16) | rules | delete: `R.expect()` + `worth()` |
| Odds | `Odds`/`odds_for` (8), `hit_odds` (10), `hit_table` (22) | rules | delete: `R.opposed()` |
| Dice means and blows | `mean_dice` (12), `blow_damage` (17) | rules | delete: steps' `expected()` |
| Range after a move | `range_after` (15) | rules | delete: relation and position events |
| Compulsion mechanics | `resist_chance` (6), `obeyed_turns` (9), `obeys` (7) | rules | delete: the compel step's expected turns, `R.compelled_block()` |
| Shoves and landings | `soft_landing` (25), `_harm_shoved` (29) | rules | delete: the push, drag and throw steps' expected events |
| Cell effects | `fail_chance` (6), `effect_cost` (11), `shoved_harm` (27), `fall_cost` (17), `push_harm` (16), `hazard` (18) | rules | delete the cost model; `hazard()` and `push_harm()` become thin calls to `R.expect_cells()` |
| Fall on the way | `stop_chance` (37) + `MAY_NOT`/`STOPS` (4) | rules | delete: `R.expect()`'s "stopped on the way" class |
| Hold cost | `hold_cost` (19) | rules | delete: the hold step's expected end-of-turn events × `HOLD_TURNS` |
| **Rules modelling, total** | | | **about 620 lines deleted** |
| Sampling noise | `Dice` (23), `apart` (18), `_mark_ties` (20, becomes ~8), racing in `play_out` (~25), `SIM_RUNS`/`SIM_SEED`/`NOISE`/`RACE_RUNS` | playout plumbing | delete (about 85 lines): exact branches |
| Shell of the score | `value` (110), `_add_harm` (29), `_add_support` (17) | strategy on rules reads | rewrite on events: about 120 lines |
| Strategy reading actions | `compel_worth` (36), `worth_of` (16), `threat_of` (21), `control_of` (13), `hold_threat` (21), `shot_threat` (15), `fixed_shot` (11), `trap_worth` (41), `drag_worth` (33), `words_only` + `TARGET_EFFECTS` (30), `shove_exposure` (49), `pushers` (27), `place_score` (41) | strategy | keep; their action reads become `R.expect()` / step kinds |
| Lookahead | `lookahead` (88), `play_out` (106) | strategy + plumbing | rewrite: `BranchDice`, merging, the cap |
| Sides, lethality | `lethality_of`, `done_with`, `goal_hp`, `real_foe`, `live_foes` (43) | strategy | keep |
| Idle and stall | `idle`, `marches`, `perching` (58), `stall_pressure`, `gap`, `harmed`, `Stall` (120) | strategy | keep |
| Styles | `STYLE_WEIGHTS` ... `styled` (77) | strategy | keep; knobs set per event type |
| Threat and position | `menace` (32), `in_the_way` (74), `threat` (15), `enemy_reach`, `threat_cells`, `foe_rows` (43), `exposure`, `_shot_share` (51), `shoved_near` (11) | strategy | keep |
| Moves | `options`, `legal` (91), `at`, `placed`, `engage_cell` (55), `moves()` and its helpers through `advance` (about 1 000), `describe`, `where_to` (44) | strategy | keep (legality already asks `R.why_not()`) |
| Picking | `choose` (50), `trouble` (22), `potential` (56), `evaluate` (53), `play_turn` (56), `turn_order`, `decided`, `roll_on` (73) | strategy | keep (`roll_on` follows the branches) |
| Big fights | `horizon` ... `_rank_moves` (about 290), `suggest`, `suggest_near`, `_cut_to_budget`, `no_friendly_fire` (225), `explain` (28) | strategy | keep |
| Fight screen helpers | `Repeats` (82), `Recent`, `rank_recent`, `pick_varied` (75), `promoted`, `_style_delta` (43) | strategy | keep |
| Small helpers | `held`, `spare`, `stamina_cost`, `needs_help`, `ally_readiness`, `wants_out`, `actions_for`, `situation`, `sheet_key`, `weapon_worth` (about 90) | strategy | keep |

Net: about 700 lines go, about 250 come back (`worth()`, `BranchDice`, the branch driver), on top of what #6 already
moved. `ai.py` should end under 4 100 lines with no read of an action's effect fields; `moves()` still reads what an
action is for (a push, a charge, a drag) through step kinds to pick cells.

## Decisions

### 1. Two ways to ask: `expected()` for the quick score, exact branches for the playouts

- **The quick score** (`value()`, hence `choose()`, the ranking and `potential()`) uses `R.expect(state, command)`: no
  state is built, each step reports what it would do. `choose()` scores every move of every turn of every rating
  duel (100-300 moves a pick): a `resolve()` per class per move would cost about 10 times a `value()` and turn the
  roster rating (about 12 s at `-j 8`) into minutes.
- **The playouts** (`lookahead()`) need real states, for `evaluate()` and so the reply can react: exact branches
  through `resolve()`.
- Rejected: branches for both (cost, above); `expected()` for both (a reply can't be chosen on an expectation, and
  states would have to be averaged).
- The two must agree for one move: for every action of `tests/fixtures/data/common/actions/` on its
  `balance.scenario()`, `R.expect()`'s class weights equal the depth-0 branches' and its expected damage equals their
  mean (a test).

### 2. `R.expect(state, command) -> Expectation`

An `Expectation` is a list of `Outcome(weight, events, label)`, weights summing to 1:

- **On the way:** for a command with a destination (`to`) and an action that isn't itself a movement, the movement
  step reports the chance the way stops the actor (the known `enter` effects on `R.move_path()` whose conditions
  stop a move, each once): today's `stop_chance()`, now in the rules. The stopped class carries the way's events
  only.
- **The attack pair:** `R.opposed(state, command) -> Opposed(atk, dfn, thresholds)` gives the fixed modifiers (the
  ones `resolve()` adds before rolling: stat, `to_hit`, conditions, escape penalty, range modifier, flank, charge,
  high ground, cover, darkness, cornered, stances, the empty-stamina −2) and the margin thresholds: 0, `CRIT_MARGIN`
  (5) and every `min_margin` its steps' checks use. `resolve()` calls the same function to roll, so they can't drift.
  The classes are the margin bands, each weighted by its share of the 100 pairs (`balance.margins()`). An `auto`
  action has one class.
- **Within a class**, each step's `expected(state, ctx)` returns the typed events it would emit, with expectations
  for numbers: `Damaged(who, mean, dist)` (`dist` the exact sum distribution, at most a few dozen values, after
  the stat bonus, charge, soft landing), a condition with its chance (a step behind a resist or cell check reports
  `p`), relation events (clinch, pin, hold started or ended), `SubmissionProgress`, `Compelled(who, turns)` (the
  expected obeyed turns, from the resist check), stamina, objects, moves and the cells a shove, drag or throw puts
  someone on, with those cells' `shoved` effects as further expected events (a fall from open air included).
- The view is the fighter's (`R.ai_view()`): unrevealed hidden traps and spent effects are not in it.
- **Cell costs for placement:** `R.expect_cells(state, who, cells, when)` returns the expected events of the known
  effects on `cells` for `when` (`enter`, `stay`, `shoved`). `hazard()`, `push_harm()` and `shove_exposure()` score
  those with `worth()`. If #6 left cell effects outside the step types, this change adds the expectation beside the
  code that applies them in the engine (one function per effect kind), not in `ai.py`.

### 3. Scoring events: `worth()` is the change of `trouble()`

`ai.worth(event, state, actor, sides, lethal) -> list[(label, amount, knob)]`. By default an event is worth the change
it makes to `trouble()` of whoever it happens to, signed: + for an enemy, − for the actor and allies. So the
heuristic and `evaluate()` use the same weights:

| Event | Default worth (the `trouble()` term) | Knob |
|---|---|---|
| damage | HP lost (mean) | damage |
| healed | −HP gained | (support) |
| condition added / removed | ± `harm_of(cond)` (bleeding per stack) | grapple for `pinned`, debuff on a foe, defense or risk on self |
| pinned by someone / caught in a hold | `PIN_TROUBLE` (6) / `HOLD_TROUBLE` (8) | grapple |
| stamina spent or gained | ∓ `STAMINA_WEIGHT` × amount (spare stamina of the held doesn't count) | stamina |
| object lost (disarm, drop) | `weapon_worth() / 2` | debuff |

A test builds each event type on `make_char` scenes, applies it and checks `worth()` equals `trouble(after) −
trouble(before)`.

**Strategy overrides** replace the default for a few events, because they are about what the event sets up, which
`trouble()` (a snapshot) can't see. A closed list, each a named constant, today's values:

| Override | Replaces | Why it's strategy |
|---|---|---|
| submission progress: `LOCK_WORTH` (8) + `PASS_OUT_WORTH` (10) shared over the hits still needed | `PROGRESS_TROUBLE` (5) per point | the payoff is turns away |
| compelled: `compel_worth()` × expected obeyed turns, `TURNED` per turn for a `choose` target | `harm_of("compelled")` | what obeying costs depends on the defender's options |
| pick-up: `weapon_worth()` in full | half of it | it is for the next blows |
| getting up (8.0), catching breath when low (5.0, else 0.3), off balance in reach (−1.0) | the condition or stamina term | tempo, not a snapshot |
| range intent: into a clinch (0.5), out of their grip (`GRIP_PART`, `hold_threat()`), backing off (−2.0), going to help (2.0) | none (range is no trouble) | intent, read from relation and position events |
| fleeing: `YIELD_FLEE` (6) for one who wants out, −20 otherwise | none | the fight is over for them |

Then the parts on top, as today: `DONE_PENALTY` (50) and done-with capping, "can finish them" (6 × the chance the
damage brings them to the goal HP, now from `dist`, not the mean), `FOCUS`, `RESCUE`, `ally_readiness()` on a buff,
the `LATER` parts (escape from a hold: the hold step's expected end-of-turn events × `HOLD_TURNS` plus
`PASS_OUT_WORTH`; `drag_worth()`; `TRAP_PART` with the hit class's expected damage; exposure and the place parts from
`Move.extra`) and the style knobs.

Gone with no replacement: the flat `crit × 2` (the crit class's own events count instead) and "nothing to pick up"
(−5; `R.why_not()` already refuses it).

`value()`'s signature, its memo and its `why` parts stay, so `rank_moves()`, `choose()`, `explain()` and the fight
screen don't change. Labels stay close to today's ("45% x 4.5 damage", "prone", "hold (1 of 3)").

### 4. `BranchDice` on named rolls

`BranchDice(script)` answers `roll(purpose, who, spec)` from `script[(k, purpose, who)]`, the k-th roll of that
purpose for that fighter. An unscripted roll raises `Unrolled(purpose, who, spec, k)`. `resolve()` is pure, so an
aborted call leaves nothing behind: no `R.fork()`, no `R.POOL` restore, no trap state save. The driver:

1. resolves the move with the script so far; on `Unrolled`, expands the roll into branches (below) and resolves each
   again with its longer script; a complete call yields `(weight, state)`;
2. **merges** branches with equal states (`FightState` equality), summing their weights;
3. **coarsens**: branches whose states are equal once every fighter's HP and stamina are masked are alike; alike
   groups larger than `DAMAGE_BANDS` (3) are cut into that many weight quantiles, each kept as the branch nearest
   the band's weighted mean HP, with the band's weight. A threshold (down, unconscious, a nerve check, waking, a
   broken compulsion) changes more than HP, so it is never coarsened away: the rules find the thresholds;
4. **caps**: beyond `MAX_BRANCHES` (64) the lightest branches are dropped and the rest renormalised; the move's
   explanation says "pruned" (with the share dropped);
5. for depth, each branch plays the next fighter's turn (`play_turn()` with `choose()`, the pick cached per state)
   with the same expansion, until `depth` turns or the fight is decided.

Expansions: `attack` with `defense` (one expansion; `R.opposed()` names the pair) → one branch per margin class, a
representative pair and the class's weight; a multi-die roll (`2d6`) → its exact sum distribution; a single die (`1d10`
nerve, pass-out, resist, initiative of a spawn) → its values, which merging folds back to pass and fail. `random()`
is never asked during a turn; `BranchDice` raises if it is (a test). Rolls stay named, so a new mechanic's roll
branches without AI code.

### 5. Scores, ties, budget

- A played-out move's score is Σ weight × (`evaluate(after) − before`), plus its `LATER` parts, minus `stalling`,
  plus its `style_delta`, as today. A branch where the actor fled scores `YIELD_FLEE` or −20 − before, as today.
- No noise: moves within `EPS` (1e-9) of the best are tied, ordered by the heuristic, marked `tied` and
  `tie_group` (`pick_varied()` reads it). `apart()`, `NOISE` and racing go.
- `Budget` loses `runs`, `race`, `race_small` and gains `branches` (`MAX_BRANCHES`); `SEARCH_RUNS`, `SIM_RUNS`,
  `SIM_SEED`, `RACE_RUNS` go. `top` (3) and `depth` (1) stay until the checkpoint says otherwise. The work budget
  counts one unit per `resolve()` of a branch; over `MAX_UNITS` the cut order is unchanged (fewer fighters, then
  shallower), and the last step lowers `branches` instead of runs.
- Repeatable by construction: no seeds anywhere in a suggestion.

### 6. Measurement and checkpoint

While measuring, the old paths stay behind switches: `ai.SCORE` (`"legacy"`: today's `body()`; `"rules"`) and
`Budget.exact` (False: sampled `Dice` on named rolls; True: branches).

- **Fidelity (information):** on `bench_grid.frozen_cases()` scenes, the top-4 agreement of `SCORE=rules` with
  `legacy`, and the parts that differ most, so the author sees what moved and why.
- **Strength:** mirror duels, at least 400: `tests/bench_quality.py --what versus --param SCORE=legacy,rules`
  (`choose()` on both sides: the ratings' AI); `tests/bench_search.py --what duels --cands E1 --ref D1x10x3` and
  `--cands E2 --ref D2x20x3` (suggestions).
- **Cost:** ms per pick (mean, p95) on the arena with 2 and 4 fighters (`bench_search.py --what speed`, `D1x10x3`
  against `E1`); `choose()` µs per pick and the roster rating's wall time (`--what rating`) with each `SCORE`;
  branches per move (mean, p95, how often the cap is hit); `bench_grid.py --check`.

The PR opens as a draft and stops. The author chooses: `SCORE=rules` (expected; the switch then goes), exact or
sampled playouts (if `E1` costs more than twice `D1x10x3` or loses clearly, sampled playouts stay, on named rolls,
and Decision 4's spec delta is dropped), depth, `MAX_BRANCHES`, `DAMAGE_BANDS`. After that the losing paths are
deleted in this change, the snapshots refrozen, the ratings rerun.

### 7. What happens to `exact-chance-playouts`

Superseded on `v2` (a note at the top of its proposal; it stays parked on `main`). Reused: `BranchDice`, margin
classes for the attack pair weighted over the 100 pairs, merging equal states, the `MAX_BRANCHES` cap, the
probability-weighted score with exact ties, the measurement (E1 against `D1x10x3`, E2 against `D2x20x3`, ms per
pick, branch counts). Dropped: the draw-order guess and `balance.rolls()` (named rolls say which die is which), the
`need=` keyword (merging folds a d10 into pass and fail), the hard-coded threshold list (coarsening by alike states
finds them), the sampled fallback past the cap (pruning keeps suggestions seed-free), re-running on `R.fork()`
copies (pure `resolve()`).

### 8. `balance` shares the modifiers

`balance.roll_bonuses(a, sc, vs, flanked=)` builds the command for its scenario and returns `R.opposed()`'s `(atk,
dfn)`; `odds()` and `margins()` stay. Its figures don't change (the balance tests check), and the three copies of the
roll modifiers become one.

## Risks / Trade-offs

- **Ratings and picks move.** `choose()` scores differently (one scale, exact finish chance, no crit fudge).
  Expected and accepted (house rule): refreeze, rerun, record.
- **`expected()` cost.** The quick score now walks steps; a slow `expected()` slows every rating. Mitigation:
  `situation()` caches per sheet what only depends on the sheet; the checkpoint measures `choose()` and the roster
  rating.
- **Coarsening hides a later threshold:** HP 1 and HP 5 after a hit are alike now and matter next turn. Bands keep
  three representatives, and depth 1 sees the reply; measured in the bench (branch counts against strength).
- **Override drift:** the overrides are where heuristic and evaluation disagree on purpose. They are a closed,
  named list in one place, and the `worth()`-equals-`trouble()` test covers everything else.
- **An `expected()` that lies.** A step whose expectation disagrees with its `apply()` misleads the AI. The
  agreement test (Decision 1) runs every fixture action through both.

## Open Questions

None left; the defaults are settled at the checkpoint by its numbers.

- **Cell effects**: Decided (2026-10-29): #6 leaves them out, so `R.expect_cells()` lives beside the engine's effect code
  (Decision 2).
- **Overrides in `trouble()`**: Decided (2026-10-29): not up front. The checkpoint's fidelity table shows where the playouts and the
  heuristic disagree; adopt an override there only where it changes picks.
- **Defaults after the checkpoint**: Decided (2026-10-29): exact playouts become the default if they cost at most twice
  `D1x10x3` and don't lose the mirror duels; otherwise sampled playouts stay, on named rolls. Depth, `MAX_BRANCHES`
  and `DAMAGE_BANDS` are the fastest setting within one standard error of the best.

## Measurements

(Filled in at the checkpoint: fidelity, mirror duels, cost, branch counts.)

## Roster ratings

(Filled in after the refreeze: `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`,
each sheet's level before and after.)
