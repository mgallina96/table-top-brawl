# points-tournaments Specification

## Purpose
The tournaments decided by a points table: free for all (alone or in teams), agility and mixed, how each round is scored, and how the
screens and the editor show them.
## Requirements
### Requirement: The points formats

The system SHALL accept three points formats, where every entrant stays in for the whole tournament and a points table decides it:
`free_for_all` (2 to 16 `participants` or `teams`), `agility` (2 to 32 `participants`) and `mixed` (2 to 16 `participants`). `rounds` SHALL list 1
to 20 rounds, whatever the number of entrants, and `playoff` SHALL be refused. A `mixed` round SHALL have a `type`: `duel`, `free_for_all`,
`agility` or `random_teams`; a `random_teams` round SHALL have a `team_size` of at least 2 that divides the number of participants into at least two
teams, and the other types SHALL have none. Every round of a `free_for_all` or `agility` tournament SHALL be of that type. An `agility` round
SHALL not be high risk.

#### Scenario: Six in three rounds

- **WHEN** a `free_for_all` lists six participants and three scenarios
- **THEN** it loads with three rounds of one match each

#### Scenario: Teams that run

- **WHEN** an `agility` or `mixed` tournament has `teams`
- **THEN** loading it fails with a message starting "teams: "

#### Scenario: Teams that don't divide

- **WHEN** a `mixed` tournament of six has a `random_teams` round with `team_size` 4
- **THEN** loading it fails with a message starting "rounds " that names the round, the team size and the six participants

#### Scenario: A mixed round without a type

- **WHEN** a `mixed` tournament's second round is a plain string
- **THEN** loading it fails with a message starting "rounds 2: " that lists the four types

#### Scenario: A deadly course

- **WHEN** an `agility` round has `high_risk` 1
- **THEN** loading it fails with a message starting "rounds " that says a course can't be high risk

### Requirement: Scenarios for each type

A scenario whose lint has no errors SHALL be eligible for a `free_for_all` or `random_teams` round when it has at least as many slot sides as the round
has entrants or teams, each with at least as many slots as a team has members (1 for participants); its objectives are none, or `last_side`
for each slot side and nothing else; and every preset and wave fighter is fixed. It SHALL be eligible for an `agility` round when it has a slot; a
`finish` objective for the first slot's side or for no side; and no preset or wave fighter who isn't fixed would be a runner of it. An ineligible
one SHALL be refused with its first problem.

#### Scenario: Twelve slots for six

- **WHEN** a `free_for_all` of six names a scenario with twelve slots on twelve sides
- **THEN** it is eligible

#### Scenario: A duel for three

- **WHEN** a `free_for_all` of three names a scenario with slots on red and blue only
- **THEN** it is not eligible: "needs slots on at least 3 sides"

#### Scenario: Two random teams of three

- **WHEN** a `mixed` tournament of six has a `random_teams` round of `team_size` 3 on a scenario with three red and three blue slots
- **THEN** it is eligible

#### Scenario: No finish line

- **WHEN** an `agility` round names a scenario without a `finish` objective
- **THEN** it is not eligible: "needs a finish objective"

#### Scenario: A course with guards

- **WHEN** an `agility` round names a scenario with a `finish` for `players`, four `players` slots and two guards on side `guards`
- **THEN** it is eligible; with a preset on side `players` who isn't fixed it is not

### Requirement: The ladder and the pot

The **ladder** over N places SHALL be the first N of 0, 1, 2, 3, 5, 8, 13, 21... (each from the third on the sum of the two before, with no
second 1), the last place getting 0 and the first place the highest. The **pot** of a round SHALL be the sum of the ladder over the fighters who play
it.

#### Scenario: Eight places

- **WHEN** eight entrants are placed
- **THEN** from last to first they get 0, 1, 2, 3, 5, 8, 13 and 21, and the pot is 53

### Requirement: The order of falling

In a match of a `free_for_all` or `random_teams` round the scenario state SHALL keep `fallen`: the fighters of the match who are out (down,
unconscious, dead, fled or gone), in the order they went out, each with the round and the turn. It SHALL be brought up to date after every turn, played or
skipped: a fighter who is able again SHALL be taken off it, and go to its end if they fall again. It SHALL be saved with the fight, and taken back with
the turn. Other fights SHALL not have it.

#### Scenario: Back on their feet

- **WHEN** Aida Grassi goes down, then Zoie Ross, then Aida Grassi is helped up and goes down again
- **THEN** `fallen` lists Zoie Ross, then Aida Grassi

#### Scenario: A fall taken back

- **WHEN** the turn in which Zoie Ross went down is taken back
- **THEN** `fallen` no longer lists her

#### Scenario: Resumed

- **WHEN** a free for all with two fighters fallen is quit and resumed
- **THEN** the same two are in `fallen`, in the same order

### Requirement: A free for all

