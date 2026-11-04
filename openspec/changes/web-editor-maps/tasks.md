## 0. Before starting

- [x] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md` (the editor, the map painter),
  `src/fights/present/editor/` and `src/fights/present/map/` as waves 6 and 3 left them, the `Native` slot and the
  hooks in `src/fights/editor.py`, and the map and tileset modules of `src/fights/ui/editor/` (`maps.py`,
  `legend.py`, `layers.py`, `tiles.py`) with what the ten native modules of wave 7b import from them; check which of
  the map-side docs (`MapDoc`, `TilesetDoc`, ...) wave 6 already moved, and whether `web-fight` added an option's
  tooltip
- [x] 0.2 Recount the `tui_editor` tests per file (`uv run pytest --collect-only -q -m tui_editor`), check that the
  map side's are design.md's 196 and that this change's are its 76 (the "Moves here" column), and keep both lists in
  `.scratch/web-editor-maps/`

## 1. The kit

- [x] 1.1 `fights.present.kit`: `Input`'s `max_length`, `suggestions` and `valid_range`; an `OptionList` option's
  `tooltip`; `Map`'s `bindings` and `fit`; a component's `report_size`; events `Sized` (and `Changed` carrying
  validity); `Native` kept
- [x] 1.2 `behave`: `max_length`, the suggestion (case-insensitive, `right` at the end takes it), the range's
  validity, an option row's tooltip on hover; `keys.route()`: a focused map's owner bindings before `MAP_BINDINGS`,
  `map.<action>` to the map's own action; `fit` on `MapState` (the window from the content size, the cursor kept on
  blur)
- [x] 1.3 The context: `scroll_to(id, top)` in the adapter, the web host and the harness; `Sized` from the adapter's
  resize, from the layout engine in the web host and the harness, two layout passes at most per event; a focused
  component scrolled into view
- [x] 1.4 The adapter: `Input` with `max_length`, `SuggestFromList` and `Integer`; an option's tooltip (as
  `PeopleList` does); a `MapView` with the owner's bindings; `Native` and the form registry kept for the four native
  forms
- [x] 1.5 The renderer: a suggestion drawn dim, an input drawn `-invalid`, an option's tooltip
- [x] 1.6 Tests, one per scenario: an input's options in Textual, a suggestion taken, two characters at most, out of
  range, a row's tooltip (parity: Textual's widget and `behave` with the same keys), the placer's z and v, a fitted
  window, beside then above, the placer scrolled to the top (harness and adapter, on a presenter of the tests' own);
  the kept ones (a pane's title, a map in Textual, a native widget kept, forty nodes, letters in a number) still pass

## 2. The map and tileset model out of Textual

- [x] 2.1 `fights.present.editor`: `MapDoc`, `TilesetDoc` and their undo where wave 6 left them (`_SourceDoc`,
  `_WholeDocUndo`), `layers.py` whole, and every module-level function and table of `maps.py`, `legend.py` and
  `tiles.py` (design.md's list), re-exported where they were (the re-export test lists the names); `FittedMap` stays
  in `maps.py` for wave 7b's native placers
- [x] 2.2 The painter's overlays as a pure function over `map_text()`: `paint_text()`, drawing what
  `MapPainter.draw()` draws today
- [ ] 2.3 The map and tileset lints on the model, replacing their part of wave 6's map-side lint hook in
  `blocking_errors()` (the other kinds' part kept)

## 3. Maps and tilesets on the presenter

- [ ] 3.1 The map area: the fields (name, tags, width and height on Enter, dark), the status line, the painter (a
  `Map` with the painter's bindings: `space`, `enter`, `escape`, `r`, `o`, `minus`, `e`, the digits; strokes, the anchor,
  the eyedropper), undo and redo, the palette, the legend panel with ids for its fields and every `_legend_*` setter,
  `+ add feature`, the layer bar and the area panel, the level bar (select, `+`, edit, move, remove), the summary in
  the right column
- [ ] 3.2 The legend dialog (`LegendDetailScreen`: the effect rows with wave 6's condition list, the spent name, the
  light, the problems, Apply and Cancel) and the New map dialog as modal presenters; New, Copy, Delete (with
  `fights_on()` and `used_by()`), Export and Apply JSON of a map
- [ ] 3.3 The tileset area: the fields, the preview, the tile list with New, Copy, Rename and Delete (wave 6's `Ask`
  presenter), the tile's fields with their swatches, the rule rows in their collapsibles, the colours, undo and redo,
  New, Copy, Delete of a tileset
- [ ] 3.4 Tests, one per scenario: an outline on Night Alley, undo and redo of a fill, the eyedropper, a click paints,
  a cost changed, a taken glyph, the pressure plate's effects, a risk digit, a level added, a table's colour, a tile's
  glyph is two characters, a new map, a map too small for walls, a map a scenario uses

## 4. The Textual editor with the map and tileset forms from the presenter

- [ ] 4.1 `src/fights/editor.py`: the `map` and `tileset` `Native` components and their registration removed, the
  map and tileset forms' calls of the hooks replaced by the areas' writes (the hooks kept for the scenario,
  tournament, campaign and world forms and the map picker); `map_form`, `tileset_doc`, `tile_sel` as properties over
  the model and the areas
- [ ] 4.2 `src/fights/ui/editor/`: `maps.py` (but `FittedMap`), `legend.py`, `layers.py` and `tiles.py` reduced to
  re-exports; `panes.py`'s `EDITOR_PANELS` rows of these forms (`M` on a map, `g`, `T`, `R`) moved to the
  presenter's `PANELS`, the native forms' rows (`M` on a scenario or a world, `e`, `d`, `b`, `p`) kept;
  `docs/manual/generate.py`'s `EDITOR_MODULES` and `EDITOR_SCREENS` read the painter's owner bindings from the
  presenter (the key reference unchanged)
- [ ] 4.3 `docs/manual/screenshots.py`: the steps of `map-painter`, `map-levels`, `legend-effects` and
  `tileset-editor` through the presenter (`select_level()`, `legend_more()`, `tile()`), the pictures unchanged
- [ ] 4.4 Tests, one per scenario: the same pictures (the fourteen editor shots, ids normalised), a map's form in the
  shell, a map edit marks the tree, a tileset from the presenter; the highlight follows the presenter still passes;
  and the adapter tests of design.md (the painter drawn by a `MapView`, the legend dialog)

## 5. The tests onto the harness

- [ ] 5.1 Move the maps' and tilesets' 76 tests one for one (design.md's table, the "Moves here" column:
  `test_editor.py` 34, `test_editor_records.py` 2, `test_panel_keys_editor.py` 3, `test_editor_settings.py` 2,
  `test_editor_levels.py` 18, `test_editor_rules.py` 4, `test_editor_tilesets.py` 11, `test_editor_rest.py` 2), same
  names and assertions, no marker; `test_panel_keys_editor.py`'s `every row was seen` over the presenter's `PANELS`
  and `panes.py`'s remaining rows
- [ ] 5.2 Test, one per scenario: no map or tileset test left in Textual; the counts before and after per file in the
  roadmap's wave 7a notes (at least as many on presenters; wave 7b's 119 still `tui_editor`)

## 6. The web

- [ ] 6.1 `editor --web`: maps and tilesets open; the not-here-yet text and notifications narrowed to scenarios,
  tournaments, campaigns and worlds (`--open` still notifies); the client's guard for ctrl+z and ctrl+y outside a
  client-edited text; rebuild and commit the bundle
- [ ] 6.2 Tests (`tests/test_editor_presenter.py`, `tests/test_web_editor.py`), one per scenario: the painter after a
  field, undo stays in the page (`web`), a fresh interpreter paints a map, a scenario not here yet, new scenario not
  here yet; the kept ones (the first action in a tab, quitting with nothing unsaved, from a field to the tree, export
  stays in the page, a fresh interpreter edits a record, a map moved in the browser) still pass, and wave 6's tests
  of a map and New map not here yet replaced by the scenario ones

## 7. Parity, speed and docs

- [ ] 7.1 `tests/test_editor_maps_parity.py`: the layout at 200×50, 160×50 and 120×40 of the map form (Night Alley,
  the Two Level Loft on its mezzanine) and the tileset form, and every cell at 200×50 of those forms, the legend
  dialog and the New map dialog; tests, one per scenario: Night Alley cell for cell, the tileset at three sizes
- [x] 7.2 The browser smoke test (`web`): the painter in Chromium
- [ ] 7.3 `tests/bench_ui.py --editor`: the painter's rows (the painter's cursor, a stroke, an outline, opening Night
  Alley, the tile list's cursor), Textual against the web, median and p95 beside the budget; test: the painter's rows;
  the numbers in the roadmap's wave 7a notes
- [ ] 7.4 The side-by-side page of the four map and tileset shots (`map-painter`, `map-levels`, `legend-effects`,
  `tileset-editor`) at `.scratch/web-editor-maps/parity.html`; say where it is (the user signs it off, with wave 6's
  four if not signed yet)
- [ ] 7.5 Docs: `docs/manual/editor.md` ("In the browser": maps and tilesets; the not-here-yet lines for scenarios,
  tournaments, campaigns and worlds), `uv run python docs/manual/generate.py`; no screenshot changes (the shots of 4.4
  rerun to prove it: `uv run python docs/manual/screenshots.py --only editor-action editor-strength editor-object
  editor-folders map-painter map-levels scenario-placer legend-effects scenario-objectives scenario-difficulty
  tileset-editor editor-tournament editor-campaign editor-world`); `docs/dev/presenters.md` (a map's owner bindings
  and `fit`, `Sized` and `scroll_to()`, `Input`'s options, an option's tooltip), `docs/dev/ui.md` (the map and
  tileset forms in `fights.present.editor`, the painter as an area over `MapState`, the native forms left for wave
  7b), `docs/dev/web.md` (what bit), `docs/dev/testing.md` (the counts moved, the 119 left); the roadmap's wave 7a
  row and notes (the parity table's map-side editor row stays open for wave 7b)
- [ ] 7.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
