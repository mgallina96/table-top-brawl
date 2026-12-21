## Context

After `map-3d-scene`, the fight map has a 3D view at rest (`src/map3d/`, `Map3D.svelte` over the flat canvases), and a
motion hides it and plays on the flat map. A motion reaches the client as one `play` message: frames of changed
cells, each with its ms, plus `ops` applied in the frame's paint (`host.py`: `beside()` for the roster's text,
`moving_figures()` for `figure_frames`, `moving_paths()` for `path_frames`), and `effects` timed from the first frame
(fire, gore bursts, shots, sprays and puffs: `layers.fire_effects()`, `gore_effects()`, `shot_effects()`,
`spray_effects()`). The client's `Player` (`player.ts`) paints the frames on the display's clock and sends `played`
at the end. The effect layers (`fire.ts`, `bursts.ts`, `acid.ts`, `shots.ts`) draw on canvases over the flat map, on
the player's effect clock.

A motion frame (`draw.Frame`) holds `fighters` ({id: cell}: where each moving fighter is drawn), `flash` ({cell:
colour}), `glyphs`, `calls` (callouts), `phase` (MOVE, ACT, AFTER), and the effects that start with it. It has no
fall or lunge of its own: a fall is a fighter on an open-air cell, then on the landing cell; a strike is a flash.

## Goals / Non-Goals

**Goals:** every motion plays in 3D with the same timing as on the flat map; fighters move, fall and lunge; the floor
follows the frames; every effect shows in 3D; callouts and the side overlay work in 3D; 3D becomes the default; the
flat map idles while 3D shows.

**Non-Goals:** a camera that follows the action; models or animated bodies (cards only); the replay viewer, the
overview and the editor in 3D; several levels at once (a fall to another level leaves the scene, as it leaves the flat
map's window); sound.

## Decisions

**Every fighter's place per frame: `living` in the frames.** `layers.ground_layers()` gets `living_frames`: per frame,
the `living` entries with each moving fighter at its frame cell (`Frame.fighters`), the others where they stand. The
host puts them into the frames as `set` ops of `living` where they change, as `moving_figures()` does `figures`, and
the tree held for the client takes the last frame's. *Why `living`:* the cards are built from it already, with the
side's colour and the label; `figure_frames` stays for the flat map's figures.

**The floor per frame.** The host cuts each frame's floor (`map_text(bare=True)` with the frame's flashes, glyphs and
calls) and puts its diff into the frame as `floor`, beside `cells`; the client's `Player` hands both to the map. The
held tree takes the last frame's floor, as it does the cells.

**Cards move on the motion's clock.** A card whose cell changes between two frames slides from the old cell's centre
to the new one's over the new frame's ms, rising 0.14 of a cell at the middle of each step; a card that moves more
than two cells in a frame (a push, a throw) slides without the hop. The time is the `Player`'s effect clock, so a
slow display waits for the frames as the flat map does, and a key that ends the motion puts every card where the last
frame has it.

**Falls.** A fighter who enters `lying` at the motion's end tips over on the lying clock the flat map's labels use
(`lying.ts`), the card turning down onto the floor about its foot toward the side they fall to; getting up is the
reverse.

**Strikes.** The host marks a frame of phase ACT whose `flash` holds a cell another fighter stands on with `strike`:
`[actor id, x, y]` (the acting fighter, the first such cell). The actor's card moves a quarter of a cell toward that
cell and back over the frame. A card standing on a flashed cell is drawn in the flash's colour for that frame (the
floor's flash is already in `floor`).

**Effects on the floor.** Each effect layer draws as it does today, on a canvas of its own sized like the floor
texture and placed by the floor `MapCanvas`'s `cellRect()`; the scene lays that canvas on a plane 0.02 above the floor
(the fire's glow added, the others blended normally). The fire also lights the map, as it does now (`LightLayer`'s
transients). *Why not new 3D effects:* the layers carry many tuned looks (the front's timing, the mosaic, gore's
materials); drawn as textures they stay as they are, and they lie where they happen.

**What rises.** Flames get a column of embers: small squares that rise from each burning cell as the fire's front
reaches it, orange to red, additive, for the cell's burn time (`FLARE_MS`); standing flames (burning tiles) keep a few
embers rising. Shots fly at 0.7 of a cell above the floor along their line, their glyph on a sprite in their colour,
over the effect's `ms`.

**Callouts** (cells flagged TOP) are drawn in 3D as tags 1.6 cells over their cell, after everything, unlit, in the
callout's colours. The floor still holds their background, so the cell shows under the tag.

**The side overlay.** With `side_overlay` on, every card is drawn flat in its side's colour (unlit), its ring twice
as thick and its tag 1.5 times bigger; the paths' lines are already on the floor.

