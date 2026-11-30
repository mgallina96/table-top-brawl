## Why

With the gore flag on, a hurt fighter's label gets stained, but always in dark red and only when drawn as two
letters: a war colossus leaking oil, a skeleton or an icon-drawn beast never looks hurt. And the blood a blow throws
stops at a partial cover (sandbags, a crate) without marking it, so the cover a fight was fought around looks
untouched afterwards.

## What Changes

- A fighter's stain takes the look of their material (`gore`: blood, ichor, oil, bone, ash) and their own `blood`
  colour, instead of always dark red; the wire carries both for the living and the lying.
- Fighters drawn as an icon get the same stain over the icon's shape, by the same HP share as a label.
- A spray that reaches a partial-cover cell (a cell with `cover`) leaves a `stain` mark there, in the blood's colour
  and material; the client stains the cover's glyph with it, more for more stains, and the stain ages like blood on
  the floor. A wall (no `cover`) keeps today's drops along its edge.
- With the gore flag off, nothing changes.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `gore-effects`: bloodied labels in the material's look and on icons; stained covers in the browser.
- `map-effects`: the `stain` mark a spray leaves on a partial-cover cell.

## Impact

- `src/fights/engine/marks.py` (the `stain` kind, from a spray reaching a cover cell), the wire's living/lying
  entries (`src/fights/web/` and the presenters that build the map node).
- `web/client/src/bloodied.ts`, `gore.ts`, the icon drawing, the cover glyph drawing (`kit/Map.svelte`, `mosaic.ts`
  as they stand); the committed client bundle rebuilt.
- `docs/manual/map.md` (stains), the generated references if a mark kind is listed there.
