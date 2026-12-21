## Context

The 3D view (`web/client/src/map3d/`) builds the standing cells from the node's `solids` (`solids.ts`): one geometry of
tops, textured with the floor's drawing (`floorTex`, the bare floor's `MapCanvas` with the Ground's images between its
passes), and one of sides, textured with the face atlas (`faces.ts`: one pattern per shape, side by side, the quad's
`u` 0 to 1 across its cell, `v` its height over the shape's). One raw shader (`scene.ts` `VS`/`FS`) lights both from
the light layer's canvases, read at the floor point in front of a side (`lit`).

The marks reach the client as the node's `ground` (11-element entries: col, row, kind, seed, dx, dy, origin, round,
blood, gore fields) with `fresh_from` and `round`, plus `raised` (the blocking cells), `spills` and `gore`. The Ground
(`ground.ts`, `gore.ts`) draws them on the floor only, cut away on `raised`. Much of what a wall needs is already
computed there:

- `ground.ts` `sprayDrops(r, c, dir, big, edge)`: with gore on, `edge` is the raised set and a drop whose way out
  crosses a raised cell stops at its edge (`GO.toEdge()`, "flattened against the wall"). Those are exactly the drops
  that hit a wall. With gore off, `edge` is null and the drops are cut away on the raised cells instead.
- `gore.ts` `lumpPlan()`: each lump's landing; the floor cuts away the ones inside a raised cell.
- An area's `scorch` comes as a run of entries sharing their origin (`areaScorch()`: k = 1 − distance ÷ (extent + 1),
  Chebyshev); a lone scorch has no origin. `etch` entries; `spills.acid` cells with `left` and `turns`.
- `bloodied.ts` `coverStains(ground, round)`: the partial covers' `stain` marks as a coat on their glyph; the flat
  `MapCanvas` gets them (`canvas.coverStains`, gore on), the 3D floor's `MapCanvas` doesn't yet.
- Shoves: `marks.bursts()` makes a transient `dust` burst for a stopped `Pushed` or `Slid`, sent with the motion only
  with gore on. Nothing persistent marks where a fighter hit a wall.

Decided with the user: vertical surfaces get dirty from gore and the other effects, persistently like floor marks,
only in the 3D view; blood on the side facing the blow (running drips on tall walls are welcome), char next to fire,
etch from acid, dust where a fighter was shoved, the tops of low blocks as the flat map stains them; deterministic,
the gore flag respected, materials and colours as the floor's, inside the existing lighting.

## Goals / Non-Goals

**Goals:** blood (sprays, lumps), char, etch, acid film and scuffs on the sides of standing cells; cover stains on
tops; deterministic from the node's fields; no added draw call, uploads only on change; the flat map unchanged.

**Non-Goals:** stains on the flat map or the Textual map; marks the rules make on blocking cells (they still make
none, but `stain`); stains on fighters' cards (their labels' soil is another feature); a mark on a wall's top other
than a cover's `stain`; new effects during the motion (map-3d-motion's layers stay as they are); singe, smear,
track, splash, splat, smudge, debris and charred on walls (floor-only: they lie where feet and bodies are); wet
surfaces on walls.

## Decisions

**Placement on the client, from data that's already there.** Everything but the scuff is derived from `ground`,
`raised`, `spills` and `solids`, by the same functions that draw the floor: a wall splash is a drop the floor stops at
an edge, so the floor's flattened drop and the wall's splash meet at the wall's foot. *Alternative:* the host computes
wall stains (a new node field): it would have to replay the client's drop geometry in Python, twice the code for one
picture, and it would drift.