A `free_for_all` round SHALL be one match with every entrant who can field anyone, each on a slot side of their own, drawn at random among the scenario's
sides; a team's fielded members SHALL take the first slots of its side. The match SHALL end when the fighters able to act are all of one side, when nobody can act or
ever will, or at the `round_limit`. The entrants SHALL be placed from the last: an entrant is out when their last fighter goes out, and who went out
first is last. Entrants who went out in the same turn, and those still standing at the `round_limit`, SHALL be ordered by the larger mean share
of max HP left, then by the tournament's coin. Each entrant SHALL get the ladder's points over the entrants in the match. In a high-risk round the
places SHALL be those at the outcome, whatever the extra turns do. The outcome SHALL be logged with the places and their points.

#### Scenario: Four alone

- **WHEN** in a free for all of four, B goes down first, then D, then A, and C is left standing
- **THEN** B gets 0 points, D 1, A 2 and C 3

#### Scenario: Teams at once

- **WHEN** three teams of two fight, the first to lose a member is Night Shift, and the teams lose their last member in the order The Pack, Regulars
- **THEN** The Pack get 0 points, Regulars 1 and Night Shift 2

#### Scenario: Time

- **WHEN** the `round_limit` comes with A at 20 of 30 HP and C at 10 of 30 still standing, B and D having fallen in that order
- **THEN** B gets 0 points, D 1, C 2 and A 3, and the outcome says the referee called it

#### Scenario: Two in one turn

- **WHEN** one turn leaves B at -2 of 30 HP and D at -9 of 30
- **THEN** D is placed below B

#### Scenario: Finished off after the outcome

- **WHEN** in a high-risk free for all C wins and then dies of bleeding in the extra round
- **THEN** C keeps the first place's points, and plays no later round

### Requirement: An agility round

An `agility` round SHALL be one match per participant who can be fielded, in an order drawn at random: the participant alone in the scenario's first slot,
the others empty. A run SHALL end at the scenario's outcome, or unfinished when the tournament's `round_limit` (40 rounds without one) is over. The result SHALL
be the number of turns the runner took to finish. When every run is over, the runners SHALL be placed by the fewest turns, equal ones sharing
the better place, and SHALL get the ladder's points over the round's runners; a runner who didn't finish SHALL get 0.

#### Scenario: Three runs

- **WHEN** of three runners A finishes in 7 turns, B in 5 and C goes down on the way
- **THEN** B gets 2 points, A 1 and C 0

#### Scenario: The same time

- **WHEN** of four runners A and B finish in 6 turns, C in 8 and D in 9
- **THEN** A and B get 3 points each, C 1 and D 0

#### Scenario: Lost on the roofs

- **WHEN** in a tournament without `round_limit` a runner is still on the course when round 41 would begin
- **THEN** the run ends, recorded as not finished, and the next runner is up

### Requirement: Duels and random teams in a mixed tournament

A `duel` round SHALL pair the participants who can be fielded at random, each pair a match decided as any duel; with an odd number one of those with the
fewest byes so far, drawn at random, SHALL have a bye and no points. A `random_teams` round SHALL be one match, a free for all of teams drawn at random for that
round alone: as many as `team_size` needs to hold everyone fielded (at least two), dealt one fighter at a time so that their sizes differ by one at most, and
named "Team One", "Team Two" and so on. The winners SHALL share the round's pot: each duel's winner SHALL get the pot
divided by the number of duels; each random team SHALL get the part of the pot that its points on the ladder over the teams are of that ladder's
sum, divided among its members; all rounded down.

#### Scenario: Four duels

- **WHEN** a mixed tournament of eight plays a `duel` round
- **THEN** each of the four winners gets 13 points (53 over 4) and each loser 0

#### Scenario: Two teams of four

- **WHEN** the same eight play a `random_teams` round of `team_size` 4
- **THEN** each of the four winners gets 13 points, the fallen ones included, and each loser 0

#### Scenario: Three teams of two

- **WHEN** six fighters play a `random_teams` round of `team_size` 2 (the pot is 19)
- **THEN** the members of the first team get 6 points each, of the second 3 and of the third 0

#### Scenario: New teams

- **WHEN** a mixed tournament has two `random_teams` rounds and is played twice with the same seed and the same results
- **THEN** each round draws its teams anew, and both runs draw the same ones

#### Scenario: One short

- **WHEN** one of eight is dead and a `random_teams` round of `team_size` 4 is drawn
- **THEN** the teams have four and three members

#### Scenario: Five in a duel round

- **WHEN** five participants play two `duel` rounds
- **THEN** each round has two matches and a bye, not the same fighter's twice

### Requirement: The points table

A points tournament SHALL rank its entrants by the sum of their rounds' points; level on points, by the number of rounds they placed first in
(a duel won and a winning random team included); then, once every round is played, by a coin drawn once and kept in the state, and by name before that. The
top of the table after the last round SHALL win the tournament. Recovery, control, resume and the dead SHALL follow the rules of a round robin, a
round standing for a matchday: everyone recovers between rounds; who can't be fielded isn't in the round's matches and gets 0 points. A round with fewer
than two entrants to field SHALL be skipped, with no match and no points.

