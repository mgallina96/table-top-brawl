## Why

Today a light is a property of a cell's legend entry (`light`, `light_color`): to hang a lamp, a map spends a cell on
it, and the grocery store's eight hanging lights are blocking cells in the middle of the aisles. A light source that
is only a light, on its own layer over the map, frees the floor, lets a map light any cell (candles on a table, a lamp
over a wall), and adds the looks a horror scene wants: torches and candles that flicker, lamps that blink at random,
coloured light.

## What Changes

- A map MAY carry a **ceiling** layer: `ceiling: {rows, legend}`, painted as the overworld `areas` are (`.` for
  none), its legend mapping a glyph to a light: `{kind: "fire" | "lamp", light: N, color?: "#rrggbb", blink?: true}`
  (`blink` for a lamp only). A map with levels gives each level its own `ceiling` rows, sharing the legend.
- A ceiling light is purely a light: it blocks no movement, no line of sight and no other light, and nothing stands
  on or interacts with it. It lights as a legend light does, from its cell's centre, on its own level.
- **Rules:** ceiling lights count in the map's light levels (`resolve.lit_cells()`: the darkness defense, the AI's
  liking for unlit cells, the terminal's unlit shade) exactly as legend lights do; a blinking lamp counts as always
  on (the blink is only how it looks, and results stay deterministic).
- **Picture:** the terminal's light map and the browser's light pass take them as any light. A `fire` light
  flickers as a fire does; a `lamp` is steady; a blinking lamp goes dark and comes back at random moments, each lamp
  on its own seeded rhythm (a new flicker kind, `blink`). `color` tints the light (coloured flames, neon).
- The fixture is not drawn in a fight (only its light shows); the map editor shows and paints the ceiling layer.
- **The map editor** gains a ceiling layer in its painter beside cells, risk and areas, and a ceiling legend panel
  to add and edit light presets (kind, radius, colour, blink).
- **The Grocery Store** trades its eight blocking hanging lights (`L`) for tiled floor under ceiling lamps of the
  same radius and colour.

## Capabilities

### New Capabilities
- `ceiling-lights`: the map's ceiling layer (its format and validation), its lights in the rules' light levels, in
  the terminal's and the browser's light (the `blink` flicker), and its layer in the map editor.

### Modified Capabilities
(none: legend lights, the light model and the light pass keep their requirements; the new kind and source are
added in `ceiling-lights`.)

## Impact

- Engine: `src/fights/engine/schema.py` (`Map.ceiling`, `Level.ceiling`, the ceiling legend entry),
  `src/fights/engine/resolve.py` (`load_map()`: the ceiling lights joined into `light_cells`, a `ceiling_lights`
  list with their kind, colour and blink for the picture), `src/fights/engine/light.py` (unchanged model).
- Presenters: `src/fights/present/map/draw.py` (`light_map()`), `src/fights/present/map/layers.py`
  (`light_field()`: the ceiling lights with their kind), the editor's map form, painter and layers
  (`src/fights/present/editor/maps.py`, `layers.py`, `mapform.py`).
- Client: `web/client/src/light.ts` (the `blink` kind), the bundle.
- Data: the Grocery Store map.
- Docs: `docs/manual/maps.md` (the ceiling layer), `docs/manual/editor.md` (painting it), `docs/dev/` (where lights
  come from).
