## Context

Wave 6 of `next_features/10_web_v3_roadmap.md`, after `web-shell`. What exists:

- `EditorApp` (`src/fights/editor.py`, 1,473 lines): one screen, a `Header`, `TreePane` (`#left`: the `Tree` `#tree`
  and the `#tools` grid of seven buttons), `CenterPane` (`#center`: `TabbedContent` `#tabs` with the Form tab's
  `ContentSwitcher` `#forms` of ten forms and the JSON tab's `TextArea` `#json` and Apply button, then `#help`),
  `SidePane` (`#right`: the `#attacker` and `#defender` choices, `#problems`, `#stats`) and a `Footer`. It holds every
  loaded record (`owners`, `objects`, `maps`, `scenarios`, `tournaments`, `campaigns`, `worlds`, `tilesets`), the
  open one (`mode`, `owner`, `action`, `char`, `object`, `map`, ...), the trash, the generation counter `gen` that
  drops stale figures, the caches, and the save (`action_save()`, `blocking_errors()`, `unsaved()`).
- The record half's areas, all on widgets: `Records` (`ui/editor/records.py`: the action, sheet and creature forms'
  logic, the matchup, the figures' and the rating's thread workers with `call_from_thread`, New / Copy / Delete of
  fighters, creatures and actions), `FieldRow` (`fields.py`: a field's widgets by kind, `read()`, `write()`,
  `canon()`), `StepBlock` and `StepList` (`steps.py`), `TreePane` and the node bookkeeping (`tree.py`, and
  `o.nodes`, `doc.node` on the records), `Folders` and `LinkRewriter` (`folders.py`, on `TreeNode`s), `ObjectForm`
  (`objects.py`), `Inherit` (`inherit.py`, pure but for the app), `AskScreen`, `CondList`, `ConfirmScreen`
  (`dialogs.py`, `docs.py`), the panel keys and Esc (`panes.py`), Export (`export.py`). The pure parts (`Field`, the
  section tables, `Source`, `Owner`, `ObjectDoc`, the loaders, `get_path()`, `set_path()`, `sorted_actions()`,
  `numbered()`, `step_fields()`, `allowed_kinds()`) sit in the same modules as the widgets.
- The map-side forms (`MapForm`, `ScenarioForm`, `TilesetForm`, `TournamentForm`, `CampaignForm`, `WorldForm`) reach
  into the app (`app.main.query_one("#problems")`, `#stats`, `#help`, `app.mark_dirty()`, `app.show_dirty()`,
  `app.add_doc()` with `node.add_leaf()`, `app.folders`, `app.clear_panel()`), and the record half reaches into them
  (`scenario_form.preset_owner()`, `scenario_problems()` for the scenarios naming a record).
