# Presenters

Behaviour: the `ui-presenters` spec (in the `ui-presenters-core` change until it is archived). The plan it serves is
`next_features/10_web_v3_roadmap.md`: every screen's logic in Python, drawn by two front ends while the migration
lasts (Textual, the reference, and the web client from `web-shell` on). This file holds the model, why it is shaped
so, and the recipe for moving a screen.

## The model

- `src/fights/present/`: `kit.py` (what a screen shows: `Root`, `Row`, `Column`, `Pane`, `Static`, `Button`,
  `OptionList`, `SelectionList`, `Input`, `Header`, `Footer`, each with an id and its layout as a Textual CSS subset,
  `STYLE_KEYS`), `events.py` (`Key`, `Highlighted`, `Selected`, `Toggled`, `Pressed`, `Changed`, `Focused`, `Timer`,
  `WorkerDone`, `Resized`, `Result`, `Click`), `behave.py` (the components' own keys), `keys.py` (`Binding` rows,
  `Panel`, `title_with_key()`, the key display, `route()`), `focus.py` (focus order, panel keys, Esc out of a field),
  `presenter.py` (`Presenter`, the `Context` protocol, `Program`, `KeysPresenter`), `saves.py` (the Load screen and
  the yes-or-no question), `start/` (the start menu: `runs.py` the data, `screens.py` the program and presenters).
- **A presenter is a plain mutable object.** `view()` builds the component tree from its state; `handle(event)`
  answers an event; the host redraws from `view()` after every event. The interactive components' state
  (`highlighted`, `selected`, `values`, `focused`) lives on the presenter: the base `handle()` records what a
  component reports before the hook (`on_highlighted()`, `on_toggled()`, ...) runs, and the view reads it back. A
  hook that refuses a change undoes it in the state (`FighterPick.on_toggled()` unticks a fighter already picked) and
  the host sets the widget back.
- **The context is the only door out**: `push(presenter, on_result)` (a callable, or a str token answered as a
  `Result` event), `pop(value)`, `exit(value)`, `notify(text, severity)`, `say(text)` (the message line: it sets
  `presenter.message`, which the view shows), `set_timer(seconds, name)` / `cancel(name)`, `run_worker(fn, name)`,
  `show_keys()`. Presenters never import a host.
- **A `Program`** is what a host runs: its title and sub-title, the app-level `BINDINGS` (`quit`, `keys`, the hosts'
  own actions) with their `HELP_GROUP`, and `first()`. `StartMenu` also carries the menu's shared state (folders,
  settings, runs); each presenter is given it in its constructor.
- **Import rule** (`tests/test_layout.py`): `fights.present` imports neither `textual`, `fights.ui`, `fights.web`,
  `fights.fight` nor `fights.editor`, lazily or under `TYPE_CHECKING` either; the engine imports nothing of it. The
  start menu's helpers (`sheet_options()`, `sheet_card()`, `scenario_entries()`, `map_file()`, `load_settings()`)
  live in `fights.engine.fightfiles` (re-exported by `fights.fight`). `tests/test_web_shell.py` imports every module
  of `fights.present` and the web host in a fresh interpreter, runs a start-menu session, and finds no `textual`
  module loaded: an import that loads Textual through another module fails there.
- **Nothing is laid out or drawn here** (web-dom-client): the Textual adapter lays a view out with Textual, the web
  client with CSS in the browser (`docs/dev/web.md`). `style.py` holds the few look constants both hosts share
  (`PANE_STYLE`, `PANE_FOCUS_BORDER`, `SCROLLBAR_SIZE`, `TOAST_TIMEOUT`, `as_text()`).

## Keys and focus

- **Bindings are data**: `keys.Binding` has Textual's fields (`key`, `action`, `description`, `show`, `priority`,
  `key_display`, `tooltip`) and `parse_key()`, so the manual's generator and Textual's App.get_key_display() read one as
  they read Textual's. An action is `action_<name>` on the presenter with literal arguments (`count(1)`,
  `focus_panel('menu')`); `quit` and `keys` belong to the program.
- **`route()`** is Textual's order for hosts without Textual: the priority bindings (the program's, then the
  presenter's), the focused component's own keys (`behave.answer()`: a text field takes every printable key, Esc in
  a field moves the focus to its pane), the presenter's bindings, the program's, then Tab and shift+Tab.
