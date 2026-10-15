## MODIFIED Requirements

### Requirement: Fleeing

The common `flee` action (movement, cost 2, AGI vs AGI) SHALL be usable only from apart distance, when nobody is within
striking or clinch distance of the actor, and with the actor on or next to a cell tagged `exit` after the turn's move.
On a hit the actor SHALL get away: apart from everyone in the scene, off the map, nobody stays compelled to go after
them, their own compulsion ends, and the outcome reports `fled` and `<name>:fled`. Removing them from the fight SHALL be
up to the caller.

#### Scenario: Nowhere to run

- **WHEN** flee is tried with no exit next to the actor
- **THEN** it is refused ("not next to an exit")

#### Scenario: Someone in reach

- **WHEN** another character is at striking distance from the actor
- **THEN** flee is refused ("actor is within reach of ...")

#### Scenario: Run for the door

- **WHEN** the actor moves next to the door, nobody in reach, and lands flee
- **THEN** they have fled and have no position
