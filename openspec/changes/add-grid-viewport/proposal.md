## Why

The fight screen draws the whole map, 2 characters per cell, in a pane beside the status table (`MapView`,
`map_text()`). That works for the 10×10 arena (20 columns × 10 rows) and breaks on the maps `optimize-grid-ai` makes
playable: a 50×50 map is 100 columns × 50 rows before the legend, the pane shares the screen with the panes, the
controls and a 16-line log, and with up to 50 fighters (the agreed absolute maximum) the status table, the placement
screen and the roster stop being usable. Every refresh also redraws every cell (2500 spans at 50×50). This is the
first change after `optimize-grid-ai`; without it a bigger map is unusable. Design target: a terminal of about
200×55 (the author's), still usable at 140×45 and 120×35.

## What Changes

- **The map pane is a window** (`Viewport`): it shows the part of the map that fits the pane, only that part is drawn,
  and a map that fits (the 10×10 arena) looks exactly as before.
- **Expanded mode** (`M`): hides the panes, controls and log so the map takes the whole screen (at 200×55 almost all
  of a 50×50 map); Enter picks a destination and returns, Esc resets it and returns, `M` returns unchanged. `m` keeps
  showing, focusing and hiding the pane.
- **Overview** (`z`): swaps the pane to a half-block drawing of the whole map (one column per cell, two cells per text
  row: 50×25 characters for 50×50; coarser when even that doesn't fit), fighters as dots by side, the window outlined;
  arrows move the window, Enter or a click centres the detail view there.
- **Moving around**: the cursor keeps the window around it (it scrolls when the cursor nears the edge); `H J K L` /
  shift+arrows and the mouse wheel pan, `PgUp`/`PgDn` page, `c` recentres on the actor, `[` / `]` jump to the
  previous / next fighter; clicks and the cursor work through the window's offset.
- **Follow mode**: the window centres on whoever's turn it is; panning turns it off (the pane says "actor off
  screen (c)" when they are outside); `c` turns it on again. A user-played turn always recentres.
- **Fighters off screen**: counts by compass direction and side under the map, so a turn is never played blind.
- **The status table with many fighters**: the actor pinned first, the rest nearest first (`v` cycles distance,
  initiative and side), dead ones last and dimmed, taller when the fight is big.
- **Deploy zones**: `--zone SIDE=X1,Y1,X2,Y2` (repeatable, saved in `fight.settings`) and `z` in the placement screen
  (two corners) put a side's fighters compactly in a rectangle; auto-placement honours them. The placement screen
  uses the same window.
- **A shipped 50×50 map**: `maps/warehouse.json` (a big central hall, side rooms, two doors, crates and pillars),
  validated and checked connected by `test_data.py`; the `optimize-grid-ai` benchmarks and the viewport tests use it.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: the map pane as a viewport with an expanded mode and an overview, follow mode, off-screen counts,
  the status table for many fighters, deploy zones, saved zones.

## Impact

- `fight.py` and a new `mapview.py` (the map widget and its drawing move out of `fight.py`, re-exported from it:
  `MapView`, `map_text`, `legend_text`, `Viewport`, `overview_text`), `maps/warehouse.json`, `tests/test_fight.py`,
  new `tests/test_viewport.py`, `tests/test_data.py`. No engine change: the engine modules stay free of Textual and
  UI code (the placement helpers `place_fighter()` and zones stay in `fight.py`).
- Depends on `optimize-grid-ai` only for being usable with 30 to 50 fighters; the viewport works on any map.
- Results for small maps are unchanged (a test compares the 10×10 drawing before and after).
