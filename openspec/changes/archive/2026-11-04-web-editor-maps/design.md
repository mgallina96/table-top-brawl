## Context

Wave 7a of `next_features/10_web_v3_roadmap.md`, after `web-mapview` (wave 3) and `web-editor-records` (wave 6), and
before `web-editor-scenarios` (wave 7b). The wave is cut in two: this change takes the maps and tilesets with the kit
and context the map side needs; 7b takes the scenarios, tournaments, campaigns and worlds, the map picker, and the
removal of `Native` and the hooks. What exists once waves 3 and 6 are in:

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
- This change's Textual code (counted 2026-11-03): `ui/editor/maps.py` 2,122 lines (`FittedMap`, `MapPainter`,
  `LegendPanel`, `NewMapScreen`, `LevelBar`, `MapForm`), `legend.py` 373 (`EffectRow`, `LegendDetailScreen`),
  `layers.py` 118 (pure), `tiles.py` 1,038 (`RuleRow`, `TileList`, `TilesetForm`). Wave 7b's ten modules
  (`scenarios.py`, `scenario_rating.py`, `tournaments.py`, `campaigns.py`, `worlds.py`, `world_placer.py`,
  `world_groups.py`, `world_arcs.py`, `npcs.py`, `mappick.py`: about 7,300 lines) import `FittedMap` and the pure
  map helpers from `maps.py`; they keep doing so through its re-exports.
- The widgets the map side uses: `Input` (compact; `max_length=1` for a legend glyph, 2 for a tile's glyph;
  `type="integer"`; `SuggestFromList` for the sides; `Integer(0, HIGH_RISK_MAX)` on a round's extra turns),
  `Select`, `Tick`, `Button`, `Label`, `Static` (the status lines, the previews, the swatches), `OptionList` (the
  palette, the entries, the tiles, the people with a tooltip per row through `PeopleList`), `SelectionList`,
  `ContentSwitcher`, `Collapsible` (the tileset's rules and colours), one `TextArea` (`#scn-briefing`,
  `soft_wrap=True`), and the `FittedMap` subclasses. Three forms lay out by their own size: `FittedMap.fit()` (the
  window from `content_size`), `ScenarioForm.fit_scenario_body()` and `WorldForm.fit_body()`.
- The tests: after wave 6, 196 `tui_editor` tests are the map side's; 76 of them are the maps' and tilesets' (the
  table below), the other 119 wave 7b's. The four map and tileset shots of `docs/manual/screenshots.py`
  (`map-painter`, `map-levels`, `legend-effects`, `tileset-editor`) drive the forms' widgets in their steps
  (`app.map_form.level_bar().select_level(1)`, `legend_more()`, `tile()`).

## Goals / Non-Goals

**Goals:**

- One implementation of the map and tileset forms, run by the Textual editor and the browser alike.
- Maps and tilesets at parity in the browser (cells, tests on presenters, a browser smoke test, the sign-off, the
  speed).
- Every kit and context piece the map side needs, with its parity test, so that wave 7b adds forms only (and
  `soft_wrap`, which only its briefing uses).

**Non-Goals:**

- The scenario, tournament, campaign and world forms, the pickers and the map picker, and removing `Native` and the
  hooks: `web-editor-scenarios` (wave 7b). Closing the editor's rows of the parity table is 7b's too.
- New editor features: painting by dragging the mouse, a colour picker, a tileset swatch grid, images. The rule above
  all the others is parity; they are v3.x.
- Any change to a field, a key, a message, a lint, a file's format or the order the forms show things in.
- The light theme.

## Decisions

