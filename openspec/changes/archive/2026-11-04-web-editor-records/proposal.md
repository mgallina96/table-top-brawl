## Why

Wave 6 of `next_features/10_web_v3_roadmap.md`. `web-shell` (wave 2) gives the browser a host, a layout engine and a
renderer held to Textual cell for cell; the start menu is on it. The editor is not: `EditorApp` (`src/fights/editor.py`)
holds every record, the tree's nodes, the forms' rows and the dirty marks, and its areas (`ui/editor/records.py`,
`fields.py`, `steps.py`, `tree.py`, `folders.py`, `objects.py`, `inherit.py`, `dialogs.py`, `panes.py`) read and write
Textual widgets as their state (`FieldRow.read()`, `TreeNode.data`, `query_one("#stats")`). No presenter can use any
of it. This change moves the editor's shell and its record half (actions, fighter sheets, creatures, objects, their
step lists) onto presenters, draws them in the browser as Textual draws them, and runs the Textual editor on the same
presenters, so both front ends edit through one implementation. It needs only `web-shell`: no map is drawn.

## What Changes

- **The editor's model free of Textual** (`fights.present.editor`): the loaded records and their `Source`s (the pure
  half of `ui/editor/docs.py`), the field specs (`Field`, `SECTIONS`, `SHEET_SECTIONS`, `CREATURE_SECTIONS`,
  `OBJECT_SECTIONS`, `FORMS`), each field kind's value in and out of its components (what `FieldRow.read()`, `write()`
  and `canon()` do on widgets, done on plain values), the step lists (`StepList`'s add at the engine's slot, the
  stash, the allowed kinds, the margins), the folders and marks (`Folders` keyed by kind and path, not by `TreeNode`),
  the setting's inheritance (`Inherit`), New / Copy / Delete / Export, the lint, the figures' and the rating's workers,
  and saving. The old modules re-export every name the code and the tests use.
- **The editor presenter** (`EditorPresenter` in an `EditorProgram`): the header with the unsaved count, the tree
  with its seven buttons, the Form and JSON tabs, the help line, the right column (the matchup, the checks, the
  figures or the strength), the footer; the keys `ctrl+s`, `ctrl+n` (and the second key `web-shell` gave it),
  `ctrl+e`, `ctrl+q`, Esc out of a field and the panel keys `t` `F` `n` `i`; the New, Move, Rename and Folder dialogs
  and the confirmations as modal presenters.
