## Context

`web/client/src/bloodied.ts` stains a label's glyph bitmap (`source-atop`) in two fixed dark reds by the HP share
in the 4th element of a `living` entry; icons are skipped. Marks (`src/fights/engine/marks.py`) record what the
rules leave on the ground (drip, blood, spray, pool, the gore kinds), carrying a fighter's `blood` colour and `gore`
material; the client draws a material's look (gore-effects "Materials drawn in the browser"). A spray's drops stop
at a raised cell's edge (gore-effects "Blood against the wall"). Partial cover is a legend entry's `cover` (the
grid's `cover_cells`).

## Goals / Non-Goals

**Goals:** stains in each material's look and colour; stains on icons; a persistent stain on partial-cover glyphs.

**Non-Goals:** stains in the terminal map (the browser only, as the other gore effects); stains on walls without
`cover`; washing stains off; stains on objects lying on the ground.

## Decisions

**The material on the wire.** The `living` and `lying` entries gain the fighter's material and colour (one compact
element, e.g. `"oil:#1a4fd0"`, absent for plain blood in the tileset's colour) so the client needs no other lookup.
Alternative: a separate fighters table on the map node — rejected, the entries are already per fighter and
per-frame cheap.

**One stain painter.** `stainGlyph()` takes a palette from the material: blood → the colour (default today's two
dark reds), ichor → its green with darker clots, oil → its colour, near-black, glossy runs; bone → pale chips
instead of runs, no liquid; ash → grey smudges. The same painter stains a label bitmap, an icon bitmap and a cover
glyph bitmap (`source-atop` keeps it on the shape). The stain level of a cover comes from its stain marks' count
(1 → light, 3+ → full), capped like a label's STEPS.

**The stain mark.** When the engine adds a `spray` (or `lumps`) mark whose cell ahead along its `dir` is a
partial-cover cell, it also adds a `stain` mark on that cover cell, carrying `blood` and `gore` like the spray and
the round (marks stack, stacking-marks). It ages like a `blood` mark (darker, then dry) and is never drawn on the
floor: only as the cover glyph's stain. A spray on the cover cell itself (a fighter standing behind low cover) also
stains it.

## Risks / Trade-offs

- [Glyph cache growth: one stained bitmap per (glyph, level, material)] → levels stay at STEPS, materials are few.
- [A cover cell that also blocks (sandbags) is a raised cell for the spray] → the drops still stop at its edge; the
  stain mark is added regardless, so both show.

## Migration Plan

None: old fight states have no `stain` marks; entries without the material read as blood.

## Open Questions

None.

## What changed in practice

- **The wire's look** is `"<material>:<colour>"` with either part possibly empty (`"bone:"`, `"blood:#22aa22"`), the
  5th element of a `living` or `lying` entry, absent for plain blood with no colour (`layers.stain_look()`).
- **One stain, on the cover cell itself or the one ahead:** the spray's own cell is checked first, then the cell ahead
  along its `dir`; the first with `cover` gets the `stain`.
- **A `stain` may lie on a blocking cell** (sandbags block): `_Marks.add()` lets only this kind through there.
- **Ageing on a glyph is by rounds only:** the cover glyph is a cached bitmap, so it takes the settled colour mixed
  toward AGED by the newest stain's `ageOf()`, in quarters; the seconds-long fresh-to-dried drying of a floor mark is
  not replayed on it.
- **Figures** get their stain as a separate image (the icon's marks as a mask, `destination-in`), sliced per cell
  after the figure's parts, since the cells draw the mosaic straight on the map canvas. icons.ts takes the stain as a
  function, avoiding an import cycle (bloodied → ground → gpu → icons).
- **Block-character cover glyphs** (drawn as rectangles, not a font bitmap) are not stained; the tilesets' cover
  glyphs are font characters.
