## Why

Smoke runs on the maps upgraded with levels showed two problems. A stair one cell wide deadlocks: a fighter on the
landing and one at the foot of the stair block each other's way, can't reach each other (melee never crosses levels),
and the AI covers up until the round cap. And the AI hardly ever climbs on its own: it goes up only when a throw from
above beats closing in this turn, so with ground starts nobody used Riverside Loft's mezzanine in 12 fights, and the
stands of Rec Center Court saw one throw in 36 fights.

## What Changes

- The two ends of a stair (an `up` cell and its landing, the cell above it) count as adjacent: fighters standing on
  them are in striking range (or clinch), see each other and can fight hand to hand. Flanking and zone of control
  don't reach across a stair, and a push, drag or throw between the two ends doesn't move anyone across levels (the
  target braces on the stair; the action's other effects apply).
- The AI plans for high ground: a fighter who can't reach an enemy this turn and holds a throwable or ranged object
  (or can pick one up on the way) considers perches, cells on a higher level in sight and throw range of the enemy, as
  goals beside the enemy itself, scored by the steps to get there and the worth of shooting from above; a perch that
  is about as close as closing in wins for a fighter with something to throw.
- Measured outcome: in AI-vs-AI smoke runs on Riverside Loft with ground starts and bottles upstairs, fighters climb
  and throw from above in a meaningful share of fights (recorded before and after in the design).
- AI decisions change on purpose (only on maps with levels): refreeze the AI snapshots only if they move; rerun the
  ratings if they do.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `map-levels`: the ends of a stair are adjacent.
- `fight-ai`: perches as goals for fighters with something to throw.

## Impact

- `src/fights/engine/resolve.py` (distance / range bands / sight between link ends, `sync_ranges`, `derived_range`,
  flanking and zone of control exclusions, push / drag / landing between link ends), `src/fights/engine/ai.py`
  (`advance()` / goal selection, perch goals, `_shooting_cells` reach, the high-ground worth), narration ("on the
  stairs").
- Tests: `tests/test_levels.py` (adjacency across a stair, no deadlock with a one-wide stair), `tests/test_ai_*`
  (perch goals); a fixture map with a one-wide stair if the loft fixture doesn't serve.
- Data: the upgraded maps may go back to one-wide stairs where that reads better (optional).
