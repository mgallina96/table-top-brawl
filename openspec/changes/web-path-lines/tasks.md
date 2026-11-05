## 1. Server: the paths as cell lists

- [x] 1.1 `FightBoard`: `preview_paths()` (move, then, line with their start cells) out of `map_marks()`, which builds
      the marks from it as before; in a `layers` session `map_text()` gets only the arrow's marks
- [x] 1.2 `layers.ground_layers()` (or the board, next to it): `paths` in the node's cells, sent whole; `mark_style`
      gains `paths` colours from `PATH_MARK`, `THEN_MARK`, `LINE_MARK`; `kit.Map` and `web/tree.py` carry it
- [x] 1.3 Tests (tests/test_web_mapview.py): "A move previewed", "The move after the action", "A throw's line",
      "A push keeps its arrow", "An old client"

## 2. Client: lines over the map

- [x] 2.1 `web/client/src/paths.ts`: outline + colour strokes through the cells' centres, step dots, the destination
      ring; drawn on the over-canvas after the ground's over-image, in the order line, then, move
- [x] 2.2 `kit/Map.svelte` / `grid.ts` / `protocol.ts`: take `paths`, repaint the over-canvas when it changes
- [x] 2.3 Tests (web/client/test/paths.test.ts, real canvas as ground.test.ts): "Drawn over a fighter", "Paths drawn
      in order"
- [x] 2.4 Rebuild and commit the bundle (`npm run build`)

## 3. Docs

- [x] 3.1 `docs/dev/web.md`: `paths` next to the ground layers
- [x] 3.2 `docs/manual/map.md`: the browser paragraph (the path drawn as a line with a ring on the destination); no
      screenshot recipe changes

## Decisions made in implementing

- The previews are a `draw.Previews` (a NamedTuple next to `preview_marks()`): `Board.previews()` works them out once,
  `map_marks()` is `previews().marks()`, and `Previews.marks(arrow_only=True)` is what a `layers` session's text gets.
  The board is `Board` (the tasks said `FightBoard`).
- A line is drawn to the target when `R.sees()` the target from where the action is used, else to the last cell of
  `sight_line()` (where it stops at what blocks sight); no line when that is empty.
- No paths while a motion plays (the turn is over; the text has no marks then either).
- The paths get an image of their own (`GroundImages.paths`), laid `source-over` after the ground's over-image,
  instead of being drawn on the over-image: MapCanvas adds the over-image `lighter`, which would turn the dark outline
  into nothing and tint the colour with what is under it. A map with paths and no marks still gets `canvas.ground`.
- Sizes are a share of the cell's smaller side (not cell units on both axes), so the dots and the ring stay round.
  The dots and the ring get the dark outline too (a rim of (0.22 - 0.1) / 2 of a cell), so they read on any tile.
- The scenario "The move after the action" uses a guard (no target): a jab would leave the actor next to the target,
  whose zone allows one step only after it.
- No chromium test: the drawing is checked on a real canvas in Vitest, the wire in Python.