**3D by default.** `settings.map_3d()` reads true unless the key is `false`. The screenshot recipes that show the
fight map set it false (the manual's pictures stay comparable), except `map-3d`.

**The flat map idles in 3D.** While the 3D view shows, `Map.svelte` keeps its state (the grid, the player, the ground)
but doesn't paint its canvases; switching to the flat map paints them at once. The fallback (no WebGL2) is the flat
map as before.

## Risks / Trade-offs

- [The effect canvases are as big as the floor texture (58 px a cell): uploading them every display frame while they
  burn] → upload only while an effect runs and only at the layer's own step (fire's `FIRE_STEP_MS`, 40 ms); measure on
  the Dragon's Lair with a firebomb, as the prototype did.
- [Frames get bigger: `living` and `floor` per frame] → only where they change; a step moves one fighter.
- [Strikes guessed from flashes miss an action with no flash] → nothing breaks: that frame shows no lunge.
- [A fall between levels: the card leaves the scene mid-motion] → as the flat map does.

## What changed in practice

- **The floor travels as `floor` ops in the frames.** As map-3d-scene left it, the floor's patches are their own op
  (`{"op": "floor", "cells": [...]}`, the window's cells only, sent only while `view3d` is on and the client draws the
  layers). So each frame's floor is a `floor` op in the frame's `ops` (the diff from the frame before, the first from
  the floor the client holds), not a `floor` field beside `cells`; the store applies it in the frame's paint and hands
  it to the 3D view as any `floor` op. `moving_floor()` sends nothing when a frame's floor has another shape (a pan):
  the patch's own op stands. `hold_playing()` holds `living` and `floor` with the figures and the paths.
- **The floor per frame comes from `refresh_map()`.** The bare floor is now drawn with the frame shown
  (`map_text(bare=True)` keeps the frame's flashes and glyphs, still no fighters), and `motion_frames()` keeps each
  frame's `view.floor` beside its cells as `kit.Map.floor_frames` (only while 3D shows).
- **The strike's actor** is the session's last change's (`Board.turn_actor()`), passed to `ground_layers(actor=)`; a
  strike is a *full* flash only (a colour, not a fade step's `(colour, share)`), so the fade frames don't lunge again.
  Each frame also carries `flash` (`[col, row, colour, share]` of the flashed cells a fighter stands on), which the
  cards are tinted from: the design read the colour off the floor, which can't tell a flash from the tile.
- **The cards' time is the motion's own** (Player.motionTime(), ms of the frames), not the effect clock: it is the
  timeline the frames are painted on, so a step starts as its frame paints. No motion playing (`null`), the cards
  stand where the node has them; a key that ends the motion has painted every frame, so they stand at the last.
- **Cards are posed, not rebuilt.** A card is built again only when its looks change; its place, its hop, its lunge,
  its flash and its turn are set on every display frame. The fall is a slerp from the standing pose to the lying one
  (the card flat, its head toward the side) on `Lying.keyAngles()`, the ring and the tag hidden past half way. A
  lying card's turn comes from the lying clock only: a turn just started reads 0 there, and falling back to "lying"
  showed it flat for one frame before it tipped.
- **Shots are sprites of the scene's own**, not the ShotLayer's canvas: the shot flies at 0.7 over the floor, which a
  floor texture can't show. The fire layer runs its 2D path in the scene (no GL canvas of its own). Embers are a
  Points cloud (squares), not an instanced mesh.
- **The flat map's idling** is a `PausableCanvas` (a MapCanvas that draws nothing while paused) plus the flat light,
  fog, standing flames and side overlay given nothing while the 3D view draws; the motion's effects go to the 3D
  view's layers instead of the flat ones.
- **3D by default, and the tests.** `settings.MAP_3D_DEFAULT` (true) is what a missing key or a non-boolean reads as;
  the tests' conftest sets it false (every fight test would otherwise build the floor and lay the 3D canvas over the
  flat map), and the tests of the default take `shipped_3d_default`.
- **The screenshot recipes have no scratch data root**: they run on the real data root. Rather than write a
  settings.json there, `screenshots.drive()` runs every recipe shot without the GPU under `flat_map()`, which makes
  `settings.map_3d()` read false while the recipe's program is built and driven; `map-3d` (shot on the GPU) is
  unchanged. The flat shots were checked unchanged (`fight`, `threat-overlay` shot again: the same picture, the
  fireplace's flicker aside) and not reshot; `map-3d` was shot again and came out byte for byte the same.
- **The browser tests** use the firebomb's flight for "A thrown knife" (the same `shot` effect) and record the 3D
  canvas's hooks on every display frame, since a motion's middle is gone by the time a poll from Python looks.
