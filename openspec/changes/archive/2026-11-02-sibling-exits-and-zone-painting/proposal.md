## Why

A world's maps are a strict tree today (`worlds`: every map but the start map is reached by exactly one entry, and
leaving always goes back up to the parent). Two neighbouring cities can only be connected through the region above
them, so walking out of one city's east gate never leads into the next city's west gate. Authors also type every zone
and cell of a world as numbers (`x1,y1,x2,y2`), while the scenario placer already lets them pick zones on the map:
the world form has no map to pick on, and no editor map takes a mouse drag for a rectangle.

## What Changes

- **Roads**: a world gets an optional `roads` list. A road links two maps that need not be parent and child: each of
  its two ends has a `map`, a `zone` (where the party stands to take it) and an `arrive` cell (where the party lands
  when it comes from the other end). A road goes both ways. It has an optional `turn` (half-days the crossing takes,
  default 0: a seam between neighbour maps), and an optional `risk` digit and `encounters` table for a long crossing.
- **Taking a road**: a new chronicle command, `road {id}`, legal when the party stands in one end's zone and no place
  is in progress; it puts the party on the other end's `arrive` cell and marks the cells around it seen. The world
  screen's `e` takes the road whose end the party stands in (as it enters an entry). A crossing with a `turn` above one
  half-day is a long turn: it rolls for an encounter against the road's risk and sleeps the nights, as a long-turn
  move does.
- **The tree stays**: roads are not entries. The maps are still a tree for `leave`, the DM view and the load check;
  a map reached by a road still leaves to its tree parent.
- **Road checks**: both ends' maps exist, the two maps differ, each zone lies on its map with a standable cell, each
  `arrive` is standable, ids are unique among maps, entries, places and roads, and a road end's zone may not overlap
  an entry's zone on the same map.
- **Picking on the map in the world form**: a pick button beside every cell and zone of the world form (the start
  cell, an entry's zone and `arrive`, a road end's zone and `arrive`) opens the map in a picker: Enter (or a click)
  on a cell picks it, a zone takes two corners, Esc cancels; the typed fields stay.
- **Dragging a rectangle**: in the zone picker and the scenario placer, pressing the mouse on one corner and releasing
  on the opposite one marks a zone, exactly as Enter on the two corners does.

## Capabilities

### New Capabilities

- `world-roads`: roads between maps, taking one, its long crossing, its checks, the DM view's labels.

### Modified Capabilities

- `editor`: the world form's roads, the map picker for the world form's cells and zones, the mouse drag for zones.

## Dependencies

`world-and-chronicle`, `rest-and-risk` (merged): the chronicle, long turns, encounters. Independent of
`money-and-loot`, `trade` and `npcs-and-shops`; `dm-tools` may later list roads in its commands.

## Impact

- `src/fights/engine/schema.py` (`roads`), `src/fights/engine/balance.py` (road checks in `world_errors()`),
  `src/fights/engine/world.py` (the `road` op: `why_not()`, `apply()`, `told()` words, seen cells, the long crossing
  through `engine/rest.py`).
- `src/fights/ui/fight/world.py` (`e` on a road end, road ends drawn and labelled in the DM view).
- `src/fights/ui/editor/worlds.py` (the roads section, pick buttons), a new zone picker screen in
  `src/fights/ui/editor/` (on `FittedMap`), `src/fights/ui/editor/scenarios.py` (the drag in `ScenarioPlacer`).
- Data: Harbor County gets a second city and a road between the two cities.
- Docs: the manual's worlds and editor pages, the world field reference (`generate.py`), screenshots of the world form.
