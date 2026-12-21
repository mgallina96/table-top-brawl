## Context

The fight map is a `kit.Map` node. The host sends its cells (`[glyph, fg, bg, flags]`, cut from `map_text()`) and,
for a `layers` client, the fields its layers need (`ground`, `living`, `lying`, `figures`, `fog`, `liquid`, `wet`,
`light`...: `web/tree.py` `map_fields()`). `kit/Map.svelte` draws them on a stack of canvases: `MapCanvas` (the cells,
with the marks', liquids', paths' and figures' images between its passes), `FogLayer`, the effect layers, and
`LightLayer`'s two canvases (a WebGL2 pass of the same light model as the rules). The mouse goes to the host as a place
on the map's text, and `MapState.cell_at()` turns it into a cell.

A prototype on the branch `worktree-map-3d-proto` (`web/client/proto3d/`, its findings in `next_features/13_map_3d.md`
there) drew four shipped maps in three.js by using those canvases as textures: 60 fps at 1400 x 800 on an integrated
Radeon 860M, 0.5 to 3 ms of script a frame, 22 to 71 draw calls. Its code is throwaway; its approach and numbers are
what this design keeps. Read `proto3d/main.ts` and `proto3d/looks.ts` before starting.

Decided with the user: a fixed camera; fighters as flat standing cards; the flat map kept, with a key to switch; one
level at a time; the tile shapes in the tilesets; two changes, both needed before 3D is usable (this one and
`map-3d-motion`).

## Goals / Non-Goals

**Goals:** the 3D view of the fight map at rest, as complete as the flat one (floor, marks, liquids, fog, light, paths,
selection, fighters, bodies, standing cells); the key and its remembered choice; the mouse; the tile fields and
their editor; WebGL2's absence handled; the flat map untouched.

