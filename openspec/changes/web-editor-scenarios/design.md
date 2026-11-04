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

## What changed in practice

First pass (2026-11-04, part 1 of N; merged as `web-editor-scenarios` part 1):

- **Done:** section 1 but `Native`'s removal (`CodeEditor`'s `soft_wrap`: the adapter's `TextArea(soft_wrap=...)`,
  the code region's `wrap`, protocol 1.4, the client's CodeMirror `lineWrapping` with `white-space: break-spaces`,
  the bundle rebuilt; `tests/test_kit_scenarios.py`), the scenario half of sections 2, 3, 7 and 8: the scenario
  form's model (`fights.present.editor.scenarios`: every module-level name of `ui/editor/scenarios.py` and
  `scenario_rating.py`, re-exported there, and the entries, the placer's layers, the lint, the summary and the
  difficulty's work on the model; the native `ScenarioForm` and `ScenarioRating` call them, so the two front ends
  share one logic), `placer_text()`, the scenario form on the presenter (`fights.present.editor.scnform.ScenarioArea`:
  the fields, the briefing, the status line, the placer with its keys, a zone by two corners or a drag, the entry
  list, the entry's, objective's and wave's fields with the sides suggested, the body beside or above from `Sized`,
  undo and redo, the difficulty on a timer and a progress worker), `PickPresenter` (the pickers; `FolderPickPresenter`
  is one now), `NewScenarioPresenter`, New, Copy, Delete, Export and Apply JSON of a scenario, scenarios opening in the
  browser, the scenario form's parity (`tests/test_editor_maps_parity.py`: two forms at three sizes, seven states cell
  for cell, the difficulty fixed), the placer's Chromium smoke test, the side-by-side page of the scenario screens. As in 7a's first pass, the scenario area is the editor presenter's only where
  the host has no native forms (the web, the harness): the Textual editor still mounts its `ScenarioForm` in the
  `Native` slot, so its tests and the shots are unchanged.
- **Departures.** The pickers are drawn top left: Textual draws `PickScreen`'s kinds there (its `align` never reaches
  them), so `PickPresenter` has no `align` (Move's folder picker moved with it, to Textual's place). New scenario's map
  choice has a top margin: `#newscn Horizontal { margin-top: 1 }` reaches Textual's `SelectCurrent` (a `Horizontal`),
  said as the choice's new `current` part. The JSON tab is a soft-wrapped code editor: Textual's `TextArea()` always
  wrapped it (its default), so the browser now wraps it too. A pane holding one code editor is drawn as that editor
  with the pane's title (the briefing's border). The side fields' suggestions are the sides before the last edit, as
  Textual's suggester sees them. The difficulty's lint runs on the event (Textual's 0.2 s debounce of the summary is
  not kept: the result is the same). The parity of 200x50 stacks Dogs in the Alley's body (Textual does: the spec's
  "beside each other at 200x50" was a guess; the test holds the presenter to Textual at each size). In the browser
  the notices of the kinds not moved yet are tested on a tournament now.
- **Skipped: the speed work** (8.3, the speed requirement's rows and budget): superseded by `web-dom-client`, the
  user's decision of 2026-11-04 (the cell renderer is to be replaced by a DOM client, so `bench_ui.py` gains no rows,
  the host's share isn't optimised and no layout or render caching is added; renderer fixes only as the existing
  parity tests need). A first measure taken before the decision (`.scratch/web-editor-scenarios/bench.json`) is not
  kept in the docs.
- The `scenario-difficulty` recipe timed out on main too: its steps waited for every worker to end after opening
  the scenario and typing the party, and the level's rating runs for minutes; those two steps now wait for
  everything but the workers (`Do(..., workers=False)`) and the next step waits for the rating itself. Shot again,
  it differs from the committed SVG by the entry fields' "at night" line (added after that shot): committed anew.
