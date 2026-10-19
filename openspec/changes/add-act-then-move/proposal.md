## Why

v1 turns are move, then act (`add-grid-movement`). Acting first and moving after (jab, then step out of reach; pick
up the bottle, then back off; shove, then follow up toward the door) is a big part of tactical play, and was agreed
as wanted, but it changes the balance of zone of control and needs the AI to plan two movement segments. Kept out of
v1 on purpose (plan: `next_features/14_grid_movement.md`). **Draft: only the proposal; design, specs and tasks come
once v1 has landed and been played.**

## What Changes

- A turn's free movement can be split around the action: `to` before and `then` after, the two together within
  speed (`resolve(..., to=, then=)`, CLI `--then X,Y`, TUI: a second destination after choosing the action).
- Zone of control after the action: leaving an enemy you just attacked stays a 1-cell step (no free hit-and-run);
  a full move away still needs `disengage`. To decide: does a miss forbid the step?
- Movement actions (dash, disengage, drag) keep carrying the whole movement; no split for them.
- `why_not` checks that the second segment is reachable from the post-action state (the action may have moved,
  knocked down or clinched the actor).
- AI: the post-action step becomes part of a move (`then`), scored by exposure at the final cell; the candidate count
  is capped like the destinations.
- Narration: the second movement sentence follows the action ("...then steps back out of reach").

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: split movement, zone of control after acting.
- `action-resolution`: turn order (move, act, move).
- `fight-ai`, `fight-screen`, `resolve-cli`, `narration-output`: the second segment.

## Impact

- `engine/resolve.py` (`resolve()` second segment, after `end_turn`'s effects? to decide: before bleeding/timers is simpler),
  `engine/ai.py`, `fight.py`, `engine/rating.py` (rerate), tests.
- Rebalance: hit-and-run strengthens high-speed, high-AGI fighters; the roster gets rerated.

## Open Questions

- Does the post-action step happen before or after the end-of-turn effects (bleeding, holds)?
- Is the split free, or does a post-action move cost 1 stamina?
