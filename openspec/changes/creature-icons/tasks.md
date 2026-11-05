## 1. Engine: icons as data

- [x] 1.1 `paths.ICONS` (`_in_chain(HOME, "icons")`, and the active setting's layers as the tiles use them)
- [x] 1.2 `fights.engine.icons`: `load(name)` / `find(name)` (the restricted SVG into `(class, tag, attrs)`, errors
      naming the file and the element), `names()` (every icon along the chain)
- [x] 1.3 Schema: `icon` (snake_case) on `LoadSheet` and `CreatureTemplate`; `resolve.creature_sheet()` copies it;
      `lint_sheet()` / `lint_creature()` report an unknown or invalid icon
- [x] 1.4 Tests: "A creature passes its icon on", "An unknown icon", "A valid icon", "A script in an icon", "A shape
      without a class" (a fixture icon under `tests/fixtures/data/`)

## 2. Data

- [x] 2.1 `data/settings/base/icons/{dragon,drake,cyclops,siege_mech}.svg` from `prototype.html` (the `_v3` symbols
      and `cyclops`), each a root `svg` with `viewBox="0 0 100 100"`
- [x] 2.2 The Dragon, Drake, Cyclops and Siege mech templates name them; `test_shipped_data.py`: "Shipped icons load"

## 3. Server: figures on the map node

- [x] 3.1 `map_text()`: in a layers session (a new flag, or `floor_flag`), a fighter with an icon is drawn as no
      content on their footprint, keeping the background; the actor's footprint tinted with their colour at 25%
- [x] 3.2 `layers.ground_layers()`: `figures` and `icons`; `kit.Map`, `web/tree.py`
- [x] 3.3 Tests (tests/test_web_mapview.py): "A dragon on the wire", "An icon on a medium fighter", "The active
      fighter tinted", "An old client"

## 4. Client: icons on the canvas

- [x] 4.1 `web/client/src/icons.ts`: shapes to `Path2D`, a figure drawn (rim, body, shade, line, cut), turned and
      fitted by its key's lying angle
- [x] 4.2 `grid.ts` / `kit/Map.svelte` / `protocol.ts`: a `figures` image sliced in the label pass, under the paths
      but on the mover's cells; repainted while a figure turns
- [x] 4.3 Tests (web/client/test/icons.test.ts, real canvas): "Drawn on the canvas", "A figure lies down"
- [x] 4.4 Rebuild and commit the bundle

## 5. Editor and docs

- [x] 5.1 The sheet and creature forms: `icon`, a choice of `icons.names()`; the manual's generated field references
- [x] 5.2 `docs/manual/creatures.md` and `characters.md` (`icon`), `map.md` (the browser paragraph), the setting
      docs (an `icons/` folder and the file format: the four tags and classes); `docs/dev/web.md`

## Decisions (the implementer's)

- `map_text(floor_flag=True)` is what turns figures on (every caller of it in a `layers` session also gets
  `ground_layers(look=)`), no new flag; an icon that doesn't load (missing, invalid) is not a figure: the fighter keeps
  their label.
- A down fighter's figure is their colour dimmed as `dim` dims a label (66% from BASE_BG); a body's figure is
  DEAD_STYLE's grey dimmed the same way. Bodies are figures too (at `died_at`, lying), drawn under the cells' glyphs, so
  a fighter standing on a dead dragon shows; the living are drawn over the glyphs, so a body under a living figure is
  covered. A dead figure stays in `lying` when someone stands on its cell, and the figures' keys are kept out of the
  labels' tilts.
- A motion's frames carry the figures (`figure_frames`, sent as a `set` of `figures` in each frame's `ops`): a figure
  walks with the motion instead of jumping at its end.
- "Under the paths except on a path's first cell": the whole footprint of the figure a path starts in is under the
  paths (the mover's cells), as the design says.
- Shapes are drawn in the file's order after the rim (the cyclops's pupil is a `body` over its `cut`), not grouped by
  class.
- `cut` is the map pane's background (the floor's dark of the client); the actor tint is applied on the server to
  the cell's composed background (after the marker or the selection).
- The editor's `icon` is an `enum` whose choices are read from the setting's chain when asked (`SettingIcons`); the
  manual's field reference names them in words. `icons` is a kind of `settings.KINDS`, so `hide: ["icons/<name>"]`
  works.
