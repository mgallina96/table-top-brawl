## ADDED Requirements

### Requirement: Objectives

A scenario SHALL accept `objectives`, each with a `type` (`last_side`, `defeat`, `survive`, `escape`, `reach`, `take`,
`protect`), a `side`, an optional `text` and the fields its type needs (`who`, `rounds`, `count`, `zone`, `object`);
without objectives a scenario SHALL behave as `last_side` for every side of its presets and slots. The fight screen
SHALL check the objectives after every played or skipped turn and at the start of every round, and the first met, in
list order, SHALL end the fight with its outcome: logged, notified, saved, Act and Dry run disabled. `protect` SHALL be a
loss for its side; every other type a win.

#### Scenario: The team wins

- **WHEN** in Dogs in the Alley the last guard dog able to act goes down and both players can still act
- **THEN** the fight stops with "Players win" and the outcome is saved in `fight.settings`

#### Scenario: Escape

- **WHEN** one player flees by the avenue in Dogs in the Alley (`escape`, `count` 1)
- **THEN** the fight stops with the players' win, even with the dogs still standing

#### Scenario: Survive

- **WHEN** round 9 begins in Wolves in the Park with one player able to act (`survive`, `rounds` 8)
- **THEN** the fight stops with the players' win

#### Scenario: Protect

- **WHEN** the preset with id `witness` goes down and an objective `protect` for `players` names it
- **THEN** the fight stops with "Players lose: <name> is down"

#### Scenario: Keep going

- **WHEN** `K` is pressed after an outcome
- **THEN** the fight goes on and no objective is checked again

### Requirement: Rounds

The fight screen SHALL count rounds in a scenario fight, starting at 1 and adding one each time the turn order wraps,
show the round and the first objective with a count or a round in the sub-title, and save the round with the scenario
state.

#### Scenario: The second round

- **WHEN** the last fighter in the order ends their turn
- **THEN** the sub-title says "Round 2"

### Requirement: Reinforcements

A scenario SHALL accept `waves`, each with a trigger (`round`; `entered` with a zone and a side; `down` with a side and a
count), a `message` with no digits and fighter entries (a sheet or a creature, with an optional `at` or `zone`). Each
wave SHALL arrive once when its trigger holds: its fighters join the turn order with rolled initiative, are placed on
their cell (a taken one: the nearest free cell), in their zone, or by an exit, take their side, AI and lethality, and the
message is logged as a narrator line and notified.

#### Scenario: A fourth dog

- **WHEN** round 4 begins in Dogs in the Alley
- **THEN** Guard dog 4 joins on side `dogs` by the back door and the log has "A fourth dog slips out of the back door."

#### Scenario: Only once

- **WHEN** the `entered` zone of a wave is entered a second time
- **THEN** no second wave arrives

### Requirement: Scenario state survives a resume

`fight.settings` SHALL keep a scenario fight's objectives, waves and state (round, preset refs, fled names, waves
arrived, the outcome, whether play went on after it), and `--resume` SHALL restore them without reading the scenario
file.

#### Scenario: Resuming mid-scenario

- **WHEN** a scenario fight in round 5 with the round-4 wave arrived is resumed
- **THEN** the round is 5, the wave doesn't arrive again, and the objectives are checked as before

### Requirement: Objective and wave checks

`balance.lint_scenario()` SHALL report errors for an unknown `who` id, a `rounds` or `count` below 1, a zone or wave cell
off the map or blocking, an unknown object in `take`, a wave fighter that doesn't resolve, a digit in a wave's message,
duplicate preset ids, and a side no preset, slot or wave has; and a warning for an objective whose side has no slot and
no preset able to act.

#### Scenario: A digit in a message

- **WHEN** a wave's message is "2 more dogs arrive"
- **THEN** the lint has an error for that wave's message
