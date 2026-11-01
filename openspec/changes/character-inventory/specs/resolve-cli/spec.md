## ADDED Requirements

### Requirement: Pack items

`act` SHALL take `--item N` (an index into the actor's pack) or `--item NAME` (the first pack item of that name, any
case) for an action that takes a pack item, and `status` SHALL list each fighter's pack with its load against
capacity.

#### Scenario: Drawing by name

- **WHEN** `uv run fights-resolve act A draw --item "kitchen knife"` is run and A's pack is a bandage and a kitchen knife
- **THEN** the outcome's JSON has A holding the kitchen knife, and `status` lists A's pack

#### Scenario: Not in the pack

- **WHEN** `--item rope` is given and A's pack has no rope
- **THEN** it exits with a message listing what is in A's pack
