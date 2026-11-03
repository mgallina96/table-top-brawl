## 0. Before starting

- [x] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md`, `docs/dev/testing.md`,
  `src/fights/present/`, `src/fights/ui/presenter_host.py`, `src/fights/web/host.py`, `tests/present.py` and what
  `web-shell` and `web-mapview` shipped (`fights.present.layout`, `fights.present.render`, `fights.present.map`,
  `MapState`, the `Map` component); match this change's names to them
- [x] 0.2 (parts 2 to 4: the bindings, messages and subclass apps' names read as each piece moved; FIGHT_STATE and the hooks computed (part 3), so no hand list) Read `src/fights/fight.py` and `src/fights/ui/fight/` (`actions.py`, `auto.py`, `log.py`, `map.py`,
  `panes.py`, `roster.py`, `undo.py`, `layout.py`, `keys.py`, `text.py`) and the fight-app parts of `campaign.py`,
  `tournament.py`, `world.py`, `peace.py` and `saves.py`; list every binding, message, toast and result of the fight's
  screens and every attribute and method the four subclass apps read, write or override (`FIGHT_STATE`, `HOOKS`)
- [x] 0.3 Count the `tui_fight` tests per screen (`uv run pytest --collect-only -q -m tui_fight`) and check them
  against the design's counts (375, 10, 12, 14, 4); record them in `docs/dev/testing.md`

## 1. The new components

- [x] 1.1 `fights.present.kit`: `Select`, `Checkbox`, `Log` (with `LogBuffer`), `Selector`; the focus style;
  `STYLE_KEYS` gains `content-align`, `border-top`, `text-wrap`, `text-overflow`, `scrollbar-size-vertical`,
  `scrollbar-gutter`; the events they report
- [x] 1.2 `fights.present.behave`: the select's open, move, pick and close; the checkbox's toggle; the log's scroll,
  following and mouse selection; the selector's steps and click halves
- [x] 1.3 The context: `notify(..., timeout)`, `copy(text)`; the adapter, the web host and the harness provide them
- [x] 1.4 (part 3: `Select` and `Tick` drawn by `web-editor-records` parts 2 and 3, reused) (part 1: the adapter draws `Selector` and `Log` with `ui/widgets.py`'s widgets and applies the focus styles; `Select` and `Tick` in the adapter come with `web-editor-records` part 2) The adapter draws them (`Select`, `Tick`, and in `src/fights/ui/widgets.py` the `Selector` and the
  `RichLog` subclass for `Log`, with `SelectableLog`'s and `StripLog`'s code moved there and re-exported); applies the
  focus styles
- [x] 1.5 (part 3: the select's closed line and overlay and the checkbox came with `web-editor-records` parts 2 and 3, reused) (part 1: the style keys, the theme's forms, the log with its selection, the selector, the focus styles; the select's closed line and overlay with `web-editor-records` part 2) `fights.present.layout` and `fights.present.render`: the new style keys, the theme's `$boost`,
  `$text-muted` and alpha forms, the select (closed and its overlay), the checkbox, the log (wrapping, the selection's
  background), the selector, the focus styles
- [x] 1.6 The harness: typing, a log's lines and selection, a select opened and picked, the clipboard, notifications
  with their timeouts, workers held until let run
- [x] 1.7 (part 3: the turn panel's components and a toast that stays longer in `tests/test_web_fight.py`) (part 1: picking a lethality, the selector's halves, a log scrolled up, a copy in the harness and on the web host, in `tests/test_kit_fight.py`; the turn panel's components and a toast that stays longer need the fight presenter) Tests, one per scenario: the turn panel's components, a toast that stays longer, a copy in the harness,
  picking a lethality, the selector's halves, a log scrolled up holds its place (the parity tests in
  `tests/test_presenters.py`, `tui_fight` where they drive Textual)

## 2. The fight's logic out of Textual

- [x] 2.1 (part 2: FightSetup, fight_setup(), scenario_fight_setup(), scenario_file(), picker_entries(), web_setup()) (part 1: the helpers moved and re-exported; `FightSetup` and the split of `_main_fight()`, `run_scenario()`, `_main_scenario()`, `main_picker()` left) The setup: `fights.present.fight.setup` (`FightSetup` and the command line's paths: `_main_fight()`,
  `run_scenario()`, `_main_scenario()`, `main_picker()`, their helpers, `scenario_setup()`, `load_settings()`,
  `misfits()`, ...) and `fights.present.scenario` (`scenario_map()`, `scenario_briefing()`, `bottom_rows()`, ...);
  `fight.py` builds a setup and runs `FightApp(**setup)`; everything re-exported from `fights.fight`
- [x] 2.2 (part 1: `text.py`, `layout.py`, `keys.py` and the roster's drawing moved; `board`, `turn`, `log`, `auto`, `undo` left, with the presenter) (part 2: turn, board, auto, log, undo and RosterPanel draw to the fight's parts; KEY_GROUPS kit Bindings) The areas as Textual-free controllers in `fights.present.fight` (`board.py`, `turn.py`, `roster.py`,
  `log.py`, `auto.py`, `undo.py`, `text.py`, `layout.py`, `keys.py` with `KEY_GROUPS` and `FIGHT_PANELS` as
  `keys.Binding` rows), with the same names and methods; `ui/fight/*.py` re-export them
- [x] 2.3 `tests/test_layout.py`: `fights.present.fight`, `fights.present.scenario` and `fights.present.loop` under the
  presenters' import rule; `fights.web` imports nothing of `fights.ui` (the replay viewer reads `screen_layout()`,
  `roster_text()`, the panels and `SUMMARY_STYLE` from `fights.present.fight`); `tests/select.py` taught the new paths
- [x] 2.4 Tests, one per scenario: the old names still work (a test listing every `F.` name `src/` imports)

## 3. The fight on presenters, in Textual

- [x] 3.1 (part 4: the dialogs pushed through the context too) (part 2: FightPresenter in fights.present.fight.screen over FightLogic: the view, the parts, BINDINGS, PANELS, the worker `ai`, the timer `auto`, the motion through MotionDone, `s` and ctrl+c through copy(); the dialogs wait for 3.2) `FightPresenter` (`fights.present.fight.screen`): the state of `FightApp`'s `_init_*` groups, the areas, the
  view with the widget ids and `screen_layout()`'s sizes, the expanded map, the hidden map, `BINDINGS` from
  `KEY_GROUPS`, `PANELS`, every action; the AI's worker (`"ai"`) and the delay's timer (`"auto"`) through the context;
  the motion through the map's `play()` and `MotionDone`; `s` and ctrl+c through `copy()`
- [x] 3.2 (part 4: `MapPick`, `Placement`, `Sides` and `RosterDialog` drawn in FightApp by `push_dialog()`; `F.KeysScreen` is `KeysPresenter` drawn) (part 3: `TargetPick`, `SceneTags`, `Spawn` drawn by the adapter in FightApp and pushed by the presenter on the web, with parity; `RosterDialog` on the web and in the harness, FightApp keeps its RosterScreen; `MapPick`, `Placement`, `Sides` (its compact `Select` and `Checkbox` aren't in the kit yet) and the keys screen left) The dialogs' presenters (`fights.present.fight.screens`): `MapPick`, `Placement`, `RosterDialog`, `Sides`,
  `Spawn`, `TargetPick`, `SceneTags`; the keys screen through `KeysPresenter` with `key_rows()`'s groups
- [x] 3.3 (part 4: `ScenarioProgram`; `F.SlotScreen(...)` (a ViewScreen) is what a campaign or a world pushes, `screen_for()` can't: its class is per presenter class) `ScenarioPick` and `Slots` (`fights.present.scenario`), the panes' arithmetic in the view; `ScenarioApp` a
  `PresenterApp` with its constructor and `run()`; `CampaignApp` pushes `screen_for(Slots(...))`
- [x] 3.4 (part 3: FightApp a PresenterApp over FightPresenter through the adapter; FIGHT_STATE and the hooks computed, see design.md; the dialogs still ModalScreens) (part 2: replaced by FightLogic shared by FightApp and FightPresenter, see design.md; HOOKS and FIGHT_STATE not needed; the subclass apps' tests run unchanged) `FightApp` a `PresenterApp` over `FightPresenter`, constructor, `run()`, `ready` and the attributes kept;
  `FIGHT_STATE` forwarded (an unlisted write raises in tests); `HOOKS` called on an owner that overrides them; an
  owner's `BINDINGS` and `HELP_GROUP` joined; `MatchApp`, `StepApp`, `PlaceApp`, `PeaceApp` and `FightSaves` changed
  only where they reached a widget the presenter now draws
- [x] 3.5 (part 3: `uv run python docs/manual/generate.py` leaves the key reference unchanged: the dialogs' screens in `fights.fight` declare their shown keys) (part 2: KEY_GROUPS kit Bindings, fights.fight.KEY_GROUPS Textual's: generate.py's key reference unchanged) `docs/manual/generate.py`: `FIGHT_MODULES` and `FIGHT_OTHER` learn the presenters' modules and names; `uv run
  python docs/manual/generate.py` leaves the key reference unchanged
- [x] 3.6 (part 3: "a jab as before" is `TestAct::test_a_jab_as_before`; the match's refused undo and the campaign's slot screen (still native) green as they are, with every subclass app's screens' tests) Tests, one per scenario: a jab as before (`tui_fight`), a tournament match's undo is still refused, the slot
  screen from a campaign; the tournament, campaign, world, peace, saves, DM, night, NPC, trade, roam, rest, money,
  arcs and road screens' `tui_fight` tests green as they are

## 4. The tests to the harness

- [x] 4.1 (part 4: `tests/fight_harness.py` (RecordingFight, HarnessPilot, views of the parts), `ScenarioRun` for the scenario screens, `.scratch/web-fight/port.py`) A harness fixture for the fight (the arguments `make_app()` passes, 160×45, the presenter's `logged` and
  `notes` as the test subclass keeps them), one for the scenario screens; a port script in `.scratch/web-fight/` for
  the mechanical part
- [x] 4.2 (part 4: every file moved; the adapter's tests kept beside their screens' and in `tests/test_fight_adapter.py`; see docs/dev/testing.md) Move, file by file, keeping each green: `test_fight.py`, `test_fight_undo.py`, `test_panel_keys_fight.py`
  (the fight's 13), `test_motion.py`, `test_callouts.py`, `test_levels.py`, `test_summary.py`, `test_yield.py`,
  `test_creatures.py`, `test_fight_area.py`, `test_compel.py`, `test_size_screens.py`, `test_scramble.py`, and
  `test_start_menu.py`'s six (the menu in the harness, the fight in the harness through the loop); keep the design's 15
  adapter tests as `tui_fight`
- [x] 4.3 (part 4: `tests/test_fight_counts.py`; the counts in docs/dev/testing.md) Tests, one per scenario: a fight in the harness, the counts hold (a test that collects the five screens'
  tests and compares with the counts in `docs/dev/testing.md`); record the counts after

## 5. Parity in cells

- [x] 5.1 (part 4: the dialogs, the map picker, placement, the sides screen with a list open, the roster, the scenario picker and the slot screen added) (part 2: the fight screen in tests/test_fight_parity.py: cells at three sizes and after keys; the dialogs and the scenario screens left) `tests/test_fight_parity.py`: the layout engine's rectangles and the renderer's cells against Textual's for
  every screen the requirement lists (the keys screen's "Command palette" row left out)
- [x] 5.2 (part 4) (part 2: the fight screen at three sizes; the sides screen and the slot screen left) Tests, one per scenario: the fight screen at three sizes, the sides screen with a select open, the slot
  screen
- [x] 5.3 (part 4: the thirteen shot again and committed; `test_the_same_pictures` covers them) The pictures: `uv run python docs/manual/screenshots.py --only scenario-picker slot-screen map-picker
  placement fight move-preview then-preview ai-suggestion big-map overview levels threat-overlay keys`; test, one per
  scenario: the fight's pictures (the same pictures test extended to the thirteen, ids normalised)

## 6. The fight in the browser

- [x] 6.1 (part 4: `PlayLoop`, `ScenarioFight`; the web host and the harness ask `next()`) `fights.present.loop.PlayLoop` and `Program.next()`; the web host asks it on every exit; test, one per
  scenario: from the menu to a fight and back
- [x] 6.2 (part 4: the menu's choices through the loop; a scenario with slots to fill opens its slot screen) (part 2: `fight --web` with sheets, --creature, --resume of a fight folder, --scenario with its slots given; the not-here-yet line and status 1; the menu's choices through the loop left) `fight --web` with a fight's target (sheets, `--creature`, `--resume` of a fight folder, `--scenario`) as
  the program's first screen; the not-here-yet line and status 1 for the others; the start menu's New fight, New
  scenario and fight Resume through the loop, setup errors as the menu's note
- [x] 6.3 Protocol "1.2": `copy` in the host and the server; the client writes the clipboard (the fallback for a
  page that isn't a secure context, the warning when refused); Vitest for the fallback; rebuild and commit the bundle
- [x] 6.4 (part 4: `test_the_fights_keys_pass_the_audit`) (part 1: `ctrl+c` guarded; the fight's bindings' audit comes with the fight in the browser) The key guard: `ctrl+z`, `ctrl+c` and `ctrl+r` forwarded and prevented outside a text field; the audit
  passes for the fight's bindings
- [x] 6.5 (part 4: a scenario's slots first, two sheets and a wolf, a fight then the menu and the cup still waits (the loop in the harness, `test_start_menu.py`); the home in a tab, a click on an option, the modifiers and a copy are web-shell's and part 1's) (part 2: in tests/test_web_fight.py: two sheets in a tab, a tournament on the command line, a turn in a fresh interpreter, a result that lands after a pause, the screen answers while the AI thinks, the delay on the clock, the summary in the browser, the log's selection, a fight is here; the menu's and the scenario's left) Tests, one per scenario (`tests/test_web_fight.py`): two sheets in a tab, a scenario's slots first, a
  tournament on the command line, two sheets and a wolf in the browser, a fight then the menu in the browser, the cup
  still waits, a turn in a fresh interpreter, a result that lands after a pause, the screen answers while the AI
  thinks, the delay on the clock, the summary in the browser, the log's selection, the home in a tab, not here yet,
  a fight is here, only the rows that changed, a click on an option, the modifiers reach the server, a copy reaches
  the client

## 7. Parity, speed and docs

- [x] 7.1 (part 4: the scenario screens to the fight in Chromium; the turn's flake fixed) (part 2: a turn in Chromium and undo stays in the page (with `]` on the focused map); the scenario screens left) The browser smoke tests (`web`, Chromium): a turn in Chromium, undo stays in the page; and the scenario
  picker to the slots to the fight with keys and clicks
- [x] 7.2 (part 2: --fight's rows, Textual against the web host and Chromium; the numbers in the roadmap; no test runs the benchmark) `tests/bench_ui.py --fight`: start-up, the list move, `t`, the dry run, the act, the undo, the AI turn,
  Textual against the web, median and p95 beside the budget; test, one per scenario: the fight's rows; record the
  numbers in the roadmap's wave 4 notes
- [x] 7.3 (part 4: pairs 16 to 23 added to `.scratch/web-fight/parity.html`) (part 2: the fight screen's ten pairs at .scratch/web-fight/parity.html; the dialogs and the scenario screens left) The side-by-side page of the thirteen fight recipes, the dialogs and the scenario screens at
  `.scratch/web-fight/parity.html`; say where it is (the user signs it off)
- [x] 7.4 (part 4) (part 2: command-line.md, presenters.md, ui.md, web.md, testing.md, the roadmap's wave 4 notes and parity row) Docs: `docs/manual/command-line.md` (`fight --web` with a fight, the not-here-yet exit) and `uv run python
  docs/manual/generate.py`; `docs/dev/presenters.md` (the new components, `copy()`, timeouts, `Program.next()`, the
  fight's hooks and why the subclass apps are forwarded, what this wave added); `docs/dev/ui.md` (where the fight's
  logic lives now, `FightApp` a shell); `docs/dev/web.md` (`copy` and the clipboard's fallback, the play loop, what
  bit); `docs/dev/testing.md` (the counts per screen before and after, the fight's harness fixture, the adapter
  tests kept and why); CLAUDE.md's layout line if a new directory needs naming; the roadmap's wave 4 row and the
  parity table's "fight, pickers, slots" row
- [x] 7.5 (part 4) `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
