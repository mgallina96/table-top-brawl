## Why

Wave 7b of `next_features/10_web_v3_roadmap.md`, the second of the wave's two changes and the last before the
cut-over. `web-editor-records` (wave 6) put the editor's shell and record half on presenters and `web-editor-maps`
(wave 7a) its maps and tilesets with the kit and context the map side needs. Four forms (`ScenarioForm`,
`TournamentForm`, `CampaignForm`, `WorldForm`) and what they hold (the scenario placer and its rating, the world
placer, the NPCs, arcs and roaming groups, the pickers, the map picker) still live in Textual widgets
(`src/fights/ui/editor/scenarios.py`, `scenario_rating.py`, `tournaments.py`, `campaigns.py`, `worlds.py`,
`world_placer.py`, `world_groups.py`, `world_arcs.py`, `npcs.py`, `mappick.py`: about 7,300 lines), mounted in the
presenter's `Native` slot and reaching the shared state through the app's hooks. The browser shows "Scenarios aren't
in the web version yet". This change moves them onto presenters, draws them in the browser as Textual draws them,
removes the `Native` slot and the hooks, and so brings the whole editor to parity: the editor's rows of the parity
table close.

## What Changes

- **The rest of the map side's model free of Textual** (`fights.present.editor`): the pure halves of the ten modules
  move beside wave 6's and 7a's model (`objective_words()`, `wave_lines()`, `where_text()`, `answers_text()`,
  `parse_answers()`, `render_difficulty()`, `rounds_line()`, `playoff_line()`, `when_text()`, `parse_when()`,
  `flags_text()`, `free_id()`, `Mark`, `mark_cells()`, `mark_numbers()`, `marks_at()`, `describe_marks()`, ...) and
  each form's logic becomes an area of the editor presenter on plain values: the scenario area (the placer, the
  entries, objectives, waves, the briefing, the rating on a worker with a 0.6 s debounce), the tournament, campaign
  and world areas (the world placer, groups, roads, NPCs, arcs), and their New / Copy / Delete / Export. The old
  modules re-export every name the code and the tests use.
- **The placers on `MapState`**: the scenario placer, the world placer and the map picker become `Map` components with
  their owner's keys (`f`, `s`, `o`, `w`, `z`, `y`, `x`, `c`, `delete`, `v`; `p`, `m`, `r`, `g`, `s`, `z`, `<`, `>`)
  through wave 7a's `bindings`, a window fitted to their region (`fit`) and the drag that marks a zone (`ZoneMarked`,
  `web-mapview`). Each draws its overlays (the selected entry on `SELECT_BG`, a wave on `WAVE_BG`, the numbered
  marks) into the map's text, as their `draw()` does.
- **The dialogs as modal presenters**: New scenario, the pickers (`PickScreen`, `DimPickScreen` and their subclasses:
  preset, object, participant, round, step scenario, map file, far map) and the map picker (`MapPickScreen`).
- **The `Native` slot and the hooks go.** Wave 6's `Native` component, the app's registered forms and the hooks
  (`show_problems()`, `show_side()`, `show_help()`, `set_subtitle()`, `mark_dirty()`, `tree_added()`,
  `tree_removed()`, `tree_cursor()`, `opened()`, `cleared()`) are removed: every form is the presenter's.
  `EditorApp` is a shell running `EditorProgram`, keeping the attributes the tests and the recipes read as
  properties. The remaining map-side panel keys (`M` on a scenario or a world, `e`, `d`, `b`, `p`) move from
  `ui/editor/panes.py` to the presenter's `PANELS`.
