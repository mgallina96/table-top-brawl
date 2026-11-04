## Why

Wave 5 of `next_features/10_web_v3_roadmap.md`, beside `web-campaign-tournament`. After `web-fight` (wave 4) the fight
screen, its dialogs, the scenario picker and the slot screen run on presenters in both front ends, but a world is
still Textual from end to end: the world screen (`WorldApp`, `src/fights/ui/fight/world.py`, 1,443 lines), a place's
fight and a peaceful place (`PlaceApp`, `PeaceApp` in `peace.py`, 806 lines), the trade panel (`trade.py`), the DM
menu and form (`dm.py`), the save keys and the Load screen (`saves.py`), the journal and the tend screen, and the DM
app (`DMApp`, `fight --dm`). In the web start menu New world and Resume of a chronicle say "isn't in the web version
yet", and `fight --web --world`, `--dm` and `--resume` of a chronicle exit with status 1. `PlaceApp` and `PeaceApp`
still run on the fight presenter through `web-fight`'s compatibility layer (`FIGHT_STATE`, `HOOKS`). 88 `tui_fight`
tests drive these screens. This change moves them onto presenters, runs the Textual versions on them, plays a world in
the browser, and makes table play (the players and the DM at different tabs or devices) work over the server.

## What Changes

- **The world screen on a presenter** (`fights.present.world`): `WorldScreen` holds what `WorldApp` holds (the
  chronicle, the cursor, the DM view and its overlay, the danger results, the message line, `entering`, `encounter`)
  and shows the header, the world map, the info, the party, the ways in, the log, the message line and the footer,
  with every key, line and result as before. `DMWorld` is the DM app's presenter on it (the DM view locked on, the
  DM's keys only, the heartbeat).
- **The world's dialogs on presenters**: the journal, the tend screen, the trade panel with its count and partner
  screens, the talk screen, the DM menu and the DM form, the save-as name and the Load screen (the start menu's
  `LoadSaves` and `Sure`, already presenters, now used by every chronicle screen). The save keys (`F5`, `F9`,
  `ctrl+s`, `ctrl+l`) are a presenter mixin.
- **A chronicle's places on presenters**: `PlaceFight` and `PeaceFight`, subclasses of the campaign step's fight
  presenter that `web-campaign-tournament` adds, replace `PlaceApp` and `PeaceApp`; the peace state, walking, talk,
  dialogue, trade, haggling, the brawl and the calm, leaving and undo in peace keep their code, now as overrides of
  the presenter instead of hooks called through `FightApp`. The entries of `web-fight`'s `HOOKS` and `FIGHT_STATE`
  only these apps used go, and so do the shared ones: this change lands after `web-campaign-tournament`, the last of
  wave 5, so it deletes `HOOKS`, `FIGHT_STATE` and the forwarding whole.
- **The world's loop as one logic**: `play()`'s decisions (the world screen, the place it hands over, an encounter, a
  save loaded, the world screen again) become one function both front ends ask: Textual's `play()` runs an app per
  answer as before, the web's play loop a presenter per answer in one tab.
- **The Textual world on the presenters**: `WorldApp`, `DMApp`, `PlaceApp` and `PeaceApp` keep their constructors,
  `run()`, `ready` and the attributes other modules read, as `PresenterApp`s; the native screens go, their names
  re-exported where `src/` imports them.
- **A world in the browser**: `fight --web --world NAME`, `--resume` of a chronicle's folder, and the web start menu's
  New world and Resume (and `l`, load then resume) of a chronicle play the party picker, the world screen, its places
  and its fights in the tab; ctrl+q comes back to the menu. `web-campaign-tournament`, before this, brought the
  tournaments and campaigns, so after this change no choice of the start menu and no flag of `fight --web` says
  "isn't in the web version yet".
