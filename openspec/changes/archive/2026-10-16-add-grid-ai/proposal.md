## Why

After the first grid changes the AI only moves through movement actions (dash, disengage) and plays every other
action from where it stands. It never walks up and punches, flanks, runs to the door, picks up the bottle across the
room or drags someone to the wall. The strength ratings and the auto-play depend on it, and the rules of the grid
(speed, dash costs, flanking, charge) need a balance pass that only a competent AI can measure. Plan:
`next_features/14_grid_movement.md`.

## What Changes

- **Moves as intents**: `options()` returns (destination, action, target, object, named character). For each action
  and target it offers a few good cells from which the action is legal (`DEST_PER_ACTION`, 3), ranked by a cheap
  positional score (flanking, fewest other enemies adjacent, next to the wall for wall moves, straight run-up for
  charges), plus pure movement intents: stay, the safest cell, toward the nearest exit, toward the best object,
  next to an ally in trouble. The list stays small enough for rooms up to 12×8 / 10×10.
- **Positional value**: `value()` gains `exposure` (the enemies who will be adjacent at the end cell, times their
  threat), the flanking bonus through the exact odds, and `potential()` computed at the destination. `LATER` parts
  for moving toward something useful next turn (an object, an exit while wanting to yield).
- **Lookahead with moves**: the played-out moves include the destination; `evaluate()`'s position term uses
  potentials at the new cells. Same seeds, same `SIM_TOP` / `SIM_RUNS`.
- **Fight screen**: `i` and auto turns set the destination and away cell with the action; `explain()` names the
  move ("moves next to Dario, flanking with Lucia").
- **Ratings on the arena**: `duel()` places both fighters on the default arena 4 cells apart (west/east of the centre
  row, sides swapped every other duel for fairness); `DUEL_SIDES` unchanged.
- **Rebalance**: rerate the roster and the creatures; tune `speed`'s formula, `close_in`/`back_off` costs, the
  closing actions' gates and the flanking bonus until the calibration holds again (baselines at their level, frail
  below elite). The before/after numbers go in the design.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: moves include a destination; positional scoring; lookahead with moves.
- `strength-rating`: duels on the arena with placement; calibration rerun.
- `fight-screen`: suggestions and auto turns set the destination.
- `balance-analysis`: the figures account for the move (an action's reach from a starting distance).

## Impact

- `ai.py` (`options()`, `destinations()`, `value()`, `potential()`, `lookahead()`, `explain()`), `rating.py`
  (`duel()` placement), `fight.py` (`select_pick()` sets dest/away), `balance.py` (`analyze()` reports reach), data
  tweaks from the rebalance (mirrored to the skill), `tests/test_ai.py`, `tests/test_rating.py`.
- Performance: duels get slower (more options per turn). Budget: a roster rating under 1.5× today's; if not,
  `optimize-grid-ai` comes first.
