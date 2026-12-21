Read `design.md` first, then `docs/dev/web.md`'s "The 3D view (web-map-3d)" and "The map (web-mapview)" sections.
Tests that press `3` point the data root at `tmp_path` (as `tests/test_web_map_3d.py`'s `three_d()` does).

## 1. The host

- [x] 1.1 `present/fight/board.py` `map_3d()`: `tactical` (`pad[0] + ruler[0]`, `pad[1] + ruler[1]`: where the flat
      map's text puts the window's first cell for the same window) with `floor`, `solids` and `camera`; `view_key`
      (the key of the `view_3d` binding, from the screen's bindings, not a literal) on the fight map's node in the
      detail view of a layers client, both views
- [x] 1.2 `present/kit.py` `Map`: `tactical`, `view_key`; `web/tree.py` `map_fields()` sends them (`tactical` with
      `cam`, `view_key` whenever set)
- [x] 1.3 `present/fight/logic.py` `action_view_3d()`: the notices "3D view" / "Tactical view"; `present/fight/keys.py`:
      the description "3D / tactical view", the tooltip "The map in 3D or seen from above (the tactical view; the
      browser only; remembered)"
- [x] 1.4 Tests (`tests/test_map_3d.py`): "Switching on and off" (extend: the two notices), "Remembered" (unchanged
      host side), "The host's place" (a fixture map smaller than its pane, rulers on: `tactical` equals the flat
      node's `offset` plus its rulers, and `MapState.cell_at()` of that text place in the flat view is the window's
      corner), `view_key` on the node in both views and absent from the overview

## 2. The poses (`web/client/src/map3d/morph.ts`, no three.js)

- [x] 2.1 The layout: `cam`, `tactical`, the metrics at the node's zoom, the 3D canvas's buffer ratio and size, the
      flat canvas's corner in the 3D canvas's box; `tacticalRect(c, r)` as `MapCanvas.cellRect()` computes it (the
      same rounding), in the 3D canvas's buffer pixels
- [x] 2.2 `poseAt(e, start, layout)`: pitch `TILT (1 - e)`, distance `r0 (1 + (DOLLY - 1) e)` with `DOLLY` 8, the
      scales at the look point moved geometrically, the principal point linearly; the view and projection as plain
      4x4 arrays (column-major, three.js's order); `ease(p)` the smoothstep of `p / M`
- [x] 2.3 The clock: `Transition` (`p`, direction, `TRANSITION_MS` 480, `MORPH_MS` 380, `HANDOFF_MS` 100, a step by
      each display frame's gap capped at the player's `STALL_MS`), `reverse()`, `finish()`; the fold's values from
      `p` (height scale, card fold, fades, the outside mix, the canvas's opacity)
- [x] 2.4 Tests (`web/client/test/morph.test.ts`): "The corners line up" (every corner of every cell of the window
      within 0.5 device pixels of `tacticalRect()`), "The poses at the ends", "A hitch", and a reversal's progress

## 3. The scene and the map

- [x] 3.1 `scene.ts`: the camera set from a pose while a transition runs (orientation by a rotation about x, its
      projection written with `projectionMatrixInverse`; `steer()` keeps the 3D eye as the morph's start); a `fold`
      uniform on the solids' shader (heights), the cards' fold onto their footprint (`cards.ts` / `pose()`), the
      rings', tags' (`labels.ts`), callouts', embers' fades, the fog's planes down to one, the least light eased, the
      level outside the window mixed toward the node's `bg`; the `morph` hook (`toward,p`)
- [x] 3.2 `Map3D.svelte`: the canvas's and labels' opacity on the handoff, no pointer events toward the tactical view,
      a press toward 3D ends the transition then picks, moves send nothing while it runs; `window.__fights.holdMorph`
- [x] 3.3 `kit/Map.svelte`: a transition starts when `view3d` flips with `cw` 2 before and after, the map not on its
      first node, and the 3D view drawing; toward the tactical view it holds the last `SceneData` and keeps `Map3D`
      mounted until `p` is 1, the flat map no longer idle; toward 3D a `$effect.pre` draws the still (each flat canvas
      at its place with its blend as the composite operation) before the flat canvases take the node, dropped when
      the 3D canvas is opaque (`still` hook); a `play` ends the transition first
- [x] 3.4 `maps.ts`: `settleMaps("key", name)`; App.svelte's keydown and the footer's click pass the key's name; a
      map's transition ends unless the name is its `view_key` (then the answer reverses it)
- [x] 3.5 `npm test`; `npm run build` (the committed bundle in `src/fights/web/static/`)

## 4. In the browser (`tests/test_web_map_3d.py`, `web`, skipped where the scene doesn't draw)

- [x] 4.1 "Into the tactical view", "Into the 3D view" (the `morph` hook recorded on every display frame with
      `record()`: its direction, its progress rising or falling, the pitch half way from the `view` hook; the end)
- [x] 4.2 "Pixels at the handoff" (`holdMorph`: sample bare-floor cells and a wall cell next to the floor on the 3D
      canvas through `PIXEL_JS`, release, then the same places on the flat canvas)
- [x] 4.3 "`3` mid-way reverses", "A key mid-way", "A click mid-way", "A turn arrives mid-way" (an AI turn started by
      the session while `holdMorph` keeps the transition running)
- [x] 4.4 "Back to flat after a turn" (`test_back_to_flat_after_a_turn_in_chromium`: the flat canvas painted from the
      transition's start, under the 3D canvas), "A still toward 3D" (the `still` hook equals the flat canvas's
      `draws` before the 3D node), "The overview stays flat" (extend: no `morph` hook set), "No GPU, no transition"
      (`?gpu=0`: runs everywhere), "Switching on and off" and "Remembered" in the browser where they read the page
- [x] 4.5 `uv run python tests/select.py --run` within the five-minute budget (check `RULES` selects
      `tests/test_map_3d.py` and `tests/test_web_map_3d.py` for `web/client/src/map3d/` and the board)

## 5. Docs

- [x] 5.1 `docs/manual/map.md`: "The 3D view and the tactical view" (the flat map called the tactical view, the
      transition, `3` mid-way, keys ending it, the overview at once, no transition without WebGL2); fix the anchor
      links to it (`docs/manual/settings.md`'s `map_3d`, which also says "the tactical view")
- [x] 5.2 `uv run python docs/manual/generate.py` (the keys' reference: the new description); no screenshot changes
      (the views at rest look as before; `map-3d` and the flat recipes are not reshot)
- [x] 5.3 `docs/dev/web.md`, "The 3D view (web-map-3d)": the transition (the host switches at once, the client holds
      the scene or the still; `tactical` and `view_key`; straight down is affine, so the end needs no orthographic
      camera; `lookAt()` straight down; the still taken in a pre-effect), the new test hooks (`morph`, `still`,
      `holdMorph`)
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`
