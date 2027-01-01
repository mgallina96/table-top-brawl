## MODIFIED Requirements

### Requirement: Tournament files

The system SHALL read tournaments from `data/tournaments/*.json` (`_`-prefixed keys are notes): a `name`, an optional
`seed` (integer), an optional `round_limit` (scenario rounds per match, at least 1), an optional `format`
(`knockout`, the default, `round_robin`, or one of the points formats `free_for_all`, `agility` and `mixed`: see the
`points-tournaments` spec for their entrants and rounds), an optional `full_recovery` (default false), either `participants` or
`teams` (exactly one), and `rounds`; a round robin MAY add `playoff` (2, 4 or 8) and `playoff_rounds`. Each entry of
`rounds` and `playoff_rounds` SHALL be either a scenario reference (a string) or an object with a `scenario` (that
reference) and an optional `high_risk`: a number of extra turns per fighter from 0 to 10 (default 0; see "High-risk
rounds"), where `true` SHALL be read as 1 and `false` as 0; a string SHALL be a round that is not high risk. In a `mixed`
tournament each entry SHALL be an object that also has a `type`, and a `team_size` when the type is `random_teams`; in the
other formats an entry with either SHALL be refused. Each
participant (and each team member) SHALL be exactly one of a `sheet` (a path resolved like a scenario preset's sheet)
or a `creature` (a common creature id), with an optional `auto` (default false: who controls them when the tournament
starts, never locked; see "Control is never locked"). A team SHALL have a `name` and at least 2 `members`, and every
team SHALL have the same number of members. The **entrants** are the participants, or the teams. A knockout SHALL have
a power of 2 from 2 to 32 entrants and `rounds` SHALL list one scenario (a file name or path, resolved like
`--scenario`) per knockout round: log2 of the entrants, the first round first. A round robin SHALL have 3 to 16
entrants and `rounds` SHALL list one scenario per matchday: one less than the entrants when they are even, as many as
the entrants when odd. `playoff` SHALL be at most the number of entrants and `playoff_rounds` SHALL list log2 of
`playoff` scenarios. Fighters with the same name SHALL be numbered across the whole tournament ("Wolf 1", "Wolf 2"),
and team names SHALL be unique and differ from every fighter's name.

#### Scenario: Four participants, two rounds

- **WHEN** a tournament lists four participants and two scenarios
- **THEN** it loads as a knockout, and its first round has two matches and its second one

#### Scenario: Not a power of 2

- **WHEN** a knockout lists six participants
- **THEN** loading it fails with "participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)"

#### Scenario: Wrong number of rounds

- **WHEN** a knockout lists eight participants and two scenarios
- **THEN** loading it fails with "rounds: 8 participants need 3 rounds, got 2"

#### Scenario: A round robin of five

- **WHEN** a round robin lists five participants and five scenarios
- **THEN** it loads with five matchdays; with four scenarios it fails with "rounds: 5 participants need 5 matchdays, got 4"

#### Scenario: Teams of different sizes

- **WHEN** a tournament's first team has two members and its second three
- **THEN** loading it fails with "teams: every team needs the same number of members (2, 3)"

#### Scenario: Two wolves in two teams

- **WHEN** two teams each list the creature `wolf`
- **THEN** the fighters are "Wolf 1" and "Wolf 2"

#### Scenario: A high-risk final

- **WHEN** a knockout of four lists `rounds` as `["Alley Court Duel", {"scenario": "Death Match (no waves)", "high_risk": 2}]`
- **THEN** it loads with two rounds, the second one high risk with two extra turns per fighter

#### Scenario: An old high-risk switch

- **WHEN** a round entry is `{"scenario": "Death Match (no waves)", "high_risk": true}`
- **THEN** it loads as a high-risk round with one extra turn per fighter; with `false` it loads as a normal round

#### Scenario: Zero extra turns

- **WHEN** a round entry is `{"scenario": "Death Match (no waves)", "high_risk": 0}`
- **THEN** it loads as a normal round

#### Scenario: Too many extra turns

- **WHEN** a round entry has `"high_risk": 11` (or a negative number)
- **THEN** loading the tournament fails with a message starting "rounds 1: "

#### Scenario: A round object without a scenario

- **WHEN** a round entry is `{"high_risk": 1}`
- **THEN** loading the tournament fails with a message starting "rounds 1: "

#### Scenario: A type outside a mixed tournament

- **WHEN** a knockout's first round is `{"scenario": "Alley Court Duel", "type": "duel"}`
- **THEN** loading it fails with a message starting "rounds 1: " that says only a mixed tournament's rounds have a type

### Requirement: Eligible scenarios

A scenario SHALL be eligible as a round of a knockout or a round robin, or as a `duel` round of a mixed tournament, only if its lint has no errors, it has slots on exactly two
different sides with as many slots on each side as the tournament's team size (1 for participants), every objective
(or default `last_side` objective) names one of those two sides, each of the two sides can win (a winning objective of
its own, or a `protect` objective of the other side), and every preset and wave fighter is on one of the two sides or
is fixed. The other round types have their own rules (`points-tournaments`, "Scenarios for each type").
A tournament whose round or playoff round names an ineligible scenario SHALL be rejected with the scenario's
first problem.

#### Scenario: A death match

- **WHEN** a scenario has one slot on side red, one on side blue, and `last_side` objectives for both
- **THEN** it is eligible for a tournament of participants

#### Scenario: One slot side

- **WHEN** a scenario's slots are both on side players
- **THEN** it is not eligible: "needs exactly two slots on two different sides"

#### Scenario: A third side

- **WHEN** an eligible-looking scenario has a preset guard dog on side dogs, which is neither slot side and not fixed
- **THEN** it is not eligible, naming the preset and its side

#### Scenario: A duel in a team tournament

- **WHEN** a tournament of teams of two names a scenario with one slot on red and one on blue
- **THEN** it is not eligible: "needs 2 slots on each of two sides"

#### Scenario: A duel round in a mixed tournament

- **WHEN** a mixed tournament's `duel` round names a scenario with two slots on red and two on blue
- **THEN** loading it fails: "needs exactly two slots on two different sides"

### Requirement: Recovery between rounds

With `full_recovery`, every fighter SHALL start every match fresh (full HP and stamina, no condition, knockdown, hold
or held object), whatever happened in their earlier matches, a death included, except a fighter killed in a high-risk match (see
"High-risk rounds"), who stays dead. Whatever the recovery, every fighter SHALL start a round clean of soil (`fighter-soil`) and in the
clothes their earlier matches left them, tears included (`torn-clothes`). Without it (the default), when a
round or matchday ends, the losers of a knockout round SHALL leave the tournament and every fighter of every entrant
still in (in a round robin every entrant, a bye included) SHALL recover: HP raised by half their max HP (rounded down)
from the HP they ended the match with, below 0 included, never under 1 and never above the max; stamina to the max; every condition removed (`down`,
bleeding, compulsions, stances included); holds, pins and the submission progress cleared; nothing held; no position,
range or `died_at`. Knockdowns are wounds that heal one a round: each recovery SHALL take one off the knockdowns a
fighter carried into the round (none below 0) and SHALL keep every knockdown they took in it (a fighter with no match
that round, a bye or a walkover, only loses one); a fighter left with any knockdown SHALL keep `wounded`. Sheet files SHALL never be written: the statuses live in the tournament's
state. A knockout SHALL end when one entrant is left, the winner.

#### Scenario: A hurt winner

- **WHEN** a winner with 6 of 30 HP, 2 of 16 stamina, bleeding and never knocked down comes out of a match
- **THEN** the next round starts them with 21 HP, 16 stamina and no conditions

#### Scenario: A winner below zero

- **WHEN** a winner ends a match at -2 of 30 HP (won by an objective while down)
- **THEN** the next round starts them with 13 HP, still `wounded` with their knockdown

#### Scenario: Badly downed

- **WHEN** a fighter ends a match at -5 of 30 HP, and another at -15 of 30
- **THEN** the next round starts the first with 10 HP and the second with 1

#### Scenario: A wound for one match

- **WHEN** in a round robin without full recovery a fighter is knocked down in matchday 1, then on matchday 2 wins
  without being knocked down
- **THEN** they play matchday 2 `wounded` with one knockdown, and matchday 3 with neither

#### Scenario: Knocked down again

- **WHEN** a fighter carrying one knockdown into a match is knocked down once in it
- **THEN** they carry one knockdown into the next match, not two

#### Scenario: Old wounds heal one a round

- **WHEN** a fighter is knocked down twice in one match, then plays a match without going down
- **THEN** they play the next match with two knockdowns, the one after with one, then none

#### Scenario: Out cold is not a wound

- **WHEN** a fighter carrying a wound loses their next match by being knocked unconscious, never knocked down
- **THEN** the wound is cleared at the next recovery

#### Scenario: Fresh every match

- **WHEN** in a tournament with full recovery a fighter ends a match dead
- **THEN** their next match starts them at full HP and stamina with no condition, clean, their clothes as torn as they were

#### Scenario: Killed in a high-risk round with full recovery

- **WHEN** in a tournament with full recovery a fighter ends a high-risk match dead
- **THEN** they never play again, and their entrant fields its other members or forfeits by walkover
