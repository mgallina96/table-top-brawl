## Context

Today:

- **Rules:** `R.lit_cells(grid)` (resolve.py) lights every cell within Chebyshev `light` of a legend light's cell, on
  its level, that the light's cell `sees()`. `dark_at()` / `shot_dark()` add `DARK_DEFENSE` (2) to the defense against
  an opponent's shot or throw from 2+ cells at a defender on an unlit cell of a dark map. The AI counts unlit cells
  like cover in its exposure to ranged threats.
- **Drawing:** `draw.light_map()` brightens backgrounds (square, `LIGHT_SHARE`, colour `light_color` or `LIGHT_COLOR`)
  and `map_text()` darkens a dark map's unlit cells by `UNLIT_SHARE`, for the terminal and the browser alike.
- **The web map:** `kit/Map.svelte` draws the cells on a canvas, then canvases over it: `effects` and `effects-gl`
  (fire, `mix-blend-mode: screen`), `fog`, `guides`. `ground_layers()` (map/layers.py) fills the `layers` session's
  fields; `map_text(floor_flag=True)` is the web's text.

The prototype on branch `changes/dynamic-lighting` holds the working code this change ports:

- `web/client/proto/lighting.ts`: the shader (grid traversal, falloffs, the two outputs), the sampled pass and its
  upsampling, the flicker per kind, the transient lights from fire effects, the eye with its readback;
- `layers.proto_light()`: the light data;
- `web/client/proto/README.md`: the findings and the timings.

The prototype hooked in from outside (it wrapped `maps.set`, was injected by its own Vite config, was gated by
`FIGHTS_PROTO_LIGHT`, and carried a tuning panel). None of that is kept.

## Goals / Non-Goals

**Goals:**

- The "Chosen" look in the browser on every map.
- The rules' lit cells from the same light model, so the screen and the rules agree.
- One home for the model's numbers.
- Under 2 ms CPU and a few ms GPU per light render at the prototype's sizes, and no render while nothing changes.

**Non-Goals:**

- Dynamic lighting in the terminal: Textual goes with `v3-cutover`, and keeps its baked drawing until then.
- Fighters' own lights: a torch held, a glowing creature.
- Light from objects or from the fighters' actions in the rules: a fireball's light is drawing only.
- Coloured shadows.
- A player setting to turn it off.
- The tuning panel.
- Changing the map or tileset formats.

## Decisions

### The light model (engine, shared)

**A light** is each cell whose legend entry has `light: N` (`grid["light_cells"]`). It sits at the cell's centre with
intensity 1. Lights next to each other add up in full: the prototype's "area sharing" was dropped by the user.

**Falloff** at distance `d`, Euclidean between cell centres in cells, for a light of radius N:

```
R = LIGHT_REACH × N            (LIGHT_REACH = 3.5)
c = max(LIGHT_CORE × N, 0.5)   (LIGHT_CORE = 0.6)
a = (1 − (d/R)²)² / (1 + (d/c)²)   for d < R, else 0
```

**Visibility** is a grid traversal (Amanatides–Woo) from the receiving point to the light's centre:

- The start and end cells are skipped.
- An opaque cell (`R.opaque()`, so off the map too) gives 0.
- A cover cell multiplies by `COVER_PASS[cover]`: 1 → 0.65, 2 → 0.3.
- Ties step x first, exactly as the shader does (`tMax.x < tMax.y` steps x, else y), so Python and GLSL agree on
  corner rays.
- For the rules, the receiving point is the cell's centre and fighters never block. That matches `sees()`: fighters
  and objects never block sight.

**The level** of a cell is the sum of `a × visibility` over the lights on its own level (`level_of()`).

**The rule:** on a dark map, a cell is lit when its level is at least `LIT_LEVEL = 0.1`. For a lone light of radius 3,
that's up to about 4.3 cells out: d 4 gives 0.123 and d 5 gives 0.069, which covers the old square's corners. Two
lights of radius 3 that each give 0.069 at a cell light it together, at 0.137.

**Where it lives:**

