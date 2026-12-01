## Why

Deep water and lava are drawn in the browser as a looping mosaic (liquid-surfaces), but the shallow wet floors many
maps use (rain puddles, meltwater, oil slicks: the `puddle` tile) are still a `~` glyph on a bare cell, and a stain
that lands on one looks the same as on dry floor. The grocery store's centre is the plainest case: a meltwater puddle
next to a spill of cooking oil, both a scatter of `~`. The prototype (`prototype/`, look A with its defaults) settled
the look: a still, see-through film over the floor, and stains that bloom in water and bead on oil.

## What Changes

- A tile MAY say it is a shallow wet surface: `"wet": "water"` or `"wet": "oil"` (validated as `liquid` is). The base
  tilesets' `puddle` tile becomes `"wet": "water"`, and a new `oil_spill` tile (`"wet": "oil"`) joins the light and
  dark tilesets; the shipped maps' oil slicks and spills (the grocery store's, the others named "oil") use it.
- A wet legend entry MAY name the floor under it: `"under": "<tile>"` (absent: the tileset's `floor`). The shipped
  maps' puddles and spills name theirs (asphalt, gravel, planks, tiled floor); a puddle that lies on two floors is two
  entries (the grocery store's meltwater: one in the freezer on its frozen floor, one outside on the tiles).
- The server sends a layers client the map's wet cells by liquid (a node field `wet`, as `liquid` is) and draws a wet
  cell's glyph and background as that floor, so the floor shows through the film, the same on every cell of the
  entry. The terminal and an old client keep the `~` glyph.
- The client draws the wet cells as a **still film** in the marks' mosaic: one puddle over adjacent wet cells, a ragged
  edge that never reads as the cells' squares, stronger toward the middle with a darker wet rim, composited at a third
  of its strength so the floor's glyphs show. Water is tinted from its tile's colour; oil is a dark amber gloss with
  faint, still rainbow bands. Nothing moves: no loop, no clock.
- A stain whose shape falls on a wet surface is cut along the puddle's edge, and its part on the puddle is drawn
  treated, and stays: on water it **blooms** (spreads up to 1.8 times its size, softens, dilutes toward a pale red,
  kept inside the puddle, over 3 seconds); on oil it **beads** (it won't mix: it pulls into separate darker drops,
  over 0.7 seconds). A stain already there when the map is first drawn (a reload, a pan, the replay) shows its
  settled, treated form at once. Soot is treated alike in its own inks.
- The engine, the rules and the terminal are unchanged.

## Capabilities

### New Capabilities
- `wet-surfaces`: shallow wet floors in the browser: the wet cells sent to a layers client, the floor drawn under
  them, the still film, and stains treated where they land on it.

### Modified Capabilities
- `data-validation`: a tile's new optional `wet` field (`water` or `oil`), a legend entry's new optional `under`
  (the floor under a wet entry), and the shipped tilesets' `puddle` and `oil_spill` tiles.

## Impact

- Data: `data/settings/base/tiles/*.json` (the light and dark tilesets: `puddle` gains `wet`, a new `oil_spill`
  tile), the shipped maps with a `puddle` (each wet entry names its `under`; the oil slicks use `oil_spill`; the
  grocery store's meltwater split in two), the editor's tile form (`wet`, as `liquid` is) and legend form (`under`).
- Server: `src/fights/engine/schema.py` (the tile's `wet`, the legend entry's `under`), the map lint (`under`), `src/fights/present/map/layers.py`
  (`wet_cells()`, the node field), the cell drawing for a layers client (the floor under a wet cell),
  `src/fights/present/kit.py` and `src/fights/web/tree.py` (the field on the wire).
- Client: a new `web/client/src/wet.ts` (the film), `web/client/src/ground.ts` (the cut along the film's edge and
  the bloom and bead treatments, settled in its caches), `web/client/src/kit/Map.svelte` (wiring), the bundle.
- Docs: `docs/manual/map.md`, `docs/manual/maps.md` and `docs/manual/editor.md` (the field), `docs/dev/web.md`.
- Tests: the server field and the floor under a wet cell (`tests/test_web_mapview.py`), validation
  (`tests/test_tilesets.py` or its home), the client (`web/client/test/wet.test.ts`, `ground.test.ts`).
