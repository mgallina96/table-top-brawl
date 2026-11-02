# encounter-difficulty Specification

## Purpose
TBD - created by archiving change party-and-scenario-rating. Update Purpose after archive.
## Requirements
### Requirement: A scenario set up without a fight folder

The engine SHALL set a scenario up for a party on a state value, with no Session and no file written: the scenario's
map, its presets (creatures made from their templates in memory, numbered as the fight screen numbers spawns), its
objects, sides, lethality and scene tags, and the party in the slots of the party side (the given side, else the side
of the scenario's first slot), in party order. A party smaller than those slots SHALL leave the last ones empty; a
bigger party SHALL leave its last members out; slots of other sides SHALL stay empty, and the setup SHALL name what was
left empty or out. A status given for a party member SHALL replace their starting status (HP, knockdowns, conditions,
pack and held object as given); a member whose given status is dead SHALL be left out. Placement by `at` and by zone
SHALL follow the same rules as the fight screen's scenario setup.

#### Scenario: Two in the alley

- **WHEN** Dogs in the Alley is set up for Aida Grassi and Zoie Ross
- **THEN** the state has Aida and Zoie on the side `players` inside the zone 1,3 to 3,5, three guard dogs on the side
  `dogs` at 29,4, 28,5 and 29,6, and no file was written

#### Scenario: A party of one

- **WHEN** Wolves in the Park is set up for Aida Grassi alone
- **THEN** Aida is in the first slot and the setup names two slots of `players` left empty

#### Scenario: Hurt going in

- **WHEN** Dogs in the Alley is set up for Aida Grassi with a status of 9 HP, one knockdown and `wounded`, and Zoie
  Ross fresh
- **THEN** Aida starts at 9 HP with one knockdown and `wounded`, and Zoie at her sheet's starting HP

#### Scenario: Dead stays out

- **WHEN** Wolves in the Park is set up for Aida Grassi, Zoie Ross and Pete Rammer, with Zoie's status dead
- **THEN** Aida and Pete fill the first two slots and the setup names Zoie as left out

#### Scenario: The same placement as the screen

- **WHEN** a scenario with slots in a zone is set up by the engine and by the fight screen for the same sheets
- **THEN** every fighter stands on the same cell in both

### Requirement: Playing a scenario out

The engine SHALL play a set-up scenario to its outcome with the AI on every side: initiative rolled with the
`initiative` roll (ties by its tiebreak), rounds counted as the fight screen counts them, waves brought in when due
(their fighters rolling initiative and slotting into the order), the objectives checked after every played or skipped
turn and at every round's start, each turn played by the duel's picker (the best-valued move, no lookahead, no repeat
penalty) with every fighter's own lethality, style and attitude, upkeep for a fighter who can't act. The result SHALL
be the party's `win`, `lose` (as a campaign reads a step's outcome) or `draw` when no outcome comes in 40 rounds, with
the outcome, the rounds played and, for every fighter, whether they went down at least once, died, were out cold or
fled, their HP and max HP at the end, their knockdowns, the HP their turns took off others, the HP they lost, and the
actions they played. The same seed SHALL give the same result.

#### Scenario: The fourth dog

- **WHEN** Dogs in the Alley is played out for two level-5 baselines and the fight reaches round 4
- **THEN** a fourth guard dog is in the fight from round 4, with an initiative of its own

#### Scenario: Scripted to a win

- **WHEN** a scenario with a `defeat` objective for the party has one preset at 1 HP, and the party's first attack is
  scripted to hit (`{"attack": 10, "defense": 1}` and enough `damage`)
- **THEN** the playout ends after that turn with the party's `win` and that objective's outcome

#### Scenario: Out of time

- **WHEN** a playout reaches the end of round 40 with no outcome
- **THEN** the result is a `draw` with 40 rounds

#### Scenario: Repeatable

- **WHEN** the same scenario is played out twice for the same party with seed 7
- **THEN** both results are identical

### Requirement: Difficulty of a scenario for a party

The engine SHALL rate a scenario for a party (fresh, or with given statuses) by playing it out 48 times (overridable),
run `i` with seed `seed + i`, and report: the score (wins plus half the draws, as a share), the win, loss and draw
shares, the party's deaths per run, the share of runs in which a party member went down, mean knockdowns, the party's
mean HP left as a share of its max, mean rounds, the band, its range and the per-fighter breakdown. Runs SHALL be played
in batches of 8, in worker processes when asked, with the results kept in run order, so the result is the same for any
number of jobs; a progress callback SHALL get the partial result after every batch, and a stop callback that returns
true SHALL cancel the runs not started and return nothing.