- **Kit addition**: `CodeEditor` gains `soft_wrap` (the scenario's briefing), sent as a code region that wraps. The
  rest of what these forms use (`Input`'s suggestions and range, an option's tooltip, `Map`'s `bindings` and `fit`,
  `Sized`, `scroll_to()`) came with wave 7a.
- **The editor whole in the browser**: every kind opens, edits, saves, and New / Copy / Delete / Export act on it;
  `--open world:NAME[/ID]` opens it; the not-here-yet notices go.
- **Parity**: the layout and every cell of a scenario with a slot selected and with its difficulty, the tournament,
  campaign and world forms, a picker and the map picker equal Textual's; the side-by-side page for the six scenario
  and world shots (`scenario-placer`, `scenario-objectives`, `scenario-difficulty`, `editor-tournament`,
  `editor-campaign`, `editor-world`); a browser smoke test of the placer (keys, a drag); `tests/bench_ui.py --editor`
  gains the placer's and the world form's rows. The other 119 of the map side's 195 `tui_editor` tests move to the
  presenter harness, counted per file before and after.
- **The parity table's editor rows close**: "editor: records" and "editor: maps, tilesets, scenarios, tournaments,
  campaigns, worlds" merge into one "editor" row, every column ticked once the user signs off the side-by-side pages.

## Capabilities

### New Capabilities

None: `web-editor` is new in wave 6's delta; this change modifies and adds to it.

### Modified Capabilities

- `web-editor`: the scenario, tournament, campaign and world forms in the browser (the placer and the rating; the
  world placer, groups, roads, NPCs and arcs; the map picker), New / Copy / Delete / Export on them, `--open`, their
  keys, the map side's cell parity, their tests counted, their speed, the editor whole at parity; the not-here-yet
  notices removed.
- `editor`: the Textual editor runs every form from the presenter, with no native slot and no hooks; the shots
  unchanged.
- `ui-presenters`: the kit's `Native` removed; `CodeEditor`'s `soft_wrap`.
- `web-shell`: a code region may wrap its lines.

## Dependencies

`web-editor-maps` (wave 7a: the map and tileset areas, the kit's `Map` `bindings` and `fit`, `Input`'s options, the
option's tooltip, `Sized`, `scroll_to()`), merged and archived before this one is; this change's MODIFIED
requirements on `web-editor`, `editor` and `ui-presenters` are written on its text. Through it, `web-mapview` (wave 3)
and `web-editor-records` (wave 6). `web-world` (wave 5) is expected in first; once both are, `E` on a world screen in a
browser opens this change's world form in a tab (its design says so).

## Impact

- New: `src/fights/present/editor/` gains `scenarios.py`, `rating.py`, `tournaments.py`, `campaigns.py`, `worlds.py`,
  `world_placer.py`, `groups.py`, `arcs.py`, `npcs.py`, `mappick.py`, `pickers.py` (the implementer may cut
  differently); the scenario and world cases of `tests/test_editor_maps_parity.py`; the placer's smoke and scenarios
  in `tests/test_web_editor.py`.
- Changed: `src/fights/editor.py` (the native forms, their registration and the hooks removed),
  `src/fights/ui/editor/` (the ten modules reduced to re-exports; `panes.py` without its map-side panels),
  `src/fights/present/` (`kit.py`, `behave.py`, `presenter.py`, `render.py`), `src/fights/ui/presenter_host.py`
  (`Native` removed; the soft-wrapped `TextArea`), `src/fights/web/host.py` (the wrapping code region), `web/client/`
  (CodeMirror's line wrapping) and the committed bundle, `tests/present.py`, `tests/tui.py` (the editor's tree helpers
  kept only for the adapter tests), `tests/bench_ui.py`, the 18 test files of the moved tests,
  `docs/manual/screenshots.py` (the scenario and world recipes' steps through the presenter),
  `docs/manual/generate.py` (`EDITOR_MODULES`, `EDITOR_SCREENS` from the presenters' bindings only).
- Docs: `docs/manual/editor.md` ("In the browser": the whole editor), `docs/manual/command-line.md` (`editor --web`
  with `--open`), `docs/dev/presenters.md`, `docs/dev/ui.md` (the editor's map side in `fights.present.editor`,
  `EditorApp` a shell), `docs/dev/web.md`, `docs/dev/testing.md`, the roadmap's wave 7b row and the parity table.
