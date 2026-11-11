## 1. The light model in the engine

- [x] 1.1 The constants `LIGHT_REACH` (3.5), `LIGHT_CORE` (0.6), `COVER_PASS` ({1: 0.65, 2: 0.3}) and `LIT_LEVEL`
  (0.1), and `light_levels(grid)`, with `lit_cells()` built on it. Put them in `resolve.py` or a new
  `src/fights/engine/light.py` that resolve.py imports.
  - The traversal takes ties x first, as the shader does.
  - Cells only on the light's own level.
  - Fighters never block.
  - Cached per map, like `_LIT`.
- [x] 1.2 `dark_at()`, `shot_dark()`, the AI's exposure and `map_text()`'s unlit shade read the new lit cells; their
  code doesn't change otherwise.
- [x] 1.3 Tests, one per Darkness scenario:
  - "A bottle into the dark", "Under the bulb", "Behind the chimney", "Past the old square", "The square's corner",
    "Two lights add up", "Low cover lets light through", "High cover keeps it out", "Fighters cast no shadow for the
    rules", "Another level", "Close in the dark", "A lit map".
  - The existing darkness tests are kept, or updated where the new reach lights a cell they expected unlit, saying so.
- [x] 1.4 If the AI's decisions moved: `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only).

## 2. What the server sends

- [x] 2.1 `map_text()`: no `light_map()` brightening and no unlit shade when `floor_flag` is set (the web's text). The
  terminal is unchanged apart from the new lit cells.
- [x] 2.2 `map/layers.py`: the `light` field, as the prototype's `proto_light()` does, without its PROTOTYPE parts:
  bounds, opaque, cover, lights with kind, dark, lit round the window, model. Cached per map, tileset, trap state and
  window.
  - `kit.Map.light`; `web/tree.py` sends it (lists, not tuples).
  - It's filled only where `ground_layers()` is: the fight's board and the replay viewer's.
- [x] 2.3 Tests: "Layers leave the light out of the cells", "The light's fields", "Unchanged, not resent", "No layers,
  no light".

## 3. The client

- [x] 3.1 `web/client/src/light.ts`: `LightLayer`, ported from the prototype's `web/client/proto/lighting.ts` (branch
  `changes/dynamic-lighting`) with the "Chosen" values as constants (design.md).
  - The sampled pass and the compose pass, the light texture, the flicker, the transient lights, the eye with its
    rate-limited readback, the render key.
  - No panel, no presets, no `maps.set` wrapping, no environment variable, no clamp modes, no other looks or falloffs.
- [x] 3.2 `kit/Map.svelte`: the two light canvases between `fog` and `guides`.
  - The layer is made when the node first has `light`, and its context is given back when the map goes.
  - The fire layer hands it each `play`'s fire effects.
  - The fallback without WebGL2 (unlit cells shaded at the ambient).
- [x] 3.3 vitest for the pure parts: the flicker per kind (a steady light is constant, a fire's varies), the transient
  envelope, the eye's target and its limits, the meter's decoding.
- [x] 3.4 Playwright tests (`tests/test_web_mapview.py` or a new `tests/test_web_light.py`), one per scenario:
  - "Light across the cave", "A wall's shadow", "Walls stay dark", "Cover dims", "Lit fog", "A flickering fire",
    "A steady light rests", "A fireball lights the room", "A lit map isn't darkened";
  - "A dim cave opens up", "A flash closes it down";
  - "Shaded unlit cells" (WebGL2 off through the browser's flags, or a hook that makes the context fail).
  - Fixture maps go in `tests/fixtures/data/`.
- [x] 3.5 Rebuild the bundle (`npm run build` in `web/client`) and commit `src/fights/web/static/` with its
  `build.json`.

## 4. Docs and checks

- [x] 4.1 `docs/manual/maps.md`: `light` and `dark`.
  - `light: N` now sets how far a light reaches (3.5 × N) and its bright core.
  - Cover dims light.
  - Lights flicker by tile.
- [x] 4.2 `docs/manual/rules.md`: when a cell is lit.
- [x] 4.3 Rerun `uv run python docs/manual/generate.py`. Rerun `uv run python docs/manual/screenshots.py --only NAME`
  for any shot of a dark map whose lit cells moved.
- [x] 4.4 `docs/dev/grid.md`: the light model is shared with the client through `model`, so change its numbers in one
  place only; ties go x first in both traversals.
- [x] 4.5 `docs/dev/web.md`:
  - the light layer's place among the canvases and why (fog lit, guides not);
  - its context budget (one beside the mosaic's two);
  - the readback's rate limit;
  - renders happen only on change;
  - the test hooks.
- [x] 4.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the
  budget (add `RULES` for the new files if the selection misses them).
