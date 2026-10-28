## MODIFIED Requirements

### Requirement: A tournament match in the fight screen

A tournament match SHALL play as a scenario fight of the round's scenario with the two entrants' fighters in its slots,
with the sub-title starting with the stage ("Round 1 of 3", "Semifinal", "Final", "Matchday 2 of 5") and the match
("Match 2 of 4"), and the intro naming the two entrants ("Night Shift vs The Pack"). A high-risk match's sub-title SHALL
add " · high risk" after the stage, and its intro SHALL say "High risk: everyone fights to the death, and each fighter
has <N> more turn(s) after the outcome." with N its extra turns in words ("one more turn", "two more turns"). At its
outcome the fight screen SHALL log it as for a scenario; in a high-risk match it SHALL then, at the start of each
extra round, log "High risk: <N> more turn(s) each before the match ends." with N the extra rounds left, this one
included, in words ("High risk: one more turn each before the match ends.", "High risk: two more turns each before
the match ends."), and play it (see the tournaments spec, "High-risk rounds"; Act and Dry run stay enabled, `K` stays
refused); when the last is over it SHALL log "The extra round is over." (one extra turn) or "The extra rounds are
over." (more) and end the match. At the end of a match the fight screen SHALL offer "Enter: back to the
bracket"; `K` (keep going) SHALL be refused with "A
tournament match ends at its outcome". A match decided by the tiebreak SHALL log the referee's call as its outcome. A
walkover SHALL never open the fight screen. Control SHALL stay free in a match: `A` and the sides screen hand any
fighter to the AI or take them back at any moment, as in any fight, and each change to a tournament fighter SHALL be
saved in the tournament at once; the sides screen SHALL refuse to change a tournament fighter's side ("sides are set
by the match").

#### Scenario: No keeping going

- **WHEN** a tournament match has its outcome and the player presses `K`
- **THEN** the fight doesn't go on, and the warning says a tournament match ends at its outcome

#### Scenario: A team match

- **WHEN** a match of two teams of two opens
- **THEN** the four fighters stand in the scenario's four slots, each team on its side, and the sub-title starts with
  the matchday and the match

#### Scenario: The extra round in the fight screen

- **WHEN** a high-risk duel with one extra turn has its outcome on red's turn, with blue down
- **THEN** the log says "High risk: one more turn each before the match ends.", blue's turn is skipped, red plays one
  more turn, then the log says "The extra round is over." and Enter goes back to the bracket

#### Scenario: Two extra rounds in the fight screen

- **WHEN** a high-risk duel with two extra turns has its outcome on red's turn, with blue down
- **THEN** the intro said "each fighter has two more turns after the outcome", the log says "High risk: two more turns
  each before the match ends.", blue is skipped and red plays, the log says "High risk: one more turn each before the
  match ends.", blue is skipped and red plays, then the log says "The extra rounds are over."

#### Scenario: Quit during the extra round

- **WHEN** the player quits a high-risk match with two extra turns during its first extra round and resumes the
  tournament
- **THEN** the match reopens in that extra round with the same fighters still to play, then plays the second, and its
  result is recorded only when the second is over

### Requirement: Unattended AI tournaments

A tournament SHALL start with auto-play paused, and whether auto-play is paused SHALL carry over from the bracket into
each match (`p` on the bracket, `p` in a match) and from the match back to the bracket, for the whole run. Unless
auto-play is paused, when both participants of the next match are played by the AI, the bracket screen SHALL start the
match by itself at the end of a countdown of five seconds shown under the bracket, and the match SHALL go back to the bracket by itself after its outcome (after its last extra round in a high-risk match) unless
the player took control of either participant during it, so a tournament of only AI participants runs to its winner
with one `p`; any key but Enter and `p` SHALL pause auto-play while the automatic start is armed. While auto-play is
paused, a match SHALL start paused, and SHALL wait for Enter after its outcome before going back to the bracket.

#### Scenario: All on auto

- **WHEN** a two-participant tournament has both participants on auto and the player presses `p` on the bracket
- **THEN** it plays its only match and shows the winner with no other key pressed, auto-play still running

#### Scenario: A countdown before the match

- **WHEN** auto-play runs and every fighter of the next match is on the AI
- **THEN** the bracket counts down "the next match starts in 5 s" before it starts it, and any key but Enter pauses it

#### Scenario: A tournament starts paused

- **WHEN** a tournament starts with every participant on the AI
- **THEN** the bracket says "Auto-play paused: Enter plays the next match, p resumes" and nothing starts by itself

#### Scenario: Paused carries into the match

- **WHEN** auto-play is paused on the bracket and the player presses Enter
- **THEN** the match starts with auto-play paused (the log says "Auto-play is paused: p resumes, . plays one turn"),
  and after its outcome it waits for Enter, even with both participants on the AI; the bracket is paused again

#### Scenario: Pausing in a match carries to the bracket

- **WHEN** auto-play runs and the player presses `p` during a match
- **THEN** after the match the bracket is paused and doesn't start the next match by itself

#### Scenario: Taking control stops the automatic start

- **WHEN** both participants of the next match are on the AI and the player presses `a` on one of them at the bracket
- **THEN** the match doesn't start by itself, and Enter starts it with that participant played by the player

#### Scenario: Side locked, AI free

- **WHEN** during a match the player opens the sides screen, toggles a participant's AI and tries to move them to the
  other side
- **THEN** the AI toggle is kept and saved in the tournament, and the side change is refused with "sides are set by the
  match"

#### Scenario: Unattended through the extra rounds

- **WHEN** auto-play runs and a high-risk match with two extra turns between two AI participants has its outcome
- **THEN** both extra rounds play by themselves and only then does the match go back to the bracket
