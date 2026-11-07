## Why

The creature figures (glyph-icons) are drawn as a mosaic of terminal characters, and they look like the rest of the
map: text. The ground marks (blood, scorch, singe) and the fiery areas' flames are still smooth canvas paint, and next
to the figures they look like they come from another game. The user tried a mosaic of the same marks and flames on a
prototype (`prototype/` in this change, run with `vite --config prototype/vite.config.mjs`) and picked one setting:
blocks with braille edges (not braille only, not dithered), the flames as a mosaic over a faint soft glow, the bursts'
glow and sparks as a mosaic too. They found it better than the smooth drawing, the flames included.

## What Changes

- The client draws the ground marks as a mosaic of characters, 8 across a cell and 4 lines down it, as a figure is:
  the same seeded shapes are drawn at the mosaic's raster resolution, then each character is a shade block (`█ ▓ ▒ ░`)
  where the ink is solid, a quadrant block on a clean edge, or braille dots on a ragged edge, a thin part or a faint
  one; each character in the mean colour of the ink under it. The over-image (a burst's glow, its sparks, the pools'
  sheen) is a mosaic the same way, added over the map as now.
- The flames of a fiery area are drawn the same way, every display frame while they burn, over a faint soft glow (the
  smooth flames at 35%, blurred): the spread, the direction, the clipping to the area's cells and the timing are
  unchanged.
- Everything else stays as it is: the shapes and their seeds, the arrivals and drying, the opacity, the raised cells,
  the fog and its glows, the server and the wire. The terminal is unchanged.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: how the browser draws the ground marks ("Marks drawn as shapes in the browser") and the flames
  ("Fiery areas burn across the map in the browser").

## Impact

- `web/client/src/`: a colour-image mosaic (new module, reusing `icons.ts`'s character grid and `drawMarks()`),
  `ground.ts` (compose through it), `fire.ts` (the flames through it, plus the soft glow); the client bundle rebuilt.
- `web/client/test/`: ground and fire tests.
- `docs/manual/map.md` (the browser paragraph), `docs/dev/web.md`.
- No server, wire or Python change.