**One new mark, `scuff`, in the engine.** A shove's dust is a burst, gone with the motion. To keep a scrape on the
wall across a reload, an undo or a replay, the rules' stainer makes a `scuff` (marks.py: in `KINDS` and `DIRECTED`)
on the end cell of a `Pushed` with `blocked` over 0 or of a `Slid`, with `dir` toward the blocking cell, only when
that cell (or, diagonally, one of its two orthogonal steps) blocks; a fighter in the way isn't a wall. It goes on the
end cell because a mark never lies on a blocking cell (map-effects); the 3D view finds the wall from `dir`. It is made
whatever the gore flag (dust, not gore), and is drawn by neither flat map: `draw.ground_stains()` keeps only the kinds
of `MARK_SHARES`, and `ground.ts` `shapes()` has no branch for it (gore on, `goreShape()` returns undefined; gore off,
it isn't a gore kind, and the plain chain ignores it). Both are pinned by tests. *Alternative:* reuse the dust burst on
the client and keep the scuff in the client's memory: lost on reload, and different after an undo.

**Which side.** A side is keyed `x,z,s|n|e|w` (the cell and the way its face looks). A drop stopped by `toEdge()`
crossed from cell (cx, cy) into the raised cell (fx, fy): a change of column is the raised cell's `w` side (fx > cx)
or `e` side, a change of row its `n` or `s` side; a corner crossing (both at once) takes the axis of the drop's larger
flight component. `gore.ts` gains `edgeOf(x0, y0, x1, y1, raised)` returning the stop point and that side (the floor's
`toEdge()` becomes its first two values: one walk, shared). Char, etch and acid take the side of each 4-neighbour of
their cell that faces it. A side the scene doesn't build (`buildSolids()` makes none: joined, flat, outside the level)
drops its stains: the placement asks the built sides, not the raw cells.

**Where on a side.** Stain coordinates are in cell units on the side: `u` 0 to 1 across the cell's whole edge (the
same `u` as the face atlas: west to east on a south side, east to west on a north side, south to north on an east
side, north to south on a west side) and `y` over the floor. An inset side (a low block) samples the middle of that
range, so a splash at the edge's place stays where the floor's drop is. Heights: a splash at 0.75 − 0.35 × d (d the
flight from the spray's origin, about chest height falling with distance), jittered ±0.08, kept inside 0.08 to the
side's height less 0.05; lumps 0.3 to 0.7; scuffs 0.35 to 0.75; char 0.3 + 0.4 × k; etch 0.25; acid film 0.12. A cut
side (0.28) shows what is under 0.28: the stains are placed on the shape's full height and the quad samples its part.

**Seeds.** The floor's spray drops come from the mark's `rng(seed)` as the floor draws them (`sprayDrops()` with the
same arguments `goreShape()` passes, the cone scaled by `coneScale()`); everything the wall adds (heights, specks,
drips, scrapes, ragged char) comes from `rng(seed ^ WALL_SALT)`, so the floor's drawing is not changed by one draw.
A side's char is seeded by the scorch mark's seed and the side.

**The look.** Blood uses the floor's inks (`goreInks(style, blood, mat, env, aged)`, `ageOf()`), so a fighter's colour,
their material and the drying and ageing by round are the floor's. Splash: an oval of the drop's floor radius × 1.1
wide and × 1.5 tall plus two or three specks; a drip on a side at least `CUT_FROM` (0.8) tall from a drop of radius
0.08 or more: a line narrowing down 0.15 to 0.5 (ichor × 0.5, oil × 1.5; bone, ash none) ending in a bead. Char: a
vertical gradient of the tileset's `scorch` from the foot (0.9) to the ragged top (0). Etch: the floor etch's pocks in
its inks. Acid: the acid film's ink (`#9ccc2c` dark tileset, `#6a9a10` light). Scuff: `#6b6258` at 0.55 with two to
four 1-px cracks darker. Char, etch, acid and scuffs don't age (as scorch and etch don't on the floor).

**The stain atlas: one canvas, a slot per stained side.** `map3d/stains.ts` gives the placement (pure: `placeStains(
ground, solids, raised, spills, scene, style, round, freshFrom) -> Map<side, Stain[]>`, no canvas, no three.js) and
paints it: each stained side gets a slot of `STAIN_PX` (64) px a cell across and `ceil(64 × shape height)` px up,
packed in shelves on one canvas 2048 px wide (32 slots a shelf). A Dive Bar wall (1.15) is a 64 × 74 slot; 300
stained sides are about 10 shelves, 2048 × 740 px, 6 MB of texture. A slot is painted again only when its side's
stains or their ages change (a signature per side, as the Ground keys its clusters); a fresh side repaints every
`YOUNG_FRAME_MS` while its splashes land and its drips run (1.5 s), as the floor does for its young marks.

**Read by the sides' material, not a second mesh.** The sides' geometry gets one more attribute, `suv` (the slot's
place of each corner, `(-1, -1)` for an unstained side), and the sides' material a `STAINS` define with a second
sampler: `if (vSuv.x >= 0.0) { vec4 s = texture2D(stains, vSuv, bias); c.rgb = mix(c.rgb, s.rgb, s.a); }` before the
light. So a stain is lit, shaded and footed exactly like its face, no draw call is added (the scene stays at two for
every standing cell), and nothing z-fights. A change of stains rewrites `suv` (six vertices a side, floats) and marks
the stain texture for upload; the positions are not rebuilt. *Alternatives:* overlay quads in a third mesh (one more
draw call, polygon offset against z-fighting, the lighting attributes copied); painting stains into the face atlas
(it is per shape, shared by every cell of that shape: one stain would be on every wall).

**Tops: the flat map's cover stains.** The 3D floor's `MapCanvas` is given `coverStains(ground, round)` when gore is
on, as `Map.svelte` gives its own; the tops already sample the floor's drawing, so a stained cover's top is stained
like its glyph. No other mark is on a top: the Ground cuts its images away on the raised cells, as on the flat map.

**Test hooks.** On the 3D canvas's dataset: `stains` (`sides,slots`), `stainSides` (`x,z,side:count;...`, sorted),
`stainUploads` (stain texture uploads). The placement is unit-tested in vitest (`web/client/test/stains.test.ts`),
the browser tests read the hooks and the scene's pixels through the `view` hook.

