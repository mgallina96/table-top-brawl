## 1. Icon format

- [ ] 1.1 `fights.engine.icons`: the optional `dots` class token; `load()` returns `(class, tag, attrs, dots)`; the
      wire shape gains the fourth element; any other extra token is an error
- [ ] 1.2 `data/settings/base/icons/`: `dots` on the dragon's wings (its first, second, fifth and sixth shapes: the
      far wing and its shade, the near wing and its ribs), the cyclops's club (its first shape) and the siege mech's
      missile pod (its first shape)
- [ ] 1.3 Tests: "A valid icon", "A shape in dots", "A bad class token", "A script in an icon", "A shape without a
      class" (tests/test_icons.py or where they are), "Shipped icons load" and "The dragon's wings in dots"
      (test_shipped_data.py)

## 2. Server: the footprint takes the label's look

- [ ] 2.1 `draw.map_text()`: a figured fighter's footprint cells get the label's style (`_fighter_content()`) and the
      label cell's background effects (marker, flash, selection) on every footprint cell, blank text, no LABEL flag;
      drop the actor's 25% tint (`FIGURE_TINT`)
- [ ] 2.2 `layers`: `icons` entries with `dots`; `figures`' colour unchanged
- [ ] 2.3 Tests (tests/test_web_mapview.py): "A dragon on the wire", "An icon on a medium fighter", "The active
      fighter reversed", "A hit flashes the whole footprint", "A bleeding figure", "An old client"

## 3. Client: the mosaic

- [ ] 3.1 `web/client/src/icons.ts`: the raster (S, I and the dots mask M), the mosaic marks (design.md, the
      prototype's `SETS[0].mark()`), cached per icon, size and cell size
- [ ] 3.2 Drawing: each footprint cell's slice of the mosaic in that cell's ink (reverse resolved as for any cell),
      over the cell's background, the rim first; the box ending at the bottom row's baseline; the bottom row's
      underline only; lying: the mosaic image turned, in the top-left cell's ink; under the paths except a path's
      first cell; bodies as now (under the glyphs)
- [ ] 3.3 Remove the vector drawing (rim, body, shade, line, cut as paths)
- [ ] 3.4 Tests (web/client, vitest): "Drawn as a mosaic", "A shape in dots", "Underlined on the bottom row", "A figure
      lies down"; rebuild the bundle

## 4. Docs

- [ ] 4.1 `docs/manual/` settings page, "Icons": the `dots` token, how the browser draws an icon (characters, the
      label's look); rerun the screenshots whose map shows a figure, if any
- [ ] 4.2 `docs/dev/web.md`: the figure's look comes from the footprint cells; the mosaic's cache
- [ ] 4.3 ruff, the touched areas' tests (`tests/select.py --run`), the client tests
