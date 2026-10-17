## Why

Maps have two kinds of cell: floor and blocking (walls, the bar, pillars). Real rooms have more texture. Some things
slow you down: chairs, a crowd, broken glass. A table can be climbed over. A crowd hides you, a window doesn't.
Glass cuts, chairs trip, and a fireplace burns whoever is shoved into it. Today none of this can be said in a map,
and nothing stops a bottle from being thrown through a wall.

## What Changes

The legend entry of a glyph gains three optional properties.

- **`cost: N`** (an integer ≥ 1, default 1): the steps of speed it takes to enter the cell.
  - Free moves, dashes, disengages and path distances add costs instead of counting cells.
  - Floor is 1, a crowd or chairs 2.
  - A blocking cell with a `cost` is **crossable**: a table or the bar can be climbed over for that cost but not
    stood on.
  - Pushes, drags and throw landings ignore cost; they still stop at blocking cells.
- **`opaque: bool`** (default: the cell's `blocks`): whether it blocks line of sight.
  - A window blocks movement but not sight. A crowd lets you through but blocks sight.
  - Opponent actions used at distance 2 or more need line of sight to the target: throws, `shoot`, taunts and compels,
    and any other ranged action. Otherwise they are refused with "can't see <name>". Movement and closing actions
    don't need it: they get there first.
  - Fighters don't block sight.
- **`effects: [...]`**: what the cell does to a fighter. Each effect has:
  - **`when`:** `enter` (moving into it on one's own turn), `stay` (ending one's turn on it) or `shoved` (pushed,
    dragged or thrown into it);
  - **a `check`** (`{stat, dc}`: d10 + stat against dc avoids it; none = always);
  - **what happens:** `conditions` (the same entries as `on_hit`: a name or `{cond, turns}`) and/or `damage` (dice);
  - **optional `text`** for the narrator ("trips over a chair").

  When effects apply: at the end of the turn, after the action, once per effect per turn, so crossing three glass cells
  is one check. Movement still draws no dice, and the legality of "move, then act" stays fully predictable.

**Around the engine:**
- **Line of sight** (`R.sees(a, b, grid)`): a symmetric line between cell centres, cached per map.
- **Places in words:** `place_of()` only names features the cell can see.
- **The map editor:** cost and opaque get their own fields in each legend row; effects are edited in the JSON tab.
  `lint_map()` checks the new fields.
- **The fight screen:** the details of a destination say what it costs and what it may do ("crowd, slow (2)", "broken
  glass: may cut"). The legend marks slow and crossable features.
- **The AI:**
  - Movement costs and line of sight come in through `reachable()`, `path_steps()` and `why_not()`.
  - Exposure counts only ranged enemies that can see the cell.
  - Whether hazards need a hand-written term in `value()` or are left to the playouts is decided from
    `deeper-ai-search`'s result.
- **A new shipped map, `maps/bar.json`,** uses all of it: tables to climb, chairs that trip, broken glass, a window, a
  crowd by the bar, and a fireplace.

**Not in this change:** cover bonuses, reach weapons, vaulting as an action with its own check, and new conditions
(burning, freezing). Effects use the existing conditions until those exist.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: maps (the new legend fields), move then act and zone of control with costs, path distance with
  costs; new: crossable cells, line of sight, cell effects.
- `data-validation`: map records (cost, opaque, effects).
- `narration-output`: places only name visible features; effect sentences.
- `fight-ai`: terrain in the AI's judgement.
- `editor`: legend editing (cost, opaque).
- `fight-screen`: terrain in the map pane's details and legend.

## Impact

- `resolve.py`: `reachable()`, `path_steps()`, `move_cells()`, `default_destination()`, `sees()`, `why_not_free()`
  (line of sight), cell effects in `resolve()`, `features()` / `place_of()`.
- `schema.py`: `LegendEntry`. `balance.py`: `lint_map()`. `ai.py`: `exposure()`, candidates.
- `mapview.py` / `fight.py`: legend and details. `editor.py`: `LegendRow`.
- New map: `maps/bar.json`.
- Tests: `tests/test_terrain.py` (new); the simulation also runs on the bar map; narration's no-digits check covers
  effect texts.
- **Ratings don't move:** duels are on the arena, which has no terrain.
- **Order:** implemented after `deeper-ai-search` merges. It changes what the AI measures (weighted paths, line-of-sight
  checks in `why_not()`), and its result decides how much AI work hazards need.
