## ADDED Requirements

### Requirement: Cells are drawn from tiles

The map SHALL draw each cell from a tile of the active tileset: the cell's own legend `tile` when the tileset has it,
else the first of the tileset's `defaults` whose `tags` the legend entry all has (and whose `blocks`, if given,
matches), the floor using the tileset's `floor` tile; a cell SHALL be composed as tile, then texture, then overlays,
then selection backgrounds, then content (object, body, fighter or marker), each later layer winning where it sets a
glyph, foreground or background. An unrevealed hidden cell SHALL be drawn exactly as a floor cell. Ground objects
SHALL be drawn by the tileset's `objects` rules (the first whose tags the object all has).

#### Scenario: Tags pick the tiles

- **WHEN** the arena is drawn with the dark tileset
- **THEN** its wall cells use the `stone_wall` tile and its door cell the `door` tile, with no change to the map file

#### Scenario: Selection wins

- **WHEN** the cursor is on a door cell
- **THEN** the cell shows the door glyph on the cursor background

#### Scenario: A knife on the floor

- **WHEN** a kitchen knife (tags sharp, light) lies on a free cell
- **THEN** it is drawn with the `sharp` object rule's glyph

### Requirement: Walls join up

A tile with `join` SHALL be drawn with box-drawing characters chosen from its four neighbours whose tiles share its
join group, the second character continuing the line only when the east neighbour joins.

#### Scenario: The arena's frame

- **WHEN** the arena is drawn with the dark tileset
- **THEN** its top-left corner is `╔═`, its top edge `══`, its left edge `║ ` and its top-right corner `╗ `

### Requirement: Floor texture is stable

A tile with `variants` SHALL pick a variant per cell from a hash of the map's name and the cell, the same on every draw
and every run, and a tile with `checker` SHALL use that background on cells where x + y is odd.

#### Scenario: Same floor every time

- **WHEN** the warehouse is drawn twice, in two runs
- **THEN** every floor cell shows the same variant both times

### Requirement: Tilesets and the ASCII fallback

The fight screen and the editor SHALL take the tileset from `--tiles NAME|PATH` (`dark`, `light`, `ascii` shipped in
`tiles/`), defaulting to `light` on a light Textual theme and `dark` otherwise; the `ascii` tileset SHALL reproduce
the drawing before tiles exactly (floor `· `, glyphs doubled, objects `∘`).

#### Scenario: The frozen drawing

- **WHEN** the frozen arena scene is drawn with the ascii tileset
- **THEN** it equals `tests/frozen_arena_map.json`

### Requirement: Sides readable without colour

Side colours SHALL come from a colour-blind-safe palette (overridable by the tileset), and the legend SHALL show each
side with a sample label.

#### Scenario: Two sides

- **WHEN** a fight has sides red and blue
- **THEN** their colours are the palette's first two and the legend shows a sample label in each

### Requirement: The overview uses tile colours and braille for big maps

The overview SHALL take its colours from the tiles, and SHALL use braille characters (2×4 cells per character) when
half blocks would need more than one map cell per half block.

#### Scenario: The warehouse overview

- **WHEN** the overview of the warehouse (50×50) is opened in the pane
- **THEN** it is drawn in braille and fits the pane

### Requirement: The map pane's title

The map pane SHALL show the map's name in its border title.

#### Scenario: Named

- **WHEN** a fight on the warehouse starts
- **THEN** the map pane's border title is "Warehouse"
