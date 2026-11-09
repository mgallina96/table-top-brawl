# Testing

Behaviour: the `test-suite` spec. This file is the how and the why: tiers, fixtures, dice, the TUI helpers, CI.
What each test file covers is in its docstring.

## Tiers and selection

- Markers (`pyproject.toml`, `--strict-markers`): `tui_editor` (the test starts `EditorApp`), `tui_fight` (it starts
  any other app, screens and the screenshot recipe included), `slow` (statistical or exhaustive; a UI test is never
  also `slow`), `web` (it drives the web client in Chromium through Playwright; part of the core, skipped when no
  Chromium starts: `uv run playwright install chromium`, or another Playwright build's in the browsers folder,
  `tests/web_browser.py`). `conftest.py`'s `_app_marker_guard` fails a test that starts an app without its marker, at the
  `run_test()` call.
- **The core** is every test that is none of the three: about 2100 tests, 35 s with 16 workers.
  `uv run python tests/select.py --run` runs the core plus the UI groups the branch's changed paths can affect;
  `RULES` in `tests/select.py` is the one table (a `src/` path no rule matches adds both groups, anything else adds
  nothing; `tests/test_select.py` checks it). A new module under `src/` needs a rule if it should not trigger both.
- **The web client** (web-dom-client): no cell parity. The presenters' behaviour is their harness tests; the
  browser's structure and words are DOM tests in Chromium (`web` marker: `tests/test_web_client.py` per screen
  group and spec scenario, and the `test_web_*.py` files), reading elements by `data-id` (a component's id), never
  pixels; `web/client/test/` (Vitest) holds the style subset, the colours, the store's patching. Each Chromium test
  file shares one browser (a module fixture) and waits on the page (Playwright's wait_for_function), never a bare pause; a
  test that types waits for the field's `<input>` to hold the focus first (`field_focused()`). The look is the
  side-by-side page (`docs/dev/web.md`, "How parity is judged").
- **The budget** (the user, 2026-11-04): a change's selection finishes in five minutes of wall clock on the
  development machine (`BUDGET_S` in `tests/select.py`); the whole suite stays near ten minutes however big the
  project grows, since a slower loop costs more than the bugs it catches. A slow run is a failed run: `--run` passes
  `--session-timeout=300` (pytest stops between tests and still prints the 15 slowest), kills pytest with its xdist
  workers 30 s later if a test is still running (`taskkill /T` on Windows, the process group elsewhere), and exits 3
  for any run past the budget. Over budget, in this order: select better (a
  path that pulls in a whole UI group it can't affect gets a narrower rule), then make the slow tests cheaper: the
  presenter harness instead of a Textual app, one shared setup (a module-scoped fixture, a fight folder copied rather
  than played to its state) instead of one per test, a parametrised table instead of a test per case, the property
  checked once rather than at every size or seed, an expensive exhaustive check marked `slow`. Never raise
  `BUDGET_S`, and don't drop a test that covers a spec scenario to get under it.
- **Full**: `uv run pytest -n auto --dist worksteal --full` (about 2600 tests, 3 minutes): the `slow` tests and every
  item of the editor's browse tests (without `--full`, `conftest.sample()` keeps the first of each key plus the first
  and last). Not a gate: the nightly run and the `full-tests` label use it; run it by hand only when chasing a failure.
- Every test runs under pytest-timeout (120 s, `pyproject.toml`); a test that legitimately runs longer carries
  `@pytest.mark.timeout(N)` with a comment saying why (`tests/test_timeouts.py` checks).
- **CI** (`.github/workflows/tests.yml`): a PR runs only the `lint` job (`uv run ruff format --check .`,
  `uv run ruff check .`), which has `continue-on-error: true`: it never blocks a merge. Implementers still run
  `ruff format .` and `ruff check --fix .`. The tests run only on a PR labelled `ci` (the selection against the PR's base) or
  `full-tests` (everything); the full suite also runs nightly on `main` when it moved. Nothing runs on a push to
  `main`. The runner is Linux: path case and CRLF assumptions that Windows forgives fail there, so label a PR that
  touches paths or newlines `ci`. The gate is the local selection of the touched areas; turn PR tests back on if the
  project gets contributors.
- Layout rules are tests: `tests/test_layout.py` (import rules, no timed `pilot.pause()`). There is no complexity or
  coupling gate (pyscn is an on-demand tool), and no test asserts wall-clock speed.

## Tests never read `data/`

`conftest.py` sets `FIGHTS_DATA` (which `paths.DATA` honours) to `tests/fixtures/data/`, a test-owned snapshot laid
out like `data/`, before anything imports `fights`; only `tests/test_shipped_data.py` reads the real data
(`paths.SHIPPED`), and only for validity. A content edit must never fail the suite. A test that needs a new kind of
fixture adds it there under a name that says what it is for, or builds a synthetic sheet. Fixture files keep readable
stems (`aida_grassi.json` is "Aida Grassi") while shipped files are uuids: tests assert ids (the file stem), and
spawned creatures have uuid ids.

That root has no `settings/` folder, so it is one implicit setting, `default`, and every program run in a test
activates it unchanged. Inheritance is tested on `tests/fixtures/settings/` (`base`, a `child` extending it, child the
default): a test copies it into `tmp_path` and points `paths.DATA` at the copy (the `tree` fixture of
`tests/test_settings.py`). Every program a test runs activates a setting; `conftest.py` puts the constants back
afterwards (`settings.snapshot()` / `restore()`). `test_shipped_data.py` checks each shipped setting's merged library.

## One fight per test, in `tmp_path`

An autouse `_fight` fixture opens a fight in `tmp_path / "fight"`; `R.CLI_FIGHT` and `fight.LOG_DIR` point into
`tmp_path` too, so nothing reaches `data/`. `make_char("A", stats=, actions=, current=)` writes a synthetic sheet
(`A.json`: the id is the name, `file=` makes it another stem), joins it to the test's fight and returns a live view of
its status. A sheet dict built by hand needs an `_id` (`R.fid()` has no fallback). Helpers: `arrange()` and `only()`
for positions and the scene, `clinch()`, `pin()` and `grapple()` for relations, `saved_status()` and `state_of()` to
read `fight.state` back. Actions: `conftest.action(**kw)` builds a minimal strike in the step shape (`damage=`,
`on_hit=`, `roll=`, `before=`, `on_miss=`, lists of steps), `tweak()` edits one step; a hand-written old-style dict
goes through `migrate_action()` first, since the engine reads only the new shape.

## Dice are named, not ordered

`ScriptedDice` (`dice.Scripted`) serves rolls by name from `dice.ROLLS`, so reordering the engine's draws breaks
nothing:

- `ScriptedDice({"attack": 6, "defense": 5, "damage": 3})` is a jab that hits for 3. A damage, heal, hold, cell or fall
  roll is scripted as its total, checked against its spec.
- A list is consumed in the order that name is rolled; `"name:who"` (a fighter's name or id) is used before the plain
  key, which tells two clinchers' `defense` apart; `always(v)` never runs out.
- An unscripted roll fails the test (`UnscriptedRoll`, naming what is scripted) unless `otherwise=` gives a `Dice` or a
  face; `ties=` scripts tie-breaks.
- A scripted value never rolled fails the test at the end (an autouse check), unless `spare=True`; give a reason. A
  value outside the die fails at once.

`spread` is rolled by a burning fighter's clinch partner at the end of the burning fighter's turn. The fire-and-water
cells are `tests/fixtures/data/maps/elemental_yard.json`.

Assert on events, not strings: `out.has(EV.Down, who="B")`, `out.first(EV.Moved, phase="before")`. Where the narrator's
JSON is the subject, use `conftest.rec(out)` (what the command line prints). `tests/test_events.py` checks every event
type has its template, round-trips JSON and carries no digit in a notice.

## Snapshots

Reference values use syrupy with the JSON extension, one readable file per assertion under `tests/__snapshots__/`:
`test_frozen_ai.py` (the AI's suggestions and duels), `test_narration_golden.py` (the narrator's words and the command
line's JSON on seeded fights), `test_steps_golden.py` (every fixture action's outcomes on seeds 0 to 19 plus hand-made
scenes) and `test_viewport.py`. Update a snapshot only on purpose, for that one file, never under `-n`:
`uv run pytest tests/test_frozen_ai.py --snapshot-update`. A narration or step snapshot that changes means a
player-visible change: it needs the change's say-so. The AI's snapshots are a tripwire: refreeze after an intended
AI change with the one command above, no justification and no rerating (`docs/dev/ai.md`).

## TUI tests

A screen moved onto presenters is tested in `tests/present.py`'s harness (no app, no marker: keys, clicks, the
view by id, a manual clock, workers in step; see [presenters.md](presenters.md)); a few `tui_fight` tests prove the
Textual adapter draws it.

A TUI test never asserts after a bare `pilot.pause()`: it waits through `tests/tui.py`.

- `await until(pilot, lambda: <the assertion>)` for an effect; `settled(pilot)` when nothing should be pending;
  `press()`, `click()` and `start()` wrap the pilot with the same wait.
- A fight whose AI plays itself is never settled: wait for its effect with `until()`.
- **No test waits real time.** `ManualTimers(app, monkeypatch)` puts `set_timer`, `set_interval` and the app's clock in
  the test's hand (`advance(seconds)` runs what falls due). "It won't happen" is asserted on the state that rules it
  out (no timer armed), never by waiting. `test_layout.py` refuses a timed pause.
- Reach an app's parts through the area accessors: `app.map_form`, `app.records`, `app.scenario_form` in the editor,
  `app.board`, `app.roster`, `app.actions`, `app.autoplay` in the fight.
- Panel keys: `tests/panel_check.py` (`problems(app)`, `panels_of`, `table_of`: reads only) is asked of each screen;
  `test_panel_keys.py` (core) holds the static checks, `test_panel_keys_fight.py` and `test_panel_keys_editor.py` open
  the screens and press the keys.
- The editor's rating runs only with the `rating` fixture; other editor tests leave
  `EditorPresenter.compute_rating` a no-op.
- The editor's tree is the presenter's: `tests/tui.py`'s `tree_to(app, pilot, node_id)` (a record or a kit node id:
  `group:sheet`, `folder:map:city`, `owner:<key>`, `action:<key>:<id>`, `map:<path>`), `node_id()`, `tree_label()`
  and `tree_labels()` find nodes by id (on either app); `app.groups[...]`, `app.maps_node` and a record's `nodes` /
  `node` are the adapter's Textual nodes in Textual, `tests/editor_harness.py`'s `NodeView`s on the harness (their
  `data` is the kit id either way). The record half's tests run on the harness (below); `pending()` counts a
  presenter screen whose new widgets are still mounting.
  The scenario form's difficulty panel likewise rates only with the `scenario_rating` fixture (conftest switches
  `ScenarioRating.auto` off otherwise: its playouts would load every test that opens a scenario); a test of it never
  calls `settled()` once the scenario is open (the worker runs for a while) and waits with `until()`.
- `tests/stress.sh 3` (`STRESS_WORKERS=8` here) stays a tool for hunting an intermittent failure; it is not a step.
- No retry plugins; a flaky fight-screen test is fixed or skipped when it fails.

### The fight's tests, counted per screen (web-fight)

The fight's `tui_fight` tests move to the harness screen by screen (the `web-fight` change). Counted with
`uv run pytest --collect-only -q -m tui_fight` on 2026-11-03, before any moved:

| Screen | `tui_fight` before | harness after | `tui_fight` after |
| --- | --- | --- | --- |
| the fight screen and its dialogs | 375 | 366 | 13 |
| the map picker (`TestMapPicker`) | 10 | 10 | 1 |
| placement | 12 | 12 | 1 |
| the scenario picker and the slot screen | 14 | 12 | 3 |
| the free fight from the menu | 4 | 6 | 1 |

(After the move, 2026-11-03, from `pytest --collect-only` with and without the marker: the fight screen's "before" counted
376 there, part 3's "a jab as before" included. "Harness after" is the tests of that screen with no `tui_*` marker
that were `tui_fight` before, plus the free fight's new loop tests; "`tui_fight` after" the ones kept in Textual and
`tests/test_fight_adapter.py`'s.)

Per file: `test_fight.py` 323, `test_fight_undo.py` 22, `test_panel_keys_fight.py` 16 (13 of the fight),
`test_motion.py` 9, `test_callouts.py` 9, `test_levels.py` 9, `test_start_menu.py` 8 (6 of the fight),
`test_summary.py` 5, `test_yield.py` 5, `test_creatures.py` 4, `test_fight_area.py` 4, `test_compel.py` 3,
`test_size_screens.py` 2, `test_scramble.py` 1. The kit's new components (`Selector`, `Log`) have their parity tests
in `tests/test_kit_fight.py` (`tui_fight`, they drive Textual) beside harness and web-host tests with no marker.

Part 2 put the fight's logic in `FightLogic` (`fights.present.fight.logic`), which `FightApp` and `FightPresenter`
both are, so the 415 `tui_fight` tests above now run that logic in Textual as they are; none has moved to the
harness yet. The presenter's own tests: `tests/test_web_fight.py` (the fight on the web host and in the harness:
`fight --web`, a turn, the AI's worker and the delay on the harness's clock, copying, the not-here-yet screens; one
`web` test in Chromium) and the fight's cell-parity file (FightApp's screen and the web host's cell for cell,
`tui_fight`; gone with the renderer in web-dom-client). Two fight folders built alike are compared: build each with `FS.fight_setup()` from the same
command line (its own `--logs`), never one session shared by both. A motion on the web host waits for its timer,
which a test runs by hand (`maps["map"].on_timer("motion")`, then `drain_maps()`).

