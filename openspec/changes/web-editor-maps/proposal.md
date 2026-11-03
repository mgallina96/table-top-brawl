## Why

Wave 7 of `next_features/10_web_v3_roadmap.md`, the last before the cut-over. `web-editor-records` (wave 6) put the
editor's shell and its record half (actions, sheets, creatures, objects) on presenters; the map side stayed native.
Six forms (`MapForm`, `TilesetForm`, `ScenarioForm`, `TournamentForm`, `CampaignForm`, `WorldForm`) and what they hold
(the painter, the palette and the legend panel, the layer and level bars, the legend dialog, the scenario placer and
its rating, the world placer, the NPCs, arcs and roaming groups, the map picker) still live in Textual widgets
(`src/fights/ui/editor/maps.py`, `legend.py`, `tiles.py`, `scenarios.py`, `scenario_rating.py`, `tournaments.py`,
`campaigns.py`, `worlds.py`, `world_placer.py`, `world_groups.py`, `world_arcs.py`, `npcs.py`, `mappick.py`: about
11,000 lines), mounted in the presenter's `Native` slot and reaching the shared state through the app's hooks. The
browser shows "Maps aren't in the web version yet". This change moves them onto presenters, draws them in the browser
as Textual draws them, and so brings the whole editor to parity: the editor's rows of the parity table close.

## What Changes

- **The map side's model free of Textual** (`fights.present.editor`): the pure halves of the map-side modules move
  beside wave 6's model (`new_map_data()`, `rect_cells()`, `outline_cells()`, `line_cells()`, `paint_grid()`,
  `stacked_rows()`, `level_names()`, `ui/editor/layers.py` whole, `objective_words()`, `wave_lines()`,
  `rounds_line()`, `playoff_line()`, `when_text()`, `parse_when()`, `free_id()`, `Mark`, `mark_cells()`,
  `mark_numbers()`, `marks_at()`, `render_difficulty()`, the legend's and the tileset's checks and setters, ...) and
  each form's logic becomes an area of the editor presenter on plain values: the map area (the painter's tools and
  anchor, the palette, the legend panel, layers, levels, size, undo and redo), the tileset area, the scenario area
  (the placer, the entries, objectives, waves, the briefing, the rating on a worker with a 0.6 s debounce), the
  tournament, campaign and world areas (the world placer, groups, roads, NPCs, arcs), and their New / Copy / Delete /
  Export. The old modules re-export every name the code and the tests use.
- **The placers on `MapState`**: the painter, the scenario placer, the world placer and the map picker become `Map`
  components with their owner's keys (`space`, `r`, `o`, `-`, `e`, the digits; `f`, `s`, `o`, `w`, `z`, `y`, `x`,
  `c`, `delete`, `v`; `p`, `m`, `r`, `g`, `s`, `z`, `<`, `>`) ahead of `MAP_BINDINGS`, as their `BINDINGS` override
  `MapView`'s today, a window fitted to their region (`FittedMap.fit()`) and the drag that marks a zone
  (`ZoneMarked`, `web-mapview`). Each draws its overlays (the anchor's preview, the layer tints, the selected entry on
  `SELECT_BG`, a wave on `WAVE_BG`, the numbered marks) into the map's text, as their `draw()` does.
- **The dialogs as modal presenters**: New map, New scenario, the legend dialog (`LegendDetailScreen` with its effect
  rows), the pickers (`PickScreen`, `DimPickScreen` and their subclasses: preset, object, participant, round, step
  scenario, map file, far map) and the map picker (`MapPickScreen`).
- **The `Native` slot and the hooks go.** Wave 6's `Native` component, the app's registered forms and the hooks
  (`show_problems()`, `show_side()`, `show_help()`, `set_subtitle()`, `mark_dirty()`, `tree_added()`,
  `tree_removed()`, `tree_cursor()`, `opened()`, `cleared()`) are removed: every form is the presenter's.
  `EditorApp` is a shell running `EditorProgram`, keeping the attributes the tests and the recipes read as
  properties. The map-side panel keys (`M` `g` `e` `d` `b` `p` `T` `R`) move from `ui/editor/panes.py` to the
  presenter's `PANELS`.
