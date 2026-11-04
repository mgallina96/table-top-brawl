## 0. Before starting

- [x] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md` (the editor), `src/fights/editor.py`,
  `src/fights/ui/editor/` (`records.py`, `fields.py`, `steps.py`, `tree.py`, `folders.py`, `docs.py`, `objects.py`,
  `inherit.py`, `dialogs.py`, `panes.py`, `export.py`), where the map-side forms touch the app (`grep` for
  `query_one("#problems`, `#stats`, `#help`, `mark_dirty`, `show_dirty`, `add_doc`, `.node`, `clear_panel`),
  `src/fights/present/`, `src/fights/ui/presenter_host.py`, `src/fights/web/host.py`, `tests/present.py`,
  `tests/tui.py`; check which of `Select`, `Checkbox`, focus styles, the notification's timeout, tooltips, scoped
  bindings and worker progress `web-fight` has already landed, and use those
- [x] 0.2 Recount the `tui_editor` tests per file (`uv run pytest --collect-only -q -m tui_editor`), mark each as the
  record half's or the map side's as design.md's table does, and keep the list in `.scratch/web-editor-records/`

## 1. The kit

- [x] 1.1 `fights.present.kit`: `Grid`, `Tree` and its nodes, `Tabs`, `Switcher`, `Collapsible`, `CodeEditor`,
  `Native`, a component's `tooltip`, an integer `Input`, the new style keys; `Select` and `Checkbox` if `web-fight`
  hasn't added them; events `NodeHighlighted`, `NodeSelected`, `NodeToggled`, `WorkerProgress`
- [x] 1.2 `behave`: the tree's keys from `Tree.BINDINGS`, a collapsible's `enter`, the tabs' `left` / `right`, the
  integer field's refusals, the clicks; `keys.route()`: bindings scoped to a pane, innermost first
- [x] 1.3 The context: `notify(..., timeout)` (if `web-fight` hasn't), `run_worker(fn, name, progress=True)` in the
  adapter, the web host and the harness
- [x] 1.4 The adapter: a `Tree` with the kit's ids on its nodes, `TabbedContent`, `ContentSwitcher`, `Collapsible`,
  `TextArea`, `Grid`, a `Native` slot mounted once and kept, tooltips
- [x] 1.5 The layout engine: `layout: grid` (`grid-size`, `grid-columns`, `grid-gutter`), `min-height`, `max-height`,
  `content-align`; the renderer: the tree (guides, arrows, cursor with and without focus), tabs, collapsibles, a
  `Select` closed and open, a `Tick`, an integer field, a tooltip on a component, a `Native`'s text
- [x] 1.6 The harness: set a field, pick a choice, move a tree's cursor by id, edit a code editor, workers' progress
- [x] 1.7 Tests, one per scenario: a native widget kept, progress before the result, a binding scoped to the tree's
  pane (on the editor, after 3), the editor in the harness (after 3), forty nodes two closed, letters in a number;
  the kept ones (a pane's title, a map in Textual, a screen's result, focusing the details, a letter in a text field,
  the New menu in the harness, the buttons centred, a motion on the harness's clock) still pass
  (part 6: the tree's pane's `m` and the editor in the harness in `tests/test_editor_presenter_scenarios.py`)

## 2. The model out of Textual

- [x] 2.1 `fights.present.editor`: the pure half of `ui/editor/docs.py` (`Source`, `Owner`, `ObjectDoc`, the loaders,
  `get_path()`, `set_path()`, `sorted_actions()`, `numbered()`, `write_atomic()`), the field specs from `fields.py`,
  `step_fields()` and `allowed_kinds()` from `steps.py`, re-exported where they were (a test lists the names)
- [x] 2.2 `EditorModel`: the records of every kind, the open record, the trash, `gen`, the caches, `unsaved()`,
  `blocking_errors()` with the map-side lint hook, `save()`, `target_kind()`, `used_by()`, `scenarios_naming()`,
  the scenario lookups the record half uses (`preset_owner()` moved beside it)
- [x] 2.3 `Folders` and `LinkRewriter` by `(kind, rel)` and by record; `Inherit` on the model; the tree's nodes and
  labels computed from the model (`fights.present.editor.tree`), with the ids design.md lists
  (part 5: `FolderModel` and `LinkRewriter` in `fights.present.editor.moves`; the Textual `Folders` is
  `FolderModel` with the tree's nodes)
- [x] 2.4 `codec`: `to_parts()`, `from_parts()` and `canon()` per field kind, every rule of `FieldRow.read()`,
  `write()` and `canon()`; the step lists' state (add at the slot, the stash, the allowed kinds, the margins, the
  titles); the condition lists' rows
- [x] 2.5 The record areas' logic on the model: an action's, a sheet's, a creature's and an object's field changes,
  the sections switched off and on, the visibility rules, the checks, the figures' and the rating's workers with
  `gen` and progress, New / Copy / Delete of actions, fighters, creatures and objects, Export, apply JSON
  (part 5: objects in `fights.present.editor.objects`, Export in `fights.present.editor.export`)

## 3. The editor presenter

- [x] 3.1 `EditorPresenter` and `EditorProgram`: the view with the Textual editor's ids (header, `#left` with
  `#tree` and `#tools`, `#center` with `#tabs`, `#forms`, `#json`, `#jsonbar`, `#help`, `#right` with the matchup,
  `#problems`, `#stats`, footer); the forms generated from the field specs as design.md's table maps them, the
  sections cached; the bindings (`ctrl+s`, `ctrl+n` and its second key, `ctrl+e`, `ctrl+q`, Esc out of a field,
  `t` `F` `n` `i`), the tree's `m` and Esc scoped to `#left`
  (part 4: done for actions, sheets and creatures, held to `EditorApp` cell for cell; part 5: objects, the folder
  tools, `m` and Esc on the model)
- [x] 3.2 The dialogs as modal presenters from the same `Ask` specs (New fighter, creature, object, Export, Folder,
  Rename), the folder picker for Move, the confirmation with its yes label
  (part 5: New object, Export, Folder, Rename, `FolderPickPresenter`; Enter in a dialog's field creates)
- [x] 3.3 The map-side kinds: a `Native` per form in `#forms`, the not-here-yet text for the web, the notifications
  for New, Copy, Delete, Export and `--open`; the tree's operations on every kind

## 4. The Textual editor on the presenter

- [x] 4.1 `EditorApp` a `PresenterApp` running `EditorProgram` (constructor, `main()`, `app.ready` unchanged); the
  map-side forms registered for their `Native` slots; the hooks (`show_problems()`, `show_side()`, `show_help()`,
  `set_subtitle()`, `mark_dirty()`, `tree_added()`, `tree_removed()`, `tree_cursor()`, `opened()`, `cleared()`) and
  the map-side forms' lines that touched presenter-drawn widgets moved onto them; the attributes the map-side code
  reads as properties over the model and the presenter
- [x] 4.2 (part 5: the moved logic out of `ObjectForm`, `Folders`, Export; the old `Records`, `RecordForm`,
  `TreePane`, `CenterPane` and `SidePane` classes are unused by `EditorApp` but not deleted yet) `ui/editor/` areas:
  the moved logic removed, names re-exported; `ui/editor/panes.py` keeps the map-side
  panel keys; `docs/manual/generate.py`'s `EDITOR_MODULES` reads the presenter's bindings and panels (the key
  reference unchanged)
  (part 6: deleted, `ObjectForm` too; the reference reads `EditorPresenter`'s bindings, ctrl+q now listed first)
- [x] 4.3 `tests/tui.py`: the editor's tree helpers (`tree_to()`, `folder_node()` and the node lookups) by node id
  through the adapter's tree; the map-side `tui_editor` tests green with at most those calls changed
- [x] 4.4 (part 5: the adapter tests are the record half's `tui_editor` tests on the adapter and the parity tests,
  all green; the shots not compared yet) Tests, one per scenario: the same pictures (the eight shots of the requirement, ids normalised), a map's
  form in the shell, a map edit marks the tree, the highlight follows the presenter; and the adapter tests of
  design.md (a form of each record kind, an open choice, the JSON `TextArea` applied, a dialog)
  (part 6: the shots rerun, see design.md; `tests/test_editor_adapter.py`)

## 5. The tests onto the harness

- [x] 5.1 (part 5: not moved; they run on the adapter instead, see design.md's fifth pass) Move the record half's tests (about 115: `test_editor.py`, `test_editor_records.py`,
  `test_editor_folders.py`, `test_panel_keys_editor.py`, `test_editor_settings.py`, `test_editor_area.py`,
  `test_editor_attitudes.py`, `test_editor_money.py`, `test_editor_size.py`, `test_editor_trade.py`) to the harness
  one for one, same names and assertions, no marker; a check that needs a map-side form keeps a `tui_editor` half
  (part 6: through `tests/editor_harness.py`, 105 moved)
- [x] 5.2 The counts before and after per file, in the roadmap's parity table note (at least as many on presenters)

## 6. The web

- [x] 6.1 `uv run editor --web` (`--port`, `--lan`, `--no-browser`): the model built as `main()` builds it,
  `EditorProgram` on the web host; the exit shown in the tab
- [x] 6.2 Code regions in the host and the protocol (one minor version up): text, version, focus, kept keys out;
  `edit` in, applied or dropped by version
- [x] 6.3 The client: CodeMirror 6 in a code region (Fira Code, a line per row, one cell per character, no wrap, the
  `css` text-area theme's colours from `theme.json`), `edit` after each transaction, the kept keys sent on, focus
  following the view; the guard for `ctrl+e` and `ctrl+q`; Vitest for the edits' encoding and the kept keys; rebuild
  and commit the bundle, its size recorded
- [x] 6.4 Tests (`tests/test_editor_presenter.py`, `tests/test_web_editor.py`), one per scenario: the first action in
  a tab, quitting with nothing unsaved, a map not here yet, new map not here yet, a map moved in the browser, down
  onto a fighter, a renamed action stays under the cursor, a cost typed, browsing changes nothing, a field's help, a
  push for the jab, no margin on a miss, a cost through the JSON, Esc leaves the text, the haymaker's figures, the
  ladder's progress, a stale result dropped, a new fighter, a taken name, a delete asks, a duplicate id refused,
  unsaved then quit, from a field to the tree, export stays in the page (`web`, Chromium), a fresh interpreter edits
  a record; an edit reaches the presenter, a stale edit dropped, Esc from the text (`web`)

## 7. Parity, speed and docs

- [x] 7.1 `tests/test_editor_parity.py`: the layout at 200×50, 160×50 and 120×40 (an action, a sheet, a creature, an
  object) and every cell at 200×50 of the screens the requirement lists; tests, one per scenario: the haymaker cell
  for cell, the JSON on the grid (`web`, Chromium)
  (part 4: the record half against `EditorApp` itself, every cell, three sizes; the overlay in `#right`
  and the haymaker's figures left; part 6: both, and the katana at three sizes)
- [x] 7.2 The browser smoke test (`web`): keys and a click in Chromium
- [x] 7.3 `tests/bench_ui.py --editor`: the Textual editor's baseline and the web's (start-up, the tree's cursor, a
  typed character, a section, the largest sheet, the tab switch), median and p95 beside the budget; test: the
  editor's rows; record the numbers in the roadmap's wave 6 notes
  (part 5: `bench_ui --editor` written, Textual against the server and Chromium; its test not written)
- [x] 7.4 The side-by-side page (the haymaker, Pete Rammer's sheet, the katana, the folders' tree, the New fighter
  dialog, the JSON tab) at `.scratch/web-editor-records/parity.html`; say where it is (the user signs it off)
- [x] 7.5 Docs: `docs/manual/command-line.md` (`editor --web`), `docs/manual/editor.md` (a short "In the browser"
  section: what is there, what says not here yet), `uv run python docs/manual/generate.py`; no screenshot changes (the
  shots of 4.4 are rerun to prove it: `uv run python docs/manual/screenshots.py --only editor-action editor-strength
  editor-object editor-folders`); `docs/dev/presenters.md` (the editor's components, scoped bindings, worker progress,
  `Native` and the hooks, what this wave added), `docs/dev/ui.md` (the editor's model in `fights.present.editor`,
  `EditorApp` a shell, the hooks the map-side forms use), `docs/dev/web.md` (code regions, CodeMirror, what bit),
  `docs/dev/testing.md` (the editor's tests on the harness, the tree helpers by id); the roadmap's wave 6 row and the
  "editor: records" row of the parity table
- [x] 7.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
