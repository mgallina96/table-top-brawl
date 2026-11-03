## Context

Wave 7b of `next_features/10_web_v3_roadmap.md`, after `web-editor-maps` (wave 7a), the last before the cut-over. What
exists once 7a is in:

- The editor's shell, record half, maps and tilesets on presenters: `fights.present.editor` (wave 6's model, and 7a's
  `MapDoc`, `TilesetDoc`, `_SourceDoc`, `_WholeDocUndo`, `layers.py`, the map and tileset helpers, `paint_text()`),
  `EditorPresenter` with the `MapArea` and `TilesetArea`, `uv run editor --web`. In `#forms` four `Native` components
  (`scenario`, `tournament`, `campaign`, `world`) still hold the native forms in Textual and the not-here-yet line in
  the browser, and the map picker is a native screen; they reach the shared state through the app's hooks
  (`show_problems()`, `show_side()`, `show_help()`, `set_subtitle()`, `mark_dirty()`, `tree_added()`,
  `tree_removed()`, `tree_cursor()`, `opened()`, `cleared()`).
- The kit and context 7a added for the whole map side: `Map`'s `bindings` (owner bindings before `MAP_BINDINGS`,
  `map.<action>` for the map's own) and `fit`, `Input`'s `max_length`, `suggestions` and `valid_range`, an option's
  `tooltip`, `report_size` and `Sized` (two layout passes at most per event), `scroll_to(id, top)`.
- The Textual code left (counted 2026-11-03): `scenarios.py` 2,378 lines (`ScenarioPlacer`, `PickScreen`,
  `PresetPickScreen`, `ObjectPickScreen`, `NewScenarioScreen`, `ScenarioForm`), `scenario_rating.py` 231
  (`ScenarioRating`: a thread worker 0.6 s after the last edit, `gen`, a cache by content), `tournaments.py` 893
  (`PeopleList`, `DimPickScreen`, `ParticipantPickScreen`, `RoundPickScreen`, `TournamentForm`), `campaigns.py` 883
  (`StepScenarioPickScreen`, `CampaignForm`), `worlds.py` 1,616 (`MapFilePickScreen`, `FarMapPickScreen`,
  `WorldForm`), `world_placer.py` 208 (`WorldPlacer`), `world_groups.py` 228 (`GroupFields`), `world_arcs.py` 274
  (`ArcSection`), `npcs.py` 338 (`NpcSection`), `mappick.py` 228 (`Mark`, `PickMap`, `MapPickScreen`), and
  `FittedMap` in `maps.py`, kept by 7a for the native placers. The record half's `FolderPickScreen` already
  subclasses `DimPickScreen` (wave 6 made the pick presenter for it).
