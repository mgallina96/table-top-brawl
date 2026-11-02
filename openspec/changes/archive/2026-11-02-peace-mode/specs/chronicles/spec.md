## ADDED Requirements

### Requirement: A peaceful visit's entries

A peaceful place's visit SHALL write these chronicle entries, and only these: `enter` (as today, the whole living
party), `talk` (fighter, preset, choice), `take` (fighter, object), `brawl` (who started it and how: `attack`,
`greeting`, `trigger` or `grudge`), `calm` (the place's facts), `leave_place` (the party's statuses, settled, and the
place's facts) and, for a lost fight, `place_result` (as today, with the place's facts). `leave_place` SHALL clear the
place in progress and put the party where it entered from, without marking the place done.

#### Scenario: A quiet visit

- **WHEN** the party enters the tavern, walks around, talks to nobody and leaves
- **THEN** the chronicle has exactly two new entries, `enter` and `leave_place`

### Requirement: Place facts

The chronicle state SHALL keep `places`: for each peaceful place visited, its `dead`, `gone` and `hostile` preset ids
and its `ground` (or none), as written by its last `calm`, `leave_place` or lost `place_result`. A chronicle with no
`places` SHALL load with none. The load check SHALL drop the facts of a place the world no longer has, ignore preset
ids its scenario no longer has, and drop a `ground` saved on another map than the scenario's, each with a warning.

#### Scenario: The tavern was deleted

- **WHEN** a chronicle has facts for `tavern` and the world no longer has that place
- **THEN** the load check drops them and warns, and the chronicle loads

### Requirement: Undo in a peaceful visit

In peace, the fight screen's undo SHALL take back the last entry of the place's fight log (a move, a pick-up, a tend)
and, when that entry wrote a `take` or `talk` to the chronicle, that chronicle entry too. Undo SHALL refuse to take back
a `brawl` from peace ("the fight has begun"); inside the fight it SHALL work as the fight screen's undo does. On the
world screen, undo SHALL refuse `calm`, `leave_place` and a lost `place_result` ("the place is recorded: it can't be
taken back").

#### Scenario: Put it back

- **WHEN** in peace Aida picks up a bottle and the player undoes
- **THEN** the bottle is on the floor again and the chronicle has no `take` entry

#### Scenario: The door is shut behind them

- **WHEN** the chronicle's last entry is a `leave_place` and the player undoes on the world screen
- **THEN** it is refused with "the place is recorded: it can't be taken back"
