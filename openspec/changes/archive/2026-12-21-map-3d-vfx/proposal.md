## Why

The 3D view plays a turn's motion, but its effects are still flat: the fire, the gore bursts and the acid are the flat
layers' canvases laid on planes 0.02 over the floor, so a firebomb is a painted rug, blood never leaves the floor and
dust never rises. The cards stand up and everything they do to each other lies down. This change makes the effects
truly 3D in the 3D view, in a style that keeps the flat map's mosaic look ("mosaic particles"), so both views feel like
one game. The flat map keeps its look unchanged.

## What Changes

- **Mosaic particles.** In the 3D view every effect is drawn by the scene itself as square specks, small cubes and
  flame tongues whose pictures are blocks of a sixteenth of a cell (the mosaic's grain), in the flat layers' palettes,
  seeded from the same plans (`fire.plan()`, `planBurst()`, `planAcid()`, the gore marks' plans), on the motion's
  effect clock, and gone when the flat layer's effect would end. A few instanced meshes with buffers made once, a cap
  on how many pieces show, nothing allocated per frame.
- **Flames rise.** A burning cell sends up its four tongues (the flat plan's), standing upright and turned to the
  camera, as tall as the flat tongues are long, leaning toward the fire's direction, flickering as they do; a soft glow
  lies on the cell; the embers stay; the fire still lights the map through `LightLayer`. Standing flames (burning
  tiles) loop the same way.
- **Gore flies.** A fresh gore mark's flying pieces (a spray's drops, a cast-off's swooshes, a stab's spurts, overkill
  lumps, a splash, a splat's tips, debris) leave the struck fighter as cubes in their material's colour, arc under
  gravity and land where the flat map draws them, when it draws them: the floor shows each piece only from its
  landing on.
- **Dust and cracks.** Dust is grey specks kicked up and spreading from the cell, with stone chips arcing from a wall;
  a crack is drawn over the held fighter, at the card's chest, not on the floor under the card.
- **Acid arcs.** A spray's droplets arc from the spitter's mouth to where they land, a short trail behind each, and
  splat on the floor; a burn's fizz rises from the cell as specks.
- **Shots** still fly 0.7 of a cell over the floor along their line, now with a fading trail of specks behind.
- **The effect planes go.** The scene's FireLayer, BurstLayer and AcidLayer, their canvases and their planes are
  removed from the 3D view (the flat map keeps them); the `uploads` test hook goes with them.

## Capabilities

### New Capabilities

<!-- none: the 3D view's capability is web-map-3d -->

### Modified Capabilities

- `web-map-3d`: "Effects in 3D" now draws every effect as mosaic particles in the scene (no flat layer laid as a
  plane), with a cap, the effect clock, the flat plans' seeds and ends; new requirements for flames, gore, dust and
  cracks, acid, and the shots' trail in 3D.

## Impact

- Client: `web/client/src/map3d/vfx/` (new: the pure placement and trajectory modules per kind, no three.js, and the
  three.js side drawing them), `map3d/scene.ts` (the effect layers, their canvases and planes replaced; the scene's
  Ground told the flights are drawn in the air), `ground.ts` / `gore.ts` (the landing places and times of a fresh
  mark's pieces exposed from the plans they already draw from; an option to draw a piece only once landed; the flat
  map's drawing unchanged), `map3d/embers.ts` (kept).
- Host: nothing. The effects already reach the client in the `play` message's `effects`, and the gore marks in the
  node's `ground` with `fresh_from`.
- Docs: `docs/manual/map.md` (the 3D section's effects), the `map-3d` screenshot rerun (shot at rest: it changes only if the
  Dive Bar shows a burning tile, whose flames now rise);
  `docs/dev/web.md`.
- Unchanged: the flat map's effects, the rules, the motion's timing (`steady-motion`), the replay viewer and the
  overview (flat).
