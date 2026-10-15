## Why

`add-grid-movement` tells a move in one flat sentence ("Marco closes in on Dario."). The narrator can't see the map,
so the summary is the only way the room reaches the prose: where people end up, who circles whom, who gets driven
against the bar, who heads for the door. Plan: `next_features/14_grid_movement.md`.

## What Changes

- Movement sentences built from **relative position and named features**, never coordinates: closing in, backing off
  toward a feature, circling behind someone, stepping in beside an ally, cutting someone off from the door, heading
  for the exit, walking over to an object.
- Pushes, drags, throws and charges described with the feature they end against ("drives Dario back against the
  bar", "hauls her toward the door", "lands by the tables", "charges across the room").
- **Flanking** told ("with Lucia at his back").
- A short **positions line** on request (`resolve.py status --prose`, `s` copies it with the summaries in the TUI
  through a toggle): one sentence per fighter, "Marco is by the bar, close to Dario; Lucia stands near the door".
- Movement flags and events reworded through `FLAG_TEXT` / `summary()`; the no-digits / no-"turn" check covers the
  new sentences.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `narration-output`: movement and position in words.
- `resolve-cli`: `status --prose`.
- `fight-screen`: copying the positions line.

## Impact

- `resolve.py` (`summary()`, `describe_move()`, `where()`, `FLAG_TEXT`), `fight.py` (copy toggle), `tests/test_summary.py`,
  simulation's no-digits check (feature names come from map legends: shipped maps must have digit-free names).
