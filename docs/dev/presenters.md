# Presenters

Behaviour: the `ui-presenters` spec. Every screen's logic is in Python, as a presenter; the web host draws it in a
browser tab, the harness runs it in the tests. Until v3 a Textual adapter drew the same presenters (tag `v2-last`);
what Textual did is kept as syrupy snapshots (`tests/frozen.py`, [testing.md](testing.md)). This file holds the
model, why it is shaped so, and the recipe for a new screen.

## The model

- `src/fights/present/`: `kit.py` (what a screen shows: `Root`, `Row`, `Column`, `Pane`, `Static`, `Button`,
  `OptionList`, `SelectionList`, `Input`, `Header`, `Footer`, ..., each with an id and its layout as a CSS subset,
  `STYLE_KEYS`), `events.py` (`Key`, `Highlighted`, `Selected`, `Toggled`, `Pressed`, `Changed`, `Focused`, `Timer`,
  `WorkerDone`, `Resized`, `Result`, `Click`), `behave.py` (the components' own keys), `keys.py` (`Binding` rows,
  `Panel`, `title_with_key()`, the key display, `route()`), `focus.py` (focus order, panel keys, Esc out of a field),
  `presenter.py` (`Presenter`, the `Context` protocol, `Program`, `KeysPresenter`), `saves.py` (the Load screen and
  the yes-or-no question), `start/` (the start menu: `runs.py` the data, `screens.py` the program and presenters),
  then a package per area: `fight/`, `map/`, `world/`, `editor/`, and the runs' `tournament.py`, `campaign.py`,
  `scenario.py`, `loop.py`.
- **A presenter is a plain mutable object.** `view()` builds the component tree from its state; `handle(event)`
  answers an event; the host redraws from `view()` after every event. The interactive components' state
  (`highlighted`, `selected`, `values`, `focused`) lives on the presenter: the base `handle()` records what a
  component reports before the hook (`on_highlighted()`, `on_toggled()`, ...) runs, and the view reads it back. A
  hook that refuses a change undoes it in the state (`FighterPick.on_toggled()` unticks a fighter already picked) and
  the host sets the component back.
- **The context is the only door out**: `push(presenter, on_result)` (a callable, or a str token answered as a
  `Result` event), `pop(value)`, `exit(value)`, `notify(text, severity)`, `say(text)` (the message line: it sets
  `presenter.message`, which the view shows), `set_timer(seconds, name)` / `cancel(name)`, `run_worker(fn, name)`,
  `show_keys()`, `copy(text)`, `scroll_to()`, `watch()`, `launch(argv)`. Presenters never import a host.
- **A `Program`** is what a host runs: its title and sub-title, the app-level `BINDINGS` (`quit`, `keys`, the hosts'
  own actions) with their `HELP_GROUP`, `first()` and `next(value)` (a program that goes on once its screens end:
  the web host and the harness ask it on every exit). `StartMenu` also carries the menu's shared state (folders,
  settings, runs); each presenter is given it in its constructor.
- **Import rule** (`tests/test_layout.py`): `fights.present` imports neither `fights.web`, `fights.fight` nor
  `fights.editor`, lazily or under `TYPE_CHECKING` either; the engine imports nothing of it, and nothing imports
  Textual. The start menu's helpers (`sheet_options()`, `sheet_card()`, `scenario_entries()`, `map_file()`,
  `load_settings()`) live in `fights.engine.fightfiles`. `tests/test_web_shell.py` imports every module of
  `fights.present` and the web host in a fresh interpreter, runs a start-menu, a fight and an editor session, and
  finds no `fights.web` module loaded by the presenters and no Textual module at all.
- **Nothing is laid out or drawn here** (web-dom-client): the web client lays a view out with CSS in the browser
  (`docs/dev/web.md`). `style.py` holds the few look constants (`PANE_STYLE`, `PANE_FOCUS_BORDER`, `SCROLLBAR_SIZE`,
  `TOAST_TIMEOUT`, `as_text()`).

## Keys and focus