#### Scenario: A first answer

- **WHEN** a scenario is rated for a party with 48 runs and a progress callback
- **THEN** the callback is called after 8, 16, 24, 32, 40 and 48 runs, and the partial result after 16 equals the
  result of rating with 16 runs

#### Scenario: One job or four

- **WHEN** the same scenario is rated for the same party with `jobs=1` and `jobs=4`
- **THEN** both results are identical

#### Scenario: Stopped

- **WHEN** the stop callback returns true after the first batch
- **THEN** the rating returns nothing

#### Scenario: Strong against weak

- **WHEN** Dogs in the Alley is rated for two level-12 baselines and for two level-2 baselines, 16 runs each
- **THEN** the level-12 pair scores higher and has a band no harder than the level-2 pair's

### Requirement: Difficulty bands

The band SHALL be the first that matches, with `S` the score, `D` the party's deaths per run and `Dn` the share of runs
in which a party member went down: `deadly` when `S < 0.5` or `D >= 0.5`; `hard` when `S < 0.8` or `D >= 0.1` or
`Dn >= 0.5`; `easy` when `S < 0.95` or `Dn >= 0.1`; else `trivial`. The range SHALL be the bands at `S - e` and `S + e`
(`e = sqrt(0.25 / runs)`, scores kept within 0 and 1), with `D` and `Dn` as measured.

#### Scenario: Nobody hurt

- **WHEN** `S` is 1.0, `D` 0 and `Dn` 0.05 over 48 runs
- **THEN** the band is `trivial` and the range runs from `easy` to `trivial`

#### Scenario: Won but bloody

- **WHEN** `S` is 0.9, `D` 0.2 and `Dn` 0.7
- **THEN** the band is `hard`

#### Scenario: Someone dies

- **WHEN** `S` is 0.85 and `D` 0.6
- **THEN** the band is `deadly`

### Requirement: Per-fighter breakdown

The difficulty SHALL report, for every fighter of every side (party members by name, foes by name, a wave's fighters
included), the share of runs in which they went down, died, were out cold and fled, their mean HP left as a share of
their max (0 when dead), their mean knockdowns, the mean HP their turns took off others and the mean HP they lost, and
their five most played actions with their shares; party members first, in party order, then the foes in setup order.

#### Scenario: Aida's line

- **WHEN** Dogs in the Alley is rated for Aida Grassi and Zoie Ross
- **THEN** the breakdown has a line for Aida, one for Zoie and one for each guard dog that took part, and Aida's down
  share is the share of runs in which she went down at least once

#### Scenario: Not in every run

- **WHEN** the fourth dog arrives only in the runs that reach round 4
- **THEN** its line counts its shares over the runs it took part in, and says in how many it did

### Requirement: Encounter tables

The engine SHALL rate a weighted list of scenarios (`{scenario, weight}`) for a party: each entry rated as a scenario
with the same seeds and runs, then the score, the deaths per run and the down share averaged by weight, and banded as a
scenario's. The result SHALL hold each entry's own result.

#### Scenario: A weighted table

- **WHEN** a table has an entry of weight 3 scoring 1.0 with no deaths and no one down, and an entry of weight 1
  scoring 0.4 with 0.5 deaths per run and a down share of 1.0
- **THEN** the table's score is 0.85, its deaths 0.125, its down share 0.25, and its band `hard`

### Requirement: The party zone in a playout

A playout of a scenario with a `party_zone` SHALL place the party as a world's random encounter does: every member (up
to the zone's free cells, the slots only naming the party's side) on a free standable cell of the zone, picked in
party order by the roll `camp_cell` with the run's dice (without dice, the first free cells in row order), so a
scenario's difficulty is the difficulty of meeting it as an encounter. A scenario without one SHALL place the party in
its slots as before.

#### Scenario: Rated as it is met

- **WHEN** Road Ambush (`party_zone` 2,2 to 4,3) is set up for Aida Grassi and Zoie Ross with `camp_cell` rolling 6
  then 1
- **THEN** Aida stands at 4,3 and Zoie at 2,2; without dice, at 2,2 and 3,2

