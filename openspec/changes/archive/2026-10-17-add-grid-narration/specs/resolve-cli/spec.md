## ADDED Requirements

### Requirement: Positions in prose

`status FILES... --prose` SHALL print the positions line (`positions_prose()`: where everyone is, in words, grouped
by place beyond 6 fighters) of every living placed fighter instead of the JSON state; with `--actor NAME` it SHALL
list only the fighters within `R.THROW_RANGE` cells of that fighter. A name not among the files SHALL exit 1 with
`{"error": "unknown actor", "name": NAME}`. It SHALL write nothing.

#### Scenario: Prose status

- **WHEN** `--map maps/warehouse.json status marco.json dario.json lucia.json --prose` is run with Marco on 24,1,
  Dario on 25,1 and Lucia on 17,12
- **THEN** it prints "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco;
  Lucia is near a pillar." and nothing with a digit

#### Scenario: Around one fighter

- **WHEN** the same command is run with `--actor Marco`
- **THEN** Lucia is left out

#### Scenario: Unknown actor

- **WHEN** `status a.json b.json --prose --actor Nobody` is run
- **THEN** it exits 1 with `{"error": "unknown actor", "name": "Nobody"}`
