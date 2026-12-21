## Why

`map-3d-scene` draws the fight map in 3D at rest, but a turn's animation still plays on the flat map, so the view
flips back and forth at every turn. That makes it unusable for play. This change plays the motions and their effects in
the 3D scene, and then makes 3D the view fights open in. It needs `map-3d-scene` merged and archived first.

## What Changes

- **Fighters move in 3D.** A motion's frames say where every fighter stands (today only the fighters with an icon get
  that, through `figure_frames`); in 3D their cards slide from cell to cell over each frame's time, with a small hop.
  A fighter who falls tips over onto the floor, as their label does on the flat map.
- **Strikes show.** In a frame where the acting fighter's action lands on another fighter's cell, the actor's card
  lunges a quarter of a cell toward it and back, and a card on a flashed cell takes the flash's colour.
- **The floor follows the frames.** The frames carry the floor's changed cells, as they carry the flat cells, so the
  flashes, the paths and the marks laid hit by hit show on the 3D floor.
- **Effects in 3D.** Flames, gore bursts, acid sprays and burns lie on the floor, drawn by the layers that draw them
  today on canvases the scene uses as textures; flames also rise in a column of embers; shots fly at chest height
  along their line.
- **Callouts float** over their cell as tags, readable over everything.
- **The side overlay** (`S`) in 3D: every card in its side's colour, unlit, its ring and tag bigger.
- **3D by default.** A missing `map_3d` now reads as true: fights open in 3D unless the player switched to the flat map.
- The flat map stops drawing while the 3D view shows.

## Capabilities

### New Capabilities

<!-- none: the 3D view's capability, web-map-3d, comes with map-3d-scene -->

### Modified Capabilities

- `web-map-3d`: motions play in 3D (fighters move, fall and lunge; the floor follows the frames), effects, callouts and
  the side overlay in 3D, the flat map idle while 3D shows; the requirement "A motion plays on the flat map" removed.
- `settings`: `map_3d` reads as true when it is missing.

## Impact

- Python: `present/map/layers.py` (every fighter's place per frame, the floor per frame, the strikes),
  `web/host.py` (`play` frames carry the `living` sets and the floor's cells, as they carry the figures and the
  cells), `engine/settings.py` (`map_3d()`'s default).
- Client: `src/map3d/` (the motion clock, the cards' moves and falls, the effects' planes, embers, shots, callouts,
  the side overlay), `kit/Map.svelte` (the player's frames reach the 3D view; the flat map idle while 3D shows).
- Docs: `docs/manual/map.md` (3D by default; motions and effects), the screenshots that show the fight map (they stay
  flat: the recipes set `map_3d` false, except `map-3d`); `docs/dev/web.md`.
- Unchanged: the rules, the AI, the motion's timing (`steady-motion`, `played`), the flat map's motions.
