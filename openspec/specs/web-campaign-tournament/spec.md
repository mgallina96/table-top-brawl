# web-campaign-tournament Specification

## Purpose
TBD - created by archiving change web-campaign-tournament. Update Purpose after archive.
## Requirements
### Requirement: Tournaments and campaigns in the browser

`uv run fight --web` SHALL play in a browser tab, through the web host, what `uv run fight` plays in the terminal for
`--tournament NAME|PATH`, `--campaign NAME|PATH` and `--resume` of a tournament's or a campaign's folder: the bracket
and its matches, or the party picker (a new campaign), the campaign screen and its steps, with the fight's flags
(`--auto`, `--seed`, `--delay`, `--motion`, `--callouts`, `--auto-place`, `--env`, `--tiles`, `--no-log`) as `fight`
reads them, and the errors `fight` gives (an unknown file, an `--auto` name that isn't a participant) on stderr with
its exit status. The program SHALL end when the run is quit (ctrl+q on the bracket, the campaign screen or a fight, Esc
on the party picker).

#### Scenario: A cup in a tab

- **WHEN** `fight --web --no-browser --port 8766 --tournament "Back Alley Cup" --auto-place --delay 0` runs and a
  client connects at 160×45
- **THEN** the first screen is the Back Alley Cup's bracket, with the "Bracket (b)" pane titled "Back Alley Cup (b)",
  the first semifinal marked next, and the message line "Auto-play paused: Enter plays the next match, p resumes"

#### Scenario: From the bracket to a match and back

- **WHEN** in that tab Enter is pressed on the bracket, every foe of the match is put down so its outcome comes, and
  Enter is pressed after the outcome
- **THEN** the match's fight screen was shown with the sub-title starting "Semifinal · Match 1 of 2", and the bracket
  is back with that match's winner marked `✓` and the second semifinal next

#### Scenario: A campaign in a tab

- **WHEN** `fight --web --no-browser --campaign "Fixture Night"` runs, a client connects, Aida Grassi and Wolf are added
  with `space` and Enter is pressed
- **THEN** the campaign screen is shown with "No steps played yet.", the party Aida Grassi and Wolf at full HP, and
  "Next: Dogs in the Alley"

#### Scenario: A world still waits

- **WHEN** `fight --web --world "Ashford"` runs
- **THEN** it prints "Ashford isn't in the web version yet: run `uv run fight` for it" and exits with status 1

### Requirement: The start menu's tournaments and campaigns in the browser

The web start menu SHALL open a tournament or a campaign in the same tab, as in the terminal, from New tournament and
New campaign (their pickers, then the choice) and from Resume of a tournament's or a campaign's folder; when the run ends (quit on its bracket,
campaign screen or fight, or Esc on the party picker) the start menu SHALL come back with its resume list read again,
and a setup error SHALL come back as the menu's message line.

#### Scenario: A cup from the menu

- **WHEN** in the web start menu New tournament is opened, the Back Alley Cup is chosen, and ctrl+q is pressed on its
  bracket
- **THEN** the bracket was shown with auto-play paused, and the start menu's home is back with the Back Alley Cup at
  the top of its Resume list

#### Scenario: A campaign to resume

- **WHEN** a campaign's folder whose second step is in progress is resumed from the web start menu
- **THEN** that step's fight reopens as it was saved, and after its outcome Enter shows the campaign screen with both
  steps in the story

#### Scenario: Esc on the party picker

- **WHEN** New campaign is chosen in the web start menu and Esc is pressed on the party picker
- **THEN** the start menu is back and no campaign folder was written in the logs folder

### Requirement: The runs' logic free of Textual

The runs' logic SHALL live in `fights.present` and load no `textual` module: the bracket's, the match's, the party
picker's, the campaign screen's and the step's presenters (`Bracket`, `MatchFight`, `Party`, `Campaign`,
`StepFight`), the runs' text helpers, their set-up from the command line's or the start menu's arguments and their
flows (`TournamentFlow`, `CampaignFlow`). `fights.ui.fight.tournament` and `fights.ui.fight.campaign` SHALL re-export every name another
module of `src/` or `docs/manual/` imports from them.

