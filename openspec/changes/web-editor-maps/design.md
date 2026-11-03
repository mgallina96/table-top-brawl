## Context

Wave 7 of `next_features/10_web_v3_roadmap.md`, after `web-mapview` (wave 3) and `web-editor-records` (wave 6). What
exists once both are in:

- The editor's shell and record half on presenters: `fights.present.editor` (`EditorModel`, the tree by node id,
  `Folders`, `Inherit`, the field specs and `codec`, the step lists), `EditorPresenter` in `EditorProgram`, the kit's
  `Tree`, `Tabs`, `Switcher`, `Collapsible`, `CodeEditor`, `Grid` and `Native`, `uv run editor --web`. In `#forms`
  six `Native` components (`map`, `tileset`, `scenario`, `tournament`, `campaign`, `world`) hold the native forms in
  Textual and the not-here-yet line in the browser; the forms reach the shared state through the app's hooks
  (`show_problems()`, `show_side()`, `show_help()`, `set_subtitle()`, `mark_dirty()`, `tree_added()`,
  `tree_removed()`, `tree_cursor()`, `opened()`, `cleared()`).
- The map's logic free of Textual: `fights.present.map` (`map_text()`, `draw_cell()`, `Viewport`, `overview_text()`,
  `MAP_BINDINGS`), `MapState` (cursor, window, pans, overview, levels, the mouse, `drags` and `ZoneMarked`, the
  anchor dropped on a level change, the cursor kept on blur), the kit's `Map` with its events (`MapPicked`,
  `MapCleared`, `FighterClicked`, `ZoneMarked`, `CellHovered`). `FittedMap` and its subclasses delegate to a
  `MapState` but are still widgets.
- The map side's Textual code (counted 2026-11-03): `ui/editor/maps.py` 2,122 lines (`FittedMap`, `MapPainter`,
  `LegendPanel`, `NewMapScreen`, `LevelBar`, `MapForm`), `legend.py` 373 (`EffectRow`, `LegendDetailScreen`),
  `layers.py` 118 (pure), `tiles.py` 1,038 (`RuleRow`, `TileList`, `TilesetForm`), `scenarios.py` 2,378
  (`ScenarioPlacer`, `PickScreen`, `PresetPickScreen`, `ObjectPickScreen`, `NewScenarioScreen`, `ScenarioForm`),
  `scenario_rating.py` 231 (`ScenarioRating`: a thread worker 0.6 s after the last edit, `gen`, a cache by content),
  `tournaments.py` 893 (`PeopleList`, `DimPickScreen`, `ParticipantPickScreen`, `RoundPickScreen`,
  `TournamentForm`), `campaigns.py` 883 (`StepScenarioPickScreen`, `CampaignForm`), `worlds.py` 1,616
  (`MapFilePickScreen`, `FarMapPickScreen`, `WorldForm`), `world_placer.py` 208 (`WorldPlacer`), `world_groups.py` 228
  (`GroupFields`), `world_arcs.py` 274 (`ArcSection`), `npcs.py` 338 (`NpcSection`), `mappick.py` 228 (`Mark`,
  `PickMap`, `MapPickScreen`). The record half's `FolderPickScreen` already subclasses `DimPickScreen` (wave 6 made
  the pick presenter for it).
