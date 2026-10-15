## 1. Map pane

- [ ] 1.1 `MapView` widget: 2-char cells, legend glyphs, fighter labels (`label_of()`, collisions → initial + digit),
  side palette, actor highlight, dimmed down/unconscious, legend line
- [ ] 1.2 Layout: the pane beside the status table; `m` toggles it under 100 columns
- [ ] 1.3 Refresh on every turn, act, dry run (on the copies), join, leave, flee

## 2. Destination

- [ ] 2.1 `FightApp.dest` / `away`, reset in `begin_turn()`; cursor keys and hjkl when focused, Enter, Esc; click →
  cell from the content region
- [ ] 2.2 Shading from `R.reachable()`; dash/disengage shading when such an action is highlighted
- [ ] 2.3 Action list rebuilt with `why_not(..., to=dest)`; details show "from X,Y"
- [ ] 2.4 `w` picks the away cell for slipping-away actions; `do_action()` passes `to` / `away`; dry run uses them
  on the copies

## 3. Placement

- [ ] 3.1 `PlacementScreen` (cursor, `a`, `u`); opened in `on_mount` for unplaced fighters
- [ ] 3.2 `--place NAME=X,Y`; remaining unplaced auto-placed
- [ ] 3.3 Join and spawn go through placement (cursor starts by an exit)

## 4. Settings

- [ ] 4.1 `--map`; `save_settings()` / `load_settings()` with `map`; missing map → default arena with a message

## 5. Tests

- [ ] 5.1 Pane renders labels, colors per side and features
- [ ] 5.2 Cursor stays inside reachable cells; Enter + Act saves the new position; click sets dest
- [ ] 5.3 Action list follows dest (jab blocked from 3 cells)
- [ ] 5.4 Dash shading is larger; away pick for a slipping-away action
- [ ] 5.5 Placement by cursor, `a`, `u`, `--place`; joiner and spawned wolf placed
- [ ] 5.6 Resume keeps positions and the map; `--map` wins
- [ ] 5.7 `uv run pytest -n auto`

## 6. Docs

- [ ] 6.1 CLAUDE.md: map pane, keys, placement, settings `map`