#### Scenario: Over three rounds

- **WHEN** A gets 3, 0 and 2 points, and B 2, 3 and 1
- **THEN** B wins the tournament with 6 points

#### Scenario: Level at the top

- **WHEN** after the last round A has 5 points with one first place, and B 5 with two
- **THEN** B is above A

#### Scenario: A death in round one

- **WHEN** in a free for all of four without full recovery one dies in round 1
- **THEN** round 2 has three entrants, who get 0, 1 and 2 points, and the dead one gets 0

#### Scenario: Nobody left to fight

- **WHEN** only one participant of a mixed tournament is alive after round 2 of 4
- **THEN** rounds 3 and 4 are skipped and the top of the table wins, which may be a dead fighter

#### Scenario: Quit between runs

- **WHEN** the player quits after the second run of an agility round and resumes
- **THEN** both results are there, and the third runner drawn is next

### Requirement: The bracket of a points tournament

For a points tournament the bracket screen SHALL show the table (rank, entrant, the points of each round played, the total) and under it one
round, each over the whole width of the pane: the current one, left and right going to the others. A round SHALL be titled with its number and type ("Round 2 of 5 · Free for all", "Agility",
"Duels", "Random teams", " · high risk" after it) and SHALL show its entrants: to play, drawn teams with their members; played, in order of place with their
points, a run with its turns or "didn't finish", a duel's winner marked, the bye; a round to come, only its title and scenario. The sub-title SHALL name
the next match ("Next: free for all, 8 fighters", "Next: Aida Grassi runs", "Next: Aida Grassi vs Wolf"). Every other key, the countdown and the auto-play
SHALL work as for a round robin.

#### Scenario: After a free for all

- **WHEN** round 1 of a free for all of four is played and the bracket is back
- **THEN** the table shows each one's round 1 points and total, the winner on top with 3, and round 2 is next

#### Scenario: Between runs

- **WHEN** two of four runners have run
- **THEN** the round lists their turns, the third is marked next, and the table has no points for that round yet

#### Scenario: Room for the round

- **WHEN** the bracket of an agility tournament is shown
- **THEN** the round is under the table, not beside it

#### Scenario: Looking back

- **WHEN** the player presses left on round 2
- **THEN** round 1 is shown with its places and points

### Requirement: A match of a points tournament

A match of a points tournament SHALL play in the fight screen as any tournament match, its sub-title starting with the round's title, and, when the round has more
than one match, the match ("Round 3 of 5 · Agility · Run 2 of 6"). Its intro SHALL name who is in it: every entrant of a free for all, the random teams
with their members, or the runner alone. A fight with nobody left to fight, as a lone run is, SHALL not say that it has stalled. Sides SHALL be locked, `K` refused and undo refused once it is recorded, as in any tournament match.

#### Scenario: A lone runner

- **WHEN** the second of six runs of round 3 opens
- **THEN** only that runner is in the fight, and the sub-title starts with "Round 3 of 5 · Agility · Run 2 of 6"

#### Scenario: Running is no stall

- **WHEN** a lone runner plays three turns without reaching the finish
- **THEN** neither the log nor a notice says the fight has stalled

#### Scenario: All on auto

- **WHEN** a mixed tournament with one round of each type has everyone on the AI and the player presses `p` on the bracket
- **THEN** it plays to its winner with no other key pressed

### Requirement: Points tournaments in the editor and the start menu

The editor's tournament form SHALL offer the three formats. With one of them it SHALL let the author add and remove rounds freely, from 1 to 20, and
hide the playoff; for `agility` and `mixed` it SHALL offer participants only. For `mixed` each round SHALL have a type and, for `random_teams`, a
team size; a round whose type changes SHALL keep its scenario, the lint saying if it no longer fits. The scenario picker SHALL judge each
scenario for the round's type and sizes. Changing between formats SHALL keep the entrants, and the rounds' scenarios, and drop what the new format
doesn't take; from teams to a format without them it SHALL ask first. The start menu's summary SHALL name the format and, for a mixed tournament, each
round's type.

#### Scenario: A mixed tournament written

- **WHEN** the author makes a mixed tournament of six with a `duel` round and a `random_teams` round of 3, and saves
- **THEN** the file's `rounds` are `{"scenario": ..., "type": "duel"}` and `{"scenario": ..., "type": "random_teams", "team_size": 3}`

#### Scenario: Picking a course

- **WHEN** the author opens the scenario picker on an `agility` round
- **THEN** the scenarios with a `finish` come first, and a duel is not pickable, with "needs a finish objective"

#### Scenario: Back to a round robin

- **WHEN** the author changes that mixed tournament to a round robin
- **THEN** its rounds are written without `type` and `team_size`, and the form says how many matchdays six participants need

#### Scenario: In the start menu

- **WHEN** a mixed tournament is highlighted in New tournament
- **THEN** the summary says "mixed" and lists each round with its type and scenario

