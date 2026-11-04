## Context

Wave 5 of `next_features/10_web_v3_roadmap.md`, after `web-fight` and beside `web-campaign-tournament`. What exists:

- `src/fights/ui/fight/world.py` (1,443 lines): `WorldApp(FSV.SaveKeys, PanelKeys, App)` (`compose()`: `Header`,
  `#worldpanes` with the map `MapPane` #worldmap, a focusable `Static` with the four arrows as its own bindings, in the
  `VerticalScroll` #worldmapbox, and the right column #worldright: #worldinfo, the `OptionList` #party, #entries "Ways
  in", the `VerticalScroll` #worldlog holding #logtext; #wmsg; `Footer`), its `poll()` on `set_interval(REFRESH)`
  (1 s: `chron.refresh()`, a rewound log, `watch_world()` for an edit of the world file, `DM.present()`), the danger
  overlay's thread worker (`start_danger()`, `danger_worker()` posting each job's partial and final result through
  `call_from_thread`, dropped when `danger_gen` moved on), `launch_editor()` (`app.suspend()`, else a console of its
  own), `DMApp(WorldApp)` (the DM's keys only, `DM.beat()` every `DM.BEAT` = 10 s, `DM.leave()` on unmount, loading in
  place), `JournalScreen`, `TendScreen`, `PlaceStep`, `PlaceApp(FightSaves, StepApp)`, and the loop `play()` with
  `place_app()`, `resumed_place_app()`, `encounter_app()`, `unfinished()`, `load_save()`, `enter_command()`,
  `run_world()` (the campaign's `PartyApp` first), `resume_world()`, `dm_world()`.
- `peace.py` (806 lines): `PeaceApp(FightSaves, StepApp)`, 52 methods: the peace state (`start()`, `enter_peace()`,
  `save_settings()`, `begin_turn()`), walking (`move_reach()`, `map_picked()`, `walk()`), the offered actions
  (`listed_actions()`, `do_action()`, `after_turn()`), talk and dialogue (`TalkScreen`, `start_dialogue()`,
  `dialogue_chosen()`), trade and haggling, sleepers, the brawl and the calm (`scenario_tick()`), leaving, undo in
  peace, its keys screen. `enter_peace()` reaches widgets (`#act` and `#dry` enabled, `#actions` focused).
- `trade.py`: `TradeScreen` (two `OptionList`s with their money, the balance, the status line; `left` / `right` /
  `space` move, `h` haggles), `CountScreen` (an `Input` of integers), `PartnerScreen`. `dm.py`: `DMMenuScreen`,
  `DMFormScreen` (a `Label` and an `Input` or a `Select` per field, a `Tick` "Hidden", the note `Input` with a
  tooltip, `Do it` / `Back` compact buttons). `saves.py`: `SAVE_BINDINGS`, `SaveKeys`, `FightSaves` (its `save_say()`
  writes to the fight's `#log`), `SureScreen`, `NameScreen`, `LoadScreen` (a twin of `fights.present.saves.LoadSaves`,
  both on `save_row()`).
- Widgets on the world side, counted 2026-11-03 (`world.py`, `peace.py`, `trade.py`, `dm.py`, `saves.py`): `Static`
  16, `Vertical` 8, `OptionList` 7, `Horizontal` 5, `VerticalScroll` 4, `Input` 4, `Button` 2, `Label` 2, `MapPane`
  1, `Select` 1, `Tick` 1, `Header` and `Footer` 1 each; 11 modal screens; 5 tooltips (four of `PeaceApp`'s bindings,
  text for the keys screen, and the DM note field's, a widget tooltip). No `RichLog`, `DataTable`, `Tree` or
  `TextArea`.
- `web-fight` (wave 4, before this): `FightPresenter` and its areas, `FightApp` a `PresenterApp`, the kit's `Select`,
  `Checkbox`, `Log`, `Selector`, `ctx.copy()`, the notification's timeout, `fights.present.loop.PlayLoop` and
  `Program.next()`, `fight --web` for fights; and the compatibility layer that keeps `MatchApp`, `StepApp`,
  `PlaceApp` and `PeaceApp` on Textual: `FightPresenter.HOOKS` (the methods an owner may override, called on it) and
  `FIGHT_STATE` (the presenter's state forwarded as the app's attributes). `web-shell`'s key audit put `f5`, `ctrl+l`
  and `ctrl+s` in the guarded set (delivered when the client prevents the browser's action) and `f9` in neither: the
  save keys need no second key.
- The table today: the DM app and the players' world screen are two processes on one chronicle folder. Appends hold
  `chronicle.lock`; each side picks up the other's entries with `refresh()` every second (it reads the whole log);
  `chronicle.dm` is the DM's heartbeat (stale after `DM.STALE` = 60 s); a save the DM loads rewinds the log, which the
  players' `refresh()` sees (`rewound`, "The DM loaded a save.").
- 88 `tui_fight` tests drive these screens (counted 2026-11-03 with `pytest --collect-only -m tui_fight`), by
  screen: **the world screen** 19 (`test_world_screens.py` 9, `test_rest_screens.py` 3, `test_roam_screens.py` 3,
  `test_arcs_screens.py` 2, `test_road_screens.py` 1, `test_money_screens.py`'s `test_the_partys_money`), **a place,
  peace, talk and trade** 38 (`test_peace_screens.py` 20, `test_night_screens.py` 7, `test_npcs_screens.py` 5,
  `test_trade_screens.py` 4, `test_money_screens.py`'s two till tests, on a plain fight screen, that `web-fight`'s
  count left out), **saves and the Load screen** 13 (`test_saves_screens.py`), **the DM view and the DM app** 18
  (`test_dm_screens.py`). Many reach the apps through `test_campaign_screens`' `scripted()`, which
  `web-campaign-tournament` moves to the harness.

## Goals / Non-Goals

**Goals:**

- One implementation of the world screen, its dialogs, a chronicle's places and the DM app, run by both front ends.
- A world at parity in the browser: its screens look and behave as in Textual, as fast, every key there.
- Table play over the server: tabs and devices on one server, several servers, and terminals mixed with browsers, on
  the chronicle's files as today.
- `web-fight`'s compatibility layer gone: this is the last wave-5 change, so `HOOKS`, `FIGHT_STATE` and the
  forwarding are deleted whole.

**Non-Goals:**

- The campaign's screens and its step's fight presenter, the party picker, the tournament's: `web-campaign-tournament`.
- The world editor in the browser (`web-editor-scenarios`, wave 7b): until then `E` runs the Textual editor.
- Anything new at the table (chat, the DM's private notes to one player, a shared cursor), fog or layers (v3.x).
- A fight folder written by two sessions at once (two tabs in one place's fight): as two terminals today, not guarded.

## Decisions

**After `web-campaign-tournament`, the last of wave 5.** The order is decided: `web-campaign-tournament` lands first
(its `StepFight`, `Party` and step presenter are what a place's fight builds on), and this change after it. So this
change finishes what both started: it builds on that change's text of the start menu's requirements and empties
their not-here-yet list, and it removes `web-fight`'s compatibility layer entirely (`HOOKS`, `FIGHT_STATE`, the
forwarding and the unlisted-write check), with nothing left for a later wave.

**Both front ends on one logic, as `web-fight` did.** `WorldApp`, `DMApp`, `PlaceApp` and `PeaceApp` become
`PresenterApp`s over `WorldScreen`, `DMWorld`, `PlaceFight` and `PeaceFight`, with their constructors (`WorldApp(chron,
*, tiles, launcher, rater, notice)`), `run()`, `ready` and the attributes the other modules read; the tests move to the
harness. The presenters live in `fights.present.world` (`screen.py`, `text.py`, `screens.py`, `trade.py`, `dm.py`,
`peace.py`, `place.py`, `loop.py`); the drawing helpers (`world_map_text()`, `info_text()`, `party_line()`,
`entries_text()`, `log_text()`, `journal_text()`, `tend_choices()`, `story_marks()`, `group_marks()`, ...) move to
`text.py` unchanged, on `fights.present.map`'s drawing. `ui/fight/world.py`, `peace.py`, `trade.py`, `dm.py` and
`saves.py` keep the apps, `launch_editor()` and the command-line paths and re-export every name another module of
`src/` imports (a test lists them).

**The view keeps the widget ids and the CSS.** The world screen's view is `compose()`'s tree with its ids
(`worldpanes`, `worldmapbox`, `worldmap`, `worldright`, `worldinfo`, `party`, `entries`, `worldlog`, `logtext`,
`wmsg`) and `WORLD_CSS` (with `CAMPAIGN_CSS`'s rules it uses) as styles; the dialogs keep theirs (`journalbox`,
`tendlist`, `talkbox`, `talkchoices`, `tradebox`, `tradeleft`, `traderight`, `trademoney0`, `tradebal`, `trademsg`,
`countbox`, `countin`, `partners`, `dmmenu`, `dmform`, `dm-<field>`, `dm-hidden`, `dm-note`, `dmmsg`, `dm-do`,
`dm-back`, `namebox`, `savename`, `loadbox`, `loadlist`, `surebox`). The world map stays what it is in Textual, a
focusable `Static` of `world_map_text()`'s Rich text in a scroll pane, not a `Map` with a `MapState`: its cursor is
the world screen's own (`action_cursor()`), its keys are four arrows, and a `MapState` would bring the fight map's
keys with it. The panel keys (`m`, `p`, `l`) and their titles are the presenter's `PANELS`.

**The places as overrides, not hooks.** `PlaceFight` and `PeaceFight` subclass the campaign step's fight presenter
(`web-campaign-tournament`'s, on `FightPresenter`), and `PeaceApp`'s methods become theirs: `start()`,
`enter_peace()` (setting `acting_allowed` and the focus to `actions` where it enabled `#act` and `#dry` and focused
`#actions`), `save_settings()`, `begin_turn()`, `listed_actions()`, `actions_hint()`, `move_reach()`, `map_picked()`,
`do_action()`, `after_turn()`, the bindings' check (`check_action()` becomes the presenter's binding filter, so
`F`, `L`, `y`, `T`, `Y` are live only in peace and the footer and keys screen follow), `undo_refusal()`,
`action_undo()`, the keys screen's groups. `FightSaves` becomes the save keys' mixin on the presenter, its
`save_say()` writing to the fight's `Log` (bold yellow, as now) and `before_save()` calling `save_settings()`. The
entries of `HOOKS` and `FIGHT_STATE` that only `PlaceApp`, `PeaceApp` and `FightSaves` used (as `web-fight`'s task
0.2 lists them) are removed here. The shared ones (`finish`, `finish_scenario`, `scenario_tick`, `undo_refusal`,
`update_subtitle`, `record_step`, `action_campaign`, `action_keep_going`, `action_toggle_auto`, `action_sides`, and the
forwarding itself) are removed here too: the order is decided, `web-campaign-tournament` first and this change last
of wave 5, so this one deletes `HOOKS`, `FIGHT_STATE`, the forwarding and the unlisted-write check entirely, and a
test then checks that `FightPresenter` has no `HOOKS` and `FightApp` no forwarded attribute.

**One loop, asked by both front ends.** `play()`'s body becomes `fights.present.world.loop.next_screen(chron, result,
args) -> Step`: given what the last screen ended with (nothing yet, the world screen's `entering` and its picks, an
`("encounter",)`, `("peace",)`, `(LOAD, id)`, `(LOADED,)`, a place's `"campaign"`), it rewinds or reopens the
chronicle as `play()` does and answers what to open next (the world screen with its notice, a place's setup, an
encounter's, a resumed place's, or the end). Textual's `play()` keeps its signature and runs one app per answer; the
web's `PlayLoop` learns the world's choices (New world: the party picker, then `Chronicle.start()`; a chronicle's
Resume; `fight --web --world`, `--resume`, `--dm`) and pushes a presenter per answer, then the start menu again when
the world screen is quit. The notice a load leaves (`pending_log` on a place) keeps its way in.

**Table play: a session per tab, the files in common.** Each tab (or device) is a session of its own, running its own
program, as each terminal runs its own app; two sessions on one chronicle hold two `Chronicle` objects on its folder
and meet only through its files (`chronicle.commands` under `chronicle.lock`, `chronicle.state`, `chronicle.dm`,
the saves), exactly as two processes do now. Nothing is shared in memory between sessions, so a session that writes
can't leave another's state half-made, and a terminal and a browser can sit at one table: `fight --dm` in a terminal
with the players in a browser, or the other way round. Over the network, `--lan` serves every interface with one
token per server in the address (`web-shell`'s); a device that has the address joins.

**The DM's server is its own.** `fight --web --dm DIR` starts a server whose every session runs the DM app on that
chronicle (`DMProgram`, `DMWorld` its first and only screen), on a free port with its own token under `--lan`. The
players run `fight --web` (or `--resume DIR`, or the terminal) elsewhere. A separate server keeps the DM's address
away from the players without any role in the protocol (the players never see the DM's token), mirrors the two
commands of the terminal (`docs/manual/dm.md`), and keeps one program per server as `web-fight`'s `fight --web` has
it. The alternative, a route on the players' server, is an open question.

**The heartbeat follows a connected tab.** `DMWorld` beats `chronicle.dm` when it mounts and on a `"beat"` timer
every `DM.BEAT` seconds, as `DMApp` does, but only while its session has a tab connected: the web host sends
`Attached(False)` when a session's last tab disconnects and `Attached(True)` when one connects, and the presenter
stops and starts its beat. A closed tab is then a closed terminal (the players' `D` comes back a minute later), a
reload or a short drop beats again on reconnecting, and stopping the server (ctrl+c) calls `DM.leave()` for each DM
session. The Textual adapter and the harness never send `Attached(False)` unless a test does.

**The chronicle is watched, not re-read every second.** A presenter asks its host to watch files: `ctx.watch(paths,
name)` / `ctx.unwatch(name)`, and the host sends `FilesChanged(name)` when one of them changed (its size or
modification time). `WorldScreen` watches the chronicle's log and heartbeat (`"chronicle"`) and the world file
(`"world"`), and its `poll()` runs on those events: `refresh()` reads the log only when it changed. The DM's presence
also goes stale with no change to any file, so a `"presence"` timer every `DM.BEAT` seconds checks `DM.present()`.
The hosts: the Textual adapter stats the watched paths every `REFRESH` second (the world screen behaves as now); the
web server keeps one `ChronicleWatch` (`src/fights/web/watch.py`) for all its sessions, which stats every watched path
every `REFRESH` second on the loop for writers in other processes and, after any session's event, checks that
session's watched paths at once and tells every other session watching them, so a tab sees another tab's move on the
next frame; the harness checks the watched paths after every event and on every `advance()`. No new dependency (a
filesystem-notification package would be faster across processes; an open question).

**The danger overlay's worker posts as it goes.** `ctx.run_worker(fn, name, progress=True)` calls `fn(post, stopped)`:
`post(value)` sends `WorkerProgress(name, value)` to the presenter on its host's loop, in order, before the
`WorkerDone`; `stopped()` is true once another worker of that name was started or the presenter's screen is gone.
`start_danger()` runs `DM.rate()` per job through it; `got_danger()` is the `WorkerProgress` and `WorkerDone` hooks,
dropping a generation that moved on, as now. The adapter runs it as an exclusive thread worker of the screen in group
`"danger"`, the web host on the session's thread pool, the harness when the test lets it (each post delivered before
the result). `web-editor-records` names the same progress worker for the rating's rungs; whichever lands first adds it.

**`E` runs the editor through the context.** `ctx.launch(argv) -> bool` runs `python -m fights.editor argv` as a child
and says whether the screen waited for it: the Textual adapter suspends the app (`launch_editor()` as now, its console
fallback included); the web host can't suspend a tab, so it starts the editor in a console of its own where the system
gives one (Windows: `CREATE_NEW_CONSOLE`, as the fallback does), and elsewhere says "run `uv run editor --open
world:<name>/<id>` in a terminal: the world is read again once saved" as the message line and copies that command
(`ctx.copy()`). Either way the `"world"` watch reads the world again once it is saved. The injected `launcher` of the
tests stays. When `web-editor-scenarios` brings worlds to the web editor, its tasks make the web host open it in a
tab.

**What the kit gains for these screens.** Each has its behaviour parity test (the Textual widget and `behave` driven
by the same input) and is drawn by the adapter and the web renderer:

- A focusable `Static` (`focusable=True`) and **bindings scoped to a component** (`bindings`: `keys.Binding` rows
  answered while it or a component inside it has the focus, after its own behaviour and before the presenter's, as a
  Textual widget's `BINDINGS`): the world map's arrows. `left` with the party list focused does nothing, as in
  Textual.
- A **component's tooltip** (`tooltip`: Rich text or a string, shown on hover after Textual's delay): the DM form's
  note field.
- `compact` on `Input` and `Button` (Textual's compact forms: no border, one line): the DM form.
- An **`Input` of integers** (`type="integer"`: only digits and a leading minus typed, as Textual's restricts it): the
  count screen.
- **`Submitted(target, value)`**: Enter in a text field (Textual's `Input.Submitted`): the count screen, the save's
  name and the DM form confirm on it. Before this, Enter in a field fell through to the presenter's bindings, which
  Textual's field never let happen.

`Label` is a `Static` with its width (as `web-fight` decided); `VerticalScroll` is a `Pane` with `scroll`;
`Horizontal` and `Vertical` are `Row` and `Column`; `Select` and `Checkbox` (the DM form) come from `web-fight`. The
binding filter (which bindings are live now: the DM view's `M`, `R`, `E`; peace's keys) is the presenter's
`binding_live(action)`, read by the router, the footer and the keys screen, as Textual's `check_action()` is; the
fight presenter needs one for `FightApp.check_action()`, so whichever of `web-fight` and this change names it first
adds it.

**The save keys in the browser.** `F5`, `ctrl+s` and `ctrl+l` are in `web-shell`'s guarded set: the client prevents
the reload, the save-page dialog and the address bar and forwards them; `F9` is no browser key. So no second key, and
the audit's test passes for the world's bindings. Only `ctrl+z` and `ctrl+y` are left to the browser inside a text
field; the save keys are prevented everywhere, and the name and count dialogs, which don't bind them, ignore them.

**Tests to the harness, one for one.** A fixture builds a chronicle of Ashford (the fixtures' world) and runs the world
loop in the harness at 160×45 (`WorldScreen` alone, or the loop through `next_screen()`); `other_writer()` stays a
second `Chronicle` on the folder, and `timers.advance(FW.REFRESH)` becomes `h.advance(REFRESH)`, which checks the
watched files. A test that proves only the adapter's drawing or the terminal's way stays `tui_fight`, one per thing:
the world screen's first draw (`test_the_first_look`), `fight --dm` opening the Textual DM app
(`test_fight_dm_opens_the_dm_app`), `E` suspending the terminal for the editor (`test_a_place_added_mid_play`), the
start menu's New world into the Textual world screen (`test_starting_a_world`), the trade panel's arrows across its
columns (`test_a_round_at_the_bar`), the DM form's select and tick (`test_through_the_menu`), the save-as field typed
in Textual (`test_quick_save_and_save_as`): 7. The counts before and after are written per screen in
`docs/dev/testing.md` and the parity table.

**Cell parity as for the fight.** `tests/test_world_parity.py` runs each screen under the adapter and through the
layout engine and the renderer and compares every rectangle and every cell: the world screen of Ashford at 160×45,
120×40 and 100×30, the DM view with the risk heat and with the danger overlay rated, the DM app with "the party is in
the bar", the journal, the tend screen, the trade panel with a stack's count asked, the partner list, the talk screen
with a greyed choice, the DM menu, the DM form with a select open, the save-as name, the Load screen and its question,
a peaceful place in peace (the fight screen with `PEACE_HINT`) and in its brawl. The side-by-side page adds the
browser's shots of the manual's six world recipes (`world-screen`, `dm-menu`, `danger-overlay`, `journal`, `peace`,
`trade`).

## Risks / Trade-offs

- [Two wave-5 changes on shared code (`StepApp`, `scripted()`, the party picker, `HOOKS`)] → this change builds on
  `web-campaign-tournament`'s step presenter and party picker and merges after it; its tasks put the world screen, the
  dialogs, the saves and the DM first, so the implementer can work before the campaign's presenter is merged and do
  the places last.
- [Both wave-5 changes and `web-editor-records` change `ui-presenters` and the start menu's not-here-yet list] →
  this change's kit additions are ADDED requirements (no MODIFIED text to clash); the start menu's requirements
  (`web-shell`'s and `web-fight`'s) are MODIFIED on `web-campaign-tournament`'s text, which lands first, and this
  change empties the not-here-yet list: after it no choice of the start menu says it.
- [Two tabs on one chronicle write as two terminals do: a race on an append] → the lock and the `seq` check
  (`chronicles`' "Another writer") already refuse the loser, who refreshes and checks again; the watch makes the window
  shorter than the 1 s poll did.
- [A closed DM tab keeps the players' `D` off for a minute] → as a closed terminal does; a reconnect beats at once.
- [The watch misses a change within the stat's resolution (same size, same mtime)] → every append grows the log, a
  rewind changes its size or its mtime, and `refresh()` compares the entries themselves; the presence timer covers the
  heartbeat going stale.
- [`E` in a browser on Linux or macOS has no console of its own] → the command to run is said and copied; wave 7b
  (`web-editor-scenarios`) opens the web editor instead.
- [Speed: the world map is one `Static` redrawn on each cursor move] → the patch carries only the rows that changed
  (two, for a cursor move); `bench_ui.py --world` measures key to paint against the one-frame budget.
- [The size of the wave: about 3,200 lines of UI and 88 tests, plus the table] → smaller than `web-fight`'s; the
  tasks are ordered so each section leaves the suite green, and the change can be cut at the places (an open question).

## Migration Plan

None for data: chronicles, saves, place folders and the heartbeat open in either front end, both driving the same
`Chronicle` and `Session`. The Textual world stays the default (`uv run fight`); `--web` opts in until the cut-over.

## Open Questions

- **The DM app's server**: a server of its own (written), a route on the players' server with a DM token, or both.
- **Joining over the LAN**: one token per server (written; the DM's server has its own), or a token per device.
- **How changes reach a session**: the server's stat watch every second plus an at-once check after each session's
  event (written), a filesystem-notification package (`watchfiles`), or each world screen's own 1 s refresh as today.
- **`E` in the browser before wave 7b**: a console of its own where the system has one and the command said and copied
  elsewhere (written), always the command, or `E` refused in the browser until the web editor has worlds.
- **One pass or two**: one change (written), or `web-world` (the world screen, its dialogs, saves, the DM, the table)
  and a `web-places` change (the place fights, peace, talk, trade in peace) once the campaign's step presenter exists.

## What changed in practice

- **`HOOKS` and `FIGHT_STATE` are deleted** in a second pass (task 3.3). The world's apps define no FightLogic
  override (`PlaceApp` and `PeaceApp` are `StepApp`s over `PlaceFight` and `PeaceFight`), so the hooks left were
  FightApp's dialogs: the presenter now pushes them through its context as on the web host, and
  `FightApp.screen_of()` draws each with its screen class (`F.DIALOGS`). `FightApp` has no `__getattr__` /
  `__setattr__`, no forwarders, no `open_*()`; each of its fight bindings (`KEY_GROUPS`) is a generated action that
  runs the presenter's (`F.FIGHT_ACTIONS`, a presenter's `KY.Skip` as Textual's `SkipAction`). `StepFight.HOOKS`,
  the presenters' `hooks` / `owner_data` arguments and `owner_data()` went with them. Every adapter test, the
  screenshots' recipes and the benchmark read the fight as `app.fight`; a test that changes the presenter from
  outside an event calls `app.redrawn()` (a test helper shared with the harness takes `fight_of(app)`). The two new
  delta specs (`fight-screen`, `web-campaign-tournament`) say so.
- **The world map's pane** is a `Pane` (scroll, class `mappane`, the campaign's `.mappane` as its style: 1fr) around
  a focusable `Static` (`can_focus`, `bindings`: the four arrows); `#worldinfo` and `#entries` are panes around
  `#worldinfotext` and `#entriestext` (the layout engine draws a border for panes only). `ctrl+q` moved first in the
  world screen's bindings, where the App's own put it in Textual: the six world shots equal the committed ones (ids
  normalised) and the key reference's World table shows `^q` first.
- **Live bindings** are a descriptor (`KY.LiveBindings`): a class reads every row (the key reference, the adapter's
  screen bindings), an instance its live ones (the router, the footer, the keys screen, the adapter's
  check_action()); the adapter calls `refresh_bindings()` when an instance's live rows change, so Textual's footer
  follows (the DM view's `M`, `R`, `E`, peace's keys). A peaceful place's rows are merged into the fight's as
  Textual merges a subclass's BINDINGS (`peace.merged()`), so both footers list them in one order.
- **`Submitted`**: Enter in a text field sends it in every host; the default `on_submitted()` presses the
  presenter's own Enter binding, so the presenters that bound Enter keep working. Esc in a field moves the focus to
  its pane in the kit, but the world's dialogs with a field (the save-as name, the count, the DM form) go back on
  Esc as Textual's screens did: their `leave_field()` runs their Esc action.
- **Progress workers** get `stopped` as a second argument when they take two (`watch.call_worker()`), so
  `web-editor-records`' one-argument workers are untouched. The harness's `stopped()` follows a generation per
  worker name.
- **The watch** is `fights.present.watch.Watches` in every host; the web server's `ChronicleWatch` has every other
  session look right after a session's event and all of them once a second. `Session.tab_attached()` counts a
  session's tabs and sends `Attached` to its stack when the first comes or the last goes. `launch()` answers None on
  a host that started nothing (the web host off Windows), and the world screen then says the command and copies it.
- **The dialogs' Textual screens** keep their names (`JournalScreen`, `TradeScreen`, `DMFormScreen`, `LoadScreen`
  ...) as `F.ViewModal` subclasses built from a presenter or its old arguments, registered in `F.DRAWN` for the apps'
  `screen_of()`; the key reference reads them unchanged. `PeaceApp` and `FightSaves` keep Textual wrappers for the
  peace and save keys that step aside under a dialog (an app-level Textual binding fires under a modal screen).
- **The tests** moved through `loop_scripts.world_scripted()` (App.run() of a PresenterApp on a Harness, as
  `flow_scripted()` did for the runs), so most bodies kept their shape; ten stay in Textual (the design's seven,
  with the trade arrows, the DM form and `fight --dm`, plus `tests/test_world_adapter.py`'s kit parity). The DM
  form's choices carry their values as text (`str(value)`), so a test sets `value = "painkillers"` as before.
- **"Into the bar and back"** uses `tests/tavern.py`'s party (Aida Grassi, Zoie Ross), not Pete Rammer.
- **Parity**: the world screen at three sizes, the DM view, the overlay off, the journal, the DM menu, the DM form
  and its select open, the save-as name, the Load screen and its question, the DM app with the party in a place, the
  tend screen and a peaceful place in peace are cell for cell (`tests/test_world_parity.py`), and in the second pass
  the danger overlay rated (the fake rater; the web side's results filled in by hand, its session having no loop for
  the worker), the trade panel's count screen, the partner list (a party of three), the talk screen with a greyed
  choice and the brawl. The talk screen's list had no focus style of its own: Textual drew FightApp's
  `OptionList:focus` border there, so `Talk` now names it (`FD.LIST_FOCUS`), as the fight's dialogs do.
- **Speed (second pass)**: the world screen's view is asked for four times a key, and each drew the whole map:
  `WorldScreen.memo()` keeps its texts while the chronicle's state, world and last entry hold (the party lines also
  while the sheets' mtimes hold), and the map is drawn without its cursor once, the cursor put on it per move
  (`text.with_cursor()`, checked cell for cell against `world_map_text(cursor=)`). A dialog's backdrop blends each
  colour once (`render.draw_backdrop()`), which was most of the trade panel's host time. Numbers in the roadmap's
  "Wave 5b: the numbers".
