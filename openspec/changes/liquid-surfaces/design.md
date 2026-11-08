## Context

In a layers session (`web-ground-layers`) the client paints a map cell in passes (MapCanvas.drawCell() in
`web/client/src/grid.ts`): the background, a FLOOR glyph, the cell's slice of the marks' image, any other glyph, the
light's slice. `ground.ts`'s Ground builds a seeded shape per mark, rasters each cluster of a run at 64 x 64 samples a
cell, cuts it on `raised`, turns it into characters (`mosaic.ts`) and caches the settled clusters; a young cluster is
rastered again every YOUNG_FRAME_MS (80 ms) at half the samples. `kit/Map.svelte` repaints only the cells that change
(`repaintSome()`, `paintBoxes()`), and stops its loop when nothing is young.

The server knows each cell's tile (`draw.tile_of()`, the tileset's `tiles`), and puts per-cell metas in the style that
`spans.cells()` turns into flags (FLOOR 16, LABEL 32, FIGURE 64, SOLID 128, TOP 256). Water is the tile `water`;
molten cells use `fire`, which burning oil uses too. The terminal tints a cell with its newest mark
(`draw.ground_stains()`), wherever it is.

The prototype (`prototype/`, `main.ts` for the liquids, `marks.ts` for the marks, `bench.ts` for the cost under Node
with `@napi-rs/canvas`) holds the picked looks and their numbers; this design keeps them and changes how the loop is
made so it scales with any map.

## Goals / Non-Goals

**Goals:** water and lava animated in the browser as the user picked them, in the characters every other effect uses;
marks that respect liquids, in the browser and the terminal; a cost that doesn't grow with the map's size and stays
near zero once things settle.

**Non-Goals:** liquid rules in the engine (a liquid is a look: the cells' effects stay what the map says); the
prototype's other looks (sheen, veins, glyph swap) as settings; the ascii tileset; the editor's maps (they draw no
layers); flames meeting water (the flames stay in the air, unchanged); the fog.

## Decisions

### A liquid is a tile's look

`Tile.liquid: "water" | "lava" | None`, display only, like a legend entry's `tile`. The engine never reads it. The
alternative, a legend tag the engine knows, would put a drawing question in the rules and in every map's legend; a
tile already answers "how does this cell look". Lava gets its own tile in `dark` and `light`, so burning oil (a `fire`
tile, not liquid) keeps its look.

| tileset | tile | glyph | fg | bg |
|---|---|---|---|---|
| dark | `water` (+ `liquid`) | `≈≈` | `#5ab0e0` | `#10263a` |
| dark | `lava` (new) | `≈≈` | `#2a0c05` | `#d0400c` |
| light | `water` (+ `liquid`) | `≈≈` | `#2a80b0` | `#d4ebf6` |
| light | `lava` (new) | `≈≈` | `#5a1a08` | `#f08a4a` |

A lava tile's `bg` is the molten glow and its `fg` the crust, so the terminal's `≈≈` reads as crust on fire.

### Two ways the client learns a cell is liquid: a flag for the drawing, a field for the marks

- **The flags** WATER (512) and LAVA (1024) come from LIQUID_META in `draw.py` on a *bare* liquid cell: no content
  (fighter, body, object, path mark, marker), no stair, not seen from a level above, its tile's own look. The client
  draws such a cell's loop in the place of its glyph, over the cell's own background. So the light, the unlit
  dimming, the fog's mix, the selection and the overlay (a move's range) all stay on the water: they're in the
  background the server sent. A cell with something on it keeps today's look (an object's glyph on the tile's
  background, a fighter's label); no ripple goes under a label.
- **The node's `liquid`** (`{"water": [[c, r], …], "lava": […]}`, the window's liquid cells and one cell round, as
  `ground` is) lists every liquid cell whatever is on it: the marks must be cut and treated there even under a body.
  It comes from `layers.ground_layers()` (the tile of each cell, as map_text() picks it).

### The loop: a tile of cells that repeats, made once off the main thread

The prototype rastered every liquid cell of its map for every frame: 0.35 s for 30 water cells, so a lake would
freeze the tab. Instead each kind's loop is a square of LOOP_CELLS (8) cells whose noise wraps at its edges (a value
noise whose lattice repeats every 8 / scale lattice units, its scales chosen so that's a whole number, octaves at x2
and x4); a cell draws the loop's cell (col mod 8, row mod 8). The time loop is the prototype's cross-fade (the field
at t and at t - 1 mixed, its contrast made up), so the noise may drift any distance a loop.

- **Frames:** 24 over 3 s (LIQUID_FRAMES, LIQUID_LOOP_MS), rastered at half the samples (4 x 8 a character) and turned
  into characters by `mosaicOfImage(half)`.
- **Off the thread:** the raster runs in a Web Worker (`liquid.worker.ts`, imported `?worker&inline` so the committed
  bundle stays one file), about 0.5 s per kind on first use, cached per kind for the tab's life; a cell shows its
  glyph as today until its loop has arrived. Where no Worker exists (the vitest run), the loop is made synchronously.
- **Colour from the cell:** the loop holds each character's mark and a tone (0 to 1, four steps), not a colour, so one
  loop serves every tileset and every lit or fogged cell. The ink is the cell's own colours:
  - water: the ripple ink is the cell's background mixed toward its foreground by RIPPLE (0.2), and toward white by
    the crest's tone (up to 0.46 of the way); the foam is the foreground mixed toward white by 0.8;
  - lava: the crust is the cell's foreground, mixed toward its background by 0.35 near a crack (the crack's tone);
    a bubble is the background mixed toward white by 0.6.
  The inks are quantized (24 levels a channel, as the prototype did) so the batches stay few on a lit map.
