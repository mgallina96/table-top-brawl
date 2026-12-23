## Context

What is there today, and what the design leans on:

- A map node with levels has a `Level` child for each level, every one with its own `cells`, `floor`, `solids`,
  `light`, `ground`, `living`... in its own cells (`Level.origin` gives its place in the engine's rows). All of them
  reach the browser. `Map.svelte` makes one `SceneData`, from the level `view.ts` shows.
- `Scene3D` (`map3d/scene.ts`, about 1760 lines) is both the level (floor canvas, `Ground`, `LiquidLayer`,
  `LightLayer`, `FogLayer`, solids, stains, `Vfx`) and the view (camera, cards, labels, picking, the transition).
  Its floor is `y = 0`; the camera, `grab.ts`, `morph.ts` and the picking all assume it.
- A motion's frames carry each level's changes (`frames[].levels[id]`, `living` included), so a faller leaves one
  level's `living` and enters another's in the next frame. Effects name their level (`level`).
- In `floor`, an open-air cell is drawn as the cell below it, dimmed (`draw._through()`), with no fighter (`bare`).
- The camera is fixed: looking north, 38 degrees from straight down. A thing `h` tall hides `0.78 h` cells behind it.

## Goals / Non-Goals

**Goals**

- A building that reads as one: heights, holes, slabs, stairs, falls.
- The level being played stays as readable as it is today.
- A map with one level: the same picture and the same cost.

**Non-Goals**

- Turning or tilting the camera, or a view of the whole building from outside.
- Any change to the tactical view, the editor or the replay viewer.
- New map data. A storey's height is a constant of the picture, not a field; the rules keep counting levels.
- Light passing between levels: the rules light each level alone (`map-levels`), and the picture follows them.

## Decisions

### 1. The level shown is `y = 0`; the building moves

Level `z` stands at `(z - shown) * STOREY`, with `shown` a number that glides when another level is turned to. The
level shown is always the plane the camera, the drag, the zoom, the fit and the transition already work on, so none of
that code learns about levels. *Instead of* the ground at 0 and a rising camera: every one of those places would need
the shown height, and the transition's last frame is matched to the pixel.

### 2. A storey is 1.6 cells

A standing card's top is at about 1.36 and a wall's at 1.15, so 1.6 clears both. The height has a price: a slab hides
the floor below for `0.78 * 1.6 = 1.25` cells north of its edge. A truer 2.5 would hide two cells, and the Mezzanine
Bar's hole is five deep. It is one constant (`STOREY`), to be tuned by eye.

### 3. The shown level and everything below it; above, only the fighters

Drawing what is above would cover the fight: over a room, the mezzanine's floor is most of the picture. Translucent
floors were considered and dropped: two mosaics of glyphs over each other read as noise, worst where it matters. So the
levels above are cut, as near walls are. Their fighters stay as ghosts (0.4 opacity, a thin line down to their cell),
which is what `↑` says on the tactical view. A ghost takes no click: the cell under it is the likely target, and `>`
is one key away.

### 4. Holes are missing geometry

`solids` gains `open`, and the floor mesh leaves those cells out. The floor's *texture* keeps its dimmed picture of the
level below, because the tactical sheet needs it at the transition's end: the sheet covers the holes and the last frame
matches the flat map with no new code. *Instead of* transparent texels: discarding per pixel gives a slab no edge and
bleeds through the mip levels.

### 5. Slabs, and walls that reach them

A level above the ground gets an edge 0.15 thick round every hole and round the map. A standing cell of 0.8 or taller
with a floor drawn over it is raised to the storey and never cut low: the slab hides whatever the cut would have
revealed. A counter under a mezzanine keeps its height. All of it is decided in `levels.ts` / `solids.ts` from the two
levels' `solids`, so it can be unit tested.

### 6. Who is behind the slab

The flat map shows a fighter below under open air. The slanted camera can hide the same fighter behind the hole's south
edge, for up to 1.25 cells. Those fighters get a second pass of their card in the side's colour, drawn only where
something is in front (depth test "greater"), at 0.35. One under solid floor gets none: the shown level doesn't see
them, and the line under the map counts them. The silhouette follows the flat map's rule and reveals nothing new.

### 7. One scene, a `Level3D` for each level drawn

`Level3D` takes from `Scene3D` everything drawn from one level's fields, inside a group at the level's height.
`Scene3D` keeps the renderer, the camera, the labels, the picking, the transition, and **the cards**: a fighter crosses
levels, so their card can't belong to one. A card's light comes from the level it is on, or nearest to in a fall.
The split is made first, with one level and no change to the picture, checked by the tests that exist.

### 8. Moves across levels

`motionOf()` reads every level's `living` for each frame and keys a card's place by `(column, row, level)`. A step whose
level changes slides in height too: a fall (no stair at either end) eases in, as a drop does; a stair goes evenly. A
faller's frame time is the host's, unchanged. A shot has only a `to` in its own level's cells; the host adds the level it
ends on, and the client flies it on a straight line between the two heights. The shot is drawn once, by the level it
starts on.

### 9. Turning to another level

220 ms on the display's clock (a frame counts for 50 ms at most, as in the transition): `shown` eases to the new
level; a level going out of the cut fades out, one coming in fades in. The window stays where it is, as today. A press
ends the move first, as it does for the transition. The motion clock isn't touched: a turn plays on.

### 10. GPU contexts and memory

`Ground` and `LightLayer` each make a `Gpu` with its own WebGL context, and browsers keep about 16. Five levels would
come to ten and the flat map's own on top, so the levels of a scene share one `Gpu` for the marks and one for the light:
they have the same size and draw one after the other. A floor canvas is up to 4096 pixels on a side; with three or more
levels each is drawn at 2 device pixels a CSS pixel instead of 3. That depends on the map alone, so turning to a level
draws nothing again. `MAX_VFX` stays the scene's total: the level shown takes its pieces first.

## Risks / Trade-offs

- **The split of `scene.ts` is the biggest risk**, and it touches everything the 3D view does. It goes first, on its
  own commit, with the existing browser tests as the check.
- **A slab hides 1.25 cells of the floor below.** The silhouettes cover fighters, not objects or marks; `<` shows the
  floor itself.
- **Large outdoor maps** (Rooftops: 34 by 14 on two levels) double the floor's first drawing. It happens once, spread
  over the display frames after the first: the level shown first, then downwards.
- **Following flips levels** when fighters alternate between floors. It does today; the move makes it readable, but it
  may prove tiring. If so, a later fix can keep the level when the actor is already in sight through a hole.

## Open Questions

None blocks the work. To be judged by eye once it runs: `STOREY` (1.6), the ghosts' and silhouettes' opacity, and how
dark the levels below are drawn (0.8).

## What changed in practice

- **One shared `Gpu`, not two.** The scene's `Ground` never calls `useGpu()`, so it makes no WebGL context: only the
  light's context is shared (decision 10).
- **Nothing stands on open air.** `solid_field()` gave the open-air cells the shape of the tile drawn there (a railing's
  tile, 0.6 tall on the Mezzanine Bar): it leaves them flat now, or they filled the hole.
- **The tactical view's cross-level shots.** With `to` in the end level's cells, the flat map's shot from an upper level
  now lands on the target as seen through the gap. Before, it flew off the bottom of the map.
- **Whose shot it is.** Every level's node has every shot. The level it leaves (its rows hold `from`) is the only one
  with `to_level`, and the scene draws that one: hosted by the level it leaves, or by the level it ends on when the
  first isn't drawn.
- **The walls change height at the lower end of a turn.** Up a level they grow when the turn ends, down a level they are
  cut when it starts: the slab is opaque at both moments and hides it.
- **The order of the levels' first drawings.** The level shown on the first display frame, then one level a frame,
  downwards. A level that comes in after a first turn shows its marks as they lie, none fresh.
- **A ghost isn't lit.** Its level is cut away, so its light doesn't run; the card is drawn in its own colours at 0.4.
- **Silhouettes take the side's display colour.** The side overlay's cards read theirs through three.js's colour
  management and come out darker than the colour itself; that is as it was and wasn't touched.
- **A fighter on a stair cell under a drawn floor** stands half a storey up, as the spec asks, so their head shows above
  the landing. They count as under solid floor: no tag and no silhouette.
- **Tuning by eye** (the Mezzanine Bar, the Rooftops, Club Nocturne and the Tower, on each level): the first values
  stayed. `STOREY` 1.6, the slab 0.15, the levels below at 0.8, ghosts at 0.4, silhouettes at 0.35, cut steps 0.6.
