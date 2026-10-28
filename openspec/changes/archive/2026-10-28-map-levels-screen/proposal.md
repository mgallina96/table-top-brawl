## Why

After map-levels-core the engine plays maps with levels, but the fight screen draws the internal stacked grid (levels
one below the other). Players need to see one floor at a time and still know what's above and below.

## What Changes

- The map pane draws one level at a time: by default the level of the fighter whose turn it is (it follows the turn);
  `[` and `]` look at the level below / above; the title strip names the level shown.
- Open-air cells show the level below dimmed through them (fighters, objects, known traps, as seen from there).
- Cells with solid floor above them get a faint ceiling shade; fighters on the level above are marked over their cell
  (↑), fighters below seen through open air are drawn dim, so nobody is ever invisible.
- The roster and the turn panel say each fighter's level when the map has levels; targeting offers fighters on other
  levels only for actions legal across levels.
- The overview shows the levels side by side; motion animations and callouts work per level, a fall animates down.
- Placement (the placement screen, `--place`, auto-placement, zones) works per level.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-screen`: one level drawn, the levels around it hinted, keys to change level, the level in the roster.

## Impact

- `src/fights/ui/mapview.py` (viewport per level band, dim below, ceiling shade, markers, overview), `src/fights/ui/
  fight/*` (keys, roster, turn panel, placement), `docs/manual/fight-screen.md`, `docs/manual/keys.md` (generated),
  screenshots of a two-level fight.
- Depends on map-levels-core. Design, specs and tasks are written once map-levels-core has landed.
