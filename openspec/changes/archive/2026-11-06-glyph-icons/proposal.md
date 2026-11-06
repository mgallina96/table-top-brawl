## Why

The creature icons (creature-icons) draw a big creature as a smooth vector silhouette over its footprint. It works, but
it doesn't look like the rest of the map, which is text. The user picked a terminal-looking alternative on a
prototype (`prototype.html` in this change, the "Blocks with braille details" row at 8 characters per cell, wings and
weapons in dots, shading and rim on): the body in block characters (`█ ▓ ▒ ░` and the quadrants), thin parts and the
wings and weapons in braille dots. And since a figure stands for the fighter's label, it should behave as one: sit on
the line's baseline, take the underline, invert when its fighter acts, flash on hits and crits, show the bleeding
background, like every other label.

## What Changes

- The client draws a figure as a mosaic of terminal characters instead of the vector shapes: 8 characters across a
  cell and 4 lines down it (the map's characters, a quarter the size), each a block or shade block drawn as
  rectangles, a quadrant block on a clean edge, or a braille cell (2 × 4 dots) on a thin part, a ragged edge or a
  shape marked `dots`. Shading and the paths' rim as on the prototype.
- The figure is a glyph: at full size over the footprint, it stands on the bottom row's baseline as a letter does,
  by its icon's own baseline (`data-baseline`, the bottom of its feet; parts below it hang into the descender band),
  and when its label would be underlined (a fighter the AI plays) the footprint's bottom row is underlined there.
- The footprint's cells get the look the fighter's label cell gets: its ink and background, reversed for the actor
  (lit background, dark figure), the hit and crit flashes, the bleeding / burning / poisoned / held background, the
  HP fade, dimmed when down, the dead body's grey. The figure is drawn in each cell's ink over its background. This
  replaces the actor's 25% tint.
- The icon format gains one optional class token: a shape's class may be followed by `dots` (`class="body dots"`):
  the mosaic draws what that shape covers in braille dots. The shipped dragon's wings, the cyclops's club and the
  siege mech's missile pod get it.
- The terminal is unchanged: it shows the label and `▒` as before.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `creature-icons`: the icon file format (`dots`), the shipped icons' marks.
- `web-mapview`: how the browser draws a figure (the mosaic, the baseline, the underline) and the footprint cells'
  look (the label's).

## Impact

- `src/fights/engine/icons.py` (the class token, the wire shape), `data/settings/base/icons/*.svg`.
- `src/fights/present/map/draw.py` (the footprint cells' style), `src/fights/present/map/layers.py`.
- `web/client/src/icons.ts` (the mosaic), `grid.ts`; the client bundle rebuilt.
- `docs/manual/` (the settings page's "Icons" section), `docs/dev/web.md`.
