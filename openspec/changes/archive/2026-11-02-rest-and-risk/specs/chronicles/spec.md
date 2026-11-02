## MODIFIED Requirements

### Requirement: Commands and the log

Every change to a chronicle SHALL be one command, checked by `why_not()` and applied by `apply()` (one walk of the same
checks), and appended as one entry `{seq, op, by, ...args, rolls}`: `seq` the next number, `by` `player` or `dm`,
`rolls` the dice drawn (as in a fight log). The commands SHALL be `move {to}`, `wait`, `sleep`, `use {actor, action,
target, item}`, `enter {entry}`, `leave`, `place_result {outcome, statuses, fates}` and `reconcile {changes}`. A
command that rests or rolls (a wait, a sleep, a use, a move on a long-turn map) SHALL carry what came of it as facts
(the statuses after it, the encounter it met) beside its rolls, and replaying it SHALL apply those facts without
rolling again. A refused command SHALL append nothing and say why.

#### Scenario: A move is logged

- **WHEN** the party moves from 4,6 to 6,6 on `region` (a long-turn map)
- **THEN** `chronicle.commands` gets a line with `seq` 1, `op` `move`, `by` `player`, `to` [6, 6], its `encounter`
  roll in `rolls` and the encounter it met (none), and `chronicle.state` has `seq` 1; a move on `town` (a short-turn
  map) is the line `{"seq": 5, "op": "move", "by": "player", "to": [2, 7], "rolls": []}`

#### Scenario: Too far

- **WHEN** the party's pace is 3 and the player asks to move 5 floor cells away
- **THEN** nothing is appended and the reason is "too far: 5 steps, the party covers 3"

### Requirement: Replay and undo

Folding the log's entries over the opening state SHALL give the saved state. Undo SHALL take back the last entry when
it is a `move`, a `wait`, a `sleep`, a `use`, a `leave` or an `enter` into a map, by dropping it from the log and
replaying; it SHALL refuse a `place_result`, a `reconcile`, an `enter` into a place whose fight folder holds a fight,
and an entry that met an encounter ("an encounter came of it: it can't be taken back"). The dice of an entry SHALL be
the seed's for its number, so a command taken back and given again draws the same rolls.

#### Scenario: Replaying a day

- **WHEN** a chronicle has three moves and an enter, and its state file is deleted
- **THEN** loading it rebuilds the same state from the log

#### Scenario: Undo a step

- **WHEN** the last entry is a move from 4,6 to 6,6 that took the clock from 0 to 14, and the player undoes
- **THEN** the party is at 4,6, the clock is 0, and the log has no such entry

#### Scenario: A fight can't be undone

- **WHEN** the last entry is the `place_result` of the anchor
- **THEN** undo is refused with "the place is recorded: it can't be taken back"

### Requirement: The clock

The clock SHALL be a whole number of half-days from 0, the morning of day 1. The day SHALL be `clock // 2 + 1`, and
it SHALL be night when the clock is odd. `move` and `wait` SHALL advance it by the map's turn and `sleep` to the next
day's day half (`world-rest`); entering, leaving, tending and a place's fight SHALL NOT.

#### Scenario: Day and night

- **WHEN** the clock is 5
- **THEN** the world screen says "Day 3, night"
