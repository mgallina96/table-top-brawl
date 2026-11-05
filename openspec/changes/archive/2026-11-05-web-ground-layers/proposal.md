## Why

`ground-marks` gives the TUI and the web the same marks and fog: one glyph and two colours per cell. The browser's map
is a canvas, so it can do better: shapes finer than a cell, real blending, a short arrival animation, and fog that
drifts smoothly. The prototype (https://claude.ai/artifact/FD2yEKqHVKjaFdrKyT9Yfc) showed the difference, and the user
asked for it.

## What Changes

- **The handshake:** the client says in its `hello` that it draws ground layers (`layers: 1`). For such a session,
  the server leaves the marks and the fog out of the map's cells. It sends them as data on the `Map` component
  instead:
  - the marks in the window, in map-text cells;
  - the raised (blocking) cells;
  - the cells of the living fighters;
  - the fog;
  - the tileset's mark style.
  A client without `layers` keeps getting the cells as `ground-marks` draws them.
- **Floor glyphs:** a cell flag says that a cell's glyph is bare floor texture, so the client draws it under the marks
  and everything else over them.
- **Marks as shapes:** the client draws the marks as seeded shapes in one offscreen image per kind:
  - drips stretched along the step;
  - a spray thrown away from the hit;
  - a pool's uneven blob;
  - a charred scorch with streaks, flecks and ash, radial round an area's origin.
  They go between each cell's background and its glyph, newest on top, at the tileset's opacity (0.65 by default),
  and cut away on raised cells.
- **Arrivals:** a mark the client hasn't drawn before arrives animated: blood spreads and dries darker over seven
  seconds, and a scorch flashes with glow and sparks. A mark that is there when a map is first drawn shows as it is.
  The marks change only in the patch a motion's end brings, so the walk plays first.
- **Fog:** the fog is a second canvas over the map, made of two noise layers drifting at different speeds, thinner
  round the living fighters. The server stops ticking the fog for such a session.
- **Reduced motion:** the animations play whatever the browser's `prefers-reduced-motion` says, as the user decided.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-mapview`: the browser's map cells may leave the marks and the fog out when the client draws them as layers,
  and new requirements cover the handshake, the shapes, the arrivals and the fog canvas.

## Impact

- Server:
  - `src/fights/web/server.py` and `host.py`: the `layers` capability on a session.
  - `src/fights/present/kit.py`: `Map` gets `ground`, `fog`, `raised`, `living` and `mark_style`.
  - `src/fights/present/map/view.py` and the fight board: draw without marks and fog, and fill those fields.
  - `src/fights/web/tree.py`: the fields go out on the wire.
- Client:
  - `web/client/src/protocol.ts`: the new fields and the cell flag.
  - `web/client/src/grid.ts`: the cell paint in three passes.
  - New `web/client/src/ground.ts` (the shapes) and `web/client/src/fog.ts`.
  - `web/client/src/kit/Map.svelte`: the fog canvas.
  - `web/client/src/net.ts`: the hello.
  - The committed bundle in `src/fights/web/static/`.
- Tests: `tests/test_web_mapview.py`, `web/client/test/`, and a browser check through `tests/web_browser.py`.
- Docs: `docs/dev/web.md`, and a line in `docs/manual/map.md`.
- Depends on `ground-marks` (the marks, the fog data, the tileset `marks` key).
