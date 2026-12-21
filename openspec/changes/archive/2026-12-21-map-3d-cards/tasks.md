Read `design.md` first, then `docs/dev/web.md`'s "The 3D view (web-map-3d)" section, `web/client/src/map3d/cards.ts`,
`scene.ts` (`setCards()`, `setLabels()`, `stand()`, `pose()`) and `web/client/src/bloodied.ts`. No host change is
planned: `living` and `lying` carry the soil and the material, `gore` the flag, `cells` the ACTOR flag.

## 1. The cards' pictures (no three.js)

- [x] 1.1 `map3d/cards.ts`: `Card` gains `stain` (a `Stain` or none) and `actor`; `cardsOf()` takes the gore flag,
      the floor's tone (`wet.light`) and the node's cells: the stains from `figureStains(living, lying, light)` when
      gore is on, the actor (a living entry's cell, or any cell of their figure's footprint, flagged ACTOR) clean
- [x] 1.2 (no CARD_SCALE: the picture is already 192 px, see design.md "What changed in practice") `cardCanvas()` at CARD_SCALE 3 (the mosaic's characters and the rim scaled together); then the chest label
      (PLATE #16181a, CHEST_W 0.5, CHEST_H 0.28, CHEST_TEXT 0.22 cells, bold "Fira Code" in the card's colour, centred
      across the ink, 0.4 down its ink's box, `source-atop`); then `stainGlyph(g, w, h, key, stain)` from
      `bloodied.ts` (export what it needs, no second painter)
- [x] 1.3 Vitest (`web/client/test/map3d.test.ts`, on @napi-rs/canvas): "A bloodied card", "Oil, not blood", "Char",
      "Gore off", "A body keeps its soil" (the level from `cardsOf()`), "Clean while acting", "The same blotches",
      "Printed" (the picture's pixels), "A dragon's label" (the plate's width in the picture against the card's),
      "Soiled over the label"; update "Two fighters and a dragon" (the chest label) and "A body"

## 2. The scene

- [x] 2.1 `map3d/scene.ts` `stand()`: the side ring and the tag anchor only with `sideOverlay`; the dark disc always;
      the looks' key holds the stain's key (`stainKey()`), the chest label and `actor`
- [x] 2.2 `setLabels()` / `placeLabels()`: tags only with `sideOverlay` (a lying fighter's over the lying card, none
      for a body)
- [x] 2.3 The actor's marker: ACTOR_RING (1.04 to 1.14 of `0.46 * size`, #ffffff, 0.85, MeshBasicMaterial,
      `renderOrder` 7, depth-tested, no depth written) on every card's body, visible only on the actor's, set on every
      update without rebuilding; stays while lying
- [x] 2.4 Dataset hooks on the 3D canvas: `soil` (`key=stainKey`), `actor` (the marked key), `chest` (`key=label`);
      `tags` lists only the tags shown
- [x] 2.5 Host check (Python, `tests/test_kit_maps.py` or the 3D node tests): with `view3d` on, the actor's cell in
      the map node's `cells` carries ACTOR (4096) and no other cell does; fix the scene path if it doesn't
- [x] 2.6 `cd web/client && npm test && npm run build` (the committed bundle in `src/fights/web/static/`)

## 3. In the browser

- [x] 3.1 Browser tests in `tests/test_web_map_3d.py` (`web`, skipped without WebGL2 through the canvas's `mode`):
      "A bloodied card" (`soil` hook), "Gore off" (empty `soil`), "Printed" (`chest` hook, no tag element), "Down
      with the card" (a knockdown, overlay off: no tag, `chest` unchanged), "Two fighters and a dragon" (`cards` and
      no `tags`), "A body" (overlay on, no tag for the body), "Sides shown" (rings and tags with `S`, gone again),
      "While picking a target" (acid splash highlighted: tags; a self action: none), "A fighter down in the overlay",
      "Marked", "The next turn" (`actor` hook), "In the dark under fog" (pixels at the marker's projected place,
      through `view`), "Clean while acting" (`soil` without the actor, then with); "Sharp" with the overlay on
- [x] 3.2 `test_a_knockdown_in_chromium`: turn the overlay on before checking the tag (the tag shows only there)
- [x] 3.3 `uv run python tests/select.py --run` within the five-minute budget (`RULES` for the touched client files if
      the selection misses the 3D tests)

## 4. Docs

- [x] 4.1 `docs/manual/map.md`, "The 3D view": cards carry their label on the chest and get dirty as the labels do
      (gore on); the ring and the label over the head only with `S` or while picking a target; the white ring under
      the fighter whose turn it is
- [x] 4.2 `uv run python docs/manual/screenshots.py --only map-3d` (the cards changed); no other recipe draws 3D
- [x] 4.3 `docs/dev/web.md`, the 3D view's section: the stain is `bloodied.ts`'s on the card's picture, at CARD_SCALE;
      the chest label in the picture on purpose (diegetic, unlike the tags); the marker's render order and depth; the
      new hooks
- [x] 4.4 `uv run ruff format . && uv run ruff check --fix .`
