## MODIFIED Requirements

### Requirement: Tournament files

The system SHALL read tournaments from `data/tournaments/*.json` (`_`-prefixed keys are notes): a `name`, an optional
`seed` (integer), an optional `round_limit` (scenario rounds per match, at least 1), an optional `format`
(`knockout`, the default, or `round_robin`), an optional `full_recovery` (default false), either `participants` or
`teams` (exactly one), and `rounds`; a round robin MAY add `playoff` (2, 4 or 8) and `playoff_rounds`. Each entry of
`rounds` and `playoff_rounds` SHALL be either a scenario reference (a string) or an object with a `scenario` (that
reference) and an optional `high_risk`: a number of extra turns per fighter from 0 to 10 (default 0; see "High-risk
rounds"), where `true` SHALL be read as 1 and `false` as 0; a string SHALL be a round that is not high risk. Each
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

### Requirement: High-risk rounds

A round, matchday or playoff round whose entry has `high_risk` of 1 or more SHALL be high risk, and every match of it
SHALL be a high-risk match with that many **extra turns** per fighter. A high-risk match SHALL start every fighter in
it on lethality `dead` (over their sheet's and the scenario slot's lethality), which the fight's sides screen MAY
still change per fighter during the match. When a high-risk match has its outcome (an objective met, or the referee's
call at the round limit), the outcome SHALL decide the winner, and then the match SHALL play as many **extra rounds**
as its extra turns, one after the other: in each, every fighter still in the match SHALL have one more turn, in turn
order from the fighter after the one whose turn produced the outcome up to and including that one (the same order in
every extra round; a fighter dead or gone is left out). Each of those turns SHALL run as any turn, played or skipped
(a fighter who can't act skips it): bleeding, condition timers and hold effects SHALL apply as usual, and can kill.
No objective SHALL be checked and no wave SHALL come in during the extra rounds, and the round limit SHALL not apply.
The match SHALL end when the last extra round is over (or at once when only one fighter is left alive), and the
statuses recorded in the tournament SHALL be those at its end. A match the referee calls because no fighter can act,
nor become able to act, SHALL have no extra round. Death SHALL follow the usual rule (HP below -(max HP / 2)): any
action that takes a downed fighter there kills them. The number of extra turns SHALL be recorded with the round when
it is drawn, and the extra rounds still to play with the match, so a saved tournament goes on the same; a round
recorded by an older version as high risk (true) SHALL have one extra turn.

#### Scenario: Lethal by default

- **WHEN** a high-risk match opens with a fighter whose sheet says `lethality: down`
- **THEN** the AI plays them on lethality `dead`: harming a downed enemy gets no "already down" penalty

#### Scenario: Changed in the sides screen

- **WHEN** in a high-risk match the player sets a fighter's lethality to `unconscious` in the sides screen
- **THEN** the AI plays that fighter on `unconscious` for the rest of the match, a resume included

#### Scenario: One more turn each

- **WHEN** in a duel of a round with one extra turn red's attack puts blue down, which meets red's `last_side`
  objective
- **THEN** red wins the match, blue's turn is skipped (down), red has one more turn, and only then is the match
  recorded, with blue's status as red's extra turn left it

#### Scenario: Two more turns each

- **WHEN** the same happens in a round with two extra turns
- **THEN** blue's turn is skipped, red plays a turn, blue's turn is skipped again, red plays another turn, and only
  then is the match recorded

#### Scenario: Killed after the outcome

- **WHEN** in that extra turn red stomps blue from -3 to -16 of 30 HP
- **THEN** blue is dead, red still wins the match, and blue never plays again in the tournament

#### Scenario: Nobody left to hit

- **WHEN** in a duel with three extra turns blue dies in the first extra round
- **THEN** the match ends at once, without the other extra rounds

#### Scenario: Bleeding in the extra round

- **WHEN** blue is down at -14 of 30 HP with one bleeding instance when a high-risk match's outcome comes
- **THEN** blue's skipped turn in the extra round costs them 1 HP, and at -15 they are still alive (below -15 they
  would be dead)

#### Scenario: Downed by bleeding after winning

- **WHEN** in a round robin without full recovery a fighter with 30 max HP wins a high-risk match at 1 HP with one
  bleeding instance, and bleeding takes them to 0 HP in the extra round
- **THEN** they still win the match, they go down with `wounded` and one more knockdown, and they play the next
  matchday at 15 HP, still `wounded`, with that knockdown and no bleeding

#### Scenario: A normal round

- **WHEN** a round's entry is a plain string, or has `high_risk` 0
- **THEN** its matches use the fighters' own lethality and end at the outcome, as before

#### Scenario: Nobody can act

- **WHEN** a high-risk match is called by the referee because both fighters are down for good
- **THEN** the match ends at once, with no extra round

#### Scenario: An old saved tournament

- **WHEN** a tournament saved before this change, with a drawn stage marked high risk (true) and a match quit during
  its extra round, is resumed
- **THEN** the match goes on with the fighters still to play in that extra round, and ends when they have played
