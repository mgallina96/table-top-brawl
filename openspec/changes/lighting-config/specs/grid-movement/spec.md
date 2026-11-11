## MODIFIED Requirements

### Requirement: Darkness

A map SHALL accept an optional `dark` (default false). The system SHALL compute each cell's light level from the
map's legend lights, and on a dark map a cell SHALL be lit when its level is at least 0.1 (`LIT_LEVEL`).

- **A light's falloff:** a legend entry's `light: N` is a light at its cell's centre. At a distance `d` (Euclidean,
  between cell centres, in cells) it gives `(1 − (d/R)²)² / (1 + (d/c)²)`, where `R = 3.5 × N` (`LIGHT_REACH`) and
  `c = max(0.6 × N, 0.5)` (`LIGHT_CORE`), and nothing at `d ≥ R`.
- **What blocks it:** each light's share is multiplied by its visibility, traced cell by cell from the cell's centre to
  the light's centre (the two end cells aside):
  - an opaque cell, or a cell off the map, stops it;
  - where the trace passes exactly through a corner, the clearer of the corner's two cells counts (two walls meeting
    at the corner stop it);
  - a cell with `cover: 1` lets 0.65 of it through, and one with `cover: 2` lets 0.3 through (`COVER_PASS`);
  - fighters and objects never block it.
- **Its level:** a cell's level is the sum of the shares of the lights on its own level. A share whose falloff
  alone is under `LIT_LEVEL / 50` (0.002, `FALLOFF_FLOOR`) SHALL be left out, untraced: it bounds a big light's
  cost (a `light: 20` reaches 70 cells).
- **Tilesets:** tilesets' lights SHALL never count.
- **The darkness defense:** on a dark map, an opponent action used from 2 or more cells away that is neither a
  movement action nor a closing one (the actions cover applies to) against a defender on an unlit cell SHALL add 2 to
  the defense roll, as `["in the dark", 2]` in its parts and `dark: true` in the record, next to any cover. Melee and
  neighbours SHALL be unaffected.
- **A map that isn't dark:** its lights SHALL change nothing but the drawing.

The model's numbers (`LIGHT_REACH`, `LIGHT_CORE`, `COVER_PASS`, `LIT_LEVEL`) SHALL be defined once in the engine;
the web client's drawing takes them from the server.

#### Scenario: A bottle into the dark

- **WHEN** on a dark map A throws a bottle from 4 cells away at B, who stands on a cell no light reaches
- **THEN** B's defense parts include `["in the dark", 2]`

#### Scenario: Under the bulb

- **WHEN** B stands within the bulb's radius and in its sight
- **THEN** no darkness part applies

#### Scenario: Behind the chimney

- **WHEN** B is within the bulb's radius but the chimney (an opaque cell) lies between the bulb and B's cell
- **THEN** B's cell is unlit and the darkness part applies

#### Scenario: Past the old square

- **WHEN** a dark map has one light with `light: 3` at (5, 5) and nothing between it and the cells to its right
- **THEN** (9, 5) is lit (level about 0.123) and (10, 5) is unlit (level about 0.069)

#### Scenario: The square's corner

- **WHEN** a dark map has one light with `light: 3` at (5, 5) and nothing round it
- **THEN** (8, 8) is lit (level about 0.107)

#### Scenario: Two lights add up

- **WHEN** a dark map has two lights with `light: 3` at (5, 5) and (15, 5), and nothing between them
- **THEN** (10, 5) is lit (about 0.137), though either light alone would leave it unlit

#### Scenario: Low cover lets light through

- **WHEN** a dark map has one light with `light: 3` at (5, 5), and (6, 5) has `cover: 1`
- **THEN** (8, 5) is lit (about 0.223 × 0.65 = 0.145)

#### Scenario: High cover keeps it out

- **WHEN** a dark map has one light with `light: 3` at (5, 5), and (6, 5) has `cover: 2`
- **THEN** (8, 5) is unlit (about 0.223 × 0.3 = 0.067)

#### Scenario: Through a corner

- **WHEN** a light is on 5,5, 6,5 is opaque and 5,6 isn't
- **THEN** all of the light reaches 6,6; with 5,6 opaque too, none of it does, and none reaches 7,7

#### Scenario: Fighters cast no shadow for the rules

- **WHEN** a fighter stands on (6, 5) between a light with `light: 3` at (5, 5) and B on (8, 5)
- **THEN** B's cell is lit

#### Scenario: Another level

- **WHEN** a dark map with levels has a light on level 0 and B stands on level 1 at the same x and y
- **THEN** B's cell gets nothing from that light

#### Scenario: Close in the dark

- **WHEN** A jabs B on an unlit cell of a dark map
- **THEN** no darkness part applies

#### Scenario: A lit map

- **WHEN** a map without `dark` has lights and B stands far from them
- **THEN** no darkness part applies

#### Scenario: A faint share left out

- **WHEN** a dark map has a `light: 20` and a cell within its reach where its falloff alone is under 0.002
- **THEN** that cell gets no share of it, and a nearer cell gets its full falloff