- The widgets they use: `Input` (compact; `max_length=1` for a legend glyph, 2 for a tile's glyph; `type="integer"`;
  `SuggestFromList` for the sides; `Integer(0, HIGH_RISK_MAX)` on a round's extra turns), `Select`, `Tick`, `Button`,
  `Label`, `Static` (the status lines, the previews, the swatches), `OptionList` (the palette, the entries, the tiles,
  the people with a tooltip per row through `PeopleList`), `SelectionList` (an objective's `who`), `ContentSwitcher`,
  `Collapsible` (the tileset's rules and colours), one `TextArea` (`#scn-briefing`, `soft_wrap=True`), and the
  `FittedMap` subclasses. Three forms lay out by their own size: `FittedMap.fit()` (the window from
  `content_size`), `ScenarioForm.fit_scenario_body()` and `WorldForm.fit_body()` (the placer beside the list when the
  map and the list fit, else above it).
- The tests: after wave 6, 196 `tui_editor` tests are the map side's (the table below); the ten map-side shots of
  `docs/manual/screenshots.py` (`map-painter`, `map-levels`, `scenario-placer`, `legend-effects`,
  `scenario-objectives`, `scenario-difficulty`, `tileset-editor`, `editor-tournament`, `editor-campaign`,
  `editor-world`) drive the forms' widgets in their steps (`app.map_form.level_bar().select_level(1)`,
  `query_one("#cp-step", Select)`, `world_on_city()`'s `placer.focus()` and `scroll_to_widget()`).

## Goals / Non-Goals

**Goals:**

- One implementation of every editor form, run by the Textual editor and the browser alike; no native slot left.
- The map side at parity in the browser (cells, tests on presenters, a browser smoke test, the sign-off, the speed),
  which closes the editor's rows of the parity table.
- `EditorApp` a shell: after this change nothing in `src/fights/ui/editor/` holds editor logic, so the cut-over
  deletes it whole.

**Non-Goals:**

- New editor features: painting by dragging the mouse, a colour picker, a tileset swatch grid, images. The rule above
  all the others is parity; they are v3.x.
- Any change to a field, a key, a message, a lint, a file's format or the order the forms show things in.
- The light theme.

## Decisions

**The forms become areas of the editor presenter, not presenters of their own.** As wave 6's record forms are:
each map-side form is an area object (`MapArea`, `TilesetArea`, `ScenarioArea`, `TournamentArea`, `CampaignArea`,
`WorldArea`, with `GroupFields`, `ArcSection` and `NpcSection` as parts of the world's) that `EditorPresenter` owns.
An area holds the form's state (the selected entry, glyph, tool, layer, level, tile, step, map shown), builds its
subtree of the Form tab under the form's id (`form-map`, `form-tileset`, `form-scenario`, `form-tournament`,
`form-campaign`, `form-world`) with the same widget ids it has today (`map-name`, `palette`, `painter`, `entries`,
`placer`, `wd-placer`, `tn-people`, `ts-tiles`, `cp-step`, ...), and answers the events whose ids it owns. What the
hooks did becomes plain writes on the presenter's state (its problems, side text, help line, sub-title, the model's
dirty marks and the tree, rebuilt from the model), so the hooks, `Native` and the app's form registry are removed.
The pure halves move to `fights.present.editor` beside wave 6's model: `MapDoc`, `ScenarioDoc`, `TournamentDoc`,
`CampaignDoc`, `WorldDoc`, `TilesetDoc` and their undo (`_SourceDoc`, `_WholeDocUndo`) where wave 6 left them in
`ui/editor/docs.py`; `ui/editor/layers.py` whole; and every module-level function and table of the thirteen modules
(`new_map_data()`, `rect_cells()`, `paint_grid()`, `stacked_rows()`, `level_names()`, `resolved_tile()`,
`between_problem()`, `effect_canon()`, `preview_text()`, `colour_ok()`, `objective_words()`, `wave_lines()`,
`where_text()`, `answers_text()`, `parse_answers()`, `render_difficulty()`, `rounds_line()`, `playoff_line()`,
`when_text()`, `parse_when()`, `flags_text()`, `free_id()`, `Mark`, `mark_cells()`, `mark_numbers()`, `marks_at()`,
`describe_marks()`, ...). The old modules re-export every moved name (the test wave 6 wrote that lists them grows).

**The placers are `Map` components with their owner's keys.** Today `MapPainter`, `ScenarioPlacer`, `WorldPlacer` and
`PickMap` are `FittedMap` subclasses whose `BINDINGS` override `MapView`'s (Enter paints or moves an entry, Esc drops
an anchor, `z` is the zone and `v` the overview in the placers) and whose `draw()` adds overlays. Each becomes a
`K.Map(id, ..., bindings=[...], fit=True)` built by its area: `bindings` are `keys.Binding` rows (the same keys,
descriptions and `show` as today's `BINDINGS`, so the footer, the keys screen and the manual's reference read them)
whose action is the area's (`paint`, `tool('fill')`, `add('fighters')`, `key('place')`) or the map's own
(`map.overview` for the placers' `v`); the router tries them before `MAP_BINDINGS`, Textual's order for a subclass's
bindings. Enter and Esc reach the area as `MapPicked` and `MapCleared`, as wave 3 specifies. The overlays are pure
functions of the area's state over `map_text()`: `paint_text()` (the anchor's preview cells, the risk heat and the
area tints on their layers, every cell a cursor cell), `placer_text()` (the presets in side colours, the slots as S1,
S2, the objects by the tileset's rules, the zones shaded, the selection on `SELECT_BG`, the selected wave on
`WAVE_BG`, the zone being marked), `world_placer_text()` and `pick_text()` (the marks numbered by `mark_numbers()`,
`MARK_STYLE`). `drags` is the area's (`ScenarioPlacer.drags()` while zoning, the world placer while marking, the map
picker in zone mode, never the painter: its strokes are keys only, as today). `fit=True` is `FittedMap`'s window
fitted to the component's content size and refitted on a resize, the cursor kept on blur (wave 3's flags).

