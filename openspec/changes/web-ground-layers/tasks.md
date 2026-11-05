## 1. Server

- [ ] 1.1 `src/fights/web/server.py` and `host.py`: read `layers` from the `hello` and keep it on the session. Presenters reach it through their host.
- [ ] 1.2 `src/fights/present/kit.py` `Map`: add `ground`, `raised`, `living`, `fog` and `mark_style`. `src/fights/web/tree.py` sends them, and sends none for a session without `layers` or in the overview.
- [ ] 1.3 The fight board and `src/fights/present/map/view.py`, for a `layers` session:
  - draw with `marks=()` and `fog=None`;
  - fill the fields in the node's cell grid (marks in the window and one cell round it, newest last);
  - don't start the fog clock;
  - hold a `ground` change back while a motion plays, and send it with the motion's end.
- [ ] 1.4 The renderer sets cell flag 16 (FLOOR) on a floor cell whose text is the tile's own glyph and has no content.
- [ ] 1.5 Tests in `tests/test_web_mapview.py`:
  - for the modified parity requirement: Layers leave the marks out of the cells;
  - one per scenario of "The client draws ground layers": The fields, An old client, The walk plays first.

## 2. Client

- [ ] 2.1 `web/client/src/protocol.ts`: the new `Map` fields and the FLOOR flag. `net.ts`: `layers: 1` in the hello.
- [ ] 2.2 `web/client/src/grid.ts`: `paintCell()` in passes:
  1. the background;
  2. a FLOOR glyph;
  3. the cell's slice of the composed mark image;
  4. any other glyph.
  It applies to patches and `play` frames alike.
- [ ] 2.3 New `web/client/src/ground.ts`, built from the prototype's code (`openspec/changes/web-ground-layers/prototype.html`):
  - mulberry32 shapes per kind in cell units;
  - per-run offscreen layers in list order;
  - `destination-out` on `raised`;
  - `mark_style` opacity;
  - arrival keys and ages;
  - drying;
  - the glow and sparks;
  - repainting on `requestAnimationFrame` only while a mark is under 10 s old.
- [ ] 2.4 New `web/client/src/fog.ts` and a fog canvas in `web/client/src/kit/Map.svelte`:
  - two tiling textures (seeds 11 and 29), the drift speeds and the base haze of the design;
  - thinning round `living`;
  - `pointer-events: none`;
  - a pause while the tab is hidden;
  - sizing and zoom matched to the map canvas.
- [ ] 2.5 Never read `prefers-reduced-motion` in these modules.
- [ ] 2.6 Client tests in `web/client/test/ground.test.ts` and `fog.test.ts`:
  - The same shapes twice
  - Hidden under the bar
  - Newest on top
  - Floor dots under, labels over
  - A death in the browser
  - A reload
  - Panning
  - Reduced motion
  - Fog cleared
- [ ] 2.7 Browser tests through `tests/web_browser.py` (they skip without Chromium):
  - It drifts
  - Clicks go through
- [ ] 2.8 Rebuild the committed bundle (`npm run build` in `web/client/`, which updates `src/fights/web/static/` and `build.json`).

## 3. Docs and wrap-up

- [ ] 3.1 `docs/dev/web.md`:
  - the `layers` handshake;
  - the paint passes and the FLOOR flag;
  - why `ground` is held back during a motion;
  - the per-run layers;
  - that the client ignores `prefers-reduced-motion` on purpose.
- [ ] 3.2 `docs/manual/map.md`: one line saying the browser draws marks as shapes and the fog drifting smoothly. No screenshot changes: the manual's shots are TUI shots.
- [ ] 3.3 Add the new test files to `RULES` in `tests/select.py`. Then run `uv run ruff format . && uv run ruff check --fix .`, the client's lint and tests, and `uv run python tests/select.py --run` (within the five-minute budget).
