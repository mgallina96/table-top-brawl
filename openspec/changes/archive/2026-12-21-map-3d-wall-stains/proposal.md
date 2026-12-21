## Why

The 3D view stands the walls, counters and tables up, but only the floor ever gets dirty: a crit against a wall sprays
blood that stops in a neat line at the wall's foot, a firebomb chars the floor up to a spotless wall, a fighter shoved
into the bricks leaves nothing. The flat map couldn't show a wall's face; the 3D view can, and a fight should mark
the room it happened in.

## What Changes

- **Blood on the walls (gore on).** Every drop of a spray that the floor already stops at a raised cell's edge
  (gore-effects, "At a wall") is also drawn on that cell's side facing it, at the same place along the edge, as a
  splash at about chest height, lower the farther it flew; the bigger drops run down a tall wall. Overkill lumps that
  land inside a raised cell splat on its side. The fighter's own blood colour and gore material, and the floor's ageing
  of blood by rounds, apply. Gore off: no blood on a wall, as no spray reaches one on the floor today.
- **Char, etch and scuffs (whatever the gore flag).** A side whose cell in front holds a scorch is sooted from its
  foot, higher near the fire's origin; an etch (dried acid) pits its foot, a live acid puddle films it; a fighter
  shoved or slid into a wall leaves a scrape on it.
- **A new mark, `scuff`.** The rules' marks gain `scuff`: made where a push or a slide is stopped by a blocking cell,
  on the end cell with `dir` toward the wall, kept in `fight.state` like every mark (so replay, undo and forks rebuild
  it). Nothing draws it on the floor: the Textual map and the flat web map ignore it; only the 3D view draws it, on
  the wall.
- **The tops of covers.** A partial cover's `stain` marks (blood on sandbags) are drawn on its top in 3D as the flat
  map stains its glyph.
- **Cheap.** The stains are painted on one stain texture read by the sides' own material: no draw call is added, and
  the texture is sent again only when a side's stains change.
- The flat map, the overview, the editor and the Textual map look exactly as before.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-map-3d`: ADDED requirements only: stained sides (where, kept, lit like the face, drawn cheaply), blood on the
  walls, char, etch and scuffs on the walls, stains on the covers' tops.
- `map-effects`: ADDED requirement "Scuffs at a wall": the new `scuff` mark, where the rules make it, on the wire,
  and drawn by neither flat map.

## Impact

- Engine: `engine/marks.py` (`scuff` in `KINDS` and `DIRECTED`, made by the stainer for a stopped `Pushed` or
  `Slid`). No rule reads it; the AI is unchanged.
- Host: nothing new on the wire beyond the `scuff` entries in `ground` (the existing 11-element entries, `dir` in
  `dx, dy`); `raised`, `spills`, `solids` and `ground` already carry everything else.
- Client: a new `web/client/src/map3d/stains.ts` (the placement: pure, no three.js) and the stain atlas's painting;
  `scene.ts` (the stain texture, a `suv` attribute on the sides, the shader's `STAINS` define, the floor canvas's
  cover stains); `gore.ts` (the edge a drop stops at, the lumps' landings, shared with the floor's drawing). The
  committed bundle is rebuilt.
- Tests: `tests/test_marks.py`, `tests/test_map_3d.py` (the wire), `web/client/test/stains.test.ts`,
  `tests/test_web_map_3d.py` (browser, skipped without WebGL2).
- Docs: the manual's `docs/manual/map.md` (the 3D section), `docs/dev/web.md` (the 3D view's notes).
