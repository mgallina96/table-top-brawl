## Why

v1 turns are move, then act (`add-grid-movement`). Acting first and moving after (pick up the bottle, then walk on;
throw it at someone across the room, then go for the door; shove, then follow up) is a big part of tactical play, and
was agreed as wanted, but it changes the balance of zone of control and needs the AI to plan two movement segments.
Kept out of v1 on purpose (plan: `next_features/14_grid_movement.md`); v1 has landed and been played.

## What Changes

- A turn's free movement can be split around the action: `to` before and `then` after, the two together within
  speed (path cost), free of stamina and drawing no dice (`resolve(..., to=, then=)`, `why_not(..., then=)`, CLI
  `--then X,Y`, TUI: a second destination after choosing the action, `W`).
- Zone of control after the action: a fighter adjacent to an enemy who can act (judged once the action is resolved)
  may only move to a cell still adjacent to every such enemy, so one step that stays in their reach; leaving an able
  enemy's reach still needs `disengage`. Hit or miss doesn't matter, only who can still act. A fighter who started the
  turn caught (next to an able enemy) moves one cell in the whole turn: before the action or after it. Entering a new
  enemy's reach on the second move ends it, as today. So the split is for acting first and then closing in or moving
  on, not hit-and-run.
- Actions that carry movement themselves (dash, disengage, drag, closing actions, slipping away, flee) get no split.
- `why_not` checks what the action can't change (the action allows a split, the cell, the speed left, the one step of
  a fighter caught at the start); the second segment is then checked again from the post-action state when it is
  played, and when the action made it illegal (it knocked the actor down, clinched them, left the target on the cell,
  an enemy still holds them) the actor stays and the outcome says why (`then_blocked`).
- The post-action move happens before the end-of-turn effects: `shoved` and `stay` cell effects (`stay` on the final
  cell), bleeding, holds, timers.
- `enter` effects apply on entry, during the move, not at the end of the turn (this changes today's move-then-act
  too), on every move of the actor's own turn. An effect that incapacitates the mover (prone, pinned, down, or no
  longer able to act) stops the move on that cell and ends the turn: before the action, the action isn't taken (no
  roll, its stamina cost not paid, `result` "interrupted", a new `interrupted` record, "The jab never comes."); after
  it, the rest of the move is lost; a dash, disengage, slip-away or drag loses the rest of its movement. Other effects
  (bleeding, damage that leaves HP above 0) apply on entry and the move goes on. The end of the turn runs as usual.
  The check d10 is now drawn during the move, before the attack roll (the `ScriptedRNG` draw order changes).
- AI: a destination whose way can trip the actor loses the stop chance times the action's worth ("terrain: may not
  get there").
- AI: the post-action move becomes part of a move (`Move.then`), candidates from the cells reachable after the action
  if it changes nothing, scored by exposure at the final cell, at most 2 per (action, target).
- Narration: `moved` is the move before the action, a new `moved_after` the one after; the summary tells the second
  movement right after the action ("Then Aida Grassi makes for the door."), no digits, no "turn".

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: the move after the action, zone of control after acting, cell effects after the second move.
- `action-resolution`: turn order (move, act, move, end-of-turn effects).
- `fight-ai`, `fight-screen`, `resolve-cli`, `narration-output`: the second segment.

## Impact

- `engine/resolve.py` (`why_not()`, `resolve()`/`_resolve()`/`close_turn()`: the second segment before the cell
  effects and `end_turn()`; `walk()` and every own move applying `enter` effects cell by cell and stopping on an
  incapacitating one; the stamina cost paid once the action is reached; `describe_move()` twice, `summary()`, `beat()`, the CLI), `engine/ai.py` (`Move.then`,
  `moves()`, `describe()`, `play_turn()`, `lookahead()`), `fight.py` (`W`, the second destination, the details, the
  log), `ui/mapview.py` (the second path in the preview and the animation), tests, docs/dev and the manual.
- Rebalance: AI decisions and ratings move; terrain turns get harsher (a failed chair check now costs the action),
  and every scripted-RNG test with an `enter` effect before the action changes its draw order. Implemented in one batch with `add-ai-personalities` and `add-cover`: the
  strength gate, the timing benchmarks, the `frozen_ai.json` refreeze and the roster rating rerun run once for the
  batch.

## Open Questions

None left. Resolved:

- The post-action step happens before the end-of-turn effects (bleeding, holds, timers, cell effects): terrain
  entered on the second move counts this turn.
- The split is free: no stamina; the two segments together stay within speed.
- A miss doesn't forbid the step: what limits it is who can still act next to the actor after the action.
