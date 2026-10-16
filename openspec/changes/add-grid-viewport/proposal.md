## Why

The fight screen draws the whole map, 2 characters per cell, beside the status table (`MapView`, `map_text()`). That
works for the 10×10 arena (20 columns × 10 rows) and breaks on the maps we want next: a 50×50 map is 100 columns × 50
rows before the legend and the status table, which fits no terminal, and with up to 50 fighters (the agreed absolute
maximum) the status table, the placement screen and the roster also stop being usable. Without a viewport the bigger
maps that `optimize-grid-ai` makes playable can't be used. This is the first change after `optimize-grid-ai`.
**Draft: only the proposal; the design comes once we have tried the options in a terminal.**

## What Changes

- **A viewport on the map**: `MapView` shows a window of the map that fits its pane, scrolls with the cursor, and
  starts centred on the actor at the start of every turn (the player's own, or the AI's as it plays), so the action is
  always on screen. The window's size follows the terminal (`on_resize`), as `fit_map()` does today for hiding the pane.
- **Moving around**: the map cursor already moves with arrows/hjkl among the shaded cells; add panning keys
  (`H J K L` or shifted arrows, page keys) to look at any part of the map without choosing a cell, `c` to recentre on
  the actor, `f`-style jump to a fighter by name (and to the target), and mouse wheel scrolling; clicks keep working
  through `cell_at()` with the window's offset.
- **A minimap**: a compact view of the whole map in the corner of the pane (1 character per cell or one per 2×2 cells,
  fighters as coloured dots by side, the window outlined) so you know where you are. Toggle with a key.
- **Off-screen fighters**: markers at the pane's edge pointing to the enemies and allies outside the window (a count
  per side and direction), so a turn is never played blind.
- **The status table for many fighters**: grouped by side, scrollable, optionally filtered to the fighters near the
  actor or in the window; the actor stays pinned. Today's `max-height: 10` is kept for small fights.
- **Placement and joining with many fighters**: the placement screen uses the same viewport; `a` auto-places the
  rest (already there), a way to place a whole side in a rectangle by dragging or by a typed rectangle, and joiners
  arrive at an exit with the window moved there.
- **A big map to try it on**: a 50×50 map (`maps/warehouse.json` or similar: rooms, a door, obstacles) shipped as data
  and covered by `test_data.py`, with the benchmark maps of `optimize-grid-ai` reusing it.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: the map pane as a viewport with a minimap and off-screen markers; panning and recentring; the status
  table and the placement screen for many fighters.

## Impact

- `fight.py` (`MapView`, `map_text()`, `legend_text()`, `PlacementScreen`, the status table, key bindings, CSS),
  `maps/` (a 50×50 map), `tests/test_fight.py` (headless `run_test()`: the window follows the actor, panning,
  clicks with an offset, markers, the table with 40 fighters) and `tests/test_data.py`. No engine change: the engine
  modules stay free of Textual and UI code.
- Depends on `optimize-grid-ai` only for being usable with 30 to 50 fighters; the viewport itself works on any map.
