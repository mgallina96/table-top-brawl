## ADDED Requirements

### Requirement: Cover

A map legend entry SHALL accept an optional `cover`, 1 (low) or 2 (high), and the system SHALL add a defender's cover to their defense roll
against an opponent action used from 2 or more cells away that is neither a movement action nor a closing one (the
actions line of sight applies to), when the action's flight line (`flight_line()`, the cells strictly between the two)
crosses a cell with cover that is next to the defender and not next to the attacker; with several such cells the
highest value SHALL count, without adding up. The cover SHALL appear in the defense roll's parts as
`["behind <the cell's name>", N]` and in the record as `cover` (`cell`, `name`, `value`). Cover SHALL never block line
of sight, and SHALL not apply between neighbours.

The shipped maps SHALL give cover to: the bar's tables (1) and the bar counter (2), both no longer opaque; the park's
benches, fountain and railings (1); the alley's dumpsters (2), no longer opaque.

#### Scenario: A bottle across a table

- **WHEN** on `data/maps/bar.json` A throws a bottle at B from 3 cells away, and the line passes a table cell next to B
- **THEN** the throw is legal, and B's `defense_parts` include `["behind a table", 1]`

#### Scenario: Behind the bar

- **WHEN** B stands next to the bar counter and is shot across it from 4 cells away
- **THEN** B's defense gets `["behind the bar", 2]`

#### Scenario: Cover next to the shooter

- **WHEN** the only cover cell on the line is next to the attacker, not the defender
- **THEN** no cover applies

#### Scenario: Not in melee

- **WHEN** A jabs B, who stands next to a bench
- **THEN** no cover applies

#### Scenario: Open ground

- **WHEN** the line crosses no cover cell next to the defender
- **THEN** the defense roll has no cover part and the record has no `cover`
