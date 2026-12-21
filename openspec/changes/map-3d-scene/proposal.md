## Why

The fight map is a flat grid of characters seen from straight above. Tilted into perspective with three.js, walls and
objects stand up, the fighters stand on the floor, and the light falls on all of it: the map reads as a place.
A prototype (branch `worktree-map-3d-proto`, `web/client/proto3d/`, notes in `next_features/13_map_3d.md` there) showed
it can be done while keeping today's drawing: the client's canvases become the scene's textures, and it runs at 60 fps
on an integrated GPU. This is the first of two changes; the view becomes usable with the second (`map-3d-motion`).

## What Changes

- **A 3D view of the fight map**, drawn with three.js in the browser from a fixed camera tilted about 38 degrees from
  the south. It shows the same window of cells as the flat map, so panning, zoom and levels work as they do today.
- **The floor is today's drawing.** The client's own layers (the cells, the marks, the liquids, the paths) draw the
  floor on a canvas as they do now, and the scene uses it as a texture. The light layer lights the floor, the walls,
  the objects and the figures.
- **Walls and objects stand up.** Each standing cell is a block, its top the cell's drawing and its sides a pattern in
  the tile's colours. Neighbours of the same height join into one block. Walls on the near side are cut low, so they
  hide nobody.
- **Fighters are standing cards**: the icon's mosaic (a person's shape for a fighter with no icon) in the side's
  colour, facing the camera, with a name tag and a ring at their feet. A lying fighter or a body lies flat.
- **Tiles get an optional 3D shape**: `height`, `inset` and `face` (the pattern on their sides), editable in the
  tileset editor. A tile without them falls back on the cell's rules: blocking and opaque is a wall, blocking alone a
  low block, anything else flat.
- **A key switches views**: `3` on the fight screen toggles between the flat map and the 3D view, at once, so they
  can be compared. The choice is remembered in the data root's `settings.json` (`map_3d`). Fights open flat until
  `map-3d-motion` lands.
- **The mouse works in 3D**: the client finds the cell under the pointer and sends it as the flat map would, so
  hovering, clicks and picking behave as today.
- **The flat map stays** as the other view, as the overview, in the editor, and wherever WebGL2 is not available.
- **Not yet in 3D:** motions (a turn's animation shows on the flat map, then the 3D view comes back) and the effects
  that play during them. These come with `map-3d-motion`.
- New dependency: the `three` package in the web client.

## Capabilities

### New Capabilities

- `web-map-3d`: the 3D view of the fight map: the switch and its fallback, the camera, the floor, the standing cells
  and how they join, the cut-away walls, the cards, the light on all of it, the mouse, the map node's new fields, what
  shows while a motion plays.

### Modified Capabilities

- `data-validation`: a tileset's tiles gain the optional `height`, `inset` and `face`, with their checks.
- `editor`: the tileset form shows and edits the three new fields.
- `settings`: the data root's `settings.json` gains `map_3d`, the remembered view, which the program also writes.

## Impact

- Client (`web/client/`): `three` in `package.json`; a new `src/map3d/` (the scene, the standing cells' geometry, the
  cards, picking); `kit/Map.svelte` shows the 3D view over the flat one. The committed bundle grows by about 535 kB
  (133 kB gzipped).
- Python: `engine/schema.py` (`Tile`), `present/map/layers.py` (the new node fields), `present/map/draw.py` (the floor
  with no fighters), `present/kit.py` and `web/tree.py` (the fields, the floor's cell patches), the fight screen's keys
  and board, `engine/settings.py` (`map_3d`), `present/editor/maps.py` (`TILE_KEYS`, `TILE_HELP`).
- Data: `height`, `inset` and `face` on the shipped tilesets' standing tiles (content).
- Schemas: `schemas/tileset.json`, `schemas/settings.json` (regenerated or edited).
- Docs: the manual's `map.md` (the 3D view), `maps.md` and `editor.md` (the tile fields), `keys.md` (regenerated);
  `docs/dev/web.md` (the 3D view's shape and pitfalls).
- Unchanged: the rules, the AI, the host's mouse handling, the flat map's drawing, the editor's maps.