#### Scenario: A match in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.tournament`, starts the Back Alley Cup in a
  `tmp_path` folder and runs its flow in a web session at 160×45 to the first match, then plays a jab with `x`
- **THEN** the match's log ends with the jab's lines, and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: The old names still work

- **WHEN** a test reads `fights.ui.fight.campaign.fighter_line`, `StepRun`, `fight_app`, `resumed_app`, `PartyApp`,
  `PartyScreen`, `CAMPAIGN_CSS` and `fights.ui.fight.tournament.bracket_text`, `fighter_hp`, `screen_options`
- **THEN** each is defined, and the text helpers are the objects of `fights.present.campaign` and
  `fights.present.tournament` of the same name

### Requirement: The bracket's clock through the context

The bracket's automatic start SHALL be a timer of the context (`max(countdown, MIN_TIMER)` seconds) and its countdown
line a one-second timer set again at each tick, showing the whole seconds left; both SHALL be cancelled when auto-play
is paused, when a key other than Enter and `p` is pressed while armed, and when the bracket exits. A match's
unattended return to the bracket SHALL be a timer of the context (`max(delay × RETURN_FACTOR, MIN_TIMER)` seconds)
that goes back only if the match is still unattended when it falls due.

#### Scenario: The countdown on the harness's clock

- **WHEN** the bracket of a two-participant tournament with both on the AI is in the harness, `p` is pressed and the
  clock is advanced 2.2, then 2.8 seconds
- **THEN** after `p` the line says "All on the AI: the next match starts in 5 s (any key pauses, Enter starts it
  now)", after 2.2 seconds "... starts in 3 s ...", and after 5 seconds the bracket has exited with "play"

#### Scenario: A key pauses it

- **WHEN** the countdown is armed and `s` is pressed
- **THEN** the Still in pane has the focus, no timer named "start" or "tick" is pending, and the line says "Auto-play
  paused: Enter plays the next match, p resumes"

#### Scenario: Taken back before the return

- **WHEN** an unattended match reaches its outcome and, before its return timer falls due, `A` hands one participant
  back to the player
- **THEN** when the clock passes the timer the match is still shown, and Enter goes back to the bracket

### Requirement: The compatibility layer shrinks

The compatibility layer SHALL be gone: no fight presenter SHALL have `HOOKS`, `fights.fight` SHALL have no
`FIGHT_STATE`, `fight_hooks()` or `forward_hooks()`, and no `FightApp` class SHALL forward a name to its presenter
(`__getattr__`, `__setattr__`). A `FightApp`'s bindings SHALL run the presenter's actions, its dialogs SHALL be pushed
by the presenter through its context and drawn by the app's `screen_of()`, and every override of the fight's logic
SHALL be a presenter's (a match's `MatchFight`, a step's `StepFight`, a world's place `PlaceFight`).

#### Scenario: Every hook has an override

- **WHEN** a test collects every subclass of `FightApp` in `src/` and the methods each defines
- **THEN** none of them defines `record_step`, `action_keep_going`, `action_pause_auto`, `action_sides`, `finish` or
  `finish_scenario`, and `StepFight` and `PlaceFight` define `record_step`

#### Scenario: No compatibility layer left

- **WHEN** a test looks at `FightPresenter`, `MatchFight`, `StepFight`, `fights.fight` and every `FightApp` class
- **THEN** none has `HOOKS`, `FIGHT_STATE`, `fight_hooks` or `forward_hooks`, no `FightApp` class defines
  `__getattr__`, `__setattr__` or an `open_*` dialog method, `app.board` on a match's app raises `AttributeError`,
  and the app draws the presenter's sides screen with `SidesScreen`

#### Scenario: A place still records through its override

- **WHEN** a world's place fight (`PlaceApp`) reaches its outcome under the adapter
- **THEN** `PlaceFight.record_step()` is the one called, and the chronicle records the place with the people of the
  place

### Requirement: The runs drawn as Textual draws them

