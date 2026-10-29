## MODIFIED Requirements

### Requirement: Distance, initiative and status

`range A B apart|striking|clinch` SHALL place the two fighters to match (unplaced ones on the map, the second at the
nearest free cell at distance 1 for striking and clinch or 3 for apart, avoiding every placed fighter of the fight),
add the clinch relation for clinch or end every grapple between the two otherwise, and save the fight's state. `place
FILE X,Y [--with FILES]` SHALL put a fighter on a free cell and save the fight's state (grapples the move breaks end).
`initiative FILES... [--seed N]` SHALL roll d10 + initiative for each (initiative falls back to (2×AGI + WIT) / 3,
rounded down) and print the order, highest first, ties broken by initiative then at random. `status FILES...` SHALL
print each character's state as the fight's state has it (fresh for a fighter it doesn't record), position and
`died_at` (where a dead character fell, `null` otherwise) included, with `range` (the fighters within reach, derived),
`pinned_by` and `hold` (`{by, progress, locked}` or null) read from the grapples, and the fight's folder as `fight`.

#### Scenario: Range is one relation

- **WHEN** `range a.json b.json clinch` is run
- **THEN** the fight's state holds one clinch between A and B, and they stand on adjacent cells

#### Scenario: Placing on a wall

- **WHEN** `place a.json 0,0` is run on the default arena
- **THEN** it exits 1 with "cell 0,0 blocks (the wall)" and writes nothing

#### Scenario: Status of the dead

- **WHEN** `status b.json` is run for B, who died at 4,4
- **THEN** B's entry has `"dead": true`, `"position": null` and `"died_at": [4, 4]`

#### Scenario: Status of a newcomer

- **WHEN** `status c.json` is run for C, whom the fight's state doesn't record
- **THEN** C's entry is their starting status with `"position": null`

#### Scenario: Status of the pinned

- **WHEN** A pins B and `status b.json` is run
- **THEN** B's entry has `"pinned_by"` naming A, `"range"` with A as clinch, and `pinned` among its conditions

### Requirement: More sheets needed

The system SHALL refuse with `{"error": "more sheets needed", ...}` and exit 1, writing nothing, when the action
would touch someone whose sheet wasn't passed: getting up against clinchers not given, an interrupt or
`target_pins_someone` action on a target whose grapples join someone not given, an actor compelled to go after
someone not given, or a `--compel-target` not in the scene. Grapples SHALL live in the fight's state, so a cleanup
SHALL end them for a fighter who can't act whether or not the other sheets were passed, with no warning.

#### Scenario: Pulling a holder off

- **WHEN** `act a.json pull_off c.json` is run while C pins B and B's sheet isn't passed
- **THEN** the command exits 1 asking for B's sheet with `--with`

#### Scenario: A holder knocked out alone

- **WHEN** `act a.json haymaker c.json` puts C down while C pins B, and B's sheet isn't passed
- **THEN** the fight's state no longer has C's pin on B, and the flags carry no "pass their sheet" warning
