## Why

Death actions (`death-actions`) made the siege mech explode and the blobling burst, but the AI's judgement doesn't
know: it finishes a mech with its fists while standing in the blast, lingers next to a mech bleeding out, and never
sees that killing a mech next to its foes is worth more. The playouts resolve blasts for real, but the heuristic
(`choose()`, the rating's AI, and every move's base score) prices none of it.

## What Changes

- **A kill that sets off a death action is priced.** When a move is expected to kill a fighter with a death action,
  the move gains a part for the blast: the expected harm the death action does to everyone it would catch (the actor
  where the move leaves them, their allies, their foes), signed by side as any other harm, weighted by the move's
  chance to kill.
- **Standing in a blast is exposure.** A cell inside the area of a fighter with a death action costs the expected harm
  of that blast to the fighter standing there, times the chance that fighter dies before the stander's next turn
  ("ripeness"): nothing for one far from the death line, most of it for one down and bleeding out.
- `explain()` names both parts. A scene without death actions scores every move exactly as before.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-ai`: two added requirements, the blast of a kill in a move's worth and the blast in a cell's exposure.

## Impact

- `src/fights/engine/ai.py` (a move's worth for a kill, `place_score()` / `exposure()`, `explain()` labels, new
  constants), possibly a helper in `expect.py` or `resolve.py` for a death action's area and catch list from a given
  place (shared with the rules' `fire_death_actions()` so the AI and the rules agree on who is caught).
- The frozen AI snapshots: the fixtures have no death actions, so they should not move; the shipped blobling and
  siege mech fights play differently (expected).
- `docs/dev/ai.md` (a paragraph under "Strategy that bites"), `docs/manual/ai.md` if it describes what the AI weighs.
