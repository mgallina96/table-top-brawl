## 1. Engine: icons as data

- [ ] 1.1 `paths.ICONS` (`_in_chain(HOME, "icons")`, and the active setting's layers as the tiles use them)
- [ ] 1.2 `fights.engine.icons`: `load(name)` / `find(name)` (the restricted SVG into `(class, tag, attrs)`, errors
      naming the file and the element), `names()` (every icon along the chain)
- [ ] 1.3 Schema: `icon` (snake_case) on `LoadSheet` and `CreatureTemplate`; `resolve.creature_sheet()` copies it;
      `lint_sheet()` / `lint_creature()` report an unknown or invalid icon
- [ ] 1.4 Tests: "A creature passes its icon on", "An unknown icon", "A valid icon", "A script in an icon", "A shape
      without a class" (a fixture icon under `tests/fixtures/data/`)

## 2. Data

- [ ] 2.1 `data/settings/base/icons/{dragon,drake,cyclops,siege_mech}.svg` from `prototype.html` (the `_v3` symbols
      and `cyclops`), each a root `svg` with `viewBox="0 0 100 100"`
- [ ] 2.2 The Dragon, Drake, Cyclops and Siege mech templates name them; `test_shipped_data.py`: "Shipped icons load"

## 3. Server: figures on the map node

- [ ] 3.1 `map_text()`: in a layers session (a new flag, or `floor_flag`), a fighter with an icon is drawn as no
      content on their footprint, keeping the background; the actor's footprint tinted with their colour at 25%
- [ ] 3.2 `layers.ground_layers()`: `figures` and `icons`; `kit.Map`, `web/tree.py`
- [ ] 3.3 Tests (tests/test_web_mapview.py): "A dragon on the wire", "An icon on a medium fighter", "The active
      fighter tinted", "An old client"

## 4. Client: icons on the canvas

- [ ] 4.1 `web/client/src/icons.ts`: shapes to `Path2D`, a figure drawn (rim, body, shade, line, cut), turned and
      fitted by its key's lying angle
- [ ] 4.2 `grid.ts` / `kit/Map.svelte` / `protocol.ts`: a `figures` image sliced in the label pass, under the paths
      but on the mover's cells; repainted while a figure turns
- [ ] 4.3 Tests (web/client/test/icons.test.ts, real canvas): "Drawn on the canvas", "A figure lies down"
- [ ] 4.4 Rebuild and commit the bundle

## 5. Editor and docs

- [ ] 5.1 The sheet and creature forms: `icon`, a choice of `icons.names()`; the manual's generated field references
- [ ] 5.2 `docs/manual/creatures.md` and `characters.md` (`icon`), `map.md` (the browser paragraph), the setting
      docs (an `icons/` folder and the file format: the four tags and classes); `docs/dev/web.md`
