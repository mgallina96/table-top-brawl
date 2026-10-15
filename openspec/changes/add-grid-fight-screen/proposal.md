## Why

After `add-grid-movement` the fight screen plays on the grid but can't show it: fighters are auto-placed and the
user can't pick where to move. A tactical game needs to see the room and choose the cell. Plan:
`next_features/14_grid_movement.md`.

## What Changes

- A **map pane** in `fight.py`: 2 characters per cell, fighters as 2-letter initials colored by side (`[AI]` ones
  marked, down/unconscious dimmed), map features drawn from the legend's glyphs, the actor highlighted.
- **Choosing the destination**: when the map pane has focus, arrow keys / hjkl move a cursor over the reachable cells
  (shaded), Enter sets the turn's destination; a mouse click on a reachable cell does the same; `Esc` = stay. The
  action list is rebuilt for the destination (actions judged from there, with the reason for the blocked ones).
  Dash and disengage shade their own (larger or ZOC-free) area.
- **Away cell**: for a slipping-away action the user can pick where they end (`away`), else the engine's choice.
- **Placement screen** (`PlacementScreen`) at the start when anyone isn't placed: place each fighter by cursor, or
  `a` for auto-placement (sides on opposite halves); also used for joiners and spawned creatures.
- **CLI flags**: `--map PATH`, `--place NAME=X,Y` (repeatable).
- **fight.settings** saves `map`; `--resume` loads it (positions are already on the sheets).
- The AI suggestion (`i`) and auto turns set the destination too, once `add-grid-ai` provides one; until then they
  stay put.
- Log lines for moves ("Marco moves to the bar side" comes with `add-grid-narration`; here: "Marco moves").

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: the map pane, destination and away picking, placement, joiners placed, settings with the map.

## Impact

- `fight.py`: new `MapView` widget, `PlacementScreen`, `FightApp.dest` / `away` per turn (reset on each turn), the
  action list built for `dest`, `do_action()` passing `to`/`away`, roster join/spawn through placement,
  `save_settings()`/`load_settings()` with `map`.
- `tests/test_fight.py`: headless tests for the pane, cursor, click, placement and resume.
- No engine changes.