- The widgets these forms use: `Input` (compact; `type="integer"`; `SuggestFromList` for the sides;
  `Integer(0, HIGH_RISK_MAX)` on a round's extra turns), `Select`, `Tick`, `Button`, `Label`, `Static`,
  `OptionList` (the entries, the people with a tooltip per row through `PeopleList`), `SelectionList` (an
  objective's `who`), `ContentSwitcher`, one `TextArea` (`#scn-briefing`, `soft_wrap=True`), and the `FittedMap`
  subclasses. Two forms lay out by their own size: `ScenarioForm.fit_scenario_body()` and `WorldForm.fit_body()` (the
  placer beside the list when the map and the list fit, else above it).
- The tests: after 7a, 119 `tui_editor` tests are the scenarios', tournaments', campaigns' and worlds' (7a's table);
  the six shots of `docs/manual/screenshots.py` (`scenario-placer`, `scenario-objectives`, `scenario-difficulty`,
  `editor-tournament`, `editor-campaign`, `editor-world`) drive the forms' widgets in their steps
  (`query_one("#cp-step", Select)`, `world_on_city()`'s `placer.focus()` and `scroll_to_widget()`,
  `select_entry()`).

## Goals / Non-Goals

**Goals:**

- One implementation of every editor form, run by the Textual editor and the browser alike; no native slot left.
- The rest of the map side at parity in the browser (cells, tests on presenters, a browser smoke test, the sign-off,
  the speed), which closes the editor's rows of the parity table.
- `EditorApp` a shell: after this change nothing in `src/fights/ui/editor/` holds editor logic, so the cut-over
  deletes it whole.

**Non-Goals:**

- New editor features: a colour picker, images, a drag that paints. The rule above all the others is parity; they
  are v3.x.
- Any change to a field, a key, a message, a lint, a file's format or the order the forms show things in.
- The light theme.

## Decisions

**The forms become areas of the editor presenter, as 7a's are.** Each form is an area object (`ScenarioArea`,
`TournamentArea`, `CampaignArea`, `WorldArea`, with `GroupFields`, `ArcSection` and `NpcSection` as parts of the
world's) that `EditorPresenter` owns, building its subtree of the Form tab under the form's id (`form-scenario`,
`form-tournament`, `form-campaign`, `form-world`) with the same widget ids it has today (`entries`, `placer`,
`wd-placer`, `tn-people`, `cp-step`, ...). What the hooks did becomes plain writes on the presenter's state, as 7a's
areas do, so the hooks, `Native` and the app's form registry are removed. The pure halves move to
`fights.present.editor`: `ScenarioDoc`, `TournamentDoc`, `CampaignDoc`, `WorldDoc` where wave 6 left them in
`ui/editor/docs.py`, and every module-level function and table of the ten modules (`objective_words()`, `wave_lines()`,
`where_text()`, `answers_text()`, `parse_answers()`, `render_difficulty()`, `rounds_line()`, `playoff_line()`,
`when_text()`, `parse_when()`, `flags_text()`, `free_id()`, `Mark`, `mark_cells()`, `mark_numbers()`, `marks_at()`,
`describe_marks()`, ...). The old modules re-export every moved name; `FittedMap` stays a widget only where the adapter
draws a fitted `Map` with it. The scenario, tournament, campaign and world lints run on the model, the last of wave 6's
map-side lint hook in `blocking_errors()` gone.

**The placers are `Map` components with 7a's owner keys.** `ScenarioPlacer`, `WorldPlacer` and `PickMap` are
`FittedMap` subclasses whose `BINDINGS` override `MapView`'s (Enter moves an entry, `z` is the zone and `v` the
overview) and whose `draw()` adds overlays. Each becomes a `K.Map(id, ..., bindings=[...], fit=True)` built by its
area, its actions the area's (`add('fighters')`, `key('place')`) or the map's own (`map.overview` for `v`). The
overlays are pure functions of the area's state over `map_text()`: `placer_text()` (the presets in side colours, the
slots as S1, S2, the objects by the tileset's rules, the zones shaded, the selection on `SELECT_BG`, the selected wave
on `WAVE_BG`, the zone being marked), `world_placer_text()` and `pick_text()` (the marks numbered by
`mark_numbers()`, `MARK_STYLE`). `drags` is the area's (`ScenarioPlacer.drags()` while zoning, the world placer while
marking, the map picker in zone mode). The scenario and world bodies set `report_size` and lay out from `Sized`
(`fit_scenario_body()`'s and `fit_body()`'s rule: the placer beside the list or above it).

**The briefing is a wrapping code region.** The one `TextArea` of the map side is prose with `soft_wrap=True`; it
becomes a `CodeEditor` with `soft_wrap`, the one kit option this change adds, sent as a code region with `wrap` set,
so CodeMirror wraps its lines (`EditorView.lineWrapping`) at the region's width in cells. Textual's `TextArea` wraps
at word boundaries with one column kept for the cursor; the client's wrapping is held to it by a browser test (each
visual line of a three-line briefing starts at the character Textual's `wrapped_document` starts it at). ctrl+z
inside the briefing is the text's own undo in both front ends (Textual's `TextArea` binds it), so it is not among the
region's kept keys; Esc and the editor's priority keys are.

**The dialogs are modal presenters from what they ask.** New scenario (name and map), New tournament, campaign and
world (wave 6's `Ask` presenter with the same headings), the pickers (wave 6's pick presenter: options with ids,
disabled ones dimmed, the highlighted one's details), and the map picker (`MapPickScreen`: the map, the marks listed
under it, cell or zone mode, the drag; dismissed with `[x, y]`, `[x1, y1, x2, y2]` or None). Each keeps its `CSS` as
its root's and its panes' styles, so the cells match.

**The workers.** The scenario's rating is the one map-side worker: `ScenarioRating.schedule()` becomes a context timer
of `DELAY` (0.6 s), `compute()` a worker run with progress (the cached result shown at once, the party's rungs posted
as they finish, as wave 6's ladder), stale results dropped by the model's `gen`. The tournament, campaign and world
lint run on the event, as today.

**`EditorApp` a shell.** `EditorApp` keeps the attributes as properties over the model and the presenter
(`scenario`, `tournament`, `campaign`, `entry`, `scenario_form`, `world_form`, ... beside 7a's `map_form`,
`tileset_doc`, `tile_sel`), with no hook and no registered form. The recipes keep their names and pictures; their
steps that touch a widget (`setattr(app.main.query_one("#cp-step", Select), "value", "1")`, `form.placer.focus()`,
`form.call_after_refresh(form.scroll_to_widget, ...)`) call the presenter instead (`set_value("cp-step", "1")`,
`focus("wd-placer")`, `scroll_to("wd-placer", top=True)`), through the adapter. `panes.py`'s last map-side rows (`M`
on a scenario or a world, `e`, `d`, `b`, `p`) move to the presenter's `PANELS`, and `docs/manual/generate.py`'s
`EDITOR_MODULES` and `EDITOR_SCREENS` read the presenters' bindings only.

