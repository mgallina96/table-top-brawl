## Why

A planned move shows on the map as a `∙ ` in each cell it crosses (`draw.PATH_MARK`, `THEN_MARK`, `LINE_MARK`), and
only on cells with nothing else in them. Among the tiles, the marks, the fighters and the objects, the dots get lost,
and where the path crosses a fighter or an object it disappears. The browser draws the map on a canvas, so it can draw
the path as what it is: a line from the mover through each step to the destination.

## What Changes

- In a `layers` web session, a detail-view `Map` node carries `paths`: the board's previews as cell lists: the move
  (from the mover's cell through each step), the move after the action (from the action cell), and a throw's or a
  shot's line (from where the action is used to the line's last cell). The cells' text then holds none of their `∙ `
  marks (a push's arrow stays a glyph).
- The client draws each path on the map's over-canvas, over every glyph: a line through the cells' centres
  (diagonals included) with a thin dark outline so it reads on any tile, a round dot at each step and a ring on the
  move's destination. The colours are the marks' (the move #d0dce8, the move after the action #9fd8a8, the line
  #e0b050). A throw's or shot's line is one straight segment, without step dots.
- The terminal, and a web session without `layers`, keep the `∙ ` marks.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: the ground layers gain `paths`, and the client draws the move previews as lines.

## Impact

- `src/fights/present/fight/board.py` (`map_marks()` split into the paths and the marks; the paths to the layers),
  `src/fights/present/map/layers.py` / `draw.py` (`preview_marks()` callers), `src/fights/present/kit.py`,
  `src/fights/web/tree.py`.
- `web/client/src/` (a `paths.ts` drawing on the over-canvas, `grid.ts` / `kit/Map.svelte`, `protocol.ts`), the
  committed bundle.
- Docs: `docs/dev/web.md`, `docs/manual/map.md` (the browser paragraph).
