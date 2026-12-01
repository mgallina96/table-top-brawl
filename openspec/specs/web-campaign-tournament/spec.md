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

### Requirement: The runs' loop helpers

The loop helpers the world's tests import from `test_campaign_screens` SHALL keep working.

#### Scenario: The world's tests import as before

- **WHEN** `tests/test_world_screens.py` is collected and run
- **THEN** `from test_campaign_screens import argv, pick, scripted, text_of, win_step` succeeds and its tests pass

