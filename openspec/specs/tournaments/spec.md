# tournaments Specification

## Purpose
TBD - created by archiving change add-tournaments. Update Purpose after archive.
## Requirements
### Requirement: Tournament files

The system SHALL read tournaments from `data/tournaments/*.json` (`_`-prefixed keys are notes): a `name`, an optional
`seed` (integer), an optional `round_limit` (scenario rounds per match, at least 1), `participants` and `rounds`. Each
participant SHALL be exactly one of a `sheet` (a path resolved like a scenario preset's sheet) or a `creature` (a
common creature id), with an optional `auto` (default false: who controls them when the tournament starts, never
locked; see "Control is never locked"). The number of participants SHALL be a power of 2 from 2
to 32, and `rounds` SHALL list one scenario (a file name or path, resolved like `--scenario`) per knockout round:
log2 of the number of participants, the first round first. Participants with the same name SHALL be numbered
("Wolf", "Wolf 2").

#### Scenario: Four participants, two rounds

- **WHEN** a tournament lists four participants and two scenarios
- **THEN** it loads, and its first round has two matches and its second one

#### Scenario: Not a power of 2

- **WHEN** a tournament lists six participants
- **THEN** loading it fails with "participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)"

#### Scenario: Wrong number of rounds

- **WHEN** a tournament lists eight participants and two scenarios
- **THEN** loading it fails with "rounds: 8 participants need 3 rounds, got 2"

### Requirement: Eligible scenarios

A scenario SHALL be eligible as a tournament round only if its lint has no errors, it has exactly two slots on two
different sides, every objective (or default `last_side` objective) names one of those two sides, each of the two
sides can win (a winning objective of its own, or a `protect` objective of the other side), and every preset and wave
fighter is on one of the two sides or is fixed. A tournament whose round names an ineligible scenario SHALL be
rejected with the scenario's first problem.

#### Scenario: A death match

- **WHEN** a scenario has one slot on side red, one on side blue, and `last_side` objectives for both
- **THEN** it is eligible

#### Scenario: One slot side

- **WHEN** a scenario's slots are both on side players
- **THEN** it is not eligible: "needs exactly two slots on two different sides"

#### Scenario: A third side

- **WHEN** an eligible-looking scenario has a preset guard dog on side dogs, which is neither slot side and not fixed
- **THEN** it is not eligible, naming the preset and its side

### Requirement: The draw

Before each round, the system SHALL pair the remaining participants at random, and SHALL put each pair in the round's
scenario's two slots in a random order. All matches of a round SHALL use that round's scenario. Every random choice
of a tournament SHALL come from one generator seeded by the tournament's `seed` (a random seed recorded in the
tournament's state when the file has none), drawn in a fixed order, so the same seed and the same results give the
same draws.

#### Scenario: Replayed

- **WHEN** a tournament with seed 7 is drawn twice with the same match results
- **THEN** both runs pair the same participants in every round and in the same slots

#### Scenario: Different rounds, new pairs

- **WHEN** a round of a tournament ends
- **THEN** the next round's pairs are drawn among the winners, not taken from a fixed bracket

### Requirement: A match and its winner

A match SHALL be the round's scenario with its two participants in its slots (each slot's placement and lethality
apply; the tournament's current control decides whether the AI plays them), starting from the participant's tournament
status. The match's winner SHALL be the side the scenario's outcome names when its result is a win, and the other side
when it is a loss. When no fighter of either side can act and none can become able to act again, or when the
tournament's `round_limit` is reached without an outcome, the match SHALL be decided by a tiebreak: the larger share of
max HP left (a dead participant lowest), then a coin from the tournament's generator; the outcome's text SHALL say the
referee called it, with no digits.

#### Scenario: Last one standing

- **WHEN** in a death-match round the blue participant goes down and the red one is still able
- **THEN** the red participant wins the match

#### Scenario: Both out for good

- **WHEN** both participants of a match are dead
- **THEN** the tiebreak decides at once and one of them advances

### Requirement: Recovery between rounds

After a round, the losers SHALL leave the tournament and each winner SHALL recover: HP raised by half their max HP
(rounded down), counting from 0 when below it and never above the max; stamina to the max; every condition removed
(`down`, `wounded`, bleeding, compulsions, stances included); knockdowns, holds, pins and the submission progress
cleared; nothing held; no position, range or `died_at`. Sheet files SHALL never be written: the statuses live in the
tournament's state. The tournament SHALL end when one participant is left, the winner.

#### Scenario: A hurt winner

- **WHEN** a winner with 6 of 30 HP, 2 of 16 stamina, bleeding and wounded comes out of a match
- **THEN** the next round starts them with 21 HP, 16 stamina and no conditions

#### Scenario: A winner below zero

- **WHEN** a winner ends a match at -2 of 30 HP (won by an objective while down)
- **THEN** the next round starts them with 15 HP

### Requirement: Tournament state and resume

A tournament SHALL live in a folder of its own under the logs folder: its state (the tournament as loaded, the seed and
how far its generator has drawn, every round's pairs, slots and results with how each was won, the participants'
statuses between rounds, the current match) and one fight folder per match. The state SHALL be saved when a match
starts, when its outcome comes, and between rounds. Resuming the tournament folder SHALL go back to the bracket, or
into the unfinished match from its fight folder.

#### Scenario: Quit between matches

- **WHEN** the player quits at the bracket after the first match of round 1 and resumes the tournament folder
- **THEN** the bracket shows that match's result and the second match is next

#### Scenario: Quit mid-match

- **WHEN** the player quits during a match and resumes the tournament folder
- **THEN** the match goes on from its fight folder, and its outcome is recorded in the tournament

### Requirement: Control is never locked

The tournament SHALL keep who controls each participant (the AI or the player), starting from the participant's
`auto` and `--auto`, and SHALL let the player change it for any participant at any moment: in a match through the
fight screen's controls, and between matches on the bracket screen. Every change SHALL be saved in the tournament's
state at once and SHALL carry into the following matches and across a quit and resume. A participant's side in a match
SHALL stay as the draw put it.

#### Scenario: Taking over mid-match

- **WHEN** both participants of a match start on the AI and the player takes one back halfway through
- **THEN** the player plays that participant from their next turn, and still plays them in their next match

#### Scenario: Handing over at the bracket

- **WHEN** the player sets a participant they were playing to the AI on the bracket screen
- **THEN** the AI plays that participant in their next match

#### Scenario: Resumed with the latest control

- **WHEN** the player changes a participant's control, quits, and resumes the tournament
- **THEN** the participant's control is the one last chosen

