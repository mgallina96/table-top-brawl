## 0. Before starting

- [x] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md`, `docs/dev/testing.md`, and what
  `web-fight` and `web-campaign-tournament` shipped (`fights.present.fight`, `FightPresenter`, `HOOKS`,
  `FIGHT_STATE`, `fights.present.loop.PlayLoop`, `Program.next()`, the kit's `Select`, `Checkbox`, `Log`; the campaign
  step's fight presenter, the party picker, the campaign tests' harness helpers); match this change's names to theirs
- [x] 0.2 Read `src/fights/ui/fight/world.py`, `peace.py`, `trade.py`, `dm.py`, `saves.py` and the world's paths in
  `src/fights/fight.py` (`run_target()`, `--dm`); list every binding, message, toast, log line and result of the world's
  screens, and the entries of `HOOKS` and `FIGHT_STATE` that only `PlaceApp`, `PeaceApp` and `FightSaves` use
- [x] 0.3 Count the world side's `tui_fight` tests per screen (`uv run pytest --collect-only -q -m tui_fight`) and check
  them against the design's counts (19, 38, 13, 18); record them in `docs/dev/testing.md`

## 1. Kit and context

- [x] 1.1 `fights.present.kit`: `Static(focusable)`, `bindings` on a component, `tooltip` on any component,
  `compact` on `Input` and `Button`, `Input(type="integer")`; `fights.present.events`: `Submitted`, `FilesChanged`,
  `WorkerProgress`, `Attached` (each one `web-editor-records` already added is used as it is)
- [x] 1.2 `fights.present.keys.route()` and `fights.present.focus`: the scoped bindings after the focused component's
  behaviour and before the presenter's; `binding_live()` read by the router, the footer and the keys screen;
  `fights.present.behave`: Enter in a field submits, the integer field's filter, the tooltip on hover
- [x] 1.3 The context: `watch()` / `unwatch()`, `run_worker(..., progress=True)` with `post` and `stopped`,
  `launch(argv)`; the adapter (a stat look every `REFRESH`, an exclusive thread worker in the worker's name as group,
  `launch_editor()`'s suspend), the web host (`src/fights/web/watch.py`'s `ChronicleWatch`: one look a second for the
  server, an at-once look after each session's event; the progress on the session's pool; a console of its own where
  the system gives one; `Attached` on a session's tabs) and the harness (a look after each event and on `advance()`;
  `attach()` / `detach()`; posts before results; a fake `launch`) provide them
- [x] 1.4 The adapter and the renderer draw the focusable static, the tooltip, the compact field and button; the
  layout engine knows them
- [x] 1.5 Tests, one per scenario (`tests/test_presenters.py`, the parity ones `tui_fight`): the world map's arrows,
  Enter in a field, only digits, the DM view's keys only in the DM view, a file written in the harness, from one
  session to another (`tests/test_web_world.py`), progress before the result, a newer rating stops the older, the
  terminal waits (`tui_fight`), a tab gone and back

## 2. The world screen and its dialogs on presenters

- [x] 2.1 `fights.present.world.text`: the drawing helpers moved from `ui/fight/world.py` unchanged (on
  `fights.present.map`), re-exported
- [x] 2.2 `WorldScreen` (`fights.present.world.screen`): the state of `WorldApp.__init__`, the view with the widget ids
  and `WORLD_CSS`, `PANELS`, the bindings, every action; `poll()` on `FilesChanged` ("chronicle", "world") and the
  `"presence"` timer; the danger overlay through the progress worker; `E` through `ctx.launch()` (the injected
  `launcher` kept), the web's line and copy when it can't wait; the slot screen through `web-fight`'s `Slots`
- [x] 2.3 `DMWorld` and `DMProgram`: the DM's keys only, the view locked on, the heartbeat on mount and on the `"beat"`
  timer while attached, `DM.leave()` on quit; loading in place
- [x] 2.4 The dialogs as presenters: `Journal`, `Tend` (`screens.py`); `Trade`, `Count`, `PartnerPick` (`trade.py`);
  `DMMenu`, `DMForm` with `Field`, `MENU`, `options()`, `shaped()` (`dm.py`); `NameSave` and the save keys' mixin
  (`SaveKeys`, `SAVE_BINDINGS` as `keys.Binding` rows, `with_saves()`) in `fights.present.saves`
- [x] 2.5 `WorldApp` and `DMApp` as `PresenterApp`s with their constructors, `run()`, `ready` and attributes;
  `JournalScreen`, `TendScreen`, `TradeScreen`, `CountScreen`, `PartnerScreen`, `DMMenuScreen`, `DMFormScreen`,
  `SureScreen`, `NameScreen` and `LoadScreen` gone, every name `src/` imports re-exported
- [x] 2.6 `docs/manual/generate.py`: `FIGHT_MODULES` and `FIGHT_OTHER` learn the world's presenters; `uv run python
  docs/manual/generate.py` leaves the key reference unchanged
- [x] 2.7 Tests, one per scenario: a move as before (`tui_fight`), the old names still work, nothing changed nothing
  read, another writer's entry; the DM's scenarios moved (two terminals, no peeking, the DM left, a player move under
  the DM's eyes), the DM in a browser (a web session's `DMWorld` and a Textual world screen on one folder)

## 3. A chronicle's places on presenters

- [x] 3.1 `PlaceFight` and `PlaceStep` (`fights.present.world.place`) on the campaign step's fight presenter
- [x] 3.2 `PeaceFight` and `Talk` (`fights.present.world.peace`): `PeaceApp`'s methods as overrides; `enter_peace()`
  through `acting_allowed` and the focus; peace's keys through `binding_live()`; the save keys' mixin writing to the
  fight's `Log`
- [x] 3.3 `PlaceApp` and `PeaceApp` as presenter apps (constructors and attributes kept; `place_app()`,
  `resumed_place_app()`, `encounter_app()` build them as before); the `HOOKS` and `FIGHT_STATE` entries only they and
  `FightSaves` used removed, and the shared ones with them: `HOOKS`, `FIGHT_STATE`, the forwarding and the
  unlisted-write check deleted (`web-campaign-tournament` landed first), and a test that `FightPresenter` has no
  `HOOKS` left and `FightApp` no forwarded attribute
- [x] 3.4 Tests, one per scenario: a word with the barman as before

## 4. The world's loop

- [x] 4.1 `fights.present.world.loop.next_screen()`: `play()`'s decisions (encounters, a place unfinished, a place
  entered, a save loaded, `LOADED`, the end), `load_save()`, `enter_command()`, the notice; Textual's `play()` runs an
  app per answer with its signature kept
- [x] 4.2 `PlayLoop` learns the world: New world (the world picker, the party picker, `Chronicle.start()`, `set_auto()`),
  a chronicle's Resume and `l`, the world screen's ctrl+q back to the menu; `fight --web` with `--world`, `--resume` of
  a chronicle, `--dm` (`DMProgram` on a server of its own, `DM.leave()` for each DM session on shutdown); the
  not-here-yet line, its notifications and its status 1 removed from the play loop and `fight --web` (no choice or
  flag is left that says it)
- [x] 4.3 Tests, one per scenario (`tests/test_web_world.py`): Ashford in a tab, into the bar and back in one tab, New
  world from the menu, back to the menu, the DM's own address, a closed tab is a closed terminal, back at the table,
  two tabs on one chronicle, the DM in a terminal and the players in a browser, the DM loads under the players' tab,
  two tabs race, a move in a fresh interpreter, no console to open, a place added from the browser, a world is here, a
  chronicle's saves from the menu, a world on the command line, the world doesn't wait, nothing not here yet;
  `web-fight`'s and `web-shell`'s kept scenarios of these requirements (two sheets in a tab, a scenario's slots first,
  two sheets and a wolf, a fight then the menu, the home in a tab, a fight is here, a campaign is here) still green,
  and `web-campaign-tournament`'s tests of the world's not-here-yet lines (a world on the command line's status 1,
  the world still waits, not here yet) dropped; the chronicles scenarios the DM moved the party and a lost race still
  green

## 5. The tests to the harness

- [x] 5.1 Harness fixtures: a chronicle of Ashford (and of `tests/tavern.py`) with the world loop in the harness at
  160×45, `other_writer()`, `h.advance(REFRESH)` in place of `timers.advance(FW.REFRESH)`, a fake launcher and rater
- [x] 5.2 Move, file by file, keeping each green: `test_world_screens.py`, `test_rest_screens.py`,
  `test_roam_screens.py`, `test_arcs_screens.py`, `test_road_screens.py`, `test_money_screens.py`,
  `test_peace_screens.py`, `test_night_screens.py`, `test_npcs_screens.py`, `test_trade_screens.py`,
  `test_saves_screens.py`, `test_dm_screens.py`; keep the design's 7 adapter tests as `tui_fight`
- [x] 5.3 Tests, one per scenario: the world's counts hold (a test that collects the four screens' tests and compares
  with the counts in `docs/dev/testing.md`); record the counts after

## 6. Parity in cells

- [x] 6.1 `tests/test_world_parity.py`: the layout engine's rectangles and the renderer's cells against Textual's for
  every screen the requirement lists
- [x] 6.2 Tests, one per scenario: the world screen at three sizes, the DM form with a select open, a greyed choice
- [x] 6.3 The pictures: `uv run python docs/manual/screenshots.py --only world-screen dm-menu danger-overlay journal
  peace trade`; test, one per scenario: the world's pictures (`test_the_same_pictures` extended to the six, ids
  normalised)

## 7. The browser, speed and docs

- [x] 7.1 The browser smoke tests (`web`, Chromium): a walk in Chromium, two tabs in Chromium, a quick-save in the tab,
  the Load screen in the tab; the key audit passes for the world's bindings
- [x] 7.2 `tests/bench_ui.py --world`: start-up, the cursor move, the move, `D`, the trade panel, a peaceful step,
  Textual against the web, median and p95 beside the budget; test, one per scenario: the world's rows; record the
  numbers in the roadmap's wave 5 notes
- [x] 7.3 The side-by-side page of the six world recipes, the dialogs and the DM app at `.scratch/web-world/parity.html`;
  say where it is (the user signs it off)
- [x] 7.4 Docs: `docs/manual/worlds.md` (a world in the browser, the save keys there), `docs/manual/dm.md` ("The DM
  app: a second terminal" gains the browser: `fight --web --dm` on its own server, the players and the DM on other
  devices with `--lan`, a closed tab freeing `D` a minute later, `E` from a browser), `docs/manual/command-line.md`
  (`fight --web` with `--world`, `--dm`, a chronicle's `--resume`; no not-here-yet exit left) and `uv run python docs/manual/generate.py`; `docs/dev/presenters.md` (the scoped bindings,
  `binding_live()`, `Submitted`, the watch, the progress worker, `launch()`, `Attached`, the world's modules, the hooks
  removed and the compatibility layer gone); `docs/dev/web.md` (table play: a session per tab, nothing
  shared but the files, `ChronicleWatch`, the DM's server and its heartbeat, `E` on the web host, what bit);
  `docs/dev/ui.md` (where the world's logic lives now, the apps as shells); `docs/dev/testing.md` (the counts per
  screen before and after, the world's harness fixtures, the adapter tests kept and why); the roadmap's wave 5 row and
  the parity table's world and DM rows
- [x] 7.5 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