## Risks / Trade-offs

- [A long bloody fight stains hundreds of sides: the atlas grows] → 2048 px wide shelves; past `STAIN_SLOTS_MAX`
  (1024 sides, 2048 × 2368 px) the sides whose newest stain is oldest are left plain, and the hook says so. Measure the
  atlas size and the slot repaint time on the Dive Bar after a scripted bloody fight before optimising further.
- [Placement replays the floor's drop geometry for every spray against a wall on every change] → done once per mark
  and cached by the mark's key and the raised set's key (the raised cells rarely change); only marks next to a raised
  cell are placed at all (a cheap test of their neighbourhood within their reach).
- [The `suv` attribute and the define change the one shared shader] → only the sides' material sets `STAINS`; the
  floor, tops and cards compile as today.
- [A scuff on a fight recorded before this change] → none: the marks are rebuilt by replay only when a fight is
  replayed; an old `fight.state` keeps its marks, so old shoves leave no scrape (as any new mark kind).
- [Mip bias on a sparse atlas] → the slots carry a 2 px transparent gutter so the bias never reads a neighbour.

## Open questions (resolved)

- **Is a shove's scrape gore?** No: it is dust and grit, made and drawn whatever the gore flag, as char and etch are.
  Blood and lumps on walls follow the flag, as on the floor (with gore off no drop reaches a wall there either).
- **Should drops fly over a low block onto its top?** No: the flat map stops them at its edge, so in 3D they splash on
  its side, held under its top. A top shows only what the flat map draws on that cell (a cover's stain).
- **Which floor marks reach a wall?** Those that come from something thrown or burning at it: sprays, lumps, scorch,
  etch, live acid, scuffs. The marks of feet and bodies (drip, smear, track, splash, splat, smudge, pool, blood,
  charred, debris, singe) stay on the floor.

## What changed in practice

- **Shared helpers instead of copies.** `ground.ts` gained `sprayCone()` (the seed, centre, direction, scale and
  material `goreShape()` draws a spray's cone from; `goreShape()` now calls it) and `sprayDrops()`'s `walls()` (the
  landed drops a raised cell stopped, with the cell and side from `gore.ts` `edgeOf()`); `etchInks()` is the floor's
  etch inks, and `gore.ts` exports `drawLump()`. `toEdge()` is `edgeOf()`'s first values: the floor draws exactly as
  before (the vitest "The flat map stays as it was" compares the images with and without a scuff, gore on and off).
  `solids.ts` `Quad` gained `face` (a side's way), which the stains key sides by.
- **A push that moved nobody.** A `Pushed` whose `frm` equals its `to` (blocked at once) has no direction from them:
  its `dir` is taken from the pusher's cell, as when `frm` is missing.
- **The slots.** Every slot is as tall as the tallest shape of the map (one shelf height, so a slot never moves when
  another side is stained), 64 px a cell plus a 2 px gutter each side: 68 px wide, 30 a shelf of 2048. The canvas
  grows by doubling its shelves; a resize makes the texture anew and rewrites every `suv`. A side whose stains are
  gone gives its slot back (cleared), the lowest free slot is taken first.
- **Fresh blood keeps repainting until it has dried.** A fresh splash or lump is young for 7.5 s (the floor's drying,
  DRY_FROM_S + DRY_S), not only the 1.75 s of its landing and drip: else the wall's blood stopped at a half-dried
  colour while the floor's went on drying. Char, etch, acid and scuffs are young for their 0.25 s landing.
- **Premultiplied stains.** The stain texture is premultiplied and the shader does `c.rgb * (1 - a) + s.rgb`: the
  same as `mix()` inside a stain, without a dark fringe where the mipmaps blend a stain's edge with the transparent
  black round it.
- **Lumps.** A lump splats on the side of its landing cell its throw crosses (`edgeOf()` over that cell alone), its
  height 0.3 to 0.7 kept under the side's top less 0.05 as a splash's is (a low block).
- **Hooks.** Besides `stains`, `stainSides` and `stainUploads`: `covers` (`col,row=stainKey` of each stained cover
  top, on the scene's canvas) and `calls` (the last render's draw calls), which "A quiet map uploads nothing" compares
  with the same map, gore off (no stain).
- **The browser tests.** "Blood on the wall in the browser" puts Zoie at 1 HP so the crit downs her and her card lies
  on the floor instead of standing in front of the wall, and reads every pixel of the faces' box (`faces_red()`): the
  splashes are a few pixels at that pane size. "A quiet map uploads nothing" sets the spray with no change shown
  (`marks_before` none), so nothing is fresh.
- **The screenshot.** `map-3d-stains` shoots the Dive Bar with the big map (`M`) zoomed 200% (the stains are small
  at the pane's size), the gore flag on through the recipe's new `gore` field (`gore_flag()`, nothing written).