- **New kit components** (editor-only), each held to Textual by a behaviour parity test and drawn by the adapter and
  the renderer: `Tree` (Textual's `Tree`: nodes with labels, expanded or not, the cursor, its keys), `Tabs` (a
  `TabbedContent` with its `TabPane`s), `Switcher` (a `ContentSwitcher`), `Collapsible`, `CodeEditor` (the JSON tab's
  `TextArea`), `Grid` (a grid layout, for the tree's buttons and a field's ticks) and `Native` (a slot the Textual
  adapter fills with a native widget and the browser shows as not here yet). From `web-fight`: `Select`, `Checkbox`
  (drawn as `Tick`), focus styles, a notification's timeout; this change adds them if it lands first. Also a
  component's tooltip, bindings scoped to a pane (the tree's `m` and Esc), an `Input` of integers, and a worker that
  posts progress (the rating's rungs).
- **The Textual editor on the presenters.** `EditorApp` becomes a `PresenterApp` running the editor presenter, with
  its constructor, its command line and `app.ready` unchanged. The map-side forms (`MapForm`, `ScenarioForm`,
  `TilesetForm`, `TournamentForm`, `CampaignForm`, `WorldForm`) stay native until wave 7 (7a, 7b): the presenter holds a
  `Native` slot for them, and they reach the shared state through a named set of hooks (the checks, the right column,
  the help line, the sub-title, the dirty marks, the tree) instead of widgets the presenter now draws. The manual's
  editor shots stay the same.
- **The editor in the browser**: `uv run editor --web` (the editor's flags, plus `--port`, `--lan`, `--no-browser`)
  serves it through the web host. Maps, scenarios, tilesets, tournaments, campaigns and worlds are in its tree with
  their folders (Folder, Rename, Move and the marks work on them), and opening one says "Maps aren't in the web
  version yet: run `uv run editor` for them"; New, Copy, Delete and Export on them say "New map isn't in the web
  version yet: run `uv run editor` for it". `--open world:NAME` says so too.
- **The JSON tab in CodeMirror**: the one region the client edits itself. The server sends its text with a version
  and the keys it keeps (Esc and the editor's priority keys); the client sends the edits back, so Apply JSON applies
  what the server holds. Its frame is checked cell for cell; its text's placement on the cell grid by a browser test.
- **Parity**: the layout and every cell (the JSON text aside) of the action, sheet, creature and object forms, the
  folders' tree, a dialog, an open choice and a toast equal Textual's; the side-by-side page for the sign-off; a
  browser smoke test; `tests/bench_ui.py --editor` (start-up, the tree's cursor opening the next record, a key in a
  field, a section opened, the biggest sheet) against the Textual editor. About 115 of today's 311 `tui_editor` tests
  are the record half's; they move to the presenter harness, counted per file before and after.

## Capabilities

### New Capabilities

- `web-editor`: the editor in the browser (`editor --web`), its shell, tree, generated forms, step lists, JSON tab,
  checks and figures, New / Copy / Delete / Export, folders and marks, saving and quitting, the kinds not here yet,
  the browser keys, cell parity, the tests counted, the speed, the records at parity. Wave 7 (`web-editor-maps`, then
  `web-editor-scenarios`) adds the map-side forms to it.

### Modified Capabilities

- `editor`: the Textual editor runs on the editor presenter (the record half drawn by the adapter, the map-side forms
  in a native slot), every key, message, field and file unchanged, the shots unchanged.
- `ui-presenters`: the kit's `Tree`, `Tabs`, `Switcher`, `Collapsible`, `CodeEditor`, `Grid` and `Native` and their
  behaviours; tooltips, pane-scoped bindings, an integer `Input`; a worker's progress; the harness drives a tree, a
  choice, the code editor and a worker's progress.
- `web-shell`: a code region in the protocol (its text, version and kept keys out; `edit` in).

## Dependencies

`web-shell`, merged and archived before this one is. Independent of `web-mapview` and `web-fight`; it shares kit
components with `web-fight` (whichever lands first adds `Select`, `Checkbox` and the notification's timeout, the other
uses them). Comes before `web-editor-maps` (wave 7a) and `web-editor-scenarios` (wave 7b), which fill the `Native`
slot's place with presenters, 7b removing it.

## Impact

- New: `src/fights/present/editor/` (`model.py`, `docs.py`, `fields.py`, `codec.py`, `steps.py`, `tree.py`,
  `folders.py`, `inherit.py`, `records.py`, `objects.py`, `figures.py`, `dialogs.py`, `screen.py`; the implementer
  may cut differently), `tests/test_editor_presenter.py` and the moved tests, `tests/test_editor_parity.py`,
  `tests/test_web_editor.py`.
- Changed: `src/fights/editor.py` (a `PresenterApp`, `--web`, the hooks for the native forms, the old names
  re-exported), `src/fights/ui/editor/` (`records.py`, `fields.py`, `steps.py`, `tree.py`, `folders.py`, `docs.py`,
  `objects.py`, `inherit.py`, `dialogs.py`, `panes.py`, `export.py`: their logic moved; and where the map-side forms
  touch a widget the presenter now draws), `src/fights/present/` (`kit.py`, `events.py`, `behave.py`, `keys.py`,
  `presenter.py`, `layout.py`, `render.py`), `src/fights/ui/presenter_host.py`, `src/fights/web/host.py`,
  `web/client/` (the code region with CodeMirror 6) and the committed bundle, `tests/present.py`, `tests/tui.py` (the
  editor's tree helpers by id), `tests/bench_ui.py`, `tests/test_layout.py`, the `test_editor*.py` files and
  `tests/test_panel_keys_editor.py`, `docs/manual/generate.py` (`EDITOR_MODULES`).
- Docs: `docs/manual/command-line.md` (`editor --web`), `docs/manual/editor.md` (the web version, what it hasn't yet),
  `docs/dev/presenters.md`, `docs/dev/ui.md` (the editor's model and hooks), `docs/dev/web.md` (code regions,
  CodeMirror), `docs/dev/testing.md` (the editor's tests on the harness), the roadmap's wave 6 row and the parity
  table's "editor: records" row.
