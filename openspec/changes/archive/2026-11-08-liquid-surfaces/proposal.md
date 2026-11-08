## Why

In the browser, water and lava are still a still tile (`≈≈`, `^^`) while the blood, the soot and the flames around
them are animated mosaics of characters: the liquids look like painted floor. And every ground mark is drawn as if
it fell on solid land, so a pool of blood sits on a river and a scorch blackens a lava fissure. The user tried a
looping mosaic of both liquids and liquid versions of the marks on a prototype (`prototype/` in this change; run it
with `web/client/node_modules/.bin/vite --config openspec/changes/liquid-surfaces/prototype/vite.config.mjs`, stills
in `prototype/shots/`) and picked one look for each.

## What Changes

- A tileset's tile can say it is a liquid: `"liquid": "water"` or `"liquid": "lava"`. The shipped `dark` and
  `light` tilesets mark `water` and gain a `lava` tile; the maps whose molten cells use `fire` (Dragon's Lair's
  lava fissure, Foundry Floor's slag channel) use `lava`. Burning oil stays `fire`.
- In a layers session, a bare liquid cell (its tile's own look, nothing on it) carries a new flag (WATER 512 or
  LAVA 1024), and the map node carries `liquid`, the window's liquid cells of each kind.
- The client draws a flagged cell as a looping mosaic over its own background, in its own ink, instead of its glyph:
  - **water:** braille ripple lines drifting (the user's "A · crests", ripple colour 0.2 of the way from the
    background), with faint foam dots along the banks;
  - **lava:** a dark crust split by bright cracks drifting slowly (the user's "A · crust"), with a bubble swelling
    and popping on some cells;
  - a loop of 24 frames over 3 seconds (8 steps a second), 4 x 8 samples a character, made once per liquid and
    tileset, off the main thread, as a tile of cells that repeats over the map, so its cost doesn't grow with the
    map; a step only fills the liquid cells' ink.
- Ground marks never settle on a liquid cell: a stain's layer is cut away there, as on a raised cell, and so is its
  glow and sparks. A fresh mark whose shape falls on a liquid gets a short liquid treatment made from that part of
  its shape instead:
  - blood on water: a cloud that spreads, softens into braille, drifts and fades out in 7 seconds;
  - soot on water: steam rising and thinning over 2 seconds;
  - blood on lava: a white-hot flare that crusts dark and shrinks, with a puff of steam, in 1.6 seconds;
  - soot on lava: nothing.
- The terminal (TUI, old clients) draws no mark's tint or glyph on a liquid cell.
- The liquids animate whatever `prefers-reduced-motion` says, and pause while the tab is hidden.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: the ground layers' fields and flags ("The client draws ground layers"), the marks cut and treated
  on liquids ("Marks drawn as shapes in the browser"), and a new requirement for the liquids' own drawing.
- `map-effects`: marks aren't drawn on liquid cells in the terminal ("Marks drawn on the map").
- `data-validation`: a tile's optional `liquid` ("Tileset records").

## Impact

- `src/fights/engine/schema.py` (`Tile.liquid`), `src/fights/present/map/draw.py` (the liquid meta, no stains on
  liquid), `src/fights/web/spans.py` (the flags), `src/fights/present/map/layers.py` (`liquid`), the kit `Map` node.
- `web/client/src/`: a new liquid module (the loop, its worker, the paint), `grid.ts` (the flagged cells),
  `ground.ts` (cut on liquid, the treatments), `kit/Map.svelte` (the liquid clock); the client bundle rebuilt.
- `data/settings/base/tiles/` (dark, light), the two maps' legends; the skill's references don't mirror tiles.
- Tests: Python (schema, draw, spans, layers) and `web/client/test/` (liquid, ground).
- `docs/manual/maps.md` (tiles and tilesets), `docs/manual/map.md` (marks on the ground), `docs/dev/web.md`.