- `web-shell`: the host, protocol v1, the layout engine and the renderer with their parity tests, the key audit (the
  editor's `ctrl+n` New has a second key). `fights.present`: the kit, `behave`, the router, the adapter, the harness.
- The tests: 311 `tui_editor` tests (counted 2026-11-03 with `pytest --collect-only -m tui_editor`); about 115 are
  the record half's (table below). `tests/bench_ui.py` has no editor numbers yet (wave 0 measured the fight only).

## Goals / Non-Goals

**Goals:**

- One implementation of the editor's shell and record half, run by the Textual editor and the browser alike.
- The record half at parity in the browser: its cells equal Textual's, its tests on presenters, a browser smoke test,
  the side-by-side sign-off, the speed.
- The kinds not moved yet visible in the browser's tree and honest about it.

**Non-Goals:**

- Maps (painter, legend, layers, levels), tilesets, scenarios (placer, rating), tournaments, campaigns, worlds
  (placer, NPCs, arcs), the map picker: wave 7 (`web-editor-maps` for the maps and tilesets, then
  `web-editor-scenarios`). Their forms stay native widgets in Textual.
- New features in the editor; any change to a field, a key, a message or a file's format.
- The light theme (the roadmap's one theme: `textual-dark`).

## Decisions

**The model first, keyed by what a record is.** `fights.present.editor.model.EditorModel` holds what `EditorApp`
holds today as data: the records of every kind (the map-side kinds loaded raw as now, so links, uses and the folders
work on them), the open record, the trash, `gen`, the caches, the matchup keys, and the operations that don't draw:
`unsaved()`, `blocking_errors()` (the record kinds' lint; the map-side kinds' through a lint hook their forms
register), `save()`, `target_kind()`, `used_by()`, `scenarios_naming()`, the New / Copy / Delete of each record kind
(the dialog's values in, the record out), `Folders` and `LinkRewriter` by `(kind, rel)` and by record, `Inherit`.
Nothing in it holds a widget or a `TreeNode`: a record's place in the tree is computed by `fights.present.editor.tree`
from the model (groups in today's order, an owner's actions by category, folders first with their counts, the
labels with `*` and `●`), each node with a stable id (`group:sheet`, `folder:fighter:act_one`, `owner:<key>`,
`category:<key>:strike`, `action:<key>:haymaker`, `object:<file>:katana`, `map:<rel>`, ...). The scenario helpers
the record half calls (`preset_owner()`, a scenario's sheet lookups) move beside the model as pure functions;
`ScenarioForm` calls them from there. The old modules re-export every moved name (a test lists them).

**The Textual editor runs on the presenter, through the adapter.** As the start menu did in wave 1 and the fight does
in `web-fight`: `EditorApp` becomes a `PresenterApp` running `EditorProgram`, so the record half has one view and one
logic, drawn by native widgets in Textual and by the renderer in the browser. The map-side forms are not presenters
yet, so the `#forms` switcher holds, for them, a `Native` component: the Textual adapter mounts the form the app
registered under its name (`map`, `scenario`, `tileset`, `tournament`, `campaign`, `world`) and leaves it alone on
redraws; the web renderer draws the not-here-yet text there. Those forms keep their code; where they touched a widget
the presenter now draws, they call a hook on the app instead: `show_problems(errors, warnings)`, `show_side(text)`
(the summary, the difficulty), `show_help(text)`, `set_subtitle(text)`, `mark_dirty(doc)`, `tree_added(doc)`,
`tree_removed(doc)`, `tree_cursor(doc)`, `opened(doc)`, `cleared()`. The hooks change the presenter's state and the
adapter redraws. `EditorApp` keeps the attributes the map-side code and its tests read (`owners`, `maps`, `mode`,
`map`, `scenario`, `rows`, `folders`, `tree_pane`, `main`, ...) as properties over the model and the presenter. The
map-side tests stay `tui_editor`; their tree helpers in `tests/tui.py` (`tree_to()`, `folder_node()`) find nodes by
id through the adapter's `Tree`, so each needs at most its helper calls changed.

**The forms are generated from the field specs, as today.** A form is a `Pane` (`scroll`) of `Collapsible` sections
in `FORMS` order, with the same sections open (an action's Basics, Roll and Area, and the On success list; a
character's every section but Reasons), and a row per `Field`: a `Row` with a `Static` label (`.flabel`, 22 cells)
and the kind's components, each row and component with an id from the field's path (`row-requires-min_stat`,
`row-requires-min_stat-STR`), the Textual widgets getting the same ids so the layout test can pair them:

| Field kinds | Components |
| --- | --- |
| `text`, `id`, `dice`, `csv`, `anygroups`, `pack` | an `Input` with the kind's placeholder (`none (e.g. 1d6)`, ...) |
| `int` | an integer `Input` (`small`, 12 cells) |
| `bool`, `toggle`, `flag` | a `Checkbox` drawn as `Tick` |
| `enum`, `stat`, `holding`, `size` | a `Select` (prompt `none`, `nothing` for holding; size never blank) |
| `span` | two `Select`s (`any min`, `any max`) |
| `minstat`, `rangemod`, `keyed` | a small integer `Input` per stat, distance or key |
| `hurt` | an integer `Input` (HP), a `Select` (the check's stat), an integer `Input` (dc) |
| `multi` | a `Grid` of four columns of `Checkbox`es, one per choice |
| `conds`, `gives` | a condition list: a row per entry (`Select`, `Input`s, an `x` `Button`) and an add `Button` |

The value in and out is `fights.present.editor.codec`: `to_parts(field, value)` (the record's value as each
component's value: a text, a tick, a choice) and `from_parts(field, parts)` (back, None meaning absent, ValueError
while a number is half typed), plus `canon()`; it is `FieldRow.read()`, `write()` and `canon()` with the widgets taken
out, so every rule they hold (a size of medium is absent, a pack's own objects kept by name, a holding not in the
common objects offered as is) carries over. A step block is the same: its title line (`damage: 1d8 + STR`, from the
step's `describe()`), its `x`, a row per params field, the margin row shown only where a roll decides; a step list is
its blocks and a "+ step" `Select` of `allowed_kinds()`. The help line shows the focused field's path and help (a
pack adds its load); hovering a field shows its help as a tooltip, as Textual does.

**Which components this change adds.** Counted in the code on 2026-11-03: the fight side (`fight.py`,
`ui/fight/`) uses `Static`, `OptionList`, `Input`, `Header`, `Footer`, `Select`, `Button`, `Label`, `Tick`, `RichLog`
and modal screens, and no `Tree`, `TextArea`, `TabbedContent`, `ContentSwitcher` or `Collapsible`. So this change
adds `Tree`, `Tabs`, `Switcher`, `Collapsible`, `CodeEditor`, `Grid` and `Native`, and the style keys the editor's CSS
needs beyond the kit's (`min-height`, `max-height`, `content-align`, `layout`, `grid-size`, `grid-columns`,
`grid-gutter`, `background`). `Select`, `Checkbox`, focus styles and a notification's timeout are `web-fight`'s; if
`web-fight` hasn't landed when this is implemented, this change adds them as `web-fight` specifies them, one
implementation whoever lands first, and the second change uses them. The same holds for a component's `tooltip`,
pane-scoped bindings, an integer `Input` and a worker's progress, which this change needs and `web-fight` may add:
the first to land adds each once.

**The tree is Textual's `Tree`.** `K.Tree(id, nodes, cursor, show_root=False)`, a node `K.TreeNode(id, label: Text,
children, expanded, allow_expand)`. Its behaviour (`behave.tree_key()`) answers the keys of Textual's `Tree.BINDINGS`
as the installed Textual has them (read by the parity test, not copied), the guide lines and the `▶` / `▼` drawn by
the renderer as Textual draws them; a click on a node moves the cursor, a click on its arrow toggles it. The events
are `NodeHighlighted(id)` (the cursor moved: the record opens, as today), `NodeSelected(id)` and
`NodeToggled(id, expanded)`. The presenter keeps the expanded set and the cursor by node id, so a rebuild (a rename, a
new record) keeps them, as `fill_owner()` does today. The tree's `m` and Esc are bindings scoped to the `#left` pane
(the router tries a focused component's ancestors' scoped bindings before the presenter's, Textual's order).

**The JSON tab is CodeMirror in the browser, `TextArea` in Textual.** The roadmap's decision. `K.CodeEditor(id,
text, version, language=None, tab_behavior="indent")`: the adapter draws it with a `TextArea`; the host sends it as a
code region (its rectangle, text, version, focus, and the keys the client must send on rather than keep: Esc and the
program's priority bindings `ctrl+s`, `ctrl+n` and its second key, `ctrl+e`, `ctrl+q`); the client mounts a
CodeMirror 6 view there (Fira Code, a line per cell row, one cell per character, no wrapping, no line numbers and no
highlighting as `TextArea` has none here, the colours of Textual's `css` text-area theme under `textual-dark` from
`theme.json`) and sends `edit` (the version it edited and the changes, from, to and inserted text) after each
transaction. The host applies them to the component's text and gives the presenter `Changed(id, text)`; Apply JSON
reads the presenter's text, never the client's. When the presenter sets a new text (another record opened) the
version goes up and the client replaces its document; an `edit` for an older version is dropped. Undo, selection,
copy and paste inside the text are CodeMirror's, as they are `TextArea`'s in Textual. Parity: the code region's
frame (the tab, the border, the Apply bar) is in the cell parity test like any region; its inside is left out of it
and checked by a browser test that each line's characters sit on the region's cell grid (row `y + i`, column `x + j`,
from CodeMirror's `coordsAtPos()`) and by the side-by-side page. The bundle grows by CodeMirror's core (about 150 kB
minified; measured and recorded in `docs/dev/web.md`).

**Workers post progress.** The rating's rungs and the roster's and pack's lines arrive while the worker runs
(`call_from_thread` today). The context's `run_worker(fn, name, progress=True)` calls `fn(post)`; each `post(value)`
reaches the presenter as `WorkerProgress(name, value)` on its loop (the host's event loop, the adapter's
`call_from_thread`, the harness's `run_workers()` in order). Stale results are dropped by `gen`, as today; `stop`
reads the presenter's `gen` from the thread, as it reads the app's now. The 0.2 s debounce of the figures is a context
timer.

**The kinds not moved yet.** In the browser the tree shows every group as Textual does. Highlighting a map,
scenario, tileset, tournament, campaign or world record opens nothing: the Form tab shows "Maps aren't in the web
version yet: run `uv run editor` for them" (Scenarios, Tilesets, Tournaments, Campaigns, Worlds likewise), the JSON
tab the same line, the right column empty; no toast, so browsing the tree stays quiet. New, Copy, Delete and Export
with such a target notify "New map isn't in the web version yet: run `uv run editor` for it" (Copy, Delete, Export
likewise). The tree's own operations work on every kind (Folder, Rename, Delete of a folder, `m`, Esc, Move): they
are the model's and need no form, and the links they rewrite on save are data. `--open world:NAME` notifies "--open
isn't in the web version yet: run `uv run editor` for it" and the editor opens on the first action.

**The server.** `uv run editor --web` parses the editor's own arguments (`parser()`, `FOLDER_OPTIONS`, the setting),
builds the model as `main()` does, and serves `EditorProgram` on the web host, a free port unless `--port`, opening
the browser unless `--no-browser`, `--lan` as `fight --web` has it. Its own process, as the Textual apps are two
programs; the start menu doesn't open the editor. ctrl+q (after its question when something is unsaved) ends the
program and the tab says so, as `web-shell`'s exit does.

**Parity is measured on the record half's screens.** The layout test lays the editor out at 200×50 (the manual's
`EDITOR_SIZE`), 160×50 and 120×40 with an action, a sheet, a creature and an object open and compares each
component's rectangle with the Textual widget of the same id. The cell parity test compares every cell at 200×50 for:
the haymaker (Basics, Roll and Area open, its On success list), Pete Rammer's sheet with a rating injected (the
worker's result set, so the numbers are fixed), a creature, the katana, the folders' tree of the `editor-folders`
recipe's data, the New fighter dialog, a delete's confirmation, the attacker choice open, a warning toast; the JSON
tab with its text left out. The Textual side is the editor under the adapter, which must look as before: the manual's
`editor-action`, `editor-strength`, `editor-object` and `editor-folders` shots, shot again, equal the committed ones
(ids normalised), and the map-side shots (`map-painter`, `map-levels`, `scenario-placer`, `legend-effects`,
`scenario-objectives`, `scenario-difficulty`, `tileset-editor`, `editor-tournament`, `editor-campaign`,
`editor-world`) too, since they run inside the same shell.

**The tests move one for one.** Per file, the record half's `tui_editor` tests (counted 2026-11-03; the implementer
recounts in task 0.2 and records the final numbers in the roadmap's parity table):

| File | `tui_editor` now | Record half (moves) | Map side (stays, wave 7) |
| --- | --- | --- | --- |
| `tests/test_editor.py` | 84 | 34 (actions, sheets, creatures, JSON, save, quit, figures, strength) | 50 |
| `tests/test_editor_records.py` | 36 | 32 | 4 (a map or scenario deleted, quit keeps them, a map's export) |
| `tests/test_editor_folders.py` | 19 | 19 (the tree's operations, on every kind) | 0 |
| `tests/test_panel_keys_editor.py` | 17 | 12 | 5 (the map-side kinds' Esc runs, the painter) |
| `tests/test_editor_settings.py` | 11 | 9 | 2 (a base map in a child) |
| `test_editor_area`, `_attitudes`, `_money`, `_size`, `_trade` | 10 | 9 | 1 (a preset's attitude) |
| the 15 other `test_editor_*.py` files, `test_select.py` | 134 | 0 | 134 |
| **all** | **311** | **115** | **196** |

A moved test keeps its name and its assertions, on `tests/present.py`'s harness with the editor presenter and no
marker; a test whose check needs a map-side form (a folder test reading a scenario's lint) asks the model's pure
lint, or keeps a `tui_editor` half for that assertion. About eight new `tui_editor` tests prove the adapter draws the
editor (the tree's highlight, a form of each record kind, an open choice, the JSON `TextArea` applied, a dialog, a
`Native` form mounted, the hooks redrawing the checks). `test_panel_keys_editor.py`'s table check (`every row was
seen`) runs over the presenter's panels for the record kinds and stays in Textual for the rest.

**The speed.** The editor's views are bigger than the start menu's (an action form is about sixty rows and five step
lists). The presenter caches each section's components and rebuilds only the sections whose record paths changed;
the host lays out again only on a structural change (a section opened, a step added, another record) and the
renderer redraws only the regions that changed, as `web-shell`'s diff sends only their rows. `tests/bench_ui.py
--editor` measures, Textual (headless, a floor) against the web, median and p95 on the fixture data at 200×50:
start-up to the first action's form painted, `down` in the tree to the next action's form painted, a character typed
in the `name` field to its paint, `enter` on a closed section to its rows painted, opening the fixture's largest
sheet, the Form tab to the JSON tab. The budget is the roadmap's: no slower than Textual.

## Risks / Trade-offs

- [Moving `EditorApp` onto the adapter touches the map-side forms, whose 196 tests stay in Textual] → the forms keep
  their code; only the lines that touched a presenter-drawn widget change, through named hooks; their tests are the
  gate, and their tree helpers change in one place (`tests/tui.py`).
- [A native slot inside a presenter screen: focus and Tab order cross the boundary] → the adapter gives the slot's
  widget its place in the focus chain where the `Native` component is; the panel keys `M` `g` `e` `d` `b` `p` `T` `R`
  stay the app's (`ui/editor/panes.py`) for the native forms; tests: the map-side panel key runs.
- [CodeMirror is the one region the server doesn't draw] → its frame is in the cell test, its grid alignment in a
  browser test, its look in the sign-off; the server owns the text, so Apply and save never depend on the client.
- [Python building and drawing big forms on every key] → sections cached, layout only on structural changes, rows
  diffed; the bench measures key to paint in a field and the tree's cursor; the roadmap allows a binary encoding if
  the numbers ask for it.
- [`web-fight` and this change both add kit pieces] → the rule above (first to land adds); both reference the same
  names (`Select`, `Checkbox`, `notify(..., timeout)`); the second to archive merges its delta into the
  `ui-presenters` spec's kit requirement.
- [The record half's tests stop exercising Textual's widgets] → the adapter's behaviour parity tests per component,
  the eight adapter tests, the unchanged shots.

## Migration Plan

None for data: the files are read and written as before. `uv run editor` stays the Textual editor (now on
presenters); `--web` opts in until the cut-over.

## Open Questions

Written into the spec as defaults, for the user to confirm:

- The Textual editor on the presenters in this wave (default, as `web-fight` does for the fight), rather than its
  widgets kept over shared state classes, or left alone until the cut-over.
- CodeMirror for the JSON tab (default, the roadmap's), rather than a text area drawn in cells by the server.
- The map-side kinds shown in the browser's tree with a notice, their folders and moves working (default), rather than
  hidden, or shown with the tree's operations refused too.
- `editor --web` as its own server (default), rather than one server with the start menu offering the editor.
- One change for the wave (default), rather than two (the shell, the tree, folders, JSON, saving and actions; then
  sheets, creatures, objects and the figures).

## What changed in practice

Implemented in parts (2026-11-03, first pass: the kit and the model's pure half; the PR stays unmerged until the
rest lands):

- **Events.** A section's and a choice's overlay opening and closing are `NodeToggled(target, "", expanded)` (no node),
  so the presenter keeps one table of what is open (`opened`) beside the trees' (`cursors`, `expanded`). A tab bar's
  move is a `Highlighted(tabs, pane id, index)`; a choice's pick is `Changed(select, value)` with `K.BLANK` (`""`) for
  nothing picked; a tick box's toggle is `Toggled(box, box, on)` (read with `Presenter.ticked()`).
- **Shown children.** `Component.shown_children` (a switcher's current child, an open section's body, the active tab)
  is what `shown_walk()` walks, so focus and Tab skip the hidden forms and sections with no per-host code.
- **Scoped bindings** are `Pane.bindings`, tried after the focused component's own keys, innermost pane first,
  including the focused pane itself.
- **The codec** keeps a condition list's value whole (`VALUE`): the condition rows' own codec (task 2.4's last part)
  is not written yet, so `CondList` still reads its rows itself.
- **Re-exports.** `ui/editor/docs.py`, `fields.py` and `steps.py` import the moved names explicitly (the house ruff
  rules don't select `F`, so lint doesn't police the lists; `tests/test_editor_model.py` checks each name is the same
  object in both modules).

Second pass (2026-11-03, part 2 of N; merged as `web-editor-records (part 2)`):

- **The model is the app's state now.** `EditorApp.__init__` builds an `EditorModel` and every record attribute is a
  property over it (`editor.MODEL_ATTRS`), so the 311 `tui_editor` tests exercise the model before any presenter does.
  The widgets' bookkeeping (`groups`, `creature_files`, `new_file`, `rows`, `step_lists`, the timers) stays on the app
  until section 4. The map-side lint reaches `blocking_errors()` through `model.lint_hooks`, saving's setting and
  folder sides through `model.saving` (`SaveHooks`): duck-typed objects, so the model imports nothing of
  `fights.ui`.
- **The tree is computed, not yet used.** `fights.present.editor.tree.tree_nodes(model, dirs, expanded, marks)` gives
  the Textual tree's nodes and labels exactly (`tests/test_editor_tree.py` compares them on the running editor). The
  ids are those design.md lists with paths for keys (`owner:<Owner.key>`, `map:<path>`, `object:<path>:<name>`); a
  repeated id gets `~2`. `Folders` and `Inherit` still work on `TreeNode`s (the rest of task 2.3); their pure helpers
  (`parent_rel()`, `note()`, ...) moved to `fights.present.editor.folders`.
- **The condition rows' codec** is separate from the field codec (`cond_row_parts()`, `cond_row_entry()`,
  `cond_list_value()`): a `conds` field's `to_parts()` still carries the list whole, and the presenter will build a
  row per entry from these.
- **Panes' widgets are registered by id** in the adapter (they were found by query before), so a scroll pane's focus
  reaches the presenter.

Third pass (2026-11-03, part 3 of N; merged as `web-editor-records (part 3)`):

- **The editor's widgets as Textual composes them.** The layout engine builds a component's inner widgets as
  nodes (`Node.part`), so the tab bar, a section's title and contents, a choice's current value and arrow are placed
  by the same arithmetic as any container; an open choice's overlay is laid out last, over the screen.
- **Parts.** The editor styles inner pieces with type rules (`Tick > .toggle--label`, `SelectCurrent Static#label`,
  `Collapsible > Contents`); the kit has no type rules, so a component carries `parts` (`kit.PART_KEYS`) that both
  hosts read. App rules beat Textual's default CSS regardless of specificity, so a part holds over `:focus`.
- **Buttons** gained `compact` and the success, warning and error variants (the tools grid uses them).
- **Fields aren't selected on focus** under the adapter (`select_on_focus=False`): the kit has no selection, and a
  key typed into a field just focused appended in the harness but replaced in Textual. Reverted in the fourth pass
  (see there): the kit selects on focus as Textual does.
- **The adapter's echoes.** Opening and closing a tree node from the view is done with its messages prevented (a
  click's own NodeCollapsed arrived after the redraw and ping-ponged), and a choice's overlay opening is reported
  (`PresenterSelect`), which Textual's Select doesn't post.

Fourth pass (2026-11-03, part 4 of N):

- **Select on focus, as Textual.** The third pass's `select_on_focus=False` is gone: the adapter builds kit fields
  with Textual's default, and the kit selects too. The presenter's `field_selected` names the field whose whole text
  is selected: the `focused` setter (Tab, a panel key, the program) sets it, a `Focused` event (a click, in the
  hosts without Textual) and the field's own `Changed` clear it. `behave.text_field(..., selected=True)` replaces the
  text with a printable key (an integer field's refusal keeps the selection, as `Input.replace()` does) and
  `backspace` empties it; the renderer draws the selected text in `$input-selection-background` and
  `$input-selection-foreground`. The kit has still no cursor inside the text (left, home and the selection by shift
  are Textual's only); a click past the text, then typing, adds at the end in both.
- **The order of the work.** This pass built the editor presenter (section 3) and `editor --web` (6.1) before moving
  the Textual editor onto it (section 4): the presenter is held cell for cell to today's `EditorApp`
  (`tests/test_editor_parity.py`, the record half at 200x50, 160x50 and 120x40, the New fighter dialog, a delete's
  confirmation, the JSON tab's frame), which is the picture section 4 must keep. `EditorApp` is unchanged.
- **The record half's logic** is `fights.present.editor.records` (an edit's `Edit`: what changed, what to show
  again; the rows and lists shown; the figures' and the rating's runs with `stop()` on the model's `gen`; New, Copy
  and Delete on the model). `Records` (Textual) calls it; `start_rating_tracker()` stays in `ui/editor/records.py`.
  `Inherit` moved to `fights.present.editor.inherit`; it tells a tree of widgets what changed through the editor's
  `tree_pane` when there is one. `Folders` and `LinkRewriter` still work on `TreeNode`s (task 2.3's rest): the
  presenter reads the folders from disk and its folder tools say they aren't in the web version yet.
- **Objects** aren't in the presenter yet: the object form says "Objects aren't in the web version yet", as the
  map-side kinds do. Export says the same.
- **Speed.** The host's share of a key was over 30 ms (a typed character 43, the tree's cursor 47, a section 90):
  the host now lays out again only when something laid out changes (`layout.LayoutCache`, generic), a layout
  measures each box once, a drawing its focus and rules once, and the editor builds its view once per change. After:
  13-17, 25-34, 45-56 (a section and another action are new layouts). The redraw of changed components only is not
  done: the drawing is about 8 ms of a key.
- **Dialogs on the kit**: `AskPresenter` and `ConfirmPresenter` (`MODAL`); Enter in a field creates. A choice's
  `arrow` part exists for `AskScreen .askline Static`, which reaches inside a Select.

Fifth pass (2026-11-03, part 5 of N):

- **Folders on the model.** `FolderModel` (`fights.present.editor.moves`) holds the staged folders, the marks, where
  New goes and the moves, and saves them (with `LinkRewriter`, which asks the model's `scenario_map()`, `map_ref()`
  and `sheet_ref()`, moved there from `ScenarioForm`). Its operations answer why they can't instead of notifying;
  the Textual `Folders` subclasses it with the tree's nodes and the Textual dialogs, the presenter draws its own.
- **Objects and Export on the model** (`fights.present.editor.objects`, `fights.present.editor.export`): the presenter
  opens an object in its form (`form-object`, the weight's derived hint as the field's placeholder), and New, Copy,
  Delete, apply JSON and Export of a fighter work in the browser; Folder, Rename, Delete of a folder, `m`, Esc and
  Move (`FolderPickPresenter`) work on every one-file kind.
- **Enter in a dialog's field** creates in every host: `AskPresenter` binds `enter` (the router reaches the
  presenter's bindings after a text field passes the key), and the adapter turns Input.Submitted into that key.
- **A view built by a host before the presenter's start** (the adapter's compose()) has no record open: the action
  form is empty until `mounted()` opens the first action.
- **Code regions** (6.2, 6.3): as decided; the text's cells are blanked with their background kept, and the client
  says `focus` when the editor takes it, so a click needs no cell hit-testing inside CodeMirror.
- **`EditorApp` on the presenter (section 4)**, as decided: a `PresenterApp` with the editor presenter's screen as
  its default screen (so the old `app.query()` and `screen_stack[0]` still find the editor), the map-side forms in
  `Native` slots of `#forms` (all six always in the view, so each is mounted once). Departures:
  - **The presenter's dialogs in Textual are the editor's own screens of the same spec** (`app.dialog()`: AskScreen
    and its New fighter, creature, object kinds, ConfirmScreen, FolderPickScreen), not the dialog presenters drawn
    by the adapter: the pictures are the same (the part-4 parity test held the presenters to those screens), and the
    map-side forms' and the tests' dialog code stays as it was. The browser draws the presenters.
  - **The adapter learned to change shape**: a container whose children differ is reconciled in place (see
    docs/dev/presenters.md); the redraw by id alone couldn't open another kind of record. Its styles go inline for
    the components the first view didn't have (`INLINE_STYLES`).
  - **The record half's `tui_editor` tests stay in Textual** (section 5 not done as written): instead of moving
    them to the harness one for one, `EditorApp` keeps the old names they read as views over the adapter's widgets
    and the presenter (`app.rows`, `app.char_rows`, `app.step_lists`, the tree's nodes, `app.records`,
    `app.object_form`), so they now drive the presenter through the adapter, and prove the adapter draws it. Their
    harness twins are the `test_editor_presenter*.py` files. Changed in them: the tree helpers by id
    (`tests/tui.py`), a node's `data` read as its kit id, the rating's no-op on the presenter.
  - `--open` opens the world as before (the tree's cursor stays on the first action).


Sixth pass (2026-11-04, the last):

- **The record half's tests moved to the harness after all** (section 5, as the user decided for every wave), the
  way `web-fight` moved the fight's: a compatibility layer, `tests/editor_harness.py`, gives them the old shape on
  the harness (`HarnessEditor`: EditorApp's arguments, the editor presenter on the same model, no native forms;
  `EView`, a component under its widget's interface; `NodeView`, a tree node; stand-ins for the dialogs' screens
  that answer isinstance()), and a mechanical port (`.scratch/web-editor-records/port.py`: the marker off,
  `make_app(` to `editor_app(`, the screens' classes to the stand-ins). 105 moved, 72 stay in Textual: the map
  side's (a check that needs a native form) and what only Textual shows, with five new adapter smoke tests
  (`tests/test_editor_adapter.py`). The counts per file are docs/dev/testing.md's table, held by
  `tests/test_editor_counts.py`. Two folder tests that wait for a map or a tournament to open stay in Textual.
- **4.2 done:** `Records`, `RecordForm`, `SidePane`, `TreePane`, `CenterPane` and `ObjectForm` deleted (the last
  one too: unused since part 5). The key reference reads the editor presenter's bindings (`EditorPresenter`'s and
  its tree pane's `TREE_BINDINGS`); `generate.py` checks that `EditorApp`'s and `ConfirmPresenter`'s keys are their
  twins'. One change in `docs/manual/keys.md`: ctrl+q is listed first in the editor's Everywhere table, as the
  presenter (and so the footer) orders it.
- **The speed** (task 5 of the brief): the host's share of a key was over 30 ms for the tree's cursor and a section
  (a new form laid out whole). Generic and small, in `fights.present.layout` and `render`: a container's content
  height and its placement are kept across layouts by its `layout_key()`, size, clip and scrolls; the keys are made
  once per layout; a tree is keyed by its lines' widths; a drawing composes each node's colours once over its
  parent's and skips what is out of sight. The editor's tree builder looks owners and actions up by key. After:
  the tree's cursor and a section about 19 ms at the median (docs/dev/web.md, the roadmap's wave 6 numbers).
- **What parity found** (7.1's new cases: the katana at three sizes, the attacker's overlay open, the haymaker's
  figures done on both sides): a choice's overlay takes its app's `SelectOverlay` style (a `Select` part,
  `overlay`; the editor's are two-cell scrollbars, Textual's default), the footer while an overlay is open shows
  its keys (`esc Dismiss menu`), the right column's warning border is `#right:focus` only (not within), a
  one-line widget squeezed to no width keeps its line. Esc in an Ask dialog's field cancels it, as AskScreen's.
- **The shots (4.4).** The eight of the requirement shot again equal origin/main's own shots of the same recipes
  (ids normalised; `editor-folders` aside, whose recipe timed out on origin/main too: Textual's tree kept its cursor
  line through the redraw that folds the common actions, and its highlight of that line took the presenter's cursor
  off `act_one`; the recipe now puts the cursor there in a step of its own). Against the committed SVGs, six differ:
  they were shot before data changes (the improvised category's count, Pete Rammer's figures) and before part 5's
  footer order (ctrl+q first); `editor-object` and `scenario-placer` equal them. The eight are committed shot anew.
- **Not done as written:** none of the tasks; the map side stays wave 7's.
