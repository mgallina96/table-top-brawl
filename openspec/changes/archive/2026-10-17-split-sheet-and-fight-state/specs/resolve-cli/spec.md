## MODIFIED Requirements

### Requirement: Act

The `act ATTACKER ACTION [DEFENDER]` command SHALL resolve one action of the attacker (their own or a common
one) as their whole turn, run the cleanup (bury the dead, release holds of those who can't act), save the status of
every sheet given and the ground in the fight's state (`--fight`), and print the outcome record. It SHALL never write
a sheet file. `--env` SHALL give comma-separated scene tags, `--with FILE` (repeatable) SHALL add more characters to
the scene, `--seed N` SHALL make the rolls repeatable and `--dry-run` SHALL print the outcome without saving anything.

#### Scenario: A dry run changes nothing

- **WHEN** `act a.json jab b.json --seed 3 --dry-run` is run
- **THEN** the outcome is printed and neither the sheets nor the fight's state change

#### Scenario: Unknown action

- **WHEN** the action id is not in the attacker's pool
- **THEN** it exits with a message listing the known ids

#### Scenario: The sheets stay as committed

- **WHEN** `act a.json jab b.json --seed 3` is run and the jab hits
- **THEN** `a.json` and `b.json` are unchanged and `logs/cli/fight.state` records B's lower hp

### Requirement: Distance, initiative and status

`range A B apart|striking|clinch` SHALL place the two fighters to match (unplaced ones on the map, the second at the
nearest free cell at distance 1 for striking and clinch or 3 for apart) and save them in the fight's state. `place FILE
X,Y [--with FILES]` SHALL put a fighter on a free cell, update the distances with the other sheets passed and save
them all in the fight's state. `initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls
back to (2×AGI + WIT) / 3, rounded down) and print the order, highest first, ties broken by initiative then at random.
`status FILES...` SHALL print each character's state as the fight's state has it (fresh for a fighter it doesn't
record), position and `died_at` (where a dead character fell, `null` otherwise) included, and the fight's folder as
`fight`.

#### Scenario: Range is symmetric

- **WHEN** `range a.json b.json clinch` is run
- **THEN** both record clinch with the other in the fight's state and stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

#### Scenario: Status of the dead

- **WHEN** `status b.json` is run for B, who died at 4,4
- **THEN** B's entry has `"dead": true`, `"position": null` and `"died_at": [4, 4]`

#### Scenario: Status of a newcomer

- **WHEN** `status c.json` is run for C, whom the fight's state doesn't record
- **THEN** C's entry is their starting status with `"position": null`

### Requirement: Reset

`reset FILES...` SHALL drop each named fighter from the fight's state (so they are fresh again, with no `position` and
no `died_at`) and empty the ground, writing no sheet.

#### Scenario: Fresh again

- **WHEN** a downed fighter is reset
- **THEN** their status equals their starting status and the ground is empty

#### Scenario: The dead are reset

- **WHEN** `reset b.json` is run for B, who died at 4,4
- **THEN** B's status has no `died_at` and no `position`

### Requirement: Ground pool and common objects

`pool` SHALL list the objects on the ground of the fight (`--fight`), `objects` the common object templates, and
`spawn NAME [-n N]` SHALL add N independent copies of a common object to the ground and save the fight's state.

#### Scenario: Two bats

- **WHEN** `spawn "baseball bat" -n 2` is run
- **THEN** two baseball bats are on the ground

### Requirement: Data locations

The system SHALL take the data locations from the global options given before the subcommand, instead of the
defaults next to `resolve.py`: `--common`, `--common-objects`, `--common-creatures` (a folder or a single file)
and `--fight` (the folder of the fight whose state is read and written, default `logs/cli/`, created on the first
save).

#### Scenario: Another action pool

- **WHEN** `--common mypool.json act ...` is run
- **THEN** the common actions come from `mypool.json`

#### Scenario: Another fight

- **WHEN** `--fight logs/bar act a.json jab b.json` is run
- **THEN** the statuses are read from and saved in `logs/bar/fight.state`, and `logs/cli/` is untouched

### Requirement: Safe saves

The system SHALL save the fight's state atomically (write a temporary file, then replace), with the status of every
sheet passed to `act`, including the `--with` ones.

#### Scenario: Interrupted save

- **WHEN** writing the fight's state fails midway
- **THEN** the previous file is left intact
