## 1. Map pane

- [x] 1.1 `MapView` widget: 2-char cells, legend glyphs, fighter labels (`label_of()`, collisions → initial + digit),
  side palette, actor highlight, dimmed down/unconscious, legend line
- [x] 1.2 Layout: the pane beside the status table; `m` toggles it under 100 columns
- [x] 1.3 Refresh on every turn, act, dry run (on the copies), join, leave, flee

## 2. Destination

- [x] 2.1 `FightApp.dest` / `away`, reset in `begin_turn()`; cursor keys and hjkl when focused, Enter, Esc; click →
  cell from the content region
- [x] 2.2 Shading from `R.reachable()`; dash/disengage shading when such an action is highlighted
- [x] 2.3 Action list rebuilt with `why_not(..., to=dest)`; details show "from X,Y"
- [x] 2.4 `w` picks the away cell for slipping-away actions; `do_action()` passes `to` / `away`; dry run uses them
  on the copies

## 3. Placement

- [x] 3.1 `PlacementScreen` (cursor, `a`, `u`); opened in `on_mount` for unplaced fighters
- [x] 3.2 `--place NAME=X,Y`; remaining unplaced auto-placed
- [x] 3.3 Join and spawn go through placement (cursor starts by an exit)

## 4. Settings

- [x] 4.1 `--map`; `save_settings()` / `load_settings()` with `map`; missing map → default arena with a message
  (`--map` and `map` in `fight.settings` had already landed with `add-grid-movement`; this change adds the
  fallback for a saved map that's gone)

## 5. Tests

- [x] 5.1 Pane renders labels, colors per side and features
- [x] 5.2 Cursor stays inside reachable cells; Enter + Act saves the new position; click sets dest
- [x] 5.3 Action list follows dest (jab blocked from 3 cells)
- [x] 5.4 Dash shading is larger; away pick for a slipping-away action
- [x] 5.5 Placement by cursor, `a`, `u`, `--place`; joiner and spawned wolf placed
- [x] 5.6 Resume keeps positions and the map; `--map` wins
- [x] 5.7 `uv run pytest -n auto`

## 6. Docs

- [x] 6.1 CLAUDE.md: map pane, keys, placement, settings `map`
