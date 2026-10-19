## MODIFIED Requirements

### Requirement: Maps

A fight SHALL take place on a map: rows of equal length whose glyphs are all named in a legend, each legend entry
giving a `name`, its `tags`, whether it `blocks` movement, and optionally its `cost` to enter (an integer of 1 or more,
default 1), whether it is `opaque` (default: whether it blocks) and its `effects`. `.` SHALL be floor when the legend
doesn't define it. Cell `(0, 0)` SHALL be the top-left one, x growing to the right and y downward. When no map is
given the default arena (`data/maps/arena.json`, 10×10, walls around, one door) SHALL be used.

#### Scenario: Unknown glyph

- **WHEN** a map row contains `T` and the legend has no `T`
- **THEN** loading fails with "rows: unknown glyph 'T'"

#### Scenario: No map

- **WHEN** a fight or CLI scene is started without a map
- **THEN** it is played on the default arena

#### Scenario: Plain legends are unchanged

- **WHEN** the arena (no cost, opaque or effects anywhere) is loaded
- **THEN** every walkable cell costs 1, every wall is opaque and no cell has an effect
