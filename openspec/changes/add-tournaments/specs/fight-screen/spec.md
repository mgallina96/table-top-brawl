## ADDED Requirements

### Requirement: Playing a tournament

`fight.py --tournament NAME|PATH` SHALL open the tournament's bracket screen (a file, else a tournament under
`--tournaments DIR`, default `data/tournaments/`, by file stem or name, any case), with `--seed N` overriding the
file's seed and `--auto NAME` (repeatable) starting participants on the AI. The bracket screen SHALL show every
round so far as a column of matches (the two names, the winner marked, how the match was won), the next match
highlighted, and each remaining participant's HP and who controls them (you or the AI); Enter SHALL play the next
match, `a` SHALL hand the selected participant to the AI or take them back, `A` SHALL do it for everyone (all to the
AI, else all back to the player), and `q` SHALL quit, the state saved.
`--resume` with a tournament folder SHALL open its bracket, or its unfinished match.

#### Scenario: Start

- **WHEN** the player runs `uv run fight --tournament back_alley_cup`
- **THEN** the bracket screen shows round 1's drawn matches with the first one highlighted

#### Scenario: After a match

- **WHEN** a match's outcome comes and the player presses Enter
- **THEN** the bracket screen is back, with that match's winner marked and the next match highlighted

### Requirement: A tournament match in the fight screen

A tournament match SHALL play as a scenario fight of the round's scenario with the two participants in its slots, with
the sub-title starting with the stage ("Round 1 of 3", "Semifinal", "Final") and the match ("Match 2 of 4"). At its
outcome the fight screen SHALL log it as for a scenario and offer "Enter: back to the bracket"; `K` (keep going) SHALL
be refused with "A tournament match ends at its outcome". A match decided by the tiebreak SHALL log the referee's call
as its outcome. Control SHALL stay free in a match: `A` and the sides screen hand any fighter to the AI or take them
back at any moment, as in any fight, and each change to a participant SHALL be saved in the tournament at once; the
sides screen SHALL refuse to change a participant's side ("sides are set by the match").

#### Scenario: No keeping going

- **WHEN** a tournament match has its outcome and the player presses `K`
- **THEN** the fight doesn't go on, and the warning says a tournament match ends at its outcome

### Requirement: Unattended AI tournaments

When both participants of the next match are played by the AI, the bracket screen SHALL start the match by itself
after `--delay` seconds, and the match SHALL go back to the bracket by itself after its outcome unless the player took
control of either participant during it, so a tournament of
only AI participants runs to its winner without input; any key SHALL pause the automatic start.

#### Scenario: All on auto

- **WHEN** a two-participant tournament has both participants on auto
- **THEN** it plays its only match and shows the winner with no key pressed

#### Scenario: Taking control stops the automatic start

- **WHEN** both participants of the next match are on the AI and the player presses `a` on one of them at the bracket
- **THEN** the match doesn't start by itself, and Enter starts it with that participant played by the player

#### Scenario: Side locked, AI free

- **WHEN** during a match the player opens the sides screen, toggles a participant's AI and tries to move them to the
  other side
- **THEN** the AI toggle is kept and saved in the tournament, and the side change is refused with "sides are set by the
  match"
