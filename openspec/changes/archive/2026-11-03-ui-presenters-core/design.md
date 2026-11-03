## Context

Wave 1 of `next_features/10_web_v3_roadmap.md`. The thin-client decision puts all screen logic in Python and lets two
front ends draw it while the migration lasts: Textual (the reference, deleted at the cut-over) and the web client
(`web-shell` on). Today the logic is woven into Textual: screens hold state, read widgets with `query_one`, react in
`on_*` handlers, push screens and set timers on the app. `web-spike` (wave 0) proved a server, a protocol and a
canvas client on a read-only replay with a one-off presenter; this change builds the real framework and moves the
first screens onto it.

The start menu is the first, because it is small, self-contained and uses few widgets: `StartApp` and its screens in
`ui/fight/start.py` (home, `MenuScreen` for New and Resume, `SettingScreen`, `FighterPickScreen`,
`TournamentPickScreen` and its campaign and world subclasses) and the Load screen (`ui/fight/saves.py`) it opens on a
chronicle. Widgets in use there: `Header`, `Footer`, `Static`, `Button`, `OptionList`, `SelectionList`,
`Vertical` / `Horizontal` / `VerticalScroll`. Its tests: `test_start_menu.py` (20), `test_start_menu_settings.py`
(5), parts of `test_saves_screens.py` and `test_panel_keys.py`. Its pictures: the manual's `start-menu` and
`start-resume` recipes.

## Goals / Non-Goals

**Goals:**

- A presenter model every later wave reuses: state, keys and view in Python; hosts that draw it.
- The Textual version unchanged to the eye and the hand, so it stays the reference.
- Behaviour that the web client will need (an option list's highlight, focus, key routing) written once, in Python,
  and proven equal to Textual's.
- Tests of screens that need no app.

**Non-Goals:**

- The web host and the layout engine that turns the kit's layout into cell rectangles: `web-shell`.
- Components the start menu doesn't use (`Input`, `Select`, `TextArea`, `Tree`, `Collapsible`, `DataTable`, the map):
  each comes with the wave that needs it. `Input` gets only what the routing scenario needs (a value, printable keys).
- Moving the fight, world or editor screens; moving the spike's replay presenter (`web-shell` does).

## Decisions

**A presenter is a plain object with `view()` and `handle()`, mutable inside, driven by events.** Not an immutable
value like the engine's state: screens hold UI state (highlight, focus, a picker half done) that is local and cheap,
and a host redraws from `view()` after every `handle()`. The alternative (reducers returning new states) buys replay
and undo the screens don't need, at the cost of ceremony on every handler.

**Events are small dataclasses**: `Key(name)`, `Click(target, option=None, cell=None)`, `Highlighted(target,
option)`, `Selected(target, option)`, `Toggled(target, option, on)`, `Pressed(target)`, `Changed(target, value)`,
`Timer(name)`, `WorkerDone(name, result | error)`, `Resized(cols, rows)`, `Result(token, value)` (a pushed screen's
answer). Key names are Textual's (`enter`, `ctrl+q`, `question_mark`), so `BINDINGS` tables carry over as data
(`Key(key, action, description, show, priority)` rows in `fights.present.keys`).

**The host owns the screen stack; presenters ask through the context.** `ctx.push(presenter, on_result)`,
`ctx.pop(value)`, `ctx.exit(value)`, `ctx.notify(text, severity)`, `ctx.say(text)` (the message line every picker has
today), `ctx.set_timer(seconds, name)` / `ctx.cancel(name)`, `ctx.run_worker(fn, name)`, `ctx.show_keys()`. Each
host implements the protocol: the Textual adapter with Textual's screen stack, timers (`set_timer`, so
`ManualTimers` still works in the remaining TUI tests) and thread workers; the harness with a list, a manual clock and
workers run when the test says.

**Behaviour lives in the kit; the Textual adapter uses native widgets anyway.** Two ways to draw a presenter in
Textual: render every component as a `Static` from Python (identical behaviour to the web, but every widget's look and
behaviour redone and the reference moved) or keep Textual's native widgets and let them report what they did. The
second keeps the Textual look byte-identical, which is the point of a reference. So: the adapter mounts native
widgets, forwards their messages as events (`OptionList.OptionHighlighted` → `Highlighted`), and the presenter stores
what they report. The kit's behaviours (`fights.present.behave`) are what the web host will run for the same keys,
and the parity tests drive both with the same keys. The cost is two implementations of an option list's keys for the
length of the migration, held equal by tests.

