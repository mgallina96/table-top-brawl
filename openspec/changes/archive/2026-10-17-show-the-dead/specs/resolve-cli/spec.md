## MODIFIED Requirements

### Requirement: Distance, initiative and status

`range A B apart|striking|clinch` SHALL place the two fighters to match (unplaced ones on the map, the second at the
nearest free cell at distance 1 for striking and clinch or 3 for apart) and save them. `place FILE X,Y [--with
FILES]` SHALL put a fighter on a free cell, update the distances with the other sheets passed and save them all.
`initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls back to (2×AGI + WIT) / 3,
rounded down) and print the order, highest first, ties broken by initiative then at random. `status FILES...` SHALL
print each character's state, position and `died_at` (where a dead character fell, `null` otherwise) included.

#### Scenario: Range is symmetric

- **WHEN** `range a.json b.json clinch` is run
- **THEN** both sheets record clinch with the other and stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

#### Scenario: Status of the dead

- **WHEN** `status b.json` is run for B, who died at 4,4
- **THEN** B's entry has `"dead": true`, `"position": null` and `"died_at": [4, 4]`

### Requirement: Reset

`reset FILES...` SHALL copy each sheet's `starting_status` into its `current_status` (so `position` and `died_at` are
gone), save it and empty the ground pool.

#### Scenario: Fresh again

- **WHEN** a downed sheet is reset
- **THEN** its current status equals its starting status and the pool is empty

#### Scenario: The dead are reset

- **WHEN** `reset b.json` is run for B, who died at 4,4
- **THEN** B's current status has no `died_at` and no `position`