The runs' screens SHALL be drawn as Textual draws them: for the bracket, the party picker, the campaign screen and a
match's and a step's fight, the layout engine's rectangles SHALL equal the regions Textual gives their widgets under
the adapter, and the renderer's cells SHALL equal
Textual's screen cell for cell (character, colours, bold, italic, underline, reverse, strike): the Back Alley Cup's
bracket after its first match at 160×45, 120×40 and 100×30, and with its countdown line; the Round Robin Cup's table
and matchday 2; a knockout of 32 participants (five stages) at 100×30, its row cut at the pane's edge; Fixture
Night's party picker with one fighter picked and a message; its campaign screen after the first step with a dead
fighter struck through, and after the ending; a match's fight with its sub-title, and its sides screen after a locked
side was refused; a step's fight at its outcome.

#### Scenario: The bracket at three sizes

- **WHEN** the Back Alley Cup's bracket after its first match is drawn at 160×45, 120×40 and 100×30
- **THEN** at each size every component's rectangle and every cell of the screen equal Textual's

#### Scenario: A bracket wider than its pane

- **WHEN** a knockout of 32 participants (five stages) is drawn at 100×30
- **THEN** the stages that fit are drawn and the next is cut at the pane's border, every cell equal to Textual's

#### Scenario: The dead struck through

- **WHEN** Fixture Night's campaign screen is drawn at 160×45 after a first step in which Wolf died
- **THEN** Wolf's line is struck through and dim with "dead", and every cell equals Textual's

### Requirement: The runs' tests on the presenters, counted

The runs' screens' tests SHALL run on the presenter harness: the `tui_fight` tests of the tournament's screens (the
bracket and a match: 50 on 2026-11-03) and the campaign's (the party picker, the campaign screen and a step: 12), one for one, except the adapter
tests that prove what only Textual runs (6, named in the design), which keep `tui_fight`. Per screen, the tests on the
harness plus the adapter tests SHALL be at least as many as before, and `docs/dev/testing.md` SHALL record both counts
per screen. The loop helpers the world's tests import from `test_campaign_screens` SHALL keep working.

#### Scenario: The counts hold

- **WHEN** the tests are collected after the change
- **THEN** the tournament's harness tests plus its `tui_fight` tests are at least 50, the campaign's at least 12, and
  the harness tests carry no `tui_*` marker

#### Scenario: The world's tests import as before

- **WHEN** `tests/test_world_screens.py` is collected and run
- **THEN** `from test_campaign_screens import argv, pick, scripted, text_of, win_step` succeeds and its tests pass

### Requirement: Tournaments and campaigns at parity

The bracket, a match, the party picker, the campaign screen and a step SHALL be at parity in the browser: their cells
equal Textual's (the parity test), their behaviour that of their harness tests, browser smoke tests driving them with
keys, a side-by-side page of the manual's `bracket`, `bracket-round-robin` and `campaign-screen` recipes signed off by
the user, and their speed within the roadmap's budget against Textual's. `tests/bench_ui.py --campaign-tournament`
SHALL measure, median and p95, start-up to the bracket's first paint, key to paint for `a` on the bracket and `right`
on a round robin's matchday, Enter on the bracket to the match's first paint, start-up to the campaign screen's first
paint and Enter there to the slot screen's, printed beside the budget for Textual and the web. No test SHALL assert
the timings.

#### Scenario: A cup in Chromium

- **WHEN** the Back Alley Cup is open in Chromium (Playwright), and `a`, `down`, then Enter are pressed on the bracket
- **THEN** the paints show the first fighter's "AI" in the Still in list, the highlight on the second, then the first
  semifinal's fight screen

#### Scenario: A campaign in Chromium

- **WHEN** Fixture Night is started in Chromium, `space`, `down`, `space` and Enter are pressed on the party picker,
  then Enter on the campaign screen and Enter on the slot screen
- **THEN** the paints show the party filling "1 of 2" then "2 of 2", the campaign screen, the slot screen titled "Dogs
  in the Alley: fill the slots", then the step's fight

#### Scenario: The runs' rows

- **WHEN** `uv run python tests/bench_ui.py --campaign-tournament` runs with Chromium available
- **THEN** it prints a row each for the bracket's start-up, `a`, `right`, the match's start, the campaign screen's
  start-up and the slot screen, for Textual and for the web

