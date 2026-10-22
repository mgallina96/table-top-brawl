## Why

Nothing an action does can change how far someone moves. Speed is fixed by the sheet (`speed`, else 2 + AGI // 3).
Movement is only ever blocked whole, by special cases in `move_block()`: down, pinned, clinched. A leg kick that
hobbles, a stamp on the foot that pins someone in place, a burst of speed: none of these can be written today.

## What Changes

- **Conditions get a speed factor.** A condition can carry a `speed` multiplier, beside its attack and defense
  modifiers and its default duration. Most conditions have none, which counts as ×1. A fighter's effective speed is
  their sheet speed times the product of the factors of their conditions:
  - rounded half up;
  - never below 1 while every factor is above 0.
- **A factor of 0 roots.** It blocks every movement the fighter makes themselves:
  - the free move, dash and disengage;
  - closing in (tackle, charge, any action that steps in from 2 cells);
  - slipping away;
  - the move after the action;
  - fleeing to an exit.

  Forced movement still happens: being shoved, dragged, thrown or knocked back. A rooted fighter can still act from
  where they stand.
- **Three new conditions:**
  - `slowed`: ×0.5, 2 turns;
  - `rooted`: ×0, 1 turn;
  - `hastened`: ×1.5, 2 turns, a self condition.

  Each has its narrator words. The AI scores the first two as harm and `hastened` as a gain.
- **Three new common actions use them:**
  - `leg_kick`: a low kick to the thigh that slows on a hit;
  - `stamp_foot`: a stamp on the foot in the clinch that roots on a solid hit;
  - `sprint`: a burst that hastens the actor.

  They're mirrored into the skill's references, like every common action.
- **Everything that reads speed follows on its own:** reach, the AI's threat cells and marches, dash and disengage
  distances, and the fight screen's shading.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grid-movement`: "Speed" (conditions scale it), and a new requirement on what being rooted blocks.
- `action-resolution`: "Condition modifiers" lists the speed factor and the three new conditions.

## Impact

- `src/fights/engine/vocab.py` (`CONDITIONS` and a speed-factor table), `resolve.py` (`speed()`, `move_block()` or
  `_held_still()`, `BEAT_COND`, the refusals for actions that move the actor), and `ai.py` (`HARM` entries).
- `schema.py` if conditions are validated by name.
- `data/common/actions/actions.json` with three actions, mirrored into
  `.claude/skills/brawl-character/references/common_actions/`. `balance.scenario()` must make them legal.
- Tests: speed scaling and rounding, stacking, the minimum, rooting (each blocked movement, each forced one allowed),
  the narrator words, and the three actions on fixture sheets. The fixtures in `tests/fixtures/data/` stay as they
  are, since new actions are tested through synthetic data or by adding them to a test copy.
- The AI changes on purpose: refreeze `frozen_ai.json` if it moves, and rerun the roster ratings (house rules).
- Docs: `docs/dev/engine.md` (conditions) and `docs/dev/grid.md` (speed, rooted); the manual's rules page (conditions
  and movement) and the generated field references.
