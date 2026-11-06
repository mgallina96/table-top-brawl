## Context

creature-icons (archived 2026-11-05) put `figures` (`[col, row, size, key, icon, colour]`) and `icons` (`{name:
[[class, tag, attrs], ...]}`) on a `layers` session's map node; the footprint's cells carry no label and keep their
background; the actor's footprint is tinted 25%; `web/client/src/icons.ts` draws the shapes (rim, body, shade, line,
cut) at 94% of the footprint, turned by the lying angle. A label's look comes from `draw._fighter_content()` (`bold
<side colour faded by HP>`, `dim` when not standing, `reverse` for the actor, `underline` for a fighter the AI plays)
and `_cell_look()` (markers such as `BLEED_BG`, flashes, the selection).

The prototype (`prototype.html`, the "Blocks with braille details" set) is the reference for the mosaic; its numbers
are below so the client can match it.

## Goals / Non-Goals

**Goals:** the mosaic look; a figure that behaves like its label (baseline, underline, reverse, flashes, markers,
fade, dim, dead grey); the `dots` mark.

**Non-Goals:** the terminal (unchanged); new icons; a density setting (it is 8 per cell); per-icon tuning beyond
`dots`.

## Decisions

### The footprint cells carry the label's look, the client draws the figure in it

`map_text()` gives every cell of a figured fighter's footprint the style the label cell would get (the label's
style from `_fighter_content()` plus what `_cell_look()` adds for that cell: marker, flash, selection), with blank
text and no LABEL flag. Where a look today applies only to the label's own cell (one cell of a big fighter), it is
spread to the whole footprint for figures. The client resolves `reverse` as it does for any cell. So each cell has an
ink, a background and flags, and the client paints the cell's background as usual and then the figure's slice in
that cell in the cell's ink. Every label effect then comes for free, now and later. The actor's 25% tint goes: the
reverse replaces it. `figures`' `colour` stays (the ink of an animation frame's walking figure, a body's grey), but
where a cell has an ink, the cell's ink wins.

Alternative: send the label's look on the figure entry and let the client redo flashes and markers. Rejected: it
duplicates `_cell_look()` in TypeScript.

### The mosaic

Built in the client from the icon's shapes, cached per icon and size (and the zoom's cell size):

- **Raster.** The shapes drawn in order into a grid of 8 × 16 samples per mosaic character: `body` white, `shade`
  black at 40%, `line` strokes black at 85% and 2.6 units wide, `cut` black. Alpha is the silhouette (S), grey × alpha
  the ink (I). A second raster, the dots mask (M): shapes marked `dots` white, the other `body` and `cut` shapes
  black, `shade` and `line` unmarked left out, in order (so a body drawn over a wing hides it).
- **Grid.** 8 characters across a cell, 4 lines down it; the figure's box is the footprint's width by
  `4 × (size − 1) + 3` lines (the last line of the bottom row, the descender band, is left out, so the figure ends at
  the bottom row's baseline within a pixel: the ascent is 0.76 of the line). The icon's 100 × 100 view box is fitted
  into the box keeping its aspect, bottom-aligned, centred across, snapped to whole characters.
- **A character's mark**, by its 2 × 2 quadrants' S and I:
  - M over the character > 0.35 → braille;
  - no quadrant with S > 0.5 → braille (thin parts);
  - all four S > 0.5 → by tone (I / S averaged): > 0.82 `█`, > 0.58 `▓` (drawn at 78%), > 0.35 `▒` (55%), else `░`
    (32%); tone < 0.15 → nothing (a cut: eyes, visors);
  - otherwise, when every quadrant's S is > 0.62 or < 0.38 → the quadrant block of the ones > 0.5; else braille.
  - Braille: 2 × 4 dots, a dot on when its box's mean I > 0.42, radius 0.36 of the smaller dot pitch.
- **Ink.** Blocks and dots in the cell's ink scaled by `0.5 + 0.5 × tone` (shading); shade blocks at their alpha.
- **Rim.** Before the ink, each block rectangle grown by 0.06 of a cell and each dot by 0.6 × that, in black at 60%,
  as one layer (the paths' rim, as now).

The prototype's `drawCreature()` and `SETS[0].mark()` are the reference implementation.

### Baseline and underline

The figure's box ends at the bottom row's baseline (above); the descender band of the bottom row shows the cells'
background. When the footprint cells carry UNDERLINE, only the bottom row draws it, at the position a glyph's
underline is drawn (`ascent + 1`, one pixel, `grid.ts`), across the footprint's width; the rows above draw none (the
figure covers them).

### Lying

As now: the figure's image (the mosaic as drawn) turns about the footprint's centre at the label's lying angle,
fitted inside the footprint. Turned, it is drawn in one ink: the footprint's top-left cell's.

### `dots` in the icon format

`class` is one of `body`, `shade`, `line`, `cut`, optionally followed by a space and `dots`. `icons.load()` returns
`(class, tag, attrs, dots)` with `dots` a bool; the wire shape gains the fourth element. Anything else in `class` is
an error as before.

## Risks / Trade-offs

- [The mosaic at small zooms is a few pixels a character] → it still reads as a silhouette with texture; it is what
  the user picked at 200% and 100%.
- [Reverse on a 3 × 3 footprint is a big lit square] → that is what an acting label is; the user asked for it.
- [Raster cost] → once per icon, size and zoom, cached.
