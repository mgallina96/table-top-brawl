## ADDED Requirements

### Requirement: An aimed area is worth where it may land

The AI SHALL value an area aimed at a cell as its precision chance times its worth on the aimed cell, plus the rest
times the average worth over at most 8 cells of its spread, picked evenly and the same for the same aim. An area
that draws no precision check SHALL be valued as before.

#### Scenario: A sure throw

- **WHEN** an actor's precision chance for an aimed burst is 100%
- **THEN** the burst is worth what it is worth on the aimed cell

#### Scenario: A wild shot near friends

- **WHEN** an aimed burst 40 cells away has a 0% precision chance and an ally stands within its spread of the aim
- **THEN** the burst is worth less than the same burst aimed with a 100% chance
