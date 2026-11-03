## 0. Before starting

- [ ] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md` (the editor, the map painter, the world
  placer), `src/fights/present/editor/` and `src/fights/present/map/` as waves 6 and 3 left them, the `Native` slot
  and the hooks in `src/fights/editor.py`, and the thirteen map-side modules of `src/fights/ui/editor/` (`maps.py`,
  `legend.py`, `layers.py`, `tiles.py`, `scenarios.py`, `scenario_rating.py`, `tournaments.py`, `campaigns.py`,
  `worlds.py`, `world_placer.py`, `world_groups.py`, `world_arcs.py`, `npcs.py`, `mappick.py`); check which of the
  map-side docs (`MapDoc`, `ScenarioDoc`, ...) wave 6 already moved, and whether `web-fight` added an option's tooltip
- [ ] 0.2 Recount the `tui_editor` tests per file (`uv run pytest --collect-only -q -m tui_editor`), check that they
  are the map side's 196 of design.md's table, and keep the list in `.scratch/web-editor-maps/`
- [ ] 0.3 If the user chose to split the wave (design.md's first open question): sections 2 and 3 with the kit of
  section 1 are the first change, sections 4 and 5 the second, and `Native` and the hooks (6.1) go in the second

## 1. The kit

- [ ] 1.1 `fights.present.kit`: `Input`'s `max_length`, `suggestions` and `valid_range`; an `OptionList` option's
  `tooltip`; `CodeEditor`'s `soft_wrap`; `Map`'s `bindings` and `fit`; a component's `report_size`; `Native` removed;
  events `Sized` (and `Changed` carrying validity)
- [ ] 1.2 `behave`: `max_length`, the suggestion (case-insensitive, `right` at the end takes it), the range's
  validity, an option row's tooltip on hover; `keys.route()`: a focused map's owner bindings before `MAP_BINDINGS`,
  `map.<action>` to the map's own action; `fit` on `MapState` (the window from the content size, the cursor kept on
  blur)
- [ ] 1.3 The context: `scroll_to(id, top)` in the adapter, the web host and the harness; `Sized` from the adapter's
  resize, from the layout engine in the web host and the harness, two layout passes at most per event; a focused
  component scrolled into view
- [ ] 1.4 The adapter: `Input` with `max_length`, `SuggestFromList` and `Integer`; an option's tooltip (as
  `PeopleList` does); a soft-wrapped `TextArea`; a `MapView` with the owner's bindings; `Native` and the form registry
  removed
- [ ] 1.5 The renderer: a suggestion drawn dim, an input drawn `-invalid`, an option's tooltip; the protocol's code
  region with `wrap` (one minor version up), the client's CodeMirror `lineWrapping`; rebuild and commit the bundle
- [ ] 1.6 Tests, one per scenario: an input's options in Textual, a suggestion taken, two characters at most, out of
  range, a row's tooltip (parity: Textual's widget and `behave` with the same keys), the placer's z and v, a fitted
  window, beside then above, the placer scrolled to the top (harness and adapter), a wrapping region (`web`,
  Chromium); the kept ones (a pane's title, a map in Textual, forty nodes, letters in a number, an edit reaches the
  presenter, a stale edit dropped, Esc from the text) still pass

## 2. The map side's model out of Textual

- [ ] 2.1 `fights.present.editor`: the map-side docs and their undo where wave 6 left them (`MapDoc`, `ScenarioDoc`,
  `TournamentDoc`, `CampaignDoc`, `WorldDoc`, `TilesetDoc`, `_SourceDoc`, `_WholeDocUndo`), `layers.py` whole, and
  every module-level function and table of the thirteen modules (design.md's list), re-exported where they were (the
  re-export test lists the names)
- [ ] 2.2 The overlays as pure functions over `map_text()`: `paint_text()`, `placer_text()`, `world_placer_text()`,
  `pick_text()`, drawing what `MapPainter.draw()`, `ScenarioPlacer.draw()`, `WorldPlacer`'s and `PickMap`'s draw today
- [ ] 2.3 The lints on the model (map, scenario, tileset, tournament, campaign, world), replacing wave 6's map-side
  lint hook in `blocking_errors()`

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

## 4. Scenarios on the presenter

- [ ] 4.1 The scenario area: the fields, the briefing (`CodeEditor` with `soft_wrap`), the status line, the placer (a
  `Map` with the placer's bindings, `drags` while zoning, `z` / `y` / `x` by two corners or a drag), the entry list,
  the entry's, objective's and wave's fields (the sides with `suggestions`, an objective's `who` as a
  `SelectionList`), the body beside or above the list from `Sized` (`fit_scenario_body()`'s rule), undo and redo
- [ ] 4.2 The rating: a context timer of `DELAY`, a worker with progress, the cache, `gen`; `render_difficulty()` in
  the right column
- [ ] 4.3 The pickers (`PickScreen`, `PresetPickScreen`, `ObjectPickScreen`) on wave 6's pick presenter; the New
  scenario dialog; New, Copy, Delete, Apply JSON of a scenario
- [ ] 4.4 Tests, one per scenario: a slot added, a zone by a drag, a side suggested, rated for two, an edit while
  rating

## 5. Tournaments, campaigns, worlds and the map picker on the presenter

- [ ] 5.1 The tournament area: the fields, the entrants list with a tooltip per row, the buttons, the rounds with
  their extra turns (`valid_range` 0 to `HIGH_RISK_MAX`), the lines; the participant and round pickers (dimmed
  options); New, Copy, Delete
- [ ] 5.2 The campaign area: the fields, the step choice and its fields and rows, the endings; the step scenario
  picker; New, Copy, Delete
- [ ] 5.3 The world area: the fields, the roster, the start, the maps one at a time, the world placer (a `Map` with
  its bindings, the `making` state machine with its pickers in turn, one `edit()` at the end), the details, the
  unplaced, `fit_body()`'s rule from `Sized`, the groups (`GroupFields`), the people (`NpcSection`), the stories
  (`ArcSection`), the map file and far map pickers, `open_record()` for `--open`; New, Copy, Delete
- [ ] 5.4 The map picker (`MapPickScreen`) as a modal presenter: the map with its marks numbered, cell and zone mode,
  Enter, a click, a drag, Esc; dismissed with the cell, the zone or None
- [ ] 5.5 Tests, one per scenario: the Back Alley Cup's rounds, extra turns out of range, a fighter already in, the
  park step, the start put on the map, a person added, a story added, To town re-zoned by a drag

## 6. The Textual editor without native forms

- [ ] 6.1 `src/fights/editor.py`: the `Native` components, the form registry and the hooks (`show_problems()`,
  `show_side()`, `show_help()`, `set_subtitle()`, `tree_added()`, `tree_removed()`, `tree_cursor()`, `opened()`,
  `cleared()`) removed; the attributes the tests and the recipes read (`map_form`, `scenario_form`, `world_form`,
  `tileset_doc`, `tile_sel`, `entry`, ...) as properties over the model and the areas
- [ ] 6.2 `src/fights/ui/editor/`: the thirteen modules reduced to re-exports; `panes.py`'s map-side `EDITOR_PANELS`
  rows (`M`, `g`, `e`, `d`, `b`, `p`, `T`, `R`) moved to the presenter's `PANELS`; `docs/manual/generate.py`'s
  `EDITOR_MODULES` and `EDITOR_SCREENS` read the presenters' bindings and the maps' owner bindings (the key reference
  unchanged)
- [ ] 6.3 `docs/manual/screenshots.py`: the editor recipes' steps through the presenter (`select_level()`, the step
  choice's value, `world_on_city()`'s focus and `scroll_to()`, `legend_more()`, `tile()`, `select_entry()`), the
  pictures unchanged
- [ ] 6.4 Tests, one per scenario: the same pictures (the fourteen shots, ids normalised), a map's form in the shell,
  a map edit marks the tree, a drag on the placer in Textual, no native form left; the highlight follows the presenter
  still passes; and the adapter tests of design.md (the painter drawn by a `MapView`, the legend dialog, the
  briefing's `TextArea` applied, a picker, the world form's `scroll_to()`)

## 7. The tests onto the harness

- [ ] 7.1 Move the map side's 195 tests one for one (design.md's table: `test_editor.py`, `test_editor_records.py`,
  `test_panel_keys_editor.py`, `test_editor_settings.py`, `test_editor_attitudes.py`, `test_editor_world_placer.py`,
  `test_editor_levels.py`, `test_editor_tournaments.py`, `test_editor_rules.py`, `test_editor_tilesets.py`,
  `test_editor_roads.py`, `test_editor_campaigns.py`, `test_editor_worlds.py`, `test_editor_peace.py`,
  `test_editor_npcs.py`, `test_editor_dm.py`, `test_editor_arcs.py`, `test_editor_rest.py`, `test_editor_night.py`,
  `test_editor_roam.py`), same names and assertions, no marker; `test_panel_keys_editor.py`'s `every row was seen`
  over the presenter's `PANELS` for every kind
- [ ] 7.2 `tests/tui.py`: the editor's tree helpers kept for the adapter tests only
- [ ] 7.3 Test, one per scenario: no map-side test left in Textual; the counts before and after per file in the
  roadmap's parity table note (at least as many on presenters; 311 `tui_editor` before wave 6)

## 8. The web

- [ ] 8.1 `editor --web`: every kind opens; the not-here-yet text and notifications removed; `--open world:NAME[/ID]`
  through `open_record()`; the client's guard for ctrl+z and ctrl+y outside a client-edited text
- [ ] 8.2 Tests (`tests/test_editor_presenter.py`, `tests/test_web_editor.py`), one per scenario: a world opened from
  the command line, the painter after a field, undo stays in the page (`web`), a fresh interpreter paints a map, the
  briefing wraps (`web`); the kept ones (the first action in a tab, quitting with nothing unsaved, from a field to the
  tree, export stays in the page, a fresh interpreter edits a record) still pass, and wave 6's tests of the removed
  notices are dropped

## 9. Parity, speed and docs

- [ ] 9.1 `tests/test_editor_maps_parity.py`: the layout at 200×50, 160×50 and 120×40 of the forms the requirement
  lists, and every cell at 200×50 of those forms and dialogs; tests, one per scenario: Night Alley cell for cell, the
  scenario beside or above
- [ ] 9.2 The browser smoke test (`web`): the painter and the placer in Chromium
- [ ] 9.3 `tests/bench_ui.py --editor`: the map side's rows (the painter's cursor, a stroke, an outline, opening
  Night Alley, the placer's cursor, opening Ashford, the tile list's cursor), Textual against the web, median and p95
  beside the budget; test: the map side's rows; the numbers in the roadmap's wave 7 notes
- [ ] 9.4 The side-by-side page of the ten map-side shots (`map-painter`, `map-levels`, `scenario-placer`,
  `legend-effects`, `scenario-objectives`, `scenario-difficulty`, `tileset-editor`, `editor-tournament`,
  `editor-campaign`, `editor-world`) at `.scratch/web-editor-maps/parity.html`; say where it is (the user signs it
  off, with wave 6's four if not signed yet)
- [ ] 9.5 Docs: `docs/manual/editor.md` ("In the browser": the whole editor, the not-here-yet lines gone),
  `docs/manual/command-line.md` (`editor --web` with `--open`), `uv run python docs/manual/generate.py`; no
  screenshot changes (the shots of 6.4 rerun to prove it: `uv run python docs/manual/screenshots.py --only
  editor-action editor-strength editor-object editor-folders map-painter map-levels scenario-placer legend-effects
  scenario-objectives scenario-difficulty tileset-editor editor-tournament editor-campaign editor-world`);
  `docs/dev/presenters.md` (a map's owner bindings and `fit`, `Sized` and `scroll_to()`, `Input`'s options, `Native`
  and the hooks gone), `docs/dev/ui.md` (the editor's map side in `fights.present.editor`, the painter and the world
  placer as areas over `MapState`, `EditorApp` a shell), `docs/dev/web.md` (the wrapping code region, what bit),
  `docs/dev/testing.md` (`tui_editor` holds the adapter's tests only); the roadmap's wave 7 row, and the parity
  table's two editor rows merged into one "editor" row, ticked as design.md's "Closing the editor's rows" says
- [ ] 9.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
