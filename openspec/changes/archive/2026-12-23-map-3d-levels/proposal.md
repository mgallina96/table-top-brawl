## Why

A map with levels (a mezzanine over a bar, the rooftops over a street, a tower of five floors) is one building to the
rules: fighters see, throw and fall across its floors. The 3D view shows it as separate flat rooms: only the level
shown is in the scene, open air is a painted picture of the floor below, a faller leaves one picture and turns up in
another, and a fighter on the level above isn't there at all (the flat map's `↑` is not on the 3D floor). The browser
already holds every level of the map; the 3D view should stand them on top of each other.

## What Changes

- **The levels are stacked.** The level shown is drawn with every level below it, each at its real height. Open air
  is a hole: through it you see the lower floor itself, with its walls, its lights, its marks and its fighters.
- **Floors are solid.** A level above the ground is a slab with an edge; the walls and buildings under it reach up to
  it, so the rooftops stand on buildings and the street is a canyon between them.
- **What is above is cut away.** The levels over the one shown aren't drawn, so they never hide the fight. Their
  fighters are: translucent, at their height, with a line down to the cell they stand over.
- **Nobody the flat map shows is lost.** A fighter below, under open air but behind the slab's edge from the slanted
  camera, shows through it as a silhouette in their side's colour.
- **Stairs are steps**, and a fighter on them stands part way up.
- **Movement between levels is seen.** A fall drops from the edge to the floor below, a climb goes up the stairs, a
  bottle thrown from the mezzanine flies down.
- **`<` and `>` move through the building.** The camera keeps its place while the levels slide past it in a short
  move; following a fighter to another level does the same.
- **The mouse goes through the holes.** A fighter or a cell seen below can be pointed at and clicked.
- A map with one level, the tactical view, the editor and the replay viewer look exactly as before. No rule changes.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-map-3d`: ADDED requirements only: the stacked levels, floors as slabs, the levels above, fighters seen through
  open air, stairs, turning to another level, moves and flights between levels, the mouse through open air, the
  transition on a map with levels, and what the levels may cost.

## Impact

- Engine: none. No rule and no saved file changes.
- Host: `layers.solid_field()` gains `open` and `up` (the level's open-air cells and stairs); `layers.shot_effects()`
  gains the flight's end on another level. The levels, their floors, their fighters and their frames are already sent.
- Client: `map3d/scene.ts` is split: what belongs to one level (floor, marks, liquids, light, fog, standing cells,
  stains, effects) moves to a new `map3d/level.ts`, one for each level drawn; the camera, the cards, the labels, the
  mouse and the transition stay. A new `map3d/levels.ts` (pure, no three.js) holds the stacking. `solids.ts`,
  `moves.ts`, `Map3D.svelte` and `Map.svelte` follow. The committed bundle is rebuilt.
- Tests: `web/client/test/levels.test.ts`, `tests/test_map_3d.py` (the wire), `tests/test_web_map_3d.py` (browser).
- Docs: `docs/manual/map.md` (Levels, the 3D view) with a new screenshot, `docs/dev/web.md`.
