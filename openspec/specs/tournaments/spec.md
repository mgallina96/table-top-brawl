# tournaments Specification

## Purpose

TBD - created by archiving change add-tournaments. Update Purpose after archive.
## Requirements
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

### Requirement: Eligible scenarios

A scenario SHALL be eligible as a tournament round only if its lint has no errors, it has slots on exactly two
different sides with as many slots on each side as the tournament's team size (1 for participants), every objective
(or default `last_side` objective) names one of those two sides, each of the two sides can win (a winning objective of
its own, or a `protect` objective of the other side), and every preset and wave fighter is on one of the two sides or
is fixed. A tournament whose round or playoff round names an ineligible scenario SHALL be rejected with the scenario's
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

### Requirement: The draw

Before each knockout round, the system SHALL pair the remaining entrants at random, and SHALL put each pair in the
round's scenario's two sides in a random order. A round robin SHALL fix its whole schedule when it starts: the
entrants shuffled once, then every entrant meeting every other one exactly once over the matchdays (the circle
method; with an odd number of entrants one entrant has a bye each matchday, each entrant once), each match's side
order by a coin when its matchday starts. All matches of a round or matchday SHALL use its scenario. Every random
choice of a tournament SHALL come from one generator seeded by the tournament's `seed` (a random seed recorded in the
tournament's state when the file has none), drawn in a fixed order, so the same seed and the same results give the
same draws.

#### Scenario: Replayed

- **WHEN** a tournament with seed 7 is drawn twice with the same match results
- **THEN** both runs pair the same entrants in every round or matchday and on the same sides

#### Scenario: Different rounds, new pairs

- **WHEN** a knockout round ends
- **THEN** the next round's pairs are drawn among the winners, not taken from a fixed bracket

#### Scenario: Everyone meets everyone

- **WHEN** a round robin of four entrants starts
- **THEN** its three matchdays hold six matches and every pair of entrants meets exactly once

#### Scenario: A bye each

- **WHEN** a round robin of five entrants starts
- **THEN** each of its five matchdays has two matches and one entrant on a bye, and each entrant has exactly one bye

### Requirement: A match and its winner

A match SHALL be its round's scenario with its two entrants on its two slot sides: a participant in that side's slot,
a team's fighters in that side's slots in member order (each slot's placement and lethality apply; the tournament's
current control decides whether the AI plays each fighter), each fighter starting from their tournament status (fresh
with full recovery). The match's winner SHALL be the entrant of the side the scenario's outcome names when its result
is a win, and the other entrant when it is a loss. When no fighter of either side can act and none can become able to
act again, or when the tournament's `round_limit` is reached without an outcome, the match SHALL be decided by a
tiebreak: the larger mean share of max HP left across a side's fighters (a dead fighter lowest), then a coin from the
tournament's generator; the outcome's text SHALL say the referee called it, with no digits.

#### Scenario: Last one standing

- **WHEN** in a death-match round the blue participant goes down and the red one is still able
- **THEN** the red participant wins the match

#### Scenario: Both out for good

- **WHEN** both participants of a match are dead
- **THEN** the tiebreak decides at once and one of them wins

#### Scenario: A team fight

- **WHEN** a match of teams of two is played in a scenario with two red and two blue slots
- **THEN** the first team's two fighters take the red slots, the second team's the blue ones, and the side whose
  objective is met wins the match for its team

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

### Requirement: Tournament state and resume

A tournament SHALL live in a folder of its own under the logs folder: its state (the tournament as loaded, the seed and
how far its generator has drawn, a round robin's schedule and table coin, every round's or matchday's pairs, sides,
byes and results with how each was won, the fighters' statuses and knockdowns at each match's start, the current
match) and one fight folder per match played (not per walkover). Each fighter record SHALL carry an `id`: the stem of
the sheet file its matches load (its own sheet, else its `participants/` copy), and the state SHALL key fighters by
that id (entrants' `members`, `status`, `control`, `killed`, each match's `fighters`, `sides` and
`start_knockdowns`), while entrants stay keyed by entrant name. The state SHALL be written with `"version": 2`, saved
when a match starts, when its outcome comes, and between rounds. Resuming the tournament folder SHALL go back to the
bracket, or into the unfinished match from its fight folder. A state saved before formats existed SHALL load as a
knockout of participants; a state without `version` SHALL have its fighter names translated to ids through its own
fighter records.

#### Scenario: Quit between matches

- **WHEN** the player quits at the bracket after the first match of round 1 and resumes the tournament folder
- **THEN** the bracket shows that match's result and the second match is next

#### Scenario: Quit mid-match

- **WHEN** the player quits during a match and resumes the tournament folder
- **THEN** the match goes on from its fight folder, and its outcome is recorded in the tournament

#### Scenario: Quit mid round robin

- **WHEN** the player quits a round robin on matchday 2 and resumes it
- **THEN** the table, the rest of the schedule and the byes are the same as before the quit

#### Scenario: A numbered copy

- **WHEN** a tournament enters `aida_grassi.json` twice, as "Aida Grassi" and "Aida Grassi 2"
- **THEN** their ids are `aida_grassi` and `aida_grassi_2` (the `participants/aida_grassi_2.json` copy)

#### Scenario: An old tournament state

- **WHEN** a `tournament.json` without `version` has `"status": {"Aida Grassi": {...}}` and `"killed": ["Zoie
  Ross"]`, and it is resumed
- **THEN** `status` is keyed by `aida_grassi` and `killed` is `["zoie_ross"]`

### Requirement: Control is never locked

The tournament SHALL keep who controls each fighter (the AI or the player), starting from the participant's or
member's `auto` and `--auto`, and SHALL let the player change it for any fighter at any moment: in a match through the
fight screen's controls, and between matches on the bracket screen. Every change SHALL be saved in the tournament's
state at once and SHALL carry into the following matches and across a quit and resume. A fighter's side in a match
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

#### Scenario: One member of a team

- **WHEN** the player takes one member of an all-AI team back at the bracket
- **THEN** in the team's next match the player plays that member and the AI the others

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

### Requirement: The round-robin table

A round robin SHALL rank its entrants in a table: matches played, won, lost, and points (one per win, a walkover
included). Entrants level on points SHALL be ordered by their wins in the matches among themselves, then, once every
matchday is played, by a coin from the tournament's generator drawn once and kept in the state; while matchdays
remain, by name. Without a playoff, the top of the table after the last matchday SHALL win the tournament.

#### Scenario: Head to head

- **WHEN** after the last matchday A and B both have two points and A beat B
- **THEN** A is above B

#### Scenario: A three-way tie

- **WHEN** A, B and C each have one point and each beat one of the others
- **THEN** the coin orders them, and reloading the tournament gives the same order

### Requirement: Playoffs

A round robin with `playoff` SHALL, after its last matchday, send the top `playoff` entrants of the table into a
knockout played in `playoff_rounds`, seeded by the table: the first playoff round pairs seed 1 with the last seed,
seed 2 with the one before, in bracket order (for 8: 1 v 8, 4 v 5, 2 v 7, 3 v 6), the better seed on the scenario's
first slot side, and each later round pairs the winners of consecutive matches, with no redraw. Recovery before and
during the playoff SHALL follow the tournament's `full_recovery`. The playoff final's winner SHALL win the tournament.

#### Scenario: Top four

- **WHEN** a round robin of six with `playoff` 4 finishes its matchdays
- **THEN** its playoff semifinals are seed 1 against seed 4 and seed 2 against seed 3, and the two winners meet in the
  final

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

