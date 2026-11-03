## MODIFIED Requirements

### Requirement: The start menu's tournaments and campaigns in the browser

In the start menu, New tournament and New campaign (their pickers, then the choice) and Resume of a tournament's or a
campaign's folder SHALL open the run in the same tab; when the run ends (quit on its bracket, campaign screen or
fight, or Esc on the party picker) the start menu SHALL come back with its resume list read again, and a setup error
SHALL come back as the menu's message line.

#### Scenario: A cup from the menu

- **WHEN** in the start menu New tournament is opened, the Back Alley Cup is chosen, and ctrl+q is pressed on its
  bracket
- **THEN** the bracket was shown with auto-play paused, and the start menu's home is back with the Back Alley Cup at
  the top of its Resume list

#### Scenario: A campaign to resume

- **WHEN** a campaign's folder whose second step is in progress is resumed from the start menu
- **THEN** that step's fight reopens as it was saved, and after its outcome Enter shows the campaign screen with both
  steps in the story

#### Scenario: Esc on the party picker

- **WHEN** New campaign is chosen in the start menu and Esc is pressed on the party picker
- **THEN** the start menu is back and no campaign folder was written in the logs folder

### Requirement: The runs drawn as Textual draws them

For the bracket, the party picker, the campaign screen and a match's and a step's fight, the layout engine's
rectangles SHALL equal the regions Textual gave their widgets, and the renderer's cells SHALL equal Textual's screen
cell for cell (character, colours, bold, italic, underline, reverse, strike), both as frozen in `tests/__snapshots__/`
before Textual was removed: the Back Alley Cup's bracket after its first match at 160×45, 120×40 and 100×30, and with
its countdown line; the Round Robin Cup's table and matchday 2; a knockout of 32 participants (five stages) at 100×30,
its row cut at the pane's edge; Fixture Night's party picker with one fighter picked and a message; its campaign
screen after the first step with a dead fighter struck through, and after the ending; a match's fight with its
sub-title, and its sides screen after a locked side was refused; a step's fight at its outcome.

#### Scenario: The bracket at three sizes

- **WHEN** the Back Alley Cup's bracket after its first match is drawn at 160×45, 120×40 and 100×30
- **THEN** at each size every component's rectangle and every cell of the screen equal the frozen ones

#### Scenario: A bracket wider than its pane

- **WHEN** a knockout of 32 participants (five stages) is drawn at 100×30
- **THEN** the stages that fit are drawn and the next is cut at the pane's border, every cell equal to the frozen one

#### Scenario: The dead struck through

- **WHEN** Fixture Night's campaign screen is drawn at 160×45 after a first step in which Wolf died
- **THEN** Wolf's line is struck through and dim with "dead", and every cell equals the frozen one

## REMOVED Requirements

### Requirement: The compatibility layer shrinks

**Reason**: `FightPresenter.HOOKS`, `StepFight.HOOKS`, `FIGHT_STATE` and the forwarding existed for the Textual
subclasses of `FightApp` (`MatchApp`, `StepApp`, `PlaceApp`, `PeaceApp`); the cut-over deletes them, so the layer is
deleted whole, as the requirement foresaw.