- **Left:** tournaments, campaigns, worlds and the map picker (4.1 to 4.5), the Textual editor without native forms
  (section 5: `Native`, the form registry and the hooks; the recipes; `panes.py`'s rows; `generate.py`), the 119
  `tui_editor` tests onto the harness (section 6; recounted in `.scratch/web-editor-scenarios/tui_editor_counts.txt`:
  191 `tui_editor` now, the map side's files as 7a left them), `--open world:` in the browser (7.1, 7.3), the world
  form's bench row and parity, the docs' whole-editor wording.

Second pass (2026-11-04, part 2, `changes/web-editor-scenarios-2`):

- **Scope decisions by the user (2026-11-04).** Every benchmark and every piece of speed work is skipped: 8.3 (already
  skipped in part 1), the world form's bench row, any `tests/bench_ui.py` row; reason: the cell renderer is being
  replaced by a real DOM web client (`web-dom-client`, written on main in parallel). For the same reason no new
  cell-for-cell parity test of the web renderer was written for the tournament, campaign, world and map-picker forms
  (8.1's new forms) and the side-by-side page (8.4) wasn't built; the renderer, `layout.py`, `render.py`, the web
  host's region cutting and the client were left alone beyond what the editor needs to open every kind (nothing was
  needed). The existing parity tests pass. The web-editor delta's "The whole editor at parity" requirement keeps its
  text; its speed rows, side-by-side sign-off and "The placer's rows" scenario wait for `web-dom-client`.
- **Done:** every map-side kind is an area of the editor presenter (`EditorPresenter.areas` by mode); the
  tournament, campaign and world forms (`tnform.py`, `cpform.py`, `wdform.py`, on the new `area.FormArea`, their
  model in `tournaments.py`, `campaigns.py`, `worlds.py` and the world's parts) and the map picker
  (`mappick.MapPickPresenter`); the pickers are `fights.present.editor.pick.PickPresenter` kinds, one class each; the
  lints on the model (`blocking_errors()` calls each kind's `<kind>_problems(m, doc)`, no hook); `kit.Native`, the
  adapter's slot, the app's form registry and every hook gone; `EditorApp` a shell whose old form attributes are
  views (`fights.ui.editor.views.AreaView` kinds); `ui/editor/` reduced to re-exports, those views, Textual's
  `PickScreen`/`DimPickScreen` (FolderPickScreen's) and `panes.py`'s Esc out of a TextArea; `generate.py` reads the
  presenters' bindings (the key reference unchanged); the recipes through the presenter, the fourteen editor shots
  unchanged; the map side's `tui_editor` tests on the harness; `editor --web` opens every kind and `--open world:`;
  `E` in the web DM view starts the web editor.
- **Departures and decisions.**
  - The presenter keeps one door to its host: `host.dialog(d, then)` (was `native`), so the record half's dialogs
    stay the Textual editor's own AskScreen, ConfirmScreen and FolderPickScreen in Textual (the adapter test "New
    with the Fighters group highlighted" asks for NewFighterScreen); every other dialog is drawn from its presenter.
  - `E` in the browser (7.3) starts `editor --web` with the world's `--open` as a child process, which opens its own
    tab with the browser module (no client message, no protocol change); where the process can't be started the old
    message and copy remain. `web-world`'s requirement is modified in this change's delta (`specs/web-world`).
  - Two adapter bugs the move showed: a `PresenterMap` never took a drag in Textual (MapView's `drags()` said never
    and reset the state's at each mouse down; it now answers the MapState's `drags`), and a soft-wrapped TextArea
    whose border is set inline after its mount kept its first wrap (`rewrap()` after a redraw where the width moved;
    the parity test of an objective selected caught it under a parallel run). Two more under a parallel run: a
    tree's late repeat of the highlight it last reported (Textual sends one twice) reopened the record before when
    the view had moved on (the adapter drops a repeat of its last highlight while the view's cursor is elsewhere),
    and `ctx.scroll_to()` asked before the view is drawn again scrolled to the old layout (the adapter scrolls once
    the next redraw is laid out). A world body stacked dropped its column's padding, which Textual's inline
    `padding: initial` turns into None and fails on: the stacked style says `padding: 0`.
  - The harness learned what the moved tests read: a picker's old class name is its presenter's class
    (`ScreenView.__class__`), a list's options read as Textual's (`prompt`, `value`, `disabled`, `tooltip`), a
    selection list's `select()` / `toggle()`, New scenario's `maps`, and `until()` stops on a worker's progress that
    meets its condition, the worker's run left there (what a Textual test saw while the worker ran: "the first
    batch" of the party's rating; the rest of the run isn't waited for).
  - The world form (the world fork's notes): the NPC and arc sections keep Textual's one-row height (the old form had
    no height rule for them, and the shot must not change: worth its own fix); `--open` marks the box it opens with
    the class `opened` (the kit has no outline); no ctrl+z on a world (the old form had none); the recipe opens the
    world, then shows its city map in a second step (a Select's late `Changed` reset the map shown).
  - The tournament, campaign and world lints run on the event (Textual's 0.2 s debounce isn't kept, as the
    scenario's wasn't in part 1); a tournament round with no scenario keeps an editable extra-turns field (the kit has
    no `disabled`; typing in it writes nothing).
