## Why

On the map a big creature is a two-letter label in its footprint's top-left cell and `▒` blocks in the rest (a dragon
is "Dr" and eight shaded cells). In the browser the map is a canvas, so a creature can be drawn as what it is: a
silhouette filling its footprint, in its side's colour. The look was settled on a prototype
(`prototype.html` in this change, the "new" design of each, and the cyclops).

## What Changes

- Sheets and creature templates gain an optional `icon`: the name of an icon of the setting (`<setting>/icons/<name>.svg`,
  found along the setting chain like the tiles). Any size can have one; a creature's goes onto its spawned sheets.
- An icon file is a small SVG on a 100 × 100 view box made only of `path`, `circle`, `ellipse` and `rect` shapes, each
  with a class: `body` (the silhouette, in the fighter's colour), `shade` (darker inside, 30% black), `line` (panel
  and bone lines, 35% black strokes) or `cut` (holes in the floor's dark: eyes, cockpits, vents). The schema and the
  lint refuse anything else.
- The base setting ships four: `dragon`, `drake`, `cyclops`, `siege_mech`, from the prototype; the Dragon, the Drake,
  the Cyclops and the Siege mech templates use them.
- In a `layers` web session a fighter with an icon is drawn as the icon over their whole footprint, with no label and
  no `▒`: tinted with the colour their label would have (the side's, faded when hurt), outlined with the move paths'
  rim (60% black, the same width in pixels at every size), the shading on. It lies down like a lying label (turned on
  its side, fitted to the footprint, the same tip-over and getting up).
- The terminal, and a web session without `layers`, keep the labels.
- The editor's sheet and creature forms get an `icon` field (a choice of the setting's icons).

## Capabilities

### New Capabilities

- `creature-icons`: the `icon` key, the icon files and their checks, the shipped icons.

### Modified Capabilities

- `web-mapview`: a fighter with an icon is drawn as it in a `layers` session.

## Impact

- `src/fights/engine/schema.py` (sheet and template `icon`, the icon file's shape), `paths.py` (the icons folder),
  a small `icons.py` in the engine (load and check an icon, shapes as data), `resolve.creature_sheet()`,
  `balance.lint_sheet()` / `lint_creature()` (an unknown icon).
- `src/fights/present/map/layers.py`, `draw.py` (a fighter with an icon leaves their cells' glyphs out in a layers
  session), `kit.py`, `web/tree.py`; the editor's fields.
- `web/client/src/` (an `icons.ts` drawing icons on the canvas, `grid.ts`, `kit/Map.svelte`, `protocol.ts`), the bundle.
- Data: `data/settings/base/icons/*.svg`, `monsters.json`, `machines.json`; a test icon in `tests/fixtures/data/`.
- Docs: `docs/manual/creatures.md`, `characters.md`, `map.md`, a new section on icons in the setting docs;
  `docs/dev/web.md`; the generated field references.