**The forms become areas of the editor presenter, not presenters of their own.** As wave 6's record forms are: the
map form and the tileset form are area objects (`MapArea`, `TilesetArea`) that `EditorPresenter` owns. An area holds
the form's state (the selected glyph, tool, layer, level, tile), builds its subtree of the Form tab under the form's
id (`form-map`, `form-tileset`) with the same widget ids it has today (`map-name`, `palette`, `painter`, `ts-tiles`,
...), and answers the events whose ids it owns. What the hooks did for these two forms becomes plain writes on the
presenter's state (its problems, side text, help line, sub-title, the model's dirty marks and the tree, rebuilt from
the model); the `map` and `tileset` `Native` components and their registration go, the other four stay with the hooks
they use. The pure halves move to `fights.present.editor` beside wave 6's model: `MapDoc` and `TilesetDoc` and their
undo (`_SourceDoc`, `_WholeDocUndo`, shared with 7b's docs) where wave 6 left them in `ui/editor/docs.py`;
`ui/editor/layers.py` whole; and every module-level function and table of `maps.py`, `legend.py` and `tiles.py`
(`new_map_data()`, `rect_cells()`, `paint_grid()`, `stacked_rows()`, `level_names()`, `resolved_tile()`,
`between_problem()`, `effect_canon()`, `preview_text()`, `colour_ok()`, ...). The old modules re-export every moved
name (the test wave 6 wrote that lists them grows); `FittedMap` stays a widget in `maps.py` for 7b's native placers.

**The painter is a `Map` component with its owner's keys.** Today `MapPainter` is a `FittedMap` subclass whose
`BINDINGS` override `MapView`'s (Enter paints, Esc drops an anchor) and whose `draw()` adds overlays. It becomes a
`K.Map("painter", ..., bindings=[...], fit=True)` built by the map area: `bindings` are `keys.Binding` rows (the same
keys, descriptions and `show` as today's `BINDINGS`, so the footer, the keys screen and the manual's reference read
them) whose action is the area's (`paint`, `tool('fill')`) or the map's own (`map.<action>`, which 7b's placers use
for `v`); the router tries them before `MAP_BINDINGS`, Textual's order for a subclass's bindings. Enter and Esc reach
the area as `MapPicked` and `MapCleared`, as wave 3 specifies. The overlays are a pure function of the area's state
over `map_text()`: `paint_text()` (the anchor's preview cells, the risk heat and the area tints on their layers, every
cell a cursor cell). The painter never `drags`: its strokes are keys only, as today. `fit=True` is `FittedMap`'s
window fitted to the component's content size and refitted on a resize, the cursor kept on blur (wave 3's flags).

**Size-driven layouts through `Sized`, added here.** `FittedMap.fit()` reads a widget's laid-out size, and so do 7b's
`fit_scenario_body()` and `fit_body()`. A kit component may set `report_size=True`; after a layout, the host gives
the presenter `Sized(id, width, height)` for each such component whose content size changed (the Textual adapter from
the widget's `on_resize`, the web host and the harness from the layout engine's rectangles), and the presenter's next
view may depend on it. A host lays out at most twice for one event (the second pass's `Sized` waits for the next
event), so a view that flips between two layouts can't loop. The context also gains `scroll_to(id, top=False)`
(Textual's `scroll_to_widget()`, which 7b's world form and the `editor-world` recipe use), and a focused component is
scrolled into view in its scroll pane as Textual does. Both are tested here on a presenter of the tests' own (the
beside-or-above switch, a placer scrolled to the top), so 7b only uses them.

**The kit grows only where a widget has an option the kit lacks.** Counted in the code: no widget family the kit
lacks after wave 6. The options, all added here but the last:

