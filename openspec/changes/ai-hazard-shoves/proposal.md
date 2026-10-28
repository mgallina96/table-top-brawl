## Why

Maps now carry hazards meant to be shoved into (the loft's stairwell and windows, the gym's racks and ropes, the
alley's dumpsters, the pit's spikes), but the AI never uses them: its heuristic scores a shove, drag or throw only by
the action's own effects, so a shove next to the stairwell ranks the same as on plain floor (12th to 19th in a test
on Riverside Loft) and never reaches the three moves the playouts check. Forced into a playout, the same shove was
worth as much as the AI's best pick. The heuristic also charges a shove "backing off", as if it ended the fight at
range.

## What Changes

- The AI's score of an action that moves its target (push, drag, a throw's landing) gains a part for the target's
  `shoved` effects on the cells the engine would move them through and onto (including the blocking cell a push ends
  against), as the chance to hit times the expected harm, through the same lethality rules as the action's damage.
  Hidden cells the AI hasn't seen stay unknown, as today.
- The AI chooses where a throw lands (`land`) and where a drag ends (`to`) among the cells the engine allows, by that
  hazard worth (today it always takes the engine's default).
- A push no longer counts as "backing off": the actor stays put, so the range part follows the target's new cell.
- The cell-choice bonus for "a shove from here ends against a wall" weighs the wall cell's own `shoved` effects (a
  window counts more than a plain wall).
- Standing where an enemy's shove would put the AI's fighter into a hazard counts in that cell's exposure, as the
  enemy's chance to hit times the harm.
- AI decisions change on purpose: the AI reference snapshots are refrozen and the roster ratings rerun.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-ai`: shoves, drags and throws are worth the hazards they put the target into; the AI picks a throw's landing
  and a drag's end; a push isn't backing off; exposure counts being shoved into a hazard.

## Impact

- `src/fights/engine/ai.py` (`body()` or a new part beside it, `range_after()` / `_add_range`, `place_score`,
  `rough`, `drag_worth`, the move list for `land` / drag `to`, `exposed`), possibly a small engine helper in
  `src/fights/engine/resolve.py` that returns the cells a push / drag / landing would cross and stop on without
  resolving (shared with the fight screen's push preview if it fits). No rule change in `resolve()`.
- Tests: `tests/test_ai_grid.py` (or a new `tests/test_ai_hazards.py`) on a fixture map with a shove hazard; AI
  snapshots refrozen (`tests/test_frozen_ai.py --snapshot-update`); ratings rerun and recorded.
- Docs: `docs/dev/ai.md`; manual `docs/manual/ai.md` if it describes what the AI considers.
