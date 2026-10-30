## 0. Before starting

- [ ] 0.1 Read `docs/dev/ui.md` (structure, CBO list, timers) and `docs/dev/testing.md` (TUI helpers, markers); branch
  from `origin/main`
- [ ] 0.2 Reproduce the tree's buttons: a headless run of `EditorApp` at 160x50, print `#tools Button` regions (new
  x=0 w=9, copy x=10 w=10, export x=21 w=10, delete x=32 w=10) and where each label's first letter lands; keep the
  numbers for the test in 1.6
- [ ] 0.3 Check `FightApp` and `EditorApp` CBO with `uv run pytest tests/test_layout.py -k coupling` before and after
  (they must not reference a new class)

## 1. Tests first (from the delta specs)

- [ ] 1.1 `tests/test_levels.py`: swap the level keys (`greater_than_sign` where the test went down, `less_than_sign`
  where it went up) in the fight map tests (about lines 1132-1142, 1199, 1234; the placement test), the toast tests
  ("No level below the bar floor" at the left end, "No level above the mezzanine" at the right end, "This map has one
  level"), the title tests (`"Two Level Loft · the mezzanine (m)"`, `app.grid["name"] + " (m)"`); a three-level
  loft: `<` / `>` from the middle land on the neighbours, and the level order is `MV.level_order(grid) == [0, 1, 2]`
- [ ] 1.2 `tests/test_editor_levels.py`: swap `less_than_sign` / `greater_than_sign` (about lines 108, 116, 502, 521);
  the painter's `<` selects the button to the left of the highlighted one and `>` the one to the right (compare the
  buttons' `region.x`, not their indexes, so the test follows the bar whatever its order); the scenario placer's `>`
  goes up and a slot placed there is written `[x, y, 1]`; the bar's tooltips and `PAINTER_HELP` say left / right
- [ ] 1.3 `tests/test_viewport.py` or `tests/test_levels.py` (core): `MV.level_order()` for 1, 2 and 3 levels; the
  overview's `ov_spot()` puts the levels in that order
- [ ] 1.4 New `tests/panel_check.py` (helper, not a test file): `panels_of(app)`, `table_of(app)`, `problems(app)` as in
  design Decision 8
- [ ] 1.5 New `tests/test_panel_keys.py` (core, no app): every `Screen`, `ModalScreen` and `App` subclass defined in
  `fights.*` has a `PANELS` table or is in `ONE_PANEL` (with its reason); tables have unique keys; no key equals a
  `BINDINGS` key of the class owning the table or of a widget class it composes (`MapView`, `Selector`, `TreePane`,
  `MapPainter`, `ScenarioPlacer`, `OptionList`, ...); no key has a modifier; the exact tables of design Decision 5 (a regression test for the key letters)
- [ ] 1.5b In `tests/test_panel_keys.py` (core): no `Screen` / `App` class in `fights` has a `BINDINGS` entry with key `q` whose
  action is `quit` (or `app.quit`); each of `FightApp`, `MatchApp`, `StartApp`, `ScenarioApp`, `TournamentApp` and
  `EditorApp` binds `ctrl+q` with `priority=True` to a quit action; `StartApp` and `TournamentApp` show it (`show` not
  False). TUI (`tui_fight`): in `StartApp` and `TournamentApp` `q` does not exit and `ctrl+q` does (adapt the existing
  start-menu and bracket quit tests, which press `q`); the editor's `ctrl+q` still asks when unsaved
- [ ] 1.6 `tests/test_editor.py`: the tree's seven buttons, labels left-aligned (`styles.text_align == "left"`), and in
  the rendered rows "New"/"Folder", "Copy"/"Rename", "Export"/"Move" start at the same offset in their buttons;
  `TreePane.DEFAULT_CSS` has no `#folder-tools`
- [ ] 1.7 New `tests/test_panel_keys_fight.py` (`tui_fight`; `start`, `press`, `until`): on the fight screen
  `problems(app) == []`; `F`, `D`, `N` each focus `#side`, `#detailbox`, `#log` with the titles "Fighters (F)", "Details
  (D)", "Log (N)" and lit borders; a click on the log leaves the focus on `#actions` and a drag selects text;
  `focus_on_click()` is False; Esc returns to `#actions` from each of them and from the target line focused with Tab;
  Esc on the map still drops a destination (`app.dest is None`, focus on the map); big map (`M`): `N` focuses `#strip`
  whose top border reads "Log (N)", `D` and `F` toast and leave the focus; a big fight's title reads "Fighters (F) · by
  distance (v)"; the keys screen lists `F D N Esc` under Panes; the footer still shows exactly x, d, i, m, f, ? and ^q;
  the grouping test passes with the new bindings in `KEY_GROUPS`
- [ ] 1.8 Same file, the other screens, each opened with the helpers the existing tests use (`tests/test_start_menu.py`,
  `tests/test_tournament_screens.py`, `tests/test_fight.py` scenario and roster tests): `ScenarioPickScreen` `s` / `b`,
  `FighterPickScreen` `f` / `c` / `s`, `TournamentPickScreen` `t` / `s`, `MenuScreen` `m` / `d`, `TournamentApp` `b` / `s`
  (a panel key pauses the countdown like any key), `RosterScreen` `l` / `d`: with the path field focused and "data/fi" typed, `l` / `d` type into it; Esc leaves it (the roster
  list has the focus, the dialog is open, the text unchanged), then `d` focuses the summary; a second Esc closes the dialog;
  `problems(app) == []` on each, including the one-panel screens (no key needed, none claimed)
- [ ] 1.9 New `tests/test_panel_keys_editor.py` (`tui_editor`): for an action, a sheet, a creature, an object, a map, a
  scenario, a tournament, a tileset and the JSON tab: `problems(app) == []`; "Esc then key" from a focused `Input` (the
  action form's `name`, the map's name, a scenario entry field), from a closed `Select` and from the JSON text: Esc moves
  the focus to the enclosing panel (the tree for the JSON text), the field keeps its text, and then every key of the
  table focuses its widget; typing "bite" in `name` (it contains `t` and `i`) types and moves nothing; `F` / `n` switch
  the tab and the tab labels read "Form (F)" / "JSON (n)"; `M` with an action open toasts and keeps the focus; an open
  `Select` list closes on the first Esc and the second leaves the field; Esc in the painter drops the anchor and keeps
  the focus; Esc in a dialog still cancels; across the run every `PANELS` id was seen
- [ ] 1.10 Update the exact titles in `tests/test_fight.py` (`"Warehouse"` -> `"Warehouse (m)"` at about lines 5485,
  5499; the scenario picker's `"Scenarios (s)"`, `"Briefing (b)"` at about 6437; `"Slots"` and `"Fighter"` stay on the slot
  screen) and `tests/test_start_menu.py` (`#menu` title, about line 213)
- [ ] 1.11 `tests/test_layout.py` passes (engine has no Textual, `ui/editor` and `ui/fight` don't import each other, `FightApp` /
  `EditorApp` CBO <= 15, no function above complexity 19); `tests/test_docs.py` for the new `docs/dev/ui.md` text

## 2. The level keys

- [ ] 2.1 `src/fights/ui/mapview.py`: `level_order(grid)`; `MapView.BINDINGS` `less_than_sign` -> `level(-1)` "Previous
  level (the tab on the left)", `greater_than_sign` -> `level(1)` "Next level (the tab on the right)"; `action_level()`
  steps along `level_order()` and its toast names the closed direction ("No level below ..." / "No level above ...");
  `ov_spot()` / `ov_unspot()` / `level_names_line()` read the order; the class docstring
- [ ] 2.2 `src/fights/ui/editor/maps.py`: `LevelBar.sync()` builds its buttons in `level_order()`; the buttons' tooltip
  ("paint {n} (< / > on the map: the level on the left / right)"), `PAINTER_HELP`; `src/fights/ui/editor/scenarios.py`:
  the placer's legend hint and docstring; `PlacementScreen`'s docstring in `src/fights/fight.py`
- [ ] 2.3 `docs/manual/screenshots.py`: the `levels` recipe presses `greater_than_sign` (it showed the mezzanine with
  `<`)

## 2b. Quit

- [ ] 2b.1 `src/fights/ui/fight/start.py` (`StartApp`): drop `Binding("q", "quit", "Quit")`, make the `ctrl+q` binding
  visible; the `run()` docstring ("q, ctrl+q" -> "ctrl+q"); `src/fights/ui/fight/tournament.py` (`TournamentApp`): the
  same, and its docstring ("`q` quits"); nothing else binds a plain `q` to quit (inventory in design Decision 9)

## 3. The tree's buttons

- [ ] 3.1 `src/fights/editor.py` CSS: `#tools Button { width: 100%; min-width: 6; content-align: left middle;
  text-align: left; }`; `src/fights/ui/editor/tree.py`: delete the `#folder-tools` rules from `TreePane.DEFAULT_CSS`

## 4. Panel keys

- [ ] 4.1 `src/fights/ui/panels.py` (new, shared; imports no editor or fight module): `Panel`, `title_with_key()`,
  `panel_bindings()`, `focus_panel()`, `CONTROLS`, `PanelKeys` (design Decision 7)
- [ ] 4.2 Fight screen: `KEY_GROUPS` Panes gets `F` -> `focus_pane('side')`, `D` -> `focus_pane('detailbox')`, `N` ->
  `focus_pane('log')` (the strip while big), `escape` -> `home_pane` (with `check_action`); `action_focus_pane()` toasts for
  a hidden pane; `SelectableLog` focusable with `focus_on_click() -> False`; CSS for `#side:focus`, `#detailbox:focus`,
  `#log:focus`; titles through `title_with_key()` in `actions.py` (`Action`), `roster.py` (`Fighters`), `map.py`
  (`Board.map_title()`), the details (`Details`), `log.py` (`Log`), the strip's top border and its extra row in
  `screen_layout()` / `set_expanded()`
- [ ] 4.3 Other fight screens: `PANELS` and `panel_bindings()` on `ScenarioPickScreen`, `FighterPickScreen`,
  `TournamentPickScreen`, `MenuScreen`, `TournamentApp`, `RosterScreen` (borders and titles for its two panes, `l`,
  `d`; its `escape` action leaves the path field first, then dismisses; the header line says so); `PanelKeys` on the screens and small apps that need the action
- [ ] 4.4 Editor: `EditorApp.BINDINGS` gets the bindings from `panel_bindings(EDITOR_PANELS)`, one
  `action_focus_panel()`, and a priority `escape` -> `leave_field` (`check_action`: main screen, focus in an `Input`, a closed
  `Select` or a `TextArea`; focus to the enclosing panel, else the tree); `EDITOR_PANELS` in `ui/editor/panes.py`;
  titles and borders for `#tree`, `#right`, `#painter`, `#placer`, `#palette`, `#entries`, `#entry-fields`, `#scn-briefing`,
  `#tn-people`, `#ts-tiles`, `#ts-right`; the tab labels "Form (F)" and "JSON (n)" in `CenterPane.compose()`;
  `F` focuses the open form's first field for maps, scenarios and tilesets
- [ ] 4.5 `uv run python tests/select.py --run`; fix what shows (titles in other tests, the strip's row, the screenshots
  tests). Check `FightApp` / `EditorApp` CBO

## 5. Docs, manual and screenshots

- [ ] 5.1 `docs/dev/ui.md`: a "Panel keys" section (what a panel is, `CONTROLS`, plain keys and why no modifiers, Esc leaving a field and where the focus goes, the `PANELS`
  tables and the test that guards them, where a new panel's key goes, why `F D N S` and not `h j k l`, why the log is
  focusable but not on click, the level order); the CBO note (the apps gained no class)
- [ ] 5.2 `docs/dev/testing.md`: `tests/panel_check.py` and the three new test files in the "what each test file
  covers" list
- [ ] 5.3 Manual: `docs/manual/fight-screen.md` (a section "From the keyboard": the panel keys and their borders, Esc,
  `a` / `m` / `F` / `D` / `N`; the map pane paragraph and the log paragraph), `docs/manual/playing.md` (line about `<` /
  `>` on levels), `docs/manual/map.md` (the levels paragraph: `<` the tab on the left, `>` the one on the right),
  `docs/manual/editor.md` (a section "From the keyboard" with the key table by record and the "Esc, then the key" flow; the layout paragraph; the painter and
  placer key tables' `<` / `>` rows; the Levels section), `docs/manual/scenarios.md` (picker and slot screen keys),
  `docs/manual/tournaments.md` (the bracket's keys), `docs/manual/getting-started.md` (one line: `?` and the border
  keys; line 40: `ctrl+q` quits, not `q`), `docs/manual/playing.md` (line 28: `ctrl+q` quits), `docs/manual/tournaments.md` (line 66: the
  table row `q` becomes `ctrl+q`)
- [ ] 5.4 `uv run python docs/manual/generate.py` (keys.md: Panes group, the screens' tables, the editor's Everywhere
  table)
- [ ] 5.5 Screenshots, each `uv run python docs/manual/screenshots.py --only NAME`: `fight`, `move-preview`,
  `then-preview`, `ai-suggestion`, `big-map`, `overview`, `levels`, `threat-overlay`, `keys`, `placement` (unchanged
  panel: check only), `scenario-picker`, `slot-screen`, `start-resume`, `bracket`, `bracket-round-robin`,
  `editor-action`, `editor-strength`, `editor-object`, `map-painter`, `map-levels`, `scenario-placer`,
  `scenario-objectives`, `legend-effects`, `tileset-editor`, `editor-tournament`, `editor-folders`; look at `fight`,
  `big-map`, `editor-action` and `editor-folders` (the tree's buttons) by eye
- [ ] 5.6 No `CLAUDE.md` change beyond a pointer if `ui/panels.py` needs a mention in the package map

## 6. Checks

- [ ] 6.1 `uv run python tests/select.py --run` (core plus the fight and editor UI groups); the AI snapshots, the
  ratings and the benchmarks are untouched (no refreeze, no rating rerun)
- [ ] 6.2 `uv run ruff format --check .` and `uv run ruff check .`; `pyscn analyze src` grade B or better
- [ ] 6.3 By hand, in the author's terminal: Esc then `t` / `F` / `n` in the editor from a field, `F` / `D` / `N` on the
  fight screen, `<` / `>` on a map with levels in the fight and in the editor (record in the PR)