- **Bindings are data**: `keys.Binding` has the fields the old Textual binding had (`key`, `action`, `description`,
  `show`, `priority`, `key_display`, `tooltip`) and `parse_key()`, so the manual's generator reads them as it always
  did. An action is `action_<name>` on the presenter with literal arguments (`count(1)`; a panel key's action runs `action_focus_panel('menu')`);
  `quit` and `keys` belong to the program.
- **`route()`** is the order of a key: the priority bindings (the program's, then the presenter's), the focused
  component's own keys (`behave.answer()`: a text field takes every printable key, Esc in a field moves the focus to
  its pane), a focused pane's or static's `bindings` (`keys.scoped_binding()`, the innermost first), the presenter's
  bindings, the program's, then Tab and shift+Tab. An action can step aside: `raise KY.Skip` makes `press()` answer
  False and the key goes on (a match's Enter is the fight's until its outcome). `Presenter.key_seen(key)` hears every
  key before it is routed.
- **Focus** follows the view: the shown buttons, lists, fields and scroll panes, in tree order
  (`Component.shown_children`: a switcher's current child, an open section's body, the active tab's pane); a scroll
  pane comes before what it holds. A panel key focuses the first shown id of its row (`a|b`), else notifies "The
  <title> pane isn't shown now".
- **A list built with options starts on its first enabled option**: a presenter sets that highlight in its
  constructor, so the first key finds it.
- **Live bindings.** An instance's `BINDINGS` (`KY.LiveBindings`, `Presenter.binding_live(action)`) are the live rows,
  so the router, the footer and the keys screen follow the DM view's `M`, ctrl+k, `E` and peace's keys.
- **The footer** shows a focused map's own keys first, then a pane's bindings (innermost first), then the
  presenter's and the program's; a border title is the presenter's text with Rich markup removed (`markup_plain()`).

## A map on a screen

- A presenter keeps a `MapState` per map (`add_map()`) and gives `map_component()` the drawing; it never knows which
  part shows, nor the zoom. To bring a cell into view it asks (`MapState.look()`), once per thing that happened, not
  once per view: each call is a new number, which the browser obeys.
- `shade` is where the cursor may stand, `home` where it goes when the map gets the focus. The cursor moves in the browser and is told afterwards (`MapState.cursor`), so a view that names the
  cursor's cell may be a step behind for a moment, never wrong when a key is handled.
- Give `map_component()` a `key` only when the drawing shows in a profile, and then with every input it reads
  (`docs/dev/web.md`, "Drawn on change").
- `map_id` names what the map is of: change it when the player's place and zoom must start afresh.

## The harness

`tests/present.py`: `Harness(program_or_presenter, size)`, `press()`, `click()`, `view()`, `find()`, `text()`,
`options()`, `highlight()`, `title()`, `message`, `notifications`, `advance()` (the only clock), `run_workers()`, the
stack with results. It lays nothing out: a click is by component (`click(id, option)`, `click_node()`,
`click_tab()`), the mouse on a map is on a map cell (`map_mouse(id, action, x, y)`, `map_click()`), and a size is what a test reports as a browser would (`report(id, w, h)`: `Sized` to a presenter that
asks, a list's page; otherwise `BH.DEFAULT_PAGE`). `ctx.scroll_to()` is recorded in `scrolled`, `ctx.copy()` in
`clipboard`. The fight's and the editor's test views (`tests/fight_harness.py`, `tests/editor_harness.py`,
`tests/editor_views.py`) read a pane's size from its style's explicit cells, never from a layout. The fight's panes have
none and are all in the view: which shows and how big it is are the page's, asked in `web/client/test/` (`screen.test.ts`,
`layout.test.ts`). The harness stands in for the page's side of the fight's keys (`page_says()`): it tells the presenter
what the page would (the focus, the pane on the whole screen), and no more. A command line's program is run on the harness through the test seams
`served_fights()` and `served()` (`tests/fight_harness.py`, `tests/loop_scripts.py`), which stand in for the server.

### A long-running progress worker: the AI turn stream

The fight's AI turn stream (ai-turn-stream, `docs/dev/ai.md`) is the context's progress worker `stream`, through
`FightLogic.in_stream()`: its posts (each pick) reach the presenter in order as `WorkerProgress`, its end as
`WorkerDone`. Unlike a one-shot worker, a newer one starts while the last may still run (a dropped stream ends at its
next cancel point), so `FightPresenter` keeps its sinks for every stream (`stream_sinks`, not popped like
`pending_jobs`) and each post carries its stream's generation: a stale one is ignored on the presenter's side. On the
web host the worker runs on the server's pool for as long as the stream plays ahead; a frame waits for a worker only
within `WORKER_GRACE` of its start. In the harness `run_workers()` runs a whole stream at once, its posts delivered
as it goes.

## A new screen (the recipe)

1. Write the presenter in `src/fights/present/<area>/`: the state from `__init__` (highlights included), `view()`
   with ids and styles, the bindings as `keys.Binding` rows, the handlers as hooks and actions, `self.ctx` for the
   rest. Pure helpers go beside it.
2. Give it a `PANELS` table if it shows two or more panels, else list it with its reason in
   `tests/test_panel_keys.py`; a program's first presenter binds `ctrl+q`.
3. A style key or a component kind the web client doesn't know yet is added to the kit's subset and to a component
   in `web/client/src/kit/`, with a Chromium test (`web`).
4. `docs/manual/generate.py` learns the presenter's module and names (`FIGHT_OTHER` or the editor's screens), so the
   key reference has its keys; its tests go on the harness, and one `web` test drives its screen group in Chromium.

