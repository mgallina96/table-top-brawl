## MODIFIED Requirements

### Requirement: Playing a tournament

`fight.py --tournament NAME|PATH` SHALL open the tournament's bracket screen (a file, else a tournament under
`--tournaments DIR`, default `data/tournaments/`, by file stem or name, any case), with `--seed N` overriding the
file's seed and `--auto NAME` (repeatable, a participant's or a team member's name) starting fighters on the AI. For a
knockout, and for a round robin's playoff, the bracket screen SHALL show every round so far as a column of matches
(the two entrants, the winner marked, how the match was won, a walkover said as such), the next match highlighted,
and every round, matchday or playoff round that is high risk SHALL have " · high risk" after its title.
For a round robin's matchdays it SHALL show the table (rank, entrant, played, won, lost, points; with a playoff, a
line under the last entrant that goes through) beside one matchday: the current one's matches (the next one
highlighted) and its bye; left and right SHALL step to the matchdays before (their results) and after (their pairs
and bye as the schedule fixed them). Beside it SHALL be each fighter still in with their HP and who controls them (you or the AI), prefixed with
their team in a team tournament. Enter SHALL play the next match, `a` SHALL hand the selected fighter to the AI or take
them back, `A` SHALL do it for everyone (all to the AI, else all back to the player), `p` SHALL pause or resume
auto-play, and `q` SHALL quit, the state saved. `--resume` with a tournament folder SHALL open its bracket, or its
unfinished match.

#### Scenario: Start

- **WHEN** the player runs `uv run fight --tournament back_alley_cup`
- **THEN** the bracket screen shows round 1's drawn matches with the first one highlighted

#### Scenario: After a match

- **WHEN** a match's outcome comes and the player presses Enter
- **THEN** the bracket screen is back, with that match's winner marked and the next match highlighted

#### Scenario: A round robin's table

- **WHEN** the player starts a round robin of four and plays matchday 1's first match
- **THEN** the bracket screen shows the table with the winner on one point at the top, and matchday 1's second match
  highlighted

#### Scenario: Teams in the list

- **WHEN** a team tournament's bracket screen opens
- **THEN** the fighters' list shows each fighter as "<team> · <fighter>" with their HP and who controls them

#### Scenario: A high-risk final on the bracket

- **WHEN** a knockout whose final is high risk reaches its final
- **THEN** the bracket's last column is titled "Final · high risk"

### Requirement: A tournament match in the fight screen

A tournament match SHALL play as a scenario fight of the round's scenario with the two entrants' fighters in its slots,
with the sub-title starting with the stage ("Round 1 of 3", "Semifinal", "Final", "Matchday 2 of 5") and the match
("Match 2 of 4"), and the intro naming the two entrants ("Night Shift vs The Pack"). A high-risk match's sub-title SHALL
add " · high risk" after the stage, and its intro SHALL say "High risk: everyone fights to the death, and each fighter
has one more turn after the outcome." At its outcome the fight screen SHALL log it as for a scenario; in a high-risk
match it SHALL then log "High risk: one more turn each before the match ends.", play the extra round (see the
tournaments spec, "High-risk rounds"; Act and Dry run stay enabled, `K` stays refused) and, when it is over, log "The
extra round is over." and end the match. At the end of a match the fight screen SHALL offer "Enter: back to the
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

- **WHEN** a high-risk duel's outcome comes on red's turn, with blue down
- **THEN** the log says "High risk: one more turn each before the match ends.", blue's turn is skipped, red plays one
  more turn, then the log says "The extra round is over." and Enter goes back to the bracket

#### Scenario: Quit during the extra round

- **WHEN** the player quits a high-risk match during its extra round and resumes the tournament
- **THEN** the match reopens in its extra round with the same fighters still to play, and its result is recorded only
  when that round is over

### Requirement: Unattended AI tournaments

A tournament SHALL start with auto-play paused, and whether auto-play is paused SHALL carry over from the bracket into
each match (`p` on the bracket, `p` in a match) and from the match back to the bracket, for the whole run. Unless
auto-play is paused, when both participants of the next match are played by the AI, the bracket screen SHALL start the
match by itself at the end of a countdown of five seconds shown under the bracket, and the match SHALL go back to the bracket by itself after its outcome (after its extra round in a high-risk match) unless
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