**Size-driven layouts through `Sized`.** `FittedMap.fit()`, `fit_scenario_body()` and `fit_body()` read a widget's
laid-out size. A kit component may set `report_size=True`; after a layout, the host gives the presenter `Sized(id,
width, height)` for each such component whose content size changed (the Textual adapter from the widget's
`on_resize`, the web host and the harness from the layout engine's rectangles), and the presenter's next view may
depend on it (the placer beside or above the entries, its width and height, the window's size). A host lays out at
most twice for one event (the second pass's `Sized` waits for the next event), so a view that flips between two
layouts can't loop. The context also gains `scroll_to(id, top=False)` (Textual's `scroll_to_widget()`, which the world
form and the `editor-world` recipe use), and a focused component is scrolled into view in its scroll pane as
Textual does.

**The kit grows only where a widget has an option the kit lacks.** Counted in the code: no widget family the kit
lacks after wave 6. The options:

| Kit piece | Option added | Used by |
| --- | --- | --- |
| `Input` | `max_length` (refuses a key past it) | a legend glyph (1), a tile's glyph (2) |
| `Input` | `suggestions` (Textual's `SuggestFromList`, case-insensitive: the rest of the first match dim after the cursor, `right` at the end accepts it) | the sides of presets, slots and objectives |
| `Input` | `valid_range` (Textual's `Integer(min, max)`: the field drawn with the `-invalid` style while out of range) | a round's extra turns, `Integer(0, HIGH_RISK_MAX)` |
| `OptionList` option | `tooltip` (shown while the mouse is over the row) | the entrants list (`PeopleList`) |
| `CodeEditor` | `soft_wrap` (the lines wrapped at the region's width, as `TextArea(soft_wrap=True)`) | the scenario's briefing |
| `Map` | `bindings`, `fit` | the painter, the placers, the map picker |
| any | `report_size` and `Sized` | the placers, the scenario and world bodies |

Each behaviour (suggestions, `max_length`, the range, the option's tooltip) gets a parity test against Textual's
widget, as wave 6's `Tree` has. No swatch grid or colour picker: the tileset's swatches are a `Static` with a
background beside each colour field, the palette is an `OptionList`, and colours are typed `#rrggbb`, as today.

**The briefing is a wrapping code region.** The one `TextArea` of the map side is prose with `soft_wrap=True`; it
becomes a `CodeEditor` with `soft_wrap`, sent as a code region with `wrap` set, so CodeMirror wraps its lines
(`EditorView.lineWrapping`) at the region's width in cells. Textual's `TextArea` wraps at word boundaries with one
column kept for the cursor; the client's wrapping is held to it by a browser test (each visual line of a three-line
briefing starts at the character Textual's `wrapped_document` starts it at). ctrl+z inside the briefing is the text's
own undo in both front ends (Textual's `TextArea` binds it), so it is not among the region's kept keys; Esc and the
editor's priority keys are.

**The dialogs are modal presenters from what they ask.** New map (name, width, height, walls around, its error line),
New scenario (name and map), New tournament, campaign, world, tileset and tile (wave 6's `Ask` presenter with the same
headings), the legend dialog (`LegendDetailScreen`: its effect rows, each with wave 6's condition list, the spent
name, the light and its colour, the problems line, Apply and Cancel), the pickers (wave 6's pick presenter: options
with ids, disabled ones dimmed, the highlighted one's details), and the map picker (`MapPickScreen`: the map, the
marks listed under it, cell or zone mode, the drag; dismissed with `[x, y]`, `[x1, y1, x2, y2]` or None). Each keeps
its `CSS` as its root's and its panes' styles, so the cells match.

**The workers.** The scenario's rating is the one map-side worker: `ScenarioRating.schedule()` becomes a context timer
of `DELAY` (0.6 s), `compute()` a worker run with progress (the cached result shown at once, the party's rungs posted
as they finish, as wave 6's ladder), stale results dropped by the model's `gen`. The map, tileset, tournament,
campaign and world lint run on the event, as today.

**`EditorApp` keeps what the tests and recipes read.** As in wave 6, `EditorApp` keeps the attributes as properties
over the model and the presenter (`mode`, `map`, `scenario`, `tileset_doc`, `tournament`, `campaign`, `entry`,
`tile_sel`, `map_form`, `scenario_form`, `world_form`, ...), where `app.map_form` is now the map area (its
`painter()` the painter's `MapState` and area state, its `level_bar()` the level bar's state with `select_level()`).
The recipes keep their names and pictures; their steps that touch a widget (`setattr(app.main.query_one("#cp-step",
Select), "value", "1")`, `form.placer.focus()`, `form.call_after_refresh(form.scroll_to_widget, ...)`) call the
presenter instead (`set_value("cp-step", "1")`, `focus("wd-placer")`, `scroll_to("wd-placer", top=True)`), through
the adapter.

**The tests move one for one.** Per file, the map side's `tui_editor` tests (counted 2026-11-03 with
`uv run pytest --collect-only -q -m tui_editor`, after wave 6's table; the implementer recounts in task 0.2):

| File | `tui_editor` now | Map side (moves here) | What |
| --- | --- | --- | --- |
| `tests/test_editor.py` | 84 | 50 | maps 34 (tree, round trips, painting, the legend, hidden, tiles, New / Copy, lint), scenarios 16 |
| `tests/test_editor_records.py` | 36 | 4 | the map and scenario deletes (a map a scenario uses, a scenario deleted, quitting keeps them) |
| `tests/test_panel_keys_editor.py` | 17 | 5 | Esc then every key on a map, scenario, tileset and tournament; the painter after a field |
| `tests/test_editor_settings.py` | 11 | 2 | a new map's uuid name in the own folder, a base map changed in a child |
| `tests/test_editor_attitudes.py` | 2 | 1 | clearing a preset's attitude |
| `tests/test_editor_world_placer.py` | 21 | 21 | |
| `tests/test_editor_levels.py` | 21 | 21 | |
| `tests/test_editor_tournaments.py` | 18 | 18 | |
| `tests/test_editor_rules.py` | 18 | 18 | objectives, waves, legend effects, lights, Night Alley at 200×50 |
| `tests/test_editor_tilesets.py` | 11 | 11 | |
| `tests/test_editor_roads.py`, `_campaigns.py` | 8, 8 | 16 | |
| `tests/test_editor_worlds.py`, `_peace.py`, `_npcs.py`, `_dm.py`, `_arcs.py` | 4 each | 20 | |
| `tests/test_editor_rest.py`, `_night.py`, `_roam.py` | 3, 3, 2 | 8 | |
| `tests/test_select.py` | 1 | 0 | it tests the `tui_editor` marker itself: stays |
| **all** | **196** (after wave 6) | **195** | |

A moved test keeps its name and its assertions, on `tests/present.py`'s harness with the editor presenter and no
marker; `p.cursor = (2, 2)` becomes the harness's map cursor, `await press(pilot, "o")` its key, and
`app.main.query_one("#map-status").render()` the view's `map-status` text. Afterwards the `tui_editor` tests are the
adapter's only: wave 6's eight, about six more here (the painter drawn by a `MapView`, the placer's drag, the legend
dialog, the briefing's `TextArea` applied, a picker, the world form's `scroll_to()`), and `test_select.py`'s one.
`test_panel_keys_editor.py`'s table check (`every row was seen`) runs over the presenter's `PANELS` for every kind.

**The speed.** The map side's views are the editor's biggest (Night Alley's form is a 32×12 map at two characters a
cell, a palette of thirteen entries and the legend panel; a world form is a placer and five sections). A paint stroke
changes the map's cells and the status line only: the area caches the form's other components and the host's diff
sends the map's changed cells (wave 3's map patches) and that line. `tests/bench_ui.py --editor` gains, Textual
(headless, a floor) against the web, median and p95 on the fixture data at 200×50: a cursor move on the painter, a
stroke (`space`), an outline's second press, opening Night Alley from the tree, the placer's cursor on Dogs in the
Alley, opening Ashford's world form, the tileset form's tile list cursor. The budget is the roadmap's: key to paint
in one frame at p95 on the painter's cursor, no slower than Textual elsewhere.

**Closing the editor's rows.** The parity table's "editor: records" and "editor: maps, tilesets, scenarios,
tournaments, campaigns, worlds" rows merge into one "editor" row, whose columns are ticked when: every form is the
presenter's (this change); the side-by-side page of the fourteen editor shots (wave 6's four and the ten map-side
ones) is signed off by the user; every `tui_editor` test but the adapter's is on the harness, at least as many per
file as before waves 6 and 7 (311 then); the two browser smoke tests (records, maps) pass; `bench_ui.py --editor`'s
rows are within budget; and the key audit passes for the map side's bindings (the digits, `minus`, `<` and `>`,
`delete`, ctrl+z and ctrl+y, which the client keeps from the browser outside a text field).

## Risks / Trade-offs

- [The wave is big: about 11,000 lines of form code and 195 tests, wave 6's size again or more] → the tasks are
  ordered so the maps and tilesets (sections 2 and 3) are whole before the scenarios, tournaments, campaigns and
  worlds (sections 4 to 6); the open question below asks whether to cut it there into two changes.
- [Size-driven layouts on two hosts: a view that depends on its own layout can flip] → `Sized` only on a change, two
  layout passes at most per event; the parity tests at 200×50, 160×50 and 120×40 cover the beside-or-above switch of
  the scenario and world bodies.
- [CodeMirror's wrapping may break a line where Textual's doesn't (a long word, a trailing space)] → a browser test
  over the fixture briefings and a long word; if they disagree, the server computes the breaks with Textual's rule
  and the client shows them as fixed lines (the text still edited whole), at the cost of a wrap that waits for the
  server.
- [Overlays drawn into the map's text instead of a widget's `draw()`] → the same Rich text as today's `draw()` builds
  (the functions move, they don't change), and the map parity test of wave 3 runs over the painter and the placer.
- [The recipes' steps change] → the images must equal the committed ones (ids normalised); a recipe that can't be
  driven through the presenter stops the change, not the picture.
- [The world placer's state machine (`making`, then pickers in turn, one `edit()` at the end)] → moved as is into the
  world area, the pickers as modal presenters with callbacks; `test_editor_world_placer.py`'s 21 tests are the gate.

## Migration Plan

None for data: the files are read and written as before. `uv run editor` stays the Textual editor; `--web` is the
whole editor in the browser until the cut-over (wave 8) makes it the default.

## Open Questions

Written into the spec as defaults, for the user to confirm:

- One change for the wave (written), or two: `web-editor-maps` (maps with the painter, legend, layers and levels,
  tilesets; the `Map` bindings, `fit` and `Sized`) and then `web-editor-scenarios` (scenarios with the placer and the
  rating, tournaments, campaigns, worlds with the placer, groups, roads, NPCs and arcs, the map picker; `Native`
  removed there). Recommended: two, given the size; the specs' requirements and the tasks' sections split along that
  line.
- The painter on the web: keys and clicks only, as Textual (written, the parity rule), or a drag painting a stroke in
  the browser now.
- The briefing: CodeMirror with line wrapping (written, one code editor for both text areas), or the server drawing
  the briefing as cells and taking keys like an `Input`.