**Non-Goals:** motions and effects in 3D (`map-3d-motion`); 3D as the default (`map-3d-motion`); the overview, the
editor's maps, the replay viewer and the world map in 3D; several levels at once; a camera that turns or tilts;
models; shadows cast by three.js (the light layer's shadows are the only ones).

## Decisions

**The scene shows the window the host sends.** The 3D view draws the node's cells, no more: the window, the zoom and
the level are the host's, as for the flat map, and the scene is fitted to the pane (the whole window in view, centred).
Panning, the wheel, `+` / `-` / `0` and `<` / `>` keep working with no new code. *Alternative:* the whole map in the
scene with a camera that pans itself: a second idea of where the view is, out of step with `MapState`.

**The camera.** Perspective, a vertical field of view of 26 degrees, tilted `TILT` = 38 degrees from straight down,
looking north. One cell is one unit (x the column, z the row, y up). It never turns, so the cut-away walls and the
cards' lean are fixed.

**The floor: a second set of cells, `floor`.** The flat cells hold a fighter's label where they stand, and a wall's
glyph where it stands. The 3D floor needs what lies under them. The host sends `floor`: the window as `map_text()`
draws it with no fighters and no bodies, every standing cell drawn as the floor under it (its legend entry's `under`
tile, else the tileset's `floor` tile). The objects on the ground, the selection, the cursor, the shading and the
callouts stay in it. It travels as `cells` does: whole in a view, then as the cells that changed (the `cells` op's
diff, in `tree.py`, applied to `floor` too). The client draws it with its own `MapCanvas`, the ground's images (the
marks, the liquids, the paths) between its passes, at 3 device pixels a character: about 58 px a cell. *Alternative:*
the client takes the nearest bare floor cell, as the prototype did: wrong under a mixed floor, and blind to the
selection under a fighter.

**The standing cells: `solids`.** The host resolves each cell's shape and sends `solids`: `{"shapes": [[height, inset,
face, fg, bg], ...], "cells": rows of indices}` for the window (0: flat; k: `shapes[k - 1]`; `fg` and `bg` the tile's
own colours). A cell's shape is its tile's `height`, `inset` and `face`, else the rules': blocking and opaque is a wall
(`WALL_HEIGHT` 1.15, inset 0, face `stone`), blocking alone a low block (0.45, inset 0.08, `plain`), anything else
flat. A `height` of 0 is flat whatever the rules say. *Why the host:* the rules (blocks, opaque) and the tiles are
there; the client learns no tileset.

**One block per run.** The client builds every standing cell into two geometries (the tops, the sides), so the whole
map's walls and objects are two draw calls. Two neighbouring standing cells of the same height join: no face between
them and no inset on that edge. A top shows the cell's drawing from the flat cells (`cells`), the inset part of it for
a joined run, the whole cell squeezed for a small thing (inset over 0.15); a side shows its `face` pattern in the
shape's colours, darker at its foot. *Why join by height:* a wall of bricks with a lamp in it is one wall; a table and
the floor-level shelf beside it are two things.

**The faces** are a short list drawn as 64 px patterns on one canvas: `brick`, `stone`, `plank`, `rib`, `cone`,
`felt`, `plain` (the prototype's `looks.ts`). A new one is code; the tileset names it.

**The near walls are cut.** A standing cell at least `CUT_FROM` (0.8) tall whose cell to the north is not as tall is
drawn `CUT_HEIGHT` (0.28) tall: from this camera a full wall hides about three quarters of the cell behind it.

**The light.** `LightLayer` runs as it does, on canvases of `LIGHT_PX` (16) px a cell (it samples four times a cell;
at the floor's 58 px a cell its uploads cost more than they show). One shader lights everything: the texture's colour
times the darkness canvas (multiply), then the glow canvas (screen), as the page blends them today, both read at the
point's place on the floor: a top at its own cell, a side at the floor in front of it (half a cell out), a card at its
fighter's cell. A standing cell that gives light (in `light.lights`) or burns (`flames`) is drawn at least 0.75 lit,
and a halo sprite in its colour marks each light. Colours are display values throughout (`NoColorSpace`, a raw
shader material), or they wash out.

**The cards.** A fighter is a card standing at their feet, facing the camera and leaning back `LEAN` (20 degrees): the
icon's mosaic (`mosaicOf()`, `drawMarks()`, with the rim) on a canvas, in the side's colour, the footprint's size; a
fighter with no icon gets the client's person shape at 1.45 cells. Under it a ring in the side's colour and a soft
shadow; over it a name tag with the label (`living`'s label and colour, as the side overlay's). A card is lit at least
0.5, so a fighter in the dark can still be found. A lying fighter or a body (`lying`, the figures of the dead) lies
flat on its side, as the flat map turns its label. Fighters come from `living`, `lying` and `figures`, which the node
already has.

**The fog** is `FogLayer`'s canvas on three planes at 0.25, 0.55 and 0.85 of a cell, fading upward.

**The switch.** The node gets `view3d` (a boolean). The fight screen's `3` ("3D view", in the map group of its keys)
flips it and writes `map_3d` to the data root's `settings.json` (`settings.set_flag()`, keeping the file's other
keys); a fight opens with `settings.map_3d()`, false when absent in this change. `Map.svelte` keeps drawing the flat
map, and lays the 3D canvas over it when `view3d` is on, the view is the detail view (`cw` 2), no motion plays and the
3D renderer can draw. Switching is instant both ways. *Why keep the flat map drawn under it:* the motion falls back
to it (next decision), and switching needs no rebuild; `map-3d-motion` can stop it once 3D plays motions.

**A motion shows on the flat map.** While the player plays a motion, the 3D canvas is hidden; at the motion's end
(`played`) it comes back with the state after it. Nothing of a motion is drawn in 3D in this change.

**No WebGL2, no 3D.** The renderer is made with the rules `Gpu.can()` uses (`?gpu=0`, no WebGL2, a software renderer:
`failIfMajorPerformanceCaveat`, a lost context): when it can't draw, the flat map shows, with a small label over the
map's corner, "3D needs WebGL2". `view3d` stays as the player set it.

**The mouse.** In 3D the client finds the cell under the pointer: a card first (where its canvas has ink), then a
standing cell's top or side, then the floor plane; it sends the press, move, release and wheel as the place on the
map's text of that cell's first character (`offset` plus the cell's column times `cw`, its row), so the host's
`map_mouse()` and `MapState.cell_at()` are unchanged. Leaving the map, or a pointer over no cell, sends `leave`.

**The code's shape.** `web/client/src/map3d/`: `solids.ts` (the shapes into quads: joins, insets, cuts; plain arrays,
no three.js, unit-tested), `faces.ts` (the patterns), `cards.ts` (a fighter's canvas and lean), `pick.ts` (a cell to
its text place), `scene.ts` (the three.js scene, the shader, the textures, the camera), `Map3D.svelte` (the component
Map.svelte mounts over its canvases). Python: `layers.solid_field()`, `draw.map_text(..., bare=True)` for the floor,
both cached like `light_field()`.

## Risks / Trade-offs

- [Two drawings at once while 3D shows (the flat map under it)] → the prototype's frame cost was 3 ms at most;
  `map-3d-motion` stops the flat one in 3D once motions play there.
- [Bundle size: three.js is as big as the client] → accepted (one local program); tree-shaken imports only.
- [Headless Chromium has no WebGL2 (the GPU path is refused on a software renderer)] → the browser tests that need 3D
  skip when the renderer can't draw, as `test_web_mapview.py` does for the GPU mosaic; the geometry, the picking and
  the node's fields are tested without a browser.
- [`floor` doubles the cells sent with a view] → sent as patches after the view; a 26 x 14 map is about 360 cells.
- [A tall thing in the second row hides the first row's fighters' tags] → the tags are drawn last, over everything.
- [Cards are flat: from this camera a fighter in a corridor can be hidden by a wall's top] → the cut-away covers the
  near side; the far side shows the card in front of the wall.

## Decided after the proposal

- **People: one default shape.** Every fighter with no icon is drawn as one built-in person shape (`cards.ts`), the
  same for everyone, coloured by side. Shapes by size, kind or sheet come in a change of their own, later (the user's
  call, 2026-12-21).

## What changed in practice

- **`floor` has an op of its own.** The floor's patches go as `{"op": "floor", "cells": [...]}` (the same cell diff as
  `cells`), not inside the `cells` op: the host's motion code filters `cells` ops, and a second kind leaves it alone.
  `floor` and `solids` are sent only while `view3d` is on and the client draws the layers (`view3d` itself only when
  true), so a flat map sends nothing more.
- **`floor` covers the window only.** Its rows and columns are the window's (`solids.at` places both in the node's
  cells); the client takes the rulers' cells from `cells`.
- **The flag is read where the view state starts.** `view3d` starts from `settings.map_3d()` in the fight presenter's
  view state, beside the other screen flags, rather than in `FightSetup`.
- **Joins by height.** Two neighbouring standing cells join when their shapes are the same height, whatever their
  face (a lamp in a wall); the cut applies only when the north neighbour is inside the window, so a window's first
  row (the arena's north wall) stays whole.
- **`solid_field()`'s cache** is keyed by the tileset object too, so a tileset saved in the editor is read again.
- **The camera fit** searches the distance with a far plane past every candidate (a near far plane put every point
  past the clip and nothing ever fitted).
- **WebGL2 in headless Chromium.** On the development machine Playwright's headless Chromium made a WebGL2 context,
  so the browser tests ran the scene rather than skipping; they still skip where it doesn't.
- **The `map-3d` screenshot** is shot in a Chromium launched with the GPU flags (`Recipe.gpu`), and the run stops with
  a message when that Chromium draws no WebGL2. The recipe turns the view on in the presenter, so it never writes the
  data root's `settings.json`.
