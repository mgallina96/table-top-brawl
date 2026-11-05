## 1. Server: the paths as cell lists

- [ ] 1.1 `FightBoard`: `preview_paths()` (move, then, line with their start cells) out of `map_marks()`, which builds
      the marks from it as before; in a `layers` session `map_text()` gets only the arrow's marks
- [ ] 1.2 `layers.ground_layers()` (or the board, next to it): `paths` in the node's cells, sent whole; `mark_style`
      gains `paths` colours from `PATH_MARK`, `THEN_MARK`, `LINE_MARK`; `kit.Map` and `web/tree.py` carry it
- [ ] 1.3 Tests (tests/test_web_mapview.py): "A move previewed", "The move after the action", "A throw's line",
      "A push keeps its arrow", "An old client"

## 2. Client: lines over the map

- [ ] 2.1 `web/client/src/paths.ts`: outline + colour strokes through the cells' centres, step dots, the destination
      ring; drawn on the over-canvas after the ground's over-image, in the order line, then, move
- [ ] 2.2 `kit/Map.svelte` / `grid.ts` / `protocol.ts`: take `paths`, repaint the over-canvas when it changes
- [ ] 2.3 Tests (web/client/test/paths.test.ts, real canvas as ground.test.ts): "Drawn over a fighter", "Paths drawn
      in order"
- [ ] 2.4 Rebuild and commit the bundle (`npm run build`)

## 3. Docs

- [ ] 3.1 `docs/dev/web.md`: `paths` next to the ground layers
- [ ] 3.2 `docs/manual/map.md`: the browser paragraph (the path drawn as a line with a ring on the destination); no
      screenshot recipe changes
