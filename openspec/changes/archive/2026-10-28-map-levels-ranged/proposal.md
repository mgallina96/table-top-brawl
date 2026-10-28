## Why

After map-levels-core, actions that need sight can't reach another level. A balcony is only interesting if you can
throw a bottle down from it, and if being up there is an advantage.

## What Changes

- Sight across levels: a fighter sees a cell on another level when the line between them passes, at every level it
  crosses, through open air (a 3-D line of sight over the stacked levels); cells under solid floor are out of sight
  from above unless the line comes in past the floor's edge.
- Ranged actions (the ones that need sight today: throws, shots) can target a fighter on another level they can see;
  range counts the horizontal distance plus one per level of difference (to tune).
- High ground: an action used from a higher level against a lower one gets +1 to the attack roll (`["from above", 1]`
  in the parts; to tune); used upward, cover-like −1 or nothing (to decide in the design).
- Cover across levels: a balcony railing (cover) next to the defender counts against shots from below.
- The AI's exposure and threat use real cross-level sight and the high-ground bonus; it values standing upstairs with a
  ranged object.
- Narration: "throws the bottle down from the mezzanine".

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `map-levels`: sight and ranged actions across levels, high ground.
- `fight-ai`: cross-level exposure and high ground.

## Impact

- `src/fights/engine/resolve.py` (`sees`, `sight_problem`, `flight_line`, cover, `_attack_side`), `src/fights/engine/
  ai.py` (exposure, threat cells), the sight cache (cross-level pairs), narration; the fight screen's sight overlay.
- Depends on map-levels-core (and map-levels-screen for the overlay). Design, specs and tasks are written once
  map-levels-core has landed.
