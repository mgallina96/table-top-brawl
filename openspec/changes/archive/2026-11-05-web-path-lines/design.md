## Context

`FightBoard.map_marks()` (`src/fights/present/fight/board.py`) works out the turn's previews (the move's path, the
move after the action's `then` path, a throw's or shot's `line`, a push's `arrow`) and turns them into cell marks with
`draw.preview_marks()`; `map_text(marks=)` draws a mark only on a cell with no content. A `layers` session already
gets the ground marks and the fog as node fields drawn by the client (`layers.ground_layers()`, `web-ground-layers`),
with an over-canvas for what goes above the glyphs (the scorch's glow, the sheen). The change `web-lying-labels`
(implemented just before this one) touches the same files; this one builds on it.

## Goals / Non-Goals

**Goals:**
- The three previews drawn as lines over everything in the browser, readable on any tile and across fighters.

**Non-Goals:**
- The terminal and sessions without `layers` (the `∙ ` marks stay).
- The push's arrow (stays a glyph), the motion's own animation, the overview map.
- Animating the path (it changes with the cursor; it is redrawn, not animated).

## Decisions

**The wire: `paths` on the map node, `[{kind, cells}]`.** `kind` is `move`, `then` or `line`; `cells` the cells in
the node's own grid, in order, starting with the start cell (the mover's for `move`, the action cell for `then`, the
cell the action is used from for `line`); for `line` only the start and the line's last cell. A path is sent whole
even when part of it is outside the window (the client clips to the canvas), so a line leaving the window still
points the right way. Empty when nothing is previewed. *Alternative:* flags on the cells: the client couldn't order
the steps or draw through occupied cells.

**The board gives the paths, the text loses their marks.** `map_marks()` is split: `preview_paths()` returns the
three cell lists (with their start cells), `map_marks()` builds the marks from them as today; in a `layers` session
the board passes only the arrow's marks to `map_text()` and the paths to the ground layers. One computation, two
drawings.

**The client: a `paths.ts` drawn on the over-canvas.** In cell units (the transform `Ground.compose()` uses): for each
path, a dark outline stroke (`rgba(0,0,0,0.6)`, width 0.22 cell) then the colour stroke (width 0.1 cell), round caps
and joins, through the cells' centres; then for `move` and `then` a dot (radius 0.11) on each step but the start, and
on the last cell a ring (radius 0.28, width 0.07) instead of a dot. `line` is the two strokes only, from the start's
centre to the last cell's. Order: `line`, `then`, `move` (the move on top). Drawn after the ground's over-image so it
is above the glow; the over-canvas is repainted when `paths` changes, with no clock of its own.

**Colours from the marks.** `PATH_MARK`, `THEN_MARK`, `LINE_MARK`'s colours (#d0dce8, #9fd8a8, #e0b050), sent once in
`mark_style` as `paths: {move, then, line}` so the client holds no copy.

## Risks / Trade-offs

- [The line hides what it crosses] → thin (a tenth of a cell) and outlined; the labels under it stay readable.
- [Conflicts with web-lying-labels] → implemented after it merges, from main.
- [An old client] → `paths` is a new field it ignores; but the text no longer holds the marks only for a `layers`
  session, which is the new client.

## Migration Plan

None: display only; the bundle is rebuilt and committed.

## Open Questions

None; small gaps (the exact widths, clipping) are the implementer's, recorded in the tasks.

## What changed in practice

- The paths are drawn on an image of their own (`GroundImages.paths` in `grid.ts`), sliced per cell after the ground's
  over-image with `source-over`, not on the over-image itself: that image is composited `lighter`, under which the dark
  outline would vanish and the colour would be added to the cell's. It is still above every glyph and the glow.
- Widths and radii are shares of the cell's smaller side, in device pixels, so the dots and ring stay round; the dots
  and the ring carry the outline too.