- **Focus** follows the view: the shown buttons, lists, fields and scroll panes, in tree order; a scroll pane comes
  before what it holds (Textual's focus chain). A panel key focuses the first shown id of its row (`a|b`), else
  notifies "The <title> pane isn't shown now".
- **A list built with options starts on its first enabled option** (Textual's OptionList does, and reports it after
  mount): a presenter sets that highlight in its constructor, so the harness and Textual agree from the first key.

## The Textual adapter

`src/fights/ui/presenter_host.py`. Why native widgets: drawing every component as a `Static` from Python would make
Textual behave like the web client but move the reference's look; the native widgets keep it to the cell (the
`start-menu` and `start-resume` shots came out identical, `test_the_same_pictures`). The cost is two implementations
of a list's keys for the length of the migration; the parity tests in `tests/test_presenters.py` drive Textual's
widget and `behave` with the same keys and compare after each one. A new behaviour comes with its parity test.

- One screen class per presenter class (`screen_class()`, named `<Presenter>Screen`, modal when `MODAL`): its `CSS`
  is generated from the first view's styles (`#id { ... }` rules, the root's style on the screen), its `BINDINGS`
  are the presenter's mapped to `present('<key>')` (a panel key keeps `focus_panel('id')`, which the panel-key checks
  read), its `PANELS` and `HELP_GROUP` are the presenter's. Styles are read once per class; a style key that changes
  later (the fight's column widths for the terminal, the big map's `display: none`) goes on the widget inline at the
  redraw (`restyle()`; a key dropped is `initial`), and a `Row` turned `Column` changes its layout. An app that
  draws one presenter per instance with sizes of its own (FightApp) makes its screen class per instance.
- A `Pane` holding one list and no id is drawn as that list with the border (as the screens always drew it); any
  other pane is a `Vertical`, or a `VerticalScroll` when `scroll`. The app's CSS keeps `.pane`'s border and focus.
- **Redraw by id**: after each event the view is built again and compared component by component; a widget is
  touched only where its component changed, and a value the widget already has is never set back (so a highlight the
  user just moved isn't fought: a list's highlight is set only when the view moved it, and one the list reported
  before it moved on is dropped; the focus is pushed to a widget only when the presenter moved it). A structural
  change is a new screen, never a remount inside one.
