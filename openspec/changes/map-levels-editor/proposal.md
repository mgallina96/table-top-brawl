## Why

After map-levels-core, levels can only be written by hand in the map file. Authors need to paint them in the editor
and line them up.

## What Changes

- The map form gets one tab per level (ground first), with add, rename, remove and reorder; a new level starts as open
  air the map's size.
- Onion skin: the level below is drawn faint under the one being painted, so balconies and stairs line up; the painter
  shows `open` and `up` cells distinctly and the cell above an `up` cell.
- The legend entry panel gets "open air" and "stair up" switches.
- The scenario placer places entries, slots and zones on a level (a level switch in the placer).
- The map lint's level errors and warnings show as for other map problems.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `editor`: levels in the map form, the onion skin, the open and up fields, levels in the scenario placer.

## Impact

- `src/fights/ui/editor/maps.py`, `src/fights/ui/editor/legend.py`, `src/fights/ui/editor/scenarios.py`,
  `docs/manual/editor.md`, `docs/manual/maps.md`, screenshots of the map painter with levels.
- Depends on map-levels-core (and map-levels-screen's drawing helpers). Design, specs and tasks are written once
  map-levels-core has landed.
