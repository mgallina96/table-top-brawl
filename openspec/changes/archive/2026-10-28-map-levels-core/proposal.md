## Why

Maps are flat: a loft's mezzanine, a gym's balcony or an attic over a bar can only be faked with damaging cells. Real
levels (a fighter upstairs, stairs between floors, being shoved off a balcony and falling) make maps three-dimensional.
This first change is the engine core: levels in the map file, positions on a level, stairs, falls, and every rule
working within a level. The fight screen, ranged attacks across levels and the editor follow as their own changes
(map-levels-screen, map-levels-ranged, map-levels-editor).

## What Changes

- A map MAY add `levels`: the floors above its `rows` (the ground level), each `{name, rows}` the same size, sharing
  the map's legend. A map without `levels` is exactly today's map.
- Legend entries gain `open: true` (open air: nothing to stand on; never on the ground level) and `up: true` (a stair
  top, ladder or hatch: it links to the cell directly above it, which must be standable).
- Positions carry a level: on disk a cell is `[x, y]` (ground level) or `[x, y, z]`. Fight state, scenario `at` /
  `zone` / objective zones, the CLI (`3,4,1`) and the outcome JSON accept and give the level; existing files are
  unchanged.
- Movement crosses levels through `up` links (both ways, at the link cell's cost); walking never enters open air.
- Melee, range bands, flanking, zone of control, pushes, drags, slides and landings stay within a level. A fighter on
  another level is "apart". Ranged actions don't cross levels yet (map-levels-ranged adds that).
- **Falls**: a push, slide, drag or landing that ends in open air drops the fighter to the first standable cell below
  at the same x, y (the nearest free cell if it's taken): 1d6 damage per level fallen, and prone unless they pass an
  AGI check of DC 8 + 2 per level beyond the first (the cell-effect check). Soft ground (terrain-slide-dark-soft)
  softens the landing. The narration says who fell and where they landed, with no number.
- The AI moves, paths and judges hazards across levels through the engine (a ledge is a shove hazard worth the fall).
- Narration and the map in words name the level ("on the mezzanine").

## Capabilities

### New Capabilities

- `map-levels`: levels in the map file, positions with a level, stairs, falls, same-level rules, and their saved forms.

### Modified Capabilities

(none: every existing requirement keeps holding for a map without levels; the new spec says how they extend.)

## Impact

- `src/fights/engine/schema.py` (`Map.levels`, `LegendEntry.open` / `.up`, positions and zones with an optional
  level), `src/fights/engine/resolve.py` (the grid build, pathfinding links, falls in forced movement, the disk ⇄
  memory conversion at load/save, the CLI and the outcome JSON), `src/fights/engine/ai.py` (falls in the hazard part),
  `src/fights/engine/objectives.py` (zones with a level), `src/fights/engine/balance.py` (map lint for levels),
  `src/fights/fight.py` (placement and zones read the level; the screen itself is map-levels-screen).
- Builds on ai-hazard-shoves and terrain-slide-dark-soft (push, slide and landing code); coordinate with the pending
  bounded-path-fields change (the path cache).
- Tests: a fixture map with two levels; existing tests stay as they are (single-level maps are unchanged).
- Docs: `docs/dev/grid.md`, `docs/manual/maps.md` (the map file: levels, `open`, `up`), `docs/manual/scenarios.md`
  (`at` with a level), `docs/manual/command-line.md`.
