## Why

v1 maps have two kinds of cell: floor and blocking (walls, the bar, tables). Real rooms have more texture: tables
you can vault, chairs and crowds that slow you down, a bar you can hide behind, a pillar that blocks a thrown bottle,
a pool cue that reaches two cells. Agreed as a later addition (plan: `next_features/14_grid_movement.md`). **Draft:
only the proposal; design, specs and tasks come once v1 has landed.**

## What Changes

- **Slow cells**: legend `cost: N` (entering takes N steps of speed): chairs, a crowd, broken glass.
- **Vaulting**: legend `vault: true` (a blocking cell that can be crossed for 2 steps, with an AGI check? or a
  `vault` action): tables, the bar.
- **Line of sight**: blocking cells (legend `opaque`, default = `blocks`) block throws, shoot and speech-at-distance
  (compels, taunts); Bresenham line between cell centres, symmetric.
- **Cover**: legend `cover: N` gives defense +N against ranged attacks whose line passes the cell next to the
  defender.
- **Reach weapons**: object `reach: 2` (pool cue, broom): striking actions with that object held work at distance 2;
  zone of control unchanged.
- Hazards (open question): a `hazard` cell that hurts whoever is pushed into it (a fireplace, broken glass).
- AI and balance: `place_score()` and exposure count cover and line of sight; scenarios add the features the action
  needs.
- Narration (`add-grid-narration`): `place_of()` names the nearest feature by straight distance, through walls;
  with line of sight it should only name features the cell can see.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: cost, vaulting, line of sight, cover.
- `objects`: reach.
- `data-validation`: the legend and object fields.
- `fight-ai`, `balance-analysis`, `fight-screen` (drawing slow/vaultable cells, line-of-sight hints), `narration-output`
  ("vaults the table", "ducks behind the bar").

## Impact

- `resolve.py` (`reachable()` costs, `line_of_sight()`, cover in the roll modifiers), `schema.py`, `ai.py`,
  `balance.py`, `fight.py`, maps; rerating.