- **The shore** depends on each cell's neighbours, not on the loop's tile: the worker also makes foam strips, one per
  side and corner (8), each looping and wrapping along its edge. A water cell draws the strips of its sides and
  corners that border no water (the flags of its neighbours, or the node's edge).
- **Bubbles** are in the lava loop's tile (one possible bubble a cell at a 0.35 chance, the user's "less frequent").

### The paint: paths built once per frame, blitted after

A step of the liquid clock fills, per frame, one path per (ink, alpha) holding that frame's characters on every
flagged cell (drawInked()'s geometry, on each cell's own rounded edges). The paths are built lazily the first time a
frame is shown and kept until the node's flagged cells, their colours or the cell size change; after one pass of the
loop a step is a few fills. In the paint passes the loop takes the FLOOR glyph's place: background, the liquid's
characters, the marks' slice, any other glyph, the light.

### The clock: its own, slow, and only the liquid cells

`kit/Map.svelte` runs a liquid clock while the node has flagged cells: a step when the loop's frame index changes
(every 125 ms), repainting the flagged cells' boxes only (paintBoxes()), so a step costs the cells' own passes. It
skips while the tab is hidden and never reads `prefers-reduced-motion` (the user wants it moving, as with the fog). It
is apart from the young marks' clock (80 ms), which can run with it: the two only paint their own boxes.

A `play`'s frames write their cells into the node first (keepCells()), so a step painted between two frames shows
the motion's cells, never the ones before.

### Marks meet liquids in Ground

- **Cut:** Ground.compose() takes `liquid` with `raised`: a run's under-image is cut on both, and its over-image (a
  burst's glow and sparks, a pool's sheen) on the liquid cells. No stain ever settles on liquid, so a mark scrolled
  to later, a reload or a replay shows the liquid clean.
- **Treatments** (the prototype's `marks.ts`): a mark that arrives (fresh, never drawn) and whose shape's box (its
  cells grown by REACH) holds liquid cells gets one per liquid kind it touches:

  | layer | water | lava |
  |---|---|---|
  | blood | cloud, 7 s | sizzle 1.6 s + steam 1.2 s |
  | soot | steam, 2 s | none |

  Each is made from the part of its shape that fell on that liquid: the shape drawn at its landing age (1.2 s for
  blood, 0.35 s for soot), kept on those cells, read back once at a quarter of the samples (16 x 16 a cell). Then
  every young step works on that array, not on a canvas (a read back every step cost about 3 ms an effect): moved and
  grown (bilinear), its alpha box-blurred, kept on the liquid's cells (not steam: it rises over the bank), tinted,
  doubled to the half samples and turned into characters. The cloud's ink goes toward `#8a2a30`, steam is
  `#dfe9f2` over water and `#d8d0c8` over lava, the sizzle goes from `#ffd27a` to `#1a0a05`. Under a half of ink
  they are braille, drawn at 1.8 times their level (DOTS), so a cloud reads on dark water.
- **Reads spread:** at most four shapes are read back a step; the rest wait for the next. A turn with many marks
  doesn't stall a frame (each read is about 1.4 ms).
- The treatments are drawn with the run's under-image (so in the marks' slice, over the loop, under the glyphs). They
  live under YOUNG_S (10 s), so the young clock already runs for them.

### The terminal

`draw.ground_stains()` skips a cell whose tile is liquid (the tile_at the drawing already has), so the TUI, an old
client and a screenshot draw no tint or glyph of a mark there. The marks stay in the fight state, so replays and
the AI are unchanged.

## Risks / Trade-offs

- [A repeat every 8 cells shows on a big lake] → the noise is irregular inside the tile and the foam breaks the
  edges; LOOP_CELLS is one constant to raise (its cost is per tile, in the worker).
- [Many inks on a lit or fogged map] → quantized inks; the paths are per frame for the whole window, built once.
- [An inline worker grows the bundle a little and needs `blob:` workers] → the page is served by our own server; a
  failed Worker falls back to the synchronous build.
- [The loop isn't there for the first half second] → the cells show their glyph, as today, then start moving.
- [Treatments derive from the shapes' drawing, which may change] → they take whatever `under()` draws; the tests check
  where they are, not their pixels.
- [A body on water shows no ripples under it] → accepted: a cell with content keeps its look; the marks still respect
  the liquid there.

## Migration Plan

The tile key is optional: other tilesets load as they are, and their water stays still until it says `liquid`. The
two maps switch `fire` to `lava` in their legend; an old tileset without `lava` draws those cells as its default
tile (a lint warning, as for any missing tile).

## What changed in practice

- **The ripple's crest.** "Toward white by the crest's tone (up to 0.46 of the way)" taken on the mixed ink would make a
  crest far brighter than the picked look (about `#7f99a6` against the prototype's `#1f3c54`). As in the prototype, the
  crest lifts the *foreground* toward white by up to 0.46, and the result is mixed RIPPLE of the way from the
  background.
- **Inks quantized to 24 levels a channel** literally (a step of 255 / 23): the prototype's step of 24 was 11 levels.
- **The liquid step needs no compose.** A step fills the liquid image and repaints the flagged cells with the marks'
  images as they are; a young step's compose paints the same frame's liquid anyway.
- **One script.** A dynamic `?worker&inline` import made a second chunk, so the build sets `inlineDynamicImports`.
- **A corner's foam** is drawn only where both of its sides are water; otherwise the sides' strips already cover it.

## Open Questions

(none)
