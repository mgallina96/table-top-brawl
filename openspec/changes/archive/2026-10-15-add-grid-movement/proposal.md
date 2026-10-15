## Why

Distance is a pairwise relation (`current_status.range`, `set_range()`), not a place. With three or more fighters it
can't stay consistent (A clinched with B, B striking C, A apart from C is allowed), and nothing can say where anyone
is. The aim is a tactical game: fighters stand on a grid, move, then act. This change lays the foundation every other
grid change builds on (plan: `next_features/14_grid_movement.md`).

## What Changes

- **Maps**: a JSON map (`rows` of ASCII cells + a `legend` naming each glyph, its tags and whether it `blocks`),
  validated by `schema.py`. Shipped default `maps/arena.json` (10×10, walled, one door), used whenever no map is given.
- **Positions**: `current_status.position: [x, y]` per fighter. **BREAKING (semantics)**: distance is derived from
  positions (Chebyshev; adjacent = striking, ≥ 2 = apart); clinch stays a relation between two adjacent fighters.
  `current_status.range` stays as the engine-maintained cache of that, so `get_range()` and its readers keep working.
- **Move, then act**: `resolve(..., to=(x, y))` moves the actor before the action. Free, up to `speed` (optional
  sheet/template field, else `2 + AGI // 3`), around blocking cells and standing enemies, never ending on an occupied
  cell. Movement draws no dice.
- **Zone of control**: starting next to an enemy who can act allows a 1-cell step only; entering a cell next to an
  enemy ends the move. Clinched, pinned, prone and down fighters don't move. "Enemy" uses sides, which move from
  `ai.py` to the engine (`R.side_of()`, `R.allied()`, `sides=` on `why_not`/`resolve`).
- **Movement actions**: new action fields `move: "dash" | "disengage"` (the action carries the turn's movement:
  dash = up to 2× speed, disengage = up to speed ignoring zone of control, on a hit) and `push: N` (on a hit the
  defender is pushed N cells straight away from the actor). `close_in` becomes a dash, `back_off` a disengage,
  `shove` a push 1.
- **`set_range` on the grid**: clinch ↔ striking changes only the relation; `apart` from adjacent moves the actor one
  step away on a hit (`away=(x, y)`, else the engine picks); closing actions used from distance 2 (`range` lists
  `apart` and `set_range` is striking or clinch: tackle, lunge, ram, toe_touch_kick) step the actor in first.
  `set_range()` the function stays as a setup helper: on unplaced fighters it places them on the arena to match.
- **CLI**: `--map PATH`, `act ... --to X,Y [--away X,Y]`, `place FILE X,Y`, `range` places to match, `status` and
  `options` show positions and reachable cells.
- **Narration**: a first movement sentence ("X closes in on Y", "X backs away from Y"); the rich version is
  `add-grid-narration`.
- **Editor**: form fields for `move`, `push` and the sheet/template `speed`.

## Capabilities

### New Capabilities

- `grid-movement`: maps, positions, derived distance, speed, the move phase, zone of control, movement actions.

### Modified Capabilities

- `action-resolution`: distance is derived from positions; a turn starts with the move; `set_range` semantics on the
  grid; dead fighters leave the grid's occupancy.
- `grappling`: a clinch is between adjacent fighters and pins the pair in place.
- `resolve-cli`: `--map`, `--to`, `--away`, `place`; `range` places fighters.
- `data-validation`: the map schema, `speed`, `move`, `push`, `position`.
- `narration-output`: a sentence for the move.
- `editor`: `move`, `push`, `speed` fields.
- `balance-analysis`: scenarios place the fighters.

## Impact

- `resolve.py` (positions, `reachable()`, `move_to()`, `push()`, `sync_ranges()`, `side_of()` moved from `ai.py`),
  `schema.py`/`vocab.py` (map model, new fields), `ai.py` (imports sides from the engine), `balance.py`
  (`scenario()` places fighters), `editor.py` (fields), new `maps/arena.json`.
- Common data: `close_in`, `back_off`, `shove` migrate; mirrored to the brawl-character skill's references.
- Tests: about 120 `set_range` setup calls keep working through placement; three-fighter tests with impossible
  geometry get rewritten. New `tests/test_grid.py`; simulation invariants for positions.
- The AI only moves through movement actions until `add-grid-ai`; ratings in between aren't meaningful.
- `fight.py` keeps running on the default arena with auto-placement; the map pane is `add-grid-fight-screen`.
