## ADDED Requirements

### Requirement: Commands leave the dead off the map

`act` and `options` SHALL NOT count a dead sheet in the scene as unplaced, and `place` and `range` SHALL refuse a dead
fighter: exit 1 with `{"error": "can't place", "reason": "<name> is dead"}` (`range`: its own error with the same
reason) and write nothing.

#### Scenario: Acting next to a body

- **WHEN** `act a.json jab b.json --with dario.json` is run, A and B are placed and Dario is dead with no position
- **THEN** it is not refused as "not placed" and the jab is resolved

#### Scenario: Placing a corpse from the command line

- **WHEN** `place dario.json 3,4` is run and Dario is dead
- **THEN** it exits 1 with reason "Dario is dead" and dario.json is unchanged
