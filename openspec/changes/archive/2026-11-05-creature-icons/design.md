## Context

A big fighter (large 2×2, huge 3×3) is drawn by `map_text()` as their label on the top-left cell and `FOOT_GLYPH`
on the others (`_Cells.parts`); a medium or small one as their label. A `layers` web session draws the ground marks,
the paths and the lying labels itself on the map's canvas (`web-ground-layers`, `web-path-lines`,
`web-lying-labels`): the node carries `ground`, `living` (`[col, row, key]`), `lying` (`[col, row, key, side]`),
`paths` and `mark_style`; cells showing a label carry the LABEL flag (32); `Lying.angles()` gives each lying key's
angle, and `MapCanvas.drawLabel()` turns and fits a label in its cell. Settings are layered (`paths._in_chain()`:
a kind's folder is the first one along the setting's `extends` chain, as for `tiles`).

The prototype (`prototype.html`, the "new" design and the cyclops) fixed the look: the shapes, the classes, the
outline (the paths' rim) and the lying motion.

## Goals / Non-Goals

**Goals:**
- An `icon` any sheet or creature can name, drawn in the browser over the fighter's footprint, lying like a label.
- Icons as data files a setting can add to, checked like the rest of the data.

**Non-Goals:**
- The terminal, the overview map, the roster and the replay's terminal drawing (labels stay).
- Facing the way they move (later, if wanted), animated icons, per-fighter colours other than the side's.
- Arbitrary SVG: only the four shape tags and four classes.

## Decisions

**Icons are files of the setting, named by the sheet.** `<setting>/icons/<name>.svg`, found along the chain
(`paths.ICONS = _in_chain(HOME, "icons")`, and the active setting's layers as the tiles do), `name` snake_case. A sheet
or template's `icon` is that name. *Alternative:* the SVG inline in the sheet: heavy, repeated per sheet, and hard to
reuse.

**A restricted SVG, read into shapes.** `fights.engine.icons.load(name)` parses the file with the standard library's
XML parser (no entities, no external references): the root `svg` with `viewBox="0 0 100 100"`, then `path` (`d`),
`circle` (`cx cy r`), `ellipse` (`cx cy rx ry`), `rect` (`x y width height`, optional `rx`), in any `g` nesting with no
transform, each with exactly one class of `body`, `shade`, `line`, `cut`. It returns a tuple of `(class, tag, attrs)`
in document order; anything else (another tag or attribute, a style, a script, a transform, a missing class) is an
error naming the file and the element. The schema accepts `icon` as a snake_case name; `lint_sheet()` /
`lint_creature()` report an icon not found or not valid; `test_shipped_data.py` loads every shipped icon. Fill and
stroke come from the class, never from the file, so every icon matches.

**The wire: `figures` and `icons` on the map node.** `figures`: one `[col, row, size, key, icon]` per fighter with an
icon whose footprint touches the window or the cell round it (`col, row` the top-left in the node's cells, `size` the
footprint's cells per side, `key` the fighter id, `icon` the name), plus `[..., colour]`: the colour their label
would have (`side_color()` faded by `fade()`, dimmed as the label is when they're down); `icons`: `{name: shapes}` for
the names in `figures` (shapes as lists `[class, tag, {attrs}]`). The client never parses SVG text. In such a
session `map_text()` draws a fighter with an icon as no content (their cells show what is under them: the floor, a
body, the marks), keeping the cell's background (a marker, the selection, a flash), and none of those cells gets the
LABEL flag.

**Drawing on the canvas.** `icons.ts` turns shapes into `Path2D`s (a path's `d` directly; circles, ellipses and rects
built), scaled from 100 units to the footprint's box (94% of it, centred: the prototype's margin). Per figure, in
order: the rim (every `body` shape filled and stroked black, width 2 × the paths' rim in device pixels, onto a
scratch layer drawn at 60%, so overlaps don't darken twice), the `body` fills in the figure's colour, `shade` at 30%
black, `line` strokes at 35% black (width 1.2 units), `cut` in the map's floor dark. Drawn onto an image of their own
(`GroundImages.figures`), sliced into each cell in the label pass (where a label would be), under the paths'
lines except on the mover's cells (as the label: the path starts under the active fighter).

**Lying.** A figure's key is in `lying`/`living` as before (`lying` holds their top-left cell); its angle from
`Lying.angles()` turns the whole icon about the footprint's centre, scaled to fit as `drawLabel()` does, so the
tip-over and getting up are the labels' own.

**The active fighter.** With no label to reverse, the actor's footprint cells get the label's reversed look as a
background tint: their colour at 25% over the cell's background. The path starts under them as before.

**Editor.** A `choice` field `icon` on the sheet and creature forms, its choices the icons the setting's chain holds
(blank: none), with a help line; the editor's preview stays the terminal's.

## Risks / Trade-offs

- [A hostile or broken SVG in a setting] → only four tags and four classes are read, no attribute is passed through
  as markup, the client builds `Path2D`s from numbers and path data; a bad file is a lint error and draws nothing.
- [Losing the label's information] → the colour carries the side and the hurt fade; the active fighter is tinted;
  bleeding, burning and held keep their cell background marker; the roster still names everyone.
- [Small icons on one cell] → the rim keeps it readable; a setting may choose not to give medium fighters icons.

## Migration Plan

None: an optional key; the bundle is rebuilt and committed.

## Open Questions

None. Small gaps (the dimming of a down figure, a body under a figure) are the implementer's, recorded in the tasks.

## What changed in practice

- Shapes are drawn in document order after the rim, not body / shade / line / cut in turn: the approved cyclops has
  a `body` pupil over its eye's `cut`, which a by-class order would hide.
- Figures walk: a motion's frames carry `figure_frames`, sent per frame in its `ops`, instead of the figure waiting
  for the motion's end. Bodies are figures too, on an image under the glyphs (the decisions in `tasks.md`).