- The constants and `light_levels(grid) -> {cell: level}` live in the engine, cached per map like `_LIT`.
- `lit_cells()` keeps its name and callers and becomes `{c for c, v in light_levels(grid).items() if v >= LIT_LEVEL}`.
- If resolve.py can't hold it without growing a cycle, a new `src/fights/engine/light.py` takes the grid's own fields
  (`cells`, `opaque`, `cover_cells`, `light_cells`, the level rows), and resolve.py imports it.

**Cost:**

- Only cells within R of a light are visited. With LIGHT_MAX 8, R ≤ 28.
- Traces stop at the first wall, and the result is cached per map.
- If the shipped maps or the test budget show it's slow, the implementer may skip a light's cells whose falloff alone
  is under LIT_LEVEL / 50. Record it in "What changed in practice".

**The numbers sent to the client** (`model`): LIGHT_REACH, LIGHT_CORE, COVER_PASS and LIT_LEVEL, so tuning them in
Python moves both the rules and the picture.

Alternatives rejected:

- **Keep the rules' square:** the picture would show light where the rules see dark. The user rejected it.
- **Count tileset lights in the rules:** the engine never reads tilesets, and none of the shipped ones has a light.
- **Let fighters shadow the rules:** lit cells would depend on the state, and the cache, the AI's exposure and
  `sees()` all assume a static map.

### What the server sends (`Map.light`)

For a session with `layers` (the same sessions that get `ground`), a fight's map node carries `light`, in the text's
own cells like the other layer fields:

- `bounds`: `[x, y, w, h]` of the whole map and one cell round it. Outside it, everything is opaque.
- `opaque`: `[[x, y], …]`, the opaque cells within the bounds.
- `cover`: `[[x, y, cover], …]`.
- `lights`: `[[x, y, N, colour, kind], …]` for every cell giving light.
  - A light comes from its shown entry (`R.shown_entry()`), else its tile, as `light_map()` takes it. The colour is
    `light_color`, else `LIGHT_COLOR`.
  - `kind` is `fire` (a tile with flames, or a tile named `fire`, `fireplace` or `brazier`), `lava` or `water` (the
    tile's liquid), `neon_sign` or `strobe` (the tile's name), else `steady`.
- `dark`: whether the map is dark.
- `lit`: on a dark map, the rules' lit cells in the window and one cell round it; null otherwise.
- `model`: `{reach, core, cover_pass: {"1": 0.65, "2": 0.3}, lit_level}`.

Rules for the field:

- The node keeps the same value while the map, its trap state and the window don't change, so a patch doesn't resend
  it. Building it is cached per map, tileset, trap state and window.