- Native messages become events: OptionHighlighted and SelectionHighlighted are `Highlighted`, OptionSelected
  is `Selected`, SelectedChanged is a `Toggled` per option that differs from the view, `Button.Pressed` is
  `Pressed`, Enter in a field is the key `enter` (the presenter's binding answers it, as on the web host), a focus
  change is recorded quietly. A `MapView` over a presenter's `MapState` keeps the presenter's own drawing of it
  (the state's `redraw`) and takes `c` / `[` / `]`'s cells from the state the view set. Timers go through `app.set_timer` (so `ManualTimers` still holds
  them), workers are thread workers of the screen.
- `PresenterApp` runs a `Program`; `StartApp` keeps its constructor, `run()` returning a `Choice`, `app.ready`,
  `app.message`, and the fight screen's `KeysScreen` (`keys_screen()`). A native app pushes `screen_for(presenter)`
  with a callback like any screen. `FightApp` is one too, over `FightPresenter` (`app.fight`; no forwarded state, no
  hooks: [ui.md](ui.md)).

## The harness

`tests/present.py`: `Harness(program_or_presenter, size)`, `press()`, `click()`, `view()`, `find()`, `text()`,
`options()`, `highlight()`, `title()`, `message`, `notifications`, `advance()` (the only clock), `run_workers()`, the
stack with results. A test on it starts no app and carries no `tui_*` marker. The start menu's loop tests run
`fight.main()` with the menu in the harness and what it starts in Textual (`test_start_menu.scripted()`).
The harness lays nothing out (web-dom-client): a click is by component (`click(id, option)`, `click_node()`,
`click_tab()`), the mouse on a map is at a place on its text (`map_mouse(id, action, x, y)`, `map_place()`,
`map_click()`), and a size is what a test reports as a browser would (`report(id, w, h)`: `Sized` to a presenter that
asks, a list's page; otherwise `BH.DEFAULT_PAGE`). `ctx.scroll_to()` is recorded in `scrolled`. The fight's and the
editor's Textual-shaped test views (`tests/fight_harness.py`, `tests/editor_harness.py`) read a pane's size from its
style's explicit cells (the presenters give their panes `screen_layout()`'s), never from a layout.

### A long-running progress worker: the AI turn stream

The fight's AI turn stream (ai-turn-stream, `docs/dev/ai.md`) is the context's progress worker `stream`, through
`FightLogic.in_stream()`: its posts (each pick) reach the presenter in order as `WorkerProgress`, its end as
`WorkerDone`. Unlike a one-shot worker, a newer one starts while the last may still run (a dropped stream ends at its
next cancel point), so `FightPresenter` keeps its sinks for every stream (`stream_sinks`, not popped like
`pending_jobs`) and each post carries its stream's generation: a stale one is ignored on the presenter's side. On the
web host the worker runs on the server's pool for as long as the stream plays ahead; a frame waits for a worker only
within `WORKER_GRACE` of its start. In the harness `run_workers()` runs a whole stream at once, its posts delivered
as it goes.

## Moving a screen (the recipe)

1. List its bindings, messages, results and the CSS of each widget; note what `on_mount` sets.
2. Write the presenter in `src/fights/present/<area>/`: the state from `__init__` (highlights included), `view()`
   with the same ids and the CSS as `style` (a descendant rule becomes each widget's style; `margin-top: 2` becomes
   `margin: 2 0 0 0`), the bindings as `keys.Binding` rows, the handlers as hooks and actions, `self.ctx` for the
   rest. Pure helpers move beside it (`start/runs.py`) and are re-exported where they were.
3. The old module keeps its app (a `PresenterApp`) or pushes `screen_for(...)`; generate.py's `FIGHT_MODULES` and
   `FIGHT_OTHER` learn the presenter's module and names (the key reference must not change).
   A style key or a widget kind the web client doesn't know yet is added to the kit's subset, to style.ts's
   table of Textual's default CSS and to a component in `web/client/src/kit/`, with a Chromium test.
4. Tests move to the harness one for one; a few stay `tui_fight` to prove the drawing; shoot the screen's pictures
   and compare them, ids normalised.

## What each wave added

- `ui-presenters-core` (wave 1): the kit above, the behaviours of option lists, selection lists, buttons and a
  minimal text field, the router, focus and panel keys, timers and workers, the adapter, the harness, and the start
  menu with its Load screen and question. The world screen and the places keep the native `LoadScreen` until
  `web-world`; both lists are built on `fights.present.saves.save_row()`.
- `web-mapview` (wave 3): `fights.present.map` (the map's drawing, moved out of `ui/mapview.py`, which re-exports
  it; `MapState`, MapView's state and actions; `describe_cell()`), the kit's `Map` (the drawn text, its cell width,
  offset, tooltip and a motion's frames) and the map's events (`MapPicked`, `MapCleared`, `FighterClicked`,
  `ZoneMarked`, `CellHovered`, `MotionDone`), `Presenter.add_map()` / `maps` (a map's timers are the context's,
  named `map:<id>:<kind>`; its notices toasts), `focused` as a property (a map focused or left runs MapState's
  focus() / blur()), `input_seen()`, `behave.map_key()` and `map_mouse()` (the router sends a focused map its keys
  first), `Pane.subtitle`, and the harness's mouse (`mouse_down/up/move()`, `wheel()`, `map_cell()`).
- `web-shell` (wave 2): the layout engine and the renderer (held equal to Textual by the parity tests), the harness's
  rectangles, the `exact` class (for the web client), `Program.PALETTE`, `StartMenu(only_menu=
  True)` (a host with the menu's screens only), `KeysPresenter` drawn as the fight screen's keys screen, the helpers
  moved out of `fights.fight`, and the web host that runs any program in a browser tab (`docs/dev/web.md`).
- `web-fight` part 2 (wave 4): `FightSetup` and `fight_setup()` (`fights.present.fight.setup`: the arguments
  a fight screen is built with, a mapping, so `FightApp(**setup)`), `FightLogic` (`logic.py`, see `docs/dev/ui.md`),
  `FightPresenter` and `FightProgram` (`screen.py`): its parts (`parts.py`: a selector's, the action list's, a
  static's, a button's, a log's, and `MapPart`, a MapView's interface over the presenter's MapState) stand for
  FightApp's widgets, its view lays them out with `screen_layout()`'s sizes and FightApp.CSS as styles (the ids kept:
  `side`, `status`, `mappane` around the `map`, `strippane`, `work`, `turn`, `actions`, `detailbox`, `logpane` around
  the `log`), the AI's pick is the worker `ai` and the delay the timer `auto`. Part 3: FightApp is a `PresenterApp`
  over FightPresenter (the adapter draws it; the subclass apps' overrides are their presenters', see
  [ui.md](ui.md)), and the parity tests compare the adapter's cells with the renderer's. The dialogs
  (`fights.present.fight.screens`): `TargetPick`, `SceneTags` and `Spawn` are drawn by the adapter in FightApp
  (`F.TargetScreen`, `F.EnvScreen`, `F.SpawnScreen` are their screens) and pushed by the fight presenter on the web;
  `RosterDialog` only on the web and in the harness in part 3. Part 4: every dialog is a presenter, `MapPick`,
  `Placement` (a `kit.Map` over its own MapState; `MapState.on_z` makes `z` its zone) and `Sides` too, drawn in
  FightApp by `screen_of()` (`F.DIALOGS`; a screen class per dialog shown: the sides screen's ids follow the fight); a dialog
  over the fight answers `?` itself (`FightDialog.action_keys()`: its keys, then the fight's); `F.KeysScreen` is
  `KeysPresenter` drawn; the scenario picker and the slot screen are `ScenarioPick` and `Slots`
  (`fights.present.scenario`, their program `ScenarioProgram`), which `ScenarioApp` draws (`PresenterApp.screen_of()`:
  an app's own screen classes for some presenters; `screen_class()` is cached per stylesheet, so a presenter whose
  ids follow its data gets a class per shape). `Program.next(value)`: a program that goes on once its screens end
  (the web host and the harness ask it on every exit; `fights.present.loop.PlayLoop`, the web's play loop), and the
  start menu's `refuse` hook (what a host can't play of the menu's choices). The footer shows a focused map's own keys (MapView's) first, as
  Textual's does. A border title is Textual markup in FightApp (`[cost]` is a tag and goes): the presenter reads its
  titles the same way (`markup_plain()`), and gives them to the adapter as written (`markup_titles`). `focused_component()` is built from the parts for the list, the selectors,
  the map and the logs, so routing a key builds no extra view.
- `web-editor-records` (wave 6, first part): the editor's kit (`Grid`, `Select`, `Checkbox`, `Tree` with its
  `TreeNode`s, `Tabs` with `TabPane`s, `Switcher`, `Collapsible`, `CodeEditor`, `Native` until wave 7b), a component's `tooltip`, an
  integer `Input` (`type=K.INTEGER`), the style keys `content-align`, `layout`, `grid-size`, `grid-columns`,
  `grid-gutter`; the events `NodeHighlighted`, `NodeSelected`, `NodeToggled` (a tree's node, or with node `""` a
  section or a choice's overlay) and `WorkerProgress`. The presenter keeps their state as it keeps a list's:
  `cursors` and `expanded` per tree, `opened` per section and choice, a tick box's state in `selected`
  (`ticked()`). `Component.shown_children` is what is drawn now (a switcher's current child, an open section's
  body, the active tab's pane): focus and Tab follow it. A pane's `bindings` act while the focus is inside it
  (`keys.scoped_binding()`, the innermost first, after the focused component's own keys: Textual's order for a
  widget's `BINDINGS`). `ctx.notify(text, severity, timeout)` and `ctx.run_worker(fn, name, progress=True)` (`fn(post)`;
  each post a `WorkerProgress` before the `WorkerDone`) in every host. The adapter fills a `Native` with the widget
  the app put in its `natives` table under its name (until wave 7b) and never touches it again. The parity tests of the tree and
  the integer field are in `tests/test_kit_components.py`. Pitfalls the tree's parity showed: Textual's cursor is a line
  clamped to the shown lines, so a move to the hidden root (`shift+left` on a top node) or to no sibling lands on the
  first line; `space` with no cursor toggles the last line (index -1); `enter` selects and toggles (the tree's auto expand).
  The editor's documents, field specs, step specs and the value codec (`codec.to_parts()` / `from_parts()` /
  `canon()`, which `FieldRow` now runs on) are in `fights.present.editor`, re-exported by `fights.ui.editor`.
  Second part: the adapter draws the editor's components with Textual's widgets (`Tree` with each node's kit id as
  its data, `TabbedContent` built with Textual's compose_add_child(), `ContentSwitcher`, `Collapsible`, `TextArea`, `Grid`,
  `Select`, the editor's `Tick`) and a pane's `bindings` as the bindings of a generated container class
  (`pane_class()`, running `screen.scoped(action)`). A native widget's message becomes the kit's event only when the
  view doesn't say it already (`deliver_new()`): the adapter sets the cursor, a node's open state, a choice's value,
  and Textual reports it back; without that check the presenter would hear its own changes. A tree whose shape (ids,
  parents) changed is rebuilt in the same widget, else relabelled; its cursor is moved after the next refresh (a new
  node's line isn't known before). A section's title and a tab bar stand for their component in the focus. A tab
  pane's id must differ from every component's (Textual's `TabPane` takes the id as a widget id). The layout engine
  places grids (`layout: grid`, `grid-size`, `grid-columns`, `grid-gutter`: Textual's grid layout without spans or
  keylines). Tests: `test_the_adapter_draws_the_editors_components` (the same keys, the same presenter state in
  Textual and the harness), `test_the_view_drives_the_widgets`, a test of grids placed as Textual places them.
  Third part: the layout engine and the renderer know the editor's widgets. Each becomes the nodes Textual composes
  it of, marked by `Node.part` (`tabbar`, `switcher` and a `tabpane` per tab; `ctitle` and `contents`; `selcur`,
  `sellabel`, `selarrow`), so the existing layout arithmetic places them; an open choice's overlay is laid out
  after everything (`overlay: screen`) with `Laid.over` naming the choice its colours compose over. A component's
  `parts` (`kit.PART_KEYS`) style those inner pieces in both hosts: the adapter writes them as `#id > Contents`,
  `#id.-on > .toggle--button`, ... (`PART_SELECTORS`). The renderer's editor_hit() turned a click into the tree's node (or
  its arrow, `>` before the id), a tab, a section's title, a choice or its overlay option, for the harness's
  cell clicks and the web host (since web-dom-client the web client sends that option with the click). Buttons have `compact` and every variant. Pitfalls the parity showed: an
  app's CSS beats a widget's default CSS whatever the specificity (a part's look holds over `:focus`); Textual's
  Input selects its text when focused by a key or the program (not by a click: the cursor goes where the mouse
  went down), so the presenter keeps `field_selected` (set by the `focused` setter, cleared by a `Focused` event,
  which only a click sends without Textual, and by the field's `Changed`), `behave.text_field(..., selected=True)`
  replaces the text with a printable key or empties it with `backspace` (a refused key keeps the selection), and the
  renderer draws the text in `$input-selection-*` under the cursor; a placeholder is wrapped at the field's width plus one and only its first line shown;
  a TextArea's first line is the cursor line (`$boost`) even unfocused; a click on a tree's label posts its
  NodeCollapsed after the NodeSelected the presenter has already redrawn for, so the adapter opens and closes nodes
  with their messages prevented; Textual's Select reports no opening, so `PresenterSelect` does. Tests:
  the renderer's editor parity file (a probe laid out like the editor, every region and cell held to Textual's in
  twenty-three states; gone with the renderer in web-dom-client).
- `web-editor-records` (part 4): the editor presenter (`fights.present.editor.presenter`: `EditorProgram`,
  `EditorPresenter`, the dialogs `AskPresenter` and `ConfirmPresenter`), its forms generated from the field specs
  (`fights.present.editor.forms`: a `FieldState` per field, the codec's parts, ids `row-<path>`, `f-<path>`,
  `f-<path>-<part>`), the record half's logic on the model (`fights.present.editor.records`) and `Inherit` out of
  Textual (it tells a tree of widgets what changed through the editor's
  `tree_pane`, when it has one). The tree's nodes map back to records through `RefBuilder`. The view is built once
  per change (`touch()` in `handle()`, the focus setter and a dialog's answer): routing a key and drawing ask for it
  several times. Kit additions: `compact` text fields, choices and tick boxes (Textual's `-textual-compact`: no
  border; a compact choice's overlay opens one row under it, unbordered, its options unpadded), a choice's `arrow`
  part, `thick` borders, a pane holding one tree drawn as the tree with the pane's title, the panes' bindings in the
  footer (innermost first), a text area's keys in the footer. Pitfalls: Textual's `padding-bottom: 0` (a one-side
  rule) zeroes the other sides too, so the editor's sections have no padding at all; `EditorApp` has no `*` rule, so
  its scrollbars are two cells (`scrollbar-size-vertical: 2` on its scroll panes); `AskScreen .askline Static`
  reaches a choice's label and arrow inside the dialog. Tests: `tests/test_editor_presenter.py` (the harness),
  the editor's cell-parity file (against `EditorApp`; gone in web-dom-client), `tests/test_web_editor.py`.
- `web-editor-records` (part 5): the adapter draws a view whose shape changes. A container whose children's keys
  (`child_key()`: kind and id, an anonymous child's own shape; build() leaves it on each widget) differ from its
  mounted children's is reconciled (`reconcile()`): the children of both keep their widgets, the others are removed
  and the new ones mounted in place (a `Native` never). Pitfalls: a widget just built isn't composed yet (its
  children aren't in `children`): it is skipped until mounted, and so is a container still mounting a child (removing
  a widget mid-mount breaks Textual's Select); updates to a widget not mounted yet wait (`stale`), retried on a
  10 ms timer, since call_after_refresh() callbacks and call_later() messages run until none is left and starve the
  new widgets' own loops; a new child whose id a widget still being removed holds waits for the next redraw. A
  presenter whose views change with its state (`INLINE_STYLES`) gives the components the class stylesheet doesn't
  know their style inline, `$variables` written out (inline CSS has none). `REDRAW_ON_FOCUS` draws again when a
  widget takes the focus (the editor's help line). A tab switched from the view moves a focus left in the hidden
  tab to the tab bar (else the adapter focused the hidden widget, and Textual showed its tab again). The focus a
  widget took is the presenter's synced focus, so moving back to the previous component is a move.
- `web-fight` (wave 4, first part): the kit's `Selector` (a `Static` whose text `kit.selector_text()` draws; `left` /
  `right` and a click on a half, `kit.LEFT_HALF` / `kit.RIGHT_HALF` as the click's option, report a `Changed` with
  the item's id, which the presenter keeps in `values`) and `Log` over a `LogBuffer` the presenter owns (`write()`
  appends; a host wraps the new texts at its width with RichLog's rule, a line never narrower than `min_width`, and
  keeps them: `LogBuffer.wrapped()`; `follow` is `FOLLOW_END`, `FOLLOW_BOTTOM` or `FOLLOW_NONE`). A log's scroll is
  the host's (since web-dom-client the browser's: a focused log's `behave.LOG_SCROLL_KEYS` reach the client as
  `scroll`); its selection too (the browser's, reported as `select`), reaching the presenter as
  `events.TextSelected` (`Presenter.text_selected`). Any component's `focus_style` (the adapter's `#id:focus`). The
  style keys `border-top`, `text-wrap`, `text-overflow`, `scrollbar-size-vertical`, `scrollbar-gutter`.
  `ctx.copy(text)` in every host (the adapter: Textual's App clipboard copy; the web host: a `copy` message; the harness:
  `Harness.clipboard`). The harness reads a log (`log_lines()`, `selection()`) and turns the wheel
  over any scrolling component. Parity: `tests/test_kit_fight.py`. Pitfall: Textual's scrollbar has no thumb while the
  lines fit (its window virtual size), so the renderer counted the window as the least virtual height.
- `web-campaign-tournament` (wave 5, first): `fights.present.tournament` (`Bracket`, `MatchFight`, `TournamentFlow`)
  and `fights.present.campaign` (`Party`, `Campaign`, `StepFight`, `CampaignFlow`, `PartyPicker`). **A flow** is a
  `Program` that goes on (`first()`, `next(value)`, its `BINDINGS` and `HELP_GROUP` following the screen it gave):
  the web's `PlayLoop` hands over to one (`run_flow_for()`) and takes the menu back when it gives None; Textual runs
  one app per screen (`presenter_host.run_flow(flow, app_for)`, `OneScreen` the app's program of one screen). **An
  action can step aside**: `raise KY.Skip` (Textual's SkipAction) makes `press()` answer False, `route()` goes on to
  the focused component and the next bindings, and the adapter's `action_present()` raises SkipAction (a match's
  Enter is the fight's until its outcome). `Presenter.key_seen(key)` hears every key before it is routed (the
  bracket's countdown pauses on any key but Enter and `p`; the adapter's `PresenterApp.on_event()` calls it). A
  binding a presenter's instance `BINDINGS` leaves out (a knockout's `left` / `right`) is hidden and off in Textual
  too (the adapter's `check_action()`); `PresenterApp.on_mount()` pushes `screen_of(first)`, so an app's own screen
  class draws its first screen. `key_groups()` drops an empty program group. `Slots(..., quit_keys=True)` (a
  campaign's slot screen) has ctrl+q and `?` of its own; a `ViewScreen` takes an instance's own `BINDINGS`. Sides'
  lock is its `locked`, `locked_note` and `on_ai` (web-fight part 4's), opened through `open_sides(done, sides)`.
  Pitfalls: `Presenter.selected` is the selection lists' dict (a method named `selected()` shadows it); Textual reads
  a Static's own Text style colour names as CSS colours (`red` is #ff0000, a span's `red` the ANSI theme's); a
  focused option list's own `left` / `right` (its ScrollView's) shadow the screen's in the footer.
- `web-world` (wave 5b): `fights.present.world` (`text.py` the drawing helpers moved from `ui/fight/world.py`,
  `screen.py` `WorldScreen`, `DMWorld`, `WorldProgram`, `DMProgram`, `screens.py` `Journal` and `Tend`, `trade.py`
  `Trade`, `Count`, `PartnerPick`, `dm.py` `DMMenu` and `DMForm`, `place.py` `PlaceStep` and `PlaceFight`,
  `peace.py` `PeaceFight` and `Talk`, `loop.py` `WorldFlow`, the world's loop both front ends run), and in
  `fights.present.saves` `NameSave` and the save keys' mixin `SaveKeys` (`SAVE_BINDINGS`, `with_saves()`). Kit and
  context: a focusable `Static` (`can_focus`) with its own `bindings` (the world map's arrows: `keys.scoped_binding()`
  reads a static's as a pane's; the adapter draws it as a generated `Static` class, `static_class()`),
  `KY.LiveBindings` and `Presenter.binding_live(action)` (an instance's BINDINGS are the live rows, so the router,
  the footer, the keys screen and the adapter's check_action() follow the DM view's `M`, `R`, `E` and peace's keys),
  `Submitted` (Enter in a text field; the default `on_submitted()` runs the presenter's Enter binding, as before),
  `FilesChanged` with `ctx.watch()` / `ctx.unwatch()` (`fights.present.watch.Watches`: the adapter looks every
  `REFRESH` second on the app's interval, so `ManualTimers` holds it; the harness after every key and advance),
  `Attached` (the web host's tabs), `ctx.launch(argv)` (True: waited, False: started in a console of its own, None:
  nothing started), and progress workers given `stopped()` as a second argument (`watch.call_worker()`; a newer
  worker of the name, or the screen gone). Textual's side: `WorldApp`, `DMApp` are `PresenterApp`s over the world
  presenters (`WorldMapScreen`, `DMMapScreen`), `PlaceApp` and `PeaceApp` `StepApp`s over `PlaceFight` and
  `PeaceFight`; the dialogs' screens are `F.ViewModal` subclasses registered in `F.DRAWN` (`F.drawn_screen()`, read
  by the apps' `screen_of()`), built from a presenter or its arguments as the native screens were. `PeaceApp` keeps
  Textual wrappers for its peace keys and the save keys (`FSV.FightSaves`) that step aside while a dialog is up: an
  app-level Textual binding fires under a modal screen, which no presenter host does. The world's apps define no
  FightLogic override any more, and FightApp's dialogs are pushed by the presenter through its context (`ctx.push()`,
  drawn by `FightApp.screen_of()` from `F.DIALOGS`), so the compatibility layer is gone: no hooks, no forwarded
  state; the fight is `app.fight`, and a `FightApp` binding runs the presenter's action (`F.FIGHT_ACTIONS`).
- `web-editor-maps` (wave 7a, first part): kit and context pieces for the map side. `Input` has `max_length`,
  `suggestions` (`kit.suggested()`: SuggestFromList(case_sensitive=False); `right` at the end takes the match as
  written) and `valid_range` (`kit.range_valid()`: Textual's Integer(least, most)); `Changed` carries `valid`. An
  integer field without a range is drawn invalid once Textual would have validated it (changed, or left:
  `Presenter.validated`), as its implicit Integer() fails on "" or "-". An `Option` has a `tooltip` (the hovered
  row's; the adapter's `TipList`, the web client's `data-tip` on the row). A `Map` has `bindings` (its owner's keys, tried
  before `MAP_BINDINGS` by `keys.route()`; `map.<action>` is the MapState's own action, `Presenter.map_action()`;
  the footer merges them over MapView's as Textual merges a subclass's, `keys.merged_bindings()`; the adapter draws
  it as a generated `PresenterMap` subclass, `map_class()`) and `fit` (`MapState.fit_to()` / `refit()`). Any
  component may `report_size`: a presenter with `SIZED` gets `Sized(id, width, height)` when its size changed (the
  adapter reads its widgets' content sizes after a refresh, `presenter.sizes_reported()`; the web client measures
  and sends them, `Presenter.report_sizes()`). `ctx.scroll_to(id, top)` in every host (with `lines=(first, count)`: only those lines of it, the least move;
  `scroll_lines()` in Textual, `reveal()`'s span on the web), and
  the harness and the web host scroll a focus moved by a key into view as Screen.set_focus() does (centred, its top
  kept). A pane holding one map is drawn as the map with the pane's title, as a list pane is. The map form is
  `fights.present.editor.mapform.MapArea` and the tileset form `fights.present.editor.tileform.TilesetArea`, areas of
  the editor presenter drawn by every host (the Textual editor too); the legend dialog `fights.present.editor.legend`;
  the pure helpers `fights.present.editor.maps` and `layers` (re-exported by `ui/editor/maps.py`, `legend.py`,
  `tiles.py`, `layers.py`). Pitfalls: a Textual Button keeps the width of its first label (the legend panel's
  `more…`: the kit pins it), and cuts a long label inside its padding; a key the map answers itself must touch the
  view (the painter's `redraw` is the presenter's `touch()`), else the cached view goes stale. In Textual an inline
  style's `text-style` goes through the widget's property (Textual 8.2 keeps an inline one a str and crashes on it),
  an inline component's focus style is inline while the view gives it (an inline style beats the stylesheet's
  `:focus`), and a Static's text compares with its base style (Rich's `Text ==` leaves it out: a swatch kept its old
  colour). A renderer's wrapped line dropped its end's whitespace, as Textual's `Content.wrap()` does.
- `web-editor-scenarios` (wave 7b, part 1): `CodeEditor`'s `soft_wrap` (the adapter's `TextArea(soft_wrap=...)`, the
  web host's wrapping code editor; [web.md](web.md)), a pane holding one code editor drawn as
  the editor with the pane's title (the briefing's "Briefing (b)", as a list's), a choice's `current` part (its
  `SelectCurrent`: a dialog's `Horizontal` rule reaches it in Textual, New scenario's `margin-top: 1`). The scenario
  form is `fights.present.editor.scnform.ScenarioArea`, an area of the editor presenter in every host without native
  forms: its placer a `kit.Map` with the placer's keys (`PLACER_BINDINGS`: the area's `scn_*` actions, `map.pick`,
  `map.clear`, `map.overview`), `drags` while a zone is being marked (`ZoneMarked` applies it), its overlays drawn by
  `scenarios.placer_text()` over `placer_layers()`; the body beside or above the entry list from `Sized` (`scn-body`
  reports its size: `scenarios.stacked()`, the old form's fit rule); the difficulty a context timer of 0.6 s
  (`scn-rating`) and a progress worker, a stale result dropped by the area's `gen`, the cache by content. The pick
  dialogs are `PickPresenter` (title, rows of label, id, pickable; `FolderPickPresenter` is one), drawn top left as
  Textual draws the PickScreen kinds, and New scenario is `NewScenarioPresenter`. Pitfalls: the side fields suggest
  the sides as they were before the last edit (Textual's suggester is asked before the form shows the new sides, so
  "p" typed on an emptied side still shows "layers"); a presenter's `maps` is its map states (a dialog's own list of
  maps needs another name); in the stacked body's row the entry list's width must be said (`1fr`, Textual's default
  there).
- `web-editor-scenarios` (wave 7b, part 2): `Native` is gone from the kit, the adapter, the layout engine and the
  renderer, and the editor presenter's `native` with it (its `host` only shows the record half's dialogs as the
  Textual editor's own screens). Every form of the map side is an area (`EditorPresenter.areas`; the tournament's,
  campaign's and world's on `fights.present.editor.area.FormArea`, their actions `<PREFIX><name>` run on the area by
  `run_action()`), drawn by every host; the pickers are `fights.present.editor.pick.PickPresenter` kinds (one class
  each, its own `TITLE_TEXT`). Pitfalls: a `PresenterMap` answers MapView's `drags()` with its MapState's `drags`
  (MapView's own says never, and resets the state's at each mouse down: no drag reached a presenter's map in
  Textual); a soft-wrapped `TextArea` whose width moves without a Resize (its border set inline after the mount)
  keeps its old wrap, so the adapter wraps it again after each redraw where the width moved (`rewrap()`).
- `web-dom-client` (after wave 7b): the web host sends the component tree and the browser builds real elements from it
  (`docs/dev/web.md`); `fights.present.layout` and `fights.present.render` are gone, and with them the harness's
  cells (its rectangles, its clicks at a cell, the cell mouse). The harness takes sizes from the test (`report()`), clicks
  by component and moves the mouse on a map at a place on its text. The map picker's preview asks for its pane's
  size (`report_size`, `MapPick.preview_size()`) instead of laying the dialog out itself.