| Kit piece | Option added | Used by |
| --- | --- | --- |
| `Input` | `max_length` (refuses a key past it) | a legend glyph (1), a tile's glyph (2) |
| `Input` | `suggestions` (Textual's `SuggestFromList`, case-insensitive: the rest of the first match dim after the cursor, `right` at the end accepts it) | the sides of presets, slots and objectives (7b) |
| `Input` | `valid_range` (Textual's `Integer(min, max)`: the field drawn with the `-invalid` style while out of range) | a round's extra turns, `Integer(0, HIGH_RISK_MAX)` (7b) |
| `OptionList` option | `tooltip` (shown while the mouse is over the row) | the entrants list, `PeopleList` (7b) |
| `Map` | `bindings`, `fit` | the painter; the placers and the map picker (7b) |
| any | `report_size` and `Sized` | the painter's window; the scenario and world bodies (7b) |
| `CodeEditor` | `soft_wrap` | the scenario's briefing: wave 7b, not here |

Each behaviour (suggestions, `max_length`, the range, the option's tooltip) gets a parity test against Textual's
widget, as wave 6's `Tree` has. No swatch grid or colour picker: the tileset's swatches are a `Static` with a
background beside each colour field, the palette is an `OptionList`, and colours are typed `#rrggbb`, as today.

**The dialogs are modal presenters from what they ask.** New map (name, width, height, walls around, its error line),
New tileset and New tile (wave 6's `Ask` presenter with the same headings), and the legend dialog
(`LegendDetailScreen`: its effect rows, each with wave 6's condition list, the spent name, the light and its colour,
the problems line, Apply and Cancel). Each keeps its `CSS` as its root's and its panes' styles, so the cells match.
The map and tileset lints run on the event, as today, replacing their part of wave 6's map-side lint hook in
`blocking_errors()`; the other kinds' part stays until 7b.

**`EditorApp` keeps what the tests and recipes read.** As in wave 6, `EditorApp` keeps the attributes as properties
over the model and the presenter (`mode`, `map`, `tileset_doc`, `tile_sel`, `map_form`, ...), where `app.map_form`
is now the map area (its `painter()` the painter's `MapState` and area state, its `level_bar()` the level bar's state
with `select_level()`). The recipes keep their names and pictures; the steps of `map-painter`, `map-levels`,
`legend-effects` and `tileset-editor` that touch a widget call the presenter instead (`select_level()`,
`legend_more()`, `tile()` through `set_value()` and `focus()`), through the adapter. The panel keys of these two forms
(`M` on a map, `g`, `T`, `R`) move to the presenter's `PANELS`; `ui/editor/panes.py` keeps the rows the native forms
use (`M` on a scenario or a world, `e`, `d`, `b`, `p`) until 7b.

**The tests move one for one.** Per file, the maps' and tilesets' `tui_editor` tests (counted 2026-11-03 with
`uv run pytest --collect-only -q -m tui_editor`, after wave 6's table; the implementer recounts in task 0.2):

| File | `tui_editor` now | Map side (196 after wave 6) | Moves here (7a) | Wave 7b |
| --- | --- | --- | --- | --- |
| `tests/test_editor.py` | 84 | 50 | 34 (maps: tree, round trips, painting, the legend, hidden, tiles, New / Copy, lint) | 16 (scenarios) |
| `tests/test_editor_records.py` | 36 | 4 | 2 (a map a scenario uses, an export of The Bar) | 2 |
| `tests/test_panel_keys_editor.py` | 17 | 5 | 3 (Esc then every key on a map and a tileset; the painter after a field) | 2 |
| `tests/test_editor_settings.py` | 11 | 2 | 2 (a new map's uuid name in the own folder, a base map changed in a child) | 0 |
| `tests/test_editor_levels.py` | 21 | 21 | 18 (the level bar, open air, stairs, round trips) | 3 (the Loft Brawl scenario) |
| `tests/test_editor_rules.py` | 18 | 18 | 4 (broken glass, a light without a radius, a hidden entry's light, the fireplace) | 14 |
| `tests/test_editor_tilesets.py` | 11 | 11 | 11 | 0 |
| `tests/test_editor_rest.py` | 3 | 3 | 2 (painting risk, an area table) | 1 |
| the other twelve map-side files (`_attitudes.py`, `_world_placer.py`, `_tournaments.py`, `_roads.py`, `_campaigns.py`, `_worlds.py`, `_peace.py`, `_npcs.py`, `_dm.py`, `_arcs.py`, `_night.py`, `_roam.py`) | 82 | 81 | 0 | 81 |
| `tests/test_select.py` | 1 | 0 | 0 | 0 (it tests the `tui_editor` marker itself: stays) |
| **all** | | **195** | **76** | **119** |

A moved test keeps its name and its assertions, on `tests/present.py`'s harness with the editor presenter and no
marker; `p.cursor = (2, 2)` becomes the harness's map cursor, `await press(pilot, "o")` its key, and
`app.main.query_one("#map-status").render()` the view's `map-status` text. A test that opens a native form beside a
map (a scenario's lint after a map is deleted) reads the native form through `app.scenario_form` as today. Afterwards
the `tui_editor` tests are wave 6's eight adapter tests, about two more here (the painter drawn by a `MapView`, the
legend dialog), `test_select.py`'s one, and 7b's 119. `test_panel_keys_editor.py`'s table check (`every row was
seen`) runs over the presenter's `PANELS` and `panes.py`'s remaining rows together.

**The speed.** The map form is the editor's biggest view after the world form (Night Alley's form is a 32×12 map at
two characters a cell, a palette of thirteen entries and the legend panel). A paint stroke changes the map's cells and
the status line only: the area caches the form's other components and the host's diff sends the map's changed cells
(wave 3's map patches) and that line. `tests/bench_ui.py --editor` gains, Textual (headless, a floor) against the
web, median and p95 on the fixture data at 200×50: a cursor move on the painter, a stroke (`space`), an outline's
second press, opening Night Alley from the tree, the tileset form's tile list cursor. The budget is the roadmap's:
key to paint in one frame at p95 on the painter's cursor, no slower than Textual elsewhere.

**The parity table.** The "editor: maps, tilesets, scenarios, tournaments, campaigns, worlds" row stays open: this
change records its numbers (the counts per file, the bench rows, the sign-off date of its page) in the roadmap's wave
7a notes, and 7b ticks the row, merged with the records' row, when the rest is in.

## Risks / Trade-offs

- [The map side's two halves share `FittedMap` and the pure helpers in `maps.py`] → the helpers move and are
  re-exported where 7b's native modules import them; `FittedMap` stays a widget in `maps.py` until 7b; the 119 native
  tests run unchanged as the gate.
- [Kit pieces added before their forms (`suggestions`, `valid_range`, the tooltip, `Sized`, `scroll_to()`)] → each has
  a parity test against Textual's widget or a harness and adapter test of its own here, so 7b finds them proven; if
  7b needs an option changed, it changes it with its test.
- [Size-driven layouts on two hosts: a view that depends on its own layout can flip] → `Sized` only on a change, two
  layout passes at most per event; the tests' own beside-or-above presenter covers the switch.
- [Overlays drawn into the map's text instead of a widget's `draw()`] → the same Rich text as today's `draw()` builds
  (the functions move, they don't change), and the map parity test of wave 3 runs over the painter.
- [The recipes' steps change] → the images must equal the committed ones (ids normalised); a recipe that can't be
  driven through the presenter stops the change, not the picture.
- [Two kinds of form in one `#forms` switcher for one more wave] → as in wave 6: the adapter gives a `Native` slot's
  widget its place in the focus chain, and the panel keys of the native forms stay `panes.py`'s.

## Migration Plan

None for data: the files are read and written as before. `uv run editor` stays the Textual editor; `--web` has the
records, maps and tilesets until 7b brings the rest, and the cut-over (wave 8) makes it the default.

## What changed in practice

First pass (2026-11-04, part 1 of N; merged as `web-editor-maps` part 1):

- **Done:** section 1 (the kit, `tests/test_kit_maps.py`), section 2 (the model out of Textual, `paint_text()`;
  `MapPainter` draws with it), and the map half of sections 3, 6 and 7: `MapArea` (`fights.present.editor.mapform`),
  `LegendDetail` (`fights.present.editor.legend`), `NewMapPresenter`, maps opening in the browser, the map form's cell
  parity and its Chromium test. The map area is the editor presenter's only where the host has no native forms (the
  web, the harness): the Textual editor still mounts its `MapForm` in the `Native` slot (section 4 not done), so its
  tests and the shots are unchanged. The map-side lint hook is the area's `problems()` there.
- **Departures.** `Sized` needs a presenter that says it may use it (`Presenter.SIZED`): a host lays out for sizes
  only then, as building a view more often changed what some presenters showed. A presenter's sizes are
  `laid_sizes` (`sizes` was a name the fight screen and the scenario picker already use). An integer field Textual
  has validated (changed, or left) is drawn invalid when its implicit Integer() fails, which wave 6 didn't do
  (`Presenter.validated`); a field with a `valid_range` is validated from the start in both hosts (the adapter calls
  validate() on build). The legend panel's `more…` button keeps Textual's width of its first label (7 cells). A map
  dropped from the tree's unsaved marks when an undo takes it back to the file (the area keeps each map's data as on
  disk): the spec's "Undo and redo of a fill". The client already stopped the browser's ctrl+z and ctrl+y (its
  GUARDED keys): no client change, no bundle rebuilt.
- **Left:** the tileset form (3.3 and its scenarios), section 4 (the Textual editor on the map area, `panes.py`'s
  rows, the recipes), section 5 (the 76 tests), `bench_ui.py --editor`'s rows (7.3: the host's share measured by
  `.scratch/web-editor-maps/speed.py` instead), the layer bar's areas panel's parity, the tileset parity.

## Open Questions

Written into the spec as defaults, for the user to confirm:

- The painter on the web: keys and clicks only, as Textual (written, the parity rule), or a drag painting a stroke in
  the browser now.

Second pass (2026-11-04, the last):

- **Done:** the rest of sections 2 to 7. The tileset form is `TilesetArea` (`fights.present.editor.tileform`), the
  map and tileset lints and the drawing tileset are the model's (`map_problems()`, `tileset_problems()`,
  `drawing_tileset()`; `blocking_errors()` has hooks for the native kinds only). The Textual editor draws both forms
  from the presenter: the `map` and `tileset` `Native` slots are gone, `NATIVE_FORMS` is the four native kinds, the
  map side's dialogs (New map, the legend dialog) are the presenter's drawn by the adapter (`app.dialog()`'s
  fallback), and `app.map_form` / `app.tileset_form` are views over the areas for the recipes and the tests.
  `ui/editor/maps.py` keeps `FittedMap` and two helpers, `legend.py` and `tiles.py` only re-export. The 76 tests run
  on the harness, the counts per file in docs/dev/testing.md (held by `tests/test_editor_counts.py`).
- **Departures.** The app binds the presenter's panel table (`PE.EDITOR_PANELS`); `panes.py` keeps only the native
  forms' rows (`placer|wd-placer` for `M`), used for their titles and Esc. A tile's glyph field has `max_length=2`
  as the spec says (Textual's old field had none; the rule rows' glyph had it). `F` on a map or a tileset focuses
  its form's first field (`first_field()`), as Textual's focus_form() did. The level bar's shown button is styled
  `bold reverse` and the others `bold` (an inline style can't be dropped back to the Button's own in Textual), with
  the class `-shown` for the tests. The adapter: an inline `text-style` through the widget's property, an inline
  component's focus style inline while focused, a Static's base style compared (a swatch kept its colour); the
  renderer strips a folded line's end as Textual's `Content.wrap()` does (the tileset preview), and keeps
  `text_cells()`' answers (the painter's cursor). Ported tests' bodies: `test_a_map_a_scenario_uses` reads the
  scenario's map as the model's (its form's map list is wave 7b's), `test_a_compact_leveled_map_saves_byte_for_byte`
  marks the map to save it (painted back, it is no longer unsaved: the spec's undo to the file's state), two settings
  tests on `harness_app_in()`.
- **What parity found** (the tileset at three sizes, a section open, a field focused, its rename dialog, all against
  origin/main's native form before the switch and against the adapter after): the tile list's two-cell scrollbar,
  the preview's folded lines; one cell left (a rule's tags field squeezed to one cell keeps Textual's scrolled view
  once it had the focus: the kit draws its first character).