**Keys: a router in `fights.present.keys`, the same order as Textual.** The focused component's behaviour first
(an option list's arrows, a text field's printable keys), then the presenter's bindings, then the app's (`ctrl+q`
with priority, `?`). In Textual the native widgets and bindings already do this; the adapter maps each presenter
binding to a Textual binding whose action is "send this key to the presenter". The router is what the harness and
the web host use. Focus (`fights.present.focus`): the focusable components in view order, Tab / shift+Tab, panel keys
(`Panel` and `title_with_key()` move here from `ui/panels.py`, which re-exports them), Esc out of a text field.

**Layout as a Textual CSS subset on each component.** The start menu's layout is CSS today. Each kit component
carries a `style` dict restricted to the properties the spec lists; the adapter applies it as inline styles (or a
generated stylesheet keyed by id), so Textual lays it out exactly as now. `web-shell` adds a Python layout engine for
the same subset and checks it against Textual's regions; nothing here computes rectangles.

**Redraw by id.** After each event the adapter builds the view, compares it with the last one component by
component (by id and value) and updates only the widgets that changed (an option list's options are replaced only
when they changed, its highlight set otherwise). Mounting a different tree (a different screen) is a screen push,
never a remount inside a screen.

**`StartApp` becomes a `PresenterApp`**, keeping its constructor and `run()` returning a `Choice` or None, so
`fight.main()` and `menu()` don't change. The run helpers (`saved_runs()`, `run_label()`, the summaries) already are
functions and stay where they are; the presenters call them. The start menu's presenters go in
`src/fights/present/start/`. `app.ready` stays (set when the home is first drawn) for the TUI tests that remain.

**The Load screen splits**: its logic (the saves listed, Enter asks and loads, `d` asks and deletes a named save, the
refusal) becomes a presenter used by the start menu; the native `LoadScreen` stays for the world screen and the
places until `web-world`, built on the same helper functions so the two lists can't differ. The confirm dialog it
asks through (`SureScreen`) becomes a small kit-based presenter too.

**Tests.** `tests/present.py` (the harness) and `tests/test_presenters.py` (the kit, the parity of behaviours with
Textual, routing, focus, timers, the adapter). The start menu's tests move to the harness one for one (the count is
kept, their names kept where they make sense); a handful stay `tui_fight` to prove the adapter: the home draws, a key
reaches the presenter, a highlight follows, a push and a result. The `start-menu` and `start-resume` screenshots are
the look check: shot after the change and compared with the committed SVGs once their generated ids are normalised.

## Risks / Trade-offs

