## Context

Wave 4 of `next_features/10_web_v3_roadmap.md`, after `web-shell` and `web-mapview`. What exists:

- `src/fights/fight.py` (4,840 lines): `FightApp(App)` (its state set up in `_init_ai_state()`, `_init_view_state()`,
  `_init_turn_state()`; `compose()`: `Header`, `#main` with the sidebar `RosterPane` (#side, the `Roster` #status)
  and the right column `RightPane` (#right: `MapView` #map, `StripLog` #strip, #stripnote, #work with the
  `TurnPanel` #turn and #detailbox), the log `SelectableLog` #log, `Footer`), `KEY_GROUPS` (General, Turn, Panes,
  AI, Map, Fight) flattened into `BINDINGS`, `key_rows()` and `KeysScreen`; the modal screens `PlacementScreen`,
  `SpawnScreen`, `TargetScreen`, `EnvScreen`, `RosterScreen`, `SidesScreen`, `MapPickScreen`; `ScenarioApp` with
  `ScenarioPickScreen` and `SlotScreen` (`ScenarioPanes`: the map pane over a bottom pane); and the paths from the
  command line (`_main_fight()`, `run_scenario()`, `scenario_setup()` and their helpers) that build a `FightApp`.
- `src/fights/ui/fight/`: the areas the app builds in `__init__` and the tests reach as `app.<area>`:
  `TurnPanel` and `Selector` (`actions.py`, 665 lines), `AutoPlay` (`auto.py`: the AI's pick in a thread worker,
  `call_from_thread`, the delay's timer), `LogStrip`, `NarrationLog`, `StripLog`, `SelectableLog` (`log.py`),
  `Board` (`map.py`), `RosterPane`, `Roster`, `roster_text()` (`roster.py`), `Undo` (`undo.py`), `RightPane`
  (`panes.py`), `screen_layout()` (`layout.py`), `FIGHT_PANELS` (`keys.py`), the text helpers (`text.py`). They reach
  widgets with `query_one()` (a button's `disabled`, a list's `highlighted`, a static's `update()`).
- Four apps subclass `FightApp`: `MatchApp` (`tournament.py`), `StepApp` (`campaign.py`), and on it `PlaceApp`
  (`world.py`) and `PeaceApp` (`peace.py`, with `FightSaves`: the save keys `F5`, `F9`, `ctrl+s`, `ctrl+l`). They
  override hooks (`finish()`, `finish_scenario()`, `scenario_tick()`, `undo_refusal()`, `update_subtitle()`,
  `action_keep_going()`, `action_toggle_auto()`, `action_sides()`, ...) and add bindings. Their screens move in wave 5.
- Widgets the fight side uses, counted 2026-11-03 (fight.py and the fight areas, the tournament, campaign and world
  modules left out): `Static` 25, `Vertical` 9, `Horizontal` 9, `VerticalScroll` 6, `OptionList` 6, `Input` 5,
  `Selector` 3 (a focusable `Static` with `left` / `right` and click halves), `Select` 3 (the sides screen's
  lethality and attitude, the slot screen's sheet), `Header` and `Footer` 3 each, `MapView` 3, `Button` 2, `RichLog`
  2 (the log, a `SelectableLog`, and the strip, a `StripLog`), `Tick` 1 (the sides screen's AI box), `Label` 1; 8
  modal screens (the seven dialogs and `KeysScreen`) and 2 screens (the picker and the slots).
  `Checkbox` is only `Tick`; `DataTable` is imported and unused; no `ContentSwitcher`, `Collapsible`,
  `TabbedContent` or `TextArea`. The only widget tooltip is the map's (`web-mapview`); the bindings' `tooltip` is
  text for the keys screen.
- 415 `tui_fight` tests drive these screens (counted 2026-11-03 with `pytest --collect-only -m tui_fight`):
  `test_fight.py` 323, `test_fight_undo.py` 22, `test_panel_keys_fight.py` 13 of 16, `test_motion.py` 9,
  `test_callouts.py` 9, `test_levels.py` 9, `test_start_menu.py` 6 of 8, `test_summary.py` 5, `test_yield.py` 5,
  `test_creatures.py` 4, `test_fight_area.py` 4, `test_compel.py` 3, `test_size_screens.py` 2, `test_scramble.py` 1.
  By screen: the fight screen and its dialogs 375, the map picker 10 (`TestMapPicker`), placement 12
  (`TestPlacement`, `TestPlacementOnLevels`, `test_placing_the_cyclops`), the scenario picker and slot screen 14
  (`TestScenarioApp`, `test_the_scenario_picker`, `test_picking_and_filling_a_scenario`,
  `test_the_command_line_skips_it`), the free fight from the menu 4 (`test_going_on_with_a_fight`,
  `test_two_sheets_and_a_wolf`, `test_a_fight_then_the_menu`, `test_two_fights_in_a_row`). The other 171
  `tui_fight` tests (tournaments, campaigns, worlds, peace, the DM, saves, the start menu's own, `tests/tui.py`'s,
  `Tick`'s) are outside this wave.

## Goals / Non-Goals

**Goals:**

- One implementation of the fight screen and its screens, run by both front ends until the cut-over.
- The fight, the scenario picker, the slot screen and the free fight at parity in the browser (looks, tests on
  presenters, a browser smoke test, speed).
- Every kit component the fight side uses, so the later waves only move screens.

**Non-Goals:**

- The tournament's, campaign's and world's screens (bracket, match list, party picker, campaign app, world map,
  places, peace, trade, talk, journal, the DM): wave 5. Their fight apps keep working on the fight presenter here, in
  Textual only.
- The save keys on a fight (`FightSaves`: quick-save, quick-load, save as, the Load screen): they exist only in a
  chronicle's place, so they come with `web-world`, which plugs them into the fight presenter's hooks.
- Anything new on the fight screen; v3.x images, layers, portraits.

## Decisions

**Both front ends on one logic.** `FightApp` becomes a `PresenterApp` whose program runs `FightPresenter`, as
`StartApp` did for the start menu: the constructor's arguments, `run()`, `app.ready` and the attributes the tests and
the other modules read stay. The alternative (the Textual fight on its old code until the cut-over, a second
implementation for the web) would double every fight feature for four waves and leave the 415 tests proving only
the Textual one. So the tests move to the harness and the adapter becomes the reference's host; the manual's fight
shots, shot again, must equal the committed ones (ids normalised), as the start menu's did.

**The areas become controllers over the presenter, with the same names.** `FightPresenter` holds the state `FightApp`
holds (the three `_init_*` groups, field for field) and builds the same areas: `board` (`Board`, now with a
`MapState`), `actions` (the turn panel's logic: the selection, `check()`, the lists, the details), `roster`,
`log_strip` (with `undo`), `autoplay`. They live in `fights.present.fight` (`board.py`, `turn.py`, `roster.py`,
`log.py`, `auto.py`, `undo.py`, `text.py`, `layout.py`, `keys.py`) and keep their method names, so a test's
`app.board.follow_actor()` becomes `fp.board.follow_actor()`. Where an area touched a widget it now sets the state the
view reads: `#act` and `#dry` disabled while the AI thinks are `self.acting_allowed`; the action list's highlight is
`self.highlighted["actions"]`; a `Static.update()` is a field the view shows. `ui/fight/*.py` and `fights.fight`
re-export every name another module imports (`F.KeysScreen`, `F.binding_rows`, `F.SlotScreen`, `F.SidesScreen`,
`F.load_settings`, `F.scenario_setup`, ... as counted by a grep of `F\.` in `src/`), and a test lists them.

**The view keeps the widget ids and `screen_layout()`'s sizes.** The view is the tree `compose()` builds, with the
same ids (`side`, `status`, `right`, `map`, `strip`, `stripnote`, `work`, `turn`, `targets`, `actions`, `pool`,
`compel`, `controls`, `act`, `dry`, `detailbox`, `detail`, `log`) and the CSS of `FightApp.CSS` as each component's
style. The sizes `fit_map()` and `fit_log()` set from `screen_layout()` are explicit sizes in the view (as the replay
viewer does), recomputed on `Resized`; `M`'s `-expanded` class is `display: none` on the sidebar, the work row and
the log. The map pane is a `Pane` holding a `Map` (wave 3) drawn by `Board.refresh_map()`'s arithmetic. Keeping the
ids keeps the panel keys (`FIGHT_PANELS`), the subclasses' `query_one("#log")` and the parity tests' pairing.

**The subclass apps keep their code through hooks.** `MatchApp`, `StepApp`, `PlaceApp` and `PeaceApp` override
`FightApp` methods and read and write its attributes (`self.over`, `self.chars`, `self.board`). Moving their bodies
now would pull wave 5 into this one (`PeaceApp` alone has 52 methods). Instead: `FightPresenter.HOOKS` names the
methods a host may override (`finish`, `finish_scenario`, `scenario_tick`, `undo_refusal`, `update_subtitle`,
`after_turn`, the subclasses' `action_*`, ...), and the presenter calls a hook on its owner when the owner's class
overrides it; `FightApp` forwards the presenter's state and areas as its attributes (reads and writes, the names
listed in `FIGHT_STATE`), and an owner's extra `BINDINGS` and `HELP_GROUP` join the presenter's. A hook that reached
a widget reaches the adapter's widget of the same id (`FightSaves.save_say()` writes to `#log`, which the adapter
draws as a `RichLog`). Their tests (48 tournament, 11 campaign, 9 world, 20 peace, 13 saves, ...) are the gate, run as
they are. Wave 5 turns each into a presenter subclass and drops the forwarding.

**The modal screens and the scenario screens are presenters, one each.** `MapPick`, `Placement`, `RosterDialog`,
`Sides`, `Spawn`, `TargetPick`, `SceneTags` (`fights.present.fight.screens`), `ScenarioPick` and `Slots`
(`fights.present.scenario`), each with the screen's `BINDINGS`, `HELP_GROUP`, `PANELS`, CSS and messages. The
picker's and the slot screen's `ScenarioPanes.fit()` (a left column 2/7 of the width within `LEFT_W`, the bottom pane
sized by `bottom_rows()`, the map in what is left) becomes arithmetic in the view from the size, with no
`call_after_refresh()` round. `ScenarioApp` becomes a `PresenterApp` (constructor and `run()` unchanged); a native
app (`CampaignApp`) pushes `screen_for(Slots(...))`. The keys screen is `KeysPresenter` with `key_rows()`'s groups
built from the presenter's bindings and `MAP_BINDINGS`.

**Four new components; Label is a Static.** What the fight side uses that the kit lacks:

- `Select(id, options, value, prompt, allow_blank, compact)`: closed, one line showing the value or the prompt with
  `▼`; `enter`, `space` or a click opens its overlay (an option list under it, drawn over the screen, as
  `SelectOverlay`), where the list's keys move, `enter` or a click picks (`Changed` with the value) and `escape`
  closes. A slot's select emptied by its presenter (a name already in the scene) shows the prompt again.
- `Checkbox(id, label, value, compact)`: drawn as `Tick` draws it (`[x]` / `[ ]` and the label); `enter`, `space` or a
  click toggles it (`Changed`).
- `Log(id, lines, wrap, max_lines, follow, selectable)`: the lines are Rich `Text`, appended by the presenter
  (`log.write(text)` on a `LogBuffer` it owns, so a view never copies the whole log); wrapped as `RichLog` wraps a
  line when it is written (the parity test decides the width rule); `max_lines` drops the oldest; following keeps
  the last line in view only while scrolled to the bottom (the strip's "↓ N new" is the presenter's); `selectable`:
  a mouse press and drag select text (drawn with `screen--selection`'s background, the text keeping its colour, as
  `SelectableLog` does) and a click doesn't take the focus.
- `Selector(id, title, key, items, index)`: the one-line choice, drawn as `Selector.show()` draws it, focusable,
  `left` / `right` stepping round (`Changed`), a click on the left or right half stepping back or on.

`Label` (one, the sides screen's name) is a `Static` with its width: Textual's `Label` is a `Static` whose
`DEFAULT_CSS` sets `width: auto`, which the given `width: 28` overrides. Every new component gets its behaviour
parity test (Textual's widget and `behave` driven by the same keys and clicks, compared after each) and its adapter
widget: Textual's `Select`, `Tick`, and in `src/fights/ui/widgets.py` the `Selector` and a `RichLog` subclass for
`Log` (the `SelectableLog` and `StripLog` code moved there). A focus style (`focus_style`, the same style subset,
applied as `#id:focus`) covers `Selector:focus`, `#strip:focus` and the panes' `:focus` borders. `STYLE_KEYS` gains
what `FightApp.CSS` and the screens' CSS use and the kit lacks: `scrollbar-size-vertical`, `scrollbar-gutter`,
`text-wrap`, `text-overflow`, `content-align`, `border-top`; the layout engine and the renderer learn them, the
theme's `$boost`, `$text-muted` and alpha forms (`$primary 40%`) included.

**The AI's worker and auto-play go through the context.** `AutoPlay.think()` runs the pick as `ctx.run_worker(job,
"ai")` on copies of the sheets and the ground (as now), and `thought()` is the presenter's `WorkerDone` for "ai": it
drops a result whose (fighter id, turn number) is no longer the auto actor's, or that lands while paused, as
`thought()` does today. The delay is `ctx.set_timer(max(delay, MIN_DELAY), "auto")`, cancelled by name on a pause,
an undo, a roster change or quit; `think_again` and `think_then` keep their meaning. Act, Dry run, undo, the roster
and adding an object say "The AI is still thinking" while the worker runs. In Textual the adapter runs the worker as a
thread worker of the screen and the timer through `set_timer` (so `ManualTimers` holds it); on the web host the worker
runs on the session's thread pool and the timer on its loop; in the harness both wait for the test
(`run_workers()`, `advance()`), so "the screen stays responsive while the pick computes" is a key handled while the
worker is pending. A turn's motion is the map's `play()` and `MotionDone` (wave 3) calls `after_turn()`.

**Copying goes through the context.** `s` (the summary, with positions under `P`) and ctrl+c (the log's selected
text) call `ctx.copy(text)`. The adapter calls `app.copy_to_clipboard()`; the web host sends `copy` (protocol 1.2)
and the client writes it with `navigator.clipboard.writeText()`, falling back to a hidden text area and
`document.execCommand("copy")` where the clipboard API is missing (a `--lan` page over plain http is not a secure
context). The log's selection is the host's (the `Log` component's), so ctrl+c copies the same text in both.

**Notifications keep their timeouts.** `ctx.notify(text, severity, timeout=None)`: the end of a fight (10 s), a
wave's message (8 s) and the scenario's outcome (10 s) keep theirs; the default is Textual's.

**The setup leaves `fight.py`.** `_main_fight()`, `run_scenario()`, `_main_scenario()`, `main_picker()` and their
helpers (`_main_map()`, `_main_sheets()`, `_main_chars()`, `_main_pairs()`, `_main_zones()`, `_main_place()`,
`_open_main_fight()`, `scenario_setup()`, `scenario_attitudes()`, `load_settings()`, `misfits()`, `zone_problem()`,
`map_preview()`, `scenario_map()`, `scenario_briefing()`, ...) split into building a `FightSetup` (the keyword
arguments `FightApp` takes, Textual-free, in `fights.present.fight.setup`) and running it (`FightApp(**setup).run()`
in `fight.py`). Errors still go through `p.error()`, which the menu's `errors_raised()` turns into its note. The parser
and `main()` stay in `fight.py`.

**The web plays a loop, Textual keeps its loop.** In the terminal `menu()` runs one app after another and stays as it
is. In the browser one tab runs one program: `PlayLoop` (`fights.present.loop`) starts on the start menu; when the
menu exits with a `Choice`, `Program.next(value)` gives the presenter that follows (the fighter picker's choice:
the fight's setup, its map picker and placement, then the fight; New scenario: the picker; a fight folder's Resume:
the fight), and when that ends (ctrl+q, or an error noted) the menu comes back with its resume list read again and the
note on its message line. A choice not in this wave (a tournament, a campaign, a world, a chronicle, a tournament's or
campaign's folder) keeps web-shell's "isn't in the web version yet" notification. `fight --web` with sheets,
`--creature`, `--resume` of a fight folder or `--scenario` runs that target as the program's first screen and ends
the program when it ends, as `fight` does from the command line; with `--tournament`, `--campaign`, `--world`, `--dm`
or a folder of one it prints the not-here-yet line and exits with status 1.

**The tests move to the harness, one for one.** A fixture builds a `FightPresenter` in the harness at 160×45 from the
same arguments `make_app()` passes today; the areas keep their names, so most tests port mechanically (`app` to the
presenter, `await press(pilot, ...)` to `h.press(...)`, `until()` to `run_workers()` and `advance()`; a script in
`.scratch/` does the bulk and the rest is by hand). A test that proves the adapter's drawing stays `tui_fight`, one
per thing only Textual can show: the log's mouse selection and ctrl+c (`test_ctrl_c_copies_and_ctrl_q_quits`), the
footer (`test_footer_headless`), the selector's click halves, a click on the roster and the map
(`test_a_click_on_the_roster_or_the_map_targets`), the strip's following (`TestStrip::test_following`), the sides
screen's selects and ticks (`TestAI::test_sides_screen`), a resize (`TestLayout::test_a_resize`), a click finishing
the motion (`test_motion`'s `test_a_click_finishes_it`), the keys screen
(`test_keys_screen_opens_closes_and_changes_nothing`), the panel-key check (`test_the_fight_screen_has_no_problem`),
the map picker's preview (`test_preview_in_the_screen_fits_the_pane`), placement by cursor
(`test_by_cursor_and_undo`), the slot screen's open select (`test_enter_picks_in_an_open_list`), the scenario
picker's panel keys (`test_the_scenario_picker`) and the menu loop (`test_a_fight_then_the_menu`): 15. The counts
before and after are written per screen in `docs/dev/testing.md` and the roadmap's parity table.

**Cell parity as for the start menu.** `tests/test_fight_parity.py` runs each screen under the adapter and through
the layout engine and renderer and compares every rectangle and every cell: the fight screen of the fixture duo on
`alley.json` at 160×45, 120×40 and 100×30, the expanded map with its strip, a narrow terminal with the map hidden,
the log with a selection, a toast; the map picker, placement, the roster dialog, the sides screen with a select open,
the add-object screen, the target list filtered, the scene tags, the keys screen; the scenario picker and the slot
screen. The side-by-side page adds the browser's shots of the manual's thirteen fight recipes (`scenario-picker`,
`slot-screen`, `map-picker`, `placement`, `fight`, `move-preview`, `then-preview`, `ai-suggestion`, `big-map`,
`overview`, `levels`, `threat-overlay`, `keys`) for the user's eye.

**The keys in the browser.** The fight's bindings pass web-shell's audit with no second key: none is on a key the
browser keeps. `ctrl+z` (undo), `ctrl+c` (copy the log's selection) and the roster dialog's `ctrl+r` are guarded:
the client stops the browser's own action and forwards them. The keys screen in the browser has no "Command palette"
row (the browser has no palette; `ctrl+p` is guarded and does nothing), the one accepted difference from Textual's,
left out of the keys screen's parity comparison and noted on the side-by-side page.

## Risks / Trade-offs

- [Moving 4,840 lines and 415 tests at once is the biggest wave] → the tasks are ordered so each section leaves the
  suite green: the components first, then the areas as controllers (the Textual app still native), then the
  presenter under the adapter, then the web; the change can be cut in two at that point (see the open questions).
- [Forwarding attributes from `FightApp` to the presenter for the subclass apps is a seam that can hide a write that
  lands on the app instead of the presenter] → the names are listed (`FIGHT_STATE`), a write of an unlisted name on a
  `FightApp` raises in tests, and the subclasses' tests run unchanged; wave 5 removes the seam.
- [A `RichLog` wraps at write time, so a resized log keeps its old wrapping] → the `Log` component follows what
  `RichLog` does, whatever it is, and the parity test pins it at a resize.
- [The AI's worker on the web host runs on a thread while the session's loop handles keys] → the worker only reads
  copies (as today), its result is posted to the session's loop and applied there; nothing else touches the session
  off the loop.
- [The clipboard on a LAN page] → the fallback; a copy that fails says "Copy failed: the browser refused the
  clipboard" as a warning toast.
- [Speed: a fight's view is big (the roster, the log, the details) and Python draws every cell] → the log's lines
  are appended, not copied; regions unchanged since the last draw are not redrawn; `bench_ui.py --fight` measures
  key to paint against the one-frame budget, and an act and an undo against Textual's (158.6 / 224.2 ms for an undo,
  wave 0).

## Migration Plan

None for data: fight folders, settings and states open in either front end, both driving the same `Session`. The
Textual fight stays the default (`uv run fight`); `--web` opts in until the cut-over.

## What changed in practice

Part 1 (the components, the clipboard, the Textual-free helpers; the fight presenter is part 2):

- **`Select`, `Checkbox`, tooltips, the notification's timeout and worker progress** came with `web-editor-records`
  part 1 and are reused; this change adds `Selector`, `Log` (with `LogBuffer`), `focus_style`, the style keys and
  `ctx.copy()`. The adapter's drawing of `Select` and `Checkbox` is `web-editor-records` part 2's.
- **`Selector` is a `Static`.** Its text is drawn from its items (`kit.selector_text()`, the old `Selector.show()`), so
  the layout engine, the renderer and the web host treat it as a text (with `text-wrap: nowrap` and
  `text-overflow: ellipsis`, which the renderer now honours); its default style and focus style are the fight's CSS.
  A click's half is the click's option (`kit.LEFT_HALF` / `kit.RIGHT_HALF`).
- **A log wraps at the width it is drawn at**, not the width it was written at: `LogBuffer.wrapped()` keeps the wrapped
  lines for one width and appends the new texts' (RichLog's width rule: a text is rendered at its longest line cut to
  the content width, never under `min_width`). A resize wraps the kept texts again, where RichLog keeps the old
  wrapping; the fight's log is written full width either way, and the resize's parity test (part 2) pins the rule.
- **The log's scroll and selection are the host's**, as a list's offset is (`ScreenState.scroll`, `logs`,
  `selections`); the presenter hears the selected text as `TextSelected` (Textual's own `TextSelected` in the
  adapter). Textual's copy of a multi-line selection carries the lines' padding to their render width; the kit's
  carries the text only.
- **The copy failure** is said on the client's status line, not as a toast: the toasts are the server's, and protocol
  1.2 adds no client message for it.
- **The moved modules** (`ui/fight/text.py`, `layout.py`, `keys.py`, and `roster.py`'s drawing) re-export by copying
  the new module's namespace, as `ui/mapview.py` does; `LEGEND_LINES` moved to `fights.present.fight.layout` (the
  layout reads it). The setup functions that read `fights.fight`'s patched constants (`DELAY`, `FIGHTERS_PATH`,
  `LOG_DIR`: `_default_settings()`, `run_scenario()`, `_main_fight()`, `apply_setting()`) stay in `fight.py` until
  `FightSetup` (part 2) takes them.

Part 2 (the setup, the areas, the fight's logic shared, the fight presenter on the web host):

- **FightApp is not a PresenterApp: it and the presenter share FightLogic.** The fight's logic moved out of `FightApp`
  into `FightLogic` (`fights.present.fight.logic`), which `FightApp` (with Textual's `App`, its own widgets and CSS)
  and `FightPresenter` (with `Presenter`, drawn by the kit) both are. What the logic touches on a screen is named on
  `FightLogic` as the host's side (`part(id)`, `apply_layout()`, `later()`, `in_worker()`, `copy_text()`, the dialogs'
  `open_*()`). One logic, run by both front ends, as the design intends; but the Textual fight keeps its own widgets
  instead of the adapter's. Why: the 415 `tui_fight` tests and the four subclass apps run on it unchanged (a subclass
  overrides `FightLogic`'s methods as it did `FightApp`'s, so `HOOKS` and the `FIGHT_STATE` forwarding aren't
  needed), and the parity test holds the presenter's cells to the real fight screen rather than to an adapter's
  copy of it. The cost: the tests aren't on the harness yet (section 4), and the dialogs are still FightApp's
  `ModalScreen`s; the presenter says "<what> isn't in the web version yet" for them (placement places everyone
  automatically, the map picker leaves the fight on the map given, else the arena).
- **The areas draw to parts.** `TurnPanel`, `Board`, `AutoPlay`, `LogStrip`, `Undo` and `RosterPanel` are
  Textual-free (`fights.present.fight`); where they reached a widget they now reach `fight.part(id)`, which is the
  widget in Textual and a stand-in of `fights.present.fight.parts` on the presenter, with the widget's interface
  (a selector's `set_items()`, the list's `set_options()` and `highlighted`, a static's `update()`, a MapView's over
  the presenter's MapState). The widgets stay in `ui/fight/` (`TurnBox`, `ActionList`, `RosterPane`, `StripLog`).
  `KEY_GROUPS` are kit Bindings (`fights.present.fight.keys`); `fights.fight.KEY_GROUPS` is the same as Textual's.
- **The catalog of maps is `map_catalog`** on `FightLogic` (`FightApp.maps` reads it): a presenter's `maps` are its
  MapStates.
- **The view keeps the ids** but wraps the map and the log in panes for their borders (`mappane`, `logpane`,
  `strippane`): a kit Map or Log carries no border title. The map's text is cut into its cells (a kit Map, its
  padding as the offset) and the legend and off-screen lines under them (`mapfoot`), so the canvas holds cells only.
- **Parity found three renderer gaps**, fixed there: an option list's line cut short gets its ellipsis
  (`text-overflow`, or the label's own overflow); a focused map's own bindings come first in the footer; a border
  title is Textual markup (`Action (a)  [cost]` shows without `[cost]`, as FightApp's does). A headless Textual
  measures a log line against an 80-column console, so a long line wraps there at 80 where the kit wraps at the
  log's width: the parity test leaves the dry run's long line out.
- **ctrl+q is the fight's own `close_fight`** (the log closed, the round written to narration.txt), not the hosts'
  `quit`, which would end the program without closing the fight.
- **`fight --web` with a fight** builds the setup once from the command line (errors before anything is served); each
  further tab gets a new setup (a fight folder of its own). A scenario with slots left needs the slot screen and is
  refused as not here yet. The start menu's New fight and Resume still say not here yet (the play loop, 6.1, is
  part 3).
- **Speed**: the web host's share of a key on the fight (18 ms median for a list move) is under the map's (30 ms),
  so region caching waits; routing a key now builds one view, not three (`focused_component()` from the parts).


Part 3 (FightApp on the presenter, as the design intends; the user chose to finish it):

- **FightApp is a PresenterApp over FightPresenter.** One screen, `FightScreen`, draws the presenter through the
  Textual adapter (its CSS made from the presenter's first view, per app, as a screen class is; `AUTO_FOCUS` the log,
  as FightApp's first focus was). The app keeps the fight's Textual bindings (`KEY_GROUPS`) rather than the screen
  taking the presenter's: `PeaceApp` picks between two `F` and two `T` bindings with `check_action()`, the subclass
  apps add priority bindings, and the keys screen reads `app.BINDINGS`; so the screen has no bindings and the app's
  actions are forwarded to the presenter. The dialogs stay `ModalScreen`s in Textual for now, pushed by FightApp's
  `open_*()` (hooks); their presenters are the next step (3.2).
- **`HOOKS` and `FIGHT_STATE` are computed, not listed.** `FIGHT_STATE` is every `FightLogic` method and property
  (plus a few of the presenter's): FightApp gets a forwarder for each, which calls the presenter's own and draws the
  screen. The hooks are the methods an app's class defines over those names (`fight_hooks()`: FightApp's dialogs, a
  subclass app's overrides, a test's patch of `FightApp.log_line`), handed to the presenter when it is built (so
  `setup_fight()` already calls them); an override's `super()` is the forwarder. Any other name the presenter holds is
  forwarded by `__getattr__` and `__setattr__`; a name it hasn't stays on the app, which is where a test's own
  attributes land. An unlisted write isn't refused (the design's "raises in tests"): with every presenter name
  forwarded there is no list to check against; the one clash found (a test's `app.timers`) was the presenter's
  internal name, now `pending_timers`.
- **Drawn after outside calls.** A call from outside the screen's events (a test's `app.action_act()`, a native
  dialog's `self.app.join()`) draws the screen at once; a read of an area (`app.actions.set_target(...)`) draws it
  once the handler is done; a dialog's result draws it after its callback. Inside an event the screen draws at its
  end, as any presenter's.
- **The adapter learned what the fight needs**, generally: a component's style keys that changed since the first
  view go on the widget inline (the sizes `screen_layout()` gives, the big map's `display: none`, a row turned
  column); a list's highlight queued before the list moved on is dropped, and a highlight is set back on the widget
  only when the view moved it (the old TurnBox's rule); the focus is pushed to a widget only when the presenter
  moved it (a widget focused from outside is on its way to the presenter); a `MapView` over a presenter's state keeps
  the presenter's own drawing of it (`redraw`) and takes `c` / `[` / `]`'s cells from the state.
- **The panes changed the tests' geometry, not the screen's**: the map's, the log's and the strip's borders are
  their panes' (`#mappane`, `#logpane`, `#strippane`), so the tests that measured, clicked or read titles "inside the
  border" go through the pane, and the map's state and text are `app.part("map")` (with `render()`). The parity
  tests and the thirteen fight shots are the proof the screen didn't change: shot with this branch and with
  origin/main's code, every cell and its style are equal (the committed SVGs already differed from main's own output
  for most of them before this change).

Part 4 (the remaining dialogs and the scenario screens as presenters, the tests on the harness, the play loop):

- **Every fight dialog is a presenter** (`fights.present.fight.screens`: `MapPick`, `Placement`, `Sides`, with
  `RosterDialog`, `Spawn`, `TargetPick`, `SceneTags`), pushed by FightPresenter through its context and drawn by
  FightApp through the adapter (`FightApp.push_dialog()`): the native `PlacementScreen`, `MapPickScreen`,
  `SidesScreen` and `RosterScreen` are gone, their names now the adapter's screen classes (`FightDialog`, one class per
  dialog shown, since a view's ids follow the fight: a row per fighter on the sides screen). A dialog's events draw
  the fight below at once (`FightDialog.deliver()`); placement's map is a `kit.Map` over its own `MapState` (`z` its
  zone through `MapState.on_z`), its legend under it, in a `pane`-class pane lit while the map has the focus. A
  dialog with a fight answers `?` itself (`FightDialog.action_keys()`: its keys first, then the fight's groups), since
  the fight's priority `?` is the fight presenter's and the top presenter routes the keys; in Textual FightApp's own
  `?` still answers first. The match's and the step's sides screens are the `Sides` presenter with the locked sides
  (`locked`, `locked_note`, `on_ai`): their screens' widgets carry the fighters' ids as names, as the native ones did.
- **`KeysScreen` is `KeysPresenter` drawn** (a `PresenterModal` whose stylesheet covers 40 groups); every app that
  pushes `F.KeysScreen(groups)` (the start menu, the tournament, the campaign, the world, peace, saves) gets it.
- **ScenarioApp is a PresenterApp over `ScenarioProgram`** (`fights.present.scenario`: `ScenarioPick`, `Slots`). The
  panes' arithmetic (`ScenarioPanes.fit()`'s) is the view's, from the screen's size; the map pane is a titled pane
  holding a text (it never takes the focus). The slot screen's Enter ends the program with (scenario path, sheets),
  as the native one ended its app (a campaign's and a world's too), not a pop back to the picker. `F.SlotScreen(sc,
  options, given, back=)` still builds the screen a native app pushes: a `ViewScreen`, whose class is made per
  presenter from its first view (a slot each), so not `screen_for()`, whose class is per presenter class; the
  adapter's `screen_class()` now keys its cache by the stylesheet too, and `PresenterApp.screen_of()` lets an app
  draw some presenters with its own classes (ScenarioApp: `ScenarioPickScreen`, `SlotScreen`). In Textual Enter in a
  slot's open list is the list's (`SlotScreen.action_present()` steps aside: Textual's overlay holds its highlight),
  where on the hosts that keep the overlay's highlight `Slots.action_start()` picks in the open list itself.
- **The tests moved through a compatibility layer, not one by one.** `tests/fight_harness.py` gives the old tests'
  shape on the harness: `RecordingFight` (FightPresenter from FightApp's arguments, with `logged` and `notes`, and
  `run_test()` yielding a `HarnessPilot`), `press()` / `settled()` / `until()` / `start()` / `click()` taking either
  pilot (Textual's: tests/tui.py's), `query_one("#id")` giving a `View` of the part or the component drawn under that
  id with the widget's interface (a list's `highlighted = i` reported as the list reports it; a static's `render()`; a
  map's MapState; the layout's `region`, `size`, `display`), `app.screen` the presenter on top, `ManualTimers` on the
  harness's clock. So most test bodies didn't change; `.scratch/web-fight/port.py` did the mechanical part (imports,
  markers, the screens' classes to their presenters). On the harness a motion's frames fall due one by one, as in
  FightApp (`whole_motion` off); `until()` runs the workers, then the clock a timer at a time, so a test that waited
  real time (the AI's motion and delay) reads the harness's clock. The AI-worker tests no longer sleep (the flaky
  `TestAutoplay::test_a_result_that_lands_after_a_pause_is_dropped` is one: on the harness the worker runs when the
  test says). Counts in `docs/dev/testing.md`.
- **The play loop is a Program that goes on**: `Program.next(value)` (None by default: the end) is asked by the web
  host and the harness whenever the screens end (a presenter's `ctx.exit()`, the app-level `quit`); `PlayLoop`
  (`fights.present.loop`) answers the menu's choice's first screen, the scenario's fight after its slots, the menu
  again after a fight (its app-level keys follow where it is: a fight has none, its own ctrl+q closes it). The start
  menu's `refuse` hook says what the host can't play (the tournaments, campaigns, worlds and their folders keep
  web-shell's notification); `choice_args()` and `errors_raised()` moved from `ui/fight/start.py` (re-exported).
  `fight --web --scenario` with slots to fill serves `ScenarioFight` (the slot screen, then the fight).
- **What parity found, fixed generically and small** (the other implementer's modules): the layout engine measured an
  option list's auto height at its width less two (its options wrap at the full content width), a Static's
  `content-align` was vertical only, a pane's `focus_style` is its `:focus-within` (the log's tint), the kit takes
  `background-tint`. The fight's `OptionList:focus` rule (FIGHT_CSS) no longer borders a compact select's open list
  (`SelectOverlay:focus { border: none }`): the renderer draws it as Textual draws a compact one, and no shot shows
  it. The fight presenter's first focus is the log (FightApp's `AUTO_FOCUS`), behind a map picker or placement.
