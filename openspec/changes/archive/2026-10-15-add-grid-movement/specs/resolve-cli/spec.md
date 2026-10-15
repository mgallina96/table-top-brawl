## MODIFIED Requirements

### Requirement: Distance, initiative and status

`range A B apart|striking|clinch` SHALL place the two fighters to match (unplaced ones on the map, the second at the
nearest free cell at distance 1 for striking and clinch or 3 for apart) and save them. `place FILE X,Y [--with
FILES]` SHALL put a fighter on a free cell, update the distances with the other sheets passed and save them all.
`initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls back to (2×AGI + WIT) / 3,
rounded down) and print the order, highest first, ties broken by initiative then at random. `status FILES...` SHALL
print each character's state, position included.

#### Scenario: Range is symmetric

- **WHEN** `range a.json b.json clinch` is run
- **THEN** both sheets record clinch with the other and stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

## ADDED Requirements

### Requirement: Maps and moves on the command line

The global `--map PATH` SHALL choose the map (default `maps/arena.json`). `act` SHALL take `--to X,Y` (the move before
the action, or the destination of a dash or disengage) and `--away X,Y` (where a slipping-away action ends). When
any sheet in the scene isn't placed, `act` and `options` SHALL exit 1 with `{"error": "not placed", "names": [...]}`
and write nothing. `options` SHALL list the cells the actor can reach and judge actions from the actor's current
cell.

#### Scenario: Move and act

- **WHEN** `act a.json jab b.json --to 4,5` is run and 4,5 is reachable and next to B
- **THEN** A's position is saved as 4,5 and the jab is resolved

#### Scenario: Unplaced

- **WHEN** `act a.json jab b.json` is run and B has no position
- **THEN** it exits 1 with "not placed" naming B