- [Two implementations of a widget's keys drift] → the parity tests drive both with the same keys for every
  behaviour the kit has; a new behaviour comes with its parity test.
- [The adapter's redraw fights a native widget's own state (a highlight set back while the user moves)] → the
  presenter is told every change by the widget's message before it redraws, and the adapter skips setting a value the
  widget already has.
- [Layout subset too small for later screens] → it grows with each wave, property by property, each with the web
  engine's check against Textual.
- [A screenshot differs by an invisible detail (a focus class, a scrollbar)] → fix the adapter, not the shot; the
  equality is the point.
- [The pattern is set by a simple screen and won't fit the fight screen] → `web-fight` may extend the framework; the
  context and the event list are designed to grow, and `docs/dev/presenters.md` records what each wave added.

## Migration Plan

None for data or players. In the code: the start menu moves in one change; every other screen keeps working natively
and moves in its wave.

## What changed in practice

- **web-spike's verdict** is a provisional go with the look's sign-off still pending; task 0.1 went on (as asked) and
  kept the spike's names: a presenter has `view()` and `handle(event)`, like its `Replay`.
- **Names.** The binding row is `keys.Binding` (Textual's fields plus `parse_key()`), since `Key` is the event. The
  view's root is a kit `Root` (it carries the screen's own style, `align: center middle` for the home and the
  dialogs). A `Focused(target)` event was added (a host reports a focus it moved itself: a click, Tab in Textual);
  `ctx.push(presenter, on_result)` takes a callback or a str token, answered as `Result(token, value)`.
- **The style subset grew** by `min-height`, `max-height` and `background` (the Load and question boxes), and every
  component carries `classes`: the app's `.pane` rule still draws a pane's border and its focus colour.
- **A pane holding one list and no id is drawn as that list** with the border and title, as the screens always drew
  them (`#menu` is both the list and the pane); any other pane is a container, a scroll pane when `scroll` (it takes
  the focus, as Textual's VerticalScroll does).
- **Up and down wrap**, as Textual's OptionList does (`find_next_enabled`); "no wrap" holds for the page keys. The
  requirement is equality with Textual, and the parity tests check it. A list built with options starts on its first
  enabled option and Textual reports that highlight after mount, so presenters set it in their constructor
  (`FighterPick` included: its card shows the first sheet, as it did).
- **The menu's data moved** to `fights.present.start.runs` (`saved_runs()`, `run_label()`, the summaries, `Choice`,
  the constants), re-exported from `fights.ui.fight.start`: a presenter may not import `fights.ui`, so they couldn't
  stay there. `save_row()` moved to `fights.present.saves`; the native Load screen imports it.
- **`fights.present` imports `fights.fight`** for `sheet_options()`, `sheet_card()`, `scenario_entries()`,
  `map_file()` and the folder options. The rule `test_layout.py` checks is the direct imports (Textual, `fights.ui`,
  `fights.web`, lazy and TYPE_CHECKING ones included); `fights.fight` still loads Textual, so a web process that
  imports a presenter pays for it until a later wave moves those helpers.
- **The adapter makes one screen class per presenter class** (`MenuScreen` for `Menu`): its CSS generated from the
  first view (rules by id, scoped to the class as a screen's CSS is), its bindings mapped to `present('<key>')`, a
  panel key kept as `focus_panel('id')` (the panel-key checks read that action), its `PANELS` and `HELP_GROUP`
  copied. Styles are read once per class; a later change of `display` is applied by the redraw.
- **The program.** `StartMenu` (a `Program`) holds the folders, settings, saved runs and note; each presenter gets it
  in its constructor. The setting picker makes the setting active itself (an error stays on its message line) and
  pops with its id; the home's callback records it and its setting line is read live from the active setting.
- **The keys screen**: `fights.present.presenter.KeysPresenter` for the harness and a host without its own;
  `StartApp` keeps the fight screen's `KeysScreen` (`keys_screen()`), so the look is unchanged.
- **The Load and question presenters** live in `fights.present.saves`, outside the manual's key reference: the native
  `LoadScreen` and `SureScreen` (still the world's) document the same keys there, and the reference is unchanged.
- **The harness has no layout**: a list's page is the size's rows less five (header, footer, message line, border)
  until `web-shell`'s layout engine; the home's "buttons centred under the title" check stays in a `tui_fight` test
  (`test_the_home_draws_as_before`).
- **The pictures.** The `start_menu` recipe started its cup unseeded, so `start-resume` changed on every run (the
  draw); it now uses the recipes' `SEED`, and `start-resume` was shot again on the code before the change (its own
  commit). After the change both shots are byte-identical once Textual's ids are normalised;
  `test_the_same_pictures` (in `test_shipped_data.py`, since the recipes read the shipped data, in a subprocess)
  checks it.
- **Tests.** `test_start_menu.py` keeps its 20 tests on the harness (the menu in the harness, what it starts in
  Textual, through `fight.main()`), plus `test_the_home_draws_as_before` and `test_nothing_to_resume`;
  `test_start_menu_settings.py` its 5 plus `test_a_screens_result`; `test_saves_screens.py`'s two start-menu tests
  plus `test_a_chronicles_saves_from_the_start_menu` (the file's marker moved onto each Textual test). The campaign's
  and world's start-menu tests and `test_panel_keys_fight.py`'s stay in Textual (`scripted_tui()`), proving the
  adapter with the presenter checks.
