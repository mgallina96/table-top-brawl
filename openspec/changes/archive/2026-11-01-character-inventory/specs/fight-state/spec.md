## ADDED Requirements

### Requirement: The pack in the fight state

Each fighter's status in `fight.state` SHALL hold its `pack` (a list of objects) and the file SHALL be written as
version 6. A version-5 `fight.state` SHALL open with an empty `pack` for every fighter and be written as version 6 at
its next change. A command SHALL carry `item` (an index into the actor's pack, or none) into the command log, and
replay and undo SHALL resolve it against the state the command is resolved on.

#### Scenario: A version-5 fight resumed

- **WHEN** a folder's version-5 `fight.state` has Marco with hp 6 and no `pack`, and the fight is resumed
- **THEN** Marco has hp 6 and an empty pack, and the next write has `"version": 6`

#### Scenario: A draw replayed

- **WHEN** A draws pack item 1 in a fight, and the fight is replayed from its log
- **THEN** the replayed state holds the same object in A's hand and the same pack as the original
