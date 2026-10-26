## MODIFIED Requirements

### Requirement: Playing a tournament

`fight.py --tournament NAME|PATH` SHALL open the tournament's bracket screen (a file, else a tournament under
`--tournaments DIR`, default `data/tournaments/`, by file stem or name, any case), with `--seed N` overriding the
file's seed and `--auto NAME` (repeatable, a participant's or a team member's name) starting fighters on the AI. For a
knockout, and for a round robin's playoff, the bracket screen SHALL show every round so far as a column of matches
(the two entrants, the winner marked, how the match was won, a walkover said as such), the next match highlighted.
For a round robin's matchdays it SHALL show the table (rank, entrant, played, won, lost, points; with a playoff, a
line under the last entrant that goes through) beside the current matchday's matches (the next one highlighted) and
its bye. Beside it SHALL be each fighter still in with their HP and who controls them (you or the AI), prefixed with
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

### Requirement: A tournament match in the fight screen

A tournament match SHALL play as a scenario fight of the round's scenario with the two entrants' fighters in its slots,
with the sub-title starting with the stage ("Round 1 of 3", "Semifinal", "Final", "Matchday 2 of 5") and the match
("Match 2 of 4"), and the intro naming the two entrants ("Night Shift vs The Pack"). At its outcome the fight screen
SHALL log it as for a scenario and offer "Enter: back to the bracket"; `K` (keep going) SHALL be refused with "A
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