- `map_text(floor_flag=True)` (only the web's text) bakes neither `light_map()` nor the unlit shade. The terminal's
  `map_text()` keeps both, with the new `lit_cells()`.
- Other web maps (the editor, the world placer, the scenario forms: author views) get no `light`, and draw as today.
- The replay viewer's fight map gets it like a fight.

### The client (`web/client/src/light.ts`)

**Where it draws:** `kit/Map.svelte` owns a `LightLayer`, made like the fog's. Its two canvases go after `fog` and
before `guides`, so the fog and the fire effects are lit and darkened like the floor and the guides never are. The
fire layer hands the light layer its effects directly; there's no wrapping of `maps`.

**Pass 1:** a WebGL2 fragment pass at `cols × 4` by `rows × 4` samples (4 × 4 a cell) into an RGBA8 texture
(hue, tone-mapped light) plus a meter target.

**Pass 2:** per device pixel, it samples pass 1 with linear filtering (smooth). A wall's own cell gets no light. It
writes:

- the darkness: `ambient + (1 − ambient) × lt × mix(1, hue, 0.5)`, on a `multiply` canvas;
- the glow: `hue × lt × 0.35`, on a `screen` canvas.

The tone curve is `lt = 1 − exp(−level × 1.6 × exposure)`. Each output is copied with `drawImage` in the same task.

**Constants** (the "Chosen" preset):

| Constant | Value |
| --- | --- |
| Ambient on a dark map | 0.12 |
| Fighter's cell blocks | 0.5 |
| Hard shadows | through the same traversal and cover as the rules |
| Flicker | intensity and radius, stepped at 20 Hz; amounts per kind as in the prototype's `flicker()` |
| Lights per pass | at most 256 (a 2 × 256 RGBA32F texture); transients first, so they're never dropped |

**Transient lights:** a fire effect's cells (at most 40, evenly picked) each light up when the fire front reaches
them, from fire.ts's `STEP_MS`, `FIRE_MS` and `FLARE_MS`. Each has radius 2.5, colour `#ff8a30`, a peak of
`min(1.2, 3/√n)`, a rise of 60 ms and a life of 1.5 × FLARE_MS. They're never clamped.

**The eye** (dark maps only):

- The mean level over the open samples is read back from the meter target. The meter stores log2 of the level and
  whether the sample is open, and is read at most 5 times a second.
- Flames and flashes count in the mean.
- The exposure targets `−ln(1 − 0.4) / (1.6 × mean)`, clamped to [0.05, 16], and moves toward it with a time
  constant of 0.8 s.

**A map that isn't dark:** ambient is 1 and the exposure is 1. The darkness output is 1 (never darker) and the lights
show only as glow, so a lit map looks as today with soft coloured light around its lamps.

**Rendering only on change:** a render happens only when its key changes:

- the place and size;
- the fighters' cells;
- the light data;
- the stepped flicker time, while a light flickers;
- a transient;
- the exposure, while it moves.

**Contexts:** one WebGL2 context per light layer, made when the map first has `light`, given back when the map goes.
That's in addition to the mosaic's two.

**No WebGL2:**

- On a dark map, a `multiply` canvas shades the cells outside `lit` at the ambient level, per cell, and nothing else
  is drawn.
- On a map that isn't dark, nothing is drawn.
- No error is shown.

### Testing hooks

- **The engine:** plain tests on small maps through `make_char` and fixture maps. The values in the scenarios are
  computed from the formulas above.
- **The client:**
  - vitest for the pure parts: the flicker, the transient envelope, the eye's target, the meter's decoding.
  - Playwright (`tests/web_browser.py`, like test_web_mapview.py) for the drawing. Read the light canvases' pixels at
    cell centres (`getImageData` on the 2D canvases is fine in tests).
  - `LightLayer` exposes its render count and exposure on the map element's dataset or a test hook, as the fog and
    the fire do.

## Risks / Trade-offs

- **The AI moves:** lit cells change, so the AI's choices on dark maps can change. Refreeze the snapshots (one
  command).
- **Readback stalls:** the eye's 5-a-second `readPixels` cost about 3 ms of CPU in the prototype when done on every
  render. Keep the rate limit.
- **The engine's light time:** a map with many lights pays once per map (cached). Watch the test budget.
- **The upsampling bleeds:** light crosses a wall's edge by up to half a sample (1/8 of a cell). The wall's own cell is
  forced dark, so only the floor's edge softens.
- **The eye is relative:** in a very dark cave the eye opens up to 16×, so a cell just under LIT_LEVEL can look fairly
  bright. The user accepted this ("a couple of lava pits light the whole place"). The rules stay absolute.

## What changed in practice

Every decision taken during the work, closest to the design:

- **A new module.** The model lives in `src/fights/engine/light.py` (constants, `falloff()`, `between()`,
  `visibility()`, `light_levels()`, `MODEL`), which reads only the grid's own fields; resolve.py imports it as `LT`
  and `lit_cells()` keeps its name, callers and cache.
- **Ties x first, in both.** The prototype's shader stepped y on a tie (`tMax.x < tMax.y`); it now steps x
  (`tMax.x <= tMax.y`), as the design says. The engine's traversal is exact integer arithmetic between cell centres
  (the next x crossing at `(2i + 1) / 2|dx|`, the next y at `(2j + 1) / 2|dy|`), so ties are exact. The shader's
  samples are never at a cell's centre, so it meets exact ties almost never.