## What each wave added

The migration (`next_features/10_web_v3_roadmap.md`) moved one screen group a wave; the pieces each brought are
still the model's:

- `ui-presenters-core` (wave 1): the kit, the behaviours of option lists, selection lists, buttons and a minimal
  text field, the router, focus and panel keys, timers and workers, the harness, and the start menu with its Load
  screen and question (`fights.present.saves.save_row()`).
- `web-shell` (wave 2): `StartMenu(only_menu=True)` (a host with the menu's screens only), `KeysPresenter`, the
  helpers moved out of `fights.fight`, and the web host that runs any program in a browser tab.
- `web-mapview` (wave 3): `fights.present.map` (the map's drawing, `MapState`, `describe_cell()`), the kit's `Map`
  and the map's events (`MapPicked`, `MapCleared`, `FighterClicked`, `ZoneMarked`, `CellHovered`, `MotionDone`),
  `Presenter.add_map()` / `maps` (a map's timers are the context's, named `map:<id>:<kind>`; its notices toasts),
  `input_seen()`, `behave.map_key()` and `map_mouse()` (the router sends a focused map its keys first).
- `web-fight` (wave 4): the kit's `Selector` (`kit.selector_text()`; `left` / `right` and a click on a half,
  `kit.LEFT_HALF` / `kit.RIGHT_HALF`, report a `Changed` with the item's id) and `Log` over a `LogBuffer` the
  presenter owns (`follow` is `FOLLOW_END`, `FOLLOW_BOTTOM` or `FOLLOW_NONE`; the scroll and the selection are the
  browser's, the selection reaching the presenter as `events.TextSelected`); `FightSetup` and `fight_setup()`,
  `FightLogic`, `FightPresenter` and `FightProgram` with its parts (`parts.py`), every fight dialog a presenter of
  `fights.present.fight.screens` (a dialog over the fight answers `?` itself, `FightDialog.action_keys()`), the
  scenario picker and the slot screen (`ScenarioPick`, `Slots`, their program `ScenarioProgram`), and
  `fights.present.loop.PlayLoop`, the web's play loop, with the start menu's `refuse` hook.
  `focused_component()` is built from the parts, so routing a key builds no extra view.
- `web-campaign-tournament` (wave 5): `fights.present.tournament` (`Bracket`, `MatchFight`, `TournamentFlow`) and
  `fights.present.campaign` (`Party`, `Campaign`, `StepFight`, `CampaignFlow`, `PartyPicker`). **A flow** is a
  `Program` that goes on (`first()`, `next(value)`, its `BINDINGS` and `HELP_GROUP` following the screen it gave):
  the `PlayLoop` hands over to one (`run_flow_for()`) and takes the menu back when it gives None.
  `Slots(..., quit_keys=True)` (a campaign's slot screen) has ctrl+q and `?` of its own. Pitfall:
  `Presenter.selected` is the selection lists' dict (a method named `selected()` shadows it).
- `web-world` (wave 5b): `fights.present.world` (`text.py`, `screen.py` `WorldScreen`, `DMWorld`, `WorldProgram`,
  `DMProgram`, `screens.py` `Journal` and `Tend`, `trade.py` `Trade`, `Count`, `PartnerPick`, `dm.py` `DMMenu` and
  `DMForm`, `place.py` `PlaceStep` and `PlaceFight`, `peace.py` `PeaceFight` and `Talk`, `loop.py` `WorldFlow`),
  `NameSave` and the save keys' mixin `SaveKeys` (`SAVE_BINDINGS`, `with_saves()`). Kit and context: a focusable
  `Static` (`can_focus`) with its own `bindings` (the world map's arrows), `Submitted` (Enter in a text field),
  `FilesChanged` with `ctx.watch()` / `ctx.unwatch()` (`fights.present.watch.Watches`: the harness looks after every
  key and advance), `Attached` (the web host's tabs), `ctx.launch(argv)` (True: waited, False: started on its own,
  None: nothing started), and progress workers given `stopped()` as a second argument (`watch.call_worker()`).
- `web-editor-records` (wave 6): the editor's kit (`Grid`, `Select`, `Checkbox`, `Tree` with its `TreeNode`s, `Tabs`
  with `TabPane`s, `Switcher`, `Collapsible`, `CodeEditor`), a component's `tooltip`, an integer `Input`
  (`type=K.INTEGER`); the events `NodeHighlighted`, `NodeSelected`, `NodeToggled` and `WorkerProgress`, kept as a
  list's state (`cursors` and `expanded` per tree, `opened` per section and choice, `ticked()`); a component's
  `parts` (`kit.PART_KEYS`). The editor presenter (`EditorProgram`, `EditorPresenter`, `AskPresenter`,
  `ConfirmPresenter`), its forms generated from the field specs (`fights.present.editor.forms`: a `FieldState` per
  field, ids `row-<path>`, `f-<path>`, `f-<path>-<part>`), the record half's logic on the model
  (`fights.present.editor.records`), the tree's nodes mapped back to records through `RefBuilder`. The view is built
  once per change (`touch()` in `handle()`, the focus setter and a dialog's answer); `REDRAW_ON_FOCUS` draws again
  when the focus moves (the editor's help line). A field focused by a key or the program has its text selected
  (`field_selected`, cleared by a click's `Focused` and by the field's `Changed`).
- `web-editor-maps` (wave 7a): `Input`'s `max_length`, `suggestions` (`kit.suggested()`) and `valid_range`
  (`kit.range_valid()`; `Changed` carries `valid`, `Presenter.validated`); an `Option`'s `tooltip`; a `Map`'s
  `bindings` (its owner's keys, tried before `MAP_BINDINGS`; `map.<action>` is the MapState's own,
  `Presenter.map_action()`; the footer merges them, `keys.merged_bindings()`) and `fit`; `report_size` (a presenter
  with `SIZED` gets `Sized(id, width, height)`, `Presenter.report_sizes()`); `ctx.scroll_to(id, top)`. The map form
  `MapArea`, the tileset form `TilesetArea`, the legend dialog. Pitfall: a key the map answers itself must touch the
  view (the painter's `redraw` is the presenter's `touch()`), else the cached view goes stale.
- `web-editor-scenarios` (wave 7b): `CodeEditor`'s `soft_wrap`, the scenario form `ScenarioArea` (its placer a
  `kit.Map` with `PLACER_BINDINGS`, overlays by `scenarios.placer_text()` over `placer_layers()`, the body beside or
  above the entry list from `Sized`), the pickers (`PickPresenter` kinds, each its own `TITLE_TEXT`), New scenario
  (`NewScenarioPresenter`), and every form of the map side as an area (`EditorPresenter.areas`; the tournament's,
  campaign's and world's on `FormArea`). Pitfalls: a presenter's `maps` is its map states (a dialog's own list of
  maps needs another name); the side fields suggest the sides as they were before the last edit.
- `web-dom-client`: the web host sends the component tree and the browser builds real elements from it; the layout
  engine and the renderer are gone, and with them the harness's cells. The map picker's preview asks for its pane's
  size (`MapPick.preview_size()`).
- `v3-cutover` (wave 8): the Textual adapter, the apps and their UI package are deleted; the behaviours they held
  equal are frozen snapshots; `fight` and `editor` serve their programs in the browser.
