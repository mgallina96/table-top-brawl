## 1. Icon format

- [x] 1.1 `fights.engine.icons`: the optional `dots` class token; `load()` returns `(class, tag, attrs, dots)`; the
      wire shape gains the fourth element; any other extra token is an error
- [x] 1.2 `data/settings/base/icons/`: `dots` on the dragon's wings (its first, second, fifth and sixth shapes: the
      far wing and its shade, the near wing and its ribs), the cyclops's club (its first shape) and the siege mech's
      missile pod (its first shape)
- [x] 1.3 Tests: "A valid icon", "A shape in dots", "A bad class token", "A script in an icon", "A shape without a
      class", "An icon's baseline" (tests/test_creature_icons.py), "Shipped icons load" and "The dragon's wings in dots"
      (test_shipped_data.py)
- [x] 1.4 The baseline (the user's correction): the optional root `data-baseline` (0 to 100, default 100,
      `icons.baseline()`), carried as the node's `baselines`; the shipped dragon 90, siege_mech 90, drake 85, cyclops 93

## 2. Server: the footprint takes the label's look

- [x] 2.1 `draw.map_text()`: a figured fighter's footprint cells get the label's style (`_fighter_content()`) and the
      label cell's background effects (marker, flash, selection) on every footprint cell, blank text, no LABEL flag;
      drop the actor's 25% tint (`FIGURE_TINT`)
- [x] 2.2 `layers`: `icons` entries with `dots`; `figures`' colour unchanged
- [x] 2.3 Tests (tests/test_web_mapview.py): "A dragon on the wire", "An icon on a medium fighter", "The active
      fighter reversed", "A hit flashes the whole footprint", "A bleeding figure", "An old client"

## 3. Client: the mosaic

- [x] 3.1 `web/client/src/icons.ts`: the raster (S, I and the dots mask M), the mosaic marks (design.md, the
      prototype's `SETS[0].mark()`), cached per icon, size and cell size
- [x] 3.2 Drawing: each footprint cell's slice of the mosaic in that cell's ink (reverse resolved as for any cell),
      over the cell's background, the rim first; the box ending at the bottom row's baseline; the bottom row's
      underline only; lying: the mosaic image turned, in the top-left cell's ink; under the paths except a path's
      first cell; bodies as now (under the glyphs)
- [x] 3.3 Remove the vector drawing (rim, body, shade, line, cut as paths)
- [x] 3.4 Tests (web/client, vitest): "Drawn as a mosaic", "A part below the baseline", "A shape in dots", "Underlined on
      the bottom row", "A figure lies down", and Python's "A body with an icon greyed"; rebuild the bundle

## 4. Docs

- [x] 4.1 `docs/manual/` settings page, "Icons": the `dots` token, how the browser draws an icon (characters, the
      label's look); rerun the screenshots whose map shows a figure, if any
- [x] 4.2 `docs/dev/web.md`: the figure's look comes from the footprint cells; the mosaic's cache
- [x] 4.3 ruff, the touched areas' tests (`tests/select.py --run`), the client tests

## Decisions (gaps decided during the implementation)

- The baseline and lying corrections came from the user mid-implementation: the icon maps onto the whole footprint,
  shifted onto the bottom row's baseline by its `data-baseline`; a lying figure is the standing image turned, no
  refit. Recorded in design.md and the delta specs.
- `baselines` is a separate node field (`{name: value}`) beside `icons`, so the shapes' wire shape stays a list.
- A new cell flag FIGURE (64, style meta `figure`) marks a figure's footprint cells: the client takes the ink from
  those cells only, and draws no glyph (nor the underline) on them except the figure's bottom-row underline.
- A body with an icon: its footprint's free cells are blank in `FIGURE_BODY_STYLE` (`dim #9e9e9e`, no strike) with
  FIGURE; extra test "A body with an icon greyed".
- The flash and the selection of any footprint cell (the label's first) cover the whole footprint.
- "A shape in dots": the dots' rim covers the gap between two dots (as the prototype draws it), so the midway point is
  checked to be no ink and no lighter than the background, not exactly the background.
- No manual screenshot shows a figure: none rerun.