- **A consequence of the ties:** an exact diagonal from a cell to a light runs through grid corners, and the tie puts
  it on the x-side cell. With that cell opaque, the cell is dark for the rules though `sees()` sees it. In the
  dark_room fixture, 5,4 (diagonal to the bulb past the chimney's corner) is now unlit; `test_lit_cells` says so, and
  asserts 5,2 lit instead. No other darkness test changed.
- **No falloff cut-off.** Every shipped map's light levels take under 25 ms once (Dragon's Lair, 30 lights, is the
  slowest), so the optional LIT_LEVEL / 50 skip wasn't needed. A trace below VIS_CUTOFF (0.01) is 0 in both, as the
  prototype's shader had it.
- **The shader's falloff equals the engine's:** the prototype's minimum reach of 1.5 cells is gone. The transient
  lights are tone-mapped with the map's (with no clamp, the prototype's two sums were one), so the `free` flag went.
- **The field, per level.** On a map with levels, `bounds`, `opaque`, `cover` and `lights` cover the level shown
  only (and a cell round it), since a light lights its own level only.
- **Where `light` goes:** wherever `ground_layers()` goes, so every map drawn with `floor_flag` (which no longer bakes
  the light) still has its lights: the fight's board, the placement screen, the replay viewer, and the icon preview's
  fight.
- **The kind** is read from the tile's name as the tileset resolves it (`tile_of()`), not from the entry's own `tile`
  field. A light on an opaque cell (a lamp in a wall) is still sent, like the rules' `light_cells`.
- **Cells off the map stay untouched:** the compose pass leaves the node's cells outside the map's own rectangle (the
  rulers) at darkness 1 and no glow.
- **The context through `gpu.ts`'s Gpu** (made late, watched for loss, given back): with no WebGL2, a software
  renderer or `?gpu=0`, the layer draws the flat fallback (`?gpu=0` is how the test turns WebGL2 off). Its canvases
  are `display: none` while there is no light, so a map without light gets no blending layer.
- **The fire layer hands the effects** through a `FireLayer.onBurn` callback, set by `Map.svelte`.
- **The eye's first frame** holds the exposure until the first meter is read (in that first render), then adapts;
  a frame's step is at most half a second, so a tab coming back doesn't jump.
- **Test hooks** on the darkness canvas's dataset: `mode`, `renders`, `exposure`, `place`.
- **The AI didn't move:** the frozen snapshots pass unchanged, so they weren't refrozen.
- **No screenshot changed:** none of the manual's shots shows a dark map, and only a dark map's lit cells moved.
- **Tests touched beyond the new ones:** `test_web_mapview.py`'s "Layers leave the marks out of the cells" now
  compares with Textual's drawing with no light too (the alley's lamps), as the modified requirement says; and
  `tests/select.py` has a rule for `light.py` (the fight group, as resolve.py).
- **Left as the prototype had it:** the darkness lies over every pixel of the map's cells, the selection's shading,
  the cursor, the paths and the callouts included (only the guides are above it), so on a dark map those are dim
  where no light reaches. (Kept, below.)

### After the merge (the user's review)

- **Corners pass on the clearer side.** A ray exactly through a grid corner no longer picks the x-side cell: the
  light gets through as well as the clearer of the corner's two sides lets it, and two walls meeting at the corner
  stop it. `between()` yields one group per step (a cell, or a corner's two sides); the shader does the same when
  `tMax.x` and `tMax.y` are within 1e-5. In dark_room, 5,4, 2,3 and 4,3 (the bulb's diagonal neighbours past the
  chimney's corner) are lit again, as `sees()` sees them.
- **The UI stays in the dark.** Tried lifting the selection, the cursor, the paths and the callouts out of the
  darkness; the user preferred them shaded: more immersive, and a pitch-black area is as hard to navigate for the
  player as for the fighter. Nothing changed there.
- **The eye closes fast.** It opens up with the time constant 0.8 s and closes down with 0.15 s (CLOSE_S), so a
  flash or a firebomb shuts it at once and the dark comes back slowly.