- **The DM app in the browser**: `fight --web --dm DIR` serves the DM app, a server of its own (its own port and LAN
  token, so the players' address never opens it); every tab on it is the DM app. Its heartbeat is beaten while a tab
  is connected, as a terminal that is open; a closed tab frees the players' `D` a minute later, as a closed terminal
  does, and stopping the server removes it.
- **Table play over the server**: each tab or device is its own session with its own `Chronicle` on the folder, as
  each terminal is today; they share the chronicle through its log file and lock. The server watches the chronicle's
  files: a command appended by one session reaches the others on the same server at once, and one from another
  process (a second server, or the Textual DM app) within a second; the world screen reads the log only when it
  changed, in place of re-reading it every second. Terminal and browser can sit at one table.
- **Kit and context additions** (each with its behaviour held to Textual's by a parity test, drawn by the adapter
  and the renderer): a focusable `Static` with bindings scoped to it (the world map's arrows), a component's tooltip
  (the DM form's note field), `compact` on `Input` and `Button`, an `Input` of integers (the count screen),
  `Submitted` (Enter in a text field); in the context, a watch on files (`watch()`, `FilesChanged`), a worker that
  posts progress and is told to stop (the danger overlay's ratings), running the editor (`launch()`), and the web
  host's `Attached` events. `web-editor-records` (wave 6) names the tooltip, the scoped bindings, the integer field
  and the progress worker too: whichever lands first adds them, the other uses them.
- **Parity**: every cell of the world's screens equal to Textual's (the parity test), the manual's six world shots
  unchanged under the adapter, the side-by-side page for the user's sign-off, browser smoke tests, `tests/bench_ui.py
  --world` against the Textual world screen. The 88 tests move to the presenter harness, counted per screen before
  and after.

## Capabilities

### New Capabilities

- `web-world`: a world in the browser (`fight --web --world`, `--resume` of a chronicle, `--dm`, the start menu's
  worlds and chronicles), the world's logic free of Textual, table play over the server (sessions, the watch, the DM's
  server and heartbeat), the save keys and the editor from the browser, the world's cell parity, the tests counted, the
  world at parity.

### Modified Capabilities

- `ui-presenters`: the components and events the world's screens add, the file watch, the progress worker, running the
  editor, the attached events (ADDED requirements, so they don't clash with the kit's MODIFIED text in `web-fight`,
  `web-campaign-tournament` and `web-editor-records`).
- `chronicles`: another writer's entries picked up when the chronicle's files change (MODIFIED: "on a timer"); the
  world's screens run on presenters, as before (ADDED).
- `dm-tools`: the DM app in the browser and its heartbeat while a tab is connected (MODIFIED).
- `web-shell`: the start menu's New world and Resume of a chronicle open in the browser, and no choice says "isn't in
  the web version yet" any more (MODIFIED, on `web-campaign-tournament`'s text).
- `web-fight`: `fight --web --world`, `--dm` and a chronicle's `--resume` no longer refused; the start menu's worlds
  and chronicles open; no flag or choice is refused any more (MODIFIED, on `web-campaign-tournament`'s text).

## Dependencies

`web-fight`, merged and archived before this one is (it brings `FightPresenter`, `Select`, `Checkbox`, `Log`, the
play loop and `Program.next()`). `web-campaign-tournament` (wave 5, alongside): this change builds `PlaceFight` and
`PeaceFight` on its campaign step's fight presenter and starts a world with its party picker, so it merges after it,
as decided (the world screen, the dialogs, the saves and the DM don't need it and can be done first). Comes before
`web-editor-scenarios` (wave 7b), whose world editor `E` will open in the browser.

## Impact

- New: `src/fights/present/world/` (`screen.py` the world screen and the DM app, `text.py` the drawing helpers,
  `screens.py` the journal and tend, `trade.py`, `dm.py`, `peace.py`, `place.py`, `loop.py` the world's loop),
  `src/fights/web/watch.py` (the server's watch on chronicles), `tests/test_world_parity.py`, `tests/test_web_world.py`,
  the moved tests.
- Changed: `src/fights/ui/fight/world.py`, `peace.py`, `trade.py`, `dm.py`, `saves.py` (the apps as presenter shells,
  the screens gone, the names re-exported), `src/fights/fight.py` (`--web` with `--world`, `--dm`, a chronicle's
  `--resume`), `src/fights/present/saves.py` (`NameSave`, the save keys' mixin), `src/fights/present/loop.py` (the
  world's choices), `src/fights/present/` (`kit.py`, `events.py`, `behave.py`, `presenter.py`, `focus.py`,
  `keys.py`, `layout.py`, `render.py`), `src/fights/present/fight/` (the hooks and the forwarded state only
  `PlaceApp`, `PeaceApp` and `FightSaves` used), `src/fights/ui/presenter_host.py`, `src/fights/web/host.py` and
  `server.py`, `web/client/` and the committed bundle only if the parity tests ask for it, `tests/present.py`,
  `tests/bench_ui.py`, `tests/test_layout.py`, `tests/test_shipped_data.py` (the pictures), `docs/manual/generate.py`
  (`FIGHT_MODULES`, `FIGHT_OTHER`).
- Docs: `docs/manual/worlds.md`, `docs/manual/dm.md` (the DM app in a browser, the table over the network),
  `docs/manual/command-line.md` (`fight --web` with a world, a chronicle, `--dm`), `docs/dev/presenters.md`,
  `docs/dev/web.md`, `docs/dev/ui.md`, `docs/dev/testing.md`, the roadmap's wave 5 row and the parity table's world
  and DM rows.
