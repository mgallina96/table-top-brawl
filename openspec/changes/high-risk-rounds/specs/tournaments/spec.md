## MODIFIED Requirements

### Requirement: Tournament files

The system SHALL read tournaments from `data/tournaments/*.json` (`_`-prefixed keys are notes): a `name`, an optional
`seed` (integer), an optional `round_limit` (scenario rounds per match, at least 1), an optional `format`
(`knockout`, the default, or `round_robin`), an optional `full_recovery` (default false), either `participants` or
`teams` (exactly one), and `rounds`; a round robin MAY add `playoff` (2, 4 or 8) and `playoff_rounds`. Each entry of
`rounds` and `playoff_rounds` SHALL be either a scenario reference (a string) or an object with a `scenario` (that
reference) and an optional `high_risk` (default false; see "High-risk rounds"); a string SHALL be a round that is not
high risk. Each
participant (and each team member) SHALL be exactly one of a `sheet` (a path resolved like a scenario preset's sheet)
or a `creature` (a common creature id), with an optional `auto` (default false: who controls them when the tournament
starts, never locked; see "Control is never locked"). A team SHALL have a `name` and at least 2 `members`, and every
team SHALL have the same number of members. The **entrants** are the participants, or the teams. A knockout SHALL have
a power of 2 from 2 to 32 entrants and `rounds` SHALL list one scenario (a file name or path, resolved like
`--scenario`) per knockout round: log2 of the entrants, the first round first. A round robin SHALL have 3 to 16
entrants and `rounds` SHALL list one scenario per matchday: one less than the entrants when they are even, as many as
the entrants when odd. `playoff` SHALL be at most the number of entrants and `playoff_rounds` SHALL list log2 of
`playoff` scenarios. Fighters with the same name SHALL be numbered across the whole tournament ("Wolf", "Wolf 2"),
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
- **THEN** the fighters are "Wolf" and "Wolf 2"

#### Scenario: A high-risk final

- **WHEN** a knockout of four lists `rounds` as `["Alley Court Duel", {"scenario": "Death Match (no waves)", "high_risk": true}]`
- **THEN** it loads with two rounds, the second one high risk

#### Scenario: A round object without a scenario

- **WHEN** a round entry is `{"high_risk": true}`
- **THEN** loading the tournament fails with a message starting "rounds 1: "

### Requirement: Recovery between rounds

With `full_recovery`, every fighter SHALL start every match fresh (full HP and stamina, no condition, knockdown, hold
or held object), whatever happened in their earlier matches, a death included, except a fighter killed in a high-risk match (see
"High-risk rounds"), who stays dead. Without it (the default), when a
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
- **THEN** their next match starts them at full HP and stamina with no condition

#### Scenario: Killed in a high-risk round with full recovery

- **WHEN** in a tournament with full recovery a fighter ends a high-risk match dead
- **THEN** they never play again, and their entrant fields its other members or forfeits by walkover

### Requirement: Dead fighters forfeit

Without full recovery, a dead fighter SHALL never play again; with it, a fighter killed in a high-risk match SHALL
never play again. A team SHALL field its living members only, in member
order on its side's first slots; an entrant with no living fighter SHALL forfeit each of their remaining matches: the
match is a walkover, recorded without a fight, won by the other entrant, its text saying the other side can't field
anyone (no digits); when both entrants can field no one, the tournament's coin SHALL pick the winner. A walkover
SHALL be recorded as soon as its round or matchday is drawn, or as soon as the entrant's last fighter dies, so the
bracket never waits on it.

#### Scenario: A dead participant's matchdays

- **WHEN** in a round robin of four without full recovery a participant dies on matchday 1
- **THEN** their matches of matchdays 2 and 3 are walkovers won by their opponents

#### Scenario: A team short of one

- **WHEN** one member of a team of two dies and the team goes on
- **THEN** in its next match it fields its living member alone, in its side's first slot

## ADDED Requirements

### Requirement: High-risk rounds

A round, matchday or playoff round whose entry has `high_risk: true` SHALL be high risk, and every match of it SHALL
be a high-risk match. A high-risk match SHALL start every fighter in it on lethality `dead` (over their sheet's and
the scenario slot's lethality), which the fight's sides screen MAY still change per fighter during the match. When a
high-risk match has its outcome (an objective met, or the referee's call at the round limit), the outcome SHALL decide
the winner, and then every fighter in the match SHALL have one more turn, in turn order from the next fighter up to
and including the one whose turn produced the outcome. Each of those turns SHALL run as any turn, played or skipped
(a fighter who can't act skips it): bleeding, condition timers and hold effects SHALL apply as usual, and can kill.
No objective SHALL be checked and no wave SHALL come in during it, and the round limit SHALL not
apply. The match SHALL end when that extra round is over, and the statuses recorded in the tournament SHALL be those
at its end. A match the referee calls because no fighter can act, nor become able to act, SHALL have no extra round.
Death SHALL follow the usual rule (HP below -(max HP / 2)): any action that takes a downed fighter there kills them.
Whether the high-risk switch is on SHALL be recorded with the round when it is drawn, so a saved tournament goes on
the same.

#### Scenario: Lethal by default

- **WHEN** a high-risk match opens with a fighter whose sheet says `lethality: down`
- **THEN** the AI plays them on lethality `dead`: harming a downed enemy gets no "already down" penalty

#### Scenario: Changed in the sides screen

- **WHEN** in a high-risk match the player sets a fighter's lethality to `unconscious` in the sides screen
- **THEN** the AI plays that fighter on `unconscious` for the rest of the match, a resume included

#### Scenario: One more turn each

- **WHEN** in a high-risk duel red's attack puts blue down, which meets red's `last_side` objective
- **THEN** red wins the match, blue's turn is skipped (down), red has one more turn, and only then is the match
  recorded, with blue's status as red's extra turn left it

#### Scenario: Killed after the outcome

- **WHEN** in that extra turn red stomps blue from -3 to -16 of 30 HP
- **THEN** blue is dead, red still wins the match, and blue never plays again in the tournament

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

- **WHEN** a round's entry is a plain string
- **THEN** its matches use the fighters' own lethality and end at the outcome, as before

#### Scenario: Nobody can act

- **WHEN** a high-risk match is called by the referee because both fighters are down for good
- **THEN** the match ends at once, with no extra round