**Migration**: What a match, a step, a place or a peaceful place does differently lives in its presenter
(`MatchFight`, `StepFight` and the world's place and peace presenters), overriding the fight presenter's methods.

### Requirement: The runs' tests on the presenters, counted

**Reason**: The count compared the harness tests plus the adapter's `tui_fight` tests with the Textual suite before
wave 5; the adapter's tests and the marker are deleted with Textual.

**Migration**: The runs' tests stay on the presenter harness, unmarked; the counts recorded in `docs/dev/testing.md`
stay as history.

### Requirement: Tournaments and campaigns at parity

**Reason**: Parity was the gate for leaving Textual; the cut-over closes it, and the Textual runs and the Textual half
of `tests/bench_ui.py` are gone.

**Migration**: The cells are held by the frozen references (`The runs drawn as Textual draws them`), the browser by the
runs' smoke tests (`web-app`: A browser smoke test per screen), and the speed by `tests/bench_ui.py`'s web rows against
the Textual figures kept in `docs/dev/web.md`.

### Requirement: Tournaments and campaigns in the browser

**Reason**: Its text and scenarios were about `fight --web` and the screens not yet in the web version; with the web the only front end and every screen in it, the requirement is restated without them.

**Migration**: "Tournaments and campaigns served by `fight`" (below).

### Requirement: The runs' logic free of Textual

**Reason**: It required `fights.ui.fight.tournament` and `fights.ui.fight.campaign` to re-export the moved names; `src/fights/ui/` is deleted.

**Migration**: "The runs' logic in `fights.present`" (below); importers use `fights.present`.

## ADDED Requirements

### Requirement: Tournaments and campaigns served by `fight`

`uv run fight` SHALL play in a browser tab, through the web host, `--tournament NAME|PATH`, `--campaign NAME|PATH` and
`--resume` of a tournament's or a campaign's folder: the bracket and its matches, or the party picker (a new
campaign), the campaign screen and its steps, with the fight's flags (`--auto`, `--seed`, `--delay`, `--motion`,
`--callouts`, `--auto-place`, `--env`, `--tiles`, `--no-log`), and the errors `fight` gives (an unknown file, an
`--auto` name that isn't a participant) on stderr with its exit status, before anything is served. The program SHALL
end when the run is quit (ctrl+q on the bracket, the campaign screen or a fight, Esc on the party picker).

#### Scenario: A cup in a tab

- **WHEN** `fight --no-browser --port 8766 --tournament "Back Alley Cup" --auto-place --delay 0` runs and a client
  connects at 160×45
- **THEN** the first screen is the Back Alley Cup's bracket, with the "Bracket (b)" pane titled "Back Alley Cup (b)",
  the first semifinal marked next, and the message line "Auto-play paused: Enter plays the next match, p resumes"

#### Scenario: From the bracket to a match and back

- **WHEN** in that tab Enter is pressed on the bracket, every foe of the match is put down so its outcome comes, and
  Enter is pressed after the outcome
- **THEN** the match's fight screen was shown with the sub-title starting "Semifinal · Match 1 of 2", and the bracket
  is back with that match's winner marked `✓` and the second semifinal next

#### Scenario: A campaign in a tab

- **WHEN** `fight --no-browser --campaign "Fixture Night"` runs, a client connects, Aida Grassi and Wolf are added
  with `space` and Enter is pressed
- **THEN** the campaign screen is shown with "No steps played yet.", the party Aida Grassi and Wolf at full HP, and
  "Next: Dogs in the Alley"

#### Scenario: An unknown cup

- **WHEN** `fight --no-browser --tournament "No Such Cup"` runs
- **THEN** the error `fight` gives for an unknown tournament is on stderr, the exit status is non-zero, and nothing
  listens on a port

### Requirement: The runs' logic in `fights.present`

The bracket's, the match's, the party picker's, the campaign screen's and the step's presenters (`Bracket`,
`MatchFight`, `Party`, `Campaign`, `StepFight`), the runs' text helpers, their set-up from the command line's or the
start menu's arguments and their flows (`TournamentFlow`, `CampaignFlow`) SHALL live in `fights.present` and load no
`textual` module, and every module of `src/`, `tests/` and `docs/manual/` SHALL import them from there.

#### Scenario: A match in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.tournament`, starts the Back Alley Cup in a
  `tmp_path` folder and runs its flow in a web session at 160×45 to the first match, then plays a jab with `x`
- **THEN** the match's log ends with the jab's lines, and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: The helpers' one home

- **WHEN** `docs/manual/screenshots.py` and the tests are searched for `fighter_line` and `bracket_text`
- **THEN** each import of them is from `fights.present.campaign` or `fights.present.tournament`
