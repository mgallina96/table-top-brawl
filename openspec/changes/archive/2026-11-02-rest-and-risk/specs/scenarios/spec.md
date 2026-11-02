## ADDED Requirements

### Requirement: The party zone

A scenario SHALL accept an optional `party_zone`, a zone `[x1, y1, x2, y2]` or `[x1, y1, x2, y2, z]`: where a random
encounter places the party (`world-encounters`). The scenario lint SHALL refuse a `party_zone` outside the map and
one with no standable cell. A scenario played any other way SHALL ignore it.

#### Scenario: A camp in the clearing

- **WHEN** a scenario has `"party_zone": [2, 2, 4, 3]` on a 10x10 map
- **THEN** it loads, and its lint has no error

#### Scenario: Off the map

- **WHEN** a scenario on a 10x10 map has `"party_zone": [8, 8, 12, 9]`
- **THEN** the lint refuses it, naming `party_zone`
