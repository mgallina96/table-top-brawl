## ADDED Requirements

### Requirement: Reach of an action

The analysis of an opponent action SHALL report its reach: the farthest starting distance (in cells, on an empty
arena) from which the attacker can move and use it in one turn, given the attacker's speed and the action's range,
closing and movement fields.

#### Scenario: Jab with speed 3

- **WHEN** jab is analysed for an attacker with speed 3
- **THEN** the reach is 4 cells
