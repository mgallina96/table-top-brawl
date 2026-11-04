## MODIFIED Requirements

### Requirement: A program goes on after a screen ends

A `Program` SHALL be able to say what follows when its last screen exits (`next(value)`: a presenter to show, or None
to end the program), so one tab can play the start menu, what it chose, and the menu again. A run of several screens
(a tournament's bracket and matches, a campaign's party picker, campaign screen and steps) SHALL be a flow with
`first()` and `next(value)` of its own, which the program hands over to until it gives None and then takes the screen
back. The web host SHALL ask the program on every exit; the Textual hosts SHALL keep running one app per screen as
before, a flow's screens included (a fight presenter in its fight app, any other presenter in a presenter app).

#### Scenario: From the menu to a fight and back

- **WHEN** the play loop's start menu exits with a fight's choice of two sheets on `alley.json`, and that fight exits
- **THEN** the loop gives the fight's presenter, then the start menu's home with its resume list read again

#### Scenario: From the menu to a cup and back

- **WHEN** the play loop's start menu exits with the Back Alley Cup's choice, the bracket exits with "play", the match
  exits with "bracket", and the bracket exits with None
- **THEN** the loop gives the bracket, the first semifinal's `MatchFight`, the bracket again, then the start menu's
  home with the cup at the top of its resume list

#### Scenario: The same flow in Textual

- **WHEN** `fight --tournament "Back Alley Cup"` runs in the terminal with scripted apps, Enter on the bracket and
  ctrl+q on the match
- **THEN** the apps run are a `TournamentApp` then a `MatchApp`, each over the presenter the tournament's flow gave
