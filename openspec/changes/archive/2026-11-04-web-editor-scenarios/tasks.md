## 0. Before starting

- [x] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md` (the editor, the world placer),
  `src/fights/present/editor/` as waves 6 and 7a left it (the map and tileset areas, `paint_text()`, the kit's
  `Map` `bindings` and `fit`, `Input`'s options, the option's tooltip, `Sized`, `scroll_to()`), the `Native` slot and
  the hooks in `src/fights/editor.py`, and the ten native modules of `src/fights/ui/editor/` (`scenarios.py`,
  `scenario_rating.py`, `tournaments.py`, `campaigns.py`, `worlds.py`, `world_placer.py`, `world_groups.py`,
  `world_arcs.py`, `npcs.py`, `mappick.py`) with `FittedMap` in `maps.py`; check which of `ScenarioDoc`,
  `TournamentDoc`, `CampaignDoc`, `WorldDoc` wave 6 already moved, and whether `web-world` is in (task 7.3)
- [x] 0.2 Recount the `tui_editor` tests per file (`uv run pytest --collect-only -q -m tui_editor`), check that they
  are the 119 of `web-editor-maps`' design.md table (its "Wave 7b" column) beside the adapter's and `test_select.py`'s,
  and keep the list in `.scratch/web-editor-scenarios/`

## 1. The kit

- [x] 1.1 `fights.present.kit`: `CodeEditor`'s `soft_wrap`; `Native` removed
- [x] 1.2 The adapter: a soft-wrapped `TextArea`; `Native` and the form registry removed
- [x] 1.3 The renderer: the protocol's code region with `wrap` (one minor version up), the client's CodeMirror
  `lineWrapping`; rebuild and commit the bundle
- [x] 1.4 Tests, one per scenario: a wrapping briefing in Textual, no native slot, a wrapping region (`web`,
  Chromium); the kept ones (a pane's title, a map in Textual, an input's options in Textual, an edit reaches the
  presenter, a stale edit dropped, Esc from the text) still pass

## 2. The rest of the map side's model out of Textual

- [x] 2.1 `fights.present.editor`: `ScenarioDoc`, `TournamentDoc`, `CampaignDoc`, `WorldDoc` where wave 6 left them,
  and every module-level function and table of the ten modules (design.md's list), re-exported where they were (the
  re-export test lists the names)
- [x] 2.2 The overlays as pure functions over `map_text()`: `placer_text()`, `world_placer_text()`, `pick_text()`,
  drawing what `ScenarioPlacer.draw()`, `WorldPlacer`'s and `PickMap`'s draw today
- [x] 2.3 The scenario, tournament, campaign and world lints on the model, the rest of wave 6's map-side lint hook in
  `blocking_errors()` removed

## 3. Scenarios on the presenter

- [x] 3.1 The scenario area: the fields, the briefing (`CodeEditor` with `soft_wrap`), the status line, the placer (a
  `Map` with the placer's bindings, `drags` while zoning, `z` / `y` / `x` by two corners or a drag), the entry list,
  the entry's, objective's and wave's fields (the sides with `suggestions`, an objective's `who` as a
  `SelectionList`), the body beside or above the list from `Sized` (`fit_scenario_body()`'s rule), undo and redo
- [x] 3.2 The rating: a context timer of `DELAY`, a worker with progress, the cache, `gen`; `render_difficulty()` in
  the right column
- [x] 3.3 The pickers (`PickScreen`, `PresetPickScreen`, `ObjectPickScreen`) on wave 6's pick presenter; the New
  scenario dialog; New, Copy, Delete, Export, Apply JSON of a scenario
- [x] 3.4 Tests, one per scenario: a slot added, a zone by a drag, a side suggested, the briefing wraps (`web`), rated
  for two, an edit while rating, a new scenario, a scenario deleted

## 4. Tournaments, campaigns, worlds and the map picker on the presenter

- [x] 4.1 The tournament area: the fields, the entrants list with a tooltip per row, the buttons, the rounds with
  their extra turns (`valid_range` 0 to `HIGH_RISK_MAX`), the lines; the participant and round pickers (dimmed
  options); New, Copy, Delete, Export
- [x] 4.2 The campaign area: the fields, the step choice and its fields and rows, the endings; the step scenario
  picker; New, Copy, Delete, Export
- [x] 4.3 The world area: the fields, the roster, the start, the maps one at a time, the world placer (a `Map` with
  its bindings, the `making` state machine with its pickers in turn, one `edit()` at the end), the details, the
  unplaced, `fit_body()`'s rule from `Sized`, the groups (`GroupFields`), the people (`NpcSection`), the stories
  (`ArcSection`), the map file and far map pickers, `open_record()` for `--open`; New, Copy, Delete, Export
- [x] 4.4 The map picker (`MapPickScreen`) as a modal presenter: the map with its marks numbered, cell and zone mode,
  Enter, a click, a drag, Esc; dismissed with the cell, the zone or None
- [x] 4.5 Tests, one per scenario: the Back Alley Cup's rounds, extra turns out of range, a fighter already in, the
  park step, the start put on the map, a person added, a story added, To town re-zoned by a drag

## 5. The Textual editor without native forms

- [x] 5.1 `src/fights/editor.py`: the `Native` components, the form registry and the hooks (`show_problems()`,
  `show_side()`, `show_help()`, `set_subtitle()`, `mark_dirty()`, `tree_added()`, `tree_removed()`, `tree_cursor()`,
  `opened()`, `cleared()`) removed; the attributes the tests and the recipes read (`scenario_form`, `world_form`,
  `entry`, ... beside wave 7a's `map_form`, `tileset_doc`, `tile_sel`) as properties over the model and the areas
- [x] 5.2 `src/fights/ui/editor/`: the ten modules reduced to re-exports, `FittedMap` kept only for the adapter;
  `panes.py`'s last map-side `EDITOR_PANELS` rows (`M` on a scenario or a world, `e`, `d`, `b`, `p`) moved to the
  presenter's `PANELS`; `docs/manual/generate.py`'s `EDITOR_MODULES` and `EDITOR_SCREENS` read the presenters'
  bindings and the maps' owner bindings only (the key reference unchanged)
- [x] 5.3 `docs/manual/screenshots.py`: the steps of `scenario-placer`, `scenario-objectives`, `scenario-difficulty`,
  `editor-tournament`, `editor-campaign` and `editor-world` through the presenter (the step choice's value,
  `world_on_city()`'s focus and `scroll_to()`, `select_entry()`), the pictures unchanged
- [x] 5.4 Tests, one per scenario: the same pictures (the fourteen shots, ids normalised), a map's form in the shell,
  a map edit marks the tree, a tileset from the presenter, a drag on the placer in Textual, no native form left; the
  highlight follows the presenter still passes; and the adapter tests of design.md (the placer's drag, the briefing's
  `TextArea` applied, a picker, the world form's `scroll_to()`)

## 6. The tests onto the harness

- [x] 6.1 Move the other 119 map-side tests one for one (`web-editor-maps`' design.md table, the "Wave 7b" column:
  `test_editor.py` 16, `test_editor_records.py` 2, `test_panel_keys_editor.py` 2, `test_editor_levels.py` 3,
  `test_editor_rules.py` 14, `test_editor_rest.py` 1, `test_editor_attitudes.py` 1, `test_editor_world_placer.py`
  21, `test_editor_tournaments.py` 18, `test_editor_roads.py` 8, `test_editor_campaigns.py` 8,
  `test_editor_worlds.py`, `test_editor_peace.py`, `test_editor_npcs.py`, `test_editor_dm.py`,
  `test_editor_arcs.py` 4 each, `test_editor_night.py` 3, `test_editor_roam.py` 2), same names and assertions, no
  marker; `test_panel_keys_editor.py`'s `every row was seen` over the presenter's `PANELS` for every kind
- [x] 6.2 `tests/tui.py`: the editor's tree helpers kept for the adapter tests only
- [x] 6.3 Test, one per scenario: no map-side test left in Textual; the counts before and after per file in the
  roadmap's parity table note (at least as many on presenters; 311 `tui_editor` before wave 6)

## 7. The web

- [x] 7.1 `editor --web`: every kind opens; the not-here-yet text and notifications removed; `--open world:NAME[/ID]`
  through `open_record()`
- [x] 7.2 Tests (`tests/test_editor_presenter.py`, `tests/test_web_editor.py`), one per scenario: a world opened from
  the command line, the entries after a field, a fresh interpreter places a slot; the kept ones (the first action in
  a tab, quitting with nothing unsaved, from a field to the tree, export stays in the page, the painter after a
  field, undo stays in the page, a fresh interpreter edits a record, a fresh interpreter paints a map) still pass, and
  the tests of the removed notices (wave 7a's a scenario not here yet and new scenario not here yet, and any of the
  `--open` notice) are dropped, a map moved in the browser kept as a tree test
- [x] 7.3 If `web-world` is in: `E` on a world screen served by the web host opens `editor --web --open
  world:<name>/<id>` in a new tab instead of a console or the command (`web-world`'s design), with its test beside
  `web-world`'s "no console to open"

## 8. Parity, speed and docs

- [x] 8.1 (in part: no new form's cell parity, superseded by web-dom-client (user, 2026-11-04); the existing cases pass) `tests/test_editor_maps_parity.py`: the layout at 200×50, 160×50 and 120×40 of the scenario, tournament,
  campaign and world forms the requirement lists, and every cell at 200×50 of those forms, a picker with a dimmed
  option, the map picker in zone mode with an anchor and the scenario with its difficulty fixed; tests, one per
  scenario: the scenario beside or above; Night Alley cell for cell and the tileset at three sizes still pass
- [x] 8.2 The browser smoke test (`web`): the placer in Chromium
- [x] 8.3 (skipped: superseded by web-dom-client (user, 2026-11-04)) `tests/bench_ui.py --editor`: the placer's rows (the placer's cursor, opening Ashford), Textual against the
  web, median and p95 beside the budget; test: the placer's rows; the numbers in the roadmap's wave 7b notes
- [x] 8.4 (skipped: superseded by web-dom-client (user, 2026-11-04)) The side-by-side page of the six scenario and world shots (`scenario-placer`, `scenario-objectives`,
  `scenario-difficulty`, `editor-tournament`, `editor-campaign`, `editor-world`) at
  `.scratch/web-editor-scenarios/parity.html`; say where it is (the user signs it off, with wave 6's and 7a's four
  each if not signed yet)
- [x] 8.5 Docs: `docs/manual/editor.md` ("In the browser": the whole editor, the not-here-yet lines gone),
  `docs/manual/command-line.md` (`editor --web` with `--open`), `uv run python docs/manual/generate.py`; no
  screenshot changes (the shots of 5.4 rerun to prove it: `uv run python docs/manual/screenshots.py --only
  editor-action editor-strength editor-object editor-folders map-painter map-levels scenario-placer legend-effects
  scenario-objectives scenario-difficulty tileset-editor editor-tournament editor-campaign editor-world`);
  `docs/dev/presenters.md` (`CodeEditor`'s `soft_wrap`, `Native` and the hooks gone), `docs/dev/ui.md` (the editor's
  whole map side in `fights.present.editor`, the placers as areas over `MapState`, `EditorApp` a shell),
  `docs/dev/web.md` (the wrapping code region, `E` opening the web editor, what bit), `docs/dev/testing.md`
  (`tui_editor` holds the adapter's tests only); the roadmap's wave 7b row, and the parity table's two editor rows
  merged into one "editor" row, ticked as design.md's "Closing the editor's rows" says
- [x] 8.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
