## Why

Wave 7a of `next_features/10_web_v3_roadmap.md`, the first of the wave's two changes (`web-editor-scenarios`, wave 7b,
is the second). `web-editor-records` (wave 6) put the editor's shell and its record half (actions, sheets, creatures,
objects) on presenters; the map side stayed native. Six forms (`MapForm`, `TilesetForm`, `ScenarioForm`,
`TournamentForm`, `CampaignForm`, `WorldForm`) and the map picker still live in Textual widgets, mounted in the
presenter's `Native` slot and reaching the shared state through the app's hooks; the browser shows "Maps aren't in
the web version yet". This change moves the two forms that edit a map's cells and their looks: the map form (the
painter, the palette and the legend panel, the layer and level bars, the legend dialog, New map) and the tileset form,
from `src/fights/ui/editor/maps.py`, `legend.py`, `layers.py` and `tiles.py` (about 3,650 lines), onto presenters,
draws them in the browser as Textual draws them, and adds the kit and context pieces the map side's forms need. The
scenario, tournament, campaign and world forms and the map picker stay in the `Native` slot until wave 7b.

## What Changes

- **The map and tileset model free of Textual** (`fights.present.editor`): the pure halves of `maps.py`, `legend.py`,
  `tiles.py` and `ui/editor/layers.py` whole move beside wave 6's model (`new_map_data()`, `rect_cells()`,
  `outline_cells()`, `line_cells()`, `paint_grid()`, `stacked_rows()`, `level_names()`, `resolved_tile()`,
  `between_problem()`, `effect_canon()`, `preview_text()`, `colour_ok()`, the legend's and the tileset's checks and
  setters, ...), and the two forms' logic becomes areas of the editor presenter on plain values: the map area (the
  painter's tools and anchor, the palette, the legend panel, layers, levels, size, undo and redo) and the tileset area
  (the fields, the preview, the tile list, the rules, the colours), with their New / Copy / Delete / Export. The old
  modules re-export every name the code and the tests use.
- **The painter on `MapState`**: a `Map` component with the painter's keys (`space`, `enter`, `escape`, `r`, `o`,
  `minus`, `e`, the digits) ahead of `MAP_BINDINGS`, as `MapPainter.BINDINGS` override `MapView`'s today, a window
  fitted to its region (`FittedMap.fit()`), and its overlays (the anchor's preview, the layer tints, the risk heat)
  drawn into the map's text, as its `draw()` does.
- **The dialogs as modal presenters**: New map and the legend dialog (`LegendDetailScreen` with its effect rows); New
  tileset and New tile on wave 6's `Ask` presenter.
- **Kit additions** (small, no new widget family), all here so that wave 7b is forms only: `Input` gains
  `max_length` (the glyphs), `suggestions` (Textual's `SuggestFromList`, case-insensitive) and an integer range
  (Textual's `Integer` validator, drawn invalid as Textual draws it); an `OptionList` option gains a `tooltip`; a
  `Map` gains `bindings` and `fit`; a component may report its laid-out size (`Sized`), and the context gains
  `scroll_to()`. The suggestions, the range, the tooltip, `Sized` and `scroll_to()` have their first forms in wave 7b
  (the sides, a round's extra turns, the entrants, the scenario and world bodies, the world form) and their parity
  tests here. `CodeEditor`'s `soft_wrap`, which only the scenario's briefing needs, is wave 7b's. No swatch grid or
  colour picker: the tileset's swatches are `Static`s with a background and colours are typed `#rrggbb`, as today.
- **The `Native` slot and the hooks stay** for the scenario, tournament, campaign and world forms and the map picker;
  the map and tileset forms are no longer registered in it and use no hook. Their panel keys (`M` on a map, `g`, `T`,
  `R`) move from `ui/editor/panes.py` to the presenter's `PANELS`.
- **Maps and tilesets in the browser**: they open, edit, save, and New / Copy / Delete / Export act on them; the
  not-here-yet notices keep covering scenarios, tournaments, campaigns and worlds, and `--open`.
- **Parity**: the layout and every cell of the map form (Night Alley, the Two Level Loft's upper level), the legend
  dialog, New map and the tileset form equal Textual's; the side-by-side page for the four map and tileset shots
  (`map-painter`, `map-levels`, `legend-effects`, `tileset-editor`); a browser smoke test of the painter (keys, a
  click); `tests/bench_ui.py --editor` gains the painter's and the tile list's rows. 76 of the map side's 195
  `tui_editor` tests move to the presenter harness, counted per file before and after. The parity table's map-side
  editor row stays open until wave 7b closes it.

## Capabilities

### New Capabilities

None: `web-editor` is new in wave 6's delta; this change modifies and adds to it.

### Modified Capabilities

- `web-editor`: maps in the browser (the painter, the palette and the legend, layers and levels), tilesets, New /
  Copy / Delete / Export of maps, tilesets and tiles, the map and tileset panel keys and undo, their cell parity,
  their tests counted, their speed; the not-here-yet notices narrowed to scenarios, tournaments, campaigns and worlds.
- `editor`: the Textual editor runs the map and tileset forms from the presenter; the other map-side forms stay native
  in the `Native` slot; the shots unchanged.
- `ui-presenters`: `Input`'s `max_length`, suggestions and integer range, an option's tooltip, `Map`'s `bindings` and
  `fit`, a component's size and `scroll_to()`; their behaviours held to Textual's.

## Dependencies

`web-mapview` (wave 3: `fights.present.map`, `MapState`, the `Map` component) and `web-editor-records` (wave 6: the
editor's model, presenter, kit components, `Native`, `editor --web`), both merged and archived before this one is.
Independent of waves 4 and 5 beyond the kit pieces whoever lands first adds (`Select`, `Checkbox`, a tooltip). Comes
before `web-editor-scenarios` (wave 7b), which builds on this change's kit, model and requirements.

## Impact

- New: `src/fights/present/editor/` gains `maps.py`, `legend.py`, `layers.py`, `tiles.py` (the implementer may cut
  differently); `tests/test_editor_maps_parity.py`; the painter's smoke and scenarios in `tests/test_web_editor.py`.
- Changed: `src/fights/editor.py` (the map and tileset forms no longer registered; `map_form`, `tileset_doc`,
  `tile_sel` as properties), `src/fights/ui/editor/` (`maps.py`, `legend.py`, `layers.py`, `tiles.py` reduced to
  re-exports; `panes.py` without the map and tileset panels), `src/fights/present/` (`kit.py`, `events.py`,
  `behave.py`, `keys.py`, `presenter.py`, `layout.py`, `render.py`), `src/fights/ui/presenter_host.py` (the kit
  additions), `src/fights/web/host.py` (`Sized`, `scroll_to()`), `web/client/` (the guard for ctrl+z and ctrl+y) and
  the committed bundle, `tests/present.py`, `tests/bench_ui.py`, the eight test files of the moved tests,
  `docs/manual/screenshots.py` (the map and tileset recipes' steps through the presenter), `docs/manual/generate.py`
  (`EDITOR_MODULES`, `EDITOR_SCREENS` read the painter's bindings from the presenter).
- Docs: `docs/manual/editor.md` ("In the browser": maps and tilesets), `docs/dev/presenters.md`, `docs/dev/ui.md` (the
  map and tileset forms in `fights.present.editor`), `docs/dev/web.md`, `docs/dev/testing.md`, the roadmap's wave 7a
  row.
