## Context

After `map-3d-motion` the 3D view (`web/client/src/map3d/`) plays a turn's motion: the cards slide, fall and lunge on
the player's motion time, and the motion's `effects` (from the host's `layers.fire_effects()`, `gore_effects()`,
`shot_effects()`, `spray_effects()`, in the `play` message) go to the scene's own effect layers. Those are the flat
map's: the scene owns a FireLayer (its 2D path), a BurstLayer and an AcidLayer on canvases as big as the floor's
texture, placed by the floor MapCanvas's `cellRect()`, laid on planes `EFFECT_LIFT` (0.02) over the floor, a dirty
texture sent at most every `FIRE_STEP_MS`. Embers (`embers.ts`) are a Points cloud of squares; shots are sprites at
`SHOT_HEIGHT` (0.7). The fire's `onBurn` feeds the scene's LightLayer. The gore marks (sprays, lumps, splashes...) are
not effects at all: they are the node's `ground`, laid hit by hit in the frames (`ground_frames`), and the scene's own
`Ground` draws a fresh one (at or past `fresh_from`) animating in on the floor canvas (`gore.ts`: `LUMP_FLIGHT_S`,
`SPURT_FLIGHT_S`, `SWOOSH_S`, a cone's 0.25 s) on the wall clock it ages marks on.

The 3D view costs 0.5 to 3 ms a display frame on a Radeon 860M (the machine the prototypes were measured on).

## Goals / Non-Goals

**Goals:** every effect in the 3D view is 3D: flames stand up, gore and chips fly in arcs and land, dust rises, acid
arcs, shots trail; in a mosaic look that matches the flat map (its palettes, grain, timings and seeds); deterministic
for a seed; ending when the flat effect ends; cheap.

**Non-Goals:** any change to the flat map's effects or the host; blood or stains on the walls' faces (the parallel
change `map-3d-wall-stains` owns those; here a drop stopped at a wall lands at its foot, where the flat map puts it);
physics (collisions, bounces); smoke columns or new effects the flat map hasn't; sound; the replay viewer and the
overview (flat).

## Decisions

**Plans shared, drawing apart.** Every 3D piece comes from the plan the flat layer already draws from: `fire.plan()`
and `planStanding()` (tongues), `planBurst()` (dust specks, chips, crack lines), `planAcid()` (droplets, fizz),
`shotAt()`/`tailAt()`, and the gore plans (`sprayDrops()`, `castoffPlan()`, `stabPlan()`, `lumpPlan()`, and the
splash's, splat's and debris's, today inline in their drawing functions in `gore.ts`: pulled out into `...Plan()`
functions the drawing then calls, so the flat drawing is unchanged pixel for pixel). *Why:* one seed, one plan, so the
two views agree where things land and a tuned look isn't tuned twice. *Alternative:* fresh 3D simulations, which
would drift from the flat map's marks: a drop would land where no stain appears.

**Pure modules, then one drawer.** `map3d/vfx/` holds a module per kind with no three.js: `flames.ts` (tongues and
glows at a time), `gore.ts` (a fresh mark's flights: leave, land, from, to, size, colour), `dust.ts` (dust specks,
chips, the crack's square), `acid.ts` (droplets, trails, blots, fizz), `shots.ts` (the trail), and `arc.ts` (the
shared parabola, the grain's rounding, the piece record). Each writes pieces at a time `now` into a `Pieces` pool:
preallocated `Float32Array`s (place, size, colour with alpha, a spin and a kind) with a count, reset each frame, a
`push` that refuses past `MAX_VFX` (8192). `map3d/vfx/draw.ts` is the three.js side: it hands the pool's arrays to the
GPU as instanced attributes (`InstancedBufferAttribute` over the same arrays, `needsUpdate` and the draw range set,
nothing reallocated). *Why:* the trajectories, timings, caps and seeds are unit-tested in vitest without a GL
context, as `moves.ts` and `embers.ts` are.

**Four meshes.** (1) *Cubes*, lit: gore's pieces, dust's chips, acid's blots, under the scene's light
shader (the darkness multiplied, the glow screened, read at the instance's place, as the cards' `lit`) so blood in a
dark corner is dark. (2) *Specks*, lit, quads turned to the camera: dust's specks, acid's droplets, their trails and the fizz. (3) *Flames*,
additive, unlit: one quad per tongue, turned about the vertical axis to the camera, its top leaned, its picture a small
flame atlas drawn once on a canvas by a pure function in the flat flames' four colours, one texel a sixteenth of a
cell at full height, read with nearest filtering (the mosaic's blocks); and the glow squares lying on the cells. (4)
*Glow-y specks*, additive, unlit: the shots' trails (embers stay their Points cloud). A flat blot (acid's splats, the
burn's green flush) is a cube of no height lying 0.01 over the floor. *Why so few:* each mesh is one draw call
whatever the count; four draws a frame at most while effects run, none when nothing does (the meshes hidden).

**Mosaic, in 3D.** A piece's size is whole sixteenths of a cell (`GRAIN` 16, the flat specks' and droplets' grain),
rounded up from its flat size; colours are the flat layers' own constants, imported from `fire.ts`, `bursts.ts`,
`acid.ts`, `gore.ts`, `ground.ts` (not copied), so a palette change shows in both views. Places are not snapped to the
grain in 3D: snapped, an arc stutters on a moving camera.

**Gravity as a parabola on the piece's own clock.** A flying piece moves at a steady pace across the floor from its
`from` to its `to` (acid keeps `dropAt()`'s easing, the flat map's) and in height on `h(k) = h0 × (1 − k) + ARC × d
× 4k(1 − k)` (`ARC` 0.35), `k` its share of the flight: a parabola is constant gravity, and it lands exactly at `to`
at the flat landing time, which is the one thing both views must agree on. Lumps tumble (a spin from the seed, a
turn and a half over the flight).

**Gore lands into the floor.** The scene's Ground gets `airborne` (true only in the 3D scene): a fresh mark's flying
pieces are drawn on the floor only from their landing time, settled (the swoosh drop at its sweep time, a spurt at
its `t + SPURT_FLIGHT_S`, a cone's drops at 0.25 s, lumps at 0.4 s, a splash at 0.2, a splat's tips at 0.12, debris at
0.25), and the rest of the mark as the flat map draws it. The flights run on the Ground's clock (a mark's `born`, the
wall clock the floor's marks age on), so a cube lands in the very frame its stain appears; the scene reads each fresh
mark's `born` from the Ground. *Why not the effect clock:* the marks aren't effects; their birth is already the
frame the host releases them in (hit by hit), and their young animation already runs on that clock on both maps. A
key that cuts the motion short brings the rest of the turn's marks at once, as on the flat map, and they fly then.
The flat Ground (Map.svelte's) never sets `airborne`.

**Launch heights.** Blood leaves at the card's chest, `LAUNCH` 0.8 of a cell (a medium card is 1.45 tall), from the
target's centre (a stab 0.12 ahead of it, as the flat spurts); a splash and a splat start low (0.15: they splash off
the pool); chips at 0.3 from the wall's foot; acid at `MOUTH_HEIGHT` 0.9 from the mouth. A lying target's blood still
leaves at 0.8: the marks don't say who lies, and the blow lands before the fall shows.

**Flames are tongues, not particles.** A tongue is one quad: its base, its height (`TONGUE_HEIGHT` 0.7 times the
flat length, with the flat flicker), its lean (`LEAN` 0.35 rad toward its flat direction; standing flames straight
up, their flat angle is "up the screen"), its heat picking the atlas's frame. The glow is a square of the cell (the
flat glow is clipped to the effect's cells too). *Why not specks of flame:* 4 quads a cell keeps a dragon's 30-cell cone
at 120 tongues; specks would need hundreds a cell for the same shape. The embers rise as before.

**The light.** With the FireLayer gone from the scene, the scene calls `light.addEffects()` itself when a motion's
fire effects arrive (what `onBurn` did), and keeps the `fireLit` hook. Standing flames light the map as today
(`LightLayer`'s standing lights, unchanged).

**Dust and cracks stand up.** Dust's specks keep `speckAt()` across the floor and rise as they spread; the chips arc
to where the flat chips stop. A crack on the floor would be under the held fighter's card: its lines are drawn on a
small canvas by the flat `drawCrack()` once per burst and shown on a square turned to the camera 0.8 over the cell,
in front of the card (the fade an opacity uniform), so it reads as the body cracking.

**What retires.** The scene's FireLayer, BurstLayer and AcidLayer, their canvases, `Layered`, `setEffectPlanes()`,
`EFFECT_LIFT`'s planes and the `uploads` hook go. `effects()` hands the motion's effects to the vfx planner (with
their start on the effect clock) and the shots to their sprites; `dropEffects()` empties it. New dataset hooks on the
3D canvas: `vfx` (`tongues,glows,cubes,specks,trail` drawn this frame), `vfxMax` (the most pieces at once since the
page opened), `airborne` (the gore pieces in the air), `planes` (effect planes in the scene: 0).

**Cost.** Writing the pools is plain loops over the plans (no closures, no arrays a frame); the plans are built once
per effect or mark (at `effects()` or at a mark's birth) and dropped when their effect ends. Targets, measured with
`?perf` (`measure("vfx", ...)`) on the Radeon 860M and written in "What changed in practice": the pools' write under
0.3 ms a frame and the 3D frame within its 0.5 to 3 ms plus 1 ms, with a firebomb over nine cells, a heavy overkill
slash and its lumps playing at once on the Dive Bar. No test asserts it.

## Risks / Trade-offs

- [Transparent pieces sort badly against each other] → additive meshes need no sorting; the lit cubes are opaque
  (alpha only for ash and the blots' fade, drawn after the opaque cubes with depthWrite off).
- [A gore mark's born time and the motion's frames drift apart] → both use the Ground's `born`; the browser test
  records a cube's landing frame and the floor's change in the same display frame.
- [Pulling the splash's, splat's and debris's plans out of their drawing could change the flat look] → the plans call
  the seeded `r()` in the same order; the existing gore vitests (`ground.test.ts`, `bloodied.test.ts`) and a new
  "same pixels" check on those three kinds guard it.
- [`MAX_VFX` cuts an extreme overkill] → the later pieces in plan order go first (lumps after the cone): the stains
  still land on the floor, only some flights are missing.
- [The flame atlas looks blocky when a tongue is short] → the texel stays a sixteenth of the tongue's full height,
  so a dying tongue's blocks shrink with it, as the flat mosaic's characters shrink with the flame.

## Open questions, resolved

- *Keep the floor-plane drawing for what lies on the floor (acid blots, the hiss)?* No: they become flat cubes, so
  the three effect canvases and their uploads all go and nothing draws one effect two ways.
- *Should a shot arc?* No: the flat map flies it along the move preview's line; a lobbed arc in 3D only would
  disagree with the preview. It gets a trail instead.
- *Which clock for gore?* The marks' (see above), not the effect clock.
- *Blood on walls?* Out of scope here (`map-3d-wall-stains`); a stopped drop lands at the wall's foot.
