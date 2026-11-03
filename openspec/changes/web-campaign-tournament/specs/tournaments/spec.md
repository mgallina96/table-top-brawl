## ADDED Requirements

### Requirement: The bracket and a match run on presenters, as before

The bracket screen and a tournament's match SHALL run on presenters (`Bracket`, `MatchFight`) through the Textual
adapter, with every key, message, sub-title, file written and result of the tournament and fight-screen requirements
unchanged: the bracket's `enter`, `a`, `A`, `p`, `left` / `right` (a round robin's only), its panel keys `b` and `s`,
ctrl+q and `?`; the countdown and its pause by any key but Enter and `p`; a match's referee, round limit, high-risk
extra rounds, recorded result, refused undo and `K`, Enter back to the bracket, unattended return, and control saved
at once with the participants' sides locked. `TournamentApp` and `MatchApp` SHALL keep their constructors, `run()`,
`ready` and the attributes other modules and the tests read. The manual's `bracket` and `bracket-round-robin`
screenshots, shot again, SHALL be the same as before the change, their generated ids aside.

#### Scenario: After a match, as before

- **WHEN** the Back Alley Cup's first semifinal is won by its first entrant in the harness and Enter is pressed after
  its outcome
- **THEN** the bracket shows that entrant marked `✓` with how it was won under the match (`HOW_WON`), the second
  semifinal marked next, and the tournament's state records the winner and the statuses

#### Scenario: A locked side

- **WHEN** in a match the sides screen is opened with `g` and a participant's side field is changed to `green`
- **THEN** a warning says "sides are set by the match", the field reads the participant's side again, and ticking
  that participant's AI box saves the control in the tournament at once

#### Scenario: Matchdays only in a round robin

- **WHEN** the Back Alley Cup's bracket and the Round Robin Cup's are each shown and `right` is pressed
- **THEN** the knockout's bracket is unchanged and its footer and keys screen list no "Matchday after", and the round
  robin's shows matchday 2 with its pairs

#### Scenario: The bracket's pictures

- **WHEN** `docs/manual/screenshots.py --only bracket bracket-round-robin` runs after the change
- **THEN** every SVG equals the committed one once their generated ids are normalised
