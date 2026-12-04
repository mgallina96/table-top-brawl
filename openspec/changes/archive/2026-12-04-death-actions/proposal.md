## Why

Some creatures should do one last thing when they die: a blobling bursts into an acid puddle, a mech explodes. The
rules already hear every death at the end of a turn (traits and splits fire there) and already have the effects
(area actions, the acid `spill` step, fire damage), but nothing lets a death set off an action.

## What Changes

- An action may carry `"trigger": "death"`: a **death action**. It is never taken in play (the rules refuse it, the
  AI never picks it, the action picker leaves it out); it fires by itself when its fighter dies. Going down, passing
  out or wanting to yield does not fire it.
- A death action is an `around` area action played from the dead fighter's cells, which (unlike a living actor's
  `around`) are part of the area, so a puddle covers the spot where the blobling fell. Its `size` may be 0 (only those
  cells). It costs nothing, ignores `requires` and `charges`, and rolls its attack on the action's stat and `to_hit`
  alone (no wounds, conditions or stance: the dying are no worse at exploding).
- At the end of every turn, played or skipped, death actions fire for the turn's deaths in the order they happened,
  **before** traits and splits. Deaths a death action causes fire their own death actions in the same pass (chain
  reactions), and the traits and splits that follow hear every death. Each fighter fires its death actions once.
- A new event `LastAct(who, action)` comes before the area's own events; the narrator tells it as the fighter's last act.
- Validation: a death action must be `target: "area"` with shape `around`, no steps on the actor, no `spread`; the
  common action pool may not hold one (everyone would explode).
- Content (tasks, not requirements): `blobling` gets an acid burst, `siege_mech` an explosion.

## Capabilities

### New Capabilities

- `death-actions`: the `trigger: "death"` field and its validation, when and how a death action fires (order,
  chains, area, dice), its refusal in play, its event and its words.

### Modified Capabilities

(none: traits and splits keep their requirements; they already go through every `Died` of the turn, which now
includes the deaths death actions cause.)

## Impact

- `src/fights/engine/schema.py` (the `trigger` field and the death action's shape), `steps` validation, the balance
  lint (the common pool), `resolve.py` (`fire_death_actions()` in `close()` and `upkeep_scene()` before
  `fire_traits()`; the area resolution reused for a dead actor; `why_not` refusal), `events.py` (`LastAct`),
  `narration.py`, `balance.py` (action figures skip or set up death actions), the web fight's action picker.
- Seeded fights without death actions draw the same dice; the frozen AI snapshots don't move (the fixtures have none).
- Strength ratings of creatures that gain a death action change (expected).
- Manual: `docs/manual/actions.md`, `docs/manual/creatures.md`, the generated field and event references.