**`E` from a world screen in the browser.** `web-world` made `E` on the web host start the Textual editor in a console
of its own or say the command; with worlds in the web editor, the web host opens `editor --web --open
world:<name>/<id>` in a new tab instead (the world read again once it is saved, as before). If `web-world` isn't in
yet when this lands, that task waits for it.

**The tests move one for one.** 7a's table holds the counts: 119 here (`tests/test_editor.py` 16,
`test_editor_records.py` 2, `test_panel_keys_editor.py` 2, `test_editor_levels.py` 3, `test_editor_rules.py` 14,
`test_editor_rest.py` 1, and the twelve files 7a left whole: `test_editor_attitudes.py` 1,
`test_editor_world_placer.py` 21, `test_editor_tournaments.py` 18, `test_editor_roads.py` 8,
`test_editor_campaigns.py` 8, `test_editor_worlds.py`, `_peace.py`, `_npcs.py`, `_dm.py`, `_arcs.py` 4 each,
`test_editor_night.py` 3, `test_editor_roam.py` 2), recounted in task 0.2. A moved test keeps its name and its
assertions, on `tests/present.py`'s harness with the editor presenter and no marker. Afterwards the `tui_editor` tests
are the adapter's only: wave 6's eight, 7a's two, about four more here (the placer's drag, the briefing's `TextArea`
applied, a picker, the world form's `scroll_to()`), and `test_select.py`'s one. `test_panel_keys_editor.py`'s table
check (`every row was seen`) runs over the presenter's `PANELS` for every kind.

**The speed.** A world form is the editor's biggest view (a placer and five sections). `tests/bench_ui.py --editor`
gains, Textual (headless, a floor) against the web, median and p95 on the fixture data at 200×50: the placer's cursor
on Dogs in the Alley and opening Ashford's world form. The budget is the roadmap's: no slower than Textual.

**Closing the editor's rows.** The parity table's "editor: records" and "editor: maps, tilesets, scenarios,
tournaments, campaigns, worlds" rows merge into one "editor" row, whose columns are ticked when: every form is the
presenter's (this change); the side-by-side pages of the fourteen editor shots (wave 6's four, 7a's four and the six
here) are signed off by the user; every `tui_editor` test but the adapter's is on the harness, at least as many per
file as before waves 6 and 7 (311 then); the three browser smoke tests (records, the painter, the placer) pass;
`bench_ui.py --editor`'s rows are within budget; and the key audit passes for the map side's bindings (the digits,
`minus`, `<` and `>`, `delete`, ctrl+z and ctrl+y, which the client keeps from the browser outside a text field).

## Risks / Trade-offs

- [The bigger half: about 7,300 lines of form code and 119 tests] → the tasks put the scenarios (with the rating and
  the briefing) before the tournaments, campaigns and worlds, each section leaving the suite green, and `Native` and
  the hooks go last, once no form uses them.
- [Size-driven layouts on two hosts] → 7a's `Sized` with two layout passes at most per event; the parity tests at
  200×50, 160×50 and 120×40 cover the beside-or-above switch of the scenario and world bodies.
- [CodeMirror's wrapping may break a line where Textual's doesn't (a long word, a trailing space)] → a browser test
  over the fixture briefings and a long word; if they disagree, the server computes the breaks with Textual's rule
  and the client shows them as fixed lines (the text still edited whole), at the cost of a wrap that waits for the
  server.
- [The recipes' steps change] → the images must equal the committed ones (ids normalised); a recipe that can't be
  driven through the presenter stops the change, not the picture.
- [The world placer's state machine (`making`, then pickers in turn, one `edit()` at the end)] → moved as is into the
  world area, the pickers as modal presenters with callbacks; `test_editor_world_placer.py`'s 21 tests are the gate.

## Migration Plan

None for data: the files are read and written as before. `uv run editor` stays the Textual editor; `--web` is the
whole editor in the browser until the cut-over (wave 8) makes it the default.

## Open Questions

Written into the spec as defaults, for the user to confirm:

- The briefing: CodeMirror with line wrapping (written, one code editor for both text areas), or the server drawing
  the briefing as cells and taking keys like an `Input`.
