## ADDED Requirements

### Requirement: Slide, soft and dark in the map form

The map form SHALL offer a "dark" switch for the map, and the legend entry panel SHALL offer a "slide" switch and a
"soft" choice (none, 1, 2) for each entry, each with its help as tooltip; a field left at its default SHALL not be
written. The map lint SHALL warn about `slide` on a blocking cell, `soft` on a blocking cell that has no `shoved`
effect and isn't next to a crossable cell, and a dark map with no light.

#### Scenario: A dark attic

- **WHEN** the author ticks "dark" on a map and saves
- **THEN** the map file has `"dark": true`, and unticking it and saving removes the key

#### Scenario: A sliding floor

- **WHEN** the author ticks "slide" on the floor's legend entry and saves
- **THEN** that entry has `"slide": true`

#### Scenario: Dark with no lights

- **WHEN** a dark map's legend has no light
- **THEN** the lint warns that nothing is lit