- **Kit additions** (small, no new widget family): `Input` gains `max_length`, `suggestions` (Textual's
  `SuggestFromList`, case-insensitive) and an integer range (Textual's `Integer` validator, drawn invalid as Textual
  draws it); an `OptionList` option gains a `tooltip` (the entrants list's file per row); `CodeEditor` gains
  `soft_wrap` (the scenario's briefing); a `Map` gains `bindings` and `fit`; a component may report its laid-out
  size (`Sized`), and the context gains `scroll_to()`. No swatch grid or colour picker: the tileset's swatches are
  `Static`s with a background and colours are typed `#rrggbb`, as today.
- **The editor whole in the browser**: every kind opens, edits, saves, and New / Copy / Delete / Export act on it;
  `--open world:NAME[/ID]` opens it; the not-here-yet notices go. The JSON tab, the checks and the right column show
  the map-side records as Textual shows them.
- **Parity**: the layout and every cell of the map form (Night Alley, the Two Level Loft's upper level), the legend
  dialog, a scenario with a slot selected and with its difficulty, the tileset form, the tournament, campaign and
  world forms, New map and the map picker equal Textual's; the side-by-side page for the ten map-side shots; a browser
  smoke test of the painter and the placer (keys, a click, a drag); `tests/bench_ui.py --editor` gains the map side's
  rows. The 195 map-side `tui_editor` tests move to the presenter harness, counted per file before and after.
- **The parity table's editor rows close**: "editor: records" and "editor: maps, tilesets, scenarios, tournaments,
  campaigns, worlds" merge into one "editor" row, every column ticked once the user signs off the side-by-side page.

## Capabilities

### New Capabilities

None: `web-editor` is new in wave 6's delta; this change modifies and adds to it.

### Modified Capabilities

- `web-editor`: the map-side forms in the browser (maps with the painter, legend, layers and levels; tilesets;
  scenarios with the placer and the rating; tournaments; campaigns; worlds with the placer, groups, roads, NPCs and
  arcs; the map picker), New / Copy / Delete / Export on every kind, `--open`, the map side's keys, its cell parity,
  its tests counted, its speed, the editor whole at parity; the not-here-yet notices removed.
- `editor`: the Textual editor runs every form from the presenter, with no native slot and no hooks; the shots
  unchanged.
- `ui-presenters`: the kit's `Native` removed; `Input`'s `max_length`, suggestions and integer range, an option's
  tooltip, `CodeEditor`'s `soft_wrap`, `Map`'s `bindings` and `fit`, a component's size and `scroll_to()`; their
  behaviours held to Textual's.
- `web-shell`: a code region may wrap its lines.

## Dependencies

`web-mapview` (wave 3: `fights.present.map`, `MapState`, the `Map` component, `ZoneMarked`) and `web-editor-records`
(wave 6: the editor's model, presenter, kit components, `editor --web`), both merged and archived before this one is.
Independent of waves 4 and 5 beyond the kit pieces whoever lands first adds (`Select`, `Checkbox`, a tooltip).

## Impact

- New: `src/fights/present/editor/` gains `maps.py`, `legend.py`, `layers.py`, `tiles.py`, `scenarios.py`,
  `rating.py`, `tournaments.py`, `campaigns.py`, `worlds.py`, `world_placer.py`, `groups.py`, `arcs.py`, `npcs.py`,
  `mappick.py`, `pickers.py` (the implementer may cut differently); `tests/test_editor_maps_parity.py`; the browser
  smoke and the map side's scenarios in `tests/test_web_editor.py`.
- Changed: `src/fights/editor.py` (the native forms, their registration and the hooks removed), `src/fights/ui/editor/`
  (the thirteen map-side modules and `layers.py` reduced to re-exports; `panes.py` without its map-side panels),
  `src/fights/present/` (`kit.py`, `events.py`, `behave.py`, `keys.py`, `presenter.py`, `layout.py`, `render.py`),
  `src/fights/ui/presenter_host.py` (`Native` removed; the kit additions), `src/fights/web/host.py` (the wrapping code
  region, `Sized`, `scroll_to()`), `web/client/` (CodeMirror's line wrapping) and the committed bundle,
  `tests/present.py`, `tests/tui.py` (the editor's tree helpers kept only for the adapter tests), `tests/bench_ui.py`,
  the 21 map-side test files, `docs/manual/screenshots.py` (the editor recipes' steps through the presenter),
  `docs/manual/generate.py` (`EDITOR_MODULES`, `EDITOR_SCREENS` from the presenters' bindings).
- Docs: `docs/manual/editor.md` ("In the browser": the whole editor), `docs/manual/command-line.md` (`editor --web`),
  `docs/dev/presenters.md`, `docs/dev/ui.md` (the editor's map side in `fights.present.editor`), `docs/dev/web.md`,
  `docs/dev/testing.md`, the roadmap's wave 7 row and the parity table.