Part 3 made `FightApp` the adapter over `FightPresenter`, so the 415 tests above now drive the presenter through the
Textual adapter; still none has moved to the harness (the counts stand). What changed in them is the screen's
geometry, not its behaviour: the map's, the log's and the strip's borders are their panes' (`#mappane`, `#logpane`,
`#strippane`: measure, click and read titles there; `outer()` and `panel_check.title_of()` know it), the map's state
and text are `app.part("map")` (`render()` included), a motion plays on `MapState.play`, and a widget focused by
hand needs `settled()` before a key (Textual's `focus()` lands on its next turn). The new dialogs' tests: the target
list, the scene tags, the add-object screen and the roster in the harness (`tests/test_web_fight.py`), their cells
under the adapter against the renderer (`test_fight_parity.py::test_the_dialogs`).

Part 4 moved them (`tests/fight_harness.py`): `RecordingFight` is the old `RecordingApp` on the presenter, built from
FightApp's arguments, and its `run_test()`, `press()`, `settled()`, `until()`, `start()` and `click()` keep the old
tests' shape on a `HarnessPilot` (Textual's pilot still gets tests/tui.py's, so a helper serves both). What a test read
off a widget it reads off the part or the component under that id (`app.query_one("#detail").render()`,
`app.query_one("#actions").highlighted = i`, `app.screen` the presenter on top, a dialog's `query_one()` and `query()`
too); a list's `highlighted` set is always reported (Textual's list reports the highlight a rebuild set, which the
fight takes as the user's). Nothing runs by itself: `settled()` runs the workers, `until()` the workers and then the
clock a timer at a time (it fails when nothing is left to run), `ManualTimers` is the harness's clock, a motion's
frames fall due one by one as in FightApp. What only Textual shows stays `tui_fight`, beside its screen's tests or
in `tests/test_fight_adapter.py`: the log's mouse selection, the footer, ctrl+c, the theme's tiles, the strip held
by Textual's scroll, the panel-key checks (`panel_check` reads widgets), the menu's terminal loop, placement by the
cursor, the map picker's preview, the sides screen's widgets, a click on the roster, the keys screen and a resize,
the slot screen's open list. The start menu's fights run on the web's play loop in the harness
(`test_start_menu.py::play_loop()`); the parity tests (`test_fight_parity.py`) now cover the dialogs and the scenario
screens too.

### The runs' tests, counted per screen (web-campaign-tournament)

The tournament's and the campaign's `tui_fight` tests move to the harness one for one (counted with
`uv run pytest --collect-only -q -m tui_fight` on 2026-11-03 before, 2026-11-04 after):

| Screen | `tui_fight` before | harness after | `tui_fight` after |
| --- | --- | --- | --- |
| the bracket and a match (`test_tournament_screens.py`, the bracket's panel keys, the menu's cup) | 50 | 50 | 4 |
| the party picker, the campaign screen and a step (`test_campaign_screens.py`, another setting's run) | 12 | 14 | 2 |

The six kept in Textual prove what only Textual runs: `test_the_bracket` (the panel-key check reads widgets),
`test_the_countdown` (the countdown under `ManualTimers` through the adapter's context), `test_starting_a_cup` and
`test_starting_a_campaign` (the menu to the run and back in the Textual loop), `test_quit_mid_match_and_resume` (a
match through `TournamentApp` and `MatchApp` over the flow's presenters), `test_a_run_of_another_setting`. A flow on
the harness: `tests/loop_scripts.py`'s `flow_scripted()` replaces `presenter_host.run_flow()` and drives each screen
in a Harness of its own with the next script (`fight_harness`' `press()`, `until()` and `settled()` take its pilot);
`scripted()`, `argv()`, `pick()`, `win_step()`, `survive_step()`, `text_of()` and `new_state()` are the Textual loop
the world's tests still import from `test_campaign_screens`. A test that patched `FT.COUNTDOWN` or `FT.match_app`
patches `fights.present.tournament`'s `COUNTDOWN` and `match_fight` (the flow reads them). Beside them:
`tests/test_web_campaign_tournament.py` (the runs on the web host and in the loop, a fresh interpreter, two
Chromium tests) and the runs' cell-parity file (12, `tui_fight`; gone with the renderer in web-dom-client).

### The world's tests, counted per screen (web-world)

The world's `tui_fight` tests move to the harness one for one (counted with `uv run pytest --collect-only -q -m
tui_fight` on 2026-11-03 before, 2026-11-04 after; `tests/test_world_counts.py` holds the rows to the collection):

| Screen | `tui_fight` before | harness after | `tui_fight` after |
| --- | --- | --- | --- |
| the world screen (`test_world_screens.py`, rest, roam, arcs, road, the party's money, `test_world_adapter.py`) | 19 | 17 | 7 |
| a place, peace, talk and trade (peace, night, NPCs, trade, the money's two till tests) | 38 | 37 | 1 |
| saves and the Load screen (`test_saves_screens.py`) | 13 | 15 | 0 |
| the DM view and the DM app (`test_dm_screens.py`) | 18 | 17 | 2 |

The ten kept in Textual prove what only the adapter or the terminal does: the world screen's first draw
(`test_the_first_look`), the start menu's New world into the Textual world screen (`test_starting_a_world`), the
trade panel's arrows across its columns (`test_a_round_at_the_bar`), the DM form's select and tick
(`test_through_the_menu_in_textual`, a copy of the harness test), `fight --dm` opening the Textual DM app, and
`tests/test_world_adapter.py`'s parity of the kit's new pieces (the map's arrows, Enter in a field, only digits), the
editor suspending the terminal (`test_the_terminal_waits`) and the save-as name typed in Textual. The world on the
harness: `tests/loop_scripts.py`'s `world_scripted()` patches `App.run()` so that a `PresenterApp`'s program (the
world screen, a place's `PlaceFight` / `PeaceFight`, the party picker) runs in a Harness of its own with the next
script (`textual=` keeps some classes in Textual, `menu=True` runs the start menu's script on its Harness); a
presenter answers `screen` and `screen_stack` there (the harness's top and stack), `timers.advance(FW.REFRESH)` is
`fight_harness.ManualTimers` over the harness's clock, which looks at the watched files. The screens' ids moved in
two places: `#worldinfo` and `#entries` are panes around `#worldinfotext` and `#entriestext` (a harness view of a
pane holding one text renders that text). Beside them: `tests/test_web_world.py` (the web host, the play loop,
table play, the DM's server, a fresh interpreter) and the world's cell-parity file (`tui_fight`, gone in web-dom-client: cells against
Textual's; a step there is a key, a callable run on the presenters from outside an event (the app draws again after
it) or a `Wait`, which Textual waits for and the web host must already hold: a worker's result, the rated danger
overlay, is filled in by hand on the web side, whose session has no loop to run it).

### The editor's record half, counted per file (web-editor-records)

The record half's `tui_editor` tests (actions, sheets, creatures, objects, the JSON, saving, the tree's operations)
moved to the harness one for one (counted with `uv run pytest --collect-only -q -m tui_editor`, and with `-m "not
tui_editor and not tui_fight"` for the unmarked ones, on 2026-11-04 before (origin/main at b3d886b) and after;
`tests/test_editor_counts.py` holds the rows to the collection):

| File | `tui_editor` before | unmarked before | moved to the harness | `tui_editor` after |
| --- | --- | --- | --- | --- |
| `test_editor.py` | 84 | 11 | 36 | 48 |
| `test_editor_records.py` | 36 | 1 | 29 | 7 |
| `test_editor_folders.py` | 19 | 0 | 12 | 7 |
| `test_panel_keys_editor.py` | 17 | 0 | 10 | 7 |
| `test_editor_settings.py` | 11 | 0 | 9 | 2 |
| `test_editor_area.py` | 3 | 0 | 3 | 0 |
| `test_editor_attitudes.py` | 2 | 0 | 1 | 1 |
| `test_editor_money.py` | 1 | 0 | 1 | 0 |
| `test_editor_size.py` | 2 | 0 | 2 | 0 |
| `test_editor_trade.py` | 2 | 0 | 2 | 0 |
| `test_editor_adapter.py` | 0 | 0 | 0 | 5 |

The 105 moved run on `tests/editor_harness.py`, which gives them the old shape as `fight_harness.py` does the
fight's: `editor_app(d)` is `HarnessEditor` (EditorApp's arguments, the editor presenter on the same model, no
native forms) and `drive()` (test_editor's, which takes either app) puts it in a Harness at 200x60. The app keeps
EditorApp's names (the model's attributes, `ed`, `rows`, `char_rows`, `step_lists`, `records`, `object_form`,
`groups`, a record's `nodes`); a widget is the component drawn under its id (`EView`: `query_one(Input)` inside a
row, `.value = "3"` its Changed, `.press()`, `.focus()` as Textual's, `load_text()`, a row's `f`, `read()` and
`write()`), a tree node a `NodeView` (one per id, so `node.parent is app.groups["sheet"]` holds), `app.screen` the
presenter on top, and `ConfirmScreen`, `AskScreen`, `NewFighterScreen`, `NewCreatureScreen` and `FolderPickScreen`
there answer isinstance() for its presenters. A test's `app.notify = ...` catches the presenter's notifications.
`fight_harness`' `press()`, `settled()`, `until()` and `click()` take either pilot. What changed in the bodies:
`make_app(` to `editor_app(` and the screens' classes to the stand-ins (`.scratch/web-editor-records/port.py` did
it), two `isinstance(app.focused, ...)` checks to the component's kind, and `test_panel_keys_editor.py`'s table
check on the harness (`editor_harness.problems()`, `shown_rows()`, `title_of()`: the presenter's view). The 72 kept
in Textual are the map side's (their check needs a native form: a map's or a scenario's, a tournament's, the
painter, the placer, the map-side panel keys) and what only Textual shows: the table seen whole, the tool buttons'
alignment, and `tests/test_editor_adapter.py` (a form of each record kind in Textual's widgets, the Tree's cursor,
an open Select and the TextArea applied, a dialog as the editor's own screen, a native form mounted once).

### The editor's map side, counted per file (web-editor-maps)

The maps' and tilesets' `tui_editor` tests moved to the harness one for one (76 of them: the painter, the legend,
layers and levels, tiles and tilesets, New, Copy and Delete of a map; counted as the record half's were, on
2026-11-04 before (origin/main at daf42de, the change's first part merged) and after; `tests/test_editor_counts.py`
holds these rows to the collection, and the record half's table above to its own numbers):

| File | `tui_editor` before | unmarked before | moved to the harness | `tui_editor` after |
| --- | --- | --- | --- | --- |
| `test_editor.py` | 48 | 47 | 34 | 14 |
| `test_editor_records.py` | 7 | 30 | 2 | 5 |
| `test_panel_keys_editor.py` | 7 | 10 | 3 | 4 |
| `test_editor_settings.py` | 2 | 9 | 2 | 0 |
| `test_editor_levels.py` | 21 | 2 | 18 | 3 |
| `test_editor_rules.py` | 18 | 0 | 4 | 14 |
| `test_editor_tilesets.py` | 11 | 0 | 11 | 0 |
| `test_editor_rest.py` | 3 | 1 | 2 | 1 |
| `test_editor_adapter.py` | 5 | 0 | 0 | 9 |
| `test_editor_maps_parity.py` | 9 | 0 | 0 | 28 |

The 76 run on `tests/editor_harness.py`, whose `HarnessEditor` borrows `EditorApp`'s views of the presenter's map
and tileset areas (`app.map_form`: `painter()` the painter's `MapState` with the area's glyph, tool and layer;
`panel()` the legend panel's fields by their old names, a choice read as the old Select was, an int or Textual's blank;
`level_bar()` with `names`, `level`, `picks`; `app.tileset_form` with `tile_list`), and gains stand-ins for
`LegendDetailScreen`, `NewMapScreen`, `NewTileScreen`, `NewTilesetScreen`, `RenameScreen` and `RuleRow`, an option
list's `option_count`, `get_option_at_index()` and `highlighted`, a rule row's `kind` and fields, the legend dialog's
`rows()`, the theme (a light one draws with `light`) and, for a map test that reads a scenario's errors, the scenario
form's lint (ScenarioForm's own functions then; the scenario form's view since wave 7b). The harness lays the view out after each change, as
Textual does, so the painter's window is fitted (`Sized`). What changed in the bodies
(`.scratch/web-editor-maps/port.py` did the marker, `make_app(` and the screens): the shared helpers' waits through
`fight_harness` (`click()` takes a component's view), `test_editor_settings.py`'s two on `harness_app_in()`, a
compact leveled map painted back is no longer unsaved (the spec's undo to the file's state) so the test marks it to
save it byte for byte, and the scenario form's map list in "a map a scenario uses" read as the model's (its form is
wave 7b's). Kept in Textual: wave 7b's 119 (scenarios, tournaments, campaigns, worlds, the placers, the map
picker), the adapter's smoke tests (`tests/test_editor_adapter.py`: four for the map side, the painter a `MapView`
drawn from the presenter, a map edit marking the tree, the legend dialog, a tileset's widgets mounted from the view),
the parity tests (the map side's cell-parity file, the tileset's six new; gone in web-dom-client), the table seen whole and the tool
buttons' alignment, and `test_select.py`'s one (`web-editor-scenarios` part 1 adds the scenario form's thirteen
parity cases to `test_editor_maps_parity.py`, against Textual's native form, and moves no test yet: its scenarios'
tests are `tests/test_editor_scenarios_web.py` and `tests/test_kit_scenarios.py`). New beside them in the first part: `tests/test_kit_maps.py`,
`tests/test_editor_presenter_maps.py` (the map and tileset forms' scenarios on the harness) and the painter's
Chromium test in `tests/test_web_editor.py`.

### The editor's map side, wave 7b, counted per file (web-editor-scenarios)

The scenarios', tournaments', campaigns' and worlds' `tui_editor` tests (and the map picker's, the placers', the
map-side panel keys') moved to the harness one for one (122 of them, 131 with the spec scenarios' new tests in the
same files; counted on 2026-11-04 before (main at 9b1d11c, part 1 merged) and after; `tests/test_editor_counts.py`
holds these rows to the collection, the earlier tables to their own numbers):

| File | `tui_editor` before | unmarked before | moved to the harness | `tui_editor` after |
| --- | --- | --- | --- | --- |
| `test_editor.py` | 14 | 81 | 14 | 0 |
| `test_editor_records.py` | 5 | 32 | 5 | 0 |
| `test_panel_keys_editor.py` | 4 | 13 | 5 | 1 |
| `test_editor_levels.py` | 3 | 20 | 3 | 0 |
| `test_editor_rules.py` | 14 | 4 | 14 | 0 |
| `test_editor_rest.py` | 1 | 3 | 1 | 0 |
| `test_editor_attitudes.py` | 1 | 1 | 1 | 0 |
| `test_editor_world_placer.py` | 21 | 0 | 21 | 0 |
| `test_editor_tournaments.py` | 18 | 0 | 21 | 0 |
| `test_editor_roads.py` | 8 | 0 | 8 | 0 |
| `test_editor_campaigns.py` | 8 | 0 | 9 | 0 |
| `test_editor_worlds.py` | 4 | 0 | 8 | 0 |
| `test_editor_peace.py` | 4 | 0 | 4 | 0 |
| `test_editor_npcs.py` | 4 | 0 | 4 | 0 |
| `test_editor_dm.py` | 4 | 0 | 4 | 0 |
| `test_editor_arcs.py` | 4 | 0 | 4 | 0 |
| `test_editor_night.py` | 3 | 0 | 3 | 0 |
| `test_editor_roam.py` | 2 | 0 | 2 | 0 |
| `test_editor_adapter.py` | 9 | 0 | 0 | 14 |

Every form is the presenter's in Textual too, so they need no Textual app: the views `app.scenario_form`,
`tournament_form`, `campaign_form` and `world_form` (`fights.ui.editor.views.AreaView` kinds, a placer's MapState
behind `placer()`) serve both apps, a picker's old screen class is its presenter's class (`ScreenView.__class__`
answers isinstance() for it), a list's options read as Textual's (`prompt`, `value`, `disabled`, `tooltip`), a
selection list takes `select()` and `toggle()`, and `until()` stops at a worker's progress that meets its condition
(what a Textual test saw while the worker ran). What changed in the bodies: `make_app(` to `editor_app(`, the
screens' classes to the harness's stand-ins, a widget's old `name` to its id. `tui_editor` holds what only Textual
shows: the adapter's tests (`test_editor_adapter.py`: a form of each kind drawn from the view, no native form or
hook left, a drag on the placer, the world form's `scroll_to()`, Enter folding a step), the parity tests, the table seen whole, the tool
buttons' alignment, the folders' and the tree's Textual checks, and `test_select.py`'s one.

## Benchmarks

Offline, not collected, hand-run tools: `tests/bench_grid.py --check` (suggestion timings per scene, and
`frozen_cases()` for the snapshot), `bench_quality.py --what versus` (mirror duels), `bench_rating.py`,
`bench_search.py` (playout candidates), `bench_fidelity.py`, `bench_data.py`, `bench_ui.py` (the Textual fight
screen's and the start menu's baselines against the web host's (`--only start`), and `--parity --shipped` for the
side-by-side page; see
[web.md](web.md)). No gate; odd AI behaviour is fixed as it shows up.

## The docs are tests too

`tests/test_docs.py` (core): every backticked code name and repository path in `docs/dev/*.md`, CLAUDE.md,
`openspec/config.yaml` and the agent file must exist (`ast` over `src/`, `tests/` and `docs/manual/*.py`; data ids
count); `docs/dev/` is a fixed set of files (no size budgets); a stale name in a spec is a warning. A false positive is fixed
by rewording, or one `THIRD_PARTY` entry. `tests/test_manual.py` checks the manual's generated sections, links, flags
and screenshots.
