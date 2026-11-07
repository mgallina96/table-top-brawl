## Context

`web/client/src/ground.ts` builds a seeded `Shape` per mark (an area's scorch is one shape over its cells), and
`Ground.compose()` draws each run of one layer (blood, soot) into a scratch canvas at the map's cell size, cuts it
away on `raised`, and lays it on the under-image at `mark_style.opacity` (blood × 0.92); the glow, the sparks and the
sheen go on the over-image, which MapCanvas adds (`lighter`). `fire.ts`'s FireLayer draws a cached soft sprite,
stretched per tongue and added, clipped to the effect's cells, on its own canvas (`mix-blend-mode: screen`).

`icons.ts` (glyph-icons) has the mosaic's grid (`ACROSS` 8 characters a cell, `DOWN` 4 lines, `SW` x `SH` = 8 x 16
samples a character), its `Mark` (quadrant blocks at a `level`, or 2 x 4 braille dots) and `drawMarks()`. Its
`markOf()` reads a white silhouette (coverage over a half is "on"), which suits a figure's hard edge but turns a soft
stain into solid blocks: the prototype's first try showed it.

The prototype is `prototype/` (a Vite page over the client's own sources; `chosen-mid-fire.png` and
`chosen-after.png` are the user's pick at zoom 3, left smooth, right mosaic). Its `pick()` and `mosaicOfImage()` are
the reference; their numbers are below.

## Goals / Non-Goals

**Goals:** blood, scorch, singe, the over-image and the flames drawn as the user's pick; nothing else about the marks
or the flames changes (shapes, seeds, arrivals, drying, opacity, raised cells, the fog's glows, timing).

**Non-Goals:** the terminal; the server or the wire; the prototype's other options (braille only, dithered braille,
the smooth bursts' glow) as settings; new shapes.

## Decisions

### A colour image's mosaic: a module of its own

A new `web/client/src/mosaic.ts` turns an RGBA image whose size is a whole number of characters (cells x
`ACROSS*SW` by cells x `DOWN*SH`) into marks, each with an ink: the alpha is the coverage, and each character's ink is
the alpha-weighted mean colour of its samples (getImageData gives unpremultiplied colours). It imports the grid and
`Mark` from `icons.ts` and draws with `drawMarks()` (the ink at tone 1). The figures' `markOf()` is left alone: its
input and its thresholds are a silhouette's.

The picker (the prototype's `pick()`), per character, from its four quadrants' mean alpha `q`:

| case | mark |
|---|---|
| every `q` < FAINT (0.07) | nothing |
| every `q` > SOLID (0.5) | full block at `level(mean q)` |
| every `q` > 0.62 or < FAINT, one over | quadrant block of those over, at `level(their mean)` |
| otherwise | braille: a dot where its box (4 x 4 samples) has mean alpha > DOT (0.2), the dots at `level(their mean)`; none on: nothing |

`level(a)`: 1 over 0.8, 0.75 over 0.55, 0.5 over 0.3, else 0.25 (`█ ▓ ▒ ░`). A block takes its level as its alpha in
`drawMarks()`; braille dots take theirs as the context's alpha around the call (drawMarks() draws dots at full
alpha). Empty characters are skipped before the quadrant sums (a sparse sample scan), since most of a map is empty.

### The ground: shapes at raster resolution, a mosaic per run, cached

`Ground.compose()` keeps its order and its runs, but draws each run's shapes into a raster at `ACROSS*SW` x
`DOWN*SH` samples a cell (64 x 64), opacity 1, cuts `raised` there, reads it back, and draws the run's marks on the
under-image at the layer's opacity, per cell on the cell's own rounded edges (`rect(col, row)`, as
`paintFigureCell()` does: no seam where the map's rounded cells and the fractional grid differ). The over-image is
the same with the over-shapes, drawn `lighter`.

The raster resolution doesn't depend on the zoom: the mosaic is the same characters at every zoom, only their size
changes, so the cache survives a zoom.

Cost: a whole window at 64 samples a cell is millions of samples. So:
- a run's raster covers only its cells' bounding box grown by REACH (2 cells: a spray's drops fly 1.7 cells and more,
  a burst's streaks past its radius), clipped to the node's grid;
- a run whose marks are all settled (older than the longest arrival: YOUNG_S) keeps its marks in a cache keyed by
  its marks' keys, its box and the raised cells in it, and is not rastered again; a young run is rastered every
  display frame, as it is repainted today. The cache is dropped past a size, like `mosaicOf()`'s.

### The flames: mosaic over a soft glow

FireLayer draws its tongues as today, but into a raster of the burning effects' cells' bounding box at 64 x 64 a
cell (clipped to the cells there), then onto its canvas: first that raster scaled to the canvas at 35% alpha,
blurred by 0.15 of a cell (the soft glow, `filter: blur()`; where `filter` isn't supported the scaled raster alone),
then its mosaic added (`lighter`). The blend with the map (`screen`), the timing, the spread, `glows()` for the fog
and the clearing stay. Every frame is rastered (the flames move); a burn is under a second and covers an area's
cells only.

## Risks / Trade-offs

- [Frame cost of a big young run or a big fire] → only the box is rastered and the empty characters are skipped;
  the prototype re-mosaiced a 14 x 8 map every frame without a visible stall. If a stall shows in play, the raster
  can drop to 4 x 8 samples a character for young runs.
- [Small at zoom 1] → a character is about 2 x 4 pixels there, so the mosaic reads as a fine dither; the user judged
  it at zooms 1.5 to 3. Accepted.
- [Pixel tests of the smooth shapes] → the existing scenarios still hold for the mosaic (identical twice, clear on
  the raised cell, darker with the scorch on top, the wedge), but their pixels move: they read the mosaic's cells
  now.

## What changed in practice

- **Clusters, not one box a run.** A run (consecutive marks of one layer) can be spread over the whole window (a drip
  in one corner, a pool in the other), and its box would be most of the map, rastered every frame while one of its
  marks is young. So a run is rastered by its clusters: its shapes whose boxes (cells grown by REACH, clipped to the
  canvas's cells) overlap. Disjoint clusters cover disjoint cells, so the result is the run's; the cache is per cluster.
- **The opacity on blocks.** As in the prototype the user picked, drawMarks() sets a block's alpha to its shade, so
  the layer's `mark_style.opacity` scales the braille dots only and the blocks are drawn at their shade (the darker,
  more solid look of `chosen-after.png`); blood's × 0.92 is applied to the raster's alpha, as the prototype's compose
  did.
- **The flames' glow is clipped to the cells** with the mosaic ("Only the area"): the prototype let the blur spill a
  little past them.
