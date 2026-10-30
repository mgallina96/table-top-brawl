## MODIFIED Requirements

### Requirement: A fight is a value

The engine SHALL hold everything that changes during a fight in a `FightState` value (`src/fights/engine/state.py`):
each fighter's status by id (the keys `current_status` had), who is present, the objects on the ground, the traps'
state, the sides, the scene tags and the AI's-view switch, the turn order (`turns`: the order by id with each fighter's
initiative key, whose turn it is, the number of turns taken, whether the order wrapped, whether the fighter whose turn
it is has played) and the fight screen's scenario progress (`scenario`: a scenario state's JSON, the round included),
pointing to read-only definitions (the sheets by id, the common library, the map) shared by every state of the fight.
`turns` and `scenario` SHALL be None in a fight that has no turn order (the CLI's, the rating's, the AI's playouts); the
rules SHALL NOT read either. No engine function SHALL change a `FightState` it is given; the engine SHALL keep no fight
state in module globals: no fight, pool, trap or placement dictionary, and no view switch, lives at module level.

#### Scenario: Two states of one fight

- **WHEN** a jab is resolved on a state where B has hp 20 and the jab deals 4
- **THEN** the returned state gives B hp 16, the given state still gives B hp 20, and both share B's sheet

#### Scenario: Two fights at once

- **WHEN** a bottle is dropped in one state and another state of another fight is resolved in the same process
- **THEN** the other state's ground has no bottle

#### Scenario: The rules don't read the turn order

- **WHEN** the same jab is resolved on two states that differ only in `turns.at`
- **THEN** both outcomes are equal
