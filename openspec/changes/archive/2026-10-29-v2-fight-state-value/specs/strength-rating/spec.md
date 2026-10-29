## MODIFIED Requirements

### Requirement: Only legal moves, pool restored

The system SHALL resolve only moves the engine's legality check accepts, never `help` or `flee` unless a compulsion
leaves nothing else, and SHALL play each duel on a state of its own (an empty ground, no trap spent), leaving any
other fight untouched.

#### Scenario: Legal moves and an untouched fight

- **WHEN** duels are played while a session has a stone on its ground
- **THEN** every resolved move passes the legality check and the session's ground still holds just the stone
  afterwards
