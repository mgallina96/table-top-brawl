## Context

The browser draws deep liquids itself: a tile with `liquid` (`water`, `lava`; `schema.py`'s tile model, display
only) is sent to a layers client as a node field `liquid` (`layers.liquid_cells()`: the window's cells and SPILL
round it, by liquid) and as a WATER or LAVA flag on bare cells (`draw._cell_look()`, `spans.py`), and `liquid.ts`
loops a mosaic there; `Ground.setLiquid()` cuts every mark on those cells and gives a fresh one a short treatment
that fades (a cloud, steam, a sizzle).

Shallow wet floors have no such path. Twelve shipped maps use the tilesets' `puddle` tile (`"~ "` and a blue `fg`,
no `bg`), for rain puddles, meltwater, bathwater, and for oil slicks too (the grocery store's spill, "an oil slick",
"a slick of oil"). The prototype (`prototype/`: `field.ts` the puddle's shape, `main.ts` the film, `stains.ts` the
treatments, all on the client's own `mosaic.ts` and `ground.ts`) compared four looks and five treatments; the user
chose look A (the still film) with the defaults: mosaic characters, a ragged edge, a medium film, oil as a faint
rainbow sheen, blood blooming in water and beading on oil. A puddle is a still surface: nothing loops.

## Goals / Non-Goals

**Goals:**
- A wet cell reads as a shallow puddle over the floor it lies on, and adjacent wet cells as one puddle with an
  organic edge.
- Water and oil look different, and a stain on each behaves as that liquid would (spreads and dilutes; won't mix).
- Still: no clock, no repaint after the stains settle; the cost is paid once per window.
- The same marks look the same however they reach the screen (live, reload, pan, replay).

**Non-Goals:**
- Any rule change: `wet` is display only, as `liquid` is (a puddle's slip and `wet` condition stay the map's
  `effects`). Scorch fizzling on water or flaring on oil is not part of this.
- The terminal: it keeps the `~` glyph. The ascii tileset gets no `wet` tile.
- Highlights (glints, a lamp's reflection, the prototype's looks B to D) and a moving oil sheen.
- Reflections through the light pass (web-dynamic-lighting): the film is drawn with the marks and lit as they are.

## Decisions

**A tile field `wet`, beside `liquid`, not a new `liquid` value.** `liquid` means deep: marks are cut and dissolve,
the loop replaces the glyph, pools by it feed clouds (gore-effects). A puddle keeps its floor and its stains, so it
is a separate, optional field `wet: "water" | "oil"` on the tile model (`Literal`, display only), mutually exclusive
with `liquid` (a tile with both is rejected). Alternative: `liquid: "puddle"` overloads every reader of `liquid`.

**Oil gets its own tile, `oil_spill`.** The tilesets' `puddle` becomes `"wet": "water"`; `oil_spill` is
`{"glyph": "~ ", "fg": <amber>, "wet": "oil"}` in the light (`#8a6a20`) and dark (`#c09040`) tilesets. The maps whose
`puddle` cell is oil by its name (the grocery store's `s`, the slicks named "oil") switch to it. A legend entry naming
its own look stays the map's business; no rule reads the tile.

**The floor under a wet cell is named by its legend entry.** Puddles lie on tiled floor, asphalt, gravel, planks.
A wet legend entry MAY say what it lies on: `under`, a tile name (absent: the tileset's `floor`). For a layers client
(`map_text(floor_flag=)`), a wet cell is drawn with that tile's look: its background, checker and variant glyph as on
any cell of that tile, and the FLOOR flag when bare, so the client's marks pass treats it as floor. The `~` glyph is
gone for that client; the film says it is wet. Every cell of an entry gets the same floor, so a puddle never changes
surface from cell to cell; a puddle that lies across two floors is two entries, one per floor (the grocery store's
meltwater: `~` outside the freezer `"under": "floor"`, a new entry in the freezer `"under": "court_floor"`).
Alternative rejected: the most common floor among a cell's neighbours: a puddle across two floor areas would show a
different surface cell by cell, decided by what happens to be next to it. `under` is checked as `tile` is: a name the
tileset lacks is a lint warning (the fallback is drawn), and `under` on an entry whose tile has no `wet`, or naming a
tile that is wet, a liquid or blocks, is a lint warning too.

**The wet cells travel as a node field `wet`,** `{water: cells, oil: cells}` in the node's cells, the window and SPILL
round it, made by `layers.wet_cells()` as `liquid_cells()` is (same tile lookup, same shift), cached with the layers.
No flag: the film is not confined to its cells (its ragged edge crosses into the next cell by up to a third), so the
client works from the field.

**The puddle's shape is a field, not cells** (the prototype's `field.ts`). For each liquid, the cells' occupancy is
interpolated between cell centres with the quintic fade, plus `(fbm(x * 1.3, y * 1.3, seed) - 0.5) * 0.55`
(three octaves, a seed per liquid); the edge is where it crosses 0.5, softened over 0.46 to 0.54. Two wet cells side
by side make one puddle; a lone one a round drop. Seeded by liquid and position only, so a puddle has the same edge
in every window and on every load. Where both liquids are near, the stronger field wins.

**The film is one still mosaic, made once per window.** `wet.ts` rasters the wet cells' box (one cell round them) at
the mosaic's half samples (32 a cell) and turns it into characters with `mosaicOfImage(..., half = true)`:
- alpha `m * (0.6 + 0.4 * depth) + 0.35 * rim * m`, with `depth = smoothstep(0.5, 0.95, f)` and the wet rim
  `rim = 1 - smoothstep(0.5, 0.6, f)` (oil: `0.5 + 0.4 * depth`, rim 0.3);
- water's ink from its tile's `fg`, its rim darker (mixed 0.4 toward black) and its middle the `fg` itself; oil's a
  dark amber from its tile's `fg` (the rim that, the middle mixed 0.6 toward black), with the thin-film colours
  (magenta `#b0408a`, gold `#c8a030`, green `#40a060`, blue `#3060b8`) mixed in by `0.3 * depth` along still bands
  (`fbm(x * 0.32, y * 0.32, 53, 2)`), never moving.
The characters are drawn on the marks' under-image, over the stains, composited at FILM = 0.32: the floor's glyphs
and its checker show through, and a stain on a puddle reads as under the water. Cached by the wet field, the window
and the tileset's colours; nothing redraws it until those change. Alternative: the prototype's smooth drawing (no
characters): rejected for the marks' mosaic look, which the film shares.

**Stains on a puddle are treated in `Ground`, and the treatment settles.** A shape (shapes()) whose box reaches a
wet sample is cut from the under-image along the film's soft mask (not the cells: the cut follows the ragged edge),
and its part on the puddle is drawn again from the shape (`shape.under()`), read back at quarter samples, treated,
masked by the puddle, tinted and turned into mosaic characters at half samples:
- **bloom** (water), 3 s: grows about its cells' centre to `1 + 0.8 * g` (`g = 1 - (1 - k)²`), a box blur of
  `(0.03 + 0.18 * g)` of a cell, tinted toward the diluted ink by `0.7 * smoothstep(0, 0.5, k)`, its alpha
  `1 - 0.45 * smoothstep(0, 1, k)`; diluted blood `#a8404a` (dark) / `#d0606a` (light), soot `#4a4e52` / `#8a8e92`;
- **bead** (oil), 0.7 s: shrinks to `1 - 0.12 * k`, its alpha pulled into drops where
  `vnoise(x * 4.5, y * 4.5, 41)` passes 0.52 to 0.64 (`v * (1 - b) + b * min(1, 3v) * drop`, `b = smoothstep(0, 0.6,
  k)`), tinted by `0.35 * k` toward `#4a0a0a` / `#5a0a0a` (soot `#1a1814` / `#2a2620`).
While young, a step every YOUNG_FRAME_MS, as a young cluster; at the end of its life the treated characters join the
settled cluster's cache (CACHE_MAX, keyed as the cluster is) and are baked into the floor image as any settled mark.
A mark that was there at the node's first draw, or that arrives off its youth, is drawn at `k = 1` at once. The
treatment's noise is seeded by the mark's seed, never by the clock, so a reload draws the same drops. The deep-liquid
treatments (clouds, steam, sizzles) are untouched and never apply to a wet cell.

**Order on the canvas:** the cells' backgrounds, the marks' under-image (the stains, cut; the treated parts; the film
over them), the glyphs, the over-images. The light pass lights it all as it lights the marks.

## Risks / Trade-offs

- [The film's raster costs ~20 ms for the grocery store's puddles (100k half samples)] → once per window and tileset,
  cached; only the treated stains step while young.
- [A map's wet entry without `under` on a floor that isn't the tileset's `floor` shows the wrong floor] → the shipped
  maps all name theirs; a map author sees the fallback at once in the browser, and the editor's legend form offers
  `under` beside `tile`.
- [A ragged edge spills a third of a cell onto the dry neighbour] → by design (it doesn't read as squares); the rules
  are the cells', and the hover tooltip still names the cell's own entry.
- [Treated characters in the cluster caches grow the caches] → they live under CACHE_MAX as any cluster's do.
- [A mark already in the floor image when the wet field arrives (an old fight opened by a new client)] → the field
  is known at the first draw, before any mark is baked: it is drawn treated at `k = 1`.

## Migration Plan

Data only gains fields; a client without ground layers (an old one, the terminal) gets no `wet` field and keeps the
`~` glyph. No save migrates. Rollback: drop the field from the tilesets.

## Open Questions

None: the user picked the look and the treatments on the prototype.

## What changed in practice

- **The `wet` field carries more than the cells** (task 3.2): `{water, oil, fg, shift, light}`. `fg` is the first wet
  tile of each liquid's colour (the film's ink). `shift` is the node's cells' shift from the map's: the node's cells
  move with a pan, so the ragged edge and the oil's bands are seeded by the map's cells (node less `shift`) to keep
  "the same edge in every window"; the clusters' cache keys use the map's cells too. `light` says whether the
  tileset's floor is light (its background's luminance over a half, `layers.light_floor()`): the client had no way to
  tell the light tileset's diluted inks from the dark one's (both send the same `mark_style`).
- **`under` reaches the grid.** `R.cell_kind()` dropped unknown legend keys, so it now copies `under` as it copies
  `tile`; the lint's "`under` naming a tile that blocks" is not checked (a tile never blocks; blocking is the entry's).
- **The film lies over the floor's glyph.** A cell paints its FLOOR glyph before the marks' under-image, so the film
  (in the under-image) is over the floor's dots at 0.32 and they show through it, as in the prototype; "under the
  cells' glyphs" holds for the other glyphs (labels, objects).
- **A shape settles only once its treatment has.** settledHead() waits for a shape's wet treatment (3 s, 0.7 s) as for
  its drying, so the baked floor always holds the treated part at `k = 1`; the treated parts are drawn after each
  list's clusters (bake and compose), on the canvas path even when the clusters use the GPU.
- **The grit is neither cut nor treated** (glass and debris lie under the water as they are); blood and soot are.
- **The beads' noise** is `vnoise` at the map's cells times 4.5, seeded by 41 plus the marks' seed (a hash of the
  shape's mark keys): never the clock, the same drops on every load.
- **Tests on test-owned data.** The server's grocery scenarios run on a copy of its layout in `tmp_path` with the
  fixture tileset, which has no `court_floor`: its freezer meltwater lies `under` sand there. The older scenario
  "Layers leave the marks out of the cells" compares the cells but the alley's puddle, now drawn as its floor.
